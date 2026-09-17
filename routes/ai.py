from flask import Blueprint, render_template, request, jsonify, current_app
from flask_login import login_required, current_user
from services.ai_copilot_service import AICopilotService

ai_bp = Blueprint('ai', __name__)

@ai_bp.route('/ai')
@login_required
def index():
    initial_query = request.args.get('q', '').strip()
    return render_template('ai/index.html', initial_query=initial_query)

@ai_bp.route('/api/ai/chat', methods=['POST'])
@login_required
def chat():
    data = request.get_json() or {}
    message = data.get('message', '').strip()
    
    if not message:
        return jsonify({'success': False, 'error': 'Empty message.'}), 400
        
    api_key = current_app.config.get('GEMINI_API_KEY', '')
    result = AICopilotService.answer_query(current_user.id, message, api_key=api_key)
    
    return jsonify({
        'success': True,
        'response': result['response'],
        'source': result.get('source', 'ASSISTANT'),
        'intent': result.get('intent', 'GENERAL'),
        'citations': result.get('citations', [])
    })
