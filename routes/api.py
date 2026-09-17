from datetime import datetime
from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from database import db
from models.medicine import Medicine
from models.notification import Notification
from services.expiry_service import ExpiryService
from services.notification_service import NotificationService

api_bp = Blueprint('api', __name__, url_prefix='/api')

@api_bp.route('/dashboard', methods=['GET'])
@login_required
def get_dashboard():
    summary = ExpiryService.get_dashboard_summary(current_user.id)
    return jsonify({'success': True, 'data': summary})

@api_bp.route('/medicines', methods=['GET'])
@login_required
def list_medicines():
    search = request.args.get('q', '').strip()
    query = Medicine.query.filter_by(user_id=current_user.id)
    if search:
        query = query.filter(Medicine.name.ilike(f'%{search}%'))
    meds = query.order_by(Medicine.expiry_date.asc()).all()
    return jsonify({
        'success': True,
        'count': len(meds),
        'data': [m.to_dict() for m in meds]
    })

@api_bp.route('/medicines/<int:medicine_id>', methods=['GET'])
@login_required
def get_medicine(medicine_id: int):
    med = Medicine.query.filter_by(id=medicine_id, user_id=current_user.id).first()
    if not med:
        return jsonify({'success': False, 'error': 'Medicine not found.'}), 404
    return jsonify({'success': True, 'data': med.to_dict()})

@api_bp.route('/medicines', methods=['POST'])
@login_required
def create_medicine():
    data = request.get_json() or {}
    name = data.get('name', '').strip()
    exp_str = data.get('expiry_date', '').strip()
    
    if not name or not exp_str:
        return jsonify({'success': False, 'error': 'Name and expiry_date (YYYY-MM-DD) are required.'}), 400
        
    try:
        expiry_date = datetime.strptime(exp_str, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'success': False, 'error': 'Invalid expiry_date format. Use YYYY-MM-DD.'}), 400
        
    mfg_date = None
    if data.get('manufacturing_date'):
        try:
            mfg_date = datetime.strptime(data['manufacturing_date'], '%Y-%m-%d').date()
        except ValueError:
            pass
            
    medicine = Medicine(
        user_id=current_user.id,
        family_member_id=data.get('family_member_id'),
        name=name,
        generic_name=data.get('generic_name', ''),
        brand_name=data.get('brand_name', ''),
        manufacturer=data.get('manufacturer', ''),
        category=data.get('category', 'tablet'),
        dosage=data.get('dosage', ''),
        form=data.get('form', 'Strip'),
        quantity=int(data.get('quantity', 1)),
        minimum_stock=int(data.get('minimum_stock', 5)),
        batch_number=data.get('batch_number', ''),
        manufacturing_date=mfg_date,
        expiry_date=expiry_date,
        storage_condition=data.get('storage_condition', 'Store in a cool, dry place'),
        prescription_required=bool(data.get('prescription_required', False)),
        notes=data.get('notes', '')
    )
    
    db.session.add(medicine)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': 'Medicine created successfully.',
        'data': medicine.to_dict()
    }), 201

@api_bp.route('/medicines/<int:medicine_id>', methods=['DELETE'])
@login_required
def delete_medicine(medicine_id: int):
    med = Medicine.query.filter_by(id=medicine_id, user_id=current_user.id).first()
    if not med:
        return jsonify({'success': False, 'error': 'Medicine not found.'}), 404
    db.session.delete(med)
    db.session.commit()
    return jsonify({'success': True, 'message': 'Medicine deleted.'})

@api_bp.route('/notifications', methods=['GET'])
@login_required
def list_notifications():
    notifs = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).all()
    return jsonify({
        'success': True,
        'unread_count': NotificationService.get_unread_count(current_user.id),
        'data': [n.to_dict() for n in notifs]
    })


@api_bp.route('/scanner/analyze', methods=['POST'])
def analyze_medicine_image():
    """
    Dedicated API endpoint for pharmaceutical packaging text detection and semantic extraction (Section 51).
    Accepts multipart/form-data with 'image' file, or base64 'camera_data' / 'pasted_data'.
    Returns structured JSON according to Section 24 schema without exposing any internal credentials.
    """
    import os
    import uuid
    import base64
    import json
    from werkzeug.utils import secure_filename
    from flask import current_app
    from services.scan_orchestrator import ScanOrchestrator
    from services.image_preprocessing_service import ImagePreprocessingService
    from services.security_service import SecurityService
    from models.scan import ScanRecord
    from models.field_evidence import MedicineFieldEvidence

    # 1. Rate limiting
    client_ip = request.remote_addr or '127.0.0.1'
    if not SecurityService.check_rate_limit(f"api_scan_{client_ip}", limit=30, window_seconds=60):
        return jsonify({
            'success': False,
            'error': 'Scan API rate limit exceeded. Please wait before submitting another request.'
        }), 429

    upload_dir = current_app.config.get('UPLOAD_FOLDER', '/tmp')
    os.makedirs(upload_dir, exist_ok=True)

    saved_image_path = None
    barcode_hint = request.form.get('barcode_hint')
    rotation_angle = int(request.form.get('rotation', 0) or 0)

    # 2. Extract image from files, forms, or json
    if 'image' in request.files and request.files['image'].filename:
        file = request.files['image']
        safe_name = secure_filename(file.filename)
        ext = os.path.splitext(safe_name)[1].lower() or '.jpg'
        saved_image_path = os.path.join(upload_dir, f"api_scan_{uuid.uuid4().hex}{ext}")
        file.save(saved_image_path)
    elif request.form.get('camera_data') or request.form.get('pasted_data'):
        data_url = request.form.get('camera_data') or request.form.get('pasted_data')
        try:
            _, encoded = data_url.split(',', 1)
            raw_bytes = base64.b64decode(encoded)
            saved_image_path = os.path.join(upload_dir, f"api_scan_{uuid.uuid4().hex}.jpg")
            with open(saved_image_path, 'wb') as f:
                f.write(raw_bytes)
        except Exception as e:
            return jsonify({'success': False, 'error': f'Failed to decode base64 image data: {e}'}), 400
    elif request.is_json and request.get_json().get('image_data'):
        data_url = request.get_json()['image_data']
        try:
            _, encoded = data_url.split(',', 1)
            raw_bytes = base64.b64decode(encoded)
            saved_image_path = os.path.join(upload_dir, f"api_scan_{uuid.uuid4().hex}.jpg")
            with open(saved_image_path, 'wb') as f:
                f.write(raw_bytes)
        except Exception as e:
            return jsonify({'success': False, 'error': f'Failed to decode base64 image data: {e}'}), 400
    elif request.data and request.content_type and request.content_type.startswith('image/'):
        ext = '.png' if 'png' in request.content_type else '.jpg'
        saved_image_path = os.path.join(upload_dir, f"api_scan_{uuid.uuid4().hex}{ext}")
        with open(saved_image_path, 'wb') as f:
            f.write(request.data)

    if not saved_image_path or not os.path.exists(saved_image_path):
        return jsonify({
            'success': False,
            'error': 'No image provided. Please supply multipart/form-data image or base64 image_data.'
        }), 400

    # 3. Validation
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

    # 4. Orchestrate pipeline
    provider = current_app.config.get('OCR_PROVIDER', 'google')
    gv_key = current_app.config.get('GOOGLE_VISION_API_KEY', '')
    gemini_key = current_app.config.get('GEMINI_API_KEY', '')

    scan_res = ScanOrchestrator.run_medicine_scan(
        image_input=saved_image_path,
        provider_name=provider,
        api_key=gemini_key,
        google_vision_key=gv_key,
        gemini_api_key=gemini_key,
        barcode_hint=barcode_hint,
        rotation_angle=rotation_angle,
        debug_mode=False
    )

    if not scan_res.get('success'):
        return jsonify(scan_res), 400

    # 5. Persist record if user is authenticated
    scan_id = uuid.uuid4().hex[:8]
    if current_user and current_user.is_authenticated:
        try:
            scan = ScanRecord(
                user_id=current_user.id,
                scan_session_id=str(uuid.uuid4()),
                ocr_provider=scan_res.get('provider', provider),
                scan_type='API_SCAN',
                confidence_score=scan_res.get('confidence', 80),
                raw_text=json.dumps(scan_res.get('medicine', {})),
                raw_ocr_text='',
                extracted_json=json.dumps(scan_res.get('medicine', {})),
                quality_notes=scan_res.get('quality_report', {}).get('advisory', ''),
                pipeline_debug=json.dumps(scan_res.get('stages', [])),
                verification_status='PENDING_VERIFICATION'
            )
            db.session.add(scan)
            db.session.flush()
            scan_id = str(scan.id)

            for f_name, ev_data in scan_res.get('evidence', {}).items():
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
            print(f"[API] Failed to persist scan record: {e}")

    # 6. Build response strictly according to Section 24 and Section 51
    return jsonify({
        'success': True,
        'scan_id': scan_id,
        'medicine': scan_res.get('medicine', {}),
        'evidence': scan_res.get('evidence', {}),
        'confidence': scan_res.get('confidence_details', {'overall': scan_res.get('confidence', 0)}),
        'verification': scan_res.get('verification', {'required': True, 'fields_needing_review': []}),
        'verification_required': True,
        'quality_report': scan_res.get('quality_report', {}),
        'stages': scan_res.get('stages', []),
        'message': scan_res.get('message', 'Packaging processed successfully')
    })
