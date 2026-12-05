/* Book Cover OCR x KWE Online Workbench (Vercel Static + Serverless API) */

const state = {
  data: null,
  activeTab: "live",
  // Live tab state
  uploadedBase64: "",
  selectedPreset: "",
  previewImageEl: null,
  lastAnalysis: null,
  highlightIdx: -1,
  // Benchmark tab state
  hmMetric: "top1",
  hmMode: "layout_on",
  // Explorer tab state
  expGroup: "all",
  expQuery: "",
  expKwe: "yake",
  selectedImageFile: "",
};

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/* ------------------------------------------------------------------------- */
/* Tab Navigation                                                            */
/* ------------------------------------------------------------------------- */
function switchTab(tabId) {
  state.activeTab = tabId;
  $$(".nav-tab").forEach((btn) => {
    const active = btn.dataset.tab === tabId;
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-selected", String(active));
  });
  $$(".tab-panel").forEach((panel) => {
    const active = panel.id === `panel-${tabId}`;
    panel.hidden = !active;
    panel.classList.toggle("is-active", active);
  });
}

/* ------------------------------------------------------------------------- */
/* Canvas Bounding-Box Renderer (Signature Operate Interaction)              */
/* ------------------------------------------------------------------------- */
function drawCoverCanvas(imgEl, diagnostics = [], highlightIdx = -1) {
  const canvas = $("#cover-canvas");
  const ctx = canvas.getContext("2d");
  if (!imgEl || !imgEl.naturalWidth) return;

  canvas.width = imgEl.naturalWidth;
  canvas.height = imgEl.naturalHeight;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(imgEl, 0, 0);

  if (!diagnostics.length) {
    $("#canvas-legend").hidden = true;
    return;
  }
  $("#canvas-legend").hidden = false;

  const lineW = Math.max(2, Math.round(canvas.width / 220));
  diagnostics.forEach((d, idx) => {
    const [x1, y1, x2, y2] = d.bbox || [0, 0, 0, 0];
    if (x2 <= x1 || y2 <= y1) return;
    const isHi = idx === highlightIdx;
    const kept = Boolean(d.kept);

    ctx.save();
    ctx.lineWidth = isHi ? lineW * 2.2 : kept ? lineW * 1.4 : lineW;
    ctx.strokeStyle = isHi ? "#b45309" : kept ? "#059669" : "#94a3b8";
    ctx.fillStyle = isHi
      ? "rgba(217, 119, 6, 0.22)"
      : kept
      ? "rgba(5, 150, 105, 0.14)"
      : "rgba(148, 163, 184, 0.12)";
    if (!kept && !isHi) ctx.setLineDash([6, 4]);

    ctx.fillRect(x1, y1, x2 - x1, y2 - y1);
    ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
    ctx.restore();
  });
}

function loadPreviewFromUrl(url, labelText) {
  const img = new Image();
  img.crossOrigin = "anonymous";
  img.onload = () => {
    state.previewImageEl = img;
    state.lastAnalysis = null;
    state.highlightIdx = -1;
    $("#live-image-label").textContent = labelText;
    drawCoverCanvas(img);
  };
  img.src = url;
}

async function compressFileToDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Không đọc được file ảnh."));
    reader.onload = () => {
      const img = new Image();
      img.onerror = () => reject(new Error("File ảnh không hợp lệ."));
      img.onload = () => {
        const maxDim = 1280;
        let { width, height } = img;
        if (Math.max(width, height) > maxDim) {
          const ratio = maxDim / Math.max(width, height);
          width = Math.round(width * ratio);
          height = Math.round(height * ratio);
        }
        const c = document.createElement("canvas");
        c.width = width;
        c.height = height;
        c.getContext("2d").drawImage(img, 0, 0, width, height);

        let quality = 0.86;
        let dataUrl = c.toDataURL("image/jpeg", quality);
        while (dataUrl.length > 1_100_000 && quality > 0.4) {
          quality -= 0.12;
          dataUrl = c.toDataURL("image/jpeg", quality);
        }
        resolve(dataUrl);
      };
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
}

/* ------------------------------------------------------------------------- */
/* Live Serverless Analysis                                                  */
/* ------------------------------------------------------------------------- */
async function runLiveAnalysis() {
  if (!state.uploadedBase64 && !state.selectedPreset) return;

  const btn = $("#btn-analyze");
  btn.disabled = true;
  $("#live-empty").hidden = true;
  $("#live-error").hidden = true;
  $("#live-results").hidden = true;
  $("#live-loading").hidden = false;
  $("#live-timing").textContent = "Đang xử lý...";

  const payload = {
    kwe_engine: $("#live-kwe-select").value,
    use_layout_filter: $("#live-layout-toggle").checked,
    min_relative_height: Number($("#live-height-range").value) / 100,
    max_blocks: 5,
  };
  if (state.uploadedBase64) {
    payload.image_base64 = state.uploadedBase64;
  } else {
    payload.preset_cover = state.selectedPreset;
  }

  try {
    const resp = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const res = await resp.json();
    if (!resp.ok || res.error) {
      throw new Error(res.error || `HTTP ${resp.status}`);
    }

    state.lastAnalysis = res;
    state.highlightIdx = -1;
    renderLiveResults(res);
  } catch (err) {
    $("#live-error").textContent = `Không thể phân tích bìa sách: ${err.message}`;
    $("#live-error").hidden = false;
    $("#live-timing").textContent = "Lỗi";
  } finally {
    $("#live-loading").hidden = true;
    btn.disabled = false;
  }
}

function renderLiveResults(res) {
  const totalMs = (res.ocr.latency_ms || 0) + (res.kwe.latency_ms || 0) + (res.search.latency_ms || 0);
  $("#live-timing").textContent = `OCR ${res.ocr.latency_ms}ms · Search ${res.search.latency_ms}ms · Tổng ${totalMs}ms`;
  $("#live-provider-badge").textContent = res.search.provider || "Google Books API";
  $("#live-query").textContent = res.kwe.final_query || "(không trích xuất được truy vấn)";

  // Keywords chips
  const kwHtml = (res.kwe.keywords || [])
    .map((k) => `<span class="kw-chip">${esc(k.phrase)}<em>${k.score.toFixed(2)}</em></span>`)
    .join("");
  $("#live-keywords").innerHTML = kwHtml || '<span class="sub-note">Không có từ khóa.</span>';

  // Books list
  const books = res.search.books || [];
  if (books.length) {
    $("#live-books").innerHTML = books
      .slice(0, 3)
      .map(
        (b, i) => `
      <div class="book-row">
        ${
          b.thumbnail
            ? `<img class="book-thumb" src="${esc(b.thumbnail)}" alt="${esc(b.title)}" loading="lazy" />`
            : `<div class="book-thumb" aria-hidden="true"></div>`
        }
        <div>
          <div>
            <span class="book-rank">#${i + 1}</span>
            ${
              b.info_link
                ? `<a class="book-title" href="${esc(b.info_link)}" target="_blank" rel="noopener">${esc(b.title)}</a>`
                : `<span class="book-title">${esc(b.title)}</span>`
            }
          </div>
          <div class="book-meta">
            Tác giả: <strong>${esc((b.authors || []).join(", ") || "Chưa rõ")}</strong>
            ${b.publisher ? ` · NXB: ${esc(b.publisher)}` : ""}
            ${b.published_date ? ` (${esc(b.published_date)})` : ""}
            ${b.isbn ? ` · ISBN: <span class="mono">${esc(b.isbn)}</span>` : ""}
          </div>
        </div>
      </div>`
      )
      .join("");
  } else {
    $("#live-books").innerHTML = `<div class="state-box">Không tìm thấy đầu sách khớp truy vấn${res.search.error ? `: ${esc(res.search.error)}` : ""}.</div>`;
  }

  // Diagnostics table + interactive canvas highlighting
  const diags = res.layout.diagnostics || [];
  const keptCount = diags.filter((d) => d.kept).length;
  $("#live-blocks-count").textContent = `Giữ ${keptCount}/${diags.length} khối`;

  const tbody = $("#live-diag-table tbody");
  tbody.innerHTML = diags
    .map(
      (d, idx) => `
    <tr data-diag-idx="${idx}">
      <td><span class="badge ${d.kept ? "badge-ok" : "badge-muted"}">${d.kept ? "Giữ lại" : "Loại bỏ"}</span></td>
      <td class="mono">${esc(d.text)}</td>
      <td class="num">${d.height}</td>
      <td class="mono">${esc(d.reason)}</td>
    </tr>`
    )
    .join("");

  tbody.querySelectorAll("tr").forEach((tr) => {
    tr.addEventListener("mouseenter", () => {
      state.highlightIdx = Number(tr.dataset.diagIdx);
      drawCoverCanvas(state.previewImageEl, diags, state.highlightIdx);
    });
    tr.addEventListener("mouseleave", () => {
      state.highlightIdx = -1;
      drawCoverCanvas(state.previewImageEl, diags, -1);
    });
  });

  drawCoverCanvas(state.previewImageEl, diags, -1);
  $("#live-results").hidden = false;
}

/* ------------------------------------------------------------------------- */
/* Benchmark Tab: KPI, 5x5 Heatmap, OCR Summary, Group Breakdown, Full 25    */
/* ------------------------------------------------------------------------- */
function renderBenchmarkTab() {
  const { ocr_summary, combo_summary, group_breakdown, meta } = state.data;

  // KPI Strip (derived directly from real benchmark JSON)
  const bestCloud = combo_summary.layout_on[0];
  const bestOffline = combo_summary.layout_on.find((c) => c.ocr !== "ocrspace");
  const baseSame = combo_summary.layout_off.find((c) => c.ocr === bestCloud.ocr && c.kwe === bestCloud.kwe);
  const deltaBest = baseSame ? (bestCloud.top1 - baseSame.top1).toFixed(1) : "0.0";
  const bestOcr = ocr_summary[0];

  $("#kpi-strip").innerHTML = `
    <div class="kpi-item">
      <div class="kpi-label">Tổ hợp dẫn đầu (Cloud 0đ)</div>
      <div class="kpi-value">${bestCloud.top1.toFixed(1)}%</div>
      <div class="kpi-sub">${esc(bestCloud.ocr)} + ${esc(bestCloud.kwe)} · Top-3: ${bestCloud.top3.toFixed(1)}%</div>
    </div>
    <div class="kpi-item">
      <div class="kpi-label">Tổ hợp Offline #1 (GPU)</div>
      <div class="kpi-value">${bestOffline.top1.toFixed(1)}%</div>
      <div class="kpi-sub">${esc(bestOffline.ocr)} + ${esc(bestOffline.kwe)} · Top-3: ${bestOffline.top3.toFixed(1)}%</div>
    </div>
    <div class="kpi-item">
      <div class="kpi-label">Tác động lọc cỡ chữ (Ablation)</div>
      <div class="kpi-value">+${deltaBest}%</div>
      <div class="kpi-sub">${esc(bestCloud.ocr)} + ${esc(bestCloud.kwe)} (${baseSame.top1.toFixed(1)}% → ${bestCloud.top1.toFixed(1)}%)</div>
    </div>
    <div class="kpi-item">
      <div class="kpi-label">CER thấp nhất (30 bìa thật)</div>
      <div class="kpi-value">${(bestOcr.cer * 100).toFixed(1)}%</div>
      <div class="kpi-sub">${esc(bestOcr.label)} · 0 lỗi / ${meta.total_evaluations} lượt</div>
    </div>
  `;

  // OCR Summary Table
  $("#ocr-summary-table").innerHTML = `
    <thead>
      <tr>
        <th>OCR Engine</th>
        <th>Loại</th>
        <th class="num">CER có dấu</th>
        <th class="num">WER có dấu</th>
        <th class="num">CER không dấu</th>
        <th class="num">TB (ms)</th>
      </tr>
    </thead>
    <tbody>
      ${ocr_summary
        .map(
          (r) => `
        <tr>
          <td><strong>${esc(r.label)}</strong></td>
          <td><span class="badge badge-muted">${esc(r.type)}</span></td>
          <td class="num">
            <span class="bar-wrap">
              <span class="bar-track"><span class="bar-fill" style="width:${Math.min(100, Math.round(r.cer * 100))}%"></span></span>
              ${(r.cer * 100).toFixed(1)}%
            </span>
          </td>
          <td class="num">${(r.wer * 100).toFixed(1)}%</td>
          <td class="num">${(r.cer_no_accent * 100).toFixed(1)}%</td>
          <td class="num">${r.latency_ms.toFixed(0)}</td>
        </tr>`
        )
        .join("")}
    </tbody>
  `;

  // Standalone KWE Human-vs-AI table (NOTE A & NOTE C)
  const kweStandalone = state.data.kwe_standalone || [];
  if (kweStandalone.length && $("#kwe-standalone-table")) {
    $("#kwe-standalone-table").innerHTML = `
      <thead>
        <tr>
          <th>KWE Engine</th>
          <th>Nhóm</th>
          <th class="num">Token F1</th>
          <th class="num">Jaccard</th>
          <th class="num">Fuzzy Recall</th>
          <th class="num">Top-1</th>
          <th class="num">TB (ms)</th>
        </tr>
      </thead>
      <tbody>
        ${kweStandalone
          .map(
            (r) => `
          <tr>
            <td><strong>${esc(r.engine)}</strong></td>
            <td><span class="badge badge-muted">${esc(r.category)}</span></td>
            <td class="num"><strong>${(r.f1 * 100).toFixed(1)}%</strong></td>
            <td class="num">${(r.jaccard * 100).toFixed(1)}%</td>
            <td class="num">${(r.phrase_recall * 100).toFixed(1)}%</td>
            <td class="num">${r.top1.toFixed(1)}%</td>
            <td class="num">${r.latency_ms.toFixed(1)}</td>
          </tr>`
          )
          .join("")}
      </tbody>
    `;
  }

  // Group Breakdown Table
  const cols = ["ocrspace+yake", "ocrspace+textrank", "easyocr+rake", "vietocr+ner", "paddleocr+rake", "tesseract+yake"];
  $("#group-breakdown-table").innerHTML = `
    <thead>
      <tr>
        <th>Nhóm độ khó</th>
        ${cols.map((c) => `<th class="num">${esc(c.replace("+", " + "))}</th>`).join("")}
      </tr>
    </thead>
    <tbody>
      ${group_breakdown
        .map(
          (g) => `
        <tr>
          <td><strong>${esc(g.label)}</strong> <span class="mono-pill">${g.count}</span></td>
          ${cols
            .map((c) => {
              const v = g.combo_top1[c];
              return `<td class="num">${v !== null && v !== undefined ? `${v.toFixed(1)}%` : "—"}</td>`;
            })
            .join("")}
        </tr>`
        )
        .join("")}
    </tbody>
  `;

  // Full 25 table (layout_on)
  $("#full-25-table").innerHTML = `
    <thead>
      <tr>
        <th>#</th>
        <th>OCR</th>
        <th>KWE</th>
        <th class="num">CER</th>
        <th class="num">Precision</th>
        <th class="num">Recall</th>
        <th class="num">F1</th>
        <th class="num">Top-1 Acc</th>
        <th class="num">Top-3 Acc</th>
        <th class="num">Latency (ms)</th>
      </tr>
    </thead>
    <tbody>
      ${combo_summary.layout_on
        .map(
          (r, i) => `
        <tr>
          <td class="num">${i + 1}</td>
          <td><strong>${esc(r.ocr)}</strong></td>
          <td>${esc(r.kwe)}</td>
          <td class="num">${r.cer.toFixed(3)}</td>
          <td class="num">${r.precision.toFixed(3)}</td>
          <td class="num">${r.recall.toFixed(3)}</td>
          <td class="num"><strong>${r.f1.toFixed(3)}</strong></td>
          <td class="num"><strong>${r.top1.toFixed(1)}%</strong></td>
          <td class="num">${r.top3.toFixed(1)}%</td>
          <td class="num">${r.latency_ms.toFixed(0)}</td>
        </tr>`
        )
        .join("")}
    </tbody>
  `;

  renderHeatmap();
}

function heatColor(ratio) {
  const r = Math.max(0, Math.min(1, ratio));
  if (r >= 0.85) return { bg: "#065f46", fg: "#ffffff" };
  if (r >= 0.68) return { bg: "#047857", fg: "#ffffff" };
  if (r >= 0.5) return { bg: "#10b981", fg: "#ffffff" };
  if (r >= 0.34) return { bg: "#a7f3d0", fg: "#064e3b" };
  if (r >= 0.18) return { bg: "#ecfdf5", fg: "#065f46" };
  return { bg: "#f8fafc", fg: "#475569" };
}

function renderHeatmap() {
  const { meta, combo_summary } = state.data;
  const ocrs = meta.ocr_order;
  const kwes = meta.kwe_order;

  const mapOn = new Map(combo_summary.layout_on.map((r) => [`${r.ocr}|${r.kwe}`, r]));
  const mapOff = new Map(combo_summary.layout_off.map((r) => [`${r.ocr}|${r.kwe}`, r]));

  const metric = state.hmMetric;
  const mode = state.hmMode;

  const getVal = (row) => {
    if (!row) return 0;
    return metric === "f1" ? row.f1 * 100 : row[metric];
  };

  let html = `<thead><tr><th class="row-head">OCR \\ KWE</th>${kwes
    .map((k) => `<th>${esc(meta.kwe_meta[k]?.label || k)}</th>`)
    .join("")}</tr></thead><tbody>`;

  for (const ocr of ocrs) {
    html += `<tr><th class="row-head">${esc(meta.ocr_meta[ocr]?.label || ocr)}</th>`;
    for (const kwe of kwes) {
      const key = `${ocr}|${kwe}`;
      const onRow = mapOn.get(key);
      const offRow = mapOff.get(key);
      const vOn = getVal(onRow);
      const vOff = getVal(offRow);

      if (mode === "delta") {
        const diff = vOn - vOff;
        const sign = diff > 0 ? "+" : "";
        const bg = diff >= 20 ? "#047857" : diff >= 10 ? "#a7f3d0" : diff > 0 ? "#ecfdf5" : diff < 0 ? "#fff1f2" : "#f8fafc";
        const fg = diff >= 20 ? "#ffffff" : diff < 0 ? "#be123c" : "#065f46";
        html += `<td class="hm-cell" style="background:${bg};color:${fg}">
          ${sign}${metric === "f1" ? (diff / 100).toFixed(3) : `${diff.toFixed(1)}%`}
          <span class="hm-sub">${metric === "f1" ? `${(vOff / 100).toFixed(2)}→${(vOn / 100).toFixed(2)}` : `${vOff.toFixed(0)}%→${vOn.toFixed(0)}%`}</span>
        </td>`;
      } else {
        const val = mode === "layout_on" ? vOn : vOff;
        const maxScale = metric === "f1" ? 70 : 70;
        const { bg, fg } = heatColor(val / maxScale);
        html += `<td class="hm-cell" style="background:${bg};color:${fg}">
          ${metric === "f1" ? (val / 100).toFixed(3) : `${val.toFixed(1)}%`}
        </td>`;
      }
    }
    html += "</tr>";
  }
  html += "</tbody>";
  $("#heatmap-table").innerHTML = html;
}

/* ------------------------------------------------------------------------- */
/* Explorer Tab: 30 Real Book Covers Side-by-Side Inspector                  */
/* ------------------------------------------------------------------------- */
function renderExplorerGrid() {
  const imgs = state.data.images.filter((im) => {
    if (state.expGroup !== "all" && im.group_id !== state.expGroup) return false;
    if (state.expQuery) {
      const q = state.expQuery.toLowerCase();
      return im.title.toLowerCase().includes(q) || im.author.toLowerCase().includes(q);
    }
    return true;
  });

  if (!imgs.length) {
    $("#covers-grid").innerHTML = `<div class="state-box" style="grid-column:1/-1">Không tìm thấy bìa sách khớp bộ lọc.</div>`;
    return;
  }

  if (!imgs.some((im) => im.image_file === state.selectedImageFile)) {
    state.selectedImageFile = imgs[0].image_file;
  }

  $("#covers-grid").innerHTML = imgs
    .map(
      (im) => `
    <button type="button" class="cover-tile ${im.image_file === state.selectedImageFile ? "is-selected" : ""}" data-img="${esc(im.image_file)}">
      <img src="${esc(im.cover_url)}" alt="${esc(im.title)}" loading="lazy" />
      <div class="cover-tile-title">${esc(im.title)}</div>
    </button>`
    )
    .join("");

  $$(".cover-tile").forEach((tile) => {
    tile.addEventListener("click", () => {
      state.selectedImageFile = tile.dataset.img;
      $$(".cover-tile").forEach((t) => t.classList.toggle("is-selected", t.dataset.img === state.selectedImageFile));
      renderInspector();
    });
  });

  renderInspector();
}

function renderInspector() {
  const im = state.data.images.find((x) => x.image_file === state.selectedImageFile);
  if (!im) return;

  $("#insp-title").textContent = im.title;
  $("#insp-group").textContent = im.group_label;

  const kwe = state.expKwe;
  const ocrs = state.data.meta.ocr_order;

  const rows = ocrs
    .map((ocr) => {
      const o = im.ocr[ocr] || {};
      const cOn = im.combos.layout_on[`${ocr}|${kwe}`] || {};
      const badgeClass = cOn.top1 ? "badge-ok" : cOn.top3 ? "badge-warn" : "badge-fail";
      const badgeLabel = cOn.top1 ? "Top-1" : cOn.top3 ? `Top-${cOn.rank}` : "Trượt";
      return `
        <tr>
          <td><strong>${esc(ocr)}</strong><br><span class="mono-pill">CER ${(o.cer * 100).toFixed(0)}%</span></td>
          <td>
            <span class="insp-ocr-text">${esc(o.text || "(trống)")}</span>
          </td>
          <td>
            <div class="mono" style="font-size:0.76rem;margin-bottom:4px;">${esc(cOn.query || "—")}</div>
            <span class="badge ${badgeClass}">${badgeLabel}</span>
            <span style="font-size:0.76rem;color:var(--ink-muted);margin-left:4px;">${esc(cOn.predicted || "")}</span>
          </td>
        </tr>`;
    })
    .join("");

  $("#insp-content").innerHTML = `
    <div class="insp-top">
      <img class="insp-cover" src="${esc(im.cover_url)}" alt="${esc(im.title)}" />
      <div>
        <p class="insp-meta-line"><strong>Tác giả:</strong> ${esc(im.author)}</p>
        <p class="insp-meta-line"><strong>Từ khóa chuẩn:</strong> <span class="mono">${esc(im.keywords.join(" · "))}</span></p>
        <p class="insp-meta-line"><strong>Đặc điểm bìa:</strong> ${esc(im.notes)}</p>
        <button type="button" class="seg-btn is-active" id="btn-send-to-live" style="margin-top:6px;border:1px solid var(--accent-border);color:var(--accent-hover);">
          Thử Live bìa này →
        </button>
      </div>
    </div>
    <div class="table-scroll">
      <table class="data-table">
        <thead>
          <tr>
            <th>OCR</th>
            <th>Văn bản đọc được</th>
            <th>Truy vấn (${esc(kwe)} + lọc cỡ chữ) & Kết quả</th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
  `;

  $("#btn-send-to-live").addEventListener("click", () => {
    state.uploadedBase64 = "";
    state.selectedPreset = im.image_file;
    $("#preset-select").value = im.image_file;
    loadPreviewFromUrl(im.cover_url, im.title);
    switchTab("live");
    runLiveAnalysis();
  });
}

/* ------------------------------------------------------------------------- */
/* Initialization                                                            */
/* ------------------------------------------------------------------------- */
async function init() {
  // Navigation tabs
  $$(".nav-tab").forEach((btn) => btn.addEventListener("click", () => switchTab(btn.dataset.tab)));

  // Live controls
  const dropzone = $("#dropzone");
  const fileInput = $("#file-input");

  dropzone.addEventListener("click", () => fileInput.click());
  dropzone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      fileInput.click();
    }
  });
  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("is-drag");
  });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("is-drag"));
  dropzone.addEventListener("drop", async (e) => {
    e.preventDefault();
    dropzone.classList.remove("is-drag");
    const file = e.dataTransfer?.files?.[0];
    if (file) await handleFilePicked(file);
  });
  fileInput.addEventListener("change", async () => {
    const file = fileInput.files?.[0];
    if (file) await handleFilePicked(file);
  });

  async function handleFilePicked(file) {
    try {
      const dataUrl = await compressFileToDataUrl(file);
      state.uploadedBase64 = dataUrl;
      state.selectedPreset = "";
      $("#preset-select").value = "";
      loadPreviewFromUrl(dataUrl, file.name);
      // Google Lens 1-step UX: start scanning automatically on photo upload
      runLiveAnalysis();
    } catch (err) {
      $("#live-error").textContent = err.message;
      $("#live-error").hidden = false;
    }
  }

  $("#preset-select").addEventListener("change", (e) => {
    const fname = e.target.value;
    if (!fname) return;
    const im = state.data.images.find((x) => x.image_file === fname);
    if (!im) return;
    state.uploadedBase64 = "";
    state.selectedPreset = fname;
    loadPreviewFromUrl(im.cover_url, im.title);
  });

  $("#live-height-range").addEventListener("input", (e) => {
    $("#height-val").textContent = `${e.target.value}%`;
  });

  $("#btn-analyze").addEventListener("click", runLiveAnalysis);

  // Benchmark controls
  $$("[data-metric]").forEach((btn) =>
    btn.addEventListener("click", () => {
      state.hmMetric = btn.dataset.metric;
      $$("[data-metric]").forEach((b) => b.classList.toggle("is-active", b === btn));
      renderHeatmap();
    })
  );
  $$("[data-mode]").forEach((btn) =>
    btn.addEventListener("click", () => {
      state.hmMode = btn.dataset.mode;
      $$("[data-mode]").forEach((b) => b.classList.toggle("is-active", b === btn));
      renderHeatmap();
    })
  );

  // Explorer controls
  $$("#group-filter-bar .seg-btn").forEach((btn) =>
    btn.addEventListener("click", () => {
      state.expGroup = btn.dataset.group;
      $$("#group-filter-bar .seg-btn").forEach((b) => b.classList.toggle("is-active", b === btn));
      renderExplorerGrid();
    })
  );
  $("#explorer-search").addEventListener("input", (e) => {
    state.expQuery = e.target.value.trim();
    renderExplorerGrid();
  });
  $("#explorer-kwe-select").addEventListener("change", (e) => {
    state.expKwe = e.target.value;
    renderInspector();
  });

  // Load exported static benchmark JSON
  const resp = await fetch("/data/benchmark_data.json");
  state.data = await resp.json();

  // Populate preset dropdown
  const selectEl = $("#preset-select");
  selectEl.innerHTML =
    `<option value="">-- Chọn 1 trong 30 bìa sách thật --</option>` +
    state.data.images
      .map((im) => `<option value="${esc(im.image_file)}">${esc(im.title)} — ${esc(im.author)} (${esc(im.group_label)})</option>`)
      .join("");

  // Default preview: #01 Chiến Thắng Con Quỷ Trong Bạn
  const defaultBook = state.data.images[0];
  if (defaultBook) {
    state.selectedPreset = defaultBook.image_file;
    selectEl.value = defaultBook.image_file;
    loadPreviewFromUrl(defaultBook.cover_url, defaultBook.title);
  }

  renderBenchmarkTab();
  renderExplorerGrid();
}

init().catch((err) => {
  console.error(err);
  $("#live-error").textContent = `Lỗi tải dữ liệu thực nghiệm: ${err.message}`;
  $("#live-error").hidden = false;
});
