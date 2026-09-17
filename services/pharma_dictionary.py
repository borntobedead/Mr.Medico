import re
from typing import Optional, List, Dict, Any
from services.ocr.base import ReconstructedLine

class PharmaDictionary:
    LABEL_PATTERNS: Dict[str, List[str]] = {
        'MANUFACTURER': ['MFG BY', 'MFG. BY', 'MFD BY', 'MFD. BY', 'MANUFACTURED BY', 'MARKETED BY', 'MKD. BY', 'MKD BY', 'DISTRIBUTED BY', 'DIST. BY'],
        'EXPIRY_DATE': ['EXP DATE', 'EXPIRY DATE', 'USE BEFORE', 'USE BY', 'VALID THRU', 'BEST BEFORE', 'EXP.DATE', 'VALID UNTIL', 'EXP.', 'EXPIRY', 'EXP'],
        'MANUFACTURING_DATE': ['MFG DATE', 'MFD DATE', 'MFG.DT', 'MFD.DT', 'MANUFACTURED', 'DATE OF MFG', 'DATE OF MANUFACTURE', 'D.O.M', 'MFG.', 'MFD.', 'MFG', 'MFD'],
        'BATCH_NUMBER': ['BATCH NUMBER', 'BATCH NO.', 'BATCH NO', 'LOT NUMBER', 'LOT NO.', 'LOT NO', 'B.NO.', 'B.NO', 'B.N.', 'LOT#', 'BATCH#', 'BATCH', 'LOT'],
        'MRP': ['MAX RETAIL PRICE', 'INCL. OF ALL TAXES', 'M.R.P.', 'M.R.P', 'MRP ₹', 'MRP RS.', 'MRP RS', 'MRP', 'PRICE'],
        'COMPOSITION': ['EACH TABLET CONTAINS', 'EACH CAPSULE CONTAINS', 'EACH ML CONTAINS', 'EACH 5 ML CONTAINS', 'COMPOSITION', 'CONTAINS', 'ACTIVE INGREDIENT', 'INGREDIENTS'],
        'STORAGE': ['STORE IN', 'STORE AT', 'STORE BELOW', 'KEEP IN', 'DO NOT STORE ABOVE', 'PROTECT FROM', 'KEEP AWAY FROM'],
        'PRESCRIPTION': ['SCHEDULE H1', 'SCHEDULE H', 'SCHEDULE X', 'PRESCRIPTION DRUG', 'TO BE SOLD BY RETAIL', 'NOT TO BE SOLD', 'RX'],
        'WARNING': ['KEEP OUT OF REACH', 'NOT FOR', 'CAUTION', 'WARNING', 'SIDE EFFECTS', 'CONSULT']
    }
    
    DOSAGE_FORMS: List[str] = [
        'TABLET', 'TABLETS', 'CAPSULE', 'CAPSULES', 'SYRUP', 'INJECTION', 'CREAM', 'OINTMENT', 'GEL', 'DROPS', 'LOTION', 'POWDER', 'SOLUTION', 'SUSPENSION'
    ]

    COMMON_GENERICS: List[str] = [
        'Paracetamol', 'Acetaminophen', 'Ibuprofen', 'Amoxicillin', 'Azithromycin',
        'Metformin', 'Cetirizine', 'Pantoprazole', 'Omeprazole', 'Atorvastatin',
        'Amlodipine', 'Telmisartan', 'Ciprofloxacin', 'Levocetirizine', 'Diclofenac',
        'Ranitidine', 'Doxycycline', 'Losartan', 'Montelukast', 'Domperidone',
        'Aceclofenac', 'Chlorpheniramine', 'Salbutamol', 'Metoprolol', 'Rabeprazole',
        'Ofloxacin', 'Ornidazole', 'Cefixime', 'Clavulanate', 'Glimepiride',
        'Rosuvastatin', 'Aspirin', 'Fluconazole', 'Levofloxacin', 'Mupirocin',
        'Nimesulide', 'Tramadol', 'Pregabalin', 'Gabapentin', 'Folic Acid',
        'Vitamin D3', 'Methylcobalamin', 'Iron', 'Zinc', 'Calcium Carbonate'
    ]

    FALSE_POSITIVE_TERMS: List[str] = [
        'IP', 'I.P.', 'BP', 'B.P.', 'USP', 'U.S.P.', 'EP', 'E.P.',
        'ISO', 'ISO 9001', 'ISO 9001:2015', 'GMP', 'WHO', 'WHO-GMP', 'CGMP',
        'SCHEDULE H', 'SCHEDULE H1', 'SCHEDULE X', 'SCHEDULE G', 'RX', 'NRX',
        'PRESCRIPTION', 'WARNING', 'CAUTION', 'FOR EXTERNAL USE ONLY',
        'STORE IN A COOL', 'STORE BELOW', 'PROTECT FROM LIGHT', 'KEEP OUT OF REACH',
        'DO NOT FREEZE', 'SHAKE WELL', 'MRP', 'M.R.P.', 'BATCH', 'LOT', 'MFG', 'EXP',
        'QTY', 'NET CONTENT', 'MFD', 'TABLETS', 'TABLET', 'CAPSULES', 'CAPSULE'
    ]

    STRENGTH_PATTERN = re.compile(r'\b(\d+(?:\.\d+)?)\s*(mg|g|mcg|ml|%)\b', re.IGNORECASE)
    DATE_PATTERN = re.compile(r'\b(?:\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{1,2}[/.-]\d{2,4}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[-.,\s]?\d{2,4})\b', re.IGNORECASE)
    MRP_PATTERN = re.compile(r'(?:Rs\.?|₹|INR)\s*(\d+(?:\.\d{1,2})?)', re.IGNORECASE)
    BATCH_PATTERN = re.compile(r'\b([A-Z0-9-]{3,20})\b', re.IGNORECASE)
    BATCH_LABEL_PATTERN = re.compile(r'(?:batch\s*(?:no|number|\.)?|b\.?\s*no\.?|lot\s*(?:no|\.)?)\s*[:.\-]?\s*([A-Za-z0-9\-\/]{3,20})', re.IGNORECASE)
    PACK_SIZE_PATTERN = re.compile(r'\b(\d+)\s*(?:tablets|capsules|ml|gm|strips?|vials?|ampoules?)\b', re.IGNORECASE)

    @classmethod
    def is_false_positive_name(cls, text: str) -> bool:
        """Determines if a candidate text is a false positive (pharmacopoeia, ISO, bare number, date, warning)."""
        if not text:
            return True
        clean = text.strip()
        upper = clean.upper()
        
        # 1. Pure numbers or bare dates
        if re.match(r'^\d+$', clean):
            return True
        if cls.DATE_PATTERN.match(clean):
            return True
            
        # 2. Pharmacopoeia / standards / regulatory alone
        if upper in cls.FALSE_POSITIVE_TERMS:
            return True
            
        # 3. Matches pure dosage form alone
        if upper in cls.DOSAGE_FORMS:
            return True

        # 4. Pure strength string alone (e.g. "500 mg", "650mg")
        if re.match(r'^\d+(?:\.\d+)?\s*(?:mg|g|mcg|ml|%)$', clean, re.IGNORECASE):
            return True
            
        # 5. General regulatory/warning phrase
        for phrase in ['SCHEDULE H', 'SCHEDULE X', 'FOR EXTERNAL', 'KEEP OUT', 'STORE IN', 'PROTECT FROM']:
            if phrase in upper:
                return True

        return False

    @classmethod
    def extract_generic_name(cls, text: str) -> Optional[str]:
        """Detects if any known generic pharmaceutical salt is present in text."""
        if not text:
            return None
        upper_text = text.upper()
        for gen in cls.COMMON_GENERICS:
            # Word-boundary match
            if re.search(r'\b' + re.escape(gen) + r'\b', upper_text, re.IGNORECASE):
                return gen
        return None

    @classmethod
    def classify_text(cls, text: str) -> Optional[str]:
        """Classify a text string into a semantic category based on its content."""
        if not text:
            return None
            
        upper_text = text.upper()
        
        # Check longer labels first to avoid partial matches (e.g. 'MFG BY' before 'MFG')
        all_rules = []
        for category, patterns in cls.LABEL_PATTERNS.items():
            for p in patterns:
                all_rules.append((p, category))
        all_rules.sort(key=lambda x: len(x[0]), reverse=True)

        for pattern, category in all_rules:
            if pattern in upper_text:
                return category
                    
        if cls.DATE_PATTERN.search(text):
            return "DATE"
        if cls.MRP_PATTERN.search(text):
            return "MRP"
        if cls.STRENGTH_PATTERN.search(text):
            return "STRENGTH"
        if cls.BATCH_PATTERN.search(text) and not cls.DATE_PATTERN.search(text):
            return "BATCH"
            
        return None
        
    @classmethod
    def is_label(cls, text: str) -> Optional[str]:
        """Return the category if the exact or near-exact text is a known label."""
        if not text:
            return None
            
        upper_text = text.strip().upper()
        # Sort all rules by length descending so 'MFG BY' is matched before 'MFG'
        all_rules = []
        for category, patterns in cls.LABEL_PATTERNS.items():
            for p in patterns:
                all_rules.append((p, category))
        all_rules.sort(key=lambda x: len(x[0]), reverse=True)

        for pattern, category in all_rules:
            if upper_text == pattern or upper_text.startswith(pattern):
                return category
                
        return None

    @classmethod
    def find_label_value_pairs(cls, lines: List[ReconstructedLine]) -> List[Dict[str, Any]]:
        """Finds labels and their corresponding values using spatial proximity and inline tokens."""
        pairs = []
        all_rules = []
        for cat, patterns in cls.LABEL_PATTERNS.items():
            for p in patterns:
                all_rules.append((p, cat))
        all_rules.sort(key=lambda x: len(x[0]), reverse=True)

        for i, line in enumerate(lines):
            category = None
            matched_pattern = None
            upper_text = line.text.strip().upper()

            for pattern, cat in all_rules:
                if upper_text == pattern or upper_text.startswith(pattern):
                    category = cat
                    matched_pattern = pattern
                    break

            if category and matched_pattern:
                value_text = None
                value_bbox = None

                # 1. Check if value is on the same line after the label (e.g. 'B.No. CK8821', 'EXP 09/2026')
                pattern_re = re.compile(r'^' + re.escape(matched_pattern) + r'[:.\-\s]*', re.IGNORECASE)
                remainder = pattern_re.sub('', line.text.strip()).strip()
                if remainder:
                    value_text = remainder
                    value_bbox = line.bounding_box
                elif ':' in line.text:
                    parts = line.text.split(':', 1)
                    if len(parts) > 1 and parts[1].strip():
                        value_text = parts[1].strip()
                        value_bbox = line.bounding_box
                elif i + 1 < len(lines):
                    next_line = lines[i + 1]
                    # Crucial: Next line must not be another label!
                    if not cls.is_label(next_line.text):
                        if next_line.bounding_box.y - (line.bounding_box.y + line.bounding_box.height) < 0.08:
                            value_text = next_line.text.strip()
                            value_bbox = next_line.bounding_box

                if value_text:
                    pairs.append({
                        'label_text': line.text,
                        'label_category': category,
                        'value_text': value_text,
                        'value_bbox': value_bbox.to_dict() if value_bbox else None
                    })

        return pairs
