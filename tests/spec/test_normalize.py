"""R-03/R-05: materialization operators (spec §210.12, INV-3030/3034)."""
from __future__ import annotations

from adverge.paths import checkout_root
from tools.spec.normalize import (classify_js, extract_fenced, normalize_js,
                                  parse_jsonc, report)

# `design/` is checkout-level; resolve it by marker, not by the caller's cwd.
SPEC = checkout_root() / "design/specs/archive/adverge_research_creation_plan_v9.6-spec.md"
NEW_AT = 153048  # v9.6 append region starts here; history stays frozen


def test_js_operator_tables_untouched():
    assert normalize_js("`x${a | | 0}y`") == "`x${a || 0}y`"
    assert normalize_js("| a | b |") == "| a | b |"
    assert normalize_js("a || b") == "a || b"


def test_js_operator_fixtures():
    cls, _ = classify_js(["const x = a | | 0;"])
    assert cls == "pipe-only"
    cls, _ = classify_js(["const x = a || 0;"])
    assert cls == "parseable"


def test_v96_region_js_clean():
    blocks = extract_fenced(SPEC)
    bad = []
    for lang, ln, body in blocks:
        if lang == "javascript" and ln >= NEW_AT:
            cls, detail = classify_js(body)
            if cls not in ("parseable", "pipe-only"):
                bad.append((ln, cls, detail))
    assert bad == []


def test_v96_region_python_clean():
    import ast
    blocks = extract_fenced(SPEC)
    bad = [ln for lang, ln, body in blocks
           if lang == "python" and ln >= NEW_AT
           for _ in [0] if _try_parse(body) is False]
    assert bad == []


def _try_parse(body):
    import ast
    try:
        ast.parse("\n".join(body))
        return True
    except SyntaxError:
        return False


def test_jsonc_tolerant_parser():
    assert parse_jsonc('{"a": 1,}') == {"a": 1}
    assert parse_jsonc('{"a": 1} // comment') == {"a": 1}


def test_report_shape():
    rep = report(SPEC)
    assert set(("js", "python", "json", "yaml", "jsonc", "jsonl")) <= set(rep)
    assert rep["js"].get("parseable", 0) >= 29
