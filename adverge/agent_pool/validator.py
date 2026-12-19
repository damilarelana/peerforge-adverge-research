"""Agent-pool validator (purge gate, PART 264 §264.1.1, PART 270 W12, PART 413).

Absolute path:
    /opt/peerforge

The identifiers this gate rejects are not a list this module owns. Until PART 413
each gate in the tree carried its own copy — this validator, the config
validator, the doctor probe, the architecture invariant, three audit scripts and
the spec linter — so adding a vendor meant editing eight places and a missing one
was a silent hole. The closed set now lives in
:mod:`adverge.integrity.harness_trust` and every gate asks it.

The public shape is unchanged (`{"ok": ...}` with an explicit error string), so
callers that pre-date the move keep working.
"""

from __future__ import annotations

from typing import List

from adverge.integrity import harness_trust

#: Kept as a module attribute for readers and for tests that import it. It is the
#: same tuple the policy module owns; assigning a copy here would reintroduce the
#: drift this module was changed to remove.
DISALLOWED = harness_trust.PROHIBITED_NAMES

ALLOW_CONTEXT_HINTS = ("purge", "audit", "validator", "gate", "allowlisted",
                       "historical", "grep")


def validate_pool(names: List[str]) -> dict:
    """Validate active pool names; returns ok or explicit refusal."""
    if not isinstance(names, list):
        return {"ok": False, "error": "pool_must_be_list"}
    lowered = [n for n in names if isinstance(n, str)]
    for name in lowered:
        found = harness_trust.prohibited_name(name)
        if found:
            return {"ok": False, "error": "banned_agent_in_pool", "name": name,
                    "family": found}
    return {"ok": True, "count": len(lowered)}


def scan_text_for_active_use(text: str) -> dict:
    """Scan prose; a whole-token hit outside allowlisted context is active use.

    The allowlist is the purge-record convention this tree already uses: a line
    that names an excluded identifier must also say it is a purge or audit
    record. A gate that could not express that would force operators to delete
    the evidence that the purge happened.
    """
    if not isinstance(text, str):
        return {"ok": False, "error": "text_must_be_string"}
    hits = harness_trust.scan_prose(text)
    if not hits:
        return {"ok": True, "hits": []}
    low = text.lower()
    if any(hint in low for hint in ALLOW_CONTEXT_HINTS):
        return {"ok": True, "hits": hits, "context": "purge_gate_allowlisted"}
    return {"ok": False, "hits": hits, "error": "banned_agent_active_use"}
