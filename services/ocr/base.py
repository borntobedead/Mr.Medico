"""
Abstract OCR provider base and shared dataclasses for the multi-stage
medicine image understanding pipeline.

Every OCR provider (Google Vision, Gemini, PaddleOCR) must implement
`OCRProvider.extract_text_regions()` and return an `OCRResult`.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# Shared data classes
# ---------------------------------------------------------------------------

@dataclass
class TechnicalFileMetadata:
    """
    Technical file metadata strictly isolated from medical information.
    A filename is technical metadata; an image is evidence.
    Technical metadata must NEVER enter medical fields.
    """
    filename: Optional[str] = None
    mime_type: Optional[str] = None
    file_size_bytes: int = 0
    storage_path: Optional[str] = None
    upload_source: str = 'FILE_UPLOAD'
    timestamp_ms: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            'filename': self.filename,
            'mime_type': self.mime_type,
            'file_size_bytes': self.file_size_bytes,
            'storage_path': self.storage_path,
            'upload_source': self.upload_source,
            'timestamp_ms': self.timestamp_ms,
        }


@dataclass
class ScanInput:
    """Standardized input payload for scan orchestration."""
    image_bytes: bytes
    metadata: TechnicalFileMetadata = field(default_factory=TechnicalFileMetadata)
    rotation_angle: int = 0
    barcode_hint: Optional[str] = None


@dataclass
class BoundingBox:
    """Normalised bounding box (0-1 coordinates relative to image size)."""
    x: float        # left edge, 0 = leftmost pixel
    y: float        # top edge, 0 = topmost pixel
    width: float    # fraction of image width
    height: float   # fraction of image height

    def to_dict(self) -> Dict[str, float]:
        return {'x': round(self.x, 4), 'y': round(self.y, 4),
                'width': round(self.width, 4), 'height': round(self.height, 4)}

    @classmethod
    def from_dict(cls, d: Dict[str, float]) -> 'BoundingBox':
        return cls(x=d.get('x', 0), y=d.get('y', 0),
                   width=d.get('width', 0), height=d.get('height', 0))

    def center_y(self) -> float:
        return self.y + self.height / 2

    def center_x(self) -> float:
        return self.x + self.width / 2

    def vertical_overlap(self, other: 'BoundingBox') -> float:
        """Fraction of vertical overlap between two boxes (0-1)."""
        top = max(self.y, other.y)
        bottom = min(self.y + self.height, other.y + other.height)
        overlap = max(0.0, bottom - top)
        min_height = min(self.height, other.height)
        if min_height <= 0:
            return 0.0
        return overlap / min_height

    def horizontal_gap(self, other: 'BoundingBox') -> float:
        """Horizontal gap between right edge of self and left edge of other.
        Negative means overlap."""
        return other.x - (self.x + self.width)

    def merge(self, other: 'BoundingBox') -> 'BoundingBox':
        """Returns the smallest box containing both."""
        x1 = min(self.x, other.x)
        y1 = min(self.y, other.y)
        x2 = max(self.x + self.width, other.x + other.width)
        y2 = max(self.y + self.height, other.y + other.height)
        return BoundingBox(x=x1, y=y1, width=x2 - x1, height=y2 - y1)

    def area(self) -> float:
        return self.width * self.height

    def to_pixel_coords(self, img_width: int, img_height: int) -> Dict[str, int]:
        """Convert normalised coords to pixel coords."""
        return {
            'x': int(self.x * img_width),
            'y': int(self.y * img_height),
            'width': int(self.width * img_width),
            'height': int(self.height * img_height),
        }


@dataclass
class TextRegion:
    """A single detected text region (word or symbol group) from OCR."""
    text: str
    bounding_box: BoundingBox
    confidence: float = 0.0   # 0-1 provider confidence
    language: str = ''        # BCP-47 language code, e.g. 'en', 'hi'

    def to_dict(self) -> Dict[str, Any]:
        return {
            'text': self.text,
            'bounding_box': self.bounding_box.to_dict(),
            'confidence': round(self.confidence, 3),
            'language': self.language,
        }


@dataclass
class ReconstructedLine:
    """A line of text reconstructed from individual word regions."""
    text: str
    bounding_box: BoundingBox
    words: List[TextRegion] = field(default_factory=list)
    avg_confidence: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            'text': self.text,
            'bounding_box': self.bounding_box.to_dict(),
            'avg_confidence': round(self.avg_confidence, 3),
            'word_count': len(self.words),
        }


@dataclass
class OCRResult:
    """Complete result from an OCR provider."""
    full_text: str
    text_regions: List[TextRegion] = field(default_factory=list)
    lines: List[ReconstructedLine] = field(default_factory=list)
    provider_name: str = ''
    detected_languages: List[str] = field(default_factory=list)
    raw_response: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

    @property
    def success(self) -> bool:
        return self.error is None and len(self.full_text.strip()) > 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            'full_text': self.full_text,
            'text_regions': [r.to_dict() for r in self.text_regions],
            'lines': [ln.to_dict() for ln in self.lines],
            'provider_name': self.provider_name,
            'detected_languages': self.detected_languages,
            'region_count': len(self.text_regions),
            'line_count': len(self.lines),
            'error': self.error,
        }


# ---------------------------------------------------------------------------
# Field-level extraction evidence
# ---------------------------------------------------------------------------

@dataclass
class FieldEvidence:
    """Evidence chain for a single extracted medicine field."""
    field_name: str
    value: Optional[str]
    raw_text: str = ''
    source: str = ''          # 'ocr', 'vision', 'barcode', 'rules', 'user'
    bounding_box: Optional[BoundingBox] = None
    confidence: float = 0.0   # 0-1
    status: str = 'UNKNOWN'   # HIGH, MEDIUM, LOW, NOT_READABLE, NEEDS_VERIFICATION
    semantic_category: str = ''
    reason: str = ''          # explanation when value is null / low confidence

    def to_dict(self) -> Dict[str, Any]:
        return {
            'field_name': self.field_name,
            'value': self.value,
            'raw_text': self.raw_text,
            'source': self.source,
            'bounding_box': self.bounding_box.to_dict() if self.bounding_box else None,
            'confidence': round(self.confidence, 3),
            'status': self.status,
            'semantic_category': self.semantic_category,
            'reason': self.reason,
        }


def assert_medical_field_provenance(field_or_source: Any) -> bool:
    """
    Ensures that medical evidence originates strictly from visual OCR,
    vision models, barcodes, expert rules, verified users, or trusted databases.
    Raises ValueError if provenance is invalid, technical, or derived from filenames.
    """
    from services.medicine_field_validator import MedicineFieldValidator
    return MedicineFieldValidator.assert_medical_field_provenance(field_or_source)


# ---------------------------------------------------------------------------
# Medicine extraction result (output of full pipeline)
# ---------------------------------------------------------------------------

@dataclass
class MedicineExtractionResult:
    """Complete extraction result from the scan orchestrator."""
    # Core medicine fields (all nullable)
    medicine_name: Optional[FieldEvidence] = None
    brand_name: Optional[FieldEvidence] = None
    generic_name: Optional[FieldEvidence] = None
    active_ingredients: List[Dict[str, Any]] = field(default_factory=list)
    strength: Optional[FieldEvidence] = None
    dosage_form: Optional[FieldEvidence] = None
    manufacturer: Optional[FieldEvidence] = None
    marketed_by: Optional[FieldEvidence] = None
    batch_number: Optional[FieldEvidence] = None
    manufacturing_date: Optional[FieldEvidence] = None
    expiry_date: Optional[FieldEvidence] = None
    mrp: Optional[FieldEvidence] = None
    pack_size: Optional[FieldEvidence] = None
    storage_condition: Optional[FieldEvidence] = None
    prescription_required: Optional[FieldEvidence] = None
    composition: List[Dict[str, Any]] = field(default_factory=list)

    # Pipeline metadata
    overall_confidence: float = 0.0
    fields_needing_review: List[str] = field(default_factory=list)
    scan_quality: Dict[str, Any] = field(default_factory=dict)
    pipeline_stages: List[Dict[str, Any]] = field(default_factory=list)

    def get_field(self, name: str) -> Optional[FieldEvidence]:
        return getattr(self, name, None)

    def all_field_evidences(self) -> List[FieldEvidence]:
        """Returns list of all non-None FieldEvidence objects."""
        fields = [
            self.medicine_name, self.brand_name, self.generic_name,
            self.strength, self.dosage_form, self.manufacturer,
            self.marketed_by, self.batch_number, self.manufacturing_date,
            self.expiry_date, self.mrp, self.pack_size,
            self.storage_condition, self.prescription_required,
        ]
        return [f for f in fields if f is not None]

    def to_dict(self) -> Dict[str, Any]:
        def _ev(ev: Optional[FieldEvidence]) -> Optional[Dict]:
            return ev.to_dict() if ev else None

        return {
            'medicine': {
                'name': _ev(self.medicine_name),
                'brand_name': _ev(self.brand_name),
                'generic_name': _ev(self.generic_name),
                'active_ingredients': self.active_ingredients,
                'strength': _ev(self.strength),
                'dosage_form': _ev(self.dosage_form),
                'manufacturer': _ev(self.manufacturer),
                'marketed_by': _ev(self.marketed_by),
                'batch_number': _ev(self.batch_number),
                'manufacturing_date': _ev(self.manufacturing_date),
                'expiry_date': _ev(self.expiry_date),
                'mrp': _ev(self.mrp),
                'pack_size': _ev(self.pack_size),
                'storage_condition': _ev(self.storage_condition),
                'prescription_required': _ev(self.prescription_required),
                'composition': self.composition,
            },
            'overall_confidence': round(self.overall_confidence, 3),
            'fields_needing_review': self.fields_needing_review,
            'scan_quality': self.scan_quality,
            'pipeline_stages': self.pipeline_stages,
        }

    def to_structured_dict(self) -> Dict[str, Any]:
        """
        Returns the exact standardized JSON schema specified in Section 24:
        {
          "medicine": { "medicine_name": ..., "brand_name": ..., "generic_name": ..., ... },
          "evidence": { ... },
          "confidence": { "overall": ..., "fields": { ... } },
          "verification": { "required": true, "fields_needing_review": [ ... ] }
        }
        """
        from services.medicine_field_validator import MedicineFieldValidator

        def _val(ev: Optional[FieldEvidence]) -> Optional[str]:
            if not ev or ev.value is None:
                return None
            val_str = str(ev.value).strip()
            if MedicineFieldValidator.is_technical_identifier(val_str):
                return None
            return val_str

        # Build active_ingredients list
        active_ing = []
        if self.generic_name and self.generic_name.value:
            active_ing.append(str(self.generic_name.value))
        for ing in self.active_ingredients:
            if isinstance(ing, str) and ing not in active_ing:
                active_ing.append(ing)
            elif isinstance(ing, dict) and ing.get('name') and ing['name'] not in active_ing:
                active_ing.append(ing['name'])

        # Build strength list
        strength_list = []
        if self.strength and self.strength.value:
            strength_list.append(str(self.strength.value))

        evidence_dict = {}
        confidence_dict = {}
        for ev in self.all_field_evidences():
            evidence_dict[ev.field_name] = ev.to_dict()
            confidence_dict[ev.field_name] = int(round(ev.confidence * 100))

        return {
            'medicine': {
                'medicine_name': _val(self.medicine_name),
                'brand_name': _val(self.brand_name),
                'generic_name': _val(self.generic_name),
                'active_ingredients': active_ing,
                'strength': strength_list,
                'dosage_form': _val(self.dosage_form),
                'manufacturer': _val(self.manufacturer),
                'marketer': _val(self.marketed_by),
                'batch_number': _val(self.batch_number),
                'manufacturing_date': _val(self.manufacturing_date),
                'expiry_date': _val(self.expiry_date),
                'mrp': _val(self.mrp),
                'pack_size': _val(self.pack_size),
                'composition': self.composition,
                'storage_condition': _val(self.storage_condition),
            },
            'evidence': evidence_dict,
            'confidence': {
                'overall': int(round(self.overall_confidence * 100)) if self.overall_confidence > 0 else 0,
                'fields': confidence_dict
            },
            'verification': {
                'required': True,
                'fields_needing_review': self.fields_needing_review
            }
        }


# ---------------------------------------------------------------------------
# Abstract OCR Provider
# ---------------------------------------------------------------------------

class OCRProvider(abc.ABC):
    """Abstract base for all OCR providers.

    Each provider must accept raw image bytes and return a normalised
    ``OCRResult`` with word-level ``TextRegion`` entries.
    """

    @abc.abstractmethod
    def extract_text_regions(
        self,
        image_bytes: bytes,
        mime_type: str = 'image/jpeg',
    ) -> OCRResult:
        """Run OCR on image bytes and return structured regions with
        bounding boxes and per-word confidence scores."""
        ...

    @property
    @abc.abstractmethod
    def provider_name(self) -> str:
        """Unique identifier for this provider, e.g. 'google_vision'."""
        ...
