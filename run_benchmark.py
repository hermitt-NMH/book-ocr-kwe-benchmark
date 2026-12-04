"""Batch benchmark runner for evaluating 5 OCR x 5 KWE = 25 combinations
(with optional layout-filter ablation study) on a dataset of book cover images.

Usage:
    python run_benchmark.py
    python run_benchmark.py --ocr tesseract,easyocr,paddleocr,vietocr,surya --kwe rake,yake,textrank,keybert,underthesea_ner
    python run_benchmark.py --ablation
    python run_benchmark.py --skip-search
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

# Ensure project root is on sys.path
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.kwe import DEFAULT_KWE_ENGINES
from src.layout_filter import LayoutFilterConfig
from src.metrics import compute_kwe_metrics, compute_ocr_metrics, compute_search_accuracy
from src.ocr import DEFAULT_OCR_ENGINES, get_ocr_engine
from src.pipeline import run_pipeline
from src.schemas import OCRResult
from src.search_books import GoogleBooksSearcher

load_dotenv(ROOT / ".env")


def load_ground_truth(csv_path: Path, images_dir: Path) -> list[dict]:
    df = pd.read_csv(csv_path, dtype=str).fillna("")
    rows: list[dict] = []
    for _, r in df.iterrows():
        img_name = r["image_file"].strip()
        img_path = Path(img_name) if Path(img_name).is_absolute() else (images_dir / img_name)
        if not img_path.exists():
            print(f"[WARN] Bỏ qua vì không tìm thấy ảnh: {img_path}")
            continue
        gold_kws = [k.strip() for k in r.get("gold_keywords", "").split(";") if k.strip()]
        if not gold_kws:
            gold_kws = [x for x in [r.get("gold_title", "").strip(), r.get("gold_author", "").strip()] if x]
        rows.append({
            "image_file": img_name,
            "image_path": str(img_path),
            "gold_title": r.get("gold_title", "").strip(),
            "gold_author": r.get("gold_author", "").strip(),
            "gold_isbn": r.get("gold_isbn", "").strip(),
            "gold_full_text": r.get("gold_full_text", "").strip(),
            "gold_keywords": gold_kws,
        })
    return rows


def run_benchmark(
    gt_csv: Path,
    images_dir: Path,
    ocr_engines: list[str],
    kwe_engines: list[str],
    layout_modes: list[bool],
    output_dir: Path,
    run_search: bool = True,
    search_provider: str = "auto",
    progress_cb=None,
) -> dict:
    """Execute full OCR x KWE benchmark and write CSV, JSON, and Markdown tables."""
    dataset = load_ground_truth(gt_csv, images_dir)
    if not dataset:
        raise RuntimeError(f"Không có ảnh hợp lệ nào trong {gt_csv} (thư mục ảnh: {images_dir}).")

    output_dir.mkdir(parents=True, exist_ok=True)
    searcher = GoogleBooksSearcher(
        cache_path=ROOT / "cache" / "google_books_cache.json",
        provider=search_provider,
    )

    total_ocr_steps = len(dataset) * len(ocr_engines)
    total_combo_steps = len(dataset) * len(ocr_engines) * len(kwe_engines) * len(layout_modes)
    step_done = 0

    # Stage 1: Run each OCR engine ONCE per image (avoids 5x redundant OCR work)
    ocr_cache: dict[tuple[str, str], OCRResult] = {}
    ocr_rows: list[dict] = []

    print(f"\n=== GIAI ĐOẠN 1: Chạy {len(ocr_engines)} bộ OCR trên {len(dataset)} ảnh ===", flush=True)
    for ocr_name in ocr_engines:
        engine = get_ocr_engine(ocr_name)
        print(f"-> OCR: {engine.label}", flush=True)
        for idx_img, item in enumerate(dataset, start=1):
            res = engine.recognize(item["image_path"])
            ocr_cache[(item["image_file"], ocr_name)] = res
            m = compute_ocr_metrics(item["gold_full_text"], res.full_text)
            if idx_img % 10 == 0 or idx_img == len(dataset):
                print(f"   [{ocr_name}] {idx_img}/{len(dataset)} ảnh xong (CER gần nhất: {m['cer']:.3f})", flush=True)
            ocr_rows.append({
                "image_file": item["image_file"],
                "gold_title": item["gold_title"],
                "ocr_engine": ocr_name,
                "cer": m["cer"],
                "wer": m["wer"],
                "cer_no_accent": m["cer_no_accent"],
                "wer_no_accent": m["wer_no_accent"],
                "latency_ms": round(res.latency_ms, 1),
                "num_blocks": len(res.blocks),
                "ocr_text": res.full_text.replace("\n", " | "),
                "error": res.error or "",
            })
            step_done += 1
            if progress_cb:
                progress_cb("ocr", step_done, total_ocr_steps, f"OCR {ocr_name}: {item['image_file']}")

    ocr_detail_df = pd.DataFrame(ocr_rows)
    ocr_summary_df = (
        ocr_detail_df.groupby("ocr_engine", as_index=False)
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

    # Stage 2: Run KWE + Layout Filter + Google Books Search across all combinations
    combo_rows: list[dict] = []
    detailed_records: list[dict] = []
    combo_done = 0

    print(
        f"\n=== GIAI ĐOẠN 2: Chạy {len(ocr_engines)} OCR x {len(kwe_engines)} KWE "
        f"x {len(layout_modes)} chế độ lọc trên {len(dataset)} ảnh ===",
        flush=True,
    )
    for use_layout in layout_modes:
        cfg = LayoutFilterConfig(enabled=use_layout)
        mode_tag = "layout_on" if use_layout else "layout_off"
        print(f"-> Chế độ: {mode_tag}", flush=True)
        for ocr_name in ocr_engines:
            for kwe_name in kwe_engines:
                for item in dataset:
                    pre_ocr = ocr_cache[(item["image_file"], ocr_name)]
                    pipe = run_pipeline(
                        image_path=item["image_path"],
                        ocr_engine=ocr_name,
                        kwe_engine=kwe_name,
                        layout_config=cfg,
                        searcher=searcher,
                        precomputed_ocr=pre_ocr,
                        run_search=run_search,
                    )

                    ocr_m = compute_ocr_metrics(item["gold_full_text"], pre_ocr.full_text)
                    kwe_m = compute_kwe_metrics(item["gold_keywords"], pipe.final_query)
                    if run_search:
                        search_m = compute_search_accuracy(
                            pipe.books,
                            gold_title=item["gold_title"],
                            gold_author=item["gold_author"],
                            gold_isbn=item["gold_isbn"],
                        )
                    else:
                        search_m = {"top1": 0, "top3": 0, "matched_rank": 0}

                    top1_title = pipe.books[0].title if pipe.books else ""
                    row = {
                        "layout_mode": mode_tag,
                        "image_file": item["image_file"],
                        "gold_title": item["gold_title"],
                        "ocr_engine": ocr_name,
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
                    combo_rows.append(row)
                    detailed_records.append({
                        **row,
                        "ocr_full_text": pre_ocr.full_text,
                        "filtered_text": pipe.filtered_text,
                        "keywords": [k.phrase for k in pipe.kwe_result.keywords],
                        "top3_books": [b.to_dict() for b in pipe.books[:3]],
                    })

                    combo_done += 1
                    if progress_cb:
                        progress_cb(
                            "combo",
                            combo_done,
                            total_combo_steps,
                            f"{ocr_name} + {kwe_name} ({mode_tag}): {item['image_file']}",
                        )

    combo_detail_df = pd.DataFrame(combo_rows)
    combo_summary_df = (
        combo_detail_df.groupby(["layout_mode", "ocr_engine", "kwe_engine"], as_index=False)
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

    # Save outputs
    ocr_detail_df.to_csv(output_dir / "ocr_per_image.csv", index=False, encoding="utf-8-sig")
    ocr_summary_df.to_csv(output_dir / "ocr_summary.csv", index=False, encoding="utf-8-sig")
    combo_detail_df.to_csv(output_dir / "combo_per_image.csv", index=False, encoding="utf-8-sig")
    combo_summary_df.to_csv(output_dir / "combo_25_summary.csv", index=False, encoding="utf-8-sig")
    (output_dir / "detailed_predictions.json").write_text(
        json.dumps(detailed_records, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    md_report = _build_markdown_report(ocr_summary_df, combo_summary_df, len(dataset), run_search)
    (output_dir / "report_tables.md").write_text(md_report, encoding="utf-8")

    print(f"\n[OK] Đã xuất kết quả vào: {output_dir}")
    print(md_report)

    return {
        "ocr_summary": ocr_summary_df,
        "combo_summary": combo_summary_df,
        "combo_detail": combo_detail_df,
        "markdown": md_report,
    }


def _build_markdown_report(
    ocr_summary: pd.DataFrame,
    combo_summary: pd.DataFrame,
    n_images: int,
    run_search: bool,
) -> str:
    lines: list[str] = [
        f"# Kết quả thực nghiệm OCR × KWE ({n_images} ảnh bìa sách)\n",
        "## 1. Bảng so sánh công cụ OCR (CER / WER — càng thấp càng tốt)\n",
        "| OCR Engine | CER (có dấu) | WER (có dấu) | CER (không dấu) | WER (không dấu) | Thời gian TB (ms) | Số lỗi |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for _, r in ocr_summary.iterrows():
        lines.append(
            f"| {r['ocr_engine']} | {r['avg_cer']:.4f} | {r['avg_wer']:.4f} | "
            f"{r['avg_cer_no_accent']:.4f} | {r['avg_wer_no_accent']:.4f} | "
            f"{r['avg_latency_ms']:.1f} | {int(r['error_count'])} |"
        )

    for mode in combo_summary["layout_mode"].unique():
        sub = combo_summary[combo_summary["layout_mode"] == mode]
        mode_label = "CÓ lọc cỡ chữ (Bounding Box)" if mode == "layout_on" else "KHÔNG lọc cỡ chữ (Baseline)"
        lines.append(f"\n## 2. Bảng tổng hợp tổ hợp OCR × KWE — {mode_label}\n")
        if run_search:
            lines.append("| OCR | KWE | CER | Precision | Recall | F1 | Top-1 Acc | Top-3 Acc | Latency (ms) |")
            lines.append("| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
            for _, r in sub.iterrows():
                lines.append(
                    f"| {r['ocr_engine']} | {r['kwe_engine']} | {r['avg_cer']:.3f} | "
                    f"{r['avg_precision']:.3f} | {r['avg_recall']:.3f} | {r['avg_f1']:.3f} | "
                    f"{r['top1_acc']*100:.1f}% | {r['top3_acc']*100:.1f}% | {r['avg_latency_ms']:.1f} |"
                )
            # Add compact 5x5 Top-1 and Top-3 matrices ready for report
            for metric_col, metric_title in [("top1_acc", "Top-1 Accuracy"), ("top3_acc", "Top-3 Accuracy")]:
                piv = sub.pivot(index="ocr_engine", columns="kwe_engine", values=metric_col) * 100.0
                lines.append(f"\n### Ma trận 5×5 {metric_title} (%) — {mode_label}\n")
                cols = list(piv.columns)
                lines.append("| OCR \\ KWE | " + " | ".join(cols) + " |")
                lines.append("| :--- | " + " | ".join([":---:"] * len(cols)) + " |")
                for ocr_idx, row_vals in piv.iterrows():
                    vals = [f"{row_vals[c]:.1f}%" if pd.notna(row_vals[c]) else "N/A" for c in cols]
                    lines.append(f"| **{ocr_idx}** | " + " | ".join(vals) + " |")
        else:
            lines.append("| OCR | KWE | CER | Precision | Recall | F1 | Latency (ms) |")
            lines.append("| :--- | :--- | :---: | :---: | :---: | :---: | :---: |")
            for _, r in sub.iterrows():
                lines.append(
                    f"| {r['ocr_engine']} | {r['kwe_engine']} | {r['avg_cer']:.3f} | "
                    f"{r['avg_precision']:.3f} | {r['avg_recall']:.3f} | {r['avg_f1']:.3f} | "
                    f"{r['avg_latency_ms']:.1f} |"
                )

    return "\n".join(lines) + "\n"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Chạy thực nghiệm 5 OCR x 5 KWE cho hệ thống tìm kiếm sách.")
    parser.add_argument("--gt", type=Path, default=ROOT / "data" / "ground_truth.csv", help="File ground_truth.csv")
    parser.add_argument("--images", type=Path, default=ROOT / "data" / "images", help="Thư mục chứa ảnh bìa sách")
    parser.add_argument("--out", type=Path, default=ROOT / "results", help="Thư mục xuất kết quả")
    parser.add_argument(
        "--ocr",
        type=str,
        default=",".join(DEFAULT_OCR_ENGINES),
        help=f"Danh sách OCR ngăn cách bởi dấu phẩy (mặc định: {','.join(DEFAULT_OCR_ENGINES)})",
    )
    parser.add_argument(
        "--kwe",
        type=str,
        default=",".join(DEFAULT_KWE_ENGINES),
        help=f"Danh sách KWE ngăn cách bởi dấu phẩy (mặc định: {','.join(DEFAULT_KWE_ENGINES)})",
    )
    parser.add_argument("--no-layout-filter", action="store_true", help="Tắt bước lọc theo cỡ chữ")
    parser.add_argument("--ablation", action="store_true", help="Chạy cả 2 chế độ: CÓ và KHÔNG có lọc cỡ chữ")
    parser.add_argument("--skip-search", action="store_true", help="Bỏ qua bước gọi API tìm sách (test offline)")
    parser.add_argument(
        "--search-provider",
        type=str,
        default="auto",
        choices=["auto", "google", "openlibrary"],
        help="Nguồn tìm sách: auto (Google Books nếu có API key, fallback Open Library), google, openlibrary",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    ocr_list = [x.strip() for x in args.ocr.split(",") if x.strip()]
    kwe_list = [x.strip() for x in args.kwe.split(",") if x.strip()]
    if args.ablation:
        modes = [False, True]
    else:
        modes = [not args.no_layout_filter]

    run_benchmark(
        gt_csv=args.gt,
        images_dir=args.images,
        ocr_engines=ocr_list,
        kwe_engines=kwe_list,
        layout_modes=modes,
        output_dir=args.out,
        run_search=not args.skip_search,
        search_provider=args.search_provider,
    )
