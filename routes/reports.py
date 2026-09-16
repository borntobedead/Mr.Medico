from flask import Blueprint, render_template, Response
from flask_login import login_required, current_user
from services.report_service import ReportService

reports_bp = Blueprint('reports', __name__)

@reports_bp.route('/reports')
@login_required
def index():
    report_data = ReportService.get_report_data(current_user.id)
    return render_template('reports/index.html', report_data=report_data)

@reports_bp.route('/reports/csv')
@login_required
def download_csv():
    csv_data = ReportService.generate_csv(current_user.id)
    return Response(
        csv_data,
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=Mr_Medico_Inventory_Report.csv'}
    )

@reports_bp.route('/reports/print')
@login_required
def print_report():
    report_data = ReportService.get_report_data(current_user.id)
    return render_template('reports/inventory_report.html', report_data=report_data)
