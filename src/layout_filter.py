"""Layout-aware filtering (bounding-box font size ranking + noise stoplist)
and weighted re-ranking for book cover OCR -> KWE.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.schemas import KeywordItem, TextBlock
from src.stopwords_vi import is_noise_line, normalize_whitespace, strip_accents


@dataclass
class LayoutFilterConfig:
    """Configurable parameters for book-cover layout filtering."""

    enabled: bool = True
    # Keep blocks whose height >= min_relative_height * max_block_height
    min_relative_height: float = 0.35
    # Maximum number of size-ranked blocks to keep (captures multi-line titles + large author names)
    max_blocks: int = 5
    # Merge adjacent lines of similar height (e.g., 3-line book titles like CHIEN THANG / CON QUY / TRONG BAN)
    merge_multiline_titles: bool = True
    # Remove publisher/translator/blurb noise using stoplist
    use_stoplist: bool = True
    # Minimum OCR confidence (0..1)
    min_confidence: float = 0.25
    # Weight for layout font-size score vs KWE semantic/statistical score during re-ranking
    layout_weight: float = 0.55
    kwe_weight: float = 0.45


def _merge_horizontal_lines(blocks: list[TextBlock]) -> list[TextBlock]:
    """Merge boxes that sit on the same visual horizontal line into single line blocks."""
    if len(blocks) <= 1:
        return list(blocks)

    by_y = sorted(blocks, key=lambda b: (b.center_y, b.bbox[0]))
    rows: list[list[TextBlock]] = []
    for blk in by_y:
        placed = False
        for row in rows:
            avg_cy = sum(b.center_y for b in row) / len(row)
            avg_h = max(sum(b.height for b in row) / len(row), 10.0)
            if abs(blk.center_y - avg_cy) <= 0.55 * max(avg_h, blk.height):
                row.append(blk)
                placed = True
                break
        if not placed:
            rows.append([blk])

    rows.sort(key=lambda r: sum(b.center_y for b in r) / len(r))
    merged_rows: list[TextBlock] = []
    for row in rows:
        row.sort(key=lambda b: b.bbox[0])
        x1 = min(b.bbox[0] for b in row)
        y1 = min(b.bbox[1] for b in row)
        x2 = max(b.bbox[2] for b in row)
        y2 = max(b.bbox[3] for b in row)
        avg_conf = sum(b.confidence for b in row) / len(row)
        merged_rows.append(
            TextBlock(
                text=normalize_whitespace(" ".join(b.text for b in row)),
                confidence=round(avg_conf, 4),
                bbox=[x1, y1, x2, y2],
                polygon=row[0].polygon,
            )
        )
    return merged_rows


def _merge_multiline_blocks(blocks: list[TextBlock]) -> list[TextBlock]:
    """Group vertically adjacent lines of similar font height into cohesive title/author blocks."""
    if len(blocks) <= 1:
        return list(blocks)

    line_blocks = [(b, max(b.height, 1.0)) for b in sorted(blocks, key=lambda b: (b.bbox[1], b.bbox[0]))]
    merged: list[tuple[TextBlock, float]] = [line_blocks[0]]
    for blk, h_curr in line_blocks[1:]:
        prev, h_prev = merged[-1]
        height_ratio = min(h_prev, h_curr) / max(h_prev, h_curr, 1.0)
        vertical_gap = blk.bbox[1] - prev.bbox[3]
        horizontal_overlap = min(prev.bbox[2], blk.bbox[2]) - max(prev.bbox[0], blk.bbox[0])
        min_width = min(prev.width, blk.width)

        if (
            height_ratio >= 0.65
            and -0.4 * h_curr <= vertical_gap <= 1.2 * h_curr
            and (horizontal_overlap > 0 or abs(prev.center_x - blk.center_x) < 0.7 * max(min_width, h_curr * 3))
        ):
            new_bbox = [
                min(prev.bbox[0], blk.bbox[0]),
                min(prev.bbox[1], blk.bbox[1]),
                max(prev.bbox[2], blk.bbox[2]),
                max(prev.bbox[3], blk.bbox[3]),
            ]
            merged[-1] = (
                TextBlock(
                    text=normalize_whitespace(f"{prev.text} {blk.text}"),
                    confidence=round((prev.confidence + blk.confidence) / 2.0, 4),
                    bbox=new_bbox,
                    polygon=prev.polygon or blk.polygon,
                ),
                max(h_prev, h_curr),
            )
        else:
            merged.append((blk, h_curr))

    return [b for b, _ in merged]


def filter_blocks_by_layout(
    blocks: list[TextBlock],
    config: LayoutFilterConfig | None = None,
) -> tuple[list[TextBlock], list[dict]]:
    """Filter OCR blocks by noise stoplist and bounding-box font height.

    Returns:
        (kept_blocks_in_reading_order, diagnostics)
    """
    cfg = config or LayoutFilterConfig()
    if not blocks:
        return [], []

    # Merge words on the same horizontal visual line first (fixes word-level splits like 'CON' + 'QUỶ')
    has_bbox_raw = any(b.height > 0 for b in blocks)
    working_blocks = _merge_horizontal_lines(blocks) if has_bbox_raw else list(blocks)

    diagnostics: list[dict] = []
    valid: list[TextBlock] = []

    for blk in working_blocks:
        text = normalize_whitespace(blk.text)
        if not text:
            continue
        if blk.confidence < cfg.min_confidence:
            diagnostics.append({"text": text, "kept": False, "reason": f"low_conf:{blk.confidence:.2f}", "height": round(blk.height, 1)})
            continue
        if cfg.use_stoplist:
            noisy, reason = is_noise_line(text)
            if noisy:
                diagnostics.append({"text": text, "kept": False, "reason": reason, "height": round(blk.height, 1)})
                continue
        valid.append(TextBlock(text=text, confidence=blk.confidence, bbox=blk.bbox, polygon=blk.polygon))

    if not valid:
        # Fallback: if stoplist filtered everything, keep original non-empty blocks
        valid = [b for b in blocks if normalize_whitespace(b.text)]

    if not cfg.enabled:
        for b in valid:
            diagnostics.append({"text": b.text, "kept": True, "reason": "layout_filter_off", "height": round(b.height, 1)})
        return valid, diagnostics

    # Rank BEFORE merging so multi-line blocks don't artificially inflate single-line height
    has_bbox = any(b.height > 0 for b in valid)
    if not has_bbox:
        # Engine returned no bounding boxes — keep stoplist-cleaned blocks as-is
        for b in valid:
            diagnostics.append({"text": b.text, "kept": True, "reason": "no_bbox_available", "height": 0.0})
        return valid, diagnostics

    max_height = max(b.height for b in valid)
    threshold = max_height * cfg.min_relative_height

    # Sort by height descending (tie-break by area descending)
    ranked = sorted(valid, key=lambda b: (b.height, b.area), reverse=True)

    selected: list[TextBlock] = []
    for idx, blk in enumerate(ranked):
        if blk.height >= threshold and len(selected) < cfg.max_blocks:
            selected.append(blk)
            diagnostics.append({
                "text": blk.text,
                "kept": True,
                "reason": f"size_rank_{idx + 1} ({blk.height / max_height:.0%} of max)",
                "height": round(blk.height, 1),
            })
        else:
            diagnostics.append({
                "text": blk.text,
                "kept": False,
                "reason": f"small_font ({blk.height / max_height:.0%} of max)",
                "height": round(blk.height, 1),
            })

    # Always keep at least top 2 largest blocks if available (covers Title + Author)
    if len(selected) < min(2, len(ranked)):
        selected = ranked[: min(2, len(ranked))]

    # Merge multi-line title blocks if enabled, then restore natural top-to-bottom reading order
    if cfg.merge_multiline_titles:
        selected = _merge_multiline_blocks(selected)
    else:
        selected = sorted(selected, key=lambda b: (b.bbox[1], b.bbox[0]))

    return selected, diagnostics


def rerank_keywords_with_layout(
    keywords: list[KeywordItem],
    filtered_blocks: list[TextBlock],
    config: LayoutFilterConfig | None = None,
    top_n: int = 3,
) -> tuple[list[KeywordItem], str]:
    """Combine KWE scores with bounding-box prominence to construct a clean search query."""
    cfg = config or LayoutFilterConfig()

    if not cfg.enabled or not filtered_blocks:
        top_kws = keywords[:top_n]
        query = _deduplicate_query_phrases([k.phrase for k in top_kws])
        return top_kws, query

    max_h = max((b.height for b in filtered_blocks), default=1.0) or 1.0
    block_norm_texts = [(strip_accents(b.text), b.height / max_h, b.text) for b in filtered_blocks]

    # Normalize KWE scores to [0, 1]
    if keywords:
        scores = [k.score for k in keywords]
        s_min, s_max = min(scores), max(scores)
        denom = (s_max - s_min) if (s_max - s_min) > 1e-9 else 1.0
    else:
        s_min, denom = 0.0, 1.0

    combined: list[KeywordItem] = []
    seen_ascii: set[str] = set()

    for kw in keywords:
        kw_clean = normalize_whitespace(kw.phrase)
        kw_ascii = strip_accents(kw_clean)
        if not kw_ascii or kw_ascii in seen_ascii:
            continue
        seen_ascii.add(kw_ascii)

        kwe_norm = (kw.score - s_min) / denom if len(keywords) > 1 else 1.0

        # Check overlap with prominent layout blocks
        layout_score = 0.0
        for b_ascii, rel_h, _ in block_norm_texts:
            if kw_ascii in b_ascii or b_ascii in kw_ascii:
                layout_score = max(layout_score, rel_h)
            else:
                kw_toks = set(kw_ascii.split())
                b_toks = set(b_ascii.split())
                if kw_toks and b_toks:
                    overlap = len(kw_toks & b_toks) / len(kw_toks)
                    layout_score = max(layout_score, overlap * rel_h)

        final_score = cfg.kwe_weight * kwe_norm + cfg.layout_weight * layout_score
        combined.append(KeywordItem(phrase=kw_clean, score=round(final_score, 4), source=f"{kw.source}+layout"))

    # If KWE missed the single largest block (common when title is 2-3 words), inject top layout blocks
    top_layout_blocks = sorted(filtered_blocks, key=lambda b: b.height, reverse=True)[:2]
    for b in top_layout_blocks:
        b_ascii = strip_accents(b.text)
        already_covered = any(
            (b_ascii in strip_accents(k.phrase) or strip_accents(k.phrase) in b_ascii)
            for k in combined[:top_n]
        )
        if not already_covered and b_ascii:
            combined.append(
                KeywordItem(
                    phrase=normalize_whitespace(b.text),
                    score=round(cfg.layout_weight * (b.height / max_h), 4),
                    source="layout_prominence",
                )
            )

    combined.sort(key=lambda k: k.score, reverse=True)
    top_items = combined[:top_n]
    query = _deduplicate_query_phrases([k.phrase for k in top_items])
    return top_items, query


def _deduplicate_query_phrases(phrases: list[str], max_words: int = 12) -> str:
    """Merge phrases into a concise deduplicated Google Books search query."""
    kept_words: list[str] = []
    seen_norm: set[str] = set()

    for phrase in phrases:
        for word in normalize_whitespace(phrase).split():
            norm = strip_accents(word).strip(".,;:!?\"'()[]{}-–—")
            if not norm or norm in seen_norm:
                continue
            seen_norm.add(norm)
            kept_words.append(word.strip(".,;:!?\"'()[]{}"))
            if len(kept_words) >= max_words:
                return " ".join(kept_words)

    return " ".join(kept_words)
