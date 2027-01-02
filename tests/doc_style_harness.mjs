#!/usr/bin/env node
/* The document-style engine's Node harness.
 *
 * It loads the shipped pf-doc-style.js (one copy per product), builds all
 * twelve style x format combinations, writes the HTML and one .pptx to an
 * output directory when one is given, and prints one JSON snapshot. The Python
 * test owns the assertions, so the expected values live in pytest, not here.
 *
 *   node tests/doc_style_harness.mjs <pf-doc-style.js> [out-dir]
 */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const HERE = dirname(fileURLToPath(import.meta.url));
const modulePath = resolve(process.argv[2] || join(HERE, "..", "gui", "frontend", "pf-doc-style.js"));
const outDir = process.argv[3] ? resolve(process.argv[3]) : "";
/* The module is a classic IIFE. A product whose client package is ESM would
 * make require() treat the same bytes as a module, so evaluate the shipped
 * source in a small global context instead: that is exactly how the product's
 * own <script> tag loads it. */
const sandbox = {
  console, setTimeout, clearTimeout, Date, JSON, Math, Object, Array, String,
  Number, Boolean, RegExp, Promise, isFinite, encodeURIComponent, decodeURIComponent,
  TextEncoder, Uint8Array, DataView, ArrayBuffer, Blob: globalThis.Blob,
  URL: globalThis.URL, global: null, module: { exports: {} }, exports: {}
};
sandbox.globalThis = sandbox;
sandbox.global = sandbox;
vm.createContext(sandbox);
vm.runInContext(readFileSync(modulePath, "utf8"), sandbox, { filename: modulePath });
const M = sandbox.PFDocStyle;
if (!M) { throw new Error("pf-doc-style.js did not publish PFDocStyle"); }

if (outDir) { mkdirSync(outDir, { recursive: true }); }

const longSection = [];
for (let i = 0; i < 18; i += 1) {
  longSection.push({ type: "paragraph",
    text: "Paragraph " + (i + 1) + " explains one part of the architecture and its measured consequence." });
}

const options = {
  title: "Building Local <script>alert(1)</script> Agents & \"Safety\"",
  subtitle: "A practical guide from zero to production",
  meta: "2026-12-10 · 12 outputs · local",
  blocks: [
    { type: "heading", level: 2, text: "Introduction" },
    { type: "paragraph",
      text: "This is **bold**, *italic*, `code`, a [link](https://example.com), a [bad link](javascript:alert(1)), and a citation [c1]." },
    { type: "list", items: ["Privacy: no data leaves your machine", "Cost: no per-token fees", "Control: full transparency"] },
    { type: "table", head: ["Style", "Grounding", "Source"],
      rows: [["Generic", "Authored", "baseline"], ["Claude", "Observed", "community tokens"]] },
    { type: "code", lang: "python",
      text: "from styles.presets import get_preset\npreset = get_preset(\"claude\")" },
    { type: "code", lang: "lean",
      text: "theorem add_zero (n : Nat) : n + 0 = n := by\n  simp",
      gloss: "Let n be a natural number. Then n plus zero is n." },
    { type: "card", title: "Math card",
      blocks: [{ type: "math", latex: "\\frac{1}{2} + \\frac{1}{3} = \\frac{5}{6}" }] },
    { type: "callout", tone: "warn", text: "The vendor styles are presets, not official specifications." },
    { type: "heading", level: 2, text: "Architecture" },
    { type: "paragraph", text: "FastAPI backend, Playwright renderer, Jinja2 templates, four style presets." },
    ...longSection,
    { type: "image", src: "javascript:alert(2)", alt: "unsafe image", caption: "must not become a src" },
    { type: "video", src: "https://example.com/x.mp4", title: "demo", poster: "https://example.com/p.png" },
    { type: "svg",
      svg: '<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"><script>alert(2)</script><rect width="10" height="10"/></svg>',
      title: "figure", caption: "sanitised" },
    { type: "heading", level: 2, text: "Limits" },
    { type: "paragraph", text: "The styles are approximations, not official vendor specifications." }
  ]
};

const combos = [];
for (const style of M.styleOrder) {
  for (const format of M.formatOrder) {
    const built = M.buildDocument(options, style, format);
    const css = M._cssFor(style, format);
    if (outDir) {
      writeFileSync(join(outDir, style + "-" + format + ".html"), built.html, "utf8");
      writeFileSync(join(outDir, style + "-" + format + ".css"), css, "utf8");
    }
    combos.push({
      cssLength: css.length,
      style, format,
      htmlLength: built.html.length,
      pageCount: built.pageCount,
      fit: built.fit,
      hasPosterFit: built.html.includes('class="doc-poster" style="--poster-fit:'),
      warnings: built.warnings,
      hasDoctype: built.html.startsWith("<!doctype html>"),
      hasPageRule: built.html.includes("@page"),
      hasRawScript: built.html.includes("<script>"),
      hasJavascriptUrl: built.html.includes("javascript:"),
      hasOnload: built.html.includes("onload="),
      hasStyleMeta: built.html.includes('name="pf-style"'),
      hasGroundingMeta: built.html.includes('name="pf-grounding"')
    });
  }
}

const slides = M.buildSlides(options);
const pptx = M.buildPptx(options, "claude");
const pptxPath = outDir ? join(outDir, "sample.pptx") : "";
if (pptxPath) { writeFileSync(pptxPath, Buffer.from(pptx.bytes)); }

/* A real (1x1) PNG as a data URL: the writer embeds it without a network. */
const PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9Zl1sAAAAASUVORK5CYII=";
const embedded = M.buildPptx({
  title: "Embedded figure",
  blocks: [
    { type: "heading", level: 2, text: "Figure" },
    { type: "image", src: "data:image/png;base64," + PNG, alt: "a dot", caption: "A measured dot" },
    { type: "paragraph", text: "After the figure." }
  ]
}, "generic");
const embeddedPath = outDir ? join(outDir, "embedded.pptx") : "";
if (embeddedPath) { writeFileSync(embeddedPath, Buffer.from(embedded.bytes)); }
const supplied = M.buildPptx({
  title: "Supplied figure",
  blocks: [
    { type: "heading", level: 2, text: "Figure" },
    { type: "image", src: "https://example.com/dot.png", alt: "a dot" }
  ],
  media: { "https://example.com/dot.png": {
    bytes: new Uint8Array(Buffer.from(PNG, "base64")), ext: "png" } }
}, "generic");
const suppliedPath = outDir ? join(outDir, "supplied.pptx") : "";
if (suppliedPath) { writeFileSync(suppliedPath, Buffer.from(supplied.bytes)); }

const shortPoster = M.buildDocument({ title: "Short", subtitle: "one paragraph",
  blocks: [{ type: "paragraph", text: "A single short paragraph." }] }, "generic", "poster");
const hugeBlocks = [];
for (let i = 0; i < 400; i += 1) {
  hugeBlocks.push({ type: "paragraph",
    text: "Paragraph " + (i + 1) + " repeats the same measured statement about the system." });
}
const hugePoster = M.buildDocument({ title: "Huge", blocks: hugeBlocks }, "generic", "poster");
const empty = M.buildDocument({ title: "", blocks: [] }, "generic", "pdf");
const tokens = M.tokens("claude");
const contrast = M.contrast();

const report = {
  styles: M.styleOrder,
  formats: M.formatOrder,
  combos,
  slides: {
    count: slides.slides.length,
    titles: slides.slides.map((slide) => slide.title),
    continued: slides.slides.some((slide) => /\(continued\)/.test(slide.title)),
    warnings: slides.warnings
  },
  empty: { pageCount: empty.pageCount, warnings: empty.warnings, hasDoctype: empty.html.startsWith("<!doctype html>") },
  shortPoster: { fit: shortPoster.fit, hasPosterFit: shortPoster.html.includes('class="doc-poster" style="--poster-fit:'),
    warnings: shortPoster.warnings },
  hugePoster: { fit: hugePoster.fit, hasPosterFit: hugePoster.html.includes('class="doc-poster" style="--poster-fit:'),
    warnings: hugePoster.warnings },
  tokens: { id: tokens.id, grounding: tokens.grounding, formatCount: tokens.formats.length },
  contrast,
  pptx: {
    path: pptxPath,
    bytes: pptx.bytes.length,
    magic: String.fromCharCode(pptx.bytes[0], pptx.bytes[1]),
    warnings: pptx.warnings
  },
  pptxEmbedded: {
    path: embeddedPath,
    bytes: embedded.bytes.length,
    embedded: embedded.embedded,
    warnings: embedded.warnings
  },
  pptxSupplied: {
    path: suppliedPath,
    bytes: supplied.bytes.length,
    embedded: supplied.embedded,
    warnings: supplied.warnings
  },
  safeUrl: {
    javascript: M.safeUrl("javascript:alert(1)"),
    dataHtml: M.safeUrl("data:text/html,<script>"),
    https: M.safeUrl("https://example.com/a.png"),
    relative: M.safeUrl("/media/a.png")
  },
  modulePath,
  outDir
};
process.stdout.write(JSON.stringify(report, null, 2) + "\n");
