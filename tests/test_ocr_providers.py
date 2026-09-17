"""
Unit tests for the OCR provider abstraction layer:
- Factory get_ocr_provider resolution
- GoogleVisionOCR handling of missing key and simulated response
- GeminiOCR prompt construction and bounding box mapping
- PaddleOCR stub behavior
"""

import pytest
from unittest.mock import patch, MagicMock
from services.ocr import get_ocr_provider
from services.ocr.google_vision import GoogleVisionOCR
from services.ocr.gemini_ocr import GeminiOCR
from services.ocr.paddle_ocr import PaddleOCRProvider
from services.ocr.base import OCRResult, BoundingBox, TextRegion


def test_ocr_provider_factory():
    """Verifies that the factory resolves valid providers by name."""
    p_google = get_ocr_provider('google')
    assert isinstance(p_google, GoogleVisionOCR)
    assert p_google.provider_name == 'google_vision'

    p_gemini = get_ocr_provider('gemini')
    assert isinstance(p_gemini, GeminiOCR)
    assert p_gemini.provider_name == 'gemini_ocr'

    p_paddle = get_ocr_provider('paddle')
    assert isinstance(p_paddle, PaddleOCRProvider)
    assert p_paddle.provider_name == 'paddle_ocr'

    with pytest.raises(ValueError):
        get_ocr_provider('unknown_provider')


def test_paddle_ocr_stub():
    """Verifies that PaddleOCRProvider raises NotImplementedError explaining self-hosted setup."""
    p = PaddleOCRProvider()
    with pytest.raises(NotImplementedError) as exc_info:
        p.extract_text_regions(b"fake_image_bytes")
    assert "PaddleOCR" in str(exc_info.value)
    assert "self-hosted" in str(exc_info.value).lower()


def test_google_vision_ocr_missing_key():
    """Verifies that GoogleVisionOCR returns error gracefully when no API key is set."""
    p = GoogleVisionOCR(api_key='')
    res = p.extract_text_regions(b"fake_image_bytes")
    assert res.success is False
    assert "API key" in (res.error or '')


def test_google_vision_ocr_mock_parsing():
    """Verifies Google Vision response hierarchy parsing into TextRegion and BoundingBox."""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        'responses': [{
            'fullTextAnnotation': {
                'text': 'Dolo 650\nEXP 07/2027',
                'pages': [{
                    'width': 1000,
                    'height': 1000,
                    'blocks': [{
                        'paragraphs': [{
                            'words': [
                                {
                                    'symbols': [{'text': 'D'}, {'text': 'o'}, {'text': 'l'}, {'text': 'o'}],
                                    'confidence': 0.98,
                                    'boundingBox': {'vertices': [{'x': 100, 'y': 100}, {'x': 300, 'y': 100}, {'x': 300, 'y': 200}, {'x': 100, 'y': 200}]}
                                },
                                {
                                    'symbols': [{'text': '6'}, {'text': '5'}, {'text': '0'}],
                                    'confidence': 0.95,
                                    'boundingBox': {'vertices': [{'x': 350, 'y': 100}, {'x': 500, 'y': 100}, {'x': 500, 'y': 200}, {'x': 350, 'y': 200}]}
                                }
                            ]
                        }]
                    }]
                }]
            }
        }]
    }

    with patch('requests.post', return_value=mock_response):
        p = GoogleVisionOCR(api_key='fake_test_key')
        res = p.extract_text_regions(b"fake_image_bytes")
        assert res.success is True
        assert len(res.text_regions) == 2
        assert res.text_regions[0].text == "Dolo"
        assert res.text_regions[0].confidence == 0.98
        assert res.text_regions[0].bounding_box.x == 0.1
        assert res.text_regions[1].text == "650"


def test_scan_orchestrator_auto_fallback_to_gemini():
    """Verifies that ScanOrchestrator falls back from Google Vision to Gemini OCR seamlessly."""
    from PIL import Image
    import io
    from services.scan_orchestrator import ScanOrchestrator

    img = Image.new('RGB', (400, 400), color=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format='JPEG')
    img_bytes = buf.getvalue()

    gemini_mock_result = OCRResult(
        full_text="Paracetamol 500 mg",
        provider_name="gemini_ocr",
        text_regions=[
            TextRegion(text="Paracetamol", bounding_box=BoundingBox(0.1, 0.2, 0.4, 0.1), confidence=0.95),
            TextRegion(text="500", bounding_box=BoundingBox(0.5, 0.2, 0.15, 0.1), confidence=0.95),
            TextRegion(text="mg", bounding_box=BoundingBox(0.7, 0.2, 0.1, 0.1), confidence=0.95),
        ]
    )

    with patch('services.ocr.gemini_ocr.GeminiOCR.extract_text_regions', return_value=gemini_mock_result):
        # Scenario A: Google Vision requested with no key, but gemini_api_key provided
        res = ScanOrchestrator.run_medicine_scan(
            image_input=img_bytes,
            provider_name='google',
            google_vision_key='',
            gemini_api_key='fake_gemini_key'
        )
        assert res['success'] is True
        assert res['provider'] == 'gemini_ocr'
        assert 'Paracetamol' in str(res['extracted_data'].get('medicine_name') or res['extracted_data'].get('generic_name'))

        # Scenario B: Google Vision key present but OCR returns failure
        gv_fail_result = OCRResult(full_text="", provider_name="google_vision", error="Rate limit or backend error")
        with patch('services.ocr.google_vision.GoogleVisionOCR.extract_text_regions', return_value=gv_fail_result):
            res_fail = ScanOrchestrator.run_medicine_scan(
                image_input=img_bytes,
                provider_name='google',
                google_vision_key='some_key',
                gemini_api_key='fake_gemini_key'
            )
            assert res_fail['success'] is True
            assert res_fail['provider'] == 'gemini_ocr'
            assert 'Paracetamol' in str(res_fail['extracted_data'].get('medicine_name') or res_fail['extracted_data'].get('generic_name'))

