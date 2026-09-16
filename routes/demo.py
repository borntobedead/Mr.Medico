from datetime import date, timedelta
from flask import Blueprint, redirect, url_for, flash, request
from flask_login import login_required, current_user
from database import db
from models.medicine import Medicine
from models.family import FamilyMember
from services.notification_service import NotificationService

demo_bp = Blueprint('demo', __name__)

@demo_bp.route('/demo/load', methods=['POST'])
@login_required
def load_sample_data():
    today = date.today()
    
    # 1. Ensure sample family members exist
    mom = FamilyMember.query.filter_by(user_id=current_user.id, name="Anita (Mother)").first()
    if not mom:
        mom = FamilyMember(user_id=current_user.id, name="Anita (Mother)", relationship="Mother", notes="BP & diabetes medication")
        db.session.add(mom)
        
    dad = FamilyMember.query.filter_by(user_id=current_user.id, name="Rajesh (Father)").first()
    if not dad:
        dad = FamilyMember(user_id=current_user.id, name="Rajesh (Father)", relationship="Father", notes="Cardiac & arthritis care")
        db.session.add(dad)
        
    db.session.commit()
    
    # Sample medicines covering all deterministic expiry & stock states
    sample_medicines = [
        # 1. Safe Tablet
        {
            'name': 'Dolo 650',
            'generic_name': 'Paracetamol',
            'brand_name': 'Dolo',
            'manufacturer': 'Micro Labs Ltd',
            'category': 'tablet',
            'dosage': '650mg',
            'form': 'Strip',
            'quantity': 15,
            'minimum_stock': 5,
            'batch_number': 'DL2026A',
            'manufacturing_date': today - timedelta(days=90),
            'expiry_date': today + timedelta(days=365),  # Safe
            'storage_condition': 'Store below 30°C in dry place',
            'prescription_required': False,
            'notes': '[DEMO DATA] Mild fever & headache relief for family cabinet.',
            'family_member_id': None
        },
        # 2. Expiring in 4 days (Critical Warning)
        {
            'name': 'Augmentin 625 Duo',
            'generic_name': 'Amoxicillin & Clavulanate Potassium',
            'brand_name': 'Augmentin',
            'manufacturer': 'GlaxoSmithKline',
            'category': 'tablet',
            'dosage': '625mg',
            'form': 'Strip',
            'quantity': 6,
            'minimum_stock': 4,
            'batch_number': 'AG9842',
            'manufacturing_date': today - timedelta(days=200),
            'expiry_date': today + timedelta(days=4),  # Expiring in 4 days!
            'storage_condition': 'Store in original packaging to protect from moisture',
            'prescription_required': True,
            'notes': '[DEMO DATA] Complete antibiotic course prescribed for father.',
            'family_member_id': dad.id if dad else None
        },
        # 3. Expiring in 18 days (Amber Warning)
        {
            'name': 'Benadryl Cough Syrup',
            'generic_name': 'Diphenhydramine HCl',
            'brand_name': 'Benadryl',
            'manufacturer': 'Johnson & Johnson',
            'category': 'syrup',
            'dosage': '100ml',
            'form': 'Bottle',
            'quantity': 2,
            'minimum_stock': 1,
            'batch_number': 'BN1044',
            'manufacturing_date': today - timedelta(days=340),
            'expiry_date': today + timedelta(days=18),  # Expiring in 18 days
            'storage_condition': 'Do not freeze. Keep bottle tightly closed.',
            'prescription_required': False,
            'notes': '[DEMO DATA] Nighttime cough suppressant.',
            'family_member_id': None
        },
        # 4. Already Expired (Red Alert)
        {
            'name': 'Cetirizine 10mg',
            'generic_name': 'Cetirizine Hydrochloride',
            'brand_name': 'Cetzine',
            'manufacturer': 'Dr. Reddy Laboratories',
            'category': 'tablet',
            'dosage': '10mg',
            'form': 'Strip',
            'quantity': 8,
            'minimum_stock': 5,
            'batch_number': 'CZ7721',
            'manufacturing_date': today - timedelta(days=450),
            'expiry_date': today - timedelta(days=12),  # Expired 12 days ago!
            'storage_condition': 'Store away from heat and light',
            'prescription_required': False,
            'notes': '[DEMO DATA] Allergy relief. Expired — earmarked for disposal.',
            'family_member_id': None
        },
        # 5. Low Stock Item
        {
            'name': 'Metformin 500mg',
            'generic_name': 'Metformin HCl',
            'brand_name': 'Glycomet',
            'manufacturer': 'USV Pvt Ltd',
            'category': 'tablet',
            'dosage': '500mg',
            'form': 'Strip',
            'quantity': 2,  # Low stock (min: 10)
            'minimum_stock': 10,
            'batch_number': 'GL5509',
            'manufacturing_date': today - timedelta(days=60),
            'expiry_date': today + timedelta(days=240),
            'storage_condition': 'Store at 20°C to 25°C',
            'prescription_required': True,
            'notes': '[DEMO DATA] Daily blood glucose control for mother. Restock needed immediately!',
            'family_member_id': mom.id if mom else None
        },
        # 6. Out of Stock Item
        {
            'name': 'Electral ORS Powder',
            'generic_name': 'Oral Rehydration Salts',
            'brand_name': 'Electral',
            'manufacturer': 'FDC Limited',
            'category': 'powder',
            'dosage': '21.8g Sachet',
            'form': 'Box',
            'quantity': 0,  # Out of stock!
            'minimum_stock': 5,
            'batch_number': 'EL0988',
            'manufacturing_date': today - timedelta(days=30),
            'expiry_date': today + timedelta(days=300),
            'storage_condition': 'Store in a dry location',
            'prescription_required': False,
            'notes': '[DEMO DATA] Dehydration first-aid sachets.',
            'family_member_id': None
        },
        # 7. Safe Ointment
        {
            'name': 'Volini Pain Relief Gel',
            'generic_name': 'Diclofenac Diethylamine',
            'brand_name': 'Volini',
            'manufacturer': 'Sun Pharma',
            'category': 'cream',
            'dosage': '50g Tube',
            'form': 'Tube',
            'quantity': 3,
            'minimum_stock': 1,
            'batch_number': 'VL8231',
            'manufacturing_date': today - timedelta(days=40),
            'expiry_date': today + timedelta(days=400),
            'storage_condition': 'Replace cap tightly after use',
            'prescription_required': False,
            'notes': '[DEMO DATA] Topical joint pain relief.',
            'family_member_id': dad.id if dad else None
        },
        # 8. Inhaler
        {
            'name': 'Asthalin Inhaler',
            'generic_name': 'Salbutamol',
            'brand_name': 'Asthalin',
            'manufacturer': 'Cipla Ltd',
            'category': 'inhaler',
            'dosage': '100mcg (200 MDI)',
            'form': 'Canister',
            'quantity': 1,
            'minimum_stock': 1,
            'batch_number': 'AS1190',
            'manufacturing_date': today - timedelta(days=80),
            'expiry_date': today + timedelta(days=180),
            'storage_condition': 'Store below 30°C. Do not puncture canister.',
            'prescription_required': True,
            'notes': '[DEMO DATA] Asthma SOS inhaler.',
            'family_member_id': mom.id if mom else None
        }
    ]
    
    count_added = 0
    for data in sample_medicines:
        # Check if already loaded
        existing = Medicine.query.filter_by(user_id=current_user.id, name=data['name']).first()
        if not existing:
            m = Medicine(user_id=current_user.id, **data)
            db.session.add(m)
            count_added += 1
            
    db.session.commit()
    NotificationService.sync_user_notifications(current_user.id)
    
    flash(f'Demo Mode: Loaded {count_added} realistic sample medicines with simulated expiry and low-stock states!', 'success')
    return redirect(url_for('dashboard.view_dashboard'))

@demo_bp.route('/demo/clear', methods=['POST'])
@login_required
def clear_sample_data():
    demo_meds = Medicine.query.filter(
        Medicine.user_id == current_user.id,
        Medicine.notes.ilike('%[DEMO DATA]%')
    ).all()
    
    count = len(demo_meds)
    for m in demo_meds:
        db.session.delete(m)
        
    db.session.commit()
    flash(f'Demo Mode: Removed {count} sample medicines from your cabinet.', 'info')
    return redirect(url_for('dashboard.view_dashboard'))
