// ==========================================================================
// Mr. Medico - Core Application JavaScript
// ==========================================================================

// 1. Theme Management (Light, Dark, System)
(function initTheme() {
    const savedTheme = localStorage.getItem('mr_medico_theme') || 'system';
    applyTheme(savedTheme);
})();

function applyTheme(theme) {
    let effectiveTheme = theme;
    if (theme === 'system') {
        effectiveTheme = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    }
    document.documentElement.setAttribute('data-theme', effectiveTheme);
    document.documentElement.setAttribute('data-bs-theme', effectiveTheme);
    localStorage.setItem('mr_medico_theme', theme);
    
    // Update all theme toggle icons across the page
    const icons = document.querySelectorAll('.theme-toggle-icon, #themeIcon, #themeIconAuth');
    icons.forEach(icon => {
        icon.className = effectiveTheme === 'dark' ? 'fas fa-sun text-warning' : 'fas fa-moon text-secondary';
    });
}

function toggleTheme() {
    const currentTheme = localStorage.getItem('mr_medico_theme') || 'system';
    const nextTheme = currentTheme === 'dark' ? 'light' : 'dark';
    applyTheme(nextTheme);
}

// 2. Preserved & Refactored Stock Update AJAX from original script.js
async function updateStock(medicineId) {
    const form = document.getElementById(`stockForm${medicineId}`);
    if (!form) return;
    
    const formData = new FormData(form);
    const updateButton = form.querySelector('.btn-primary');
    const originalText = updateButton ? updateButton.innerHTML : 'Update';
    
    if (updateButton) {
        updateButton.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Saving...';
        updateButton.disabled = true;
    }
    
    try {
        const response = await fetch(`/update_stock/${medicineId}`, {
            method: 'POST',
            body: formData
        });
        
        const result = await response.json();
        
        if (result.success) {
            // Close modal if open
            const modalEl = document.getElementById(`stockModal${medicineId}`);
            if (modalEl && window.bootstrap) {
                const modal = bootstrap.Modal.getInstance(modalEl);
                if (modal) modal.hide();
            }
            
            // Reload page to reflect changes across tables & dashboard cards
            setTimeout(() => {
                location.reload();
            }, 300);
        } else {
            alert('Error: ' + (result.error || 'Failed to update stock.'));
        }
    } catch (error) {
        console.error('Error updating stock:', error);
        alert('A network error occurred while updating stock.');
    } finally {
        if (updateButton) {
            updateButton.innerHTML = originalText;
            updateButton.disabled = false;
        }
    }
}

// 3. Mobile Sidebar Toggle
function toggleSidebar() {
    const sidebar = document.querySelector('.app-sidebar');
    if (sidebar) {
        sidebar.classList.toggle('show');
    }
}

// 4. Auto-dismiss alerts after 5 seconds (preserved from original script.js)
document.addEventListener('DOMContentLoaded', function() {
    setTimeout(() => {
        const alerts = document.querySelectorAll('.alert-dismissible');
        alerts.forEach(alert => {
            if (window.bootstrap && bootstrap.Alert) {
                const bsAlert = new bootstrap.Alert(alert);
                bsAlert.close();
            }
        });
    }, 5000);
});
