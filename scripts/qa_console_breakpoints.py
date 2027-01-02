#!/usr/bin/env python3
"""Drive the live console at 375/768/1440 and fail on page-level overflow.

Optional QA (Playwright + Chromium), like qa_guide_breakpoints.py. Start the
console first, then point this at it:

    python3 -c 'from gui.backend.main import serve; serve(port=8601)' &
    python3 scripts/qa_console_breakpoints.py --base-url http://127.0.0.1:8601

It checks the document scrollWidth, not a CSS string: a table or composer that
grows past its pane is a real defect even when the rule that owns it looks
right.
"""
from __future__ import annotations

import argparse
import sys

DEFAULT_WIDTHS = (375, 768, 1440)
DEFAULT_PATHS = ("/research", "/runs", "/library", "/observatory", "/settings",
                 "/docs/user-guide/")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8601")
    parser.add_argument("--width", type=int, action="append", default=None)
    parser.add_argument("--path", action="append", default=None)
    args = parser.parse_args()
    widths = tuple(args.width or DEFAULT_WIDTHS)
    paths = tuple(args.path or DEFAULT_PATHS)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright is not installed; this QA tool is optional", file=sys.stderr)
        return 2
    failures = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        for width in widths:
            page.set_viewport_size({"width": width, "height": 900})
            for route in paths:
                page.goto(args.base_url.rstrip("/") + route, wait_until="networkidle")
                metrics = page.evaluate(
                    """() => {
                      const d = document.documentElement;
                      const offenders = [...document.querySelectorAll('body *')]
                        .map((el) => {
                          const r = el.getBoundingClientRect();
                          return {tag: el.tagName, cls: String(el.className || '').slice(0, 60),
                                  left: Math.round(r.left), right: Math.round(r.right)};
                        })
                        .filter((x) => x.right > innerWidth + 1 || x.left < -1)
                        .sort((a, b) => b.right - a.right)
                        .slice(0, 5);
                      return {scrollWidth: d.scrollWidth, innerWidth: innerWidth, offenders};
                    }"""
                )
                ok = metrics["scrollWidth"] <= metrics["innerWidth"] + 1
                print(f"{route} {width}px scrollWidth={metrics['scrollWidth']} "
                      f"inner={metrics['innerWidth']} {'PASS' if ok else 'FAIL'}")
                if not ok:
                    failures.append((route, width, metrics["offenders"]))
        browser.close()
    if failures:
        for route, width, offenders in failures:
            print(f"overflow: {route} at {width}px", file=sys.stderr)
            for row in offenders:
                print(f"  {row}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
