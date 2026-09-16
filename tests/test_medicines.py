from datetime import date, timedelta
from database import db
from models.user import User
from models.medicine import Medicine

def test_medicine_crud(auth_client, app):
    # 1. Create Medicine
    res = auth_client.post('/medicines/add', data={
        'name': 'Amoxicillin 500',
        'generic_name': 'Amoxicillin',
        'category': 'capsule',
        'dosage': '500mg',
        'form': 'Capsule',
        'quantity': '20',
        'minimum_stock': '5',
        'batch_number': 'AMX101',
        'expiry_date': (date.today() + timedelta(days=120)).strftime('%Y-%m-%d'),
        'storage_condition': 'Store dry'
    }, follow_redirects=True)
    assert res.status_code == 200
    assert b'Amoxicillin 500' in res.data
    
    with app.app_context():
        med = Medicine.query.filter_by(name='Amoxicillin 500').first()
        assert med is not None
        med_id = med.id
        assert med.quantity == 20
        
    # 2. Update Stock AJAX
    stock_res = auth_client.post(f'/update_stock/{med_id}', data={'quantity': '12'})
    assert stock_res.status_code == 200
    assert stock_res.json['new_quantity'] == 12
    
    # 3. Delete Medicine
    del_res = auth_client.post(f'/medicines/{med_id}/delete', follow_redirects=True)
    assert del_res.status_code == 200
    with app.app_context():
        assert Medicine.query.get(med_id) is None

def test_user_isolation(client, app, test_user):
    # Create med belonging to test_user
    with app.app_context():
        med = Medicine(
            user_id=test_user.id,
            name='Private Medicine',
            expiry_date=date.today() + timedelta(days=100)
        )
        db.session.add(med)
        
        # Create second user
        user2 = User(username='otheruser', email='other@test.com')
        user2.set_password('Secret123')
        db.session.add(user2)
        db.session.commit()
        med_id = med.id

    # Login as otheruser
    client.post('/login', data={'username': 'otheruser', 'password': 'Secret123'}, follow_redirects=True)
    
    # Attempt to view test_user's medicine -> Should return 404
    res = client.get(f'/medicines/{med_id}')
    assert res.status_code == 404
