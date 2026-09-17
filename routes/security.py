import json
from datetime import datetime, timezone
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, Response
from flask_login import login_required, current_user, logout_user
from database import db
from models.user import User
from models.medicine import Medicine
from models.family import FamilyMember
from models.notification import Notification
from models.security_event import SecurityEvent
from models.session import UserSession
from models.scan import ScanRecord
from models.field_evidence import MedicineFieldEvidence
from services.security_service import SecurityService
from services.auth_service import AuthService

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

@security_bp.route('/security/sessions')
@login_required
def sessions():
    user_sessions = UserSession.query.filter_by(user_id=current_user.id).order_by(UserSession.last_active_at.desc()).all()
    
    current_token = request.cookies.get('mr_medico_session')
    current_token_hash = UserSession.hash_token(current_token) if current_token else None
    
    sessions_data = []
    for s in user_sessions:
        s_dict = s.to_dict()
        s_dict['is_current'] = (s.session_token_hash == current_token_hash)
        s_dict['last_active_at'] = s.last_active_at
        s_dict['created_at'] = s.created_at
        s_dict['is_valid'] = s.is_valid
        sessions_data.append(s_dict)
        
    return render_template('security/sessions.html', sessions=sessions_data)

@security_bp.route('/security/sessions/revoke/<int:session_id>', methods=['POST'])
@login_required
def revoke_single_session(session_id):
    success = AuthService.revoke_session(session_id, current_user.id)
    if success:
        flash('Selected session has been revoked.', 'success')
    else:
        flash('Session not found or already inactive.', 'warning')
    return redirect(url_for('security.sessions'))

@security_bp.route('/security/sessions/revoke-others', methods=['POST'])
@login_required
def revoke_other_sessions():
    current_token = request.cookies.get('mr_medico_session')
    count = AuthService.revoke_all_other_sessions(current_user.id, current_raw_token=current_token)
    flash(f'Signed out {count} other active device session(s).', 'success')
    return redirect(url_for('security.sessions'))

@security_bp.route('/privacy')
@login_required
def privacy():
    medicines_count = Medicine.query.filter_by(user_id=current_user.id).count()
    family_count = FamilyMember.query.filter_by(user_id=current_user.id).count()
    notifs_count = Notification.query.filter_by(user_id=current_user.id).count()
    sessions_count = UserSession.query.filter_by(user_id=current_user.id, is_revoked=False).count()
    
    return render_template(
        'security/privacy.html',
        medicines_count=medicines_count,
        family_count=family_count,
        notifs_count=notifs_count,
        sessions_count=sessions_count
    )

@security_bp.route('/privacy/export')
@login_required
def export_data():
    """Exports user's complete data vault in standard JSON format (GDPR/DPDP compliance)."""
    medicines = Medicine.query.filter_by(user_id=current_user.id).all()
    family = FamilyMember.query.filter_by(user_id=current_user.id).all()
    notifications = Notification.query.filter_by(user_id=current_user.id).all()
    
    now_utc = datetime.now(timezone.utc)
    data_vault = {
        'export_metadata': {
            'application': 'Mr. Medico Smart Medicine Management',
            'exported_at': now_utc.isoformat(),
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
    filename = f"mr_medico_data_export_{current_user.username}_{now_utc.strftime('%Y%m%d')}.json"
    
    return Response(
        json_bytes,
        mimetype='application/json',
        headers={'Content-Disposition': f'attachment;filename={filename}'}
    )

@security_bp.route('/privacy/delete-scans', methods=['POST'])
@login_required
def delete_scan_history():
    """Granular purge: Deletes all package scan images and OCR extraction evidence for current user."""
    scans = ScanRecord.query.filter_by(user_id=current_user.id).all()
    scan_ids = [s.id for s in scans]
    
    if scan_ids:
        MedicineFieldEvidence.query.filter(MedicineFieldEvidence.scan_id.in_(scan_ids)).delete(synchronize_session=False)
        ScanRecord.query.filter_by(user_id=current_user.id).delete(synchronize_session=False)
        db.session.commit()
        
    SecurityService.log_event(
        event_type='SCANS_PURGED',
        severity='MEDIUM',
        user_id=current_user.id,
        details=f"Purged {len(scans)} scan records and associated OCR evidence"
    )
    flash('Scan history and OCR evidence permanently cleared.', 'info')
    return redirect(url_for('security.privacy'))

@security_bp.route('/privacy/delete-inventory', methods=['POST'])
@login_required
def delete_medicine_inventory():
    """Granular purge: Deletes all medicines, batches, and timelines for current user."""
    medicines = Medicine.query.filter_by(user_id=current_user.id).all()
    med_count = len(medicines)
    
    for med in medicines:
        db.session.delete(med)
    db.session.commit()
    
    SecurityService.log_event(
        event_type='INVENTORY_PURGED',
        severity='HIGH',
        user_id=current_user.id,
        details=f"Purged all {med_count} medicines from user inventory"
    )
    flash('Medicine inventory records permanently purged.', 'info')
    return redirect(url_for('security.privacy'))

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
    user = db.session.get(User, user_id)
    if user:
        db.session.delete(user)
        db.session.commit()
        
    flash('Your account and all associated medicine records have been permanently deleted.', 'info')
    return redirect(url_for('auth.login'))
