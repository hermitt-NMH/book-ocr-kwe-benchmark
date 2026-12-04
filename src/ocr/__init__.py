"""OCR package exports."""

from src.ocr.base import BaseOCR
from src.ocr.engines import ALL_OCR_ENGINES, DEFAULT_OCR_ENGINES, get_ocr_engine

__all__ = ["BaseOCR", "ALL_OCR_ENGINES", "DEFAULT_OCR_ENGINES", "get_ocr_engine"]
