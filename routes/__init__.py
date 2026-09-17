from routes.auth import auth_bp
from routes.dashboard import dashboard_bp
from routes.medicines import medicines_bp
from routes.scanner import scanner_bp
from routes.calendar import calendar_bp
from routes.analytics import analytics_bp
from routes.restock import restock_bp
from routes.notifications import notifications_bp
from routes.family import family_bp
from routes.ai import ai_bp
from routes.reports import reports_bp
from routes.demo import demo_bp
from routes.api import api_bp
from routes.today import today_bp
from routes.security import security_bp
from routes.knowledge import knowledge_bp

__all__ = [
    'auth_bp',
    'dashboard_bp',
    'today_bp',
    'medicines_bp',
    'scanner_bp',
    'calendar_bp',
    'analytics_bp',
    'restock_bp',
    'notifications_bp',
    'family_bp',
    'ai_bp',
    'reports_bp',
    'demo_bp',
    'api_bp',
    'security_bp',
    'knowledge_bp'
]
