"""Generate 3 realistic Vietnamese book-cover sample images for smoke-testing
before collecting your 30 real photographed covers.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "images"


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = (
        [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\tahomabd.ttf"]
        if bold
        else [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\tahoma.ttf"]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def draw_centered(draw: ImageDraw.ImageDraw, y: int, text: str, font, fill, width: int) -> None:
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    x = (width - tw) // 2
    draw.text((x, y), text, font=font, fill=fill)


def make_nha_gia_kim(path: Path) -> None:
    w, h = 680, 960
    img = Image.new("RGB", (w, h), color=(242, 212, 134))
    draw = ImageDraw.Draw(img)
    # Decorative sunset band
    draw.rectangle([0, 620, w, 960], fill=(196, 118, 48))
    draw.ellipse([220, 480, 460, 720], fill=(247, 165, 58))

    draw_centered(draw, 55, "ĐÃ BÁN HƠN 100 TRIỆU BẢN TRÊN TOÀN THẾ GIỚI", load_font(20), (110, 50, 15), w)
    draw_centered(draw, 145, "PAULO COELHO", load_font(44, bold=True), (60, 30, 10), w)
    draw_centered(draw, 280, "NHÀ GIẢ KIM", load_font(84, bold=True), (145, 25, 15), w)
    draw_centered(draw, 415, "Tiểu thuyết kinh điển về hành trình theo đuổi ước mơ", load_font(22), (80, 45, 20), w)
    draw_centered(draw, 845, "Lê Chu Cầu dịch", load_font(22), (255, 240, 215), w)
    draw_centered(draw, 895, "NXB HỘI NHÀ VĂN • NHÃ NAM", load_font(20, bold=True), (255, 240, 215), w)
    img.save(path)


def make_chien_thang_con_quy(path: Path) -> None:
    w, h = 680, 960
    img = Image.new("RGB", (w, h), color=(18, 18, 22))
    draw = ImageDraw.Draw(img)
    draw.rectangle([30, 30, w - 30, h - 30], outline=(218, 165, 32), width=4)

    draw_centered(draw, 75, "Tác giả cuốn bestseller THINK AND GROW RICH", load_font(24), (210, 210, 215), w)
    draw_centered(draw, 135, "NAPOLEON HILL", load_font(54, bold=True), (255, 215, 64), w)
    draw_centered(draw, 290, "CHIẾN THẮNG", load_font(78, bold=True), (255, 204, 0), w)
    draw_centered(draw, 390, "CON QUỶ", load_font(84, bold=True), (255, 204, 0), w)
    draw_centered(draw, 495, "TRONG BẠN", load_font(78, bold=True), (255, 204, 0), w)
    draw_centered(draw, 650, "Bí quyết tự do và thành công", load_font(30), (240, 240, 240), w)
    draw_centered(draw, 845, "Tái bản lần thứ 12 • 128.000đ", load_font(20), (160, 160, 170), w)
    draw_centered(draw, 885, "FIRST NEWS • NXB TỔNG HỢP TP.HCM", load_font(20, bold=True), (200, 180, 110), w)
    img.save(path)


def make_hai_van_dam(path: Path) -> None:
    w, h = 680, 960
    img = Image.new("RGB", (w, h), color=(15, 58, 92))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, w, 320], fill=(24, 92, 138))
    draw.ellipse([110, 620, 570, 860], fill=(10, 42, 68))

    draw_centered(draw, 70, "JULES VERNE", load_font(52, bold=True), (255, 255, 255), w)
    draw_centered(draw, 220, "HAI VẠN DẶM", load_font(76, bold=True), (255, 224, 102), w)
    draw_centered(draw, 325, "DƯỚI ĐÁY BIỂN", load_font(76, bold=True), (255, 224, 102), w)
    draw_centered(draw, 470, "Kiệt tác phiêu lưu khoa học viễn tưởng", load_font(24), (200, 232, 250), w)
    draw_centered(draw, 815, "Đỗ Ca Sơn dịch", load_font(26), (220, 235, 245), w)
    draw_centered(draw, 885, "NXB VĂN HỌC", load_font(22, bold=True), (180, 215, 240), w)
    img.save(path)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    make_nha_gia_kim(OUT_DIR / "sample_nha_gia_kim.png")
    make_chien_thang_con_quy(OUT_DIR / "sample_chien_thang_con_quy.png")
    make_hai_van_dam(OUT_DIR / "sample_hai_van_dam.png")
    print(f"Đã tạo 3 ảnh bìa sách mẫu tại: {OUT_DIR}")


if __name__ == "__main__":
    main()
