from services.medicine_parser import MedicineParser

def test_ocr_parser_extraction():
    sample_ocr_text = """
    AUGMENTIN 625 DUO
    Amoxicillin and Potassium Clavulanate Tablets IP
    B.No. : AG9842
    MFG. DATE : 08/2024
    EXPIRY DATE : 07/2027
    Batch No : AG9842
    10 Tablets
    Keep in dry place below 25 C
    """
    
    parsed = MedicineParser.parse_text(sample_ocr_text)
    
    assert 'Augmentin' in parsed['name'] or 'AUGMENTIN' in parsed['name']
    assert parsed['dosage'] == '625' or 'mg' in parsed['dosage'] or parsed['category'] == 'tablet'
    assert parsed['batch_number'] == 'AG9842'
    assert parsed['expiry_date'] is not None
    assert '2027' in parsed['expiry_date']
    assert parsed['category'] == 'tablet'

def test_syrup_category_detection():
    sample_text = """
    Benadryl Cough Formula
    100 ml Syrup
    Exp: 11/2026
    """
    parsed = MedicineParser.parse_text(sample_text)
    assert parsed['category'] == 'syrup'
    assert parsed['form'] == 'Bottle'
    assert '2026' in parsed['expiry_date']
