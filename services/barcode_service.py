import re
from datetime import datetime, date
from typing import Dict, Any, Optional

class BarcodeService:
    """Service to parse Barcodes (EAN, UPC) and GS1 Healthcare DataMatrix / QR Codes."""
    
    @staticmethod
    def parse_code(code: str) -> Dict[str, Any]:
        """Parse raw barcode string into structured metadata."""
        code = code.strip()
        result = {
            'code': code,
            'format': 'UNKNOWN',
            'gtin': '',
            'batch_number': '',
            'expiry_date': None,
            'serial_number': '',
            'confidence': 60
        }
        
        # 1. Check GS1 Application Identifiers (AI) format (common on pharma packaging)
        # e.g., 01089011170020181726093010B12345 or (01)08901117002018(17)260930(10)B12345
        gs1_match = re.search(r'(?:\(01\)|01)(\d{14})', code)
        if gs1_match:
            result['format'] = 'GS1_DATAMATRIX'
            result['gtin'] = gs1_match.group(1)
            result['confidence'] = 95
            
            # Expiry date AI (17) YYMMDD
            exp_match = re.search(r'(?:\(17\)|17)(\d{6})', code)
            if exp_match:
                yymmdd = exp_match.group(1)
                try:
                    year = 2000 + int(yymmdd[0:2])
                    month = int(yymmdd[2:4])
                    day = int(yymmdd[4:6]) if int(yymmdd[4:6]) > 0 else 28
                    result['expiry_date'] = f"{year:04d}-{month:02d}-{day:02d}"
                except ValueError:
                    pass
                    
            # Batch number AI (10)
            batch_match = re.search(r'(?:\(10\)|10)([A-Za-z0-9]{3,15})', code)
            if batch_match:
                result['batch_number'] = batch_match.group(1)
                
            return result
            
        # 2. Standard EAN-13 (13 digits)
        if re.fullmatch(r'\d{13}', code):
            result['format'] = 'EAN_13'
            result['gtin'] = code
            result['confidence'] = 80
            return result
            
        # 3. Standard UPC-A (12 digits)
        if re.fullmatch(r'\d{12}', code):
            result['format'] = 'UPC_A'
            result['gtin'] = code
            result['confidence'] = 80
            return result
            
        # 4. QR Code URL or Plain Text
        if code.startswith('http://') or code.startswith('https://'):
            result['format'] = 'QR_URL'
            result['confidence'] = 70
            return result
            
        return result

    @classmethod
    def reconcile_with_ocr(cls, barcode_meta: Dict[str, Any], ocr_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Cross-checks barcode/QR metadata against OCR extracted data.
        Returns reconciled values with provenance and lists any conflicts detected.
        """
        conflicts = []
        reconciled = dict(ocr_data)

        # Batch comparison
        b_barcode = (barcode_meta.get('batch_number') or '').strip().upper()
        b_ocr = (ocr_data.get('batch_number') or '').strip().upper()

        if b_barcode and b_ocr:
            if b_barcode != b_ocr:
                conflicts.append({
                    'field': 'batch_number',
                    'barcode_value': b_barcode,
                    'ocr_value': b_ocr,
                    'message': f"Barcode batch '{b_barcode}' differs from packaging text '{b_ocr}'"
                })
            else:
                reconciled['batch_number_source'] = 'barcode+ocr'
        elif b_barcode:
            reconciled['batch_number'] = b_barcode
            reconciled['batch_number_source'] = 'barcode'

        # Expiry comparison
        exp_barcode = (barcode_meta.get('expiry_date') or '').strip()
        exp_ocr = (ocr_data.get('expiry_date') or '').strip()

        if exp_barcode and exp_ocr:
            if exp_barcode != exp_ocr:
                conflicts.append({
                    'field': 'expiry_date',
                    'barcode_value': exp_barcode,
                    'ocr_value': exp_ocr,
                    'message': f"Barcode expiry '{exp_barcode}' differs from packaging text '{exp_ocr}'"
                })
            else:
                reconciled['expiry_date_source'] = 'barcode+ocr'
        elif exp_barcode:
            reconciled['expiry_date'] = exp_barcode
            reconciled['expiry_date_source'] = 'barcode'

        return {
            'reconciled_data': reconciled,
            'has_conflicts': len(conflicts) > 0,
            'conflicts': conflicts
        }
