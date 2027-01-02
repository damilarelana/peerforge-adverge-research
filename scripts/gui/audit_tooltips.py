#!/usr/bin/env python3
"""Tooltip gate for the PeerForge Adverge GUI (PART 315 §315.5, PART 323 §323.4).

A control is only usable if it says what it does *and* when to use it. This
gate enforces that on four layers:

  HTML layer   every <a>, <button>, <input>, <select> and <textarea> in a page
               carries a `title=` attribute, except hidden and file inputs that
               are opened by a labelled button.
  JS layer     every module that creates an interactive element must title it.
               The check is structural, not syntactic: a module that calls
               createElement for an interactive tag but never assigns `title`
               fails, because that is the module that will ship a mute button.
  grammar      a title must read `what — when`. The em dash is the cheapest
               machine-checkable form of the doctrine in §316.5.1: a title
               without it is almost always the label repeated, which tells the
               reader nothing they could not already see. Titles are capped at
               160 characters in markup, because a tooltip nobody finishes
               reading is a tooltip nobody reads.
  keyboard     `title` never fires on keyboard focus and cannot fire on touch,
               so the page must also ship the focus bubble (`tip.js`) and load
               it. A build that drops the script passes every other check and
               explains itself to a mouse only.

Usage
    python3 scripts/gui/audit_tooltips.py [assets_dir] [--json]
    default assets_dir: gui/frontend

Exit code 1 when anything is missing, so it works as a commit gate and as a
numbered step in the conformance run. Exit code 0 prints a one-line summary.

Deliberate exemptions, each with a reason:
  * `type="hidden"` and `type="file"` inputs — the visible control is the
    labelled button that opens them.
  * `<a>` whose sole child is an element that already carries the title, for
    the skip link (`href="#main"`), which is read by screen readers first.
  * templated attributes (`title="{{ ... }}"`, `title="${...}"`) count as
    titled, because the value is supplied at render time by a caller this
    static pass cannot see.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HTML_TAG = re.compile(r"<(?:a|button|input|select|textarea)\b[^>]*>", re.S)
# `data-i18n-title="nav.research.hint"` contains the substring `title="…"`.
# Require a real attribute boundary so an i18n key is never audited as a
# tooltip (the element still carries its literal English title for the gate).
TITLE_ATTR = re.compile(r'(?<![-\w])title="([^"]*)"')
JS_TITLE_STATEMENT = re.compile(r"\.title\s*=\s*([^;\n]{1,400});")
SEPARATOR = "\u2014"
BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)
LINE_COMMENT = re.compile(r"(?m)^\s*//.*$")
STRING_LITERAL = re.compile(r"""["'`]""")
MAX_TITLE = 160
FOCUS_BUBBLE = "tip.js"
NO_TIP_NEEDED = re.compile(r'type="(?:hidden|file)"')
SKIP_LINK = re.compile(r'class="[^"]*pf-skip[^"]*"')
JS_TAG = re.compile(r"""createElement\(\s*["'](a|button|input|select|textarea)["']""")
JS_TITLE = re.compile(r"""\.title\s*=|setAttribute\(\s*["']title["']""")
# Markup built inside a template literal or string is invisible to the HTML
# pass and to createElement: `innerHTML = '<button onclick="…">🔄</button>'` is
# a real control with no tooltip. Scan the markup directly.
MARKUP_TAG = re.compile(r"<(a|button|input|select|textarea)\b[^>]*>", re.S)


def audit_html(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    problems: list[str] = []
    for tag in HTML_TAG.findall(text):
        if "title=" in tag:
            continue
        if NO_TIP_NEEDED.search(tag) or SKIP_LINK.search(tag):
            continue
        problems.append(re.sub(r"\s+", " ", tag)[:120])
    for value in TITLE_ATTR.findall(text):
        if f" {SEPARATOR} " not in value:
            problems.append("title lacks 'what — when': " + value[:90])
        if len(value) > MAX_TITLE:
            problems.append("title longer than %d characters: %s…" % (MAX_TITLE, value[:60]))
    return problems


def audit_js(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    # Comments are prose, not markup: `<button>` inside a sentence is not a
    # control, and flagging it trains the author to stop writing the sentence.
    scannable = LINE_COMMENT.sub("", BLOCK_COMMENT.sub("", text))
    problems: list[str] = []
    created = sorted(set(JS_TAG.findall(text)))
    if created and not JS_TITLE.search(text):
        problems.append("creates <%s> but never assigns title" % ",".join(created))
    for match in MARKUP_TAG.finditer(scannable):
        element = match.group(0)
        if "title=" in element:
            continue
        if NO_TIP_NEEDED.search(element) or SKIP_LINK.search(element):
            continue
        problems.append("markup control without title: " +
                        re.sub(r"\s+", " ", element)[:100])
    for statement in JS_TITLE_STATEMENT.findall(text):
        # A statement that carries no string literal takes its value from a map
        # or a parameter. The value is checked where it is defined (the hint
        # tables are audited by the rail tests); a static pass cannot see it and
        # should not pretend the absence is a defect.
        if not STRING_LITERAL.search(statement):
            continue
        if SEPARATOR not in statement:
            problems.append("title statement lacks 'what — when': " +
                            re.sub(r"\s+", " ", statement)[:110])
    return problems


def audit_keyboard_path(root: Path) -> list[str]:
    """The focus bubble must exist and be loaded by the page."""
    problems: list[str] = []
    bubble = root / FOCUS_BUBBLE
    if not bubble.exists():
        problems.append("%s is missing: title is invisible to keyboard and touch" % FOCUS_BUBBLE)
        return problems
    loaded = False
    for page in sorted(root.glob("*.html")):
        if FOCUS_BUBBLE in page.read_text(encoding="utf-8"):
            loaded = True
            break
    if not loaded:
        problems.append("%s exists but no page loads it" % FOCUS_BUBBLE)
    return problems


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Tooltip gate (PART 315 §315.5)")
    parser.add_argument("assets", nargs="?", default="gui/frontend")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    root = Path(args.assets)
    if not root.is_dir():
        sys.exit("not a directory: %s" % root)

    pages = sorted(root.glob("*.html"))
    modules = sorted(root.glob("*.js"))
    failures: list[dict[str, object]] = []
    controls = 0

    for page in pages:
        problems = audit_html(page)
        controls += len(HTML_TAG.findall(page.read_text(encoding="utf-8")))
        if problems:
            failures.append({"file": str(page), "layer": "html", "problems": problems})

    for module in modules:
        problems = audit_js(module)
        if problems:
            failures.append({"file": str(module), "layer": "js", "problems": problems})

    keyboard = audit_keyboard_path(root)
    if keyboard:
        failures.append({"file": str(root / FOCUS_BUBBLE), "layer": "keyboard",
                         "problems": keyboard})

    total = sum(len(f["problems"]) for f in failures)  # type: ignore[arg-type]
    if args.json:
        print(json.dumps({
            "pages": len(pages),
            "modules": len(modules),
            "controls": controls,
            "untitled": total,
            "failures": failures,
        }, indent=2))
    else:
        for failure in failures:
            print("%s (%s)" % (failure["file"], failure["layer"]))
            for problem in failure["problems"]:  # type: ignore[union-attr]
                print("    " + problem)
        print("%d page(s), %d module(s), %d control(s), %d problem(s)"
              % (len(pages), len(modules), controls, total))
    return 1 if total else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
