"""R-07/R-08/R-09: registry, duplicates, exemptions (new-region gates)."""
from __future__ import annotations

from adverge.paths import checkout_root

# `design/` is checkout-level; resolve it by marker, not by the caller's cwd.
SPEC = checkout_root() / "design/specs/archive/adverge_research_creation_plan_v9.6-spec.md"


def test_no_new_duplicate_parts():
    from tools.spec.registry import GRANDFATHERED_DUPES, build
    reg = build(SPEC)
    assert reg["new_duplicates"] == []
    assert reg["max_part"] == 297
    assert GRANDFATHERED_DUPES.issuperset(
        {9, 142, 165, 180, 199, 200, 202, 206, 211, 212, 213, 214, 283, 284})


def test_v96_inv_defined():
    # Definition = markdown table row (plain or bold) OR `INV-N:` definition
    # (docstrings, prose). Ranges alone do not count.
    import re
    from pathlib import Path
    app = Path(SPEC).read_text(encoding="utf-8").split("<!-- v9.6 APPEND:frag_scion -->", 1)[1]
    rows = set(int(m) for m in re.findall(r"\|\s*(?:\*\*)?INV-(\d+)(?:\*\*)?\s*\|", app))
    docdef = set(int(m) for m in re.findall(r"INV-(\d+)\s*:", app))
    missing = [n for n in range(5011, 5146) if n not in rows | docdef]
    assert missing == [], missing[:10]


def test_new_region_exemptions_clean():
    from tools.spec.exemptions import scan
    rep = scan(SPEC)
    assert rep["new_region_off"] == []
