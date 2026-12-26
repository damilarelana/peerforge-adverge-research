#!/usr/bin/env python3
# adverge/learning/coverage_injection.py — v9.7 PART 289 (INV-5054..5060)
"""
Coverage Injection. Self-contained.
FREEZE-1: read-only wrapper on GENERATE and CRITIQUE prompt construction.
Deterministic: substring check, no regex, no LLM.
"""
from typing import Dict, List, Tuple

def check_coverage(draft: str, contract: Dict) -> List[str]:
    """
    INV-5054: returns list of REQUIRED outputs NOT mentioned in draft.
    INV-5055: substring match, case-insensitive.
    INV-5056: no LLM.
    """
    if not draft or not contract:
        return []
    required = contract.get("output", [])
    if isinstance(required, str):
        required = [required]
    draft_lower = draft.lower()
    missing: List[str] = []
    for req in required:
        r = str(req).strip()
        if not r: continue
        if r.lower() not in draft_lower:
            missing.append(r)
    return missing

def format_coverage_note(agent_id: str, missing: List[str]) -> str:
    """INV-5057: bounded note (≤5 items). INV-5058: advisory only."""
    if not missing:
        return ""
    items = missing[:5]
    return (f"\n# Known Coverage Gap (draft by {agent_id})\n"
            f"This draft does not mention: {', '.join(items)}.\n"
            f"Critique whether these omissions are real defects or acceptable.")
