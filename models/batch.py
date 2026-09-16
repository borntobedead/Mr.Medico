from datetime import datetime, date
from database import db

class Batch(db.Model):
    __tablename__ = 'batches'
    
    id = db.Column(db.Integer, primary_key=True)
    medicine_id = db.Column(db.Integer, db.ForeignKey('medicines.id', ondelete='CASCADE'), nullable=False, index=True)
    batch_number = db.Column(db.String(80), nullable=False, index=True)
    manufacturing_date = db.Column(db.Date, nullable=True)
    expiry_date = db.Column(db.Date, nullable=False, index=True)
    
    initial_quantity = db.Column(db.Integer, default=1, nullable=False)
    current_quantity = db.Column(db.Integer, default=1, nullable=False)
    recall_status = db.Column(db.Boolean, default=False, nullable=False)
    notes = db.Column(db.Text, default='')
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def is_expired(self) -> bool:
        return self.expiry_date < date.today()

    @property
    def days_until_expiry(self) -> int:
        return (self.expiry_date - date.today()).days

    def to_dict(self):
        return {
            'id': self.id,
            'medicine_id': self.medicine_id,
            'batch_number': self.batch_number,
            'manufacturing_date': self.manufacturing_date.isoformat() if self.manufacturing_date else None,
            'expiry_date': self.expiry_date.isoformat() if self.expiry_date else None,
            'initial_quantity': self.initial_quantity,
            'current_quantity': self.current_quantity,
            'recall_status': self.recall_status,
            'is_expired': self.is_expired,
            'days_until_expiry': self.days_until_expiry
        }
