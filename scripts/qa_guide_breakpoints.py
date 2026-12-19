#!/usr/bin/env python3
"""Measure the shipped user guide at 375/768/1440 and fail on horizontal overflow.

This is an optional QA tool (Playwright + Chromium), like qa_native_print.py:
it drives the real HTML instead of asserting a CSS string. The guide is the
source of truth for the narrative; the Markdown/PDF editions are generated
from it.

    python3 scripts/qa_guide_breakpoints.py
    python3 scripts/qa_guide_breakpoints.py --width 375
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDE_DIR = ROOT / "docs" / "user-guide"
DEFAULT_WIDTHS = (375, 768, 1440)


def measure(page, path: Path, width: int) -> dict:
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(path.as_uri(), wait_until="load")
    page.wait_for_timeout(150)
    return page.evaluate(
        """() => {
          const doc = document.documentElement;
          const inner = window.innerWidth;
          const offenders = [...document.querySelectorAll('body *')]
            .map((el) => {
              const r = el.getBoundingClientRect();
              return {tag: el.tagName, cls: String(el.className || '').slice(0, 60),
                      right: Math.round(r.right), left: Math.round(r.left),
                      width: Math.round(r.width)};
            })
            .filter((x) => x.right > inner + 1 || x.left < -1)
            .sort((a, b) => Math.max(b.right - inner, -b.left) - Math.max(a.right - inner, -a.left))
            .slice(0, 8);
          return {scrollWidth: doc.scrollWidth, innerWidth: inner, offenders};
        }"""
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", type=int, action="append", default=None,
                        help="repeatable; defaults to 375, 768 and 1440")
    args = parser.parse_args()
    widths = tuple(args.width or DEFAULT_WIDTHS)
    guides = sorted(p for p in GUIDE_DIR.glob("index*.html") if p.name != "reference.html")
    if not guides:
        print("no guide HTML found", file=sys.stderr)
        return 2
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright is not installed; this QA tool is optional", file=sys.stderr)
        return 2
    failures = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        for guide in guides:
            for width in widths:
                result = measure(page, guide, width)
                ok = result["scrollWidth"] <= result["innerWidth"] + 1
                print(f"{guide.name} {width}px scrollWidth={result['scrollWidth']} "
                      f"inner={result['innerWidth']} {'PASS' if ok else 'FAIL'}")
                if not ok:
                    failures.append((guide.name, width, result["offenders"]))
        browser.close()
    if failures:
        for name, width, offenders in failures:
            print(f"overflow: {name} at {width}px", file=sys.stderr)
            for row in offenders:
                print(f"  {row}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
