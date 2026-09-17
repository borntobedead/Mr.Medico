import re
from typing import Dict, Any, List
from services.pharma_dictionary import PharmaDictionary
from services.date_extraction_service import DateExtractionService

class FieldValidationService:
    @classmethod
    def validate_extraction(cls, extraction: Dict[str, Any]) -> Dict[str, Any]:
        """Cross-field validation."""
        issues = []
        
        if 'medicine' in extraction:
            med = extraction['medicine']
            
            mfg = med.get('manufacturing_date', {})
            exp = med.get('expiry_date', {})
            
            if mfg and exp and isinstance(mfg, dict) and isinstance(exp, dict):
                mfg_val = mfg.get('value')
                exp_val = exp.get('value')
                
                if mfg_val and exp_val:
                    date_val = DateExtractionService.validate_date_relationship(mfg_val, exp_val)
                    if not date_val['valid']:
                        for issue in date_val['issues']:
                            issues.append({'field': 'dates', 'issue': issue, 'severity': 'high'})
            
            confusions = cls.check_field_confusion(med)
            issues.extend(confusions)
            
        return {
            'valid': len(issues) == 0,
            'issues': issues
        }
    
    @classmethod
    def validate_strength(cls, strength_text: str) -> Dict[str, Any]:
        """Validates strength format."""
        if not strength_text:
            return {'valid': False, 'value': None, 'unit': None, 'raw_text': strength_text}
            
        match = re.search(r'\b(\d+(?:\.\d+)?)\s*(mg|g|mcg|ml|%)\b', strength_text, re.IGNORECASE)
        if match:
            num = float(match.group(1))
            val = int(num) if num.is_integer() else num
            return {
                'valid': True, 
                'value': val, 
                'unit': match.group(2).lower(),
                'raw_text': strength_text
            }
            
        return {'valid': False, 'value': None, 'unit': None, 'raw_text': strength_text}
    
    @classmethod
    def validate_batch_number(cls, batch: str) -> Dict[str, Any]:
        """Alphanumeric with hyphens/slashes, 3-20 chars"""
        if not batch:
            return {'valid': False, 'clean_batch': '', 'raw_text': batch}
            
        clean = batch.strip()
        is_valid = bool(re.fullmatch(r'[A-Za-z0-9\-/]{3,20}', clean))
        return {'valid': is_valid, 'clean_batch': clean, 'raw_text': batch}
    
    @classmethod
    def validate_mrp(cls, mrp_text: str) -> Dict[str, Any]:
        """Indian currency patterns"""
        if not mrp_text:
            return {'valid': False, 'value': None, 'raw_text': mrp_text}
            
        match = PharmaDictionary.MRP_PATTERN.search(mrp_text)
        if match:
            try:
                val = float(match.group(1))
                return {
                    'valid': True,
                    'value': val,
                    'amount': val,
                    'raw_text': mrp_text
                }
            except ValueError:
                pass
                
        return {'valid': False, 'value': None, 'raw_text': mrp_text}
    
    @classmethod
    def validate_pack_size(cls, pack_text: str) -> Dict[str, Any]:
        """e.g., '10 tablets', '100 ml'"""
        if not pack_text:
            return {'valid': False, 'value': None, 'unit': None, 'raw_text': pack_text}
            
        match = PharmaDictionary.PACK_SIZE_PATTERN.search(pack_text)
        if match:
            return {
                'valid': True,
                'value': int(match.group(1)),
                'unit': pack_text[match.end():].strip().lower(),
                'raw_text': pack_text
            }
            
        return {'valid': False, 'value': None, 'unit': None, 'raw_text': pack_text}
    
    @classmethod
    def check_field_confusion(cls, extraction: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Checks if strength was confused with MRP/qty/batch/date"""
        issues = []
        
        strength = extraction.get('strength')
        if strength and isinstance(strength, dict) and strength.get('value'):
            val = strength['value']
            
            if PharmaDictionary.MRP_PATTERN.search(val):
                issues.append({'field': 'strength', 'issue': 'Strength contains MRP pattern', 'severity': 'medium'})
                
            if PharmaDictionary.DATE_PATTERN.search(val):
                issues.append({'field': 'strength', 'issue': 'Strength contains Date pattern', 'severity': 'high'})
                
        return issues
