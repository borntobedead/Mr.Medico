import os
import json
from typing import Dict, Any
from PIL import Image
from services.medicine_parser import MedicineParser

class OCRService:
    """Modular OCR service supporting Gemini Multimodal Vision with fallback heuristic extraction."""
    
    @classmethod
    def extract_medicine_info(cls, image_path: str, api_key: str = '') -> Dict[str, Any]:
        """Main entry point: extracts medicine information from an image file.
        Always flags 'needs_verification': True for human safety.
        """
        if not os.path.exists(image_path):
            return {
                'success': False,
                'error': 'Image file not found',
                'extracted_data': {}
            }
            
        # Attempt Gemini Vision extraction if API key is provided
        if api_key:
            try:
                gemini_data = cls._extract_with_gemini(image_path, api_key)
                if gemini_data:
                    conf = cls.calculate_confidence(gemini_data)
                    return {
                        'success': True,
                        'source': 'GEMINI_VISION',
                        'extracted_data': gemini_data,
                        'confidence': conf,
                        'needs_verification': True,
                        'message': f'Extracted via Gemini Vision ({conf}% confidence). Please verify before saving.'
                    }
            except Exception as e:
                # Log error and fall back to local parsing
                print(f"[OCRService] Gemini Vision extraction error: {e}")
                
        # Local Fallback: Basic OCR or heuristic parser
        return cls._extract_fallback(image_path)

    @classmethod
    def _extract_with_gemini(cls, image_path: str, api_key: str) -> Dict[str, Any]:
        """Uses google-genai SDK to analyze medicine packaging."""
        from google import genai
        from google.genai import types
        
        client = genai.Client(api_key=api_key)
        
        prompt = """
        Analyze this medicine box, packaging, or bottle. Extract the following information in strict JSON format:
        {
            "name": "Trade / Brand name of the medicine",
            "generic_name": "Active ingredient / salt name",
            "brand_name": "Brand name if distinct",
            "manufacturer": "Manufacturing company name",
            "category": "tablet | capsule | syrup | injection | cream | drops | inhaler | other",
            "dosage": "Strength e.g. 500mg or 100ml",
            "form": "Strip | Bottle | Vial | Tube | Box",
            "batch_number": "Batch or Lot number",
            "manufacturing_date": "YYYY-MM-DD or null if not found",
            "expiry_date": "YYYY-MM-DD or null if not found",
            "storage_condition": "Storage instructions or standard recommendation",
            "quantity": 10
        }
        Return ONLY valid JSON.
        """
        
        with open(image_path, 'rb') as f:
            image_bytes = f.read()
            
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=[
                types.Part.from_bytes(
                    data=image_bytes,
                    mime_type='image/jpeg'
                ),
                prompt
            ]
        )
        
        clean_text = response.text.strip()
        if clean_text.startswith('```json'):
            clean_text = clean_text[7:]
        if clean_text.endswith('```'):
            clean_text = clean_text[:-3]
            
        data = json.loads(clean_text.strip())
        return data

    @classmethod
    def _extract_fallback(cls, image_path: str) -> Dict[str, Any]:
        """Fallback when Gemini API key is not present or offline."""
        try:
            # Check basic image readability
            with Image.open(image_path) as img:
                width, height = img.size
                
            filename = os.path.basename(image_path)
            # Parse any clues from filename or generate clean defaults for verification
            parsed = MedicineParser.parse_text(filename.replace('_', ' ').replace('-', ' '))
            
            conf = cls.calculate_confidence(parsed)
            return {
                'success': True,
                'source': 'LOCAL_HEURISTIC',
                'extracted_data': parsed,
                'confidence': conf,
                'needs_verification': True,
                'message': f'Image captured ({conf}% heuristic confidence). Please verify or fill in details.'
            }
        except Exception as e:
            return {
                'success': False,
                'error': f"Failed to process image: {str(e)}",
                'extracted_data': {}
            }

    @staticmethod
    def calculate_confidence(data: dict) -> int:
        score = 25
        if data.get('name') and len(str(data['name'])) > 2:
            score += 30
        if data.get('expiry_date'):
            score += 25
        if data.get('batch_number'):
            score += 10
        if data.get('manufacturer') or data.get('dosage'):
            score += 10
        return min(score, 98)
