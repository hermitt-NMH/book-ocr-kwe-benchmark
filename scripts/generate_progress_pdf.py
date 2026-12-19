"""Generate a concise, executive-ready A4 Progress Report PDF for instructor review:
    results/Bao_Cao_Tien_Do_OCR_KWE.pdf

Uses Microsoft Edge Headless (Chromium print-to-pdf) with print-safe CSS (break-inside: avoid,
crisp Vietnamese Segoe UI / Consolas typography, embedded 300 DPI charts, clickable links),
then renders every PDF page to PNG via pypdfium2 for visual verification.
"""

from __future__ import annotations

import base64
import subprocess
import sys
from pathlib import Path

import pypdfium2 as pdfium

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
CHARTS = RES / "charts"
HTML_OUT = ROOT / "cache" / "progress_report.html"
PDF_OUT = RES / "Bao_Cao_Tien_Do_OCR_KWE.pdf"
PREVIEW_DIR = ROOT / "cache" / "pdf_preview"

EDGE_CANDIDATES = [
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
]


def img_data_uri(filename: str) -> str:
    path = CHARTS / filename
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def build_html() -> str:
    c_arch = img_data_uri("06_architecture_pipeline.png")
    c_ocr = img_data_uri("01_ocr_cer_wer_comparison.png")
    c_kwe = img_data_uri("03_kwe_standalone_human_vs_ai.png")
    c_abl = img_data_uri("04_ablation_bridge_impact.png")
    c_hm = img_data_uri("05_heatmap_5x5_top1.png")

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8" />
<title>Báo cáo Tiến độ Đồ án — Hệ thống Tìm kiếm Sách bằng Hình ảnh (OCR &amp; KWE)</title>
<style>
  @page {{
    size: A4;
    margin: 11mm 13mm 12.5mm 13mm;
    @bottom-right {{
      content: "Trang " counter(page) " / " counter(pages);
      font-family: "Segoe UI", Arial, sans-serif;
      font-size: 7.6pt;
      color: #64748B;
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 9.1pt;
    line-height: 1.42;
    color: #0F172A;
    background: #FFFFFF;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }}
  a {{
    color: #047857;
    text-decoration: none;
    font-weight: 600;
  }}
  code {{
    font-family: Consolas, "Courier New", monospace;
    font-size: 8.6pt;
    background: #F1F5F9;
    padding: 1px 4px;
    border-radius: 3px;
    color: #0F172A;
  }}

  /* Header Banner */
  .doc-header {{
    border-bottom: 2.2px solid #047857;
    padding-bottom: 8px;
    margin-bottom: 9px;
  }}
  .doc-title {{
    margin: 0 0 3px 0;
    font-size: 15.4pt;
    font-weight: 700;
    color: #0F172A;
    letter-spacing: -0.02em;
    line-height: 1.2;
  }}
  .doc-subtitle {{
    margin: 0 0 6px 0;
    font-size: 9.2pt;
    color: #475569;
  }}
  .meta-bar {{
    display: flex;
    flex-wrap: wrap;
    gap: 4px 14px;
    font-size: 8.2pt;
    color: #334155;
    background: #F8FAFC;
    border: 1px solid #E2E8F0;
    border-radius: 5px;
    padding: 5px 9px;
  }}
  .meta-bar span strong {{ color: #0F172A; }}

  /* Headings */
  h2 {{
    font-size: 11.2pt;
    font-weight: 700;
    color: #065F46;
    margin: 10px 0 5px 0;
    padding-bottom: 2.5px;
    border-bottom: 1px solid #CBD5E1;
    page-break-after: avoid;
    break-after: avoid;
  }}
  h3 {{
    font-size: 9.6pt;
    font-weight: 700;
    color: #0F172A;
    margin: 7px 0 3px 0;
    page-break-after: avoid;
    break-after: avoid;
  }}
  p {{ margin: 0 0 5px 0; }}
  ul, ol {{
    margin: 0 0 5px 0;
    padding-left: 17px;
  }}
  li {{ margin-bottom: 2.5px; }}

  /* Tables */
  table {{
    width: 100%;
    border-collapse: collapse;
    margin: 5px 0 7px 0;
    font-size: 8.3pt;
    break-inside: avoid;
  }}
  th, td {{
    border: 1px solid #CBD5E1;
    padding: 3.8px 6px;
    text-align: left;
    vertical-align: top;
  }}
  th {{
    background: #F1F5F9;
    color: #0F172A;
    font-weight: 700;
    font-size: 8.0pt;
  }}
  td.num, th.num {{
    text-align: right;
    font-family: Consolas, monospace;
    white-space: nowrap;
  }}
  td.ctr, th.ctr {{
    text-align: center;
    white-space: nowrap;
  }}
  tr {{ break-inside: avoid; }}
  tr.hl {{ background: #ECFDF5; }}

  /* Status & Metric Badges */
  .badge {{
    display: inline-block;
    font-size: 7.5pt;
    font-weight: 700;
    padding: 1.5px 6px;
    border-radius: 3px;
    white-space: nowrap;
  }}
  .b-done {{ background: #D1FAE5; color: #065F46; }}
  .b-wip  {{ background: #FEF3C7; color: #92400E; }}
  .b-best {{ background: #047857; color: #FFFFFF; }}

  /* Callout boxes */
  .callout {{
    background: #F8FAFC;
    border: 1px solid #CBD5E1;
    border-left: 3.5px solid #047857;
    border-radius: 4px;
    padding: 6px 9px;
    margin: 5px 0 6px 0;
    font-size: 8.5pt;
    break-inside: avoid;
  }}
  .callout-amber {{
    background: #FFFBEB;
    border-color: #FDE68A;
    border-left-color: #D97706;
  }}

  /* Two-column compact boxes */
  .two-col {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
    margin: 6px 0 8px 0;
    break-inside: avoid;
  }}
  .box {{
    border: 1px solid #CBD5E1;
    border-radius: 5px;
    padding: 8px 10px;
    background: #FFFFFF;
  }}
  .box h3 {{ margin-top: 0; color: #065F46; font-size: 9.4pt; }}

  /* Figures */
  .fig {{
    margin: 5px 0 6px 0;
    text-align: center;
    break-inside: avoid;
  }}
  .fig img {{
    max-width: 100%;
    height: auto;
    border: 1px solid #E2E8F0;
    border-radius: 4px;
    display: block;
    margin: 0 auto;
  }}
  .fig-cap {{
    margin-top: 2px;
    font-size: 7.8pt;
    color: #475569;
    font-style: italic;
  }}

  /* Explicit page break */
  .page-break {{
    page-break-before: always;
    break-before: page;
  }}

  /* KPI Row */
  .kpi-row {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 8px;
    margin: 7px 0 9px 0;
    break-inside: avoid;
  }}
  .kpi {{
    border: 1px solid #CBD5E1;
    border-radius: 5px;
    padding: 7px 9px;
    background: #F8FAFC;
  }}
  .kpi .k-lbl {{ font-size: 7.7pt; color: #475569; }}
  .kpi .k-val {{ font-size: 13pt; font-weight: 700; color: #065F46; font-family: Consolas, monospace; margin: 2px 0; }}
  .kpi .k-sub {{ font-size: 7.5pt; color: #334155; }}

  .footer-note {{
    margin-top: 12px;
    padding-top: 6px;
    border-top: 1px solid #E2E8F0;
    font-size: 7.8pt;
    color: #64748B;
    display: flex;
    justify-content: space-between;
  }}
</style>
</head>
<body>

<!-- ============================ PAGE 1 ============================ -->
<div class="doc-header">
  <h1 class="doc-title">BÁO CÁO TIẾN ĐỘ ĐỒ ÁN: HỆ THỐNG TÌM KIẾM SÁCH BẰNG HÌNH ẢNH (OCR &amp; KWE)</h1>
  <p class="doc-subtitle">Tổng hợp chức năng hệ thống, cơ chế hoạt động bộ test 30 ảnh bìa thật, kết quả đánh giá độc lập OCR/KWE và ứng dụng Web trực tuyến</p>
  <div class="meta-bar">
    <span><strong>Ngày báo cáo:</strong> 19/12/2026</span>
    <span><strong>Miền ứng dụng:</strong> Nhận diện &amp; tra cứu sách từ ảnh bìa</span>
    <span><strong>Demo Online:</strong> <a href="https://book-ocr-kwe-benchmark.vercel.app">book-ocr-kwe-benchmark.vercel.app</a></span>
    <span><strong>GitHub:</strong> <a href="https://github.com/hermitt-NMH/book-ocr-kwe-benchmark">hermitt-NMH/book-ocr-kwe-benchmark</a></span>
  </div>
</div>

<h2>1. Tổng quan tiến độ hiện tại</h2>
<p>Đến thời điểm báo cáo, nhóm đã hoàn tất toàn bộ phần kỹ thuật cốt lõi của <strong>Chương 1, Chương 2 và Chương 3</strong> (thu thập &amp; gán nhãn 30 ảnh bìa sách thật, chạy thực nghiệm 0 lỗi toàn bộ các công cụ OCR và KWE, xây dựng tầng cầu nối xử lý nhiễu và triển khai Web App trực tuyến hoạt động độc lập trên Vercel). Phần <strong>Chương 4 (Đánh giá thành viên)</strong> và báo cáo tổng kết cuối kỳ sẽ được hoàn thiện sau khi nhận góp ý của giảng viên.</p>

<table>
  <thead>
    <tr>
      <th style="width:27%">Hạng mục công việc</th>
      <th class="ctr" style="width:14%">Trạng thái</th>
      <th>Kết quả cụ thể đã đạt được</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><strong>Bộ dữ liệu &amp; Nhãn chuẩn</strong></td>
      <td class="ctr"><span class="badge b-done">Hoàn thành</span></td>
      <td>30 ảnh bìa sách thật (24 Việt + 6 Anh, chia 4 nhóm độ khó), cắt sạch viền/quảng cáo; <strong>30/30 cuốn xác minh có mặt trên Google Books API</strong> (29/30 Top-1). Đã gõ tay <code>gold_full_text</code> và danh sách từ khóa con người <code>gold_keywords</code>.</td>
    </tr>
    <tr>
      <td><strong>Bộ test OCR &amp; KWE độc lập</strong></td>
      <td class="ctr"><span class="badge b-done">Hoàn thành</span></td>
      <td>Đánh giá độc lập <strong>5 OCR</strong> (CER/WER có dấu &amp; không dấu) và <strong>5 KWE</strong> so với nhãn Con người (Token F1, Jaccard, Fuzzy Recall, Top-1/Top-3). Xuất tự động CSV, JSON và 6 biểu đồ 300 DPI.</td>
    </tr>
    <tr>
      <td><strong>Tầng cầu nối &amp; Đối chứng 5×5</strong></td>
      <td class="ctr"><span class="badge b-done">Hoàn thành</span></td>
      <td>Thiết kế <strong>OCR→KWE Layout Bridge</strong> giải quyết nhiễu khi nối Best OCR với Best KWE; chạy đối chứng Ablation 1.500 lượt đánh giá (0 lỗi OCR, 0 lỗi Google Books API).</td>
    </tr>
    <tr>
      <td><strong>Ứng dụng Web (Google Lens)</strong></td>
      <td class="ctr"><span class="badge b-done">Đã deploy</span></td>
      <td>Bản Web online chạy độc lập trên <strong>Vercel Serverless</strong> (quét ảnh 1-chạm, vẽ khung Bounding Box tương tác, xem Heatmap 5×5 và soi 30 bìa) + bản cục bộ GPU <strong>Streamlit</strong> (RTX 5070).</td>
    </tr>
    <tr>
      <td><strong>Chương 4 &amp; Báo cáo tổng kết</strong></td>
      <td class="ctr"><span class="badge b-wip">Bước tiếp theo</span></td>
      <td>Chờ nhận góp ý của giảng viên về bộ nhãn/kết quả, bổ sung bảng đánh giá thành viên nhóm và đóng gói báo cáo tổng kết cuối kỳ.</td>
    </tr>
  </tbody>
</table>

<h2>2. Kiến trúc hệ thống và Cách thức xử lý nhiễu (OCR → KWE)</h2>
<p>Bìa sách là bài toán <em>Scene Text</em> chứa nhiều nhiễu đặc thù: ngoài lỗi nhận dạng ký tự của OCR (mất dấu tiếng Việt, tách/dính từ), văn bản trên bìa còn lẫn tên NXB, tên dịch giả, slogan bán chạy và tên sách khác của tác giả. Nếu truyền thẳng chuỗi văn bản thô sang KWE, thuật toán KWE dễ chọn nhầm cụm nhiễu. Do đó, hệ thống được tổ chức theo kiến trúc 5 khối với trọng tâm là <strong>Tầng cầu nối xử lý nhiễu (Layout Bridge)</strong>:</p>

<div class="fig">
  <img src="{c_arch}" alt="Kiến trúc hệ thống 5 khối" style="max-height:175px;" />
  <div class="fig-cap">Hình 1: Kiến trúc vận hành hệ thống tìm kiếm sách — kết nối Best OCR và Best KWE thông qua Tầng cầu nối Lọc cỡ chữ Bounding Box.</div>
</div>

<div class="callout">
  <strong>Cơ chế hoạt động của Tầng cầu nối (OCR → KWE Layout Bridge):</strong> (1) <em>Gộp dòng ngang</em> các hộp chữ nằm cùng hàng thị giác; (2) <em>Lọc Stoplist &amp; Regex miền sách</em> loại bỏ NXB, dịch giả, giá tiền, số bản bán, lời dẫn <code>Tác giả cuốn...</code>; (3) <em>Xếp hạng chiều cao Bounding Box</em> giữ lại tối đa 5 khối chữ có chiều cao &ge; 35% khối lớn nhất (luôn giữ tối thiểu 2 khối lớn nhất để bao phủ cả Tên sách và Tác giả) rồi gộp tiêu đề nhiều dòng; (4) <em>Chấm điểm lai</em> <code>S = 0.55 × Cỡ chữ + 0.45 × Điểm KWE</code> để sinh truy vấn sạch gửi Google Books API.
</div>

<!-- ============================ PAGE 2 ============================ -->
<div class="page-break"></div>

<h2>3. Cơ chế hoạt động của Bộ test và Tập dữ liệu 30 ảnh thật</h2>
<p>Bộ kiểm thử tự động được chia làm hai kịch bản tách bạch nhằm đảm bảo tính khoa học: <strong>đánh giá độc lập từng thành phần</strong> (tránh lỗi OCR làm sai lệch đánh giá KWE) và <strong>đánh giá tích hợp đầu–cuối có đối chứng (Ablation)</strong>.</p>

<div class="two-col">
  <div class="box">
    <h3>Luồng chạy Bộ test độc lập (Chương 2)</h3>
    <ul>
      <li><strong>Test 5 OCR</strong> (<code>run_benchmark.py</code>): Chạy mỗi công cụ OCR <strong>1 lần duy nhất</strong> trên từng ảnh (30 ảnh × 5 = 150 lượt), lưu cache khung chữ + văn bản thô để tái sử dụng; chấm CER/WER so với <code>gold_full_text</code>.</li>
      <li><strong>Test 5 KWE độc lập</strong> (<code>evaluate_kwe_standalone.py</code>): Chạy 5 KWE trực tiếp trên 30 văn bản bìa chuẩn (không nhiễu OCR), đối chiếu với danh sách từ khóa con người <code>gold_keywords</code> (NOTE A).</li>
    </ul>
  </div>
  <div class="box">
    <h3>Luồng chạy Tích hợp &amp; Đối chứng (Chương 3)</h3>
    <ul>
      <li><strong>Chế độ Baseline (Nối thô):</strong> Truyền nguyên chuỗi văn bản OCR sang KWE rồi tra Google Books API.</li>
      <li><strong>Chế độ Proposed (Qua Cầu nối):</strong> Truyền văn bản + tọa độ Bounding Box qua Tầng cầu nối Lọc cỡ chữ → KWE → Re-ranking → Google Books API.</li>
      <li><strong>Cache API thông minh:</strong> Mọi truy vấn Google Books được lưu cache JSON cục bộ giúp 1.500 lượt đánh giá hoàn tất với <strong>0 lỗi vượt hạn mức</strong>.</li>
    </ul>
  </div>
</div>

<h3>3.1. Cơ cấu bộ dữ liệu 30 ảnh bìa sách thật (<code>data/images/</code> &amp; <code>data/ground_truth.csv</code>)</h3>
<p>Toàn bộ 30 ảnh được thu thập từ nguồn thật (Tiki — gồm cả ảnh người mua chụp thực tế bằng điện thoại, Nhã Nam, NXB Trẻ, Open Library), kiểm tra trực quan từng ảnh và cắt gọn chỉ giữ phần bìa sách:</p>

<table>
  <thead>
    <tr>
      <th style="width:28%">Nhóm độ khó</th>
      <th class="ctr" style="width:9%">Số ảnh</th>
      <th style="width:31%">Đặc điểm thử thách OCR / KWE</th>
      <th>Đầu sách tiêu biểu trong bộ test</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><strong>N1. In thẳng &amp; Ảnh chụp thật (VN)</strong></td>
      <td class="ctr">8</td>
      <td>Chữ in rõ, ảnh chụp góc nghiêng trên bàn, có tem bán chạy &amp; tên sách nhiễu</td>
      <td><em>Chiến Thắng Con Quỷ Trong Bạn</em>, <em>Tư Duy Nhanh Và Chậm</em>, <em>Sapiens</em> (ảnh chụp), <em>Đời Ngắn Đừng Ngủ Dài</em></td>
    </tr>
    <tr>
      <td><strong>N2. Font nghệ thuật / Nền phức tạp (VN)</strong></td>
      <td class="ctr">9</td>
      <td>Ảnh chụp có ánh sáng lóa, nền tối chữ nhỏ, tác giả viết dọc 90°, chữ bị hình che đè</td>
      <td><em>Nhà Giả Kim</em> (ảnh chụp), <em>Rừng Na Uy</em>, <em>Giết Con Chim Nhại</em>, <em>Bố Già</em>, <em>Dế Mèn Phiêu Lưu Ký</em></td>
    </tr>
    <tr>
      <td><strong>N3. Viết tay / Thư pháp — Ca khó (VN)</strong></td>
      <td class="ctr">7</td>
      <td>Thư pháp uốn cong, chữ vòng cung, nét cọ viết tay, tên tác giả to gấp đôi tên sách</td>
      <td><em>Tuổi Trẻ Đáng Giá Bao Nhiêu</em>, <em>Cây Cam Ngọt Của Tôi</em>, <em>Mắt Biếc</em>, <em>Cà Phê Cùng Tony</em></td>
    </tr>
    <tr>
      <td><strong>N4. Sách Tiếng Anh (EN)</strong></td>
      <td class="ctr">6</td>
      <td>Kiểm chứng đa ngôn ngữ, tương phản thấp, có lời khen nhắc tên tác giả/sách khác</td>
      <td><em>Atomic Habits</em>, <em>The Alchemist</em>, <em>1984</em>, <em>The Psychology of Money</em>, <em>Deep Work</em></td>
    </tr>
  </tbody>
</table>

<h3>3.2. Độ đo đánh giá giữa Con người và AI (NOTE C)</h3>
<p>Không dùng so khớp chuỗi cứng (<code>==</code>) vì máy chỉ cần sai 1 dấu thanh hoặc khác cách tách cụm so với con người sẽ bị phạt 0 điểm. Hệ thống áp dụng bộ độ đo chuẩn hóa đa tầng:</p>

<table>
  <thead>
    <tr>
      <th style="width:16%">Cấp độ</th>
      <th style="width:27%">Độ đo sử dụng</th>
      <th>Ý nghĩa đánh giá giữa Con người (Ground Truth) và Máy (AI)</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><strong>OCR</strong><br>(văn bản)</td>
      <td><code>CER</code>, <code>WER</code> (có dấu &amp; không dấu, tính bằng thư viện <code>jiwer</code>)</td>
      <td>Tính khoảng cách chỉnh sửa Levenshtein (thay thế, xóa, chèn) theo ký tự và từ sau khi chuẩn hóa chữ thường/dấu câu. Đối chiếu có dấu vs không dấu để đo riêng lỗi rụng dấu tiếng Việt.</td>
    </tr>
    <tr>
      <td><strong>KWE</strong><br>(từ khóa)</td>
      <td><code>Token Precision / Recall / F1</code>,<br><code>Jaccard Overlap</code>,<br><code>Fuzzy Phrase Recall (&ge;0.75)</code></td>
      <td>So tập từ khóa AI rút ra với danh sách từ khóa của con người (<em>Tên sách; Tác giả</em>): <strong>F1 &amp; Jaccard</strong> phạt đồng thời việc sót tên sách và lấy thừa từ rác; <strong>Fuzzy Phrase Recall</strong> ghi nhận cụm từ khớp ý con người (tương đồng chuỗi &ge; 75%) dù khác ranh giới tách cụm.</td>
    </tr>
    <tr>
      <td><strong>Đầu–cuối</strong><br>(tìm sách)</td>
      <td><code>Top-1 Accuracy</code>,<br><code>Top-3 Accuracy</code></td>
      <td>Tỷ lệ ảnh mà Google Books API trả về đúng đầu sách mục tiêu (khớp ISBN hoặc tương đồng tên sách + tác giả) ngay vị trí #1 hoặc trong 3 kết quả đầu tiên.</td>
    </tr>
  </tbody>
</table>

<!-- ============================ PAGE 3 ============================ -->
<div class="page-break"></div>

<h2>4. Kết quả đánh giá độc lập 5 công cụ OCR và 5 công cụ KWE</h2>

<h3>4.1. Đánh giá độc lập 5 công cụ OCR trên 30 ảnh bìa thật (0 lỗi)</h3>
<table>
  <thead>
    <tr>
      <th class="ctr" style="width:6%">Hạng</th>
      <th style="width:28%">Công cụ OCR</th>
      <th style="width:18%">Loại triển khai</th>
      <th class="num">CER có dấu</th>
      <th class="num">WER có dấu</th>
      <th class="num">CER ko dấu</th>
      <th class="num">Tốc độ TB</th>
    </tr>
  </thead>
  <tbody>
    <tr class="hl">
      <td class="ctr"><strong>1</strong></td>
      <td><strong>OCR.space (Engine 2)</strong> <span class="badge b-best">Best OCR</span></td>
      <td>Cloud API (0đ, ko thẻ)</td>
      <td class="num"><strong>30.5%</strong></td>
      <td class="num"><strong>42.3%</strong></td>
      <td class="num">28.1%</td>
      <td class="num">2.87s</td>
    </tr>
    <tr>
      <td class="ctr"><strong>2</strong></td>
      <td><strong>PaddleOCR Detect + VietOCR</strong></td>
      <td>Offline GPU/CPU</td>
      <td class="num"><strong>33.7%</strong></td>
      <td class="num"><strong>53.1%</strong></td>
      <td class="num">30.9%</td>
      <td class="num">1.59s</td>
    </tr>
    <tr>
      <td class="ctr"><strong>3</strong></td>
      <td><strong>PaddleOCR (PP-OCRv6)</strong></td>
      <td>Offline CPU</td>
      <td class="num">35.3%</td>
      <td class="num">69.6%</td>
      <td class="num"><strong>28.0%</strong></td>
      <td class="num">11.18s</td>
    </tr>
    <tr>
      <td class="ctr"><strong>4</strong></td>
      <td><strong>EasyOCR (vi+en)</strong></td>
      <td>Offline GPU (RTX 5070)</td>
      <td class="num">38.2%</td>
      <td class="num">74.2%</td>
      <td class="num">33.7%</td>
      <td class="num"><strong>0.64s</strong></td>
    </tr>
    <tr>
      <td class="ctr"><strong>5</strong></td>
      <td><strong>Tesseract 5 (vie+eng)</strong></td>
      <td>Offline CPU cổ điển</td>
      <td class="num">61.0%</td>
      <td class="num">90.5%</td>
      <td class="num">57.5%</td>
      <td class="num">1.81s</td>
    </tr>
  </tbody>
</table>

<div class="fig">
  <img src="{c_ocr}" alt="Biểu đồ CER WER 5 công cụ OCR" style="max-height:185px;" />
  <div class="fig-cap">Hình 2: So sánh CER/WER của 5 công cụ OCR trên 30 ảnh bìa thật. OCR.space dẫn đầu tổng thể (30.5% CER); VietOCR dẫn đầu nhóm Offline Tiếng Việt (giảm 16.5% WER so với PaddleOCR mặc định); Tesseract xếp cuối do yếu với font nghệ thuật.</div>
</div>

<h3>4.2. Đánh giá độc lập 5 công cụ KWE so với Nhãn Con người (30 văn bản chuẩn)</h3>
<table>
  <thead>
    <tr>
      <th class="ctr" style="width:6%">Hạng</th>
      <th style="width:20%">Công cụ KWE</th>
      <th style="width:17%">Trường phái</th>
      <th class="num">Precision</th>
      <th class="num">Recall</th>
      <th class="num">Token F1</th>
      <th class="num">Jaccard</th>
      <th class="num">Fuzzy Rec</th>
      <th class="num">Top-1</th>
      <th class="num">Tốc độ</th>
    </tr>
  </thead>
  <tbody>
    <tr class="hl">
      <td class="ctr"><strong>1</strong></td>
      <td><strong>KeyBERT</strong></td>
      <td>Học sâu (SBERT)</td>
      <td class="num">37.0%</td>
      <td class="num"><strong>49.5%</strong></td>
      <td class="num"><strong>41.2%</strong></td>
      <td class="num"><strong>29.0%</strong></td>
      <td class="num"><strong>48.3%</strong></td>
      <td class="num"><strong>56.7%</strong></td>
      <td class="num">1,576ms</td>
    </tr>
    <tr>
      <td class="ctr"><strong>2</strong></td>
      <td><strong>YAKE</strong></td>
      <td>Thống kê</td>
      <td class="num"><strong>39.3%</strong></td>
      <td class="num">39.3%</td>
      <td class="num">38.3%</td>
      <td class="num">28.7%</td>
      <td class="num">45.0%</td>
      <td class="num">46.7%</td>
      <td class="num">40.9ms</td>
    </tr>
    <tr>
      <td class="ctr"><strong>3</strong></td>
      <td><strong>TextRank</strong></td>
      <td>Đồ thị PageRank</td>
      <td class="num">31.9%</td>
      <td class="num">37.6%</td>
      <td class="num">33.5%</td>
      <td class="num">23.8%</td>
      <td class="num">35.0%</td>
      <td class="num">33.3%</td>
      <td class="num"><strong>2.1ms</strong></td>
    </tr>
    <tr>
      <td class="ctr"><strong>4</strong></td>
      <td><strong>RAKE</strong></td>
      <td>Thống kê</td>
      <td class="num">26.9%</td>
      <td class="num">35.2%</td>
      <td class="num">29.4%</td>
      <td class="num">21.7%</td>
      <td class="num">28.3%</td>
      <td class="num">43.3%</td>
      <td class="num">91.1ms</td>
    </tr>
    <tr>
      <td class="ctr"><strong>5</strong></td>
      <td><strong>Electra NER</strong></td>
      <td>Thực thể NER</td>
      <td class="num">34.5%</td>
      <td class="num">24.8%</td>
      <td class="num">26.9%</td>
      <td class="num">18.5%</td>
      <td class="num">30.0%</td>
      <td class="num">30.0%</td>
      <td class="num">116.1ms</td>
    </tr>
  </tbody>
</table>

<div class="fig">
  <img src="{c_kwe}" alt="Biểu đồ đánh giá độc lập 5 công cụ KWE" style="max-height:180px;" />
  <div class="fig-cap">Hình 3: Đánh giá độc lập 5 công cụ KWE trên 30 văn bản bìa sạch (chưa có thông tin cỡ chữ) đối chiếu với danh sách từ khóa Con người.</div>
</div>

<div class="callout callout-amber">
  <strong>Phát hiện quan trọng từ đánh giá độc lập KWE:</strong> Ngay cả khi văn bản sạch 100%, KWE thuần vẫn chỉ đạt tối đa <strong>F1 = 41.2%</strong> vì mất thông tin cỡ chữ — ví dụ trên bìa <em>Chiến Thắng Con Quỷ Trong Bạn</em> và <em>Đời Ngắn Đừng Ngủ Dài</em>, cả <code>KeyBERT</code> lẫn <code>Electra NER</code> đều bị đánh lừa bởi tên dịch giả (<em>Xuân Huy</em>, <em>Phạm Anh Tuấn</em>), tên NXB và cụm tên sách khác in trên bìa.
</div>

<!-- ============================ PAGE 4 ============================ -->
<div class="page-break"></div>

<h2>5. Giải pháp kết nối Best OCR – Best KWE và Chứng minh hiệu quả (NOTE B)</h2>
<p>Thay vì ghép nối ngẫu nhiên giữa các công cụ, hệ thống chọn <strong>Best OCR (OCR.space Engine 2)</strong> và kết nối sang <strong>KWE</strong> thông qua <strong>Tầng cầu nối Lọc cỡ chữ Bounding Box</strong>. Thực nghiệm đối chứng (Ablation) chứng minh tầng cầu nối tạo ra bước nhảy quyết định:</p>

<div class="kpi-row">
  <div class="kpi">
    <div class="k-lbl">Tổ hợp dẫn đầu (Online)</div>
    <div class="k-val">63.3%</div>
    <div class="k-sub">OCR.space + YAKE/TextRank (Top-3: 66.7%)</div>
  </div>
  <div class="kpi">
    <div class="k-lbl">KWE F1 sau cầu nối</div>
    <div class="k-val">0.647</div>
    <div class="k-sub">Vượt xa KWE thuần trên text sạch (0.412)</div>
  </div>
  <div class="kpi">
    <div class="k-lbl">Mức tăng từ Cầu nối</div>
    <div class="k-val">+30.0%</div>
    <div class="k-sub">Top-1 tăng từ 33.3% &rarr; 63.3% (+33.3% EasyOCR)</div>
  </div>
  <div class="kpi">
    <div class="k-lbl">Offline GPU nhanh #1</div>
    <div class="k-val">56.7%</div>
    <div class="k-sub">EasyOCR + RAKE (Top-3: 63.3%, 1.69s/ảnh)</div>
  </div>
</div>

<div class="fig">
  <img src="{c_abl}" alt="Biểu đồ Ablation trước và sau Tầng cầu nối" style="max-height:235px;" />
  <div class="fig-cap">Hình 4: So sánh Top-1 Accuracy giữa nối thẳng văn bản thô (Baseline) và kết nối qua Tầng cầu nối Lọc cỡ chữ (Proposed) trên 30 ảnh thật.</div>
</div>

<div class="fig">
  <img src="{c_hm}" alt="Ma trận 5x5 Top-1 Accuracy trước và sau Tầng cầu nối" style="max-height:230px;" />
  <div class="fig-cap">Hình 5: Bảng đối chứng ma trận 5×5 Top-1 Accuracy (%). Khi qua Tầng cầu nối, đầu vào KWE được lọc gọn còn 6–12 từ sạch, giúp YAKE và TextRank (nhẹ, &lt;41ms, không cần GPU) đạt 63.3% Top-1 / 66.7% Top-3 — vượt KeyBERT (50.0%) và triển khai tốt trên Vercel Serverless.</div>
</div>

<table>
  <thead>
    <tr>
      <th>Tổ hợp tiêu biểu (có Cầu nối)</th>
      <th class="num">Tổng (30)</th>
      <th class="num">N1: In thẳng (8)</th>
      <th class="num">N2: Nghệ thuật (9)</th>
      <th class="num">N3: Thư pháp (7)</th>
      <th class="num">N4: Tiếng Anh (6)</th>
    </tr>
  </thead>
  <tbody>
    <tr class="hl">
      <td><strong>OCR.space + TextRank</strong> <em>(Chính — F1 #1)</em></td>
      <td class="num"><strong>63.3%</strong></td>
      <td class="num"><strong>87.5%</strong></td>
      <td class="num">33.3%</td>
      <td class="num"><strong>42.9%</strong></td>
      <td class="num"><strong>100.0%</strong></td>
    </tr>
    <tr class="hl">
      <td><strong>OCR.space + YAKE</strong> <em>(Chính — Top-3 #1)</em></td>
      <td class="num"><strong>63.3%</strong></td>
      <td class="num"><strong>87.5%</strong></td>
      <td class="num"><strong>44.4%</strong></td>
      <td class="num">28.6%</td>
      <td class="num"><strong>100.0%</strong></td>
    </tr>
    <tr>
      <td><strong>EasyOCR + RAKE</strong> <em>(Offline GPU #1)</em></td>
      <td class="num">56.7%</td>
      <td class="num">87.5%</td>
      <td class="num">44.4%</td>
      <td class="num">14.3%</td>
      <td class="num">83.3%</td>
    </tr>
    <tr>
      <td><strong>VietOCR + Electra NER</strong> <em>(Offline Việt #1)</em></td>
      <td class="num">50.0%</td>
      <td class="num">50.0%</td>
      <td class="num">33.3%</td>
      <td class="num">28.6%</td>
      <td class="num"><strong>100.0%</strong></td>
    </tr>
    <tr>
      <td><strong>Tesseract 5 + YAKE</strong> <em>(Baseline cổ điển)</em></td>
      <td class="num">20.0%</td>
      <td class="num">50.0%</td>
      <td class="num">0.0%</td>
      <td class="num">0.0%</td>
      <td class="num">33.3%</td>
    </tr>
  </tbody>
</table>

<!-- ============================ PAGE 5 ============================ -->
<div class="page-break"></div>

<h2>6. Chức năng của Ứng dụng đã triển khai (Web Online &amp; Cục bộ)</h2>
<p>Để phục vụ kiểm tra trực tiếp không phụ thuộc máy local, nhóm đã đóng gói hoàn chỉnh sản phẩm ứng dụng chạy trực tuyến trên <strong>Vercel</strong> song song với bộ công cụ thực nghiệm GPU cục bộ:</p>

<div class="two-col">
  <div class="box">
    <h3>A. Bản Web Online trên Vercel (Chính)</h3>
    <p><strong>Truy cập:</strong> <a href="https://book-ocr-kwe-benchmark.vercel.app">book-ocr-kwe-benchmark.vercel.app</a></p>
    <ul>
      <li><strong>Kiến trúc Serverless 0đ:</strong> Frontend HTML/CSS/JS + Canvas tương tác kết nối Serverless Function <code>api/analyze.mjs</code> (Node.js, khởi động ~50ms, bảo vệ API Key bằng Environment Variables).</li>
      <li><strong>Tab 1 — Quét bìa 1-chạm (kiểu Google Lens):</strong> Tải ảnh từ máy/điện thoại (tự nén &lt;900 KB) &rarr; tự động kích hoạt <em>Best OCR + Cầu nối Lọc cỡ chữ + TextRank/YAKE + Google Books API</em> &rarr; vẽ khung chữ tương tác trực tiếp trên bìa (xanh = giữ lại, xám nét đứt = nhiễu đã lọc; di chuột từng dòng để soi trên ảnh) &rarr; trả Top-3 sách kèm bìa, tác giả, NXB và ISBN. Kèm mục thu gọn <em>Tùy chỉnh nâng cao</em> để bật/tắt cầu nối đối chứng trực tiếp.</li>
      <li><strong>Tab 2 — Ma trận 5×5 &amp; Ablation:</strong> Xem bảng độc lập 5 OCR &amp; 5 KWE, Heatmap 5×5 chuyển đổi Top-1/Top-3/F1 và mức tăng <code>+Δ</code>, bảng 4 nhóm độ khó.</li>
      <li><strong>Tab 3 — Soi 30 bìa thật:</strong> Lọc theo nhóm độ khó/tìm tên sách, bấm từng bìa so sánh song song văn bản &amp; kết quả tìm kiếm của cả 5 OCR.</li>
    </ul>
  </div>
  <div class="box">
    <h3>B. Bản Thực nghiệm Cục bộ (GPU RTX 5070)</h3>
    <p><strong>Mã nguồn:</strong> <a href="https://github.com/hermitt-NMH/book-ocr-kwe-benchmark">hermitt-NMH/book-ocr-kwe-benchmark</a></p>
    <ul>
      <li><strong>Giao diện Streamlit (<code>app.py</code>):</strong> Cho phép thử nghiệm trực tiếp cả 5 OCR (gồm các mô hình Deep Learning chạy GPU: EasyOCR, VietOCR, PaddleOCR, Surya, Tesseract) và 5 KWE (gồm KeyBERT &amp; Electra NER).</li>
      <li><strong>CLI Benchmark (<code>run_benchmark.py</code>):</strong> Chạy tự động toàn bộ 25 tổ hợp (kèm cờ <code>--ablation</code>), tự tính CER/WER, Precision/Recall/F1, Top-1/Top-3 và xuất thẳng CSV/JSON/Markdown.</li>
      <li><strong>Đánh giá độc lập KWE (<code>evaluate_kwe_standalone.py</code>):</strong> Tách riêng benchmark KWE so với nhãn con người trên 4 độ đo chuẩn (F1, Jaccard, Fuzzy Recall, Top-1).</li>
      <li><strong>Xuất biểu đồ tự động (<code>generate_report_charts.py</code>):</strong> Tự vẽ lại toàn bộ 6 biểu đồ 300 DPI mỗi khi cập nhật dữ liệu/bộ nhãn.</li>
    </ul>
  </div>
</div>

<h2>7. Hạn chế ghi nhận và Kế hoạch hoàn thiện cuối kỳ</h2>

<div class="two-col">
  <div class="box">
    <h3>Hạn chế kỹ thuật đã nhận diện</h3>
    <ul>
      <li><strong>Nhóm ca khó thư pháp &amp; chữ che khuất (N3):</strong> Các bìa chữ uốn cong mạnh (<em>Tuổi Trẻ Đáng Giá Bao Nhiêu</em>, <em>Cây Cam Ngọt Của Tôi</em>), chữ bị hình che đè (<em>Giết Con Chim Nhại</em>) hay nền tối chữ siêu nhỏ (<em>Bố Già</em>) vẫn là giới hạn chung của OCR truyền thống theo khung chữ nhật (Top-1 đạt tối đa 42.9%).</li>
      <li><strong>Lỗi dính chữ của VietOCR:</strong> Trên một số bìa chữ in hoa liền nhau, VietOCR đôi khi mất dấu cách tên tác giả nước ngoài (vd: <code>Robinsharma</code>, <code>Ernesthemingway</code>) làm giảm Top-1 từ tiềm năng thực tế.</li>
    </ul>
  </div>
  <div class="box">
    <h3>Kế hoạch hoàn thiện trước khi bảo vệ</h3>
    <ol>
      <li><strong>Tiếp thu góp ý của giảng viên:</strong> Điều chỉnh bộ nhãn từ khóa con người (nếu cần bổ sung người gán nhãn thứ hai) hoặc tinh chỉnh ngưỡng lọc bố cục.</li>
      <li><strong>Bổ sung Chương 4:</strong> Hoàn thiện bảng phân công công việc, khối lượng và tỷ lệ đóng góp (%) của từng thành viên trong nhóm.</li>
      <li><strong>Đóng gói bản nộp cuối:</strong> Xuất báo cáo tổng kết đầy đủ 4 chương (Word/PDF), hoàn thiện slide thuyết trình và kịch bản demo trực tiếp trên link Vercel.</li>
      <li><strong>Hướng mở rộng (nêu trong báo cáo):</strong> Đề xuất tích hợp VLM (<em>Gemini / Qwen-VL</em>) làm nhánh dự phòng cho riêng ca khó độ tin cậy OCR thấp.</li>
    </ol>
  </div>
</div>

<div class="callout">
  <strong>Tóm tắt điểm chốt trình bày tiến độ:</strong> Hệ thống đã chạy hoàn chỉnh end-to-end với chi phí <strong>0 đồng</strong>, có bằng chứng định lượng rõ ràng cho cả 3 yêu cầu trọng tâm: (1) Đánh giá độc lập OCR &amp; KWE theo bộ độ đo Con người vs AI; (2) Giải pháp kết nối Best OCR – Best KWE qua <strong>Tầng cầu nối Lọc cỡ chữ</strong> tăng đến <strong>+33.3% Top-1 Accuracy</strong>; và (3) Sản phẩm Web App trực tuyến kiểu Google Lens sẵn sàng demo ngay trên mọi thiết bị.
</div>

<div class="footer-note">
  <span>Báo cáo tiến độ đồ án — Hệ thống Tìm kiếm Sách bằng Hình ảnh (OCR &amp; KWE)</span>
  <span>Web Demo: https://book-ocr-kwe-benchmark.vercel.app</span>
</div>

</body>
</html>
"""


def find_browser() -> Path:
    for p in EDGE_CANDIDATES:
        if p.exists():
            return p
    raise FileNotFoundError("Không tìm thấy Microsoft Edge hoặc Google Chrome để xuất PDF.")


def main() -> None:
    HTML_OUT.parent.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    html = build_html()
    HTML_OUT.write_text(html, encoding="utf-8")

    browser = find_browser()
    file_url = HTML_OUT.resolve().as_uri()
    cmd = [
        str(browser),
        "--headless=new",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={PDF_OUT.resolve()}",
        file_url,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not PDF_OUT.exists():
        raise RuntimeError(f"Edge print-to-pdf failed ({res.returncode}): {res.stderr}")

    # Render each PDF page to PNG for visual QA
    for old in PREVIEW_DIR.glob("page_*.png"):
        old.unlink()
    doc = pdfium.PdfDocument(str(PDF_OUT))
    n_pages = len(doc)
    for i in range(n_pages):
        page = doc[i]
        bmp = page.render(scale=2.0)
        pil_img = bmp.to_pil()
        out_png = PREVIEW_DIR / f"page_{i + 1}.png"
        pil_img.save(out_png)
        page.close()
    doc.close()

    print(f"[OK] Đã xuất PDF: {PDF_OUT} ({PDF_OUT.stat().st_size/1024:.1f} KB, {n_pages} trang)")
    print(f"[OK] Đã render {n_pages} trang xem trước vào: {PREVIEW_DIR}")


if __name__ == "__main__":
    main()
