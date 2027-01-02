"""Every rail id has a state in the panel register.

The rail hides a missing module behind one honest disclosure; this test makes
sure that disclosure is the only place an id can disappear. Adding a rail id
without a register row fails here.
"""
from __future__ import annotations

import json
import re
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
NAV = (ROOT / "development" / "code" / "gui" / "frontend" / "nav.js").read_text(encoding="utf-8")
REGISTER = json.loads((ROOT / "development" / "code" / "docs" / "PANEL_REGISTER.json").read_text(encoding="utf-8"))


def rail_ids() -> set[str]:
    block = NAV.split("var RAIL_ORDER = {", 1)[1].split("};", 1)[0]
    return set(re.findall(r'"([a-z0-9-]+)"', block))


def test_every_rail_id_has_a_register_row() -> None:
    rows = {row["id"]: row for row in REGISTER["rows"]}
    missing = sorted(rail_ids() - set(rows))
    extra = sorted(set(rows) - rail_ids())
    assert not missing, "rail ids with no register row: %s" % missing
    assert not extra, "register rows with no rail id: %s" % extra
    bad = [row for row in rows.values()
           if row.get("state") not in ("mounted", "declared-not-built")]
    assert not bad, "unknown panel states: %s" % bad
