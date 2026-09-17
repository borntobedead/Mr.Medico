/**
 * ============================================================================
 * Mr. Medico — Production Medicine Image Scanner Controller
 * Multi-Modal Ingestion: Drag & Drop, File Browse, Camera Viewport, Clipboard Paste,
 * Canvas Cropper, Client Quality Assistant, and Verification to Medicine Passport.
 * ============================================================================
 */

(function () {
    'use strict';

    // State Variables
    let currentFile = null;
    let currentObjectUrl = null;
    let cameraStream = null;
    let currentFacingMode = 'environment';
    let cameraModalInstance = null;
    let cropperModalInstance = null;

    // Crop State
    let cropImage = null;
    let cropRect = { x: 50, y: 50, w: 200, h: 200 };
    let isDraggingCrop = false;
    let dragHandle = null;
    let startMousePos = { x: 0, y: 0 };

    // Extraction & Bounding Box State
    let lastScanData = null;
    let showBoundingBoxes = true;
    let stageInterval = null;

    document.addEventListener('DOMContentLoaded', () => {
        initDropZone();
        initFilePicker();
        initClipboardPaste();
        initCamera();
        initCropper();
        initScanEngine();
        initVerificationForm();
        initVisualExtractionCanvas();
    });

    /* ==========================================================================
       1. Drag & Drop Controller
       ========================================================================== */
    function initDropZone() {
        const dropZone = document.getElementById('dropZone');
        const idleContent = document.getElementById('dropZoneIdleContent');
        const activeContent = document.getElementById('dropZoneActiveContent');
        let dragCounter = 0;

        // Prevent default browser file opening across entire window
        ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
            window.addEventListener(eventName, (e) => e.preventDefault(), false);
            document.body.addEventListener(eventName, (e) => e.preventDefault(), false);
        });

        if (!dropZone) return;

        dropZone.addEventListener('dragenter', (e) => {
            e.preventDefault();
            dragCounter++;
            dropZone.classList.add('drag-active');
            if (idleContent) idleContent.classList.add('d-none');
            if (activeContent) activeContent.classList.remove('d-none');
        });

        dropZone.addEventListener('dragover', (e) => {
            e.preventDefault();
            e.dataTransfer.dropEffect = 'copy';
        });

        dropZone.addEventListener('dragleave', (e) => {
            e.preventDefault();
            dragCounter--;
            if (dragCounter <= 0) {
                dragCounter = 0;
                dropZone.classList.remove('drag-active');
                if (idleContent) idleContent.classList.remove('d-none');
                if (activeContent) activeContent.classList.add('d-none');
            }
        });

        dropZone.addEventListener('drop', (e) => {
            e.preventDefault();
            dragCounter = 0;
            dropZone.classList.remove('drag-active');
            if (idleContent) idleContent.classList.remove('d-none');
            if (activeContent) activeContent.classList.add('d-none');

            const files = e.dataTransfer.files;
            if (files && files.length > 0) {
                handleSelectedFile(files[0]);
            }
        });

        // Keyboard navigation (Enter or Space triggers file picker)
        dropZone.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                document.getElementById('filePickerInput')?.click();
            }
        });
    }

    /* ==========================================================================
       2. File Picker Controller
       ========================================================================== */
    function initFilePicker() {
        const btnBrowse = document.getElementById('btnBrowseFile');
        const fileInput = document.getElementById('filePickerInput');

        if (btnBrowse && fileInput) {
            btnBrowse.addEventListener('click', (e) => {
                e.stopPropagation();
                fileInput.click();
            });

            fileInput.addEventListener('change', (e) => {
                if (e.target.files && e.target.files.length > 0) {
                    handleSelectedFile(e.target.files[0]);
                    fileInput.value = ''; // Allow re-selecting identical file
                }
            });
        }
    }

    /* ==========================================================================
       3. Clipboard Paste Controller (Ctrl+V)
       ========================================================================== */
    function initClipboardPaste() {
        window.addEventListener('paste', (e) => {
            // Ignore paste if user is typing in an input, textarea, or contenteditable
            const targetTag = e.target?.tagName?.toLowerCase();
            if (targetTag === 'input' || targetTag === 'textarea' || e.target?.isContentEditable) {
                return;
            }

            if (!e.clipboardData) return;

            console.log('[Scanner] CLIPBOARD: Paste event received');
            let imageFound = false;
            const items = e.clipboardData.items;

            if (items && items.length > 0) {
                for (let i = 0; i < items.length; i++) {
                    const item = items[i];
                    if (item.type.startsWith('image/')) {
                        const blob = item.getAsFile();
                        if (blob) {
                            imageFound = true;
                            const filename = `clipboard_${Date.now()}.png`;
                            const file = new File([blob], filename, { type: blob.type || 'image/png' });
                            console.log(`[Scanner] CLIPBOARD: Extracted image blob (${blob.size} bytes, type: ${blob.type})`);
                            handleSelectedFile(file);

                            const toastEl = document.getElementById('pasteToast');
                            if (toastEl && window.bootstrap) {
                                const toast = new bootstrap.Toast(toastEl, { delay: 3500 });
                                toast.show();
                            }
                            break;
                        }
                    }
                }
            }

            // If no image blob was found, inspect text data (e.g. Copy Image Address was used)
            if (!imageFound) {
                const pastedText = (e.clipboardData.getData('text/plain') || '').trim();
                if (/^(?:https?:\/\/|www\.|data:image\/|[a-z0-9]+:\/\/)/i.test(pastedText) || pastedText.includes('://')) {
                    console.warn('[Scanner] CLIPBOARD: URL detected instead of image data');
                    showScanError("No image data was found in the clipboard. Use 'Copy Image' instead of 'Copy Image Address', or upload the image directly.");
                }
            }
        });

        const btnPaste = document.getElementById('btnPasteClipboard');
        if (btnPaste) {
            btnPaste.addEventListener('click', async () => {
                try {
                    if (navigator.clipboard && navigator.clipboard.read) {
                        console.log('[Scanner] CLIPBOARD: Reading clipboard via Permissions API');
                        const clipboardItems = await navigator.clipboard.read();
                        let found = false;
                        for (const item of clipboardItems) {
                            for (const type of item.types) {
                                if (type.startsWith('image/')) {
                                    const blob = await item.getType(type);
                                    const file = new File([blob], `pasted_${Date.now()}.png`, { type });
                                    console.log(`[Scanner] CLIPBOARD: Read image item (${blob.size} bytes, type: ${type})`);
                                    handleSelectedFile(file);
                                    found = true;
                                    break;
                                }
                            }
                            if (found) break;
                        }
                        if (!found) {
                            // Check if text is a URL
                            let textContent = '';
                            try {
                                textContent = (await navigator.clipboard.readText() || '').trim();
                            } catch (_) {}

                            if (/^(?:https?:\/\/|www\.|data:image\/|[a-z0-9]+:\/\/)/i.test(textContent) || textContent.includes('://')) {
                                showScanError("No image data was found in the clipboard. Use 'Copy Image' instead of 'Copy Image Address', or upload the image directly.");
                            } else {
                                alert("No image found in clipboard. Use 'Copy Image' (not 'Copy Image Address') or press Ctrl+V directly.");
                            }
                        }
                    } else {
                        alert('Press Ctrl + V (or Cmd + V) anywhere to paste your copied medicine image.');
                    }
                } catch (err) {
                    console.warn('[Scanner] CLIPBOARD: Access error:', err);
                    alert("Clipboard access prompt dismissed or unsupported. Press Ctrl + V directly on this page to paste your image. (Tip: Use 'Copy Image', not 'Copy Image Address')");
                }
            });
        }
    }

    /* ==========================================================================
       4. Camera Viewport Controller
       ========================================================================== */
    function initCamera() {
        const btnTrigger = document.getElementById('btnTriggerCamera');
        const modalEl = document.getElementById('cameraModal');
        const btnSnap = document.getElementById('btnSnapPhoto');
        const btnSwitch = document.getElementById('btnSwitchCamera');

        if (!modalEl) return;

        if (window.bootstrap) {
            cameraModalInstance = new bootstrap.Modal(modalEl);
        }

        if (btnTrigger) {
            btnTrigger.addEventListener('click', () => {
                startCameraStream();
                cameraModalInstance?.show();
            });
        }

        if (btnSnap) {
            btnSnap.addEventListener('click', () => {
                capturePhotoFromCamera();
            });
        }

        if (btnSwitch) {
            btnSwitch.addEventListener('click', () => {
                currentFacingMode = currentFacingMode === 'environment' ? 'user' : 'environment';
                stopCameraStream();
                startCameraStream();
            });
        }

        modalEl.addEventListener('hidden.bs.modal', () => {
            stopCameraStream();
        });
    }

    async function startCameraStream() {
        const video = document.getElementById('modalVideo');
        if (!video) return;

        try {
            cameraStream = await navigator.mediaDevices.getUserMedia({
                video: {
                    facingMode: currentFacingMode,
                    width: { ideal: 1280 },
                    height: { ideal: 720 }
                }
            });
            video.srcObject = cameraStream;
            await video.play();
        } catch (err) {
            console.error('Camera access error:', err);
            alert('Device camera could not be accessed. Please verify camera permissions or upload an image file.');
            cameraModalInstance?.hide();
        }
    }

    window.stopCameraStream = function () {
        if (cameraStream) {
            cameraStream.getTracks().forEach(track => track.stop());
            cameraStream = null;
        }
    };

    function capturePhotoFromCamera() {
        const video = document.getElementById('modalVideo');
        const canvas = document.getElementById('modalCanvas');
        if (!video || !canvas) return;

        canvas.width = video.videoWidth || 1280;
        canvas.height = video.videoHeight || 720;
        const ctx = canvas.getContext('2d');
        ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

        canvas.toBlob((blob) => {
            if (blob) {
                const file = new File([blob], `camera_${Date.now()}.jpg`, { type: 'image/jpeg' });
                window.stopCameraStream();
                cameraModalInstance?.hide();
                handleSelectedFile(file);
            }
        }, 'image/jpeg', 0.92);
    }

    /* ==========================================================================
       5. File Handler, Quality Assistant & Preview Controller
       ========================================================================== */
    function handleSelectedFile(file) {
        if (!file) return;

        // 1. Client-Side Format Validation
        const validMimes = ['image/jpeg', 'image/png', 'image/webp'];
        if (!validMimes.includes(file.type)) {
            showScanError(`Unsupported file format '${file.type || 'unknown'}'. Please upload JPG, PNG, or WEBP.`);
            return;
        }

        // 2. Client-Side File Size Validation (Max 10 MB)
        const maxBytes = 10 * 1024 * 1024;
        if (file.size > maxBytes) {
            showScanError(`File size (${(file.size / (1024 * 1024)).toFixed(1)} MB) exceeds the 10 MB limit.`);
            return;
        }

        hideScanError();
        resetVerificationForm();
        currentFile = file;

        // Cleanup old object URL to prevent memory leaks
        if (currentObjectUrl) {
            URL.revokeObjectURL(currentObjectUrl);
        }
        currentObjectUrl = URL.createObjectURL(file);

        // Load image to verify dimensions & quality
        const img = new Image();
        img.onload = () => {
            // Check minimum dimensions (300 x 300)
            if (img.naturalWidth < 300 || img.naturalHeight < 300) {
                showScanError(`Image is too small (${img.naturalWidth}×${img.naturalHeight} px). Minimum required resolution is 300×300 px.`);
                resetToIdleState();
                return;
            }

            // Quality Assistant check (sample brightness)
            assessClientImageQuality(img);

            // Update Preview Elements
            const previewImg = document.getElementById('imagePreviewElement');
            const fileNameEl = document.getElementById('previewFileName');
            const fileSizeEl = document.getElementById('previewFileSize');

            if (previewImg) previewImg.src = currentObjectUrl;
            if (fileNameEl) fileNameEl.textContent = file.name || 'packaging_photo.jpg';
            if (fileSizeEl) fileSizeEl.textContent = `${(file.size / (1024 * 1024)).toFixed(2)} MB • ${img.naturalWidth}×${img.naturalHeight} px`;

            // Transition UI State to IMAGE_SELECTED
            document.getElementById('dropZoneContainer')?.classList.add('d-none');
            document.getElementById('imagePreviewContainer')?.classList.remove('d-none');
        };

        img.onerror = () => {
            showScanError('⚠️ This image appears to be corrupted or invalid. Please select another image.');
            resetToIdleState();
        };

        img.src = currentObjectUrl;
    }

    function assessClientImageQuality(img) {
        try {
            const canvas = document.createElement('canvas');
            canvas.width = 64;
            canvas.height = 64;
            const ctx = canvas.getContext('2d');
            ctx.drawImage(img, 0, 0, 64, 64);
            const data = ctx.getImageData(0, 0, 64, 64).data;

            let totalLum = 0;
            for (let i = 0; i < data.length; i += 4) {
                // Luminance formula: 0.299*R + 0.587*G + 0.114*B
                totalLum += 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2];
            }
            const avgLum = totalLum / (data.length / 4);

            const warningBox = document.getElementById('qualityWarningBox');
            const warningText = document.getElementById('qualityWarningText');

            if (avgLum < 45) {
                warningText.textContent = 'Lighting looks dim. A brighter capture will give the best text recognition accuracy.';
                warningBox?.classList.remove('d-none');
            } else if (avgLum > 235) {
                warningText.textContent = 'Possible glare detected on packaging. Ensure text remains readable without reflections.';
                warningBox?.classList.remove('d-none');
            } else {
                warningBox?.classList.add('d-none');
            }
        } catch (e) {
            console.debug('Quality assessment skipped:', e);
        }
    }

    function resetToIdleState() {
        currentFile = null;
        if (currentObjectUrl) {
            URL.revokeObjectURL(currentObjectUrl);
            currentObjectUrl = null;
        }
        document.getElementById('imagePreviewContainer')?.classList.add('d-none');
        document.getElementById('dropZoneContainer')?.classList.remove('d-none');
        document.getElementById('qualityWarningBox')?.classList.add('d-none');
        hideScanningProgress();
        resetVerificationForm();
    }

    /* ==========================================================================
       6. Interactive Crop Tool Controller
       ========================================================================== */
    function initCropper() {
        const btnOpen = document.getElementById('btnOpenCropper');
        const modalEl = document.getElementById('cropperModal');
        const btnApply = document.getElementById('btnApplyCrop');
        const canvas = document.getElementById('cropCanvas');

        if (!modalEl || !canvas) return;
        if (window.bootstrap) cropperModalInstance = new bootstrap.Modal(modalEl);

        if (btnOpen) {
            btnOpen.addEventListener('click', () => {
                if (!currentFile || !currentObjectUrl) return;
                setupCropCanvas();
                cropperModalInstance?.show();
            });
        }

        if (btnApply) {
            btnApply.addEventListener('click', () => {
                applyCrop();
            });
        }

        // Smart Crop Preset buttons
        const btnPresetWhole = document.getElementById('btnPresetWholePack');
        const btnPresetExp = document.getElementById('btnPresetExpiry');
        const btnPresetComp = document.getElementById('btnPresetComposition');

        if (btnPresetWhole) {
            btnPresetWhole.addEventListener('click', () => {
                cropRect = { x: canvas.width * 0.05, y: canvas.height * 0.05, w: canvas.width * 0.9, h: canvas.height * 0.9 };
                renderCropCanvas();
            });
        }
        if (btnPresetExp) {
            btnPresetExp.addEventListener('click', () => {
                cropRect = { x: canvas.width * 0.05, y: canvas.height * 0.52, w: canvas.width * 0.9, h: canvas.height * 0.44 };
                renderCropCanvas();
            });
        }
        if (btnPresetComp) {
            btnPresetComp.addEventListener('click', () => {
                cropRect = { x: canvas.width * 0.05, y: canvas.height * 0.18, w: canvas.width * 0.9, h: canvas.height * 0.55 };
                renderCropCanvas();
            });
        }

        // Canvas mouse interactions for crop box
        canvas.addEventListener('mousedown', (e) => {
            const rect = canvas.getBoundingClientRect();
            const mouseX = e.clientX - rect.left;
            const mouseY = e.clientY - rect.top;

            // Check if clicking inside crop box
            if (mouseX >= cropRect.x && mouseX <= cropRect.x + cropRect.w &&
                mouseY >= cropRect.y && mouseY <= cropRect.y + cropRect.h) {
                isDraggingCrop = true;
                startMousePos = { x: mouseX - cropRect.x, y: mouseY - cropRect.y };
            }
        });

        window.addEventListener('mousemove', (e) => {
            if (!isDraggingCrop) return;
            const rect = canvas.getBoundingClientRect();
            let newX = (e.clientX - rect.left) - startMousePos.x;
            let newY = (e.clientY - rect.top) - startMousePos.y;

            newX = Math.max(0, Math.min(newX, canvas.width - cropRect.w));
            newY = Math.max(0, Math.min(newY, canvas.height - cropRect.h));

            cropRect.x = newX;
            cropRect.y = newY;
            renderCropCanvas();
        });

        window.addEventListener('mouseup', () => {
            isDraggingCrop = false;
        });
    }

    function setupCropCanvas() {
        const canvas = document.getElementById('cropCanvas');
        const ctx = canvas.getContext('2d');
        cropImage = new Image();
        cropImage.onload = () => {
            // Scale canvas to fit nicely inside modal max width 680
            const maxW = 680;
            const scale = Math.min(1, maxW / cropImage.width);
            canvas.width = cropImage.width * scale;
            canvas.height = cropImage.height * scale;

            // Initial crop box covers central 75%
            cropRect = {
                x: canvas.width * 0.12,
                y: canvas.height * 0.15,
                w: canvas.width * 0.76,
                h: canvas.height * 0.7
            };

            renderCropCanvas();
        };
        cropImage.src = currentObjectUrl;
    }

    function renderCropCanvas() {
        const canvas = document.getElementById('cropCanvas');
        if (!canvas || !cropImage) return;
        const ctx = canvas.getContext('2d');

        ctx.clearRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(cropImage, 0, 0, canvas.width, canvas.height);

        // Darken non-selected area
        ctx.fillStyle = 'rgba(0, 0, 0, 0.55)';
        ctx.fillRect(0, 0, canvas.width, cropRect.y);
        ctx.fillRect(0, cropRect.y + cropRect.h, canvas.width, canvas.height - (cropRect.y + cropRect.h));
        ctx.fillRect(0, cropRect.y, cropRect.x, cropRect.h);
        ctx.fillRect(cropRect.x + cropRect.w, cropRect.y, canvas.width - (cropRect.x + cropRect.w), cropRect.h);

        // Draw crop outline
        ctx.strokeStyle = '#3b82f6';
        ctx.lineWidth = 2;
        ctx.strokeRect(cropRect.x, cropRect.y, cropRect.w, cropRect.h);

        // Draw corner handles
        ctx.fillStyle = '#60a5fa';
        const handleSize = 8;
        [[cropRect.x, cropRect.y], [cropRect.x + cropRect.w, cropRect.y],
         [cropRect.x, cropRect.y + cropRect.h], [cropRect.x + cropRect.w, cropRect.y + cropRect.h]]
         .forEach(([hx, hy]) => {
             ctx.fillRect(hx - handleSize / 2, hy - handleSize / 2, handleSize, handleSize);
         });
    }

    function applyCrop() {
        const canvas = document.getElementById('cropCanvas');
        if (!canvas || !cropImage) return;

        // Compute coordinate mapping to original natural image
        const scaleX = cropImage.naturalWidth / canvas.width;
        const scaleY = cropImage.naturalHeight / canvas.height;

        const outCanvas = document.createElement('canvas');
        outCanvas.width = cropRect.w * scaleX;
        outCanvas.height = cropRect.h * scaleY;
        const outCtx = outCanvas.getContext('2d');

        outCtx.drawImage(
            cropImage,
            cropRect.x * scaleX, cropRect.y * scaleY, outCanvas.width, outCanvas.height,
            0, 0, outCanvas.width, outCanvas.height
        );

        outCanvas.toBlob((blob) => {
            if (blob) {
                const croppedFile = new File([blob], `cropped_${Date.now()}.jpg`, { type: 'image/jpeg' });
                cropperModalInstance?.hide();
                handleSelectedFile(croppedFile);
            }
        }, 'image/jpeg', 0.94);
    }

    /* ==========================================================================
       7. Scanning Engine Controller (SCANNING -> VERIFYING)
       ========================================================================== */
    function initScanEngine() {
        const btnScan = document.getElementById('btnExecuteScan');
        const btnChange = document.getElementById('btnChangeImage');
        const btnRemove = document.getElementById('btnRemoveImage');
        const btnRetry = document.getElementById('btnErrorRetry');

        if (btnChange) btnChange.addEventListener('click', resetToIdleState);
        if (btnRemove) btnRemove.addEventListener('click', resetToIdleState);
        if (btnRetry) btnRetry.addEventListener('click', () => {
            hideScanError();
            if (currentFile) executeScan();
            else resetToIdleState();
        });

        if (btnScan) {
            btnScan.addEventListener('click', () => {
                executeScan();
            });
        }
    }

    async function executeScan() {
        if (!currentFile) {
            alert('Please select or drop an image first.');
            return;
        }

        hideScanError();
        showScanningProgress();

        const formData = new FormData();
        formData.append('image', currentFile);

        // Attempt client-side BarcodeDetector in parallel if available
        attemptClientBarcodeDetection();

        try {
            const res = await fetch('/scanner/process', {
                method: 'POST',
                body: formData
            });

            const data = await res.json();
            hideScanningProgress();

            if (!res.ok || !data.success) {
                showScanError(data.error || 'Failed to extract medicine information.');
                return;
            }

            // Success: Populate verification form
            populateVerificationForm(data);

            // Reveal verification section smoothly
            const verifSec = document.getElementById('verificationSection');
            const placeholder = document.getElementById('initialVerificationPlaceholder');
            if (verifSec) verifSec.classList.remove('d-none');
            if (placeholder) placeholder.classList.add('d-none');
            verifSec?.scrollIntoView({ behavior: 'smooth', block: 'start' });

        } catch (err) {
            hideScanningProgress();
            console.error('Scan error:', err);
            showScanError('Network or server connection failed. Please verify your connection and try again.');
        }
    }

    async function attemptClientBarcodeDetection() {
        if ('BarcodeDetector' in window && currentObjectUrl) {
            try {
                const img = new Image();
                img.src = currentObjectUrl;
                await img.decode();
                const detector = new BarcodeDetector({ formats: ['qr_code', 'ean_13', 'ean_8', 'upc_a', 'data_matrix', 'code_128'] });
                const barcodes = await detector.detect(img);
                if (barcodes && barcodes.length > 0) {
                    const code = barcodes[0].rawValue;
                    console.debug('[BarcodeDetector] Found barcode on package:', code);
                    // Send to backend barcode parser
                    fetch('/scanner/barcode', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ barcode: code })
                    }).then(r => r.json()).then(res => {
                        if (res.success && res.extracted_data) {
                            if (res.extracted_data.batch_number) {
                                const el = document.getElementById('medBatch');
                                if (el && !el.value) el.value = res.extracted_data.batch_number;
                            }
                            if (res.extracted_data.expiry_date) {
                                const el = document.getElementById('medExpDate');
                                if (el && !el.value) el.value = res.extracted_data.expiry_date;
                            }
                        }
                    }).catch(e => console.debug('Barcode parse error:', e));
                }
            } catch (e) {
                console.debug('Client barcode detection skipped:', e);
            }
        }
    }

    function showScanningProgress() {
        document.getElementById('scannerLaserBar')?.classList.remove('d-none');
        document.getElementById('scanStatusContainer')?.classList.remove('d-none');
        const btnScan = document.getElementById('btnExecuteScan');
        if (btnScan) {
            btnScan.disabled = true;
            btnScan.innerHTML = '<i class="fas fa-spinner fa-spin me-1"></i> Scanning...';
        }

        const stages = [
            { step: 'Stage 1/6', title: 'Validating Packaging', desc: 'Checking image resolution, exposure, and focus...', progress: 16 },
            { step: 'Stage 2/6', title: 'Quality & Orientation', desc: 'Normalizing orientation and generating contrast variants...', progress: 32 },
            { step: 'Stage 3/6', title: 'Detecting Text Regions', desc: 'Running document OCR to locate text bounding boxes...', progress: 50 },
            { step: 'Stage 4/6', title: 'Reconstructing Lines', desc: 'Grouping words by baseline alignment and spatial proximity...', progress: 68 },
            { step: 'Stage 5/6', title: 'Semantic Classification', desc: 'Classifying medicine name, batch codes, dates, and strength...', progress: 84 },
            { step: 'Stage 6/6', title: 'Cross-Field Validation', desc: 'Verifying date logic and scoring evidence confidence...', progress: 95 }
        ];

        let stageIdx = 0;
        const updateStage = (s) => {
            const counter = document.getElementById('scanStageCounter');
            const heading = document.getElementById('scanStatusHeading');
            const detail = document.getElementById('scanStatusDetail');
            const bar = document.getElementById('scanProgressBar');
            if (counter) counter.textContent = s.step;
            if (heading) heading.textContent = s.title;
            if (detail) detail.textContent = s.desc;
            if (bar) bar.style.width = `${s.progress}%`;
        };

        updateStage(stages[0]);
        if (stageInterval) clearInterval(stageInterval);
        stageInterval = setInterval(() => {
            stageIdx++;
            if (stageIdx < stages.length) {
                updateStage(stages[stageIdx]);
            }
        }, 1100);
    }

    function hideScanningProgress() {
        if (stageInterval) clearInterval(stageInterval);
        document.getElementById('scannerLaserBar')?.classList.add('d-none');
        document.getElementById('scanStatusContainer')?.classList.add('d-none');
        const btnScan = document.getElementById('btnExecuteScan');
        if (btnScan) {
            btnScan.disabled = false;
            btnScan.innerHTML = '<i class="fas fa-search me-1"></i> Scan Medicine';
        }
    }

    function showScanError(msg) {
        const errContainer = document.getElementById('scanErrorContainer');
        const errMsg = document.getElementById('scanErrorMessage');
        if (errMsg) errMsg.textContent = msg;
        errContainer?.classList.remove('d-none');
        errContainer?.scrollIntoView({ behavior: 'smooth' });
    }

    function hideScanError() {
        document.getElementById('scanErrorContainer')?.classList.add('d-none');
    }

    /* ==========================================================================
       8. Verification Form Controller & Medicine Passport Confirmation
       ========================================================================== */
    function isTechnicalIdentifier(str) {
        if (!str || typeof str !== 'string') return true;
        const s = str.trim().toLowerCase();
        if (s.length < 2) return true;

        const whitelist = [
            'dolo 650', 'crocin 500', 'crocin 650', 'vitamin b12', 'vitamin d3',
            'augmentin 625', 'augmentin 625 duo', 'calpol 250', 'calpol 500', 'calpol 650',
            'telma 40', 'telma 80', 'pan 40', 'pan 20', 'glycomet 500', 'azithral 500',
            'allegra 120', 'allegra 180', 'ecosprin 75', 'ecosprin 150', 'paracetamol 650',
            'paracetamol 500', 'amoxicillin 250', 'amoxicillin 500', 'atorva 10', 'atorva 20'
        ];
        if (whitelist.some(w => s.includes(w))) return false;

        // Web URLs & Data URIs (e.g. copied image address)
        if (/^(?:https?:\/\/|www\.|data:image\/|[a-z0-9]+:\/\/)/i.test(s) || s.includes('://')) return true;

        const placeholders = [
            'unknown', 'not found', 'not available', 'unavailable', 'scanned medicine',
            'scanned_medicine', 'packaging_photo', 'packaging photo', 'photo', 'image',
            'picture', 'file', 'null', 'none', 'undefined', 'n/a', 'na', 'unreadable',
            'blurred', 'test', 'sample', 'dummy'
        ];
        if (placeholders.includes(s)) return true;

        // Any file extension
        if (/\.(png|jpe?g|webp|gif|bmp|pdf|tiff?|heic|svg)$/i.test(s)) return true;

        // Technical prefixes followed by ANY characters (alphanumeric, hex, etc.) or nothing at all
        if (/^(?:pasted?|clipboard|screenshot|screen_shot|camera|cam|cropped?|upload(?:ed)?|blob|scan(?:ned)?|img|dsc|dscn|pxl|wp|vid|file|image|photo|temp|captur(?:e|ed))(?:[_\-\s.].*|$)/i.test(s)) {
            return true;
        }

        // UUID or raw 32-hex
        if (/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$|^[0-9a-f]{32}$/i.test(s)) return true;

        // Long numeric timestamp (10+ digits, e.g. 1789662323079)
        if (/^\d{10,16}$/.test(s)) return true;

        // Combined timestamp with technical word
        if (/\b\d{10,16}\b/.test(s) && /(paste|clipboard|img|dsc|photo|upload|scan)/i.test(s)) return true;

        return false;
    }

    function validateExtractedMedicalField(val, evidence, fieldName) {
        if (!val || typeof val !== 'string') return null;
        const clean = val.trim();
        if (clean.length < 2) return null;

        if (isTechnicalIdentifier(clean)) {
            console.warn(`[Scanner] FORM POPULATION: Rejected technical identifier for '${fieldName}': '${clean}'`);
            return null;
        }

        if (evidence) {
            const source = (evidence.source || '').toLowerCase().trim();
            const invalidSources = ['filename', 'file_metadata', 'upload_id', 'temp_path', 'request_id', 'synthetic', 'url', 'clipboard_url'];
            if (invalidSources.includes(source) || invalidSources.some(s => source.includes(s))) {
                console.warn(`[Scanner] FORM POPULATION: Rejected '${fieldName}' due to invalid provenance source '${source}'`);
                return null;
            }
        }

        return clean;
    }

    function resetVerificationForm() {
        console.log('[Scanner] FORM: Resetting verification form state');
        const form = document.getElementById('verificationForm');
        if (form) form.reset();

        const fieldIds = [
            'medName', 'medGeneric', 'medBrand', 'medManufacturer', 'medMarketedBy',
            'medDosage', 'medCategory', 'medForm', 'medBatch', 'medMfgDate',
            'medExpDate', 'medMrp', 'medPackSize', 'medComposition', 'medStorage',
            'medQty', 'medImagePath', 'medScanId'
        ];
        fieldIds.forEach(id => {
            const el = document.getElementById(id);
            if (el) {
                el.value = '';
                el.classList.remove('is-invalid', 'is-valid');
            }
        });

        const medNameInput = document.getElementById('medName');
        if (medNameInput) medNameInput.placeholder = 'e.g. Dolo 650';
        const medBrandInput = document.getElementById('medBrand');
        if (medBrandInput) medBrandInput.placeholder = 'e.g. Dolo (optional)';

        const scoreEl = document.getElementById('confidenceScoreDisplay');
        const barEl = document.getElementById('confidenceProgressBar');
        const ratingLabel = document.getElementById('confidenceRatingLabel');
        if (scoreEl) scoreEl.textContent = '0%';
        if (barEl) {
            barEl.style.width = '0%';
            barEl.className = 'progress-bar bg-secondary';
        }
        if (ratingLabel) ratingLabel.textContent = 'Awaiting Scan Analysis';

        const badgeIds = [
            'confBadgeName', 'confBadgeBrand', 'confBadgeGeneric', 'confBadgeDosage',
            'confBadgeCategory', 'confBadgeMfg', 'confBadgeBatch', 'confBadgeExpiry',
            'confBadgeMrp', 'confBadgePackSize'
        ];
        badgeIds.forEach(id => {
            const badge = document.getElementById(id);
            if (badge) {
                badge.className = 'badge bg-secondary';
                badge.textContent = '0%';
            }
        });

        document.getElementById('nameUnreadableAlert')?.classList.add('d-none');
        document.getElementById('expiryUnreadableAlert')?.classList.add('d-none');
    }

    function initVerificationForm() {
        const btnReset = document.getElementById('btnResetScan');
        if (btnReset) {
            btnReset.addEventListener('click', () => {
                resetToIdleState();
                document.getElementById('verificationSection')?.classList.add('d-none');
                document.getElementById('initialVerificationPlaceholder')?.classList.remove('d-none');
                window.scrollTo({ top: 0, behavior: 'smooth' });
            });
        }

        const btnFocusMed = document.getElementById('btnFocusMedName');
        if (btnFocusMed) {
            btnFocusMed.addEventListener('click', () => {
                const medInput = document.getElementById('medName');
                if (medInput) {
                    medInput.focus();
                    medInput.select();
                }
            });
        }

        const btnRescanAlert = document.getElementById('btnRescanFromAlert');
        if (btnRescanAlert) {
            btnRescanAlert.addEventListener('click', () => {
                resetToIdleState();
                document.getElementById('verificationSection')?.classList.add('d-none');
                document.getElementById('initialVerificationPlaceholder')?.classList.remove('d-none');
                window.scrollTo({ top: 0, behavior: 'smooth' });
            });
        }

        const form = document.getElementById('verificationForm');
        if (form) {
            form.addEventListener('submit', () => {
                const btnSubmit = document.getElementById('btnConfirmPassport');
                if (btnSubmit) {
                    btnSubmit.disabled = true;
                    btnSubmit.innerHTML = '<i class="fas fa-spinner fa-spin me-2"></i> Generating Passport...';
                }
            });
        }
    }

    function populateVerificationForm(res) {
        const data = res.extracted_data || {};
        const medObj = res.medicine || {};
        const confidences = res.field_confidences || {};
        const overallConf = res.confidence || 0;
        const evidenceMap = res.field_evidence || res.evidence || {};

        console.log(`[Scanner] FORM POPULATION: Starting form population with overall confidence ${overallConf}%`);

        // Overall Score Display
        const scoreEl = document.getElementById('confidenceScoreDisplay');
        const barEl = document.getElementById('confidenceProgressBar');
        const ratingLabel = document.getElementById('confidenceRatingLabel');

        if (scoreEl) scoreEl.textContent = `${overallConf}%`;
        if (barEl) {
            barEl.style.width = `${overallConf}%`;
            barEl.className = `progress-bar ${overallConf >= 80 ? 'bg-success' : overallConf >= 60 ? 'bg-primary' : 'bg-warning'}`;
        }
        if (ratingLabel) {
            ratingLabel.textContent = overallConf >= 80 ? 'High Confidence' : overallConf >= 60 ? 'Moderate Confidence — Please verify' : 'Low Confidence — Review needed';
        }

        // Validate medical fields against filename leakage, technical identifiers, and invalid provenance
        const rawName = data.name || data.medicine_name || medObj.medicine_name || medObj.name;
        const validName = validateExtractedMedicalField(rawName, evidenceMap.medicine_name || evidenceMap.name, 'medicine_name');

        const rawBrand = data.brand_name || data.brand || medObj.brand_name;
        const validBrand = validateExtractedMedicalField(rawBrand, evidenceMap.brand_name, 'brand_name');

        const rawGeneric = data.generic_name || medObj.generic_name;
        const validGeneric = validateExtractedMedicalField(rawGeneric, evidenceMap.generic_name, 'generic_name');

        const rawMfg = data.manufacturer || medObj.manufacturer;
        const validMfg = validateExtractedMedicalField(rawMfg, evidenceMap.manufacturer, 'manufacturer');

        const rawMarketed = data.marketed_by || medObj.marketer || medObj.marketed_by;
        const validMarketed = validateExtractedMedicalField(rawMarketed, evidenceMap.marketed_by, 'marketed_by');

        const rawBatch = data.batch_number || medObj.batch_number;
        const validBatch = validateExtractedMedicalField(rawBatch, evidenceMap.batch_number, 'batch_number');

        console.log(`[Scanner] FORM POPULATION: Verified fields: name='${validName || ''}', brand='${validBrand || ''}', generic='${validGeneric || ''}'`);

        // Populate Form Fields - Never fall back to uploaded filename or technical ID
        setFieldValue('medName', validName || '');
        setFieldValue('medGeneric', validGeneric || '');
        setFieldValue('medBrand', validBrand || '');
        setFieldValue('medManufacturer', validMfg || '');
        setFieldValue('medMarketedBy', validMarketed || '');
        setFieldValue('medDosage', isTechnicalIdentifier(data.dosage || medObj.dosage) ? '' : (data.dosage || medObj.dosage || ''));
        setFieldValue('medCategory', (data.category && !isTechnicalIdentifier(data.category)) ? data.category.toLowerCase() : '');
        setFieldValue('medForm', (data.form && !isTechnicalIdentifier(data.form)) ? data.form : (medObj.dosage_form || ''));
        setFieldValue('medBatch', validBatch || '');
        setFieldValue('medMfgDate', data.manufacturing_date || medObj.manufacturing_date || '');
        setFieldValue('medExpDate', data.expiry_date || medObj.expiry_date || '');
        setFieldValue('medMrp', data.mrp || medObj.mrp || '');
        setFieldValue('medPackSize', data.pack_size || medObj.pack_size || '');
        
        let compText = '';
        const compData = data.composition || medObj.composition;
        if (typeof compData === 'string') {
            compText = compData;
        } else if (Array.isArray(compData)) {
            compText = compData.map(c => typeof c === 'object' ? `${c.ingredient || ''} ${c.strength || ''}`.trim() : c).filter(Boolean).join(', ');
        }
        setFieldValue('medComposition', compText);

        setFieldValue('medStorage', data.storage_condition || medObj.storage_condition || '');
        setFieldValue('medQty', data.quantity || '');

        // Unreadable / Missing Medicine Name Alert (Section 24 requirement)
        const nameAlert = document.getElementById('nameUnreadableAlert');
        const medNameInput = document.getElementById('medName');
        if (!validName) {
            if (nameAlert) nameAlert.classList.remove('d-none');
            if (medNameInput) {
                medNameInput.value = '';
                medNameInput.placeholder = 'Not reliably detected — Please enter manually';
                medNameInput.classList.add('is-invalid');
            }
        } else {
            if (nameAlert) nameAlert.classList.add('d-none');
            if (medNameInput) {
                medNameInput.value = validName;
                medNameInput.placeholder = 'e.g. Dolo 650';
                medNameInput.classList.remove('is-invalid');
            }
        }

        const medBrandInput = document.getElementById('medBrand');
        if (medBrandInput) {
            medBrandInput.value = validBrand || '';
            medBrandInput.placeholder = validBrand ? 'e.g. Dolo' : 'Not reliably detected (optional)';
        }

        // Hidden linkage
        setFieldValue('medImagePath', res.image_path);
        setFieldValue('medScanId', res.scan_id);

        // Per-Field Confidence Badges & Low Confidence Highlights
        applyFieldConfidence('confBadgeName', 'medName', validName ? (confidences.name || confidences.medicine_name) : 0);
        applyFieldConfidence('confBadgeBrand', 'medBrand', validBrand ? confidences.brand_name : 0);
        applyFieldConfidence('confBadgeGeneric', 'medGeneric', validGeneric ? confidences.generic_name : 0);
        applyFieldConfidence('confBadgeDosage', 'medDosage', confidences.dosage || confidences.strength);
        applyFieldConfidence('confBadgeCategory', 'medCategory', confidences.category);
        applyFieldConfidence('confBadgeMfg', 'medManufacturer', validMfg ? confidences.manufacturer : 0);
        applyFieldConfidence('confBadgeBatch', 'medBatch', validBatch ? confidences.batch_number : 0);
        applyFieldConfidence('confBadgeExpiry', 'medExpDate', confidences.expiry_date);
        applyFieldConfidence('confBadgeMrp', 'medMrp', confidences.mrp);
        applyFieldConfidence('confBadgePackSize', 'medPackSize', confidences.pack_size);

        // Check if Expiry Date was unreadable or missing
        const expAlert = document.getElementById('expiryUnreadableAlert');
        if (expAlert) {
            if (!data.expiry_date || (confidences.expiry_date && confidences.expiry_date < 60)) {
                expAlert.classList.remove('d-none');
            } else {
                expAlert.classList.add('d-none');
            }
        }

        // Render pipeline execution stages
        const stagesBox = document.getElementById('pipelineStagesBox');
        const stagesList = document.getElementById('pipelineStagesList');
        const providerBadge = document.getElementById('ocrProviderBadge');
        if (providerBadge && res.provider) {
            providerBadge.textContent = res.provider.toUpperCase();
        }
        if (stagesBox && stagesList && res.stages && res.stages.length > 0) {
            stagesBox.classList.remove('d-none');
            stagesList.innerHTML = res.stages.map(s => `
                <span class="badge ${s.status === 'SUCCESS' ? 'bg-success-subtle text-success' : s.status === 'FAILED' ? 'bg-danger-subtle text-danger' : 'bg-secondary-subtle text-secondary'} rounded-pill p-1 px-2 border">
                    <i class="fas ${s.status === 'SUCCESS' ? 'fa-check' : s.status === 'FAILED' ? 'fa-times' : 'fa-circle-notch fa-spin'} me-1"></i>
                    ${s.stage.replace(/_/g, ' ')} (${s.elapsed_ms}ms)
                </span>
            `).join('');
        }

        // Populate Panel B: Educational Medicine Knowledge Card (System B)
        const topKb = res.top_knowledge;
        const kbBadge = document.getElementById('knowledgeMatchBadge');
        if (topKb) {
            if (kbBadge) {
                kbBadge.textContent = `${Math.round(topKb.confidence * 100)}% Match`;
                kbBadge.className = 'badge bg-success rounded-pill ms-1';
            }
            const kbCanon = document.getElementById('kbCanonicalName');
            const kbGen = document.getElementById('kbGenericName');
            const kbConfBadge = document.getElementById('kbConfidenceBadge');
            const kbUses = document.getElementById('kbUsesText');
            const kbWarn = document.getElementById('kbWarningsText');
            const kbSideEffects = document.getElementById('kbSideEffectsText');
            const kbStorage = document.getElementById('kbStorageText');
            const kbSource = document.getElementById('kbSourceSpan');
            const btnAi = document.getElementById('btnAskAiAboutScan');
            const btnDossier = document.getElementById('btnViewFullDossier');
            const checklistContainer = document.getElementById('kbEvidenceChecklist');

            if (kbCanon) kbCanon.textContent = topKb.canonical_name;
            if (kbGen) kbGen.textContent = topKb.generic_name || 'Standard pharmacopoeia monograph';
            if (kbConfBadge) kbConfBadge.textContent = `${Math.round(topKb.confidence * 100)}% Evidence Match`;
            if (kbUses) kbUses.textContent = topKb.uses || 'Authorized clinical indications per pharmacopoeia standard.';
            if (kbWarn) kbWarn.textContent = topKb.warnings || topKb.precautions || 'Observe standard medical precautions.';
            if (kbSideEffects) {
                const seList = Array.isArray(topKb.common_side_effects) ? topKb.common_side_effects.join(', ') : topKb.common_side_effects;
                kbSideEffects.textContent = seList || 'Generally well tolerated at therapeutic doses.';
            }
            if (kbStorage) kbStorage.textContent = topKb.storage || 'Store below 25°C in a cool dry place.';
            if (kbSource) kbSource.innerHTML = `<i class="fas fa-database me-1 text-success"></i> Source: ${topKb.source || 'RxNorm / DailyMed / IPC'}`;
            if (btnAi) btnAi.href = `/ai?q=${encodeURIComponent('Tell me about ' + topKb.canonical_name + ' and its indications and precautions')}`;
            if (btnDossier && topKb.id) btnDossier.href = `/knowledge/${topKb.id}`;

            if (checklistContainer && topKb.evidence_checklist) {
                checklistContainer.innerHTML = topKb.evidence_checklist.map(ev => `
                    <div class="d-flex align-items-center justify-content-between p-2 rounded-2 ${ev.matched ? 'bg-success-subtle text-success border border-success-subtle' : 'bg-dark text-muted'}">
                        <span><i class="fas ${ev.matched ? 'fa-check-circle text-success' : 'fa-minus-circle text-muted'} me-2"></i><strong>${ev.criterion}:</strong> ${ev.details}</span>
                        <span class="badge ${ev.matched ? 'bg-success' : 'bg-secondary'} rounded-pill">${ev.matched ? 'MATCHED' : 'NOT FOUND'}</span>
                    </div>
                `).join('');
            }
        } else {
            if (kbBadge) {
                kbBadge.textContent = 'Generic Entry';
                kbBadge.className = 'badge bg-secondary rounded-pill ms-1';
            }
        }

        // Setup Bounding Box Canvas Overlay
        lastScanData = res;
        const btnToggleBBox = document.getElementById('btnToggleBBox');
        if (btnToggleBBox && (res.text_regions?.length > 0 || Object.keys(res.field_evidence || {}).length > 0)) {
            btnToggleBBox.classList.remove('d-none');
            btnToggleBBox.classList.add('btn-primary');
            btnToggleBBox.classList.remove('btn-outline-primary');
        }

        // Render bounding boxes on preview image canvas
        setTimeout(() => renderEvidenceBoundingBoxes(), 200);
    }

    function setFieldValue(id, val) {
        const el = document.getElementById(id);
        if (el && val !== undefined && val !== null) {
            el.value = val;
        }
    }

    function applyFieldConfidence(badgeId, inputId, score) {
        const badge = document.getElementById(badgeId);
        const input = document.getElementById(inputId);
        if (!badge || score === undefined) return;

        badge.textContent = `${score}%`;
        if (score >= 80) {
            badge.className = 'badge bg-success-subtle text-success rounded-pill field-conf-badge';
            input?.classList.remove('field-low-confidence');
        } else if (score >= 60) {
            badge.className = 'badge bg-primary-subtle text-primary rounded-pill field-conf-badge';
            input?.classList.remove('field-low-confidence');
        } else {
            badge.className = 'badge bg-warning-subtle text-warning rounded-pill field-conf-badge';
            input?.classList.add('field-low-confidence');
        }
    }

    /* ==========================================================================
       9. Visual Extraction Review (Canvas Bounding Boxes)
       ========================================================================== */
    function initVisualExtractionCanvas() {
        const btnToggle = document.getElementById('btnToggleBBox');
        if (btnToggle) {
            btnToggle.addEventListener('click', () => {
                showBoundingBoxes = !showBoundingBoxes;
                btnToggle.classList.toggle('btn-primary', showBoundingBoxes);
                btnToggle.classList.toggle('btn-outline-primary', !showBoundingBoxes);
                renderEvidenceBoundingBoxes();
            });
        }

        // Re-scan expiry quick crop button
        document.getElementById('btnRescanExpiry')?.addEventListener('click', () => {
            if (currentFile && currentObjectUrl) {
                setupCropCanvas();
                const canvas = document.getElementById('cropCanvas');
                if (canvas) {
                    cropRect = { x: canvas.width * 0.05, y: canvas.height * 0.52, w: canvas.width * 0.9, h: canvas.height * 0.44 };
                    renderCropCanvas();
                }
                cropperModalInstance?.show();
            }
        });

        document.getElementById('btnUploadAnotherImage')?.addEventListener('click', () => {
            document.getElementById('browseFileInput')?.click();
        });

        // Highlight field bounding box when focusing form inputs
        const fieldInputMap = {
            'medName': 'medicine_name',
            'medGeneric': 'generic_name',
            'medDosage': 'strength',
            'medBatch': 'batch_number',
            'medExpDate': 'expiry_date',
            'medMfgDate': 'manufacturing_date',
            'medManufacturer': 'manufacturer',
            'medMrp': 'mrp',
            'medPackSize': 'pack_size'
        };

        Object.entries(fieldInputMap).forEach(([inputId, fieldName]) => {
            const el = document.getElementById(inputId);
            if (el) {
                el.addEventListener('focus', () => renderEvidenceBoundingBoxes(fieldName));
                el.addEventListener('blur', () => renderEvidenceBoundingBoxes(null));
            }
        });

        window.addEventListener('resize', () => {
            if (lastScanData) renderEvidenceBoundingBoxes();
        });
    }

    function renderEvidenceBoundingBoxes(highlightFieldName = null) {
        const canvas = document.getElementById('evidenceCanvas');
        const img = document.getElementById('imagePreviewElement');
        if (!canvas || !img || !lastScanData) return;

        const rect = img.getBoundingClientRect();
        canvas.width = rect.width || img.clientWidth || 340;
        canvas.height = rect.height || img.clientHeight || 240;

        const ctx = canvas.getContext('2d');
        ctx.clearRect(0, 0, canvas.width, canvas.height);

        if (!showBoundingBoxes) return;

        const evidenceMap = lastScanData.field_evidence || {};
        const regions = lastScanData.text_regions || [];

        // 1. Draw all OCR text regions lightly
        regions.forEach(r => {
            const b = r.bounding_box;
            if (!b) return;
            const rx = b.x * canvas.width;
            const ry = b.y * canvas.height;
            const rw = b.width * canvas.width;
            const rh = b.height * canvas.height;

            ctx.strokeStyle = 'rgba(255, 255, 255, 0.25)';
            ctx.lineWidth = 1;
            ctx.strokeRect(rx, ry, rw, rh);
        });

        // 2. Draw semantic field evidence boxes with color coding
        Object.entries(evidenceMap).forEach(([fName, ev]) => {
            if (!ev || !ev.bounding_box || !ev.value) return;
            const b = ev.bounding_box;
            const rx = b.x * canvas.width;
            const ry = b.y * canvas.height;
            const rw = b.width * canvas.width;
            const rh = b.height * canvas.height;

            const isHighlighted = highlightFieldName && (highlightFieldName === fName);
            const conf = ev.confidence || 0.5;

            // Colors: High (green), Medium (amber), Low (red), Highlight (blue)
            const color = isHighlighted ? '#3B82F6' : (conf >= 0.8 ? '#10B981' : conf >= 0.6 ? '#F59E0B' : '#EF4444');
            const bgColor = isHighlighted ? 'rgba(59, 130, 246, 0.3)' : (conf >= 0.8 ? 'rgba(16, 185, 129, 0.15)' : 'rgba(245, 158, 11, 0.15)');

            ctx.fillStyle = bgColor;
            ctx.fillRect(rx, ry, rw, rh);

            ctx.strokeStyle = color;
            ctx.lineWidth = isHighlighted ? 3 : 1.8;
            ctx.strokeRect(rx, ry, rw, rh);

            // Label tag above the box
            ctx.font = 'bold 9px system-ui, -apple-system, sans-serif';
            const labelText = `${fName.replace(/_/g, ' ').toUpperCase()}`;
            const textWidth = ctx.measureText(labelText).width;
            const tagY = Math.max(12, ry);

            ctx.fillStyle = 'rgba(0, 0, 0, 0.75)';
            ctx.fillRect(rx, tagY - 12, textWidth + 6, 12);
            ctx.fillStyle = color;
            ctx.fillText(labelText, rx + 3, tagY - 3);
        });
    }

})();
