import re
from datetime import datetime, timezone
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, make_response
from flask_login import login_user, logout_user, login_required, current_user
from database import db
from models.user import User
from models.session import UserSession
from services.auth_service import AuthService
from services.security_service import SecurityService

auth_bp = Blueprint('auth', __name__)

def validate_password(password: str) -> tuple[bool, str]:
    """Preserves and refactors existing password validation logic."""
    if len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if not re.search(r"[a-zA-Z]", password):
        return False, "Password must contain at least one letter."
    if not re.search(r"[0-9]", password):
        return False, "Password must contain at least one number."
    return True, "Password is valid."

@auth_bp.route('/signup', methods=['GET', 'POST'])
def signup():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard.view_dashboard'))
        
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip().lower()
        full_name = request.form.get('full_name', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        
        if not username or not email or not password:
            flash('All required fields must be filled.', 'danger')
            return redirect(url_for('auth.signup'))
            
        if password != confirm_password:
            flash('Passwords do not match.', 'danger')
            return redirect(url_for('auth.signup'))
            
        is_valid, msg = validate_password(password)
        if not is_valid:
            flash(msg, 'warning')
            return redirect(url_for('auth.signup'))
            
        if User.query.filter_by(username=username).first():
            flash('Username is already taken. Please choose another.', 'warning')
            return redirect(url_for('auth.signup'))
            
        if User.query.filter_by(email=email).first():
            flash('Email address is already registered. Please login.', 'info')
            return redirect(url_for('auth.login'))
            
        user = User(username=username, email=email, full_name=full_name, role='USER')
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        
        # Create persistent session
        raw_token, session_obj = AuthService.create_session(user, request, remember=True)
        login_user(user, remember=True)
        flash(f'Welcome to Mr. Medico, {user.full_name or user.username}!', 'success')
        
        resp = make_response(redirect(url_for('dashboard.view_dashboard')))
        resp.set_cookie(
            'mr_medico_session',
            raw_token,
            max_age=30 * 86400,
            httponly=True,
            samesite='Lax',
            secure=request.is_secure
        )
        return resp
        
    return render_template('auth/signup.html')

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard.view_dashboard'))
        
    if request.method == 'POST':
        username_or_email = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        remember = bool(request.form.get('remember'))
        
        user = User.query.filter(
            (User.username == username_or_email) | (User.email == username_or_email.lower())
        ).first()
        
        if user:
            if user.is_account_locked():
                flash('Account is temporarily locked due to multiple failed login attempts. Please try again in a few minutes or reset your password.', 'danger')
                return redirect(url_for('auth.login'))
                
            if user.check_password(password):
                user.record_login_success()
                db.session.commit()
                login_user(user, remember=remember)
                
                raw_token, session_obj = AuthService.create_session(user, request, remember=remember)
                flash(f'Logged in successfully as {user.username}.', 'success')
                
                next_page = request.args.get('next') or url_for('dashboard.view_dashboard')
                resp = make_response(redirect(next_page))
                max_age = (30 * 86400) if remember else (24 * 3600)
                resp.set_cookie(
                    'mr_medico_session',
                    raw_token,
                    max_age=max_age,
                    httponly=True,
                    samesite='Lax',
                    secure=request.is_secure
                )
                return resp
            else:
                user.record_login_failure()
                db.session.commit()
                SecurityService.log_event(
                    event_type='FAILED_LOGIN',
                    severity='MEDIUM',
                    user_id=user.id,
                    details=f"Failed login attempt for user {user.username}"
                )
                
        flash('Invalid username/email or password.', 'danger')
        return redirect(url_for('auth.login'))
        
    return render_template('auth/login.html')

@auth_bp.route('/logout')
@login_required
def logout():
    raw_token = request.cookies.get('mr_medico_session')
    if raw_token:
        token_hash = UserSession.hash_token(raw_token)
        session_obj = UserSession.query.filter_by(session_token_hash=token_hash).first()
        if session_obj:
            session_obj.revoke()
            db.session.commit()
            
    logout_user()
    flash('You have been logged out safely.', 'info')
    resp = make_response(redirect(url_for('auth.login')))
    resp.delete_cookie('mr_medico_session')
    return resp

@auth_bp.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard.view_dashboard'))
        
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        user, raw_token = AuthService.create_password_reset_token(email)
        
        # Strict anti-enumeration generic message
        flash('If an account is associated with that email, instructions to reset your password have been generated.', 'info')
        
        # For testing / local dev awareness
        if raw_token:
            session['dev_reset_token'] = raw_token
            
        return redirect(url_for('auth.forgot_password'))
        
    return render_template('auth/forgot_password.html')

@auth_bp.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    if current_user.is_authenticated:
        return redirect(url_for('dashboard.view_dashboard'))
        
    token_obj = AuthService.validate_password_reset_token(token)
    if not token_obj:
        flash('This password reset link is invalid or has expired. Please request a new link.', 'danger')
        return redirect(url_for('auth.forgot_password'))
        
    if request.method == 'POST':
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        
        if password != confirm_password:
            flash('Passwords do not match.', 'danger')
            return redirect(url_for('auth.reset_password', token=token))
            
        is_valid, msg = validate_password(password)
        if not is_valid:
            flash(msg, 'warning')
            return redirect(url_for('auth.reset_password', token=token))
            
        success, result_msg = AuthService.reset_password_with_token(token, password)
        if success:
            flash(result_msg, 'success')
            return redirect(url_for('auth.login'))
        else:
            flash(result_msg, 'danger')
            return redirect(url_for('auth.forgot_password'))
            
    return render_template('auth/reset_password.html', token=token)

@auth_bp.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip().lower()
        new_password = request.form.get('new_password', '')
        
        # Verify email uniqueness
        existing = User.query.filter(User.email == email, User.id != current_user.id).first()
        if existing:
            flash('Email already in use by another account.', 'danger')
            return redirect(url_for('auth.profile'))
            
        current_user.full_name = full_name
        current_user.email = email
        
        if new_password:
            is_valid, msg = validate_password(new_password)
            if not is_valid:
                flash(msg, 'warning')
                return redirect(url_for('auth.profile'))
            current_user.set_password(new_password)
            # Invalidate all other sessions when user updates their password
            current_token = request.cookies.get('mr_medico_session')
            AuthService.revoke_all_other_sessions(current_user.id, current_raw_token=current_token)
            flash('Password updated successfully.', 'success')
            
        db.session.commit()
        flash('Profile updated successfully.', 'success')
        return redirect(url_for('auth.profile'))
        
    return render_template('auth/profile.html')
