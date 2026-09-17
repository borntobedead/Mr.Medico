"""
tests/test_filename_rejection.py
---------------------------------
Comprehensive regression test suite enforcing:
"UPLOADED FILE NAME != MEDICINE INFORMATION"

Guarantees:
1. Filenames, UUIDs, timestamps, and upload tags are never accepted as medicine fields.
2. Legitimate medicines with numbers (Dolo 650, Crocin 500, Vitamin B12, etc.) are protected.
3. Zero confidence is awarded to technical identifiers.
4. Knowledge lookup rejects technical identifiers without database searches.
5. Scanner and Medicines endpoints reject persisting technical filenames to the database.
6. Retroactive audit script accurately identifies and sanitizes contaminated records.
"""

import io
import json
from datetime import date
import pytest
from PIL import Image
from database import db
from models.medicine import Medicine
from models.scan import ScanRecord
from models.field_evidence import MedicineFieldEvidence
from services.ocr.base import (
    TechnicalFileMetadata, ScanInput, MedicineExtractionResult,
    FieldEvidence, assert_medical_field_provenance
)
from services.medicine_field_validator import MedicineFieldValidator
from services.scan_orchestrator import ScanOrchestrator
from services.knowledge_service import KnowledgeService
from scripts.validate_medicine_records import audit_medicine_records


# Filename patterns required by specification plus alphanumeric, URL, and clipboard variants
SUSPICIOUS_FILENAMES = [
    "pasted_1789662323079.png",
    "pasted_123456.png",
    "pasted_XXXXXXXX",
    "pasted_XXXXXXXX.png",
    "pasted_abc123",
    "pasted",
    "IMG_20260917_203011.jpg",
    "DSC_1001.jpg",
    "Screenshot_2026.png",
    "blob_938493.png",
    "upload_123.png",
    "upload_bar",
    "medicine_photo.jpg",
    "photo.png",
    # Additional common upload patterns
    "pasted_1789662323079",
    "clipboard_foo",
    "clipboard_123.png",
    "clipboard",
    "IMG_0001",
    "DSC00123.jpeg",
    "screenshot 2026-09-17",
    "blob:http://localhost/550e8400-e29b-41d4-a716-446655440000",
    "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcR_abc",
    "1789662323079",
    "550e8400-e29b-41d4-a716-446655440000",
    "scan_20260917_123456.webp",
]

LEGITIMATE_MEDICINES = [
    "Dolo 650",
    "Crocin 500",
    "Vitamin B12",
    "Augmentin 625 Duo",
    "Telma 40",
    "Azithral 500",
    "Amoxicillin 250mg",
    "Calpol 250",
    "Glycomet 500 SR",
    "Metformin 500mg",
    "Paracetamol 650",
    "Cetirizine 10mg",
]


def create_dummy_image(width=400, height=400, color=(255, 255, 255)):
    """Creates a blank in-memory image for test uploads."""
    img = Image.new('RGB', (width, height), color=color)
    buf = io.BytesIO()
    img.save(buf, format='JPEG')
    buf.seek(0)
    return buf


class TestFilenameRejection:

    @pytest.mark.parametrize("filename", SUSPICIOUS_FILENAMES)
    def test_validator_detects_all_suspicious_filenames(self, filename):
        """Verify that every filename pattern is flagged as a technical identifier."""
        assert MedicineFieldValidator.is_technical_identifier(filename) is True

    @pytest.mark.parametrize("filename", SUSPICIOUS_FILENAMES)
    def test_validator_rejects_filename_from_all_fields(self, filename):
        """Verify that validation functions return None for filename inputs."""
        assert MedicineFieldValidator.validate_medicine_name(filename) is None
        assert MedicineFieldValidator.validate_brand_name(filename) is None
        assert MedicineFieldValidator.validate_generic_name(filename) is None
        assert MedicineFieldValidator.validate_batch_number(filename) is None
        assert MedicineFieldValidator.validate_manufacturer(filename) is None

    @pytest.mark.parametrize("med_name", LEGITIMATE_MEDICINES)
    def test_validator_protects_legitimate_medicines_with_numbers(self, med_name):
        """Verify that real medicines with dosages/numbers are NEVER falsely rejected."""
        assert MedicineFieldValidator.is_technical_identifier(med_name) is False
        validated = MedicineFieldValidator.validate_medicine_name(med_name)
        assert validated is not None
        assert validated == med_name

    def test_sanitize_extraction_dict_cleans_polluted_payload(self):
        """Verify dictionary sanitization wipes technical fields and zero-floors invalid values."""
        polluted = {
            'name': 'pasted_1789662323079',
            'brand_name': 'pasted_1789662323079.png',
            'generic_name': 'Paracetamol',
            'batch_number': 'IMG_20260917_203011.jpg',
            'manufacturer': 'DSC_1001',
            'category': 'tablet',
            'dosage': '500mg'
        }
        cleaned = MedicineFieldValidator.sanitize_extraction_dict(polluted)
        assert cleaned['name'] is None
        assert cleaned['brand_name'] is None
        assert cleaned['generic_name'] == 'Paracetamol'
        assert cleaned['batch_number'] is None
        assert cleaned['manufacturer'] is None
        assert cleaned['dosage'] == '500mg'

    def test_scan_orchestrator_never_extracts_filename_as_medicine_name(self, tmp_path):
        """Verify ScanOrchestrator produces None for name/brand on blank images without OCR text."""
        # Create a test image with suspicious filename
        img_path = str(tmp_path / "pasted_1789662323079.png")
        Image.new('RGB', (400, 400), color=(255, 255, 255)).save(img_path)

        result = ScanOrchestrator.run_medicine_scan(image_input=img_path)

        extracted = result['extracted_data']
        assert extracted.get('name') is None
        assert extracted.get('brand_name') is None
        assert extracted.get('batch_number') is None
        assert "pasted_1789662323079" not in str(extracted.values())

        # Confidence for unread fields must be 0
        confidences = result.get('field_confidences', {})
        assert confidences.get('name', 0) == 0
        assert confidences.get('brand_name', 0) == 0

        # File metadata holds the filename strictly for display/audit
        file_meta = result.get('file_metadata', {})
        assert file_meta.get('filename') == "pasted_1789662323079.png" or file_meta.get('original_filename') == "pasted_1789662323079.png"

    def test_knowledge_service_rejects_filename_candidates(self, app):
        """Verify KnowledgeService returns [] on filenames without executing DB lookups."""
        with app.app_context():
            for fn in ["pasted_1789662323079", "IMG_20260917_203011", "Screenshot_2026"]:
                candidates = KnowledgeService.find_candidates_from_scan({'medicine_name': fn})
                assert candidates == []
                candidates_brand = KnowledgeService.find_candidates_from_scan({'brand_name': fn})
                assert candidates_brand == []

    def test_scanner_confirm_endpoint_blocks_technical_filename(self, auth_client):
        """Verify POST /scanner/confirm returns 400 when attempting to save filename as medicine name."""
        payload = {
            'name': 'pasted_1789662323079',
            'brand_name': 'pasted_1789662323079',
            'expiry_date': '2027-12-31',
            'quantity': 10
        }
        resp = auth_client.post('/scanner/confirm', json=payload)
        assert resp.status_code == 400
        data = resp.get_json()
        assert data['success'] is False
        assert "not a valid medicine name" in data['error'].lower()

    def test_scanner_confirm_endpoint_accepts_valid_medicine(self, auth_client, app):
        """Verify POST /scanner/confirm succeeds for valid medicine names with numbers."""
        payload = {
            'name': 'Dolo 650',
            'generic_name': 'Paracetamol',
            'brand_name': 'Dolo',
            'manufacturer': 'Micro Labs',
            'dosage': '650mg',
            'batch_number': 'DL650-2026',
            'expiry_date': '2027-12-31',
            'quantity': 15
        }
        resp = auth_client.post('/scanner/confirm', json=payload)
        assert resp.status_code == 200
        data = resp.get_json()
        assert data['success'] is True

        with app.app_context():
            med = Medicine.query.filter_by(name='Dolo 650').first()
            assert med is not None
            assert med.dosage == '650mg'
            assert med.batch_number == 'DL650-2026'

    def test_medicines_add_endpoint_blocks_technical_filename(self, auth_client, app):
        """Verify POST /medicines/add rejects filename as medicine name."""
        payload = {
            'name': 'IMG_20260917_203011.jpg',
            'expiry_date': '2027-12-31',
            'quantity': 10
        }
        resp = auth_client.post('/medicines/add', data=payload, follow_redirects=True)
        # Should flash error and stay on form or return 400
        assert resp.status_code == 400 or b"not a valid medicine name" in resp.data.lower()

        with app.app_context():
            med = Medicine.query.filter_by(name='IMG_20260917_203011.jpg').first()
            assert med is None

    @pytest.mark.parametrize("invalid_source", [
        'filename', 'file_metadata', 'upload_id', 'temp_path', 'request_id', 'synthetic', 'url', 'clipboard_url'
    ])
    def test_assert_medical_field_provenance_rejects_invalid_sources(self, invalid_source):
        """Verify that assert_medical_field_provenance raises ValueError for technical/filename sources."""
        with pytest.raises(ValueError) as excinfo:
            assert_medical_field_provenance(invalid_source)
        assert "Uploaded filenames" in str(excinfo.value) or "Invalid medical field provenance" in str(excinfo.value)

        # Also test with a FieldEvidence object
        fe = FieldEvidence(field_name='medicine_name', value='Dolo 650', source=invalid_source)
        with pytest.raises(ValueError):
            assert_medical_field_provenance(fe)

    @pytest.mark.parametrize("valid_source", [
        'ocr', 'vision', 'barcode', 'rules', 'user', 'trusted_database'
    ])
    def test_assert_medical_field_provenance_accepts_valid_sources(self, valid_source):
        """Verify that assert_medical_field_provenance permits genuine OCR and clinical sources."""
        assert assert_medical_field_provenance(valid_source) is True
        fe = FieldEvidence(field_name='medicine_name', value='Dolo 650', source=valid_source)
        assert assert_medical_field_provenance(fe) is True

    def test_sanitize_medicine_extraction_result_cleans_fields_and_provenance(self):
        """Verify sanitize_medicine_extraction_result resets technical identifiers and bad provenance."""
        result = MedicineExtractionResult(
            medicine_name=FieldEvidence(field_name='medicine_name', value='pasted_XXXXXXXX', source='ocr', confidence=0.85),
            brand_name=FieldEvidence(field_name='brand_name', value='Dolo 650', source='filename', confidence=0.90),
            generic_name=FieldEvidence(field_name='generic_name', value='Paracetamol', source='ocr', confidence=0.95),
            batch_number=FieldEvidence(field_name='batch_number', value='https://example.com/pack.png', source='vision', confidence=0.8)
        )

        sanitized = MedicineFieldValidator.sanitize_medicine_extraction_result(result)
        assert sanitized.medicine_name.value is None
        assert sanitized.medicine_name.status == 'NOT_READABLE'
        assert sanitized.medicine_name.confidence == 0.0

        assert sanitized.brand_name.value is None
        assert sanitized.brand_name.status == 'NOT_READABLE'

        assert sanitized.generic_name.value == 'Paracetamol'
        assert sanitized.generic_name.confidence == 0.95

        assert sanitized.batch_number.value is None
        assert sanitized.batch_number.status == 'NOT_READABLE'

        assert 'medicine_name' in sanitized.fields_needing_review
        assert 'brand_name' in sanitized.fields_needing_review

    def test_to_structured_dict_sanitizes_technical_identifiers(self):
        """Verify to_structured_dict will never return technical identifiers even without pre-sanitization."""
        result = MedicineExtractionResult(
            medicine_name=FieldEvidence(field_name='medicine_name', value='pasted_1789662323079', source='ocr', confidence=0.99),
            brand_name=FieldEvidence(field_name='brand_name', value='pasted_XXXXXXXX', source='ocr', confidence=0.88),
            generic_name=FieldEvidence(field_name='generic_name', value='Amoxicillin', source='ocr', confidence=0.92)
        )

        structured = result.to_structured_dict()
        assert structured['medicine']['medicine_name'] is None
        assert structured['medicine']['brand_name'] is None
        assert structured['medicine']['generic_name'] == 'Amoxicillin'

    def test_scan_input_with_technical_file_metadata(self):
        """Verify ScanOrchestrator accepts ScanInput and isolates TechnicalFileMetadata."""
        dummy_img = create_dummy_image()
        tech_meta = TechnicalFileMetadata(
            filename="pasted_XXXXXXXX.png",
            mime_type="image/png",
            file_size_bytes=1024,
            upload_source="CLIPBOARD_PASTE",
            timestamp_ms=1789662323079
        )
        scan_input = ScanInput(
            image_bytes=dummy_img.getvalue(),
            metadata=tech_meta
        )

        result = ScanOrchestrator.run_medicine_scan(image_input=scan_input)
        assert result['success'] is True
        assert result['medicine']['medicine_name'] is None
        assert result['file_metadata']['filename'] == "pasted_XXXXXXXX.png"
        assert result['file_metadata']['upload_source'] == "CLIPBOARD_PASTE"
        assert result['file_metadata']['timestamp_ms'] == 1789662323079

    def test_scanner_confirm_endpoint_blocks_invalid_provenance(self, auth_client):
        """Verify POST /scanner/confirm rejects payload when provenance indicates filename."""
        payload = {
            'name': 'Dolo 650',
            'expiry_date': '2027-12-31',
            'provenance': 'filename'
        }
        resp = auth_client.post('/scanner/confirm', json=payload)
        assert resp.status_code == 400
        data = resp.get_json()
        assert data['success'] is False
        assert "provenance" in data['error'].lower() or "filenames" in data['error'].lower()

    def test_retroactive_audit_script_identifies_and_fixes_records(self, app, test_user):
        """Verify scripts/validate_medicine_records.py flags and repairs contaminated records."""
        with app.app_context():
            # Inject contaminated Medicine record
            polluted_med = Medicine(
                user_id=test_user.id,
                name="pasted_1789662323079",
                brand_name="pasted_1789662323079.png",
                generic_name="Paracetamol",
                batch_number="IMG_9999.jpg",
                expiry_date=date(2027, 1, 1),
                quantity=10
            )
            # Inject contaminated ScanRecord
            polluted_scan = ScanRecord(
                user_id=test_user.id,
                scan_type="CLIPBOARD_PASTE",
                extracted_json=json.dumps({
                    'name': 'pasted_1789662323079',
                    'brand_name': 'pasted_1789662323079',
                    'generic_name': 'Paracetamol'
                })
            )
            # Inject contaminated Evidence
            db.session.add(polluted_med)
            db.session.add(polluted_scan)
            db.session.commit()

            polluted_ev = MedicineFieldEvidence(
                scan_id=polluted_scan.id,
                field_name='medicine_name',
                field_value='pasted_1789662323079',
                confidence=0.88
            )
            db.session.add(polluted_ev)
            db.session.commit()

            # Run audit in dry-run mode
            dry_stats = audit_medicine_records(fix_mode=False)
            assert dry_stats['medicines_suspicious_name'] >= 1
            assert dry_stats['medicines_filename_brand'] >= 1
            assert dry_stats['scan_records_suspicious'] >= 1
            assert dry_stats['evidence_suspicious'] >= 1
            assert dry_stats['medicines_fixed'] == 0

            # Run audit in fix mode
            fix_stats = audit_medicine_records(fix_mode=True)
            assert fix_stats['medicines_fixed'] >= 1
            assert fix_stats['scan_records_fixed'] >= 1
            assert fix_stats['evidence_fixed'] >= 1

            # Verify database state after fix
            db.session.refresh(polluted_med)
            db.session.refresh(polluted_scan)
            db.session.refresh(polluted_ev)

            assert polluted_med.name == "Unverified Medicine (Manual Name Required)"
            assert polluted_med.brand_name == ""
            assert polluted_med.batch_number == ""
            assert "pasted_1789662323079" in polluted_med.notes

            scan_extracted = json.loads(polluted_scan.extracted_json)
            assert scan_extracted['name'] is None
            assert scan_extracted['brand_name'] is None
            assert scan_extracted['generic_name'] == 'Paracetamol'

            assert polluted_ev.field_value is None
            assert polluted_ev.confidence == 0.0
