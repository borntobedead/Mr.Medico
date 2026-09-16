import csv
import io
import re
from datetime import datetime, date
from typing import Dict, List, Any, Tuple, Optional

class CSVImportService:
    """Service to handle parsing, fuzzy column mapping, validation, duplicate detection, and import of medicine CSV files."""

    ALLOWED_CATEGORIES = {
        'tablet', 'capsule', 'syrup', 'injection', 'cream', 'drops', 
        'inhaler', 'ointment', 'gel', 'powder', 'other'
    }

    COLUMN_SYNONYMS = {
        'name': ['name', 'medicine_name', 'medicine', 'drug_name', 'drug', 'item', 'item_name', 'product_name'],
        'generic_name': ['generic_name', 'generic', 'salt', 'chemical_name', 'composition', 'active_ingredient'],
        'category': ['category', 'form', 'dosage_form', 'type', 'medicine_type'],
        'dosage': ['dosage', 'strength', 'dose', 'potency'],
        'quantity': ['quantity', 'qty', 'count', 'units', 'stock', 'amount'],
        'unit': ['unit', 'unit_type', 'dosage_unit', 'pack_type'],
        'expiry_date': ['expiry_date', 'expiry', 'exp_date', 'exp', 'expiration', 'expiration_date', 'valid_till'],
        'batch_number': ['batch_number', 'batch', 'batch_no', 'lot', 'lot_number', 'lot_no'],
        'manufacturer': ['manufacturer', 'mfg', 'company', 'brand', 'make', 'producer'],
        'storage_location': ['storage_location', 'location', 'shelf', 'place', 'stored_in', 'cabinet'],
        'notes': ['notes', 'remarks', 'instructions', 'comments']
    }

    SAMPLE_CSV = """name,generic_name,category,dosage,quantity,unit,expiry_date,batch_number,manufacturer,storage_location
Paracetamol 500mg,Acetaminophen,tablet,500mg,20,tablets,2026-12-31,BATCH-A101,GSK,Top Shelf
Amoxicillin 250mg,Amoxicillin,capsule,250mg,15,capsules,2026-08-15,BATCH-B202,Pfizer,Medicine Cabinet
Cough Relief,Dextromethorphan,syrup,100ml,2,bottles,2026-05-30,BATCH-C303,Cipla,Drawer 2
Vitamin D3,Cholecalciferol,capsule,60000 IU,10,capsules,2027-01-20,BATCH-D404,Sun Pharma,Kitchen Counter
"""

    @classmethod
    def get_sample_csv(cls) -> str:
        return cls.SAMPLE_CSV

    @classmethod
    def normalize_header(cls, header: str) -> str:
        clean = re.sub(r'[^a-zA-Z0-9_]', '_', header.strip().lower()).strip('_')
        for target, synonyms in cls.COLUMN_SYNONYMS.items():
            if clean == target or clean in synonyms:
                return target
        return clean

    @classmethod
    def parse_flexible_date(cls, date_str: str) -> Optional[date]:
        if not date_str:
            return None
        cleaned = date_str.strip()
        
        # Formats to try
        date_formats = [
            '%Y-%m-%d',
            '%d-%m-%Y',
            '%d/%m/%Y',
            '%m/%d/%Y',
            '%Y/%m/%d',
            '%d.%m.%Y',
            '%Y.%m.%d',
            '%b %Y',      # Dec 2026
            '%B %Y',      # December 2026
            '%m/%Y',      # 12/2026
            '%m-%Y',      # 12-2026
            '%Y-%m',      # 2026-12
        ]
        
        for fmt in date_formats:
            try:
                parsed_dt = datetime.strptime(cleaned, fmt)
                # If only month and year were parsed, default to end of that month
                if fmt in ('%b %Y', '%B %Y', '%m/%Y', '%m-%Y', '%Y-%m'):
                    import calendar
                    last_day = calendar.monthrange(parsed_dt.year, parsed_dt.month)[1]
                    return date(parsed_dt.year, parsed_dt.month, last_day)
                return parsed_dt.date()
            except ValueError:
                continue
                
        # Regex for YYMMDD (GS1 format)
        if re.match(r'^\d{6}$', cleaned):
            try:
                yy = int(cleaned[:2])
                mm = int(cleaned[2:4])
                dd = int(cleaned[4:6])
                year = 2000 + yy if yy < 70 else 1900 + yy
                dd = 28 if dd == 0 else min(dd, 28)
                return date(year, mm, dd)
            except Exception:
                pass

        return None

    @classmethod
    def parse_csv_content(cls, content: str, existing_medicines: List[Any] = None) -> Dict[str, Any]:
        """
        Parses CSV string content, normalizes headers, validates fields, and flags duplicates.
        Returns a dict with rows, summary stats, valid count, invalid count, and duplicates count.
        """
        existing_lookup = set()
        if existing_medicines:
            for m in existing_medicines:
                name_key = m.name.strip().lower() if m.name else ''
                batch_key = m.batch_number.strip().lower() if m.batch_number else ''
                existing_lookup.add((name_key, batch_key))

        stream = io.StringIO(content.strip())
        reader = csv.reader(stream)
        
        try:
            raw_headers = next(reader)
        except StopIteration:
            return {
                'success': False,
                'error': 'CSV file is completely empty.',
                'rows': [],
                'stats': {'total': 0, 'valid': 0, 'errors': 0, 'duplicates': 0}
            }
            
        header_map = {idx: cls.normalize_header(h) for idx, h in enumerate(raw_headers)}
        
        rows = []
        valid_count = 0
        error_count = 0
        duplicate_count = 0
        seen_in_batch = set()

        for row_idx, raw_row in enumerate(reader, start=1):
            if not raw_row or all(c.strip() == '' for c in raw_row):
                continue
                
            row_dict = {}
            for col_idx, cell_value in enumerate(raw_row):
                field_name = header_map.get(col_idx, f"unknown_{col_idx}")
                row_dict[field_name] = cell_value.strip()

            item_name = row_dict.get('name', '').strip()
            generic_name = row_dict.get('generic_name', '').strip()
            category = row_dict.get('category', '').strip().lower()
            if category not in cls.ALLOWED_CATEGORIES:
                category = 'other' if not category else ('tablet' if 'tab' in category else ('capsule' if 'cap' in category else 'other'))

            dosage = row_dict.get('dosage', '').strip()
            qty_raw = row_dict.get('quantity', '1').strip()
            unit = row_dict.get('unit', 'units').strip()
            raw_expiry = row_dict.get('expiry_date', '').strip()
            batch_num = row_dict.get('batch_number', '').strip()
            manufacturer = row_dict.get('manufacturer', '').strip()
            location = row_dict.get('storage_location', '').strip()
            notes = row_dict.get('notes', '').strip()

            row_errors = []
            row_warnings = []

            # Name Validation
            if not item_name:
                row_errors.append("Medicine name is required.")

            # Expiry Date Validation
            parsed_expiry = cls.parse_flexible_date(raw_expiry)
            if not parsed_expiry:
                if not raw_expiry:
                    row_errors.append("Expiry date is missing.")
                else:
                    row_errors.append(f"Unrecognized expiry date format: '{raw_expiry}'. (Use YYYY-MM-DD or DD/MM/YYYY)")
            else:
                if parsed_expiry < date.today():
                    row_warnings.append(f"Medicine is already expired ({parsed_expiry.strftime('%d %b %Y')}).")

            # Quantity Validation
            try:
                quantity = int(qty_raw) if qty_raw else 1
                if quantity < 0:
                    row_errors.append("Quantity cannot be negative.")
            except ValueError:
                row_warnings.append(f"Quantity '{qty_raw}' is not an integer. Defaulted to 1.")
                quantity = 1

            # Duplicate Detection
            name_key = item_name.lower()
            batch_key = batch_num.lower()
            if (name_key, batch_key) in existing_lookup:
                row_warnings.append("Duplicate detected: item with same name and batch already in your inventory.")
                duplicate_count += 1
            elif (name_key, batch_key) in seen_in_batch:
                row_warnings.append("Duplicate detected: multiple rows in this CSV have the same name and batch.")
                duplicate_count += 1
            
            seen_in_batch.add((name_key, batch_key))

            is_valid = len(row_errors) == 0
            if is_valid:
                valid_count += 1
            else:
                error_count += 1

            rows.append({
                'row_index': row_idx,
                'is_valid': is_valid,
                'errors': row_errors,
                'warnings': row_warnings,
                'data': {
                    'name': item_name,
                    'generic_name': generic_name,
                    'category': category,
                    'dosage': dosage,
                    'quantity': quantity,
                    'unit': unit or 'units',
                    'expiry_date': parsed_expiry.isoformat() if parsed_expiry else raw_expiry,
                    'expiry_display': parsed_expiry.strftime('%d %b %Y') if parsed_expiry else raw_expiry,
                    'batch_number': batch_num,
                    'manufacturer': manufacturer,
                    'storage_location': location,
                    'notes': notes
                }
            })

        return {
            'success': True,
            'rows': rows,
            'stats': {
                'total': len(rows),
                'valid': valid_count,
                'errors': error_count,
                'duplicates': duplicate_count
            }
        }
