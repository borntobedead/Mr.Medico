import re
import os
from typing import Optional, List, Dict, Any

class MedicineFieldValidator:
    """
    Dedicated medical field validation service.
    Enforces the non-negotiable principle: UPLOADED FILE NAME ≠ MEDICINE INFORMATION.
    Rejects technical filenames, device capture tags, timestamps, UUIDs, and placeholders
    while preserving genuine pharmaceutical names that contain numbers (e.g. Dolo 650, Vitamin B12).
    """

    # Technical prefix patterns catching filenames, device tags, timestamps, and placeholders
    TECHNICAL_PREFIX_PATTERNS = [
        re.compile(r'^(?:pasted?|clipboard|screenshot|screen_shot|camera|cam|cropped?|upload(?:ed)?|blob|scan(?:ned)?|img|dsc|dscn|pxl|wp|vid|file|image|photo|temp|captur(?:e|ed))(?:[_\-\s.].*|$)', re.IGNORECASE),
        re.compile(r'^(?:medicine_photo|camera_photo|packaging_photo|captured_image)', re.IGNORECASE),
    ]

    # Web URLs & Data URIs (e.g. copied image address)
    URL_PATTERN = re.compile(r'^(?:https?://|www\.|data:image/|[a-z0-9]+://)', re.IGNORECASE)

    # Valid and invalid provenance sources
    VALID_PROVENANCE_SOURCES = {'ocr', 'vision', 'barcode', 'rules', 'user', 'trusted_database'}
    INVALID_PROVENANCE_SOURCES = {'filename', 'file_metadata', 'upload_id', 'temp_path', 'request_id', 'synthetic', 'url', 'clipboard_url'}

    # File extensions
    FILE_EXTENSION_PATTERN = re.compile(
        r'\.(?:png|jpe?g|webp|gif|bmp|tiff?|pdf|heic|svg)$',
        re.IGNORECASE
    )

    # UUID regex (standard 8-4-4-4-12 hex or raw 32-hex)
    UUID_PATTERN = re.compile(
        r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$|^[0-9a-f]{32}$',
        re.IGNORECASE
    )

    # Pure timestamp or long numeric sequence (10+ digits, e.g. epoch ms 1789662323079)
    LONG_TIMESTAMP_PATTERN = re.compile(r'^\d{10,16}$')

    # Non-medical placeholder terms
    GENERIC_PLACEHOLDERS = {
        'unknown', 'not found', 'not available', 'unavailable', 'n/a', 'na',
        'null', 'none', 'scanned medicine', 'scanned_medicine', 'packaging photo',
        'packaging_photo', 'photo', 'image', 'picture', 'file', 'medicine',
        'unreadable', 'blurred', 'test', 'sample', 'dummy'
    }

    # Known legitimate medicines with numbers that must never be rejected
    KNOWN_NUMBERED_MEDICINES = {
        'dolo 650', 'crocin 500', 'crocin 650', 'vitamin b12', 'vitamin d3',
        'augmentin 625', 'augmentin 625 duo', 'calpol 250', 'calpol 500', 'calpol 650',
        'telma 40', 'telma 80', 'pan 40', 'pan 20', 'glycomet 500', 'glycomet 500 sr',
        'glycomet 850', 'glycomet 1000', 'azithral 500', 'azithral 250',
        'ecosprin 75', 'ecosprin 150', 'atorva 10', 'atorva 20', 'atorva 40',
        'pantocid 40', 'pantocid 20', 'allegra 120', 'allegra 180',
        'paracetamol 500', 'paracetamol 650', 'amoxicillin 250', 'amoxicillin 500'
    }

    @classmethod
    def is_technical_identifier(cls, text: Optional[str]) -> bool:
        """
        Determines whether a string is a technical identifier, filename, UUID,
        timestamp, or non-medical placeholder rather than a valid medical name.
        """
        if not text or not isinstance(text, str):
            return True

        val = text.strip()
        if not val or len(val) < 2:
            return True

        lower_val = val.lower()

        # Check known legitimate numbered medicines whitelist first
        for known in cls.KNOWN_NUMBERED_MEDICINES:
            if known in lower_val:
                return False

        # 0. Reject URLs / Web addresses / Data URIs (e.g. copied image address)
        if cls.URL_PATTERN.search(val) or '://' in val:
            return True

        # 1. Exact placeholder match
        if lower_val in cls.GENERIC_PLACEHOLDERS:
            return True

        # 2. Has file extension (e.g. pasted_1789662323079.png, photo.jpg)
        if cls.FILE_EXTENSION_PATTERN.search(val):
            return True

        # 3. Strip file extension if any and test base name
        base_name, _ = os.path.splitext(val)
        base_lower = base_name.lower().strip()

        if base_lower in cls.GENERIC_PLACEHOLDERS:
            return True

        # 4. Technical prefix patterns (pasted_, IMG_, DSC_, blob_, upload_, etc.)
        for pattern in cls.TECHNICAL_PREFIX_PATTERNS:
            if pattern.search(val) or pattern.search(base_name):
                return True

        # 5. Pure UUID or raw 32-hex
        if cls.UUID_PATTERN.match(val) or cls.UUID_PATTERN.match(base_name):
            return True

        # 6. Long numeric timestamp (e.g. 1789662323079)
        if cls.LONG_TIMESTAMP_PATTERN.match(val) or cls.LONG_TIMESTAMP_PATTERN.match(base_name):
            return True

        parts = re.split(r'[_\-\s]+', base_name)
        # If string is e.g. "pasted 1789662323079"
        if len(parts) == 2 and (parts[0].lower() in ('pasted', 'paste', 'img', 'dsc', 'screenshot', 'blob', 'upload', 'file', 'image', 'photo') or cls.LONG_TIMESTAMP_PATTERN.match(parts[1])):
            if cls.LONG_TIMESTAMP_PATTERN.match(parts[1]):
                return True

        # If a single token is a 10+ digit timestamp and there are no medical words
        for p in parts:
            if cls.LONG_TIMESTAMP_PATTERN.match(p):
                return True

        # 7. Check if entire string is just technical symbols and random hex digits
        if re.match(r'^[0-9a-f]{16,}$', lower_val):
            return True

        return False

    @classmethod
    def validate_medicine_name(cls, name: Optional[str]) -> Optional[str]:
        """
        Validates and sanitizes a candidate medicine name.
        Returns cleaned valid name or None if rejected.
        """
        if not name or not isinstance(name, str):
            return None

        clean = name.strip()
        if cls.is_technical_identifier(clean):
            return None

        # Clean extraneous wrapper punctuation or markdown
        clean = re.sub(r'^[#*_\-\s]+|[#*_\-\s]+$', '', clean).strip()

        # Reject if remaining string is too short or empty
        if len(clean) < 2:
            return None

        return clean

    @classmethod
    def validate_brand_name(cls, brand: Optional[str], generic: Optional[str] = None) -> Optional[str]:
        """
        Validates a candidate brand name.
        Ensures it is not a technical identifier and not identical to generic salt.
        """
        if not brand or not isinstance(brand, str):
            return None

        clean = brand.strip()
        if cls.is_technical_identifier(clean):
            return None

        clean = re.sub(r'^[#*_\-\s]+|[#*_\-\s]+$', '', clean).strip()
        if len(clean) < 2:
            return None

        # If generic is provided, brand must not be identical to generic
        if generic and clean.lower() == generic.strip().lower():
            return None

        return clean

    @classmethod
    def validate_generic_name(cls, generic: Optional[str]) -> Optional[str]:
        """Validates generic salt name."""
        if not generic or not isinstance(generic, str):
            return None

        clean = generic.strip()
        if cls.is_technical_identifier(clean):
            return None

        clean = re.sub(r'^[#*_\-\s]+|[#*_\-\s]+$', '', clean).strip()
        if len(clean) < 2:
            return None

        return clean

    @classmethod
    def validate_batch_number(cls, batch: Optional[str]) -> Optional[str]:
        """
        Validates batch number.
        Rejects filenames or URLs improperly captured as batch numbers.
        """
        if not batch or not isinstance(batch, str):
            return None

        clean = batch.strip()
        if cls.is_technical_identifier(clean):
            return None

        # Rejects if it looks like a filename
        if cls.FILE_EXTENSION_PATTERN.search(clean):
            return None

        # Batch numbers typically contain letters/numbers, 2 to 40 chars
        if len(clean) < 2 or len(clean) > 40:
            return None

        return clean

    @classmethod
    def validate_manufacturer(cls, mfg: Optional[str]) -> Optional[str]:
        """Validates manufacturer / marketer name."""
        if not mfg or not isinstance(mfg, str):
            return None

        clean = mfg.strip()
        if cls.is_technical_identifier(clean):
            return None

        clean = re.sub(r'^[#*_\-\s]+|[#*_\-\s]+$', '', clean).strip()
        if len(clean) < 2:
            return None

        return clean

    @classmethod
    def validate_strength(cls, strength: Optional[str]) -> Optional[str]:
        """Validates dosage strength (e.g. 500 mg, 10 ml, 25 mcg)."""
        if not strength or not isinstance(strength, str):
            return None

        clean = strength.strip()
        if cls.is_technical_identifier(clean):
            return None

        # Must have recognized dosage unit
        if not re.search(r'\b\d+(?:\.\d+)?\s*(?:mg|g|mcg|ml|iu|%|v/v|w/v|w/w)\b', clean, re.IGNORECASE):
            return None

        return clean

    @classmethod
    def sanitize_extraction_dict(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Sanitizes all extracted fields in a dictionary before returning to client or database.
        Replaces any technical identifier or invalid value with None.
        """
        if not isinstance(data, dict):
            return {}

        sanitized = dict(data)

        # Medicine name
        sanitized['name'] = cls.validate_medicine_name(data.get('name') or data.get('medicine_name'))
        sanitized['medicine_name'] = sanitized['name']

        # Brand name
        sanitized['brand_name'] = cls.validate_brand_name(data.get('brand_name'), sanitized.get('generic_name'))
        sanitized['brand'] = sanitized['brand_name']

        # Generic name
        sanitized['generic_name'] = cls.validate_generic_name(data.get('generic_name'))

        # Batch number
        sanitized['batch_number'] = cls.validate_batch_number(data.get('batch_number'))

        # Manufacturer
        sanitized['manufacturer'] = cls.validate_manufacturer(data.get('manufacturer'))
        sanitized['marketed_by'] = cls.validate_manufacturer(data.get('marketed_by'))

        # If brand name was erroneously set to the same as medicine name when medicine name is a generic
        if sanitized['brand_name'] and sanitized['generic_name']:
            if sanitized['brand_name'].lower() == sanitized['generic_name'].lower():
                sanitized['brand_name'] = None
                sanitized['brand'] = None

        return sanitized

    @classmethod
    def assert_medical_field_provenance(cls, field_or_source: Any) -> bool:
        """
        Asserts that the evidence source of a medical field is valid and strictly
        not derived from filename, technical metadata, or upload identifiers.
        Raises ValueError if invalid.
        """
        source = ''
        if hasattr(field_or_source, 'source'):
            source = getattr(field_or_source, 'source') or ''
        elif isinstance(field_or_source, dict):
            source = field_or_source.get('source') or ''
        elif isinstance(field_or_source, str):
            source = field_or_source
        else:
            source = str(field_or_source or '')

        src_lower = source.strip().lower()
        if not src_lower:
            return True

        if src_lower in cls.INVALID_PROVENANCE_SOURCES or any(bad in src_lower for bad in cls.INVALID_PROVENANCE_SOURCES):
            raise ValueError(
                f"Invalid medical field provenance: '{source}'. "
                "Uploaded filenames, URLs, and file metadata must NEVER be used as medical evidence."
            )

        if not any(good in src_lower for good in cls.VALID_PROVENANCE_SOURCES):
            raise ValueError(
                f"Unrecognized medical field provenance: '{source}'. "
                f"Must be one of {sorted(cls.VALID_PROVENANCE_SOURCES)}."
            )

        return True

    @classmethod
    def sanitize_medicine_extraction_result(cls, result: Any) -> Any:
        """
        Sanitizes all FieldEvidence objects inside a MedicineExtractionResult.
        If any field has an invalid value (technical identifier) or invalid provenance:
        - value is set to None
        - status is set to 'NOT_READABLE'
        - reason is set to 'Rejected technical identifier or invalid provenance'
        - confidence is set to 0.0
        - if medicine_name or brand_name, added to fields_needing_review
        """
        if not result or not hasattr(result, 'all_field_evidences'):
            return result

        for ev in result.all_field_evidences():
            if not ev:
                continue

            is_invalid = False
            rejection_reason = ''

            # Check provenance
            try:
                cls.assert_medical_field_provenance(ev)
            except ValueError as e:
                is_invalid = True
                rejection_reason = str(e)

            # Check value
            if not is_invalid and ev.value:
                if cls.is_technical_identifier(str(ev.value)):
                    is_invalid = True
                    rejection_reason = f"Rejected technical identifier: '{ev.value}'"

            if is_invalid:
                ev.value = None
                ev.status = 'NOT_READABLE'
                ev.reason = rejection_reason or 'Rejected technical identifier or invalid provenance'
                ev.confidence = 0.0

                if ev.field_name in ('medicine_name', 'brand_name', 'name'):
                    if hasattr(result, 'fields_needing_review') and ev.field_name not in result.fields_needing_review:
                        result.fields_needing_review.append(ev.field_name)

        return result

