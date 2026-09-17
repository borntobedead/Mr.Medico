import hashlib
from datetime import datetime, timezone, timedelta
from database import db

class UserSession(db.Model):
    __tablename__ = 'user_sessions'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    session_token_hash = db.Column(db.String(64), unique=True, nullable=False, index=True)
    device_name = db.Column(db.String(150), default='Unknown Device')
    browser = db.Column(db.String(80), default='Unknown Browser')
    os = db.Column(db.String(80), default='Unknown OS')
    ip_address = db.Column(db.String(45), default='127.0.0.1')
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    last_active_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    expires_at = db.Column(db.DateTime, nullable=False)
    is_revoked = db.Column(db.Boolean, default=False, nullable=False, index=True)
    
    @staticmethod
    def hash_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode('utf-8')).hexdigest()
        
    def is_valid(self) -> bool:
        if self.is_revoked:
            return False
        now = datetime.now(timezone.utc)
        exp = self.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        return exp > now

    def revoke(self):
        self.is_revoked = True
        
    def touch(self):
        self.last_active_at = datetime.now(timezone.utc)
        
    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'device_name': self.device_name,
            'browser': self.browser,
            'os': self.os,
            'ip_address': self.ip_address,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'last_active_at': self.last_active_at.isoformat() if self.last_active_at else None,
            'expires_at': self.expires_at.isoformat() if self.expires_at else None,
            'is_revoked': self.is_revoked
        }
