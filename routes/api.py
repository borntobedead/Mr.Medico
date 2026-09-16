from datetime import datetime
from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from database import db
from models.medicine import Medicine
from models.notification import Notification
from services.expiry_service import ExpiryService
from services.notification_service import NotificationService

api_bp = Blueprint('api', __name__, url_prefix='/api')

@api_bp.route('/dashboard', methods=['GET'])
@login_required
def get_dashboard():
    summary = ExpiryService.get_dashboard_summary(current_user.id)
    return jsonify({'success': True, 'data': summary})

@api_bp.route('/medicines', methods=['GET'])
@login_required
def list_medicines():
    search = request.args.get('q', '').strip()
    query = Medicine.query.filter_by(user_id=current_user.id)
    if search:
        query = query.filter(Medicine.name.ilike(f'%{search}%'))
    meds = query.order_by(Medicine.expiry_date.asc()).all()
    return jsonify({
        'success': True,
        'count': len(meds),
        'data': [m.to_dict() for m in meds]
    })

@api_bp.route('/medicines/<int:medicine_id>', methods=['GET'])
@login_required
def get_medicine(medicine_id: int):
    med = Medicine.query.filter_by(id=medicine_id, user_id=current_user.id).first()
    if not med:
        return jsonify({'success': False, 'error': 'Medicine not found.'}), 404
    return jsonify({'success': True, 'data': med.to_dict()})

@api_bp.route('/medicines', methods=['POST'])
@login_required
def create_medicine():
    data = request.get_json() or {}
    name = data.get('name', '').strip()
    exp_str = data.get('expiry_date', '').strip()
    
    if not name or not exp_str:
        return jsonify({'success': False, 'error': 'Name and expiry_date (YYYY-MM-DD) are required.'}), 400
        
    try:
        expiry_date = datetime.strptime(exp_str, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'success': False, 'error': 'Invalid expiry_date format. Use YYYY-MM-DD.'}), 400
        
    mfg_date = None
    if data.get('manufacturing_date'):
        try:
            mfg_date = datetime.strptime(data['manufacturing_date'], '%Y-%m-%d').date()
        except ValueError:
            pass
            
    medicine = Medicine(
        user_id=current_user.id,
        family_member_id=data.get('family_member_id'),
        name=name,
        generic_name=data.get('generic_name', ''),
        brand_name=data.get('brand_name', ''),
        manufacturer=data.get('manufacturer', ''),
        category=data.get('category', 'tablet'),
        dosage=data.get('dosage', ''),
        form=data.get('form', 'Strip'),
        quantity=int(data.get('quantity', 1)),
        minimum_stock=int(data.get('minimum_stock', 5)),
        batch_number=data.get('batch_number', ''),
        manufacturing_date=mfg_date,
        expiry_date=expiry_date,
        storage_condition=data.get('storage_condition', 'Store in a cool, dry place'),
        prescription_required=bool(data.get('prescription_required', False)),
        notes=data.get('notes', '')
    )
    
    db.session.add(medicine)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': 'Medicine created successfully.',
        'data': medicine.to_dict()
    }), 201

@api_bp.route('/medicines/<int:medicine_id>', methods=['DELETE'])
@login_required
def delete_medicine(medicine_id: int):
    med = Medicine.query.filter_by(id=medicine_id, user_id=current_user.id).first()
    if not med:
        return jsonify({'success': False, 'error': 'Medicine not found.'}), 404
    db.session.delete(med)
    db.session.commit()
    return jsonify({'success': True, 'message': 'Medicine deleted.'})

@api_bp.route('/notifications', methods=['GET'])
@login_required
def list_notifications():
    notifs = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).all()
    return jsonify({
        'success': True,
        'unread_count': NotificationService.get_unread_count(current_user.id),
        'data': [n.to_dict() for n in notifs]
    })
