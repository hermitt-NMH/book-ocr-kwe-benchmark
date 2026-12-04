"""Fetch batch 2 real book covers politely (Vietnamese calligraphy/handwritten + clean replacements)
and verify Google Books API coverage for each.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from scripts.collect_real_covers import (
    download_image,
    fetch_tiki_cover,
    make_contact_sheets,
    trim_uniform_borders,
)
from src.metrics import is_book_match
from src.search_books import GoogleBooksSearcher

BATCH2: list[dict] = [
    # Remaining Vietnamese artistic & handwritten/calligraphy covers
    {"slug": "23_muon_kiep_nhan_sinh", "title": "Muôn Kiếp Nhân Sinh", "author": "Nguyên Phong", "group": "art_vi", "source": "tiki"},
    {"slug": "24_nghe_thuat_tinh_te", "title": "Nghệ Thuật Tinh Tế Của Việc Đếch Quan Tâm", "author": "Mark Manson", "group": "art_vi", "source": "tiki"},
    {"slug": "25_tram_nam_co_don", "title": "Trăm Năm Cô Đơn", "author": "Gabriel García Márquez", "group": "art_vi", "source": "tiki"},
    {"slug": "26_suoi_nguon", "title": "Suối Nguồn", "author": "Ayn Rand", "group": "art_vi", "source": "tiki"},
    {"slug": "27_tuoi_tre_dang_gia_bao_nhieu", "title": "Tuổi Trẻ Đáng Giá Bao Nhiêu", "author": "Rosie Nguyễn", "group": "hand_vi", "source": "tiki"},
    {"slug": "28_cay_cam_ngot_cua_toi", "title": "Cây Cam Ngọt Của Tôi", "author": "José Mauro de Vasconcelos", "group": "hand_vi", "source": "tiki"},
    {"slug": "29_toi_thay_hoa_vang_tren_co_xanh", "title": "Tôi Thấy Hoa Vàng Trên Cỏ Xanh", "author": "Nguyễn Nhật Ánh", "group": "hand_vi", "source": "tiki"},
    {"slug": "30_mat_biec", "title": "Mắt Biếc", "author": "Nguyễn Nhật Ánh", "group": "hand_vi", "source": "tiki"},
    {"slug": "31_cho_toi_xin_mot_ve", "title": "Cho Tôi Xin Một Vé Đi Tuổi Thơ", "author": "Nguyễn Nhật Ánh", "group": "hand_vi", "source": "tiki"},
    {"slug": "32_hieu_ve_trai_tim", "title": "Hiểu Về Trái Tim", "author": "Minh Niệm", "group": "hand_vi", "source": "tiki"},
    {"slug": "33_ca_phe_cung_tony", "title": "Cà Phê Cùng Tony", "author": "Tony Buổi Sáng", "group": "hand_vi", "source": "tiki"},
    {"slug": "34_buoc_cham_lai", "title": "Bước Chậm Lại Giữa Thế Gian Vội Vã", "author": "Hae Min", "group": "hand_vi", "source": "tiki"},
    {"slug": "35_chien_binh_cau_vong", "title": "Chiến Binh Cầu Vồng", "author": "Andrea Hirata", "group": "art_vi", "source": "tiki"},
    {"slug": "43_tieu_thuyet_tat_den", "title": "Tắt Đèn", "author": "Ngô Tất Tố", "group": "art_vi", "source": "tiki"},
    {"slug": "44_chi_pheo", "title": "Chí Phèo", "author": "Nam Cao", "group": "art_vi", "source": "tiki"},
    {"slug": "45_dan_ong_sao_hoa", "title": "Đàn Ông Sao Hỏa Đàn Bà Sao Kim", "author": "John Gray", "group": "print_vi", "source": "tiki"},
    # Clean English backups from Open Library
    {"slug": "46_en_to_kill_a_mockingbird", "title": "To Kill a Mockingbird", "author": "Harper Lee", "group": "en", "source": "openlib", "isbn": "9780060935467"},
    {"slug": "47_en_rich_dad_poor_dad", "title": "Rich Dad Poor Dad", "author": "Robert Kiyosaki", "group": "en", "source": "openlib", "isbn": "9781612680194"},
]


def main() -> None:
    cand_dir = ROOT / "cache" / "cover_candidates"
    rev_dir = ROOT / "cache" / "review_candidates"
    sheet_dir = ROOT / "cache" / "sheets"
    searcher = GoogleBooksSearcher(cache_path=ROOT / "cache" / "google_books_cache.json", provider="google")

    records: list[dict] = []
    saved_covers: list[Path] = []
    saved_reviews: list[Path] = []

    for cand in BATCH2:
        slug = cand["slug"]
        title = cand["title"]
        author = cand["author"]

        books, _, err = searcher.search(f"{title} {author}", max_results=3)
        gb_ok = False
        gb_rank = 0
        gb_isbn = cand.get("isbn", "")
        gb_top = books[0].title if books else ""
        for idx, b in enumerate(books[:3], start=1):
            if is_book_match(b, gold_title=title, gold_author=author, gold_isbn=gb_isbn):
                gb_ok = True
                gb_rank = idx
                if not gb_isbn:
                    gb_isbn = b.isbn_13 or b.isbn_10
                break

        img = None
        img_url = ""
        review_urls: list[str] = []
        if cand["source"] == "tiki":
            time.sleep(1.4)
            info = fetch_tiki_cover(title, author, fetch_reviews=True)
            if info:
                img_url = info["image_url"]
                review_urls = info["review_urls"]
                img = download_image(img_url)
        else:
            isbn = cand.get("isbn", "")
            img_url = f"https://covers.openlibrary.org/b/isbn/{isbn}-L.jpg?default=false"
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

        for r_idx, r_url in enumerate(review_urls[:2], start=1):
            r_img = download_image(r_url)
            if r_img is not None:
                rp = rev_dir / f"{slug}_rev{r_idx}.jpg"
                r_img.save(rp, quality=90)
                saved_reviews.append(rp)

        records.append({
            **cand,
            "google_books_ok": gb_ok,
            "google_books_rank": gb_rank,
            "google_books_top1": gb_top,
            "isbn": gb_isbn,
            "image_url": img_url,
            "saved_path": saved_path,
            "size": size_str,
        })
        st = "OK" if (gb_ok and saved_path) else ("NO_GB" if not gb_ok else "NO_IMG")
        print(f"[{st:6s}] {slug:34s} | GB_rank={gb_rank} | {size_str:9s} | top1={gb_top[:40]}")

    (cand_dir / "metadata_batch2.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    if saved_covers:
        print("Batch2 cover sheets:", make_contact_sheets(saved_covers, sheet_dir, prefix="covers_b2", cols=5, rows=4))
    if saved_reviews:
        print("Batch2 review sheets:", make_contact_sheets(saved_reviews, sheet_dir, prefix="reviews_b2", cols=5, rows=3))


if __name__ == "__main__":
    main()
