"""PART 349 §349.14: the three new facts have a route, and an absent report is a
state rather than a zero."""
import json
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
MAIN = (ROOT / "gui/backend/main.py").read_text(encoding="utf-8")


def test_t349_28_the_route_is_registered():
    assert '"/api/v3/research/facts"' in MAIN
    assert '"research_facts": {"method": "GET"' in MAIN


def test_t349_29_the_handler_reports_a_state_for_each_fact():
    assert "not_measured" in MAIN and "unreadable" in MAIN
    assert "never a zero" in MAIN


def test_t349_30_the_target_uses_the_cli_reader():
    assert "_cli._status_from_files" in MAIN
