// ==========================================================================
// Mr. Medico - Interactive Expiry Calendar
// ==========================================================================

function openDayModal(dateStr, medicinesJson) {
    let medicines = [];
    try {
        medicines = JSON.parse(medicinesJson);
    } catch (e) {
        console.error('Error parsing medicines:', e);
    }
    
    document.getElementById('modalDateTitle').textContent = dateStr;
    const container = document.getElementById('modalMedicinesList');
    container.innerHTML = '';
    
    if (!medicines || medicines.length === 0) {
        container.innerHTML = '<p class="text-muted my-3 text-center">No medicines expiring on this date.</p>';
    } else {
        const listGroup = document.createElement('div');
        listGroup.className = 'list-group list-group-flush';
        
        medicines.forEach(m => {
            const item = document.createElement('a');
            item.href = `/medicines/${m.id}`;
            item.className = 'list-group-item list-group-item-action d-flex justify-content-between align-items-center py-3';
            item.innerHTML = `
                <div>
                    <h6 class="mb-1 text-primary font-weight-bold">${m.name}</h6>
                    <small class="text-muted">${m.category} • Qty: ${m.quantity}</small>
                </div>
                <span class="badge ${m.badge_class}">${m.status}</span>
            `;
            listGroup.appendChild(item);
        });
        container.appendChild(listGroup);
    }
    
    const modalEl = document.getElementById('dayExpiryModal');
    if (window.bootstrap && bootstrap.Modal) {
        const modal = new bootstrap.Modal(modalEl);
        modal.show();
    }
}
