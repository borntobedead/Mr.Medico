from models.user import User

def test_user_registration(client, app):
    res = client.post('/signup', data={
        'username': 'newuser',
        'email': 'new@user.com',
        'full_name': 'New User',
        'password': 'Password123',
        'confirm_password': 'Password123'
    }, follow_redirects=True)
    assert res.status_code == 200
    with app.app_context():
        user = User.query.filter_by(username='newuser').first()
        assert user is not None
        assert user.check_password('Password123')
        assert not user.check_password('WrongPassword')

def test_invalid_short_password(client):
    res = client.post('/signup', data={
        'username': 'shortpass',
        'email': 'short@user.com',
        'password': 'p1',
        'confirm_password': 'p1'
    }, follow_redirects=True)
    assert b'Password must be at least 8 characters long' in res.data

def test_login_success(client, test_user):
    res = client.post('/login', data={
        'username': 'testdoctor',
        'password': 'Secret123'
    }, follow_redirects=True)
    assert res.status_code == 200
    assert b'Logged in successfully' in res.data

def test_login_wrong_password(client, test_user):
    res = client.post('/login', data={
        'username': 'testdoctor',
        'password': 'IncorrectPassword'
    }, follow_redirects=True)
    assert b'Invalid username/email or password' in res.data
