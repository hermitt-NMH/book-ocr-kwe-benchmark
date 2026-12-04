"""Fetch clean official book covers from Nhã Nam (/products/), NXB Trẻ, First News,
and Tiki single-request bestseller catalog (zero hammering).
"""

from __future__ import annotations

import io
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.collect_real_covers import make_contact_sheets, trim_uniform_borders

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

TARGETS: list[dict] = [
    {"slug": "27_tuoi_tre_dang_gia_bao_nhieu", "title": "Tuổi Trẻ Đáng Giá Bao Nhiêu", "author": "Rosie Nguyễn", "group": "hand_vi", "site": "nhanam"},
    {"slug": "28_cay_cam_ngot_cua_toi", "title": "Cây Cam Ngọt Của Tôi", "author": "José Mauro de Vasconcelos", "group": "hand_vi", "site": "nhanam"},
    {"slug": "17_rung_na_uy_clean", "title": "Rừng Na Uy", "author": "Haruki Murakami", "group": "art_vi", "site": "nhanam"},
    {"slug": "25_tram_nam_co_don", "title": "Trăm Năm Cô Đơn", "author": "Gabriel García Márquez", "group": "art_vi", "site": "nhanam"},
    {"slug": "35_chien_binh_cau_vong", "title": "Chiến Binh Cầu Vồng", "author": "Andrea Hirata", "group": "art_vi", "site": "nhanam"},
    {"slug": "18_khong_gia_dinh_clean", "title": "Không Gia Đình", "author": "Hector Malot", "group": "art_vi", "site": "nhanam"},
    {"slug": "21_so_do_clean", "title": "Số Đỏ", "author": "Vũ Trọng Phụng", "group": "art_vi", "site": "nhanam"},
    {"slug": "43_tieu_thuyet_tat_den", "title": "Tắt Đèn", "author": "Ngô Tất Tố", "group": "art_vi", "site": "nhanam"},
    {"slug": "44_chi_pheo", "title": "Chí Phèo", "author": "Nam Cao", "group": "art_vi", "site": "nhanam"},
    {"slug": "29_toi_thay_hoa_vang_tren_co_xanh", "title": "Tôi Thấy Hoa Vàng Trên Cỏ Xanh", "author": "Nguyễn Nhật Ánh", "group": "hand_vi", "site": "nxbtre"},
    {"slug": "30_mat_biec", "title": "Mắt Biếc", "author": "Nguyễn Nhật Ánh", "group": "hand_vi", "site": "nxbtre"},
    {"slug": "31_cho_toi_xin_mot_ve", "title": "Cho Tôi Xin Một Vé Đi Tuổi Thơ", "author": "Nguyễn Nhật Ánh", "group": "hand_vi", "site": "nxbtre"},
    {"slug": "33_ca_phe_cung_tony", "title": "Cà Phê Cùng Tony", "author": "Tony Buổi Sáng", "group": "hand_vi", "site": "nxbtre"},
    {"slug": "23_muon_kiep_nhan_sinh", "title": "Muôn Kiếp Nhân Sinh", "author": "Nguyên Phong", "group": "art_vi", "site": "firstnews"},
    {"slug": "32_hieu_ve_trai_tim", "title": "Hiểu Về Trái Tim", "author": "Minh Niệm", "group": "hand_vi", "site": "firstnews"},
    {"slug": "24_nghe_thuat_tinh_te", "title": "Nghệ Thuật Tinh Tế Của Việc Đếch Quan Tâm", "author": "Mark Manson", "group": "art_vi", "site": "nhanam"},
    {"slug": "34_buoc_cham_lai", "title": "Bước Chậm Lại Giữa Thế Gian Vội Vã", "author": "Hae Min", "group": "hand_vi", "site": "nhanam"},
    {"slug": "45_dan_ong_sao_hoa", "title": "Đàn Ông Sao Hỏa Đàn Bà Sao Kim", "author": "John Gray", "group": "print_vi", "site": "firstnews"},
]


def _download(url: str, referer: str = "") -> Image.Image | None:
    try:
        hdr = dict(HEADERS)
        if referer:
            hdr["Referer"] = referer
        r = requests.get(url, headers=hdr, timeout=15)
        if r.status_code != 200 or len(r.content) < 3000:
            return None
        img = Image.open(io.BytesIO(r.content)).convert("RGB")
        if min(img.size) < 160:
            return None
        return img
    except Exception:
        return None


def _pick_bizweb_product(base_url: str, query: str) -> str | None:
    for param_name in ("query", "q"):
        try:
            r = requests.get(f"{base_url}/search", params={param_name: query, "type": "product"}, headers=HEADERS, timeout=12)
            if r.status_code != 200:
                continue
            # Strictly match /products/ CDN images (skip /themes/.../assets/)
            matches = re.findall(
                r"(?:https?:)?//(?:bizweb\.dktcdn\.net|product\.hstatic\.net)/[^\s\"'<>]*products/[^\s\"'<>]+\.(?:jpg|jpeg|png|webp)",
                r.text,
            )
            for m in matches:
                u = ("https:" + m) if m.startswith("//") else m
                u = re.sub(r"/thumb/[^/]+/", "/", u)
                return u
        except Exception:
            continue
    return None


def _pick_nxbtre_book(query: str) -> tuple[str | None, str]:
    try:
        r = requests.get("https://www.nxbtre.com.vn/tim-kiem", params={"q": query}, headers=HEADERS, timeout=12)
        if r.status_code != 200:
            return None, ""
        soup = BeautifulSoup(r.text, "html.parser")
        for img in soup.select("img"):
            src = img.get("data-src") or img.get("src") or ""
            if "Images/Book/" in src or "images/book/" in src.lower():
                full = src if src.startswith("http") else urljoin("https://www.nxbtre.com.vn/", src)
                # Keep original URL (and also return nxbtre_full version to try first)
                return full, "https://www.nxbtre.com.vn/"
    except Exception:
        pass
    return None, ""


def _pick_fahasa(query: str) -> str | None:
    try:
        r = requests.get(
            "https://www.fahasa.com/searchengine/index/index/",
            params={"q": query},
            headers=HEADERS,
            timeout=12,
        )
        if r.status_code != 200:
            return None
        matches = re.findall(r"https://cdn0\.fahasa\.com/media/catalog/product/[^\s\"'<>]+\.(?:jpg|jpeg|png)", r.text)
        for m in matches:
            if "banner" not in m.lower() and "icon" not in m.lower():
                return m
    except Exception:
        pass
    return None


def main() -> None:
    cand_dir = ROOT / "cache" / "cover_candidates"
    sheet_dir = ROOT / "cache" / "sheets"
    saved: list[Path] = []
    results: list[dict] = []

    for item in TARGETS:
        slug = item["slug"]
        title = item["title"]
        site = item["site"]
        url = None
        ref = ""

        if site == "nhanam":
            url = _pick_bizweb_product("https://nhanam.vn", title)
            ref = "https://nhanam.vn/"
        elif site == "nxbtre":
            url, ref = _pick_nxbtre_book(title)
            if url and "nxbtre_thumb_" in url:
                # Try higher-res full image first, fall back to original
                hi = url.replace("nxbtre_thumb_", "nxbtre_full_")
                if _download(hi, ref) is not None:
                    url = hi
        elif site == "firstnews":
            url = _pick_bizweb_product("https://firstnews.com.vn", title)
            ref = "https://firstnews.com.vn/"

        img = _download(url, ref) if url else None
        if img is None:
            url = _pick_fahasa(title)
            ref = "https://www.fahasa.com/"
            img = _download(url, ref) if url else None
        if img is None and site != "nhanam":
            url = _pick_bizweb_product("https://nhanam.vn", title)
            ref = "https://nhanam.vn/"
            img = _download(url, ref) if url else None

        saved_path = ""
        size_str = ""
        if img is not None:
            trimmed = trim_uniform_borders(img)
            out_p = cand_dir / f"{slug}.jpg"
            trimmed.save(out_p, quality=92)
            saved.append(out_p)
            saved_path = str(out_p)
            size_str = f"{trimmed.width}x{trimmed.height}"

        results.append({**item, "image_url": url or "", "saved_path": saved_path, "size": size_str})
        print(f"[{'OK' if saved_path else 'MISS':4s}] {slug:34s} | {size_str:9s} | {str(url)[:70]}")
        time.sleep(0.35)

    (cand_dir / "metadata_publishers.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    if saved:
        sheets = make_contact_sheets(saved, sheet_dir, prefix="covers_pub", cols=5, rows=4)
        print("Publisher sheets:", [str(s) for s in sheets])


if __name__ == "__main__":
    main()
