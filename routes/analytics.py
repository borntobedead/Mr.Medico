from flask import Blueprint, render_template, jsonify
from flask_login import login_required, current_user
from services.expiry_service import ExpiryService

analytics_bp = Blueprint('analytics', __name__)

@analytics_bp.route('/analytics')
@login_required
def index():
    summary = ExpiryService.get_dashboard_summary(current_user.id)
    breakdown = ExpiryService.get_analytics_breakdown(current_user.id)
    
    return render_template(
        'analytics/index.html',
        summary=summary,
        breakdown=breakdown
    )

@analytics_bp.route('/api/analytics/data')
@login_required
def get_data():
    summary = ExpiryService.get_dashboard_summary(current_user.id)
    breakdown = ExpiryService.get_analytics_breakdown(current_user.id)
    return jsonify({
        'success': True,
        'summary': summary,
        'breakdown': breakdown
    })
