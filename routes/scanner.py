import os
import re
import uuid
import base64
from flask import Blueprint, render_template, request, jsonify, current_app
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from services.ocr_service import OCRService
from models.family import FamilyMember

scanner_bp = Blueprint('scanner', __name__)

@scanner_bp.route('/scanner')
@login_required
def index():
    family_members = FamilyMember.query.filter_by(user_id=current_user.id).all()
    categories = ['tablet', 'capsule', 'syrup', 'injection', 'cream', 'drops', 'inhaler', 'ointment', 'gel', 'powder', 'other']
    return render_template('scanner/index.html', family_members=family_members, categories=categories)

@scanner_bp.route('/scanner/process', methods=['POST'])
@login_required
def process_scan():
    """Processes either camera base64 snapshot or uploaded file and extracts medicine fields."""
    upload_dir = current_app.config['UPLOAD_FOLDER']
    os.makedirs(upload_dir, exist_ok=True)
    
    saved_image_path = None
    web_image_path = None
    
    # Check 1: File upload
    if 'image' in request.files and request.files['image'].filename:
        file = request.files['image']
        safe_name = secure_filename(file.filename)
        filename = f"scan_{uuid.uuid4().hex}_{safe_name}"
        saved_image_path = os.path.join(upload_dir, filename)
        file.save(saved_image_path)
        web_image_path = f"uploads/medicines/{filename}"
        
    # Check 2: Camera Base64 dataURL
    elif 'camera_data' in request.form and request.form['camera_data']:
        data_url = request.form['camera_data']
        # format: data:image/jpeg;base64,...
        header, encoded = data_url.split(',', 1)
        image_bytes = base64.b64decode(encoded)
        filename = f"cam_{uuid.uuid4().hex}.jpg"
        saved_image_path = os.path.join(upload_dir, filename)
        with open(saved_image_path, 'wb') as f:
            f.write(image_bytes)
        web_image_path = f"uploads/medicines/{filename}"
        
    if not saved_image_path or not os.path.exists(saved_image_path):
        return jsonify({
            'success': False,
            'error': 'No valid image provided via camera snapshot or file upload.'
        }), 400
        
    api_key = current_app.config.get('GEMINI_API_KEY', '')
    ocr_result = OCRService.extract_medicine_info(saved_image_path, api_key=api_key)
    
    # Record in ScanRecord model
    from models.scan import ScanRecord
    from database import db
    try:
        scan = ScanRecord(
            user_id=current_user.id,
            scan_type='OCR',
            confidence_score=ocr_result.get('confidence', 75),
            image_path=web_image_path,
            verification_status='PENDING_VERIFICATION'
        )
        db.session.add(scan)
        db.session.commit()
    except Exception:
        db.session.rollback()
    
    # Attach image path so the user confirmation form can persist it
    ocr_result['image_path'] = web_image_path
    
    return jsonify(ocr_result)

@scanner_bp.route('/scanner/barcode', methods=['POST'])
@login_required
def process_barcode():
    """Processes decoded barcode/QR data from camera."""
    from services.barcode_service import BarcodeService
    from models.scan import ScanRecord
    from database import db
    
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
            confidence_score=parsed.get('confidence', 80),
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
        'confidence': parsed.get('confidence', 80),
        'extracted_data': {
            'batch_number': parsed.get('batch_number', ''),
            'expiry_date': parsed.get('expiry_date', ''),
            'gtin': parsed.get('gtin', '')
        },
        'needs_verification': True,
        'message': f"Barcode ({parsed.get('format')}) scanned with {parsed.get('confidence')}% confidence. Please verify details."
    })
