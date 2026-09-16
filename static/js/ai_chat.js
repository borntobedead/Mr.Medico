// ==========================================================================
// Mr. Medico - AI Copilot Chat Interface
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
            appendMessage(data.response, 'assistant', data.source);
        } else {
            appendMessage("I apologize, but I encountered an issue processing your request.", 'assistant');
        }
    } catch (err) {
        if (typingIndicator) typingIndicator.style.display = 'none';
        console.error('AI chat error:', err);
        appendMessage("A network error occurred. Please try again.", 'assistant');
    }
}

function appendMessage(content, sender, source = null) {
    const container = document.getElementById('chatMessages');
    const wrapper = document.createElement('div');
    wrapper.className = `d-flex mb-3 ${sender === 'user' ? 'justify-content-end' : 'justify-content-start'}`;
    
    // Convert markdown basic formatting (bold, italic, bullets)
    let formatted = content
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\*(.*?)\*/g, '<em>$1</em>')
        .replace(/\n/g, '<br>');
        
    let sourceBadge = '';
    if (source === 'DATABASE_INFORMATION') {
        sourceBadge = '<span class="badge bg-primary-subtle text-primary mb-1"><i class="fas fa-database me-1"></i> Cabinet Database</span><br>';
    } else if (source === 'GENERAL_EDUCATIONAL_AI') {
        sourceBadge = '<span class="badge bg-info-subtle text-info mb-1"><i class="fas fa-book-medical me-1"></i> Educational Info</span><br>';
    }
    
    const bubble = document.createElement('div');
    bubble.className = `p-3 rounded-4 shadow-sm ${
        sender === 'user'
            ? 'bg-primary text-white rounded-bottom-end-0'
            : 'bg-card text-main border rounded-bottom-start-0'
    }`;
    bubble.style.maxWidth = '80%';
    bubble.innerHTML = `${sourceBadge}${formatted}`;
    
    wrapper.appendChild(bubble);
    container.appendChild(wrapper);
    container.scrollTop = container.scrollHeight;
}

function sendPreset(text) {
    sendAiMessage(text);
}
