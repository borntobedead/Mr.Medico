from datetime import datetime
from database import db

class Notification(db.Model):
    __tablename__ = 'notifications'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    medicine_id = db.Column(db.Integer, db.ForeignKey('medicines.id', ondelete='CASCADE'), nullable=True, index=True)
    
    type = db.Column(db.String(50), nullable=False, index=True)
    message = db.Column(db.String(255), nullable=False)
    is_read = db.Column(db.Boolean, default=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    @property
    def icon(self) -> str:
        if self.type == 'EXPIRED':
            return 'fas fa-skull-crossbones text-danger'
        elif self.type == 'EXPIRY_1_DAY':
            return 'fas fa-exclamation-circle text-danger'
        elif self.type == 'EXPIRY_7_DAYS':
            return 'fas fa-exclamation-triangle text-warning'
        elif self.type == 'EXPIRY_30_DAYS':
            return 'fas fa-clock text-info'
        elif self.type == 'LOW_STOCK':
            return 'fas fa-battery-quarter text-warning'
        return 'fas fa-bell text-primary'
        
    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'user_id': self.user_id,
            'medicine_id': self.medicine_id,
            'medicine_name': self.medicine.name if self.medicine else None,
            'type': self.type,
            'message': self.message,
            'is_read': self.is_read,
            'created_at': self.created_at.isoformat(),
            'icon': self.icon
        }
        
    def __repr__(self):
        return f'<Notification {self.type}: {self.message}>'
