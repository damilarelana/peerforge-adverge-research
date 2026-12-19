#!/usr/bin/env python3
"""Runtime type/control census (one file, shared by the five harnesses).

Fails when a visible leaf computes below the floor, when a route has anything
other than exactly one `h1`, or when a *boxed* form control is shorter than the
control floor. Inline text-link buttons are exempt from the height rule (the
contract gives them a hit area instead), and checkbox/radio/hidden inputs and
range sliders are excluded because their box is not a text field; a
screen-reader-only leaf is not a truncation. The JSON output records the
selector and the two control classes separately, so a later pass can re-measure
without re-deriving the rule.

    python3 scripts/qa/typography_census.py --base http://127.0.0.1:9184 \
        --routes /home,/workflow,/settings --min-font 9 --min-control 24 --exact-h1 1

Exit 0 when every route passes; 1 otherwise. Requires Playwright + Chromium.
"""
from __future__ import annotations

import argparse
import json
import sys

JS = r"""
() => {
  const vis = el => { const s = getComputedStyle(el); const r = el.getBoundingClientRect();
    return s.visibility !== 'hidden' && s.display !== 'none' && r.width > 0 && r.height > 0; };
  const leaves = [...document.querySelectorAll('body *')]
    .filter(el => vis(el) && el.children.length === 0 && (el.textContent || '').trim());
  const sizes = leaves.map(el => parseFloat(getComputedStyle(el).fontSize));
  const small = leaves.filter(el => parseFloat(getComputedStyle(el).fontSize) < MIN_FONT)
    .map(el => ({tag: el.tagName, cls: (el.className || '').toString().slice(0, 60),
                 text: (el.textContent || '').trim().slice(0, 80),
                 size: getComputedStyle(el).fontSize}));
  const ancestorTitle = el => {
    let node = el;
    for (let i = 0; i < 4 && node; i += 1, node = node.parentElement) {
      const title = node.getAttribute && node.getAttribute('title');
      if (title) return title;
    }
    return '';
  };
  const clipped = leaves.filter(el => el.scrollWidth > el.clientWidth + 1)
    .map(el => ({tag: el.tagName, cls: (el.className || '').toString().slice(0, 60),
                 text: (el.textContent || '').trim().slice(0, 80),
                 title: el.getAttribute('title') || '',
                 parent_title: ancestorTitle(el),
                 glyph: /glyph/i.test(String(el.className || '')) ||
                        /visually-hidden|sr-only/i.test(String(el.className || '')) ||
                        (el.getBoundingClientRect().width <= 2) ||
                        (el.textContent || '').trim().length <= 2,
                 scroll: el.scrollWidth, client: el.clientWidth}));
  const all = [...document.querySelectorAll('input,select,textarea,button')].filter(vis);
  const textControls = all.filter(el => !(el.tagName === 'INPUT' &&
      ['checkbox', 'radio', 'hidden', 'file', 'color', 'range'].includes(el.type)));
  const boxed = textControls.filter(el => { const s = getComputedStyle(el);
    return parseFloat(s.borderTopWidth) > 0 || s.backgroundColor !== 'rgba(0, 0, 0, 0)'; });
  const short = boxed.filter(el => el.getBoundingClientRect().height < MIN_CONTROL)
    .map(el => ({tag: el.tagName, cls: (el.className || '').toString().slice(0, 60),
                 text: (el.innerText || el.value || '').trim().slice(0, 60),
                 height: Math.round(el.getBoundingClientRect().height)}));
  const h1 = [...document.querySelectorAll('h1')].filter(vis)
    .map(el => (el.textContent || '').trim());
  const selects = [...document.querySelectorAll('select')].filter(vis)
    .map(el => ({name: el.name || el.id || null, value: el.value,
                 text: (el.options[el.selectedIndex] || {}).text || '',
                 options: [...el.options].slice(0, 12)
                   .map(o => ({value: o.value, text: o.text}))}));
  const raw = document.body.innerText;
  return {distinct_sizes: [...new Set(sizes)].sort((a, b) => a - b),
          small, clipped, controls: textControls.length, boxed_controls: boxed.length,
          short, h1, selects, raw: raw.slice(0, 6000)};
}
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", required=True)
    ap.add_argument("--routes", required=True, help="comma list")
    ap.add_argument("--min-font", type=float, default=9)
    ap.add_argument("--min-control", type=float, default=24)
    ap.add_argument("--exact-h1", type=int, default=1)
    ap.add_argument("--legacy", default="", help="comma list of ids that must not render")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright is not installed; install it or skip the runtime census", file=sys.stderr)
        return 2

    legacy = [t for t in args.legacy.split(",") if t]
    report, failures = {}, []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        script = JS.replace("MIN_FONT", repr(args.min_font)).replace("MIN_CONTROL", repr(args.min_control))
        for route in [r for r in args.routes.split(",") if r]:
            page.goto(args.base.rstrip("/") + route, wait_until="networkidle", timeout=30000)
            data = page.evaluate(script)
            visible_legacy = [t for t in legacy if t in data.pop("raw", "")]
            data["legacy_visible"] = visible_legacy
            report[route] = data
            if data["small"]:
                failures.append("%s: %d visible leaf/leaves below %spx" % (route, len(data["small"]), args.min_font))
            if len(data["h1"]) != args.exact_h1:
                failures.append("%s: %d h1 (expected %d)" % (route, len(data["h1"]), args.exact_h1))
            if data["short"]:
                failures.append("%s: %d boxed control(s) below %spx" % (route, len(data["short"]), args.min_control))
            unrecoverable = [c for c in data["clipped"]
                             if not c.get("glyph")
                             and not c.get("title") and not c.get("parent_title")]
            if unrecoverable:
                failures.append("%s: %d clipped leaf/leaves with no title to read them whole" %
                                (route, len(unrecoverable)))
            if visible_legacy:
                failures.append("%s: legacy ids visible: %s" % (route, visible_legacy))
        browser.close()

    if args.json:
        print(json.dumps({"ok": not failures, "failures": failures, "routes": report}, indent=1))
    else:
        for route, data in report.items():
            clipped_unrecoverable = [c for c in data["clipped"]
                                     if not c.get("glyph")
                                     and not c.get("title") and not c.get("parent_title")]
            print("%-24s h1=%d small=%d boxed_short=%d/%d clipped=%d unrecoverable=%d" % (
                route, len(data["h1"]), len(data["small"]), len(data["short"]),
                data["boxed_controls"], len(data["clipped"]), len(clipped_unrecoverable)))
        if failures:
            print("\nFAIL")
            for item in failures:
                print("  - " + item)
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
