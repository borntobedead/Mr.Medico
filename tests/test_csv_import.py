import pytest
from datetime import date, timedelta
from database import db
from models.medicine import Medicine
from services.csv_service import CSVImportService

def test_csv_header_fuzzy_matching():
    assert CSVImportService.normalize_header("medicine_name") == "name"
    assert CSVImportService.normalize_header(" active_ingredient ") == "generic_name"
    assert CSVImportService.normalize_header("Exp_Date") == "expiry_date"
    assert CSVImportService.normalize_header("Lot_No") == "batch_number"
    assert CSVImportService.normalize_header("Qty") == "quantity"

def test_flexible_date_parsing():
    assert CSVImportService.parse_flexible_date("2026-12-31") == date(2026, 12, 31)
    assert CSVImportService.parse_flexible_date("15/08/2026") == date(2026, 8, 15)
    assert CSVImportService.parse_flexible_date("10-05-2026") == date(2026, 5, 10)
    # Month-Year format defaults to last day of month
    parsed_my = CSVImportService.parse_flexible_date("11/2026")
    assert parsed_my == date(2026, 11, 30)

def test_csv_parsing_and_duplicate_detection(app, test_user):
    existing = [
        Medicine(name="Paracetamol 500mg", batch_number="BATCH-A101", user_id=test_user.id)
    ]
    csv_text = """name,expiry,quantity,batch
Paracetamol 500mg,2026-12-31,10,BATCH-A101
Ibuprofen 400mg,2026-06-30,20,BATCH-X999
Invalid Date Item,bad-date,5,BATCH-Z
"""
    result = CSVImportService.parse_csv_content(csv_text, existing_medicines=existing)
    assert result['success'] is True
    assert result['stats']['total'] == 3
    assert result['stats']['valid'] == 2
    assert result['stats']['errors'] == 1
    assert result['stats']['duplicates'] == 1

def test_csv_import_route(app, auth_client, test_user):
    items = [
        {
            "name": "Azithromycin 500",
            "generic_name": "Azithromycin",
            "category": "tablet",
            "dosage": "500mg",
            "quantity": 6,
            "unit": "tablets",
            "expiry_date": "2026-12-31",
            "batch_number": "BATCH-AZ500"
        }
    ]
    resp = auth_client.post('/medicines/import/confirm', json={'items': items})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data['success'] is True
    assert data['imported_count'] == 1

    with app.app_context():
        med = Medicine.query.filter_by(name="Azithromycin 500", user_id=test_user.id).first()
        assert med is not None
        assert med.batch_number == "BATCH-AZ500"
        assert med.quantity == 6
        assert med.batches.count() == 1
        assert med.timeline_events.count() == 1
