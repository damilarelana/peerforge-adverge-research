"""PART 365 §365.4: the composer is the input the rail already promised.

The rail calls the panel "Ask and run" and the hub's first step is "Describe"; before this
Part the panel had no input at all. These tests keep the three things that would make it
decorative again out of the tree: the form must live outside the panel body (which is
re-rendered on every frame), both locales must carry its strings, and the harness must pass.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
HARNESS = CHECKOUT / "design" / "specs" / "audits" / "part365_refimpl" / "ask_composer_test.js"
INDEX = CHECKOUT / "development" / "code" / "gui" / "frontend" / "index.html"
I18N = CHECKOUT / "development" / "code" / "gui" / "frontend" / "i18n.js"


def test_the_composer_harness_passes():
    if shutil.which("node") is None:
        pytest.skip("node is not installed")
    proc = subprocess.run(["node", str(HARNESS), str(ROOT)],
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "SUMMARY: 22/22" in proc.stdout


def test_the_form_is_outside_the_panel_body():
    html = INDEX.read_text(encoding="utf-8")
    panel = html.split('id="panel-research"', 1)[1].split("</section>", 1)[0]
    body_at = panel.index('data-role="body"')
    form_at = panel.index('data-role="ask"')
    assert form_at < body_at, "the form must not be inside the re-rendered body"
    assert '<script src="ask-composer.js"></script>' in html


def test_the_composer_reads_the_catalogue_at_call_time():
    """Mounted before or after i18n.js, the answer must be the same.

    The page loads i18n.js last (as it already does for research-panel.js), so a module
    that captured the catalogue at load time would print key names. `t()` looks it up on
    every call instead, which is why the order does not matter.
    """
    html = INDEX.read_text(encoding="utf-8")
    assert '<script src="i18n.js"></script>' in html
    source = (CHECKOUT / "development" / "code" / "gui" / "frontend" / "ask-composer.js").read_text(encoding="utf-8")
    body = source.split("function t(key, fallback, vars) {", 1)[1].split("\n  }", 1)[0]
    assert "window.PeerForgeI18n" in body


def test_both_locales_carry_every_ask_string():
    source = I18N.read_text(encoding="utf-8")
    en = source.split("en: {", 1)[1].split("fr: {", 1)[0]
    fr = source.split("fr: {", 1)[1]
    keys = [line.split('"')[1] for line in en.splitlines()
            if line.strip().startswith('"research.ask.')]
    assert len(keys) >= 20
    for key in keys:
        assert '"%s"' % key in fr, "missing French string: %s" % key


def test_the_form_offers_the_engines_modes_and_a_category():
    html = INDEX.read_text(encoding="utf-8")
    panel = html.split('id="panel-research"', 1)[1].split("</section>", 1)[0]
    assert 'name="task"' in panel and 'maxlength="20000"' in panel
    assert 'name="mode"' in panel
    assert 'name="category"' in panel and 'value="general"' in panel
    assert 'data-role="ask-stop"' in panel


def test_the_route_it_calls_is_the_one_registered():
    import sys
    sys.path.insert(0, str(CHECKOUT / "development" / "code" / "gui" / "backend"))
    import main as router

    source = (CHECKOUT / "development" / "code" / "gui" / "frontend" / "ask-composer.js").read_text(encoding="utf-8")
    assert 'API = "/api/v3/research"' in source
    for path in ("/api/v3/research/ask", "/api/v3/research/modes",
                 "/api/v3/research/stop", "/api/v3/research/status"):
        assert path in {route["path"] for route in router.ROUTES.values()}, path


def test_the_composer_has_a_run_activity_banner_outside_the_panel_body():
    """A click must leave visible evidence before the stream's next frame.

    The banner is fed by the same status answer the composer already reads; it
    also repaints the pipeline from that answer, and a `run_active` refusal
    names the run and offers to follow it instead of printing one line below
    the fold.
    """
    html = INDEX.read_text(encoding="utf-8")
    panel = html.split('id="panel-research"', 1)[1].split("</section>", 1)[0]
    form_at = panel.index('data-role="ask"')
    activity_at = panel.index('data-role="ask-activity"')
    body_at = panel.index('data-role="body"')
    assert form_at < activity_at < body_at
    source = (CHECKOUT / "development" / "code" / "gui" / "frontend" /
              "ask-composer.js").read_text(encoding="utf-8")
    for symbol in ("paintRunFromStatus", "activityForRefusal",
                   "AdvergeResearchPipeline.fromPayload", "Follow this run"):
        assert symbol in source, symbol
    # The status answer updates the pipeline in the same tick; it must not wait
    # for the panel stream that the comment describes.
    status_block = source.split("function paintRunFromStatus", 1)[1].split(
        "\n  }", 1)[0]
    assert "fromPayload(body)" in status_block
    assert "pf:research-state" in status_block


def test_the_composer_refusal_keeps_the_active_run_actionable():
    source = (CHECKOUT / "development" / "code" / "gui" / "frontend" /
              "ask-composer.js").read_text(encoding="utf-8")
    block = source.split("function activityForRefusal", 1)[1].split("\n  }", 1)[0]
    assert 'run_active' in block
    assert "follow(form, active)" in block
    assert 'data-role", "activity-follow"' in source


def test_mode_options_are_labelled_and_never_equal_their_value():
    """A user picks a mode, not a machine id.

    The option text is the long label followed by cost flags and the floor; the
    value is the canonical id. The static assertions keep a later edit from
    regressing to `row.id + " · …"`, and the payload check proves every ported
    label actually opens with the family name.
    """
    source = (CHECKOUT / "development" / "code" / "gui" / "frontend" / "ask-composer.js").read_text(encoding="utf-8")
    block = source.split("rows.forEach(function (row) {", 1)[1].split("});", 1)[0]
    assert "row.label" in block
    assert 'row.id + " \\u00b7 "' not in block
    assert "option.value = row.id" in block
    assert "option.title = row.contract" in block

    from adverge.modes.registry import PORTED_MODES, modes_payload

    rows = {row["id"]: row for row in modes_payload()}
    for mode in PORTED_MODES:
        assert rows[mode]["label"].startswith("Swarm \u00b7 "), rows[mode]["label"]
        assert rows[mode]["label"] != mode
