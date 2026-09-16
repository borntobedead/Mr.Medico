import pytest
from app import create_app
from database import db
from models.user import User

@pytest.fixture
def app():
    app = create_app('testing')
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()

@pytest.fixture
def client(app):
    return app.test_client()

@pytest.fixture
def test_user(app):
    with app.app_context():
        user = User(username='testdoctor', email='doc@test.com', full_name='Dr. Test')
        user.set_password('Secret123')
        db.session.add(user)
        db.session.commit()
        # Pre-cache user.id into __dict__ so it doesn't expire
        _ = user.id
        db.session.expunge(user)
        return user

@pytest.fixture
def auth_client(client, test_user):
    client.post('/login', data={
        'username': 'testdoctor',
        'password': 'Secret123'
    }, follow_redirects=True)
    return client
