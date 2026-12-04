"""Core data schemas shared across OCR, KWE, layout filtering, and search."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class TextBlock:
    """A detected text line/block with its bounding box."""

    text: str
    confidence: float
    # Axis-aligned bounding box [x1, y1, x2, y2] in pixels
    bbox: list[float]
    # Optional 4-point polygon [[x, y], ...]
    polygon: list[list[float]] = field(default_factory=list)

    @property
    def width(self) -> float:
        return max(0.0, float(self.bbox[2]) - float(self.bbox[0]))

    @property
    def height(self) -> float:
        return max(0.0, float(self.bbox[3]) - float(self.bbox[1]))

    @property
    def area(self) -> float:
        return self.width * self.height

    @property
    def center_y(self) -> float:
        return (float(self.bbox[1]) + float(self.bbox[3])) / 2.0

    @property
    def center_x(self) -> float:
        return (float(self.bbox[0]) + float(self.bbox[2])) / 2.0

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["width"] = round(self.width, 1)
        d["height"] = round(self.height, 1)
        d["area"] = round(self.area, 1)
        return d


@dataclass
class OCRResult:
    """Standardized output of any OCR engine."""

    engine: str
    image_path: str
    blocks: list[TextBlock] = field(default_factory=list)
    full_text: str = ""
    image_width: int = 0
    image_height: int = 0
    latency_ms: float = 0.0
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "engine": self.engine,
            "image_path": self.image_path,
            "full_text": self.full_text,
            "image_width": self.image_width,
            "image_height": self.image_height,
            "latency_ms": round(self.latency_ms, 2),
            "error": self.error,
            "blocks": [b.to_dict() for b in self.blocks],
        }


@dataclass
class KeywordItem:
    """Single extracted keyword/keyphrase with score."""

    phrase: str
    score: float
    source: str = ""


@dataclass
class KWEResult:
    """Standardized output of any KWE engine."""

    engine: str
    keywords: list[KeywordItem] = field(default_factory=list)
    query: str = ""
    latency_ms: float = 0.0
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "engine": self.engine,
            "keywords": [asdict(k) for k in self.keywords],
            "query": self.query,
            "latency_ms": round(self.latency_ms, 2),
            "error": self.error,
        }


@dataclass
class BookCandidate:
    """Single book returned by Google Books API."""

    title: str
    authors: list[str] = field(default_factory=list)
    publisher: str = ""
    published_date: str = ""
    isbn_13: str = ""
    isbn_10: str = ""
    thumbnail: str = ""
    info_link: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PipelineResult:
    """Full end-to-end execution result for 1 image x 1 OCR x 1 KWE."""

    image_path: str
    ocr_engine: str
    kwe_engine: str
    use_layout_filter: bool
    ocr_result: OCRResult
    filtered_blocks: list[TextBlock]
    filtered_text: str
    kwe_result: KWEResult
    final_query: str
    books: list[BookCandidate] = field(default_factory=list)
    search_latency_ms: float = 0.0
    search_error: str | None = None
