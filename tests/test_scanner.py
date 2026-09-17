import os
import io
import pytest
from datetime import date, timedelta
from PIL import Image
from database import db
from models.user import User
from models.medicine import Medicine
from models.scan import ScanRecord
from unittest.mock import patch
from services.image_preprocessor import ImagePreprocessor
from services.ocr_service import OCRService
from services.security_service import SecurityService
from services.ocr.base import OCRResult, TextRegion, BoundingBox
from services.ocr.google_vision import GoogleVisionOCR

def create_dummy_image(width=400, height=400, color=(100, 150, 200), fmt='JPEG'):
    """Helper to generate an in-memory image for test uploads."""
    img = Image.new('RGB', (width, height), color=color)
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    buf.seek(0)
    return buf

def test_image_preprocessor_validation():
    """Verifies that ImagePreprocessor validates dimensions, format, and corruption correctly."""
    # 1. Valid 400x400 JPEG
    buf = create_dummy_image(400, 400, fmt='JPEG')
    temp_path = '/tmp/test_valid_med.jpg'
    with open(temp_path, 'wb') as f:
        f.write(buf.read())

    res = ImagePreprocessor.validate_image_file(temp_path, min_dimension=300)
    assert res['valid'] is True
    assert res['dimensions'] == (400, 400)
    assert res['format'] == 'JPEG'

    # 2. Too small image (200x200 < 300x300)
    small_buf = create_dummy_image(200, 200, fmt='JPEG')
    small_path = '/tmp/test_small_med.jpg'
    with open(small_path, 'wb') as f:
        f.write(small_buf.read())

    res_small = ImagePreprocessor.validate_image_file(small_path, min_dimension=300)
    assert res_small['valid'] is False
    assert 'too small' in res_small['error'].lower()

    # 3. Corrupted image
    corrupt_path = '/tmp/test_corrupt_med.jpg'
    with open(corrupt_path, 'wb') as f:
        f.write(b"NOT_A_VALID_IMAGE_FILE_HEADER_GARBAGE_DATA")

    res_corrupt = ImagePreprocessor.validate_image_file(corrupt_path, min_dimension=300)
    assert res_corrupt['valid'] is False
    assert 'corrupted' in res_corrupt['error'].lower()

    # Cleanup temp files
    for p in (temp_path, small_path, corrupt_path):
        if os.path.exists(p):
            os.remove(p)

def test_image_preprocessing_pipeline():
    """Verifies non-destructive image preprocessing (EXIF, bounded scaling, contrast)."""
    # Create large image 2400x1600
    large_buf = create_dummy_image(2400, 1600, fmt='JPEG')
    in_path = '/tmp/test_large_in.jpg'
    out_path = '/tmp/test_large_out.jpg'
    with open(in_path, 'wb') as f:
        f.write(large_buf.read())

    proc_path, quality = ImagePreprocessor.preprocess_medicine_image(in_path, out_path, max_dimension=1920)
    assert os.path.exists(proc_path)
    assert 'avg_brightness' in quality

    # Verify scaled down to max 1920
    with Image.open(proc_path) as out_img:
        w, h = out_img.size
        assert w == 1920
        assert h == 1280

    for p in (in_path, out_path):
        if os.path.exists(p):
            os.remove(p)

def mock_simulated_ocr_result(*args, **kwargs):
    return OCRResult(
        full_text="Paracetamol 500 mg Tablets IP\nBatch: B123\nEXP: 12/2026",
        provider_name="google",
        text_regions=[
            TextRegion(text="Paracetamol", confidence=0.95, bounding_box=BoundingBox(0.1, 0.1, 0.3, 0.08)),
            TextRegion(text="500", confidence=0.95, bounding_box=BoundingBox(0.42, 0.1, 0.1, 0.08)),
            TextRegion(text="mg", confidence=0.95, bounding_box=BoundingBox(0.53, 0.1, 0.08, 0.08)),
            TextRegion(text="Tablets", confidence=0.95, bounding_box=BoundingBox(0.1, 0.2, 0.2, 0.08)),
            TextRegion(text="IP", confidence=0.90, bounding_box=BoundingBox(0.32, 0.2, 0.08, 0.08)),
        ]
    )


def test_scanner_process_endpoint_valid_upload(auth_client):
    """Verifies POST /scanner/process handles multipart upload and returns confidence and extraction."""
    buf = create_dummy_image(500, 500, fmt='JPEG')
    data = {
        'image': (buf, 'paracetamol_500.jpg', 'image/jpeg')
    }
    with patch.object(GoogleVisionOCR, 'extract_text_regions', side_effect=mock_simulated_ocr_result):
        resp = auth_client.post('/scanner/process', data=data, content_type='multipart/form-data')
    assert resp.status_code == 200
    result = resp.get_json()
    assert result['success'] is True
    assert 'scan_id' in result
    assert 'extracted_data' in result
    assert result['confidence'] > 0
    assert 'field_confidences' in result
    assert result['needs_verification'] is True

def test_scanner_process_oversized_rejection(app, auth_client):
    """Verifies that oversized images (> 10 MB limit) are rejected."""
    # Fake large file by setting max_size small in config during test
    temp_buf = create_dummy_image(400, 400, fmt='JPEG')
    app.config['MAX_CONTENT_LENGTH'] = 500  # 500 bytes to trigger size limit
    data = {
        'image': (temp_buf, 'huge.jpg', 'image/jpeg')
    }
    resp = auth_client.post('/scanner/process', data=data, content_type='multipart/form-data')
    assert resp.status_code in (400, 413)

    # Restore default
    app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024

def test_scanner_process_rate_limiting(auth_client):
    """Verifies rate limiting triggers on rapid repeat scan requests."""
    buf = create_dummy_image(400, 400, fmt='JPEG')
    # Pre-exhaust the rate limit key
    key = "scanner_127.0.0.1"
    for _ in range(20):
        SecurityService.check_rate_limit(key, limit=20, window_seconds=60)

    # 21st attempt should be throttled
    data = {'image': (buf, 'rapid.jpg', 'image/jpeg')}
    resp = auth_client.post('/scanner/process', data=data, content_type='multipart/form-data')
    assert resp.status_code == 429
    assert 'rate limit' in resp.get_json()['error'].lower()
    # Reset rate limit key so subsequent tests are not blocked
    SecurityService.reset_rate_limits(key)

def test_scanner_confirm_creates_passport_and_timeline(app, auth_client, test_user):
    """Verifies that confirming scan creates Medicine, Batch, Timeline, and links to Passport."""
    confirm_data = {
        'name': 'Dolo 650 Scanner Test',
        'generic_name': 'Paracetamol',
        'manufacturer': 'Micro Labs Ltd',
        'category': 'tablet',
        'dosage': '650mg',
        'form': 'Strip',
        'batch_number': 'BATCH-SCAN-01',
        'expiry_date': '2027-06-30',
        'quantity': 15,
        'minimum_stock': 5,
        'storage_condition': 'Store in a cool dry place'
    }

    resp = auth_client.post('/scanner/confirm', json=confirm_data)
    assert resp.status_code == 200
    res = resp.get_json()
    assert res['success'] is True
    assert 'medicine_id' in res
    assert 'passport_url' in res
    assert f"/medicines/{res['medicine_id']}/passport" in res['passport_url']

    with app.app_context():
        med = Medicine.query.filter_by(name='Dolo 650 Scanner Test', user_id=test_user.id).first()
        assert med is not None
        assert med.batch_number == 'BATCH-SCAN-01'
        assert med.batches.count() == 1
        assert med.timeline_events.count() == 1
        assert med.timeline_events.first().action == 'VERIFIED_OCR'

def test_scan_history_user_isolation(app, auth_client, test_user):
    """Verifies that scan records are strictly scoped to the authenticated user."""
    with app.app_context():
        other_user = User(username='other_scanner_user', email='other@scan.com')
        other_user.set_password('Secret123')
        db.session.add(other_user)
        db.session.commit()

        # Create scan for other user
        other_scan = ScanRecord(
            user_id=other_user.id,
            scan_type='CAMERA',
            confidence_score=90,
            verification_status='VERIFIED'
        )
        # Create scan for test_user
        my_scan = ScanRecord(
            user_id=test_user.id,
            scan_type='DRAG_AND_DROP_OR_BROWSE',
            confidence_score=85,
            verification_status='PENDING_VERIFICATION'
        )
        db.session.add_all([other_scan, my_scan])
        db.session.commit()

    resp = auth_client.get('/scanner/history')
    assert resp.status_code == 200
    scans = resp.get_json()['scans']
    assert len(scans) >= 1
    assert all(s['user_id'] == test_user.id for s in scans)

def test_field_evidence_persistence_and_debug_endpoints(app, auth_client, test_user):
    """Verifies that scanning saves MedicineFieldEvidence records and debug view returns pipeline stages."""
    buf = create_dummy_image(450, 450, fmt='JPEG')
    data = {
        'image': (buf, 'amoxicillin_500mg.jpg', 'image/jpeg')
    }
    with patch.object(GoogleVisionOCR, 'extract_text_regions', side_effect=mock_simulated_ocr_result):
        resp = auth_client.post('/scanner/process', data=data, content_type='multipart/form-data')
    assert resp.status_code == 200
    res_json = resp.get_json()
    assert res_json['success'] is True
    scan_id = res_json['scan_id']
    assert scan_id is not None

    # Verify evidence records exist in DB
    with app.app_context():
        scan = ScanRecord.query.get(scan_id)
        assert scan is not None
        assert scan.user_id == test_user.id
        evidences = scan.evidence_records.all()
        assert len(evidences) >= 1

    # Verify debug endpoint
    debug_resp = auth_client.get(f"/scanner/debug/{scan_id}")
    assert debug_resp.status_code == 200
    debug_data = debug_resp.get_json()
    assert debug_data['success'] is True
    assert debug_data['scan_id'] == scan_id
    assert 'stages' in debug_data
    assert len(debug_data['stages']) >= 1

    # Verify evidence endpoint
    evidence_resp = auth_client.get(f"/scanner/evidence/{scan_id}")
    assert evidence_resp.status_code == 200
    ev_data = evidence_resp.get_json()
    assert ev_data['success'] is True
    assert len(ev_data['field_evidence']) >= 1
