import os
import uuid
from datetime import datetime, date
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app, abort
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from database import db
from models.medicine import Medicine
from models.family import FamilyMember

medicines_bp = Blueprint('medicines', __name__)

def allowed_file(filename: str) -> bool:
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in current_app.config['ALLOWED_EXTENSIONS']

@medicines_bp.route('/medicines')
@login_required
def index():
    # Filtering & Search parameters
    search_query = request.args.get('q', '').strip()
    status_filter = request.args.get('status', 'all').strip()
    category_filter = request.args.get('category', '').strip()
    family_filter = request.args.get('family_member_id', '').strip()
    sort_by = request.args.get('sort', 'expiry_asc').strip()
    
    query = Medicine.query.filter_by(user_id=current_user.id)
    
    # 1. Search Query
    if search_query:
        search_pattern = f"%{search_query}%"
        query = query.filter(
            db.or_(
                Medicine.name.ilike(search_pattern),
                Medicine.generic_name.ilike(search_pattern),
                Medicine.brand_name.ilike(search_pattern),
                Medicine.manufacturer.ilike(search_pattern),
                Medicine.batch_number.ilike(search_pattern)
            )
        )
        
    # 2. Category Filter
    if category_filter and category_filter != 'all':
        query = query.filter(Medicine.category == category_filter)
        
    # 3. Family Member Filter
    if family_filter:
        try:
            fam_id = int(family_filter)
            query = query.filter(Medicine.family_member_id == fam_id)
        except ValueError:
            pass
            
    today = date.today()
    
    # 4. Expiry / Stock Status Filter
    if status_filter == 'expired':
        query = query.filter(Medicine.expiry_date < today)
    elif status_filter == 'expiring_soon':
        query = query.filter(Medicine.expiry_date >= today, Medicine.expiry_date <= today.replace(year=today.year, month=today.month) if False else (Medicine.expiry_date <= db.func.date(today, '+30 days')))
    elif status_filter == 'safe':
        query = query.filter(Medicine.expiry_date > db.func.date(today, '+90 days'))
    elif status_filter == 'low_stock':
        query = query.filter(Medicine.quantity <= Medicine.minimum_stock)
        
    # 5. Sorting
    if sort_by == 'expiry_desc':
        query = query.order_by(Medicine.expiry_date.desc())
    elif sort_by == 'name_asc':
        query = query.order_by(Medicine.name.asc())
    elif sort_by == 'quantity_desc':
        query = query.order_by(Medicine.quantity.desc())
    elif sort_by == 'recently_added':
        query = query.order_by(Medicine.created_at.desc())
    else:  # expiry_asc default
        query = query.order_by(Medicine.expiry_date.asc())
        
    medicines = query.all()
    family_members = FamilyMember.query.filter_by(user_id=current_user.id).all()
    
    categories = ['tablet', 'capsule', 'syrup', 'injection', 'cream', 'drops', 'inhaler', 'ointment', 'gel', 'powder', 'other']
    
    return render_template(
        'medicines/index.html',
        medicines=medicines,
        family_members=family_members,
        categories=categories,
        current_search=search_query,
        current_status=status_filter,
        current_category=category_filter,
        current_family=family_filter,
        current_sort=sort_by
    )

@medicines_bp.route('/medicines/add', methods=['GET', 'POST'])
@login_required
def add():
    family_members = FamilyMember.query.filter_by(user_id=current_user.id).all()
    categories = ['tablet', 'capsule', 'syrup', 'injection', 'cream', 'drops', 'inhaler', 'ointment', 'gel', 'powder', 'other']
    
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        generic_name = request.form.get('generic_name', '').strip()
        brand_name = request.form.get('brand_name', '').strip()
        manufacturer = request.form.get('manufacturer', '').strip()
        category = request.form.get('category', 'tablet').strip().lower()
        dosage = request.form.get('dosage', '').strip()
        form = request.form.get('form', 'Strip').strip()
        
        try:
            quantity = int(request.form.get('quantity', 1))
            minimum_stock = int(request.form.get('minimum_stock', 5))
        except ValueError:
            flash('Quantity and minimum stock must be valid numbers.', 'danger')
            return redirect(url_for('medicines.add'))
            
        batch_number = request.form.get('batch_number', '').strip()
        mfg_date_str = request.form.get('manufacturing_date', '').strip()
        exp_date_str = request.form.get('expiry_date', '').strip()
        
        if not name or not exp_date_str:
            flash('Medicine Name and Expiry Date are required fields.', 'danger')
            return redirect(url_for('medicines.add'))
            
        try:
            expiry_date = datetime.strptime(exp_date_str, '%Y-%m-%d').date()
        except ValueError:
            flash('Invalid Expiry Date format. Expected YYYY-MM-DD.', 'danger')
            return redirect(url_for('medicines.add'))
            
        manufacturing_date = None
        if mfg_date_str:
            try:
                manufacturing_date = datetime.strptime(mfg_date_str, '%Y-%m-%d').date()
            except ValueError:
                pass
                
        family_member_id = request.form.get('family_member_id')
        family_member_id = int(family_member_id) if family_member_id and family_member_id.isdigit() else None
        
        storage_condition = request.form.get('storage_condition', 'Store in a cool, dry place')
        prescription_required = bool(request.form.get('prescription_required'))
        notes = request.form.get('notes', '').strip()
        
        # Image Upload Handling
        image_path = None
        if 'image' in request.files:
            file = request.files['image']
            if file and file.filename and allowed_file(file.filename):
                safe_name = secure_filename(file.filename)
                unique_name = f"{uuid.uuid4().hex}_{safe_name}"
                upload_dir = current_app.config['UPLOAD_FOLDER']
                os.makedirs(upload_dir, exist_ok=True)
                full_save_path = os.path.join(upload_dir, unique_name)
                file.save(full_save_path)
                image_path = f"uploads/medicines/{unique_name}"
                
        medicine = Medicine(
            user_id=current_user.id,
            family_member_id=family_member_id,
            name=name,
            generic_name=generic_name,
            brand_name=brand_name,
            manufacturer=manufacturer,
            category=category,
            dosage=dosage,
            form=form,
            quantity=quantity,
            minimum_stock=minimum_stock,
            batch_number=batch_number,
            manufacturing_date=manufacturing_date,
            expiry_date=expiry_date,
            storage_condition=storage_condition,
            prescription_required=prescription_required,
            image_path=image_path,
            notes=notes
        )
        
        db.session.add(medicine)
        db.session.commit()
        
        flash(f"Medicine '{medicine.name}' added successfully!", 'success')
        return redirect(url_for('medicines.detail', medicine_id=medicine.id))
        
    return render_template('medicines/form.html', medicine=None, family_members=family_members, categories=categories)

@medicines_bp.route('/medicines/<int:medicine_id>')
@login_required
def detail(medicine_id: int):
    medicine = Medicine.query.filter_by(id=medicine_id, user_id=current_user.id).first_or_404()
    return render_template('medicines/detail.html', medicine=medicine)

@medicines_bp.route('/medicines/<int:medicine_id>/edit', methods=['GET', 'POST'])
@login_required
def edit(medicine_id: int):
    medicine = Medicine.query.filter_by(id=medicine_id, user_id=current_user.id).first_or_404()
    family_members = FamilyMember.query.filter_by(user_id=current_user.id).all()
    categories = ['tablet', 'capsule', 'syrup', 'injection', 'cream', 'drops', 'inhaler', 'ointment', 'gel', 'powder', 'other']
    
    if request.method == 'POST':
        medicine.name = request.form.get('name', '').strip()
        medicine.generic_name = request.form.get('generic_name', '').strip()
        medicine.brand_name = request.form.get('brand_name', '').strip()
        medicine.manufacturer = request.form.get('manufacturer', '').strip()
        medicine.category = request.form.get('category', 'tablet').strip().lower()
        medicine.dosage = request.form.get('dosage', '').strip()
        medicine.form = request.form.get('form', 'Strip').strip()
        
        try:
            medicine.quantity = int(request.form.get('quantity', medicine.quantity))
            medicine.minimum_stock = int(request.form.get('minimum_stock', medicine.minimum_stock))
        except ValueError:
            flash('Quantity and minimum stock must be numbers.', 'danger')
            return redirect(url_for('medicines.edit', medicine_id=medicine.id))
            
        medicine.batch_number = request.form.get('batch_number', '').strip()
        
        exp_date_str = request.form.get('expiry_date', '').strip()
        if exp_date_str:
            try:
                medicine.expiry_date = datetime.strptime(exp_date_str, '%Y-%m-%d').date()
            except ValueError:
                flash('Invalid Expiry Date format.', 'danger')
                return redirect(url_for('medicines.edit', medicine_id=medicine.id))
                
        mfg_date_str = request.form.get('manufacturing_date', '').strip()
        if mfg_date_str:
            try:
                medicine.manufacturing_date = datetime.strptime(mfg_date_str, '%Y-%m-%d').date()
            except ValueError:
                medicine.manufacturing_date = None
        else:
            medicine.manufacturing_date = None
            
        family_member_id = request.form.get('family_member_id')
        medicine.family_member_id = int(family_member_id) if family_member_id and family_member_id.isdigit() else None
        
        medicine.storage_condition = request.form.get('storage_condition', medicine.storage_condition)
        medicine.prescription_required = bool(request.form.get('prescription_required'))
        medicine.notes = request.form.get('notes', '').strip()
        
        # Check for image replacement
        if 'image' in request.files:
            file = request.files['image']
            if file and file.filename and allowed_file(file.filename):
                safe_name = secure_filename(file.filename)
                unique_name = f"{uuid.uuid4().hex}_{safe_name}"
                upload_dir = current_app.config['UPLOAD_FOLDER']
                os.makedirs(upload_dir, exist_ok=True)
                full_save_path = os.path.join(upload_dir, unique_name)
                file.save(full_save_path)
                medicine.image_path = f"uploads/medicines/{unique_name}"
                
        db.session.commit()
        flash(f"Medicine '{medicine.name}' updated successfully!", 'success')
        return redirect(url_for('medicines.detail', medicine_id=medicine.id))
        
    return render_template('medicines/form.html', medicine=medicine, family_members=family_members, categories=categories)

@medicines_bp.route('/medicines/<int:medicine_id>/delete', methods=['POST'])
@login_required
def delete(medicine_id: int):
    medicine = Medicine.query.filter_by(id=medicine_id, user_id=current_user.id).first_or_404()
    med_name = medicine.name
    db.session.delete(medicine)
    db.session.commit()
    flash(f"Medicine '{med_name}' was removed from inventory.", 'info')
    return redirect(url_for('medicines.index'))

@medicines_bp.route('/update_stock/<int:medicine_id>', methods=['POST'])
@login_required
def update_stock(medicine_id: int):
    """Preserves and refactors existing AJAX stock update functionality from original script.js."""
    medicine = Medicine.query.filter_by(id=medicine_id, user_id=current_user.id).first()
    if not medicine:
        return jsonify({'success': False, 'error': 'Medicine not found or access denied.'}), 404
        
    new_quantity = request.form.get('quantity')
    if new_quantity is None and request.is_json:
        data = request.get_json() or {}
        new_quantity = data.get('quantity')
        
    try:
        medicine.quantity = max(0, int(new_quantity))
        db.session.commit()
        return jsonify({
            'success': True,
            'medicine_id': medicine.id,
            'new_quantity': medicine.quantity,
            'stock_status': medicine.stock_status,
            'message': f"Stock for '{medicine.name}' updated to {medicine.quantity}."
        })
    except (TypeError, ValueError):
        return jsonify({'success': False, 'error': 'Invalid quantity provided.'}), 400
