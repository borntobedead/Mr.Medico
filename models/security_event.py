from datetime import datetime
from database import db

class SecurityEvent(db.Model):
    __tablename__ = 'security_events'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True, index=True)
    
    event_type = db.Column(db.String(100), nullable=False, index=True) # FAILED_LOGIN, RATE_LIMIT, IDOR_ATTEMPT, etc.
    severity = db.Column(db.String(20), default='LOW', index=True) # INFO, LOW, MEDIUM, HIGH, CRITICAL
    ip_address = db.Column(db.String(64), default='127.0.0.1')
    user_agent = db.Column(db.String(255), default='')
    details = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'event_type': self.event_type,
            'severity': self.severity,
            'ip_address': self.ip_address,
            'user_agent': self.user_agent,
            'details': self.details,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S')
        }
