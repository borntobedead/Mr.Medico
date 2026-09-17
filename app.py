import os
from datetime import date
from flask import Flask, render_template
from flask_login import LoginManager, current_user
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

from config import config_by_name
from database import db
from models import User
from routes import (
    auth_bp,
    dashboard_bp,
    today_bp,
    medicines_bp,
    scanner_bp,
    calendar_bp,
    analytics_bp,
    restock_bp,
    notifications_bp,
    family_bp,
    ai_bp,
    reports_bp,
    demo_bp,
    api_bp,
    security_bp,
    knowledge_bp
)
from services.notification_service import NotificationService

login_manager = LoginManager()
login_manager.login_view = 'auth.login'
login_manager.login_message = 'Please log in to access your medicine inventory.'
login_manager.login_message_category = 'info'

@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(User, int(user_id))
    except Exception:
        return None

@login_manager.request_loader
def load_user_from_request(request):
    token = request.cookies.get('mr_medico_session')
    if token:
        try:
            from services.auth_service import AuthService
            return AuthService.validate_session_token(token)
        except Exception:
            return None
    return None

def create_app(config_name=None):
    if not config_name:
        config_name = os.environ.get('FLASK_ENV', 'development')
        
    app = Flask(__name__)
    app.config.from_object(config_by_name.get(config_name, config_by_name['default']))
    
    # Ensure upload directory exists
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    
    # Initialize extensions
    db.init_app(app)
    login_manager.init_app(app)
    
    # Global context processors
    @app.context_processor
    def inject_global_context():
        unread_count = 0
        if current_user.is_authenticated:
            try:
                unread_count = NotificationService.get_unread_count(current_user.id)
            except Exception:
                unread_count = 0
                
        categories = ['tablet', 'capsule', 'syrup', 'injection', 'cream', 'drops', 'inhaler', 'ointment', 'gel', 'powder', 'other']
        
        navigation = [
            {'name': 'Dashboard', 'endpoint': 'dashboard.view_dashboard', 'icon': 'fas fa-tachometer-alt'},
            {'name': 'Today Action', 'endpoint': 'today.index', 'icon': 'fas fa-calendar-check'},
            {'name': 'Medicines', 'endpoint': 'medicines.index', 'icon': 'fas fa-pills'},
            {'name': 'Scan Medicine', 'endpoint': 'scanner.index', 'icon': 'fas fa-camera'},
            {'name': 'Medicine Library', 'endpoint': 'knowledge.index', 'icon': 'fas fa-book-medical'},
            {'name': 'Expiry Calendar', 'endpoint': 'calendar.index', 'icon': 'fas fa-calendar-alt'},
            {'name': 'Analytics', 'endpoint': 'analytics.index', 'icon': 'fas fa-chart-pie'},
            {'name': 'Notifications', 'endpoint': 'notifications.index', 'icon': 'fas fa-bell', 'badge': unread_count},
            {'name': 'Family Profiles', 'endpoint': 'family.index', 'icon': 'fas fa-user-friends'},
            {'name': 'Mr. Medico AI', 'endpoint': 'ai.index', 'icon': 'fas fa-robot'},
            {'name': 'Restock List', 'endpoint': 'restock.index', 'icon': 'fas fa-shopping-cart'},
            {'name': 'Reports', 'endpoint': 'reports.index', 'icon': 'fas fa-file-alt'},
            {'name': 'Security & Privacy', 'endpoint': 'security.index', 'icon': 'fas fa-shield-alt'},
        ]
        
        return {
            'current_date': date.today(),
            'navigation': navigation,
            'categories': categories,
            'unread_notifications_count': unread_count
        }
        
    # HTTP Security Headers (OWASP recommendations)
    @app.after_request
    def set_security_headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'SAMEORIGIN'
        response.headers['X-XSS-Protection'] = '1; mode=block'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        response.headers['Permissions-Policy'] = 'camera=(self), microphone=(), geolocation=()'
        return response

    # Register blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(today_bp)
    app.register_blueprint(medicines_bp)
    app.register_blueprint(scanner_bp)
    app.register_blueprint(knowledge_bp)
    app.register_blueprint(calendar_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(restock_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(family_bp)
    app.register_blueprint(ai_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(demo_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(security_bp)
    
    # Custom Error Handlers
    @app.errorhandler(404)
    def not_found_error(error):
        return render_template('errors/404.html'), 404
        
    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        return render_template('errors/500.html'), 500
        
    # Create DB tables and seed knowledge base if empty
    with app.app_context():
        try:
            if not (os.environ.get('VERCEL') or os.environ.get('VERCEL_ENV')):
                os.makedirs(os.path.join(app.root_path, 'instance'), exist_ok=True)
        except OSError:
            pass
        db.create_all()
        try:
            from services.knowledge_importer import KnowledgeImporter
            KnowledgeImporter.seed_knowledge_base()
        except Exception as e:
            print(f"[KnowledgeSeeder] Seed check skipped or completed: {e}")
        
    return app

if __name__ == '__main__':
    app = create_app()
    app.run(host='0.0.0.0', port=5000, debug=True)
