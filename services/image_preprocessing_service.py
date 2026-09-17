"""
Service for multi-variant image preprocessing, quality assessment,
orientation normalization, and high-resolution region cropping.
"""

import io
import os
from typing import Dict, Any, Tuple, Optional, Union
from PIL import Image, ImageOps, ImageEnhance, ImageFilter, UnidentifiedImageError
from services.ocr.base import BoundingBox


class ImagePreprocessingService:
    """Multi-stage image preprocessor for medicine packaging OCR."""

    ALLOWED_FORMATS = {'JPEG', 'JPG', 'PNG', 'WEBP'}

    @classmethod
    def load_image(cls, image_input: Union[str, bytes, Image.Image]) -> Image.Image:
        """Loads and returns a PIL Image in RGB mode."""
        if isinstance(image_input, Image.Image):
            img = image_input
        elif isinstance(image_input, bytes):
            img = Image.open(io.BytesIO(image_input))
        elif isinstance(image_input, str):
            img = Image.open(image_input)
        else:
            raise ValueError(f"Unsupported image input type: {type(image_input)}")

        # Convert to RGB
        if img.mode in ('RGBA', 'LA', 'P'):
            background = Image.new('RGB', img.size, (255, 255, 255))
            if img.mode == 'P':
                img = img.convert('RGBA')
            background.paste(img, mask=img.split()[-1] if 'A' in img.mode else None)
            return background
        elif img.mode != 'RGB':
            return img.convert('RGB')
        return img

    @classmethod
    def validate_image_file(
        cls, 
        file_path_or_bytes: Union[str, bytes], 
        max_size_bytes: int = 10 * 1024 * 1024, 
        min_dimension: int = 300
    ) -> Dict[str, Any]:
        """Validates file existence, size, decoding integrity, format, and min dimensions."""
        if isinstance(file_path_or_bytes, str):
            if not os.path.exists(file_path_or_bytes):
                return {'valid': False, 'error': 'Image file not found on server.'}
            file_size = os.path.getsize(file_path_or_bytes)
            stream = open(file_path_or_bytes, 'rb')
        else:
            file_size = len(file_path_or_bytes)
            stream = io.BytesIO(file_path_or_bytes)

        try:
            if file_size > max_size_bytes:
                max_mb = round(max_size_bytes / (1024 * 1024), 1)
                return {'valid': False, 'error': f"File size ({round(file_size / (1024 * 1024), 1)} MB) exceeds the {max_mb} MB limit."}

            if file_size < 100:
                return {'valid': False, 'error': '⚠️ This image appears to be corrupted or empty. Please upload another image.'}

            with Image.open(stream) as img:
                img_format = (img.format or '').upper()
                if img_format not in cls.ALLOWED_FORMATS:
                    return {'valid': False, 'error': f"Unsupported image format '{img_format}'. Please upload JPG, PNG, or WEBP."}

                width, height = img.size
                if width < min_dimension or height < min_dimension:
                    return {
                        'valid': False,
                        'error': f"Image is too small ({width}×{height} px). Minimum required resolution is {min_dimension}×{min_dimension} px."
                    }
                img.verify()

            # Re-verify full raster decode
            if isinstance(file_path_or_bytes, str):
                with Image.open(file_path_or_bytes) as img:
                    img.load()
            else:
                stream.seek(0)
                with Image.open(stream) as img:
                    img.load()

        except UnidentifiedImageError:
            return {'valid': False, 'error': '⚠️ This image appears to be corrupted. Please upload another image.'}
        except Exception as e:
            return {'valid': False, 'error': f'⚠️ This image appears to be corrupted: {str(e)}. Please upload another image.'}
        finally:
            if isinstance(file_path_or_bytes, str):
                stream.close()

        return {'valid': True, 'file_size': file_size, 'dimensions': (width, height), 'format': img_format}

    @classmethod
    def assess_quality(cls, img: Image.Image) -> Dict[str, Any]:
        """
        Analyzes image quality with measurable evidence:
        - Resolution OK
        - Brightness / Lighting OK
        - Contrast OK
        - Blur estimation via gradient variance
        - Perspective risk flag
        """
        width, height = img.size
        notes = []
        issues = []

        # 1. Resolution Check
        resolution_ok = width >= 600 and height >= 600
        if not resolution_ok:
            issues.append("LOW_RESOLUTION")
            notes.append(f"Image resolution ({width}×{height}) is modest. A closer capture will improve OCR accuracy.")

        # 2. Lighting & Exposure Check
        gray = img.convert('L')
        # Fast downscale for analysis
        thumb = gray.resize((128, 128), Image.Resampling.BILINEAR)
        pixels = list(thumb.tobytes())
        avg_brightness = sum(pixels) / len(pixels)

        # Standard deviation for contrast check
        variance = sum((p - avg_brightness) ** 2 for p in pixels) / len(pixels)
        std_dev = variance ** 0.5
        contrast_ok = std_dev >= 35.0

        is_dark = avg_brightness < 45
        is_glare = avg_brightness > 235

        lighting_ok = not (is_dark or is_glare)
        if is_dark:
            issues.append("UNDEREXPOSED")
            notes.append("Image appears underexposed/dark. Lighting may obscure small printed dates.")
        elif is_glare:
            issues.append("GLARE_DETECTED")
            notes.append("Glare or overexposure detected on packaging. Text in reflections may be washed out.")

        if not contrast_ok and lighting_ok:
            issues.append("LOW_CONTRAST")
            notes.append("Low contrast between text and packaging background.")

        # 3. Blur Estimation (Sobel-like high-frequency pixel difference)
        edge_filtered = thumb.filter(ImageFilter.FIND_EDGES)
        edge_pixels = list(edge_filtered.tobytes())
        edge_energy = sum(edge_pixels) / len(edge_pixels)
        blur_risk = edge_energy < 5.0
        if blur_risk:
            issues.append("BLUR_RISK")
            notes.append("Image may be slightly blurry or out of focus.")

        # 4. Aspect ratio check for extreme perspective skew
        aspect = max(width, height) / max(1, min(width, height))
        perspective_risk = aspect > 3.0
        if perspective_risk:
            issues.append("HIGH_PERSPECTIVE_SKEW")
            notes.append("Packaging photographed at an extreme angle.")

        overall_quality = "EXCELLENT" if not issues else ("GOOD" if len(issues) == 1 else "FAIR" if len(issues) <= 2 else "POOR")

        return {
            'overall': overall_quality,
            'resolution_ok': resolution_ok,
            'lighting_ok': lighting_ok,
            'contrast_ok': contrast_ok,
            'blur_risk': blur_risk,
            'perspective_risk': perspective_risk,
            'avg_brightness': round(avg_brightness, 1),
            'contrast_std_dev': round(std_dev, 1),
            'edge_energy': round(edge_energy, 2),
            'issues': issues,
            'notes': notes,
            'advisory': " ".join(notes) if notes else "Image quality is optimal for pharmaceutical OCR."
        }

    @classmethod
    def normalize_orientation(cls, img: Image.Image) -> Image.Image:
        """Transposes image based on EXIF tags to ensure upright orientation."""
        try:
            transposed = ImageOps.exif_transpose(img)
            return transposed if transposed is not None else img
        except Exception:
            return img

    @classmethod
    def generate_variants(cls, img: Image.Image, max_dimension: int = 2400) -> Dict[str, Image.Image]:
        """
        Produces multiple non-destructive image variants optimized for different OCR scenarios:
        1. 'original': upright, bounded to max_dimension
        2. 'enhanced': contrast boosted + sharpened
        3. 'grayscale': luminance channel for edge-first detection
        4. 'high_contrast': aggressive thresholding for embossed/stamped batch codes
        """
        width, height = img.size
        working_img = img.copy()
        if max(width, height) > max_dimension:
            scale = max_dimension / float(max(width, height))
            new_size = (int(width * scale), int(height * scale))
            working_img = working_img.resize(new_size, Image.Resampling.LANCZOS)

        # 1. Enhanced (Contrast 1.25x + Sharpen)
        enhancer = ImageEnhance.Contrast(working_img)
        enhanced = enhancer.enhance(1.28)
        enhanced = enhanced.filter(ImageFilter.SHARPEN)

        # 2. Grayscale
        grayscale = working_img.convert('L').convert('RGB')

        # 3. High contrast (1.75x) for faint dot-matrix batch codes & stamped expiry dates
        high_contrast = ImageEnhance.Contrast(working_img).enhance(1.75)
        high_contrast = high_contrast.filter(ImageFilter.EDGE_ENHANCE)

        return {
            'original': working_img,
            'enhanced': enhanced,
            'grayscale': grayscale,
            'high_contrast': high_contrast
        }

    @classmethod
    def crop_and_upscale_region(
        cls, 
        img: Image.Image, 
        box: BoundingBox, 
        scale_factor: float = 2.5,
        pad_fraction: float = 0.04
    ) -> Image.Image:
        """
        Crops a specific bounding box from the high-resolution original image,
        adds padding margin, upscales using LANCZOS, and enhances contrast/sharpness.
        Solves the small/far-away printed expiry problem.
        """
        w, h = img.size
        
        pad_x = box.width * pad_fraction
        pad_y = box.height * pad_fraction

        left = max(0, int((box.x - pad_x) * w))
        top = max(0, int((box.y - pad_y) * h))
        right = min(w, int((box.x + box.width + pad_x) * w))
        bottom = min(h, int((box.y + box.height + pad_y) * h))

        if right <= left or bottom <= top:
            return img.copy()

        crop = img.crop((left, top, right, bottom))

        crop_w, crop_h = crop.size
        new_w = int(crop_w * scale_factor)
        new_h = int(crop_h * scale_factor)

        upscaled = crop.resize((new_w, new_h), Image.Resampling.LANCZOS)

        enhancer = ImageEnhance.Contrast(upscaled)
        sharpened = enhancer.enhance(1.35).filter(ImageFilter.SHARPEN)

        return sharpened

    @classmethod
    def rotate_image(cls, img: Image.Image, angle: int) -> Image.Image:
        """
        Rotates image by specified clockwise degrees (0, 90, 180, 270) using lossless PIL
        transposition where possible, or bicubic interpolation with expand=True for arbitrary angles.
        """
        normalized_angle = int(angle) % 360
        if normalized_angle == 0:
            return img.copy()
        elif normalized_angle == 90:
            return img.transpose(Image.Transpose.ROTATE_270)
        elif normalized_angle == 180:
            return img.transpose(Image.Transpose.ROTATE_180)
        elif normalized_angle == 270:
            return img.transpose(Image.Transpose.ROTATE_90)
        else:
            # Arbitrary rotation: PIL rotate is counter-clockwise, so pass -angle
            return img.rotate(-normalized_angle, expand=True, resample=Image.Resampling.BICUBIC)

    @classmethod
    def detect_package_bounds(cls, img: Image.Image) -> Optional[BoundingBox]:
        """
        Identifies the medicine package/blister/box region to eliminate background clutter
        (e.g. tables, hands, beds, surrounding objects) before OCR (Section 8).
        Returns normalized BoundingBox or None if package already fills the frame.
        """
        w, h = img.size
        if w < 100 or h < 100:
            return None

        # Downsample for fast analysis
        thumb_w = 256
        thumb_h = max(32, int(256 * (h / w)))
        thumb = img.resize((thumb_w, thumb_h), Image.Resampling.BILINEAR)
        gray = thumb.convert('L')

        # Edges & foreground energy
        edges = gray.filter(ImageFilter.FIND_EDGES)

        row_mass = []
        for y in range(thumb_h):
            row_energy = sum(edges.getpixel((x, y)) for x in range(thumb_w)) / thumb_w
            row_mass.append(row_energy)

        col_mass = []
        for x in range(thumb_w):
            col_energy = sum(edges.getpixel((x, y)) for y in range(thumb_h)) / thumb_h
            col_mass.append(col_energy)

        avg_energy = sum(row_mass) / len(row_mass) if row_mass else 0
        thresh = max(10.0, avg_energy * 0.35)

        # Find bounding indices
        min_y = 0
        for y, e in enumerate(row_mass):
            if e >= thresh:
                min_y = y
                break

        max_y = thumb_h - 1
        for y in range(thumb_h - 1, -1, -1):
            if row_mass[y] >= thresh:
                max_y = y
                break

        min_x = 0
        for x, e in enumerate(col_mass):
            if e >= thresh:
                min_x = x
                break

        max_x = thumb_w - 1
        for x in range(thumb_w - 1, -1, -1):
            if col_mass[x] >= thresh:
                max_x = x
                break

        # Normalize coordinates
        norm_x = min_x / thumb_w
        norm_y = min_y / thumb_h
        norm_w = (max_x - min_x) / thumb_w
        norm_h = (max_y - min_y) / thumb_h

        # Add small safety padding (3%)
        pad = 0.03
        final_x = max(0.0, norm_x - pad)
        final_y = max(0.0, norm_y - pad)
        final_w = min(1.0 - final_x, norm_w + 2 * pad)
        final_h = min(1.0 - final_y, norm_h + 2 * pad)

        box_area = final_w * final_h
        # If the package fills most of the frame (>= 88%) or is too tiny (< 15%),
        # full image is better or no distinct boundary was found.
        if box_area >= 0.88 or box_area < 0.15:
            return None

        return BoundingBox(x=round(final_x, 4), y=round(final_y, 4), width=round(final_w, 4), height=round(final_h, 4))

    @classmethod
    def crop_package_region(cls, img: Image.Image, padding: float = 0.03) -> Tuple[Image.Image, Optional[BoundingBox]]:
        """Crops the localized package region while preserving the original."""
        box = cls.detect_package_bounds(img)
        if not box:
            return img, None
        w, h = img.size
        left = max(0, int(box.x * w))
        top = max(0, int(box.y * h))
        right = min(w, int((box.x + box.width) * w))
        bottom = min(h, int((box.y + box.height) * h))
        if right > left + 50 and bottom > top + 50:
            return img.crop((left, top, right, bottom)), box
        return img, None

    @classmethod
    def image_to_bytes(cls, img: Image.Image, fmt: str = 'JPEG', quality: int = 92) -> bytes:
        """Converts PIL Image to encoded bytes."""
        buf = io.BytesIO()
        img.save(buf, format=fmt, quality=quality, optimize=True)
        return buf.getvalue()
