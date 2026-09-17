// ==========================================================================
// Mr. Medico - Grounded AI Assistant Chat Interface
// ==========================================================================

async function sendAiMessage(userText = null) {
    const input = document.getElementById('aiChatInput');
    const text = userText || (input ? input.value.trim() : '');
    
    if (!text) return;
    if (input) input.value = '';
    
    const messagesContainer = document.getElementById('chatMessages');
    
    // 1. Append User Message
    appendMessage(text, 'user');
    
    // 2. Show Typing Indicator
    const typingIndicator = document.getElementById('typingIndicator');
    if (typingIndicator) typingIndicator.style.display = 'flex';
    messagesContainer.scrollTop = messagesContainer.scrollHeight;
    
    try {
        const response = await fetch('/api/ai/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message: text })
        });
        
        const data = await response.json();
        if (typingIndicator) typingIndicator.style.display = 'none';
        
        if (data.success && data.response) {
            appendMessage(data.response, 'assistant', data.source, data.citations);
        } else {
            appendMessage(data.error || "I apologize, but I encountered an issue processing your request.", 'assistant');
        }
    } catch (err) {
        if (typingIndicator) typingIndicator.style.display = 'none';
        console.error('AI chat error:', err);
        appendMessage("A network error occurred. Please verify your connection and try again.", 'assistant');
    }
}

function appendMessage(content, sender, source = null, citations = []) {
    const container = document.getElementById('chatMessages');
    const wrapper = document.createElement('div');
    wrapper.className = `d-flex mb-3 ${sender === 'user' ? 'justify-content-end' : 'justify-content-start'}`;
    
    // Format markdown
    let formatted = content
        .replace(/### (.*?)\n/g, '<h6 class="fw-bold text-primary mt-2 mb-1">$1</h6>')
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\*(.*?)\*/g, '<em>$1</em>')
        .replace(/`([^`]+)`/g, '<code class="px-1">$1</code>')
        .replace(/\n/g, '<br>');
        
    let headerBadge = '';
    if (source === 'INVENTORY_TOOL') {
        headerBadge = '<span class="badge bg-primary-subtle text-primary border border-primary-subtle mb-2 small"><i class="fas fa-database me-1"></i> User Cabinet Database</span><br>';
    } else if (source === 'KNOWLEDGE_TOOL') {
        headerBadge = '<span class="badge bg-info-subtle text-info border border-info-subtle mb-2 small"><i class="fas fa-book-medical me-1"></i> Pharmacopoeia Knowledge Base</span><br>';
    } else if (source === 'SCAN_TOOL') {
        headerBadge = '<span class="badge bg-success-subtle text-success border border-success-subtle mb-2 small"><i class="fas fa-camera me-1"></i> Scan Telemetry</span><br>';
    } else if (source === 'SAFETY_GUARD') {
        headerBadge = '<span class="badge bg-warning-subtle text-warning border border-warning-subtle mb-2 small"><i class="fas fa-shield-alt me-1"></i> Safety Boundary</span><br>';
    } else if (source === 'PROMPT_INJECTION_DEFENSE') {
        headerBadge = '<span class="badge bg-danger-subtle text-danger border border-danger-subtle mb-2 small"><i class="fas fa-user-shield me-1"></i> Security Defense</span><br>';
    }

    let citationsHtml = '';
    if (citations && citations.length > 0) {
        citationsHtml = `
            <div class="mt-2 pt-2 border-top d-flex align-items-center gap-1 flex-wrap small text-muted" style="border-color: rgba(255,255,255,0.08) !important; font-size: 0.72rem;">
                <i class="fas fa-check-circle text-success me-1"></i> Grounded Source:
                ${citations.map(c => `<span class="badge bg-dark-subtle text-muted border border-secondary">${c}</span>`).join(' ')}
            </div>
        `;
    }
    
    const bubble = document.createElement('div');
    bubble.className = `p-3 rounded-4 shadow-sm ${
        sender === 'user'
            ? 'bg-primary text-white rounded-bottom-end-0'
            : 'bg-card text-main border rounded-bottom-start-0'
    }`;
    bubble.style.maxWidth = '85%';
    bubble.innerHTML = `${headerBadge}${formatted}${citationsHtml}`;
    
    wrapper.appendChild(bubble);
    container.appendChild(wrapper);
    container.scrollTop = container.scrollHeight;
}

function sendPreset(text) {
    sendAiMessage(text);
}

// Auto-send query if passed in URL query param
document.addEventListener('DOMContentLoaded', () => {
    if (typeof INITIAL_AI_QUERY !== 'undefined' && INITIAL_AI_QUERY && INITIAL_AI_QUERY.trim()) {
        const input = document.getElementById('aiChatInput');
        if (input) input.value = INITIAL_AI_QUERY;
        sendAiMessage(INITIAL_AI_QUERY);
    }
});
