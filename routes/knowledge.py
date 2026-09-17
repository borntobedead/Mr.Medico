from flask import Blueprint, render_template, request, jsonify, abort
from flask_login import login_required
from services.knowledge_service import KnowledgeService
from models.knowledge import MedicineKnowledge, MedicineInteraction

knowledge_bp = Blueprint('knowledge', __name__)

@knowledge_bp.route('/knowledge')
def index():
    query = request.args.get('q', '').strip()
    page = request.args.get('page', 1, type=int)
    per_page = 15
    offset = (page - 1) * per_page
    
    results, total = KnowledgeService.search(query, limit=per_page, offset=offset)
    total_pages = (total + per_page - 1) // per_page
    
    # Common therapeutic classes for quick filtering
    classes = [
        "Analgesic & Antipyretic",
        "Nonsteroidal Anti-inflammatory Drug (NSAID)",
        "Broad-spectrum Beta-lactam Antibiotic",
        "Macrolide Antibiotic",
        "Proton Pump Inhibitor (PPI)",
        "Biguanide Antidiabetic Agent",
        "HMG-CoA Reductase Inhibitor (Statin)",
        "Angiotensin II Receptor Blocker (ARB)",
        "Dihydropyridine Calcium Channel Blocker",
        "Second-Generation Antihistamine (H1 Blocker)",
        "Leukotriene Receptor Antagonist",
        "Fluoroquinolone Antibiotic",
        "Synthetic Thyroid Hormone (T4)"
    ]
    
    return render_template(
        'knowledge/index.html',
        medicines=results,
        query=query,
        page=page,
        total_pages=total_pages,
        total=total,
        classes=classes
    )

@knowledge_bp.route('/knowledge/<int:med_id>')
def detail(med_id):
    medicine = KnowledgeService.get_by_id(med_id)
    if not medicine:
        abort(404)
        
    return render_template('knowledge/detail.html', medicine=medicine)

@knowledge_bp.route('/knowledge/interactions', methods=['GET', 'POST'])
def interactions_checker():
    results = []
    selected_items = []
    
    if request.method == 'POST':
        raw_items = request.form.get('medicines_list', '')
        selected_items = [i.strip() for i in raw_items.split(',') if i.strip()]
        if len(selected_items) >= 2:
            results = KnowledgeService.check_interactions(selected_items)
            
    return render_template(
        'knowledge/interactions.html',
        results=results,
        selected_items=selected_items
    )

@knowledge_bp.route('/api/knowledge/search')
def api_search():
    query = request.args.get('q', '').strip()
    limit = request.args.get('limit', 10, type=int)
    results, total = KnowledgeService.search(query, limit=limit)
    return jsonify({
        'query': query,
        'total': total,
        'results': [m.to_dict() for m in results]
    })

@knowledge_bp.route('/api/knowledge/interactions', methods=['POST'])
def api_check_interactions():
    data = request.get_json() or {}
    items = data.get('medicines', [])
    if not isinstance(items, list) or len(items) < 2:
        return jsonify({'error': 'Please provide at least two medicine names or active ingredients.'}), 400
        
    interactions = KnowledgeService.check_interactions(items)
    return jsonify({
        'count': len(interactions),
        'has_major_interactions': any(i.get('severity') == 'Major' for i in interactions),
        'interactions': interactions
    })
