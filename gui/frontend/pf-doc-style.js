/* PeerForge — pf-doc-style.js
 * The document style engine behind the final-output reader's Save / Print /
 * PDF menus and its docked preview pane. One design, copied into each product:
 * no product imports another tree's file and no server serves a sibling's
 * asset.
 *
 * Two facts shape this module and are repeated in the UI so a reader is never
 * misled:
 *
 *   1. A language model does not design a document. It emits text; a
 *      stylesheet and a rendering engine apply the visual design. These
 *      presets are therefore authored/observed/inferred design tokens, not
 *      model output.
 *   2. Anthropic, Moonshot and Z.ai publish no official PDF/poster/slide style
 *      guide. "Claude" below is the community-observed token set; "GLM" and
 *      "Kimi" are inferred from public surfaces and labelled as such. The
 *      Generic preset is ours.
 *
 * The engine is deliberately dependency-free: one IIFE, no imports, no build
 * step, no network font. It emits a complete, self-contained HTML document and
 * lets the browser's own print pipeline produce the PDF. A preview is the same
 * document in a sandboxed iframe, so what is previewed is what is printed.
 *
 * Public API (also exported through module.exports for the Node harness):
 *
 *   PFDocStyle.buildDocument(options, styleId, formatId)
 *       -> {html, slides, warnings, style, format, pageCount}
 *   PFDocStyle.buildPptx(options, styleId)
 *       -> {bytes, warnings, slides}
 *   PFDocStyle.createPane({host, options, ...}) -> pane controller
 *   PFDocStyle.markdownBlocks(text) -> block array
 *   PFDocStyle.styles / .formats / .order
 *   PFDocStyle.tokens(styleId) -> design-token object
 *   PFDocStyle.contrast() -> measured WCAG pairs
 */
(function (global) {
  "use strict";

  /* A product whose CSP is `style-src 'self'` (coding) cannot use the inline
   * <style> the preview normally carries. Its shell sets data-stylesheet-base
   * on this script; buildDocument then links the pre-generated per-combination
   * CSS from the same origin instead. The app's policy is unchanged. */
  var currentScript = global.document && global.document.currentScript;
  var stylesheetBase = currentScript && currentScript.getAttribute
    ? currentScript.getAttribute("data-stylesheet-base") : "";
  if (stylesheetBase) { global.PF_DOC_STYLE_STYLESHEET_BASE = String(stylesheetBase); }

  var STYLE_ORDER = ["generic", "claude", "glm", "kimi"];
  var FORMAT_ORDER = ["pdf", "poster", "slide"];

  var STYLES = {
    generic: {
      id: "generic",
      label: "Generic",
      grounding: "authored",
      description: "A neutral editorial baseline: white paper, slate ink, one blue accent.",
      bg: "#ffffff", surface: "#f7f8fa", surfaceAlt: "#eef2f7",
      fg: "#111827", muted: "#4b5563", border: "#d1d5db",
      accent: "#1d4ed8", accentInk: "#1d4ed8", accentSoft: "#dbeafe",
      coverBg: "#0f172a", coverFg: "#f8fafc", coverAccent: "#60a5fa",
      codeBg: "#f3f4f6", codeFg: "#111827",
      success: "#15803d", warn: "#a16207", danger: "#b91c1c",
      fontDisplay: '"Inter", "Segoe UI", system-ui, -apple-system, sans-serif',
      fontBody: '"Inter", "Segoe UI", system-ui, -apple-system, sans-serif',
      fontMono: '"JetBrains Mono", ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace',
      displayWeight: 650, bodySize: "10.5pt", leading: 1.55, radius: 6,
      coverStyle: "editorial", texture: "none"
    },
    claude: {
      id: "claude",
      label: "Claude",
      grounding: "observed",
      description: "Warm parchment, terracotta accent and a serif display face; observed community tokens.",
      bg: "#f5f4ed", surface: "#faf9f5", surfaceAlt: "#eeece1",
      fg: "#141413", muted: "#5e5d59", border: "#d8d3c4",
      accent: "#c96442", accentInk: "#8f3d24", accentSoft: "#ead9cf",
      coverBg: "#1f1e1b", coverFg: "#f5f4ed", coverAccent: "#c96442",
      codeBg: "#eeece1", codeFg: "#141413",
      success: "#3f6b45", warn: "#8a5a1f", danger: "#9f2f24",
      fontDisplay: '"Iowan Old Style", "Palatino Linotype", "Book Antiqua", Georgia, "Times New Roman", serif',
      fontBody: '"Inter", "Segoe UI", system-ui, -apple-system, sans-serif',
      fontMono: '"SFMono-Regular", Menlo, Consolas, "Liberation Mono", monospace',
      displayWeight: 500, bodySize: "10.5pt", leading: 1.62, radius: 10,
      coverStyle: "warm", texture: "none"
    },
    glm: {
      id: "glm",
      label: "GLM",
      grounding: "inferred",
      description: "A crisp technical layout: cool white, Zhipu blue, structured section rules and metadata blocks.",
      bg: "#ffffff", surface: "#f7f9fc", surfaceAlt: "#eef3fa",
      fg: "#1d2129", muted: "#4e5969", border: "#d9e2ef",
      accent: "#165dff", accentInk: "#0e42c4", accentSoft: "#e8f0ff",
      coverBg: "#0b1b3a", coverFg: "#f8fbff", coverAccent: "#4d8dff",
      codeBg: "#f5f7fa", codeFg: "#1d2129",
      success: "#0f7a4d", warn: "#9a5b00", danger: "#b42318",
      fontDisplay: '"Noto Sans SC", "PingFang SC", "Microsoft YaHei", "Inter", "Segoe UI", system-ui, sans-serif',
      fontBody: '"Noto Sans SC", "PingFang SC", "Microsoft YaHei", "Inter", "Segoe UI", system-ui, sans-serif',
      fontMono: '"JetBrains Mono", ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace',
      displayWeight: 600, bodySize: "10.5pt", leading: 1.6, radius: 4,
      coverStyle: "technical", texture: "grid"
    },
    kimi: {
      id: "kimi",
      label: "Kimi",
      grounding: "inferred",
      description: "A presentation canvas: near-white violet paper, indigo accent, bold display type and card-led sections.",
      bg: "#fbfbfd", surface: "#ffffff", surfaceAlt: "#f3f2fb",
      fg: "#1e1b4b", muted: "#5a5c7a", border: "#e3e2f0",
      accent: "#4f46e5", accentInk: "#3730a3", accentSoft: "#eef2ff",
      coverBg: "#1e1b4b", coverFg: "#fbfbfd", coverAccent: "#a5b4fc",
      codeBg: "#f4f4f8", codeFg: "#1e1b4b",
      success: "#166534", warn: "#92400e", danger: "#9f1239",
      fontDisplay: '"Inter", "SF Pro Display", "Segoe UI", system-ui, -apple-system, sans-serif',
      fontBody: '"Inter", "SF Pro Display", "Segoe UI", system-ui, -apple-system, sans-serif',
      fontMono: '"SFMono-Regular", Menlo, Consolas, "Liberation Mono", monospace',
      displayWeight: 700, bodySize: "10.5pt", leading: 1.58, radius: 14,
      coverStyle: "bold", texture: "dots"
    }
  };

  var FORMATS = {
    pdf: {
      id: "pdf", label: "Document", short: "PDF",
      detail: "A4 portrait · cover + pages",
      pageSize: "210mm 297mm", width: "210mm", height: "297mm",
      bodySize: "10.5pt", margin: "20mm 18mm 18mm",
      hint: "A4 portrait. The browser's print dialog saves this as a paginated PDF."
    },
    poster: {
      id: "poster", label: "Poster", short: "Poster",
      detail: "A2 portrait · one sheet",
      pageSize: "420mm 594mm", width: "420mm", height: "594mm",
      bodySize: "12.5pt", margin: "0",
      hint: "A2 portrait (420 × 594 mm). If the content exceeds one sheet the preview says so."
    },
    slide: {
      id: "slide", label: "Slides", short: "Slides",
      detail: "16:9 · one page per slide",
      pageSize: "338.67mm 190.5mm", width: "338.67mm", height: "190.5mm",
      bodySize: "16pt", margin: "0",
      hint: "16:9 (1280 × 720 px). Each slide is one page; long sections continue on a new slide."
    }
  };

  var MAX_SLIDE_BLOCKS = 5;
  var MAX_SLIDE_WORDS = 70;
  var MAX_SLIDE_UNITS = 8;
  var MAX_SLIDES = 60;
  var MAX_POSTER_MM = 594;

  /* ── small helpers ─────────────────────────────────────────────────────── */

  function list(value) {
    return Object.prototype.toString.call(value) === "[object Array]" ? value : [];
  }

  function asText(value) {
    if (value === null || value === undefined) { return ""; }
    if (typeof value === "string") { return value; }
    if (typeof value === "number" || typeof value === "boolean") { return String(value); }
    try { return JSON.stringify(value); } catch (ignored) { return String(value); }
  }

  function escapeHtml(value) {
    return asText(value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function cssString(value) {
    return '"' + asText(value).replace(/\\/g, "\\\\").replace(/"/g, '\\"')
      .replace(/\n/g, " ").replace(/\r/g, " ") + '"';
  }

  function safeUrl(value) {
    var url = String(value || "").trim();
    if (!url) { return ""; }
    if (/^(https?:|data:image\/|blob:|\/|\.\/|\.\.\/|#)/i.test(url)) {
      if (/^javascript:/i.test(url) || /^data:text\/html/i.test(url)) { return ""; }
      return url;
    }
    if (/^[a-z0-9._~\-/%]+(\?[^\s]*)?$/i.test(url)) { return url; }
    return "";
  }

  function filenameStem(value) {
    return String(value || "final-output").replace(/[^A-Za-z0-9._-]+/g, "-")
      .replace(/^-+|-+$/g, "").slice(0, 80) || "final-output";
  }

  function wordCount(value) {
    var text = asText(value).trim();
    return text ? text.split(/\s+/).length : 0;
  }

  function blockWords(block) {
    var type = String((block && block.type) || "paragraph").toLowerCase();
    if (type === "list") { return list(block.items).reduce(function (n, item) { return n + wordCount(item); }, 0); }
    if (type === "table") {
      var n = list(block.head).reduce(function (sum, cell) { return sum + wordCount(cell); }, 0);
      list(block.rows).forEach(function (row) {
        n += list(row).reduce(function (sum, cell) { return sum + wordCount(cell); }, 0);
      });
      return n;
    }
    if (type === "code") { return Math.min(60, Math.ceil(asText(block.text).length / 6)); }
    if (type === "chart" || type === "mermaid") { return 40; }
    if (type === "stats") { return list(block.items).length * 8; }
    if (type === "timeline") {
      return list(block.items).reduce(function (n, row) {
        return n + wordCount(row && row.title) + wordCount(row && row.text) + 4;
      }, 0);
    }
    if (type === "image" || type === "video" || type === "animation" || type === "figure" || type === "svg") {
      return wordCount(block.title) + wordCount(block.caption) + 12;
    }
    return wordCount(block.text) + wordCount(block.title) + wordCount(block.caption);
  }

  function blockUnits(block) {
    var type = String((block && block.type) || "paragraph").toLowerCase();
    if (type === "table" || type === "code" || type === "image" || type === "video" ||
        type === "animation" || type === "figure" || type === "svg") { return 2; }
    if (type === "list") { return Math.max(1, Math.ceil(list(block.items).length / 4)); }
    if (type === "chart" || type === "mermaid") { return 3; }
    if (type === "timeline") { return Math.max(1, Math.ceil(list(block.items).length / 3)); }
    return Math.max(1, Math.ceil(blockWords(block) / 28));
  }

  function today() {
    try {
      return new Date().toISOString().slice(0, 10);
    } catch (ignored) { return ""; }
  }

  function slug(value) {
    return filenameStem(value).toLowerCase();
  }

  /* ── a safe, bounded inline markdown renderer ──────────────────────────── */

  var INLINE = /(!\[[^\]]*\]\([^)\s]+\)|\[(?:video|animation|image)\]\([^)\s]+\)|`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*|~~[^~]+~~|\[[^\]]+\]\([^)\s]+\)|\[\bc\d+\])/g;

  function inlineHtml(text) {
    var value = asText(text);
    var out = [];
    var cursor = 0;
    var match;
    INLINE.lastIndex = 0;
    while ((match = INLINE.exec(value))) {
      if (match.index > cursor) { out.push(escapeHtml(value.slice(cursor, match.index))); }
      cursor = INLINE.lastIndex;
      var token = match[0];
      var media = /^!\[([^\]]*)\]\(([^)]+)\)$/.exec(token) ||
        /^\[(video|animation|image)\]\(([^)]+)\)$/.exec(token);
      if (media) {
        var isImage = token.charAt(0) === "!";
        var kind = isImage ? "image" : media[1];
        var alt = isImage ? media[1] : "";
        var src = isImage ? media[2] : media[2];
        var url = safeUrl(src);
        if (url) {
          if (kind === "image") {
            out.push('<img class="doc-inline-media" src="' + escapeHtml(url) +
              '" alt="' + escapeHtml(alt) + '">');
          } else {
            out.push('<span class="doc-inline-media-label">[' + escapeHtml(kind) + ': ' +
              escapeHtml(alt || url) + ']</span>');
          }
        } else {
          out.push(escapeHtml(alt || token));
        }
        continue;
      }
      var code = /^`([^`]+)`$/.exec(token);
      if (code) { out.push("<code>" + escapeHtml(code[1]) + "</code>"); continue; }
      var strong = /^\*\*([^*]+)\*\*$/.exec(token);
      if (strong) { out.push("<strong>" + escapeHtml(strong[1]) + "</strong>"); continue; }
      var strike = /^~~([^~]+)~~$/.exec(token);
      if (strike) { out.push("<s>" + escapeHtml(strike[1]) + "</s>"); continue; }
      var emph = /^\*([^*]+)\*$/.exec(token);
      if (emph) { out.push("<em>" + escapeHtml(emph[1]) + "</em>"); continue; }
      var link = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(token);
      if (link) {
        var href = safeUrl(link[2]);
        if (href) {
          out.push('<a href="' + escapeHtml(href) + '" rel="noopener noreferrer">' +
            escapeHtml(link[1]) + "</a>");
        } else {
          out.push(escapeHtml(link[1]));
        }
        continue;
      }
      var cite = /^\[(c\d+)\]$/.exec(token);
      if (cite) { out.push('<sup class="doc-cite">[' + escapeHtml(cite[1]) + "]</sup>"); continue; }
      out.push(escapeHtml(token));
    }
    if (cursor < value.length) { out.push(escapeHtml(value.slice(cursor))); }
    return out.join("");
  }

  /* ── markdown → blocks (a safe subset; raw HTML is never passed through) ── */

  function splitRow(line) {
    return String(line).replace(/^\|/, "").replace(/\|$/, "").split("|")
      .map(function (cell) { return cell.trim(); });
  }

  var FORMAL_LANG_LABELS = {
    lean: "Lean 4",
    lean4: "Lean 4",
    coq: "Coq",
    v: "Coq",
    isabelle: "Isabelle",
    thy: "Isabelle",
    agda: "Agda",
    smt2: "SMT-LIB",
    smt: "SMT-LIB",
    tla: "TLA+",
    tlaplus: "TLA+"
  };

  function languageLabel(lang) {
    return FORMAL_LANG_LABELS[String(lang || "").toLowerCase()] || "";
  }

  /* ── rich content: charts, stat cards, timelines, diagrams ─────────────
   * The specification names formatting, diagram and chart patterns. These
   * helpers turn the fenced forms a model emits into blocks the reader can
   * render. A fence that does not parse stays a code block — the source is
   * never dropped and no chart is invented from bad data. */
  var CHART_TYPES = ["bar", "line", "area", "pie", "donut", "scatter", "heatmap"];
  var CHART_MAX_POINTS = 40;
  var CHART_MAX_SERIES = 6;
  var ALERT_TONES = {
    note: "info", tip: "info", important: "info",
    warning: "warn", caution: "warn", summary: "info"
  };

  function parseFenceJson(text) {
    try { return JSON.parse(String(text || "")); } catch (ignored) { return null; }
  }

  function numberList(values, count) {
    return list(values).slice(0, count).map(function (value) {
      var n = Number(value);
      return isFinite(n) ? n : 0;
    });
  }

  function normalizeChart(value) {
    if (!value || typeof value !== "object") { return null; }
    var chart = {
      type: String(value.type || "bar").toLowerCase(),
      title: asText(value.title || ""),
      unit: asText(value.unit || ""),
      labels: list(value.labels).map(asText).slice(0, CHART_MAX_POINTS)
    };
    if (CHART_TYPES.indexOf(chart.type) === -1) { return chart; }
    if (chart.type === "heatmap") {
      chart.cols = list(value.colLabels || value.columns || []).map(asText).slice(0, 12);
      chart.rowLabels = list(value.rowLabels || value.rows || []).map(asText).slice(0, 12);
      chart.matrix = list(value.matrix || []).slice(0, 12).map(function (row) {
        return numberList(row, 12);
      }).filter(function (row) { return row.length; });
      return chart.matrix.length ? chart : null;
    }
    chart.series = list(value.series).slice(0, CHART_MAX_SERIES).map(function (row) {
      row = row || {};
      return {
        name: asText(row.name || ""),
        values: numberList(row.values, CHART_MAX_POINTS),
        points: list(row.points).slice(0, CHART_MAX_POINTS).map(function (point) {
          return [Number(point && point[0]) || 0, Number(point && point[1]) || 0];
        })
      };
    });
    if (chart.type === "scatter") {
      return chart.series.some(function (s) { return s.points.length; }) ? chart : null;
    }
    if (!chart.series.length || !chart.labels.length) { return null; }
    var width = chart.series.reduce(function (n, s) {
      return Math.max(n, s.values.length);
    }, 0);
    width = Math.min(width, chart.labels.length);
    if (!width) { return null; }
    chart.labels = chart.labels.slice(0, width);
    chart.series.forEach(function (s) { s.values = s.values.slice(0, width); });
    return chart;
  }

  function normalizeStats(value) {
    var rows = list(value && value.items ? value.items : value).slice(0, 6);
    return rows.map(function (row) {
      if (!row || typeof row !== "object") { return null; }
      return {
        label: asText(row.label || row.name || ""),
        value: asText(row.value || row.figure || ""),
        note: asText(row.note || row.detail || "")
      };
    }).filter(function (row) { return row && (row.label || row.value); });
  }

  function normalizeTimeline(value) {
    var rows = list(value && value.items ? value.items : value).slice(0, 12);
    return rows.map(function (row) {
      if (row && typeof row === "object") {
        return {
          when: asText(row.when || row.time || row.date || ""),
          title: asText(row.title || row.label || ""),
          text: asText(row.text || row.detail || "")
        };
      }
      return { when: "", title: asText(row), text: "" };
    }).filter(function (row) { return row.title || row.text; });
  }

  function chartIsShare(chart) { return chart.type === "pie" || chart.type === "donut"; }

  function chartSeriesColor(index) {
    return ["s1", "s2", "s3", "s4", "s5", "s6"][index % CHART_MAX_SERIES];
  }

  function svgLabel(x, y, text, cls, anchor) {
    return '<text x="' + x + '" y="' + y + '"' + (cls ? ' class="' + cls + '"' : "") +
      (anchor ? ' text-anchor="' + anchor + '"' : "") + ">" +
      escapeHtml(asText(text).slice(0, 18)) + "</text>";
  }

  function chartBounds(chart) {
    var values = [];
    chart.series.forEach(function (s) {
      values = values.concat(s.values);
      s.points.forEach(function (p) { values.push(p[1]); });
    });
    var max = Math.max.apply(null, values.concat([0]));
    var min = Math.min.apply(null, values.concat([0]));
    if (max === min) { max = min + 1; }
    return { min: min, max: max };
  }

  function chartY(value, bounds, top, height) {
    return top + height - ((value - bounds.min) / (bounds.max - bounds.min)) * height;
  }

  function sharePath(cx, cy, r, from, to) {
    var x1 = cx + r * Math.cos(from), y1 = cy + r * Math.sin(from);
    var x2 = cx + r * Math.cos(to), y2 = cy + r * Math.sin(to);
    var large = (to - from) > Math.PI ? 1 : 0;
    return "M " + cx + " " + cy + " L " + x1.toFixed(2) + " " + y1.toFixed(2) +
      " A " + r + " " + r + " 0 " + large + " 1 " + x2.toFixed(2) + " " + y2.toFixed(2) + " Z";
  }

  function shareChartSvg(chart, width, height) {
    var values = chart.series[0].values;
    var total = values.reduce(function (sum, n) { return sum + Math.max(0, n); }, 0);
    if (!total) { return ""; }
    var cx = width / 2, cy = height / 2 + 6;
    var r = Math.min(width, height) / 2 - 38;
    var inner = chart.type === "donut" ? r * 0.56 : 0;
    var angle = -Math.PI / 2;
    var out = ["<g>"];
    values.forEach(function (value, index) {
      var share = Math.max(0, value) / total;
      var next = angle + share * Math.PI * 2;
      out.push('<path d="' + sharePath(cx, cy, r, angle, next) +
        '" class="doc-chart-fill ' + chartSeriesColor(index) + '"/>');
      angle = next;
    });
    if (inner) {
      out.push('<circle cx="' + cx + '" cy="' + cy + '" r="' + inner.toFixed(2) +
        '" class="doc-chart-hole"/>');
    }
    out.push("</g>");
    chart.labels.forEach(function (label, index) {
      out.push(svgLabel(width - 8, 20 + index * 15,
        label + (chart.unit ? " (" + Math.round(chart.series[0].values[index]) + chart.unit + ")" : ""),
        "doc-chart-axis", "end"));
    });
    return out.join("");
  }

  function heatmapSvg(chart, left, top, plotW, plotH) {
    var rows = chart.matrix.length, cols = Math.max.apply(null, chart.matrix.map(function (r) {
      return r.length;
    }).concat([0]));
    if (!rows || !cols) { return ""; }
    var values = [];
    chart.matrix.forEach(function (row) { values = values.concat(row); });
    var max = Math.max.apply(null, values.concat([0]));
    var min = Math.min.apply(null, values.concat([0]));
    var span = max - min || 1;
    var cellW = plotW / cols, cellH = plotH / rows;
    var out = ["<g>"];
    chart.matrix.forEach(function (row, y) {
      for (var x = 0; x < cols; x += 1) {
        var value = isFinite(row[x]) ? row[x] : min;
        var bin = Math.max(0, Math.min(4, Math.floor(((value - min) / span) * 5)));
        out.push('<rect x="' + (left + x * cellW).toFixed(2) + '" y="' + (top + y * cellH).toFixed(2) +
          '" width="' + (cellW - 1).toFixed(2) + '" height="' + (cellH - 1).toFixed(2) +
          '" class="doc-chart-heat h' + bin + '"/>');
      }
    });
    out.push("</g>");
    chart.cols.slice(0, cols).forEach(function (label, x) {
      out.push(svgLabel(left + x * cellW + cellW / 2, top + plotH + 14, label,
        "doc-chart-axis", "middle"));
    });
    chart.rowLabels.slice(0, rows).forEach(function (label, y) {
      out.push(svgLabel(left - 6, top + y * cellH + cellH / 2 + 3, label,
        "doc-chart-axis", "end"));
    });
    return out.join("");
  }

  function chartSvg(chart) {
    if (!chart) { return ""; }
    var width = 480, height = 288, left = 44, right = 12, top = 34, bottom = 52;
    var plotW = width - left - right, plotH = height - top - bottom;
    var out = ['<svg viewBox="0 0 ' + width + ' ' + height + '" class="doc-chart-svg"' +
      ' role="img" aria-label="' + escapeHtml(chart.title || chart.type + " chart") + '">'];
    if (CHART_TYPES.indexOf(chart.type) === -1) { return out.join("") + "</svg>"; }
    if (chartIsShare(chart)) { return out.join("") + shareChartSvg(chart, width, height) + "</svg>"; }
    if (chart.type === "heatmap") { return out.join("") + heatmapSvg(chart, left + 4, top, plotW - 4, plotH) + "</svg>"; }

    var bounds = chartBounds(chart);
    var ticks = 4;
    for (var t = 0; t <= ticks; t += 1) {
      var value = bounds.min + ((bounds.max - bounds.min) * t) / ticks;
      var y = chartY(value, bounds, top, plotH);
      out.push('<line x1="' + left + '" y1="' + y.toFixed(2) + '" x2="' + (width - right) +
        '" y2="' + y.toFixed(2) + '" class="doc-chart-grid"/>');
      out.push(svgLabel(left - 6, y + 3, Math.round(value * 100) / 100,
        "doc-chart-axis", "end"));
    }

    if (chart.type === "bar") {
      var groups = chart.labels.length;
      var seriesCount = chart.series.length;
      var groupW = plotW / groups;
      var barW = Math.min(26, (groupW * 0.72) / seriesCount);
      chart.series.forEach(function (series, sIndex) {
        series.values.forEach(function (value, index) {
          var x = left + index * groupW + groupW / 2 - (seriesCount * barW) / 2 + sIndex * barW;
          var y = chartY(value, bounds, top, plotH);
          out.push('<rect x="' + x.toFixed(2) + '" y="' + y.toFixed(2) + '" width="' +
            (barW - 2).toFixed(2) + '" height="' + Math.max(0, top + plotH - y).toFixed(2) +
            '" class="doc-chart-fill ' + chartSeriesColor(sIndex) + '"/>');
        });
      });
    } else if (chart.type === "line" || chart.type === "area") {
      chart.series.forEach(function (series, sIndex) {
        var points = series.values.map(function (value, index) {
          var x = left + (plotW * (index + 0.5)) / Math.max(1, series.values.length);
          return [x, chartY(value, bounds, top, plotH)];
        });
        if (!points.length) { return; }
        if (chart.type === "area") {
          var base = chartY(Math.max(0, bounds.min), bounds, top, plotH);
          var d = "M " + points[0][0].toFixed(2) + " " + base.toFixed(2);
          points.forEach(function (p) { d += " L " + p[0].toFixed(2) + " " + p[1].toFixed(2); });
          d += " L " + points[points.length - 1][0].toFixed(2) + " " + base.toFixed(2) + " Z";
          out.push('<path d="' + d + '" class="doc-chart-area ' + chartSeriesColor(sIndex) + '"/>');
        }
        out.push('<polyline points="' + points.map(function (p) {
          return p[0].toFixed(2) + "," + p[1].toFixed(2);
        }).join(" ") + '" class="doc-chart-line ' + chartSeriesColor(sIndex) + '"/>');
      });
    } else if (chart.type === "scatter") {
      var xs = [];
      chart.series.forEach(function (series) {
        series.points.forEach(function (point) { xs.push(point[0]); });
      });
      var xMax = Math.max.apply(null, xs.concat([0]));
      var xMin = Math.min.apply(null, xs.concat([0]));
      if (xMax === xMin) { xMax = xMin + 1; }
      chart.series.forEach(function (series, sIndex) {
        series.points.forEach(function (point) {
          var x = left + ((point[0] - xMin) / (xMax - xMin)) * plotW;
          var y = chartY(point[1], bounds, top, plotH);
          out.push('<circle cx="' + x.toFixed(2) + '" cy="' + y.toFixed(2) +
            '" r="3" class="doc-chart-dot ' + chartSeriesColor(sIndex) + '"/>');
        });
      });
    }

    if (chart.type !== "scatter") {
      chart.labels.forEach(function (label, index) {
        var x = left + (plotW * (index + 0.5)) / chart.labels.length;
        out.push(svgLabel(x, top + plotH + 14, label, "doc-chart-axis", "middle"));
      });
    }
    if (chart.series.length > 1) {
      chart.series.forEach(function (series, index) {
        out.push('<rect x="' + (left + index * 120) + '" y="' + (height - 16) +
          '" width="8" height="8" class="doc-chart-fill ' + chartSeriesColor(index) + '"/>');
        out.push(svgLabel(left + index * 120 + 14, height - 8,
          series.name || "series " + (index + 1), "doc-chart-legend"));
      });
    }
    return out.join("") + "</svg>";
  }

  function chartTableHtml(chart) {
    if (!chart) { return ""; }
    if (chart.type === "heatmap") {
      return renderTable({ head: [""].concat(chart.cols),
        rows: chart.matrix.map(function (row, index) {
          return [chart.rowLabels[index] || ""].concat(row);
        }) });
    }
    if (chart.type === "scatter") {
      return renderTable({ head: ["Series", "x", "y"],
        rows: chart.series.reduce(function (rows, series) {
          series.points.forEach(function (point) {
            rows.push([series.name || "", point[0], point[1]]);
          });
          return rows;
        }, []) });
    }
    return renderTable({ head: [""].concat(chart.series.map(function (s, i) {
        return s.name || "series " + (i + 1);
      })),
      rows: chart.labels.map(function (label, index) {
        return [label].concat(chart.series.map(function (s) { return s.values[index]; }));
      }) });
  }

  function markdownBlocks(text) {
    var lines = asText(text).replace(/\r\n?/g, "\n").split("\n");
    var out = [];
    var i = 0;
    function flushParagraph(buffer) {
      if (buffer.length) { out.push({ type: "paragraph", text: buffer.join(" ") }); }
      buffer.length = 0;
    }
    var paragraph = [];
    while (i < lines.length) {
      var line = lines[i];
      if (!line.trim()) { flushParagraph(paragraph); i += 1; continue; }
      var fence = /^```([A-Za-z0-9+#._-]*)\s*$/.exec(line);
      if (fence) {
        flushParagraph(paragraph);
        var code = [];
        i += 1;
        while (i < lines.length && !/^```/.test(lines[i])) { code.push(lines[i]); i += 1; }
        i += 1;
        var fenceLang = String(fence[1] || "").toLowerCase();
        var fenceText = code.join("\n");
        var richBlock = null;
        if (fenceLang === "math" || fenceLang === "latex") {
          out.push({ type: "math", latex: fenceText });
          continue;
        }
        if (fenceLang === "mermaid" || fenceLang === "mmd") {
          richBlock = { type: "mermaid", text: fenceText };
        } else if (fenceLang === "chart" || fenceLang === "lieflat") {
          richBlock = { type: "chart", text: fenceText,
                        spec: normalizeChart(parseFenceJson(fenceText)) };
        } else if (fenceLang === "stats" || fenceLang === "stat-cards") {
          richBlock = { type: "stats", text: fenceText,
                        items: normalizeStats(parseFenceJson(fenceText)) };
        } else if (fenceLang === "timeline") {
          richBlock = { type: "timeline", text: fenceText,
                        items: normalizeTimeline(parseFenceJson(fenceText)) };
        }
        if (richBlock && (richBlock.spec || richBlock.items || richBlock.type === "mermaid")) {
          out.push(richBlock);
        } else {
          out.push({ type: "code", lang: fence[1] || "", text: fenceText });
        }
        continue;
      }
      var heading = /^(#{1,6})\s+(.*)$/.exec(line);
      if (heading) {
        flushParagraph(paragraph);
        out.push({ type: "heading", level: heading[1].length, text: heading[2] });
        i += 1;
        continue;
      }
      if (/^-{3,}\s*$/.test(line)) {
        flushParagraph(paragraph);
        out.push({ type: "divider" });
        i += 1;
        continue;
      }
      if (/^\|/.test(line) && i + 1 < lines.length && /^\|[\s:|-]+\|?\s*$/.test(lines[i + 1])) {
        flushParagraph(paragraph);
        var head = splitRow(line);
        i += 2;
        var rows = [];
        while (i < lines.length && /^\|/.test(lines[i])) { rows.push(splitRow(lines[i])); i += 1; }
        out.push({ type: "table", head: head, rows: rows });
        continue;
      }
      if (/^>\s?/.test(line)) {
        flushParagraph(paragraph);
        var quote = [];
        while (i < lines.length && /^>\s?/.test(lines[i])) {
          quote.push(lines[i].replace(/^>\s?/, ""));
          i += 1;
        }
        var alert = /^\[!(note|tip|important|warning|caution|summary)\]\s*(.*)$/i
          .exec(quote[0] || "");
        if (alert) {
          quote[0] = alert[2];
          out.push({ type: "callout", tone: ALERT_TONES[alert[1].toLowerCase()] || "info",
                     text: quote.join(" ").trim() });
        } else {
          out.push({ type: "quote", text: quote.join(" ") });
        }
        continue;
      }
      if (/^([-*+]|\d+[.)])\s+/.test(line)) {
        flushParagraph(paragraph);
        var ordered = /^\d/.test(line);
        var items = [];
        while (i < lines.length && /^([-*+]|\d+[.)])\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^([-*+]|\d+[.)])\s+/, ""));
          i += 1;
        }
        out.push({ type: "list", ordered: ordered, items: items });
        continue;
      }
      var mediaLine = /^(!\[([^\]]*)\]\(([^)]+)\)|\[(video|animation|image)\]\(([^)]+)\))\s*$/.exec(line);
      if (mediaLine) {
        flushParagraph(paragraph);
        if (mediaLine[1].charAt(0) === "!") {
          out.push({ type: "image", src: mediaLine[3], alt: mediaLine[2] });
        } else {
          out.push({ type: mediaLine[4], src: mediaLine[5], alt: mediaLine[4] });
        }
        i += 1;
        continue;
      }
      paragraph.push(line.trim());
      i += 1;
    }
    flushParagraph(paragraph);
    return out;
  }

  /* ── block normalisation ───────────────────────────────────────────────── */

  function normalizeBlocks(options) {
    var opts = options && typeof options === "object" ? options : {};
    var source = list(opts.blocks);
    if (!source.length && opts.markdown) { source = markdownBlocks(opts.markdown); }
    var out = [];
    function add(block) {
      if (!block || typeof block !== "object") {
        if (block !== null && block !== undefined) { out.push({ type: "paragraph", text: asText(block) }); }
        return;
      }
      var type = String(block.type || "paragraph").toLowerCase();
      if (type === "markdown" || type === "text") {
        markdownBlocks(block.text).forEach(add);
        return;
      }
      if (type === "html") {
        out.push({ type: "callout", tone: "info",
          text: "Interactive HTML is not included in the print edition" +
            (block.title ? ": " + block.title : ".") });
        return;
      }
      if (type === "figure" && !block.svg && (block.html || block.src)) {
        out.push({ type: "callout", tone: "info",
          text: "A figure bundle is not included in the print edition" +
            (block.title ? ": " + block.title : ".") });
        return;
      }
      if (type === "artifacts") {
        list(block.items).forEach(function (row) {
          if (row && row.svg) { out.push({ type: "svg", svg: row.svg, title: row.title || row.id }); }
          else if (row) {
            out.push({ type: "figure", title: row.title || row.id || "artifact",
              caption: row.caption || "", src: row.url || row.open || row.src || "" });
          }
        });
        return;
      }
      out.push(block);
    }
    source.forEach(add);
    return out;
  }

  /* ── CSS ───────────────────────────────────────────────────────────────── */

  function cssVars(style, format) {
    return [
      "--bg:" + style.bg, "--surface:" + style.surface, "--surface-alt:" + style.surfaceAlt,
      "--fg:" + style.fg, "--muted:" + style.muted, "--border:" + style.border,
      "--accent:" + style.accent, "--accent-ink:" + style.accentInk,
      "--accent-soft:" + style.accentSoft, "--cover-bg:" + style.coverBg,
      "--cover-fg:" + style.coverFg, "--cover-accent:" + style.coverAccent,
      "--code-bg:" + style.codeBg, "--code-fg:" + style.codeFg,
      "--success:" + style.success, "--warn:" + style.warn, "--danger:" + style.danger,
      "--font-display:" + style.fontDisplay, "--font-body:" + style.fontBody,
      "--font-mono:" + style.fontMono, "--display-weight:" + style.displayWeight,
      "--body-size:" + format.bodySize, "--leading:" + style.leading,
      "--radius:" + style.radius + "px", "--page-width:" + format.width,
      "--page-height:" + format.height
    ].join(";");
  }

  function baseCss(style, format) {
    return `
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--fg);font-family:var(--font-body);
  font-size:var(--body-size);line-height:var(--leading);-webkit-font-smoothing:antialiased;
  text-rendering:optimizeLegibility}
h1,h2,h3,h4,h5,h6{margin:0;font-family:var(--font-display);font-weight:var(--display-weight);
  line-height:1.16;color:var(--fg);letter-spacing:-.012em}
h1{font-size:2.3em}
h2{font-size:1.55em;margin:1.5em 0 .55em}
h3{font-size:1.2em;margin:1.2em 0 .4em}
h4{font-size:1.03em;margin:1em 0 .35em}
p{margin:0 0 .82em;orphans:3;widows:3}
ul,ol{margin:.2em 0 .9em 1.25em;padding:0}
li{margin:.18em 0}
a{color:var(--accent-ink);text-decoration:underline;text-underline-offset:.12em}
strong{font-weight:650;color:var(--fg)}
em{font-style:italic}
s{opacity:.75}
code{font-family:var(--font-mono);font-size:.88em;background:var(--code-bg);
  color:var(--code-fg);padding:.1em .32em;border-radius:3px}
pre{margin:.4em 0 1em;padding:12px 14px;background:var(--code-bg);color:var(--code-fg);
  border:1px solid var(--border);border-radius:6px;overflow:auto;white-space:pre-wrap;
  word-break:break-word;font-family:var(--font-mono);font-size:.86em;line-height:1.45}
pre code{background:none;padding:0;font-size:1em}
.doc-card{margin:1em 0;padding:.8em 1em;border:1px solid var(--border);
  border-radius:8px;background:var(--surface-alt)}
.doc-card>h3{margin-top:0}
.doc-math{margin:.8em 0;overflow-x:auto;text-align:center}
.doc-math math{font-size:1.15em}
.doc-gloss{margin:.5em 0 .35em;padding:.55em .7em;border-left:3px solid var(--accent);
  background:var(--surface-alt);line-height:1.45}
.doc-gloss b{display:block;margin-bottom:.2em;color:var(--muted);font-size:.72em;
  letter-spacing:.08em;text-transform:uppercase}
.doc-source{margin:.3em 0 .9em}
.doc-source>summary{cursor:pointer;color:var(--muted);font-size:.8em}
.doc-source>pre{margin-top:.4em}
pre[data-lang-label]::before{content:attr(data-lang-label);display:block;margin-bottom:7px;
  color:var(--muted);font:600 .72em/1.2 var(--font-mono);letter-spacing:.08em;
  text-transform:uppercase}
blockquote{margin:.4em 0 1em;padding:.2em 0 .2em 1em;border-left:3px solid var(--accent);
  color:var(--muted);font-style:italic}
hr{border:0;border-top:1px solid var(--border);margin:1.4em 0}
table{width:100%;border-collapse:collapse;margin:.4em 0 1.1em;font-size:.92em;
  font-variant-numeric:tabular-nums}
th,td{border:1px solid var(--border);padding:.42em .55em;text-align:left;vertical-align:top}
th{background:var(--surface-alt);font-weight:650}
tbody tr:nth-child(even){background:var(--surface)}
figure{margin:.6em 0 1.1em}
figure img,figure svg{display:block;max-width:100%;max-height:108mm;width:auto;height:auto;
  margin:0 auto;object-fit:contain}
figcaption{font-size:.82em;color:var(--muted);margin-top:.4em;line-height:1.4}
.doc-cite{font-size:.7em;color:var(--accent-ink);font-weight:600;vertical-align:super}
.doc-inline-media{max-width:100%;height:auto;vertical-align:middle}
.doc-inline-media-label{font-family:var(--font-mono);font-size:.82em;color:var(--muted);
  border:1px dashed var(--border);padding:.1em .35em;border-radius:3px}
.doc-callout{margin:.5em 0 1em;padding:.7em .9em;border-left:3px solid var(--accent);
  background:var(--surface-alt);border-radius:0 var(--radius) var(--radius) 0;
  break-inside:avoid;page-break-inside:avoid}
.doc-callout.is-warn{border-left-color:var(--warn)}
.doc-callout.is-bad{border-left-color:var(--danger)}
.doc-kicker{font-family:var(--font-mono);font-size:.72em;letter-spacing:.14em;
  text-transform:uppercase;color:var(--accent-ink);font-weight:650}
.doc-meta{font-family:var(--font-mono);font-size:.78em;color:var(--muted);line-height:1.45}
.doc-rule{height:3px;width:56px;background:var(--accent);border:0;margin:1.1em 0}
.doc-footnote{font-size:.78em;color:var(--muted)}
.doc-table-wrap{overflow:visible}
.doc-video-placeholder{display:flex;align-items:center;justify-content:center;
  min-height:28mm;max-height:70mm;overflow:hidden;border:1px dashed var(--border);
  border-radius:var(--radius);background:var(--surface-alt);color:var(--muted);
  font-family:var(--font-mono);font-size:.8em;text-align:center;padding:.8em}
.doc-video-placeholder img{max-height:64mm;object-fit:contain}
.doc-badge{display:inline-block;font-family:var(--font-mono);font-size:.68em;
  letter-spacing:.08em;text-transform:uppercase;padding:.18em .45em;border-radius:3px;
  border:1px solid var(--border);color:var(--muted);background:var(--surface)}
.doc-grounding{border-top:1px solid var(--border);margin-top:1.2em;padding-top:.6em;
  font-size:.74em;color:var(--muted)}
.doc-chart{margin:.6em 0 1.1em}
.doc-chart-svg{display:block;width:100%;max-width:480px;height:auto;margin:0 auto}
.doc-chart-grid{stroke:var(--border);stroke-dasharray:2 3}
.doc-chart-axis{fill:var(--muted);font-family:var(--font-mono);font-size:9px}
.doc-chart-title{fill:var(--fg);font-family:var(--font-display);font-size:12px;font-weight:650}
.doc-chart-legend{font-family:var(--font-mono);font-size:9px}
.doc-chart-fill.s1{fill:var(--accent)}
.doc-chart-fill.s2{fill:var(--accent);opacity:.7}
.doc-chart-fill.s3{fill:var(--accent);opacity:.55}
.doc-chart-fill.s4{fill:var(--accent);opacity:.42}
.doc-chart-fill.s5{fill:var(--accent);opacity:.32}
.doc-chart-fill.s6{fill:var(--accent);opacity:.24}
.doc-chart-line.s1{stroke:var(--accent)}
.doc-chart-line.s2{stroke:var(--accent);opacity:.7}
.doc-chart-line.s3{stroke:var(--accent);opacity:.55}
.doc-chart-line.s4{stroke:var(--accent);opacity:.42}
.doc-chart-line.s5{stroke:var(--accent);opacity:.32}
.doc-chart-line.s6{stroke:var(--accent);opacity:.24}
.doc-chart-dot.s1{fill:var(--accent)}
.doc-chart-dot.s2{fill:var(--accent)}
.doc-chart-dot.s3{fill:var(--accent)}
.doc-chart-dot.s4{fill:var(--accent)}
.doc-chart-dot.s5{fill:var(--accent)}
.doc-chart-dot.s6{fill:var(--accent)}
.doc-chart-line{fill:none;stroke-width:2}
.doc-chart-legend{fill:var(--muted)}
.doc-chart-area{stroke:none;opacity:.14}
.doc-chart-dot{stroke:none}
.doc-chart-hole{fill:var(--bg)}
.doc-chart-heat{stroke:none;fill:var(--accent)}
.doc-chart-heat.h0{opacity:.08}
.doc-chart-heat.h1{opacity:.26}
.doc-chart-heat.h2{opacity:.44}
.doc-chart-heat.h3{opacity:.64}
.doc-chart-heat.h4{opacity:.86}
.doc-stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(30mm,1fr));
  gap:.55em;margin:.5em 0 1.1em}
.doc-stat{display:flex;flex-direction:column;gap:.15em;padding:.6em .7em;
  border:1px solid var(--border);border-radius:var(--radius);background:var(--surface-alt)}
.doc-stat-value{font-family:var(--font-display);font-size:1.5em;font-weight:650;
  line-height:1.05;color:var(--fg);font-variant-numeric:tabular-nums}
.doc-stat-label{font-family:var(--font-mono);font-size:.7em;letter-spacing:.08em;
  text-transform:uppercase;color:var(--muted)}
.doc-stat-note{font-size:.76em;color:var(--muted)}
.doc-timeline{list-style:none;margin:.4em 0 1.1em;padding:0 0 0 1.1em;
  border-left:2px solid var(--border)}
.doc-timeline li{position:relative;padding:0 0 .8em .9em}
.doc-timeline li:before{content:"";position:absolute;left:-1.28em;top:.32em;width:.5em;
  height:.5em;border-radius:50%;background:var(--accent)}
.doc-timeline-when{display:block;font-family:var(--font-mono);font-size:.7em;
  letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
.doc-timeline strong{display:block;font-size:.95em}
.doc-timeline p{margin:.15em 0 0;font-size:.9em;color:var(--muted)}
.doc-mermaid figcaption{font-size:.76em;color:var(--muted)}
@media print{
  a{color:var(--accent-ink)}
  .doc-no-print{display:none!important}
  h1,h2,h3{break-after:avoid;page-break-after:avoid}
  table,pre,figure,.doc-callout,.doc-video-placeholder{break-inside:avoid;page-break-inside:avoid}
  thead{display:table-header-group}
  tr{break-inside:avoid;page-break-inside:avoid}
}
`;
  }

  function styleCss(style) {
    var s = style;
    var extra = "";
    if (s.id === "claude") {
      extra = `
h1,h2,h3{letter-spacing:-.01em}
h2{border-bottom:1px solid var(--border);padding-bottom:.28em}
.doc-cover .doc-cover-title{font-weight:500}
.doc-callout{background:var(--surface);border-left-color:var(--accent)}
`;
    } else if (s.id === "glm") {
      extra = `
h2{padding-left:.55em;border-left:4px solid var(--accent)}
.doc-cover .doc-cover-title{letter-spacing:-.02em}
.doc-cover .doc-cover-meta{border-top:1px solid rgba(255,255,255,.22);padding-top:.7em}
`;
    } else if (s.id === "kimi") {
      extra = `
h2{padding-bottom:.3em;border-bottom:2px solid var(--accent-soft)}
.doc-cover .doc-cover-title{letter-spacing:-.03em}
.doc-callout{border-left-width:4px;border-radius:var(--radius)}
figure img,figure svg{border-radius:calc(var(--radius) - 2px)}
`;
    } else {
      extra = `
h2{padding-bottom:.24em;border-bottom:1px solid var(--border)}
`;
    }
    return extra;
  }

  function coverCss(style) {
    var s = style;
    var texture = "";
    if (s.texture === "grid") {
      texture = `background-image:linear-gradient(rgba(255,255,255,.055) 1px,transparent 1px),
linear-gradient(90deg,rgba(255,255,255,.055) 1px,transparent 1px);
background-size:14mm 14mm;`;
    } else if (s.texture === "dots") {
      texture = `background-image:radial-gradient(rgba(255,255,255,.16) .8px,transparent .8px);
background-size:7mm 7mm;`;
    }
    return `
.doc-cover{position:relative;overflow:hidden;background:var(--cover-bg);color:var(--cover-fg);
  display:flex;flex-direction:column;justify-content:space-between;${texture}}
.doc-cover a{color:var(--cover-accent)}
.doc-cover .doc-kicker{color:var(--cover-accent)}
.doc-cover .doc-cover-title{font-family:var(--font-display);font-weight:var(--display-weight);
  color:var(--cover-fg);font-size:3.2em;line-height:1.05;margin:0;max-width:16ch;
  letter-spacing:-.02em}
.doc-cover .doc-cover-sub{font-size:1.1em;line-height:1.45;color:var(--cover-fg);
  opacity:.88;max-width:44ch;margin:.8em 0 0}
.doc-cover .doc-cover-meta{font-family:var(--font-mono);font-size:.76em;line-height:1.6;
  color:var(--cover-fg);opacity:.72;margin:0}
.doc-cover .doc-cover-rule{height:4px;width:76px;background:var(--cover-accent);margin:1.2em 0}
.doc-cover .doc-cover-foot{display:flex;justify-content:space-between;align-items:flex-end;
  gap:1em;font-family:var(--font-mono);font-size:.72em;color:var(--cover-fg);opacity:.67}
`;
  }

  function formatCss(style, format) {
    var s = style;
    if (format.id === "pdf") {
      return `
@page{size:${format.pageSize};margin:${format.margin};
  @bottom-left{content:${cssString("Final output")};font-family:${s.fontMono};
    font-size:7.5pt;color:#777}
  @bottom-right{content:counter(page) " / " counter(pages);font-family:${s.fontMono};
    font-size:7.5pt;color:#777}}
@page :first{margin:0;@bottom-left{content:none}@bottom-right{content:none}}
.doc-cover{height:297mm;padding:26mm 24mm;page-break-after:always;break-after:page}
.doc-content{padding:0 0 8mm}
.doc-content h2:first-child{margin-top:0}
.doc-content > *:first-child{margin-top:0}
.doc-running-foot{position:fixed;left:0;right:0;bottom:0;display:none}
`;
    }
    if (format.id === "poster") {
      return `
@page{size:${format.pageSize};margin:0}
html,body{background:var(--bg)}
.doc-poster{--poster-fit:1;width:420mm;min-height:594mm;
  padding:calc(17mm * var(--poster-fit)) calc(18mm * var(--poster-fit));
  display:flex;flex-direction:column;gap:calc(7mm * var(--poster-fit));
  font-size:calc(var(--body-size) * var(--poster-fit));
  background:var(--bg);color:var(--fg);position:relative}
.doc-poster .doc-poster-hero{padding:calc(10mm * var(--poster-fit)) calc(11mm * var(--poster-fit))
  calc(11mm * var(--poster-fit));background:var(--cover-bg);color:var(--cover-fg);
  border-radius:calc(var(--radius) + 4px);position:relative;overflow:hidden}
.doc-poster .doc-poster-hero .doc-kicker{color:var(--cover-accent)}
.doc-poster .doc-poster-title{font-family:var(--font-display);font-weight:var(--display-weight);
  font-size:4.15em;line-height:1.02;letter-spacing:-.025em;margin:.12em 0 0;max-width:20ch;
  color:var(--cover-fg)}
.doc-poster .doc-poster-sub{font-size:1.18em;line-height:1.4;opacity:.9;max-width:58ch;margin:.55em 0 0}
.doc-poster .doc-poster-meta{font-family:var(--font-mono);font-size:.72em;opacity:.72;margin:.9em 0 0}
.doc-poster .doc-poster-rule{height:5px;width:90px;background:var(--cover-accent);margin:1em 0 .2em}
.doc-poster .doc-poster-grid{display:grid;grid-template-columns:1fr 1fr;
  gap:calc(6mm * var(--poster-fit)) calc(7mm * var(--poster-fit));align-items:start}
.doc-poster .doc-poster-card{background:var(--surface);border:1px solid var(--border);
  border-radius:var(--radius);padding:calc(6mm * var(--poster-fit)) calc(6.5mm * var(--poster-fit));
  break-inside:avoid}
.doc-poster .doc-poster-card h2{font-size:1.42em;margin:0 0 .45em;padding:0;border:0}
.doc-poster .doc-poster-card h3{font-size:1.12em;margin:.4em 0 .3em}
.doc-poster .doc-poster-card p,.doc-poster .doc-poster-card li{font-size:.92em;line-height:1.48}
.doc-poster .doc-poster-card table{font-size:.78em}
.doc-poster .doc-poster-card pre{font-size:.72em}
.doc-poster .doc-poster-card figure img,.doc-poster .doc-poster-card figure svg{
  max-height:calc(82mm * var(--poster-fit))}
.doc-poster .doc-poster-foot{margin-top:auto;display:flex;justify-content:space-between;
  gap:1em;border-top:2px solid var(--accent);padding-top:calc(4mm * var(--poster-fit));
  font-family:var(--font-mono);
  font-size:.7em;color:var(--muted)}
.doc-poster .doc-poster-wide{grid-column:1 / -1}
`;
    }
    return `
@page{size:${format.pageSize};margin:0}
html,body{background:var(--bg)}
.doc-slide{width:338.67mm;height:190.5mm;padding:13mm 15mm 11mm;box-sizing:border-box;
  background:var(--bg);color:var(--fg);display:flex;flex-direction:column;position:relative;
  overflow:hidden;page-break-after:always;break-after:page}
.doc-slide:last-child{page-break-after:auto;break-after:auto}
.doc-slide .doc-slide-top{display:flex;align-items:center;justify-content:space-between;gap:1em;
  margin-bottom:4mm}
.doc-slide .doc-slide-kicker{font-family:var(--font-mono);font-size:.62em;letter-spacing:.16em;
  text-transform:uppercase;color:var(--accent-ink);font-weight:650}
.doc-slide .doc-slide-mark{width:22mm;height:2.2mm;background:var(--accent);border-radius:99px}
.doc-slide .doc-slide-title{font-family:var(--font-display);font-weight:var(--display-weight);
  font-size:2.05em;line-height:1.08;letter-spacing:-.02em;margin:0 0 3.5mm;max-width:24ch}
.doc-slide .doc-slide-body{flex:1;min-height:0;overflow:hidden;font-size:.98em;line-height:1.42}
.doc-slide .doc-slide-body p{margin:0 0 .5em}
.doc-slide .doc-slide-body ul,.doc-slide .doc-slide-body ol{margin:.1em 0 .5em 1.2em}
.doc-slide .doc-slide-body li{margin:.22em 0}
.doc-slide .doc-slide-body h2{font-size:1.25em;margin:0 0 .35em;border:0;padding:0}
.doc-slide .doc-slide-body h3{font-size:1.05em;margin:.2em 0 .3em}
.doc-slide .doc-slide-body table{font-size:.8em;margin:.2em 0 .5em}
.doc-slide .doc-slide-body pre{font-size:.74em;padding:8px 10px;margin:.2em 0 .5em}
.doc-slide .doc-slide-body .doc-callout{padding:.45em .7em;margin:.3em 0 .5em;font-size:.9em}
.doc-slide .doc-slide-body figure{margin:.2em 0 .5em}
.doc-slide .doc-slide-body figure img,.doc-slide .doc-slide-body figure svg{max-height:105mm}
.doc-slide .doc-slide-foot{display:flex;justify-content:space-between;align-items:flex-end;
  gap:1em;border-top:1px solid var(--border);padding-top:3mm;font-family:var(--font-mono);
  font-size:.62em;color:var(--muted)}
.doc-slide.is-title{justify-content:center;padding:18mm 20mm}
.doc-slide.is-title .doc-slide-title{font-size:2.8em;max-width:20ch;margin-bottom:4mm}
.doc-slide.is-title .doc-slide-sub{font-size:1.08em;line-height:1.45;color:var(--muted);
  max-width:46ch;margin:0 0 4mm}
.doc-slide.is-title .doc-slide-meta{font-family:var(--font-mono);font-size:.7em;color:var(--muted)}
.doc-slide.is-title .doc-slide-mark{width:34mm;height:2.6mm;margin-bottom:5mm}
.doc-slide .doc-slide-rule{height:2.2mm;width:24mm;background:var(--accent);margin:0 0 4mm;border-radius:99px}
@media print{.doc-slide{break-after:page}}
`;
  }

  function cssFor(styleId, formatId) {
    var style = STYLES[styleId] || STYLES.generic;
    var format = FORMATS[formatId] || FORMATS.pdf;
    return ":root{" + cssVars(style, format) + "}\n" +
      baseCss(style, format) + styleCss(style) + coverCss(style) +
      formatCss(style, format);
  }

  function documentCss(style, format) {
    return "<style>" + cssFor(style.id, format.id) + "</style>";
  }

  /* ── SVG sanitisation (defence in depth, not a full sanitiser) ──────────── */

  function sanitizeSvg(svg) {
    var value = String(svg || "");
    value = value.replace(/<\s*script[\s\S]*?<\s*\/\s*script\s*>/gi, "");
    value = value.replace(/<\s*foreignObject[\s\S]*?<\s*\/\s*foreignObject\s*>/gi, "");
    value = value.replace(/<\s*(iframe|object|embed|audio|video|source)[\s\S]*?>/gi, "");
    value = value.replace(/\son[a-z]+\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)/gi, "");
    value = value.replace(/(?:href|xlink:href|src)\s*=\s*("|')\s*(?:javascript:|data:text\/html)[^"']*\1/gi, "");
    value = value.replace(/url\(\s*(['"]?)\s*javascript:[^)]*\)/gi, "none");
    return value;
  }

  /* ── block rendering ───────────────────────────────────────────────────── */

  function renderTable(block) {
    var head = list(block.head);
    var rows = list(block.rows);
    var out = ['<div class="doc-table-wrap"><table>'];
    if (head.length) {
      out.push("<thead><tr>" + head.map(function (cell) {
        return "<th>" + inlineHtml(cell) + "</th>";
      }).join("") + "</tr></thead>");
    }
    out.push("<tbody>");
    rows.forEach(function (row) {
      out.push("<tr>" + list(row).map(function (cell) {
        return "<td>" + inlineHtml(cell) + "</td>";
      }).join("") + "</tr>");
    });
    out.push("</tbody></table></div>");
    return out.join("");
  }

  function renderMediaFigure(block, kind) {
    var src = safeUrl(block.src || block.url);
    var title = block.title || block.alt || (kind === "image" ? "Figure" : kind);
    var caption = block.caption || "";
    if (!src) {
      return '<div class="doc-video-placeholder">No source recorded for ' +
        escapeHtml(title) + "</div>";
    }
    if (kind === "image") {
      return "<figure><img src=\"" + escapeHtml(src) + "\" alt=\"" +
        escapeHtml(block.alt || title) + "\"><figcaption><strong>" +
        escapeHtml(title) + "</strong>" + (caption ? " — " + escapeHtml(caption) : "") +
        "</figcaption></figure>";
    }
    var poster = safeUrl(block.poster);
    return '<figure class="doc-video-placeholder">' +
      (poster ? '<img src="' + escapeHtml(poster) + '" alt="' + escapeHtml(title) + '">' :
        "<span>[" + escapeHtml(kind) + "] " + escapeHtml(title) + "</span>") +
      "</figure>" + (caption ? '<p class="doc-footnote">' + escapeHtml(caption) + "</p>" : "");
  }

  function globalTemml() {
    return (typeof globalThis !== "undefined" && globalThis.temml) || null;
  }

  function renderBlock(block) {
    var type = String((block && block.type) || "paragraph").toLowerCase();
    if (type === "card") {
      return '<section class="doc-card">' +
        (block.title ? "<h3>" + escapeHtml(block.title) + "</h3>" : "") +
        renderBlocks(list(block.blocks)) + "</section>";
    }
    if (type === "math") {
      var latex = String(block.latex || block.text || "");
      var source = '<details class="doc-source"><summary>LaTeX source</summary><pre data-lang="latex" data-lang-label="LaTeX"><code data-lang="latex">' + escapeHtml(latex) + "</code></pre></details>";
      if (globalTemml()) {
        try {
          return '<div class="doc-math">' + globalTemml().renderToString(latex,
            { displayMode: true, throwOnError: false, trust: false }) + "</div>" + source;
        } catch (ignored) { /* fall through to source */ }
      }
      return '<pre data-lang="latex" data-lang-label="LaTeX"><code data-lang="latex">' + escapeHtml(latex) + "</code></pre>";
    }
    if (type === "heading") {
      var level = Math.min(6, Math.max(2, Number(block.level) || 3));
      var tag = level <= 2 ? "h2" : level === 3 ? "h3" : "h4";
      return "<" + tag + ">" + inlineHtml(block.text) + "</" + tag + ">";
    }
    if (type === "paragraph") { return "<p>" + inlineHtml(block.text) + "</p>"; }
    if (type === "list") {
      var tag = block.ordered ? "ol" : "ul";
      return "<" + tag + ">" + list(block.items).map(function (item) {
        return "<li>" + inlineHtml(item) + "</li>";
      }).join("") + "</" + tag + ">";
    }
    if (type === "quote") {
      return "<blockquote>" + inlineHtml(block.text) +
        (block.cite ? "<cite> — " + escapeHtml(block.cite) + "</cite>" : "") + "</blockquote>";
    }
    if (type === "code") {
      var label = languageLabel(block.lang);
      var pre = "<pre" + (block.lang ? ' data-lang="' + escapeHtml(block.lang) + '"' : "") +
        (label ? ' data-lang-label="' + escapeHtml(label) + '"' : "") +
        "><code" + (block.lang ? ' data-lang="' + escapeHtml(block.lang) + '"' : "") +
        ">" + escapeHtml(block.text) + "</code></pre>";
      if (block.gloss) {
        return '<p class="doc-gloss"><b>English reading</b> ' +
          escapeHtml(block.gloss) + "</p><details class=\"doc-source\"><summary>" +
          escapeHtml((label || "Source") + " source") + "</summary>" + pre + "</details>";
      }
      return pre;
    }
    if (type === "callout" || type === "note") {
      var tone = String(block.tone || "info").toLowerCase();
      var cls = tone === "warn" || tone === "warning" ? " is-warn"
        : tone === "bad" || tone === "error" || tone === "danger" ? " is-bad" : "";
      return '<div class="doc-callout' + cls + '">' + inlineHtml(block.text) + "</div>";
    }
    if (type === "chart") {
      var chart = normalizeChart(block.spec || parseFenceJson(block.text));
      if (!chart) {
        return block.text ? "<pre><code>" + escapeHtml(block.text) + "</code></pre>" : "";
      }
      if (CHART_TYPES.indexOf(chart.type) === -1) {
        return '<figure class="doc-chart">' + chartTableHtml(chart) +
          "<figcaption>Chart type “" + escapeHtml(chart.type) +
          "” is not rendered inline; its data is shown as a table.</figcaption></figure>";
      }
      return '<figure class="doc-chart">' + chartSvg(chart) +
        (chart.title ? "<figcaption>" + escapeHtml(chart.title) + "</figcaption>" : "") +
        "</figure>";
    }
    if (type === "mermaid") {
      return '<figure class="doc-mermaid"><pre><code data-lang="mermaid">' +
        escapeHtml(block.text) + "</code></pre><figcaption>Diagram source — " +
        "rendered in the console reader.</figcaption></figure>";
    }
    if (type === "stats") {
      var statItems = normalizeStats(block.items || block);
      return '<div class="doc-stats">' + statItems.map(function (item) {
        return '<div class="doc-stat"><span class="doc-stat-value">' + inlineHtml(item.value) +
          '</span><span class="doc-stat-label">' + inlineHtml(item.label) + "</span>" +
          (item.note ? '<span class="doc-stat-note">' + inlineHtml(item.note) + "</span>" : "") +
          "</div>";
      }).join("") + "</div>";
    }
    if (type === "timeline") {
      var steps = normalizeTimeline(block.items || block);
      return '<ol class="doc-timeline">' + steps.map(function (step) {
        return "<li>" + (step.when ? '<span class="doc-timeline-when">' +
          escapeHtml(step.when) + "</span>" : "") +
          "<strong>" + inlineHtml(step.title) + "</strong>" +
          (step.text ? "<p>" + inlineHtml(step.text) + "</p>" : "") + "</li>";
      }).join("") + "</ol>";
    }
    if (type === "table") { return renderTable(block); }
    if (type === "image") { return renderMediaFigure(block, "image"); }
    if (type === "video" || type === "animation") { return renderMediaFigure(block, type); }
    if (type === "svg" || (type === "figure" && block.svg)) {
      return '<figure class="doc-svg">' + sanitizeSvg(block.svg) +
        (block.title || block.caption ? "<figcaption>" +
          escapeHtml(block.title || "") + (block.caption ? " — " + escapeHtml(block.caption) : "") +
          "</figcaption>" : "") + "</figure>";
    }
    if (type === "figure") {
      if (block.src) { return renderMediaFigure(block, "image"); }
      return '<div class="doc-callout">A figure bundle is not included in the print edition.</div>';
    }
    if (type === "divider") { return "<hr>"; }
    if (type === "html") {
      return '<div class="doc-callout">Interactive HTML is not included in the print edition.</div>';
    }
    if (block.text) { return "<p>" + inlineHtml(block.text) + "</p>"; }
    return "";
  }

  function renderBlocks(blocks) {
    return list(blocks).map(renderBlock).filter(Boolean).join("\n");
  }

  function renderCover(options, style, kicker) {
    var title = asText(options.title || "Untitled final output");
    var subtitle = asText(options.subtitle || "");
    var meta = asText(options.meta || "");
    return '<section class="doc-cover">' +
      '<div><p class="doc-kicker">' + escapeHtml(kicker || "Final output") + "</p>" +
      '<h1 class="doc-cover-title">' + escapeHtml(title) + "</h1>" +
      (subtitle ? '<p class="doc-cover-sub">' + escapeHtml(subtitle) + "</p>" : "") +
      '<hr class="doc-cover-rule">' +
      (meta ? '<p class="doc-cover-meta">' + escapeHtml(meta) + "</p>" : "") +
      "</div>" +
      '<div class="doc-cover-foot"><span>' + escapeHtml(style.label + " preset · " +
        style.grounding) + "</span><span>" + escapeHtml(today()) +
      " · generated locally</span></div></section>";
  }

  function renderDocument(options, style, blocks) {
    var content = renderBlocks(blocks);
    if (!content) {
      content = '<div class="doc-callout">This output recorded no body content. ' +
        "The cover is the only page.</div>";
    }
    return renderCover(options, style, "Final output") +
      '<main class="doc-content">' + content + "</main>";
  }

  function groupPosterCards(blocks) {
    var cards = [];
    var current = null;
    list(blocks).forEach(function (block) {
      var type = String((block && block.type) || "paragraph").toLowerCase();
      if (type === "heading" && (Number(block.level) || 3) <= 2) {
        current = { title: block.text, blocks: [] };
        cards.push(current);
        return;
      }
      if (!current) {
        current = { title: "", blocks: [] };
        cards.push(current);
      }
      current.blocks.push(block);
    });
    if (!cards.length) { cards.push({ title: "", blocks: [] }); }
    return cards;
  }

  function renderPoster(options, style, blocks, posterFit) {
    var title = asText(options.title || "Untitled final output");
    var subtitle = asText(options.subtitle || "");
    var meta = asText(options.meta || "");
    var fit = Number(posterFit);
    if (!isFinite(fit) || fit <= 0 || fit > 1) { fit = 1; }
    var fitStyle = fit < 1 ? ' style="--poster-fit:' + fit.toFixed(3) + '"' : "";
    var cards = groupPosterCards(blocks);
    var hero = '<header class="doc-poster-hero"><p class="doc-kicker">Final output · ' +
      escapeHtml(style.label) + '</p><h1 class="doc-poster-title">' + escapeHtml(title) +
      "</h1>" + (subtitle ? '<p class="doc-poster-sub">' + escapeHtml(subtitle) + "</p>" : "") +
      '<hr class="doc-poster-rule">' + (meta ? '<p class="doc-poster-meta">' +
        escapeHtml(meta) + "</p>" : "") + "</header>";
    var grid = cards.map(function (card) {
      var body = renderBlocks(card.blocks);
      if (!body && !card.title) { return ""; }
      var wide = (card.blocks || []).some(function (block) {
        var type = String((block && block.type) || "");
        return type === "table" || type === "code" || type === "image" || type === "figure" || type === "svg";
      });
      return '<section class="doc-poster-card' + (wide ? " doc-poster-wide" : "") + '">' +
        (card.title ? "<h2>" + inlineHtml(card.title) + "</h2>" : "") + body + "</section>";
    }).filter(Boolean).join("");
    var foot = '<footer class="doc-poster-foot"><span>' + escapeHtml(style.label) +
      " preset · " + escapeHtml(style.grounding) + "</span><span>" + escapeHtml(today()) +
      " · generated locally</span></footer>";
    return '<article class="doc-poster"' + fitStyle + '>' + hero +
      '<div class="doc-poster-grid">' + grid + "</div>" + foot + "</article>";
  }

  function pad2(number) {
    return (number < 10 ? "0" : "") + String(number);
  }

  function buildSlides(options) {
    var opts = options || {};
    var blocks = normalizeBlocks(opts);
    var title = asText(opts.title || "Untitled final output");
    var subtitle = asText(opts.subtitle || "");
    var meta = asText(opts.meta || "");
    var warnings = [];
    var titleSlide = { kind: "title", title: title, subtitle: subtitle, meta: meta,
      kicker: "Final output", blocks: [] };
    var sections = [];
    var current = null;
    blocks.forEach(function (block) {
      var type = String((block && block.type) || "paragraph").toLowerCase();
      if (type === "heading" && (Number(block.level) || 3) <= 2) {
        current = { heading: asText(block.text).trim(), blocks: [] };
        sections.push(current);
      } else {
        if (!current) { current = { heading: "", blocks: [] }; sections.push(current); }
        current.blocks.push(block);
      }
    });
    if (!sections.length) { sections.push({ heading: "", blocks: [] }); }
    var slides = [titleSlide];
    var sectionNumber = 0;
    var truncated = false;
    sections.forEach(function (section) {
      sectionNumber += 1;
      var heading = section.heading || "Overview";
      if (heading.toLowerCase() === title.toLowerCase()) { heading = "Overview"; }
      var chunk = [];
      var words = 0;
      var units = 0;
      var part = 0;
      function flush() {
        if (!chunk.length && part > 0) { return; }
        if (slides.length >= MAX_SLIDES) { truncated = true; chunk = []; return; }
        var label = part === 0 ? "Section " + pad2(sectionNumber)
          : "Section " + pad2(sectionNumber) + " · continued";
        slides.push({
          kind: "section", kicker: label,
          title: part === 0 ? heading : heading + " (continued)",
          blocks: chunk.slice(0), part: part, section: sectionNumber
        });
        part += 1;
        chunk = [];
        words = 0;
        units = 0;
      }
      section.blocks.forEach(function (block) {
        var w = blockWords(block);
        var u = blockUnits(block);
        if (chunk.length && (chunk.length >= MAX_SLIDE_BLOCKS ||
            words + w > MAX_SLIDE_WORDS || units + u > MAX_SLIDE_UNITS)) {
          flush();
        }
        chunk.push(block);
        words += w;
        units += u;
      });
      flush();
    });
    if (truncated) {
      warnings.push("The deck exceeded " + MAX_SLIDES + " slides; later sections were not included.");
      slides.push({ kind: "section", kicker: "Notice", title: "Deck truncated",
        blocks: [{ type: "callout", tone: "warn",
          text: "This deck exceeded " + MAX_SLIDES + " slides. The remaining sections were not included." }] });
    }
    if (slides.length > 60 && !truncated) {
      warnings.push("This deck has " + slides.length + " slides; review it before printing.");
    }
    return { slides: slides, warnings: warnings, blocks: blocks };
  }

  function renderTitleSlide(slide, style, total) {
    return '<section class="doc-slide is-title"><div class="doc-slide-top">' +
      '<span class="doc-slide-kicker">' + escapeHtml(slide.kicker) + "</span></div>" +
      '<hr class="doc-slide-rule">' +
      '<h1 class="doc-slide-title">' + escapeHtml(slide.title) + "</h1>" +
      (slide.subtitle ? '<p class="doc-slide-sub">' + escapeHtml(slide.subtitle) + "</p>" : "") +
      (slide.meta ? '<p class="doc-slide-meta">' + escapeHtml(slide.meta) + "</p>" : "") +
      '<div class="doc-slide-foot"><span>' + escapeHtml(style.label + " preset · " +
        style.grounding) + "</span><span>" + escapeHtml(today()) + " · 1 / " +
      escapeHtml(total) + "</span></div></section>";
  }

  function renderSectionSlide(slide, style, index, total) {
    var body = renderBlocks(slide.blocks);
    if (!body) { body = '<p class="doc-footnote">This section recorded no body content.</p>'; }
    return '<section class="doc-slide"><div class="doc-slide-top">' +
      '<span class="doc-slide-kicker">' + escapeHtml(slide.kicker) + "</span>" +
      '<span class="doc-slide-mark"></span></div>' +
      '<h2 class="doc-slide-title">' + inlineHtml(slide.title) + "</h2>" +
      '<div class="doc-slide-body">' + body + "</div>" +
      '<div class="doc-slide-foot"><span>' + escapeHtml(asText(slide.footer || titleOf(slide))) +
      "</span><span>" + escapeHtml(index) + " / " + escapeHtml(total) + "</span></div></section>";
  }

  function titleOf(slide) {
    return slide && slide.title ? slide.title : "Final output";
  }

  var POSTER_FIT_FLOOR = 0.55;
  /* The static estimate is deliberately conservative: on the long fixture it
   * reads about 25% taller than the rendered sheet. Text, gaps and padding all
   * scale with the fit, and measured height tracks the fit nearly linearly, so
   * solve for one sheet and keep the floor so type stays legible. The preview
   * replaces this with a real measurement of the iframe. */
  function posterFitFor(estimate) {
    var target = MAX_POSTER_MM - 30;
    if (!(estimate > target)) { return 1; }
    var projected = estimate * 0.80;
    var fit = target / projected;
    return Math.max(POSTER_FIT_FLOOR, Math.min(1, Math.round(fit * 1000) / 1000));
  }

  function buildDocument(options, styleId, formatId, fitOverride) {
    var opts = options && typeof options === "object" ? options : {};
    var style = STYLES[styleId] || STYLES.generic;
    var format = FORMATS[formatId] || FORMATS.pdf;
    var blocks = normalizeBlocks(opts);
    var warnings = [];
    var slides = [];
    var body = "";
    var pageCount = 1;
    var title = asText(opts.title || "Untitled final output");
    if (!blocks.length) {
      warnings.push("This output has no body content; the cover will be the only page.");
    }
    if (format.id === "pdf") {
      body = renderDocument(opts, style, blocks);
      pageCount = Math.max(1, Math.ceil(blockWords({ type: "paragraph", text: blocks.map(function (b) {
        return asText(b.text || b.title || "");
      }).join(" ") }) / 480) + 1);
    } else if (format.id === "poster") {
      var words = blocks.reduce(function (n, b) { return n + blockWords(b); }, 0);
      var media = blocks.filter(function (b) {
        var type = String((b && b.type) || "");
        return type === "image" || type === "video" || type === "animation" ||
          type === "figure" || type === "svg";
      }).length;
      var tables = blocks.filter(function (b) { return String((b && b.type) || "") === "table"; }).length;
      var code = blocks.filter(function (b) { return String((b && b.type) || "") === "code"; }).length;
      /* A deliberately conservative estimate. The preview also measures the
       * real iframe height and refines the fit; this static estimate exists so
       * a caller that never opens the pane still fits one A2 sheet. */
      var estimate = 120 + Math.round(words * 0.65) + blocks.length * 8 +
        media * 55 + tables * 35 + code * 30;
      var fit = (fitOverride != null) ? Number(fitOverride) : posterFitFor(estimate);
      if (!isFinite(fit) || fit <= 0 || fit > 1) { fit = posterFitFor(estimate); }
      body = renderPoster(opts, style, blocks, fit);
      if (fit < 1) {
        warnings.push("Poster content is long (about " + estimate + " mm at document scale); " +
          "it is fitted to one A2 sheet at " + Math.round(fit * 100) + "% scale.");
        if (fit <= POSTER_FIT_FLOOR + 1e-9) {
          warnings.push("The poster is very dense at this length; the Document format is more readable.");
        }
      }
    } else {
      var built = buildSlides(opts);
      slides = built.slides;
      warnings = warnings.concat(built.warnings);
      body = slides.map(function (slide, index) {
        return slide.kind === "title"
          ? renderTitleSlide(slide, style, slides.length)
          : renderSectionSlide(slide, style, index + 1, slides.length);
      }).join("\n");
      pageCount = slides.length;
    }
    var stylesheet = "";
    if (opts.stylesheet) { stylesheet = String(opts.stylesheet); }
    else if (global.PF_DOC_STYLE_STYLESHEET_BASE) {
      stylesheet = String(global.PF_DOC_STYLE_STYLESHEET_BASE).replace(/\/+$/, "") +
        "/" + style.id + "-" + format.id + ".css";
    }
    var safeSheet = stylesheet ? safeUrl(stylesheet) : "";
    var headCss = safeSheet
      ? '<link rel="stylesheet" href="' + escapeHtml(safeSheet) + '">'
      : documentCss(style, format);
    var html = "<!doctype html><html lang=\"en\" data-style=\"" + escapeHtml(style.id) +
      "\" data-format=\"" + escapeHtml(format.id) + "\"><head><meta charset=\"utf-8\">" +
      "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">" +
      "<meta name=\"pf-style\" content=\"" + escapeHtml(style.label) + "\">" +
      "<meta name=\"pf-grounding\" content=\"" + escapeHtml(style.grounding) + "\">" +
      "<title>" + escapeHtml(title) + "</title>" + headCss +
      "</head><body class=\"doc doc-style-" + escapeHtml(style.id) + " doc-format-" +
      escapeHtml(format.id) + "\">" + body + "</body></html>";
    return {
      html: html, slides: slides, warnings: warnings, style: style,
      format: format, pageCount: pageCount, blocks: blocks, fit: fit || 1
    };
  }

  /* ── PPTX: a minimal, stdlib-only OpenXML writer ─────────────────────────
   * PowerPoint's file format is a ZIP of XML parts. This writer emits one
   * presentation, one slide master, one blank layout, one theme and N slides.
   * Text is real editable text, not an image. Images/video are named in a
   * placeholder paragraph and reported as a warning: embedding media parts is
   * a larger change and is not claimed here.
   */

  var PPTX_W = 12192000;
  var PPTX_H = 6858000;

  var CRC_TABLE = (function () {
    var table = new Array(256);
    for (var n = 0; n < 256; n += 1) {
      var c = n;
      for (var k = 0; k < 8; k += 1) {
        c = (c & 1) ? (0xEDB88320 ^ (c >>> 1)) : (c >>> 1);
      }
      table[n] = c >>> 0;
    }
    return table;
  }());

  function crc32(bytes) {
    var crc = 0xFFFFFFFF;
    for (var i = 0; i < bytes.length; i += 1) {
      crc = CRC_TABLE[(crc ^ bytes[i]) & 0xFF] ^ (crc >>> 8);
    }
    return (crc ^ 0xFFFFFFFF) >>> 0;
  }

  function utf8(text) {
    if (global.TextEncoder) { return new global.TextEncoder().encode(String(text)); }
    var encoded = unescape(encodeURIComponent(String(text)));
    var out = new Uint8Array(encoded.length);
    for (var i = 0; i < encoded.length; i += 1) { out[i] = encoded.charCodeAt(i); }
    return out;
  }

  function zipStore(entries) {
    var locals = [];
    var centrals = [];
    var offset = 0;
    entries.forEach(function (entry) {
      var name = utf8(entry.name);
      var data = entry.data instanceof Uint8Array ? entry.data : utf8(entry.data);
      var crc = crc32(data);
      var local = new Uint8Array(30 + name.length);
      var dv = new DataView(local.buffer);
      dv.setUint32(0, 0x04034B50, true);
      dv.setUint16(4, 20, true);
      dv.setUint16(6, 0x0800, true);
      dv.setUint16(8, 0, true);
      dv.setUint16(10, 0, true);
      dv.setUint16(12, 0, true);
      dv.setUint32(14, crc, true);
      dv.setUint32(18, data.length, true);
      dv.setUint32(22, data.length, true);
      dv.setUint16(26, name.length, true);
      dv.setUint16(28, 0, true);
      local.set(name, 30);
      locals.push(local, data);
      var central = new Uint8Array(46 + name.length);
      var cv = new DataView(central.buffer);
      cv.setUint32(0, 0x02014B50, true);
      cv.setUint16(4, 20, true);
      cv.setUint16(6, 20, true);
      cv.setUint16(8, 0x0800, true);
      cv.setUint16(10, 0, true);
      cv.setUint16(12, 0, true);
      cv.setUint16(14, 0, true);
      cv.setUint32(16, crc, true);
      cv.setUint32(20, data.length, true);
      cv.setUint32(24, data.length, true);
      cv.setUint16(28, name.length, true);
      cv.setUint16(30, 0, true);
      cv.setUint16(32, 0, true);
      cv.setUint16(34, 0, true);
      cv.setUint16(36, 0, true);
      cv.setUint32(38, 0, true);
      cv.setUint32(42, offset, true);
      central.set(name, 46);
      centrals.push(central);
      offset += local.length + data.length;
    });
    var centralSize = centrals.reduce(function (n, c) { return n + c.length; }, 0);
    var end = new Uint8Array(22);
    var ev = new DataView(end.buffer);
    ev.setUint32(0, 0x06054B50, true);
    ev.setUint16(4, 0, true);
    ev.setUint16(6, 0, true);
    ev.setUint16(8, entries.length, true);
    ev.setUint16(10, entries.length, true);
    ev.setUint32(12, centralSize, true);
    ev.setUint32(16, offset, true);
    ev.setUint16(20, 0, true);
    var all = locals.concat(centrals, [end]);
    var total = all.reduce(function (n, c) { return n + c.length; }, 0);
    var out = new Uint8Array(total);
    var pos = 0;
    all.forEach(function (chunk) { out.set(chunk, pos); pos += chunk.length; });
    return out;
  }

  function xml(value) {
    return String(value === null || value === undefined ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&apos;");
  }

  function emu(inches) { return Math.round(inches * 914400); }

  function pptxFont(style) {
    return {
      display: style.id === "claude" ? "Georgia" : "Arial",
      body: "Arial",
      mono: "Consolas"
    };
  }

  function plainInline(value) {
    return asText(value)
      .replace(/!\[([^\]]*)\]\([^)]+\)/g, "[Image: $1]")
      .replace(/\[([^\]]+)\]\(([^)]+)\)/g, "$1 ($2)")
      .replace(/\*\*([^*]+)\*\*/g, "$1")
      .replace(/~~([^~]+)~~/g, "$1")
      .replace(/\*([^*]+)\*/g, "$1")
      .replace(/`([^`]+)`/g, "$1");
  }

  function pptxRun(text, size, bold, color, font, italic) {
    return '<a:r><a:rPr lang="en-US" sz="' + Math.round(size * 100) + '" b="' +
      (bold ? 1 : 0) + '" i="' + (italic ? 1 : 0) + '" dirty="0"><a:solidFill><a:srgbClr val="' +
      String(color || "111111").replace("#", "") + '"/></a:solidFill><a:latin typeface="' +
      xml(font) + '"/><a:ea typeface="' + xml(font) + '"/><a:cs typeface=""/></a:rPr><a:t>' +
      xml(text) + "</a:t></a:r>";
  }

  function pptxPara(text, size, bold, color, font, options) {
    var opts = options || {};
    var ppr = '<a:pPr algn="l"' + (opts.bullet ? ' marL="342900" indent="-342900"' : "") + ">";
    if (opts.bullet) { ppr += '<a:buFont typeface="Arial"/><a:buChar char="•"/>'; }
    if (opts.spaceAfter) { ppr += '<a:spcAft><a:spcPts val="' + opts.spaceAfter + '"/></a:spcAft>'; }
    ppr += "</a:pPr>";
    return "<a:p>" + ppr + pptxRun(text, size, bold, color, font, opts.italic) + "</a:p>";
  }

  function pptxTextbox(id, name, x, y, w, h, paras, anchor) {
    return '<p:sp><p:nvSpPr><p:cNvPr id="' + id + '" name="' + xml(name) +
      '"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="' + x +
      '" y="' + y + '"/><a:ext cx="' + w + '" cy="' + h + '"/></a:xfrm>' +
      '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>' +
      '<p:txBody><a:bodyPr wrap="square" anchor="' + (anchor || "t") +
      '"><a:normAutofit/></a:bodyPr><a:lstStyle/>' + paras.join("") + "</p:txBody></p:sp>";
  }

  function pptxRect(id, name, x, y, w, h, color) {
    return '<p:sp><p:nvSpPr><p:cNvPr id="' + id + '" name="' + xml(name) +
      '"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="' + x + '" y="' + y +
      '"/><a:ext cx="' + w + '" cy="' + h + '"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/>' +
      '</a:prstGeom><a:solidFill><a:srgbClr val="' + String(color).replace("#", "") +
      '"/></a:solidFill><a:ln><a:noFill/></a:ln></p:spPr><p:txBody><a:bodyPr/><a:lstStyle/>' +
      "<a:p/></p:txBody></p:sp>";
  }

  var PPTX_IMAGE_EXT = { png: "png", jpg: "jpg", jpeg: "jpg", gif: "gif" };

  var B64_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

  function base64Bytes(value) {
    var clean = String(value || "").replace(/[^A-Za-z0-9+/=]/g, "");
    var out = [];
    var buffer = 0;
    var bits = 0;
    for (var i = 0; i < clean.length; i += 1) {
      var ch = clean.charAt(i);
      if (ch === "=") { break; }
      var index = B64_ALPHABET.indexOf(ch);
      if (index < 0) { continue; }
      buffer = (buffer << 6) | index;
      bits += 6;
      if (bits >= 8) {
        bits -= 8;
        out.push((buffer >> bits) & 0xFF);
      }
    }
    return out.length ? new Uint8Array(out) : null;
  }

  function dataUrlMedia(src) {
    var match = /^data:image\/(png|jpe?g|gif);base64,([A-Za-z0-9+/=\s]+)$/i
      .exec(String(src || "").trim());
    if (!match) { return null; }
    var ext = PPTX_IMAGE_EXT[match[1].toLowerCase()];
    if (!ext) { return null; }
    var bytes = base64Bytes(match[2]);
    return bytes && bytes.length ? { bytes: bytes, ext: ext } : null;
  }

  function pptxMediaFor(block, mediaMap) {
    var src = String((block && block.src) || "");
    if (!src) { return null; }
    var direct = dataUrlMedia(src);
    if (direct) { return direct; }
    var supplied = mediaMap && Object.prototype.hasOwnProperty.call(mediaMap, src)
      ? mediaMap[src] : null;
    if (!supplied || !supplied.bytes) { return null; }
    var ext = PPTX_IMAGE_EXT[String(supplied.ext || "").toLowerCase()];
    if (!ext) { return null; }
    var bytes = supplied.bytes;
    if (!(bytes instanceof Uint8Array)) {
      try { bytes = new Uint8Array(bytes); } catch (ignored) { return null; }
    }
    return bytes.length ? { bytes: bytes, ext: ext } : null;
  }

  function pptxPicture(id, name, x, y, w, h, rid) {
    return '<p:pic><p:nvPicPr><p:cNvPr id="' + id + '" name="' + xml(name) +
      '"/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>' +
      '<p:blipFill><a:blip r:embed="' + xml(rid) +
      '"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>' +
      '<p:spPr><a:xfrm><a:off x="' + x + '" y="' + y + '"/><a:ext cx="' + w + '" cy="' + h +
      '"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>';
  }

  function pptxBlockParagraphs(block, style, fonts, warnings, embedded) {
    var type = String((block && block.type) || "paragraph").toLowerCase();
    var out = [];
    if (type === "heading") {
      out.push(pptxPara(plainInline(block.text), 20, true, style.fg, fonts.display, { spaceAfter: 400 }));
    } else if (type === "paragraph") {
      out.push(pptxPara(plainInline(block.text), 16, false, style.fg, fonts.body, { spaceAfter: 500 }));
    } else if (type === "list") {
      list(block.items).forEach(function (item) {
        out.push(pptxPara(plainInline(item), 16, false, style.fg, fonts.body,
          { bullet: true, spaceAfter: 300 }));
      });
    } else if (type === "quote") {
      out.push(pptxPara(plainInline(block.text), 16, false, style.muted, fonts.body,
        { italic: true, spaceAfter: 500 }));
    } else if (type === "code") {
      String(block.text || "").split("\n").slice(0, 12).forEach(function (line) {
        out.push(pptxPara(line || " ", 11, false, style.codeFg, fonts.mono, { spaceAfter: 100 }));
      });
    } else if (type === "callout" || type === "note") {
      out.push(pptxPara(plainInline(block.text), 15, false, style.accentInk, fonts.body,
        { italic: true, spaceAfter: 500 }));
    } else if (type === "table") {
      var head = list(block.head);
      if (head.length) {
        out.push(pptxPara(head.map(plainInline).join("  |  "), 12, true, style.fg, fonts.body,
          { spaceAfter: 200 }));
      }
      list(block.rows).forEach(function (row) {
        out.push(pptxPara(list(row).map(plainInline).join("  |  "), 12, false, style.fg,
          fonts.body, { spaceAfter: 160 }));
      });
    } else if (type === "image" || type === "video" || type === "animation" ||
               type === "figure" || type === "svg") {
      if (embedded) {
        /* The picture itself is on the slide; keep a written caption when the
         * block has one, and do not count it as missing media. */
        if (block.caption) {
          out.push(pptxPara(plainInline(block.caption), 11, false, style.muted,
            fonts.body, { italic: true, spaceAfter: 300 }));
        }
      } else {
        var label = block.title || block.alt || block.caption || type;
        out.push(pptxPara("[Figure: " + plainInline(label) + "]", 12, false, style.muted,
          fonts.body, { italic: true, spaceAfter: 400 }));
        if (warnings) { warnings.media += 1; }
      }
    } else if (type === "divider") {
      out.push(pptxPara(" ", 6, false, style.border, fonts.body, { spaceAfter: 100 }));
    } else if (block.text) {
      out.push(pptxPara(plainInline(block.text), 16, false, style.fg, fonts.body, { spaceAfter: 500 }));
    }
    return out;
  }

  function pptxSlideXml(slide, index, total, style, footer, media) {
    var fonts = pptxFont(style);
    var shapes = [
      pptxRect(2, "Background", 0, 0, PPTX_W, PPTX_H, style.bg),
      pptxRect(3, "Accent", 0, 0, PPTX_W, emu(0.1), style.accent)
    ];
    var isTitle = slide.kind === "title";
    var titleParas = [];
    if (slide.kicker) {
      titleParas.push(pptxPara(slide.kicker.toUpperCase(), 10, true, style.accentInk,
        fonts.mono, { spaceAfter: 300 }));
    }
    titleParas.push(pptxPara(slide.title, isTitle ? 34 : 26, true, style.fg, fonts.display,
      { spaceAfter: 200 }));
    if (isTitle) {
      shapes.push(pptxRect(4, "Mark", emu(0.6), emu(2.55), emu(0.7), emu(0.06), style.accent));
      shapes.push(pptxTextbox(5, "Title", emu(0.6), emu(1.55), emu(12.1), emu(0.95),
        titleParas, "b"));
      var sub = [];
      if (slide.subtitle) {
        sub.push(pptxPara(plainInline(slide.subtitle), 18, false, style.muted, fonts.body,
          { spaceAfter: 400 }));
      }
      if (slide.meta) {
        sub.push(pptxPara(plainInline(slide.meta), 11, false, style.muted, fonts.mono,
          { spaceAfter: 0 }));
      }
      if (sub.length) {
        shapes.push(pptxTextbox(6, "Subtitle", emu(0.6), emu(2.85), emu(12.1), emu(1.7), sub, "t"));
      }
    } else {
      shapes.push(pptxTextbox(5, "Title", emu(0.6), emu(0.55), emu(12.1), emu(0.95),
        titleParas, "t"));
      var body = [];
      var mediaWarnings = { media: 0 };
      var mediaAt = media ? Number(media.blockIndex) : -1;
      list(slide.blocks).forEach(function (block, blockIndex) {
        body = body.concat(pptxBlockParagraphs(
          block, style, fonts, mediaWarnings, blockIndex === mediaAt));
      });
      if (mediaWarnings.media) {
        slide._pptxMedia = (slide._pptxMedia || 0) + mediaWarnings.media;
      }
      if (body.length) {
        var bodyHeight = media ? emu(3.15) : emu(4.85);
        shapes.push(pptxTextbox(6, "Body", emu(0.6), emu(1.75), emu(12.1), bodyHeight, body, "t"));
      }
      if (media) {
        shapes.push(pptxPicture(8, "Figure", emu(3.67), emu(4.95), emu(6.0), emu(1.95), media.rid));
      }
    }
    shapes.push(pptxTextbox(7, "Footer", emu(0.6), emu(7.08), emu(12.1), emu(0.28),
      [pptxPara(String(footer || "") + "  ·  " + index + " / " + total, 9, false,
        style.muted, fonts.mono, { spaceAfter: 0 })]));
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
      '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" ' +
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" ' +
      'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">' +
      '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/>' +
      '</p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>' +
      '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>' +
      shapes.join("") + '</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>';
  }

  function pptxThemeXml(style) {
    var fonts = pptxFont(style);
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
      '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="PeerForge">' +
      '<a:themeElements><a:clrScheme name="PeerForge"><a:dk1><a:srgbClr val="' +
      style.fg.replace("#", "") + '"/></a:dk1><a:lt1><a:srgbClr val="' + style.bg.replace("#", "") +
      '"/></a:lt1><a:dk2><a:srgbClr val="' + style.coverBg.replace("#", "") +
      '"/></a:dk2><a:lt2><a:srgbClr val="' + style.surfaceAlt.replace("#", "") +
      '"/></a:lt2><a:accent1><a:srgbClr val="' + style.accent.replace("#", "") +
      '"/></a:accent1><a:accent2><a:srgbClr val="' + style.accentInk.replace("#", "") +
      '"/></a:accent2><a:accent3><a:srgbClr val="' + style.success.replace("#", "") +
      '"/></a:accent3><a:accent4><a:srgbClr val="' + style.warn.replace("#", "") +
      '"/></a:accent4><a:accent5><a:srgbClr val="' + style.danger.replace("#", "") +
      '"/></a:accent5><a:accent6><a:srgbClr val="' + style.muted.replace("#", "") +
      '"/></a:accent6><a:hlink><a:srgbClr val="' + style.accentInk.replace("#", "") +
      '"/></a:hlink><a:folHlink><a:srgbClr val="' + style.accent.replace("#", "") +
      '"/></a:folHlink></a:clrScheme><a:fontScheme name="PeerForge"><a:majorFont><a:latin typeface="' +
      xml(fonts.display) + '"/><a:ea typeface="' + xml(fonts.display) +
      '"/><a:cs typeface=""/></a:majorFont><a:minorFont><a:latin typeface="' + xml(fonts.body) +
      '"/><a:ea typeface="' + xml(fonts.body) + '"/><a:cs typeface=""/></a:minorFont></a:fontScheme>' +
      '<a:fmtScheme name="PeerForge"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/>' +
      '</a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill>' +
      '<a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst><a:lnStyleLst><a:ln w="9525">' +
      '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="9525"><a:solidFill>' +
      '<a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="9525"><a:solidFill>' +
      '<a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst><a:effectStyleLst>' +
      '<a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle>' +
      '<a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst><a:bgFillStyleLst>' +
      '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/>' +
      '</a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst>' +
      '</a:fmtScheme></a:themeElements><a:objectDefaults/><a:extraClrSchemeLst/></a:theme>';
  }

  function pptxMasterXml() {
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
      '<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" ' +
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" ' +
      'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:bg><p:bgPr>' +
      '<a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree>' +
      '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr>' +
      '<a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/>' +
      '</a:xfrm></p:grpSpPr></p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" ' +
      'accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" ' +
      'accent6="accent6" hlink="hlink" folHlink="folHlink"/><p:sldLayoutIdLst>' +
      '<p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst><p:txStyles>' +
      '<p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles></p:sldMaster>';
  }

  function pptxLayoutXml() {
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
      '<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" ' +
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" ' +
      'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1">' +
      '<p:cSld name="Blank"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/>' +
      '<p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>' +
      '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld>' +
      '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>';
  }

  function pptxPresentationXml(count) {
    var ids = "";
    for (var i = 0; i < count; i += 1) {
      ids += '<p:sldId id="' + (256 + i) + '" r:id="rId' + (i + 2) + '"/>';
    }
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
      '<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" ' +
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" ' +
      'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">' +
      '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>' +
      '<p:sldIdLst>' + ids + '</p:sldIdLst><p:sldSz cx="' + PPTX_W + '" cy="' + PPTX_H +
      '"/><p:notesSz cx="6858000" cy="9144000"/><p:defaultTextStyle/></p:presentation>';
  }

  function pptxRels(items) {
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
      '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
      items.map(function (item) {
        return '<Relationship Id="' + item[0] + '" Type="' + item[1] + '" Target="' + item[2] + '"/>';
      }).join("") + "</Relationships>";
  }

  function pptxContentTypes(count, mediaExts) {
    var slides = "";
    for (var i = 0; i < count; i += 1) {
      slides += '<Override PartName="/ppt/slides/slide' + (i + 1) +
        '.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>';
    }
    var images = "";
    var seen = {};
    list(mediaExts).forEach(function (ext) {
      var key = String(ext || "").toLowerCase();
      if (!key || seen[key] || !PPTX_IMAGE_EXT[key]) { return; }
      seen[key] = true;
      images += '<Default Extension="' + key + '" ContentType="image/' +
        (key === "jpg" ? "jpeg" : key) + '"/>';
    });
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
      '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">' +
      '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>' +
      '<Default Extension="xml" ContentType="application/xml"/>' +
      images +
      '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>' +
      '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>' +
      '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>' +
      '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>' +
      slides +
      '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>' +
      '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>' +
      "</Types>";
  }

  function pptxCoreXml(title) {
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
      '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" ' +
      'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" ' +
      'xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">' +
      "<dc:title>" + xml(title) + "</dc:title><dc:creator>PeerForge</dc:creator>" +
      "</cp:coreProperties>";
  }

  function pptxAppXml() {
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
      '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" ' +
      'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">' +
      "<Application>PeerForge</Application></Properties>";
  }

  function buildPptx(options, styleId) {
    var style = STYLES[styleId] || STYLES.generic;
    var built = buildSlides(options || {});
    var slides = built.slides;
    var warnings = built.warnings.slice();
    var mediaMap = options && options.media && typeof options.media === "object"
      ? options.media : {};
    var mediaFiles = [];
    var mediaPlans = {};
    slides.forEach(function (slide, index) {
      var chosen = null;
      list(slide.blocks).forEach(function (block, blockIndex) {
        if (chosen) { return; }
        if (String((block && block.type) || "").toLowerCase() !== "image") { return; }
        var found = pptxMediaFor(block, mediaMap);
        if (!found) { return; }
        var part = "ppt/media/image" + (mediaFiles.length + 1) + "." + found.ext;
        mediaFiles.push({ name: part, data: found.bytes, ext: found.ext });
        chosen = { blockIndex: blockIndex, part: part, ext: found.ext, rid: "rId2" };
      });
      if (chosen) { mediaPlans[index] = chosen; }
    });
    var files = [];
    files.push({ name: "[Content_Types].xml", data: pptxContentTypes(slides.length,
      mediaFiles.map(function (file) { return file.ext; })) });
    files.push({ name: "_rels/.rels", data: pptxRels([
      ["rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument", "ppt/presentation.xml"],
      ["rId2", "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties", "docProps/core.xml"],
      ["rId3", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties", "docProps/app.xml"]
    ]) });
    files.push({ name: "docProps/core.xml", data: pptxCoreXml(asText(options && options.title || "Final output")) });
    files.push({ name: "docProps/app.xml", data: pptxAppXml() });
    files.push({ name: "ppt/presentation.xml", data: pptxPresentationXml(slides.length) });
    var prels = [["rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster", "slideMasters/slideMaster1.xml"]];
    slides.forEach(function (_slide, index) {
      prels.push(["rId" + (index + 2), "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide",
        "slides/slide" + (index + 1) + ".xml"]);
    });
    prels.push(["rId" + (slides.length + 2), "http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme", "theme/theme1.xml"]);
    files.push({ name: "ppt/_rels/presentation.xml.rels", data: pptxRels(prels) });
    files.push({ name: "ppt/slideMasters/slideMaster1.xml", data: pptxMasterXml() });
    files.push({ name: "ppt/slideMasters/_rels/slideMaster1.xml.rels", data: pptxRels([
      ["rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout", "../slideLayouts/slideLayout1.xml"],
      ["rId2", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme", "../theme/theme1.xml"]
    ]) });
    files.push({ name: "ppt/slideLayouts/slideLayout1.xml", data: pptxLayoutXml() });
    files.push({ name: "ppt/slideLayouts/_rels/slideLayout1.xml.rels", data: pptxRels([
      ["rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster", "../slideMasters/slideMaster1.xml"]
    ]) });
    files.push({ name: "ppt/theme/theme1.xml", data: pptxThemeXml(style) });
    mediaFiles.forEach(function (file) { files.push(file); });
    var footer = asText(options && options.title || "Final output");
    slides.forEach(function (slide, index) {
      var plan = mediaPlans[index] || null;
      files.push({ name: "ppt/slides/slide" + (index + 1) + ".xml",
        data: pptxSlideXml(slide, index + 1, slides.length, style, footer, plan) });
      var rels = [["rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout", "../slideLayouts/slideLayout1.xml"]];
      if (plan) {
        rels.push(["rId2", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image",
          "../media/" + plan.part.split("/").pop()]);
      }
      files.push({ name: "ppt/slides/_rels/slide" + (index + 1) + ".xml.rels", data: pptxRels(rels) });
    });
    var named = 0;
    slides.forEach(function (slide) { named += Number(slide._pptxMedia) || 0; });
    if (named) {
      warnings.push((named === 1 ? "1 media item is" : named + " media items are") +
        " named but not embedded in the .pptx; use the PDF for media-rich slides.");
    }
    return { bytes: zipStore(files), warnings: warnings, slides: slides,
      embedded: mediaFiles.length };
  }

  /* ── the docked preview pane ───────────────────────────────────────────── */

  var PAGE_PX = {
    pdf: { width: 793.7, height: 1122.5 },
    poster: { width: 1587.4, height: 2245.0 },
    slide: { width: 1280, height: 720 }
  };

  var PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation";

  function downloadBlob(name, bytes, mime) {
    if (!global.document || !global.Blob || !global.URL) { return false; }
    var blob = new global.Blob([bytes], { type: mime || "application/octet-stream" });
    var url = global.URL.createObjectURL(blob);
    var link = global.document.createElement("a");
    link.href = url;
    link.download = name;
    global.document.body.appendChild(link);
    link.click();
    link.remove();
    global.setTimeout(function () { global.URL.revokeObjectURL(url); }, 1500);
    return true;
  }

  function downloadText(name, text, mime) {
    return downloadBlob(name, utf8(text), mime || "text/plain");
  }

  function el(tag, cls, text) {
    var node = global.document.createElement(tag);
    if (cls) { node.className = cls; }
    if (text !== undefined && text !== null) { node.textContent = String(text); }
    return node;
  }

  function groundingText(style) {
    if (style.grounding === "observed") {
      return style.label + " · observed community tokens — not an official Anthropic specification.";
    }
    if (style.grounding === "inferred") {
      return style.label + " · inferred from public surfaces — not an official vendor specification.";
    }
    return style.label + " · authored PeerForge baseline.";
  }

  function createPane(config) {
    var cfg = config || {};
    var host = cfg.host;
    if (!host || !global.document) { return null; }
    var doc = global.document;
    var body = cfg.body || host.querySelector(".pf-canvas-body") ||
      host.querySelector(".pf-final-body");
    if (!body) { return null; }
    var options = cfg.options && typeof cfg.options === "object" ? cfg.options : {};
    var state = {
      style: STYLES[cfg.initialStyle] ? cfg.initialStyle : "generic",
      format: FORMATS[cfg.initialFormat] ? cfg.initialFormat : "pdf",
      built: null,
      open: false,
      scale: 1,
      warnings: [],
      measuredFit: null,
      autoPrint: false
    };
    var stem = filenameStem(options.stem || options.title || "final-output");
    var returnTo = cfg.returnTo || null;

    var workarea = el("div", "pf-doc-workarea");
    var documentHost = el("div", "pf-doc-document");
    body.parentNode.insertBefore(workarea, body);
    documentHost.appendChild(body);
    workarea.appendChild(documentHost);

    var pane = el("aside", "pf-doc-pane");
    pane.hidden = true;
    pane.setAttribute("aria-label", "Preview and export");
    workarea.appendChild(pane);

    var head = el("div", "pf-doc-pane-head");
    var titleBox = el("div", "pf-doc-pane-title-box");
    titleBox.appendChild(el("p", "pf-doc-pane-kicker", "Preview & export"));
    titleBox.appendChild(el("h3", "pf-doc-pane-title", "Styled document"));
    head.appendChild(titleBox);
    var closeButton = el("button", "pf-doc-pane-close", "×");
    closeButton.type = "button";
    closeButton.setAttribute("aria-label", "Close preview");
    head.appendChild(closeButton);
    pane.appendChild(head);

    var styleTabs = el("div", "pf-doc-tabs");
    styleTabs.setAttribute("role", "tablist");
    styleTabs.setAttribute("aria-label", "Style");
    var styleButtons = {};
    STYLE_ORDER.forEach(function (id) {
      var style = STYLES[id];
      var button = el("button", "pf-doc-tab", style.label);
      button.type = "button";
      button.setAttribute("role", "tab");
      button.setAttribute("data-style", id);
      button.title = style.description;
      button.addEventListener("click", function () {
        state.style = id;
        state.autoPrint = false;
        render();
      });
      styleButtons[id] = button;
      styleTabs.appendChild(button);
    });
    styleTabs.addEventListener("keydown", function (event) {
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      if (!event.target || event.target.getAttribute("role") !== "tab") return;
      var index = STYLE_ORDER.indexOf(state.style);
      if (index < 0) index = 0;
      var next = -1;
      if (event.key === "ArrowRight" || event.key === "ArrowDown") {
        next = (index + 1) % STYLE_ORDER.length;
      } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
        next = (index - 1 + STYLE_ORDER.length) % STYLE_ORDER.length;
      } else if (event.key === "Home") {
        next = 0;
      } else if (event.key === "End") {
        next = STYLE_ORDER.length - 1;
      }
      if (next < 0) return;
      event.preventDefault();
      state.style = STYLE_ORDER[next];
      state.autoPrint = false;
      render();
      var target = styleButtons[state.style];
      if (target && target.focus) target.focus();
    });
    pane.appendChild(styleTabs);

    var formatTabs = el("div", "pf-doc-tabs is-format");
    formatTabs.setAttribute("role", "tablist");
    formatTabs.setAttribute("aria-label", "Format");
    var formatButtons = {};
    FORMAT_ORDER.forEach(function (id) {
      var format = FORMATS[id];
      var button = el("button", "pf-doc-tab", format.label);
      button.type = "button";
      button.setAttribute("role", "tab");
      button.setAttribute("data-format", id);
      button.title = format.detail;
      button.addEventListener("click", function () {
        state.format = id;
        state.autoPrint = false;
        render();
      });
      formatButtons[id] = button;
      formatTabs.appendChild(button);
    });
    formatTabs.addEventListener("keydown", function (event) {
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      if (!event.target || event.target.getAttribute("role") !== "tab") return;
      var index = FORMAT_ORDER.indexOf(state.format);
      if (index < 0) index = 0;
      var next = -1;
      if (event.key === "ArrowRight" || event.key === "ArrowDown") {
        next = (index + 1) % FORMAT_ORDER.length;
      } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
        next = (index - 1 + FORMAT_ORDER.length) % FORMAT_ORDER.length;
      } else if (event.key === "Home") {
        next = 0;
      } else if (event.key === "End") {
        next = FORMAT_ORDER.length - 1;
      }
      if (next < 0) return;
      event.preventDefault();
      state.format = FORMAT_ORDER[next];
      state.autoPrint = false;
      render();
      var target = formatButtons[state.format];
      if (target && target.focus) target.focus();
    });
    pane.appendChild(formatTabs);

    var grounding = el("p", "pf-doc-grounding", "");
    pane.appendChild(grounding);

    var frameWrap = el("div", "pf-doc-frame-wrap");
    var frameScale = el("div", "pf-doc-frame-scale");
    var frame = el("iframe", "pf-doc-frame");
    frame.setAttribute("sandbox", "allow-same-origin allow-modals");
    frame.setAttribute("title", "Styled document preview");
    frame.setAttribute("loading", "eager");
    frameScale.appendChild(frame);
    frameWrap.appendChild(frameScale);
    pane.appendChild(frameWrap);

    var status = el("p", "pf-doc-status", "");
    status.setAttribute("role", "status");
    pane.appendChild(status);

    var note = el("p", "pf-doc-pane-note",
      "The preview is the same HTML the print dialog receives. Pagination and page numbers appear in the printed PDF.");
    pane.appendChild(note);

    var foot = el("div", "pf-doc-pane-foot");
    var canPrint = cfg.print !== false;
    var printButton = el("button", "pf-doc-primary", "Print / Save as PDF");
    printButton.type = "button";
    printButton.setAttribute("data-role", "print");
    if (!canPrint) { printButton.hidden = true; }
    foot.appendChild(printButton);
    var pptxButton = el("button", "pf-doc-secondary", "Download .pptx");
    pptxButton.type = "button";
    pptxButton.setAttribute("data-role", "pptx");
    pptxButton.setAttribute("data-save-action", "true");
    foot.appendChild(pptxButton);
    var htmlButton = el("button", "pf-doc-secondary", "Download styled HTML");
    htmlButton.type = "button";
    htmlButton.setAttribute("data-role", "styled-html");
    htmlButton.setAttribute("data-save-action", "true");
    foot.appendChild(htmlButton);
    var fullButton = el("button", "pf-doc-secondary", "Open full preview");
    fullButton.type = "button";
    fullButton.setAttribute("data-role", "full-preview");
    foot.appendChild(fullButton);
    pane.appendChild(foot);

    function say(message, failed) {
      status.textContent = message || "";
      status.classList.toggle("is-error", Boolean(failed));
      if (typeof cfg.onStatus === "function") { cfg.onStatus(message, failed); }
    }

    function pagePx() {
      return PAGE_PX[state.format] || PAGE_PX.pdf;
    }

    function applyScale() {
      var page = pagePx();
      var available = Math.max(180, frameWrap.clientWidth - 24);
      var scale = Math.max(0.2, Math.min(1, available / page.width));
      state.scale = scale;
      frame.style.width = page.width + "px";
      frame.style.height = page.height + "px";
      frame.style.transform = "scale(" + scale + ")";
      frameScale.style.width = Math.round(page.width * scale) + "px";
      frameScale.style.height = Math.round(page.height * scale) + "px";
    }

    function fitPoster(doc) {
      var article = doc.querySelector(".doc-poster");
      if (!article) { return null; }
      var limit = pagePx().height + 2;
      function setFit(value) {
        article.style.setProperty("--poster-fit", String(value));
      }
      setFit(1);
      if (article.scrollHeight <= limit) { return 1; }
      var low = POSTER_FIT_FLOOR;
      var high = 1;
      var best = low;
      for (var step = 0; step < 9; step += 1) {
        var mid = (low + high) / 2;
        setFit(mid);
        if (article.scrollHeight <= limit) { best = mid; low = mid; }
        else { high = mid; }
      }
      setFit(best);
      return Math.round(best * 1000) / 1000;
    }

    function measure() {
      if (!frame.contentDocument) { return; }
      var extra = [];
      try {
        if (state.format === "poster") {
          var fit = fitPoster(frame.contentDocument);
          state.measuredFit = fit;
          if (fit != null && fit < 0.999) {
            extra.push("Fitted to one A2 sheet at " + Math.round(fit * 100) + "% scale.");
            if (fit <= POSTER_FIT_FLOOR + 1e-9) {
              extra.push("The poster is very dense at this length; the Document format is more readable.");
            }
          }
        } else if (state.format === "slide") {
          state.measuredFit = null;
          var slides = frame.contentDocument.querySelectorAll(".doc-slide");
          var overflow = 0;
          for (var i = 0; i < slides.length; i += 1) {
            if (slides[i].scrollHeight > slides[i].clientHeight + 6) { overflow += 1; }
          }
          if (overflow) {
            extra.push((overflow === 1 ? "1 slide has" : overflow + " slides have") +
              " content taller than the slide; shorten them or split the section.");
          }
        }
      } catch (ignored) { /* a sandbox that will not expose the document is not fatal */ }
      state.warnings = extra;
      updateStatus();
    }

    function updateStatus() {
      var built = state.built;
      if (!built) { return; }
      var style = STYLES[state.style];
      var format = FORMATS[state.format];
      var count = format.id === "slide" ? built.pageCount + " slide" + (built.pageCount === 1 ? "" : "s")
        : format.id === "poster" ? "one A2 sheet"
          : "~" + built.pageCount + " page" + (built.pageCount === 1 ? "" : "s");
      var message = style.label + " · " + format.label + " · " + count;
      var builtWarnings = (built.warnings || []).filter(function (warning) {
        if (state.format !== "poster" || state.measuredFit == null) { return true; }
        return !/^Poster content is long/.test(warning) &&
          !/very dense at this length/.test(warning);
      });
      var warnings = state.warnings.concat(builtWarnings);
      if (warnings.length) { message += " — " + warnings.join(" "); }
      say(message, warnings.length > 0);
    }

    function syncTabs() {
      STYLE_ORDER.forEach(function (id) {
        var on = id === state.style;
        styleButtons[id].classList.toggle("is-active", on);
        styleButtons[id].setAttribute("aria-selected", on ? "true" : "false");
        styleButtons[id].tabIndex = on ? 0 : -1;
      });
      FORMAT_ORDER.forEach(function (id) {
        var on = id === state.format;
        formatButtons[id].classList.toggle("is-active", on);
        formatButtons[id].setAttribute("aria-selected", on ? "true" : "false");
        formatButtons[id].tabIndex = on ? 0 : -1;
      });
      grounding.textContent = groundingText(STYLES[state.style]);
      pptxButton.hidden = state.format !== "slide";
    }

    function render() {
      syncTabs();
      state.built = buildDocument(options, state.style, state.format);
      state.warnings = [];
      state.measuredFit = null;
      applyScale();
      frame.srcdoc = state.built.html;
      updateStatus();
    }

    function printDoc() {
      if (!state.built) { return; }
      try {
        var win = frame.contentWindow;
        if (!win) { throw new Error("no preview window"); }
        say("Opening the print dialog…", false);
        win.focus();
        win.print();
        try {
          win.addEventListener("afterprint", function () {
            say("Print dialog closed. " + groundingText(STYLES[state.style]), false);
          }, { once: true });
        } catch (ignored) { /* older engines */ }
      } catch (ignored) {
        say("The print dialog could not open. Download the styled HTML and print it.", true);
      }
    }

    /* A host that supplies prepareSave/saveFile (the research final-output
     * dialog) routes these exports through its session save location; a host
     * without those hooks keeps the plain browser download. */
    function preparePaneSave() {
      if (typeof options.prepareSave !== "function") {
        return global.Promise.resolve(true);
      }
      return global.Promise.resolve(options.prepareSave()).then(function (target) {
        if (!target) {
          say("Save cancelled", false);
          return false;
        }
        return true;
      }).catch(function (error) {
        var detail = typeof error === "string" ? error : (error && error.message);
        say(detail || "Could not choose a save location", true);
        return false;
      });
    }

    function deliverFile(name, data, mime, warnings) {
      var message = "Saved " + name;
      if (warnings && warnings.length) { message += " — " + warnings.join(" "); }
      if (typeof options.saveFile === "function") {
        return global.Promise.resolve(options.saveFile(name, data, mime)).then(function (saved) {
          var text = saved && String(saved) !== name ? "Saved to " + saved : message;
          say(text, Boolean(warnings && warnings.length));
          return saved;
        }).catch(function (error) {
          if (error && error.cancelled) { say("Save cancelled", false); return null; }
          var detail = typeof error === "string" ? error : (error && error.message);
          say(detail || "Could not save the file", true);
          return null;
        });
      }
      var isBytes = Boolean(global.Uint8Array) && data instanceof global.Uint8Array;
      var ok = isBytes ? downloadBlob(name, data, mime) : downloadText(name, data, mime);
      if (ok) {
        say(message, Boolean(warnings && warnings.length));
      } else {
        say("This host cannot download a file.", true);
      }
      return null;
    }

    function downloadHtml() {
      preparePaneSave().then(function (ready) {
        if (!ready) { return; }
        var fit = state.format === "poster" ? state.measuredFit : null;
        if (fit != null) {
          state.built = buildDocument(options, state.style, state.format, fit);
        } else if (!state.built) {
          state.built = buildDocument(options, state.style, state.format);
        }
        var name = stem + "-" + state.style + "-" + state.format + ".html";
        deliverFile(name, state.built.html, "text/html");
      });
    }

    /* Images are embedded when their bytes are available without a network:
     * a data URL is decoded by buildPptx itself; a same-origin/CORS image is
     * fetched here, once, and passed as options.media. A fetch that fails
     * leaves the item named in the deck and in the warning. */
    function loadPptxMedia() {
      var media = {};
      var jobs = [];
      if (!global.fetch || !global.Promise) { return { then: function (cb) { return cb(media); } }; }
      normalizeBlocks(options).forEach(function (block) {
        if (String((block && block.type) || "").toLowerCase() !== "image") { return; }
        var src = String((block && block.src) || "");
        if (!src || media[src] || dataUrlMedia(src)) { return; }
        var safe = safeUrl(src);
        if (!safe) { return; }
        jobs.push(global.fetch(safe, { credentials: "same-origin" }).then(function (response) {
          if (!response || !response.ok) { return null; }
          var type = String(response.headers.get("content-type") || "")
            .split(";")[0].trim().toLowerCase();
          var ext = { "image/png": "png", "image/jpeg": "jpg", "image/jpg": "jpg",
            "image/gif": "gif" }[type];
          if (!ext) { return null; }
          return response.arrayBuffer().then(function (buffer) {
            media[src] = { bytes: new Uint8Array(buffer), ext: ext };
          });
        }).catch(function () { return null; }));
      });
      return global.Promise.all(jobs).then(function () { return media; });
    }

    function downloadPptx() {
      preparePaneSave().then(function (ready) {
        if (!ready) { return; }
        return loadPptxMedia().then(function (media) {
          var source = options;
          if (Object.keys(media).length) {
            source = {};
            Object.keys(options).forEach(function (key) { source[key] = options[key]; });
            source.media = media;
          }
          var result;
          try {
            result = buildPptx(source, state.style);
          } catch (err) {
            say("The .pptx could not be built: " + (err && err.message ? err.message : "unknown error"), true);
            return;
          }
          var name = stem + "-" + state.style + ".pptx";
          deliverFile(name, result.bytes, PPTX_MIME, result.warnings);
        });
      });
    }

    function openFull() {
      if (state.format === "poster" && state.measuredFit != null) {
        state.built = buildDocument(options, state.style, state.format, state.measuredFit);
      }
      if (!state.built || !global.URL || !global.Blob) { return; }
      try {
        var blob = new global.Blob([state.built.html], { type: "text/html;charset=utf-8" });
        var url = global.URL.createObjectURL(blob);
        var win = global.open(url, "_blank", "noopener");
        if (!win) {
          say("The full preview was blocked. Allow pop-ups for this page and try again.", true);
          return;
        }
        global.setTimeout(function () { global.URL.revokeObjectURL(url); }, 60000);
        say("Opened the full preview in a new tab.", false);
      } catch (ignored) {
        say("The full preview could not open.", true);
      }
    }

    function open(styleId, formatId, printNow) {
      if (STYLES[styleId]) { state.style = styleId; }
      if (FORMATS[formatId]) { state.format = formatId; }
      state.open = true;
      state.autoPrint = Boolean(printNow) && canPrint;
      pane.hidden = false;
      workarea.classList.add("is-open");
      render();
      global.setTimeout(function () {
        var active = pane.querySelector(".pf-doc-tab.is-active");
        if (active) { active.focus(); }
      }, 0);
    }

    function close() {
      if (!state.open) { return; }
      state.open = false;
      pane.hidden = true;
      workarea.classList.remove("is-open");
      if (returnTo && returnTo.focus) { try { returnTo.focus(); } catch (ignored) { /* gone */ } }
    }

    function toggle() {
      if (state.open) { close(); } else { open(); }
    }

    function onKey(event) {
      if (event.key === "Escape" && state.open) {
        event.preventDefault();
        event.stopPropagation();
        close();
      }
    }

    function onResize() {
      if (state.open) { applyScale(); }
    }

    function onFrameLoad() {
      measure();
      if (state.autoPrint) {
        state.autoPrint = false;
        global.setTimeout(function () { printDoc(); }, 80);
      }
    }

    closeButton.addEventListener("click", close);
    printButton.addEventListener("click", printDoc);
    pptxButton.addEventListener("click", downloadPptx);
    htmlButton.addEventListener("click", downloadHtml);
    fullButton.addEventListener("click", openFull);
    frame.addEventListener("load", onFrameLoad);
    host.addEventListener("keydown", onKey, true);
    global.addEventListener("resize", onResize);

    var controller = {
      open: open,
      close: close,
      toggle: toggle,
      isOpen: function () { return state.open; },
      current: function () { return { style: state.style, format: state.format }; },
      saveHtml: downloadHtml,
      savePptx: downloadPptx,
      print: printDoc,
      render: render,
      destroy: function () {
        host.removeEventListener("keydown", onKey, true);
        global.removeEventListener("resize", onResize);
        if (pane.parentNode) { pane.parentNode.removeChild(pane); }
      },
      _state: state
    };
    return controller;
  }

  /* ── export ────────────────────────────────────────────────────────────── */

  function tokens(styleId) {
    var style = STYLES[styleId] || STYLES.generic;
    var out = {};
    Object.keys(style).forEach(function (key) { out[key] = style[key]; });
    out.formats = FORMAT_ORDER.map(function (id) {
      var format = FORMATS[id];
      return { id: id, label: format.label, pageSize: format.pageSize, detail: format.detail };
    });
    return out;
  }

  function contrastValue(hex) {
    var value = String(hex || "").replace("#", "");
    if (value.length !== 6) { return 0; }
    var r = parseInt(value.slice(0, 2), 16) / 255;
    var g = parseInt(value.slice(2, 4), 16) / 255;
    var b = parseInt(value.slice(4, 6), 16) / 255;
    function channel(c) { return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); }
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
  }

  function contrastRatio(a, b) {
    var high = Math.max(contrastValue(a), contrastValue(b));
    var low = Math.min(contrastValue(a), contrastValue(b));
    return Math.round(((high + 0.05) / (low + 0.05)) * 100) / 100;
  }

  function contrastReport() {
    var report = {};
    STYLE_ORDER.forEach(function (id) {
      var s = STYLES[id];
      report[id] = {
        fg_on_bg: contrastRatio(s.fg, s.bg),
        muted_on_bg: contrastRatio(s.muted, s.bg),
        accent_ink_on_bg: contrastRatio(s.accentInk, s.bg),
        accent_ink_on_soft: contrastRatio(s.accentInk, s.accentSoft),
        cover_fg_on_cover: contrastRatio(s.coverFg, s.coverBg)
      };
    });
    return report;
  }

  var API = {
    STYLES: STYLES,
    FORMATS: FORMATS,
    styleOrder: STYLE_ORDER.slice(),
    formatOrder: FORMAT_ORDER.slice(),
    buildDocument: buildDocument,
    _cssFor: cssFor,
    buildSlides: buildSlides,
    buildPptx: buildPptx,
    createPane: createPane,
    markdownBlocks: markdownBlocks,
    normalizeChart: normalizeChart,
    normalizeStats: normalizeStats,
    normalizeTimeline: normalizeTimeline,
    chartSvg: chartSvg,
    chartTableHtml: chartTableHtml,
    CHART_TYPES: CHART_TYPES.slice(),
    languageLabel: languageLabel,
    renderBlocks: renderBlocks,
    normalizeBlocks: normalizeBlocks,
    inlineHtml: inlineHtml,
    escapeHtml: escapeHtml,
    safeUrl: safeUrl,
    sanitizeSvg: sanitizeSvg,
    downloadText: downloadText,
    downloadBlob: downloadBlob,
    tokens: tokens,
    contrast: contrastReport,
    groundingText: groundingText
  };
  global.PFDocStyle = API;
  if (typeof module === "object" && module && module.exports) { module.exports = API; }
}(typeof window !== "undefined" ? window : globalThis));
