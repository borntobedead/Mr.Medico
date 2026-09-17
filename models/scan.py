from datetime import datetime
from database import db

class ScanRecord(db.Model):
    __tablename__ = 'scan_records'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    medicine_id = db.Column(db.Integer, db.ForeignKey('medicines.id', ondelete='SET NULL'), nullable=True, index=True)
    
    scan_type = db.Column(db.String(50), default='OCR') # 'BARCODE', 'QR', 'OCR', 'HYBRID'
    barcode_data = db.Column(db.String(100), nullable=True)
    raw_text = db.Column(db.Text, default='')
    confidence_score = db.Column(db.Integer, default=85) # 0 to 100
    
    verification_status = db.Column(db.String(50), default='PENDING_VERIFICATION') # PENDING_VERIFICATION, VERIFIED, MANUALLY_CORRECTED
    image_path = db.Column(db.String(255), nullable=True)
    extracted_json = db.Column(db.Text, default='{}')
    quality_notes = db.Column(db.String(255), default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    verified_at = db.Column(db.DateTime, nullable=True)

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'medicine_id': self.medicine_id,
            'scan_type': self.scan_type,
            'barcode_data': self.barcode_data,
            'confidence_score': self.confidence_score,
            'verification_status': self.verification_status,
            'quality_notes': self.quality_notes,
            'image_path': self.image_path,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else '',
            'verified_at': self.verified_at.strftime('%Y-%m-%d %H:%M:%S') if self.verified_at else None
        }
