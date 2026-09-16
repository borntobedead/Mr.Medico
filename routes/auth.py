import re
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required, current_user
from database import db
from models.user import User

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
        return redirect(url_for('dashboard.index'))
        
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
            
        user = User(username=username, email=email, full_name=full_name)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        
        # Auto-login after registration
        login_user(user)
        flash(f'Welcome to Mr. Medico, {user.full_name or user.username}!', 'success')
        return redirect(url_for('dashboard.index'))
        
    return render_template('auth/signup.html')

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard.index'))
        
    if request.method == 'POST':
        username_or_email = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        remember = bool(request.form.get('remember'))
        
        user = User.query.filter(
            (User.username == username_or_email) | (User.email == username_or_email.lower())
        ).first()
        
        if user and user.check_password(password):
            login_user(user, remember=remember)
            flash(f'Logged in successfully as {user.username}.', 'success')
            next_page = request.args.get('next')
            return redirect(next_page or url_for('dashboard.index'))
            
        flash('Invalid username/email or password.', 'danger')
        return redirect(url_for('auth.login'))
        
    return render_template('auth/login.html')

@auth_bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out safely.', 'info')
    return redirect(url_for('auth.login'))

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
            flash('Password updated successfully.', 'success')
            
        db.session.commit()
        flash('Profile updated successfully.', 'success')
        return redirect(url_for('auth.profile'))
        
    return render_template('auth/profile.html')
