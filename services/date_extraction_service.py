import re
from typing import List, Dict, Any, Optional
from datetime import datetime
from services.ocr.base import ReconstructedLine
from services.pharma_dictionary import PharmaDictionary

class DateExtractionService:
    DATE_PATTERNS = [
        re.compile(r'\b(0[1-9]|[12][0-9]|3[01])[-/](0[1-9]|1[012])[-/](19|20)\d\d\b'), # DD/MM/YYYY
        re.compile(r'\b(0[1-9]|1[012])[-/](19|20)\d\d\b'), # MM/YYYY
        re.compile(r'\b(0[1-9]|1[012])[-/]\d\d\b'), # MM/YY
        re.compile(r'\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[-.,\s]?(19|20)\d\d\b', re.IGNORECASE), # Mon YYYY
    ]
    
    @classmethod
    def detect_dates(cls, lines: List[ReconstructedLine]) -> List[Dict[str, Any]]:
        """Finds all date-like strings with their bounding boxes."""
        dates = []
        for line in lines:
            matches = PharmaDictionary.DATE_PATTERN.finditer(line.text)
            for match in matches:
                raw_text = match.group(0)
                parsed = cls.parse_date_string(raw_text)
                
                dates.append({
                    'raw_text': raw_text,
                    'parsed_date': parsed,
                    'bbox': line.bounding_box.to_dict(),
                    'confidence': line.avg_confidence
                })
        return dates
    
    @classmethod
    def classify_dates(cls, date_candidates: List[Dict[str, Any]], 
                       lines: List[ReconstructedLine]) -> Dict[str, Any]:
        """Determines which dates are MFG vs EXP."""
        result = {'manufacturing_date': None, 'expiry_date': None}
        
        candidates = sorted(date_candidates, key=lambda d: d['bbox']['y'])
        
        if len(candidates) >= 2:
            d1 = candidates[0]
            d2 = candidates[1]
            
            p1 = d1['parsed_date']
            p2 = d2['parsed_date']
            
            if p1 and p2 and p1 < p2:
                result['manufacturing_date'] = d1
                result['expiry_date'] = d2
                return result
                
        for cand in candidates:
            cand_y = cand['bbox']['y']
            best_label = None
            min_dist = float('inf')
            
            for line in lines:
                cat = PharmaDictionary.is_label(line.text)
                if cat in ['MANUFACTURING_DATE', 'EXPIRY_DATE']:
                    dist = abs(line.bounding_box.y - cand_y)
                    if dist < min_dist and dist < 0.1:
                        min_dist = dist
                        best_label = cat
                        
            if best_label == 'MANUFACTURING_DATE' and not result['manufacturing_date']:
                result['manufacturing_date'] = cand
            elif best_label == 'EXPIRY_DATE' and not result['expiry_date']:
                result['expiry_date'] = cand
                
        return result
    
    @classmethod
    def validate_date(cls, date_str: str) -> Dict[str, Any]:
        """Validates a date string."""
        if not date_str:
            return {'valid': False, 'parsed': None, 'issues': ['Empty string']}
            
        parsed = cls.parse_date_string(date_str)
        if not parsed:
            return {'valid': False, 'parsed': None, 'issues': ['Unparseable date']}
            
        parts = parsed.split('-')
        year = int(parts[0])
        month = int(parts[1])
        day = int(parts[2]) if len(parts) > 2 else 1
        
        issues = []
        current_year = datetime.now().year
        if year < current_year - 10 or year > current_year + 10:
            issues.append('Unlikely year')
            
        return {
            'valid': len(issues) == 0,
            'parsed': parsed,
            'year': year,
            'month': month,
            'day': day,
            'issues': issues
        }
    
    @classmethod
    def validate_date_relationship(cls, mfg_date: str, exp_date: str) -> Dict[str, Any]:
        """Checks: exp > mfg, reasonable gap."""
        mfg_val = cls.validate_date(mfg_date)
        exp_val = cls.validate_date(exp_date)
        
        issues = []
        if not mfg_val['parsed'] or not exp_val['parsed']:
            return {'valid': False, 'issues': ['One or both dates unparseable']}
            
        if exp_val['parsed'] <= mfg_val['parsed']:
            issues.append('Expiry date is before or same as manufacturing date')
            
        if mfg_val.get('year') and exp_val.get('year'):
            gap = exp_val['year'] - mfg_val['year']
            if gap > 10:
                issues.append('Unusually large gap between MFG and EXP (> 10 years)')
                
        return {'valid': len(issues) == 0, 'issues': issues}
    
    @classmethod
    def parse_date_string(cls, raw: str) -> Optional[str]:
        """Normalizes various date strings to YYYY-MM-DD or YYYY-MM-01."""
        if not raw:
            return None
            
        raw = raw.strip()
        # Reject unreadable or placeholder characters
        if any(ch in raw for ch in ['?', 'X', 'x', '*', '#']):
            return None

        # 1. ISO format YYYY-MM-DD or YYYY/MM/DD
        iso_match = re.search(r'\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b', raw)
        if iso_match:
            try:
                y, m, d = int(iso_match.group(1)), int(iso_match.group(2)), int(iso_match.group(3))
                dt = datetime(y, m, d)
                return dt.strftime('%Y-%m-%d')
            except ValueError:
                return None

        clean_raw = raw.replace('.', '/').replace('-', '/')
        
        match = re.search(r'\b(\d{1,2})/(\d{1,2})/(\d{4})\b', clean_raw)
        if match:
            try:
                dt = datetime(int(match.group(3)), int(match.group(2)), int(match.group(1)))
                return dt.strftime('%Y-%m-%d')
            except ValueError:
                pass
                
        match = re.search(r'\b(\d{1,2})/(\d{4})\b', clean_raw)
        if match:
            try:
                dt = datetime(int(match.group(2)), int(match.group(1)), 1)
                return dt.strftime('%Y-%m-01')
            except ValueError:
                pass
                
        match = re.search(r'\b(\d{1,2})/(\d{2})\b', raw)
        if match:
            try:
                y = int(match.group(2))
                y += 2000 if y < 50 else 1900
                dt = datetime(y, int(match.group(1)), 1)
                return dt.strftime('%Y-%m-01')
            except ValueError:
                pass
                
        match = re.search(r'\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[\s/]+(\d{4})\b', raw, re.IGNORECASE)
        if match:
            try:
                month_str = match.group(1)[:3].title()
                dt = datetime.strptime(f"{month_str} {match.group(2)}", '%b %Y')
                return dt.strftime('%Y-%m-01')
            except ValueError:
                pass
                
        return None
