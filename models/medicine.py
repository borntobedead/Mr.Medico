from datetime import datetime, date
from database import db

class Medicine(db.Model):
    __tablename__ = 'medicines'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    family_member_id = db.Column(db.Integer, db.ForeignKey('family_members.id', ondelete='SET NULL'), nullable=True, index=True)
    
    name = db.Column(db.String(150), nullable=False, index=True)
    generic_name = db.Column(db.String(150), default='', index=True)
    brand_name = db.Column(db.String(150), default='')
    manufacturer = db.Column(db.String(150), default='')
    category = db.Column(db.String(50), default='tablet', index=True)
    dosage = db.Column(db.String(80), default='')
    form = db.Column(db.String(50), default='tablet')
    
    quantity = db.Column(db.Integer, default=1, nullable=False)
    minimum_stock = db.Column(db.Integer, default=5, nullable=False)
    
    batch_number = db.Column(db.String(80), default='', index=True)
    manufacturing_date = db.Column(db.Date, nullable=True)
    expiry_date = db.Column(db.Date, nullable=False, index=True)
    
    storage_condition = db.Column(db.String(150), default='Store in a cool, dry place away from direct sunlight')
    prescription_required = db.Column(db.Boolean, default=False)
    image_path = db.Column(db.String(255), nullable=True)
    notes = db.Column(db.Text, default='')
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    notifications = db.relationship('Notification', backref='medicine', lazy='dynamic', cascade='all, delete-orphan')
    batches = db.relationship('Batch', backref='medicine', lazy='dynamic', cascade='all, delete-orphan', order_by='Batch.expiry_date.asc()')
    timeline_events = db.relationship('MedicineTimeline', backref='medicine', lazy='dynamic', cascade='all, delete-orphan', order_by='MedicineTimeline.created_at.desc()')
    
    @property
    def days_until_expiry(self) -> int:
        """Calculate signed days remaining until expiry from today."""
        return (self.expiry_date - date.today()).days
        
    @property
    def expiry_status(self) -> str:
        """Deterministic status: EXPIRED, EXPIRING_TODAY, EXPIRING_WITHIN_7_DAYS, EXPIRING_WITHIN_30_DAYS, EXPIRING_WITHIN_90_DAYS, SAFE."""
        days = self.days_until_expiry
        if days < 0:
            return 'EXPIRED'
        elif days == 0:
            return 'EXPIRING_TODAY'
        elif 1 <= days <= 7:
            return 'EXPIRING_WITHIN_7_DAYS'
        elif 8 <= days <= 30:
            return 'EXPIRING_WITHIN_30_DAYS'
        elif 31 <= days <= 90:
            return 'EXPIRING_WITHIN_90_DAYS'
        else:
            return 'SAFE'
            
    @property
    def status_label(self) -> str:
        """User-friendly status text."""
        days = self.days_until_expiry
        if days < 0:
            return f"Expired ({abs(days)} days ago)"
        elif days == 0:
            return "Expires Today"
        elif days == 1:
            return "Expires Tomorrow"
        elif days <= 7:
            return f"Expires in {days} days"
        elif days <= 30:
            return f"Expires in {days} days"
        else:
            return f"Safe ({days} days left)"
            
    @property
    def status_badge_class(self) -> str:
        """Bootstrap badge class based on deterministic expiry status."""
        status = self.expiry_status
        if status in ('EXPIRED', 'EXPIRING_TODAY'):
            return 'bg-danger text-white'
        elif status == 'EXPIRING_WITHIN_7_DAYS':
            return 'bg-warning text-dark'
        elif status == 'EXPIRING_WITHIN_30_DAYS':
            return 'bg-info text-dark'
        elif status == 'EXPIRING_WITHIN_90_DAYS':
            return 'bg-primary text-white'
        else:
            return 'bg-success text-white'
            
    @property
    def stock_status(self) -> str:
        """Deterministic stock status: OUT_OF_STOCK, LOW_STOCK, IN_STOCK."""
        if self.quantity <= 0:
            return 'OUT_OF_STOCK'
        elif self.quantity <= self.minimum_stock:
            return 'LOW_STOCK'
        else:
            return 'IN_STOCK'
            
    @property
    def stock_badge_class(self) -> str:
        status = self.stock_status
        if status == 'OUT_OF_STOCK':
            return 'bg-danger text-white'
        elif status == 'LOW_STOCK':
            return 'bg-warning text-dark'
        else:
            return 'bg-success text-white'

    @property
    def total_quantity(self) -> int:
        """Total quantity across all batches or default quantity."""
        batches = self.batches.all()
        if batches:
            return sum(b.current_quantity for b in batches)
        return self.quantity

    @property
    def earliest_expiry(self):
        """Earliest expiry date across batches or medicine expiry date."""
        earliest_batch = self.batches.first()
        if earliest_batch:
            return earliest_batch.expiry_date
        return self.expiry_date

    @property
    def is_expired(self) -> bool:
        """Whether the medicine is expired."""
        return self.expiry_status == 'EXPIRED'

    @property
    def is_low_stock(self) -> bool:
        """Whether the medicine is low stock or out of stock."""
        return self.stock_status in ('LOW_STOCK', 'OUT_OF_STOCK')
            
    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'user_id': self.user_id,
            'family_member_id': self.family_member_id,
            'family_member_name': self.family_member.name if self.family_member else 'Unassigned',
            'name': self.name,
            'generic_name': self.generic_name,
            'brand_name': self.brand_name,
            'manufacturer': self.manufacturer,
            'category': self.category,
            'dosage': self.dosage,
            'form': self.form,
            'quantity': self.quantity,
            'minimum_stock': self.minimum_stock,
            'batch_number': self.batch_number,
            'manufacturing_date': self.manufacturing_date.isoformat() if self.manufacturing_date else None,
            'expiry_date': self.expiry_date.isoformat() if self.expiry_date else None,
            'storage_condition': self.storage_condition,
            'prescription_required': self.prescription_required,
            'image_path': self.image_path,
            'notes': self.notes,
            'days_until_expiry': self.days_until_expiry,
            'expiry_status': self.expiry_status,
            'status_label': self.status_label,
            'stock_status': self.stock_status,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }
        
    def __repr__(self):
        return f'<Medicine {self.name} (Exp: {self.expiry_date}, Qty: {self.quantity})>'
