"""Collect real book cover candidates from public bookstore APIs (Tiki & Open Library)
and verify Google Books API coverage for each book.

Saves staged candidates into cache/cover_candidates/ and review photos into cache/review_candidates/
along with metadata JSON and numbered contact sheets for visual inspection before finalizing data/images/.
"""

from __future__ import annotations

import io
import json
import sys
import time
from pathlib import Path

import numpy as np
import requests
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from src.metrics import is_book_match
from src.search_books import GoogleBooksSearcher

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

# 42 diverse candidate books across 4 categories:
#   print_vi: Clean/straight printed Vietnamese covers
#   art_vi: Artistic typography / complex colorful Vietnamese covers
#   hand_vi: Handwritten / calligraphy / curved Vietnamese titles (hard cases)
#   en: Popular English book covers (for bilingual robustness)
CANDIDATES: list[dict] = [
    # --- Nhóm 1: Font in thẳng / rõ ràng (Tiếng Việt) ---
    {"slug": "01_dac_nhan_tam", "title": "Đắc Nhân Tâm", "author": "Dale Carnegie", "group": "print_vi", "source": "tiki"},
    {"slug": "02_chien_thang_con_quy", "title": "Chiến Thắng Con Quỷ Trong Bạn", "author": "Napoleon Hill", "group": "print_vi", "source": "tiki"},
    {"slug": "03_sapiens_luoc_su", "title": "Sapiens Lược Sử Loài Người", "author": "Yuval Noah Harari", "group": "print_vi", "source": "tiki"},
    {"slug": "04_tu_duy_nhanh_va_cham", "title": "Tư Duy Nhanh Và Chậm", "author": "Daniel Kahneman", "group": "print_vi", "source": "tiki"},
    {"slug": "05_cha_giau_cha_ngheo", "title": "Cha Giàu Cha Nghèo", "author": "Robert T. Kiyosaki", "group": "print_vi", "source": "tiki"},
    {"slug": "06_nha_lanh_dao_khong_chuc_danh", "title": "Nhà Lãnh Đạo Không Chức Danh", "author": "Robin Sharma", "group": "print_vi", "source": "tiki"},
    {"slug": "07_bi_mat_tu_duy_trieu_phu", "title": "Bí Mật Tư Duy Triệu Phú", "author": "T. Harv Eker", "group": "print_vi", "source": "tiki"},
    {"slug": "08_thoi_quen_nguyen_tu", "title": "Thói Quen Nguyên Tử", "author": "James Clear", "group": "print_vi", "source": "tiki"},
    {"slug": "09_tam_ly_hoc_ve_tien", "title": "Tâm Lý Học Về Tiền", "author": "Morgan Housel", "group": "print_vi", "source": "tiki"},
    {"slug": "10_doc_vi_bat_ky_ai", "title": "Đọc Vị Bất Kỳ Ai", "author": "David J. Lieberman", "group": "print_vi", "source": "tiki"},
    {"slug": "11_kheo_an_noi", "title": "Khéo Ăn Nói Sẽ Có Được Thiên Hạ", "author": "Trác Nhã", "group": "print_vi", "source": "tiki"},
    {"slug": "12_doi_ngan_dung_ngu_dai", "title": "Đời Ngắn Đừng Ngủ Dài", "author": "Robin Sharma", "group": "print_vi", "source": "tiki"},
    # --- Nhóm 2: Font nghệ thuật / nền màu phức tạp (Tiếng Việt) ---
    {"slug": "13_nha_gia_kim", "title": "Nhà Giả Kim", "author": "Paulo Coelho", "group": "art_vi", "source": "tiki"},
    {"slug": "14_hai_van_dam_duoi_day_bien", "title": "Hai Vạn Dặm Dưới Đáy Biển", "author": "Jules Verne", "group": "art_vi", "source": "tiki"},
    {"slug": "15_hoang_tu_be", "title": "Hoàng Tử Bé", "author": "Antoine de Saint-Exupéry", "group": "art_vi", "source": "tiki"},
    {"slug": "16_bo_gia", "title": "Bố Già", "author": "Mario Puzo", "group": "art_vi", "source": "tiki"},
    {"slug": "17_rung_na_uy", "title": "Rừng Na Uy", "author": "Haruki Murakami", "group": "art_vi", "source": "tiki"},
    {"slug": "18_khong_gia_dinh", "title": "Không Gia Đình", "author": "Hector Malot", "group": "art_vi", "source": "tiki"},
    {"slug": "19_ong_gia_va_bien_ca", "title": "Ông Già Và Biển Cả", "author": "Ernest Hemingway", "group": "art_vi", "source": "tiki"},
    {"slug": "20_giet_con_chim_nhai", "title": "Giết Con Chim Nhại", "author": "Harper Lee", "group": "art_vi", "source": "tiki"},
    {"slug": "21_so_do", "title": "Số Đỏ", "author": "Vũ Trọng Phụng", "group": "art_vi", "source": "tiki"},
    {"slug": "22_de_men_phieu_luu_ky", "title": "Dế Mèn Phiêu Lưu Ký", "author": "Tô Hoài", "group": "art_vi", "source": "tiki"},
    {"slug": "23_muon_kiep_nhan_sinh", "title": "Muôn Kiếp Nhân Sinh", "author": "Nguyên Phong", "group": "art_vi", "source": "tiki"},
    {"slug": "24_nghe_thuat_tinh_te", "title": "Nghệ Thuật Tinh Tế Của Việc Đếch Quan Tâm", "author": "Mark Manson", "group": "art_vi", "source": "tiki"},
    {"slug": "25_tram_nam_co_don", "title": "Trăm Năm Cô Đơn", "author": "Gabriel García Márquez", "group": "art_vi", "source": "tiki"},
    {"slug": "26_suoi_nguon", "title": "Suối Nguồn", "author": "Ayn Rand", "group": "art_vi", "source": "tiki"},
    # --- Nhóm 3: Chữ viết tay / thư pháp / uốn cong (Ca khó Tiếng Việt) ---
    {"slug": "27_tuoi_tre_dang_gia_bao_nhieu", "title": "Tuổi Trẻ Đáng Giá Bao Nhiêu", "author": "Rosie Nguyễn", "group": "hand_vi", "source": "tiki"},
    {"slug": "28_cay_cam_ngot_cua_toi", "title": "Cây Cam Ngọt Của Tôi", "author": "José Mauro de Vasconcelos", "group": "hand_vi", "source": "tiki"},
    {"slug": "29_toi_thay_hoa_vang_tren_co_xanh", "title": "Tôi Thấy Hoa Vàng Trên Cỏ Xanh", "author": "Nguyễn Nhật Ánh", "group": "hand_vi", "source": "tiki"},
    {"slug": "30_mat_biec", "title": "Mắt Biếc", "author": "Nguyễn Nhật Ánh", "group": "hand_vi", "source": "tiki"},
    {"slug": "31_cho_toi_xin_mot_ve", "title": "Cho Tôi Xin Một Vé Đi Tuổi Thơ", "author": "Nguyễn Nhật Ánh", "group": "hand_vi", "source": "tiki"},
    {"slug": "32_hieu_ve_trai_tim", "title": "Hiểu Về Trái Tim", "author": "Minh Niệm", "group": "hand_vi", "source": "tiki"},
    {"slug": "33_ca_phe_cung_tony", "title": "Cà Phê Cùng Tony", "author": "Tony Buổi Sáng", "group": "hand_vi", "source": "tiki"},
    {"slug": "34_buoc_cham_lai", "title": "Bước Chậm Lại Giữa Thế Gian Vội Vã", "author": "Hae Min", "group": "hand_vi", "source": "tiki"},
    {"slug": "35_tat_den", "title": "Tắt Đèn", "author": "Ngô Tất Tố", "group": "hand_vi", "source": "tiki"},
    # --- Nhóm 4: Sách Tiếng Anh (Đa ngôn ngữ) ---
    {"slug": "36_en_atomic_habits", "title": "Atomic Habits", "author": "James Clear", "group": "en", "source": "openlib", "isbn": "9780735211292"},
    {"slug": "37_en_the_alchemist", "title": "The Alchemist", "author": "Paulo Coelho", "group": "en", "source": "openlib", "isbn": "9780062315007"},
    {"slug": "38_en_thinking_fast_and_slow", "title": "Thinking, Fast and Slow", "author": "Daniel Kahneman", "group": "en", "source": "openlib", "isbn": "9780374533557"},
    {"slug": "39_en_the_great_gatsby", "title": "The Great Gatsby", "author": "F. Scott Fitzgerald", "group": "en", "source": "openlib", "isbn": "9780743273565"},
    {"slug": "40_en_1984", "title": "1984", "author": "George Orwell", "group": "en", "source": "openlib", "isbn": "9780451524935"},
    {"slug": "41_en_psychology_of_money", "title": "The Psychology of Money", "author": "Morgan Housel", "group": "en", "source": "openlib", "isbn": "9780857197689"},
    {"slug": "42_en_deep_work", "title": "Deep Work", "author": "Cal Newport", "group": "en", "source": "openlib", "isbn": "9781455586691"},
]


def trim_uniform_borders(img: Image.Image, tol: int = 16) -> Image.Image:
    """Trim pure white/uniform studio padding around a book cover without cutting cover content."""
    rgb = img.convert("RGB")
    arr = np.asarray(rgb, dtype=np.int16)
    h, w, _ = arr.shape
    # Sample 4 corners to detect uniform studio background (typically pure white ~255)
    corners = np.array([arr[0, 0], arr[0, w - 1], arr[h - 1, 0], arr[h - 1, w - 1]])
    bg = np.median(corners, axis=0)
    # Only auto-trim if corners are very bright/uniform studio padding
    if np.max(np.abs(corners - bg)) > 20:
        return rgb
    diff = np.max(np.abs(arr - bg), axis=2)
    mask = diff > tol
    coords = np.argwhere(mask)
    if coords.size == 0:
        return rgb
    y0, x0 = coords.min(axis=0)
    y1, x1 = coords.max(axis=0) + 1
    # Guard against over-cropping
    if (y1 - y0) < h * 0.45 or (x1 - x0) < w * 0.35:
        return rgb
    return rgb.crop((int(x0), int(y0), int(x1), int(y1)))


def fetch_tiki_cover(title: str, author: str, fetch_reviews: bool = False) -> dict | None:
    """Search Tiki's Nhà Sách Tiki (category 8322) and pick the cleanest single-book cover."""
    try:
        resp = requests.get(
            "https://tiki.vn/api/v2/products",
            params={"limit": 8, "q": f"{title} {author}", "category": 8322},
            headers=HEADERS,
            timeout=12,
        )
        if resp.status_code != 200:
            return None
        items = resp.json().get("data") or []
    except Exception:
        return None

    # Prefer single books (avoid "Combo" sets which have multiple books in 1 photo)
    chosen = None
    for item in items:
        name = (item.get("name") or "").lower()
        if any(bad in name for bad in ("combo", "bộ ", "tập 1 +", "2 cuốn", "3 cuốn", "trọn bộ")):
            continue
        chosen = item
        break
    if chosen is None and items:
        chosen = items[0]
    if chosen is None:
        return None

    pid = chosen["id"]
    img_url = chosen.get("thumbnail_url", "").replace("/cache/280x280/", "/")
    try:
        det = requests.get(f"https://tiki.vn/api/v2/products/{pid}", headers=HEADERS, timeout=12).json()
        det_imgs = det.get("images") or []
        if det_imgs and det_imgs[0].get("base_url"):
            img_url = det_imgs[0]["base_url"]
    except Exception:
        pass

    review_urls: list[str] = []
    if fetch_reviews:
        try:
            rev = requests.get(
                "https://tiki.vn/api/v2/reviews",
                params={"product_id": pid, "limit": 10, "include": "comments"},
                headers=HEADERS,
                timeout=12,
            ).json()
            for rv in rev.get("data") or []:
                for im in rv.get("images") or []:
                    fp = im.get("full_path")
                    if fp and len(review_urls) < 3:
                        review_urls.append(fp)
        except Exception:
            pass

    return {
        "product_id": pid,
        "product_name": chosen.get("name", ""),
        "image_url": img_url,
        "review_urls": review_urls,
    }


def download_image(url: str) -> Image.Image | None:
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        if r.status_code != 200 or len(r.content) < 4000:
            return None
        img = Image.open(io.BytesIO(r.content)).convert("RGB")
        if min(img.size) < 220:
            return None
        return img
    except Exception:
        return None


def make_contact_sheets(image_paths: list[Path], out_dir: Path, prefix: str = "sheet", cols: int = 5, rows: int = 3) -> list[Path]:
    """Create numbered contact sheets for rapid visual inspection."""
    cell_w, cell_h = 280, 410
    label_h = 34
    per_sheet = cols * rows
    sheets: list[Path] = []
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 14)
    except Exception:
        font = ImageFont.load_default()

    for s_idx in range(0, len(image_paths), per_sheet):
        chunk = image_paths[s_idx : s_idx + per_sheet]
        canvas = Image.new("RGB", (cols * cell_w, rows * (cell_h + label_h)), (245, 245, 248))
        draw = ImageDraw.Draw(canvas)
        for i, p in enumerate(chunk):
            r, c = divmod(i, cols)
            x0, y0 = c * cell_w, r * (cell_h + label_h)
            try:
                im = Image.open(p).convert("RGB")
                im.thumbnail((cell_w - 16, cell_h - 12), Image.Resampling.LANCZOS)
                px = x0 + (cell_w - im.width) // 2
                py = y0 + label_h + (cell_h - im.height) // 2
                canvas.paste(im, (px, py))
            except Exception:
                pass
            draw.rectangle([x0, y0, x0 + cell_w - 1, y0 + label_h - 2], fill=(30, 41, 59))
            draw.text((x0 + 8, y0 + 8), p.stem[:32], fill=(255, 255, 255), font=font)
        out_path = out_dir / f"{prefix}_{s_idx // per_sheet + 1}.jpg"
        canvas.save(out_path, quality=88)
        sheets.append(out_path)
    return sheets


def main() -> None:
    cand_dir = ROOT / "cache" / "cover_candidates"
    rev_dir = ROOT / "cache" / "review_candidates"
    sheet_dir = ROOT / "cache" / "sheets"
    for d in (cand_dir, rev_dir, sheet_dir):
        d.mkdir(parents=True, exist_ok=True)

    searcher = GoogleBooksSearcher(cache_path=ROOT / "cache" / "google_books_cache.json", provider="google")
    records: list[dict] = []
    saved_covers: list[Path] = []
    saved_reviews: list[Path] = []

    # Fetch real customer review photos for a diverse subset of books so we can pick the best real camera shots
    review_slugs = {
        "01_dac_nhan_tam", "03_sapiens_luoc_su", "04_tu_duy_nhanh_va_cham",
        "08_thoi_quen_nguyen_tu", "13_nha_gia_kim", "15_hoang_tu_be",
        "27_tuoi_tre_dang_gia_bao_nhieu", "28_cay_cam_ngot_cua_toi",
        "29_toi_thay_hoa_vang_tren_co_xanh", "30_mat_biec",
    }

    for cand in CANDIDATES:
        slug = cand["slug"]
        title = cand["title"]
        author = cand["author"]
        query = f"{title} {author}"

        # 1. Verify Google Books API hit
        books, _, err = searcher.search(query, max_results=3)
        gb_ok = False
        gb_rank = 0
        gb_isbn = cand.get("isbn", "")
        gb_top_title = books[0].title if books else ""
        for idx, b in enumerate(books[:3], start=1):
            if is_book_match(b, gold_title=title, gold_author=author, gold_isbn=gb_isbn):
                gb_ok = True
                gb_rank = idx
                if not gb_isbn:
                    gb_isbn = b.isbn_13 or b.isbn_10
                break

        # 2. Fetch real cover image
        img = None
        img_url = ""
        review_urls: list[str] = []
        if cand["source"] == "tiki":
            info = fetch_tiki_cover(title, author, fetch_reviews=(slug in review_slugs))
            if info:
                img_url = info["image_url"]
                review_urls = info["review_urls"]
                img = download_image(img_url)
        else:
            isbn = cand.get("isbn", "")
            img_url = f"https://covers.openlibrary.org/b/isbn/{isbn}-L.jpg?default=false"
            img = download_image(img_url)
            if img is None:
                info = fetch_tiki_cover(title, author, fetch_reviews=False)
                if info:
                    img_url = info["image_url"]
                    img = download_image(img_url)

        saved_path = ""
        size_str = ""
        if img is not None:
            trimmed = trim_uniform_borders(img)
            out_file = cand_dir / f"{slug}.jpg"
            trimmed.save(out_file, quality=92)
            saved_path = str(out_file)
            size_str = f"{trimmed.width}x{trimmed.height}"
            saved_covers.append(out_file)

        # Download review camera photos for inspection
        for r_idx, r_url in enumerate(review_urls, start=1):
            r_img = download_image(r_url)
            if r_img is not None:
                r_path = rev_dir / f"{slug}_rev{r_idx}.jpg"
                r_img.save(r_path, quality=90)
                saved_reviews.append(r_path)

        rec = {
            **cand,
            "google_books_ok": gb_ok,
            "google_books_rank": gb_rank,
            "google_books_top1": gb_top_title,
            "google_books_err": err or "",
            "isbn": gb_isbn,
            "image_url": img_url,
            "saved_path": saved_path,
            "size": size_str,
        }
        records.append(rec)
        status = "OK" if (gb_ok and saved_path) else ("NO_GB" if not gb_ok else "NO_IMG")
        print(f"[{status:6s}] {slug:34s} | GB_rank={gb_rank} | {size_str:9s} | top1={gb_top_title[:40]}")
        time.sleep(0.15)

    (cand_dir / "metadata.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    sheets = make_contact_sheets(saved_covers, sheet_dir, prefix="covers", cols=5, rows=3)
    rev_sheets = make_contact_sheets(saved_reviews, sheet_dir, prefix="reviews", cols=5, rows=3)
    ok_both = sum(1 for r in records if r["google_books_ok"] and r["saved_path"])
    print(f"\nTổng hợp: {len(saved_covers)}/{len(CANDIDATES)} ảnh tải được | {ok_both} cuốn đạt CẢ Google Books + ảnh bìa.")
    print("Contact sheets:", [str(s) for s in sheets + rev_sheets])


if __name__ == "__main__":
    main()
