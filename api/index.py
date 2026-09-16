import os
import sys
from pathlib import Path

# Add project root to sys.path so imports work properly in Vercel serverless functions
root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from app import create_app

# Expose WSGI application callable for Vercel
app = create_app('production' if os.environ.get('VERCEL') else 'development')
