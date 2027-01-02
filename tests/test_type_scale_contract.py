"""The cross-application type scale (CANONICAL-TYPE-SCALE v1).

Every application imports the same token file and maps its local role names
onto it. The ramp is closed: a surface may choose a role, but it may not
invent a size. This test reads the bytes, not a paraphrase.
"""
from __future__ import annotations

import re
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
GUI = ROOT / "gui/frontend"
TOKENS = GUI / "pf-tokens.css"
MAIN = GUI / "density.css"
RAMP = {9, 10, 11, 12, 13, 14, 16, 18, 20, 21, 22}
EXPECTED = {
    "--pf-c-micro": "9px", "--pf-c-label": "10px", "--pf-c-control": "11px",
    "--pf-c-card-title": "11px", "--pf-c-small": "12px", "--pf-c-body": "13px",
    "--pf-c-title": "14px", "--pf-c-subhead": "16px",
    "--pf-c-page-title": "18px", "--pf-c-kpi": "20px", "--pf-c-hero": "21px",
    "--pf-c-display": "22px",
}


def test_the_canonical_file_is_present_and_complete():
    text = TOKENS.read_text(encoding="utf-8")
    assert text.startswith("/* CANONICAL-TYPE-SCALE v1")
    for name, value in EXPECTED.items():
        assert re.search(r"%s:\s*%s;" % (re.escape(name), re.escape(value)), text), name


def test_the_main_stylesheet_imports_the_canonical_file():
    text = MAIN.read_text(encoding="utf-8")
    assert '@import url("./pf-tokens.css");' in text
    assert text.index("@import") < text.index(":root")


def test_local_roles_are_aliases_not_literals():
    text = MAIN.read_text(encoding="utf-8")
    for role in ["--pf-fs-micro","--pf-fs-small","--pf-fs-body","--pf-fs-title","--pf-fs-h1"]:
        assert re.search(r"%s:\s*var\(--pf-c-" % re.escape(role), text), role


def test_no_surface_invents_a_font_size():
    offenders = []
    for path in sorted(GUI.rglob("*.css")):
        if "vendor" in path.parts:
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for match in re.finditer(r"font-size:\s*([\d.]+)px", line):
                value = float(match.group(1))
                if value not in RAMP:
                    offenders.append("%s:%d %spx" % (path.name, number, match.group(1)))
    assert not offenders, offenders[:8]



def test_no_token_has_a_second_fallback_size():
    """A `var(--pf-fs-*, 10.5px)` is a second size that ships when the token
    misses. The console had 116 of them; the measured result was a mix of 9.5,
    10.5 and 15 px beside the token's 9, 10 and 14. The fallback is deleted."""
    offenders = []
    for path in sorted(GUI.rglob("*.css")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for match in re.finditer(r"var\(--pf-fs-[^)]*,[^)]*\)", line):
                offenders.append("%s:%d %s" % (path.name, number, match.group(0)))
    assert not offenders, offenders[:8]


def test_every_font_size_is_a_role_or_inherit():
    allowed = re.compile(r"font-size:\s*(var\(--pf-fs-[a-z0-9-]+\)|inherit)\s*;")
    offenders = []
    for path in sorted(GUI.rglob("*.css")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if "font-size:" not in line:
                continue
            if not allowed.search(line):
                offenders.append("%s:%d %s" % (path.name, number, line.strip()))
    assert not offenders, offenders[:8]


def test_no_inline_type_size_in_the_console_markup_or_scripts():
    offenders = []
    for path in sorted(list(GUI.glob("*.js")) + list(GUI.glob("*.html"))):
        # The document-style engine emits a *printed document* stylesheet, not
        # console markup: its type sizes are the document's typography (pt/em on
        # paper), not the console's token ramp. It is the only such file.
        if path.name == "pf-doc-style.js":
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"fontSize\s*:|font-size\s*:", line):
                offenders.append("%s:%d" % (path.name, number))
    assert not offenders, offenders[:8]


def test_the_stage_matrix_uses_the_control_grammar():
    style = (GUI / "style.css").read_text(encoding="utf-8")
    block = style.split(".pf-stage-row select {", 1)[1].split("}", 1)[0]
    assert "font-size: var(--pf-fs-small)" in block
    assert "padding: 4px 24px 4px 8px" in block
    assert "min-height: 26px" in block
    row = style.split(".pf-stage-row {", 1)[1].split("}", 1)[0]
    assert "gap: 6px" in row and "min-height: 26px" in row
