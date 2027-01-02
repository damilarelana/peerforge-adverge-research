#!/usr/bin/env python3
"""PART 345 — the localisation pass, checked against the tables.

The tables are read by running `i18n.js` itself under node with a four-object
`window`/`document` shim, so the test sees the strings the browser sees rather
than a regex's idea of them.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
FRONTEND = ROOT / "gui/frontend"


def _modules():
    """Every module that can read the catalogue, discovered rather than listed.

    A fixed tuple is a gate with a hole in it: `vitals.js` asked the catalogue
    for `vitals.not_measured`, a key that does not exist, and this test could
    not see it because that file was not on the list — the strip rendered its
    English fallback in every locale and nothing failed. A module added
    tomorrow is covered without anyone remembering to add it here.
    """
    return sorted(p.name for p in FRONTEND.glob("*.js") if p.name != "i18n.js")

NODE_LOAD = """
const fs = require("fs");
const src = fs.readFileSync(process.argv[1], "utf8");
const noop = function () {};
globalThis.window = globalThis;
globalThis.document = {
  documentElement: { getAttribute: function () { return null; }, setAttribute: noop },
  querySelectorAll: function () { return []; },
  addEventListener: noop,
  dispatchEvent: noop,
  createElement: function () { return { appendChild: noop, setAttribute: noop, style: {} }; }
};
globalThis.localStorage = { getItem: function () { return null; }, setItem: noop };
eval(src);
process.stdout.write(JSON.stringify(globalThis.PeerForgeI18n.STRINGS));
"""


@pytest.fixture(scope="module")
def strings() -> dict:
    proc = subprocess.run(["node", "-e", NODE_LOAD, str(FRONTEND / "i18n.js")],
                          capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr[-800:]
    return json.loads(proc.stdout)


def test_t345_01_both_locales_carry_the_same_keys(strings):
    assert set(strings["en"]) == set(strings["fr"]), (
        "key sets differ: only en %s; only fr %s"
        % (sorted(set(strings["en"]) - set(strings["fr"])),
           sorted(set(strings["fr"]) - set(strings["en"]))))
    assert len(strings["en"]) >= 150, len(strings["en"])


def _steps() -> dict:
    """destination -> step ids, read from hub.js's own STEPS table."""
    body = (FRONTEND / "hub.js").read_text(encoding="utf-8")
    block = body[body.index("var STEPS = {"):body.index("function num(")]
    table, current = {}, None
    for line in block.splitlines():
        head = re.match(r"\s{4}([a-z]+): \[", line)
        if head:
            current = head.group(1)
            table[current] = []
            continue
        step = re.search(r'\{ id: "([a-z-]+)", label:', line)
        if step and current:
            table[current].append(step.group(1))
    return table


def test_t345_02_every_key_used_by_a_module_exists(strings):
    known = set(strings["en"])
    literal = re.compile(r"""(?:\btr|\bt)\(\s*["']([a-z][a-z0-9_.]*)["']""")
    used, missing = set(), []

    modules = _modules()
    assert len(modules) >= 30, "the module scan collapsed: %d" % len(modules)
    for name in modules:
        body = (FRONTEND / name).read_text(encoding="utf-8")
        for key in literal.findall(body):
            if key.endswith("."):
                continue  # a prefix: expanded below from the module's own table
            used.add(key)
            if key not in known:
                missing.append((name, key))

    destinations = ["research", "runs", "library", "observatory", "settings"]
    for destination in destinations:
        for suffix in ("title", "lede"):
            used.add("hub.%s.%s" % (destination, suffix))
    for destination, steps in _steps().items():
        for step in steps:
            used.add("hub.%s.step.%s" % (destination, step))
    for group in ("feeds", "agents", "knowledge", "learning", "quality", "platform"):
        used.add("rail.group.%s" % group)
    for destination in destinations:
        used.add("nav.%s" % destination)

    # The expansion has to have happened: these two keys exist only because the
    # computed families were expanded from the modules' own tables.
    for witness in ("hub.runs.step.converged", "nav.settings"):
        assert witness in used, "expansion missing: %s" % witness
    assert len(used) >= 55, "the key inventory collapsed: %d" % len(used)
    missing.extend((key, "not in either table") for key in sorted(used) if key not in known)
    assert not missing, "keys used but not defined: %s" % missing[:10]


def test_t345_03_index_html_keys_exist(strings):
    html = (FRONTEND / "index.html").read_text(encoding="utf-8")
    keys = re.findall(r'data-i18n(?:-title)?="([a-z][a-z0-9_.]*)"', html)
    assert keys, "index.html carries no i18n keys"
    missing = [k for k in keys if k not in strings["en"]]
    assert not missing, missing


def test_t345_04_unknown_key_returns_the_key():
    src = (FRONTEND / "i18n.js").read_text(encoding="utf-8")
    # t() answers with the key itself when neither table has it; each module's
    # tr() turns that into its own literal. Both halves are pinned here.
    assert "return key;" in src
    assert "if (Object.prototype.hasOwnProperty.call(STRINGS.en, key))" in src


def test_t345_05_the_boundary_is_stated_in_both_locales(strings):
    for locale in ("en", "fr"):
        hint = strings[locale]["locale.hint"]
        assert ("english" in hint.lower() or "anglais" in hint.lower()), hint


def test_t345_06_changed_modules_are_carried_complete():
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q",
                           "tests/test_part341_console_density.py"],
                          cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout[-800:]
