from datetime import datetime
from database import db

class MedicineTimeline(db.Model):
    __tablename__ = 'medicine_timelines'
    
    id = db.Column(db.Integer, primary_key=True)
    medicine_id = db.Column(db.Integer, db.ForeignKey('medicines.id', ondelete='CASCADE'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    
    action = db.Column(db.String(100), nullable=False) # e.g. 'CREATED', 'VERIFIED_OCR', 'QUANTITY_UPDATED', 'EXPIRY_REMINDER_SENT', 'PASSPORT_VIEWED'
    details = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    def to_dict(self):
        return {
            'id': self.id,
            'medicine_id': self.medicine_id,
            'user_id': self.user_id,
            'action': self.action,
            'details': self.details,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S')
        }

    @classmethod
    def record(cls, medicine_id: int, user_id: int, action: str, details: str = ''):
        try:
            event = cls(medicine_id=medicine_id, user_id=user_id, action=action, details=details)
            db.session.add(event)
            db.session.commit()
            return event
        except Exception:
            db.session.rollback()
            return None
