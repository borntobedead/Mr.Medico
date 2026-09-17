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

                # Check if this match is adjacent to placeholder characters (like ? or * or #)
                # e.g., in "07/20??", match was "07/20", but "??" immediately followed
                end_pos = match.end()
                trailing = line.text[end_pos:end_pos+4]
                if any(c in trailing for c in ['?', '*', '#']) or (trailing.startswith('XX') or trailing.startswith('xx')):
                    continue
                start_pos = match.start()
                leading = line.text[max(0, start_pos-4):start_pos]
                if any(c in leading for c in ['?', '*', '#']) or (leading.endswith('XX') or leading.endswith('xx')):
                    continue

                # Check if raw_text itself has placeholders
                if any(c in raw_text for c in ['?', '*', '#', 'X', 'x']):
                    continue

                parsed = cls.parse_date_string(raw_text)
                if not parsed:
                    continue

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
        """Determines which dates are MFG vs EXP, prioritizing explicit textual labels."""
        result = {'manufacturing_date': None, 'expiry_date': None}
        if not date_candidates:
            return result

        # Step 1: Check for explicit labels on the same line or in the raw text
        for cand in date_candidates:
            raw_text = cand.get('raw_text', '').upper()
            bbox = cand.get('bbox', {})
            cand_y = bbox.get('y', 0.5)

            # Find the line this candidate belongs to
            matching_line_text = ""
            for line in lines:
                if cand['raw_text'] in line.text or abs(line.bounding_box.y - cand_y) < 0.03:
                    matching_line_text = line.text.upper()
                    break

            combined_text = f"{raw_text} {matching_line_text}"

            # Check EXP label patterns
            is_exp = bool(re.search(r'\b(?:EXP|EXP\.|EXPIRY|USE\s*BEFORE|USE\s*BY|BEST\s*BEFORE|VALID\s*THRU|EXP\.DATE)\b', combined_text))
            # Check MFG label patterns (avoid matching 'MFG BY' which is manufacturer)
            is_mfg = bool(re.search(r'\b(?:MFG|MFD|MFG\s*DATE|MFD\s*DATE|MFG\.DT|MFD\.DT|MANUFACTURED|D\.O\.M)\b', combined_text)) and not ('MFG BY' in combined_text or 'MFD BY' in combined_text)

            if is_exp and not is_mfg and not result['expiry_date']:
                result['expiry_date'] = cand
            elif is_mfg and not is_exp and not result['manufacturing_date']:
                result['manufacturing_date'] = cand

        # Step 2: Proximity to separate label lines if unassigned
        for cand in date_candidates:
            if cand == result['expiry_date'] or cand == result['manufacturing_date']:
                continue
            cand_y = cand.get('bbox', {}).get('y', 0.5)
            min_dist = float('inf')
            best_label = None

            for line in lines:
                cat = PharmaDictionary.is_label(line.text)
                if cat in ['MANUFACTURING_DATE', 'EXPIRY_DATE']:
                    dist = abs(line.bounding_box.y - cand_y)
                    if dist < min_dist and dist < 0.12:
                        min_dist = dist
                        best_label = cat

            if best_label == 'EXPIRY_DATE' and not result['expiry_date']:
                result['expiry_date'] = cand
            elif best_label == 'MANUFACTURING_DATE' and not result['manufacturing_date']:
                result['manufacturing_date'] = cand

        # Step 3: Chronological fallback if two dates are present and unassigned
        unassigned = [c for c in date_candidates if c != result['expiry_date'] and c != result['manufacturing_date']]
        if len(unassigned) >= 2 and not result['manufacturing_date'] and not result['expiry_date']:
            valid_cands = [c for c in unassigned if c.get('parsed_date')]
            if len(valid_cands) >= 2:
                valid_cands.sort(key=lambda x: x['parsed_date'])
                result['manufacturing_date'] = valid_cands[0]
                result['expiry_date'] = valid_cands[-1]
        elif len(unassigned) == 1:
            cand = unassigned[0]
            if not result['expiry_date'] and result['manufacturing_date']:
                # If we have MFG, cand is likely EXP if after MFG
                if not cand.get('parsed_date') or cand['parsed_date'] >= result['manufacturing_date'].get('parsed_date', ''):
                    result['expiry_date'] = cand
            elif not result['manufacturing_date'] and result['expiry_date']:
                # If we have EXP, cand is likely MFG if before EXP
                if not cand.get('parsed_date') or cand['parsed_date'] <= result['expiry_date'].get('parsed_date', ''):
                    result['manufacturing_date'] = cand
            elif not result['expiry_date']:
                # By default, solitary unlabelled date is assumed to be Expiry Date for safety
                result['expiry_date'] = cand

        # Step 4: Final sanity verification (EXP must be >= MFG)
        if result['manufacturing_date'] and result['expiry_date']:
            mfg_p = result['manufacturing_date'].get('parsed_date')
            exp_p = result['expiry_date'].get('parsed_date')
            if mfg_p and exp_p and mfg_p > exp_p:
                # If chronological order is inverted, verify if explicit labels were violated
                # Only swap if both were unlabelled heuristics
                mfg_raw = result['manufacturing_date'].get('raw_text', '').upper()
                exp_raw = result['expiry_date'].get('raw_text', '').upper()
                has_mfg_label = 'MFG' in mfg_raw or 'MFD' in mfg_raw
                has_exp_label = 'EXP' in exp_raw
                if not (has_mfg_label or has_exp_label):
                    result['manufacturing_date'], result['expiry_date'] = result['expiry_date'], result['manufacturing_date']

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
