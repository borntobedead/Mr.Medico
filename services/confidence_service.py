from typing import List, Dict, Any, Optional
from services.ocr.base import FieldEvidence

class ConfidenceService:
    @classmethod
    def calculate_field_confidence(cls, field_name: str,
                                    ocr_confidence: float,
                                    rule_match_quality: float,
                                    source_count: int,
                                    spatial_evidence: float,
                                    high_threshold: int = 90,
                                    medium_threshold: int = 70) -> Dict[str, Any]:
        """Weighted combination of evidence signals."""
        w_ocr = 0.4
        w_rule = 0.3
        w_source = 0.1
        w_spatial = 0.2
        
        source_score = min(source_count / 2.0, 1.0)
        
        confidence = (
            ocr_confidence * w_ocr +
            rule_match_quality * w_rule +
            source_score * w_source +
            spatial_evidence * w_spatial
        ) * 100
        
        status = cls.determine_status(confidence, high_threshold, medium_threshold)
        if confidence < 10:
            status = 'NOT_READABLE'
            
        return {
            'confidence': confidence / 100.0,
            'status': status
        }
    
    @classmethod
    def calculate_overall_confidence(cls, field_evidences: List[FieldEvidence],
                                      critical_fields: List[str] = None) -> float:
        """Weighted average with critical fields."""
        weights = {
            'medicine_name': 0.25,
            'expiry_date': 0.25,
            'batch_number': 0.10,
            'manufacturer': 0.10,
            'strength': 0.10,
            'generic_name': 0.05,
            'dosage_form': 0.05,
            'mrp': 0.05,
            'pack_size': 0.05
        }
        
        if not field_evidences:
            return 0.0
            
        total_weight = 0.0
        weighted_sum = 0.0
        
        for ev in field_evidences:
            w = weights.get(ev.field_name, 0.0)
            if w > 0:
                weighted_sum += ev.confidence * w
                total_weight += w
                
        if total_weight > 0:
            return weighted_sum / total_weight
            
        return sum(e.confidence for e in field_evidences) / len(field_evidences)
    
    @classmethod
    def determine_status(cls, confidence: float,
                          high_threshold: int = 90,
                          medium_threshold: int = 70) -> str:
        """Returns HIGH, MEDIUM, LOW, or NOT_READABLE."""
        if confidence >= high_threshold:
            return 'HIGH'
        elif confidence >= medium_threshold:
            return 'MEDIUM'
        else:
            return 'LOW'
    
    @classmethod
    def get_fields_needing_review(cls, field_evidences: List[FieldEvidence],
                                    threshold: int = 70) -> List[str]:
        """Returns field names with confidence below threshold."""
        return [
            ev.field_name for ev in field_evidences
            if ev.confidence * 100 < threshold
        ]
