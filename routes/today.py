from datetime import date, timedelta
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from database import db
from models.medicine import Medicine
from models.scan import ScanRecord
from models.timeline import MedicineTimeline

today_bp = Blueprint('today', __name__)

@today_bp.route('/today')
@login_required
def index():
    today = date.today()
    week_ahead = today + timedelta(days=7)
    
    # 1. Expired Medicines requiring immediate disposal
    expired = Medicine.query.filter(
        Medicine.user_id == current_user.id,
        Medicine.expiry_date < today
    ).order_by(Medicine.expiry_date.asc()).all()
    
    # 2. Expiring Today
    expiring_today = Medicine.query.filter(
        Medicine.user_id == current_user.id,
        Medicine.expiry_date == today
    ).all()
    
    # 3. Expiring Within 7 Days
    expiring_soon = Medicine.query.filter(
        Medicine.user_id == current_user.id,
        Medicine.expiry_date > today,
        Medicine.expiry_date <= week_ahead
    ).order_by(Medicine.expiry_date.asc()).all()
    
    # 4. Low or Zero Stock
    low_stock = Medicine.query.filter(
        Medicine.user_id == current_user.id,
        Medicine.quantity <= Medicine.minimum_stock
    ).order_by(Medicine.quantity.asc()).all()
    
    # 5. Scans Pending Verification
    pending_scans = ScanRecord.query.filter(
        ScanRecord.user_id == current_user.id,
        ScanRecord.verification_status == 'PENDING_VERIFICATION'
    ).order_by(ScanRecord.created_at.desc()).limit(5).all()
    
    total_actions = len(expired) + len(expiring_today) + len(expiring_soon) + len(low_stock) + len(pending_scans)
    
    return render_template(
        'today/index.html',
        today=today,
        expired=expired,
        expiring_today=expiring_today,
        expiring_soon=expiring_soon,
        low_stock=low_stock,
        pending_scans=pending_scans,
        total_actions=total_actions
    )

@today_bp.route('/today/dispose/<int:medicine_id>', methods=['POST'])
@login_required
def dispose_medicine(medicine_id: int):
    med = Medicine.query.filter_by(id=medicine_id, user_id=current_user.id).first_or_404()
    med_name = med.name
    MedicineTimeline.record(med.id, current_user.id, 'DISPOSED', f"Expired medicine '{med_name}' safely disposed")
    db.session.delete(med)
    db.session.commit()
    flash(f"Expired medicine '{med_name}' marked as safely disposed.", 'success')
    return redirect(url_for('today.index'))
