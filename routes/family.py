from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from database import db
from models.family import FamilyMember
from models.medicine import Medicine

family_bp = Blueprint('family', __name__)

@family_bp.route('/family')
@login_required
def index():
    members = FamilyMember.query.filter_by(user_id=current_user.id).all()
    
    # Calculate counts per family member
    member_data = []
    for m in members:
        meds = Medicine.query.filter_by(user_id=current_user.id, family_member_id=m.id).all()
        member_data.append({
            'member': m,
            'medicines': meds,
            'total_count': len(meds)
        })
        
    # Unassigned medicines
    unassigned = Medicine.query.filter_by(user_id=current_user.id, family_member_id=None).all()
    
    return render_template('family/index.html', member_data=member_data, unassigned=unassigned)

@family_bp.route('/family/add', methods=['POST'])
@login_required
def add():
    name = request.form.get('name', '').strip()
    relationship = request.form.get('relationship', 'Other').strip()
    notes = request.form.get('notes', '').strip()
    
    if not name:
        flash('Family member name is required.', 'danger')
        return redirect(url_for('family.index'))
        
    member = FamilyMember(
        user_id=current_user.id,
        name=name,
        relationship=relationship,
        notes=notes
    )
    db.session.add(member)
    db.session.commit()
    
    flash(f"Family member '{member.name}' added successfully!", 'success')
    return redirect(url_for('family.index'))

@family_bp.route('/family/<int:member_id>/edit', methods=['POST'])
@login_required
def edit(member_id: int):
    member = FamilyMember.query.filter_by(id=member_id, user_id=current_user.id).first_or_404()
    
    name = request.form.get('name', '').strip()
    if name:
        member.name = name
    member.relationship = request.form.get('relationship', member.relationship).strip()
    member.notes = request.form.get('notes', '').strip()
    
    db.session.commit()
    flash(f"Profile for '{member.name}' updated.", 'success')
    return redirect(url_for('family.index'))

@family_bp.route('/family/<int:member_id>/delete', methods=['POST'])
@login_required
def delete(member_id: int):
    member = FamilyMember.query.filter_by(id=member_id, user_id=current_user.id).first_or_404()
    
    # Unassign associated medicines
    Medicine.query.filter_by(family_member_id=member.id).update({'family_member_id': None})
    
    name = member.name
    db.session.delete(member)
    db.session.commit()
    
    flash(f"Family member '{name}' removed. Any associated medicines have been kept and unassigned.", 'info')
    return redirect(url_for('family.index'))
