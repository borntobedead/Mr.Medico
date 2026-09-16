from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from database import db
from models.medicine import Medicine

restock_bp = Blueprint('restock', __name__)

@restock_bp.route('/restock')
@login_required
def index():
    # Medicines needing restock
    restock_list = Medicine.query.filter(
        Medicine.user_id == current_user.id,
        Medicine.quantity <= Medicine.minimum_stock
    ).order_by(Medicine.quantity.asc()).all()
    
    # Healthy stock medicines
    in_stock = Medicine.query.filter(
        Medicine.user_id == current_user.id,
        Medicine.quantity > Medicine.minimum_stock
    ).order_by(Medicine.name.asc()).limit(15).all()
    
    return render_template('restock/index.html', restock_list=restock_list, in_stock=in_stock)

@restock_bp.route('/restock/<int:medicine_id>/add', methods=['POST'])
@login_required
def add_stock(medicine_id: int):
    medicine = Medicine.query.filter_by(id=medicine_id, user_id=current_user.id).first_or_404()
    
    try:
        added_amount = int(request.form.get('add_quantity', 10))
        medicine.quantity += max(1, added_amount)
        db.session.commit()
        flash(f"Restocked '{medicine.name}'! Added {added_amount} units (New Total: {medicine.quantity}).", 'success')
    except (ValueError, TypeError):
        flash('Invalid restock quantity.', 'danger')
        
    return redirect(url_for('restock.index'))
