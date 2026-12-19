"""Compare a primary and a secondary checker on the same artifact.

Two checkers with different implementations are useful only when both
actually ran and their verdicts are recorded; a missing secondary checker is
reported ``unavailable`` and can never be counted as agreement.  Each
checker runs in its own fresh copy of the artifact with a clean environment,
so one checker cannot taint the other or the original tree.

Guarantees
----------
* ``agree`` is true only when both commands ran and returned the same
  recognised verdict (``pass`` or ``fail``) with no mutation of their copy.
* A missing executable, a timeout, an empty command, or a checker that
  mutates its copy is listed in ``unavailable`` and ``agree`` is false —
  "unavailable" never becomes "agree".
* Checker identity, command, exit, stdout/stderr tails, duration and copy
  hashes are recorded per checker, so the agreement is auditable.
* No network; every subprocess has a hard timeout and its own temp tree.

Limits
------
* Agreement is evidence of a shared *verdict*, not of correctness: two
  checkers can both be wrong, and two wrappers around the same kernel are
  not independent.  The caller must supply genuinely independent commands.
* The secondary command is trusted as given; this module does not verify it.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from typing import Any, Dict, List, Optional, Sequence

from . import _util

SCHEMA = "adverge.assurance.second_checker/1"


def _normalized_text(text: str, cwd: str, base: str) -> str:
    value = text or ""
    for needle, replacement in ((cwd, "<TREE>"), (base, "<RUN>")):
        if needle:
            value = value.replace(needle, replacement)
    return value


def _empty_receipt(name: str, command: Any, reason: str) -> Dict[str, Any]:
    return {
        "name": name,
        "command": command,
        "available": False,
        "exit": None,
        "verdict": "unavailable",
        "timed_out": False,
        "reason": reason,
        "duration_s": 0.0,
        "stdout_tail": "",
        "stderr_tail": "",
        "artifact_sha256_before": None,
        "artifact_sha256_after": None,
        "changed_paths": [],
    }


def _run_checker(name: str, command: Any, root: str,
                 timeout: float) -> Dict[str, Any]:
    """Run one checker in its own fresh copy; always returns a receipt."""
    if command is None:
        return _empty_receipt(name, None, "no %s checker configured" % name)
    try:
        argv = _util.normalize_command(command)
    except ValueError as exc:
        return _empty_receipt(name, command, "invalid %s command: %s" % (name, exc))
    base = tempfile.mkdtemp(prefix="adverge-second-checker-%s-" % name)
    try:
        tree_dir = os.path.join(base, "tree")
        try:
            _util.copy_fresh_tree(root, tree_dir)
        except OSError as exc:
            return _empty_receipt(name, argv, "cannot copy artifact: %s" % exc)
        before_manifest = _util.tree_manifest(tree_dir)
        before_digest = _util.manifest_digest(before_manifest)
        env = _util.clean_env(os.path.join(base, "env"))
        run = _util.run_command(argv, cwd=tree_dir, env=env, timeout=timeout)
        after_manifest = _util.tree_manifest(tree_dir)
        after_digest = _util.manifest_digest(after_manifest)
        changed = _util.diff_tree_manifest(before_manifest, after_manifest)
        for entry in changed:
            entry["checker"] = name
        if not run["available"]:
            receipt = _empty_receipt(name, argv, run.get("spawn_error") or "checker did not run")
            receipt["timed_out"] = run["timed_out"]
            receipt["duration_s"] = run["duration_s"]
            return receipt
        if run["timed_out"]:
            return {
                "name": name,
                "command": argv,
                "available": False,
                "exit": run["exit"],
                "verdict": "timeout",
                "timed_out": True,
                "reason": run.get("spawn_error") or "timed out",
                "duration_s": run["duration_s"],
                "stdout_tail": _normalized_text(run["stdout_tail"], tree_dir, base),
                "stderr_tail": _normalized_text(run["stderr_tail"], tree_dir, base),
                "artifact_sha256_before": before_digest,
                "artifact_sha256_after": after_digest,
                "changed_paths": changed,
            }
        if changed:
            verdict = "mutated"
            reason = "checker changed its copy; verdict not usable"
        elif run["exit"] == 0:
            verdict = "pass"
            reason = None
        else:
            verdict = "fail"
            reason = "non-zero exit %s" % run["exit"]
        return {
            "name": name,
            "command": argv,
            "available": not changed,
            "exit": run["exit"],
            "verdict": verdict,
            "timed_out": False,
            "reason": reason,
            "duration_s": run["duration_s"],
            "stdout_tail": _normalized_text(run["stdout_tail"], tree_dir, base),
            "stderr_tail": _normalized_text(run["stderr_tail"], tree_dir, base),
            "artifact_sha256_before": before_digest,
            "artifact_sha256_after": after_digest,
            "changed_paths": changed,
        }
    finally:
        shutil.rmtree(base, ignore_errors=True)


def compare(
    artifact_dir: "os.PathLike[str] | str",
    primary: "str | Sequence[str]",
    secondary: Optional["str | Sequence[str]"],
    *,
    timeout: float = 120.0,
) -> Dict[str, Any]:
    """Run both checkers independently and report agreement honestly.

    Returns ``{agree, verdict, primary, secondary, unavailable,
    artifact_sha256}``.  ``verdict`` is ``agreed_pass``, ``agreed_fail``,
    ``disagreement`` or ``unavailable``; ``unavailable`` lists the names of
    checkers that did not produce a usable verdict.
    """
    root = os.path.abspath(os.fspath(artifact_dir))
    missing = not os.path.isdir(root)
    artifact_sha256 = None if missing else _util.manifest_digest(_util.tree_manifest(root))
    if missing:
        primary_receipt = _empty_receipt("primary", primary, "artifact directory does not exist")
        secondary_receipt = _empty_receipt("secondary", secondary,
                                           "artifact directory does not exist")
        return {
            "schema": SCHEMA,
            "agree": False,
            "verdict": "unavailable",
            "primary": primary_receipt,
            "secondary": secondary_receipt,
            "unavailable": ["primary", "secondary"],
            "artifact_sha256": None,
        }
    primary_receipt = _run_checker("primary", primary, root, timeout)
    secondary_receipt = _run_checker("secondary", secondary, root, timeout)
    unavailable: List[str] = []
    if not primary_receipt.get("available"):
        unavailable.append("primary")
    if not secondary_receipt.get("available"):
        unavailable.append("secondary")
    usable = not unavailable
    agree = bool(
        usable
        and primary_receipt["verdict"] == secondary_receipt["verdict"]
    )
    if not usable:
        verdict = "unavailable"
    elif agree and primary_receipt["verdict"] == "pass":
        verdict = "agreed_pass"
    elif agree:
        verdict = "agreed_fail"
    else:
        verdict = "disagreement"
    return {
        "schema": SCHEMA,
        "agree": agree,
        "verdict": verdict,
        "primary": primary_receipt,
        "secondary": secondary_receipt,
        "unavailable": unavailable,
        "any_unavailable": bool(unavailable),
        "artifact_sha256": artifact_sha256,
    }
