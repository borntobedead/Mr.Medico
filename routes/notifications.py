from flask import Blueprint, render_template, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from models.notification import Notification
from services.notification_service import NotificationService

notifications_bp = Blueprint('notifications', __name__)

@notifications_bp.route('/notifications')
@login_required
def index():
    # Sync first
    NotificationService.sync_user_notifications(current_user.id)
    
    notifications = Notification.query.filter_by(user_id=current_user.id).order_by(
        Notification.is_read.asc(),
        Notification.created_at.desc()
    ).all()
    
    unread_count = NotificationService.get_unread_count(current_user.id)
    
    return render_template(
        'notifications/index.html',
        notifications=notifications,
        unread_count=unread_count
    )

@notifications_bp.route('/notifications/<int:notification_id>/read', methods=['POST'])
@login_required
def mark_read(notification_id: int):
    NotificationService.mark_as_read(notification_id, current_user.id)
    return redirect(url_for('notifications.index'))

@notifications_bp.route('/notifications/read-all', methods=['POST'])
@login_required
def mark_all_read():
    count = NotificationService.mark_all_as_read(current_user.id)
    flash(f'Marked {count} notifications as read.', 'info')
    return redirect(url_for('notifications.index'))
