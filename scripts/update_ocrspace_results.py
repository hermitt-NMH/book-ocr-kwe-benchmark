"""Re-run ONLY ocrspace on the 30-cover dataset using the personal OCRSPACE_API_KEY
from .env, then merge cleanly into existing results/ CSV, JSON, and report_tables.md
without re-running the other 4 OCR engines.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from run_benchmark import _build_markdown_report, load_ground_truth
from src.kwe import DEFAULT_KWE_ENGINES
from src.layout_filter import LayoutFilterConfig
from src.metrics import compute_kwe_metrics, compute_ocr_metrics, compute_search_accuracy
from src.ocr import get_ocr_engine
from src.pipeline import run_pipeline
from src.search_books import GoogleBooksSearcher


def main() -> None:
    api_key = os.getenv("OCRSPACE_API_KEY", "").strip()
    if not api_key or api_key.lower() == "helloworld":
        raise RuntimeError("OCRSPACE_API_KEY chưa được thiết lập trong .env (hoặc vẫn là key demo).")
    print("OCRSPACE_API_KEY loaded cleanly (key hidden).", flush=True)

    res_dir = ROOT / "results"
    dataset = load_ground_truth(ROOT / "data" / "ground_truth.csv", ROOT / "data" / "images")
    ocr_engine = get_ocr_engine("ocrspace")
    searcher = GoogleBooksSearcher(cache_path=ROOT / "cache" / "google_books_cache.json", provider="google")

    # 1. Run OCR.space on all 30 images politely
    ocr_cache = {}
    new_ocr_rows: list[dict] = []
    print(f"=== Chạy OCR.space (Engine 2) trên {len(dataset)} ảnh ===", flush=True)
    for idx, item in enumerate(dataset, start=1):
        res = ocr_engine.recognize(item["image_path"])
        ocr_cache[item["image_file"]] = res
        m = compute_ocr_metrics(item["gold_full_text"], res.full_text)
        new_ocr_rows.append({
            "image_file": item["image_file"],
            "gold_title": item["gold_title"],
            "ocr_engine": "ocrspace",
            "cer": m["cer"],
            "wer": m["wer"],
            "cer_no_accent": m["cer_no_accent"],
            "wer_no_accent": m["wer_no_accent"],
            "latency_ms": round(res.latency_ms, 1),
            "num_blocks": len(res.blocks),
            "ocr_text": res.full_text.replace("\n", " | "),
            "error": res.error or "",
        })
        if idx % 5 == 0 or idx == len(dataset):
            print(f"   [ocrspace] {idx}/{len(dataset)} ảnh xong (CER gần nhất: {m['cer']:.3f}, err: {res.error or 'None'})", flush=True)
        time.sleep(0.5)

    # 2. Run 5 KWEs x 2 layout modes on the new OCR.space outputs
    new_combo_rows: list[dict] = []
    new_detailed: list[dict] = []
    print("=== Chạy 5 KWE x 2 chế độ đối chứng cho OCR.space ===", flush=True)
    for use_layout in (False, True):
        cfg = LayoutFilterConfig(enabled=use_layout)
        mode_tag = "layout_on" if use_layout else "layout_off"
        print(f"-> Chế độ: {mode_tag}", flush=True)
        for kwe_name in DEFAULT_KWE_ENGINES:
            for item in dataset:
                pre_ocr = ocr_cache[item["image_file"]]
                pipe = run_pipeline(
                    image_path=item["image_path"],
                    ocr_engine="ocrspace",
                    kwe_engine=kwe_name,
                    layout_config=cfg,
                    searcher=searcher,
                    precomputed_ocr=pre_ocr,
                    run_search=True,
                )
                ocr_m = compute_ocr_metrics(item["gold_full_text"], pre_ocr.full_text)
                kwe_m = compute_kwe_metrics(item["gold_keywords"], pipe.final_query)
                search_m = compute_search_accuracy(
                    pipe.books,
                    gold_title=item["gold_title"],
                    gold_author=item["gold_author"],
                    gold_isbn=item["gold_isbn"],
                )
                top1_title = pipe.books[0].title if pipe.books else ""
                row = {
                    "layout_mode": mode_tag,
                    "image_file": item["image_file"],
                    "gold_title": item["gold_title"],
                    "ocr_engine": "ocrspace",
                    "kwe_engine": kwe_name,
                    "cer": ocr_m["cer"],
                    "wer": ocr_m["wer"],
                    "kwe_precision": kwe_m["precision"],
                    "kwe_recall": kwe_m["recall"],
                    "kwe_f1": kwe_m["f1"],
                    "top1": search_m["top1"],
                    "top3": search_m["top3"],
                    "matched_rank": search_m["matched_rank"],
                    "final_query": pipe.final_query,
                    "top1_predicted_title": top1_title,
                    "total_latency_ms": round(
                        pre_ocr.latency_ms + pipe.kwe_result.latency_ms + pipe.search_latency_ms, 1
                    ),
                    "error": pipe.ocr_result.error or pipe.kwe_result.error or pipe.search_error or "",
                }
                new_combo_rows.append(row)
                new_detailed.append({
                    **row,
                    "ocr_full_text": pre_ocr.full_text,
                    "filtered_text": pipe.filtered_text,
                    "keywords": [k.phrase for k in pipe.kwe_result.keywords],
                    "top3_books": [b.to_dict() for b in pipe.books[:3]],
                })

    # 3. Merge into existing results/ (replace ONLY ocrspace rows)
    old_ocr = pd.read_csv(res_dir / "ocr_per_image.csv").fillna("")
    merged_ocr = pd.concat([old_ocr[old_ocr["ocr_engine"] != "ocrspace"], pd.DataFrame(new_ocr_rows)], ignore_index=True)

    old_combo = pd.read_csv(res_dir / "combo_per_image.csv").fillna("")
    merged_combo = pd.concat([old_combo[old_combo["ocr_engine"] != "ocrspace"], pd.DataFrame(new_combo_rows)], ignore_index=True)

    ocr_summary = (
        merged_ocr.groupby("ocr_engine", as_index=False)
        .agg(
            avg_cer=("cer", "mean"),
            avg_wer=("wer", "mean"),
            avg_cer_no_accent=("cer_no_accent", "mean"),
            avg_wer_no_accent=("wer_no_accent", "mean"),
            avg_latency_ms=("latency_ms", "mean"),
            error_count=("error", lambda s: int((s != "").sum())),
        )
        .sort_values("avg_cer")
    )

    combo_summary = (
        merged_combo.groupby(["layout_mode", "ocr_engine", "kwe_engine"], as_index=False)
        .agg(
            avg_cer=("cer", "mean"),
            avg_wer=("wer", "mean"),
            avg_precision=("kwe_precision", "mean"),
            avg_recall=("kwe_recall", "mean"),
            avg_f1=("kwe_f1", "mean"),
            top1_acc=("top1", "mean"),
            top3_acc=("top3", "mean"),
            avg_latency_ms=("total_latency_ms", "mean"),
        )
        .sort_values(["layout_mode", "top1_acc", "top3_acc", "avg_f1"], ascending=[True, False, False, False])
    )

    # Update detailed_predictions.json
    det_path = res_dir / "detailed_predictions.json"
    if det_path.exists():
        old_det = json.loads(det_path.read_text(encoding="utf-8"))
        merged_det = [d for d in old_det if d.get("ocr_engine") != "ocrspace"] + new_detailed
        det_path.write_text(json.dumps(merged_det, ensure_ascii=False, indent=2), encoding="utf-8")

    merged_ocr.to_csv(res_dir / "ocr_per_image.csv", index=False, encoding="utf-8-sig")
    ocr_summary.to_csv(res_dir / "ocr_summary.csv", index=False, encoding="utf-8-sig")
    merged_combo.to_csv(res_dir / "combo_per_image.csv", index=False, encoding="utf-8-sig")
    combo_summary.to_csv(res_dir / "combo_25_summary.csv", index=False, encoding="utf-8-sig")

    md = _build_markdown_report(ocr_summary, combo_summary, len(dataset), run_search=True)
    (res_dir / "report_tables.md").write_text(md, encoding="utf-8")
    print("\n[OK] Đã ghép OCR.space và cập nhật toàn bộ kết quả 5x5!", flush=True)
    print(md, flush=True)


if __name__ == "__main__":
    main()
