import re
from datetime import date, datetime
from typing import Dict, Any, Optional

class MedicineParser:
    """Heuristic rule-based regex parser that extracts structured medicine fields from raw text."""
    
    DOSAGE_REGEX = re.compile(r'\b(\d+(?:\.\d+)?\s*(?:mg|g|mcg|ml|iu|%))\b', re.IGNORECASE)
    BATCH_REGEX = re.compile(r'(?:batch\s*(?:no|number|\.)?|b\.?\s*no\.?|lot\s*(?:no|\.)?)\s*[:.\-]?\s*([A-Za-z0-9\-\/]+)', re.IGNORECASE)
    EXP_REGEX = re.compile(r'(?:exp(?:iry)?(?:\s*date|\.?)?|val(?:id)?(?:\s*thru|\.?)?)\s*[:.\-]?\s*(\d{1,2}[\/\-\.]\d{2,4}|\d{2,4}[\/\-\.]\d{1,2}|[A-Za-z]{3}[\/\-\.\s]\d{2,4})', re.IGNORECASE)
    MFG_REGEX = re.compile(r'(?:mfg|mfd|manuf(?:actured)?(?:\s*date|\.?)?)\s*[:.\-]?\s*(\d{1,2}[\/\-\.]\d{2,4}|\d{2,4}[\/\-\.]\d{1,2}|[A-Za-z]{3}[\/\-\.\s]\d{2,4})', re.IGNORECASE)
    
    CATEGORY_KEYWORDS = {
        'tablet': ['tablet', 'tablets', 'tab', 'tabs', 'coated', 'dispersible'],
        'capsule': ['capsule', 'capsules', 'cap', 'caps', 'softgel'],
        'syrup': ['syrup', 'syrups', 'suspension', 'liquid', 'solution', 'elixir'],
        'injection': ['injection', 'inj', 'vial', 'ampoule'],
        'cream': ['cream', 'gel', 'ointment', 'lotion', 'topical'],
        'drops': ['drops', 'drop', 'eye drops', 'ear drops', 'nasal spray'],
        'inhaler': ['inhaler', 'respules', 'rotacap', 'inhalation']
    }
    
    @classmethod
    def parse_text(cls, raw_text: str) -> Dict[str, Any]:
        """Parses raw OCR text and returns best-effort structured medicine dictionary."""
        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
        
        extracted: Dict[str, Any] = {
            'name': None,
            'generic_name': None,
            'dosage': None,
            'category': None,
            'form': None,
            'batch_number': None,
            'manufacturing_date': None,
            'expiry_date': None,
            'quantity': None,
            'confidence_score': 0.0,
            'raw_text': raw_text
        }
        
        if not lines:
            return extracted
            
        full_text = " ".join(lines)
        
        # 1. Extract Dosage
        dosage_match = cls.DOSAGE_REGEX.search(full_text)
        if dosage_match:
            extracted['dosage'] = dosage_match.group(1).strip()
        else:
            num_match = re.search(r'\b(1000|650|625|500|400|250|200|125|100|50|40|25|20|10|5)\b', full_text)
            if num_match:
                extracted['dosage'] = num_match.group(1).strip()
            
        # 2. Extract Batch Number
        batch_match = cls.BATCH_REGEX.search(full_text)
        if batch_match:
            from services.medicine_field_validator import MedicineFieldValidator
            b_val = batch_match.group(1).strip()
            if not MedicineFieldValidator.is_technical_identifier(b_val):
                extracted['batch_number'] = b_val
            
        # 3. Extract Expiry Date
        exp_match = cls.EXP_REGEX.search(full_text)
        if exp_match:
            extracted['expiry_date'] = cls._parse_date_string(exp_match.group(1))
            
        # 4. Extract Manufacturing Date
        mfg_match = cls.MFG_REGEX.search(full_text)
        if mfg_match:
            extracted['manufacturing_date'] = cls._parse_date_string(mfg_match.group(1))
            
        # 5. Detect Category
        lower_text = full_text.lower()
        for cat, keywords in cls.CATEGORY_KEYWORDS.items():
            if any(k in lower_text for k in keywords):
                extracted['category'] = cat
                if cat in ('syrup', 'drops'):
                    extracted['form'] = 'Bottle'
                elif cat == 'injection':
                    extracted['form'] = 'Vial'
                elif cat == 'cream':
                    extracted['form'] = 'Tube'
                else:
                    extracted['form'] = 'Strip'
                break
                
        # 6. Extract Candidate Medicine Name
        from services.medicine_field_validator import MedicineFieldValidator
        candidate_name = None
        for line in lines[:5]:
            clean_line = line.strip()
            if len(clean_line) < 3 or MedicineFieldValidator.is_technical_identifier(clean_line):
                continue
            if any(kw in clean_line.lower() for kw in ['batch', 'exp', 'mfg', 'mfd', 'lic', 'm.r.p', 'rs.', 'keep out']):
                continue
            # Remove dosage if included in title
            c_name = cls.DOSAGE_REGEX.sub('', clean_line).strip()
            valid = MedicineFieldValidator.validate_medicine_name(c_name)
            if valid:
                candidate_name = valid
                break
                
        extracted['name'] = candidate_name
        
        # Keep expiry_date as None if parsing couldn't find a reliable date.
        # NEVER invent or guess a default expiry date.
        if not extracted['expiry_date']:
            extracted['expiry_date'] = None
            
        return extracted
        
    @classmethod
    def _parse_date_string(cls, date_str: str) -> Optional[str]:
        """Normalizes various date string formats (MM/YY, MM/YYYY, Mon/YYYY) to YYYY-MM-DD."""
        date_str = date_str.strip().replace('-', '/').replace('.', '/')
        parts = date_str.split('/')
        
        try:
            if len(parts) == 2:
                # MM/YYYY or MM/YY or Mon/YYYY
                month_part, year_part = parts[0].strip(), parts[1].strip()
                
                # Check if month is word (e.g. SEP)
                try:
                    month = int(month_part)
                except ValueError:
                    month = datetime.strptime(month_part[:3], '%b').month
                    
                year = int(year_part)
                if year < 100:
                    year += 2000
                    
                # Default to last day of that month for expiry
                import calendar
                _, last_day = calendar.monthrange(year, month)
                return date(year, month, last_day).strftime('%Y-%m-%d')
                
            elif len(parts) == 3:
                # DD/MM/YYYY or YYYY/MM/DD
                if len(parts[0]) == 4:
                    year, month, day = int(parts[0]), int(parts[1]), int(parts[2])
                else:
                    day, month, year = int(parts[0]), int(parts[1]), int(parts[2])
                    if year < 100:
                        year += 2000
                return date(year, month, day).strftime('%Y-%m-%d')
        except Exception:
            return None
        return None
