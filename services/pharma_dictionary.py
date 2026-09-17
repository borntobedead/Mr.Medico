import re
from typing import Optional, List, Dict, Any
from services.ocr.base import ReconstructedLine

class PharmaDictionary:
    LABEL_PATTERNS: Dict[str, List[str]] = {
        'EXPIRY_DATE': ['EXP', 'EXP.', 'EXP DATE', 'EXPIRY', 'EXPIRY DATE', 'USE BEFORE', 'USE BY', 'VALID THRU', 'BEST BEFORE', 'EXP.DATE', 'VALID UNTIL'],
        'MANUFACTURING_DATE': ['MFG', 'MFD', 'MFG DATE', 'MFD DATE', 'MFG.DT', 'MFD.DT', 'MANUFACTURED', 'DATE OF MFG', 'DATE OF MANUFACTURE', 'D.O.M'],
        'BATCH_NUMBER': ['B.NO', 'B.NO.', 'B.N.', 'BATCH', 'BATCH NO', 'BATCH NO.', 'BATCH NUMBER', 'LOT', 'LOT NO', 'LOT NO.', 'LOT NUMBER', 'LOT#', 'BATCH#'],
        'MRP': ['M.R.P', 'M.R.P.', 'MRP', 'MRP ₹', 'MRP RS', 'MRP RS.', 'MAX RETAIL PRICE', 'INCL. OF ALL TAXES', 'PRICE'],
        'MANUFACTURER': ['MFG BY', 'MFG. BY', 'MFD BY', 'MFD. BY', 'MANUFACTURED BY', 'MARKETED BY', 'MKD. BY', 'MKD BY', 'DISTRIBUTED BY', 'DIST. BY'],
        'EXPIRY_DATE': ['EXP', 'EXP.', 'EXP DATE', 'EXPIRY', 'EXPIRY DATE', 'USE BEFORE', 'USE BY', 'VALID THRU', 'BEST BEFORE', 'EXP.DATE', 'VALID UNTIL'],
        'MANUFACTURING_DATE': ['MFG DATE', 'MFD DATE', 'MFG.DT', 'MFD.DT', 'MANUFACTURED', 'DATE OF MFG', 'DATE OF MANUFACTURE', 'D.O.M', 'MFG', 'MFD'],
        'BATCH_NUMBER': ['B.NO', 'B.NO.', 'B.N.', 'BATCH', 'BATCH NO', 'BATCH NO.', 'BATCH NUMBER', 'LOT', 'LOT NO', 'LOT NO.', 'LOT NUMBER', 'LOT#', 'BATCH#'],
        'COMPOSITION': ['EACH TABLET CONTAINS', 'EACH CAPSULE CONTAINS', 'EACH ML CONTAINS', 'EACH 5 ML CONTAINS', 'COMPOSITION', 'CONTAINS', 'ACTIVE INGREDIENT', 'INGREDIENTS'],
        'STORAGE': ['STORE IN', 'STORE AT', 'STORE BELOW', 'KEEP IN', 'DO NOT STORE ABOVE', 'PROTECT FROM', 'KEEP AWAY FROM'],
        'PRESCRIPTION': ['RX', 'SCHEDULE H', 'SCHEDULE H1', 'SCHEDULE X', 'PRESCRIPTION DRUG', 'TO BE SOLD BY RETAIL', 'NOT TO BE SOLD'],
        'WARNING': ['KEEP OUT OF REACH', 'NOT FOR', 'CAUTION', 'WARNING', 'SIDE EFFECTS', 'CONSULT']
    }
    
    DOSAGE_FORMS: List[str] = [
        'TABLET', 'CAPSULE', 'SYRUP', 'INJECTION', 'CREAM', 'OINTMENT', 'GEL', 'DROPS', 'LOTION', 'POWDER', 'SOLUTION', 'SUSPENSION'
    ]

    STRENGTH_PATTERN = re.compile(r'\b(\d+(?:\.\d+)?)\s*(mg|g|mcg|ml|%)\b', re.IGNORECASE)
    DATE_PATTERN = re.compile(r'\b(?:\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{1,2}[/.-]\d{2,4}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[-.,\s]?\d{2,4})\b', re.IGNORECASE)
    MRP_PATTERN = re.compile(r'(?:Rs\.?|₹|INR)\s*(\d+(?:\.\d{1,2})?)', re.IGNORECASE)
    BATCH_PATTERN = re.compile(r'\b([A-Z0-9-]{3,20})\b', re.IGNORECASE)
    BATCH_LABEL_PATTERN = re.compile(r'(?:batch\s*(?:no|number|\.)?|b\.?\s*no\.?|lot\s*(?:no|\.)?)\s*[:.\-]?\s*([A-Za-z0-9\-\/]{3,20})', re.IGNORECASE)
    PACK_SIZE_PATTERN = re.compile(r'\b(\d+)\s*(?:tablets|capsules|ml|gm|strips?|vials?|ampoules?)\b', re.IGNORECASE)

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
        for category, patterns in cls.LABEL_PATTERNS.items():
            if upper_text in patterns or any(upper_text.startswith(p) for p in patterns):
                return category
                
        return None

    @classmethod
    def find_label_value_pairs(cls, lines: List[ReconstructedLine]) -> List[Dict[str, Any]]:
        """Finds labels and their corresponding values using spatial proximity."""
        pairs = []
        for i, line in enumerate(lines):
            category = cls.is_label(line.text)
            if category:
                value_text = None
                value_bbox = None
                
                if ':' in line.text:
                    parts = line.text.split(':', 1)
                    if len(parts) > 1 and parts[1].strip():
                        value_text = parts[1].strip()
                        value_bbox = line.bounding_box
                        
                if not value_text and i + 1 < len(lines):
                    next_line = lines[i + 1]
                    if next_line.bounding_box.y - (line.bounding_box.y + line.bounding_box.height) < 0.05:
                        value_text = next_line.text
                        value_bbox = next_line.bounding_box
                
                if value_text:
                    pairs.append({
                        'label_text': line.text,
                        'label_category': category,
                        'value_text': value_text,
                        'value_bbox': value_bbox.to_dict() if value_bbox else None
                    })
                    
        return pairs
