"""Config validator extension (purge gate for agent_pool.names).

Absolute path:
    /opt/peerforge

Stdlib only, fail-closed. Validates agent_pool.names via agent_pool validator,
and the optional ``assurance`` block (pipeline assurance gate, pre-PART-379).

The assurance block is *optional and default-off*: a configuration without it
validates exactly as before, and unknown keys are reported but never rejected
(a forward-compatible config must not stop loading).  Validation is available
to the gate (``adverge.assurance.pipeline_gate``) and to callers of
:func:`validate_config`; the loader itself does not validate, so an unknown
top-level key can never break an existing load.
"""

from __future__ import annotations

import os
from pathlib import Path

try:
    from adverge.agent_pool.validator import validate_pool
except Exception:  # pragma: no cover - fallback when package path differs
    validate_pool = None  # type: ignore

#: Keys the assurance gate reads.  Every other key in the block is reported in
#: ``unknown_keys`` and ignored, so a newer build's key cannot break an older
#: one and a typo is visible without being fatal.
ASSURANCE_KEYS = ("enabled", "strict", "artifact_subdir", "claim_file",
                  "main_theorem", "require_axiom_receipt")

_ASSURANCE_BOOLS = ("enabled", "strict", "require_axiom_receipt")


def _relative_path_problem(value: object) -> str:
    """Return a sentence when a configured path is not task-relative-safe."""
    if not isinstance(value, str) or not value.strip():
        return "must be a non-empty string"
    if os.path.isabs(value):
        return "must be a relative path inside the task directory"
    if ".." in Path(value).parts:
        return "must not contain '..' path components"
    return ""


def validate_assurance_block(block: object) -> dict:
    """Validate the optional ``assurance`` configuration block.

    Returns ``{ok, errors, unknown_keys, normalized}``.  ``normalized`` holds
    only the keys that were present and valid, with their declared types, so a
    caller can distinguish "absent" (default applies) from "explicitly false".
    An absent/null block is valid and defaults off.  This function never
    raises and never mutates ``block``.
    """
    if block is None:
        return {"ok": True, "errors": [], "unknown_keys": [], "normalized": {}}
    if not isinstance(block, dict):
        return {"ok": False, "errors": ["assurance must be a JSON object"],
                "unknown_keys": [], "normalized": {}}

    errors: list[str] = []
    normalized: dict = {}
    for key in _ASSURANCE_BOOLS:
        if key not in block:
            continue
        value = block[key]
        if isinstance(value, bool):
            normalized[key] = value
        else:
            errors.append("assurance.%s must be a JSON boolean" % key)

    for key in ("artifact_subdir", "claim_file"):
        if key not in block:
            continue
        value = block[key]
        if value is None and key == "claim_file":
            normalized[key] = None
            continue
        problem = _relative_path_problem(value)
        if problem:
            errors.append("assurance.%s %s" % (key, problem))
        else:
            normalized[key] = value

    if "main_theorem" in block:
        value = block["main_theorem"]
        if value is None:
            normalized["main_theorem"] = None
        elif isinstance(value, str) and value.strip():
            normalized["main_theorem"] = value
        else:
            errors.append("assurance.main_theorem must be a non-empty string or null")

    unknown = sorted(set(block) - set(ASSURANCE_KEYS))
    return {"ok": not errors, "errors": errors,
            "unknown_keys": unknown, "normalized": normalized}


def validate_config(config: dict) -> dict:
    """Validate config dict; explicit errors, no mutation.

    The agent-pool purge gate keeps its historical result shape.  The
    assurance block, when present, is validated with
    :func:`validate_assurance_block`; a malformed block yields
    ``{"ok": False, "error": "invalid_assurance_config", "detail": ...}``.
    """
    if not isinstance(config, dict):
        return {"ok": False, "error": "config_must_be_dict"}
    pool = config.get("agent_pool", {})
    names = pool.get("names", []) if isinstance(pool, dict) else []
    assurance = config.get("assurance")
    if "assurance" in config and assurance is not None:
        assurance_result = validate_assurance_block(assurance)
        if not assurance_result["ok"]:
            return {"ok": False, "error": "invalid_assurance_config",
                    "detail": assurance_result}
    if validate_pool is None:
        # PART 413: the fallback asks the policy module rather than carrying a
        # second copy of the list. `harness_trust` is stdlib-only, so this branch
        # is reachable only if the tree is broken; when it is, the run still
        # refuses the same names instead of silently allowing them.
        from adverge.integrity import harness_trust

        lowered = [str(n) for n in names if isinstance(n, str)]
        for name in lowered:
            found = harness_trust.prohibited_name(name)
            if found:
                return {"ok": False, "error": "banned_agent_in_config",
                        "name": name, "family": found}
        return {"ok": True}
    result = validate_pool(list(names) if isinstance(names, list) else [])
    if not result.get("ok"):
        return {"ok": False, "error": "banned_agent_in_config", "detail": result}
    # PART 413: the pool names are not the only surface a configuration can carry
    # a vendor on. The routing records and any inline `agents` list are checked
    # with the same predicate, because a config-edited route never passes through
    # the provider store and would otherwise be the one door left open.
    from adverge.integrity import harness_trust

    overrides = (config.get("routing_overrides") or {})
    records = [dict(row) for row in (overrides.get("providers") or [])
               if isinstance(row, dict)]
    records.extend(dict(row) for row in (config.get("agents") or [])
                   if isinstance(row, dict))
    hits = harness_trust.validate_records(records)
    if hits:
        return {"ok": False, "error": "banned_agent_in_config",
                "detail": {"ok": False, "error": "banned_agent_in_pool",
                           "violations": hits}}
    return {"ok": True}
