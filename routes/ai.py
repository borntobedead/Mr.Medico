from flask import Blueprint, render_template, request, jsonify, current_app
from flask_login import login_required, current_user
from services.ai_service import AIService

ai_bp = Blueprint('ai', __name__)

@ai_bp.route('/ai')
@login_required
def index():
    return render_template('ai/index.html')

@ai_bp.route('/api/ai/chat', methods=['POST'])
@login_required
def chat():
    data = request.get_json() or {}
    message = data.get('message', '').strip()
    
    if not message:
        return jsonify({'success': False, 'error': 'Empty message.'}), 400
        
    api_key = current_app.config.get('GEMINI_API_KEY', '')
    result = AIService.process_query(current_user.id, message, api_key=api_key)
    
    return jsonify({
        'success': True,
        'response': result['response'],
        'source': result.get('source', 'ASSISTANT'),
        'intent': result.get('intent', 'GENERAL')
    })
