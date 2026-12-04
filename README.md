# Hệ thống thực nghiệm OCR × KWE tìm kiếm sách bằng hình ảnh

Dự án cài đặt hoàn chỉnh pipeline 4 bước (Ảnh bìa → OCR → Lọc cỡ chữ + KWE → Google Books API) và bộ khung đánh giá ma trận **5 OCR × 5 KWE = 25 tổ hợp** (chi phí 0đ, không cần thẻ thanh toán quốc tế).

## 1. Bộ công cụ đã tích hợp

| Nhóm | 5 công cụ chính | Tùy chọn bổ sung |
| :--- | :--- | :--- |
| **OCR** | `tesseract`, `easyocr`, `paddleocr`, `vietocr` (PaddleOCR detect + VietOCR), `ocrspace` (Cloud API miễn phí không cần thẻ) | `surya` (Multilingual GPU OCR, tải weights ~1.3GB ở lần đầu) |
| **KWE** | `rake` (kèm stopwords Việt/Anh), `yake`, `textrank` (PageRank hỗ trợ Unicode), `keybert` (SBERT đa ngôn ngữ), `ner` (Vietnamese Electra Transformer NER) | `underthesea_ner`, `spacy_ner` |
| **Lọc bố cục** | Xếp hạng theo chiều cao khung chữ (bounding box), gộp tiêu đề nhiều dòng, loại trừ NXB / dịch giả / giá bìa / slogan | Bật/tắt dễ dàng để chạy ablation study |
| **Tìm kiếm** | Google Books API (có cache JSON cục bộ để không gọi lặp) | |
| **Chỉ số chấm** | OCR: `CER`, `WER` (có dấu & không dấu) · KWE: `Precision`, `Recall`, `F1` · Hệ thống: `Top-1`, `Top-3 Accuracy` | Xuất tự động CSV, JSON, bảng Markdown |

## 2. Cấu trúc thư mục

```text
book-ocr-kwe-benchmark/
├── app.py                        # Giao diện Web tương tác (Streamlit)
├── run_benchmark.py              # Chạy thực nghiệm 5x5 = 25 tổ hợp qua CLI
├── scripts/
│   └── generate_sample_covers.py # Tạo 3 ảnh bìa sách mẫu để kiểm thử nhanh
├── data/
│   ├── images/                   # Chép 30 ảnh bìa sách chụp thật vào đây
│   └── ground_truth.csv          # Đáp án gõ tay (tên sách, tác giả, ISBN, toàn bộ text, từ khóa)
├── src/
│   ├── ocr/                      # Wrapper cho 5+1 công cụ OCR
│   ├── kwe/                      # Wrapper cho 5+1 công cụ KWE
│   ├── layout_filter.py          # Lọc theo cỡ chữ + danh sách loại trừ + re-ranking
│   ├── search_books.py           # Google Books API client + cache
│   ├── metrics.py                # CER, WER, Precision, Recall, F1, Top-1/Top-3
│   ├── pipeline.py               # Pipeline 4 bước hoàn chỉnh
│   └── visualize.py              # Vẽ bounding box lên bìa sách
├── results/                      # Bảng kết quả CSV, JSON và report_tables.md
└── cache/                        # Cache phản hồi Google Books API
```

## 3. Cách chạy

Mở PowerShell tại thư mục dự án và kích hoạt môi trường Python 3.12:

```powershell
.\.venv\Scripts\Activate.ps1
```

### A. Mở giao diện Web để thử ảnh trực tiếp & xem khung bounding box
```powershell
streamlit run app.py
```

### B. Chạy thực nghiệm hàng loạt qua dòng lệnh (CLI)
```powershell
# Chạy toàn bộ 5 OCR x 5 KWE = 25 tổ hợp (có lọc cỡ chữ)
python run_benchmark.py

# Chạy so sánh đối chứng (Ablation): CÓ lọc cỡ chữ vs KHÔNG lọc cỡ chữ
python run_benchmark.py --ablation

# Chạy thử nhanh một vài tổ hợp
python run_benchmark.py --ocr tesseract,paddleocr,vietocr --kwe yake,keybert,underthesea_ner
```

## 4. Lấy Google Books API Key miễn phí (không cần thẻ Visa)
1. Vào [Google Cloud Console](https://console.cloud.google.com/) → tạo Project mới.
2. Vào **APIs & Services → Library** → tìm **Books API** → bấm **Enable**.
3. Vào **APIs & Services → Credentials → + Create Credentials → API Key**.
4. Sao chép `.env.example` thành `.env` và dán key vào `GOOGLE_BOOKS_API_KEY=...`.

## 5. Chuẩn bị bộ dữ liệu 30 ảnh bìa sách của bạn
1. Chép 30 ảnh bìa đã cắt gọn vào `data/images/`.
2. Cập nhật `data/ground_truth.csv` với các cột:
   - `image_file`: tên file ảnh trong `data/images/`
   - `gold_title`: tên sách chuẩn
   - `gold_author`: tác giả chuẩn
   - `gold_isbn`: ISBN-13/10 (tùy chọn, nếu có sẽ chấm chính xác tuyệt đối)
   - `gold_full_text`: toàn bộ chữ trên bìa (dùng chấm CER/WER)
   - `gold_keywords`: các từ khóa chuẩn cách nhau bởi dấu `;` (vd: `Nhà Giả Kim;Paulo Coelho`)
