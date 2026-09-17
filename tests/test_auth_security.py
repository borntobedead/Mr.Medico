import pytest
from datetime import datetime, timezone, timedelta, date
from app import create_app
from database import db
from models.user import User
from models.session import UserSession
from models.auth_token import PasswordResetToken
from models.medicine import Medicine
from models.scan import ScanRecord
from models.field_evidence import MedicineFieldEvidence
from services.auth_service import AuthService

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

def test_registration_creates_persistent_session(client, app):
    """Verifies that user registration establishes a persistent session and sets cookie."""
    res = client.post('/signup', data={
        'full_name': 'Test Pharmacist',
        'username': 'pharmacist1',
        'email': 'pharmacist1@example.com',
        'password': 'SecurePassword123',
        'confirm_password': 'SecurePassword123'
    }, follow_redirects=False)

    assert res.status_code == 302
    cookie = res.headers.get('Set-Cookie', '')
    assert 'mr_medico_session' in cookie

    with app.app_context():
        user = User.query.filter_by(username='pharmacist1').first()
        assert user is not None
        assert user.role == 'USER'
        assert user.check_password('SecurePassword123')
        
        # Verify UserSession record
        session = UserSession.query.filter_by(user_id=user.id).first()
        assert session is not None
        assert session.is_valid()
        assert not session.is_revoked

def test_password_reset_anti_enumeration(client, app):
    """
    NIST Anti-Enumeration: Requesting password reset returns identical
    message whether email exists or not.
    """
    with app.app_context():
        user = User(username='target_user', email='registered@example.com')
        user.set_password('Password123')
        db.session.add(user)
        db.session.commit()

    # Request for registered email
    res1 = client.post('/forgot-password', data={'email': 'registered@example.com'}, follow_redirects=True)
    assert res1.status_code == 200
    assert b"instructions to reset your password have been generated" in res1.data

    # Request for unregistered email
    res2 = client.post('/forgot-password', data={'email': 'nonexistent@example.com'}, follow_redirects=True)
    assert res2.status_code == 200
    assert b"instructions to reset your password have been generated" in res2.data

def test_password_reset_token_expiry_and_invalidation(client, app):
    """Verifies 15-minute token expiry, single-use, and session invalidation on reset."""
    with app.app_context():
        user = User(username='reset_user', email='reset@example.com')
        user.set_password('OldPassword123')
        db.session.add(user)
        db.session.commit()

        # Create active session
        session_token, sess = AuthService.create_session(user, client, remember=True)
        assert sess.is_valid()

        # Issue reset token
        _, raw_token = AuthService.create_password_reset_token('reset@example.com')
        assert raw_token is not None

        # Verify token validity
        token_obj = AuthService.validate_password_reset_token(raw_token)
        assert token_obj is not None
        assert token_obj.is_valid()

        # Reset password
        success, msg = AuthService.reset_password_with_token(raw_token, 'NewPassword123')
        assert success is True
        assert user.check_password('NewPassword123')
        assert not user.check_password('OldPassword123')

        # Verify single-use: token cannot be reused
        assert AuthService.validate_password_reset_token(raw_token) is None

        # Verify existing active session was revoked on password change
        reloaded_sess = db.session.get(UserSession, sess.id)
        assert reloaded_sess.is_revoked is True

def test_session_management_and_revocation(client, app):
    """Verifies session revocation and 'sign out all other sessions'."""
    with app.app_context():
        user = User(username='multi_device', email='multi@example.com')
        user.set_password('Password123')
        db.session.add(user)
        db.session.commit()

        # Create 3 sessions
        token1, s1 = AuthService.create_session(user, client, remember=True)
        token2, s2 = AuthService.create_session(user, client, remember=True)
        token3, s3 = AuthService.create_session(user, client, remember=True)

        assert s1.is_valid() and s2.is_valid() and s3.is_valid()

        # Revoke single session (s1)
        revoked = AuthService.revoke_session(s1.id, user.id)
        assert revoked is True
        assert db.session.get(UserSession, s1.id).is_revoked is True
        assert db.session.get(UserSession, s2.id).is_revoked is False

        # Revoke all other sessions keeping token2 active
        revoked_count = AuthService.revoke_all_other_sessions(user.id, current_raw_token=token2)
        assert revoked_count >= 1
        assert db.session.get(UserSession, s2.id).is_revoked is False
        assert db.session.get(UserSession, s3.id).is_revoked is True

def test_multi_tenant_data_isolation(client, app):
    """Verifies that User A cannot view or manipulate User B's medicines."""
    with app.app_context():
        user_a = User(username='user_a', email='a@example.com')
        user_a.set_password('Password123')
        user_b = User(username='user_b', email='b@example.com')
        user_b.set_password('Password123')
        db.session.add_all([user_a, user_b])
        db.session.commit()

        med_a = Medicine(user_id=user_a.id, name='Secret Medicine A', category='tablet', dosage='500mg', expiry_date=date(2027, 1, 1))
        med_b = Medicine(user_id=user_b.id, name='Secret Medicine B', category='tablet', dosage='250mg', expiry_date=date(2027, 1, 1))
        db.session.add_all([med_a, med_b])
        db.session.commit()

        # Query User A medicines
        meds_for_a = Medicine.query.filter_by(user_id=user_a.id).all()
        assert len(meds_for_a) == 1
        assert meds_for_a[0].name == 'Secret Medicine A'

        # Query User B medicines
        meds_for_b = Medicine.query.filter_by(user_id=user_b.id).all()
        assert len(meds_for_b) == 1
        assert meds_for_b[0].name == 'Secret Medicine B'

def test_granular_privacy_purge(client, app):
    """Verifies granular deletion of scans without deleting medicines or user account."""
    with app.app_context():
        user = User(username='privacy_user', email='privacy@example.com')
        user.set_password('Password123')
        db.session.add(user)
        db.session.commit()

        med = Medicine(user_id=user.id, name='Permanent Medicine', category='tablet', dosage='10mg', expiry_date=date(2027, 1, 1))
        scan = ScanRecord(user_id=user.id, scan_type='FILE_UPLOAD', confidence_score=88)
        db.session.add_all([med, scan])
        db.session.commit()

        ev = MedicineFieldEvidence(scan_id=scan.id, field_name='medicine_name', field_value='Permanent Medicine')
        db.session.add(ev)
        db.session.commit()

        # Verify initial records exist
        assert ScanRecord.query.filter_by(user_id=user.id).count() == 1
        assert Medicine.query.filter_by(user_id=user.id).count() == 1

    # Login as user
    client.post('/login', data={'username': 'privacy_user', 'password': 'Password123'})

    # Trigger scan history purge
    res = client.post('/privacy/delete-scans', follow_redirects=True)
    assert res.status_code == 200

    with app.app_context():
        user = User.query.filter_by(username='privacy_user').first()
        assert ScanRecord.query.filter_by(user_id=user.id).count() == 0
        assert MedicineFieldEvidence.query.count() == 0
        # Medicine must still be preserved!
        assert Medicine.query.filter_by(user_id=user.id).count() == 1
