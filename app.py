"""Interactive Streamlit workbench for testing & benchmarking
5 OCR x 5 KWE book-cover search pipelines.

Run:
    streamlit run app.py
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

load_dotenv(ROOT / ".env")

from run_benchmark import run_benchmark
from src.kwe import ALL_KWE_ENGINES, DEFAULT_KWE_ENGINES
from src.layout_filter import LayoutFilterConfig
from src.ocr import ALL_OCR_ENGINES, DEFAULT_OCR_ENGINES
from src.pipeline import check_environment, run_pipeline
from src.search_books import GoogleBooksSearcher
from src.visualize import draw_ocr_boxes

st.set_page_config(
    page_title="Book Cover OCR × KWE Benchmark",
    page_icon="📚",
    layout="wide",
)

st.title("📚 Hệ thống thực nghiệm OCR × KWE tìm kiếm sách bằng hình ảnh")
st.caption(
    "So sánh 5 công cụ OCR × 5 công cụ KWE, kiểm chứng bộ lọc theo cỡ chữ (bounding box) "
    "và tra cứu trực tiếp qua Google Books API (miễn phí 0đ)."
)

# Sidebar configuration
with st.sidebar:
    st.header("⚙️ Cấu hình chung")
    api_key_input = st.text_input(
        "Google Books API Key (tùy chọn)",
        value=os.getenv("GOOGLE_BOOKS_API_KEY", ""),
        type="password",
        help="Miễn phí 100%, không cần thẻ Visa. Tạo tại Google Cloud Console -> Books API.",
    )
    if api_key_input.strip():
        os.environ["GOOGLE_BOOKS_API_KEY"] = api_key_input.strip()

    ocrspace_key = st.text_input(
        "OCR.space API Key (nếu dùng Cloud)",
        value=os.getenv("OCRSPACE_API_KEY", ""),
        type="password",
        help="Mặc định dùng key demo 'helloworld' nếu để trống.",
    )
    if ocrspace_key.strip():
        os.environ["OCRSPACE_API_KEY"] = ocrspace_key.strip()

    st.divider()
    st.subheader("📐 Bộ lọc cỡ chữ (Layout Filter)")
    use_layout = st.checkbox("Bật lọc theo cỡ chữ + danh sách loại trừ", value=True)
    min_rel_h = st.slider(
        "Ngưỡng chiều cao tối thiểu (% so với dòng to nhất)",
        min_value=0.15,
        max_value=0.80,
        value=0.35,
        step=0.05,
        disabled=not use_layout,
    )
    max_blocks = st.slider(
        "Số khối chữ lớn nhất giữ lại",
        min_value=2,
        max_value=8,
        value=5,
        disabled=not use_layout,
    )
    merge_lines = st.checkbox("Gộp các dòng tiêu đề nhiều hàng", value=True, disabled=not use_layout)
    run_google_search = st.checkbox("Gọi API tìm sách (Google Books / Open Library)", value=True)
    search_provider = st.selectbox(
        "Nguồn API tìm sách",
        options=["auto", "google", "openlibrary"],
        index=0,
        format_func=lambda x: {
            "auto": "Tự động (Google Books nếu có Key → Open Library)",
            "google": "Chỉ Google Books API",
            "openlibrary": "Chỉ Open Library (không cần Key)",
        }[x],
        disabled=not run_google_search,
    )

layout_cfg = LayoutFilterConfig(
    enabled=use_layout,
    min_relative_height=min_rel_h,
    max_blocks=max_blocks,
    merge_multiline_titles=merge_lines,
)

tab1, tab2, tab3 = st.tabs([
    "🔍 Thử nghiệm 1 ảnh bìa",
    "📊 Thực nghiệm hàng loạt (5×5 = 25)",
    "🛠️ Trạng thái môi trường & Dữ liệu",
])

# -------------------------------------------------------------------------
# TAB 1: Single Image Interactive Playground
# -------------------------------------------------------------------------
with tab1:
    col_in, col_cfg = st.columns([1.2, 1.8])
    with col_in:
        sample_images = sorted((ROOT / "data" / "images").glob("*.*"))
        sample_images = [p for p in sample_images if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}]

        input_mode = st.radio(
            "Nguồn ảnh bìa sách",
            ["Tải ảnh lên", "Chọn ảnh có sẵn trong data/images"],
            horizontal=True,
        )
        selected_image_path: Path | None = None

        if input_mode == "Tải ảnh lên":
            uploaded = st.file_uploader("Upload ảnh bìa sách (.jpg, .png, .webp)", type=["jpg", "jpeg", "png", "webp"])
            if uploaded is not None:
                tmp_dir = Path(tempfile.gettempdir()) / "book_ocr_uploads"
                tmp_dir.mkdir(parents=True, exist_ok=True)
                selected_image_path = tmp_dir / uploaded.name
                selected_image_path.write_bytes(uploaded.getvalue())
                st.image(str(selected_image_path), caption=uploaded.name, use_container_width=True)
        else:
            if not sample_images:
                st.info("Chưa có ảnh trong thư mục `data/images`. Chạy `python scripts/generate_sample_covers.py` hoặc upload ảnh.")
            else:
                choice = st.selectbox("Chọn ảnh mẫu", sample_images, format_func=lambda p: p.name)
                selected_image_path = choice
                st.image(str(selected_image_path), caption=choice.name, use_container_width=True)

    with col_cfg:
        ocr_choices = st.multiselect(
            "Chọn công cụ OCR để chạy thử",
            options=list(ALL_OCR_ENGINES.keys()),
            default=["paddleocr", "vietocr"],
            format_func=lambda k: f"{k} — {ALL_OCR_ENGINES[k].label}",
        )
        kwe_choices = st.multiselect(
            "Chọn công cụ KWE để chạy thử",
            options=list(ALL_KWE_ENGINES.keys()),
            default=["keybert", "yake", "ner"],
            format_func=lambda k: f"{k} — {ALL_KWE_ENGINES[k].label}",
        )
        run_single = st.button("🚀 Chạy thử nghiệm ảnh này", type="primary", use_container_width=True)

    if run_single:
        if not selected_image_path:
            st.warning("Vui lòng chọn hoặc tải lên 1 ảnh bìa sách trước.")
        elif not ocr_choices or not kwe_choices:
            st.warning("Vui lòng chọn ít nhất 1 OCR và 1 KWE.")
        else:
            searcher = GoogleBooksSearcher(
                cache_path=ROOT / "cache" / "google_books_cache.json",
                provider=search_provider,
            )
            for ocr_name in ocr_choices:
                st.divider()
                st.subheader(f"OCR: {ALL_OCR_ENGINES[ocr_name].label}")

                with st.spinner(f"Đang chạy OCR ({ocr_name})..."):
                    first_pipe = run_pipeline(
                        image_path=selected_image_path,
                        ocr_engine=ocr_name,
                        kwe_engine=kwe_choices[0],
                        layout_config=layout_cfg,
                        searcher=searcher,
                        run_search=run_google_search,
                    )

                if first_pipe.ocr_result.error:
                    st.error(f"Lỗi OCR `{ocr_name}`: {first_pipe.ocr_result.error}")
                    continue

                vis_col, text_col = st.columns([1.1, 1.4])
                with vis_col:
                    annotated = draw_ocr_boxes(
                        selected_image_path,
                        first_pipe.ocr_result.blocks,
                        first_pipe.filtered_blocks if use_layout else None,
                    )
                    st.image(
                        annotated,
                        caption=f"Khung xanh = giữ lại ({len(first_pipe.filtered_blocks)} khối) | Xám = bị lọc | {first_pipe.ocr_result.latency_ms:.0f} ms",
                        use_container_width=True,
                    )

                with text_col:
                    st.markdown("**1. Văn bản OCR thô:**")
                    st.code(first_pipe.ocr_result.full_text or "(trống)", language="text")
                    if use_layout:
                        st.markdown("**2. Sau khi lọc theo cỡ chữ & stoplist:**")
                        st.code(first_pipe.filtered_text or "(trống)", language="text")

                # Compare all chosen KWEs on this OCR output
                kwe_rows = []
                pipes_for_ocr = [first_pipe]
                for kwe_name in kwe_choices[1:]:
                    with st.spinner(f"Đang chạy KWE ({kwe_name})..."):
                        pipes_for_ocr.append(
                            run_pipeline(
                                image_path=selected_image_path,
                                ocr_engine=ocr_name,
                                kwe_engine=kwe_name,
                                layout_config=layout_cfg,
                                searcher=searcher,
                                precomputed_ocr=first_pipe.ocr_result,
                                run_search=run_google_search,
                            )
                        )

                for p in pipes_for_ocr:
                    top1 = f"{p.books[0].title} — {', '.join(p.books[0].authors)}" if p.books else (p.search_error or "(không tìm thấy)")
                    kwe_rows.append({
                        "KWE": p.kwe_engine,
                        "Từ khóa trích xuất": ", ".join(k.phrase for k in p.kwe_result.keywords),
                        "Truy vấn gửi Google Books": p.final_query,
                        "Kết quả Top-1": top1,
                        "KWE (ms)": round(p.kwe_result.latency_ms, 1),
                    })
                st.dataframe(pd.DataFrame(kwe_rows), use_container_width=True, hide_index=True)

                # Show detailed Google Books cards for first KWE
                if run_google_search and first_pipe.books:
                    st.markdown(f"**Top-3 sách trả về cho truy vấn `{first_pipe.final_query}`:**")
                    bcols = st.columns(min(3, len(first_pipe.books)))
                    for idx, book in enumerate(first_pipe.books[:3]):
                        with bcols[idx]:
                            if book.thumbnail:
                                st.image(book.thumbnail, width=90)
                            st.markdown(f"**#{idx + 1}. {book.title}**")
                            st.caption(
                                f"Tác giả: {', '.join(book.authors) or 'N/A'}\n\n"
                                f"NXB: {book.publisher or 'N/A'} ({book.published_date or 'N/A'})\n\n"
                                f"ISBN: `{book.isbn_13 or book.isbn_10 or 'N/A'}`"
                            )

# -------------------------------------------------------------------------
# TAB 2: Full Batch 5x5 Benchmark
# -------------------------------------------------------------------------
with tab2:
    st.markdown(
        "Chạy đồng loạt các tổ hợp **OCR × KWE** trên bộ ảnh trong `data/images/` đối chiếu với `data/ground_truth.csv`."
    )
    c1, c2 = st.columns(2)
    with c1:
        bench_ocrs = st.multiselect(
            "Bộ OCR tham gia benchmark",
            options=list(ALL_OCR_ENGINES.keys()),
            default=DEFAULT_OCR_ENGINES,
        )
    with c2:
        bench_kwes = st.multiselect(
            "Bộ KWE tham gia benchmark",
            options=list(ALL_KWE_ENGINES.keys()),
            default=DEFAULT_KWE_ENGINES,
        )

    ablation_mode = st.checkbox(
        "Chạy so sánh đối chứng (Ablation): chạy cả CÓ lọc cỡ chữ lẫn KHÔNG lọc cỡ chữ",
        value=False,
    )

    if st.button("▶️ Bắt đầu chạy Benchmark", type="primary"):
        if not bench_ocrs or not bench_kwes:
            st.warning("Cần chọn ít nhất 1 OCR và 1 KWE.")
        else:
            prog = st.progress(0.0, text="Đang khởi tạo...")
            status_box = st.empty()

            def _cb(stage: str, done: int, total: int, msg: str):
                frac = min(1.0, done / max(total, 1))
                prog.progress(frac, text=f"[{stage.upper()}] {done}/{total} — {msg}")
                status_box.caption(msg)

            try:
                modes = [False, True] if ablation_mode else [use_layout]
                out = run_benchmark(
                    gt_csv=ROOT / "data" / "ground_truth.csv",
                    images_dir=ROOT / "data" / "images",
                    ocr_engines=bench_ocrs,
                    kwe_engines=bench_kwes,
                    layout_modes=modes,
                    output_dir=ROOT / "results",
                    run_search=run_google_search,
                    search_provider=search_provider,
                    progress_cb=_cb,
                )
                prog.progress(1.0, text="Hoàn tất!")
                st.success("Đã chạy xong benchmark và lưu kết quả vào thư mục `results/`.")

                st.subheader("1. Tổng hợp OCR (CER / WER — càng thấp càng tốt)")
                st.dataframe(out["ocr_summary"], use_container_width=True, hide_index=True)

                st.subheader("2. Tổng hợp các tổ hợp OCR × KWE")
                st.dataframe(out["combo_summary"], use_container_width=True, hide_index=True)

                if run_google_search:
                    st.subheader("3. Ma trận Top-1 Accuracy (OCR × KWE)")
                    for mode in out["combo_summary"]["layout_mode"].unique():
                        sub = out["combo_summary"][out["combo_summary"]["layout_mode"] == mode]
                        pivot = sub.pivot(index="ocr_engine", columns="kwe_engine", values="top1_acc") * 100.0
                        st.markdown(f"**Chế độ: `{mode}` (%)**")
                        st.dataframe(pivot.style.format("{:.1f}%"), use_container_width=True)

                st.download_button(
                    "⬇️ Tải bảng Markdown để dán vào báo cáo",
                    data=out["markdown"].encode("utf-8"),
                    file_name="report_tables.md",
                    mime="text/markdown",
                )
            except Exception as exc:
                st.error(f"Lỗi khi chạy benchmark: {exc}")

    # Show previously saved results if present
    saved_md = ROOT / "results" / "report_tables.md"
    if saved_md.exists():
        with st.expander("📄 Xem kết quả benchmark đã lưu gần nhất (results/report_tables.md)"):
            st.markdown(saved_md.read_text(encoding="utf-8"))

# -------------------------------------------------------------------------
# TAB 3: Environment Diagnostics & Dataset Preview
# -------------------------------------------------------------------------
@st.cache_resource
def _cached_env_check() -> dict:
    return check_environment()


with tab3:
    st.subheader("Kiểm tra phần cứng & thư viện đã cài")
    env = _cached_env_check()

    m1, m2, m3 = st.columns(3)
    m1.metric("GPU", env["gpu"]["name"], f"CUDA {env['gpu']['cuda']}" if env["gpu"]["available"] else "CPU")
    m2.metric("Tesseract Binary", "Đã cài" if env["tesseract_exe"] else "Chưa thấy", env["tesseract_exe"] or "")
    m3.metric(
        "Google Books API Key",
        "Đã thiết lập" if env["google_books_api_key_set"] else "Chưa đặt (có thể bị 429)",
    )

    c_ocr, c_kwe = st.columns(2)
    with c_ocr:
        st.markdown("**Trạng thái 5+1 bộ OCR:**")
        st.dataframe(
            pd.DataFrame([
                {"Engine": k, "Mô tả": v["label"], "Sẵn sàng": "✅" if v["installed"] else "❌", "Ghi chú": v["detail"]}
                for k, v in env["ocr"].items()
            ]),
            use_container_width=True,
            hide_index=True,
        )
    with c_kwe:
        st.markdown("**Trạng thái 5+1 bộ KWE:**")
        st.dataframe(
            pd.DataFrame([
                {"Engine": k, "Mô tả": v["label"], "Sẵn sàng": "✅" if v["installed"] else "❌", "Ghi chú": v["detail"]}
                for k, v in env["kwe"].items()
            ]),
            use_container_width=True,
            hide_index=True,
        )

    st.divider()
    st.subheader("Danh sách dữ liệu hiện tại (`data/ground_truth.csv`)")
    gt_path = ROOT / "data" / "ground_truth.csv"
    if gt_path.exists():
        gt_df = pd.read_csv(gt_path, dtype=str).fillna("")
        gt_df["image_exists"] = gt_df["image_file"].apply(
            lambda f: "✅" if (ROOT / "data" / "images" / f).exists() else "❌ Thiếu ảnh"
        )
        st.dataframe(gt_df, use_container_width=True, hide_index=True)
