import json
from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, Response
from flask_login import login_required, current_user, logout_user
from database import db
from models.user import User
from models.medicine import Medicine
from models.family import FamilyMember
from models.notification import Notification
from models.security_event import SecurityEvent
from services.security_service import SecurityService

security_bp = Blueprint('security', __name__)

@security_bp.route('/security')
@login_required
def index():
    health = SecurityService.get_security_health()
    events = SecurityEvent.query.filter(
        (SecurityEvent.user_id == current_user.id) | (SecurityEvent.user_id == None)
    ).order_by(SecurityEvent.created_at.desc()).limit(25).all()
    
    event_counts = {
        'total': len(events),
        'critical': sum(1 for e in events if e.severity == 'CRITICAL'),
        'high': sum(1 for e in events if e.severity == 'HIGH'),
        'medium': sum(1 for e in events if e.severity == 'MEDIUM'),
        'low_info': sum(1 for e in events if e.severity in ('LOW', 'INFO'))
    }
    
    return render_template(
        'security/index.html',
        health=health,
        events=events,
        event_counts=event_counts
    )

@security_bp.route('/privacy')
@login_required
def privacy():
    medicines_count = Medicine.query.filter_by(user_id=current_user.id).count()
    family_count = FamilyMember.query.filter_by(user_id=current_user.id).count()
    notifs_count = Notification.query.filter_by(user_id=current_user.id).count()
    
    return render_template(
        'security/privacy.html',
        medicines_count=medicines_count,
        family_count=family_count,
        notifs_count=notifs_count
    )

@security_bp.route('/privacy/export')
@login_required
def export_data():
    """Exports user's complete data vault in standard JSON format (GDPR/DPDP compliance)."""
    medicines = Medicine.query.filter_by(user_id=current_user.id).all()
    family = FamilyMember.query.filter_by(user_id=current_user.id).all()
    notifications = Notification.query.filter_by(user_id=current_user.id).all()
    
    data_vault = {
        'export_metadata': {
            'application': 'Mr. Medico Smart Medicine Management',
            'exported_at': datetime.utcnow().isoformat(),
            'user_id': current_user.id,
            'username': current_user.username,
            'email': current_user.email
        },
        'medicines': [m.to_dict() for m in medicines],
        'family_profiles': [f.to_dict() for f in family],
        'notifications': [n.to_dict() for n in notifications]
    }
    
    SecurityService.log_event(
        event_type='DATA_EXPORTED',
        severity='INFO',
        user_id=current_user.id,
        ip_address=request.remote_addr or '127.0.0.1',
        details="User initiated full privacy data archive download"
    )
    
    json_bytes = json.dumps(data_vault, indent=2).encode('utf-8')
    filename = f"mr_medico_data_export_{current_user.username}_{datetime.utcnow().strftime('%Y%m%d')}.json"
    
    return Response(
        json_bytes,
        mimetype='application/json',
        headers={'Content-Disposition': f'attachment;filename={filename}'}
    )

@security_bp.route('/privacy/delete-account', methods=['POST'])
@login_required
def delete_account():
    """Permanently purges the user's account and all associated data."""
    password = request.form.get('password', '')
    confirmation = request.form.get('confirmation', '')
    
    if confirmation != 'DELETE':
        flash("You must type 'DELETE' to confirm account deletion.", 'danger')
        return redirect(url_for('security.privacy'))
        
    if not current_user.check_password(password):
        SecurityService.log_event(
            event_type='ACCOUNT_DELETION_FAILED',
            severity='HIGH',
            user_id=current_user.id,
            ip_address=request.remote_addr or '127.0.0.1',
            details="Account deletion rejected due to invalid password"
        )
        flash('Incorrect password. Account deletion aborted.', 'danger')
        return redirect(url_for('security.privacy'))
        
    user_id = current_user.id
    username = current_user.username
    
    SecurityService.log_event(
        event_type='ACCOUNT_PURGED',
        severity='CRITICAL',
        user_id=user_id,
        ip_address=request.remote_addr or '127.0.0.1',
        details=f"User account '{username}' permanently purged by user request"
    )
    
    logout_user()
    user = User.query.get(user_id)
    if user:
        db.session.delete(user)
        db.session.commit()
        
    flash('Your account and all associated medicine records have been permanently deleted.', 'info')
    return redirect(url_for('auth.login'))
