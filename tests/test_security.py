import pytest
from datetime import date, timedelta
from database import db
from models.user import User
from models.medicine import Medicine
from models.security_event import SecurityEvent
from services.security_service import SecurityService

def test_security_headers(client):
    """Verifies that OWASP recommended security headers are present on responses."""
    resp = client.get('/login')
    assert resp.status_code == 200
    assert resp.headers.get('X-Content-Type-Options') == 'nosniff'
    assert resp.headers.get('X-Frame-Options') == 'SAMEORIGIN'
    assert resp.headers.get('Referrer-Policy') == 'strict-origin-when-cross-origin'
    assert 'camera=(self)' in resp.headers.get('Permissions-Policy', '')

def test_idor_user_isolation(app, client, auth_client, test_user):
    """Verifies that User A cannot access or delete User B's medicine (IDOR defense)."""
    with app.app_context():
        # Create a second user
        other_user = User(username='victim', email='victim@test.com')
        other_user.set_password('Secret123')
        db.session.add(other_user)
        db.session.commit()

        # Create medicine belonging to other_user
        secret_med = Medicine(
            user_id=other_user.id,
            name="Confidential Medicine",
            expiry_date=date.today() + timedelta(days=60),
            quantity=10,
            category='tablet'
        )
        db.session.add(secret_med)
        db.session.commit()
        secret_med_id = secret_med.id

    # Auth client is logged in as 'testdoctor'
    # 1. Attempt to view other user's medicine detail -> must return 404
    resp = auth_client.get(f'/medicines/{secret_med_id}')
    assert resp.status_code == 404

    # 2. Attempt to view passport -> must return 404
    resp = auth_client.get(f'/medicines/{secret_med_id}/passport')
    assert resp.status_code == 404

    # 3. Attempt to delete other user's medicine -> must return 404
    resp = auth_client.post(f'/medicines/{secret_med_id}/delete')
    assert resp.status_code == 404

def test_rate_limiter():
    """Verifies that sliding window rate limiter triggers after exceeding threshold."""
    key = "test_client_ip_123"
    # Allow 3 attempts within 10 seconds
    assert SecurityService.check_rate_limit(key, limit=3, window_seconds=10) is True
    assert SecurityService.check_rate_limit(key, limit=3, window_seconds=10) is True
    assert SecurityService.check_rate_limit(key, limit=3, window_seconds=10) is True
    # 4th attempt should be blocked
    assert SecurityService.check_rate_limit(key, limit=3, window_seconds=10) is False

def test_privacy_export(app, auth_client, test_user):
    """Verifies that privacy export produces valid GDPR-compliant JSON data vault."""
    with app.app_context():
        from models.family import FamilyMember
        fam = FamilyMember(user_id=test_user.id, name="Mom", relationship="Mother")
        db.session.add(fam)
        med = Medicine(
            user_id=test_user.id,
            name="Paracetamol Vault Test",
            expiry_date=date.today() + timedelta(days=120),
            quantity=20,
            category='tablet'
        )
        db.session.add(med)
        db.session.commit()

    resp = auth_client.get('/privacy/export')
    assert resp.status_code == 200
    data = resp.get_json()
    assert 'export_metadata' in data
    assert data['export_metadata']['username'] == 'testdoctor'
    assert 'medicines' in data
    assert len(data['medicines']) >= 1
    assert any(m['name'] == 'Paracetamol Vault Test' for m in data['medicines'])
    assert 'family_profiles' in data
    assert len(data['family_profiles']) == 1
    assert data['family_profiles'][0]['name'] == 'Mom'
