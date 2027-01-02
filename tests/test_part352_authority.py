"""PART 352: the authority strip counts real records, and says so when it has none."""
import json
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
MAIN = (ROOT / "gui/backend/main.py").read_text(encoding="utf-8")
PANEL = (ROOT / "gui/frontend/research-panel.js").read_text(encoding="utf-8")
CSS = (ROOT / "gui/frontend/density.css").read_text(encoding="utf-8")


def test_t352_01_the_route_counts_records_by_authority_level():
    assert "def _authority_counts()" in MAIN
    assert 'out["authority"] = _authority_counts()' in MAIN
    assert "0 <= level <= 4" in MAIN          # out-of-range is not silently bucketed


def test_t352_02_an_empty_session_is_not_measured_not_five_zeroes():
    start = MAIN.index("def _authority_counts()")
    block = MAIN[start:MAIN.index("def h_research_facts", start)]
    assert '{"status": "not_measured", "counts": counts, "n": 0}' in block
    assert 'return {"status": "measured"' in block


def test_t352_03_the_panel_renders_one_chip_per_level_with_its_count():
    assert "renderAuthority(section, facts.authority)" in PANEL
    assert 'pf-authority-" + level' in PANEL
    assert 'pf-authority-count' in PANEL
    assert 'authority.status !== "measured"' in PANEL


def test_t352_04_every_level_has_a_tone_and_the_level_is_also_text():
    for level in range(5):
        assert ".pf-authority-%d " % level in CSS or ".pf-authority-%d{" % level in CSS
    assert 'chip.appendChild(el("span", "pf-authority-level", level))' in PANEL
    assert ".pf-authority-none" in CSS


def test_t352_05_the_labels_exist_in_both_locales():
    i18n = (ROOT / "gui/frontend/i18n.js").read_text(encoding="utf-8")
    assert i18n.count('"research.facts.authority"') == 2
    for level in range(5):
        assert i18n.count('"research.facts.authority.%d"' % level) == 2


def test_t352_06_the_two_controls_were_built_and_352_3_records_it():
    """The ratchet fired, and this check now guards the closing rather than the
    absence.

    §352.3 declared depth selection and the per-source budget meter "not built"
    and asserted them absent, so a later Part that built one had to update the
    register. PART 353 defined depth, PART 354 wrote it, PART 355 added the
    per-adapter accumulator the meter reads. The register is not deleted — it
    keeps the measurement that justified the delay — but it names the Parts that
    closed it, and the old assertion (`or True`, which could never fail) is gone.
    """
    spec = (CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md").read_text(
        encoding="utf-8")
    assert "## 352.3 What is declared, not built" in spec
    start = spec.index("## 352.3 What is declared, not built")
    block = spec[start:spec.index("## 352.4", start)]
    assert "SUPERSEDED BY PART 356" in block
    for part in ("PART 353", "PART 354", "PART 355"):
        assert part in block, part

    # The two engine concepts the register said were missing now exist: the write
    # path lives with the research routes, the two read facts with the router.
    routes = (ROOT / "gui/backend/research_routes.py").read_text(encoding="utf-8")
    assert "def h_research_depth(body):" in routes        # the write path (353/354)
    assert "def _source_spend():" in MAIN                 # the meter's producer (355)
    assert "def _depth_fact():" in MAIN                   # the fact the surface reads


def test_t352_07_the_strip_label_is_a_key_that_exists():
    """The browser found the strip printing `research.facts.column.authority`."""
    import re
    panel = PANEL
    used = set(re.findall(r't\("(research\.[a-z0-9_.]+)"\)', panel))
    i18n = (ROOT / "gui/frontend/i18n.js").read_text(encoding="utf-8")
    missing = sorted(k for k in used if ('"%s"' % k) not in i18n)
    assert not missing, missing
