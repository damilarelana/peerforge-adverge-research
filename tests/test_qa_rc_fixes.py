#!/usr/bin/env python3
"""Browser-QA regression suite for the research console (RC wave, v9.10.18).

These are the four P1 and ten P2 defects recorded in `/tmp/qa-final/qa-rc.md`
after a Playwright pass clicked every control. Each fix gets the cheapest
check that would have failed before it:

  R-01  the English vitals dictionary is English, and the French one is French
        (curated parity, not a regex over one word);
  R-02  the command palette reopens after it has been closed (node DOM harness);
  R-03  a stored theme is applied at script-evaluation time, before the shell
        renders (real nav.js + real boot.js under node);
  R-04  an unknown browser path receives the app shell with a 404, while an
        unknown API route and a missing asset stay JSON (real socket);
  R-05  the composer's submit gate reads the task text (part365 harness, extended
        in `design/specs/audits/part365_refimpl/ask_composer_test.js`);
  R-06  the collapse control flips Collapse/Expand with its ARIA state (node);
  R-07  a rail item chosen from a drill-down route navigates in-page (node);
  R-08  an empty `agents.yaml` keeps the matrix pool visible, every entry marked
        unavailable with the recorded reason (node, pure decision function);
  R-09  Rotate cycle and the refusal checkbox confirm first and a declined
        dialog sends nothing (node DOM harness);
  R-10  every research/settings table has an accessible name;
  R-11  the provider model fields and the sources controls have accessible names;
  R-12  the light-theme accent clears 4.5:1 on the button surface it sits on;
  R-13  the French status strip agrees with its count ("1 configuré");
  R-14  the mode select no longer promises that it writes the URL.

Run: python3 -m pytest -q tests/test_qa_rc_fixes.py
"""
from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
FRONTEND = CHECKOUT / "development" / "code" / "gui" / "frontend"
HARNESSES = CHECKOUT / "development" / "code" / "tests" / "fixtures" / "qa_rc"


def _node(script: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["node", str(script), *args], capture_output=True,
                          text=True, timeout=180)


def _harness(name: str) -> subprocess.CompletedProcess:
    script = HARNESSES / name
    assert script.is_file(), script
    proc = _node(script, str(ROOT))
    return proc


def _assert_harness(name: str, expected: str | None = None) -> None:
    proc = _harness(name)
    assert proc.returncode == 0, proc.stdout[-4000:] + proc.stderr[-2000:]
    summary = [line for line in proc.stdout.splitlines() if line.startswith("SUMMARY:")]
    assert summary, proc.stdout[-2000:]
    if expected:
        assert summary[-1] == "SUMMARY: " + expected, summary
    passed, total = summary[-1].split(": ")[1].split("/")
    assert passed == total, summary


# ── R-01 — English is English ─────────────────────────────────────────────


EN_VITALS = {
    "vitals.label.phase": "phase",
    "vitals.label.round": "round",
    "vitals.label.records": "records",
    "vitals.label.spend": "spend",
    "vitals.label.refutation": "refutation",
    "vitals.label.depth": "depth",
    "vitals.label.fetch_budget": "fetch budget",
    "vitals.label.patterns": "patterns",
    "vitals.label.last_run": "last run",
    "vitals.label.exit": "exit code",
    "vitals.label.tokens": "tokens",
    "vitals.label.cost": "cost",
    "vitals.label.unreadable": "unreadable",
    "vitals.label.live_session": "live session",
    "vitals.label.recorded_run_s.one": "recorded run",
    "vitals.label.recorded_run_s.many": "recorded runs",
    "vitals.label.sources": "sources",
    "vitals.label.ready": "ready",
    "vitals.label.not_ready": "not ready",
    "vitals.label.kinds": "kinds",
    "vitals.label.wiki_pages": "wiki pages",
    "vitals.label.p50": "p50",
    "vitals.label.p99": "p99",
    "vitals.label.errors": "errors",
    "vitals.label.throughput": "throughput",
    "vitals.label.samples": "samples",
    "vitals.label.enabled": "enabled",
    "vitals.label.routable": "routable",
    "vitals.label.roster": "roster",
    "vitals.label.keys_present": "keys present",
    "vitals.label.keys_missing": "keys missing",
    "vitals.label.routing": "routing",
}

FR_VITALS = {
    "vitals.label.phase": "phase",
    "vitals.label.round": "tour",
    "vitals.label.records": "enregistrements",
    "vitals.label.spend": "dépense",
    "vitals.label.refutation": "réfutation",
    "vitals.label.depth": "profondeur",
    "vitals.label.fetch_budget": "budget de récupération",
    "vitals.label.patterns": "motifs",
    "vitals.label.last_run": "dernière exécution",
    "vitals.label.exit": "code de sortie",
    "vitals.label.tokens": "jetons",
    "vitals.label.cost": "coût",
    "vitals.label.unreadable": "illisible",
    "vitals.label.live_session": "session en cours",
    "vitals.label.recorded_run_s.one": "exécution enregistrée",
    "vitals.label.recorded_run_s.many": "exécutions enregistrées",
    "vitals.label.sources": "sources",
    "vitals.label.ready": "prêt",
    "vitals.label.not_ready": "pas prêt",
    "vitals.label.kinds": "types",
    "vitals.label.wiki_pages": "pages du wiki",
    "vitals.label.p50": "p50",
    "vitals.label.p99": "p99",
    "vitals.label.errors": "erreurs",
    "vitals.label.throughput": "débit",
    "vitals.label.samples": "échantillons",
    "vitals.label.enabled": "activé",
    "vitals.label.routable": "routable",
    "vitals.label.roster": "effectif",
    "vitals.label.keys_present": "clés présentes",
    "vitals.label.keys_missing": "clés manquantes",
    "vitals.label.routing": "routage",
}

#: Cognates that are spelled the same in both languages. Everything else must
#: differ, which is the actual R-01 defect: the whole English block was French.
SAME_IN_BOTH = {"vitals.label.phase", "vitals.label.sources", "vitals.label.p50",
                "vitals.label.p99", "vitals.label.routable"}

NODE_STRINGS = """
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


@pytest.fixture(scope="module")
def strings() -> dict:
    proc = subprocess.run(["node", "-e", NODE_STRINGS, str(FRONTEND / "i18n.js")],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr[-800:]
    return json.loads(proc.stdout)


def _vitals(table: dict) -> dict:
    return {key: value for key, value in table.items()
            if key.startswith("vitals.label.")}


def test_r01_english_vitals_are_english(strings):
    """The curated English dictionary, exactly.

    The defect was the whole `en` block carrying the French `vitals.label.*`
    strings; asserting the shipped values against the English they must be is
    what fails when the block is pasted from `fr` again.
    """
    en = _vitals(strings["en"])
    assert en == EN_VITALS, {
        "unexpected": {k: v for k, v in en.items() if EN_VITALS.get(k) != v},
        "missing": sorted(set(EN_VITALS) - set(en)),
    }


def test_r01_french_vitals_stay_french(strings):
    fr = _vitals(strings["fr"])
    assert fr == FR_VITALS, {
        "unexpected": {k: v for k, v in fr.items() if FR_VITALS.get(k) != v},
        "missing": sorted(set(FR_VITALS) - set(fr)),
    }


def test_r01_no_english_label_is_the_french_label(strings):
    """Identity is the leak, except for the curated cognates."""
    en, fr = _vitals(strings["en"]), _vitals(strings["fr"])
    leaked = sorted(key for key in en
                    if en[key] == fr[key] and key not in SAME_IN_BOTH)
    assert not leaked, [
        (key, en[key], fr[key]) for key in leaked
    ]


# ── R-02 — the palette opens every time ───────────────────────────────────


def test_r02_the_palette_reopens_after_close():
    _assert_harness("palette_reopen_test.js", "10/10")


# ── R-03 — the stored theme is applied at boot ────────────────────────────


def test_r03_a_stored_theme_is_applied_before_first_paint():
    _assert_harness("boot_theme_test.js", "7/7")


# ── R-04 — unknown browser path is the shell, with 404 ────────────────────


def _get(port: int, path: str):
    import urllib.error
    import urllib.request

    url = "http://127.0.0.1:%d%s" % (port, path)
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers, exc.read()


def test_r04_unknown_browser_path_serves_the_shell_with_404():
    sys.path.insert(0, str(ROOT))
    from gui.backend.main import Handler  # noqa: PLC0415

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, headers, body = _get(server.server_address[1], "/does-not-exist")
        assert status == 404
        assert headers.get("Content-Type", "").startswith("text/html")
        assert body.lstrip().startswith(b"<!DOCTYPE html>"), body[:120]
        # The shell still carries navigation, not an empty document.
        assert b'id="main"' in body

        status, headers, payload = _get(server.server_address[1], "/api/v3/nope")
        assert status == 404
        assert headers.get("Content-Type", "").startswith("application/json")
        assert json.loads(payload)["error"] == "not_found"

        status, headers, payload = _get(server.server_address[1], "/nope.js")
        assert status == 404
        assert headers.get("Content-Type", "").startswith("application/json")
        assert json.loads(payload)["error"] == "not_found"
    finally:
        server.shutdown()
        server.server_close()


# ── R-05 — submit is gated on task text ───────────────────────────────────


def test_r05_the_submit_gate_reads_the_task_text():
    """The live seam is exercised directly as well as through the part365 harness.

    `_submitGate(form)` is the one function that owns the visual/ARIA state; an
    empty textarea must disable the button and set `aria-disabled`, and a real
    task must clear both.
    """
    script = """
const fs = require("fs");
globalThis.window = globalThis;
globalThis.document = {
  readyState: "loading", addEventListener() {}, dispatchEvent() {},
  createElement: () => ({ appendChild() {}, setAttribute() {}, style: {} }),
  querySelector: () => null, querySelectorAll: () => []
};
globalThis.localStorage = { getItem: () => null, setItem() {} };
eval(fs.readFileSync(process.argv[1], "utf8"));
const api = globalThis.AdvergeAskComposer;
const submit = { disabled: false, attrs: {},
  setAttribute(k, v) { this.attrs[k] = String(v); },
  removeAttribute(k) { delete this.attrs[k]; },
  getAttribute(k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; } };
const area = { value: "" };
const mode = { value: "swarm_convergence" };
const form = { querySelector(sel) {
  if (sel.indexOf("ask-submit") >= 0) { return submit; }
  if (sel.indexOf("textarea") >= 0) { return area; }
  if (sel.indexOf("select") >= 0) { return mode; }
  return null;
} };
const out = [];
function snap(label) { out.push({ label: label, disabled: submit.disabled,
  aria: submit.getAttribute("aria-disabled") }); }
api._submitGate(form); snap("empty");
area.value = "Investigate the claim."; api._submitGate(form); snap("typed");
area.value = "   "; api._submitGate(form); snap("whitespace");
process.stdout.write(JSON.stringify(out));
"""
    proc = subprocess.run(
        ["node", "-e", script, str(FRONTEND / "ask-composer.js")],
        capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr[-1500:]
    rows = json.loads(proc.stdout)
    assert rows[0]["disabled"] is True and rows[0]["aria"] == "true", rows
    assert rows[1]["disabled"] is False and rows[1]["aria"] is None, rows
    assert rows[2]["disabled"] is True and rows[2]["aria"] == "true", rows


# ── R-06 — collapse control flips Collapse/Expand ─────────────────────────


def test_r06_the_collapse_control_flips_its_label_and_aria():
    _assert_harness("panels_toggle_test.js", "9/9")


# ── R-07 — the unbuilt disclosure survives a selection ───────────────────


def test_r07_a_rail_item_from_a_drilldown_navigates_in_page():
    _assert_harness("shell_rail_nav_test.js", "8/8")


# ── R-08 — empty agents.yaml keeps the honest pool ───────────────────────


def test_r08_an_empty_agents_yaml_keeps_the_matrix_pool_visible():
    _assert_harness("sequence_pool_test.js", "8/8")


# ── R-09 — destructive controls confirm ──────────────────────────────────


def test_r09_rotate_and_refuse_confirm_before_writing():
    _assert_harness("research_confirm_test.js", "8/8")


# ── R-10 — every table has a name ────────────────────────────────────────


def test_r10_the_research_and_settings_tables_are_named():
    named = {}
    for name in ("research-panel.js", "matrix-editor.js", "settings-page.js"):
        source = (FRONTEND / name).read_text(encoding="utf-8")
        named[name] = source.count('table.setAttribute("aria-label"')
    # 5 settings tables (the discovery panel is the fifth) + the routing
    # matrix + the measurement table.
    assert named["settings-page.js"] == 5, named
    assert named["matrix-editor.js"] == 1, named
    assert named["research-panel.js"] == 1, named
    research = (FRONTEND / "research-panel.js").read_text(encoding="utf-8")
    assert 'table.setAttribute("aria-label", t("research.facts.table_label"))' in research
    settings = (FRONTEND / "settings-page.js").read_text(encoding="utf-8")
    for label in ("Harnesses, their provider route and whether a key variable is present",
                  "Harnesses bound to one provider record and model",
                  "Provider records: endpoints, models and key state",
                  "Declared agents, their availability and command",
                  "Discovered local model engines"):
        assert label in settings, label
    matrix = (FRONTEND / "matrix-editor.js").read_text(encoding="utf-8")
    assert "Harness routing matrix" in matrix


# ── R-11 — provider and sources controls have names ──────────────────────


def test_r11_the_provider_model_inputs_and_sources_controls_are_named():
    settings = (FRONTEND / "settings-page.js").read_text(encoding="utf-8")
    sources = (FRONTEND / "sources-workspace.js").read_text(encoding="utf-8")
    assert 'input.setAttribute("aria-label", "Model id for " + harness)' in settings
    assert 'composerInput.setAttribute("aria-label", "Paste links to fetch, one per line")' in sources
    assert 'search.setAttribute("aria-label", "Filter the shelf by name or tag")' in sources


# ── R-12 — light-theme Ask and run contrast ──────────────────────────────


def _contrast(fg: str, bg: str) -> float:
    def channel(value: int) -> float:
        value = value / 255.0
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4

    def luminance(colour: str) -> float:
        r, g, b = (int(colour.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)

    light, dark = sorted((luminance(fg), luminance(bg)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def _light_tokens() -> dict:
    css = (FRONTEND / "theme.css").read_text(encoding="utf-8")
    block = css.split('html[data-theme="light"] {', 1)[1].split("}", 1)[0]
    tokens = dict(re.findall(r"--([a-z0-9-]+):\s*([^;]+);", block))
    return {name: value.strip() for name, value in tokens.items()}


def test_r12_light_theme_accent_clears_aa_on_the_button_surface():
    tokens = _light_tokens()
    accent = tokens["pf-accent"]
    assert re.fullmatch(r"#[0-9a-fA-F]{6}", accent), accent
    # `.pf-ask-submit { color: var(--pf-accent); background: var(--pf-surface-2) }`
    ratio = _contrast(accent, tokens["pf-surface-2"])
    assert ratio > 4.5, "light accent %s on %s is %.2f:1" % (
        accent, tokens["pf-surface-2"], ratio)
    # The surface the old colour failed on, pinned so a future light block
    # cannot reintroduce it.
    assert _contrast("#0b6bcb", tokens["pf-surface-2"]) < 4.5
    assert math.isclose(ratio, 5.05, abs_tol=0.1), ratio


# ── R-13 — French count agreement ────────────────────────────────────────


def test_r13_french_provider_count_is_singular_for_one(strings):
    assert strings["fr"]["status.configured_one"] == "configuré"
    assert strings["fr"]["status.configured_many"] == "configurés"
    assert strings["en"]["status.configured_one"] == "configured"
    assert strings["en"]["status.configured_many"] == "configured"


def test_r13_the_status_strip_agrees_with_its_count():
    _assert_harness("providers_plural_test.js", "4/4")


# ── R-14 — the mode select does not promise the URL ──────────────────────


def test_r14_the_mode_select_no_longer_promises_the_url():
    html = (FRONTEND / "index.html").read_text(encoding="utf-8")
    select = re.search(r'<select id="pf-ask-mode".*?>', html, re.S)
    assert select, "the mode select is gone"
    assert "also the URL" not in select.group(0)
    assert "not written to the URL" in select.group(0)


def test_collapsed_panel_hides_its_body_after_a_repaint():
    """The collapse label flips, but the body repaint used to reappear.

    Hiding by `hidden` alone lost the state when the workbench repainted on its
    poll. The attribute rule is the contract: collapsed means no body pixels.
    """
    density = (FRONTEND / "density.css").read_text(encoding="utf-8")
    assert '.pf-panel[data-collapsed="true"] [data-role="body"]' in density
    assert "display: none !important" in density


def test_final_output_can_be_saved_and_printed():
    """The final-output dialog ships text and print export, not only Escape."""
    workbench = (FRONTEND / "research-workbench.js").read_text(encoding="utf-8")
    for token in ("finalMarkdown", "downloadText", "pf-final-action",
                  "Download .md", "Print / PDF", "printFinal"):
        assert token in workbench, token
    density = (FRONTEND / "density.css").read_text(encoding="utf-8")
    assert "body.pf-final-print" in density and "@media print" in density


def test_collapsed_workbench_keeps_pipeline_elapsed_and_question():
    density = (FRONTEND / "density.css").read_text(encoding="utf-8")
    assert '.pf-research-panel[data-collapsed="true"] [data-role="ask"]' in density
    assert '[data-role="workbench"]' in density
    pipeline = (FRONTEND / "pipeline.js").read_text(encoding="utf-8")
    assert "pipeline-elapsed" in pipeline and "formatElapsed" in pipeline
    assert "started_at" in pipeline


def test_effort_tooltip_says_research_depth_not_model_effort():
    index = (FRONTEND / "index.html").read_text(encoding="utf-8")
    assert "not the model’s thinking/reasoning effort" in index


def test_final_output_falls_back_to_the_extractive_markdown():
    """A run with no accepted synthesis still has a final report document."""
    workbench = (FRONTEND / "research-workbench.js").read_text(encoding="utf-8")
    assert "payload.markdown" in workbench
    assert "pf-final-markdown" in workbench
    density = (FRONTEND / "density.css").read_text(encoding="utf-8")
    assert ".pf-final-markdown" in density


def test_final_output_renders_and_saves_individual_diagrams():
    workbench = (FRONTEND / "research-workbench.js").read_text(encoding="utf-8")
    for token in ("renderDiagrams", "Save SVG", "Save PNG", "diagram-status",
                  "saveDiagram", "svgToPngBlob", "data-save-action"):
        assert token in workbench, token
    density = (FRONTEND / "density.css").read_text(encoding="utf-8")
    assert ".pf-diagram" in density and ".pf-diagram-caption" in density


def test_final_output_offers_context_dependent_artifacts():
    workbench = (FRONTEND / "research-workbench.js").read_text(encoding="utf-8")
    for token in ("renderArtifacts", "Suitable artifacts", "Build & save",
                  "saveArtifactRow", "final-output-artifact"):
        assert token in workbench, token
    density = (FRONTEND / "density.css").read_text(encoding="utf-8")
    assert ".pf-artifact-row" in density


def test_final_output_has_one_media_viewer_not_one_popup_per_item():
    workbench = (FRONTEND / "research-workbench.js").read_text(encoding="utf-8")
    for token in ("openMediaViewer", "closeMediaViewer", "pf-media-overlay",
                  "final-output-artifact", "mediaRows", "Save file"):
        assert token in workbench, token
    density = (FRONTEND / "density.css").read_text(encoding="utf-8")
    assert ".pf-media-overlay" in density and ".pf-media-panel" in density
    main = (FRONTEND.parent / "backend/main.py").read_text(encoding="utf-8")
    assert "FINAL_ARTIFACT_PATH" in main
    assert "_send_final_artifact" in main


def test_media_viewer_handles_reduced_motion_errors_and_focus_cycle():
    source = (FRONTEND / "research-workbench.js").read_text(encoding="utf-8")
    for token in ("prefers-reduced-motion", "pf-media-error",
                  "showMediaError", "event.key !== \"Tab\"", "last.focus()"):
        assert token in source, token


def test_media_viewer_shows_a_loading_state_until_media_ready():
    source = (FRONTEND / "research-workbench.js").read_text(encoding="utf-8")
    for token in ("pf-media-loading", "aria-busy", "clearLoading",
                  "loadeddata", "frame.addEventListener(\"load\""):
        assert token in source, token


def test_animation_viewer_has_svg_source_toggle():
    source = (FRONTEND / "research-workbench.js").read_text(encoding="utf-8")
    for token in ("pf-media-source", "data:image/svg+xml;base64",
                  "Preview", "Source", "svgPreview"):
        assert token in source, token


def test_final_output_shows_the_source_route_explanation():
    source = (FRONTEND / "research-workbench.js").read_text(encoding="utf-8")
    for token in ("renderSourceRoute", "Source route", "Available tools",
                  "Unavailable", "First probes", "Probe budget", "Stop:",
                  "Uncovered"):
        assert token in source, token
    density = (FRONTEND / "density.css").read_text(encoding="utf-8")
    assert ".pf-route" in density


def test_no_native_dialogs_remain_in_the_console_frontend():
    """Browser chrome is not a dialog primitive: it blocks, cannot carry a
    product label, and the browser can suppress it after repeated use."""
    import re
    pattern = re.compile(r"\b(?:global|window)\.(?:confirm|alert|prompt)\s*\(")
    offenders = []
    for path in sorted(FRONTEND.rglob("*.js")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        if pattern.search(text):
            offenders.append(str(path.relative_to(FRONTEND)))
    assert not offenders, "native dialogs returned: %s" % offenders
