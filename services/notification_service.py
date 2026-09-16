from datetime import date, datetime, timedelta
from typing import List
from database import db
from models.medicine import Medicine
from models.notification import Notification

class NotificationService:
    """Manages alert generation, deduplication, and notification lifecycle."""
    
    @staticmethod
    def sync_user_notifications(user_id: int) -> int:
        """Evaluates medicines for user and creates notifications without duplicates.
        Returns the count of newly created notifications.
        """
        today = date.today()
        medicines = Medicine.query.filter_by(user_id=user_id).all()
        new_alerts_count = 0
        
        for med in medicines:
            days = (med.expiry_date - today).days
            
            # Determine applicable alert types
            alerts_to_check = []
            if days < 0:
                alerts_to_check.append(('EXPIRED', f"'{med.name}' expired on {med.expiry_date.strftime('%d %b %Y')}. Safely dispose of this medicine."))
            elif days == 0:
                alerts_to_check.append(('EXPIRY_1_DAY', f"'{med.name}' expires TODAY ({med.expiry_date.strftime('%d %b %Y')})!"))
            elif days == 1:
                alerts_to_check.append(('EXPIRY_1_DAY', f"'{med.name}' expires TOMORROW!"))
            elif 1 < days <= 7:
                alerts_to_check.append(('EXPIRY_7_DAYS', f"'{med.name}' expires in {days} days on {med.expiry_date.strftime('%d %b %Y')}."))
            elif 7 < days <= 30:
                alerts_to_check.append(('EXPIRY_30_DAYS', f"'{med.name}' expires within a month ({med.expiry_date.strftime('%d %b %Y')})."))
                
            if med.quantity <= med.minimum_stock:
                alerts_to_check.append(('LOW_STOCK', f"Low stock alert: '{med.name}' has only {med.quantity} unit(s) remaining (minimum: {med.minimum_stock})."))
                
            for alert_type, message in alerts_to_check:
                # Deduplication: check if an identical notification was generated recently (last 3 days)
                recent_cutoff = datetime.utcnow() - timedelta(days=3)
                existing = Notification.query.filter(
                    Notification.user_id == user_id,
                    Notification.medicine_id == med.id,
                    Notification.type == alert_type,
                    Notification.created_at >= recent_cutoff
                ).first()
                
                if not existing:
                    notif = Notification(
                        user_id=user_id,
                        medicine_id=med.id,
                        type=alert_type,
                        message=message,
                        is_read=False
                    )
                    db.session.add(notif)
                    new_alerts_count += 1
                    
        if new_alerts_count > 0:
            db.session.commit()
            
        return new_alerts_count

    @staticmethod
    def get_unread_count(user_id: int) -> int:
        return Notification.query.filter_by(user_id=user_id, is_read=False).count()

    @staticmethod
    def mark_as_read(notification_id: int, user_id: int) -> bool:
        notif = Notification.query.filter_by(id=notification_id, user_id=user_id).first()
        if notif:
            notif.is_read = True
            db.session.commit()
            return True
        return False

    @staticmethod
    def mark_all_as_read(user_id: int) -> int:
        unread = Notification.query.filter_by(user_id=user_id, is_read=False).all()
        for n in unread:
            n.is_read = True
        db.session.commit()
        return len(unread)
