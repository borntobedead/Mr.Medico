from datetime import date, timedelta
from database import db
from models.medicine import Medicine
from models.notification import Notification
from services.expiry_service import ExpiryService
from services.notification_service import NotificationService

def test_deterministic_expiry_statuses(app, test_user):
    today = date.today()
    
    with app.app_context():
        m_expired = Medicine(user_id=test_user.id, name='M1', expiry_date=today - timedelta(days=5))
        m_today = Medicine(user_id=test_user.id, name='M2', expiry_date=today)
        m_7d = Medicine(user_id=test_user.id, name='M3', expiry_date=today + timedelta(days=4))
        m_30d = Medicine(user_id=test_user.id, name='M4', expiry_date=today + timedelta(days=18))
        m_90d = Medicine(user_id=test_user.id, name='M5', expiry_date=today + timedelta(days=60))
        m_safe = Medicine(user_id=test_user.id, name='M6', expiry_date=today + timedelta(days=150))
        
        assert m_expired.expiry_status == 'EXPIRED'
        assert m_today.expiry_status == 'EXPIRING_TODAY'
        assert m_7d.expiry_status == 'EXPIRING_WITHIN_7_DAYS'
        assert m_30d.expiry_status == 'EXPIRING_WITHIN_30_DAYS'
        assert m_90d.expiry_status == 'EXPIRING_WITHIN_90_DAYS'
        assert m_safe.expiry_status == 'SAFE'

def test_notification_sync_and_deduplication(app, test_user):
    today = date.today()
    
    with app.app_context():
        # Add expired medicine
        med = Medicine(
            user_id=test_user.id,
            name='Expiring Antibiotic',
            expiry_date=today + timedelta(days=2),
            quantity=1,
            minimum_stock=5
        )
        db.session.add(med)
        db.session.commit()
        
        # 1. First sync -> Should generate 2 notifications (EXPIRY_7_DAYS and LOW_STOCK)
        new_count = NotificationService.sync_user_notifications(test_user.id)
        assert new_count == 2
        
        # 2. Second immediate sync -> Should deduplicate and return 0 new notifications
        second_count = NotificationService.sync_user_notifications(test_user.id)
        assert second_count == 0
        
        # 3. Verify unread count
        assert NotificationService.get_unread_count(test_user.id) == 2
