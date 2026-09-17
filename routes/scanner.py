import os
import re
import uuid
import base64
import json
import time
from datetime import datetime
from flask import Blueprint, render_template, request, jsonify, current_app, redirect, url_for, flash
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from database import db
from models.medicine import Medicine
from models.family import FamilyMember
from models.batch import Batch
from models.timeline import MedicineTimeline
from models.scan import ScanRecord
from services.ocr_service import OCRService
from services.barcode_service import BarcodeService
from services.image_preprocessor import ImagePreprocessor
from services.security_service import SecurityService

from models.field_evidence import MedicineFieldEvidence
from services.scan_orchestrator import ScanOrchestrator
from services.image_preprocessing_service import ImagePreprocessingService
from services.knowledge_service import KnowledgeService

scanner_bp = Blueprint('scanner', __name__)

@scanner_bp.route('/scanner')
@login_required
def index():
    family_members = FamilyMember.query.filter_by(user_id=current_user.id).all()
    categories = ['tablet', 'capsule', 'syrup', 'injection', 'cream', 'drops', 'inhaler', 'ointment', 'gel', 'powder', 'other']
    recent_scans = ScanRecord.query.filter_by(user_id=current_user.id).order_by(ScanRecord.created_at.desc()).limit(6).all()
    max_mb = int(current_app.config.get('MAX_CONTENT_LENGTH', 10 * 1024 * 1024) / (1024 * 1024))
    ocr_provider = current_app.config.get('OCR_PROVIDER', 'google')
    debug_enabled = current_app.config.get('SCANNER_DEBUG', False)
    
    return render_template(
        'scanner/index.html',
        family_members=family_members,
        categories=categories,
        recent_scans=recent_scans,
        max_file_size_mb=max_mb,
        ocr_provider=ocr_provider,
        debug_enabled=debug_enabled
    )

@scanner_bp.route('/scanner/process', methods=['POST'])
@login_required
def process_scan():
    """
    Processes uploaded file, camera capture, or pasted clipboard image using
    the professional multi-stage ScanOrchestrator pipeline.
    """
    # 1. Sliding-window rate limit (20 scans per minute per client IP)
    client_ip = request.remote_addr or '127.0.0.1'
    if not SecurityService.check_rate_limit(f"scanner_{client_ip}", limit=20, window_seconds=60):
        return jsonify({
            'success': False,
            'error': 'Scan rate limit reached. Please wait a moment before scanning another packaging.'
        }), 429

    upload_dir = current_app.config['UPLOAD_FOLDER']
    os.makedirs(upload_dir, exist_ok=True)
    
    saved_image_path = None
    web_image_path = None
    scan_source = 'FILE_UPLOAD'
    scan_session_id = request.form.get('scan_session_id') or str(uuid.uuid4())
    barcode_hint = request.form.get('barcode_hint')

    # Check 1: Multipart File Upload
    if 'image' in request.files and request.files['image'].filename:
        file = request.files['image']
        safe_name = secure_filename(file.filename)
        ext = os.path.splitext(safe_name)[1].lower()
        if not ext or ext not in {'.jpg', '.jpeg', '.png', '.webp'}:
            return jsonify({'success': False, 'error': 'Invalid file extension. Please upload JPG, PNG, or WEBP.'}), 400
            
        filename = f"scan_{uuid.uuid4().hex}{ext}"
        saved_image_path = os.path.join(upload_dir, filename)
        file.save(saved_image_path)
        web_image_path = f"uploads/medicines/{filename}"
        scan_source = 'DRAG_AND_DROP_OR_BROWSE'

    # Check 2: Camera Base64 Data URL
    elif 'camera_data' in request.form and request.form['camera_data']:
        data_url = request.form['camera_data']
        try:
            header, encoded = data_url.split(',', 1)
            image_bytes = base64.b64decode(encoded)
            filename = f"cam_{uuid.uuid4().hex}.jpg"
            saved_image_path = os.path.join(upload_dir, filename)
            with open(saved_image_path, 'wb') as f:
                f.write(image_bytes)
            web_image_path = f"uploads/medicines/{filename}"
            scan_source = 'CAMERA'
        except Exception as e:
            return jsonify({'success': False, 'error': f'Failed to decode camera capture: {str(e)}'}), 400

    # Check 3: Pasted or Cropped Data URL (JSON or Form)
    elif request.form.get('pasted_data') or (request.is_json and request.get_json().get('pasted_data')):
        data_url = request.form.get('pasted_data') or request.get_json().get('pasted_data')
        try:
            header, encoded = data_url.split(',', 1)
            image_bytes = base64.b64decode(encoded)
            filename = f"paste_{uuid.uuid4().hex}.png"
            saved_image_path = os.path.join(upload_dir, filename)
            with open(saved_image_path, 'wb') as f:
                f.write(image_bytes)
            web_image_path = f"uploads/medicines/{filename}"
            scan_source = 'CLIPBOARD_PASTE'
        except Exception as e:
            return jsonify({'success': False, 'error': f'Failed to decode pasted image: {str(e)}'}), 400

    if not saved_image_path or not os.path.exists(saved_image_path):
        return jsonify({
            'success': False,
            'error': 'No image provided. Please drop an image, browse a file, capture from camera, or paste from clipboard.'
        }), 400

    # 2. Strict Backend Image Validation
    max_size = current_app.config.get('MAX_CONTENT_LENGTH', 10 * 1024 * 1024)
    min_dim = current_app.config.get('SCANNER_MIN_DIMENSION', 300)
    
    validation = ImagePreprocessingService.validate_image_file(saved_image_path, max_size_bytes=max_size, min_dimension=min_dim)
    if not validation['valid']:
        try:
            if os.path.exists(saved_image_path):
                os.remove(saved_image_path)
        except OSError:
            pass
        return jsonify({'success': False, 'error': validation['error']}), 400

    # 3. Execute Multi-Stage Scan Orchestrator
    provider = current_app.config.get('OCR_PROVIDER', 'google')
    gv_key = current_app.config.get('GOOGLE_VISION_API_KEY', '')
    gemini_key = current_app.config.get('GEMINI_API_KEY', '')
    debug_mode = current_app.config.get('SCANNER_DEBUG', False)
    original_name = None
    if 'image' in request.files and request.files['image'].filename:
        original_name = request.files['image'].filename

    from services.ocr.base import TechnicalFileMetadata
    tech_metadata = TechnicalFileMetadata(
        filename=original_name or os.path.basename(saved_image_path),
        file_size_bytes=os.path.getsize(saved_image_path) if os.path.exists(saved_image_path) else 0,
        storage_path=saved_image_path,
        upload_source=scan_source,
        timestamp_ms=int(time.time() * 1000)
    )

    scan_result = ScanOrchestrator.run_medicine_scan(
        image_input=saved_image_path,
        provider_name=provider,
        api_key=gemini_key,
        google_vision_key=gv_key,
        gemini_api_key=gemini_key,
        barcode_hint=barcode_hint,
        debug_mode=debug_mode,
        file_metadata=tech_metadata
    )

    if not scan_result.get('success'):
        return jsonify(scan_result), 400

    # 4. Record ScanRecord & MedicineFieldEvidence
    scan_id = None
    try:
        scan = ScanRecord(
            user_id=current_user.id,
            scan_session_id=scan_session_id,
            ocr_provider=scan_result.get('provider', provider),
            scan_type=scan_source,
            confidence_score=scan_result.get('confidence', 75),
            raw_text=json.dumps(scan_result.get('extracted_data', {})),
            raw_ocr_text=scan_result.get('debug_trace', {}).get('raw_ocr_text', ''),
            extracted_json=json.dumps(scan_result.get('extracted_data', {})),
            quality_notes=scan_result.get('quality_report', {}).get('advisory', ''),
            pipeline_debug=json.dumps(scan_result.get('stages', [])),
            image_path=web_image_path,
            verification_status='PENDING_VERIFICATION'
        )
        db.session.add(scan)
        db.session.flush()
        scan_id = scan.id

        # Persist field-level evidence
        evidence_map = scan_result.get('field_evidence', {})
        for f_name, ev_data in evidence_map.items():
            ev = MedicineFieldEvidence(
                scan_id=scan.id,
                field_name=f_name,
                field_value=str(ev_data.get('value') or ''),
                raw_text=str(ev_data.get('raw_text') or ''),
                source=ev_data.get('source', 'ocr'),
                confidence=float(ev_data.get('confidence') or 0.0),
                bounding_box_json=json.dumps(ev_data.get('bounding_box') or {}),
                semantic_category=ev_data.get('semantic_category', '')
            )
            db.session.add(ev)

        db.session.commit()
    except Exception as e:
        db.session.rollback()
        print(f"[Scanner] Failed to save scan and evidence records: {e}")

    # 5. Knowledge candidate matching & evidence checklist
    try:
        extracted = scan_result.get('extracted_data', {})
        extracted['raw_text'] = scan_result.get('debug_trace', {}).get('raw_ocr_text', '')
        candidates = KnowledgeService.find_candidates_from_scan(extracted)
        scan_result['knowledge_candidates'] = [
            {
                'id': c['medicine'].id,
                'canonical_name': c['canonical_name'],
                'generic_name': c['generic_name'],
                'confidence': c['confidence'],
                'evidence_checklist': c['evidence_checklist'],
                'uses': c['uses'],
                'warnings': c['warnings'],
                'precautions': c['precautions'],
                'common_side_effects': c['common_side_effects'],
                'storage': c['storage'],
                'source': c['source']
            }
            for c in candidates
        ]
        if candidates:
            scan_result['top_knowledge'] = scan_result['knowledge_candidates'][0]
    except Exception as e:
        print(f"[Scanner] Knowledge candidate matching error: {e}")
        scan_result['knowledge_candidates'] = []

    # Attach response metadata
    scan_result['scan_id'] = scan_id
    scan_result['scan_session_id'] = scan_session_id
    scan_result['image_path'] = web_image_path
    scan_result['source'] = scan_source

    return jsonify(scan_result)

@scanner_bp.route('/scanner/confirm', methods=['POST'])
@login_required
def confirm_scan():
    """
    Commits verified medicine information to the cabinet, logs immutable timeline,
    updates ScanRecord to VERIFIED, and provides direct link to Medicine Passport.
    """
    data = request.form if request.form else (request.get_json(silent=True) or {})
    
    from services.medicine_field_validator import MedicineFieldValidator

    name = (data.get('name') or '').strip()
    exp_date_str = (data.get('expiry_date') or '').strip()
    
    if not name or not exp_date_str:
        return jsonify({'success': False, 'error': 'Medicine Name and Expiry Date are required.'}), 400

    # Reject technical identifiers, filenames, and timestamps as medicine names
    if MedicineFieldValidator.is_technical_identifier(name):
        return jsonify({
            'success': False,
            'error': f"'{name}' is an uploaded filename or technical identifier, not a valid medicine name. Please enter the actual medicine name."
        }), 400

    # Assert medical field provenance if provided
    for prov_key in ('provenance', 'source', 'name_provenance'):
        if data.get(prov_key):
            try:
                MedicineFieldValidator.assert_medical_field_provenance(data.get(prov_key))
            except ValueError as e:
                return jsonify({'success': False, 'error': str(e)}), 400

    valid_name = MedicineFieldValidator.validate_medicine_name(name)
    if not valid_name:
        return jsonify({
            'success': False,
            'error': 'Please enter a valid medicine name.'
        }), 400

    valid_brand = MedicineFieldValidator.validate_brand_name(data.get('brand') or data.get('brand_name'))
    valid_generic = MedicineFieldValidator.validate_generic_name(data.get('generic_name'))
    valid_batch = MedicineFieldValidator.validate_batch_number(data.get('batch_number'))
    valid_mfg = MedicineFieldValidator.validate_manufacturer(data.get('manufacturer'))

    try:
        expiry_date = datetime.strptime(exp_date_str, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'success': False, 'error': 'Invalid expiry date format. Expected YYYY-MM-DD.'}), 400

    mfg_date = None
    mfg_str = (data.get('manufacturing_date') or '').strip()
    if mfg_str:
        try:
            mfg_date = datetime.strptime(mfg_str, '%Y-%m-%d').date()
        except ValueError:
            pass

    try:
        qty = max(0, int(data.get('quantity', 10)))
        min_stock = max(1, int(data.get('minimum_stock', 5)))
    except (ValueError, TypeError):
        qty, min_stock = 10, 5

    fam_id = data.get('family_member_id')
    fam_id = int(fam_id) if fam_id and str(fam_id).isdigit() else None

    # Create Medicine record
    medicine = Medicine(
        user_id=current_user.id,
        family_member_id=fam_id,
        name=valid_name,
        generic_name=valid_generic or '',
        brand_name=valid_brand or '',
        manufacturer=valid_mfg or '',
        category=(data.get('category') or 'tablet').strip().lower(),
        dosage=(data.get('dosage') or '').strip(),
        form=(data.get('form') or 'Strip').strip(),
        quantity=qty,
        minimum_stock=min_stock,
        batch_number=valid_batch or '',
        manufacturing_date=mfg_date,
        expiry_date=expiry_date,
        storage_condition=(data.get('storage_condition') or 'Store in a cool, dry place').strip(),
        image_path=data.get('image_path'),
        notes=(data.get('notes') or '').strip()
    )
    db.session.add(medicine)
    db.session.flush()

    # Create initial batch if batch number provided
    if medicine.batch_number:
        batch = Batch(
            medicine_id=medicine.id,
            batch_number=medicine.batch_number,
            manufacturing_date=medicine.manufacturing_date,
            expiry_date=medicine.expiry_date,
            initial_quantity=medicine.quantity,
            current_quantity=medicine.quantity
        )
        db.session.add(batch)

    # Log immutable timeline event
    MedicineTimeline.record(
        medicine_id=medicine.id,
        user_id=current_user.id,
        action='VERIFIED_OCR',
        details=f"Scanned packaging verified and committed to cabinet (Batch: {medicine.batch_number or 'N/A'}, Qty: {medicine.quantity})"
    )

    # Update associated ScanRecord if provided
    scan_id = data.get('scan_id')
    if scan_id:
        try:
            scan = ScanRecord.query.filter_by(id=int(scan_id), user_id=current_user.id).first()
            if scan:
                scan.medicine_id = medicine.id
                scan.verification_status = 'VERIFIED'
                scan.verified_at = datetime.utcnow()
        except Exception as e:
            print(f"[Scanner] Error updating scan record {scan_id}: {e}")

    try:
        db.session.commit()
        passport_url = url_for('medicines.passport', medicine_id=medicine.id)
        
        if request.is_json:
            return jsonify({
                'success': True,
                'medicine_id': medicine.id,
                'passport_url': passport_url,
                'message': f"Medicine '{medicine.name}' verified and added to cabinet."
            })
        else:
            flash(f"Medicine '{medicine.name}' verified and cataloged! Here is its official Medicine Passport.", 'success')
            return redirect(passport_url)
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': f"Failed to save medicine: {str(e)}"}), 500

@scanner_bp.route('/scanner/history')
@login_required
def scan_history():
    """Returns recent scan history for the current authenticated user."""
    scans = ScanRecord.query.filter_by(user_id=current_user.id).order_by(ScanRecord.created_at.desc()).limit(20).all()
    return jsonify({
        'success': True,
        'scans': [s.to_dict() for s in scans]
    })

@scanner_bp.route('/scanner/barcode', methods=['POST'])
@login_required
def process_barcode():
    """Processes decoded barcode/QR data from camera or scanner."""
    data = request.get_json(silent=True) or request.form
    barcode_val = data.get('barcode', '').strip()
    if not barcode_val:
        return jsonify({'success': False, 'error': 'No barcode data provided'}), 400
        
    parsed = BarcodeService.parse_code(barcode_val)
    
    try:
        scan = ScanRecord(
            user_id=current_user.id,
            scan_type=parsed.get('format', 'BARCODE'),
            barcode_data=barcode_val,
            confidence_score=parsed.get('confidence', 85),
            raw_text=json.dumps(parsed),
            extracted_json=json.dumps(parsed),
            verification_status='PENDING_VERIFICATION'
        )
        db.session.add(scan)
        db.session.commit()
    except Exception:
        db.session.rollback()
        
    return jsonify({
        'success': True,
        'source': 'BARCODE_SCANNER',
        'format': parsed.get('format'),
        'confidence': parsed.get('confidence', 85),
        'extracted_data': {
            'batch_number': parsed.get('batch_number', ''),
            'expiry_date': parsed.get('expiry_date', ''),
            'gtin': parsed.get('gtin', '')
        },
        'needs_verification': True,
        'message': f"Barcode ({parsed.get('format')}) scanned with {parsed.get('confidence')}% confidence. Please verify details."
    })

@scanner_bp.route('/scanner/debug/<int:scan_id>')
@login_required
def get_scan_debug(scan_id: int):
    """Developer debug view providing end-to-end pipeline traces."""
    scan = ScanRecord.query.filter_by(id=scan_id, user_id=current_user.id).first_or_404()
    
    stages = []
    if scan.pipeline_debug:
        try:
            stages = json.loads(scan.pipeline_debug)
        except Exception:
            stages = []

    evidences = [ev.to_dict() for ev in scan.evidence_records.all()]

    return jsonify({
        'success': True,
        'scan_id': scan.id,
        'ocr_provider': scan.ocr_provider,
        'confidence_score': scan.confidence_score,
        'quality_notes': scan.quality_notes,
        'stages': stages,
        'field_evidence': evidences,
        'raw_ocr_text': scan.raw_ocr_text or ''
    })

@scanner_bp.route('/scanner/evidence/<int:scan_id>')
@login_required
def get_scan_evidence(scan_id: int):
    """Returns field evidence records with bounding boxes for visual verification."""
    scan = ScanRecord.query.filter_by(id=scan_id, user_id=current_user.id).first_or_404()
    evidences = [ev.to_dict() for ev in scan.evidence_records.all()]
    return jsonify({
        'success': True,
        'scan_id': scan.id,
        'image_path': scan.image_path,
        'field_evidence': evidences
    })
