#!/usr/bin/env python3
"""Drive the Save / Print / PDF menus and the docked preview in a real browser.

This is a QA tool, not part of the suite: it needs Playwright + Chromium. It
builds a throwaway page from the product's own canvas, style engine and CSS,
then exercises the surface a reader uses: the three menus, Preview, a style
switch, a format switch, a print call, the .pptx download and the styled-HTML
download. A product that ships the research modal instead of the shared canvas
has no page to drive here; its engine is covered by tests/test_doc_style.py.

    python3 scripts/qa_doc_style_pane.py
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CANVAS_CANDIDATES = (
    "gui/shared/pf-final-canvas.js",
    "gui/frontend/pf-final-canvas.js",
    "gui/assets/pf-final-canvas.js",
    "client/src/lib/pf-final-canvas.js",
)
STYLE_CANDIDATES = (
    "gui/shared/pf-doc-style.js",
    "gui/frontend/pf-doc-style.js",
    "gui/assets/pf-doc-style.js",
    "client/src/lib/pf-doc-style.js",
)


def _first(paths):
    return next((ROOT / row for row in paths if (ROOT / row).is_file()), None)


def main() -> int:
    canvas = _first(CANVAS_CANDIDATES)
    style = _first(STYLE_CANDIDATES)
    if style is None:
        print("FAIL: pf-doc-style.js is missing", file=sys.stderr)
        return 1
    canvas_css = canvas.with_suffix(".css") if canvas is not None else None
    style_css = style.with_suffix(".css")
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # pragma: no cover
        print("SKIP: Playwright is unavailable: %s" % exc)
        return 0

    if canvas is None:
        return _drive_pane_only(style, style_css)

    page_html = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<link rel="stylesheet" href="%s">
<link rel="stylesheet" href="%s">
</head><body>
<script src="%s"></script>
<script src="%s"></script>
<script>
var _png = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9Zl1sAAAAASUVORK5CYII=';
var _bin = atob(_png); var _bytes = new Uint8Array(_bin.length);
for (var _i = 0; _i < _bin.length; _i += 1) { _bytes[_i] = _bin.charCodeAt(_i); }
var blobPng = URL.createObjectURL(new Blob([_bytes], {type: 'image/png'}));
PFFinalCanvas.open({
  title: 'Pane QA',
  subtitle: 'A practical guide',
  meta: '2026-12-10',
  blocks: [
    {type:'heading', level:2, text:'Introduction'},
    {type:'paragraph', text:'A paragraph with a [link](https://example.com).'},
    {type:'list', items:['one','two','three']},
    {type:'table', head:['A','B'], rows:[['1','2'],['3','4']]},
    {type:'image', src:blobPng, alt:'a dot'},
    {type:'heading', level:2, text:'Architecture'},
    {type:'paragraph', text:'A second section.'}
  ].concat(Array.from({length: 80}, function (_, i) {
    return {type:'paragraph', text:'Paragraph ' + (i + 1) + ' adds measured detail to the long poster case.'};
  })),
  save: {formats:['md','html','json']}
});
</script></body></html>""" % (
        canvas_css.resolve().as_uri(), style_css.resolve().as_uri(),
        canvas.resolve().as_uri(), style.resolve().as_uri(),
    )
    tmp = Path(tempfile.mkdtemp(prefix="qa-doc-pane."))
    page_path = tmp / "pane.html"
    page_path.write_text(page_html, encoding="utf-8")
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(page_path.as_uri())
            page.wait_for_timeout(300)
            assert page.eval_on_selector_all(".pf-doc-menu-trigger", "els => els.length") == 3
            assert page.eval_on_selector_all("button.pf-doc-preview", "els => els.length") == 1
            page.click(".pf-doc-menu-trigger")
            assert page.eval_on_selector_all(
                ".pf-doc-menu-list:not([hidden]) .pf-doc-menu-item", "els => els.length") >= 3
            page.keyboard.press("Escape")
            page.click("button.pf-doc-preview")
            page.wait_for_timeout(600)
            assert page.eval_on_selector(".pf-doc-workarea", "e => e.classList.contains('is-open')")
            assert page.eval_on_selector(".pf-doc-pane", "e => !e.hidden")
            page.wait_for_function(
                "() => { const f = document.querySelector('.pf-doc-frame');"
                " return !!(f && f.contentDocument && f.contentDocument.querySelector('.doc-cover-title')); }"
            )
            assert page.eval_on_selector(
                ".pf-doc-frame", "e => e.contentDocument.querySelector('.doc-cover-title').textContent"
            ) == "Pane QA"
            page.click('.pf-doc-tab[data-style="claude"]')  # design preset; allowlisted
            page.wait_for_timeout(200)
            assert "doc-style-claude" in page.eval_on_selector(".pf-doc-frame", "e => e.contentDocument.body.className")  # design preset; allowlisted
            page.click('.pf-doc-tab[data-format="slide"]')
            page.wait_for_timeout(1200)
            assert page.eval_on_selector(
                ".pf-doc-frame", "e => e.contentDocument.querySelectorAll('.doc-slide').length") >= 2
            page.click('.pf-doc-tab[data-format="poster"]')
            page.wait_for_timeout(1600)
            measured = page.eval_on_selector(
                ".pf-doc-frame",
                "e => { const a = e.contentDocument.querySelector('.doc-poster');"
                " return {fit: a.style.getPropertyValue('--poster-fit'),"
                " height: a.scrollHeight, page: e.contentDocument.body.clientHeight}; }")
            assert 0 < float(measured["fit"]) < 1, measured
            assert measured["height"] <= measured["page"] + 2, measured
            status = page.eval_on_selector(".pf-doc-status", "e => e.textContent")
            assert "Fitted to one A2 sheet" in status, status
            page.keyboard.press("Escape")
            page.wait_for_timeout(150)
            assert page.eval_on_selector(".pf-doc-pane", "e => e.hidden") is True
            page.click("button.pf-doc-preview")
            page.wait_for_timeout(500)
            page.evaluate(
                "() => { const f = document.querySelector('.pf-doc-frame');"
                " f.contentWindow.print = () => { window.__printed = true; }; }"
            )
            page.click("[data-role='print']")
            page.wait_for_timeout(400)
            assert page.evaluate("window.__printed") is True
            page.click(".pf-doc-pane-close")
            page.wait_for_timeout(100)
            assert page.eval_on_selector(".pf-doc-pane", "e => e.hidden") is True
            page.click("button.pf-doc-preview")
            page.wait_for_timeout(500)
            page.click('.pf-doc-tab[data-format="slide"]')
            page.wait_for_timeout(1200)
            with page.expect_download() as pptx:
                page.click("[data-role='pptx']")
            assert pptx.value.suggested_filename.endswith(".pptx")
            import zipfile as _zipfile
            with _zipfile.ZipFile(pptx.value.path()) as deck:
                assert "ppt/media/image1.png" in deck.namelist(), "the .pptx did not embed the image"
            with page.expect_download() as html:
                page.click("[data-role='styled-html']")
            assert html.value.suggested_filename.endswith(".html")
            page.click(".pf-doc-pane-close")
            page.wait_for_timeout(100)
            assert page.eval_on_selector(".pf-doc-pane", "e => e.hidden") is True
            assert not errors, errors[:5]
            browser.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(json.dumps({"status": "pass", "canvas": str(canvas), "style": str(style)}, indent=2))
    return 0


def _drive_pane_only(style: Path, style_css: Path) -> int:
    """Drive the docked pane through ``PFDocStyle.createPane``.

    The research console hosts the pane from its own modal rather than the
    shared canvas. This branch still exercises the measured poster fit, the
    style/format tabs, print and the two downloads; the canvas-owned Save menu
    is covered where the canvas exists.
    """
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # pragma: no cover
        print("SKIP: Playwright is unavailable: %s" % exc)
        return 0
    page_html = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<link rel="stylesheet" href="%s">
</head><body>
<div id="host"><div class="pf-final-body"></div></div>
<script src="%s"></script>
<script>
var _png = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9Zl1sAAAAASUVORK5CYII=';
var _bin = atob(_png); var _bytes = new Uint8Array(_bin.length);
for (var _i = 0; _i < _bin.length; _i += 1) { _bytes[_i] = _bin.charCodeAt(_i); }
var blobPng = URL.createObjectURL(new Blob([_bytes], {type: 'image/png'}));
PFDocStyle.createPane({
  host: document.getElementById('host'),
  options: {
    title: 'Pane QA',
    subtitle: 'A practical guide',
    meta: '2026-12-10',
    blocks: [
      {type:'heading', level:2, text:'Introduction'},
      {type:'paragraph', text:'A paragraph with a [link](https://example.com).'},
      {type:'list', items:['one','two','three']},
      {type:'table', head:['A','B'], rows:[['1','2'],['3','4']]},
    {type:'image', src:blobPng, alt:'a dot'},
      {type:'heading', level:2, text:'Architecture'},
      {type:'paragraph', text:'A second section.'}
    ].concat(Array.from({length: 80}, function (_, i) {
      return {type:'paragraph', text:'Paragraph ' + (i + 1) + ' adds measured detail to the long poster case.'};
    }))
  },
  print: true
}).open();
</script></body></html>""" % (style_css.resolve().as_uri(), style.resolve().as_uri())
    tmp = Path(tempfile.mkdtemp(prefix="qa-doc-pane."))
    page_path = tmp / "pane.html"
    page_path.write_text(page_html, encoding="utf-8")
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(page_path.as_uri())
            page.wait_for_timeout(400)
            assert page.eval_on_selector(".pf-doc-pane", "e => !e.hidden")
            page.wait_for_function(
                "() => { const f = document.querySelector('.pf-doc-frame');"
                " return !!(f && f.contentDocument && f.contentDocument.querySelector('.doc-cover-title')); }"
            )
            page.click('.pf-doc-tab[data-style="claude"]')  # design preset; allowlisted
            page.wait_for_timeout(200)
            assert "doc-style-claude" in page.eval_on_selector(  # design preset; allowlisted
                ".pf-doc-frame", "e => e.contentDocument.body.className")
            page.click('.pf-doc-tab[data-format="poster"]')
            page.wait_for_timeout(1600)
            measured = page.eval_on_selector(
                ".pf-doc-frame",
                "e => { const a = e.contentDocument.querySelector('.doc-poster');"
                " return {fit: a.style.getPropertyValue('--poster-fit'),"
                " height: a.scrollHeight, page: e.contentDocument.body.clientHeight}; }")
            assert 0 < float(measured["fit"]) < 1, measured
            assert measured["height"] <= measured["page"] + 2, measured
            status = page.eval_on_selector(".pf-doc-status", "e => e.textContent")
            assert "Fitted to one A2 sheet" in status, status
            page.evaluate(
                "() => { const f = document.querySelector('.pf-doc-frame');"
                " f.contentWindow.print = () => { window.__printed = true; }; }"
            )
            page.click("[data-role='print']")
            page.wait_for_timeout(300)
            assert page.evaluate("window.__printed") is True
            page.click('.pf-doc-tab[data-format="slide"]')
            page.wait_for_timeout(1200)
            with page.expect_download() as pptx:
                page.click("[data-role='pptx']")
            assert pptx.value.suggested_filename.endswith(".pptx")
            import zipfile as _zipfile
            with _zipfile.ZipFile(pptx.value.path()) as deck:
                assert "ppt/media/image1.png" in deck.namelist(), "the .pptx did not embed the image"
            with page.expect_download() as html:
                page.click("[data-role='styled-html']")
            assert html.value.suggested_filename.endswith(".html")
            page.click(".pf-doc-pane-close")
            page.wait_for_timeout(100)
            assert page.eval_on_selector(".pf-doc-pane", "e => e.hidden") is True
            assert not errors, errors[:5]
            browser.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(json.dumps({"status": "pass", "canvas": None, "style": str(style)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
