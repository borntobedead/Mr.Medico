from services.ocr.base import OCRProvider, OCRResult

class PaddleOCRProvider(OCRProvider):
    """
    Stub for PaddleOCR integration.
    
    To use PaddleOCR in a self-hosted environment:
    1. Install required packages: paddlepaddle (or paddlepaddle-gpu), paddleocr
    2. Since PaddleOCR includes heavy ML dependencies, it is unsuitable for Vercel
       serverless environments due to size and timeout constraints.
    3. Run as an independent microservice if needed.
    """
    
    @property
    def provider_name(self) -> str:
        return 'paddle_ocr'
        
    def extract_text_regions(
        self,
        image_bytes: bytes,
        mime_type: str = 'image/jpeg'
    ) -> OCRResult:
        """
        Raises NotImplementedError as PaddleOCR requires self-hosted deployment.
        """
        raise NotImplementedError(
            "PaddleOCR requires a self-hosted deployment due to heavy ML packages "
            "(paddlepaddle, paddleocr). It is not supported in the Vercel serverless environment."
        )
