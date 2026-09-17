"""
Regression and verification test suite for Mr. Medico Advanced Recognition Engine.
Covers Sections 51, 53, 55, 56, 57, 58, 59, and 60 of the specification:
- Section 55: The exact problem (Brandless Paracetamol 500 mg Tablets -> zero brand hallucination)
- Section 56: Rotated text handling (0°, 90°, 180°, 270°)
- Section 57: Small & faint expiry text recovery, unreadable date safety
- Section 58: Multiple dates classification (MFG vs EXP, never swapped)
- Section 59: Multi-field semantic separation (Brand, Generic, Composition, Manufacturer)
- Section 60: False positives rejection (ISO, IP, USP, MRP, numbers, dates)
- Section 53: Scan session caching and deduplication
- Section 51: Dedicated POST /api/scanner/analyze endpoint and Section 24 JSON schema
"""

import io
import pytest
from PIL import Image, ImageDraw
from services.ocr.base import BoundingBox, TextRegion, ReconstructedLine, OCRResult
from services.pharma_dictionary import PharmaDictionary
from services.date_extraction_service import DateExtractionService
from services.image_preprocessing_service import ImagePreprocessingService
from services.medicine_extraction_service import MedicineExtractionService
from services.scan_orchestrator import ScanOrchestrator, ScanSessionCache
from services.security_service import SecurityService


def create_synthetic_test_image(text_lines=None, width=800, height=600):
    """Creates an RGB in-memory test image with synthetic packaging text."""
    img = Image.new('RGB', (width, height), color=(245, 245, 248))
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 40, width - 40, height - 40], outline=(180, 180, 190), width=3)
    if text_lines:
        for idx, line in enumerate(text_lines):
            draw.text((60, 60 + idx * 40), line, fill=(30, 30, 40))
    buf = io.BytesIO()
    img.save(buf, format='JPEG', quality=95)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Section 55: The Exact Problem (Brandless Generic + Strength)
# ---------------------------------------------------------------------------

def test_section_55_exact_problem_brandless_paracetamol():
    """
    SECTION 55: An image containing 'Paracetamol 500 mg Tablets' must produce:
    - generic_name = 'Paracetamol'
    - strength = '500 mg'
    - dosage_form = 'Tablet'
    - medicine_name = 'Paracetamol'
    - brand_name = None (strictly null, NEVER invented)
    """
    lines = [
        ReconstructedLine(
            text="Paracetamol 500 mg Tablets IP",
            bounding_box=BoundingBox(0.1, 0.15, 0.8, 0.12),
            avg_confidence=0.94
        )
    ]
    ocr_res = OCRResult(
        full_text="Paracetamol 500 mg Tablets IP",
        text_regions=[
            TextRegion("Paracetamol", BoundingBox(0.1, 0.15, 0.3, 0.12), 0.95),
            TextRegion("500", BoundingBox(0.42, 0.15, 0.1, 0.12), 0.95),
            TextRegion("mg", BoundingBox(0.53, 0.15, 0.08, 0.12), 0.95),
            TextRegion("Tablets", BoundingBox(0.62, 0.15, 0.15, 0.12), 0.95),
            TextRegion("IP", BoundingBox(0.78, 0.15, 0.08, 0.12), 0.95),
        ],
        provider_name="test"
    )

    result = MedicineExtractionService.extract_fields(
        image_bytes=b"",
        ocr_result=ocr_res,
        lines=lines,
        api_key=""
    )

    assert result.generic_name is not None
    assert result.generic_name.value == "Paracetamol"

    assert result.strength is not None
    assert "500 mg" in result.strength.value

    assert result.dosage_form is not None
    assert "Tablet" in result.dosage_form.value

    # CRITICAL: Brand name must NOT be hallucinated or invented
    assert result.brand_name is None

    # Medicine name falls back to generic name
    assert result.medicine_name is not None
    assert result.medicine_name.value == "Paracetamol"

    # Verify structured dictionary adheres to Section 24
    structured = result.to_structured_dict()
    assert structured['medicine']['generic_name'] == "Paracetamol"
    assert structured['medicine']['brand_name'] is None
    assert structured['medicine']['medicine_name'] == "Paracetamol"
    assert structured['verification']['required'] is True


# ---------------------------------------------------------------------------
# Section 56: Rotated Text Handling (0°, 90°, 180°, 270°)
# ---------------------------------------------------------------------------

def test_section_56_image_rotation_lossless_transform():
    """
    SECTION 56: Tests image orientation handling across 0°, 90°, 180°, and 270°.
    """
    raw_bytes = create_synthetic_test_image(width=600, height=400)
    img = ImagePreprocessingService.load_image(raw_bytes)
    assert img.size == (600, 400)

    # 90 degrees clockwise -> dimensions swap
    rot_90 = ImagePreprocessingService.rotate_image(img, 90)
    assert rot_90.size == (400, 600)

    # 180 degrees -> dimensions preserved
    rot_180 = ImagePreprocessingService.rotate_image(img, 180)
    assert rot_180.size == (600, 400)

    # 270 degrees -> dimensions swap
    rot_270 = ImagePreprocessingService.rotate_image(img, 270)
    assert rot_270.size == (400, 600)

    # 0 or 360 -> identical dimensions
    rot_0 = ImagePreprocessingService.rotate_image(img, 0)
    assert rot_0.size == (600, 400)


# ---------------------------------------------------------------------------
# Section 57: Small Expiry Text & Unreadable Dates
# ---------------------------------------------------------------------------

def test_section_57_small_expiry_text_and_unreadable_rejection():
    """
    SECTION 57: Tests recovery of valid small expiry text and zero-date-hallucination
    rejection for unreadable placeholders ('EXP 07/20??', 'XX/XX/XXXX').
    """
    # 1. Valid small expiry text
    valid_line = [
        ReconstructedLine(
            text="EXP 07/2027 B.No. T4501",
            bounding_box=BoundingBox(0.2, 0.85, 0.4, 0.028),
            avg_confidence=0.88
        )
    ]
    dates = DateExtractionService.detect_dates(valid_line)
    assert len(dates) == 1
    assert dates[0]['parsed_date'] == "2027-07-01"

    # 2. Unreadable / partially obliterated expiry text
    corrupted_lines = [
        ReconstructedLine(
            text="EXP 07/20??",
            bounding_box=BoundingBox(0.2, 0.85, 0.3, 0.03),
            avg_confidence=0.45
        ),
        ReconstructedLine(
            text="EXP XX/XXXX",
            bounding_box=BoundingBox(0.2, 0.89, 0.3, 0.03),
            avg_confidence=0.40
        )
    ]
    bad_dates = DateExtractionService.detect_dates(corrupted_lines)
    # Must reject placeholder dates
    assert len(bad_dates) == 0

    ocr_empty = OCRResult(full_text="EXP 07/20??", text_regions=[], provider_name="test")
    res = MedicineExtractionService.extract_fields(b"", ocr_empty, corrupted_lines, api_key="")
    assert res.expiry_date.value is None
    assert res.expiry_date.status == "NEEDS_VERIFICATION"


# ---------------------------------------------------------------------------
# Section 58: Multiple Dates (MFG vs EXP, Never Swapped)
# ---------------------------------------------------------------------------

def test_section_58_multiple_dates_mfg_and_exp_never_swapped():
    """
    SECTION 58: Given 'MFG 08/2025' and 'EXP 07/2027', expected:
    - manufacturing_date = '2025-08-01'
    - expiry_date = '2027-07-01'
    Never swap them, even if EXP line appears vertically before MFG.
    """
    lines = [
        ReconstructedLine(
            text="EXP. 07/2027",
            bounding_box=BoundingBox(0.1, 0.70, 0.4, 0.04),
            avg_confidence=0.92
        ),
        ReconstructedLine(
            text="MFG. 08/2025",
            bounding_box=BoundingBox(0.1, 0.76, 0.4, 0.04),
            avg_confidence=0.92
        )
    ]

    dates = DateExtractionService.detect_dates(lines)
    assert len(dates) == 2

    classified = DateExtractionService.classify_dates(dates, lines)
    assert classified['manufacturing_date'] is not None
    assert classified['manufacturing_date']['parsed_date'] == "2025-08-01"

    assert classified['expiry_date'] is not None
    assert classified['expiry_date']['parsed_date'] == "2027-07-01"

    # Cross-validation must pass: expiry > manufacturing
    rel = DateExtractionService.validate_date_relationship(
        classified['manufacturing_date']['parsed_date'],
        classified['expiry_date']['parsed_date']
    )
    assert rel['valid'] is True


# ---------------------------------------------------------------------------
# Section 59: Multi-Field Semantic Separation
# ---------------------------------------------------------------------------

def test_section_59_multi_field_separation_brand_generic_mfg():
    """
    SECTION 59: Packaging containing Brand, Generic, Strength, and Manufacturer
    must be cleanly separated without confusion.
    """
    lines = [
        ReconstructedLine(
            text="Crocin 650",
            bounding_box=BoundingBox(0.1, 0.10, 0.5, 0.15),
            avg_confidence=0.95
        ),
        ReconstructedLine(
            text="Paracetamol Tablets IP 650 mg",
            bounding_box=BoundingBox(0.1, 0.28, 0.7, 0.08),
            avg_confidence=0.93
        ),
        ReconstructedLine(
            text="Mfg by: GlaxoSmithKline Pharmaceuticals Ltd",
            bounding_box=BoundingBox(0.1, 0.40, 0.8, 0.06),
            avg_confidence=0.90
        ),
        ReconstructedLine(
            text="B.No. CK8821",
            bounding_box=BoundingBox(0.1, 0.60, 0.3, 0.05),
            avg_confidence=0.92
        ),
        ReconstructedLine(
            text="EXP 09/2026",
            bounding_box=BoundingBox(0.1, 0.66, 0.3, 0.05),
            avg_confidence=0.92
        )
    ]

    ocr_res = OCRResult(full_text="\n".join([l.text for l in lines]), provider_name="test")
    res = MedicineExtractionService.extract_fields(b"", ocr_res, lines, api_key="")

    assert res.brand_name is not None
    assert "Crocin" in res.brand_name.value
    assert res.generic_name is not None
    assert res.generic_name.value == "Paracetamol"
    assert "Crocin" in res.medicine_name.value
    assert res.strength.value == "650 mg"
    assert res.dosage_form.value == "Tablet"
    assert "GlaxoSmithKline" in res.manufacturer.value
    assert res.batch_number.value == "CK8821"
    assert res.expiry_date.value == "2026-09-01"


# ---------------------------------------------------------------------------
# Section 60: False Positives Rejection
# ---------------------------------------------------------------------------

def test_section_60_false_positives_rejection():
    """
    SECTION 60: ISO, IP, USP, bare numbers (500, 650), dates, and MRP must NOT
    be classified as medicine name or brand name.
    """
    assert PharmaDictionary.is_false_positive_name("ISO") is True
    assert PharmaDictionary.is_false_positive_name("ISO 9001:2015") is True
    assert PharmaDictionary.is_false_positive_name("IP") is True
    assert PharmaDictionary.is_false_positive_name("USP") is True
    assert PharmaDictionary.is_false_positive_name("BP") is True
    assert PharmaDictionary.is_false_positive_name("500") is True
    assert PharmaDictionary.is_false_positive_name("650") is True
    assert PharmaDictionary.is_false_positive_name("2025") is True
    assert PharmaDictionary.is_false_positive_name("2027") is True
    assert PharmaDictionary.is_false_positive_name("MRP") is True
    assert PharmaDictionary.is_false_positive_name("TABLETS") is True
    assert PharmaDictionary.is_false_positive_name("SCHEDULE H") is True

    # Genuine medicine names must not be false positives
    assert PharmaDictionary.is_false_positive_name("Crocin") is False
    assert PharmaDictionary.is_false_positive_name("Dolo") is False
    assert PharmaDictionary.is_false_positive_name("Paracetamol") is False


# ---------------------------------------------------------------------------
# Section 53: Scan Session Caching & Reuse
# ---------------------------------------------------------------------------

def test_section_53_scan_session_cache():
    """
    SECTION 53: Re-scanning identical image bytes in the same session reuses
    cached OCR results to avoid duplicate network calls.
    """
    ScanSessionCache.clear()
    dummy_bytes = b"fake_image_bytes_for_caching_test"
    dummy_ocr = OCRResult(full_text="Test Cached Text", provider_name="test_cache")

    cache_key = ScanSessionCache.get_key(dummy_bytes, "google", rotation=0)
    assert ScanSessionCache.get(cache_key) is None

    ScanSessionCache.put(cache_key, {'ocr_result': dummy_ocr})
    cached = ScanSessionCache.get(cache_key)
    assert cached is not None
    assert cached['ocr_result'].full_text == "Test Cached Text"

    ScanSessionCache.clear()
    assert ScanSessionCache.get(cache_key) is None


# ---------------------------------------------------------------------------
# Section 51 & 24: Dedicated API Endpoint & Structured JSON Schema
# ---------------------------------------------------------------------------

def test_section_51_and_24_api_scanner_analyze(client):
    """
    SECTION 51 & 24: POST /api/scanner/analyze returns structured JSON conforming
    to Section 24 schema without leaking credentials.
    """
    SecurityService.reset_rate_limits("api_scan_127.0.0.1")
    img_bytes = create_synthetic_test_image(["Paracetamol 500 mg Tablets IP", "EXP 05/2028"])

    data = {
        'image': (io.BytesIO(img_bytes), 'paracetamol_scan.jpg')
    }
    response = client.post('/api/scanner/analyze', data=data, content_type='multipart/form-data')
    assert response.status_code == 200
    res_json = response.get_json()

    assert res_json['success'] is True
    assert 'scan_id' in res_json
    assert res_json['verification_required'] is True

    # Verify Section 24 exact schema keys
    assert 'medicine' in res_json
    med = res_json['medicine']
    for expected_key in ['medicine_name', 'brand_name', 'generic_name', 'active_ingredients',
                         'strength', 'dosage_form', 'manufacturer', 'marketer', 'batch_number',
                         'manufacturing_date', 'expiry_date', 'mrp', 'pack_size', 'composition',
                         'storage_condition']:
        assert expected_key in med, f"Missing key '{expected_key}' in medicine schema"

    assert 'evidence' in res_json
    assert 'confidence' in res_json
    assert 'verification' in res_json
    assert 'required' in res_json['verification']
    assert 'fields_needing_review' in res_json['verification']
