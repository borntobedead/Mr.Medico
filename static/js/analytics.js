// ==========================================================================
// Mr. Medico - Analytics Charts (Chart.js)
// ==========================================================================

function initAnalyticsCharts(breakdown) {
    if (!window.Chart) return;
    
    // Theme-sensitive colors
    const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
    const textColor = isDark ? '#94a3b8' : '#64748b';
    const gridColor = isDark ? '#1e293b' : '#f1f5f9';
    
    // 1. Category Chart
    const catCanvas = document.getElementById('categoryChart');
    if (catCanvas && breakdown.categories) {
        new Chart(catCanvas, {
            type: 'doughnut',
            data: {
                labels: Object.keys(breakdown.categories),
                datasets: [{
                    data: Object.values(breakdown.categories),
                    backgroundColor: [
                        '#2563eb', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6',
                        '#06b6d4', '#ec4899', '#14b8a6', '#f97316', '#64748b'
                    ],
                    borderWidth: 0
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { position: 'bottom', labels: { color: textColor } }
                }
            }
        });
    }
    
    // 2. Expiry Buckets Chart
    const expCanvas = document.getElementById('expiryChart');
    if (expCanvas && breakdown.expiry_buckets) {
        new Chart(expCanvas, {
            type: 'bar',
            data: {
                labels: Object.keys(breakdown.expiry_buckets),
                datasets: [{
                    label: 'Medicines',
                    data: Object.values(breakdown.expiry_buckets),
                    backgroundColor: [
                        '#ef4444', // Expired
                        '#f97316', // 1-7 Days
                        '#f59e0b', // 8-30 Days
                        '#06b6d4', // 31-90 Days
                        '#10b981'  // Safe
                    ],
                    borderRadius: 6
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    x: { grid: { display: false }, ticks: { color: textColor } },
                    y: { beginAtZero: true, grid: { color: gridColor }, ticks: { color: textColor, stepSize: 1 } }
                },
                plugins: {
                    legend: { display: false }
                }
            }
        });
    }
    
    // 3. Stock Health Chart
    const stockCanvas = document.getElementById('stockChart');
    if (stockCanvas && breakdown.stock_buckets) {
        new Chart(stockCanvas, {
            type: 'pie',
            data: {
                labels: Object.keys(breakdown.stock_buckets),
                datasets: [{
                    data: Object.values(breakdown.stock_buckets),
                    backgroundColor: ['#10b981', '#f59e0b', '#ef4444'],
                    borderWidth: 0
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { position: 'bottom', labels: { color: textColor } }
                }
            }
        });
    }
    
    // 4. Monthly Additions Line Chart
    const monthlyCanvas = document.getElementById('monthlyChart');
    if (monthlyCanvas && breakdown.monthly_additions) {
        new Chart(monthlyCanvas, {
            type: 'line',
            data: {
                labels: Object.keys(breakdown.monthly_additions),
                datasets: [{
                    label: 'Added Medicines',
                    data: Object.values(breakdown.monthly_additions),
                    borderColor: '#2563eb',
                    backgroundColor: 'rgba(37, 99, 235, 0.1)',
                    fill: true,
                    tension: 0.35,
                    borderWidth: 3,
                    pointBackgroundColor: '#2563eb'
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    x: { grid: { display: false }, ticks: { color: textColor } },
                    y: { beginAtZero: true, grid: { color: gridColor }, ticks: { color: textColor, stepSize: 1 } }
                },
                plugins: {
                    legend: { display: false }
                }
            }
        });
    }
}
