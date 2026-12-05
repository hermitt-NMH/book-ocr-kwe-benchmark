"""Export static web dataset (public/data/benchmark_data.json + optimized public/covers/*.jpg)
from our verified 30-cover x 5 OCR x 5 KWE ablation experiment for Vercel deployment.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RES_DIR = ROOT / "results"
PUB_DIR = ROOT / "public"
COVERS_OUT = PUB_DIR / "covers"
JSON_OUT = PUB_DIR / "data" / "benchmark_data.json"

OCR_META = {
    "ocrspace": {"label": "OCR.space (Engine 2)", "type": "Cloud API (0đ)"},
    "vietocr": {"label": "Paddle Detect + VietOCR", "type": "Offline GPU/CPU"},
    "paddleocr": {"label": "PaddleOCR (PP-OCRv6)", "type": "Offline CPU"},
    "easyocr": {"label": "EasyOCR (vi+en)", "type": "Offline GPU"},
    "tesseract": {"label": "Tesseract 5 (vie+eng)", "type": "Offline CPU"},
}

KWE_META = {
    "yake": {"label": "YAKE", "category": "Thống kê"},
    "textrank": {"label": "TextRank", "category": "Đồ thị"},
    "rake": {"label": "RAKE", "category": "Thống kê"},
    "keybert": {"label": "KeyBERT", "category": "Học sâu"},
    "ner": {"label": "Electra NER", "category": "NER"},
}


def group_info(image_file: str) -> tuple[str, str]:
    idx = int(image_file.split("_")[0])
    if 1 <= idx <= 8:
        return "print_photo_vi", "In thẳng & Ảnh chụp (VN)"
    if 9 <= idx <= 17:
        return "art_vi", "Font nghệ thuật / Nền phức tạp (VN)"
    if 18 <= idx <= 24:
        return "hand_vi", "Viết tay / Thư pháp / Ca khó (VN)"
    return "en", "Sách Tiếng Anh (EN)"


def main() -> None:
    COVERS_OUT.mkdir(parents=True, exist_ok=True)
    JSON_OUT.parent.mkdir(parents=True, exist_ok=True)

    gt_df = pd.read_csv(DATA_DIR / "ground_truth.csv", dtype=str).fillna("")
    ocr_sum_df = pd.read_csv(RES_DIR / "ocr_summary.csv")
    ocr_img_df = pd.read_csv(RES_DIR / "ocr_per_image.csv")
    cmb_sum_df = pd.read_csv(RES_DIR / "combo_25_summary.csv")
    cmb_img_df = pd.read_csv(RES_DIR / "combo_per_image.csv")

    # Fill string columns cleanly without pandas float warning
    for df in (ocr_img_df, cmb_img_df):
        for col in df.select_dtypes(include=["object", "string"]).columns:
            df[col] = df[col].fillna("")

    # Copy & optimize 30 covers for fast web loading (max 760px, ~45-70KB each)
    for _, r in gt_df.iterrows():
        src = DATA_DIR / "images" / r["image_file"]
        dst = COVERS_OUT / r["image_file"]
        img = Image.open(src).convert("RGB")
        if max(img.size) > 760:
            img.thumbnail((760, 760), Image.Resampling.LANCZOS)
        img.save(dst, format="JPEG", quality=84, optimize=True)

    # 1. OCR summary
    ocr_summary = []
    for _, r in ocr_sum_df.iterrows():
        eng = str(r["ocr_engine"])
        ocr_summary.append({
            "engine": eng,
            "label": OCR_META.get(eng, {}).get("label", eng),
            "type": OCR_META.get(eng, {}).get("type", ""),
            "cer": round(float(r["avg_cer"]), 4),
            "wer": round(float(r["avg_wer"]), 4),
            "cer_no_accent": round(float(r["avg_cer_no_accent"]), 4),
            "wer_no_accent": round(float(r["avg_wer_no_accent"]), 4),
            "latency_ms": round(float(r["avg_latency_ms"]), 1),
            "errors": int(r["error_count"]),
        })

    # 2. Combo summary grouped by layout_on / layout_off
    combo_summary: dict[str, list[dict]] = {"layout_on": [], "layout_off": []}
    for _, r in cmb_sum_df.iterrows():
        mode = str(r["layout_mode"])
        if mode not in combo_summary:
            continue
        combo_summary[mode].append({
            "ocr": str(r["ocr_engine"]),
            "kwe": str(r["kwe_engine"]),
            "cer": round(float(r["avg_cer"]), 4),
            "precision": round(float(r["avg_precision"]), 4),
            "recall": round(float(r["avg_recall"]), 4),
            "f1": round(float(r["avg_f1"]), 4),
            "top1": round(float(r["top1_acc"]) * 100.0, 1),
            "top3": round(float(r["top3_acc"]) * 100.0, 1),
            "latency_ms": round(float(r["avg_latency_ms"]), 1),
        })

    # 3. 4-group difficulty breakdown
    ocr_img_df["group_id"] = ocr_img_df["image_file"].apply(lambda f: group_info(f)[0])
    cmb_img_df["group_id"] = cmb_img_df["image_file"].apply(lambda f: group_info(f)[0])
    groups_order = [
        ("print_photo_vi", "In thẳng & Ảnh chụp (VN)", 8),
        ("art_vi", "Font nghệ thuật / Nền phức tạp (VN)", 9),
        ("hand_vi", "Viết tay / Thư pháp / Ca khó (VN)", 7),
        ("en", "Sách Tiếng Anh (EN)", 6),
    ]
    top_highlight_combos = [
        ("ocrspace", "yake"),
        ("ocrspace", "textrank"),
        ("ocrspace", "ner"),
        ("easyocr", "rake"),
        ("vietocr", "ner"),
        ("paddleocr", "rake"),
        ("tesseract", "yake"),
    ]
    group_breakdown = []
    for gid, glabel, cnt in groups_order:
        ocr_cer = {}
        for eng in OCR_META:
            sub = ocr_img_df[(ocr_img_df["group_id"] == gid) & (ocr_img_df["ocr_engine"] == eng)]
            ocr_cer[eng] = round(float(sub["cer"].mean()), 3) if not sub.empty else None
        combo_top1 = {}
        for o, k in top_highlight_combos:
            sub = cmb_img_df[
                (cmb_img_df["group_id"] == gid)
                & (cmb_img_df["layout_mode"] == "layout_on")
                & (cmb_img_df["ocr_engine"] == o)
                & (cmb_img_df["kwe_engine"] == k)
            ]
            combo_top1[f"{o}+{k}"] = round(float(sub["top1"].mean()) * 100.0, 1) if not sub.empty else None
        group_breakdown.append({
            "id": gid,
            "label": glabel,
            "count": cnt,
            "ocr_cer": ocr_cer,
            "combo_top1": combo_top1,
        })

    # 4. Per-image detailed explorer data (all 30 books x 5 OCR x 5 KWE)
    images_data = []
    for _, r in gt_df.iterrows():
        fname = r["image_file"]
        gid, glabel = group_info(fname)
        ocr_map = {}
        sub_ocr = ocr_img_df[ocr_img_df["image_file"] == fname]
        for _, orow in sub_ocr.iterrows():
            ocr_map[str(orow["ocr_engine"])] = {
                "cer": round(float(orow["cer"]), 3),
                "wer": round(float(orow["wer"]), 3),
                "latency_ms": round(float(orow["latency_ms"]), 1),
                "blocks": int(orow["num_blocks"]),
                "text": str(orow["ocr_text"]),
            }

        combos_map: dict[str, dict] = {"layout_on": {}, "layout_off": {}}
        sub_cmb = cmb_img_df[cmb_img_df["image_file"] == fname]
        for _, crow in sub_cmb.iterrows():
            mode = str(crow["layout_mode"])
            key = f"{crow['ocr_engine']}|{crow['kwe_engine']}"
            combos_map[mode][key] = {
                "query": str(crow["final_query"]),
                "predicted": str(crow["top1_predicted_title"]),
                "top1": int(crow["top1"]),
                "top3": int(crow["top3"]),
                "rank": int(crow["matched_rank"]),
                "f1": round(float(crow["kwe_f1"]), 3),
            }

        images_data.append({
            "image_file": fname,
            "cover_url": f"/covers/{fname}",
            "title": r["gold_title"],
            "author": r["gold_author"],
            "isbn": r["gold_isbn"],
            "keywords": [k.strip() for k in r["gold_keywords"].split(";") if k.strip()],
            "full_text": r["gold_full_text"],
            "group_id": gid,
            "group_label": glabel,
            "notes": r["notes"],
            "ocr": ocr_map,
            "combos": combos_map,
        })

    # 5. Standalone KWE Human-vs-AI summary (NOTE A & NOTE C)
    kwe_standalone = []
    kwe_sum_path = RES_DIR / "kwe_standalone_summary.csv"
    if kwe_sum_path.exists():
        kdf = pd.read_csv(kwe_sum_path)
        for _, kr in kdf.iterrows():
            kwe_standalone.append({
                "engine": str(kr["kwe_engine"]),
                "label": str(kr["kwe_label"]),
                "category": str(kr["kwe_category"]),
                "precision": round(float(kr["avg_precision"]), 4),
                "recall": round(float(kr["avg_recall"]), 4),
                "f1": round(float(kr["avg_f1"]), 4),
                "jaccard": round(float(kr["avg_jaccard"]), 4),
                "phrase_recall": round(float(kr["avg_phrase_recall"]), 4),
                "top1": round(float(kr["top1_acc"]) * 100.0, 1),
                "top3": round(float(kr["top3_acc"]) * 100.0, 1),
                "latency_ms": round(float(kr["avg_latency_ms"]), 1),
            })

    payload = {
        "meta": {
            "total_images": len(images_data),
            "total_evaluations": len(cmb_img_df),
            "ocr_order": ["ocrspace", "vietocr", "paddleocr", "easyocr", "tesseract"],
            "kwe_order": ["yake", "textrank", "rake", "ner", "keybert"],
            "ocr_meta": OCR_META,
            "kwe_meta": KWE_META,
            "highlight_combos": [f"{o}+{k}" for o, k in top_highlight_combos],
        },
        "ocr_summary": ocr_summary,
        "kwe_standalone": kwe_standalone,
        "combo_summary": combo_summary,
        "group_breakdown": group_breakdown,
        "images": images_data,
    }

    JSON_OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    total_covers_kb = sum(p.stat().st_size for p in COVERS_OUT.glob("*.jpg")) / 1024.0
    print(f"[OK] Exported {JSON_OUT} ({JSON_OUT.stat().st_size/1024:.1f} KB)")
    print(f"[OK] Exported 30 web covers to {COVERS_OUT} ({total_covers_kb/1024:.2f} MB total)")


if __name__ == "__main__":
    main()
