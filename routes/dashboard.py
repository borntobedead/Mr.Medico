from flask import Blueprint, render_template, redirect, url_for
from flask_login import login_required, current_user
from models.medicine import Medicine
from services.expiry_service import ExpiryService
from services.notification_service import NotificationService

dashboard_bp = Blueprint('dashboard', __name__)

@dashboard_bp.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard.view_dashboard'))
    return redirect(url_for('auth.login'))

@dashboard_bp.route('/dashboard')
@login_required
def view_dashboard():
    # Sync alerts seamlessly
    NotificationService.sync_user_notifications(current_user.id)
    
    summary = ExpiryService.get_dashboard_summary(current_user.id)
    expiring_soon = ExpiryService.get_medicines_expiring_soon(current_user.id, days_threshold=30, limit=6)
    low_stock = ExpiryService.get_low_stock_medicines(current_user.id, limit=6)
    recently_added = Medicine.query.filter_by(user_id=current_user.id).order_by(Medicine.created_at.desc()).limit(6).all()
    analytics = ExpiryService.get_analytics_breakdown(current_user.id)
    
    return render_template(
        'dashboard.html',
        summary=summary,
        expiring_soon=expiring_soon,
        low_stock=low_stock,
        recently_added=recently_added,
        analytics=analytics
    )
