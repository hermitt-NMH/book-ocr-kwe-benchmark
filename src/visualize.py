"""Visualize OCR bounding boxes and layout size-filtering results on book covers."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from src.ocr.base import load_rgb_image
from src.schemas import TextBlock
from src.stopwords_vi import strip_accents


def _load_unicode_font(size: int = 16) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\tahoma.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def draw_ocr_boxes(
    image_path: str | Path,
    all_blocks: list[TextBlock],
    kept_blocks: list[TextBlock] | None = None,
) -> Image.Image:
    """Draw detected text boxes on a copy of the cover image.

    Green = kept by layout size filter (title/author candidates)
    Orange/Gray = filtered out (small font or noise stoplist)
    """
    img = load_rgb_image(image_path).copy()
    draw = ImageDraw.Draw(img, "RGBA")
    font = _load_unicode_font(max(13, int(min(img.size) * 0.022)))

    kept_norm = [strip_accents(b.text) for b in (kept_blocks or [])]

    def _is_kept(blk: TextBlock) -> bool:
        if kept_blocks is None:
            return True
        b_norm = strip_accents(blk.text)
        return any(b_norm in kn or kn in b_norm for kn in kept_norm if kn)

    for blk in all_blocks:
        if blk.width <= 0 or blk.height <= 0:
            continue
        x1, y1, x2, y2 = blk.bbox
        kept = _is_kept(blk)
        outline = (16, 185, 129, 255) if kept else (156, 163, 175, 220)
        fill = (16, 185, 129, 40) if kept else (156, 163, 175, 25)
        width = 3 if kept else 2

        if blk.polygon and len(blk.polygon) >= 4:
            pts = [(float(p[0]), float(p[1])) for p in blk.polygon]
            draw.polygon(pts, fill=fill, outline=outline)
        else:
            draw.rectangle([x1, y1, x2, y2], fill=fill, outline=outline, width=width)

        label = f"{blk.text[:28]} (h={int(blk.height)}px)"
        tx = max(2, int(x1))
        ty = max(2, int(y1) - 20)
        text_bbox = draw.textbbox((tx, ty), label, font=font)
        draw.rectangle(
            [text_bbox[0] - 2, text_bbox[1] - 1, text_bbox[2] + 3, text_bbox[3] + 1],
            fill=(17, 24, 39, 200) if kept else (75, 85, 99, 170),
        )
        draw.text((tx, ty), label, fill=(255, 255, 255, 255), font=font)

    return img
