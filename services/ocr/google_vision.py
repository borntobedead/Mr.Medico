import base64
import requests
from typing import Any, Dict

from services.ocr.base import OCRProvider, OCRResult, TextRegion, BoundingBox

class GoogleVisionOCR(OCRProvider):
    def __init__(self, api_key: str = ''):
        self.api_key = api_key
        
    @property
    def provider_name(self) -> str:
        return 'google_vision'
        
    def extract_text_regions(
        self,
        image_bytes: bytes,
        mime_type: str = 'image/jpeg'
    ) -> OCRResult:
        """
        Extract text regions using Google Cloud Vision REST API.
        Does not use the heavy client library.
        """
        if not self.api_key:
            return OCRResult(
                full_text="",
                provider_name=self.provider_name,
                error="Google Vision API key not configured"
            )
            
        try:
            b64_image = base64.b64encode(image_bytes).decode('utf-8')
            url = f"https://vision.googleapis.com/v1/images:annotate?key={self.api_key}"
            
            payload = {
                "requests": [
                    {
                        "image": {
                            "content": b64_image
                        },
                        "features": [
                            {
                                "type": "DOCUMENT_TEXT_DETECTION"
                            }
                        ]
                    }
                ]
            }
            
            response = requests.post(url, json=payload, timeout=30)
            response.raise_for_status()
            data = response.json()
            
            if not data.get("responses") or not data["responses"][0]:
                return OCRResult(full_text="", provider_name=self.provider_name)
                
            res = data["responses"][0]
            if "error" in res:
                return OCRResult(
                    full_text="",
                    provider_name=self.provider_name,
                    error=res["error"].get("message", "Unknown error")
                )
                
            full_text_annotation = res.get("fullTextAnnotation")
            if not full_text_annotation:
                return OCRResult(full_text="", provider_name=self.provider_name)
                
            full_text = full_text_annotation.get("text", "")
            pages = full_text_annotation.get("pages", [])
            
            text_regions = []
            
            for page in pages:
                img_width = page.get("width", 1)
                img_height = page.get("height", 1)
                
                for block in page.get("blocks", []):
                    for paragraph in block.get("paragraphs", []):
                        for word in paragraph.get("words", []):
                            word_text = "".join([s.get("text", "") for s in word.get("symbols", [])])
                            if not word_text:
                                continue
                                
                            word_confidence = word.get("confidence", 0.0)
                            
                            # Language code
                            lang = ""
                            if "property" in word and "detectedLanguages" in word["property"]:
                                dls = word["property"]["detectedLanguages"]
                                if dls:
                                    lang = dls[0].get("languageCode", "")
                            
                            box = word.get("boundingBox", {})
                            vertices = box.get("vertices", [])
                            if not vertices:
                                continue
                                
                            x_coords = [v.get("x", 0) for v in vertices]
                            y_coords = [v.get("y", 0) for v in vertices]
                            
                            min_x = min(x_coords)
                            max_x = max(x_coords)
                            min_y = min(y_coords)
                            max_y = max(y_coords)
                            
                            norm_x = min_x / img_width
                            norm_y = min_y / img_height
                            norm_w = (max_x - min_x) / img_width
                            norm_h = (max_y - min_y) / img_height
                            
                            bb = BoundingBox(
                                x=max(0.0, min(1.0, norm_x)),
                                y=max(0.0, min(1.0, norm_y)),
                                width=max(0.0, min(1.0, norm_w)),
                                height=max(0.0, min(1.0, norm_h))
                            )
                            
                            text_regions.append(TextRegion(
                                text=word_text,
                                bounding_box=bb,
                                confidence=word_confidence,
                                language=lang
                            ))
                            
            return OCRResult(
                full_text=full_text,
                text_regions=text_regions,
                provider_name=self.provider_name,
                raw_response=data
            )
            
        except requests.exceptions.RequestException as e:
            print(f"[GoogleVisionOCR] HTTP error: {e}")
            return OCRResult(
                full_text="",
                provider_name=self.provider_name,
                error=f"HTTP Error: {str(e)}"
            )
        except Exception as e:
            print(f"[GoogleVisionOCR] Error: {e}")
            return OCRResult(
                full_text="",
                provider_name=self.provider_name,
                error=str(e)
            )
