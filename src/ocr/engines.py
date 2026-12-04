"""Implementations of the 5 benchmark OCR engines (+ optional OCR.space Cloud API):
1. Tesseract (pytesseract, vie+eng, line bounding boxes)
2. EasyOCR (CRAFT + CRNN, vi+en, GPU/CPU)
3. PaddleOCR (PP-OCR, Vietnamese/Latin, compatible with 3.x & 2.x)
4. PaddleOCR Detector + VietOCR (Vietnamese-specialized recognition, GPU/CPU)
5. Surya OCR (Multilingual Document OCR with layout/bounding boxes, GPU/CPU)
6. [Optional] OCR.space API (Free Cloud API Engine 2, no credit card required)
"""

from __future__ import annotations

import io
import os
import shutil
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from src.ocr.base import BaseOCR, load_rgb_image, polygon_to_bbox
from src.schemas import TextBlock
from src.stopwords_vi import normalize_whitespace


def _find_tesseract_exe() -> str | None:
    env_cmd = os.getenv("TESSERACT_CMD", "").strip()
    if env_cmd and Path(env_cmd).exists():
        return env_cmd
    which = shutil.which("tesseract")
    if which:
        return which
    candidates = [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        str(Path.home() / "AppData" / "Local" / "Programs" / "Tesseract-OCR" / "tesseract.exe"),
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    return None


class TesseractOCREngine(BaseOCR):
    name = "tesseract"
    label = "Tesseract 5 (vie+eng)"
    engine_type = "Offline CPU"

    def __init__(self, lang: str = "vie+eng", preprocess: bool = False) -> None:
        self.lang = lang
        self.preprocess = preprocess

    def _preprocess_image(self, rgb_img: Image.Image) -> Image.Image:
        arr = np.array(rgb_img)
        gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
        upscaled = cv2.resize(gray, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(upscaled)
        _, thresh = cv2.threshold(enhanced, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        return Image.fromarray(thresh)

    def _recognize_impl(self, image_path: str) -> tuple[list[TextBlock], int, int]:
        import pytesseract

        exe = _find_tesseract_exe()
        if not exe:
            raise RuntimeError(
                "Không tìm thấy tesseract.exe. Cài bằng: winget install UB-Mannheim.TesseractOCR"
            )
        pytesseract.pytesseract.tesseract_cmd = exe

        rgb_img = load_rgb_image(image_path)
        w, h = rgb_img.size

        # Prefer project-local cache/tessdata if vie.traineddata is installed there
        local_tessdata = Path(__file__).resolve().parents[2] / "cache" / "tessdata"
        try:
            sys_langs = set(pytesseract.get_languages(config=""))
        except Exception:
            sys_langs = {"eng"}

        if "vie" not in sys_langs and (local_tessdata / "vie.traineddata").exists():
            os.environ["TESSDATA_PREFIX"] = str(local_tessdata)
            try:
                avail_langs = set(pytesseract.get_languages(config=""))
            except Exception:
                avail_langs = {"vie", "eng"}
        else:
            avail_langs = sys_langs

        lang_parts = [p for p in self.lang.split("+") if p in avail_langs]
        lang_to_use = "+".join(lang_parts) if lang_parts else "eng"

        proc_img = self._preprocess_image(rgb_img) if self.preprocess else rgb_img
        scale = 2.0 if self.preprocess else 1.0

        data = pytesseract.image_to_data(
            proc_img,
            lang=lang_to_use,
            config="--oem 3 --psm 11",
            output_type=pytesseract.Output.DICT,
        )

        # Group words into lines using (block_num, par_num, line_num)
        line_groups: dict[tuple[int, int, int], list[dict]] = defaultdict(list)
        n = len(data["text"])
        for i in range(n):
            txt = normalize_whitespace(data["text"][i])
            try:
                conf = float(data["conf"][i])
            except Exception:
                conf = -1.0
            if not txt or conf < 0:
                continue
            key = (int(data["block_num"][i]), int(data["par_num"][i]), int(data["line_num"][i]))
            line_groups[key].append({
                "text": txt,
                "conf": conf / 100.0,
                "x1": float(data["left"][i]) / scale,
                "y1": float(data["top"][i]) / scale,
                "x2": float(data["left"][i] + data["width"][i]) / scale,
                "y2": float(data["top"][i] + data["height"][i]) / scale,
            })

        blocks: list[TextBlock] = []
        for words in line_groups.values():
            line_text = " ".join(item["text"] for item in words)
            avg_conf = sum(item["conf"] for item in words) / len(words)
            x1 = min(item["x1"] for item in words)
            y1 = min(item["y1"] for item in words)
            x2 = max(item["x2"] for item in words)
            y2 = max(item["y2"] for item in words)
            blocks.append(
                TextBlock(
                    text=line_text,
                    confidence=round(avg_conf, 4),
                    bbox=[x1, y1, x2, y2],
                    polygon=[[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
                )
            )
        return blocks, w, h


class EasyOCREngine(BaseOCR):
    name = "easyocr"
    label = "EasyOCR (vi+en)"
    engine_type = "Offline GPU/CPU"

    def __init__(self, langs: list[str] | None = None) -> None:
        self.langs = langs or ["vi", "en"]
        self._reader = None

    def _get_reader(self):
        if self._reader is None:
            import easyocr
            import torch

            use_gpu = torch.cuda.is_available()
            self._reader = easyocr.Reader(self.langs, gpu=use_gpu, verbose=False)
        return self._reader

    def _recognize_impl(self, image_path: str) -> tuple[list[TextBlock], int, int]:
        rgb_img = load_rgb_image(image_path)
        w, h = rgb_img.size
        reader = self._get_reader()
        raw = reader.readtext(np.array(rgb_img), detail=1, paragraph=False)

        blocks: list[TextBlock] = []
        for poly, text, conf in raw:
            pts = [[float(p[0]), float(p[1])] for p in poly]
            blocks.append(
                TextBlock(
                    text=normalize_whitespace(str(text)),
                    confidence=round(float(conf), 4),
                    bbox=polygon_to_bbox(pts),
                    polygon=pts,
                )
            )
        return blocks, w, h


class PaddleOCREngine(BaseOCR):
    name = "paddleocr"
    label = "PaddleOCR (PP-OCR)"
    engine_type = "Offline CPU/ONNX"

    def __init__(self, lang: str = "vi") -> None:
        self.lang = lang
        self._ocr = None
        self._backend: str | None = None
        self._box_cache: dict[str, tuple[list[TextBlock], int, int]] = {}

    def _get_ocr(self):
        if self._ocr is not None:
            return self._ocr

        # Try native PaddleOCR first; if Windows Smart App Control blocks unsigned libpaddle.pyd,
        # transparently use RapidOCR (official Baidu PP-OCR models running on Microsoft-signed ONNX Runtime).
        try:
            os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
            cache_dir = Path(__file__).resolve().parents[2] / "cache" / "paddlex"
            cache_dir.mkdir(parents=True, exist_ok=True)
            os.environ.setdefault("PADDLE_PDX_CACHE_HOME", str(cache_dir))
            from paddleocr import PaddleOCR

            try:
                self._ocr = PaddleOCR(
                    lang=self.lang,
                    enable_mkldnn=False,
                    use_doc_orientation_classify=False,
                    use_doc_unwarping=False,
                    use_textline_orientation=False,
                )
            except TypeError:
                self._ocr = PaddleOCR(lang=self.lang, enable_mkldnn=False, use_angle_cls=True, show_log=False)
            self._backend = "paddleocr"
            return self._ocr
        except Exception as paddle_err:
            try:
                from rapidocr_onnxruntime import RapidOCR

                self._ocr = RapidOCR()
                self._backend = "rapidocr_onnx"
                return self._ocr
            except Exception as rapid_err:
                raise RuntimeError(
                    f"PaddleOCR bị chặn/lỗi ({paddle_err}); RapidOCR ONNX fallback cũng lỗi ({rapid_err})"
                ) from rapid_err

    def _recognize_impl(self, image_path: str) -> tuple[list[TextBlock], int, int]:
        if image_path in self._box_cache:
            return self._box_cache[image_path]

        rgb_img = load_rgb_image(image_path)
        w, h = rgb_img.size
        ocr = self._get_ocr()

        bgr_arr = cv2.cvtColor(np.array(rgb_img), cv2.COLOR_RGB2BGR)
        blocks: list[TextBlock] = []

        if self._backend == "rapidocr_onnx":
            result, _ = ocr(bgr_arr)
            for item in result or []:
                poly, text, score = item[0], item[1], item[2]
                pts = [[float(p[0]), float(p[1])] for p in poly]
                blocks.append(
                    TextBlock(
                        text=normalize_whitespace(str(text)),
                        confidence=round(float(score), 4),
                        bbox=polygon_to_bbox(pts),
                        polygon=pts,
                    )
                )
            self._box_cache[image_path] = (blocks, w, h)
            return blocks, w, h

        try:
            if hasattr(ocr, "predict"):
                results = ocr.predict(bgr_arr)
                for res in results:
                    texts = res.get("rec_texts", []) if isinstance(res, dict) else getattr(res, "rec_texts", [])
                    polys = res.get("dt_polys", []) if isinstance(res, dict) else getattr(res, "dt_polys", [])
                    scores = res.get("rec_scores", []) if isinstance(res, dict) else getattr(res, "rec_scores", [])
                    if not texts and hasattr(res, "__getitem__"):
                        try:
                            texts = res["rec_texts"]
                            polys = res["dt_polys"]
                            scores = res["rec_scores"]
                        except Exception:
                            pass
                    for text, poly, score in zip(texts, polys, scores):
                        pts = [[float(p[0]), float(p[1])] for p in np.asarray(poly).tolist()]
                        blocks.append(
                            TextBlock(
                                text=normalize_whitespace(str(text)),
                                confidence=round(float(score), 4),
                                bbox=polygon_to_bbox(pts),
                                polygon=pts,
                            )
                        )
            else:
                raw = ocr.ocr(bgr_arr, cls=True)
                for page in raw or []:
                    for line in page or []:
                        poly, (text, score) = line[0], line[1]
                        pts = [[float(p[0]), float(p[1])] for p in poly]
                        blocks.append(
                            TextBlock(
                                text=normalize_whitespace(str(text)),
                                confidence=round(float(score), 4),
                                bbox=polygon_to_bbox(pts),
                                polygon=pts,
                            )
                        )
            self._box_cache[image_path] = (blocks, w, h)
            return blocks, w, h
        except Exception:
            # Automatic fallback to RapidOCR ONNX if native Paddle runtime hits Windows OneDNN/PIR errors
            from rapidocr_onnxruntime import RapidOCR

            self._ocr = RapidOCR()
            self._backend = "rapidocr_onnx"
            result, _ = self._ocr(bgr_arr)
            for item in result or []:
                poly, text, score = item[0], item[1], item[2]
                pts = [[float(p[0]), float(p[1])] for p in poly]
                blocks.append(
                    TextBlock(
                        text=normalize_whitespace(str(text)),
                        confidence=round(float(score), 4),
                        bbox=polygon_to_bbox(pts),
                        polygon=pts,
                    )
                )
            self._box_cache[image_path] = (blocks, w, h)
            return blocks, w, h


class VietOCREngine(BaseOCR):
    """Two-stage Vietnamese-specialized OCR:
    Stage 1: Detect text bounding boxes (reuses PaddleOCR detector, or EasyOCR fallback)
    Stage 2: Crop each detected box and recognize text using VietOCR (vgg_transformer)
    """

    name = "vietocr"
    label = "PaddleOCR Detect + VietOCR"
    engine_type = "Offline GPU/CPU (Chuyên Tiếng Việt)"

    def __init__(self, model_name: str = "vgg_transformer") -> None:
        self.model_name = model_name
        self._predictor = None

    def _get_predictor(self):
        if self._predictor is None:
            import torch
            from vietocr.tool.config import Cfg
            from vietocr.tool.predictor import Predictor

            config = Cfg.load_config_from_name(self.model_name)
            config["cnn"]["pretrained"] = False
            config["device"] = "cuda:0" if torch.cuda.is_available() else "cpu"
            self._predictor = Predictor(config)
        return self._predictor

    def _detect_boxes(self, image_path: str) -> list[TextBlock]:
        # Prefer PaddleOCR boxes (very tight line detection); fall back to EasyOCR if needed
        try:
            paddle_res = get_ocr_engine("paddleocr").recognize(image_path)
            if not paddle_res.error and paddle_res.blocks:
                return paddle_res.blocks
        except Exception:
            pass
        easy_res = get_ocr_engine("easyocr").recognize(image_path)
        return easy_res.blocks

    def _recognize_impl(self, image_path: str) -> tuple[list[TextBlock], int, int]:
        rgb_img = load_rgb_image(image_path)
        w, h = rgb_img.size
        detected = self._detect_boxes(image_path)
        predictor = self._get_predictor()

        blocks: list[TextBlock] = []
        for det in detected:
            x1, y1, x2, y2 = det.bbox
            # Add small padding around crop so Vietnamese top/bottom diacritics aren't clipped
            pad_x = max(2, int((x2 - x1) * 0.03))
            pad_y = max(3, int((y2 - y1) * 0.12))
            cx1 = max(0, int(x1) - pad_x)
            cy1 = max(0, int(y1) - pad_y)
            cx2 = min(w, int(x2) + pad_x)
            cy2 = min(h, int(y2) + pad_y)
            if cx2 - cx1 < 4 or cy2 - cy1 < 4:
                continue

            crop = rgb_img.crop((cx1, cy1, cx2, cy2))
            try:
                text, prob = predictor.predict(crop, return_prob=True)
            except TypeError:
                text = predictor.predict(crop)
                prob = det.confidence

            blocks.append(
                TextBlock(
                    text=normalize_whitespace(str(text)),
                    confidence=round(float(prob), 4),
                    bbox=det.bbox,
                    polygon=det.polygon,
                )
            )
        return blocks, w, h


class SuryaOCREngine(BaseOCR):
    name = "surya"
    label = "Surya OCR (Multilingual)"
    engine_type = "Offline GPU/CPU"

    def __init__(self) -> None:
        self._det = None
        self._rec = None
        self._mode = None

    def _load(self):
        if self._det is not None:
            return
        # Support Surya 0.14+ (FoundationPredictor) and 0.9-0.13 (DetectionPredictor + RecognitionPredictor)
        from surya.detection import DetectionPredictor
        from surya.recognition import RecognitionPredictor

        self._det = DetectionPredictor()
        try:
            from surya.foundation import FoundationPredictor

            foundation = FoundationPredictor()
            self._rec = RecognitionPredictor(foundation)
            self._mode = "foundation"
        except Exception:
            self._rec = RecognitionPredictor()
            self._mode = "direct"

    def _recognize_impl(self, image_path: str) -> tuple[list[TextBlock], int, int]:
        rgb_img = load_rgb_image(image_path)
        w, h = rgb_img.size
        self._load()

        if self._mode == "foundation":
            preds = self._rec([rgb_img], det_predictor=self._det)
        else:
            try:
                preds = self._rec([rgb_img], [["vi", "en"]], self._det)
            except TypeError:
                preds = self._rec([rgb_img], det_predictor=self._det)

        blocks: list[TextBlock] = []
        if preds:
            page = preds[0]
            for line in getattr(page, "text_lines", []) or []:
                text = normalize_whitespace(str(getattr(line, "text", "")))
                conf = float(getattr(line, "confidence", 0.9) or 0.9)
                bbox = [float(v) for v in getattr(line, "bbox", [0, 0, 0, 0])]
                poly = getattr(line, "polygon", None)
                pts = (
                    [[float(p[0]), float(p[1])] for p in poly]
                    if poly
                    else [[bbox[0], bbox[1]], [bbox[2], bbox[1]], [bbox[2], bbox[3]], [bbox[0], bbox[3]]]
                )
                blocks.append(TextBlock(text=text, confidence=round(conf, 4), bbox=bbox, polygon=pts))
        return blocks, w, h


class OCRSpaceEngine(BaseOCR):
    """Optional Cloud OCR engine (Free tier 25,000 req/month, NO credit card needed)."""

    name = "ocrspace"
    label = "OCR.space API (Cloud Free - Engine 2)"
    engine_type = "Cloud API (Miễn phí)"

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = (api_key or os.getenv("OCRSPACE_API_KEY", "") or "helloworld").strip()

    def _compress_under_1mb(self, rgb_img: Image.Image) -> tuple[bytes, float]:
        """Resize/compress image to stay below OCR.space 1MB free-tier limit."""
        scale = 1.0
        img = rgb_img
        if max(img.size) > 1600:
            scale = 1600.0 / max(img.size)
            img = img.resize((int(img.width * scale), int(img.height * scale)), Image.Resampling.LANCZOS)

        for quality in (88, 75, 60, 45):
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=quality, optimize=True)
            data = buf.getvalue()
            if len(data) <= 950_000:
                return data, scale
        return data, scale

    def _recognize_impl(self, image_path: str) -> tuple[list[TextBlock], int, int]:
        import time
        import requests

        rgb_img = load_rgb_image(image_path)
        w, h = rgb_img.size
        img_bytes, scale = self._compress_under_1mb(rgb_img)

        last_err = None
        payload = None
        for attempt in range(3):
            try:
                if attempt > 0:
                    time.sleep(2.0 * attempt)
                resp = requests.post(
                    "https://api.ocr.space/parse/image",
                    headers={"apikey": self.api_key},
                    files={"file": ("cover.jpg", img_bytes, "image/jpeg")},
                    data={
                        "language": "auto",
                        "OCREngine": "2",
                        "isOverlayRequired": "true",
                        "scale": "true",
                    },
                    timeout=35,
                )
                if resp.status_code in (429, 500, 502, 503, 504):
                    last_err = f"HTTP {resp.status_code}"
                    continue
                resp.raise_for_status()
                payload = resp.json()
                break
            except Exception as exc:
                last_err = str(exc)
        if payload is None:
            raise RuntimeError(f"OCR.space failed after retries: {last_err}")
        time.sleep(0.5)
        if payload.get("IsErroredOnProcessing"):
            err = payload.get("ErrorMessage") or payload.get("ErrorDetails") or "OCR.space error"
            raise RuntimeError(str(err))

        blocks: list[TextBlock] = []
        for parsed in payload.get("ParsedResults", []) or []:
            overlay = parsed.get("TextOverlay") or {}
            lines = overlay.get("Lines") or []
            if lines:
                for line in lines:
                    line_text = normalize_whitespace(line.get("LineText", ""))
                    words = line.get("Words") or []
                    if words:
                        x1 = min(float(wd["Left"]) for wd in words) / scale
                        y1 = min(float(wd["Top"]) for wd in words) / scale
                        x2 = max(float(wd["Left"]) + float(wd["Width"]) for wd in words) / scale
                        y2 = max(float(wd["Top"]) + float(wd["Height"]) for wd in words) / scale
                    else:
                        x1 = y1 = x2 = y2 = 0.0
                    blocks.append(
                        TextBlock(
                            text=line_text,
                            confidence=0.9,
                            bbox=[x1, y1, x2, y2],
                            polygon=[[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
                        )
                    )
            else:
                for raw_line in (parsed.get("ParsedText") or "").splitlines():
                    lt = normalize_whitespace(raw_line)
                    if lt:
                        blocks.append(TextBlock(text=lt, confidence=0.9, bbox=[0, 0, 0, 0]))
        return blocks, w, h


DEFAULT_OCR_ENGINES: list[str] = [
    "tesseract",
    "easyocr",
    "paddleocr",
    "vietocr",
    "ocrspace",
]

ALL_OCR_ENGINES: dict[str, type[BaseOCR]] = {
    "tesseract": TesseractOCREngine,
    "easyocr": EasyOCREngine,
    "paddleocr": PaddleOCREngine,
    "vietocr": VietOCREngine,
    "surya": SuryaOCREngine,
    "ocrspace": OCRSpaceEngine,
}

_OCR_INSTANCES: dict[str, BaseOCR] = {}


def get_ocr_engine(name: str) -> BaseOCR:
    key = name.lower().strip()
    if key not in ALL_OCR_ENGINES:
        raise ValueError(f"Unknown OCR engine '{name}'. Available: {list(ALL_OCR_ENGINES.keys())}")
    if key not in _OCR_INSTANCES:
        _OCR_INSTANCES[key] = ALL_OCR_ENGINES[key]()
    return _OCR_INSTANCES[key]
