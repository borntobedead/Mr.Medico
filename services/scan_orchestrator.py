"""
Central Scan Orchestrator for Mr. Medico.
Coordinates the end-to-end multi-stage computer vision & document understanding pipeline:
Validation -> Quality Analysis -> Orientation Normalization -> Preprocessing Variants ->
Primary OCR -> Line Reconstruction -> Multi-Scale Region Refinement -> Semantic Extraction ->
Cross-Field Validation -> Confidence Calculation -> Targeted Second Pass -> Verification Payload.
"""

import os
import time
import hashlib
from collections import OrderedDict
from typing import Dict, Any, Optional, List, Union
from PIL import Image
from services.ocr import get_ocr_provider
from services.ocr.base import (
    OCRResult, MedicineExtractionResult, FieldEvidence, BoundingBox, TextRegion,
    TechnicalFileMetadata, ScanInput, assert_medical_field_provenance
)
from services.image_preprocessing_service import ImagePreprocessingService
from services.text_region_service import TextRegionService
from services.medicine_extraction_service import MedicineExtractionService
from services.confidence_service import ConfidenceService
from services.field_validation_service import FieldValidationService
from services.barcode_service import BarcodeService


class ScanSessionCache:
    """In-memory cache for single scan sessions to prevent duplicate OCR calls (Section 53)."""
    MAX_ENTRIES = 64
    _cache: OrderedDict = OrderedDict()

    @classmethod
    def get_key(cls, image_bytes: bytes, provider_name: str, rotation: int = 0) -> str:
        h = hashlib.sha256(image_bytes).hexdigest()
        return f"{h}:{provider_name}:{rotation}"

    @classmethod
    def get(cls, key: str) -> Optional[Dict[str, Any]]:
        if key in cls._cache:
            cls._cache.move_to_end(key)
            return cls._cache[key]
        return None

    @classmethod
    def put(cls, key: str, value: Dict[str, Any]):
        if key in cls._cache:
            cls._cache.move_to_end(key)
        cls._cache[key] = value
        if len(cls._cache) > cls.MAX_ENTRIES:
            cls._cache.popitem(last=False)

    @classmethod
    def clear(cls):
        cls._cache.clear()


class ScanOrchestrator:
    """Coordinates multi-stage medicine packaging analysis."""

    @classmethod
    def run_medicine_scan(
        cls,
        image_input: Union[str, bytes, ScanInput],
        provider_name: str = 'google',
        api_key: str = '',
        google_vision_key: str = '',
        gemini_api_key: str = '',
        barcode_hint: Optional[str] = None,
        rotation_angle: int = 0,
        debug_mode: bool = False,
        file_metadata: Optional[Union[TechnicalFileMetadata, Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        Executes the professional multi-stage medicine packaging extraction pipeline.
        Returns a rich response dictionary suitable for frontend rendering, visual bounding
        box verification, and Medicine Passport generation.
        """
        stages_log = []
        t0 = time.time()

        # Disentangle ScanInput if provided
        raw_image: Union[str, bytes] = image_input
        file_meta_dict: Dict[str, Any] = {}

        if isinstance(image_input, ScanInput):
            raw_image = image_input.image_bytes
            if image_input.metadata:
                file_meta_dict = image_input.metadata.to_dict()
            if not barcode_hint and image_input.barcode_hint:
                barcode_hint = image_input.barcode_hint
            if not rotation_angle and image_input.rotation_angle:
                rotation_angle = image_input.rotation_angle
        elif isinstance(file_metadata, TechnicalFileMetadata):
            file_meta_dict = file_metadata.to_dict()
        elif isinstance(file_metadata, dict):
            file_meta_dict = dict(file_metadata)
        elif isinstance(image_input, str):
            file_meta_dict = {
                'filename': os.path.basename(image_input),
                'storage_path': image_input,
                'upload_source': 'FILE_UPLOAD'
            }

        safe_filename = file_meta_dict.get('filename') or 'unnamed_image'
        print(f"[ScanOrchestrator] SCAN_REQUEST: provider={provider_name}, source={file_meta_dict.get('upload_source', 'UNKNOWN')}, filename_meta='{safe_filename}'")

        def log_stage(name: str, status: str, details: str = ''):
            stages_log.append({
                'stage': name,
                'status': status,
                'details': details,
                'elapsed_ms': int((time.time() - t0) * 1000)
            })

        # -------------------------------------------------------------
        # STAGE 1: Image Validation
        # -------------------------------------------------------------
        log_stage('IMAGE_VALIDATION', 'RUNNING', 'Checking format, dimensions, corruption')
        val_res = ImagePreprocessingService.validate_image_file(raw_image)
        if not val_res['valid']:
            log_stage('IMAGE_VALIDATION', 'FAILED', val_res['error'])
            return {
                'success': False,
                'error': val_res['error'],
                'stages': stages_log
            }
        log_stage('IMAGE_VALIDATION', 'SUCCESS', f"Dimensions: {val_res['dimensions']}, Format: {val_res['format']}")

        # Load into PIL
        raw_pil = ImagePreprocessingService.load_image(raw_image)

        # -------------------------------------------------------------
        # STAGE 2: Quality Assessment
        # -------------------------------------------------------------
        log_stage('QUALITY_ASSESSMENT', 'RUNNING', 'Analyzing exposure, blur, contrast')
        quality_report = ImagePreprocessingService.assess_quality(raw_pil)
        log_stage('QUALITY_ASSESSMENT', 'SUCCESS', f"Quality: {quality_report['overall']}, Blur risk: {quality_report['blur_risk']}")

        # -------------------------------------------------------------
        # STAGE 3: Orientation Normalization & Multi-Angle Rotation
        # -------------------------------------------------------------
        log_stage('ORIENTATION_NORMALIZATION', 'RUNNING', 'Checking EXIF tags and orientation')
        upright_pil = ImagePreprocessingService.normalize_orientation(raw_pil)
        
        # Apply user or detected rotation (Section 10: 0°, 90°, 180°, 270°)
        if rotation_angle and rotation_angle % 360 != 0:
            upright_pil = ImagePreprocessingService.rotate_image(upright_pil, rotation_angle)
            log_stage('ORIENTATION_NORMALIZATION', 'SUCCESS', f"Normalized and rotated by {rotation_angle}°")
        else:
            log_stage('ORIENTATION_NORMALIZATION', 'SUCCESS', 'Image normalized upright')

        # -------------------------------------------------------------
        # STAGE 3.5: Package Localization (Section 8)
        # -------------------------------------------------------------
        log_stage('PACKAGE_DETECTION', 'RUNNING', 'Detecting medicine packaging boundaries')
        package_box = ImagePreprocessingService.detect_package_bounds(upright_pil)
        if package_box:
            working_pil, _ = ImagePreprocessingService.crop_package_region(upright_pil)
            log_stage('PACKAGE_DETECTION', 'SUCCESS', f"Package localized at {package_box.to_dict()}")
        else:
            working_pil = upright_pil
            log_stage('PACKAGE_DETECTION', 'SKIPPED', 'Packaging fills frame or background uniform')

        # -------------------------------------------------------------
        # STAGE 4: Multi-Variant Preprocessing
        # -------------------------------------------------------------
        log_stage('PREPROCESSING_VARIANTS', 'RUNNING', 'Generating enhanced and high-contrast copies')
        variants = ImagePreprocessingService.generate_variants(working_pil)
        log_stage('PREPROCESSING_VARIANTS', 'SUCCESS', 'Generated original, enhanced, and high-contrast variants')

        # -------------------------------------------------------------
        # STAGE 5: Barcode Detection / Parse
        # -------------------------------------------------------------
        barcode_metadata = None
        if barcode_hint:
            log_stage('BARCODE_DECODE', 'RUNNING', f"Parsing barcode hint: {barcode_hint}")
            barcode_metadata = BarcodeService.parse_code(barcode_hint)
            log_stage('BARCODE_DECODE', 'SUCCESS', f"Format: {barcode_metadata.get('format')}")

        # -------------------------------------------------------------
        # STAGE 6: Primary OCR Pass with Session Cache (Section 53)
        # -------------------------------------------------------------
        enhanced_bytes = ImagePreprocessingService.image_to_bytes(variants['enhanced'])
        active_provider = provider_name
        cache_key = ScanSessionCache.get_key(enhanced_bytes, active_provider, rotation=rotation_angle)
        cached_entry = ScanSessionCache.get(cache_key)

        if cached_entry:
            log_stage('PRIMARY_OCR', 'CACHE_HIT', f"Reusing cached OCR results for session hash {cache_key[:12]}")
            ocr_result: OCRResult = cached_entry['ocr_result']
        else:
            ocr_key = google_vision_key if active_provider == 'google' else (gemini_api_key or api_key)

            # Auto-route to Gemini OCR directly if Google Vision is selected but its key is missing
            if active_provider == 'google' and not ocr_key and (gemini_api_key or api_key):
                active_provider = 'gemini'
                ocr_key = gemini_api_key or api_key
                log_stage('PRIMARY_OCR', 'RUNNING', "Google Vision key not configured; routing directly to Gemini OCR")
            else:
                log_stage('PRIMARY_OCR', 'RUNNING', f"Invoking provider '{active_provider}'")

            try:
                provider = get_ocr_provider(active_provider, api_key=ocr_key)
                ocr_result = provider.extract_text_regions(enhanced_bytes)
            except Exception as e:
                print(f"[ScanOrchestrator] Provider '{active_provider}' exception: {e}")
                ocr_result = OCRResult(full_text="", provider_name=active_provider, error=str(e))

            # If primary provider failed or produced 0 text regions, fallback to Gemini OCR if credentials exist
            if (not ocr_result.success or len(ocr_result.text_regions) == 0) and active_provider != 'gemini':
                fallback_key = gemini_api_key or api_key
                if fallback_key:
                    print(f"[ScanOrchestrator] Provider '{active_provider}' failed ({ocr_result.error or 'no text'}). Attempting Gemini OCR fallback.")
                    try:
                        gem_provider = get_ocr_provider('gemini', api_key=fallback_key)
                        fallback_result = gem_provider.extract_text_regions(enhanced_bytes)
                        if fallback_result.success and len(fallback_result.text_regions) > 0:
                            ocr_result = fallback_result
                            active_provider = 'gemini'
                    except Exception as ge:
                        print(f"[ScanOrchestrator] Gemini OCR fallback failed: {ge}")

            if not ocr_result.success:
                log_stage('PRIMARY_OCR', 'FAILED', ocr_result.error or 'No text regions detected')
            else:
                log_stage('PRIMARY_OCR', 'SUCCESS', f"Found {len(ocr_result.text_regions)} word regions ({active_provider})")
                ScanSessionCache.put(cache_key, {'ocr_result': ocr_result})

        # -------------------------------------------------------------
        # STAGE 7: Text Region Reconstruction (Words -> Lines)
        # -------------------------------------------------------------
        log_stage('LINE_RECONSTRUCTION', 'RUNNING', 'Grouping spatial bounding boxes into lines')
        lines = TextRegionService.reconstruct_lines(ocr_result.text_regions)
        log_stage('LINE_RECONSTRUCTION', 'SUCCESS', f"Reconstructed {len(lines)} logical lines")

        # -------------------------------------------------------------
        # STAGE 8: Multi-Scale Region Refinement (Small / Faint Text)
        # -------------------------------------------------------------
        small_regions = TextRegionService.find_small_text_regions(lines, small_threshold=0.035, low_confidence_threshold=0.7)
        if small_regions and active_provider == 'google' and google_vision_key:
            log_stage('MULTI_SCALE_OCR', 'RUNNING', f"Upscaling {len(small_regions[:3])} small text regions for re-OCR")
            for sr in small_regions[:3]:
                cropped_pil = ImagePreprocessingService.crop_and_upscale_region(variants['original'], sr.bounding_box, scale_factor=2.5)
                crop_bytes = ImagePreprocessingService.image_to_bytes(cropped_pil)
                try:
                    re_ocr = provider.extract_text_regions(crop_bytes)
                    if re_ocr.success and len(re_ocr.text_regions) > 0:
                        # Append newly resolved words
                        lines = TextRegionService.reconstruct_lines(ocr_result.text_regions + re_ocr.text_regions)
                except Exception as e:
                    print(f"[ScanOrchestrator] Multi-scale OCR crop refinement skipped: {e}")
            log_stage('MULTI_SCALE_OCR', 'SUCCESS', 'Refined text region lines')

        # -------------------------------------------------------------
        # STAGE 9: Semantic Field Extraction
        # -------------------------------------------------------------
        log_stage('SEMANTIC_EXTRACTION', 'RUNNING', 'Extracting medicine fields, dates, and batch codes')
        gem_key = gemini_api_key or api_key
        extraction_res: MedicineExtractionResult = MedicineExtractionService.extract_fields(
            image_bytes=enhanced_bytes,
            ocr_result=ocr_result,
            lines=lines,
            api_key=gem_key,
            barcode_data=barcode_metadata
        )
        log_stage('SEMANTIC_EXTRACTION', 'SUCCESS', 'Extracted candidate medicine fields')

        # -------------------------------------------------------------
        # STAGE 10: Validation & Confidence Scoring
        # -------------------------------------------------------------
        log_stage('CONFIDENCE_SCORING', 'RUNNING', 'Computing per-field confidence and checking anomalies')
        all_evidences = extraction_res.all_field_evidences()
        overall_conf = ConfidenceService.calculate_overall_confidence(all_evidences)
        if overall_conf <= 0.0:
            valid_confs = [ev.confidence for ev in all_evidences if ev.confidence > 0 and ev.value]
            if valid_confs:
                overall_conf = sum(valid_confs) / len(valid_confs)
            else:
                overall_conf = 0.0
        extraction_res.overall_confidence = overall_conf

        fields_needing_review = ConfidenceService.get_fields_needing_review(all_evidences, threshold=70)
        extraction_res.fields_needing_review = fields_needing_review
        log_stage('CONFIDENCE_SCORING', 'SUCCESS', f"Overall score: {int(overall_conf * 100)}%, Review needed: {len(fields_needing_review)}")

        # Sanitize extraction_res against technical identifiers and invalid provenance
        from services.medicine_field_validator import MedicineFieldValidator
        MedicineFieldValidator.sanitize_medicine_extraction_result(extraction_res)

        all_evidences = extraction_res.all_field_evidences()

        # Build final structured output dictionary
        extracted_dict = {}
        field_confs = {}
        field_evidences_dict = {}

        for ev in all_evidences:
            extracted_dict[ev.field_name] = ev.value
            field_confs[ev.field_name] = int(ev.confidence * 100) if ev.value else 0
            field_evidences_dict[ev.field_name] = ev.to_dict()

        # Sanitize against technical identifiers and remove hardcoded defaults
        extracted_dict = MedicineFieldValidator.sanitize_extraction_dict(extracted_dict)

        extracted_dict['name'] = extracted_dict.get('medicine_name')
        extracted_dict['category'] = (extracted_dict.get('dosage_form') or '').lower() or None
        extracted_dict['form'] = extracted_dict.get('dosage_form') or None
        extracted_dict['dosage'] = extracted_dict.get('strength') or None
        extracted_dict['quantity'] = None

        structured = extraction_res.to_structured_dict()
        file_meta = file_meta_dict

        print(f"[ScanOrchestrator] SCAN_COMPLETED: overall_conf={int(overall_conf * 100)}%, med_name='{extracted_dict.get('medicine_name')}', review_needed={len(fields_needing_review)}")

        response = {
            'success': True,
            'confidence': int(overall_conf * 100),
            'field_confidences': field_confs,
            'field_evidence': field_evidences_dict,
            'extracted_data': extracted_dict,
            'file_metadata': file_meta,
            'medicine': structured['medicine'],
            'evidence': structured['evidence'],
            'confidence_details': structured['confidence'],
            'verification': structured['verification'],
            'verification_required': True,
            'quality_report': quality_report,
            'text_regions': [r.to_dict() for r in ocr_result.text_regions[:60]],
            'lines': [l.to_dict() for l in lines[:30]],
            'fields_needing_review': fields_needing_review,
            'needs_verification': True,
            'provider': ocr_result.provider_name or active_provider,
            'stages': stages_log,
            'message': f"Packaging scanned with {int(overall_conf * 100)}% confidence." +
                       (f" ⚠️ {len(fields_needing_review)} field(s) need verification." if fields_needing_review else "")
        }

        if debug_mode:
            response['debug_trace'] = {
                'raw_ocr_text': ocr_result.full_text,
                'detected_languages': ocr_result.detected_languages,
                'pipeline_stages': stages_log
            }

        return response
