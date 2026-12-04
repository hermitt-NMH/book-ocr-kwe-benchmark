/**
 * Vercel Serverless Function: POST /api/analyze
 * Live 4-step Book Cover Search Pipeline (zero heavy ML dependencies):
 *   1. Input cover image (uploaded base64 OR preset cover from public/covers/)
 *   2. OCR.space Engine 2 (free Cloud API, returns line/word bounding boxes)
 *   3. Layout-aware Bounding-Box Filter + Vietnamese/English Stoplist + KWE (YAKE / TextRank / RAKE)
 *   4. Google Books API Search (with Open Library automatic fallback)
 */

import fs from "node:fs";
import path from "node:path";

const VI_STOPWORDS = new Set([
  "và", "của", "là", "có", "cho", "với", "trong", "trên", "từ", "đến", "để",
  "được", "các", "những", "một", "như", "khi", "đã", "đang", "sẽ", "không",
  "này", "đó", "ấy", "nào", "tại", "bởi", "về", "vào", "ra", "lên", "xuống",
  "theo", "qua", "cùng", "nhưng", "mà", "hoặc", "hay", "nếu", "thì", "vì",
  "do", "nên", "rằng", "cũng", "chỉ", "rất", "quá", "hơn", "nhất", "còn",
  "lại", "nhiều", "ít", "mọi", "tất", "cả", "đều", "tự", "mình", "ta", "tôi",
  "bạn", "chúng", "họ", "nó", "người", "cách", "làm", "gì", "sao", "ở", "đây",
  "kia", "đâu", "lúc", "sau", "trước", "giữa", "bằng", "nhờ", "dù", "tuy",
  "vẫn", "đừng", "hãy", "vừa", "mới", "chưa", "phải", "cần", "muốn", "biết",
  "thấy", "đi", "lấy", "đưa", "nhận", "mang", "gồm", "gọi", "tên", "cuốn",
  "quyển", "sách", "tập", "phần", "chương",
]);

const EN_STOPWORDS = new Set([
  "a", "an", "the", "and", "or", "but", "if", "in", "on", "at", "to", "for",
  "of", "by", "with", "from", "as", "is", "are", "was", "were", "be", "been",
  "being", "have", "has", "had", "do", "does", "did", "will", "would", "shall",
  "should", "can", "could", "may", "might", "must", "that", "this", "these",
  "those", "it", "its", "he", "she", "they", "we", "you", "i", "me", "my",
  "your", "his", "her", "our", "their", "not", "no", "so", "than", "too",
  "very", "just", "about", "into", "over", "after", "before", "between",
  "through", "during", "without", "within", "along", "across", "book", "books",
]);

const ALL_STOPWORDS = new Set([...VI_STOPWORDS, ...EN_STOPWORDS]);

const NOISE_PHRASES = [
  "nha xuat ban", "nxb", "first news", "nha nam", "thaihabooks", "thai ha",
  "alpha books", "alphabooks", "skybooks", "sky books", "kim dong", "phuong nam",
  "fahasa", "tiki", "tri viet", "minh long", "dong a", "bach viet", "saigon books",
  "van hoc", "hoi nha van", "the gioi", "lao dong", "thanh nien", "dan tri",
  "hong duc", "tong hop", "cong thuong", "phu nu", "tre", "penguin", "harpercollins",
  "random house", "simon schuster", "macmillan", "vintage", "bloomsbury", "omega",
  "sbooks", "1988 books", "da ban", "trieu ban", "nghin ban", "van ban",
  "copies sold", "million copies", "bestseller", "best seller", "new york times",
  "amazon", "goodreads", "tai ban", "an ban", "phien ban", "dac biet", "gioi han",
  "bo sung", "in lan thu", "xuat ban", "ban quyen", "doc quyen", "chinh hang",
  "tac gia cuon", "tac gia cua", "tac gia nhung cuon", "author of", "from the author",
  "foreword by", "introduction by", "translated by", "nguoi dich", "bien dich",
  "hieu dinh", "dich gia", "tuyen chon", "gioi thieu", "loi tua", "loi noi dau",
  "internationally", "worldwide", "international bestseller", "national bestseller",
  "wall street journal", "sunday times", "usa today", "award winner", "giai thuong",
  "sach ban chay", "ban chay nhat", "kiet tac", "gia bia", "vnd", "isbn", "www.",
  "http", ".com", ".vn", "truyen dai", "tap bai viet", "chuyen the thanh phim",
];

const NOISE_PATTERNS = [
  /^\s*[\d\s.,:/\-+#*$€£₫•·]+\s*$/,
  /\b\d{1,3}([.,]\d{3})+\s*(đ|d|vnd|vnđ)?\b/i,
  /\b\d+\s*(triệu|trieu|nghìn|nghin|vạn|van|million|thousand)\s*(bản|ban|copies)\b/i,
  /\b(tái bản|tai ban|in lần thứ|in lan thu)\s*(lần|lan)?\s*(thứ|thu)?\s*\d*\b/i,
  /\b(dịch|dich)\s*$/i,
  /^\s*(người dịch|nguoi dich|dịch giả|dich gia|biên dịch|bien dich)\b/i,
  /^\s*(nxb|nhà xuất bản|nha xuat ban)\b/i,
  /\b(tác giả cuốn|tac gia cuon|author of|from the author)\b/i,
];

function stripAccents(str) {
  return String(str || "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

function normWS(str) {
  return String(str || "").replace(/\s+/g, " ").trim();
}

function escapeRegExp(str) {
  return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function checkNoiseLine(text) {
  const cleaned = normWS(text);
  if (cleaned.length <= 1) return [true, "too_short"];
  const alnum = (cleaned.match(/[\p{L}\p{N}]/gu) || []).length;
  if (alnum < 2 || alnum / Math.max(cleaned.length, 1) < 0.4) {
    return [true, "low_alnum_ratio"];
  }
  for (const pat of NOISE_PATTERNS) {
    if (pat.test(cleaned)) return [true, "pattern_noise"];
  }
  const ascii = stripAccents(cleaned);
  for (const phrase of NOISE_PHRASES) {
    const re = new RegExp(`(?:^|\\W)${escapeRegExp(phrase)}(?:$|\\W)`, "i");
    if (re.test(ascii)) {
      if (phrase === "tre" && !["tre", "nxb tre", "nha xuat ban tre"].includes(ascii.trim())) {
        continue;
      }
      return [true, `stoplist:${phrase}`];
    }
  }
  return [false, ""];
}

function boxMetrics(bbox) {
  const [x1, y1, x2, y2] = bbox;
  const width = Math.max(0, x2 - x1);
  const height = Math.max(0, y2 - y1);
  return {
    width,
    height,
    area: width * height,
    cx: (x1 + x2) / 2,
    cy: (y1 + y2) / 2,
  };
}

function mergeHorizontalLines(blocks) {
  if (blocks.length <= 1) return [...blocks];
  const byY = [...blocks].sort((a, b) => boxMetrics(a.bbox).cy - boxMetrics(b.bbox).cy || a.bbox[0] - b.bbox[0]);
  const rows = [];
  for (const blk of byY) {
    const bm = boxMetrics(blk.bbox);
    let placed = false;
    for (const row of rows) {
      const avgCy = row.reduce((s, r) => s + boxMetrics(r.bbox).cy, 0) / row.length;
      const avgH = Math.max(row.reduce((s, r) => s + boxMetrics(r.bbox).height, 0) / row.length, 10);
      if (Math.abs(bm.cy - avgCy) <= 0.55 * Math.max(avgH, bm.height)) {
        row.push(blk);
        placed = true;
        break;
      }
    }
    if (!placed) rows.push([blk]);
  }
  rows.sort(
    (ra, rb) =>
      ra.reduce((s, r) => s + boxMetrics(r.bbox).cy, 0) / ra.length -
      rb.reduce((s, r) => s + boxMetrics(r.bbox).cy, 0) / rb.length
  );
  return rows.map((row) => {
    row.sort((a, b) => a.bbox[0] - b.bbox[0]);
    const x1 = Math.min(...row.map((b) => b.bbox[0]));
    const y1 = Math.min(...row.map((b) => b.bbox[1]));
    const x2 = Math.max(...row.map((b) => b.bbox[2]));
    const y2 = Math.max(...row.map((b) => b.bbox[3]));
    const conf = row.reduce((s, b) => s + b.confidence, 0) / row.length;
    return {
      text: normWS(row.map((b) => b.text).join(" ")),
      confidence: Number(conf.toFixed(3)),
      bbox: [x1, y1, x2, y2],
      height: Number((y2 - y1).toFixed(1)),
    };
  });
}

function mergeMultilineBlocks(blocks) {
  if (blocks.length <= 1) return [...blocks];
  const ordered = [...blocks]
    .sort((a, b) => a.bbox[1] - b.bbox[1] || a.bbox[0] - b.bbox[0])
    .map((b) => ({ block: b, lineH: Math.max(boxMetrics(b.bbox).height, 1) }));

  const merged = [ordered[0]];
  for (let i = 1; i < ordered.length; i++) {
    const { block: curr, lineH: hCurr } = ordered[i];
    const prevWrap = merged[merged.length - 1];
    const prev = prevWrap.block;
    const hPrev = prevWrap.lineH;

    const ratio = Math.min(hPrev, hCurr) / Math.max(hPrev, hCurr, 1);
    const vGap = curr.bbox[1] - prev.bbox[3];
    const hOverlap = Math.min(prev.bbox[2], curr.bbox[2]) - Math.max(prev.bbox[0], curr.bbox[0]);
    const minW = Math.min(boxMetrics(prev.bbox).width, boxMetrics(curr.bbox).width);
    const cxDiff = Math.abs(boxMetrics(prev.bbox).cx - boxMetrics(curr.bbox).cx);

    if (
      ratio >= 0.65 &&
      vGap >= -0.4 * hCurr &&
      vGap <= 1.2 * hCurr &&
      (hOverlap > 0 || cxDiff < 0.7 * Math.max(minW, hCurr * 3))
    ) {
      const nb = [
        Math.min(prev.bbox[0], curr.bbox[0]),
        Math.min(prev.bbox[1], curr.bbox[1]),
        Math.max(prev.bbox[2], curr.bbox[2]),
        Math.max(prev.bbox[3], curr.bbox[3]),
      ];
      merged[merged.length - 1] = {
        block: {
          text: normWS(`${prev.text} ${curr.text}`),
          confidence: Number(((prev.confidence + curr.confidence) / 2).toFixed(3)),
          bbox: nb,
          height: Number(Math.max(hPrev, hCurr).toFixed(1)),
        },
        lineH: Math.max(hPrev, hCurr),
      };
    } else {
      merged.push(ordered[i]);
    }
  }
  return merged.map((m) => m.block);
}

function filterBlocksByLayout(blocks, { enabled = true, minRelativeHeight = 0.35, maxBlocks = 5 } = {}) {
  if (!blocks.length) return { kept: [], diagnostics: [] };
  const hasBbox = blocks.some((b) => boxMetrics(b.bbox).height > 0);
  const working = hasBbox ? mergeHorizontalLines(blocks) : [...blocks];

  const diagnostics = [];
  let valid = [];
  for (const blk of working) {
    const text = normWS(blk.text);
    if (!text) continue;
    const h = boxMetrics(blk.bbox).height;
    if (enabled) {
      const [noisy, reason] = checkNoiseLine(text);
      if (noisy) {
        diagnostics.push({ text, kept: false, reason, height: Number(h.toFixed(1)), bbox: blk.bbox });
        continue;
      }
    }
    valid.push({ ...blk, text, height: Number(h.toFixed(1)) });
  }
  if (!valid.length) valid = working.filter((b) => normWS(b.text));

  if (!enabled || !hasBbox) {
    for (const b of valid) {
      diagnostics.push({
        text: b.text,
        kept: true,
        reason: enabled ? "no_bbox" : "layout_filter_off",
        height: Number(boxMetrics(b.bbox).height.toFixed(1)),
        bbox: b.bbox,
      });
    }
    return { kept: valid, diagnostics };
  }

  const maxH = Math.max(...valid.map((b) => boxMetrics(b.bbox).height), 1);
  const threshold = maxH * minRelativeHeight;
  const ranked = [...valid].sort((a, b) => {
    const ma = boxMetrics(a.bbox);
    const mb = boxMetrics(b.bbox);
    return mb.height - ma.height || mb.area - ma.area;
  });

  let selected = [];
  ranked.forEach((blk, idx) => {
    const h = boxMetrics(blk.bbox).height;
    const pct = Math.round((h / maxH) * 100);
    if (h >= threshold && selected.length < maxBlocks) {
      selected.push(blk);
      diagnostics.push({ text: blk.text, kept: true, reason: `size_rank_${idx + 1} (${pct}%)`, height: Number(h.toFixed(1)), bbox: blk.bbox });
    } else {
      diagnostics.push({ text: blk.text, kept: false, reason: `small_font (${pct}%)`, height: Number(h.toFixed(1)), bbox: blk.bbox });
    }
  });

  if (selected.length < Math.min(2, ranked.length)) {
    selected = ranked.slice(0, Math.min(2, ranked.length));
  }

  const merged = mergeMultilineBlocks(selected);
  return { kept: merged, diagnostics };
}

// --- Pure JS KWE implementations (RAKE, TextRank, YAKE) ---
const WORD_RE = /[\p{L}]+(?:[-'][\p{L}]+)*|\d+/gu;

function extractRake(text, topK = 6) {
  const sentences = text.split(/[\n.!?;|•·]+/).map((s) => s.trim()).filter(Boolean);
  const phrases = [];
  for (const s of sentences.length ? sentences : [text]) {
    const toks = s.match(WORD_RE) || [];
    let curr = [];
    for (const tok of toks) {
      if (ALL_STOPWORDS.has(tok.toLowerCase())) {
        if (curr.length) {
          phrases.push(curr);
          curr = [];
        }
      } else {
        curr.push(tok);
      }
    }
    if (curr.length) phrases.push(curr);
  }
  const freq = new Map();
  const deg = new Map();
  for (const ph of phrases) {
    const len = ph.length;
    for (const w of ph) {
      const lw = w.toLowerCase();
      freq.set(lw, (freq.get(lw) || 0) + 1);
      deg.set(lw, (deg.get(lw) || 0) + (len - 1));
    }
  }
  const scored = new Map();
  for (const ph of phrases) {
    if (ph.length > 6) continue;
    const phraseStr = ph.join(" ");
    const key = phraseStr.toLowerCase();
    const score = ph.reduce((sum, w) => {
      const lw = w.toLowerCase();
      return sum + ((deg.get(lw) || 0) + (freq.get(lw) || 1)) / (freq.get(lw) || 1);
    }, 0);
    if (!scored.has(key) || score > scored.get(key).score) {
      scored.set(key, { phrase: phraseStr, score: Number(score.toFixed(4)), source: "rake" });
    }
  }
  return [...scored.values()].sort((a, b) => b.score - a.score).slice(0, topK);
}

function extractTextRank(text, topK = 6) {
  const tokens = text.match(WORD_RE) || [];
  if (!tokens.length) return [];
  const filtered = tokens.filter((t) => !ALL_STOPWORDS.has(t.toLowerCase()) && t.length > 1);
  const nodes = filtered.length ? filtered : tokens;

  const adj = new Map();
  const addEdge = (u, v) => {
    if (!adj.has(u)) adj.set(u, new Map());
    adj.get(u).set(v, (adj.get(u).get(v) || 0) + 1);
  };
  for (let i = 0; i < nodes.length; i++) {
    const u = nodes[i].toLowerCase();
    if (!adj.has(u)) adj.set(u, new Map());
    for (let j = i + 1; j < Math.min(i + 4, nodes.length); j++) {
      const v = nodes[j].toLowerCase();
      if (u !== v) {
        addEdge(u, v);
        addEdge(v, u);
      }
    }
  }

  const keys = [...adj.keys()];
  const n = keys.length || 1;
  let pr = new Map(keys.map((k) => [k, 1 / n]));
  const d = 0.85;
  for (let iter = 0; iter < 25; iter++) {
    const next = new Map();
    for (const u of keys) {
      let sum = 0;
      for (const [v, w] of adj.get(u).entries()) {
        const outSum = [...adj.get(v).values()].reduce((a, b) => a + b, 0) || 1;
        sum += (w / outSum) * (pr.get(v) || 0);
      }
      next.set(u, (1 - d) / n + d * sum);
    }
    pr = next;
  }

  const phraseScores = new Map();
  for (let i = 0; i < tokens.length; i++) {
    for (let len = 1; len <= Math.min(4, tokens.length - i); len++) {
      const span = tokens.slice(i, i + len);
      if (ALL_STOPWORDS.has(span[0].toLowerCase()) || ALL_STOPWORDS.has(span[span.length - 1].toLowerCase())) {
        continue;
      }
      const vals = span.map((w) => pr.get(w.toLowerCase())).filter((v) => v !== undefined);
      if (!vals.length) continue;
      const sc = vals.reduce((a, b) => a + b, 0) * (1 + 0.12 * (vals.length - 1));
      const p = span.join(" ");
      const k = p.toLowerCase();
      if (!phraseScores.has(k) || sc > phraseScores.get(k).score) {
        phraseScores.set(k, { phrase: p, score: Number(sc.toFixed(4)), source: "textrank" });
      }
    }
  }

  const ranked = [...phraseScores.values()].sort((a, b) => b.score - a.score);
  const out = [];
  for (const item of ranked) {
    const low = item.phrase.toLowerCase();
    if (out.some((prev) => low.includes(prev.phrase.toLowerCase()) || prev.phrase.toLowerCase().includes(low))) {
      continue;
    }
    out.push(item);
    if (out.length >= topK) break;
  }
  return out;
}

function extractYake(text, topK = 6) {
  const tokens = text.match(WORD_RE) || [];
  if (!tokens.length) return [];
  const freq = new Map();
  const capCount = new Map();
  const firstPos = new Map();
  tokens.forEach((t, idx) => {
    const lw = t.toLowerCase();
    freq.set(lw, (freq.get(lw) || 0) + 1);
    if (t[0] && t[0] === t[0].toUpperCase() && t[0] !== t[0].toLowerCase()) {
      capCount.set(lw, (capCount.get(lw) || 0) + 1);
    }
    if (!firstPos.has(lw)) firstPos.set(lw, idx);
  });

  const maxFreq = Math.max(...freq.values(), 1);
  const wordScore = (w) => {
    const lw = w.toLowerCase();
    const casing = (capCount.get(lw) || 0) / (freq.get(lw) || 1);
    const posBonus = 1 / Math.log2(3 + (firstPos.get(lw) || 0));
    const tfNorm = (freq.get(lw) || 1) / maxFreq;
    return 0.45 * casing + 0.35 * posBonus + 0.2 * tfNorm;
  };

  const cand = new Map();
  for (let i = 0; i < tokens.length; i++) {
    for (let len = 1; len <= Math.min(3, tokens.length - i); len++) {
      const span = tokens.slice(i, i + len);
      if (ALL_STOPWORDS.has(span[0].toLowerCase()) || ALL_STOPWORDS.has(span[span.length - 1].toLowerCase())) {
        continue;
      }
      const content = span.filter((w) => !ALL_STOPWORDS.has(w.toLowerCase()));
      if (!content.length) continue;
      const sc = (content.reduce((s, w) => s + wordScore(w), 0) / content.length) * (1 + 0.15 * (content.length - 1));
      const p = span.join(" ");
      const k = p.toLowerCase();
      if (!cand.has(k) || sc > cand.get(k).score) {
        cand.set(k, { phrase: p, score: Number(sc.toFixed(4)), source: "yake" });
      }
    }
  }
  const ranked = [...cand.values()].sort((a, b) => b.score - a.score);
  const out = [];
  for (const item of ranked) {
    const low = item.phrase.toLowerCase();
    if (out.some((prev) => low.includes(prev.phrase.toLowerCase()) || prev.phrase.toLowerCase().includes(low))) {
      continue;
    }
    out.push(item);
    if (out.length >= topK) break;
  }
  return out;
}

function deduplicateQuery(phrases, maxWords = 12) {
  const kept = [];
  const seen = new Set();
  for (const p of phrases) {
    for (const w of normWS(p).split(" ")) {
      const cleaned = w.replace(/^[.,;:!?"'()\[\]{}\-–—]+|[.,;:!?"'()\[\]{}\-–—]+$/g, "");
      const norm = stripAccents(cleaned);
      if (!norm || seen.has(norm)) continue;
      seen.add(norm);
      kept.push(cleaned);
      if (kept.length >= maxWords) return kept.join(" ");
    }
  }
  return kept.join(" ");
}

function rerankWithLayout(keywords, filteredBlocks, useLayout, topN = 3) {
  if (!useLayout || !filteredBlocks.length) {
    const topKws = keywords.slice(0, topN);
    return { keywords: topKws, query: deduplicateQuery(topKws.map((k) => k.phrase)) };
  }
  const maxH = Math.max(...filteredBlocks.map((b) => b.height || boxMetrics(b.bbox).height), 1);
  const bNorms = filteredBlocks.map((b) => ({
    ascii: stripAccents(b.text),
    relH: (b.height || boxMetrics(b.bbox).height) / maxH,
    text: b.text,
  }));

  const scores = keywords.map((k) => k.score);
  const sMin = scores.length ? Math.min(...scores) : 0;
  const sMax = scores.length ? Math.max(...scores) : 1;
  const denom = sMax - sMin > 1e-9 ? sMax - sMin : 1;

  const combined = [];
  const seen = new Set();
  for (const kw of keywords) {
    const clean = normWS(kw.phrase);
    const ascii = stripAccents(clean);
    if (!ascii || seen.has(ascii)) continue;
    seen.add(ascii);
    const kweNorm = keywords.length > 1 ? (kw.score - sMin) / denom : 1.0;

    let layoutSc = 0;
    for (const b of bNorms) {
      if (ascii.includes(b.ascii) || b.ascii.includes(ascii)) {
        layoutSc = Math.max(layoutSc, b.relH);
      } else {
        const kwToks = new Set(ascii.split(" "));
        const bToks = new Set(b.ascii.split(" "));
        const inter = [...kwToks].filter((t) => bToks.has(t)).length;
        if (kwToks.size) layoutSc = Math.max(layoutSc, (inter / kwToks.size) * b.relH);
      }
    }
    const finalSc = 0.45 * kweNorm + 0.55 * layoutSc;
    combined.push({ phrase: clean, score: Number(finalSc.toFixed(4)), source: `${kw.source}+layout` });
  }

  const topLayout = [...filteredBlocks]
    .sort((a, b) => (b.height || boxMetrics(b.bbox).height) - (a.height || boxMetrics(a.bbox).height))
    .slice(0, 2);

  for (const b of topLayout) {
    const ba = stripAccents(b.text);
    const covered = combined.slice(0, topN).some((k) => {
      const ka = stripAccents(k.phrase);
      return ba.includes(ka) || ka.includes(ba);
    });
    if (!covered && ba) {
      combined.push({
        phrase: normWS(b.text),
        score: Number((0.55 * ((b.height || boxMetrics(b.bbox).height) / maxH)).toFixed(4)),
        source: "layout_prominence",
      });
    }
  }

  combined.sort((a, b) => b.score - a.score);
  const topItems = combined.slice(0, topN);
  return { keywords: topItems, query: deduplicateQuery(topItems.map((k) => k.phrase)) };
}

async function runOCRSpace(imageBuffer, mimeType, apiKey) {
  const form = new FormData();
  form.append("file", new Blob([imageBuffer], { type: mimeType || "image/jpeg" }), "cover.jpg");
  form.append("language", "auto");
  form.append("OCREngine", "2");
  form.append("isOverlayRequired", "true");
  form.append("scale", "true");

  const t0 = Date.now();
  const resp = await fetch("https://api.ocr.space/parse/image", {
    method: "POST",
    headers: { apikey: apiKey || "helloworld" },
    body: form,
  });
  const latency_ms = Date.now() - t0;
  if (!resp.ok) {
    throw new Error(`OCR.space HTTP ${resp.status}`);
  }
  const payload = await resp.json();
  if (payload.IsErroredOnProcessing) {
    const errMsg = Array.isArray(payload.ErrorMessage) ? payload.ErrorMessage.join("; ") : payload.ErrorMessage;
    throw new Error(errMsg || "OCR.space processing error");
  }

  const blocks = [];
  for (const parsed of payload.ParsedResults || []) {
    const lines = parsed?.TextOverlay?.Lines || [];
    if (lines.length) {
      for (const line of lines) {
        const text = normWS(line.LineText || "");
        if (!text) continue;
        const words = line.Words || [];
        let bbox = [0, 0, 0, 0];
        if (words.length) {
          const x1 = Math.min(...words.map((w) => Number(w.Left || 0)));
          const y1 = Math.min(...words.map((w) => Number(w.Top || 0)));
          const x2 = Math.max(...words.map((w) => Number(w.Left || 0) + Number(w.Width || 0)));
          const y2 = Math.max(...words.map((w) => Number(w.Top || 0) + Number(w.Height || 0)));
          bbox = [x1, y1, x2, y2];
        }
        blocks.push({ text, confidence: 0.9, bbox, height: Number((bbox[3] - bbox[1]).toFixed(1)) });
      }
    } else if (parsed.ParsedText) {
      for (const rawLine of String(parsed.ParsedText).split(/\r?\n/)) {
        const lt = normWS(rawLine);
        if (lt) blocks.push({ text: lt, confidence: 0.9, bbox: [0, 0, 0, 0], height: 0 });
      }
    }
  }
  return { blocks, raw_text: blocks.map((b) => b.text).join("\n"), latency_ms };
}

async function searchBooks(query, googleApiKey) {
  const cleanQ = normWS(query);
  if (!cleanQ) return { books: [], provider: "none", latency_ms: 0, error: "Truy vấn rỗng" };

  const t0 = Date.now();
  // 1. Try Google Books API
  try {
    const params = new URLSearchParams({ q: cleanQ, maxResults: "5", printType: "books" });
    if (googleApiKey) params.set("key", googleApiKey);
    const resp = await fetch(`https://www.googleapis.com/books/v1/volumes?${params.toString()}`);
    if (resp.ok) {
      const data = await resp.json();
      const books = (data.items || []).slice(0, 5).map((item) => {
        const info = item.volumeInfo || {};
        const idents = info.industryIdentifiers || [];
        const isbn13 = idents.find((x) => x.type === "ISBN_13")?.identifier || "";
        const isbn10 = idents.find((x) => x.type === "ISBN_10")?.identifier || "";
        const thumb = (info.imageLinks?.thumbnail || info.imageLinks?.smallThumbnail || "").replace(/^http:/, "https:");
        return {
          title: info.title || "",
          authors: info.authors || [],
          publisher: info.publisher || "",
          published_date: info.publishedDate || "",
          isbn: isbn13 || isbn10,
          thumbnail: thumb,
          info_link: info.infoLink || "",
        };
      });
      return { books, provider: "Google Books API", latency_ms: Date.now() - t0, error: null };
    }
  } catch {
    // fall through to Open Library
  }

  // 2. Fallback to Open Library API
  try {
    const resp = await fetch(`https://openlibrary.org/search.json?q=${encodeURIComponent(cleanQ)}&limit=5`);
    if (resp.ok) {
      const data = await resp.json();
      const books = (data.docs || []).slice(0, 5).map((doc) => ({
        title: doc.title || "",
        authors: doc.author_name || [],
        publisher: (doc.publisher || [])[0] || "",
        published_date: String(doc.first_publish_year || ""),
        isbn: (doc.isbn || [])[0] || "",
        thumbnail: doc.cover_i ? `https://covers.openlibrary.org/b/id/${doc.cover_i}-M.jpg` : "",
        info_link: doc.key ? `https://openlibrary.org${doc.key}` : "",
      }));
      return { books, provider: "Open Library (Fallback)", latency_ms: Date.now() - t0, error: null };
    }
  } catch (err) {
    return { books: [], provider: "error", latency_ms: Date.now() - t0, error: String(err) };
  }
  return { books: [], provider: "error", latency_ms: Date.now() - t0, error: "Không thể kết nối API tìm sách." };
}

export default async function handler(req, res) {
  if (req.method === "OPTIONS") {
    res.status(200).end();
    return;
  }
  if (req.method !== "POST") {
    res.status(405).json({ error: "Method not allowed. Use POST." });
    return;
  }

  try {
    const body = typeof req.body === "string" ? JSON.parse(req.body) : req.body || {};
    const {
      image_base64 = "",
      preset_cover = "",
      kwe_engine = "textrank",
      use_layout_filter = true,
      min_relative_height = 0.35,
      max_blocks = 5,
    } = body;

    let imgBuffer = null;
    let mimeType = "image/jpeg";

    if (image_base64) {
      const match = String(image_base64).match(/^data:(image\/[a-zA-Z0-9.+-]+);base64,(.+)$/);
      const rawB64 = match ? match[2] : image_base64;
      if (match) mimeType = match[1];
      imgBuffer = Buffer.from(rawB64, "base64");
      if (imgBuffer.length > 1_100_000) {
        res.status(400).json({ error: "Ảnh vượt quá 1 MB sau nén. Vui lòng thử ảnh nhỏ hơn." });
        return;
      }
    } else if (preset_cover) {
      const safeName = path.basename(String(preset_cover));
      const coverPath = path.join(process.cwd(), "public", "covers", safeName);
      if (!fs.existsSync(coverPath)) {
        res.status(404).json({ error: `Không tìm thấy ảnh mẫu: ${safeName}` });
        return;
      }
      imgBuffer = fs.readFileSync(coverPath);
    } else {
      res.status(400).json({ error: "Thiếu ảnh đầu vào (image_base64 hoặc preset_cover)." });
      return;
    }

    // Step 1: OCR via OCR.space Engine 2
    const ocrKey = (process.env.OCRSPACE_API_KEY || "").trim();
    const ocrRes = await runOCRSpace(imgBuffer, mimeType, ocrKey);

    // Step 2: Layout Filter
    const { kept: filteredBlocks, diagnostics } = filterBlocksByLayout(ocrRes.blocks, {
      enabled: Boolean(use_layout_filter),
      minRelativeHeight: Number(min_relative_height) || 0.35,
      maxBlocks: Number(max_blocks) || 5,
    });
    const filteredText = filteredBlocks.length ? filteredBlocks.map((b) => b.text).join("\n") : ocrRes.raw_text;

    // Step 3: KWE
    const kweInput = use_layout_filter ? filteredText : ocrRes.raw_text;
    const tKwe0 = Date.now();
    let rawKeywords = [];
    if (kwe_engine === "rake") {
      rawKeywords = extractRake(kweInput, 6);
    } else if (kwe_engine === "yake") {
      rawKeywords = extractYake(kweInput, 6);
    } else {
      rawKeywords = extractTextRank(kweInput, 6);
    }

    const { keywords, query: finalQuery } = rawKeywords.length
      ? rerankWithLayout(rawKeywords, filteredBlocks, Boolean(use_layout_filter), 3)
      : { keywords: [], query: filteredBlocks.slice(0, 2).map((b) => b.text).join(" ") };
    const kweLatency = Date.now() - tKwe0;

    // Step 4: Google Books API
    const googleKey = (process.env.GOOGLE_BOOKS_API_KEY || "").trim();
    const searchRes = await searchBooks(finalQuery, googleKey);

    res.status(200).json({
      ocr: {
        engine: "OCR.space (Engine 2)",
        latency_ms: ocrRes.latency_ms,
        blocks: ocrRes.blocks,
        raw_text: ocrRes.raw_text,
      },
      layout: {
        enabled: Boolean(use_layout_filter),
        filtered_blocks: filteredBlocks,
        filtered_text: filteredText,
        diagnostics,
      },
      kwe: {
        engine: kwe_engine,
        latency_ms: kweLatency,
        keywords,
        final_query: finalQuery,
      },
      search: searchRes,
    });
  } catch (err) {
    res.status(500).json({ error: err?.message || "Lỗi xử lý máy chủ." });
  }
}
