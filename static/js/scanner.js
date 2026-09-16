// ==========================================================================
// Mr. Medico - Camera Scanner & OCR Processor
// ==========================================================================

let stream = null;

async function startCamera() {
    const video = document.getElementById('cameraVideo');
    const cameraPlaceholder = document.getElementById('cameraPlaceholder');
    const btnStart = document.getElementById('btnStartCamera');
    const btnCapture = document.getElementById('btnCapture');
    
    try {
        stream = await navigator.mediaDevices.getUserMedia({
            video: { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 720 } }
        });
        video.srcObject = stream;
        video.style.display = 'block';
        cameraPlaceholder.style.display = 'none';
        btnStart.style.display = 'none';
        btnCapture.style.display = 'inline-flex';
    } catch (err) {
        console.error('Camera access error:', err);
        alert('Could not access device camera. You can still upload a picture of the packaging directly using the file upload option below.');
    }
}

function stopCamera() {
    if (stream) {
        stream.getTracks().forEach(track => track.stop());
        stream = null;
    }
}

function captureSnapshot() {
    const video = document.getElementById('cameraVideo');
    const canvas = document.getElementById('captureCanvas');
    const context = canvas.getContext('2d');
    
    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    
    const dataUrl = canvas.toDataURL('image/jpeg', 0.85);
    stopCamera();
    
    // Hide video, show snapshot preview
    video.style.display = 'none';
    const previewImg = document.getElementById('snapshotPreview');
    previewImg.src = dataUrl;
    previewImg.style.display = 'block';
    
    // Process captured image
    processScan({ camera_data: dataUrl });
}

function handleFileUpload(event) {
    const file = event.target.files[0];
    if (!file) return;
    
    const previewImg = document.getElementById('snapshotPreview');
    const cameraPlaceholder = document.getElementById('cameraPlaceholder');
    
    previewImg.src = URL.createObjectURL(file);
    previewImg.style.display = 'block';
    cameraPlaceholder.style.display = 'none';
    
    const formData = new FormData();
    formData.append('image', file);
    processScan(formData, true);
}

async function processScan(payload, isFormData = false) {
    const loadingEl = document.getElementById('scanLoading');
    const resultSection = document.getElementById('verificationSection');
    
    loadingEl.style.display = 'block';
    resultSection.style.display = 'none';
    
    try {
        let options = { method: 'POST' };
        if (isFormData) {
            options.body = payload;
        } else {
            const formData = new FormData();
            formData.append('camera_data', payload.camera_data);
            options.body = formData;
        }
        
        const res = await fetch('/scanner/process', { ...options });
        const data = await res.json();
        
        loadingEl.style.display = 'none';
        
        if (data.success && data.extracted_data) {
            const conf = data.confidence || 75;
            updateConfidenceDisplay(conf);
            populateVerificationForm(data.extracted_data, data.image_path);
            resultSection.style.display = 'block';
            resultSection.scrollIntoView({ behavior: 'smooth' });
        } else {
            alert('OCR extraction could not detect medicine details. Please enter details manually.');
            resultSection.style.display = 'block';
        }
    } catch (err) {
        loadingEl.style.display = 'none';
        console.error('Scan error:', err);
        alert('An error occurred during scanning. You can verify and complete the details manually.');
        resultSection.style.display = 'block';
    }
}

function updateConfidenceDisplay(score) {
    const scoreEl = document.getElementById('confidenceScoreDisplay');
    const barEl = document.getElementById('confidenceProgressBar');
    if (scoreEl && barEl) {
        scoreEl.innerText = `${score}%`;
        barEl.style.width = `${score}%`;
        barEl.className = `progress-bar ${score >= 80 ? 'bg-success' : score >= 50 ? 'bg-primary' : 'bg-warning'}`;
    }
}

// Check for live client-side BarcodeDetector
async function scanBarcodeFromCanvas(canvas) {
    if ('BarcodeDetector' in window) {
        try {
            const detector = new BarcodeDetector({ formats: ['qr_code', 'ean_13', 'ean_8', 'upc_a', 'data_matrix', 'code_128'] });
            const barcodes = await detector.detect(canvas);
            if (barcodes && barcodes.length > 0) {
                const rawValue = barcodes[0].rawValue;
                console.log('Barcode detected client-side:', rawValue);
                // Send to backend barcode parser
                const res = await fetch('/scanner/barcode', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ barcode: rawValue })
                });
                const result = await res.json();
                if (result.success && result.extracted_data) {
                    populateVerificationForm(result.extracted_data);
                    updateConfidenceDisplay(result.confidence || 85);
                    const resultSection = document.getElementById('verificationSection');
                    if (resultSection) resultSection.style.display = 'block';
                }
            }
        } catch (e) {
            console.warn('BarcodeDetector error:', e);
        }
    }
}

function populateVerificationForm(data, imagePath) {
    if (data.name) document.getElementById('medName').value = data.name;
    if (data.generic_name) document.getElementById('medGeneric').value = data.generic_name;
    if (data.brand_name && document.getElementById('medBrand')) document.getElementById('medBrand').value = data.brand_name;
    if (data.manufacturer && document.getElementById('medManufacturer')) document.getElementById('medManufacturer').value = data.manufacturer;
    if (data.dosage) document.getElementById('medDosage').value = data.dosage;
    if (data.category) document.getElementById('medCategory').value = data.category;
    if (data.form) document.getElementById('medForm').value = data.form;
    if (data.batch_number) document.getElementById('medBatch').value = data.batch_number;
    if (data.manufacturing_date) document.getElementById('medMfgDate').value = data.manufacturing_date;
    if (data.expiry_date) document.getElementById('medExpDate').value = data.expiry_date;
    if (data.storage_condition) document.getElementById('medStorage').value = data.storage_condition;
    if (data.quantity) document.getElementById('medQty').value = data.quantity;
    if (imagePath && document.getElementById('medImagePath')) document.getElementById('medImagePath').value = imagePath;
}
