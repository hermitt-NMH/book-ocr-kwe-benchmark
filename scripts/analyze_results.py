"""Detailed error analysis and category-level breakdown for the 30-book benchmark."""

from __future__ import annotations

from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"


def assign_group(image_file: str) -> str:
    idx = int(image_file.split("_")[0])
    if 1 <= idx <= 8:
        return "1. In thẳng / Ảnh chụp thật (VN)"
    if 9 <= idx <= 17:
        return "2. Font nghệ thuật / Nền phức tạp (VN)"
    if 18 <= idx <= 24:
        return "3. Viết tay / Thư pháp / Ca khó (VN)"
    return "4. Sách Tiếng Anh (EN)"


def main() -> None:
    ocr = pd.read_csv(RES / "ocr_per_image.csv").fillna("")
    cmb = pd.read_csv(RES / "combo_per_image.csv").fillna("")
    ocr["group"] = ocr["image_file"].apply(assign_group)
    cmb["group"] = cmb["image_file"].apply(assign_group)

    print("=== 1. LỖI OCR ===")
    ocr_errs = ocr[ocr["error"] != ""]
    if ocr_errs.empty:
        print("Không có lỗi OCR.")
    else:
        for eng, g in ocr_errs.groupby("ocr_engine"):
            print(f"  {eng}: {len(g)}/30 ảnh lỗi — ví dụ: {g['error'].iloc[0][:100]}")

    print("\n=== 2. LỖI API / SEARCH TRONG GIAI ĐOẠN 2 (không tính lỗi OCR) ===")
    search_errs = cmb[(cmb["error"] != "") & (~cmb["error"].str.contains("OCR.space", case=False))]
    print(f"  Tổng lượt lỗi Google Books API: {len(search_errs)}")
    if not search_errs.empty:
        print(search_errs.groupby(["layout_mode", "ocr_engine"])["error"].count())
        print("  Ví dụ lỗi:", search_errs["error"].iloc[0][:120])

    print("\n=== 3. CER TRUNG BÌNH THEO 4 NHÓM ĐỘ KHÓ (4 OCR offline + OCR.space) ===")
    piv_cer = ocr.pivot_table(index="group", columns="ocr_engine", values="cer", aggfunc="mean")
    print(piv_cer.round(3).to_string())

    print("\n=== 4. TOP-1 ACCURACY THEO NHÓM ĐỘ KHÓ (layout_on — 6 tổ hợp nổi bật) ===")
    top_combos = [
        ("ocrspace", "yake"),
        ("ocrspace", "textrank"),
        ("easyocr", "rake"),
        ("vietocr", "ner"),
        ("paddleocr", "rake"),
        ("tesseract", "yake"),
    ]
    rows = []
    for o, k in top_combos:
        sub = cmb[(cmb["layout_mode"] == "layout_on") & (cmb["ocr_engine"] == o) & (cmb["kwe_engine"] == k)]
        rec = {"combo": f"{o}+{k}", "ALL(30)": f"{sub['top1'].mean()*100:.1f}%"}
        for grp, g in sub.groupby("group"):
            short_g = grp.split(".")[0]
            rec[f"N{short_g}({len(g)})"] = f"{g['top1'].mean()*100:.1f}%"
        rows.append(rec)
    print(pd.DataFrame(rows).to_string(index=False))

    print("\n=== 5. CHI TIẾT CÁC CA SAI CỦA VIETOCR+NER & EASYOCR+RAKE (layout_on) ===")
    for o, k in [("easyocr", "rake"), ("vietocr", "ner")]:
        sub = cmb[(cmb["layout_mode"] == "layout_on") & (cmb["ocr_engine"] == o) & (cmb["kwe_engine"] == k)]
        miss = sub[sub["top1"] == 0]
        print(f"\n--- {o} + {k}: Top-1={sub['top1'].mean()*100:.1f}% | Top-3={sub['top3'].mean()*100:.1f}% (Trượt Top-1: {len(miss)}/30) ---")
        for _, r in miss.iterrows():
            print(
                f"  {r['image_file']:36s} | CER={r['cer']:.2f} | rank={int(r['matched_rank'])} "
                f"| q='{str(r['final_query'])[:42]}' | got='{str(r['top1_predicted_title'])[:30]}' | err={str(r['error'])[:25]}"
            )


if __name__ == "__main__":
    main()
