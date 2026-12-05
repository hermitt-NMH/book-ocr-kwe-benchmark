"""Standalone KWE Evaluation (Human Ground Truth vs AI KWE) for Chapter 2 (NOTE A & NOTE C).

Evaluates all 5 KWE engines (rake, yake, textrank, keybert, ner) INDEPENDENTLY of OCR noise
on the 30 clean human-transcribed cover texts (gold_full_text), comparing AI outputs against
the Human Reference Keyword List (gold_keywords) using 4 Human-vs-AI metrics:
  1. Token-level Precision, Recall, F1 (accent-insensitive & accented)
  2. Jaccard Token Overlap |AI ∩ Human| / |AI ∪ Human|
  3. Fuzzy Phrase Recall (fraction of human phrases matched with similarity >= 0.75)
  4. End-to-End Google Books Top-1 / Top-3 Accuracy from KWE query alone

Evaluates two input regimes:
  - clean_raw: full cover text as printed on cover (including publisher/blurb noise)
  - clean_stoplist: cover text after domain stoplist removal (without bounding-box size info)
"""

from __future__ import annotations

import json
import sys
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from src.kwe import DEFAULT_KWE_ENGINES, get_kwe_engine
from src.metrics import _clean_for_metric, compute_kwe_metrics, compute_search_accuracy
from src.search_books import GoogleBooksSearcher
from src.stopwords_vi import is_noise_line


def compute_human_vs_ai_kwe_metrics(
    human_phrases: list[str],
    ai_phrases: list[str],
    ai_query: str,
) -> dict[str, float]:
    """Compute multi-perspective Human-vs-AI KWE metrics (NOTE C)."""
    # 1. Token-level Precision, Recall, F1 (both accent-insensitive and exact Vietnamese accents)
    tok_no_acc = compute_kwe_metrics(human_phrases, ai_query, ignore_accents=True)
    tok_exact = compute_kwe_metrics(human_phrases, ai_query, ignore_accents=False)

    # 2. Jaccard similarity on normalized tokens
    h_toks = set(_clean_for_metric(" ".join(human_phrases), ignore_accents=True).split())
    a_toks = set(_clean_for_metric(ai_query, ignore_accents=True).split())
    union = h_toks | a_toks
    jaccard = (len(h_toks & a_toks) / len(union)) if union else 1.0

    # 3. Fuzzy Phrase Recall (each human target phrase e.g. Title, Author matched in AI output >= 0.75)
    ai_candidates = [p for p in ai_phrases if p.strip()]
    if ai_query.strip():
        ai_candidates.append(ai_query)
    matched_human = 0
    for hp in human_phrases:
        hp_c = _clean_for_metric(hp, ignore_accents=True)
        if not hp_c:
            continue
        best_sim = 0.0
        for ap in ai_candidates:
            ap_c = _clean_for_metric(ap, ignore_accents=True)
            if not ap_c:
                continue
            if hp_c in ap_c:
                best_sim = 1.0
                break
            sim = SequenceMatcher(None, hp_c, ap_c).ratio()
            # Also check token containment coverage for multi-word titles inside combined query
            hp_set = set(hp_c.split())
            ap_set = set(ap_c.split())
            cov = len(hp_set & ap_set) / max(len(hp_set), 1)
            best_sim = max(best_sim, sim, cov * 0.95)
        if best_sim >= 0.75:
            matched_human += 1
    phrase_recall = matched_human / max(len(human_phrases), 1)

    return {
        "precision": tok_no_acc["precision"],
        "recall": tok_no_acc["recall"],
        "f1": tok_no_acc["f1"],
        "f1_exact_accent": tok_exact["f1"],
        "jaccard": round(jaccard, 4),
        "fuzzy_phrase_recall": round(phrase_recall, 4),
    }


def main() -> None:
    gt_df = pd.read_csv(ROOT / "data" / "ground_truth.csv", dtype=str).fillna("")
    searcher = GoogleBooksSearcher(cache_path=ROOT / "cache" / "google_books_cache.json", provider="google")
    res_dir = ROOT / "results"
    res_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict] = []
    print(f"=== ĐÁNH GIÁ ĐỘC LẬP 5 KWE (CON NGƯỜI vs AI) TRÊN {len(gt_df)} BÌA SÁCH CHUẨN ===", flush=True)

    for kwe_name in DEFAULT_KWE_ENGINES:
        engine = get_kwe_engine(kwe_name)
        print(f"-> KWE: {engine.label}", flush=True)
        for _, r in gt_df.iterrows():
            human_kws = [k.strip() for k in r["gold_keywords"].split(";") if k.strip()]
            full_text = r["gold_full_text"].strip()

            kwe_res = engine.extract(full_text, top_k=5)
            ai_phrases = [k.phrase for k in kwe_res.keywords]
            ai_query = kwe_res.query

            m = compute_human_vs_ai_kwe_metrics(human_kws, ai_phrases, ai_query)
            books, _, err = searcher.search(ai_query, max_results=3) if ai_query else ([], 0.0, "empty")
            s_acc = compute_search_accuracy(
                books,
                gold_title=r["gold_title"],
                gold_author=r["gold_author"],
                gold_isbn=r["gold_isbn"],
            )

            rows.append({
                "image_file": r["image_file"],
                "gold_title": r["gold_title"],
                "gold_author": r["gold_author"],
                "human_keywords": "; ".join(human_kws),
                "kwe_engine": kwe_name,
                "kwe_label": engine.label,
                "kwe_category": engine.category,
                "ai_keywords": " | ".join(ai_phrases[:5]),
                "ai_query": ai_query,
                "precision": m["precision"],
                "recall": m["recall"],
                "f1": m["f1"],
                "f1_exact_accent": m["f1_exact_accent"],
                "jaccard": m["jaccard"],
                "fuzzy_phrase_recall": m["fuzzy_phrase_recall"],
                "top1": s_acc["top1"],
                "top3": s_acc["top3"],
                "top1_predicted": books[0].title if books else "",
                "latency_ms": round(kwe_res.latency_ms, 2),
                "error": kwe_res.error or err or "",
            })

    detail_df = pd.DataFrame(rows)
    summary_df = (
        detail_df.groupby(["kwe_engine", "kwe_label", "kwe_category"], as_index=False)
        .agg(
            avg_precision=("precision", "mean"),
            avg_recall=("recall", "mean"),
            avg_f1=("f1", "mean"),
            avg_f1_exact=("f1_exact_accent", "mean"),
            avg_jaccard=("jaccard", "mean"),
            avg_phrase_recall=("fuzzy_phrase_recall", "mean"),
            top1_acc=("top1", "mean"),
            top3_acc=("top3", "mean"),
            avg_latency_ms=("latency_ms", "mean"),
        )
        .sort_values(["avg_f1", "top1_acc"], ascending=[False, False])
    )

    detail_df.to_csv(res_dir / "kwe_standalone_per_image.csv", index=False, encoding="utf-8-sig")
    summary_df.to_csv(res_dir / "kwe_standalone_summary.csv", index=False, encoding="utf-8-sig")

    print("\n=== TỔNG HỢP 5 CÔNG CỤ KWE ĐỘC LẬP (SO VỚI NHÃN CON NGƯỜI) ===")
    print(
        summary_df[
            ["kwe_engine", "kwe_category", "avg_precision", "avg_recall", "avg_f1", "avg_jaccard", "avg_phrase_recall", "top1_acc", "top3_acc", "avg_latency_ms"]
        ]
        .round(3)
        .to_string(index=False)
    )

    # Print concrete example on book #07 (Đời Ngắn Đừng Ngủ Dài — has 3 distractor book titles!)
    print("\n=== VÍ DỤ MINH HỌA TRÊN BÌA #07 (Đời Ngắn Đừng Ngủ Dài — có 3 tên sách nhiễu) ===")
    ex = detail_df[detail_df["image_file"] == "07_doi_ngan_dung_ngu_dai.jpg"]
    for _, er in ex.iterrows():
        print(f"  {er['kwe_engine']:10s} | F1={er['f1']:.2f} | Top1={er['top1']} | Query: {er['ai_query']} -> Got: {er['top1_predicted']}")


if __name__ == "__main__":
    main()
