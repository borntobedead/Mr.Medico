"""
Unit tests for the multi-stage medicine packaging extraction pipeline:
- PharmaDictionary label classification and regex extraction
- TextRegionService line reconstruction from bounding boxes
- DateExtractionService parsing, classification (MFG vs EXP), and validation
- FieldValidationService cross-field checks, batch numbers, strength, MRP
- ConfidenceService evidence-based weighting and review flags
"""

import pytest
from services.ocr.base import BoundingBox, TextRegion, ReconstructedLine, FieldEvidence
from services.pharma_dictionary import PharmaDictionary
from services.text_region_service import TextRegionService
from services.date_extraction_service import DateExtractionService
from services.field_validation_service import FieldValidationService
from services.confidence_service import ConfidenceService


def test_pharma_dictionary_label_classification():
    """Verifies that common pharmaceutical labels are classified accurately."""
    assert PharmaDictionary.classify_text("EXP: 07/2027") == "EXPIRY_DATE"
    assert PharmaDictionary.classify_text("MFD DATE: 01/2024") == "MANUFACTURING_DATE"
    assert PharmaDictionary.classify_text("B.NO. 23B456") == "BATCH_NUMBER"
    assert PharmaDictionary.classify_text("M.R.P. Rs. 45.00") == "MRP"
    assert PharmaDictionary.classify_text("Mfg by Micro Labs") == "MANUFACTURER"
    assert PharmaDictionary.classify_text("Each uncoated tablet contains") == "COMPOSITION"
    assert PharmaDictionary.classify_text("Store below 25 C") == "STORAGE"
    assert PharmaDictionary.classify_text("Schedule H Prescription Drug") == "PRESCRIPTION"


def test_text_region_service_line_reconstruction():
    """Verifies that words with vertical overlap are merged into logical lines."""
    # Two words on line 1, two words on line 2
    w1 = TextRegion(text="Dolo", bounding_box=BoundingBox(0.10, 0.10, 0.15, 0.05), confidence=0.95)
    w2 = TextRegion(text="650", bounding_box=BoundingBox(0.28, 0.10, 0.12, 0.05), confidence=0.92)
    w3 = TextRegion(text="EXP", bounding_box=BoundingBox(0.10, 0.40, 0.10, 0.04), confidence=0.88)
    w4 = TextRegion(text="12/2026", bounding_box=BoundingBox(0.22, 0.40, 0.20, 0.04), confidence=0.90)

    lines = TextRegionService.reconstruct_lines([w1, w2, w3, w4])
    assert len(lines) == 2
    assert lines[0].text == "Dolo 650"
    assert lines[1].text == "EXP 12/2026"
    assert lines[0].bounding_box.y < lines[1].bounding_box.y


def test_date_extraction_and_classification():
    """Verifies extraction and classification of manufacturing vs expiry dates."""
    lines = [
        ReconstructedLine(text="MFG: 04/2023", bounding_box=BoundingBox(0.1, 0.3, 0.3, 0.05)),
        ReconstructedLine(text="EXP: 03/2026", bounding_box=BoundingBox(0.1, 0.4, 0.3, 0.05)),
    ]

    candidates = DateExtractionService.detect_dates(lines)
    assert len(candidates) >= 2

    classified = DateExtractionService.classify_dates(candidates, lines)
    assert 'expiry_date' in classified
    assert classified['expiry_date']['parsed_date'] == "2026-03-28" or "2026-03" in classified['expiry_date']['parsed_date']
    assert 'manufacturing_date' in classified
    assert "2023-04" in classified['manufacturing_date']['parsed_date']


def test_date_relationship_validation():
    """Verifies that expiry date before manufacturing date is flagged as invalid."""
    valid_rel = DateExtractionService.validate_date_relationship("2024-01-01", "2026-06-30")
    assert valid_rel['valid'] is True

    invalid_rel = DateExtractionService.validate_date_relationship("2026-06-30", "2024-01-01")
    assert invalid_rel['valid'] is False
    assert any("before" in str(i).lower() for i in invalid_rel['issues'])


def test_date_never_invents_missing_digits():
    """Verifies that unreadable or truncated dates return None."""
    # Corrupted / partial dates
    assert DateExtractionService.parse_date_string("07/20??") is None
    assert DateExtractionService.parse_date_string("XX/2025") is None
    assert DateExtractionService.parse_date_string("99/99/99") is None


def test_field_validation_service():
    """Verifies strength, batch, MRP, and pack size validations."""
    # Strength
    s_val = FieldValidationService.validate_strength("Paracetamol 650 mg Tablets")
    assert s_val['valid'] is True
    assert float(s_val['value']) == 650.0
    assert s_val['unit'].lower() == "mg"

    # Batch
    b_val = FieldValidationService.validate_batch_number("B-84920A")
    assert b_val['valid'] is True

    # MRP
    m_val = FieldValidationService.validate_mrp("MRP Rs. 34.50 (Incl. Taxes)")
    assert m_val['valid'] is True
    assert m_val['amount'] == 34.50


def test_confidence_service_scoring():
    """Verifies evidence-based weighted confidence calculation."""
    ev_high = FieldEvidence(field_name='medicine_name', value='Dolo 650', confidence=0.95, status='HIGH')
    ev_exp = FieldEvidence(field_name='expiry_date', value='2027-05-31', confidence=0.90, status='HIGH')
    ev_batch = FieldEvidence(field_name='batch_number', value='B123', confidence=0.88, status='HIGH')

    overall = ConfidenceService.calculate_overall_confidence([ev_high, ev_exp, ev_batch])
    assert overall >= 0.85

    # If critical field is missing or low confidence
    ev_low_exp = FieldEvidence(field_name='expiry_date', value=None, confidence=0.0, status='NOT_READABLE')
    overall_low = ConfidenceService.calculate_overall_confidence([ev_high, ev_low_exp])
    assert overall_low < overall

    review_fields = ConfidenceService.get_fields_needing_review([ev_high, ev_low_exp], threshold=70)
    assert 'expiry_date' in review_fields
