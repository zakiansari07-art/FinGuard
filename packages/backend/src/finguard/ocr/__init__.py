"""Document OCR providers and normalization."""

from finguard.ocr.provider import (
    MockTextractAdapter,
    OCRProvider,
    OCRResult,
    OCRSpaceAdapter,
    TextractAdapter,
)

__all__ = ["MockTextractAdapter", "OCRProvider", "OCRResult", "OCRSpaceAdapter", "TextractAdapter"]
