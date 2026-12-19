#!/usr/bin/env python3
"""PART 380 — count agreement in the console copy.

The audit item was a sweep, not a style rule: every user-visible count in the
console rendered a literal ``(s)`` ("1 provider record(s) configured"), and a
plural marker beside a count of one is a copy defect an operator reads as
carelessness. The sweep replaced every one of them with a real singular/plural
choice; this module is the gate that keeps the marker from coming back.

Three things are checked, and each has a different failure mode:

  * the sources carry no count marker again — a static scan, because the next
    person to add "N file(s)" will not have read this file;
  * the helper decides 0/1/2 and the verbs (is/are, was/were) the way the
    sentences expect — it is loaded from the live ``i18n.js`` under node, so
    the test sees the rule the browser sees, not a reimplementation of it;
  * the rendered strings agree with their count — the hub's advice lines, the
    trace captions, the rail's section count and the vitals count label are
    rendered from live modules and asserted for one and for several.

The allowlist below is deliberately small and by pattern, not by file: the only
literal ``(s)`` that is not a count is the ``http(s)`` URL-scheme alternation
and the JavaScript parameter named ``s`` in a ``function (s)`` callback. Each
entry says why it is not a count, so a new occurrence cannot hide by joining a
crowded file.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
FRONTEND = ROOT / "gui/frontend"

#: literal -> why it is not a count marker. Each regex is removed from a line
#: before the line is judged; an occurrence not matched here fails the sweep.
ALLOW = [
    (r"http\(s\)",
     "the URL-scheme alternation 'http(s)' — link text, never a count"),
    (r"function \(s\)",
     "a JavaScript function parameter named s in a list callback"),
]

NODE_I18N = """
const fs = require("fs");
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
eval(fs.readFileSync(process.argv[1], "utf8"));
process.stdout.write(JSON.stringify(globalThis.PeerForgeI18n.STRINGS));
"""


def node(script: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["node", "-e", script, *args], capture_output=True, text=True)


@pytest.fixture(scope="module")
def strings() -> dict:
    proc = node(NODE_I18N, str(FRONTEND / "i18n.js"))
    assert proc.returncode == 0, proc.stderr[-800:]
    return json.loads(proc.stdout)


# ── 380.1 the marker does not come back ───────────────────────────────────


def _scan(paths):
    """[(line number, line)] of count markers that survive the allowlist."""
    found = []
    for path in paths:
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if "(s)" not in line and "(es)" not in line:
                continue
            rest = line
            for pattern, _reason in ALLOW:
                rest = re.sub(pattern, "", rest)
            if "(s)" in rest or "(es)" in rest:
                found.append((path.relative_to(ROOT).as_posix(), number, line.strip()))
    return found


def test_t380_01_no_count_marker_in_the_console_sources():
    paths = sorted(FRONTEND.glob("*.js")) + [FRONTEND / "index.html"]
    assert len(paths) >= 30, "the console source scan collapsed: %d files" % len(paths)
    markers = _scan(paths)
    assert not markers, (
        "a literal count marker is back; render it with plural(n, one, many) "
        "or add a justified allowlist entry in tests/test_part380_plural.py:\n"
        + "\n".join("  %s:%d  %s" % row for row in markers))


def test_t380_02_the_allowlist_is_only_non_count_uses():
    """The allowlist is a list of reasons, not a hole: each pattern must match
    at least one real line, or it is dead weight that could hide a count."""
    live = "\n".join(
        line for path in sorted(FRONTEND.glob("*.js"))
        for line in path.read_text(encoding="utf-8").splitlines()
        if "(s)" in line or "(es)" in line)
    unused = [pattern for pattern, _reason in ALLOW if not re.search(pattern, live)]
    assert not unused, "unused allowlist pattern(s): %s" % unused


# ── 380.2 the helper decides 0/1/2 and the verbs ─────────────────────────


def test_t380_03_the_helper_agrees_for_zero_one_and_two():
    script = """
const fs = require("fs");
const noop = function () {};
globalThis.window = globalThis;
globalThis.document = {documentElement: {getAttribute: function () { return null; },
  setAttribute: noop}, querySelectorAll: function () { return []; },
  addEventListener: noop, dispatchEvent: noop,
  createElement: function () { return {appendChild: noop, setAttribute: noop, style: {}}; }};
globalThis.localStorage = {getItem: function () { return null; }, setItem: noop};
eval(fs.readFileSync(process.argv[1], "utf8"));
const p = globalThis.PeerForgeI18n.plural;
process.stdout.write(JSON.stringify({
  zero: p(0, "file", "files"),
  one: p(1, "file", "files"),
  two: p(2, "file", "files"),
  oneIs: p(1, "is", "are"),
  twoAre: p(2, "is", "are"),
  oneWas: p(1, "was", "were"),
  zeroWere: p(0, "was", "were"),
  numericString: p("1", "document", "documents"),
  unknown: p(null, "check", "checks")
}));
"""
    proc = node(script, str(FRONTEND / "i18n.js"))
    assert proc.returncode == 0, proc.stderr[-800:]
    seen = json.loads(proc.stdout)
    assert seen["zero"] == "files"
    assert seen["one"] == "file"
    assert seen["two"] == "files"
    assert seen["oneIs"] == "is" and seen["twoAre"] == "are"
    assert seen["oneWas"] == "was" and seen["zeroWere"] == "were"
    assert seen["numericString"] == "document", "a numeric string must count"
    assert seen["unknown"] == "checks", "an unknown count is not a singular"


# ── 380.3 the catalogue carries both forms of a count label ──────────────


def test_t380_04_every_count_label_has_a_singular_and_a_plural(strings):
    pairs = sorted({key[:-4] for key in strings["en"] if key.endswith(".one")})
    assert pairs, "no count label carries a singular/plural pair"
    for base in pairs:
        for locale in ("en", "fr"):
            pair = (strings[locale].get(base + ".one"), strings[locale].get(base + ".many"))
            assert all(pair), "%s lacks a form in %s: %r" % (base, locale, pair)
            assert pair[0] != pair[1], "%s reads the same in both counts (%s)" % (base, locale)
    # Both count labels the sweep introduced stay in the catalogue.
    for base in ("rail.sections", "vitals.label.recorded_run_s"):
        assert base in pairs, base


# ── 380.4 the rendered sentences agree with their count ──────────────────


HUB_SCRIPT = """
const hub = require(process.argv[1]);
const cases = [
  ["observatory", {degraded_checks: 1}],
  ["observatory", {degraded_checks: 2}],
  ["runs", {approvals_waiting: 1}],
  ["runs", {approvals_waiting: 2}],
  ["library", {indexed_count: 1}],
  ["library", {indexed_count: 3}],
  ["settings", {settings_read: true, settings_leaf_count: 1}],
  ["settings", {settings_read: true, settings_leaf_count: 5}],
  ["runs", {active_run: {phase: "p", round: 1, agent_count: 1, exit_code: 0, at: 1}}],
  ["runs", {active_run: {phase: "p", round: 1, agent_count: 3, exit_code: 0, at: 1}}]
];
const out = cases.map(function (pair) {
  const action = hub.nextAction(pair[0], pair[1]) || {};
  return {destination: pair[0], headline: action.headline || "", detail: action.detail || ""};
});
process.stdout.write(JSON.stringify(out));
"""


def test_t380_05_the_hub_sentences_agree_with_their_count():
    proc = node(HUB_SCRIPT, str(FRONTEND / "hub.js"))
    assert proc.returncode == 0, proc.stderr[-800:]
    rows = json.loads(proc.stdout)
    by = {(row["destination"], row["headline"], row["detail"]): row for row in rows}
    text = "\n".join(row["headline"] + "\n" + row["detail"] for row in rows)
    assert "(s)" not in text and "(es)" not in text, text
    joined = text
    for singular, plural in [
        ("1 check is degraded", "2 checks are degraded"),
        ("1 action is waiting for your decision", "2 actions are waiting for your decision"),
        ("1 document available", "3 documents available"),
        ("1 setting is readable", "5 settings are readable"),
    ]:
        assert singular in joined, "missing singular: %s\n%s" % (singular, joined)
        assert plural in joined, "missing plural: %s\n%s" % (plural, joined)
    detail = "\n".join(row["detail"] for row in rows)
    assert "1 agent recorded for this run." in detail, detail
    assert "3 agents recorded for this run." in detail, detail
    assert by, "the hub returned no action"


TRACE_SCRIPT = """
const fs = require("fs");
const path = process.argv[1];
function makeNode(tag) {
  const node = {
    nodeType: 1, tagName: String(tag).toUpperCase(), className: "", title: "",
    childNodes: [], style: {}, dataset: {}, attributes: Object.create(null),
    appendChild: function (child) { this.childNodes.push(child); return child; },
    setAttribute: function (key, value) { this.attributes[key] = String(value); },
    getAttribute: function (key) { return this.attributes[key]; },
    removeAttribute: function (key) { delete this.attributes[key]; },
    get textContent() {
      if (this.childNodes.length) {
        return this.childNodes.map(function (c) { return c.textContent || ""; }).join("");
      }
      return this._text || "";
    },
    set textContent(value) { this.childNodes = []; this._text = String(value); }
  };
  return node;
}
global.document = {
  createElement: makeNode,
  createTextNode: function (text) { const n = makeNode("#text"); n.textContent = text; return n; },
  addEventListener: function () {}, querySelector: function () { return null; },
  querySelectorAll: function () { return []; }, getElementById: function () { return null; },
  body: makeNode("body"),
  documentElement: { getAttribute: function () { return "dark"; }, setAttribute: function () {} }
};
global.addEventListener = function () {};
const trace = require(require("path").join(path, "gui/frontend/trace-panel.js"));
function payload(events) {
  return {payload: {state: "measured", timeline: {events: events, span: "12s",
    buckets: [{count: events, peak: true}]}, adapters: []}};
}
function render(events) {
  const host = makeNode("div");
  trace.renderSpark(host, payload(events));
  const section = host.childNodes[0];
  const row = section.childNodes[1];
  const caption = section.childNodes[2];
  return {aria: row.attributes["aria-label"] || "", barTitle: row.childNodes[0].title,
          caption: caption.textContent, bucket: caption.childNodes[1].textContent};
}
process.stdout.write(JSON.stringify({one: render(1), many: render(5)}));
"""


def test_t380_06_the_trace_captions_agree_with_their_count():
    proc = node(TRACE_SCRIPT, str(ROOT))
    assert proc.returncode == 0, proc.stderr[-1000:]
    seen = json.loads(proc.stdout)
    assert "(s)" not in json.dumps(seen), seen
    assert seen["one"]["aria"] == "1 event over 12s", seen["one"]
    assert seen["many"]["aria"] == "5 events over 12s", seen["many"]
    assert seen["one"]["barTitle"] == "1 event — busiest bucket", seen["one"]
    assert seen["many"]["barTitle"] == "5 events — busiest bucket", seen["many"]
    assert seen["one"]["caption"] == "1 event · 12s1 bucket", seen["one"]
    assert seen["many"]["caption"] == "5 events · 12s1 bucket", seen["many"]
    assert seen["one"]["bucket"] == "1 bucket", seen["one"]
    assert seen["many"]["bucket"] == "1 bucket", seen["many"]


VITALS_SCRIPT = """
const fs = require("fs");
const path = process.argv[1];
const noop = function () {};
globalThis.window = globalThis;
function makeNode(tag) {
  return {
    nodeType: 1, tagName: String(tag).toUpperCase(), className: "",
    childNodes: [], style: {}, dataset: {}, attributes: Object.create(null),
    appendChild: function (child) { this.childNodes.push(child); return child; },
    setAttribute: function (key, value) { this.attributes[key] = String(value); },
    getAttribute: function (key) { return this.attributes[key]; },
    removeAttribute: function (key) { delete this.attributes[key]; },
    get textContent() {
      if (this.childNodes.length) {
        return this.childNodes.map(function (c) { return c.textContent || ""; }).join("");
      }
      return this._text || "";
    },
    set textContent(value) { this.childNodes = []; this._text = String(value); }
  };
}
globalThis.document = {
  documentElement: { getAttribute: function () { return null; }, setAttribute: noop },
  querySelectorAll: function () { return []; }, addEventListener: noop,
  createElement: makeNode
};
globalThis.localStorage = {getItem: function () { return null; }, setItem: noop};
globalThis.addEventListener = function () {};
eval(fs.readFileSync(require("path").join(path, "gui/frontend/i18n.js"), "utf8"));
eval(fs.readFileSync(require("path").join(path, "gui/frontend/vitals.js"), "utf8"));
function labelFor(runs) {
  const host = makeNode("div");
  const payload = {payload: {destinations: {runs: [
    {key: "recorded", label: "recorded run(s)", text: String(runs), tone: "ok",
     source: "/api/v3/runs/status", href: ""}
  ]}}};
  globalThis.PeerForgeVitals.render(host, globalThis.PeerForgeVitals.cellsFor(payload, "runs"), "runs");
  return host.childNodes[0].childNodes[0].childNodes[0].textContent;
}
process.stdout.write(JSON.stringify({one: labelFor(1), many: labelFor(4)}));
"""


def test_t380_07_the_vitals_count_label_agrees_with_its_value():
    proc = node(VITALS_SCRIPT, str(ROOT))
    assert proc.returncode == 0, proc.stderr[-1000:]
    seen = json.loads(proc.stdout)
    assert "(s)" not in json.dumps(seen), seen
    assert seen["one"] != seen["many"], seen
    # The module runs under the default English locale. These two literals were
    # French because the `en` block itself carried the French vitals labels;
    # R-01 corrected the dictionary, so the gate now pins the English forms.
    assert seen["one"] == "recorded run", seen
    assert seen["many"] == "recorded runs", seen


def test_t380_08_the_swept_sites_use_the_helper():
    """A static backstop to the live renders: every module the sweep touched
    must still route its count through plural(), so a revert to a literal is
    caught even where this file does not mount the surface."""
    modules = {path.name: path.read_text(encoding="utf-8")
               for path in sorted(FRONTEND.glob("*.js"))}
    required = [
        ("hub.js", 'plural(degraded, "check is", "checks are")'),
        ("hub.js", 'plural(indexed, "document available", "documents available")'),
        ("hub.js", 'plural(c.providers_roster, "harness is", "harnesses are")'),
        ("rail-tiers.js", "plural(sections,"),
        ("rail-tiers.js", 'tr("rail.sections.one", "section inside")'),
        ("rail-tiers.js", 'tr("rail.sections.many", "sections inside")'),
        ("shell.js", 'plural(facts.providers_roster, "harness enabled",'),
        ("trace-panel.js", 'plural(timeline.events, "event", "events")'),
        ("trace-panel.js", 'plural(heights.length, "bucket", "buckets")'),
        ("settings-page.js", 'plural(records.length, "provider record", "provider records")'),
        ("settings-page.js", 'plural(rows.advanced.length, "setting", "settings")'),
        ("sources-workspace.js", 'plural(urls.length, "link", "links")'),
        ("sources-workspace.js", 'plural(data.shelf_items || 0, "item", "items")'),
        ("matrix-editor.js", 'plural(off, "cell is", "cells are")'),
        ("vitals.js", "plural(Number(cell.value), one, many)"),
    ]
    missing = ["%s: %s" % (name, literal) for name, literal in required
               if literal not in modules.get(name, "")]
    assert not missing, "count sites no longer use the helper: %s" % missing
