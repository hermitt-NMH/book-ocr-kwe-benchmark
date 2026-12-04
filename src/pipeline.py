"""End-to-end Book Cover OCR -> Layout Filter -> KWE -> Google Books Search pipeline."""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path

from dotenv import load_dotenv

from src.kwe import ALL_KWE_ENGINES, get_kwe_engine
from src.layout_filter import (
    LayoutFilterConfig,
    filter_blocks_by_layout,
    rerank_keywords_with_layout,
)
from src.ocr import ALL_OCR_ENGINES, get_ocr_engine
from src.ocr.engines import _find_tesseract_exe
from src.schemas import OCRResult, PipelineResult
from src.search_books import GoogleBooksSearcher

load_dotenv()


def run_pipeline(
    image_path: str | Path,
    ocr_engine: str = "vietocr",
    kwe_engine: str = "keybert",
    layout_config: LayoutFilterConfig | None = None,
    searcher: GoogleBooksSearcher | None = None,
    precomputed_ocr: OCRResult | None = None,
    run_search: bool = True,
) -> PipelineResult:
    """Execute the full 4-step pipeline on a single book cover image."""
    cfg = layout_config or LayoutFilterConfig()

    # Step 2: OCR (reuse cached OCRResult during 5x5 benchmark to avoid 5x redundant OCR work)
    ocr_res = precomputed_ocr if precomputed_ocr is not None else get_ocr_engine(ocr_engine).recognize(image_path)

    # Step 2.5: Layout-aware filtering (bounding-box font size + noise stoplist)
    filtered_blocks, _ = filter_blocks_by_layout(ocr_res.blocks, config=cfg)
    filtered_text = "\n".join(b.text for b in filtered_blocks) if filtered_blocks else ocr_res.full_text

    # Step 3: KWE on filtered text (if layout filter ON) or raw text (if layout filter OFF)
    kwe_input_text = filtered_text if cfg.enabled else ocr_res.full_text
    kwe_res = get_kwe_engine(kwe_engine).extract(kwe_input_text, top_k=6)

    # Combine KWE keywords with layout prominence to construct final search query
    if kwe_res.keywords:
        reranked_kws, final_query = rerank_keywords_with_layout(
            kwe_res.keywords,
            filtered_blocks,
            config=cfg,
            top_n=3,
        )
        kwe_res.keywords = reranked_kws
        kwe_res.query = final_query
    else:
        # Fallback if KWE returned nothing (e.g. NER on abstract title)
        final_query = " ".join(b.text for b in filtered_blocks[:2]) if filtered_blocks else ""
        kwe_res.query = final_query

    # Step 4: Google Books API search
    books = []
    search_latency_ms = 0.0
    search_error = None
    if run_search and final_query:
        api = searcher or GoogleBooksSearcher()
        books, search_latency_ms, search_error = api.search(final_query, max_results=5)

    return PipelineResult(
        image_path=str(image_path),
        ocr_engine=ocr_engine,
        kwe_engine=kwe_engine,
        use_layout_filter=cfg.enabled,
        ocr_result=ocr_res,
        filtered_blocks=filtered_blocks,
        filtered_text=filtered_text,
        kwe_result=kwe_res,
        final_query=final_query,
        books=books,
        search_latency_ms=search_latency_ms,
        search_error=search_error,
    )


def check_environment() -> dict:
    """Inspect local GPU, Tesseract binary, and installed OCR/KWE libraries (fast, no heavy imports)."""
    status: dict = {
        "gpu": {"available": False, "name": "CPU only", "cuda": None},
        "tesseract_exe": _find_tesseract_exe(),
        "google_books_api_key_set": bool(os.getenv("GOOGLE_BOOKS_API_KEY", "").strip()),
        "ocr": {},
        "kwe": {},
    }

    try:
        import torch

        if torch.cuda.is_available():
            status["gpu"] = {
                "available": True,
                "name": torch.cuda.get_device_name(0),
                "cuda": torch.version.cuda,
            }
    except Exception:
        pass

    ocr_module_checks = {
        "tesseract": "pytesseract",
        "easyocr": "easyocr",
        "paddleocr": "paddleocr",
        "vietocr": "vietocr",
        "surya": "surya",
        "ocrspace": "requests",
    }
    for name, mod in ocr_module_checks.items():
        ok = False
        detail = ""
        if name == "paddleocr":
            has_paddle = importlib.util.find_spec("paddleocr") is not None
            has_rapid = importlib.util.find_spec("rapidocr_onnxruntime") is not None
            ok = has_paddle or has_rapid
            detail = "PaddleOCR + RapidOCR ONNX fallback" if (has_paddle and has_rapid) else (
                "PaddleOCR" if has_paddle else ("RapidOCR ONNX" if has_rapid else "Chưa cài")
            )
        else:
            ok = importlib.util.find_spec(mod) is not None
            if not ok:
                detail = f"Thiếu thư viện {mod}"
            elif name == "tesseract" and not status["tesseract_exe"]:
                ok = False
                detail = "Thiếu tesseract.exe (cài UB-Mannheim.TesseractOCR)"
        status["ocr"][name] = {
            "label": ALL_OCR_ENGINES[name].label,
            "installed": ok,
            "detail": detail,
        }

    kwe_module_checks = {
        "rake": "rake_nltk",
        "yake": "yake",
        "textrank": "networkx",
        "keybert": "keybert",
        "ner": "transformers",
        "underthesea_ner": "underthesea",
        "spacy_ner": "spacy",
    }
    for name, mod in kwe_module_checks.items():
        ok = importlib.util.find_spec(mod) is not None
        detail = "" if ok else f"Thiếu thư viện {mod}"
        if name == "underthesea_ner" and ok:
            detail = "Cảnh báo: Windows Smart App Control có thể chặn underthesea_core"
        status["kwe"][name] = {
            "label": ALL_KWE_ENGINES[name].label,
            "installed": ok,
            "detail": detail,
        }

    return status
