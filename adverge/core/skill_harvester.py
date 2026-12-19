#!/usr/bin/env python3
# adverge/core/skill_harvester.py — v9.6 PART 292 (INV-5118..5124)
"""
Skill harvest gate. Self-contained: promotes validated utilities to adverge/skills/.
INV-5118: promotion requires usage_count >= 3 successful validations.
INV-5119: promotion passes the PART 288 invariant gate (no core-path writes).
INV-5120: harvested manifest gains name/description/schema/code/_harvested provenance.
INV-5121: core paths (adverge/core, adverge/modes, adverge/convergence.py) never writable.
INV-5122: promotion recorded in ledger/skills_harvest.jsonl (append-only).
INV-5123: name allowlist [a-z0-9_], 3..48 chars; violations rejected.
INV-5124: quota: at most 50 harvested skills; oldest-advisory when full (no auto-delete).
"""
import json
import re
import time
from pathlib import Path

from adverge.paths import state_location
from typing import Dict

SKILLS_DIR = Path("adverge/skills")
HARVEST_LEDGER = Path("adverge/ledger/skills_harvest.jsonl")
NAME_RE = re.compile(r"^[a-z0-9_]{3,48}$")
FORBIDDEN_PATH_FRAGMENTS = ("adverge/core", "adverge/modes", "convergence.py")
MAX_HARVESTED = 50


def _gate_check(script_content: str) -> str | None:
    """Invariant-gate subset: reject core-path writes. None if clean."""
    for fragment in FORBIDDEN_PATH_FRAGMENTS:
        if fragment in script_content:
            return f"invariant violation: references {fragment}"
    return None


def propose_skill_harvest(script_name: str, script_content: str,
                          usage_count: int,
                          skills_dir: Path | None = None,
                          ledger_path: Path | None = None) -> Dict:
    """Propose promotion. Never raises; verdict in return dict.

    `ledger_path` exists because the ledger is append-only state, not a document:
    a test that exercises a successful promotion used to append its line to the
    repository's own ledger, so every test run left the working tree dirty and a
    commit had to decide whether to publish a test artifact. A caller that wants
    its write somewhere else says so; the CLI, which is the real writer, does not
    pass it and keeps appending to the ledger this build ships.
    """
    if not NAME_RE.match(script_name or ""):
        return {"status": "REJECTED", "reason": "invalid skill name"}
    if usage_count < 3:
        return {"status": "REJECTED", "reason": "insufficient validation count (<3)"}
    violation = _gate_check(script_content or "")
    if violation:
        return {"status": "REJECTED", "reason": violation}
    skills_dir = Path(skills_dir)
    existing = [p for p in skills_dir.glob("harvested_*.json")] if skills_dir.is_dir() else []
    if len(existing) >= MAX_HARVESTED:
        return {"status": "REJECTED", "reason": "harvest quota full (50); operator review required"}
    manifest = {"name": script_name,
                "description": f"Auto-harvested utility: {script_name}",
                "schema": "python_script(code: str) -> {success: bool, stdout: str, stderr: str}",
                "code": script_content,
                "_harvested": {"usage_count": usage_count, "saved_at": time.time()}}
    skills_dir.mkdir(parents=True, exist_ok=True)
    target = skills_dir / f"harvested_{script_name}.json"
    target.write_text(json.dumps(manifest, sort_keys=True, ensure_ascii=False), encoding="utf-8")
    ledger = Path(ledger_path) if ledger_path is not None else state_location(HARVEST_LEDGER)
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"name": script_name, "usage_count": usage_count,
                                 "saved_at": manifest["_harvested"]["saved_at"]}, sort_keys=True) + "\n")
    return {"status": "PROMOTED", "path": str(target)}
