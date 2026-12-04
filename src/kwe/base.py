"""Base interface for Keyword Extraction (KWE) engines."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod

from src.schemas import KeywordItem, KWEResult
from src.stopwords_vi import normalize_whitespace


class BaseKWE(ABC):
    name: str = "base"
    label: str = "Base KWE"
    category: str = ""

    @abstractmethod
    def _extract_impl(self, text: str, top_k: int = 5) -> list[KeywordItem]:
        """Return list of KeywordItem sorted descending by score (higher = better)."""

    def extract(self, text: str, top_k: int = 5) -> KWEResult:
        clean = normalize_whitespace(text)
        if not clean:
            return KWEResult(engine=self.name, keywords=[], query="", latency_ms=0.0)

        t0 = time.perf_counter()
        try:
            items = self._extract_impl(clean, top_k=top_k)
            latency_ms = (time.perf_counter() - t0) * 1000.0
            # Build default query from top 3 unique phrases
            query = _join_top_phrases([k.phrase for k in items[:3]])
            return KWEResult(
                engine=self.name,
                keywords=items[:top_k],
                query=query,
                latency_ms=latency_ms,
            )
        except Exception as exc:
            latency_ms = (time.perf_counter() - t0) * 1000.0
            return KWEResult(
                engine=self.name,
                keywords=[],
                query="",
                latency_ms=latency_ms,
                error=str(exc),
            )


def _join_top_phrases(phrases: list[str], max_words: int = 12) -> str:
    seen: set[str] = set()
    out: list[str] = []
    for p in phrases:
        for w in normalize_whitespace(p).split():
            key = w.lower().strip(".,;:!?\"'()[]{}")
            if key and key not in seen:
                seen.add(key)
                out.append(w.strip(".,;:!?\"'()[]{}"))
                if len(out) >= max_words:
                    return " ".join(out)
    return " ".join(out)
