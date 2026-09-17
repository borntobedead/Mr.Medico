"""OCR provider factory — resolves the configured provider by name."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from services.ocr.base import OCRProvider


def get_ocr_provider(provider_name: str = 'google', **kwargs) -> 'OCRProvider':
    """Return an instantiated OCR provider.

    Args:
        provider_name: One of ``'google'``, ``'gemini'``, ``'paddle'``.
        **kwargs: Forwarded to the provider constructor (e.g. ``api_key``).

    Raises:
        ValueError: If the provider name is unrecognised.
    """
    provider_name = (provider_name or 'google').strip().lower()

    if provider_name == 'google':
        from services.ocr.google_vision import GoogleVisionOCR
        return GoogleVisionOCR(**kwargs)

    if provider_name == 'gemini':
        from services.ocr.gemini_ocr import GeminiOCR
        return GeminiOCR(**kwargs)

    if provider_name == 'paddle':
        from services.ocr.paddle_ocr import PaddleOCRProvider
        return PaddleOCRProvider(**kwargs)

    raise ValueError(
        f"Unknown OCR provider '{provider_name}'. "
        f"Supported: google, gemini, paddle"
    )
