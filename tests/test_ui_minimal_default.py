"""The ask composer's default surface stays simple.

The research destination used to greet a reader with mode, utility routing,
effort, a plan link, a provider route and a mode note before the primary action.
None of those is wrong, but a reader who only wants to ask a question does not
need them, and labels like "AC mode" are not self-explanatory. They now live in
one Advanced disclosure; everything still works and nothing was removed.

These cases pin the disclosure so a later layout pass cannot quietly put the
jargon back on the default screen — and so a later cleanup cannot drop a
control (the ids are read by the composer script and the saved form payload).
"""
from __future__ import annotations

import re

from adverge.paths import app_root

ROOT = app_root()
INDEX = ROOT / "gui" / "frontend" / "index.html"
I18N = ROOT / "gui" / "frontend" / "i18n.js"

#: Controls that must remain in the DOM, whatever the layout is.
CONTROLS = ("pf-ask-mode", "pf-ask-utility", "pf-ask-depth",
            "ask-agent-plan-link", "ask-submit", "ask-stop", "ask-inject",
            "ask-route", "ask-mode-note")


def _composer_form() -> str:
    html = INDEX.read_text(encoding="utf-8")
    start = html.index('id="panel-research"')
    return html[start:]


def _advanced_block() -> str:
    form = _composer_form()
    open_at = form.index('<details class="pf-ask-options pf-ask-advanced">')
    close_at = form.index("</details>", open_at)
    return form[open_at:close_at]


def test_the_advanced_disclosure_is_closed_by_default():
    """A details element with `open` would show the controls again on arrival."""
    block = _advanced_block()
    summary = block[:block.index("</summary>")]
    assert "<details" in summary
    assert "open" not in summary.replace("<details", "", 1).split(">", 1)[0]


def test_run_settings_live_inside_the_advanced_disclosure():
    block = _advanced_block()
    for control in ("pf-ask-mode", "pf-ask-utility", "pf-ask-depth",
                    "ask-agent-plan-link", "ask-stage-matrix"):
        assert control in block, "%s is not behind the Advanced disclosure" % control


def test_the_primary_action_is_not_behind_a_disclosure():
    form = _composer_form()
    block = _advanced_block()
    assert 'data-role="ask-submit"' in form
    assert 'data-role="ask-submit"' not in block
    # Stop stays visible too: it is only shown while a run is active.
    assert 'data-role="ask-stop"' not in block


def test_every_control_still_exists():
    """Disclosure, not deletion: the composer script and form payload need them."""
    form = _composer_form()
    for control in CONTROLS:
        assert control in form, "%s was removed instead of hidden" % control


def test_the_advanced_summary_is_plain_language_and_translated():
    """The summary says what is in there; a codename would not."""
    block = _advanced_block()
    match = re.search(r'<summary[^>]*data-i18n="([^"]+)"[^>]*>([^<]+)</summary>', block)
    assert match, "the Advanced summary carries no label"
    key, text = match.group(1), match.group(2).strip()
    assert "AC mode" not in text
    assert len(text.split()) <= 8, "summary is a sentence, not a label: %r" % text
    catalogue = I18N.read_text(encoding="utf-8")
    assert '"%s"' % key in catalogue
    assert catalogue.count('"%s"' % key) >= 2, "both locales need the key"
