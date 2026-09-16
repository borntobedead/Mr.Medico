from datetime import date, timedelta
from database import db
from models.medicine import Medicine
from services.expiry_service import ExpiryService

def test_stock_statuses(app, test_user):
    today = date.today()
    
    with app.app_context():
        m_out = Medicine(user_id=test_user.id, name='Out', expiry_date=today + timedelta(days=50), quantity=0, minimum_stock=5)
        m_low = Medicine(user_id=test_user.id, name='Low', expiry_date=today + timedelta(days=50), quantity=4, minimum_stock=5)
        m_ok = Medicine(user_id=test_user.id, name='Ok', expiry_date=today + timedelta(days=50), quantity=12, minimum_stock=5)
        
        assert m_out.stock_status == 'OUT_OF_STOCK'
        assert m_low.stock_status == 'LOW_STOCK'
        assert m_ok.stock_status == 'IN_STOCK'
        
        db.session.add_all([m_out, m_low, m_ok])
        db.session.commit()
        
        low_items = ExpiryService.get_low_stock_medicines(test_user.id)
        assert len(low_items) == 2
        assert low_items[0].name == 'Out'
