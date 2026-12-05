# BÁO CÁO ĐỒ ÁN: HỆ THỐNG TÌM KIẾM SÁCH BẰNG HÌNH ẢNH SỬ DỤNG OCR VÀ TRÍCH XUẤT TỪ KHÓA (KWE)

- **Bản demo trực tuyến (Vercel):** https://book-ocr-kwe-benchmark.vercel.app
- **Mã nguồn & dữ liệu thực nghiệm (GitHub):** https://github.com/hermitt-NMH/book-ocr-kwe-benchmark

---

# CHƯƠNG 1: GIỚI THIỆU

## 1.1. Lĩnh vực ứng dụng

Trong thực tế tại nhà sách, thư viện hoặc khi bắt gặp một cuốn sách trên mạng xã hội, người dùng thường muốn tra cứu nhanh thông tin cuốn sách (tác giả, nhà xuất bản, mã ISBN, tóm tắt, giá bán) mà không cần gõ tay toàn bộ tên sách. Bài toán tìm kiếm thông tin bằng hình ảnh vật thể có chứa văn bản (Scene Text Retrieval) giải quyết trực tiếp nhu cầu này tương tự trải nghiệm của Google Lens.

Đồ án chọn **lĩnh vực Sách (Book Cover Retrieval)** làm miền ứng dụng trọng tâm vì ba lý do thực tiễn và khoa học:

1. **Tính định danh rõ ràng:** Hầu hết bìa sách đều chứa hai thực thể cốt lõi là **tên sách** và **tên tác giả**, đủ để xác định duy nhất một đầu sách cùng mã chuẩn quốc tế **ISBN**.
2. **Độ khó đa dạng, sát thực tế cho OCR và NLP:** Bìa sách là bài toán *Scene Text* điển hình — pha trộn chữ in phẳng, font nghệ thuật, chữ viết tay/thư pháp uốn cong, chữ xoay dọc, nền nhiều màu sắc, ánh sáng lóa khi chụp bằng điện thoại, đồng thời chứa nhiều đoạn văn bản gây nhiễu (tên nhà xuất bản, tên dịch giả, slogan quảng cáo *"Đã bán 200.000 bản"*, lời khen nhắc tên tác phẩm khác của tác giả).
3. **Khả năng kiểm chứng khách quan end-to-end:** Hệ thống có thể đối chiếu trực tiếp kết quả truy vấn qua **Google Books API** (miễn phí, không cần thẻ thanh toán quốc tế) trả về tên sách, tác giả và mã ISBN để chấm độ chính xác Top-1 / Top-3 một cách minh bạch.

---

## 1.2. Kiến trúc hệ thống và Cách thức vận hành

### Vai trò của OCR và KWE
- **OCR (Optical Character Recognition — Nhận dạng ký tự quang học):** Chuyển đổi các vùng chữ trên ảnh bìa sách thành văn bản số cùng tọa độ khung bao (*Bounding Box* `[x1, y1, x2, y2]`) của từng dòng chữ.
- **KWE (Keyword Extraction — Trích xuất từ khóa):** Kỹ thuật Xử lý ngôn ngữ tự nhiên (NLP — *Natural Language Processing*) rút gọn văn bản dài hoặc nhiều nhiễu thành 2–3 cụm từ khóa đại diện nhất làm truy vấn tìm kiếm.

### Xử lý nhiễu trong quá trình truyền dữ liệu từ OCR sang KWE
Một thách thức lớn của hệ thống là **lan truyền lỗi và nhiễu bố cục từ OCR sang KWE**:
- **Nhiễu nhận dạng (OCR noise):** Mất hoặc sai dấu tiếng Việt (ví dụ `CHIẾN THẮNG` → `CHIEN THANG`), tách rời từ trên cùng một dòng hoặc dính chữ, sinh ký tự rác ở vùng đồ họa.
- **Nhiễu ngữ nghĩa miền sách (Cover layout noise):** Ngay cả khi OCR đọc đúng 100%, văn bản bìa sách vẫn lẫn nhiều thông tin phụ (*"NXB Hội Nhà Văn"*, *"Xuân Huy dịch"*, *"Tác giả cuốn Think and Grow Rich"*, *"Tái bản lần thứ 18"*). Nếu truyền thẳng chuỗi văn bản thô sang KWE, các thuật toán KWE truyền thống (vốn thiết kế cho văn bản dài nhiều đoạn) dễ chọn nhầm tên dịch giả, tên nhà xuất bản hoặc tên cuốn sách khác in kèm trên bìa.

Để giải quyết triệt để vấn đề này, hệ thống được thiết kế gồm **5 khối xử lý nối tiếp**, trong đó trọng tâm là **Tầng cầu nối xử lý nhiễu (OCR → KWE Layout Bridge)** khai thác thông tin hình học của ảnh bìa:

![Kiến trúc hệ thống tìm kiếm sách bằng hình ảnh](charts/06_architecture_pipeline.png)

1. **Ảnh đầu vào:** Người dùng chụp hoặc tải ảnh bìa sách (tự chuẩn hóa hướng EXIF và nén tối ưu dưới 900 KB khi gọi API trực tuyến).
2. **Best OCR:** Công cụ OCR tốt nhất (được chọn từ Chương 2) đọc chữ và xuất đồng thời văn bản lẫn tọa độ *Bounding Box* của từng dòng.
3. **Tầng cầu nối xử lý nhiễu (Layout Bridge):**
   - *Gộp từ cùng hàng ngang:* Ghép các hộp chữ nằm cùng dòng thị giác bị OCR cắt rời.
   - *Lọc danh sách loại trừ miền sách (Stoplist & Regex):* Loại bỏ NXB, dịch giả, giá tiền, số lượng bản in, câu giới thiệu *"Tác giả cuốn..."*.
   - *Xếp hạng theo chiều cao Bounding Box & gộp tiêu đề nhiều dòng:* Ưu tiên các khối chữ có kích thước lớn nhất (tối thiểu ≥ 35% chiều cao khối lớn nhất, giữ tối đa 5 khối để bao phủ cả tên sách lẫn tên tác giả lớn).
   - *Chấm điểm lai (Hybrid Re-ranking):* Kết hợp trọng số cỡ chữ và điểm số của KWE (`0.55 × Layout + 0.45 × KWE`).
4. **Best KWE:** Rút gọn thành truy vấn sạch, loại bỏ từ trùng lặp (tối đa 12 từ).
5. **Tra cứu Google Books API:** Gửi truy vấn và trả về Top-3 đầu sách kèm ảnh bìa, tác giả, nhà xuất bản và mã ISBN.

---

# CHƯƠNG 2: KHẢO SÁT VÀ ĐÁNH GIÁ OCR – KWE

Để tránh sai lầm kết nối cảm tính giữa các công cụ, Chương 2 tiến hành **đánh giá độc lập** hai thành phần: **Phần A (5 công cụ OCR)** và **Phần B (5 công cụ KWE)**, đối chiếu trực tiếp kết quả máy (AI) với tập dữ liệu chuẩn do **con người gán nhãn**.

---

## PHẦN A — ĐÁNH GIÁ CÁC CÔNG CỤ OCR

### 2.1. Các công cụ / mô hình OCR đã chọn

Nhóm lựa chọn 5 công cụ OCR miễn phí (ngân sách 0 đồng, không yêu cầu thẻ thanh toán quốc tế), đại diện đầy đủ từ OCR truyền thống, Deep Learning mã nguồn mở chuyên/đa ngôn ngữ đến Cloud API:

| STT | Công cụ OCR | Loại & Kiến trúc | Hỗ trợ tiếng Việt | Đặc điểm nổi bật |
| :---: | :--- | :--- | :---: | :--- |
| 1 | **Tesseract 5** (`vie+eng`) | Offline CPU (LSTM truyền thống) | Có (`vie.traineddata`) | Nhẹ, nhanh trên tài liệu scan phẳng; yếu với font nghệ thuật, nền phức tạp và chữ nghiêng. |
| 2 | **EasyOCR** (`vi+en`) | Offline GPU/CPU (CRAFT + CRNN) | Có | Chạy rất nhanh trên GPU (RTX 5070), đọc tốt ảnh tự nhiên, tách khoảng trắng ổn định. |
| 3 | **PaddleOCR** (`PP-OCRv6`) | Offline CPU/ONNX (DBNet + SVTR) | Qua model Latin chung | Phát hiện khung chữ (Bounding Box) rất chính xác; mô hình nhận diện Latin mặc định đôi khi rụng dấu kép tiếng Việt. |
| 4 | **PaddleOCR Detect + VietOCR** | Offline GPU/CPU (2 giai đoạn: DBNet + `vgg_transformer`) | Chuyên sâu Tiếng Việt | Kết hợp điểm mạnh phát hiện vùng chữ của PaddleOCR với bộ nhận diện chuyên trị dấu tiếng Việt của VietOCR. |
| 5 | **OCR.space (Engine 2)** | Cloud API miễn phí (25.000 lượt/tháng, không thẻ) | Tốt (`language=auto`, Engine 2) | Thay thế miễn phí cho Google Cloud Vision; hỗ trợ tiếng Việt có dấu và trả về tọa độ khung chữ (`TextOverlay`). |

---

### 2.2. Tập dữ liệu thực nghiệm (Dataset)

Tập dữ liệu gồm **30 ảnh bìa sách thật** thu thập từ các nhà sách và nhà xuất bản uy tín (Tiki gồm cả ảnh chụp thực tế bằng điện thoại của người mua, Nhã Nam, NXB Trẻ, Open Library). Toàn bộ ảnh đã được **kiểm tra trực quan và cắt gọn chỉ giữ lại phần bìa sách** (loại bỏ hoàn toàn khung quảng cáo, logo sàn thương mại điện tử và chú thích trang web).

Tập dữ liệu được phân tầng thành **4 nhóm độ khó** (24 sách tiếng Việt + 6 sách tiếng Anh) và **100% (30/30 cuốn)** đã được xác minh tồn tại trong Top-3 của Google Books API (29/30 ở Top-1):

| Nhóm độ khó | Số lượng | Đặc điểm điển hình | Ví dụ đầu sách |
| :--- | :---: | :--- | :--- |
| **Nhóm 1:** In thẳng & Ảnh chụp thật (VN) | 8 | Font in rõ ràng, ảnh chụp điện thoại nghiêng/ánh sáng tự nhiên, kèm tem bestseller | *Chiến Thắng Con Quỷ Trong Bạn*, *Tư Duy Nhanh Và Chậm*, *Sapiens* (ảnh chụp trên bàn) |
| **Nhóm 2:** Font nghệ thuật & Nền phức tạp (VN) | 9 | Nền màu nước, nền tối chữ nhỏ, chữ xoay dọc 90°, chữ bị hình che đè | *Nhà Giả Kim* (ảnh chụp có lóa sáng), *Rừng Na Uy*, *Giết Con Chim Nhại*, *Bố Già*, *Dế Mèn* |
| **Nhóm 3:** Viết tay, Thư pháp & Bố cục khó (VN) | 7 | Chữ thư pháp uốn cong, chữ vòng cung, nét cọ viết tay, tên tác giả to gấp đôi tên sách | *Tuổi Trẻ Đáng Giá Bao Nhiêu*, *Cây Cam Ngọt Của Tôi*, *Mắt Biếc*, *Cà Phê Cùng Tony* |
| **Nhóm 4:** Sách Tiếng Anh (EN) | 6 | Kiểm chứng tính đa ngôn ngữ, chữ tương phản thấp, có lời khen của tác giả khác | *Atomic Habits*, *The Alchemist*, *1984*, *The Psychology of Money*, *Deep Work* |

Mỗi ảnh được gán nhãn thủ công hai cột đáp án chuẩn trong `data/ground_truth.csv`:
- `gold_full_text`: toàn bộ văn bản in trên bìa do con người đọc và gõ lại chính xác (dùng chấm OCR).
- `gold_keywords`: danh sách từ khóa truy vấn chuẩn của con người (dùng chấm KWE).

---

### 2.3. Độ đo đánh giá giữa Con người và AI cho OCR

Khi so sánh văn bản do AI OCR đọc ra ($H$) với văn bản chuẩn do con người gõ ($R$), việc so khớp chuỗi cứng (`H == R`) không phản ánh đúng bản chất vì chỉ sai một dấu thanh hoặc thừa một khoảng trắng sẽ bị tính 0 điểm. Do đó, hệ thống chuẩn hóa chữ thường, loại bỏ dấu câu/khoảng trắng thừa rồi áp dụng hai độ đo chuẩn dựa trên **khoảng cách chỉnh sửa Levenshtein** (tính bằng thư viện `jiwer`):

1. **CER (Character Error Rate — Tỷ lệ lỗi ký tự, càng thấp càng tốt):**
   $$\text{CER} = \frac{S_c + D_c + I_c}{N_c}$$
   Trong đó $S_c, D_c, I_c$ lần lượt là số ký tự bị thay thế, bị xóa và bị chèn thêm so với văn bản chuẩn của con người có độ dài $N_c$ ký tự.

2. **WER (Word Error Rate — Tỷ lệ lỗi từ, càng thấp càng tốt):**
   $$\text{WER} = \frac{S_w + D_w + I_w}{N_w}$$
   Đo tỷ lệ từ bị sai, thiếu hoặc thừa so với $N_w$ từ trong văn bản chuẩn.

3. **Đối chiếu có dấu và không dấu:** Với tiếng Việt, báo cáo ghi nhận đồng thời **CER/WER có dấu** (phản ánh độ chính xác nhận diện dấu thanh tiếng Việt) và **CER/WER không dấu** (phản ánh khả năng đọc khung chữ cái gốc khi tìm kiếm trên Google Books vốn có thể chịu lỗi mất dấu).

---

### 2.4. Kết quả thực nghiệm OCR

#### Bảng tổng hợp hiệu năng 5 công cụ OCR trên 30 ảnh bìa thật (0 lỗi)

| Hạng | Công cụ OCR | CER (có dấu) | WER (có dấu) | CER (không dấu) | WER (không dấu) | Thời gian TB/ảnh | Số lỗi |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | **OCR.space (Engine 2)** | **30.5%** | **42.3%** | 28.1% | **33.7%** | 2.87s | 0 |
| **2** | **PaddleOCR Detect + VietOCR** | **33.7%** | **53.1%** | 30.9% | 44.4% | 1.59s *(tái dùng box)* | 0 |
| **3** | **PaddleOCR (PP-OCRv6)** | 35.3% | 69.7% | **28.0%** | 44.1% | 11.18s *(CPU)* | 0 |
| **4** | **EasyOCR (`vi+en` GPU)** | 38.2% | 74.2% | 33.7% | 62.4% | **0.64s** *(RTX 5070)* | 0 |
| **5** | **Tesseract 5 (`vie+eng`)** | 61.1% | 90.5% | 57.5% | 83.1% | 1.81s | 0 |

![So sánh CER và WER của 5 công cụ OCR](charts/01_ocr_cer_wer_comparison.png)

![Phân tích lỗi CER của 5 công cụ OCR theo 4 nhóm độ khó](charts/02_ocr_cer_by_difficulty.png)

#### Minh họa đầu ra thực tế của từng công cụ trên 2 bìa đại diện

- **Trường hợp 1 — Bìa chữ in thẳng nền đỏ đậm (`01_chien_thang_con_quy.jpg`):**
  - *Văn bản chuẩn (Con người):* `NAPOLEON HILL | Xuân Huy dịch | CHIẾN THẮNG CON QUỶ TRONG BẠN | OUTWITTING THE DEVIL | Một cuộc đấu trí giành lấy bí mật của tự do và thành công...`
  - **VietOCR** (`CER 5.5%`): `napoleon hill | Xuân Huy dịch | CHIẾN THẮNG | CONQUY | TRONG BAN | outwittingthedevil...` *(đọc dấu tiếng Việt rất tốt nhưng hay dính chữ ở dòng viết hoa liền)*.
  - **PaddleOCR** (`CER 12.8%`): `NAPOLEON HILL | Xuân Huy dich | CHIÉN THÁNG | CON QUÝ | TRONGBAN | OUTWITTING THE DEVIL...` *(rụng một số dấu kép tiếng Việt)*.
  - **OCR.space Engine 2** (`CER 13.4%`): `NAPOLEON HILL | Xuân Huy dịch | CHIẾN THẮNG | CON QUÝ | TRONG BẠN | OUTWITTING THE DEVIL | Một cuộc đấu trí giành lẩy bí mật...` *(giữ dấu và khoảng trắng rất cân bằng)*.
  - **EasyOCR** (`CER 17.1%`): `N A P 0 LE0 N | HILL | Xuân | Huy | dịch | CHIẾN THẮNG | CON QUỶ | TRONG | BAN...` *(tách từ tốt nhưng dễ nhầm `O` thành `0` ở chữ giãn rộng)*.
  - **Tesseract 5** (`CER 21.3%`): `NAPOLEON HILL | Xuân Huy dịch | CHIẾN THẮNG | CON QUY | TRONG BAN | OU IW I TTANG THE DEVIL...` *(lỗi chữ phụ đề và mất dấu)*.

- **Trường hợp 2 — Ca khó thư pháp viết tay uốn cong (`19_tuoi_tre_dang_gia_bao_nhieu.jpg`):**
  - *Văn bản chuẩn (Con người):* `Tuổi trẻ đáng giá bao nhiêu? ROSIE NGUYỄN nhã nam`
  - **OCR.space Engine 2** (`CER 41.7%`): `Tuổi trẻ, | dong gia | bao nhieu | RO SIE` *(công cụ duy nhất đọc được phần lớn tên sách viết tay!)*.
  - **PaddleOCR** (`CER 52.1%`): `Tui tré | dang gia | bao Nhieu | 4日` *(đọc được khung âm tiết nhưng mất dấu và dính ký tự ngoại lai)*.
  - **Tesseract 5** (`CER 70.8%`): `THOM | dat | qe | all | Rosie nal` *(hỏng tên sách)*.
  - **VietOCR** (`CER 85.4%`) và **EasyOCR** (`CER 93.8%`): `nive | dun | 1970` và `Jiné | 28` *(hỏng hoàn toàn do khung chữ uốn cong cắt lệch dòng)*.

#### Kết luận chọn Best OCR (Phần A)
- **Best OCR tổng thể (miễn phí 0đ, Cloud API):** **OCR.space (Engine 2)** — dẫn đầu tuyệt đối cả về CER có dấu (`30.5%`), WER có dấu (`42.3%`) lẫn hiệu năng trên cả 3 nhóm tiếng Việt (đạt CER chỉ `12%` ở nhóm in thẳng/ảnh chụp và đọc được cả chữ thư pháp khó).
- **Best OCR chạy 100% Offline:** **PaddleOCR Detect + VietOCR** dẫn đầu về độ chính xác đọc chữ tiếng Việt (`CER 33.7%`, `WER 53.1%`, cải thiện `16.6%` WER so với PaddleOCR mặc định), còn **EasyOCR** dẫn đầu về tốc độ (`0.64s/ảnh` trên GPU). **Tesseract 5** xếp cuối (`CER 61.1%`), sụp đổ trên bìa nghệ thuật (`74% CER`) và chữ viết tay (`65% CER`).

---

## PHẦN B — ĐÁNH GIÁ ĐỘC LẬP CÁC CÔNG CỤ KWE (CON NGƯỜI vs AI)

### 2.5. Các công cụ / mô hình KWE đã chọn

Nhóm lựa chọn 5 công cụ KWE phủ đủ **4 trường phái trích xuất từ khóa** trong NLP:

| STT | Công cụ KWE | Trường phái | Cơ chế hoạt động | Điều chỉnh cho Tiếng Việt |
| :---: | :--- | :--- | :--- | :--- |
| 1 | **RAKE** (`rake-nltk`) | Thống kê | Tách cụm ứng viên tại stopword và dấu câu, chấm điểm theo bậc/tần suất đồng xuất hiện. | Bổ sung bộ từ dừng Tiếng Việt + Tiếng Anh (150+ stopwords). |
| 2 | **YAKE** | Thống kê | Không giám sát, chấm điểm từ theo vị trí, chữ viết hoa, tần suất và độ phân tán. | Thiết lập `lan="vi"`, n-gram 1–3, nghịch đảo điểm để đồng bộ chiều xếp hạng. |
| 3 | **TextRank** (`networkx`) | Đồ thị | Dựng đồ thị đồng xuất hiện từ (cửa sổ 3 từ) và tính trọng số bằng thuật toán PageRank. | Tokenizer hỗ trợ đầy đủ Unicode Tiếng Việt có dấu. |
| 4 | **KeyBERT** | Học sâu | Tính độ tương đồng cosine giữa embedding BERT của cụm n-gram với toàn văn bản (kèm MMR). | Sử dụng mô hình đa ngôn ngữ `paraphrase-multilingual-MiniLM-L12-v2` trên GPU. |
| 5 | **Electra NER** | Nhận diện thực thể | Mô hình `NlpHUST/ner-vietnamese-electra-base` gắn nhãn thực thể `PERSON`, `ORG`, `LOC`, `MISC`. | Chuyên huấn luyện trên tập VLSP Tiếng Việt, nhận diện tốt cả tên tác giả Việt & nước ngoài. |

---

### 2.6. Tập dữ liệu và Bộ nhãn từ khóa chuẩn của Con người

Để đánh giá công bằng năng lực trích xuất từ khóa giữa **Con người và AI** (không bị ảnh hưởng bởi lỗi đọc sai của OCR), 5 công cụ KWE được chạy **độc lập trên 30 đoạn văn bản bìa chuẩn (`gold_full_text`)** đã được con người gõ tay chính xác 100%.

Mỗi bìa sách đi kèm một **Danh sách từ khóa chuẩn do con người xác định (`Human Reference Keyword List`)** gồm các cụm từ khóa truy vấn cốt lõi (*Tên sách*, *Tác giả*) mà người dùng thực tế sẽ gõ để tìm đúng cuốn sách đó. *(Lưu ý mở rộng: nhóm có thể bổ sung thêm cột nhãn từ thành viên thứ hai độc lập để tính độ đồng thuận giữa người với người — Inter-Annotator Agreement — làm mốc trần tham chiếu cho AI).*

---

### 2.7. Độ đo đánh giá giữa Con người và AI cho KWE

Đánh giá KWE giữa Con người ($G$) và AI ($P$) đòi hỏi độ đo tinh tế hơn so khớp chuỗi cứng (`==`), vì trên thực tế:
- Con người có thể tách thành 2 cụm `["Nhà Giả Kim", "Paulo Coelho"]`, trong khi AI gộp thành 1 truy vấn `"Nhà Giả Kim Paulo Coelho"` hoặc thêm một từ phụ (`"tiểu thuyết Nhà Giả Kim"`).
- Nếu chỉ dùng **Exact Phrase Match**, kết quả gần đúng của AI sẽ bị phạt về 0; ngược lại nếu chỉ xét Recall, mô hình lấy toàn bộ bìa sách làm từ khóa sẽ đạt 100% Recall nhưng gây nhiễu tìm kiếm.

Do đó, đồ án kết hợp **4 độ đo bổ trợ giữa Con người và AI**:

1. **Token-level Precision, Recall và F1-score:**
   Gọi $T_G$ là tập từ chuẩn hóa trong danh sách từ khóa của con người và $T_P$ là tập từ trong truy vấn AI sinh ra:
   $$\text{Precision} = \frac{|T_G \cap T_P|}{|T_P|}, \qquad \text{Recall} = \frac{|T_G \cap T_P|}{|T_G|}, \qquad \text{F1} = \frac{2 \cdot \text{Precision} \cdot \text{Recall}}{\text{Precision} + \text{Recall}}$$
   Độ đo này phạt đồng thời việc AI bỏ sót tên sách/tác giả (giảm Recall) và việc AI lấy nhầm từ rác NXB/slogan (giảm Precision).

2. **Jaccard Overlap (Độ tương đồng tập hợp):**
   $$\text{Jaccard}(T_G, T_P) = \frac{|T_G \cap T_P|}{|T_G \cup T_P|}$$
   Khắt khe hơn F1, đo trực tiếp tỷ lệ giao giữa từ khóa con người và máy.

3. **Fuzzy Phrase Recall (Ngưỡng tương đồng cụm từ $\ge 0.75$):**
   Kiểm tra tỷ lệ các cụm từ khóa mục tiêu của con người (tên sách, tên tác giả) được tái hiện trong danh sách cụm từ AI trích xuất với độ tương đồng chuỗi (`SequenceMatcher` / độ phủ từ) $\ge 0.75$.

4. **Google Books Top-1 / Top-3 Accuracy (Độ đo tác vụ cuối):**
   Gửi truy vấn KWE sinh ra sang Google Books API để kiểm tra tỷ lệ ảnh trả về đúng cuốn sách ở vị trí #1 (Top-1) hoặc trong 3 kết quả đầu (Top-3).

---

### 2.8. Kết quả thực nghiệm độc lập 5 công cụ KWE (trên văn bản chuẩn)

#### Bảng tổng hợp đối chiếu 5 công cụ KWE vs Nhãn Con người (30 bìa chuẩn)

| Hạng | Công cụ KWE | Trường phái | Precision | Recall | **Token F1** | **Jaccard** | **Fuzzy Recall** | **Top-1 Acc** | **Top-3 Acc** | Tốc độ TB |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | **KeyBERT** | Học sâu | 37.0% | **49.5%** | **41.2%** | **29.0%** | **48.3%** | **56.7%** | **66.7%** | 1,576 ms |
| **2** | **YAKE** | Thống kê | **39.3%** | 39.3% | **38.3%** | 28.7% | 45.0% | 46.7% | 60.0% | **40.9 ms** |
| **3** | **TextRank** | Đồ thị | 31.9% | 37.6% | 33.5% | 23.8% | 35.0% | 33.3% | 36.7% | **2.1 ms** |
| **4** | **RAKE** | Thống kê | 26.9% | 35.2% | 29.4% | 21.7% | 28.3% | 43.3% | 43.3% | 91.1 ms |
| **5** | **Electra NER** | Thực thể NER | 34.5% | 24.8% | 26.9% | 18.5% | 30.0% | 30.0% | 33.3% | 116.1 ms |

![Đánh giá độc lập 5 công cụ KWE so với danh sách từ khóa Con người](charts/03_kwe_standalone_human_vs_ai.png)

#### Minh họa thực tế: Vì sao ngay cả khi văn bản sạch 100%, KWE thuần vẫn gặp khó?

Xét hai bìa sách thực tế (đầu vào là văn bản con người gõ chuẩn 100%, không hề có lỗi OCR):

- **Bìa `#01` (*Chiến Thắng Con Quỷ Trong Bạn* — Napoleon Hill):**
  - *Nhãn Con người:* `Chiến Thắng Con Quỷ Trong Bạn; Napoleon Hill`
  - **RAKE** (`F1 = 0.00`): `cuộc đấu trí giành bí mật outwitting` → Google Books trả sai (*Cuộc chiến bí mật*).
  - **YAKE** (`F1 = 0.40`): `NAPOLEON HILL Xuân BẢN VĂN HỌC Huy` → dính tên dịch giả + NXB → trả sai (*Những nguyên tắc vàng của Napoleon Hill*).
  - **TextRank** (`F1 = 0.24`): `Huy dịch CHIẾN THẮNG công SBOOKS NHÀ XUẤT Xuân` → trả sai (*40 năm đại thắng mùa xuân 1975*).
  - **KeyBERT** (`F1 = 0.30`): `con quỷ outwitting devil bí mật thành công sbooks nhà xuất bản` → dính nhiều từ phụ đề + NXB → không ra sách.
  - **Electra NER** (`F1 = 0.33`): `Xuân Huy NAPOLEON HILL` → bắt tên dịch giả `Xuân Huy` lẫn với tác giả → trả sai (*Nghĩ Giàu và Làm Giàu*).

- **Bìa `#07` (*Đời Ngắn Đừng Ngủ Dài* — Robin Sharma — có in tên 3 cuốn sách khác trên bìa):**
  - **KeyBERT** (`F1 = 0.00`): chọn toàn bộ cụm tiếng Anh quảng cáo dài (`monk title who cry when sold ferrari`).
  - **Electra NER** (`F1 = 0.00`): bắt nhầm tên dịch giả `Phạm Anh Tuấn` → Google Books trả nhầm sang sách giáo khoa GDCD 12.

#### Kết luận Phần B (Tiền đề cho Chương 3)
Khi chạy độc lập trên văn bản phẳng không có thông tin bố cục, **KeyBERT** đứng #1 (`F1 = 41.2%`, `Top-1 = 56.7%`), theo sát bởi **YAKE** (`F1 = 38.3%`, `Top-3 = 60.0%`, nhanh hơn 38 lần). Tuy nhiên, kết quả cũng bộc lộ một giới hạn cốt lõi: **trên văn bản bìa sách siêu ngắn (15–35 từ, mỗi từ xuất hiện đúng 1 lần), nếu mất thông tin cỡ chữ và vị trí hình học, ngay cả Best KWE trên văn bản sạch 100% cũng chỉ đạt F1 = 41.2%**. Điều này trực tiếp dẫn tới bài toán trọng tâm ở Chương 3: **làm sao kết nối thông minh Best OCR với Best KWE để vượt qua giới hạn này?**

---

# CHƯƠNG 3: ỨNG DỤNG VÀ GIẢI PHÁP KẾT NỐI BEST OCR – BEST KWE

## 3.1. Vấn đề khi kết nối trực tiếp OCR với KWE

Một sai lầm phổ biến khi xây dựng hệ thống OCR–KWE là nối thẳng chuỗi văn bản thô (`raw text string`) đầu ra của OCR vào đầu vào của KWE một cách cơ học, hoặc ghép thử ngẫu nhiên nhiều công cụ với nhau mà không xử lý khoảng trống dữ liệu ở giữa.

Thực nghiệm đối chứng cho thấy: khi nối thô chuỗi văn bản từ **Best OCR (`OCR.space Engine 2`)** vào các công cụ KWE mà bỏ qua tọa độ khung chữ, độ chính xác tìm đúng sách ở Top-1 chỉ đạt **33.3% – 46.7%** (thấp hơn rất nhiều so với tiềm năng của công cụ OCR). Nguyên nhân là việc chuyển thành văn bản phẳng đã **vứt bỏ tín hiệu quan trọng nhất trên bìa sách: kích thước phông chữ (tên sách và tác giả luôn được thiết kế nổi bật nhất)**, khiến KWE đánh đồng dòng tên sách cao 90px với dòng *"NXB Văn Học"* hay *"Xuân Huy dịch"* cao 18px.

---

## 3.2. Giải pháp kết nối: Tầng cầu nối xử lý nhiễu (Layout-aware OCR-to-KWE Bridge)

Thay vì nối thô chuỗi chữ, nhóm thiết kế **Tầng cầu nối trung gian** nằm giữa Best OCR và Best KWE (`src/layout_filter.py` & `api/analyze.mjs`), hoạt động theo 4 bước liên hoàn:

1. **Gộp dòng ngang theo tâm dọc (`Horizontal Line Merging`):** Các hộp chữ có chênh lệch tâm trục $y$ nhỏ hơn $0.55 \times \max(h_a, h_b)$ được gộp lại thành một dòng hoàn chỉnh theo thứ tự từ trái sang phải (khắc phục lỗi OCR cắt chữ `CON` và `QUỶ` thành 2 hộp rời hoặc đảo thứ tự vì dấu mũ/dấu hỏi).
2. **Loại bỏ nhiễu miền sách (`Book-domain Stoplist & Regex`):** Tự động nhận diện và loại bỏ các dòng chứa cụm từ đặc trưng không định danh sách (nhà xuất bản `NXB`, `Nhã Nam`, `NXB Trẻ`, `Alpha Books`..., dòng dịch giả `... dịch`, tem số lượng `Đã bán 200.000 bản`, `Tái bản lần thứ...`, giá bìa `128.000đ`, và lời dẫn `Tác giả cuốn...`).
3. **Xếp hạng theo chiều cao Bounding Box & gộp tiêu đề nhiều dòng (`Font-size Prominence Filtering`):**
   - Tính chiều cao $h_{\max}$ của dòng chữ lớn nhất còn lại trên bìa.
   - Giữ lại tối đa $K = 5$ dòng có $h \ge 0.35 \times h_{\max}$ (luôn đảm bảo tối thiểu Top-2 khối lớn nhất để không bỏ sót trường hợp tên tác giả in to gấp đôi tên sách như *Mắt Biếc*).
   - Gộp các dòng liền kề theo chiều dọc có cỡ chữ tương đương (tỷ lệ chiều cao $\ge 0.65$) thành một cụm tiêu đề thống nhất (ví dụ gộp 3 hàng `CHIẾN THẮNG` / `CON QUỶ` / `TRONG BẠN` thành một cụm liền mạch).
4. **Tái xếp hạng lai (`Hybrid Layout + KWE Re-ranking`):**
   Với mỗi từ khóa $w$ mà KWE trích xuất được (điểm chuẩn hóa $S_{\text{KWE}} \in [0, 1]$) và chiều cao tương đối của khối chứa nó ($S_{\text{Layout}} = h / h_{\max} \in [0, 1]$), điểm cuối cùng được tính theo:
   $$S_{\text{final}}(w) = 0.55 \cdot S_{\text{Layout}}(w) + 0.45 \cdot S_{\text{KWE}}(w)$$
   Sau đó lấy Top-3 cụm có $S_{\text{final}}$ cao nhất và loại từ trùng lặp để tạo truy vấn sạch gửi sang Google Books API.

---

## 3.3. Kiểm chứng hiệu quả tầng kết nối (Ablation Study & Đối chứng 5×5)

Để chứng minh khách quan giá trị của Tầng cầu nối, nhóm tiến hành thí nghiệm đối chứng (**Ablation Study**) trên toàn bộ 30 ảnh bìa thật giữa hai chế độ: **Nối thẳng văn bản thô (Baseline)** và **Kết nối qua Tầng cầu nối Lọc cỡ chữ (Proposed Bridge)**.

![Hiệu quả của Tầng cầu nối Lọc cỡ chữ khi kết nối OCR sang KWE](charts/04_ablation_bridge_impact.png)

![Ma trận đối chứng 5x5 Top-1 Accuracy trước và sau khi qua Tầng cầu nối](charts/05_heatmap_5x5_top1.png)

### Các kết quả định lượng nổi bật
1. **Bước nhảy vọt từ Tầng cầu nối:** Trên mọi cặp công cụ mạnh, việc bổ sung Tầng cầu nối giúp tăng **+20.0% đến +33.4% Top-1 Accuracy** và gần gấp đôi F1:
   - `OCR.space + YAKE`: Top-1 tăng từ **33.3% → 63.3%** (+30.0%), **Top-3 đạt 66.7%**, F1 tăng từ `0.388` → `0.575`.
   - `OCR.space + TextRank`: Top-1 tăng từ **43.3% → 63.3%** (+20.0%), **F1 đạt 0.647 (cao nhất toàn hệ thống)**.
   - `OCR.space + Electra NER`: Top-1 tăng từ **36.7% → 63.3%** (+26.7%), F1 tăng từ `0.402` → `0.618`.
   - `EasyOCR + RAKE` (phương án Offline nhanh nhất): Top-1 tăng từ **23.3% → 56.7%** (+33.4%), Top-3 đạt **63.3%**.
   - `VietOCR + Electra NER` (phương án Offline chính xác chữ tiếng Việt nhất): Top-1 tăng từ **20.0% → 50.0%** (+30.0%), F1 đạt `0.548`.

2. **Lý giải khoa học về lựa chọn KWE trong hệ thống thực tế:**
   Ở Chương 2 (chạy độc lập trên văn bản phẳng nhiều nhiễu), `KeyBERT` đứng #1 (`Top-1 = 56.7%`) và `YAKE` đứng #2 (`Top-3 = 60.0%`). Tuy nhiên, sau khi đi qua **Tầng cầu nối Lọc cỡ chữ**, đầu vào đưa vào KWE đã được lọc gọn xuống còn 2–3 khối chữ lớn nhất (chỉ 6–12 từ sạch). Trên đầu vào siêu ngắn này:
   - `KeyBERT` bị thiếu ngữ cảnh văn bản dài để so embedding (Top-1 chỉ `50.0%`), đồng thời tốn 400 MB RAM và chậm hơn **40–750 lần**.
   - Ngược lại, **`TextRank`** (`F1 = 0.647`, `Top-1 = 63.3%`, tốc độ `2.1 ms`) và **`YAKE`** (`Top-1 = 63.3%`, **`Top-3 = 66.7%`**, tốc độ `40.9 ms`) đạt độ chính xác cao nhất toàn cục mà không cần GPU, cho phép triển khai trực tuyến trên Vercel Serverless với chi phí 0 đồng.

3. **Bảng đối chiếu Top-1 Accuracy theo 4 nhóm độ khó (có Tầng cầu nối):**

| Tổ hợp tiêu biểu | Tổng (30) | N1: In thẳng & ảnh chụp (8) | N2: Font nghệ thuật (9) | N3: Thư pháp / viết tay (7) | N4: Tiếng Anh (6) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **OCR.space + TextRank** *(Chính — F1 #1)* | **63.3%** | **87.5%** | 33.3% | **42.9%** | **100.0%** |
| **OCR.space + YAKE** *(Chính — Top-3 #1)* | **63.3%** *(Top-3: 66.7%)* | **87.5%** | **44.4%** | 28.6% | **100.0%** |
| **EasyOCR + RAKE** *(Offline nhanh #1)* | **56.7%** *(Top-3: 63.3%)* | **87.5%** | **44.4%** | 14.3% | 83.3% |
| **VietOCR + Electra NER** *(Offline Việt #1)* | **50.0%** *(Top-3: 53.3%)* | 50.0% | 33.3% | 28.6% | **100.0%** |
| **Tesseract 5 + YAKE** *(Baseline cổ điển)* | **20.0%** | 50.0% | **0.0%** | **0.0%** | 33.3% |

---

## 3.4. Sản phẩm ứng dụng Web trực tuyến (kiểu Google Lens)

Nhóm đã xây dựng và triển khai hoàn chỉnh **hai phiên bản ứng dụng chạy thực tế**:

1. **Ứng dụng Web trực tuyến trên Vercel (không phụ thuộc máy local):** https://book-ocr-kwe-benchmark.vercel.app
   - **Kiến trúc triển khai:** Frontend tĩnh (HTML/CSS/JS + Canvas tương tác) kết nối **Vercel Node.js Serverless Function (`api/analyze.mjs`)** tích hợp sẵn luồng tốt nhất **OCR.space Engine 2 → Tầng cầu nối Bounding Box → TextRank / YAKE → Google Books API**. Khóa API được bảo vệ trong *Vercel Environment Variables* (không lộ trong mã nguồn).
   - **Quy trình vận hành 1-chạm kiểu Google Lens (`Tab 1 — Thử nghiệm Live`):**
     1. Người dùng chụp hoặc tải ảnh bìa sách từ máy tính/điện thoại (trình duyệt tự nén dưới 900 KB).
     2. Hệ thống tự động kích hoạt Best Pipeline: quét văn bản, vẽ khung chữ trực quan ngay trên ảnh bìa (**khung xanh** = khối chữ cỡ lớn được giữ lại, **khung xám nét đứt** = nhiễu NXB/chữ nhỏ bị loại bỏ; di chuột vào từng dòng trong bảng sẽ tô sáng đúng khung chữ trên ảnh).
     3. Hiển thị truy vấn cuối cùng, các từ khóa kèm điểm số và **Top-3 kết quả sách từ Google Books API** (ảnh bìa, tên sách, tác giả, nhà xuất bản, năm xuất bản, mã ISBN và liên kết xem sách).
     4. Cung cấp hộp *"Tùy chỉnh nâng cao & Đối chứng (Ablation)"* cho phép giảng viên/người dùng tự tắt Tầng cầu nối hoặc đổi KWE để kiểm chứng ngay sự khác biệt.
   - **Màn hình phân tích thực nghiệm (`Tab 2` & `Tab 3`):** Cho phép tra cứu trực tiếp bảng đánh giá độc lập 5 OCR & 5 KWE, ma trận Heatmap 5×5 tương tác (bật/tắt lọc cỡ chữ, xem mức tăng `+Δ`), và bấm vào từng bìa trong 30 bìa thật để đối chiếu song song 5 OCR.

2. **Phiên bản Offline chạy GPU cục bộ (`app.py` — Streamlit):** Hỗ trợ chạy thực nghiệm toàn bộ các mô hình Deep Learning cục bộ (EasyOCR, PaddleOCR, VietOCR, KeyBERT, Electra NER, Tesseract 5) trên GPU NVIDIA RTX 5070 để tái lập kết quả bất cứ lúc nào.

---

## 3.5. Hạn chế và Hướng phát triển

- **Hạn chế:** Nhóm ca khó gồm chữ thư pháp uốn cong (*Tuổi Trẻ Đáng Giá Bao Nhiêu*), chữ vòng cung (*Cây Cam Ngọt Của Tôi*), chữ bị hình vẽ che đè (*Giết Con Chim Nhại*) và nền tối tương phản cực thấp (*Bố Già*) vẫn khiến các hệ thống OCR theo khung chữ chữ nhật gặp nhiều khó khăn (Top-1 nhóm N3 đạt tối đa `42.9%` với OCR.space và `28.6%` với VietOCR). Ngoài ra, `VietOCR` đôi khi bị mất dấu cách ở chữ in hoa liền nhau.
- **Hướng phát triển:**
  1. Tích hợp mô hình đa phương thức **Vision-Language Models (VLM)** như *Gemini Vision* hoặc *Qwen-VL* làm tầng dự phòng (fallback) chỉ kích hoạt khi độ tin cậy OCR thấp (nhóm ca khó thư pháp/chữ cong), vừa đảm bảo chi phí thấp vừa nâng độ chính xác nhóm N3.
  2. Bổ sung bước hậu xử lý tách từ tiếng Việt/Anh (word segmentation) cho đầu ra `VietOCR` nhằm khắc phục lỗi dính chữ ở tên tác giả nước ngoài.

---

# CHƯƠNG 4: ĐÁNH GIÁ CÁC THÀNH VIÊN TRONG NHÓM

> **[ĐANG CHỜ BỔ SUNG THÔNG TIN TỪ NHÓM]**
>
> | STT | Họ và tên | MSSV | Vai trò & Nhiệm vụ phụ trách | Mức độ hoàn thành | Tỷ lệ đóng góp (%) |
> | :---: | :--- | :---: | :--- | :---: | :---: |
> | 1 | *(Điền tên thành viên 1)* | ... | ... | ... | ...% |
> | 2 | *(Điền tên thành viên 2)* | ... | ... | ... | ...% |
> | ... | ... | ... | ... | ... | **100%** |
