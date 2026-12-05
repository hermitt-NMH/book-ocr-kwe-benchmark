"""Generate 6 high-resolution (300 DPI) Vietnamese charts & architecture diagram
for the Final Project Report (Chapters 1, 2, 3) and slides.

Outputs saved to: results/charts/*.png
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
OUT = RES / "charts"

# Clean Vietnamese-capable Windows font + publication styling
plt.rcParams["font.sans-serif"] = ["Segoe UI", "Arial", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.facecolor"] = "#FFFFFF"
plt.rcParams["axes.facecolor"] = "#FFFFFF"
plt.rcParams["axes.edgecolor"] = "#CBD5E1"
plt.rcParams["axes.linewidth"] = 0.9

C_EMERALD_DARK = "#065F46"
C_EMERALD = "#059669"
C_EMERALD_LIGHT = "#6EE7B7"
C_SLATE_DARK = "#0F172A"
C_SLATE = "#475569"
C_SLATE_LIGHT = "#94A3B8"
C_BLUE = "#0284C7"
C_AMBER = "#D97706"
C_ROSE = "#E11D48"

OCR_LABELS = {
    "ocrspace": "OCR.space\n(Engine 2)",
    "vietocr": "Paddle Detect\n+ VietOCR",
    "paddleocr": "PaddleOCR\n(PP-OCRv6)",
    "easyocr": "EasyOCR\n(vi+en GPU)",
    "tesseract": "Tesseract 5\n(vie+eng)",
}

KWE_LABELS = {
    "rake": "RAKE",
    "yake": "YAKE",
    "textrank": "TextRank",
    "keybert": "KeyBERT",
    "ner": "Electra NER",
}


def _style_ax(ax) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="y", linestyle="--", alpha=0.45, color="#CBD5E1")
    ax.set_axisbelow(True)


def chart_01_ocr_cer_wer() -> None:
    df = pd.read_csv(RES / "ocr_summary.csv").sort_values("avg_cer")
    labels = [OCR_LABELS.get(e, e) for e in df["ocr_engine"]]
    x = np.arange(len(labels))
    w = 0.25

    fig, ax = plt.subplots(figsize=(10.5, 5.6))
    b1 = ax.bar(x - w, df["avg_cer"] * 100, w, label="CER (có dấu)", color=C_EMERALD, edgecolor="white")
    b2 = ax.bar(x, df["avg_wer"] * 100, w, label="WER (có dấu)", color=C_BLUE, edgecolor="white")
    b3 = ax.bar(x + w, df["avg_cer_no_accent"] * 100, w, label="CER (không dấu)", color=C_SLATE_LIGHT, edgecolor="white")

    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax.annotate(
                f"{h:.1f}%",
                xy=(bar.get_x() + bar.get_width() / 2, h),
                xytext=(0, 3),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=8.5,
                fontweight="bold",
                color=C_SLATE_DARK,
            )

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9.5, color=C_SLATE_DARK)
    ax.set_ylabel("Tỷ lệ lỗi (%) — Càng thấp càng tốt", fontsize=10, fontweight="bold", color=C_SLATE_DARK)
    ax.set_ylim(0, 106)
    ax.set_title("So sánh tỷ lệ lỗi CER & WER của 5 công cụ OCR trên 30 ảnh bìa sách thật", fontsize=12.5, fontweight="bold", pad=14, color=C_SLATE_DARK)
    ax.legend(frameon=True, facecolor="#F8FAFC", edgecolor="#E2E8F0", fontsize=9.5, loc="upper left")
    _style_ax(ax)

    # Annotate average latency cleanly below x-axis ticks
    lat_note = "Tốc độ TB/ảnh:  " + "  |  ".join(
        f"{row['ocr_engine']}: {row['avg_latency_ms']/1000:.2f}s" for _, row in df.iterrows()
    )
    fig.text(0.5, 0.015, lat_note, ha="center", fontsize=8.5, color=C_SLATE)

    plt.tight_layout(rect=[0, 0.04, 1, 1])
    fig.savefig(OUT / "01_ocr_cer_wer_comparison.png", dpi=300)
    plt.close(fig)


def chart_02_ocr_by_difficulty() -> None:
    df = pd.read_csv(RES / "ocr_per_image.csv")

    def grp(f: str) -> str:
        i = int(f.split("_")[0])
        if i <= 8:
            return "N1: In thẳng &\nẢnh chụp (8)"
        if i <= 17:
            return "N2: Font nghệ thuật &\nNền phức tạp (9)"
        if i <= 24:
            return "N3: Viết tay &\nThư pháp (7)"
        return "N4: Sách\nTiếng Anh (6)"

    df["group"] = df["image_file"].apply(grp)
    order_g = [
        "N1: In thẳng &\nẢnh chụp (8)",
        "N2: Font nghệ thuật &\nNền phức tạp (9)",
        "N3: Viết tay &\nThư pháp (7)",
        "N4: Sách\nTiếng Anh (6)",
    ]
    ocrs = ["ocrspace", "vietocr", "paddleocr", "easyocr", "tesseract"]
    colors = [C_EMERALD, C_BLUE, "#0D9488", C_AMBER, C_ROSE]
    piv = df.pivot_table(index="group", columns="ocr_engine", values="cer", aggfunc="mean").loc[order_g, ocrs] * 100

    x = np.arange(len(order_g))
    w = 0.16
    fig, ax = plt.subplots(figsize=(11.2, 5.6))

    for idx, (ocr, col) in enumerate(zip(ocrs, colors)):
        offset = (idx - 2) * w
        bars = ax.bar(x + offset, piv[ocr], w, label=OCR_LABELS[ocr].replace("\n", " "), color=col, edgecolor="white")
        for bar in bars:
            h = bar.get_height()
            ax.annotate(
                f"{h:.0f}%",
                xy=(bar.get_x() + bar.get_width() / 2, h),
                xytext=(0, 2),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=7.5,
                color=C_SLATE_DARK,
            )

    ax.set_xticks(x)
    ax.set_xticklabels(order_g, fontsize=9.5, color=C_SLATE_DARK)
    ax.set_ylabel("CER trung bình có dấu (%) — Càng thấp càng tốt", fontsize=10, fontweight="bold", color=C_SLATE_DARK)
    ax.set_ylim(0, 88)
    ax.set_title("Phân tích lỗi CER của 5 công cụ OCR theo 4 nhóm độ khó bìa sách", fontsize=12.5, fontweight="bold", pad=14, color=C_SLATE_DARK)
    ax.legend(frameon=True, facecolor="#F8FAFC", edgecolor="#E2E8F0", fontsize=8.5, ncol=3, loc="upper right")
    _style_ax(ax)

    plt.tight_layout()
    fig.savefig(OUT / "02_ocr_cer_by_difficulty.png", dpi=300)
    plt.close(fig)


def chart_03_kwe_standalone() -> None:
    kwe_path = RES / "kwe_standalone_summary.csv"
    if not kwe_path.exists():
        print("[SKIP] Chưa có kwe_standalone_summary.csv")
        return
    df = pd.read_csv(kwe_path).sort_values("avg_f1", ascending=False)
    cat_short = {
        "Học sâu": "Học sâu",
        "Thống kê": "Thống kê",
        "Đồ thị": "Đồ thị",
        "Nhận diện thực thể (NER)": "Thực thể NER",
    }
    labels = [f"{KWE_LABELS.get(e, e)}\n({cat_short.get(c, c)})" for e, c in zip(df["kwe_engine"], df["kwe_category"])]
    x = np.arange(len(labels))
    w = 0.20

    fig, ax = plt.subplots(figsize=(10.8, 5.4))
    b1 = ax.bar(x - 1.5 * w, df["avg_f1"] * 100, w, label="Token F1 vs Con người", color=C_EMERALD, edgecolor="white")
    b2 = ax.bar(x - 0.5 * w, df["avg_jaccard"] * 100, w, label="Jaccard Overlap", color="#0D9488", edgecolor="white")
    b3 = ax.bar(x + 0.5 * w, df["avg_phrase_recall"] * 100, w, label="Fuzzy Phrase Recall (≥0.75)", color=C_BLUE, edgecolor="white")
    b4 = ax.bar(x + 1.5 * w, df["top1_acc"] * 100, w, label="Google Books Top-1 Acc", color=C_AMBER, edgecolor="white")

    for bars in (b1, b2, b3, b4):
        for bar in bars:
            h = bar.get_height()
            ax.annotate(
                f"{h:.1f}%",
                xy=(bar.get_x() + bar.get_width() / 2, h),
                xytext=(0, 3),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=7.8,
                fontweight="bold",
                color=C_SLATE_DARK,
            )

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9.2, color=C_SLATE_DARK)
    ax.set_ylabel("Điểm đánh giá (%) — Càng cao càng tốt", fontsize=10, fontweight="bold", color=C_SLATE_DARK)
    ax.set_ylim(0, 74)
    ax.set_title("Đánh giá độc lập 5 công cụ KWE so với danh sách từ khóa Con người (30 văn bản bìa chuẩn)", fontsize=12, fontweight="bold", pad=14, color=C_SLATE_DARK)
    ax.legend(frameon=True, facecolor="#F8FAFC", edgecolor="#E2E8F0", fontsize=8.8, ncol=2, loc="upper right")
    _style_ax(ax)

    plt.tight_layout()
    fig.savefig(OUT / "03_kwe_standalone_human_vs_ai.png", dpi=300)
    plt.close(fig)


def chart_04_ablation_bridge() -> None:
    df = pd.read_csv(RES / "combo_25_summary.csv")
    pairs = [
        ("ocrspace", "yake", "OCR.space\n+ YAKE"),
        ("ocrspace", "textrank", "OCR.space\n+ TextRank"),
        ("ocrspace", "ner", "OCR.space\n+ Electra NER"),
        ("easyocr", "rake", "EasyOCR\n+ RAKE"),
        ("vietocr", "ner", "VietOCR\n+ Electra NER"),
        ("paddleocr", "ner", "PaddleOCR\n+ Electra NER"),
    ]

    off_vals, on_vals, labels = [], [], []
    for o, k, lbl in pairs:
        v_off = df[(df["layout_mode"] == "layout_off") & (df["ocr_engine"] == o) & (df["kwe_engine"] == k)]["top1_acc"].iloc[0] * 100
        v_on = df[(df["layout_mode"] == "layout_on") & (df["ocr_engine"] == o) & (df["kwe_engine"] == k)]["top1_acc"].iloc[0] * 100
        off_vals.append(v_off)
        on_vals.append(v_on)
        labels.append(lbl)

    x = np.arange(len(labels))
    w = 0.34
    fig, ax = plt.subplots(figsize=(10.8, 5.6))
    b1 = ax.bar(x - w / 2, off_vals, w, label="Nối thẳng văn bản thô (Baseline)", color=C_SLATE_LIGHT, edgecolor="white")
    b2 = ax.bar(x + w / 2, on_vals, w, label="Kết nối qua Tầng cầu nối Lọc cỡ chữ (Proposed)", color=C_EMERALD, edgecolor="white")

    for i, (bar1, bar2) in enumerate(zip(b1, b2)):
        h1, h2 = bar1.get_height(), bar2.get_height()
        diff = h2 - h1
        ax.annotate(f"{h1:.1f}%", xy=(bar1.get_x() + bar1.get_width() / 2, h1), xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=8.5, color=C_SLATE)
        ax.annotate(f"{h2:.1f}%", xy=(bar2.get_x() + bar2.get_width() / 2, h2), xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=9, fontweight="bold", color=C_EMERALD_DARK)
        ax.annotate(
            f"+{diff:.1f}%",
            xy=(x[i] + w / 2, h2 + 5.5),
            ha="center",
            va="bottom",
            fontsize=8.5,
            fontweight="bold",
            color="#FFFFFF",
            bbox=dict(boxstyle="round,pad=0.25", facecolor=C_AMBER, edgecolor="none"),
        )

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9.2, color=C_SLATE_DARK)
    ax.set_ylabel("Top-1 Accuracy trên Google Books (%)", fontsize=10, fontweight="bold", color=C_SLATE_DARK)
    ax.set_ylim(0, 82)
    ax.set_title("Hiệu quả của Tầng cầu nối Lọc cỡ chữ (Bounding-Box Bridge) khi kết nối OCR → KWE", fontsize=12.2, fontweight="bold", pad=14, color=C_SLATE_DARK)
    ax.legend(frameon=True, facecolor="#F8FAFC", edgecolor="#E2E8F0", fontsize=9.2, loc="upper right")
    _style_ax(ax)

    plt.tight_layout()
    fig.savefig(OUT / "04_ablation_bridge_impact.png", dpi=300)
    plt.close(fig)


def chart_05_heatmap_5x5() -> None:
    df = pd.read_csv(RES / "combo_25_summary.csv")
    ocrs = ["ocrspace", "vietocr", "paddleocr", "easyocr", "tesseract"]
    kwes = ["yake", "textrank", "rake", "ner", "keybert"]

    piv_off = df[df["layout_mode"] == "layout_off"].pivot(index="ocr_engine", columns="kwe_engine", values="top1_acc").loc[ocrs, kwes] * 100
    piv_on = df[df["layout_mode"] == "layout_on"].pivot(index="ocr_engine", columns="kwe_engine", values="top1_acc").loc[ocrs, kwes] * 100

    fig, axes = plt.subplots(1, 2, figsize=(13.2, 5.2), sharey=True)
    titles = [
        "A. Nối thẳng văn bản thô (Baseline)",
        "B. Qua Tầng cầu nối Lọc cỡ chữ (Proposed Bridge)",
    ]

    for ax, piv, title in zip(axes, [piv_off, piv_on], titles):
        im = ax.imshow(piv.values, cmap="YlGn", vmin=0, vmax=70, aspect="auto")
        ax.set_xticks(np.arange(len(kwes)))
        ax.set_xticklabels([KWE_LABELS[k] for k in kwes], fontsize=9.5, fontweight="bold")
        ax.set_yticks(np.arange(len(ocrs)))
        ax.set_yticklabels([OCR_LABELS[o].replace("\n", " ") for o in ocrs], fontsize=9.5, fontweight="bold")
        ax.set_title(title, fontsize=11, fontweight="bold", pad=10, color=C_SLATE_DARK)

        for i in range(len(ocrs)):
            for j in range(len(kwes)):
                val = piv.values[i, j]
                txt_col = "#FFFFFF" if val >= 45 else C_SLATE_DARK
                ax.text(j, i, f"{val:.1f}%", ha="center", va="center", color=txt_col, fontsize=9.5, fontweight="bold")

        ax.set_xticks(np.arange(-0.5, len(kwes), 1), minor=True)
        ax.set_yticks(np.arange(-0.5, len(ocrs), 1), minor=True)
        ax.grid(which="minor", color="#FFFFFF", linestyle="-", linewidth=2)
        ax.tick_params(which="minor", bottom=False, left=False)

    fig.suptitle("Ma trận 5×5 Top-1 Accuracy (%) trên 30 ảnh bìa sách thật (Google Books API)", fontsize=13, fontweight="bold", y=0.99, color=C_SLATE_DARK)
    cbar = fig.colorbar(im, ax=axes.ravel().tolist(), shrink=0.86, pad=0.02)
    cbar.set_label("Top-1 Accuracy (%)", fontsize=9.5)

    plt.savefig(OUT / "05_heatmap_5x5_top1.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def chart_06_architecture() -> None:
    fig, ax = plt.subplots(figsize=(13.5, 4.3))
    ax.set_xlim(0, 13.5)
    ax.set_ylim(0, 4.3)
    ax.axis("off")

    def draw_box(x, y, w, h, title, body, fc="#FFFFFF", ec="#CBD5E1", title_c=C_SLATE_DARK, lw=1.6, align="center"):
        box = patches.FancyBboxPatch(
            (x, y), w, h,
            boxstyle="round,pad=0.08,rounding_size=0.14",
            facecolor=fc, edgecolor=ec, linewidth=lw,
        )
        ax.add_patch(box)
        ax.text(x + w / 2, y + h - 0.24, title, ha="center", va="top", fontsize=9.8, fontweight="bold", color=title_c)
        tx = (x + 0.16) if align == "left" else (x + w / 2)
        y_off = 0.80 if "\n" in title else 0.62
        ax.text(tx, y + h - y_off, body, ha=align, va="top", fontsize=8.4, color=C_SLATE, linespacing=1.45)

    def arrow(x1, y1, x2, y2, color=C_SLATE):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color=color, lw=1.9, mutation_scale=14))

    ax.text(6.75, 4.02, "Kiến trúc hệ thống tìm kiếm sách bằng hình ảnh (Best OCR + Tầng cầu nối xử lý nhiễu + Best KWE)", ha="center", va="center", fontsize=12.4, fontweight="bold", color=C_SLATE_DARK)

    draw_box(0.22, 1.05, 2.02, 2.35, "1. Ảnh đầu vào", "Chụp / tải ảnh\nbìa sách thực tế\n(tự nén < 900 KB,\nchuẩn hóa hướng)", fc="#F8FAFC", ec="#94A3B8")
    draw_box(2.58, 1.05, 2.22, 2.35, "2. Best OCR", "OCR.space Engine 2\n(hoặc VietOCR offline)\n\nXuất văn bản thô +\ntọa độ Bounding Box\n[x1, y1, x2, y2]", fc="#EFF6FF", ec=C_BLUE, title_c="#0369A1")

    draw_box(
        5.14, 0.72, 3.30, 2.95,
        "3. Tầng cầu nối xử lý nhiễu\n(OCR -> KWE Layout Bridge)",
        "1) Gộp từ cùng dòng ngang\n2) Lọc Stoplist (NXB, dịch giả,\n    bestseller, giá tiền, slogan)\n3) Xếp hạng cỡ chữ Bounding Box\n    & gộp tiêu đề nhiều dòng\n4) Chấm điểm lai: 0.55 x Layout\n    + 0.45 x KWE Re-ranking",
        fc="#ECFDF5", ec=C_EMERALD, title_c=C_EMERALD_DARK, lw=2.2, align="left",
    )

    draw_box(8.78, 1.05, 2.04, 2.35, "4. Best KWE", "TextRank / YAKE\n(có lọc bố cục)\n\nRút gọn truy vấn\ntên sách + tác giả\n(loại từ trùng lặp)", fc="#FFFBEB", ec=C_AMBER, title_c="#92400E")
    draw_box(11.16, 1.05, 2.12, 2.35, "5. Tra cứu sách", "Google Books API\n(miễn phí, có cache)\n\nTrả Top-3 đầu sách\nkèm bìa, tác giả,\nNXB và mã ISBN", fc="#F8FAFC", ec=C_SLATE_DARK, title_c=C_SLATE_DARK)

    arrow(2.30, 2.22, 2.52, 2.22)
    arrow(4.86, 2.22, 5.08, 2.22, color=C_EMERALD)
    arrow(8.50, 2.22, 8.72, 2.22, color=C_EMERALD)
    arrow(10.88, 2.22, 11.10, 2.22)

    ax.text(6.75, 0.28, "Tầng cầu nối giải quyết bài toán nối Best OCR -> Best KWE (+16.7% đến +33.4% Top-1 Accuracy so với nối thô chuỗi văn bản)", ha="center", va="center", fontsize=9, fontweight="bold", color=C_EMERALD_DARK)

    plt.tight_layout()
    fig.savefig(OUT / "06_architecture_pipeline.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    chart_01_ocr_cer_wer()
    chart_02_ocr_by_difficulty()
    chart_03_kwe_standalone()
    chart_04_ablation_bridge()
    chart_05_heatmap_5x5()
    chart_06_architecture()
    files = sorted(OUT.glob("*.png"))
    print(f"[OK] Đã xuất {len(files)} biểu đồ 300 DPI vào {OUT}:")
    for f in files:
        print(f"  - {f.name} ({f.stat().st_size/1024:.1f} KB)")


if __name__ == "__main__":
    main()
