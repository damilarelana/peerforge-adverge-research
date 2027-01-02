"""PART 398: the console audit closure.

These are the repository-level gates for the eight defects repaired in the
real-browser pass. They assert the exact seams the browser measured, not a
second description of them.
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
FRONTEND = CHECKOUT / "development" / "code" / "gui" / "frontend"


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_the_composer_knows_a_finished_chain_is_terminal():
    source = _read("gui/frontend/ask-composer.js")
    block = source.split("var TERMINAL = [", 1)[1].split("];", 1)[0]
    for word in ("completed", "failed", "halted", "error", "absent", "cancelled",
                 "no_lift", "no_improvement", "aborted", "interrupted",
                 "skipped", "stopped"):
        assert '"%s"' % word in block, word
    # The terminal branch still owns the unlock; a terminal phase must not leave
    # the submit button relabelled as the injection verb.
    assert "if (TERMINAL.indexOf(phase) >= 0)" in source
    assert "showInject(form, false);" in source


def test_the_composer_status_is_a_sentence_not_an_uppercase_badge():
    style = _read("gui/frontend/style.css")
    block = style.split('.pf-ask [data-role="ask-status"] {', 1)[1].split("}", 1)[0]
    assert "text-transform: none" in block
    assert "display: block" in block
    assert "border: 0" in block
    assert "font-size: var(--pf-fs-small)" in block


def test_a_drilldown_draws_its_own_inspector():
    shell = _read("gui/frontend/shell.js")
    assert "if (this.drilldown) { this.selected = this.drilldown; }" in shell
    assert "if (this.drilldown) { this.renderInspector(this.drilldown, destination.id); }" in shell
    assert "|| this.drilldown === panelId" in shell
    assert "this.renderInspector(panelId, destination);\n      return true;" in shell


def test_the_mode_note_names_the_loop_and_the_chain():
    index = _read("gui/frontend/index.html")
    i18n = _read("gui/frontend/i18n.js")
    assert 'data-role="ask-mode-note"' in index
    assert '"research.ask.mode_note"' in i18n
    en = i18n.split("en: {", 1)[1].split("fr: {", 1)[0]
    fr = i18n.split("fr: {", 1)[1]
    assert '"research.ask.mode_note"' in en and '"research.ask.mode_note"' in fr
    note = index.split('data-role="ask-mode-note"', 1)[1].split("</p>", 1)[0]
    assert "hidden" in note
    assert 'title="Mode, effort, agents"' in index


def test_the_matrix_payload_merges_the_provider_seam():
    sys.path.insert(0, str(CHECKOUT / "development" / "code" / "gui" / "backend"))
    import membership_routes as routes  # noqa: E402

    config = {
        "agent_matrix": {
            "enabled": True, "revision": 2, "workflows": {},
            "cells": {"opencode": {"harness": "opencode", "llm": "deepseek",
                                   "enabled": True, "notes": "", "updated_at": 0.0}},
        }
    }
    # The matrix reads the effective records: saved rows plus the packaged
    # policy defaults. The seam is patched at that function, which is the one
    # `membership_routes` calls.
    seam = [{"id": "deepseek", "provider": "deepseek", "model": "deepseek-flash"}]
    with patch.object(routes, "_config", return_value=config), \
            patch("adverge.routing.provider_store.effective_records",
                  return_value=seam):
        status, payload = routes.h_matrix({})
    assert status == 200
    providers = payload["payload"]["providers"]
    assert providers == [{"id": "deepseek", "provider": "deepseek",
                          "model": "deepseek-flash"}]
    assert payload["payload"]["cells"][0]["llm"] == "deepseek"


def test_a_matrix_save_invalidates_the_config_cache(tmp_path):
    from adverge.matrix.cells import MatrixState

    state = MatrixState.from_config({
        "agent_matrix": {
            "enabled": True, "revision": 1, "workflows": {},
            "cells": {"opencode": {"harness": "opencode", "llm": "deepseek",
                                   "enabled": True, "notes": "", "updated_at": 0.0}},
        }
    })
    state.assign("opencode", "amd")
    calls = []
    with patch("adverge.config.loader.clear_config_cache", side_effect=lambda: calls.append(1)):
        state.save(tmp_path / "config.json")
    assert calls == [1]


def test_a_decision_requires_an_active_run():
    source = _read("gui/frontend/agents-panels.js")
    start = source.index("function decideAction")
    block = source[start:start + 2500]
    assert "var run = data.active_run;" in block
    assert "data.last_run || data.active_run" not in block
    assert 'action === "resume"' in block
    assert "No active run" in block


def test_field_labels_and_inspector_values_are_not_smaller_than_their_role():
    style = _read("gui/frontend/style.css")
    density = _read("gui/frontend/density.css")
    assert ".pf-ask-row label { color: var(--pf-muted); font-size: var(--pf-fs-small); }" in style
    assert "font-size: var(--pf-fs-small);\n  text-align: right;" in density
    assert ".pf-ask-options label { display: block; margin-top: 0.3rem; color: var(--pf-muted); font-size: var(--pf-fs-small); }" in style


def test_the_control_grammar_is_restored_in_the_palette_and_settings():
    style = _read("gui/frontend/style.css")
    density = _read("gui/frontend/density.css")
    palette = style.split(".pf-palette-input {", 1)[1].split("}", 1)[0]
    assert "padding: 4px 8px" in palette and "min-height: 26px" in palette
    for block in (".pf-set-tab {", ".pf-set-search {", ".pf-prov-input {",
                  ".pf-prov-save,", ".pf-rec-harness {"):
        text = density.split(block, 1)[1].split("}", 1)[0]
        assert "padding: 4px" in text, block
    assert ".pf-rec-subset-select {" in density
    subset = density.split(".pf-rec-subset-select {", 1)[1].split("}", 1)[0]
    assert "padding: 4px 24px 4px 8px" in subset


def test_the_design_system_documents_the_canonical_ramp():
    doc = _read("docs/design_system.md")
    assert "| `--pf-fs-micro` | 10 px |" in doc
    assert "| `--pf-fs-small` | 12 px |" in doc
    assert "| `--pf-fs-control` | 13 px |" in doc
    assert "| `--pf-fs-body` | 14 px |" in doc
    assert "| `--pf-fs-title` | 16 px |" in doc
    assert "| `--pf-fs-h1` | 21 px |" in doc
    assert "9.5 px" not in doc
    assert "10.5 px" not in doc
    assert "12.5 px" not in doc


def test_api_links_open_a_reader_instead_of_navigating():
    """The native window showed raw settings JSON after an inspector click.

    `linkRow` must be a button, and the response must be rendered in the
    in-app dialog; an anchor to /api/ replaces the whole console.
    """
    shell = _read("gui/frontend/shell.js")
    block = shell.split("function linkRow(parent, label, href)", 1)[1].split("function apiReader", 1)[0]
    assert 'doc.createElement("button")' in block
    assert 'line.href = href' not in block
    assert "openApiReader(href, label)" in block
    assert "function openApiReader(href, label)" in shell
    style = _read("gui/frontend/style.css")
    assert ".pf-api-reader" in style
    assert ".pf-api-reader-body" in style
