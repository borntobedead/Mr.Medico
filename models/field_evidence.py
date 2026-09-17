"""MedicineFieldEvidence — stores per-field extraction evidence with
bounding boxes, source provenance, and confidence scores."""

from datetime import datetime
from database import db


class MedicineFieldEvidence(db.Model):
    __tablename__ = 'medicine_field_evidence'

    id = db.Column(db.Integer, primary_key=True)
    scan_id = db.Column(db.Integer, db.ForeignKey('scan_records.id', ondelete='CASCADE'),
                        nullable=False, index=True)

    field_name = db.Column(db.String(50), nullable=False, index=True)
    field_value = db.Column(db.String(500), nullable=True)
    raw_text = db.Column(db.Text, default='')
    source = db.Column(db.String(30), default='ocr')  # ocr, vision, barcode, rules, user
    confidence = db.Column(db.Float, default=0.0)      # 0.0 to 1.0
    bounding_box_json = db.Column(db.Text, default='')  # JSON: {x, y, width, height}
    semantic_category = db.Column(db.String(50), default='')

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'scan_id': self.scan_id,
            'field_name': self.field_name,
            'field_value': self.field_value,
            'raw_text': self.raw_text,
            'source': self.source,
            'confidence': round(self.confidence, 3) if self.confidence else 0.0,
            'bounding_box_json': self.bounding_box_json,
            'semantic_category': self.semantic_category,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else '',
        }
