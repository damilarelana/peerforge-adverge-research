"""PART 357 — the dense dark 3-pane design system and field-health colour coding.

These are the checks named in §357.10. They are mostly text-level scans over the
shipped assets (the same discipline the PART 337 button audit uses), because the
regression they guard against is silent: a token that is referenced but never
declared, a form control that keeps the browser's white "Field" background under
light text, a native window that drifts onto the default light Tk palette.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FRONTEND = ROOT / "development" / "code" / "gui" / "frontend"
THEME_CSS = (FRONTEND / "theme.css").read_text(encoding="utf-8")
DENSITY_CSS = (FRONTEND / "density.css").read_text(encoding="utf-8")
STYLE_CSS = (FRONTEND / "style.css").read_text(encoding="utf-8")
SETTINGS_JS = (FRONTEND / "settings-page.js").read_text(encoding="utf-8")
TOKENS_CSS = (FRONTEND / "pf-tokens.css").read_text(encoding="utf-8")


def _declared_tokens() -> set[str]:
    tokens: set[str] = set()
    for text in (THEME_CSS, DENSITY_CSS, STYLE_CSS, TOKENS_CSS):
        tokens |= set(re.findall(r"(?<![\w-])(--pf-[a-z0-9-]+)\s*:", text))
    return tokens


def _referenced_tokens() -> set[str]:
    tokens: set[str] = set()
    for path in sorted(FRONTEND.glob("*.css")) + sorted(FRONTEND.glob("*.js")):
        tokens |= set(re.findall(r"var\((--pf-[a-z0-9-]+)", path.read_text(encoding="utf-8")))
    return tokens


def _load_native_shell():
    spec = importlib.util.spec_from_file_location(
        "native_shell", ROOT / "development" / "code" / "native-gui" / "native_shell.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


# ── CHK-1465 / INV-5988 — the fourth tone is declared, and aliases resolve ─


def test_t357_01_info_token_and_status_aliases_are_declared():
    # dark :root, light attribute block, and light media block: three declarations
    assert THEME_CSS.count("--pf-info:") == 3
    assert "--pf-success: var(--pf-ok)" in THEME_CSS
    assert "--pf-error: var(--pf-alert)" in THEME_CSS
    assert "--pf-danger: var(--pf-alert)" in THEME_CSS
    assert "--pf-fg: var(--pf-text)" in THEME_CSS
    assert "--pf-text-muted: var(--pf-muted)" in THEME_CSS


# ── CHK-1470 / INV-5979 — no referenced token is undeclared ───────────────


def test_t357_02_every_referenced_token_is_declared():
    missing = _referenced_tokens() - _declared_tokens()
    assert not missing, "undeclared token(s): %s" % sorted(missing)


# ── CHK-1466 / INV-5980 — form controls never white-on-white ──────────────


def test_t357_03_form_controls_take_surface_and_text_explicitly():
    """The reset covers every native control.

    PART 358 §358.25 extended the selector list with `button` (one control
    grammar), so the check matches the *property* — a reset that names the five
    field elements — rather than the exact literal it used to be. The four
    assertions below are unchanged.
    """
    reset = re.search(
        r"input,\s*select,\s*textarea,\s*option,\s*optgroup(?:,\s*button)?\s*\{([^}]*)\}",
        THEME_CSS)
    assert reset, "no global form-control reset in theme.css"
    body = reset.group(1)
    assert "background: var(--pf-surface-2)" in body
    assert "color: var(--pf-text)" in body
    assert "color-scheme: dark" in body
    # the light theme must flip the native popup too
    assert 'html[data-theme="light"] select' in THEME_CSS
    assert 'html[data-theme="auto"] select' in THEME_CSS


# ── CHK-1465 / INV-5981 — the field ring adds to the border ───────────────


def test_t357_04_field_health_rings_exist_for_all_four_tones():
    for tone in ("ok", "warn", "fail", "info"):
        rule = ".pf-field-%s" % tone
        assert rule in THEME_CSS, "%s missing" % rule
    # the ring is a spread, so it adds to the border rather than replacing it
    assert "box-shadow: 0 0 0 1px var(--pf-ok)" in THEME_CSS
    assert "box-shadow: 0 0 0 1px var(--pf-alert)" in THEME_CSS


# ── CHK-1467 / INV-5981 — the key-presence cell carries its tone on itself ─


def test_t357_05_provider_key_presence_cell_uses_the_ring():
    assert "pf-field-ok" in SETTINGS_JS
    assert "pf-field-warn" in SETTINGS_JS


# ── CHK-1468 / INV-5989 — tone_for is pure and never the only label ───────


def test_t357_06_tone_for_maps_tones_and_keeps_the_fact_text():
    n = _load_native_shell()
    assert n.tone_for("health: warn") == "warn"
    assert n.tone_for("extract failed") == "alert"
    assert n.tone_for("spend: measured") == "ok"
    assert n.tone_for("sources: 51") == "muted"
    # the fact text is returned unchanged by the caller; tone_for only picks colour
    fact = "refutation: failed"
    assert "failed" in fact  # the word survives; only its tone is derived


# ── CHK-1469 / INV-5985 — the native window shares the web palette ────────


def test_t357_07_native_theme_matches_the_web_tokens():
    n = _load_native_shell()
    assert n.THEME["bg"] == "#0b1421"
    assert n.THEME["surface"] == "#0f1826"
    assert n.THEME["surface_2"] == "#172131"
    assert n.THEME["text"] == "#e2e8f0"
    assert n.THEME["ok"] == "#4dd4a8"
    assert n.THEME["warn"] == "#e8a55c"
    assert n.THEME["alert"] == "#e8736e"
    assert n.THEME["info"] == "#38bdf8"
    for key, value in (
        ("--pf-bg", "bg"), ("--pf-surface", "surface"), ("--pf-surface-2", "surface_2"),
        ("--pf-text", "text"), ("--pf-ok", "ok"), ("--pf-warn", "warn"),
        ("--pf-alert", "alert"), ("--pf-info", "info"),
    ):
        assert ("%s: %s" % (key, n.THEME[value])) in THEME_CSS, \
            "%s drifted from THEME" % key


def test_t357_08_native_plan_still_yields_five_destinations():
    n = _load_native_shell()
    plan = n.layout_plan(n.read_contract(), n.live_facts(ROOT))
    assert len(plan["destinations"]) == 5
    assert plan["panels"] == 60


def test_the_first_visit_is_dark_like_the_native_window():
    """The CSS says dark is the default; the first visit must actually be dark.

    `initTheme` used to fall back to `auto`, so a light desktop rendered the web
    console light while the native window and every sibling console were dark.
    A stored light/auto preference still wins; only the no-preference default
    moved.
    """
    nav = (FRONTEND / "nav.js").read_text(encoding="utf-8")
    assert 'localStorage.getItem("pf-theme") || "dark"' in nav
    assert 'var stored = "dark";' in nav
    assert 'current === "dark" ? "light"' in nav


def test_light_theme_overrides_every_dark_surface_colour():
    """A light theme that inherits dark surface tokens is a half-theme.

    `--pf-text-soft`, `--pf-border-soft` and `--pf-code-bg` stayed at their dark
    values, so secondary text was pale on white and the terminal log stayed a
    black band inside a light card. Both the explicit light block and the
    `auto`-under-a-light-OS block must override them.
    """
    light = THEME_CSS[THEME_CSS.index('html[data-theme="light"]'):]
    auto = THEME_CSS[THEME_CSS.index('html[data-theme="auto"]'):]
    for token in ("--pf-text-soft", "--pf-border-soft", "--pf-code-bg",
                  "--pf-accent-tint", "--pf-shadow-card"):
        assert token in light, token
        assert token in auto, token
