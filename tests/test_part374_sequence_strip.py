#!/usr/bin/env python3
"""PART 374 (plan §6.6.1): the Swarm · Sequential sequence strip.

The strip is the only place the GUI and the CLI share one contract: an ordered
sequence of harnesses, refused with the same `E_SEQ_*` codes, and a chain whose
steps are never edited while it runs. These tests keep the strip a real control
rather than a decoration:

* the static checks pin the contract a route test cannot reach — the strip is
  only shown for `swarm_sequential`, it is a `role=list`, the summary is
  `n of N` from the active pool, health has a text badge (and `unknown` is never
  green), remove/reorder/renumber exist, submit sends `sequence` and never
  `agents`, and the running/completed/apply surface reads the run facts;
* the node harness runs the module against a DOM and fake routes: it adds from
  the pool, refuses a duplicate, disables submit under two, starts a chain,
  shows per-step state, stops it, shows the terminal facts and applies;
* the locale-parity check keeps every `research.ask.sequence*` key in every
  locale that carries `research.ask.agents` — the gate §6.6.1 names.

The mode-option block is re-checked here too: PART 365's harness builds the same
options, and an edit that broke `row.label` / `option.value = row.id` there would
break the strip's siblings silently.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
FRONTEND = CHECKOUT / "development" / "code" / "gui" / "frontend"
COMPOSER = FRONTEND / "ask-composer.js"
INDEX = FRONTEND / "index.html"
I18N = FRONTEND / "i18n.js"

STRIP_START = "PART 374 (plan §6.6.1): the swarm-sequential sequence strip"
STRIP_END = "/* A run's session file is written by the child"


def _composer() -> str:
    return COMPOSER.read_text(encoding="utf-8")


def _strip() -> str:
    source = _composer()
    assert STRIP_START in source, "the sequence strip block is gone"
    return source.split(STRIP_START, 1)[1].split(STRIP_END, 1)[0]


def _index() -> str:
    return INDEX.read_text(encoding="utf-8")


def _i18n_source() -> str:
    return I18N.read_text(encoding="utf-8")


def _locale_block(locale: str) -> str:
    source = _i18n_source()
    marker = "    %s: {" % locale
    assert marker in source, locale
    block = source.split(marker, 1)[1]
    # The next locale's marker (or the table's close) ends this one.
    for other in ("en", "fr"):
        if other == locale:
            continue
        stop = "\n    %s: {" % other
        if stop in block:
            block = block.split(stop, 1)[0]
    return block


def _sequence_keys_in_i18n() -> dict:
    block = _locale_block("en")
    return {
        key: value
        for key, value in re.findall(r'"(research\.ask\.sequence[a-z0-9_.]*)"\s*:\s*"([^"]*)"', block)
    }


# ── static contract ───────────────────────────────────────────────────────────


def test_the_strip_is_inside_the_composer_and_only_for_swarm_sequential():
    html = _index()
    form = html.split('data-role="ask"', 1)[1].split("</form>", 1)[0]
    assert 'data-role="ask-sequence"' in form, "the strip is not inside the composer"
    assert form.index('name="agents"') < form.index('data-role="ask-sequence"'), (
        "the strip must follow the input it reinterprets")
    assert 'data-role="ask-sequence"' in form
    host = form.split('data-role="ask-sequence"', 1)[1].split(">", 1)[0]
    assert "hidden" in host, "the strip must start hidden for other modes"
    strip = _strip()
    assert 'var SEQUENCE_MODE = "swarm_sequential";' in strip
    assert "function isSequenceMode(form)" in strip
    assert "host.hidden = !active;" in strip
    # No rail, no panel: the strip is a child of the existing form only.
    assert "pf-panel" not in strip and "createElement(\"section\")" not in strip


def test_the_chips_are_an_ordered_accessible_list():
    html = _index()
    strip = _strip()
    assert 'role="list"' in html
    assert 'aria-label="Selected harnesses in order"' in html
    assert 'aria-live="polite"' in html
    assert 'aria-describedby="pf-ask-sequence-status pf-ask-sequence-error"' in html
    assert 'setAttribute("role", "listitem")' in strip
    assert "research.ask.sequence.chip_label" in strip
    assert 'list.setAttribute("aria-label", ts("research.ask.sequence.list"));' in strip
    assert 'setAttribute("data-role", "ask-sequence-chip")' in strip
    assert 'chip.setAttribute("data-step", String(step));' in strip
    # Ordered and numbered from the list position, so move renumbers.
    assert "seq.selected.forEach(function (harness, index) {" in strip
    assert "var step = index + 1;" in strip
    assert 'ts("research.ask.sequence.step_label", { step: step })' in strip


def test_health_badges_are_text_and_unknown_is_never_green():
    strip = _strip()
    block = strip.split("function sequenceHealthClass(health) {", 1)[1].split("\n  }", 1)[0]
    assert '"healthy"' in block and '"pf-badge pf-badge-ok"' in block
    assert '"unhealthy"' in block and '"pf-badge pf-badge-alert"' in block
    # The only fall-through is unknown, and it is muted — never the ok class.
    assert block.rstrip().endswith('return "pf-badge pf-badge-muted";')
    assert block.count("pf-badge-ok") == 1
    # A failed health read replaces every badge with unknown, never green.
    health = strip.split("function sequenceHealthRead(form) {", 1)[1].split(
        "function sequenceRefresh(form) {", 1)[0]
    assert 'ts("research.ask.sequence.unavailable")' in health
    assert 'health: "unknown", reason: ""' in health
    assert '"healthy"' not in health.split(".catch(", 1)[1]
    assert 'sequenceHealthClass(health)' in strip


def test_the_summary_counts_the_active_pool_not_a_stale_roster():
    strip = _strip()
    assert 'ts("research.ask.sequence.summary"' in strip
    assert "{ selected: seq.selected.length, pool: seq.pool.length }" in strip
    # The pool is the existing membership surface; no new route is invented.
    assert '"/agents/matrix"' in strip
    assert '"/agents/health/axes"' in strip
    assert '"/agents/status"' in strip
    assert "schedulable" in strip
    assert 'not from a new endpoint' in strip or "no new endpoint" in strip or "matrix" in strip
    # A failed pool read is stated, and the stale list is not rendered.
    assert 'ts("research.ask.sequence.pool_unavailable", { detail: sequencePoolDetail() })' in strip
    assert "function sequencePoolDetail()" in strip
    assert "if (seq.poolError)" in strip


def test_add_remove_and_reorder_exist_with_keyboard_buttons():
    strip = _strip()
    html = _index()
    assert 'data-role="ask-sequence-add"' in html
    assert 'data-role="ask-sequence-add-button"' in html
    assert 'ts("research.ask.sequence.add_selected")' in strip, "a selected harness is disabled in the add list"
    assert "option.disabled = disabled;" in strip
    for action in ("up", "down", "remove"):
        assert 'sequenceChipButton(chip, "%s"' % action in strip, action
    assert 'ts("research.ask.sequence.move_up"' in strip
    assert 'ts("research.ask.sequence.move_down"' in strip
    assert 'ts("research.ask.sequence.remove"' in strip
    assert "seq.selected.splice(index, 1);" in strip
    assert "seq.selected.splice(index - 1, 2" in strip
    assert "seq.selected.splice(index, 2" in strip


def test_duplicate_prevention_and_the_inline_refusals():
    strip = _strip()
    keys = _sequence_keys_in_i18n()
    assert "E_SEQ_USE_SOLO" in keys["research.ask.sequence.use_solo"]
    assert "E_SEQ_DUPLICATE_HARNESS" in keys["research.ask.sequence.err_duplicate"]
    assert "{first}" in keys["research.ask.sequence.err_duplicate"]
    assert "{second}" in keys["research.ask.sequence.err_duplicate"]
    assert "E_SEQ_INACTIVE_HARNESS" in keys["research.ask.sequence.err_inactive"]
    assert "E_SEQ_UNHEALTHY" in keys["research.ask.sequence.err_unhealthy"]
    assert 'seq.selected.indexOf(harness) >= 0' in strip and (
        "the add path cannot append a duplicate")
    assert "function sequenceProblem()" in strip
    assert "if (selected.length < 2) { return ts(\"research.ask.sequence.use_solo\"); }" in strip
    problem = strip.split("function sequenceProblem() {", 1)[1].split("function sequenceStop", 1)[0]
    assert "if (seq.pool.indexOf(selected[j]) < 0) {" in problem
    assert 'ts("research.ask.sequence.err_inactive"' in problem
    assert 'entry.health === "unhealthy"' in problem
    assert 'ts("research.ask.sequence.err_unhealthy"' in problem
    assert "seq.loaded && !seq.poolError && seq.pool.length" in problem, (
        "an unavailable pool must not invent an inactive refusal")
    # The strip renders a refusal inline and submits nothing for it.
    submit = _composer().split("function submit(form) {", 1)[1].split(
        "if (state.approvedPlan", 1)[0]
    assert "var problem = sequenceProblem();" in submit
    assert "sequenceSetError(form, problem);" in submit
    assert "return;" in submit


def test_a_stale_selection_is_marked_inactive_and_not_dropped():
    strip = _strip()
    assert "var inactive = Boolean(seq.loaded && !seq.poolError && seq.pool.length &&" in strip
    assert "seq.selected.splice" not in strip.split("function sequenceChips", 1)[1].split(
        "function sequenceAddRow", 1)[0], "rendering must not drop a stale selection"
    assert 'chip.setAttribute("data-inactive", "true");' in strip
    assert 'ts("research.ask.sequence.state_inactive")' in strip


def test_submit_sends_sequence_and_never_agents_for_the_mode():
    source = _composer()
    seq_branch = source.split("if (isSequenceMode(form)) {\n      // The relabelled input", 1)[1]
    seq_branch = seq_branch.split("} else {", 1)[0]
    assert "payload.sequence = state.sequence.selected.slice();" in seq_branch
    assert "payload.agents" not in seq_branch
    assert "state.sequence.selected = sequenceTokens(seqInput.value);" in seq_branch


def test_mode_option_rendering_is_untouched():
    """PART 365's harness reads this block; the strip must not reinterpret it."""
    source = _composer()
    block = source.split("rows.forEach(function (row) {", 1)[1].split("});", 1)[0]
    assert "row.label" in block
    assert 'row.id + " \\u00b7 "' not in block
    assert "option.value = row.id" in block
    assert "option.title = row.contract" in block


def test_running_and_terminal_states_carry_winner_counts_and_stop_reason():
    strip = _strip()
    assert "spawned_harnesses" in strip and "skipped_harnesses" in strip
    assert "facts.stop_reason" in strip and "facts.winner" in strip
    assert 'ts("research.ask.sequence.run_counts"' in strip
    assert 'ts("research.ask.sequence.run_winner"' in strip
    assert 'ts("research.ask.sequence.run_stop_reason"' in strip
    for status in ("completed", "no_lift", "no_improvement", "skipped",
                   "aborted", "failed", "interrupted", "cancelled"):
        assert '"%s"' % status in strip, status
    for state in ("pending", "running", "accepted", "rejected", "skipped", "failed"):
        assert '"%s"' % state in strip, state
    assert "var SEQUENCE_TERMINAL" in strip
    assert "function sequenceFailure(facts)" in strip
    assert 'ts("research.ask.sequence.run_cleanup")' in strip


def test_stop_and_apply_controls_are_wired_to_real_routes():
    html = _index()
    strip = _strip()
    assert 'data-role="ask-sequence-stop"' in html
    assert 'data-role="ask-sequence-apply"' in html
    assert 'data-i18n="research.ask.sequence.stop_chain"' in html
    assert "function sequenceStop(form)" in strip
    stop = strip.split("function sequenceStop(form) {", 1)[1].split("\n  }", 1)[0]
    assert "stop(form);" in stop, "the chain stop uses the existing stop verb"
    apply_block = strip.split("function sequenceApply(form) {", 1)[1].split(
        "function sequenceOnModeChange", 1)[0]
    assert 'jsonFetch(API + "/apply"' in apply_block
    assert "task_id: taskId" in apply_block
    assert "delete_branch: false" in apply_block
    assert 'ts("research.ask.sequence.apply_failed"' in apply_block
    assert 'ts("research.ask.sequence.apply_applied"' in strip
    assert 'ts("research.ask.sequence.apply_branch_removed")' in strip
    assert 'ts("research.ask.sequence.apply_branch_kept")' in strip
    assert "var SEQUENCE_APPLY_STATUSES = [\"completed\", \"no_lift\"];" in strip
    assert "var SEQUENCE_RUNNING" in strip
    assert "sequenceRunning()" in strip


def test_the_agents_input_is_relabelled_only_for_the_mode():
    html = _index()
    strip = _strip()
    assert 'data-role="ask-agents-label"' in html
    assert 'data-i18n="research.ask.agents"' in html
    assert 'data-i18n="research.ask.sequence.input_hint"' in html
    label = strip.split("function sequenceLabel(form) {", 1)[1].split("\n  }", 1)[0]
    assert 'active ? "research.ask.sequence.input" : "research.ask.agents"' in label
    assert 'label.setAttribute("data-i18n", key);' in label
    assert "research.ask.sequence.input_hint" in label
    # The default mode's input semantics are unchanged.
    assert "payload.agents = agentList;" in _composer()


def test_dense_design_grammar_no_new_font_size_or_fixed_width():
    strip = _strip()
    html = _index()
    assert "pf-ask-row" in html and "pf-micro" in html and "pf-badge" in html
    assert "font-size" not in strip, "the strip must not set its own font size"
    assert "fontSize" not in strip
    style = (FRONTEND / "style.css").read_text(encoding="utf-8")
    ask_row = style.split(".pf-ask-row {", 1)[1].split("}", 1)[0]
    assert "flex-wrap: wrap;" in ask_row, "chips must wrap inside the composer column"
    density = (FRONTEND / "density.css").read_text(encoding="utf-8")
    badge = density.split(".pf-badge {", 1)[1].split("}", 1)[0]
    assert "--pf-fs-micro" in badge and "padding:" in badge
    assert "width:" not in html.split('data-role="ask-sequence"', 1)[1].split(">", 1)[0]


def test_every_visible_strip_string_is_a_sequence_key():
    strip = _strip()
    used = set(re.findall(r'ts\("(research\.ask\.sequence[a-z0-9_.]*)"', strip))
    used = {key for key in used if not key.endswith(".")}  # a computed prefix is not a key
    assert len(used) >= 25, "the strip lost its localised strings: %d" % len(used)
    table = _sequence_keys_in_i18n()
    missing = sorted(key for key in used if key not in table)
    assert not missing, missing
    # No English prose is hard-coded in the module: the refusal sentences live in
    # the catalogue (codes alone may appear in the module).
    source = _composer()
    for sentence in ("select at least two harnesses; one is",
                     "Apply unavailable:",
                     "pool unavailable:",
                     "already selected"):
        assert sentence not in source, "hard-coded English in the composer: %r" % sentence
    assert 'ts("research.ask.sequence.use_solo")' in strip
    assert "return t(key, key, vars);" in _composer()


def test_every_locale_that_carries_research_ask_agents_carries_the_strip():
    source = _i18n_source()
    locales = re.findall(r"^    ([a-z]{2}): \{", source, re.MULTILINE)
    assert locales, "no locale tables"
    for locale in locales:
        block = _locale_block(locale)
        if '"research.ask.agents"' not in block:
            continue  # §6.6.1 only requires the locales that carry the band
        keys = set(re.findall(r'"(research\.ask\.sequence[a-z0-9_.]*)"\s*:', block))
        assert len(keys) >= 30, (locale, len(keys))
        for required in ("research.ask.sequence.summary",
                         "research.ask.sequence.input",
                         "research.ask.sequence.input_hint",
                         "research.ask.sequence.list",
                         "research.ask.sequence.add",
                         "research.ask.sequence.remove",
                         "research.ask.sequence.move_up",
                         "research.ask.sequence.move_down",
                         "research.ask.sequence.health_healthy",
                         "research.ask.sequence.health_unhealthy",
                         "research.ask.sequence.health_unknown",
                         "research.ask.sequence.use_solo",
                         "research.ask.sequence.err_duplicate",
                         "research.ask.sequence.err_inactive",
                         "research.ask.sequence.err_unhealthy",
                         "research.ask.sequence.stop_chain",
                         "research.ask.sequence.apply",
                         "research.ask.sequence.apply_failed"):
            assert required in keys, (locale, required)
    en = set(_sequence_keys_in_i18n())
    fr = set(re.findall(r'"(research\.ask\.sequence[a-z0-9_.]*)"\s*:', _locale_block("fr")))
    assert en == fr, "locale key sets differ: %s" % sorted(en ^ fr)


# ── the browser module under node ─────────────────────────────────────────────

HARNESS = r"""
const fs = require("fs");
const path = require("path");
const REPO = process.argv[2] || ".";

let pass = 0;
let fail = 0;
function check(label, ok, detail) {
  if (ok) { pass += 1; console.log("PASS " + label); }
  else { fail += 1; console.log("FAIL " + label + (detail === undefined ? "" : "  " + detail)); }
}

function makeNode(tag) {
  const node = {
    tagName: String(tag).toUpperCase(),
    children: [],
    attrs: {},
    listeners: {},
    className: "",
    value: "",
    hidden: false,
    disabled: false,
    readOnly: false,
    selected: false,
    type: "",
    parent: null,
    ownerDocument: null,
    _text: "",
    get textContent() {
      return this._text + this.children.map((child) => child.textContent).join("");
    },
    set textContent(value) {
      this._text = value === undefined || value === null ? "" : String(value);
      this.children.length = 0;
    },
    appendChild(child) { this.children.push(child); child.parent = this; return child; },
    removeChild(child) {
      const at = this.children.indexOf(child);
      if (at >= 0) { this.children.splice(at, 1); }
      return child;
    },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; },
    removeAttribute(k) { delete this.attrs[k]; },
    addEventListener(name, fn) { (this.listeners[name] = this.listeners[name] || []).push(fn); },
    dispatch(name, event) { (this.listeners[name] || []).forEach((fn) => fn(event || { preventDefault() {} })); },
    focus() { this.focused = true; },
    closest() { return null; },
    querySelector(selector) { return find(this, selector); },
    querySelectorAll(selector) { return findAll(this, selector); }
  };
  return node;
}

function matches(node, selector) {
  const pairs = [];
  const re = /\[([a-z-]+)='([^']*)'\]/g;
  let m;
  while ((m = re.exec(selector))) { pairs.push([m[1], m[2]]); }
  const bare = selector.replace(/\[[^\]]*\]/g, "").trim();
  if (bare) {
    const tag = bare.split(".")[0];
    if (tag && tag !== "*" && node.tagName !== tag.toUpperCase()) { return false; }
    const classes = bare.split(".").slice(1);
    if (classes.some((c) => node.className.split(/\s+/).indexOf(c) < 0)) { return false; }
  }
  return pairs.every(([k, v]) => node.getAttribute(k) === v);
}

function findAll(root, selector) {
  const out = [];
  (function walk(node) {
    node.children.forEach((child) => {
      if (matches(child, selector)) { out.push(child); }
      walk(child);
    });
  })(root);
  return out;
}

function find(root, selector) {
  const hits = findAll(root, selector);
  return hits.length ? hits[0] : null;
}

const document = {
  readyState: "complete",
  body: makeNode("body"),
  documentElement: { getAttribute() { return null; }, setAttribute() {} },
  createElement(tag) { const n = makeNode(tag); n.ownerDocument = document; return n; },
  createTextNode(text) { const n = makeNode("#text"); n._text = String(text); return n; },
  querySelector(sel) { return find(document.body, sel); },
  querySelectorAll(sel) { return findAll(document.body, sel); },
  addEventListener() {},
  dispatchEvent() {}
};
document.body.ownerDocument = document;
global.document = document;
global.window = global;
global.navigator = { language: "en" };
global.localStorage = { getItem() { return null; }, setItem() {} };
global.CustomEvent = function (name) { this.type = name; };
const timers = [];
global.setTimeout = (fn) => { timers.push(fn); return timers.length; };
global.clearTimeout = () => {};
function runTimers() {
  const pending = timers.splice(0, timers.length);
  pending.forEach((fn) => { try { fn(); } catch (err) { /* a poll timer, not this test */ } });
}

function node(tag, cls) { const n = makeNode(tag); if (cls) { n.className = cls; } n.ownerDocument = document; return n; }

const form = node("form", "pf-ask"); form.setAttribute("data-role", "ask");
form.appendChild(document.createTextNode(""));
const task = node("textarea"); task.setAttribute("name", "task"); form.appendChild(task);
form.appendChild(node("p", "pf-hint"));
const row = node("div", "pf-ask-row");
const mode = node("select"); mode.setAttribute("name", "mode");
const optDefault = node("option"); optDefault.value = "swarm_convergence"; mode.appendChild(optDefault);
const optSeq = node("option"); optSeq.value = "swarm_sequential"; mode.appendChild(optSeq);
mode.value = "swarm_convergence";
row.appendChild(mode);
const submit = node("button"); submit.setAttribute("data-role", "ask-submit"); submit.type = "submit"; row.appendChild(submit);
const stop = node("button"); stop.setAttribute("data-role", "ask-stop"); stop.hidden = true; row.appendChild(stop);
const inject = node("button"); inject.setAttribute("data-role", "ask-inject"); inject.hidden = true; row.appendChild(inject);
form.appendChild(row);
const details = node("details", "pf-ask-options");
form.appendChild(details);
const agentsLabel = node("label"); agentsLabel.setAttribute("data-role", "ask-agents-label");
agentsLabel.setAttribute("data-i18n", "research.ask.agents"); agentsLabel.textContent = "Agents (blank: the pool)";
details.appendChild(agentsLabel);
const agents = node("input"); agents.setAttribute("name", "agents"); agents.value = "";
details.appendChild(agents);
const help = node("p", "pf-hint"); help.setAttribute("data-role", "ask-sequence-help"); help.hidden = true;
details.appendChild(help);
const strip = node("div", "pf-ask-sequence"); strip.setAttribute("data-role", "ask-sequence"); strip.hidden = true;
strip.setAttribute("aria-describedby", "pf-ask-sequence-status pf-ask-sequence-error");
details.appendChild(strip);
const summary = node("p", "pf-micro"); summary.setAttribute("data-role", "ask-sequence-summary"); summary.setAttribute("aria-live", "polite");
strip.appendChild(summary);
const chips = node("div", "pf-ask-row"); chips.setAttribute("data-role", "ask-sequence-chips");
chips.setAttribute("role", "list"); chips.setAttribute("aria-label", "Selected harnesses in order");
strip.appendChild(chips);
const addRow = node("div", "pf-ask-row"); addRow.setAttribute("data-role", "ask-sequence-add-row"); addRow.hidden = true;
strip.appendChild(addRow);
addRow.appendChild(node("label"));
const addSelect = node("select"); addSelect.setAttribute("data-role", "ask-sequence-add"); addRow.appendChild(addSelect);
const addButton = node("button"); addButton.setAttribute("data-role", "ask-sequence-add-button"); addRow.appendChild(addButton);
const refreshButton = node("button"); refreshButton.setAttribute("data-role", "ask-sequence-refresh"); addRow.appendChild(refreshButton);
const seqStatus = node("p", "pf-hint"); seqStatus.setAttribute("data-role", "ask-sequence-status"); seqStatus.setAttribute("aria-live", "polite");
strip.appendChild(seqStatus);
const seqError = node("p", "pf-hint"); seqError.setAttribute("data-role", "ask-sequence-error"); seqError.setAttribute("role", "alert");
strip.appendChild(seqError);
const actionsRow = node("div", "pf-ask-row"); strip.appendChild(actionsRow);
const seqStop = node("button"); seqStop.setAttribute("data-role", "ask-sequence-stop"); seqStop.hidden = true; actionsRow.appendChild(seqStop);
const seqApply = node("button"); seqApply.setAttribute("data-role", "ask-sequence-apply"); seqApply.hidden = true; actionsRow.appendChild(seqApply);
const applyReason = node("span", "pf-hint"); applyReason.setAttribute("data-role", "ask-sequence-apply-reason"); actionsRow.appendChild(applyReason);
const runLine = node("p", "pf-hint"); runLine.setAttribute("data-role", "ask-sequence-run"); runLine.setAttribute("aria-live", "polite");
strip.appendChild(runLine);
const category = node("input"); category.setAttribute("name", "category"); category.value = "general"; details.appendChild(category);
const statusLine = node("p", "pf-state"); statusLine.setAttribute("data-role", "ask-status"); form.appendChild(statusLine);
document.body.appendChild(form);

const calls = [];
let poolBody = { status: 200, payload: {
  // `ghost` is a matrix cell with no agents.yaml command: the runner refuses it
  // as E_SEQ_UNKNOWN_AGENT, so the strip must not offer it.
  schedulable: ["hermes", "omp", "prime-agent", "dsh", "ghost"],
  cells: [
    { harness: "hermes", eligible: true },
    { harness: "omp", eligible: true },
    { harness: "prime-agent", eligible: true },
    { harness: "dsh", eligible: true }
  ]
} };
let healthBody = { status: 200, payload: { cells: [
  { harness: "hermes", harness_ok: true, llm_ok: true, runtime_state: "active", reason: "eligible" },
  { harness: "omp", harness_ok: true, llm_ok: true, runtime_state: "active", reason: "eligible" },
  { harness: "prime-agent", harness_ok: false, llm_ok: true, runtime_state: "active", reason: "circuit_open" },
  { harness: "dsh", harness_ok: true, llm_ok: true, runtime_state: "active", reason: "eligible" }
] } };
let healthFails = false;
let statusBody = { status: 200, payload: {} };
let agentsStatusBody = { status: 200, payload: { entries: [
  { id: "qa-hermes", harness: "hermes", available: true },
  { id: "qa-omp", harness: "omp", available: true },
  { id: "qa-prime", harness: "prime-agent", available: true },
  { id: "qa-dsh", harness: "dsh", available: true },
  { id: "qa-off", harness: "offline", available: false }
] } };
let applyBody = { status: 200, payload: { applied: true, commit: "abcdef1234567890", branch_deleted: false, message: "applied" } };

function route(url, options) {
  calls.push({ url: url, options: options || {} });
  if (url.indexOf("/research/modes") >= 0) {
    return { status: 200, payload: { modes: [
      { id: "swarm_convergence", label: "Swarm \u00b7 Convergence", contract: "parallel", min_agents: 2, critique: true, revise: true, default: true },
      { id: "swarm_sequential", label: "Swarm \u00b7 Sequential", contract: "ordered chain", min_agents: 2, critique: false, revise: false, default: false }
    ] } };
  }
  if (url.indexOf("/agents/health/axes") >= 0) {
    if (healthFails) { throw new Error("health route down"); }
    return healthBody;
  }
  if (url.indexOf("/agents/matrix") >= 0) { return poolBody; }
  if (url.indexOf("/agents/status") >= 0) { return agentsStatusBody; }
  if (url.indexOf("/research/ask") >= 0) {
    return { status: 202, payload: { task_id: "t-seq", status: "submitted" } };
  }
  if (url.indexOf("/research/apply") >= 0) { return applyBody; }
  if (url.indexOf("/research/stop") >= 0) { return { status: 200, payload: { stopped: true } }; }
  if (url.indexOf("/research/status") >= 0) { return statusBody; }
  return { status: 200, payload: {} };
}

global.fetch = (url, options) => {
  let answered;
  try { answered = route(String(url), options); }
  catch (err) { return Promise.reject(err); }
  return Promise.resolve({
    ok: answered.status >= 200 && answered.status < 300,
    status: answered.status,
    json: () => Promise.resolve(answered)
  });
};

eval(fs.readFileSync(path.join(REPO, "gui/frontend/i18n.js"), "utf8"));
eval(fs.readFileSync(path.join(REPO, "gui/frontend/ask-composer.js"), "utf8"));

const flush = async (turns) => {
  const n = turns || 40;
  for (let i = 0; i < n; i += 1) { await Promise.resolve(); }
};

function chipNodes() { return chips.children.filter((c) => c.getAttribute("role") === "listitem"); }
function chipText(chip) { return chip.textContent; }
function options() { return addSelect.children; }

(async function run() {
  const composer = global.AdvergeAskComposer;
  check("the module mounts", Boolean(composer));
  composer.mount(document);
  await flush();
  /* R-05: the submit gate reads the task text as well as the sequence count,
   * so the harness writes a task before it asserts the enabled state at two. */
  task.value = "Investigate the effect of the intervention on the outcome.";
  task.dispatch("input");
  await flush();
  check("the strip is hidden for the default mode", strip.hidden === true);
  check("the agents input keeps its default label",
    agentsLabel.getAttribute("data-i18n") === "research.ask.agents", agentsLabel.getAttribute("data-i18n"));

  // Switch to Swarm · Sequential: the strip appears and reads the active pool.
  mode.value = "swarm_sequential";
  mode.dispatch("change");
  await flush();
  check("the strip shows for swarm_sequential", strip.hidden === false);
  check("the input is relabelled ordered sequence",
    agentsLabel.getAttribute("data-i18n") === "research.ask.sequence.input",
    agentsLabel.getAttribute("data-i18n"));
  check("the summary counts the active pool", /Sequence: 0 of 4/.test(summary.textContent),
    summary.textContent);
  check("the pool came from the membership surface",
    calls.some((c) => c.url.indexOf("/agents/matrix") >= 0), JSON.stringify(calls.map((c) => c.url)));
  check("the pool is intersected with declared commands",
    calls.some((c) => c.url.indexOf("/agents/status") >= 0), JSON.stringify(calls.map((c) => c.url)));
  check("a matrix cell without a declared command is not offered",
    options().filter((o) => /ghost/.test(o.textContent)).length === 0,
    options().map((o) => o.textContent).join(" | "));
  check("health comes from the health route",
    calls.some((c) => c.url.indexOf("/agents/health/axes") >= 0));
  check("the add list offers the pool", options().length === 4, String(options().length));
  check("an unhealthy harness is disabled with its reason",
    options().filter((o) => o.disabled && /prime-agent/.test(o.textContent)).length === 1,
    options().map((o) => o.textContent).join(" | "));
  check("submit is disabled under two and says why",
    submit.disabled === true && /E_SEQ_USE_SOLO/.test(seqStatus.textContent), seqStatus.textContent);

  // Add two harnesses from the list; the chips are ordered and renumber.
  addSelect.value = "hermes";
  addButton.dispatch("click");
  await flush();
  addSelect.value = "omp";
  addButton.dispatch("click");
  await flush();
  check("two ordered chips exist", chipNodes().length === 2, String(chipNodes().length));
  check("the first chip is step 1", /Step 1 \u00b7 hermes/.test(chipText(chipNodes()[0])), chipText(chipNodes()[0]));
  check("the second chip is step 2", /Step 2 \u00b7 omp/.test(chipText(chipNodes()[1])), chipText(chipNodes()[1]));
  check("the summary follows the selection", /Sequence: 2 of 4/.test(summary.textContent), summary.textContent);
  check("the healthy badge is text, not colour alone", /healthy/.test(chipText(chipNodes()[0])), chipText(chipNodes()[0]));
  check("the selected harness is disabled in the add list",
    options().filter((o) => /hermes/.test(o.textContent) && o.disabled).length === 1);
  check("submit is enabled at two", submit.disabled === false);
  check("the input mirrors the ordered sequence", agents.value === "hermes, omp", agents.value);

  // Reorder with the keyboard-accessible Move down button.
  chipNodes()[0].querySelector("[data-action='down']").dispatch("click");
  await flush();
  check("moving renumbers the steps", /Step 1 \u00b7 omp/.test(chipText(chipNodes()[0])) &&
    /Step 2 \u00b7 hermes/.test(chipText(chipNodes()[1])), chipText(chipNodes()[0]));
  chipNodes()[1].querySelector("[data-action='up']").dispatch("click");
  await flush();
  check("moving up restores the order", agents.value === "hermes, omp", agents.value);

  // A duplicate typed into the stale value is refused inline, with positions.
  const askCalls = () => calls.filter((c) => c.url.indexOf("/research/ask") >= 0).length;
  const before = askCalls();
  agents.value = "hermes, omp, hermes";
  agents.dispatch("input");
  await flush();
  check("a duplicate chip is marked", /duplicate/.test(chipText(chipNodes()[2])), chipText(chipNodes()[2]));
  task.value = "Investigate the effect of the intervention on the outcome.";
  composer.submit(form);
  await flush();
  check("a duplicate never reaches the route", askCalls() === before, String(askCalls()));
  check("the duplicate refusal names the first and attempted positions",
    /E_SEQ_DUPLICATE_HARNESS/.test(seqError.textContent) && /1/.test(seqError.textContent) &&
    /3/.test(seqError.textContent), seqError.textContent);

  // An unhealthy selected harness is refused with the named code, before spawn.
  agents.value = "hermes, prime-agent";
  agents.dispatch("input");
  await flush();
  composer.submit(form);
  await flush();
  check("an unhealthy harness is refused inline with its reason",
    /E_SEQ_UNHEALTHY/.test(seqError.textContent) && /circuit_open/.test(seqError.textContent) &&
    askCalls() === before, seqError.textContent);

  // Valid sequence -> the request carries `sequence`, never `agents`.
  agents.value = "hermes, omp";
  agents.dispatch("input");
  await flush();
  statusBody = { status: 200, payload: {
    phase: "running", session: "t-seq",
    run: {
      status: "running",
      steps: [{ step: 1, agent: "hermes", status: "accepted" },
              { step: 2, agent: "omp", status: "running" }],
      spawned_harnesses: ["hermes", "omp"],
      skipped_harnesses: []
    }
  } };
  composer.submit(form);
  await flush();
  const ask = calls.filter((c) => c.url.indexOf("/research/ask") >= 0).pop();
  const body = ask ? JSON.parse(ask.options.body) : {};
  check("submit sends the ordered sequence", JSON.stringify(body.sequence) === '["hermes","omp"]',
    JSON.stringify(body.sequence));
  check("submit never sends agents for this mode", !("agents" in body), JSON.stringify(Object.keys(body)));

  // Running state: per-step chips, the current step and the Stop action.
  check("the accepted step shows accepted", /accepted/.test(chipText(chipNodes()[0])), chipText(chipNodes()[0]));
  check("the running step shows running", /running/.test(chipText(chipNodes()[1])), chipText(chipNodes()[1]));
  check("the strip shows the running chain", /Chain running/.test(runLine.textContent), runLine.textContent);
  check("the strip names the current step and agent", /step 2 \u00b7 omp \u00b7 running/.test(runLine.textContent),
    runLine.textContent);
  check("Stop is offered while the chain runs", seqStop.hidden === false);
  check("the strip says a running chain is not editable",
    agents.readOnly === true && chipNodes()[0].querySelector("[data-action='remove']").disabled === true);
  seqStop.dispatch("click");
  await flush();
  check("Stop uses the existing stop verb", calls.some((c) => c.url.indexOf("/research/stop") >= 0));
  check("the strip says stopping until the step boundary", /stopping/.test(runLine.textContent), runLine.textContent);

  // Terminal completed: winner, counts, stop reason, and Apply with its contract.
  statusBody = { status: 200, payload: {
    phase: "completed", session: "t-seq",
    run: {
      status: "completed", stop_reason: "stop_rule",
      winner: { agent: "omp", commit: "abcdef1234567890" },
      steps: [{ step: 1, agent: "hermes", status: "accepted" },
              { step: 2, agent: "omp", status: "accepted" }],
      spawned_harnesses: ["hermes", "omp"],
      skipped_harnesses: ["dsh"],
      apply: { allowed: true, dirty: false, head_moved: false }
    }
  } };
  runTimers();
  await flush();
  check("the finished strip shows the status", /Chain completed/.test(runLine.textContent), runLine.textContent);
  check("the finished strip shows the winner", /winner omp at abcdef123456/.test(runLine.textContent), runLine.textContent);
  check("the finished strip shows the counts", /2 spawned \u00b7 1 skipped/.test(runLine.textContent), runLine.textContent);
  check("the finished strip shows the stop reason", /stop reason: stop_rule/.test(runLine.textContent), runLine.textContent);
  check("Apply appears after completed", seqApply.hidden === false && seqApply.disabled === false, String(seqApply.hidden));
  seqApply.dispatch("click");
  await flush();
  const applyCall = calls.filter((c) => c.url.indexOf("/research/apply") >= 0).pop();
  const applyPayload = applyCall ? JSON.parse(applyCall.options.body) : {};
  check("Apply posts the frozen request contract",
    applyPayload.task_id === "t-seq" && applyPayload.delete_branch === false, JSON.stringify(applyPayload));
  check("Apply reports the applied commit and the branch", /applied at abcdef123456/.test(applyReason.textContent) &&
    /branch kept/.test(applyReason.textContent), applyReason.textContent);

  // A stale selection is marked inactive, never silently dropped.
  poolBody = { status: 200, payload: { schedulable: ["omp", "dsh"], cells: [] } };
  healthBody = { status: 200, payload: { cells: [
    { harness: "omp", harness_ok: true, llm_ok: true, runtime_state: "active", reason: "eligible" },
    { harness: "dsh", harness_ok: true, llm_ok: true, runtime_state: "active", reason: "eligible" }
  ] } };
  refreshButton.dispatch("click");
  await flush();
  check("a stale harness is kept and marked inactive", chipNodes().length === 2 &&
    chipNodes()[0].getAttribute("data-inactive") === "true" &&
    /inactive/.test(chipText(chipNodes()[0])), chipText(chipNodes()[0]));
  check("the summary uses the current pool", /Sequence: 2 of 2/.test(summary.textContent), summary.textContent);
  const beforeStale = askCalls();
  composer.submit(form);
  await flush();
  check("a stale harness is refused with the named code",
    /E_SEQ_INACTIVE_HARNESS/.test(seqError.textContent) && askCalls() === beforeStale,
    seqError.textContent);

  // A failed health read is unknown, never green.
  healthFails = true;
  refreshButton.dispatch("click");
  await flush();
  const healthBadges = chipNodes().map((chip) => chip.children[1]);
  check("a failed health read is announced", /health unavailable/.test(seqStatus.textContent), seqStatus.textContent);
  check("a failed health read is unknown, never green",
    healthBadges.every((badge) => badge.className.indexOf("pf-badge-ok") < 0) &&
    healthBadges.some((badge) => /unknown/.test(badge.textContent)),
    healthBadges.map((b) => b.className + ":" + b.textContent).join(" | "));

  // Switching mode hides the strip and restores the agents semantics.
  mode.value = "swarm_convergence";
  mode.dispatch("change");
  await flush();
  check("the strip hides for another mode", strip.hidden === true);
  check("the agents label is restored", agentsLabel.getAttribute("data-i18n") === "research.ask.agents",
    agentsLabel.getAttribute("data-i18n"));
  check("the help line hides for another mode", help.hidden === true);

  console.log("SUMMARY: " + pass + "/" + (pass + fail));
  process.exit(fail === 0 ? 0 : 1);
})().catch((err) => {
  console.error("HARNESS ERROR: " + (err && err.stack ? err.stack : err));
  console.log("SUMMARY: " + pass + "/" + (pass + 1));
  process.exit(1);
});
"""


def test_the_strip_harness_passes(tmp_path):
    if shutil.which("node") is None:
        pytest.skip("node is not installed")
    harness = tmp_path / "ask_sequence_strip_test.js"
    harness.write_text(HARNESS, encoding="utf-8")
    proc = subprocess.run(["node", str(harness), str(ROOT)],
                          capture_output=True, text=True, timeout=180)
    assert proc.returncode == 0, proc.stdout[-3000:] + proc.stderr[-1500:]
    summary = re.search(r"SUMMARY: (\d+)/(\d+)", proc.stdout)
    assert summary, proc.stdout[-800:]
    assert int(summary.group(1)) >= 40, proc.stdout[-800:]
    assert int(summary.group(1)) == int(summary.group(2)), proc.stdout[-800:]
