#!/usr/bin/env python3
"""Render all twelve style x format combinations through the print pipeline.

This is a QA tool, not part of the suite: it needs Playwright + Chromium and
poppler-utils. It builds the same HTML the product prints, opens it in Chromium,
prints with ``prefer_css_page_size``, and checks the PDF's page size, page count
and extractable text. The output directory keeps every HTML and PDF so a human
can inspect a failure.

    python3 scripts/qa_doc_styles.py --out /tmp/qa-doc-styles
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CANDIDATES = (
    "gui/shared/pf-doc-style.js",
    "gui/frontend/pf-doc-style.js",
    "gui/assets/pf-doc-style.js",
    "client/src/lib/pf-doc-style.js",
)
MODULE = next((ROOT / row for row in CANDIDATES if (ROOT / row).is_file()), None)
HARNESS = ROOT / "tests" / "doc_style_harness.mjs"
EXPECTED = {
    "pdf": {"size": "594.96 x 841.92 pts (A4)", "minimum": 1},
    "poster": {"size": "1191.12 x 1684.08 pts (A2)", "minimum": 1},
    "slide": {"size": "960 x 540 pts", "minimum": 2},
}


def _fail(message: str) -> int:
    print("FAIL: " + message, file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="", help="directory for the HTML/PDF evidence")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args(argv)
    node = shutil.which("node")
    if not node:
        return _fail("node is required")
    if MODULE is None or not HARNESS.is_file():
        return _fail("the shipped pf-doc-style.js or its harness is missing")
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # pragma: no cover - a host without Playwright
        return _fail("Playwright is required: %s" % exc)
    if not shutil.which("pdfinfo") or not shutil.which("pdftotext"):
        return _fail("pdfinfo and pdftotext (poppler-utils) are required")

    out = Path(args.out).expanduser() if args.out else Path(
        subprocess.check_output(["mktemp", "-d", "/tmp/qa-doc-styles.XXXXXX"], text=True).strip())
    out.mkdir(parents=True, exist_ok=True)
    built = subprocess.run(
        [node, str(HARNESS), str(MODULE), str(out)],
        capture_output=True, text=True, timeout=120, check=False,
    )
    if built.returncode != 0:
        return _fail("the Node harness failed: " + built.stderr)
    report = json.loads(built.stdout)
    rows = []
    failures = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        for combo in report["combos"]:
            name = combo["style"] + "-" + combo["format"]
            html = out / (name + ".html")
            pdf = out / (name + ".pdf")
            page.goto(html.as_uri())
            page.emulate_media(media="print")
            page.pdf(path=str(pdf), prefer_css_page_size=True, print_background=True)
            info = subprocess.check_output(["pdfinfo", str(pdf)], text=True)
            text = subprocess.check_output(["pdftotext", str(pdf), "-"], text=True)
            pages = 0
            size = ""
            for line in info.splitlines():
                if line.startswith("Pages:"):
                    pages = int(line.split()[1])
                if line.startswith("Page size:"):
                    size = line.split(":", 1)[1].strip()
            expected = EXPECTED[combo["format"]]
            row = {
                "name": name, "pages": pages, "size": size,
                "bytes": pdf.stat().st_size, "text_chars": len(text),
                "has_title": "Building Local" in text,
                "expected_minimum": expected["minimum"],
            }
            rows.append(row)
            if not row["has_title"]:
                failures.append(name + ": the title is missing from the PDF text")
            if row["pages"] < expected["minimum"]:
                failures.append(name + ": %d pages, expected at least %d" % (
                    row["pages"], expected["minimum"]))
            if expected["size"] not in size:
                failures.append(name + ": page size %r, expected %r" % (size, expected["size"]))
            if combo["format"] == "slide" and row["pages"] != report["slides"]["count"]:
                failures.append(name + ": %d slide pages, expected %d" % (
                    row["pages"], report["slides"]["count"]))
            if combo["format"] == "poster":
                row["poster_fit"] = combo.get("fit")
                if row["pages"] > 1:
                    failures.append(name + ": poster spilled to %d pages; the fit must keep "
                                    "one A2 sheet" % row["pages"])
        browser.close()
    summary = {"out": str(out), "rows": rows, "failures": failures}
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        for row in rows:
            print("%-16s %2d pages  %-28s %7d B  %5d chars  %s" % (
                row["name"], row["pages"], row["size"], row["bytes"],
                row["text_chars"], "title ok" if row["has_title"] else "TITLE MISSING"))
        print("evidence: " + str(out))
    if failures:
        for failure in failures:
            print("FAIL: " + failure, file=sys.stderr)
        return 1
    print("PASS: 12/12 combinations rendered with the expected geometry")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
