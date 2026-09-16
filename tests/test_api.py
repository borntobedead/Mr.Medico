from datetime import date, timedelta

def test_api_dashboard(auth_client):
    res = auth_client.get('/api/dashboard')
    assert res.status_code == 200
    json_data = res.get_json()
    assert json_data['success'] is True
    assert 'total_medicines' in json_data['data']

def test_api_medicine_lifecycle(auth_client):
    exp_date = (date.today() + timedelta(days=60)).strftime('%Y-%m-%d')
    # 1. Create via API
    create_res = auth_client.post('/api/medicines', json={
        'name': 'API Cetirizine',
        'dosage': '10mg',
        'category': 'tablet',
        'quantity': 15,
        'minimum_stock': 5,
        'expiry_date': exp_date
    })
    assert create_res.status_code == 201
    med_id = create_res.get_json()['data']['id']
    
    # 2. Get Single
    get_res = auth_client.get(f'/api/medicines/{med_id}')
    assert get_res.status_code == 200
    assert get_res.get_json()['data']['name'] == 'API Cetirizine'
    
    # 3. List
    list_res = auth_client.get('/api/medicines')
    assert list_res.status_code == 200
    assert list_res.get_json()['count'] >= 1
    
    # 4. Delete
    del_res = auth_client.delete(f'/api/medicines/{med_id}')
    assert del_res.status_code == 200
    assert del_res.get_json()['success'] is True
