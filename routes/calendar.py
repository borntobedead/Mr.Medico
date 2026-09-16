import calendar
from datetime import date, datetime
from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required, current_user
from services.expiry_service import ExpiryService

calendar_bp = Blueprint('calendar', __name__)

@calendar_bp.route('/calendar')
@login_required
def index():
    today = date.today()
    try:
        year = int(request.args.get('year', today.year))
        month = int(request.args.get('month', today.month))
    except ValueError:
        year, month = today.year, today.month
        
    if month < 1:
        month = 12
        year -= 1
    elif month > 12:
        month = 1
        year += 1
        
    events = ExpiryService.get_calendar_events(current_user.id, year, month)
    
    # Calculate month navigation
    prev_month = 12 if month == 1 else month - 1
    prev_year = year - 1 if month == 1 else year
    next_month = 1 if month == 12 else month + 1
    next_year = year + 1 if month == 12 else year
    
    month_name = calendar.month_name[month]
    month_matrix = calendar.monthcalendar(year, month)
    
    return render_template(
        'calendar/index.html',
        year=year,
        month=month,
        month_name=month_name,
        month_matrix=month_matrix,
        events=events,
        today=today,
        prev_month=prev_month,
        prev_year=prev_year,
        next_month=next_month,
        next_year=next_year
    )

@calendar_bp.route('/api/calendar/events')
@login_required
def get_events():
    today = date.today()
    year = int(request.args.get('year', today.year))
    month = int(request.args.get('month', today.month))
    
    events = ExpiryService.get_calendar_events(current_user.id, year, month)
    return jsonify({
        'success': True,
        'year': year,
        'month': month,
        'events': events
    })
