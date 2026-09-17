import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# Detect Vercel serverless environment
IS_VERCEL = bool(os.environ.get('VERCEL') or os.environ.get('VERCEL_ENV') or os.environ.get('NOW_REGION'))

if IS_VERCEL:
    INSTANCE_DIR = Path('/tmp')
    UPLOAD_DIR = Path('/tmp/uploads')
else:
    INSTANCE_DIR = BASE_DIR / "instance"
    UPLOAD_DIR = BASE_DIR / 'static' / 'uploads' / 'medicines'

try:
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
except OSError:
    pass

class Config:
    """Base application configuration."""
    SECRET_KEY = os.environ.get('SECRET_KEY', 'mr-medico-production-secret-key-2026')
    
    # Database resolution
    env_db = os.environ.get('DATABASE_URL', '')
    if env_db.startswith('postgres://'):
        SQLALCHEMY_DATABASE_URI = env_db.replace('postgres://', 'postgresql://', 1)
    elif env_db.startswith('postgresql://'):
        SQLALCHEMY_DATABASE_URI = env_db
    elif IS_VERCEL:
        # On Vercel, the file system is read-only except /tmp
        SQLALCHEMY_DATABASE_URI = f"sqlite:////tmp/mr_medico.db"
    else:
        # Local development absolute SQLite path
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{INSTANCE_DIR / 'mr_medico.db'}"
        
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # Upload settings
    UPLOAD_FOLDER = str(UPLOAD_DIR)
    MAX_CONTENT_LENGTH = int(os.environ.get('MAX_CONTENT_LENGTH', 10 * 1024 * 1024))  # 10 MB max file upload
    SCANNER_MIN_DIMENSION = int(os.environ.get('SCANNER_MIN_DIMENSION', 300))  # 300px min width/height
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}
    
    # AI & OCR API configuration
    GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY', '')
    
    # OCR Provider configuration
    # Supported: 'google' (Cloud Vision), 'gemini' (Vision LLM), 'paddle' (self-hosted only)
    OCR_PROVIDER = os.environ.get('OCR_PROVIDER', 'google')
    GOOGLE_VISION_API_KEY = os.environ.get('GOOGLE_VISION_API_KEY', '')
    
    # Scanner pipeline configuration
    SCANNER_DEBUG = os.environ.get('SCANNER_DEBUG', '').lower() == 'true'
    CONFIDENCE_HIGH_THRESHOLD = int(os.environ.get('CONFIDENCE_HIGH_THRESHOLD', 90))
    CONFIDENCE_MEDIUM_THRESHOLD = int(os.environ.get('CONFIDENCE_MEDIUM_THRESHOLD', 70))
    SCANNER_MAX_RETRY_PASSES = int(os.environ.get('SCANNER_MAX_RETRY_PASSES', 2))
    SCANNER_SMALL_TEXT_THRESHOLD = float(os.environ.get('SCANNER_SMALL_TEXT_THRESHOLD', 0.02))
    
    # Notification thresholds (days before expiry)
    NOTIFICATION_THRESHOLDS = [30, 7, 1, 0]


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    WTF_CSRF_ENABLED = False


class ProductionConfig(Config):
    DEBUG = False
    SECRET_KEY = os.environ.get('SECRET_KEY', 'mr-medico-prod-secret-2026')


config_by_name = {
    'development': DevelopmentConfig,
    'testing': TestingConfig,
    'production': ProductionConfig,
    'default': ProductionConfig if IS_VERCEL else DevelopmentConfig
}
