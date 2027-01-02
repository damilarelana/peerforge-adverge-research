"""Merge new packaged defaults into a seeded operator config.

A packaged install cannot write ``/usr/lib/peerforge``, so the launcher seeds a
writable ``config.json`` once and the operator edits that file. Seeding once is
right for preserving edits, but an upgrade that adds or repairs a default would
otherwise never reach an existing install: the stale copy keeps old blocks
missing and old disabled breadth endpoints. This module upgrades that copy
without replacing the operator's own choices.

Rules:

* missing keys are filled recursively from the packaged default;
* a legacy automatic seed (before ``retrieval.query_understanding`` existed)
  has only its old template values repaired: DeepSeek breadth blocks that were
  disabled with no endpoint, the old ``medical`` profile when ``general`` did
  not exist, and the old evaluation-set path;
* a user-edited value (for example a disabled DeepSeek block that already has
  an endpoint, or a different profile) is preserved;
* a non-JSON or non-object config is reported, never overwritten;
* the first write keeps the previous file as ``config.json.bak`` and uses an
  atomic replace so a failed upgrade cannot leave a half-written config.
"""
from __future__ import annotations

import copy
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, Mapping, Tuple


def _deep_fill(target: Dict[str, Any], default: Mapping[str, Any]) -> bool:
    changed = False
    for key, value in default.items():
        if key not in target:
            target[key] = copy.deepcopy(value)
            changed = True
        elif isinstance(target.get(key), dict) and isinstance(value, Mapping):
            if _deep_fill(target[key], value):
                changed = True
    return changed


def _legacy_retrieval_seed(state: Mapping[str, Any]) -> bool:
    retrieval = state.get("retrieval")
    return isinstance(retrieval, dict) and not isinstance(
        retrieval.get("query_understanding"), dict)


def merge_defaults(state: Dict[str, Any], default: Mapping[str, Any]) -> bool:
    """Apply packaged defaults to ``state`` in place; return whether it changed."""
    changed = False
    retrieval = state.get("retrieval")
    default_retrieval = default.get("retrieval") or {}
    if isinstance(retrieval, dict):
        # Old shipped copies had these disabled with a null endpoint. Repair the
        # exact old template in every seeded config, including one that already
        # gained query_understanding from an earlier upgrade; an operator-disabled
        # block that names an endpoint is left alone.
        breadth = retrieval.get("breadth")
        default_breadth = default_retrieval.get("breadth") or {}
        if isinstance(breadth, dict):
            for name in ("deepseek_search", "deepseek_fetch"):
                block = breadth.get(name)
                replacement = default_breadth.get(name)
                if (isinstance(block, dict) and isinstance(replacement, Mapping)
                        and block.get("enabled") is False
                        and not block.get("endpoint")):
                    block.clear()
                    block.update(copy.deepcopy(dict(replacement)))
                    changed = True
        if _legacy_retrieval_seed(state):
            profiles = retrieval.get("profiles")
            had_general = isinstance(profiles, dict) and "general" in profiles
            if (not had_general and str(retrieval.get("profile") or "") == "medical"
                    and "general" in (default_retrieval.get("profiles") or {})):
                retrieval["profile"] = "general"
                changed = True
            eval_block = retrieval.get("eval")
            default_eval = default_retrieval.get("eval") or {}
            if isinstance(eval_block, dict):
                path = str(eval_block.get("eval_set_path") or "")
                replacement_path = str(default_eval.get("eval_set_path") or "")
                if path.startswith("design/spec/audits/") and replacement_path:
                    eval_block["eval_set_path"] = replacement_path
                    changed = True
    matrix = state.get("agent_matrix")
    if isinstance(matrix, dict) and matrix.get("enabled") is True:
        cells = matrix.get("cells")
        workflows = matrix.get("workflows")
        assigned = False
        if isinstance(cells, dict):
            assigned = any(
                isinstance(cell, dict) and str(cell.get("llm") or "").strip()
                for cell in cells.values())
        if not assigned and not (isinstance(workflows, dict) and workflows):
            # An older seed wrote `enabled: true` with every cell unassigned.
            # In authoritative mode that makes the whole pool ineligible, so
            # every AC mode refuses with an empty pool. Restore the packaged
            # legacy default; an operator who later assigns a cell turns the
            # matrix authoritative again.
            matrix["enabled"] = False
            changed = True
    synthesis = retrieval.get("synthesis") if isinstance(retrieval, dict) else None
    if isinstance(synthesis, dict):
        entailment = synthesis.get("entailment")
        default_entailment = ((default_retrieval.get("synthesis") or {})
                              .get("entailment") or {})
        if (isinstance(entailment, dict)
                and entailment.get("abstain_below") == 0.9
                and default_entailment.get("abstain_below") == 0.5):
            # Old shipped default withheld every paragraph below 0.90
            # confidence, turning valid grounded answers into extractive
            # fallbacks. Upgrade the untouched old default to the calibrated
            # 0.50 band.
            entailment["abstain_below"] = 0.5
            changed = True
    if _deep_fill(state, default):
        changed = True
    return changed


def _atomic_write(path: Path, text: str) -> None:
    directory = path.parent
    mode = None
    try:
        mode = path.stat().st_mode & 0o777
    except OSError:
        pass
    handle, temp_name = tempfile.mkstemp(
        prefix=path.name + ".", suffix=".tmp", dir=str(directory))
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        if mode is not None:
            os.chmod(temp_name, mode)
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def ensure_seed(state_path: str | os.PathLike[str],
                default_path: str | os.PathLike[str]) -> Dict[str, Any]:
    """Create or upgrade a seeded config; never raise to the launcher."""
    state = Path(state_path)
    default = Path(default_path)
    result: Dict[str, Any] = {"state": str(state), "changed": False,
                              "created": False, "backup": "", "error": ""}
    try:
        default_doc = json.loads(default.read_text(encoding="utf-8"))
        if not isinstance(default_doc, dict):
            result["error"] = "packaged config is not an object"
            return result
    except (OSError, ValueError) as exc:
        result["error"] = "cannot read packaged config: %s" % exc
        return result
    try:
        raw = state.read_text(encoding="utf-8")
    except FileNotFoundError:
        try:
            _atomic_write(state, json.dumps(default_doc, indent=2) + "\n")
            result.update({"changed": True, "created": True})
        except OSError as exc:
            result["error"] = "cannot seed config: %s" % exc
        return result
    except OSError as exc:
        result["error"] = "cannot read state config: %s" % exc
        return result
    try:
        document = json.loads(raw)
    except ValueError as exc:
        result["error"] = "state config is not valid JSON: %s" % exc
        return result
    if not isinstance(document, dict):
        result["error"] = "state config is not an object"
        return result
    if not merge_defaults(document, default_doc):
        return result
    backup = Path(str(state) + ".bak")
    try:
        if not backup.exists():
            backup.write_text(raw, encoding="utf-8")
            result["backup"] = str(backup)
        _atomic_write(state, json.dumps(document, indent=2) + "\n")
        result["changed"] = True
    except OSError as exc:
        result["error"] = "cannot upgrade config: %s" % exc
    return result


def main(argv: list[str] | None = None) -> int:
    import sys

    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2:
        print("usage: python3 -m adverge.config.bootstrap STATE_CONFIG DEFAULT_CONFIG")
        return 2
    result = ensure_seed(args[0], args[1])
    if result.get("error"):
        print(result["error"], file=sys.stderr)
        return 1
    return 0


__all__ = ["ensure_seed", "merge_defaults", "main"]

if __name__ == "__main__":
    raise SystemExit(main())
