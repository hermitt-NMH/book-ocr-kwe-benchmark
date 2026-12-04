"""Base interface and shared image helpers for OCR engines."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from pathlib import Path

from PIL import Image, ImageOps

from src.schemas import OCRResult, TextBlock
from src.stopwords_vi import normalize_whitespace


def load_rgb_image(image_path: str | Path) -> Image.Image:
    """Load an image respecting EXIF orientation and convert to RGB."""
    img = Image.open(image_path)
    img = ImageOps.exif_transpose(img)
    return img.convert("RGB")


def polygon_to_bbox(poly: list[list[float]]) -> list[float]:
    xs = [float(p[0]) for p in poly]
    ys = [float(p[1]) for p in poly]
    return [min(xs), min(ys), max(xs), max(ys)]


def sort_blocks_reading_order(blocks: list[TextBlock]) -> list[TextBlock]:
    """Sort blocks into visual reading order (group same-line boxes by vertical center, then left-to-right)."""
    if len(blocks) <= 1:
        return list(blocks)

    by_y = sorted(blocks, key=lambda b: (b.center_y, b.bbox[0]))
    rows: list[list[TextBlock]] = []

    for blk in by_y:
        placed = False
        for row in rows:
            # Compare against the row's average center_y and average height
            avg_cy = sum(b.center_y for b in row) / len(row)
            avg_h = max(sum(b.height for b in row) / len(row), 10.0)
            if abs(blk.center_y - avg_cy) <= 0.55 * max(avg_h, blk.height):
                row.append(blk)
                placed = True
                break
        if not placed:
            rows.append([blk])

    rows.sort(key=lambda r: sum(b.center_y for b in r) / len(r))
    ordered: list[TextBlock] = []
    for row in rows:
        row.sort(key=lambda b: b.bbox[0])
        ordered.extend(row)
    return ordered


class BaseOCR(ABC):
    name: str = "base"
    label: str = "Base OCR"
    engine_type: str = "Local"

    @abstractmethod
    def _recognize_impl(self, image_path: str) -> tuple[list[TextBlock], int, int]:
        """Return (blocks, image_width, image_height)."""

    def recognize(self, image_path: str | Path) -> OCRResult:
        path_str = str(Path(image_path).resolve())
        t0 = time.perf_counter()
        try:
            blocks, w, h = self._recognize_impl(path_str)
            blocks = [b for b in blocks if normalize_whitespace(b.text)]
            blocks = sort_blocks_reading_order(blocks)
            full_text = "\n".join(normalize_whitespace(b.text) for b in blocks)
            latency_ms = (time.perf_counter() - t0) * 1000.0
            return OCRResult(
                engine=self.name,
                image_path=path_str,
                blocks=blocks,
                full_text=full_text,
                image_width=w,
                image_height=h,
                latency_ms=latency_ms,
            )
        except Exception as exc:
            latency_ms = (time.perf_counter() - t0) * 1000.0
            return OCRResult(
                engine=self.name,
                image_path=path_str,
                blocks=[],
                full_text="",
                latency_ms=latency_ms,
                error=str(exc),
            )
