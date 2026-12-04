"""Vietnamese & English stopwords plus book-cover noise filters."""

from __future__ import annotations

import re
import unicodedata

# Common Vietnamese stopwords (for RAKE, TextRank, token evaluation)
VI_STOPWORDS: set[str] = {
    "và", "của", "là", "có", "cho", "với", "trong", "trên", "từ", "đến", "để",
    "được", "các", "những", "một", "như", "khi", "đã", "đang", "sẽ", "không",
    "này", "đó", "ấy", "nào", "tại", "bởi", "về", "vào", "ra", "lên", "xuống",
    "theo", "qua", "cùng", "nhưng", "mà", "hoặc", "hay", "nếu", "thì", "vì",
    "do", "nên", "rằng", "cũng", "chỉ", "rất", "quá", "hơn", "nhất", "còn",
    "lại", "nhiều", "ít", "mọi", "tất", "cả", "đều", "tự", "mình", "ta", "tôi",
    "bạn", "chúng", "họ", "nó", "người", "cách", "làm", "gì", "sao", "ở", "đây",
    "kia", "đâu", "lúc", "sau", "trước", "giữa", "bằng", "nhờ", "dù", "tuy",
    "vẫn", "đừng", "hãy", "vừa", "mới", "chưa", "phải", "cần", "muốn", "biết",
    "thấy", "đi", "lấy", "đưa", "nhận", "mang", "gồm", "gọi", "tên", "cuốn",
    "quyển", "sách", "tập", "phần", "chương",
}

EN_STOPWORDS: set[str] = {
    "a", "an", "the", "and", "or", "but", "if", "in", "on", "at", "to", "for",
    "of", "by", "with", "from", "as", "is", "are", "was", "were", "be", "been",
    "being", "have", "has", "had", "do", "does", "did", "will", "would", "shall",
    "should", "can", "could", "may", "might", "must", "that", "this", "these",
    "those", "it", "its", "he", "she", "they", "we", "you", "i", "me", "my",
    "your", "his", "her", "our", "their", "not", "no", "so", "than", "too",
    "very", "just", "about", "into", "over", "after", "before", "between",
    "through", "during", "without", "within", "along", "across", "book", "books",
}

ALL_STOPWORDS: set[str] = VI_STOPWORDS | EN_STOPWORDS

# Book-cover marketing / publisher / translator noise phrases (accent-insensitive matching)
BOOK_COVER_NOISE_PHRASES: list[str] = [
    # Publishers & imprints
    "nha xuat ban", "nxb", "first news", "nha nam", "thaihabooks", "thai ha",
    "alpha books", "alphabooks", "skybooks", "sky books", "kim dong", "phuong nam",
    "fahasa", "tiki", "tri viet", "minh long", "dong a", "bach viet", "saigon books",
    "van hoc", "hoi nha van", "the gioi", "lao dong", "thanh nien", "dan tri",
    "hong duc", "tong hop", "cong thuong", "phu nu", "tre", "penguin", "harpercollins",
    "random house", "simon schuster", "macmillan", "vintage", "bloomsbury",
    # Marketing / sales blurbs
    "da ban", "trieu ban", "nghin ban", "van ban", "copies sold", "million copies",
    "bestseller", "best seller", "new york times", "amazon", "goodreads",
    "tai ban", "an ban", "phien ban", "dac biet", "gioi han", "bo sung",
    "in lan thu", "xuat ban", "ban quyen", "doc quyen", "chinh hang",
    "tac gia cuon", "tac gia cua", "author of", "from the author", "foreword by",
    "introduction by", "translated by", "nguoi dich", "bien dich", "hieu dinh",
    "dich gia", "tuyen chon", "gioi thieu", "loi tua", "loi noi dau",
    "internationally", "worldwide", "international bestseller", "national bestseller",
    "wall street journal", "sunday times", "usa today", "award winner",
    "giai thuong", "sach ban chay", "ban chay nhat", "kiet tac",
    # Web / price / barcode artifacts
    "gia bia", "vnd", "vnđ", "isbn", "www.", "http", ".com", ".vn",
]

# Regex patterns for lines that are almost certainly noise on a book cover
BOOK_COVER_NOISE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"^\s*[\d\s.,:/\-+#*$€£₫]+\s*$"),  # pure numbers / prices / barcodes
    re.compile(r"\b\d{1,3}([.,]\d{3})+\s*(đ|d|vnd|vnđ)?\b", re.IGNORECASE),  # e.g. 100.000đ
    re.compile(r"\b\d+\s*(triệu|trieu|nghìn|nghin|vạn|van|million|thousand)\s*(bản|ban|copies)\b", re.IGNORECASE),
    re.compile(r"\b(tái bản|tai ban)\s*(lần|lan)?\s*(thứ|thu)?\s*\d*\b", re.IGNORECASE),
    re.compile(r"\b(dịch|dich)\s*$", re.IGNORECASE),  # trailing "ĐỖ CA SƠN dịch"
    re.compile(r"^\s*(người dịch|nguoi dich|dịch giả|dich gia|biên dịch|bien dich)\b", re.IGNORECASE),
    re.compile(r"^\s*(nxb|nhà xuất bản|nha xuat ban)\b", re.IGNORECASE),
    re.compile(r"\b(tác giả cuốn|tac gia cuon|author of|from the author)\b", re.IGNORECASE),
    re.compile(r"(https?://|www\.|\.[a-z]{2,3}/)", re.IGNORECASE),
]


def strip_accents(text: str) -> str:
    """Convert Vietnamese/Unicode string to lowercase ASCII for robust matching."""
    text = text.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", text)
    ascii_str = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return ascii_str.lower()


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def is_noise_line(text: str) -> tuple[bool, str]:
    """Return (is_noise, reason) for a single OCR text block on a book cover."""
    cleaned = normalize_whitespace(text)
    if len(cleaned) <= 1:
        return True, "too_short"

    # Drop strings with very few alphanumeric characters (OCR garbage like "| / _ ~")
    alnum_count = sum(ch.isalnum() for ch in cleaned)
    if alnum_count < 2 or (alnum_count / max(len(cleaned), 1)) < 0.4:
        return True, "low_alnum_ratio"

    for pat in BOOK_COVER_NOISE_PATTERNS:
        if pat.search(cleaned):
            return True, f"regex:{pat.pattern[:30]}"

    ascii_low = strip_accents(cleaned)
    for phrase in BOOK_COVER_NOISE_PHRASES:
        # Match whole phrase boundary to avoid false positives (e.g., "tre" inside "tuoi tre")
        if re.search(rf"(?:^|\W){re.escape(phrase)}(?:$|\W)", ascii_low):
            # Special safeguard: "tre" alone only counts as noise if it's the exact line or near "nxb"
            if phrase == "tre" and ascii_low.strip() not in {"tre", "nxb tre", "nha xuat ban tre"}:
                continue
            return True, f"stoplist:{phrase}"

    return False, ""
