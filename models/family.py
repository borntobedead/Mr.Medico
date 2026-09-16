from datetime import datetime
from database import db

class FamilyMember(db.Model):
    __tablename__ = 'family_members'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    name = db.Column(db.String(80), nullable=False)
    relationship = db.Column(db.String(50), default='Other')  # Me, Mother, Father, Child, Spouse, Other
    notes = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    medicines = db.relationship('Medicine', backref='family_member', lazy='dynamic')
    
    def __repr__(self):
        return f'<FamilyMember {self.name} ({self.relationship})>'
