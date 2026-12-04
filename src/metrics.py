"""Evaluation metrics for OCR (CER/WER), KWE (Precision/Recall/F1),
and End-to-End Book Search (Top-1 / Top-3 accuracy).
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from src.schemas import BookCandidate
from src.stopwords_vi import normalize_whitespace, strip_accents


def _clean_for_metric(text: str, ignore_accents: bool = False) -> str:
    t = text.lower()
    if ignore_accents:
        t = strip_accents(t)
    t = re.sub(r"[^\w\s]", " ", t, flags=re.UNICODE)
    return normalize_whitespace(t)


def compute_ocr_metrics(reference: str, hypothesis: str) -> dict[str, float]:
    """Compute CER and WER (both accented and accent-insensitive)."""
    from jiwer import cer, wer

    ref = _clean_for_metric(reference, ignore_accents=False)
    hyp = _clean_for_metric(hypothesis, ignore_accents=False)

    ref_no_acc = _clean_for_metric(reference, ignore_accents=True)
    hyp_no_acc = _clean_for_metric(hypothesis, ignore_accents=True)

    if not ref:
        return {
            "cer": 0.0 if not hyp else 1.0,
            "wer": 0.0 if not hyp else 1.0,
            "cer_no_accent": 0.0 if not hyp_no_acc else 1.0,
            "wer_no_accent": 0.0 if not hyp_no_acc else 1.0,
        }

    return {
        "cer": round(min(float(cer(ref, hyp)), 2.0), 4),
        "wer": round(min(float(wer(ref, hyp)), 2.0), 4),
        "cer_no_accent": round(min(float(cer(ref_no_acc, hyp_no_acc)), 2.0), 4),
        "wer_no_accent": round(min(float(wer(ref_no_acc, hyp_no_acc)), 2.0), 4),
    }


def compute_kwe_metrics(
    gold_keywords: list[str],
    predicted_query_or_keywords: list[str] | str,
    ignore_accents: bool = True,
) -> dict[str, float]:
    """Compute token-level Precision, Recall, and F1 between gold keywords (title + author)
    and predicted keywords/query.

    Using token-level F1 avoids penalizing minor phrase splitting differences
    (e.g., ['Nhà Giả Kim', 'Paulo Coelho'] vs ['Nhà Giả Kim Paulo Coelho']).
    """
    gold_text = " ".join(gold_keywords) if isinstance(gold_keywords, list) else str(gold_keywords)
    pred_text = (
        " ".join(predicted_query_or_keywords)
        if isinstance(predicted_query_or_keywords, list)
        else str(predicted_query_or_keywords)
    )

    gold_tokens = set(_clean_for_metric(gold_text, ignore_accents=ignore_accents).split())
    pred_tokens = set(_clean_for_metric(pred_text, ignore_accents=ignore_accents).split())

    if not gold_tokens and not pred_tokens:
        return {"precision": 1.0, "recall": 1.0, "f1": 1.0}
    if not pred_tokens or not gold_tokens:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0}

    tp = len(gold_tokens & pred_tokens)
    precision = tp / len(pred_tokens)
    recall = tp / len(gold_tokens)
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }


def _normalize_isbn(isbn: str) -> str:
    return re.sub(r"[^0-9xX]", "", str(isbn or "")).upper()


def _string_similarity(a: str, b: str) -> float:
    a_c = _clean_for_metric(a, ignore_accents=True)
    b_c = _clean_for_metric(b, ignore_accents=True)
    if not a_c or not b_c:
        return 0.0
    if a_c in b_c or b_c in a_c:
        return 1.0
    return SequenceMatcher(None, a_c, b_c).ratio()


def is_book_match(
    candidate: BookCandidate,
    gold_title: str,
    gold_author: str = "",
    gold_isbn: str = "",
) -> bool:
    """Check whether a Google Books result matches the ground-truth book."""
    g_isbn = _normalize_isbn(gold_isbn)
    if g_isbn:
        if g_isbn in {_normalize_isbn(candidate.isbn_13), _normalize_isbn(candidate.isbn_10)}:
            return True

    title_sim = _string_similarity(candidate.title, gold_title)
    if title_sim >= 0.78:
        if not gold_author:
            return True
        cand_authors = " ".join(candidate.authors)
        if not cand_authors:
            return title_sim >= 0.85
        author_sim = _string_similarity(cand_authors, gold_author)
        # Match if title is very close OR both title & author match reasonably
        return title_sim >= 0.88 or author_sim >= 0.55

    return False


def compute_search_accuracy(
    candidates: list[BookCandidate],
    gold_title: str,
    gold_author: str = "",
    gold_isbn: str = "",
) -> dict[str, int]:
    """Compute Top-1 and Top-3 hit (0 or 1) plus rank of first match."""
    matched_rank = 0
    for idx, book in enumerate(candidates[:3], start=1):
        if is_book_match(book, gold_title=gold_title, gold_author=gold_author, gold_isbn=gold_isbn):
            matched_rank = idx
            break

    return {
        "top1": 1 if matched_rank == 1 else 0,
        "top3": 1 if 1 <= matched_rank <= 3 else 0,
        "matched_rank": matched_rank,
    }
