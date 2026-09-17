import os
from typing import Dict, Any, Tuple, Optional
from PIL import Image, ImageOps, ImageEnhance, ImageFilter, UnidentifiedImageError

class ImagePreprocessor:
    """Service to validate, quality-check, and preprocess medicine packaging images before OCR/barcode detection."""

    ALLOWED_FORMATS = {'JPEG', 'PNG', 'WEBP'}

    @classmethod
    def validate_image_file(cls, file_path: str, max_size_bytes: int = 10 * 1024 * 1024, min_dimension: int = 300) -> Dict[str, Any]:
        """
        Validates file existence, size, decoding integrity, format, and minimum dimensions.
        Returns {'valid': True} or {'valid': False, 'error': message}.
        """
        if not os.path.exists(file_path):
            return {'valid': False, 'error': 'Image file not found on server.'}

        file_size = os.path.getsize(file_path)
        if file_size > max_size_bytes:
            max_mb = round(max_size_bytes / (1024 * 1024), 1)
            return {'valid': False, 'error': f"File size ({round(file_size / (1024 * 1024), 1)} MB) exceeds the {max_mb} MB limit."}

        if file_size < 100:
            return {'valid': False, 'error': '⚠️ This image appears to be corrupted or empty. Please upload another image.'}

        # Validate image decoding integrity using PIL
        try:
            with Image.open(file_path) as img:
                img_format = (img.format or '').upper()
                if img_format not in cls.ALLOWED_FORMATS:
                    return {'valid': False, 'error': f"Unsupported image format '{img_format}'. Please upload JPG, PNG, or WEBP."}
                
                # Check dimensions
                width, height = img.size
                if width < min_dimension or height < min_dimension:
                    return {
                        'valid': False, 
                        'error': f"Image is too small ({width}×{height} px). Minimum required resolution is {min_dimension}×{min_dimension} px."
                    }
                
                # Verify image structure
                img.verify()

            # Re-open to confirm full raster decode after verify()
            with Image.open(file_path) as img:
                img.load()

        except UnidentifiedImageError:
            return {'valid': False, 'error': '⚠️ This image appears to be corrupted. Please upload another image.'}
        except Exception as e:
            return {'valid': False, 'error': f'⚠️ This image appears to be corrupted: {str(e)}. Please upload another image.'}

        return {'valid': True, 'file_size': file_size, 'dimensions': (width, height), 'format': img_format}

    @classmethod
    def assess_image_quality(cls, img: Image.Image) -> Dict[str, Any]:
        """
        Analyzes image quality without blocking: detects underexposure, overexposure, and resolution notes.
        """
        notes = []
        width, height = img.size

        # Convert to grayscale to compute brightness distribution
        grayscale = img.convert('L')
        # Fast downsample for histogram analysis
        thumb = grayscale.resize((64, 64), Image.Resampling.BOX)
        pixels = list(thumb.tobytes())
        avg_brightness = sum(pixels) / len(pixels)

        is_dark = avg_brightness < 45
        is_overexposed = avg_brightness > 235

        if is_dark:
            notes.append("Image appears underexposed/dark. Try taking the photo in better lighting for optimal text extraction.")
        elif is_overexposed:
            notes.append("Image appears overexposed or has glare. Ensure packaging text is not washed out.")

        if width < 600 or height < 600:
            notes.append("Image resolution is modest. A clearer, closer capture of the text will improve accuracy.")

        return {
            'avg_brightness': round(avg_brightness, 1),
            'is_dark': is_dark,
            'is_overexposed': is_overexposed,
            'notes': notes,
            'advisory': " ".join(notes) if notes else "Image quality is good for scanning."
        }

    @classmethod
    def preprocess_medicine_image(cls, input_path: str, output_path: Optional[str] = None, max_dimension: int = 1920) -> Tuple[str, Dict[str, Any]]:
        """
        Applies non-destructive preprocessing:
        1. Corrects EXIF orientation (handles mobile camera rotation)
        2. Bounded proportional downscaling (preserves aspect ratio, caps at 1920px)
        3. Contrast enhancement (1.2x)
        4. Edge sharpening (ImageFilter.SHARPEN)
        Saves preprocessed image to output_path or creates a sibling file with '_preprocessed.jpg'.
        """
        if not output_path:
            base, _ = os.path.splitext(input_path)
            output_path = f"{base}_preprocessed.jpg"

        with Image.open(input_path) as raw_img:
            # 1. Orientation correction
            img = ImageOps.exif_transpose(raw_img)
            if img is None:
                img = raw_img.copy()

            # Convert RGBA/Palette to RGB for consistent JPEG processing
            if img.mode in ('RGBA', 'LA', 'P'):
                background = Image.new('RGB', img.size, (255, 255, 255))
                if img.mode == 'P':
                    img = img.convert('RGBA')
                background.paste(img, mask=img.split()[-1] if 'A' in img.mode else None)
                img = background
            elif img.mode != 'RGB':
                img = img.convert('RGB')

            # Quality assessment
            quality_report = cls.assess_image_quality(img)

            # 2. Bounded downsampling
            width, height = img.size
            if max(width, height) > max_dimension:
                scale = max_dimension / float(max(width, height))
                new_size = (int(width * scale), int(height * scale))
                img = img.resize(new_size, Image.Resampling.LANCZOS)

            # 3. Contrast enhancement for packaging text readability
            enhancer = ImageEnhance.Contrast(img)
            img = enhancer.enhance(1.22)

            # 4. Subtle sharpening to define character boundaries
            img = img.filter(ImageFilter.SHARPEN)

            # Save high-quality preprocessed JPEG
            img.save(output_path, 'JPEG', quality=92, optimize=True)

        return output_path, quality_report
