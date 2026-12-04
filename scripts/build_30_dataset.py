"""Assemble the curated 30 real book covers into data/images/ with surgical cropping
(removing all bookstore watermarks/margins) and generate 2 high-res verification sheets.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

CAND = ROOT / "cache" / "cover_candidates"
REV = ROOT / "cache" / "review_candidates"
OUT_IMG = ROOT / "data" / "images"
BACKUP_SYNTH = ROOT / "data" / "synthetic_samples"
SHEETS = ROOT / "cache" / "sheets"

# 30 curated real book covers: 24 Vietnamese (print, artistic, handwritten, real camera photos) + 6 English
# Optional crop tuple is normalized (x0, y0, x1, y1) to keep ONLY the physical book cover.
CURATED_30: list[dict] = [
    # --- Nhóm A: Sách tiếng Việt in rõ / kỹ năng - kinh tế / ảnh chụp thật (8 cuốn) ---
    {"out": "01_chien_thang_con_quy.jpg", "src": CAND / "02_chien_thang_con_quy.jpg", "crop": None, "group": "print_vi", "title": "Chiến Thắng Con Quỷ Trong Bạn", "author": "Napoleon Hill"},
    {"out": "02_tu_duy_nhanh_va_cham.jpg", "src": CAND / "04_tu_duy_nhanh_va_cham.jpg", "crop": None, "group": "photo_vi", "title": "Tư Duy Nhanh Và Chậm", "author": "Daniel Kahneman"},
    {"out": "03_bi_mat_tu_duy_trieu_phu.jpg", "src": CAND / "07_bi_mat_tu_duy_trieu_phu.jpg", "crop": None, "group": "photo_vi", "title": "Bí Mật Tư Duy Triệu Phú", "author": "T. Harv Eker"},
    {"out": "04_nha_lanh_dao_khong_chuc_danh.jpg", "src": CAND / "06_nha_lanh_dao_khong_chuc_danh.jpg", "crop": (0.18, 0.0, 0.84, 1.0), "group": "print_vi", "title": "Nhà Lãnh Đạo Không Chức Danh", "author": "Robin Sharma"},
    {"out": "05_tam_ly_hoc_ve_tien.jpg", "src": CAND / "09_tam_ly_hoc_ve_tien.jpg", "crop": (0.23, 0.01, 0.99, 0.99), "group": "print_vi", "title": "Tâm Lý Học Về Tiền", "author": "Morgan Housel"},
    {"out": "06_doc_vi_bat_ky_ai.jpg", "src": CAND / "10_doc_vi_bat_ky_ai.jpg", "crop": None, "group": "print_vi", "title": "Đọc Vị Bất Kỳ Ai", "author": "David J. Lieberman"},
    {"out": "07_doi_ngan_dung_ngu_dai.jpg", "src": CAND / "12_doi_ngan_dung_ngu_dai.jpg", "crop": (0.19, 0.0, 0.82, 1.0), "group": "print_vi", "title": "Đời Ngắn Đừng Ngủ Dài", "author": "Robin Sharma"},
    {"out": "08_sapiens_luoc_su_loai_nguoi.jpg", "src": REV / "03_sapiens_luoc_su_rev1.jpg", "crop": (0.36, 0.02, 0.93, 0.98), "group": "photo_vi", "title": "Sapiens Lược Sử Loài Người", "author": "Yuval Noah Harari"},
    # --- Nhóm B: Sách tiếng Việt font nghệ thuật / nền phức tạp / chữ dọc / tương phản khó (9 cuốn) ---
    {"out": "09_nha_gia_kim.jpg", "src": REV / "13_nha_gia_kim_rev3.jpg", "crop": (0.10, 0.04, 0.82, 0.88), "group": "photo_vi", "title": "Nhà Giả Kim", "author": "Paulo Coelho"},
    {"out": "10_hai_van_dam_duoi_bien.jpg", "src": CAND / "14_hai_van_dam_duoi_day_bien.jpg", "crop": None, "group": "art_vi", "title": "Hai Vạn Dặm Dưới Biển", "author": "Jules Verne"},
    {"out": "11_kheo_an_noi.jpg", "src": CAND / "11_kheo_an_noi.jpg", "crop": None, "group": "art_vi", "title": "Khéo Ăn Nói Sẽ Có Được Thiên Hạ", "author": "Trác Nhã"},
    {"out": "12_bo_gia.jpg", "src": CAND / "16_bo_gia.jpg", "crop": (0.04, 0.16, 0.96, 0.99), "group": "art_vi", "title": "Bố Già", "author": "Mario Puzo"},
    {"out": "13_rung_na_uy.jpg", "src": CAND / "17_rung_na_uy_clean.jpg", "crop": None, "group": "art_vi", "title": "Rừng Na Uy", "author": "Haruki Murakami"},
    {"out": "14_ong_gia_va_bien_ca.jpg", "src": CAND / "19_ong_gia_va_bien_ca.jpg", "crop": (0.03, 0.05, 0.76, 0.98), "group": "art_vi", "title": "Ông Già Và Biển Cả", "author": "Ernest Hemingway"},
    {"out": "15_giet_con_chim_nhai.jpg", "src": CAND / "20_giet_con_chim_nhai.jpg", "crop": (0.29, 0.14, 0.90, 0.93), "group": "art_vi", "title": "Giết Con Chim Nhại", "author": "Harper Lee"},
    {"out": "16_de_men_phieu_luu_ky.jpg", "src": CAND / "22_de_men_phieu_luu_ky.jpg", "crop": None, "group": "art_vi", "title": "Dế Mèn Phiêu Lưu Ký", "author": "Tô Hoài"},
    {"out": "17_tram_nam_co_don.jpg", "src": CAND / "25_tram_nam_co_don.jpg", "crop": None, "group": "art_vi", "title": "Trăm Năm Cô Đơn", "author": "Gabriel García Márquez"},
    # --- Nhóm C: Sách tiếng Việt chữ viết tay / thư pháp / uốn cong / bố cục đặc biệt (7 cuốn) ---
    {"out": "18_chien_binh_cau_vong.jpg", "src": CAND / "35_chien_binh_cau_vong.jpg", "crop": None, "group": "hand_vi", "title": "Chiến Binh Cầu Vồng", "author": "Andrea Hirata"},
    {"out": "19_tuoi_tre_dang_gia_bao_nhieu.jpg", "src": CAND / "27_tuoi_tre_dang_gia_bao_nhieu.jpg", "crop": None, "group": "hand_vi", "title": "Tuổi Trẻ Đáng Giá Bao Nhiêu", "author": "Rosie Nguyễn"},
    {"out": "20_cay_cam_ngot_cua_toi.jpg", "src": CAND / "28_cay_cam_ngot_cua_toi.jpg", "crop": None, "group": "hand_vi", "title": "Cây Cam Ngọt Của Tôi", "author": "José Mauro de Vasconcelos"},
    {"out": "21_hoang_tu_be.jpg", "src": CAND / "15_hoang_tu_be.jpg", "crop": (0.08, 0.01, 0.98, 0.99), "group": "hand_vi", "title": "Hoàng Tử Bé", "author": "Antoine de Saint-Exupéry"},
    {"out": "22_toi_thay_hoa_vang_tren_co_xanh.jpg", "src": CAND / "29_toi_thay_hoa_vang_tren_co_xanh.jpg", "crop": None, "group": "hand_vi", "title": "Tôi Thấy Hoa Vàng Trên Cỏ Xanh", "author": "Nguyễn Nhật Ánh"},
    {"out": "23_mat_biec.jpg", "src": CAND / "30_mat_biec.jpg", "crop": None, "group": "hand_vi", "title": "Mắt Biếc", "author": "Nguyễn Nhật Ánh"},
    {"out": "24_ca_phe_cung_tony.jpg", "src": CAND / "33_ca_phe_cung_tony.jpg", "crop": None, "group": "hand_vi", "title": "Cà Phê Cùng Tony", "author": "Tony Buổi Sáng"},
    # --- Nhóm D: Sách Tiếng Anh (đa ngôn ngữ, 6 cuốn) ---
    {"out": "25_en_atomic_habits.jpg", "src": CAND / "36_en_atomic_habits.jpg", "crop": None, "group": "en", "title": "Atomic Habits", "author": "James Clear"},
    {"out": "26_en_the_alchemist.jpg", "src": CAND / "37_en_the_alchemist.jpg", "crop": None, "group": "en", "title": "The Alchemist", "author": "Paulo Coelho"},
    {"out": "27_en_thinking_fast_and_slow.jpg", "src": CAND / "38_en_thinking_fast_and_slow.jpg", "crop": None, "group": "en", "title": "Thinking, Fast and Slow", "author": "Daniel Kahneman"},
    {"out": "28_en_1984.jpg", "src": CAND / "40_en_1984.jpg", "crop": None, "group": "en", "title": "1984", "author": "George Orwell"},
    {"out": "29_en_psychology_of_money.jpg", "src": CAND / "41_en_psychology_of_money.jpg", "crop": None, "group": "en", "title": "The Psychology of Money", "author": "Morgan Housel"},
    {"out": "30_en_deep_work.jpg", "src": CAND / "42_en_deep_work.jpg", "crop": None, "group": "en", "title": "Deep Work", "author": "Cal Newport"},
]


def make_hi_res_sheets(paths: list[Path], out_dir: Path) -> list[Path]:
    cols, rows = 5, 3
    cell_w, cell_h = 340, 490
    label_h = 34
    out_paths: list[Path] = []
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 14)
    except Exception:
        font = ImageFont.load_default()

    for s_idx in range(0, len(paths), cols * rows):
        chunk = paths[s_idx : s_idx + cols * rows]
        canvas = Image.new("RGB", (cols * cell_w, rows * (cell_h + label_h)), (242, 244, 248))
        draw = ImageDraw.Draw(canvas)
        for i, p in enumerate(chunk):
            r, c = divmod(i, cols)
            x0, y0 = c * cell_w, r * (cell_h + label_h)
            im = Image.open(p).convert("RGB")
            im.thumbnail((cell_w - 14, cell_h - 14), Image.Resampling.LANCZOS)
            px = x0 + (cell_w - im.width) // 2
            py = y0 + label_h + (cell_h - im.height) // 2
            canvas.paste(im, (px, py))
            draw.rectangle([x0, y0, x0 + cell_w - 1, y0 + label_h - 2], fill=(15, 23, 42))
            draw.text((x0 + 8, y0 + 8), f"{p.stem[:30]} ({im.width}x{im.height})", fill=(255, 255, 255), font=font)
        sp = out_dir / f"final_30_sheet_{s_idx // (cols * rows) + 1}.jpg"
        canvas.save(sp, quality=90)
        out_paths.append(sp)
    return out_paths


def main() -> None:
    OUT_IMG.mkdir(parents=True, exist_ok=True)
    BACKUP_SYNTH.mkdir(parents=True, exist_ok=True)
    SHEETS.mkdir(parents=True, exist_ok=True)

    # Archive old synthetic sample covers cleanly
    for old in OUT_IMG.glob("sample_*.png"):
        shutil.move(str(old), str(BACKUP_SYNTH / old.name))

    final_paths: list[Path] = []
    for item in CURATED_30:
        src: Path = item["src"]
        if not src.exists():
            raise FileNotFoundError(f"Missing candidate image: {src}")
        img = Image.open(src).convert("RGB")
        if item["crop"] is not None:
            x0, y0, x1, y1 = item["crop"]
            w, h = img.size
            img = img.crop((int(w * x0), int(h * y0), int(w * x1), int(h * y1)))
        # Cap huge images (>1600px) for fast consistent OCR speed while keeping razor-sharp detail
        if max(img.size) > 1400:
            img.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
        dst = OUT_IMG / item["out"]
        img.save(dst, quality=92)
        final_paths.append(dst)
        print(f"[SAVED] {dst.name:36s} {img.width}x{img.height}")

    sheets = make_hi_res_sheets(final_paths, SHEETS)
    print(f"\nTổng cộng: {len(final_paths)} ảnh bìa thật trong {OUT_IMG}")
    print("Verification sheets:", [str(s) for s in sheets])


if __name__ == "__main__":
    main()
