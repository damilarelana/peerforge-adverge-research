#!/usr/bin/env python3
"""`swarm_sequential` chain runner (plan v1.5 §6.3–§6.9, invariants SEQ-1..SEQ-19).

One task, one tree, one harness per pass, committed between passes. No harness
repeats; the chain is bounded by the active pool.

Shape of one run (plan §6.4)::

    resolve (strict request, expectations) -> validate -> acquire a chain slot
    -> snapshot operator HEAD -> clean-check -> create branch seq/<id>
    -> baseline verify in a worktree at the base commit
    for n in 1..N:
        stop file / chain wall clock / health / operator HEAD / branch tip / .git hashes
        create worktree (detached at the last accepted commit)
        write prompt (step 1: system prompt + task; steps 2..N: + pinned handoff block)
        spawn exactly one agent (cwd = worktree)
        verify (cwd = worktree, report outside it), tamper-classify
        decide (accepted | rejected_regression | no_change | failed | skipped)
        clear the index, stage only the step pathspec, assert it, commit
        advance the branch only on accept/keep; set the retention ref; remove the worktree
    winner = the step that owns the head -> records -> release the slot

Design rules this module keeps:

*   The operator's branch and HEAD are never moved. The chain creates
    ``seq/<task_id>`` without checking it out and runs every step in a detached
    per-step worktree under the gitignored ``tasks/`` tree.
*   The runner commits, the agent does not. Every runner git call disables
    hooks, fsmonitor and global config, and supplies a recorded identity.
*   A refusal is a returned dict with a named ``E_SEQ_*`` code and zero spawns;
    an expected condition never raises out of :func:`run`.
*   An unverified step is `unverified`, never `passed`; a verifier that cannot
    start or times out aborts with ``E_SEQ_VERIFY_UNAVAILABLE``.

Explicitly not provided: the worktree is a commit boundary, not a filesystem or
network sandbox (plan §6.5). The docs record that limitation rather than
implying isolation.

Signals (§6.5 rule 7): SIGINT/SIGTERM installs an abort flag when the runner is
in the main thread, and the flag is checked at every step boundary and at two
safe points around the spawn (immediately before it and immediately after it
returns). A running spawn is **not** killed by the flag: it stays bounded by the
step timeout, which is itself clamped by the remaining chain clock, and the
abort is taken at the next safe point. The normal cleanup path then removes the
worktree(s), releases the chain slot and returns `status: aborted`,
`stop_reason: cancelled`. Previous handlers are restored in a `finally`.

Per-step call ceiling (§6.2): `step_max_agent_calls` is validated and recorded,
but a sequential step spawns exactly one agent, so the per-step share cap cannot
bind below 1; the chain-level `max_agent_calls` from the session is enforced at
each spawn. That asymmetry is a property of the mode, not an unarmed ceiling.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from adverge.agents.registry import (
    AgentRegistry,
    AgentSpec,
    Invocation,
    invocation_for,
    load_registry,
    provider_for_harness,
)
from adverge.matrix.cells import DEFAULT_WORKFLOW, MatrixState
from adverge.runner import baseline as baseline_mod
from adverge.runner import chain_lock, context_plan, handoff
from adverge.runner.engine import spawn_member

MODE = "swarm_sequential"
SCHEMA_VERSION = 1

#: Chain statuses (plan §6.8). Seven values, no synonyms.
STATUSES = ("completed", "no_lift", "no_improvement", "skipped",
            "aborted", "failed", "interrupted")
#: Stop reasons (plan §6.8). `None` means the planned sequence end was reached.
STOP_REASONS = ("stop_rule", "regression_abort", "commit_failed", "git_violation",
                "operator_moved", "chain_timeout", "worktree_failed", "budget",
                "step_budget", "cancelled", "health_skipped", "stale",
                "contract_invalid", None)
#: Step decisions (plan §6.4).
DECISIONS = ("accepted", "rejected_regression", "no_change", "failed", "skipped")
#: Step lift values (plan §6.13).
LIFTS = ("improved", "regressed", "flat", "unknown", "no_change",
         "skipped", "failed")

#: The complete v1 refusal/abort vocabulary (plan §6.3, 24 codes).
ERROR_CODES = (
    "E_SEQ_EMPTY", "E_SEQ_USE_SOLO", "E_SEQ_POOL_TOO_SMALL", "E_SEQ_TOO_LONG",
    "E_SEQ_POOL_EXHAUSTED", "E_SEQ_DUPLICATE_HARNESS", "E_SEQ_UNKNOWN_AGENT",
    "E_SEQ_INACTIVE_HARNESS", "E_SEQ_BAD_CONFIG", "E_SEQ_EXPECTATIONS_CHANGED",
    "E_SEQ_BASELINE_ADAPTER", "E_SEQ_MIXED_BACKEND", "E_SEQ_UNHEALTHY",
    "E_SEQ_DIRTY_TREE", "E_SEQ_BRANCH_EXISTS", "E_SEQ_INVALID_TASK_ID",
    "E_SEQ_WORKTREE_FAILED", "E_SEQ_VERIFY_UNAVAILABLE", "E_SEQ_COMMIT_FAILED",
    "E_SEQ_GIT_VIOLATION", "E_SEQ_OPERATOR_MOVED", "E_SEQ_STALE_RUN",
    "E_SEQ_NOTHING_TO_APPLY", "E_SEQ_APPLY_HEAD_MOVED",
    # PART 413: the excluded vendor. A chain edits a real worktree, so this is the
    # highest-consequence place the refusal has to exist.
    "E_SEQ_PROHIBITED_HARNESS",
)

#: Per-run settings (plan §6.2 defaults).
DEFAULT_SETTINGS: Dict[str, Any] = {
    "sequence": None,
    "on_regression": "revert",
    "on_step_error": "skip",
    "on_unhealthy": "skip",
    "on_unhealthy_at_launch": "refuse",
    "commit_prefix": "seq",
    "max_steps": None,
    "stop_on_no_lift": False,
    "stop_after": 2,
    "require_uniform_backend": True,
    "step_timeout_s": 1800,
    "verify_timeout_s": 900,
    "chain_timeout_s": None,
    "step_max_cost_usd": None,
    "step_max_agent_calls": None,
    "on_step_budget": "skip",
    "max_concurrent_chains": 4,
    "on_unknown_acceptance": "accept",
    "spec_path": None,
    "pin_test_config": ["conftest.py", "pytest.ini", "pyproject.toml",
                        "tox.ini", "setup.cfg"],
    "apply_requires_clean_tree": True,
    "keep_branch_after_apply": True,
    "deny_paths": [".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx",
                   "id_rsa", "id_ed25519", "credentials*", ".npmrc", ".pypirc"],
    "max_file_bytes": 67108864,
    "expectations": "task+verify",
    "expectations_mode": "immutable",
    "known_working": [],
    "baseline_adapter": "git-worktree",
    "test_tamper": True,
    "test_roots": ["tests"],
    # PART 479: what the next step is shown of the earlier steps' own reports.
    # `accepted` carries every accepted step's message, `latest` only the most
    # recent one, `off` none. Bounded by `prior_outputs_max_chars`: the chain
    # carries state, never an unbounded transcript (PART 140's O(T²) failure).
    "prior_outputs": "accepted",
    "prior_outputs_max_chars": 6000,
}

_TASK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_AGENT_PATH_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_COMMIT_PREFIX_RE = re.compile(r"^[a-z0-9-]+$")
_CONTRACT_REL = "adverge/contracts/sequential_handoff.md"
_GIT_IDENT = ("-c", "user.name=peerforge-sequential",
              "-c", "user.email=peerforge-sequential@localhost")
_GIT_SAFE = ("-c", "core.hooksPath=/dev/null",
             "-c", "core.fsmonitor=false",
             "-c", "commit.gpgSign=false",
             "-c", "advice.detachedHead=false")


# ── small utilities ───────────────────────────────────────────────────────
def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _name_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _sha256_text(text: str) -> str:
    return hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path | str) -> Optional[str]:
    try:
        return _sha256_bytes(Path(path).read_bytes())
    except OSError:
        return None


def _atomic_write_text(path: Path, text: str, *, mode: Optional[int] = None) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if mode is not None:
        try:
            os.chmod(path.parent, mode)
        except OSError:
            pass
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix="." + path.name + ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _atomic_write_json(path: Path, payload: Mapping[str, Any],
                       *, mode: Optional[int] = None) -> None:
    _atomic_write_text(path, json.dumps(dict(payload), indent=2, sort_keys=True,
                                        default=str) + "\n", mode=mode)


def _read_json(path: Path) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        Path(path).resolve().relative_to(Path(root).resolve())
        return True
    except (ValueError, OSError):
        return False


def _json_safe(value: Any) -> Any:
    """Reduce an event payload to primitives so the bus never chokes."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Mapping):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return str(value)


class SeqRefusal(Exception):
    """An expected refusal: carries the ``E_SEQ_*`` code and disposition."""

    def __init__(self, code: str, message: str, *, status: str = "failed",
                 stop_reason: Optional[str] = None,
                 detail: Optional[Mapping[str, Any]] = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status if status in STATUSES else "failed"
        self.stop_reason = stop_reason
        self.detail = dict(detail or {})


class GitError(RuntimeError):
    def __init__(self, args: Sequence[str], returncode: int, stderr: str):
        super().__init__("git %s failed (%d): %s"
                         % (" ".join(args), returncode, (stderr or "").strip()[:400]))
        self.args_list = list(args)
        self.returncode = returncode
        self.stderr = stderr


# ── git plumbing (always hooks/fsmonitor/global-config free) ──────────────
def _git_env() -> Dict[str, str]:
    env = dict(os.environ)
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    env["GIT_CONFIG_SYSTEM"] = os.devnull
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env.pop("GIT_DIR", None)
    env.pop("GIT_WORK_TREE", None)
    return env


def _git_raw(repo: Path | str, *args: str) -> subprocess.CompletedProcess:
    cmd = ["git", "-C", str(repo), *_GIT_SAFE, *args]
    # A committed binary (an image, a compiled artefact) is not a pipeline
    # failure: `git show` decodes to text, so a strict decode would raise
    # UnicodeDecodeError and kill the chain at finalisation. Replace rather than
    # raise; the NUL test in `_committed_artifacts` still drops binary content.
    return subprocess.run(cmd, capture_output=True, text=True,
                          errors="replace", env=_git_env())


def _git(repo: Path | str, *args: str) -> str:
    result = _git_raw(repo, *args)
    if result.returncode != 0:
        raise GitError(args, result.returncode, result.stderr)
    return result.stdout


def _git_code(repo: Path | str, *args: str) -> Tuple[int, str, str]:
    result = _git_raw(repo, *args)
    return result.returncode, result.stdout, result.stderr


def _git_head(repo: Path | str) -> Optional[str]:
    code, out, _err = _git_code(repo, "rev-parse", "HEAD")
    return out.strip() if code == 0 else None


def _git_ref(repo: Path | str, ref: str) -> Optional[str]:
    code, out, _err = _git_code(repo, "rev-parse", "--verify", "--quiet", ref)
    return out.strip() if code == 0 else None


def _git_has_ref(repo: Path | str, ref: str) -> bool:
    return _git_ref(repo, ref) is not None


def _git_is_detached(repo: Path | str) -> bool:
    code, out, _err = _git_code(repo, "rev-parse", "--abbrev-ref", "HEAD")
    return code == 0 and out.strip() == "HEAD"


def _git_status_entries(repo: Path | str) -> List[Tuple[str, str]]:
    """`git status --porcelain -z` as ``(status, path)`` pairs.

    For a rename or copy both paths are returned: the destination with the
    status and the source as a synthetic ``D``/``A`` path, because the runner's
    pathspec has to stage both sides.
    """
    out = _git(repo, "status", "--porcelain", "-z")
    entries = out.split("\0")
    rows: List[Tuple[str, str]] = []
    index = 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if not entry or len(entry) < 4:
            continue
        status = entry[:2]
        path = entry[3:]
        if status[0] in "RC":
            source = entries[index] if index < len(entries) else ""
            index += 1
            rows.append((status, path))
            if source:
                rows.append(("D" if status[0] == "R" else "A", source))
            continue
        rows.append((status, path))
    return rows


def _status_kind(status: str) -> str:
    """Classify a `git status --porcelain` XY code into a tamper category."""
    code = str(status or "").strip()
    if code.startswith("?"):
        return "added"
    if code.startswith("A"):
        return "added"
    if "D" in code:
        return "removed"
    if code:
        return "modified"
    return "modified"


def _git_shortstat(repo: Path | str, old: str, new: str) -> str:
    code, out, _err = _git_code(repo, "diff", "--shortstat", "%s..%s" % (old, new))
    text = (out or "").strip()
    return text if code == 0 and text else "no files changed"


def _git_archive(paths: Sequence[str], rev: str, dest: Path,
                 repo: Path | str) -> bool:
    """Materialise ``paths`` as they were at ``rev`` into ``dest``."""
    existing = []
    for path in paths:
        code, _out, _err = _git_code(repo, "cat-file", "-e", "%s:%s" % (rev, path))
        if code == 0:
            existing.append(path)
    if not existing:
        return False
    import tarfile

    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    cmd = ["git", "-C", str(repo), *_GIT_SAFE, "archive", "--format=tar", rev,
           "--", *existing]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=_git_env())
    try:
        with tarfile.open(fileobj=proc.stdout, mode="r|") as archive:
            archive.extractall(path=str(dest), filter="data")
    except (OSError, tarfile.TarError):
        proc.kill()
        proc.communicate()
        return False
    _out, err = proc.communicate()
    return proc.returncode == 0


# ── settings / sequence validation ───────────────────────────────────────
def _is_bool(value: Any) -> bool:
    return isinstance(value, bool)


def _as_positive_int(value: Any, key: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise SeqRefusal("E_SEQ_BAD_CONFIG",
                         "%s must be a positive integer" % key)
    return int(value)


def _as_positive_number(value: Any, key: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SeqRefusal("E_SEQ_BAD_CONFIG", "%s must be a positive number" % key)
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise SeqRefusal("E_SEQ_BAD_CONFIG", "%s must be a positive finite number" % key)
    return number


def _as_string_list(value: Any, key: str) -> List[str]:
    if not isinstance(value, (list, tuple)):
        raise SeqRefusal("E_SEQ_BAD_CONFIG", "%s must be a list of strings" % key)
    out: List[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise SeqRefusal("E_SEQ_BAD_CONFIG",
                             "%s must contain non-empty strings" % key)
        out.append(item.strip())
    return out


def validate_settings(raw: Mapping[str, Any], *, sequence_length: int,
                      pool_size: int, strict_keys: bool = True) -> Dict[str, Any]:
    """Validate the merged settings block; unknown strict keys are refusals."""
    merged = dict(DEFAULT_SETTINGS)
    merged.update({str(key): value for key, value in dict(raw or {}).items()
                   if key not in ("sequence",)})
    if strict_keys:
        unknown = sorted(set(raw or {}) - set(DEFAULT_SETTINGS))
        if unknown:
            raise SeqRefusal("E_SEQ_BAD_CONFIG",
                             "unknown swarm_sequential setting(s): %s"
                             % ", ".join(unknown))
    enums = {
        "on_regression": ("revert", "keep", "abort"),
        "on_step_error": ("skip", "abort"),
        "on_unhealthy": ("skip", "abort"),
        "on_unhealthy_at_launch": ("refuse", "skip"),
        "on_step_budget": ("skip", "abort"),
        "on_unknown_acceptance": ("accept", "reject"),
        "expectations_mode": ("immutable", "baseline"),
        "prior_outputs": ("accepted", "latest", "off"),
    }
    for key, allowed in enums.items():
        if merged[key] not in allowed:
            raise SeqRefusal("E_SEQ_BAD_CONFIG",
                             "%s must be one of %s" % (key, ", ".join(allowed)))
    if merged["baseline_adapter"] != "git-worktree":
        raise SeqRefusal("E_SEQ_BASELINE_ADAPTER",
                         "baseline_adapter %r is not a registered adapter; v1 "
                         "ships git-worktree only" % merged["baseline_adapter"])
    for key in ("stop_on_no_lift", "require_uniform_backend",
                "apply_requires_clean_tree", "keep_branch_after_apply",
                "test_tamper"):
        if not _is_bool(merged[key]):
            raise SeqRefusal("E_SEQ_BAD_CONFIG", "%s must be a boolean" % key)
    for key in ("step_timeout_s", "verify_timeout_s", "max_concurrent_chains"):
        merged[key] = _as_positive_int(merged[key], key)
    merged["prior_outputs_max_chars"] = _as_positive_int(
        merged["prior_outputs_max_chars"], "prior_outputs_max_chars")
    if not isinstance(merged["commit_prefix"], str) or \
            not _COMMIT_PREFIX_RE.match(merged["commit_prefix"]):
        raise SeqRefusal("E_SEQ_BAD_CONFIG",
                         "commit_prefix must match [a-z0-9-]+")
    if merged["chain_timeout_s"] is not None:
        merged["chain_timeout_s"] = _as_positive_number(
            merged["chain_timeout_s"], "chain_timeout_s")
    else:
        merged["chain_timeout_s"] = float(
            4 * max(1, int(sequence_length)) * merged["step_timeout_s"])
    for key in ("step_max_cost_usd", "step_max_agent_calls"):
        if merged[key] is not None:
            merged[key] = (_as_positive_number(merged[key], key)
                           if key == "step_max_cost_usd"
                           else _as_positive_int(merged[key], key))
    merged["deny_paths"] = _as_string_list(merged["deny_paths"], "deny_paths")
    merged["pin_test_config"] = _as_string_list(
        merged["pin_test_config"], "pin_test_config")
    merged["test_roots"] = _as_string_list(merged["test_roots"], "test_roots")
    merged["known_working"] = _as_string_list(
        merged["known_working"], "known_working")
    merged["max_file_bytes"] = _as_positive_int(merged["max_file_bytes"],
                                                "max_file_bytes")
    if merged["max_steps"] is not None:
        merged["max_steps"] = _as_positive_int(merged["max_steps"], "max_steps")
        if merged["max_steps"] < 2:
            raise SeqRefusal("E_SEQ_BAD_CONFIG",
                             "max_steps must be at least 2 (a one-step chain is "
                             "swarm_solo)")
    if merged["max_steps"] is not None:
        effective_max = min(merged["max_steps"],
                            pool_size if pool_size > 0 else merged["max_steps"])
    else:
        # Omitted max_steps is the resolved sequence length (§6.2/T-SEQ-28),
        # not the pool size: a per-run override is never refused by a stale
        # config default.
        effective_max = sequence_length
    merged["max_steps_effective"] = int(effective_max)
    if merged["stop_after"] is not None:
        merged["stop_after"] = _as_positive_int(merged["stop_after"], "stop_after")
    merged["stop_after"] = min(max(1, int(merged["stop_after"] or 1)),
                               max(1, sequence_length))
    spec_path = merged.get("spec_path")
    if spec_path is not None and not isinstance(spec_path, str):
        raise SeqRefusal("E_SEQ_BAD_CONFIG",
                         "spec_path must be a repo-relative path or null")
    expectations = merged.get("expectations")
    if not isinstance(expectations, str) and not isinstance(expectations, Mapping):
        raise SeqRefusal("E_SEQ_BAD_CONFIG",
                         "expectations must be a path or an inline object")
    return merged


def _validate_sequence_value(value: Any, *, source: str) -> List[str]:
    if value is None:
        raise SeqRefusal("E_SEQ_BAD_CONFIG",
                         "%s.sequence is null; pass an ordered list" % source)
    if not isinstance(value, (list, tuple)):
        raise SeqRefusal("E_SEQ_BAD_CONFIG",
                         "%s.sequence must be an ordered list of agent ids or "
                         "harness names" % source)
    entries: List[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise SeqRefusal("E_SEQ_BAD_CONFIG",
                             "%s.sequence has an empty or non-string entry"
                             % source)
        entries.append(item.strip())
    return entries


def _strict_request_sequence(task_dir: Path) -> Tuple[Optional[List[str]], str]:
    """Read ``research_request.json.sequence`` strictly (never the lenient read).

    Returns ``(value, state)`` where state is ``absent``/``present``. A malformed
    or null value is ``E_SEQ_BAD_CONFIG``: a lenient default here would silently
    grow or shrink a chain, which is a cost incident, not a convenience.
    """
    try:
        from adverge.retrieval.request import RequestError, read_sequence_strict
    except ImportError:  # the transport slice may not be installed yet
        RequestError = None  # type: ignore[assignment]
        read_sequence_strict = None  # type: ignore[assignment]
    if read_sequence_strict is not None:
        try:
            value = read_sequence_strict(task_dir)
        except RequestError as exc:  # type: ignore[misc]
            raise SeqRefusal("E_SEQ_BAD_CONFIG",
                             "research_request.json.sequence: %s" % exc.reason)
        if value is None:
            return None, "absent"
        return _validate_sequence_value(value, source="research_request.json"), "present"

    path = Path(task_dir) / "research_request.json"
    if not path.is_file():
        return None, "absent"
    data = _read_json(path)
    if not isinstance(data, dict):
        raise SeqRefusal("E_SEQ_BAD_CONFIG",
                         "research_request.json is not a JSON object")
    if "sequence" not in data:
        return None, "absent"
    return (_validate_sequence_value(data.get("sequence"),
                                     source="research_request.json"), "present")


def resolve_sequence(*, explicit: Any, config: Mapping[str, Any],
                     session: Mapping[str, Any], task_dir: Path) -> Tuple[List[str], str]:
    """Resolve the effective sequence by the §6.2 precedence chain."""
    block = session.get("swarm_sequential")
    if explicit is not None:
        return _validate_sequence_value(explicit, source="argument"), "argument"
    if isinstance(block, Mapping) and "sequence" in block:
        return _validate_sequence_value(block.get("sequence"),
                                        source="session.swarm_sequential"), \
            "session.swarm_sequential"
    if "sequence" in session:
        return _validate_sequence_value(session.get("sequence"),
                                        source="session"), "session"
    request_value, request_state = _strict_request_sequence(task_dir)
    if request_state == "present":
        return request_value or [], "request"
    mode_block = ((config.get("modes") or {}).get(MODE) or {})
    if isinstance(mode_block, Mapping) and "sequence" in mode_block:
        return _validate_sequence_value(mode_block.get("sequence"),
                                        source="modes.swarm_sequential"), \
            "modes.swarm_sequential"
    raise SeqRefusal("E_SEQ_EMPTY",
                     "no sequence was supplied; pass an ordered list of at "
                     "least two in-pool harnesses")


def resolve_settings_sources(config: Mapping[str, Any],
                             session: Mapping[str, Any]) -> Dict[str, Any]:
    """Merge the config block and the per-run overrides (session wins)."""
    merged: Dict[str, Any] = {}
    mode_block = ((config.get("modes") or {}).get(MODE) or {})
    if isinstance(mode_block, Mapping):
        merged.update({str(k): v for k, v in mode_block.items()})
    overrides = session.get("swarm_sequential")
    if isinstance(overrides, Mapping):
        unknown = sorted(set(overrides) - set(DEFAULT_SETTINGS))
        if unknown:
            raise SeqRefusal(
                "E_SEQ_BAD_CONFIG",
                "unknown session.swarm_sequential setting(s): %s"
                % ", ".join(unknown))
        merged.update({str(k): v for k, v in overrides.items()})
    elif overrides is not None:
        raise SeqRefusal("E_SEQ_BAD_CONFIG",
                         "session.swarm_sequential must be an object")
    return merged


# ── health, backend, expectations ────────────────────────────────────────
def _circuit_state(circuit: Any, llm_id: str) -> str:
    for row in circuit.snapshot():
        if str(row.get("llm_id")) == str(llm_id):
            return str(row.get("state") or "closed")
    return "closed"


def health_for(spec: AgentSpec, *, circuit: Any, llm_id: str) -> Dict[str, Any]:
    """The health predicate: matrix circuit + declared command + command presence.

    Health is a *separate* predicate from pool membership (plan §2.5): an
    unhealthy harness is still a member, so the refusal can name ``E_SEQ_UNHEALTHY``
    instead of the misleading ``E_SEQ_INACTIVE_HARNESS``.
    """
    command = "available" if spec.available else "missing"
    circuit_state = _circuit_state(circuit, llm_id or spec.id)
    reason = ""
    if not spec.available:
        reason = spec.unavailable_reason or "no_command"
    elif circuit_state == "open":
        reason = "circuit_open"
    return {
        "state": "active" if not reason else "unavailable",
        "circuit": circuit_state,
        "command": command,
        "health_check": "configured" if spec.health_check else "not_configured",
        "healthy": not bool(reason),
        "reason": reason,
    }


def _normalise_base(value: str) -> str:
    """Lower the scheme and host, strip one trailing slash; a path is a difference."""
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        from urllib.parse import urlsplit

        parts = urlsplit(text)
        if not parts.scheme or not parts.netloc:
            return text.rstrip("/")
        return "%s://%s%s" % (parts.scheme.lower(), parts.netloc.lower(),
                              parts.path.rstrip("/"))
    except ValueError:  # pragma: no cover - urlsplit rarely raises
        return text.rstrip("/")


def _backend_control(specs: Sequence[AgentSpec]) -> str:
    pairs = [(str(spec.api_backend or ""), _normalise_base(spec.api_base))
             for spec in specs]
    if not pairs:
        return "vacuous"
    if any(not backend and not base for backend, base in pairs):
        # one absent value is a refusal under require_uniform_backend; the
        # caller decides, and this function reports what it saw.
        if all(not backend and not base for backend, base in pairs):
            return "vacuous"
    first = pairs[0]
    if all(pair == first for pair in pairs):
        return "vacuous" if not first[0] and not first[1] else "uniform"
    return "mixed"


def _validate_backend(specs: Sequence[AgentSpec]) -> str:
    """Apply `require_uniform_backend`; return the recorded control value."""
    pairs = [(str(spec.api_backend or ""), _normalise_base(spec.api_base))
             for spec in specs]
    first_backend, first_base = pairs[0]
    for spec, (backend, base) in zip(specs, pairs):
        if (backend or base) and not (first_backend or first_base):
            raise SeqRefusal(
                "E_SEQ_MIXED_BACKEND",
                "agent %r declares api_backend/api_base while %r declares "
                "neither; a mixed sequence needs require_uniform_backend: false"
                % (spec.id, specs[0].id),
                detail={"agents": [specs[0].id, spec.id], "values": [pairs[0], (backend, base)]})
        if backend != first_backend:
            raise SeqRefusal(
                "E_SEQ_MIXED_BACKEND",
                "api_backend differs: %r declares %r, %r declares %r"
                % (specs[0].id, first_backend, spec.id, backend),
                detail={"agents": [specs[0].id, spec.id],
                        "values": [first_backend, backend]})
        if base != first_base:
            raise SeqRefusal(
                "E_SEQ_MIXED_BACKEND",
                "api_base differs: %r declares %r, %r declares %r"
                % (specs[0].id, first_base, spec.id, base),
                detail={"agents": [specs[0].id, spec.id],
                        "values": [first_base, base]})
    return "vacuous" if not (first_backend or first_base) else "uniform"


@dataclass
class Expectations:
    ref: str
    resolved: Dict[str, Any]
    sha256: str
    mode: str
    artifact_path: Optional[Path] = None
    artifact_sha256: Optional[str] = None
    explicit_acceptance: Optional[List[str]] = None
    explicit_non_regression: Optional[List[str]] = None


def _resolve_expectations(settings: Dict[str, Any], *, repo_root: Path,
                          task_description: str) -> Expectations:
    mode = str(settings["expectations_mode"])
    value = settings["expectations"]
    if mode not in ("immutable", "baseline"):
        raise SeqRefusal("E_SEQ_BAD_CONFIG", "expectations_mode must be immutable or baseline")
    if isinstance(value, Mapping):
        resolved = dict(value)
        return Expectations(ref="inline", resolved=resolved,
                            sha256=_sha256_text(json.dumps(resolved, sort_keys=True)),
                            mode=mode)
    text = str(value or "")
    if text == "task+verify":
        # The verify half is resolved from the baseline report after the
        # baseline verify; the task hash is stable at launch.
        resolved = {"task": {"sha256": _sha256_text(task_description)},
                    "verify": {"checks": []}}
        return Expectations(ref="task+verify", resolved=resolved,
                            sha256=_sha256_text(json.dumps(resolved, sort_keys=True)),
                            mode=mode)
    artifact = Path(text)
    if artifact.is_absolute() or ".." in artifact.parts:
        raise SeqRefusal("E_SEQ_BAD_CONFIG",
                         "expectations must be a repo-relative path")
    full = Path(repo_root) / artifact
    if not full.is_file():
        raise SeqRefusal("E_SEQ_BAD_CONFIG",
                         "expectations artifact %s does not exist" % text)
    data = _read_json(full)
    if not isinstance(data, dict):
        raise SeqRefusal("E_SEQ_BAD_CONFIG",
                         "expectations artifact %s is not a JSON object" % text)
    sha = _sha256_file(full)
    return Expectations(
        ref=text, resolved=dict(data), sha256=str(sha), mode=mode,
        artifact_path=full, artifact_sha256=str(sha),
        explicit_acceptance=list(data.get("acceptance") or []),
        explicit_non_regression=list(data.get("non_regression") or []))


# ── the chain ────────────────────────────────────────────────────────────
@dataclass
class _PoolEntry:
    harness: str
    init: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {"harness": self.harness, **{k: _json_safe(v) for k, v in self.init.items()}}


class Chain:
    """One sequential chain. One instance per run; no shared mutable state."""

    def __init__(self, task_id: str, task_description: str, *,
                 sequence: Any = None,
                 config: Optional[Mapping[str, Any]] = None,
                 session_config: Optional[Mapping[str, Any]] = None,
                 graph: Any = None, cost_tracker: Any = None,
                 repo_root: Optional[Path] = None,
                 task_dir: Optional[Path] = None):
        self.task_id = str(task_id)
        self.task_description = str(task_description)
        self._explicit_sequence = sequence
        self.config = dict(config or {})
        self.session = dict(session_config or {})
        self.graph = graph
        self.cost_tracker = cost_tracker
        self._repo_root_arg = repo_root
        self._task_dir_arg = task_dir

        # resolved at launch
        self.repo_root: Path = Path(".")
        self.task_dir: Path = Path(".")
        self.workflow = DEFAULT_WORKFLOW
        self.matrix: Optional[MatrixState] = None
        self.registry: Optional[AgentRegistry] = None
        self.settings: Dict[str, Any] = dict(DEFAULT_SETTINGS)
        self.sequence: List[str] = []
        self.sequence_source = ""
        self.pool: List[_PoolEntry] = []
        self.specs: Dict[str, AgentSpec] = {}
        self.expectations: Optional[Expectations] = None
        self.acceptance_checks: List[str] = []
        self.known_working: List[str] = []
        self.contract_text = ""
        self.contract_sha256 = ""
        self.launch_skipped: Dict[int, Dict[str, Any]] = {}
        self.backend_control = "unknown"
        self.operator_head = ""
        self.base_commit = ""
        self.baseline_report: Optional[Dict[str, Any]] = None
        self.baseline_reference = ""
        self.chain_deadline = 0.0
        self.max_steps_planned = 0
        self.result: Dict[str, Any] = {}
        self.lock: Optional[chain_lock.LockHandle] = None
        self.started_at = 0.0
        self.git_snapshot: Dict[str, Optional[str]] = {}
        self.seq_path = Path("seq.json")
        self.seq_dir = Path("seq")
        self.handoff_path = Path("handoff.json")
        self._written_hashes: Dict[str, str] = {}
        self._budget: Any = None
        self._remaining_steps = 0
        self._chain_spent_before = 0.0
        self._record_tampered = False
        self.branch_created = False
        self._roots_resolved = False
        self._pending_kept = False
        self._prior_run: Dict[str, Any] = {}
        self._abort_signal: Optional[int] = None
        self._previous_handlers: Dict[Any, Any] = {}
        self._signal_handlers_installed = False
        self.baseline: Any = None
        self.steps: List[Dict[str, Any]] = []
        self.spawned = 0
        self.skipped = 0
        self.accepted = 0
        self.kept = 0
        self.head_commit = ""
        self.head_owner: Optional[Dict[str, Any]] = None
        self.last_accepted_report: Optional[Dict[str, Any]] = None
        self.last_accepted_commit = ""
        self.last_accepted_step: Optional[Dict[str, Any]] = None
        self._consecutive_no_lift = 0
        self._status_override: Optional[str] = None
        self._stop_reason: Optional[str] = None
        self._preserved_worktrees: List[str] = []
        self._handoff_truncated = False
        self._expectations_modified = False
        self.checks_source_sha256: Optional[str] = None

    # -- launch -----------------------------------------------------------
    def launch(self) -> None:
        """All pre-branch validation and resolution (plan §6.3 order)."""
        self._resolve_roots()
        self._validate_task_id()
        if not sys.platform.startswith("linux"):
            raise SeqRefusal("E_SEQ_BAD_CONFIG",
                             "swarm_sequential is Linux-only in v1 (fcntl, mode "
                             "0700, git worktrees); this platform is %s" % sys.platform)
        if self.session.get("agents"):
            raise SeqRefusal(
                "E_SEQ_BAD_CONFIG",
                "--agents is not reinterpreted for swarm_sequential; pass "
                "--sequence instead")
        settings_raw = resolve_settings_sources(self.config, self.session)
        # PART 483: the documented contract is that no sequence means
        # `E_SEQ_EMPTY`, never a fallback to the whole roster. The old
        # `pool[:2]` default made a bare `run --mode swarm_sequential` execute a
        # chain nobody authored; the refusal is the honest behaviour and the
        # console/CLI already supply a sequence.
        sequence0, self.sequence_source = resolve_sequence(
            explicit=self._explicit_sequence, config=self.config,
            session=self.session, task_dir=self.task_dir)
        self.settings = validate_settings(settings_raw, sequence_length=len(sequence0),
                                          pool_size=0, strict_keys=False)
        self._validate_spec_path()
        # The expectations artifact is checked before the length checks (§6.3).
        self._validate_expectations_artifact()

        # pool + registry: matrix membership is the pool; health is separate.
        self.matrix = MatrixState.from_config(self.config)
        self.registry = load_registry(self.config, root=self.repo_root)
        self.workflow = str(self.session.get("workflow") or DEFAULT_WORKFLOW)
        self._compute_pool()
        # revalidate with the real pool size
        self.settings = validate_settings(settings_raw, sequence_length=len(sequence0),
                                          pool_size=len(self.pool), strict_keys=False)
        self.baseline = baseline_mod.build_baseline(
            self.settings["baseline_adapter"], self.repo_root)
        if self.baseline is None:
            raise SeqRefusal("E_SEQ_BASELINE_ADAPTER",
                             "baseline_adapter %r is not registered; v1 ships "
                             "git-worktree and directory"
                             % self.settings["baseline_adapter"])
        if getattr(self.baseline, "name", "") != baseline_mod.GIT_WORKTREE:
            # The adapter seam exists for every substrate; *execution* is still
            # git worktrees in v1 (§6.5), so a non-git adapter is refused before
            # any branch is created rather than run without per-step isolation.
            raise SeqRefusal("E_SEQ_BASELINE_ADAPTER",
                             "baseline_adapter %r cannot execute a chain in v1: "
                             "per-step isolation is a git worktree (§6.5)"
                             % self.settings["baseline_adapter"])
        if not sequence0:
            raise SeqRefusal("E_SEQ_EMPTY",
                             "sequence is present but empty; pass at least two "
                             "in-pool harnesses")
        if len(sequence0) == 1:
            raise SeqRefusal("E_SEQ_USE_SOLO",
                             "a one-step chain is swarm_solo; pass at least two agents")
        if len(self.pool) < 2:
            raise SeqRefusal("E_SEQ_POOL_TOO_SMALL",
                             "the workflow's active pool has %d harness(es); a chain "
                             "needs at least 2" % len(self.pool),
                             detail={"pool": [entry.harness for entry in self.pool]})
        self._resolve_entries(sequence0)
        self._validate_backend_settings()
        self._validate_health_at_launch()
        try:
            self.contract_sha256, self.contract_text = handoff.pinned_sha256()
        except handoff.ContractError as exc:
            raise SeqRefusal("E_SEQ_BAD_CONFIG",
                             "the pinned handoff contract is unusable: %s" % exc,
                             status="aborted", stop_reason="contract_invalid")

    def _resolve_roots(self) -> None:
        if self._repo_root_arg is not None:
            root = Path(self._repo_root_arg)
        else:
            code, out, _err = _git_code(Path.cwd(), "rev-parse", "--show-toplevel")
            if code != 0 or not out.strip():
                raise SeqRefusal("E_SEQ_BAD_CONFIG",
                                 "swarm_sequential needs a git work tree; refused "
                                 "because the cwd is not inside one")
            root = Path(out.strip())
        self.repo_root = Path(root).resolve()
        if self._task_dir_arg is not None:
            self.task_dir = Path(self._task_dir_arg).resolve()
        else:
            self.task_dir = self._default_task_dir() / self.task_id
        self._roots_resolved = True

    def _default_task_dir(self) -> Path:
        """The research `tasks_root()` when the cwd is inside the repo (T-SEQ-59)."""
        try:
            from adverge.retrieval.session import tasks_root

            cwd = Path.cwd().resolve()
            if _is_relative_to(cwd, self.repo_root):
                return Path(tasks_root()).resolve()
        except Exception:  # noqa: BLE001 - the fallback is the repo's own tasks/
            pass
        return self.repo_root / "tasks"

    def _validate_task_id(self) -> None:
        value = self.task_id
        bad = (not value or not _TASK_ID_RE.match(value) or ".." in value
               or value.endswith(".") or value.endswith(".lock")
               or value != value.strip())
        if bad:
            raise SeqRefusal("E_SEQ_INVALID_TASK_ID",
                             "task id %r cannot be used for refs/heads/seq/<id>"
                             % value)
        code, _out, _err = _git_code(self.repo_root, "check-ref-format",
                                     "refs/heads/seq/%s" % value)
        if code != 0:
            raise SeqRefusal("E_SEQ_INVALID_TASK_ID",
                             "task id %r fails git check-ref-format for "
                             "refs/heads/seq/<id>" % value)

    def _validate_spec_path(self) -> None:
        spec_path = self.settings.get("spec_path")
        if spec_path is None:
            return
        path = Path(spec_path)
        if path.is_absolute() or ".." in path.parts or not str(path):
            raise SeqRefusal("E_SEQ_BAD_CONFIG",
                             "spec_path must be a repo-relative path inside the "
                             "worktree")
        full = (self.repo_root / path)
        if not full.is_file() or not _is_relative_to(full, self.repo_root):
            raise SeqRefusal("E_SEQ_BAD_CONFIG",
                             "spec_path %r is not readable at launch" % spec_path)

    def _compute_pool(self) -> None:
        assert self.matrix is not None and self.registry is not None
        # PART 413: a chain edits a real git worktree in order, one harness per
        # pass, so it is the most consequential place an excluded vendor could
        # still run. `run_plan` refuses it before freezing; the chain has to make
        # the same refusal here, because its pool is built from the matrix rather
        # than from `freeze_at_dispatch`. The refusal is total: a silently
        # smaller pool is the "pool nobody can trust" failure the registry
        # docstring names.
        from adverge.integrity import harness_trust as _trust

        prohibited = _trust.validate_records([
            {"id": spec.id, "harness": spec.harness, "command": spec.command,
             "api_backend": spec.api_backend, "api_base": spec.api_base,
             "model": spec.reasoning_model}
            for spec in self.registry.specs()])
        if prohibited:
            raise SeqRefusal(
                "E_SEQ_PROHIBITED_HARNESS",
                "an agents.yaml entry names an excluded vendor; remove it before a "
                "chain can dispatch: %s"
                % ", ".join(sorted({str(row.get("harness") or row.get("id"))
                                    for row in prohibited})),
                detail={"violations": prohibited})
        pool: List[_PoolEntry] = []
        by_harness: Dict[str, int] = {}
        rows = self.matrix.effective(self.workflow)
        for row in rows:
            if not row.eligible:
                continue
            spec = self.registry.get(row.harness)
            if spec is None:
                continue  # no declared command: not a member of the active pool
            if row.harness in by_harness:
                raise SeqRefusal("E_SEQ_BAD_CONFIG",
                                 "the active pool is ambiguous: harness %r appears "
                                 "twice" % row.harness)
            by_harness[row.harness] = len(pool)
            pool.append(_PoolEntry(harness=row.harness,
                                   init={"llm": row.llm or "",
                                         "agent_id": spec.id}))
        self.pool = pool
        self.specs = {entry.harness: self.registry.require(entry.harness)
                      for entry in pool}

    def _resolve_entries(self, entries: Sequence[str]) -> None:
        assert self.registry is not None
        pool_harnesses = [entry.harness for entry in self.pool]
        resolved: List[str] = []
        positions: Dict[str, int] = {}
        for index, raw in enumerate(entries, 1):
            spec = self.registry.get(raw)
            if spec is None:
                raise SeqRefusal("E_SEQ_UNKNOWN_AGENT",
                                 "sequence entry %r (position %d) is not a known "
                                 "agent id or harness" % (raw, index),
                                 detail={"entry": raw, "position": index})
            harness = spec.harness
            if harness in positions:
                raise SeqRefusal(
                    "E_SEQ_DUPLICATE_HARNESS",
                    "sequence entry %r (position %d) resolves to harness %r, "
                    "already used at position %d"
                    % (raw, index, harness, positions[harness]),
                    detail={"harness": harness, "first_position": positions[harness],
                            "attempted_position": index})
            positions[harness] = index
            resolved.append(harness)
        for index, harness in enumerate(resolved, 1):
            if harness not in pool_harnesses:
                raise SeqRefusal(
                    "E_SEQ_INACTIVE_HARNESS",
                    "sequence entry %r (position %d) resolves to harness %r, "
                    "which is not a member of this workflow's active pool"
                    % (entries[index - 1], index, harness),
                    detail={"harness": harness, "pool": pool_harnesses})
            spec = self.registry.require(harness)
            for value, label in ((spec.id, "agent id"), (spec.harness, "harness")):
                if not _AGENT_PATH_RE.match(str(value)):
                    raise SeqRefusal("E_SEQ_BAD_CONFIG",
                                     "%s %r cannot be used in the step path "
                                     "step-<n>-<agent>" % (label, value))
        if len(resolved) > self.settings["max_steps_effective"]:
            raise SeqRefusal("E_SEQ_TOO_LONG",
                             "sequence length %d exceeds max_steps %d"
                             % (len(resolved), self.settings["max_steps_effective"]))
        self.sequence = resolved
        self.max_steps_planned = len(resolved)

    def _validate_health_at_launch(self) -> None:
        assert self.matrix is not None
        circuit = self._circuit()
        policy = self.settings["on_unhealthy_at_launch"]
        for index, harness in enumerate(self.sequence, 1):
            spec = self.specs[harness]
            llm = self._llm_for(harness)
            health = health_for(spec, circuit=circuit, llm_id=llm)
            if health["healthy"]:
                continue
            if policy == "refuse":
                raise SeqRefusal(
                    "E_SEQ_UNHEALTHY",
                    "sequence entry %d (%r) fails the health predicate: %s"
                    % (index, harness, health["reason"]),
                    detail={"harness": harness, "position": index, "health": health})
            self.launch_skipped[index] = health

    def _validate_backend_settings(self) -> None:
        specs = [self.specs[harness] for harness in self.sequence]
        if self.settings["require_uniform_backend"]:
            self.backend_control = _validate_backend(specs)
        else:
            self.backend_control = "distinct"

    def _validate_expectations_artifact(self) -> None:
        self.expectations = _resolve_expectations(
            self.settings, repo_root=self.repo_root,
            task_description=self.task_description)

    # -- helpers over resolved state -------------------------------------
    def _circuit(self) -> Any:
        from adverge.health.circuit_registry import get_circuit

        return get_circuit(self.config)

    def _llm_for(self, harness: str) -> str:
        for entry in self.pool:
            if entry.harness == harness:
                return str(entry.init.get("llm") or "")
        return ""

    def _spec(self, harness: str) -> AgentSpec:
        return self.specs[harness]

    def _invocation(self, harness: str) -> Invocation:
        spec = self._spec(harness)
        llm = self._llm_for(harness)
        record = provider_for_harness(self.config, harness, llm)
        return invocation_for(spec, record, llm_id=llm)

    # -- signals ----------------------------------------------------------
    def install_signal_handlers(self) -> bool:
        """Install SIGINT/SIGTERM abort handlers when in the main thread.

        The handler only sets a flag. A running spawn is *not* killed by it:
        it stays bounded by the step timeout (and by the chain clock clamped
        into the spawn timeout), and the abort is taken at the next safe point.
        """
        import signal
        import threading

        if threading.current_thread() is not threading.main_thread():
            return False

        def handler(signum, _frame):
            self._abort_signal = int(signum)

        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                self._previous_handlers[sig] = signal.getsignal(sig)
                signal.signal(sig, handler)
            except (ValueError, OSError, RuntimeError):
                self._previous_handlers.pop(sig, None)
        self._signal_handlers_installed = bool(self._previous_handlers)
        return self._signal_handlers_installed

    def restore_signal_handlers(self) -> None:
        """Put the previous handlers back; never leaves this run's handler live."""
        import signal

        for sig, previous in list(self._previous_handlers.items()):
            try:
                signal.signal(sig, previous)
            except (ValueError, OSError, RuntimeError):
                pass
        self._previous_handlers = {}
        self._signal_handlers_installed = False

    def abort_requested(self) -> bool:
        """True when SIGINT/SIGTERM arrived; checked at every safe point."""
        return self._abort_signal is not None

    def _abort_message(self) -> str:
        return ("cancelled by signal %s; cleanup taken at the next safe point"
                % self._abort_signal)

    def _verify_command(self) -> str:
        return str(((self.config.get("agent_membership") or {})
                    .get("verify_command")) or "").strip()

    def _emit(self, event: str, payload: Mapping[str, Any]) -> None:
        try:
            from adverge.bus.events import emit_event

            emit_event(event, _json_safe(dict(payload)))
        except Exception:  # noqa: BLE001 - the bus is not a gate
            pass

    # -- start: lock, checks, branch, baseline ---------------------------
    def start(self) -> None:
        self.task_dir.mkdir(parents=True, exist_ok=True)
        self.seq_dir = self.task_dir / "seq"
        self.seq_path = self.task_dir / "seq.json"
        self.handoff_path = self.seq_dir / "handoff.json"
        self._require_tasks_ignored()
        self._refuse_stale_run()
        self._archive_prior_snapshot()
        self.lock = chain_lock.acquire(
            self.repo_root, self.settings["max_concurrent_chains"],
            task_id=self.task_id,
            wait_s=None,
            stale_after_s=float(self.settings["chain_timeout_s"]),
            poll_s=0.05)
        if self.lock is None:  # pragma: no cover - wait_s=None never returns None
            raise SeqRefusal("E_SEQ_BAD_CONFIG",
                             "could not acquire a chain slot")
        self._check_clean_tree()
        self._check_branch_absent()
        code, out, _err = _git_code(self.repo_root, "rev-parse", "HEAD")
        if code != 0 or not out.strip():
            raise SeqRefusal("E_SEQ_BAD_CONFIG",
                             "cannot read the operator HEAD: not a git work tree?")
        self.operator_head = out.strip()
        self.base_commit = self.operator_head
        self.git_snapshot = self._snapshot_git_substrate()
        self._create_branch()
        self.baseline_reference = self._baseline_ref(self.base_commit)
        self._run_baseline_verify()
        self._finalise_expectations()
        os.chmod(self.seq_dir, 0o700)
        self._write_launch_snapshot()

    def _refuse_stale_run(self) -> None:
        preserved = sorted(self.seq_dir.glob("*/tree")) if self.seq_dir.is_dir() else []
        if not preserved:
            return
        observed = []
        for tree in preserved:
            observed.append({"worktree_path": str(tree),
                             "head": _git_head(tree),
                             "branch": self._git_branch_label(tree)})
        cleanup = "\n".join([
            "git worktree remove --force %s" % row["worktree_path"]
            for row in observed
        ] + ["git worktree prune",
             "git update-ref -d refs/seq/%s/step-<n>   # abandoned steps only" % self.task_id,
             "git branch -D seq/%s                        # only after apply or abandonment"
             % self.task_id])
        payload = {
            "schema_version": SCHEMA_VERSION,
            "status": "interrupted",
            "stop_reason": "stale",
            "task_id": self.task_id,
            "observed": observed,
            "cleanup": cleanup,
            "recorded_at": _utc_now(),
        }
        _atomic_write_json(self.seq_dir / "stale.json", payload)
        raise SeqRefusal("E_SEQ_STALE_RUN",
                         "a previous run left a preserved worktree; clean it up "
                         "with the commands in %s" % (self.seq_dir / "stale.json"),
                         status="interrupted", stop_reason="stale",
                         detail={"stale": payload})

    def _git_branch_label(self, worktree: Path) -> Optional[str]:
        code, out, _err = _git_code(worktree, "rev-parse", "--abbrev-ref", "HEAD")
        return out.strip() if code == 0 else None

    def _archive_prior_snapshot(self) -> None:
        if not self.seq_path.exists():
            return
        target = self.seq_path.with_name(self.seq_path.name + "." + _name_stamp())
        os.replace(self.seq_path, target)
        self._prior_run = {"archived_to": str(target), "archived_at": _utc_now()}

    def _require_tasks_ignored(self) -> None:
        check_dir = self.task_dir
        check_dir.mkdir(parents=True, exist_ok=True)
        code, _out, _err = _git_code(self.repo_root, "check-ignore", "--quiet",
                                     str(check_dir))
        if code != 0:
            raise SeqRefusal(
                "E_SEQ_BAD_CONFIG",
                "the task directory %s is not gitignored; the chain's records "
                "would make the operator tree dirty. Add `tasks/` to .gitignore."
                % check_dir)

    def _check_clean_tree(self) -> None:
        entries = _git_status_entries(self.repo_root)
        if entries:
            paths = [path for _status, path in entries]
            raise SeqRefusal("E_SEQ_DIRTY_TREE",
                             "the operator tree is dirty (%d path(s)); commit or "
                             "stash before launching a chain" % len(paths),
                             detail={"paths": paths[:40], "count": len(paths)})

    def _check_branch_absent(self) -> None:
        if _git_has_ref(self.repo_root, "refs/heads/seq/%s" % self.task_id):
            raise SeqRefusal("E_SEQ_BRANCH_EXISTS",
                             "branch seq/%s already exists; a chain never reuses, "
                             "resets or forces a branch" % self.task_id)

    def _snapshot_git_substrate(self) -> Dict[str, Optional[str]]:
        """Hash `.git/config`, every hook and `.gitattributes` at launch."""
        git_dir_raw = _git(self.repo_root, "rev-parse", "--absolute-git-dir").strip()
        git_dir = Path(git_dir_raw)
        snapshot: Dict[str, Optional[str]] = {
            "config": _sha256_file(git_dir / "config"),
            "gitattributes": _sha256_file(self.repo_root / ".gitattributes"),
        }
        hooks = git_dir / "hooks"
        if hooks.is_dir():
            for path in sorted(hooks.iterdir()):
                if path.is_file() and not path.name.endswith(".sample"):
                    snapshot["hooks/" + path.name] = _sha256_file(path)
        return snapshot

    def _check_git_substrate(self) -> None:
        observed = self._snapshot_git_substrate()
        if observed != self.git_snapshot:
            changed = sorted(key for key in set(observed) | set(self.git_snapshot)
                             if observed.get(key) != self.git_snapshot.get(key))
            raise SeqRefusal("E_SEQ_GIT_VIOLATION",
                             ".git/config, .git/hooks or .gitattributes changed "
                             "during the chain: %s" % ", ".join(changed),
                             status="aborted", stop_reason="git_violation",
                             detail={"kind": "git_config_changed", "paths": changed})

    def _create_branch(self) -> None:
        code, _out, err = _git_code(self.repo_root, "branch", "seq/%s" % self.task_id,
                                    self.operator_head)
        if code != 0:
            raise SeqRefusal("E_SEQ_BAD_CONFIG",
                             "cannot create branch seq/%s: %s"
                             % (self.task_id, (err or "").strip()[:300]))
        self.branch_created = True

    def _abandon_branch(self) -> None:
        """Delete the chain branch. Retention/violation refs stay reachable.

        The cleanup commands written into `stale.json` are what an operator runs
        to delete abandoned step refs; the chain does not destroy evidence it was
        asked to retain (a violation commit is retained by design).
        """
        if not self.branch_created:
            return
        _git_code(self.repo_root, "branch", "-D", "seq/%s" % self.task_id)
        self.branch_created = False

    def _new_worktree(self, name: str, base: str) -> Path:
        path = self.seq_dir / name / "tree"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise SeqRefusal("E_SEQ_WORKTREE_FAILED",
                             "cannot create the worktree parent for %s: %s"
                             % (name, exc),
                             status="aborted", stop_reason="worktree_failed")
        if path.exists():
            self._remove_worktree(path)
        code, _out, err = _git_code(self.repo_root, "worktree", "add",
                                    "--detach", str(path), base)
        if code != 0:
            raise SeqRefusal("E_SEQ_WORKTREE_FAILED",
                             "git worktree add failed for %s: %s"
                             % (name, (err or "").strip()[:300]),
                             status="aborted", stop_reason="worktree_failed")
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass
        return path

    def _remove_worktree(self, path: Optional[Path]) -> None:
        if path is None:
            return
        path = Path(path)
        if not path.exists():
            _git_code(self.repo_root, "worktree", "prune")
            return
        code, _out, _err = _git_code(self.repo_root, "worktree", "remove",
                                     "--force", str(path))
        if code != 0:
            shutil.rmtree(path, ignore_errors=True)
        _git_code(self.repo_root, "worktree", "prune")

    def _worktree_base_worktree(self) -> Path:
        """A worktree at the base commit, used for the baseline verify."""
        return self._new_worktree("baseline", self.base_commit)

    def _run_baseline_verify(self) -> None:
        tree = self._new_worktree("baseline", self.base_commit)
        try:
            self.baseline_report = self._run_verifier(
                self.seq_dir, tree, label="baseline")
        finally:
            self._remove_worktree(tree)
        payload = {
            "schema_version": SCHEMA_VERSION,
            "task_id": self.task_id,
            "commit": self.base_commit,
            "baseline_ref": self.baseline_reference,
            "report": self.baseline_report,
            "resolved_checks": sorted(
                (self.baseline_report or {}).get("checks") or {}),
            "recorded_at": _utc_now(),
        }
        self._write_record("baseline.json", payload)
        if (self.baseline_report or {}).get("state") == "unavailable":
            raise SeqRefusal(
                "E_SEQ_VERIFY_UNAVAILABLE",
                "the configured verifier cannot start or timed out on the "
                "baseline: %s" % (self.baseline_report or {}).get("reason", ""),
                detail={"report": self.baseline_report})

    def _finalise_expectations(self) -> None:
        assert self.expectations is not None
        report = self.baseline_report or {}
        checks = sorted(report.get("checks") or {})
        if self.expectations.explicit_acceptance is not None:
            self.acceptance_checks = list(self.expectations.explicit_acceptance)
        elif self.expectations.ref == "task+verify":
            self.acceptance_checks = list(checks)
        else:
            self.acceptance_checks = list(
                self.expectations.resolved.get("acceptance") or [])
        if self.expectations.explicit_non_regression is not None:
            self.known_working = list(self.expectations.explicit_non_regression)
        elif self.settings["known_working"]:
            self.known_working = list(self.settings["known_working"])
        else:
            self.known_working = [name for name in checks
                                  if (report.get("checks") or {}).get(name) == "pass"]
        resolved = dict(self.expectations.resolved)
        if self.expectations.ref == "task+verify":
            resolved = {"task": {"sha256": _sha256_text(self.task_description)},
                        "verify": {"checks": self.acceptance_checks}}
        else:
            resolved = dict(self.expectations.resolved)
            resolved.setdefault("verify", {"checks": self.acceptance_checks})
        self.expectations.resolved = resolved
        self.expectations.sha256 = _sha256_text(json.dumps(resolved, sort_keys=True))
        if self.acceptance_checks:
            self.checks_source_sha256 = (
                self.expectations.artifact_sha256
                if self.expectations.artifact_path is not None
                else _sha256_text(json.dumps(self.acceptance_checks)))
        else:
            self.checks_source_sha256 = None

    def _write_launch_snapshot(self) -> None:
        assert self.expectations is not None
        settings = {key: value for key, value in self.settings.items()
                    if key != "max_steps_effective"}
        payload = {
            "schema_version": SCHEMA_VERSION,
            "task_id": self.task_id,
            "mode": MODE,
            "workflow": self.workflow,
            "matrix_mode": self.matrix.mode() if self.matrix is not None else None,
            "matrix_revision": self.matrix.revision if self.matrix is not None else None,
            "active_pool": [entry.to_dict() for entry in self.pool],
            "pool_size": len(self.pool),
            "sequence": list(self.sequence),
            "sequence_length": len(self.sequence),
            "sequence_source": self.sequence_source,
            "max_steps": self.settings["max_steps"],
            "max_steps_effective": self.settings["max_steps_effective"],
            "settings": settings,
            "expectations_ref": self.expectations.ref,
            "expectations_resolved": self.expectations.resolved,
            "expectations_sha256": self.expectations.sha256,
            "expectations_mode": self.expectations.mode,
            "acceptance_checks": list(self.acceptance_checks),
            "acceptance_state": "known" if self.acceptance_checks else "unknown",
            "checks_source_sha256": getattr(self, "checks_source_sha256", None),
            "baseline_ref": self.baseline_reference,
            "baseline_adapter": self.settings["baseline_adapter"],
            "known_working": list(self.known_working),
            "task_sha256": _sha256_text(self.task_description),
            "spec_path": self.settings["spec_path"],
            "spec_sha256": self._spec_sha(self.base_commit),
            "backend_control": self.backend_control,
            "backend_distinct": self.backend_control == "distinct",
            "backend_declared": [
                {"harness": harness,
                 "agent": self._spec(harness).id,
                 "api_backend": self._spec(harness).api_backend,
                 "api_base": self._spec(harness).api_base}
                for harness in self.sequence],
            "operator_head": self.operator_head,
            "contract_sha256": self.contract_sha256,
            "test_tamper": self.settings["test_tamper"],
            "test_roots": list(self.settings["test_roots"]),
            "pin_test_config": list(self.settings["pin_test_config"]),
            "max_concurrent_chains": self.settings["max_concurrent_chains"],
            "lock_slot": self.lock.slot if self.lock is not None else None,
            "lock_wait_s": round(self.lock.wait_s, 3) if self.lock is not None else None,
            "lock_reclaimed": self.lock.reclaimed if self.lock is not None else None,
            "launch_skipped": [{"step": index, "health": health}
                               for index, health in sorted(self.launch_skipped.items())],
            "created_at": _utc_now(),
        }
        if getattr(self, "_prior_run", None):
            payload["prior_run"] = self._prior_run
        self._write_record("seq.json", payload, at_task_dir=True)
        self.snapshot = payload

    def _finalise_launch_snapshot(self) -> None:
        """Rewrite ``seq.json`` with its terminal state (PART 483).

        The launch snapshot used to stay a launch record forever, so a reader of
        ``seq.json`` saw no status and no winner while ``result.json`` did. The
        run record and the launch record now agree.
        """
        payload = dict(getattr(self, "snapshot", {}) or {})
        if not payload:
            return
        payload.update({
            "status": self.result.get("status"),
            "stop_reason": self.result.get("stop_reason"),
            "winner": None, "promoted": None,
            "promoted": self.result.get("promoted"),
            "head_commit": self.head_commit,
            "base_commit": self.base_commit,
            "accepted_steps": self.accepted,
            "kept_steps": self.kept,
            "spawned_harnesses": self.spawned,
            "skipped_harnesses": self.skipped,
            "final_output": self.result.get("final_output"),
            "finished_at": _utc_now(),
        })
        self._write_record("seq.json", payload, at_task_dir=True)

    def _spec_sha(self, rev: str) -> Optional[str]:
        spec_path = self.settings.get("spec_path")
        if not spec_path:
            return None
        code, out, _err = _git_code(self.repo_root, "show", "%s:%s" % (rev, spec_path))
        if code != 0:
            return None
        return _sha256_text(out)

    def _baseline_ref(self, commit: Optional[str]) -> str:
        """The adapter's ref for a commit, e.g. ``git:<sha>``; never git-hardcoded."""
        if self.baseline is None or not commit:
            return "unknown"
        try:
            return str(self.baseline.snapshot(commit))
        except Exception:  # noqa: BLE001 - a ref is a record, not a gate
            return "unknown"

    def _spec_sha_from_worktree(self, worktree: Path) -> Optional[str]:
        spec_path = self.settings.get("spec_path")
        if not spec_path:
            return None
        try:
            return _sha256_file(Path(worktree) / spec_path)
        except OSError:
            return None

    def _write_record(self, name: str, payload: Mapping[str, Any],
                      *, at_task_dir: bool = False) -> Path:
        path = ((self.task_dir if at_task_dir else self.seq_dir) / name)
        _atomic_write_json(path, payload, mode=0o700)
        self._written_hashes[str(path)] = str(_sha256_file(path))
        return path

    # -- verification -----------------------------------------------------
    def _run_verifier(self, record_dir: Path, worktree: Path, *,
                      label: str) -> Dict[str, Any]:
        command = self._verify_command()
        if not command:
            return {"state": "unverified", "passed": None, "exit": None,
                    "checks": {}, "failing_tests": None, "seconds": 0.0,
                    "label": label}
        report_path = Path(record_dir) / ("%s-verify-report.json" % label)
        step_verify_path = report_path
        env = os.environ.copy()
        env["PEERFORGE_VERIFY_REPORT"] = str(report_path)
        env["PEERFORGE_WORKTREE"] = str(worktree)
        prior_pythonpath = env.get("PYTHONPATH") or ""
        env["PYTHONPATH"] = (str(worktree) + (os.pathsep + prior_pythonpath
                                              if prior_pythonpath else ""))
        from adverge.subsystems.process_guard import spawn_with_process_guard

        started = time.monotonic()
        try:
            result = spawn_with_process_guard(
                ["/bin/sh", "-lc", command], cwd=str(worktree),
                timeout=float(self.settings["verify_timeout_s"]), env=env)
        except OSError as exc:
            return {"state": "unavailable", "passed": None, "exit": None,
                    "checks": {}, "failing_tests": None, "reason": str(exc),
                    "seconds": time.monotonic() - started, "label": label}
        seconds = time.monotonic() - started
        # PART 420: the sequential chain makes no adversarial-convergence claim,
        # so a receipt cannot withhold anything here. What it can do is record
        # whether the command named a file inside the worktree it was asked to
        # verify — the same measurement PART 418 gates on in `run_plan`, kept as
        # evidence in the step ledger.
        receipts = self._receipt_report(getattr(result, "stdout", ""), worktree)
        if getattr(result, "timed_out", False):
            return {"state": "unavailable", "passed": None, "exit": None,
                    "checks": {}, "failing_tests": None,
                    "reason": "verify_timeout", "seconds": seconds, "label": label,
                    "receipts": receipts}
        exit_code = int(getattr(result, "returncode", 1) or 0)
        if exit_code in (126, 127):
            return {"state": "unavailable", "passed": None, "exit": exit_code,
                    "checks": {}, "failing_tests": None,
                    "reason": "cannot_start", "seconds": seconds, "label": label,
                    "receipts": receipts}
        report: Optional[Dict[str, Any]] = None
        for candidate in (step_verify_path, report_path):
            data = _read_json(candidate)
            if isinstance(data, dict):
                report = data
                break
        if report is None:
            parsed = self._parse_report_text(getattr(result, "stdout", ""))
            report = parsed
        if report is not None:
            normalised = {
                "state": "passed" if report.get("passed") else "failed",
                "passed": bool(report.get("passed")),
                "exit": int(report.get("exit", exit_code)),
                "checks": dict(report.get("checks") or {}),
                "failing_tests": (list(report["failing_tests"])
                                  if isinstance(report.get("failing_tests"), list)
                                  else None),
                "tests_added": list(report.get("tests_added") or []),
                "tests_removed": list(report.get("tests_removed") or []),
                "tests_modified": list(report.get("tests_modified") or []),
                "seconds": seconds,
                "label": label,
                "receipts": receipts,
            }
            return normalised
        # No normalized report: the exit code is a verdict, but there are no
        # test identifiers, so lift is `unknown` and acceptance is `unknown`.
        return {"state": "unverified_report", "passed": exit_code == 0,
                "exit": exit_code, "checks": {}, "failing_tests": None,
                "seconds": seconds, "label": label,
                "receipts": receipts,
                "stdout_bytes": len((getattr(result, "stdout", "") or "").encode())}

    @staticmethod
    def _receipt_report(stdout: str, worktree: Path) -> Dict[str, Any]:
        """PART 420: what the verifier said it read, validated in the worktree."""
        try:
            from adverge.integrity import verify_receipt

            report = verify_receipt.assess(stdout, worktree, (worktree,))
        except Exception as exc:  # noqa: BLE001 - evidence never fails a step
            return {"receipts": 0, "bound": False,
                    "reason": "%s: %s" % (type(exc).__name__, exc)}
        return {"receipts": int(report.get("receipts") or 0),
                "bound": bool(report.get("bound")),
                "reason": str(report.get("reason") or ""),
                "accepted": list(report.get("accepted") or [])[:20],
                "rejected": list(report.get("rejected") or [])[:20]}

    @staticmethod
    def _parse_report_text(text: str) -> Optional[Dict[str, Any]]:
        body = str(text or "").strip()
        if not body.startswith("{"):
            return None
        try:
            data = json.loads(body)
        except ValueError:
            return None
        if not isinstance(data, dict):
            return None
        return data

    # -- the loop ---------------------------------------------------------
    def execute(self) -> Dict[str, Any]:
        self.started_at = time.monotonic()
        self.chain_deadline = self.started_at + float(self.settings["chain_timeout_s"])
        self._budget = self._make_budget()
        self.result = self._blank_result()
        self.result.update({
            "sequence": list(self.sequence),
            "pool_size": len(self.pool),
            "sequence_length": len(self.sequence),
            "branch": "seq/%s" % self.task_id,
            "task_dir": str(self.task_dir),
            "contract_sha256": self.contract_sha256,
            "backend_control": self.backend_control,
            "backend_distinct": self.backend_control == "distinct",
            "operator_head": self.operator_head,
            "baseline_ref": self.baseline_reference,
            "expectations_sha256": (self.expectations.sha256
                                    if self.expectations else None),
            "lock": self.lock.to_dict() if self.lock is not None else None,
        })
        self.last_accepted_report = self.baseline_report
        self.last_accepted_commit = self.base_commit
        self.last_accepted_step = None
        self.head_owner: Optional[Dict[str, Any]] = None
        self.head_commit = self.base_commit
        self.steps: List[Dict[str, Any]] = []
        self.spawned = 0
        self.skipped = 0
        self.accepted = 0
        self.kept = 0
        self._consecutive_no_lift = 0
        self._status_override: Optional[str] = None
        self._stop_reason: Optional[str] = None
        self._preserved_worktrees: List[str] = []
        self._handoff_truncated = False
        self._expectations_modified = False
        stop = None
        for index, harness in enumerate(self.sequence, 1):
            outcome = self._run_step(index, harness)
            record = outcome["record"]
            # The ledger closes with the step's decision, before the record is
            # stored, so the record and the ledger describe the same step.
            self._close_step_scope(record)
            self.steps.append(record)
            self._write_handoff()
            error = record.get("error")
            self._emit("seq_step_decided", {
                "task_id": self.task_id, "step": index,
                "agent": record.get("harness"),
                "decision": record.get("decision"),
                "status": self._status_override or "running",
                "lift": record.get("lift"),
                "commit": record.get("commit"),
                "error_code": (error or {}).get("code")
                if isinstance(error, Mapping) else None,
            })
            if self.graph is not None:
                try:
                    self.graph.add_node("SEQ_STEP_%d" % index, "step",
                                        {"agent": harness,
                                         "decision": outcome["record"].get("decision"),
                                         "commit": outcome["record"].get("commit")})
                except Exception:  # noqa: BLE001 - the graph is a projection
                    pass
            if outcome["stop"]:
                stop = outcome["stop"]
                break
            if outcome["stop_rule"]:
                self._status_override = "no_lift"
                self._stop_reason = "stop_rule"
                break
        self._finalise()
        return self.result

    def _make_budget(self) -> Any:
        try:
            from adverge.budget.limits import RunBudget

            return RunBudget.from_session(self.session)
        except ValueError as exc:
            raise SeqRefusal("E_SEQ_BAD_CONFIG", "invalid run budget: %s" % exc)

    def _blank_result(self) -> Dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "task_id": self.task_id,
            "mode": MODE,
            "status": "failed",
            "stop_reason": None,
            "error": None,
            "code": None,
            "winner": None, "promoted": None,
            "steps": [],
            "sequence": list(self.sequence),
            "sequence_length": len(self.sequence),
            "pool_size": len(self.pool),
            "spawned_harnesses": 0,
            "skipped_harnesses": 0,
            "accepted_steps": 0,
            "branch": None,
            "task_dir": str(self.task_dir),
            "contract_sha256": self.contract_sha256,
            "backend_control": self.backend_control,
            "cost": None,
        }

    def _step_dir(self, index: int, harness: str) -> Path:
        return self.seq_dir / ("step-%d-%s" % (index, harness))

    def _run_step(self, index: int, harness: str) -> Dict[str, Any]:
        spec = self._spec(harness)
        step_dir = self._step_dir(index, harness)
        step_dir.mkdir(parents=True, exist_ok=True)
        message_path = step_dir / "message.txt"
        base_tip = self.head_commit
        used_before = list(self.sequence[:index - 1])
        remaining_before = [entry.harness for entry in self.pool
                            if entry.harness not in used_before]
        record: Dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "n": index,
            "agent": spec.id,
            "harness": harness,
            "spawned": False,
            "api_backend": spec.api_backend,
            "api_base": spec.api_base,
            "api_backend_observed": "unknown",
            "base_commit": base_tip,
            "commit": None,
            "baseline_ref_before": self._baseline_ref(base_tip),
            "baseline_ref_after": self._baseline_ref(base_tip),
            "expectations_sha256": (self.expectations.sha256
                                    if self.expectations else None),
            "worktree_head_before": base_tip,
            "worktree_head_after": None,
            "operator_head_before": self.operator_head,
            "operator_head_after": None,
            "remaining_pool_before": remaining_before,
            "remaining_pool_after": [entry.harness for entry in self.pool
                                     if entry.harness not in used_before + [harness]],
            "harness_reused": False,
            "diff_stat": "no files changed",
            "staged_paths": [],
            "message_sha256": None,
            "verification": {"state": "skipped", "passed": None},
            "acceptance": {},
            "known_working_preserved": {"checked": [], "manual": [],
                                        "failed": []},
            "decision": None,
            "kept_at_head": False,
            "lift": None,
            "baseline_step": (self.last_accepted_step["n"]
                              if self.last_accepted_step else None),
            "baseline_commit": self.last_accepted_commit,
            "health": None,
            "error": None,
            "tokens_in": None,
            "tokens_out": None,
            "seconds": None,
            "tamper_seconds": None,
            "worktree_path": None,
            "prompt_sha256": None,
            "prior_outputs": None,
            "contract_sha256": self.contract_sha256,
            "tests_added": [],
            "tests_removed": [],
            "tests_modified": [],
            "tamper_check": ("enabled" if self.settings["test_tamper"]
                             else "disabled"),
            "spec_modified": None,
            "spec_sha256_after": None,
            "budget_before": self._budget_state(),
            "budget_after": None,
            "step_budget": None,
            "step_budget_overshoot": False,
            "lock_wait_s": round(self.lock.wait_s, 3) if self.lock is not None else None,
            "redaction_version": handoff.REDACTION_VERSION,
            "message_path": str(message_path),
        }
        self._emit("seq_step_started", {
            "task_id": self.task_id, "step": index, "agent": harness,
            "status": "running", "mode": MODE})
        # ── boundary checks ──────────────────────────────────────────────
        try:
            boundary = self._step_boundary(index, harness)
        except SeqRefusal as exc:
            record["error"] = {"code": exc.code, "message": exc.message,
                               **exc.detail}
            record["decision"] = "skipped"
            record["lift"] = "skipped"
            record["health"] = exc.detail.get("health")
            self._status_override = "aborted"
            self._stop_reason = exc.stop_reason
            self._consecutive_no_lift = 0
            self._write_step_records(step_dir, record)
            return {"record": record,
                    "stop": {"status": "aborted", "stop_reason": exc.stop_reason},
                    "stop_rule": False}
        if boundary is not None:
            record.update(boundary["record_update"])
            record["decision"] = "skipped"
            record["lift"] = "skipped"
            record["remaining_pool_after"] = [
                entry.harness for entry in self.pool
                if entry.harness not in used_before + [harness]]
            if boundary.get("health_skip"):
                self.skipped += 1
            self._consecutive_no_lift = 0
            self._write_step_records(step_dir, record)
            return {"record": record, "stop": boundary["stop"],
                    "stop_rule": False}
        # ── worktree + spawn + verify + commit + decide ──────────────────
        record["health"] = health_for(self._spec(harness),
                                      circuit=self._circuit(),
                                      llm_id=self._llm_for(harness))
        worktree: Optional[Path] = None
        preserve = False
        try:
            worktree = self._new_worktree("step-%d-%s" % (index, harness), base_tip)
            record["worktree_path"] = str(worktree)
            record["worktree_head_before"] = _git_head(worktree) or base_tip
            prompt, truncated = self._build_prompt(
                index=index, harness=harness, base_commit=base_tip,
                message_path=message_path, remaining_before=remaining_before)
            self._handoff_truncated = bool(self._handoff_truncated or truncated)
            record["prompt_sha256"] = _sha256_text(prompt)
            record["prior_outputs"] = dict(self._prior_outputs_meta or {})
            # PART 483: what the composition did to the prompt this step was
            # shown — the window, the fit, the measured utilisation and the
            # threshold action. A reader can prove the bound without replaying.
            record["context"] = dict(getattr(self, "_context_meta", {}) or {})
            step_budget = self._step_budget(index)
            record["step_budget"] = step_budget
            if self._budget is not None:
                spent = self._spent_usd()
                reason = self._budget.check(
                    spent if self._budget.max_cost_usd is not None else None)
                if reason:
                    return self._aborted(record, step_dir,
                                         code=None,
                                         message="chain budget exhausted: %s" % reason,
                                         stop_reason="budget")
                self._budget.charge()
            if self.abort_requested():
                return self._aborted(record, step_dir, code=None,
                                     message=self._abort_message(),
                                     stop_reason="cancelled")
            self._chain_spent_before = self._spent_usd()
            started = time.monotonic()
            outcome = self._spawn(index, harness, prompt, worktree)
            record["spawned"] = True
            record["seconds"] = round(time.monotonic() - started, 3)
            self.spawned += 1
            self._write_agent_log(step_dir, harness, outcome)
            self._record_flat_cost(index, harness)
            record["worktree_head_after"] = _git_head(worktree)
            self._check_runner_owns_commit(worktree, base_tip, index, harness)
            self._check_operator_unchanged_midstep()
            if self.abort_requested():
                # safe point after the spawn: the step is not committed, the
                # worktree is discarded by the normal cleanup path.
                return self._aborted(record, step_dir, code=None,
                                     message=self._abort_message(),
                                     stop_reason="cancelled")
            # ── step budget ─────────────────────────────────────────────
            step_spent = self._step_cost(index)
            over = (step_budget is not None and step_spent is not None
                    and step_spent > step_budget)
            record["step_budget_overshoot"] = bool(over)
            record["budget_after"] = self._budget_state()
            if getattr(outcome, "timed_out", False) or \
                    int(getattr(outcome, "returncode", 1) or 0) != 0:
                return self._step_failed(
                    record, step_dir, index,
                    error={"exit": int(getattr(outcome, "returncode", 1) or 0),
                           "timeout": bool(getattr(outcome, "timed_out", False))})
            if over:
                return self._step_failed(
                    record, step_dir, index,
                    error={"exit": None, "timeout": False,
                           "reason": "step_budget",
                           "step_budget": step_budget,
                           "spent": step_spent},
                    decision_reason="step_budget")
            # ── pathspec + guard + verify + commit ──────────────────────
            # Clear anything the agent staged before the pathspec is read:
            # a staged-then-deleted file must not become a refusal, and the
            # runner's commit must never inherit the agent's index (§6.5 rule 4).
            self._clear_index(worktree)
            changes = _git_status_entries(worktree)
            paths = self._pathspec(worktree, changes)
            self._guard_paths(worktree, paths, changes)
            verification = self._run_verifier(step_dir, worktree,
                                              label="step-%d" % index)
            record["verification"] = verification
            tamper = self._tamper_check(step_dir, worktree, index, paths, changes)
            record.update({key: tamper[key] for key in
                           ("tests_added", "tests_removed", "tests_modified",
                            "tamper_check", "tamper_seconds")})
            if verification.get("state") == "unavailable":
                raise SeqRefusal(
                    "E_SEQ_VERIFY_UNAVAILABLE",
                    "the verifier could not complete for step %d: %s"
                    % (index, verification.get("reason", "")),
                    status="aborted", stop_reason=None,
                    detail={"step": index, "report": verification})
            spec_after = self._spec_sha_from_worktree(worktree)
            record["spec_sha256_after"] = spec_after
            record["spec_modified"] = (
                None if self.settings.get("spec_path") is None
                else spec_after != self._spec_sha(base_tip))
            record["remaining_pool_after"] = [
                entry.harness for entry in self.pool
                if entry.harness not in used_before + [harness]]
            if not paths:
                record["decision"] = "no_change"
                record["lift"] = "no_change"
                record["acceptance"] = {
                    "state": "unknown" if not self.acceptance_checks else "known",
                    "checks": list(self.acceptance_checks),
                    "result": "no_change"}
                record["worktree_head_after"] = _git_head(worktree)
                record["budget_after"] = self._budget_state()
                self._write_step_records(step_dir, record)
                return {"record": record, "stop": None, "stop_rule": False}
            message = self._read_agent_message(message_path)
            record["message_sha256"] = _sha256_text(message)
            commit = self._commit_step(
                index=index, harness=harness, worktree=worktree,
                paths=paths, step_dir=step_dir, base=base_tip,
                agent_message=message, changes=changes)
            record["commit"] = commit
            record["diff_stat"] = _git_shortstat(self.repo_root, base_tip, commit)
            record["staged_paths"] = sorted(paths)
            record["worktree_head_after"] = _git_head(worktree)
            # ── decide ──────────────────────────────────────────────────
            decision, lift, acceptance, preserved = self._decide(
                index=index, harness=harness, verification=verification,
                tamper=tamper, paths=paths, commit=commit)
            kept_at_head = bool(getattr(self, "_pending_kept", False))
            record.update({"decision": decision, "lift": lift,
                           "acceptance": acceptance,
                           "known_working_preserved": preserved,
                           "kept_at_head": kept_at_head})
            record["operator_head_after"] = self.operator_head
            record["budget_after"] = self._budget_state()
            self._set_retention_ref(index, commit)
            if decision == "rejected_regression" and not kept_at_head and \
                    self.settings["on_regression"] == "revert":
                # The git adapter's restore is the branch-tip assertion; the tip
                # never advanced for a rejected step, so this is the explicit
                # revert call the adapter interface promises.
                self.baseline.restore(self._baseline_ref(self.head_commit))
            if kept_at_head:
                self._advance_tip(base_tip, commit)
                self.head_commit = commit
                self.head_owner = record
                self.last_accepted_commit = commit
                self.last_accepted_step = record
                self.last_accepted_report = verification
                self.baseline_reference = self._baseline_ref(commit)
                record["baseline_ref_after"] = self._baseline_ref(commit)
                if decision == "accepted":
                    self.accepted += 1
                else:
                    self.kept += 1
            stop = None
            stop_reason = None
            if decision == "rejected_regression" and \
                    self.settings["on_regression"] == "abort":
                self._status_override = "aborted"
                self._stop_reason = "regression_abort"
                stop = {"status": "aborted", "stop_reason": "regression_abort"}
            stop_rule = self._update_stop_rule(lift)
            self._write_step_records(step_dir, record)
            return {"record": record, "stop": stop, "stop_rule": stop_rule}
        except SeqRefusal as exc:
            if exc.code in ("E_SEQ_COMMIT_FAILED", "E_SEQ_GIT_VIOLATION"):
                preserve = True
            record["decision"] = "failed"
            record["lift"] = "failed"
            record["error"] = {"code": exc.code, "message": exc.message,
                               **exc.detail}
            record["remaining_pool_after"] = [
                entry.harness for entry in self.pool
                if entry.harness not in used_before + [harness]]
            self._status_override = "aborted"
            if exc.stop_reason is not None:
                self._stop_reason = exc.stop_reason
            self._consecutive_no_lift = 0
            self._write_step_records(step_dir, record)
            self.steps.append(record)
            raise
        except GitError as exc:
            preserve = True
            record["decision"] = "failed"
            record["lift"] = "failed"
            record["error"] = {"code": "E_SEQ_COMMIT_FAILED",
                               "message": str(exc)}
            self._status_override = "aborted"
            self._stop_reason = "commit_failed"
            self._write_step_records(step_dir, record)
            self.steps.append(record)
            raise SeqRefusal("E_SEQ_COMMIT_FAILED", str(exc), status="aborted",
                             stop_reason="commit_failed")
        finally:
            if worktree is not None:
                if preserve:
                    self._preserved_worktrees.append(str(worktree))
                    record["worktree_preserved"] = True
                    try:
                        _atomic_write_json(step_dir / "record.json", record)
                    except OSError:
                        pass
                else:
                    self._remove_worktree(worktree)

    def _spawn(self, index: int, harness: str, prompt: str, worktree: Path) -> Any:
        spec = self._spec(harness)
        invocation = self._invocation(harness)
        remaining_chain = max(1.0, self.chain_deadline - time.monotonic())
        timeout_s = max(1, int(min(float(self.settings["step_timeout_s"]),
                                   remaining_chain)))
        base_env = dict(os.environ)
        base_env.update({
            "PEERFORGE_TASK_ID": self.task_id,
            "PEERFORGE_STEP": str(index),
            "PEERFORGE_WORKTREE": str(worktree),
            "PEERFORGE_MESSAGE_PATH": str(self._step_dir(index, harness) / "message.txt"),
            "PEERFORGE_CHAIN_MODE": MODE,
        })
        # PART 483: the fitted prompt's window travels with the spawn, exactly as
        # the non-chain engine already does; a harness that reads it knows the
        # budget it is working in, and a cut is visible rather than silent.
        context_meta = dict(getattr(self, "_context_meta", {}) or {})
        if context_meta.get("window_known"):
            base_env["PEERFORGE_CONTEXT_WINDOW"] = str(context_meta.get("window"))
        if context_meta.get("fitted"):
            base_env["PEERFORGE_CONTEXT_TRUNCATED"] = "1"
        return spawn_member(spec, invocation, prompt, worktree,
                            timeout_s=timeout_s, base_env=base_env)

    def _write_agent_log(self, step_dir: Path, harness: str, outcome: Any) -> None:
        stdout = getattr(outcome, "stdout", "") or ""
        stderr = getattr(outcome, "stderr", "") or ""
        body = handoff.tail_log(
            "exit=%s timed_out=%s\n%s\n%s"
            % (getattr(outcome, "returncode", ""),
               getattr(outcome, "timed_out", False), stderr, stdout))
        path = step_dir / "agent.log"
        _atomic_write_text(path, body + ("\n" if not body.endswith("\n") else ""))
        self._written_hashes[str(path)] = str(_sha256_file(path))

    def _read_agent_message(self, message_path: Path) -> str:
        try:
            # A harness may write a non-UTF-8 byte (a pasted binary fragment);
            # a decode error must not kill the chain. A message that is mostly
            # replacements is binary, so it becomes a bounded pointer.
            data = Path(message_path).read_bytes()
            raw, facts = context_plan.decode_for_carry(data)
            if facts.get("binary"):
                return context_plan.binary_pointer(message_path, facts.get("bytes"),
                                                   kind="binary message")
        except OSError:
            return ""
        bounded, _truncated = handoff.truncate_message(raw)
        return bounded

    def _record_flat_cost(self, index: int, harness: str) -> None:
        tracker = self.cost_tracker
        if tracker is None:
            return
        spec = self._spec(harness)
        flat = getattr(spec, "cost_per_call_usd", None)
        try:
            if flat is not None:
                tracker.record_agent_cost(spec.id, 0, float(flat))
        except Exception:  # noqa: BLE001 - accounting never fails a step
            pass

    def _spent_usd(self) -> float:
        return float(getattr(self.cost_tracker, "cost", 0.0) or 0.0) if \
            self.cost_tracker is not None else 0.0

    def _step_cost(self, index: int) -> Optional[float]:
        if self.cost_tracker is None:
            return None
        return round(self._spent_usd() - self._chain_spent_before, 6)

    def _budget_state(self) -> Optional[Dict[str, Any]]:
        if self._budget is None:
            return None
        try:
            from adverge.budget.limits import RunBudget

            state = {"max_wall_seconds": self._budget.max_wall_seconds,
                     "max_agent_calls": self._budget.max_agent_calls,
                     "max_cost_usd": self._budget.max_cost_usd,
                     "elapsed_s": round(self._budget.elapsed(), 3),
                     "calls": self._budget.calls}
            return state
        except Exception:  # noqa: BLE001
            return None

    def _step_budget(self, index: int) -> Optional[float]:
        explicit = self.settings.get("step_max_cost_usd")
        if explicit is not None:
            return float(explicit)
        if self._budget is None or self._budget.max_cost_usd is None:
            return None
        remaining_steps = max(1, self.max_steps_planned - index + 1)
        remaining = max(0.0, float(self._budget.max_cost_usd) - self._spent_usd())
        return round(remaining / remaining_steps, 6)

    def _update_stop_rule(self, lift: Optional[str]) -> bool:
        if not self.settings["stop_on_no_lift"]:
            return False
        if lift in ("flat", "no_change"):
            self._consecutive_no_lift += 1
        else:
            self._consecutive_no_lift = 0
        return self._consecutive_no_lift >= int(self.settings["stop_after"])

    def _step_boundary(self, index: int, harness: str) -> Optional[Dict[str, Any]]:
        """Everything checked before a step spawns. Returns a skip record or None."""
        if self.abort_requested():
            self._status_override = "aborted"
            self._stop_reason = "cancelled"
            return {"record_update": {"error": {"code": None,
                                                "message": self._abort_message()}},
                    "stop": {"status": "aborted", "stop_reason": "cancelled"}}
        if self._stop_requested():
            self._status_override = "aborted"
            self._stop_reason = "cancelled"
            return {"record_update": {"error": {"code": None,
                                                "message": "operator stop request"}},
                    "stop": {"status": "aborted", "stop_reason": "cancelled"}}
        if time.monotonic() >= self.chain_deadline:
            self._status_override = "aborted"
            self._stop_reason = "chain_timeout"
            return {"record_update": {"error": {"code": None,
                                                "message": "chain wall clock expired"}},
                    "stop": {"status": "aborted", "stop_reason": "chain_timeout"}}
        self._expectations_changed()
        try:
            self._check_operator_unchanged()
            self._check_tip()
            self._check_git_substrate()
            self._check_contract_pin()
        except SeqRefusal as exc:
            if exc.status != "aborted":
                raise
            self._status_override = exc.status
            self._stop_reason = exc.stop_reason
            return {"record_update": {"error": {"code": exc.code,
                                                "message": exc.message,
                                                **exc.detail}},
                    "stop": {"status": exc.status, "stop_reason": exc.stop_reason}}
        circuit = self._circuit()
        spec = self._spec(harness)
        health = health_for(spec, circuit=circuit, llm_id=self._llm_for(harness))
        if not health["healthy"]:
            if self.settings["on_unhealthy"] == "abort":
                self._status_override = "aborted"
                self._stop_reason = "health_skipped"
                return {
                    "record_update": {"health": health,
                                      "error": {"code": "E_SEQ_UNHEALTHY",
                                                "message": "harness unhealthy: %s"
                                                           % health["reason"]}},
                    "stop": {"status": "aborted",
                             "stop_reason": "health_skipped"}}
            return {"record_update": {"health": health},
                    "stop": None, "health_skip": True}
        return None

    def _stop_requested(self) -> bool:
        return (self.task_dir / "research_stop.json").is_file()

    def _expectations_changed(self) -> bool:
        if self.expectations is None:
            return False
        if self.expectations.artifact_path is None:
            return False
        current = _sha256_file(self.expectations.artifact_path)
        if current == self.expectations.artifact_sha256:
            return False
        if self.expectations.mode == "baseline":
            self._expectations_modified = True
            self.expectations.artifact_sha256 = current
            self.expectations.sha256 = str(current)
            return False
        raise SeqRefusal("E_SEQ_EXPECTATIONS_CHANGED",
                         "expectations artifact %s changed during the chain and "
                         "expectations_mode is immutable"
                         % self.expectations.ref,
                         status="aborted", stop_reason=None)

    def _check_operator_unchanged(self) -> None:
        current = _git_head(self.repo_root)
        if current != self.operator_head:
            raise SeqRefusal("E_SEQ_OPERATOR_MOVED",
                             "the operator HEAD moved during the chain: launch was "
                             "%s, now %s" % (self.operator_head, current),
                             status="aborted", stop_reason="operator_moved",
                             detail={"operator_head": self.operator_head,
                                     "observed": current})
        entries = _git_status_entries(self.repo_root)
        if entries:
            paths = [path for _status, path in entries]
            raise SeqRefusal("E_SEQ_DIRTY_TREE",
                             "the operator tree became dirty during the chain "
                             "(%d path(s))" % len(paths),
                             status="aborted", stop_reason="operator_moved",
                             detail={"paths": paths[:40], "count": len(paths)})

    def _check_operator_unchanged_midstep(self) -> None:
        self._check_operator_unchanged()

    def _check_tip(self) -> None:
        observed = _git_ref(self.repo_root, "refs/heads/seq/%s" % self.task_id)
        if observed != self.head_commit:
            raise SeqRefusal("E_SEQ_GIT_VIOLATION",
                             "branch tip moved during the chain: expected %s, "
                             "observed %s" % (self.head_commit, observed),
                             status="aborted", stop_reason="git_violation",
                             detail={"kind": "tip_moved",
                                     "expected": self.head_commit,
                                     "observed": observed})

    def _check_contract_pin(self) -> None:
        try:
            observed, _text = handoff.pinned_sha256()
        except handoff.ContractError as exc:
            raise SeqRefusal("E_SEQ_BAD_CONFIG",
                             "the pinned handoff contract became unusable: %s" % exc,
                             status="aborted", stop_reason="contract_invalid")
        if observed != self.contract_sha256:
            raise SeqRefusal("E_SEQ_BAD_CONFIG",
                             "pinned contract hash changed: recorded %s, observed "
                             "%s" % (self.contract_sha256, observed),
                             status="aborted", stop_reason="contract_invalid",
                             detail={"recorded": self.contract_sha256,
                                     "observed": observed})

    def _check_runner_owns_commit(self, worktree: Path, base: str, index: int,
                                  harness: str) -> None:
        head = _git_head(worktree)
        if head != base:
            self._retain_violation(index, harness, head)
            raise SeqRefusal("E_SEQ_GIT_VIOLATION",
                             "the agent moved the worktree HEAD (agent_commit): "
                             "base %s, observed %s" % (base, head),
                             status="aborted", stop_reason="git_violation",
                             detail={"kind": "agent_commit", "base": base,
                                     "observed": head,
                                     "violation_ref": self._violation_ref(index)})
        if not _git_is_detached(worktree):
            raise SeqRefusal("E_SEQ_GIT_VIOLATION",
                             "the step worktree is on a branch, not detached "
                             "(branch_switch)",
                             status="aborted", stop_reason="git_violation",
                             detail={"kind": "branch_switch"})

    def _violation_ref(self, index: int) -> str:
        return "refs/seq/%s/violation-step-%d" % (self.task_id, index)

    def _retain_violation(self, index: int, harness: str, commit: str) -> None:
        if not commit:
            return
        _git_code(self.repo_root, "update-ref", self._violation_ref(index), commit)

    def _set_retention_ref(self, index: int, commit: str) -> None:
        _git_code(self.repo_root, "update-ref",
                  "refs/seq/%s/step-%d" % (self.task_id, index), commit)

    def _advance_tip(self, expected_old: str, commit: str) -> None:
        code, _out, err = _git_code(
            self.repo_root, "update-ref",
            "refs/heads/seq/%s" % self.task_id, commit, expected_old)
        if code != 0:
            raise SeqRefusal("E_SEQ_GIT_VIOLATION",
                             "branch tip update failed (comparison expected %s): %s"
                             % (expected_old, (err or "").strip()[:300]),
                             status="aborted", stop_reason="git_violation",
                             detail={"kind": "tip_moved"})

    # -- pathspec / guard / commit ---------------------------------------
    def _pathspec(self, worktree: Path,
                  changes: Sequence[Tuple[str, str]]) -> List[str]:
        tasks_prefix = str(self.task_dir.relative_to(self.repo_root))
        agents_rel = self._agents_relative()
        paths: List[str] = []
        seen = set()
        for _status, path in changes:
            clean = path.replace("\\", "/")
            if not clean or clean in seen:
                continue
            seen.add(clean)
            if clean == tasks_prefix or clean.startswith(tasks_prefix.rstrip("/") + "/"):
                continue
            if clean == _CONTRACT_REL:
                continue  # the pinned contract is never committed by the runner
            paths.append(clean)
        return sorted(paths)

    def _agents_relative(self) -> Optional[str]:
        if self.registry is None or not self.registry.source:
            return None
        source = Path(self.registry.source)
        if source.is_absolute():
            if _is_relative_to(source, self.repo_root):
                return str(source.relative_to(self.repo_root)).replace("\\", "/")
            return None
        return str(source).replace("\\", "/")

    def _guard_paths(self, worktree: Path,
                     paths: Sequence[str],
                     changes: Sequence[Tuple[str, str]]) -> None:
        """Refuse a denied, escaping or oversized path before anything is staged."""
        agents_rel = self._agents_relative()
        deny = list(self.settings["deny_paths"])
        max_bytes = int(self.settings["max_file_bytes"])
        root = Path(worktree).resolve()
        change_map = {path: status for status, path in changes}

        def refuse(path: str, reason: str, **detail: Any) -> None:
            raise SeqRefusal(
                "E_SEQ_COMMIT_FAILED",
                "the runner refuses to commit %r (%s)" % (path, reason),
                status="aborted", stop_reason="commit_failed",
                detail={"path": path, "reason": reason, **detail})

        for path in paths:
            full = (Path(worktree) / path)
            resolved = full.resolve()
            if not _is_relative_to(resolved, root):
                refuse(path, "symlink_escape")
            if agents_rel is not None and path == agents_rel:
                refuse(path, "agents_yaml")
            if path.startswith("adverge/contracts/"):
                refuse(path, "contract")
            matched = self._denied(path, deny)
            if matched is not None:
                refuse(path, "deny_paths", pattern=matched)
            if full.is_symlink():
                target = Path(os.path.realpath(full))
                if not _is_relative_to(target, root):
                    refuse(path, "symlink_escape")
            try:
                size = full.lstat().st_size
            except OSError:
                size = 0
            if _status_kind(change_map.get(path, "")) != "removed" \
                    and size > max_bytes:
                refuse(path, "max_file_bytes", size=size, limit=max_bytes)

    @staticmethod
    def _denied(path: str, patterns: Sequence[str]) -> Optional[str]:
        name = path.rsplit("/", 1)[-1]
        for pattern in patterns:
            if fnmatch.fnmatchcase(path, pattern) or \
                    fnmatch.fnmatchcase(name, pattern):
                return pattern
        return None

    @staticmethod
    def _clear_index(worktree: Path) -> None:
        code, _out, err = _git_code(worktree, "reset", "--mixed")
        if code != 0:
            raise SeqRefusal("E_SEQ_COMMIT_FAILED",
                             "git reset --mixed failed in the step worktree: %s"
                             % (err or "").strip()[:300],
                             status="aborted", stop_reason="commit_failed")

    def _commit_step(self, *, index: int, harness: str, worktree: Path,
                     paths: Sequence[str], step_dir: Path, base: str,
                     agent_message: str,
                     changes: Sequence[Tuple[str, str]]) -> str:
        """Commit through the baseline adapter's stage/commit (§6.0/§6.5 rule 4).

        The adapter owns the cleared-index/literal-pathspec/assert/`--only`
        sequence; the chain passes its deny/size guard in as a callback, so a
        refused path never reaches the adapter's stage.
        """
        if self.baseline is None:  # pragma: no cover - adapter built in launch
            raise SeqRefusal("E_SEQ_BASELINE_ADAPTER", "no baseline adapter")
        subject = "%s step %d %s" % (self.settings["commit_prefix"], index, harness)
        bodies = [agent_message] if agent_message else []
        bodies.extend([
            "Step: %d" % index,
            "Agent: %s" % harness,
            "Run: %s" % MODE,
            "Base: %s" % base,
        ])
        message_text = subject + "\n\n" + "\n".join(bodies) + "\n"
        _atomic_write_text(Path(step_dir) / "commit-message.txt", message_text)

        def guard(named: Sequence[str]) -> None:
            self._guard_paths(worktree, list(named), changes)

        try:
            ref = self.baseline.commit(worktree, message_text,
                                       pathspec=list(paths), guard=guard)
        except SeqRefusal:
            raise
        except Exception as exc:  # noqa: BLE001 - adapter failure is a commit refusal
            raise SeqRefusal("E_SEQ_COMMIT_FAILED",
                             "baseline adapter commit failed: %s" % exc,
                             status="aborted", stop_reason="commit_failed")
        head = _git_head(worktree)
        if not head or head == base:
            raise SeqRefusal("E_SEQ_COMMIT_FAILED",
                             "the adapter's commit produced no new commit",
                             status="aborted", stop_reason="commit_failed")
        return str(head)

    # -- decision ---------------------------------------------------------
    def _decide(self, *, index: int, harness: str,
                verification: Mapping[str, Any], tamper: Mapping[str, Any],
                paths: Sequence[str], commit: str) -> Tuple[str, str, Dict[str, Any], Dict[str, Any]]:
        report = self.last_accepted_report
        current = verification
        preserved = self._known_working_preserved(current)
        regressed = self._regressed(report, current, tamper, preserved)
        lift = self._lift(report, current, paths, tamper, preserved)
        accepted_flag, acceptance = self._acceptance(report, current, lift,
                                                     regressed, preserved)
        if regressed:
            policy = self.settings["on_regression"]
            if policy == "keep":
                kept = True
                decision = "rejected_regression"
            else:
                kept = False
                decision = "rejected_regression"
                if policy == "abort":
                    self._status_override = "aborted"
                    self._stop_reason = "regression_abort"
        elif accepted_flag:
            decision = "accepted"
            kept = True
        else:
            decision = "rejected_regression"
            kept = False
        acceptance = dict(acceptance)
        acceptance.update({"baseline_step": (self.last_accepted_step["n"]
                                             if self.last_accepted_step else None),
                           "baseline_commit": self.last_accepted_commit,
                           "decision": decision})
        record_kept = kept
        self._pending_kept = bool(kept)
        return decision, lift, acceptance, preserved

    def _known_working_preserved(self, report: Mapping[str, Any]) -> Dict[str, Any]:
        checks = dict(report.get("checks") or {})
        failing = set(report.get("failing_tests") or [])
        checked: List[str] = []
        manual: List[str] = []
        failed: List[str] = []
        for item in self.known_working:
            if item in checks:
                (checked if checks[item] == "pass" else failed).append(item)
            elif item in failing:
                failed.append(item)
            else:
                manual.append(item)
        return {"checked": checked, "manual": manual, "failed": failed}

    def _regressed(self, previous: Optional[Mapping[str, Any]],
                   current: Mapping[str, Any],
                   tamper: Mapping[str, Any],
                   preserved: Mapping[str, Any]) -> bool:
        if previous is None:
            return False
        prev_fail = previous.get("failing_tests")
        cur_fail = current.get("failing_tests")
        if previous.get("passed") is True and current.get("passed") is not True:
            return True
        if isinstance(prev_fail, list) and isinstance(cur_fail, list):
            if set(cur_fail) - set(prev_fail):
                return True
        prev_checks = dict(previous.get("checks") or {})
        for name, value in (current.get("checks") or {}).items():
            if prev_checks.get(name) == "pass" and value != "pass":
                return True
        if preserved.get("failed"):
            return True
        if current.get("tests_removed"):
            return True
        if tamper.get("tests_removed") or tamper.get("tests_modified"):
            return True
        if tamper.get("baseline_suite_regressed"):
            return True
        return False

    def _lift(self, previous: Optional[Mapping[str, Any]],
              current: Mapping[str, Any], paths: Sequence[str],
              tamper: Mapping[str, Any],
              preserved: Mapping[str, Any]) -> str:
        if not paths:
            return "no_change"
        if previous is None or current is None:
            return "unknown"
        if current.get("tests_removed") or tamper.get("tests_removed") \
                or tamper.get("tests_modified") \
                or tamper.get("baseline_suite_regressed") \
                or preserved.get("failed"):
            return "regressed"
        prev_fail = previous.get("failing_tests")
        cur_fail = current.get("failing_tests")
        if not isinstance(prev_fail, list) or not isinstance(cur_fail, list):
            return "unknown"
        if set(cur_fail) - set(prev_fail):
            return "regressed"
        prev_checks = dict(previous.get("checks") or {})
        cur_checks = dict(current.get("checks") or {})
        for name in set(prev_checks) | set(cur_checks):
            if prev_checks.get(name) == "pass" and cur_checks.get(name) not in (None, "pass"):
                return "regressed"
        if set(prev_fail) - set(cur_fail):
            return "improved"
        for name in cur_checks:
            if prev_checks.get(name) == "fail" and cur_checks.get(name) == "pass":
                return "improved"
        return "flat"

    def _acceptance(self, previous: Optional[Mapping[str, Any]],
                    current: Mapping[str, Any], lift: str, regressed: bool,
                    preserved: Mapping[str, Any]) -> Tuple[bool, Dict[str, Any]]:
        checks = list(self.acceptance_checks)
        state = "known" if checks else "unknown"
        if regressed:
            return False, {"state": state, "checks": checks,
                           "result": "rejected_regression"}
        if not checks:
            accepted = self.settings["on_unknown_acceptance"] == "accept" and \
                lift in ("flat", "improved", "unknown")
            return accepted, {"state": "unknown", "checks": [],
                              "result": "accepted" if accepted else "refused"}
        improved_checks = []
        prev_checks = dict((previous or {}).get("checks") or {})
        cur_checks = dict(current.get("checks") or {})
        for name in checks:
            if prev_checks.get(name) != "pass" and cur_checks.get(name) == "pass":
                improved_checks.append(name)
        failing_checks = [name for name in checks
                          if cur_checks.get(name) != "pass"]
        # Appendix C's worked example records a flat step as accepted while
        # every acceptance check passes. A check that is already green cannot
        # "improve" again, so the acceptance condition is the checks being
        # green (or improving); a still-failing acceptance check refuses the
        # step. An improved check is recorded either way.
        if not failing_checks:
            return True, {"state": "known", "checks": checks,
                          "result": "accepted",
                          "improved_checks": improved_checks}
        return False, {"state": "known", "checks": checks,
                       "result": "not_improved",
                       "failing_checks": failing_checks,
                       "improved_checks": improved_checks}

    # -- handoff + prompt -------------------------------------------------
    def _build_prompt(self, *, index: int, harness: str, base_commit: str,
                      message_path: Path,
                      remaining_before: Sequence[str]) -> Tuple[str, bool]:
        assert self.expectations is not None
        self._prior_composed = {}
        if index <= 1:
            prompt, truncated = handoff.build_prompt(
                task_description=self.task_description, step_n=1,
                contract_text=self.contract_text, values={}, message_path=str(message_path))
            self._prior_outputs_meta = {"steps": [], "chars": 0,
                                        "truncated": False,
                                        "mode": self.settings.get("prior_outputs"),
                                        "tiers": {}}
            return self._apply_context_plan(
                prompt, truncated=truncated, index=index, harness=harness)
        previous = self.steps[-1] if self.steps else {}
        head_owner = self.head_owner or {}
        head_commit = self.head_commit or "unknown"
        diff_stat = "unknown"
        if head_commit != "unknown":
            try:
                diff_stat = _git_shortstat(self.repo_root, self.base_commit,
                                           head_commit)
            except GitError:
                diff_stat = "unknown"
        verification_summary, _verification_truncated = handoff.render_ids(
            self._verification_ids(head_owner))
        known_working, _known_truncated = handoff.render_ids(self.known_working)
        prior_outputs, prior_truncated, prior_chars = self._prior_outputs()
        spec_path = self.settings.get("spec_path")
        spec_sha = self._spec_sha(self.head_commit) if spec_path else None
        values = {
            "prior_state_lede": handoff.prior_state_lede(self.spawned),
            "prev_step_agent": previous.get("harness") or "unknown",
            "prev_step_decision": previous.get("decision") or "unknown",
            "head_owner_agent": head_owner.get("harness") or "unknown",
            "head_commit": head_commit,
            "step_n": index,
            "step_total": len(self.sequence),
            "expectations_ref": self.expectations.ref,
            "expectations_sha256": self.expectations.sha256,
            "acceptance_checks": handoff.render_ids(self.acceptance_checks)[0],
            "baseline_ref": self.baseline_reference or "unknown",
            "known_working": known_working,
            "base_commit": base_commit,
            "prev_commit": self.last_accepted_commit,
            "diff_stat": diff_stat,
            "verification_summary": verification_summary,
            "remaining_pool": ", ".join(previous.get("remaining_pool_after") or [])
                              or "unknown",
            "prior_state_note": handoff.prior_state_note(
                previous.get("decision") or "unknown",
                kept_at_head=bool(previous.get("kept_at_head"))),
            "message_path": str(message_path),
            "acceptance_state": "known" if self.acceptance_checks else "unknown",
            "spec_ref": ("%s (%s)" % (spec_path, (spec_sha or "")[:12])
                         if spec_path else "none"),
            "prior_outputs": prior_outputs,
        }
        composed = dict(getattr(self, "_prior_composed", {}) or {})
        self._prior_outputs_meta = {
            "steps": [entry.get("n") for entry in self._prior_outputs_entries()],
            "chars": prior_chars,
            "truncated": bool(prior_truncated),
            "mode": self.settings.get("prior_outputs"),
            # What each step's report was reduced to (PART 480): "verbatim" is
            # the whole report, then "distill", "fold", "ref", "drop". A reader
            # can tell what the model was shown without re-rendering the prompt.
            "tiers": dict(getattr(self, "_prior_outputs_tiers", {}) or {}),
            # PART 483: the composition's guard. A pointer the ladder dropped is
            # named in a bounded Provenance footer, so compression never loses
            # the place an earlier step's work can be read.
            "provenance": bool(composed.get("provenance")),
            "provenance_cut": bool(composed.get("provenance_cut")),
            "required": list(composed.get("required") or []),
            "missing_before_footer": list(composed.get("missing_before_footer") or []),
            "triggers": list(composed.get("triggers") or []),
        }
        prompt, truncated = handoff.build_prompt(
            task_description=self.task_description, step_n=index,
            contract_text=self.contract_text, values=values,
            message_path=str(message_path))
        return self._apply_context_plan(
            prompt, truncated=truncated, index=index, harness=harness)


    def _close_step_scope(self, record: Dict[str, Any]) -> None:
        """Close the step's invocation ledger; never a reason to fail a step."""
        scope = getattr(self, "_step_scope", None)
        if scope is None:
            return
        try:
            ref = str(record.get("commit") or record.get("artifact_ref") or "")
            if ref:
                scope.effect("artifact", ref, str(record.get("decision") or ""))
            scope.complete(status=str(record.get("decision") or "unknown"))
        except Exception:  # noqa: BLE001
            pass
        self._step_scope = None

    def _prior_outputs_entries(self) -> List[Dict[str, Any]]:
        """The earlier steps whose own report this prompt carries (PART 479).

        `accepted` carries every accepted step's message: the work that survived
        the independent gate is the state the next step builds on. `latest`
        carries the most recent step whatever its decision, for a chain that
        wants the immediately preceding attempt rather than the accepted
        lineage. `off` carries nothing, which is the pre-479 behaviour.
        """
        mode = self.settings.get("prior_outputs") or "accepted"
        if mode == "off":
            return []
        entries: List[Dict[str, Any]] = []
        for step in self.steps:
            if mode == "accepted" and step.get("decision") != "accepted":
                continue
            raw_path = step.get("message_path")
            message = self._read_agent_message(Path(raw_path)) if raw_path else ""
            if not message.strip():
                continue
            entries.append({
                "n": step.get("n"),
                "harness": step.get("harness"),
                "decision": step.get("decision"),
                "commit": step.get("commit") or "",
                "message": message,
                # The fold and ref rungs render from the record, never the
                # message: `diff_stat` is what the chain already measured, and
                # the path plus hash are what a reader follows to the full text.
                "summary": step.get("diff_stat") or "",
                "message_path": str(raw_path),
                "message_sha256": step.get("message_sha256") or "",
            })
        if mode == "latest":
            return entries[-1:]
        return entries

    def _prior_outputs(self) -> Tuple[str, bool, int]:
        """The carried reports, rendered by the composed context plan (PART 483).

        The ladder mechanics stay in :mod:`adverge.runner.handoff`; this method
        adds the composition's guard: the commit/ref/path of every earlier step
        is a *pointer*, and a bounded Provenance footer names any pointer the
        ladder dropped. A report may be reduced; the place it lives may not be
        silently lost.
        """
        composed = context_plan.compose(
            self._prior_outputs_entries(),
            cap=int(self.settings.get("prior_outputs_max_chars")
                    or handoff.PRIOR_OUTPUTS_CAP),
            head_commit=self.head_commit)
        self._prior_composed = {key: value for key, value in composed.items()
                                if key != "text"}
        self._prior_outputs_tiers = dict(composed.get("tiers") or {})
        return composed["text"], bool(composed["truncated"]), int(composed["chars"])

    # -- the composed context plan (PART 483) ------------------------------
    def _context_window(self, harness: str) -> Optional[int]:
        """The context window this step's model publishes, or ``None``.

        A CLI harness's model is chosen by the harness, not by this product, so
        the roster is the honest place to declare one (``context_window`` on the
        agent row). Absent that, the provider record bound to the harness is
        consulted. Unknown is not zero: the prompt is unchanged.
        """
        try:
            spec = self._spec(harness)
            declared = context_plan.window_for_row(getattr(spec, "raw", {}) or {})
            if declared:
                return declared
        except Exception:  # noqa: BLE001 - a missing spec is not a context failure
            pass
        try:
            from adverge.runner import context_budget

            record = provider_for_harness(
                self.config, harness, self._llm_for(harness))
            return context_budget.window_for_record(
                record, str(record.get("model") or ""))
        except Exception:  # noqa: BLE001 - an unreadable route is "unknown"
            return None

    def _apply_context_plan(self, prompt: str, *, truncated: bool, index: int,
                            harness: str) -> Tuple[str, bool]:
        """Fit the assembled prompt to the model window and record the facts.

        This is the trigger point *after assembly*: the ladder has already
        bounded the carried reports, the guard has kept their pointers, and the
        whole prompt — task, pinned contract, handoff block, carried reports —
        is now measured against the window the step will actually run in.
        """
        window = self._context_window(harness)
        field_cfg = context_plan.field_options(getattr(self, "config", {}))
        use_field = bool(field_cfg.get("enabled"))
        fitted, facts = context_plan.plan(
            prompt, window,
            memory_path=(context_plan.memory_path_for(
                self.task_dir, getattr(self, "config", {})) if use_field else None),
            query=str(getattr(self, "task_description", "") or ""),
            use_field=use_field,
            field_max_wells=int(field_cfg.get("max_wells", 12)),
            field_recall_k=int(field_cfg.get("recall_k", 4)))
        self._context_meta = {
            "schema_version": context_plan.SCHEMA_VERSION,
            "step": index,
            "harness": harness,
            "window": facts.get("window"),
            "window_known": bool(facts.get("window")),
            "fitted": bool(facts.get("applied")),
            "prompt_tokens_est": facts.get("prompt_tokens_est"),
            "kept_tokens_est": facts.get("kept_tokens_est"),
            "util": facts.get("util"),
            "action": facts.get("action"),
            "reserve_tokens": facts.get("reserve_tokens"),
            "reason": facts.get("reason"),
            "triggers": list(facts.get("triggers") or []),
            "prior": dict(getattr(self, "_prior_composed", {}) or {}),
        }
        if facts.get("field"):
            self._context_meta["context_field"] = facts.get("field")
        # The identical InvocationScope every product ships is opened for the
        # step: the ledger records the measure the thresholds act on, so the
        # next step's decision is a measurement rather than a fixed guess.
        self._step_scope = None
        try:
            from adverge.runner import invocation as invocation_mod

            scope = invocation_mod.InvocationScope.begin(
                Path(self.task_dir) / "seq", task_id=self.task_id,
                invocation_id="step-%d-%s" % (index, harness),
                harness=str(harness), phase="sequential_step", window=window,
                goal=str(self.task_description or "")[:500])
            scope.observe(fitted, truncated=bool(
                truncated or facts.get("applied") or facts.get("field_truncated")),
                window=window)
            self._step_scope = scope
        except Exception:  # noqa: BLE001 - a ledger never fails a step
            self._step_scope = None
        return fitted, bool(
            truncated or facts.get("applied") or facts.get("field_truncated"))

    def _verification_ids(self, owner: Mapping[str, Any]) -> List[str]:
        """The head owner's verify report as summary ids, never the prior step's."""
        if not owner:
            return ["unverified"]
        report = owner.get("verification") or {}
        if report.get("state") == "unverified":
            return ["unverified"]
        if report.get("state") == "skipped":
            return ["skipped"]
        if report.get("state") == "failed" and report.get("passed") is False:
            ids = list(report.get("failing_tests") or [])
            return ["failed"] + ids if not ids else ids
        if report.get("passed") is True:
            return ["passed"]
        if report.get("passed") is False:
            ids = list(report.get("failing_tests") or [])
            return ids or ["failed"]
        return ["unverified"]

    def _write_handoff(self) -> None:
        assert self.expectations is not None
        payload = {
            "schema_version": SCHEMA_VERSION,
            "task_id": self.task_id,
            "branch": "seq/%s" % self.task_id,
            "sequence": list(self.sequence),
            "pool_size": len(self.pool),
            "sequence_length": len(self.sequence),
            "spawned_harnesses": self.spawned,
            "skipped_harnesses": self.skipped,
            "backend_distinct": self.backend_control == "distinct",
            "backend_control": self.backend_control,
            "expectations_ref": self.expectations.ref,
            "expectations_resolved": self.expectations.resolved,
            "expectations_sha256": self.expectations.sha256,
            "expectations_mode": self.expectations.mode,
            "expectations_modified": self._expectations_modified,
            "baseline_ref": self.baseline_reference,
            "known_working": list(self.known_working),
            "settings": {key: value for key, value in self.settings.items()
                         if key != "max_steps_effective"},
            "stop_reason": self._stop_reason,
            "handoff_truncated": bool(self._handoff_truncated),
            "steps": self.steps,
            "updated_at": _utc_now(),
        }
        _atomic_write_json(self.handoff_path, payload, mode=0o700)
        self._written_hashes[str(self.handoff_path)] = str(_sha256_file(self.handoff_path))

    # -- step failure/abort helpers --------------------------------------
    def _step_failed(self, record: Dict[str, Any], step_dir: Path,
                     index: int, *, error: Mapping[str, Any],
                     decision_reason: str = "") -> Dict[str, Any]:
        record["decision"] = "failed"
        record["lift"] = "failed"
        record["error"] = {"code": None, **dict(error)}
        if decision_reason:
            record["error"]["reason"] = decision_reason
        record["acceptance"] = {"state": "known" if self.acceptance_checks else "unknown",
                                "checks": list(self.acceptance_checks),
                                "result": "failed"}
        record["remaining_pool_after"] = [
            entry.harness for entry in self.pool
            if entry.harness not in self.sequence[:index]]
        self._write_step_records(step_dir, record)
        abort = (self.settings["on_step_error"] == "abort"
                 or (decision_reason == "step_budget"
                     and self.settings["on_step_budget"] == "abort"))
        if abort:
            reason = "step_budget" if decision_reason == "step_budget" else None
            self._status_override = "aborted"
            self._stop_reason = reason
            self._consecutive_no_lift = 0
            return {"record": record, "stop": {"status": "aborted",
                                               "stop_reason": reason},
                    "stop_rule": False}
        self._consecutive_no_lift = 0
        return {"record": record, "stop": None, "stop_rule": False}

    def _aborted(self, record: Dict[str, Any], step_dir: Path,
                 *, code: Optional[str], message: str,
                 stop_reason: Optional[str]) -> Dict[str, Any]:
        record["decision"] = "failed"
        record["lift"] = "failed"
        record["error"] = {"code": code, "message": message}
        self._write_step_records(step_dir, record)
        self._status_override = "aborted"
        self._stop_reason = stop_reason
        self._consecutive_no_lift = 0
        return {"record": record, "stop": {"status": "aborted",
                                           "stop_reason": stop_reason},
                "stop_rule": False}

    def _write_step_records(self, step_dir: Path, record: Mapping[str, Any]) -> None:
        path = step_dir / "record.json"
        _atomic_write_json(path, record, mode=0o700)
        self._written_hashes[str(path)] = str(_sha256_file(path))
        verify = record.get("verification")
        if isinstance(verify, Mapping):
            verify_path = step_dir / "verify.json"
            _atomic_write_json(verify_path, verify, mode=0o700)
            self._written_hashes[str(verify_path)] = str(_sha256_file(verify_path))

    # -- tamper check -----------------------------------------------------
    def _tamper_check(self, step_dir: Path, worktree: Path, index: int,
                      paths: Sequence[str],
                      changes: Sequence[Tuple[str, str]]) -> Dict[str, Any]:
        """Classify test-file changes and run the baseline suite on head code.

        Two mechanical checks, both recorded:

        *   the step's pathspec classifies test additions/removals/modifications
            against `test_roots`; a removed or modified baseline test is a
            regression signal even when the head suite passes;
        *   when `test_tamper` is on, the baseline test roots and pinned test
            configuration are materialised from the base commit into a copy of
            the head worktree, and the verifier runs there. That is the
            baseline suite against head code: the price of the reward-hacking
            defence, recorded as a second verification cost.
        """
        result: Dict[str, Any] = {
            "tests_added": [], "tests_removed": [], "tests_modified": [],
            "tamper_check": "disabled" if not self.settings["test_tamper"] else "enabled",
            "tamper_seconds": None,
            "baseline_suite_regressed": False,
        }
        roots = list(self.settings["test_roots"])
        pinned = list(self.settings["pin_test_config"])
        change_map = {path: status for status, path in changes}
        for path in paths:
            if not any(path == root or path.startswith(root.rstrip("/") + "/")
                       for root in roots):
                continue
            kind = _status_kind(change_map.get(path, ""))
            if kind == "added":
                result["tests_added"].append(path)
            elif kind == "removed":
                result["tests_removed"].append(path)
            else:
                result["tests_modified"].append(path)
        if not self.settings["test_tamper"]:
            # Added tests are allowed; removed or modified ones are a regression
            # signal even when the head suite passes.
            if result["tests_removed"] or result["tests_modified"]:
                result["baseline_suite_regressed"] = True
            return result
        started = time.monotonic()
        tamper_dir = Path(step_dir) / "tamper"
        if tamper_dir.exists():
            shutil.rmtree(tamper_dir, ignore_errors=True)
        try:
            shutil.copytree(worktree, tamper_dir,
                            ignore=shutil.ignore_patterns(".git", "tasks"))
            for stale in roots + pinned:
                head_copy = tamper_dir / stale
                if head_copy.is_dir():
                    shutil.rmtree(head_copy, ignore_errors=True)
                elif head_copy.exists():
                    head_copy.unlink()
            ok = _git_archive(roots + pinned, self.base_commit, tamper_dir,
                              repo=self.repo_root)
        except (OSError, shutil.Error):
            ok = False
        if not ok:
            result["tamper_check"] = "unavailable"
            result["tamper_seconds"] = round(time.monotonic() - started, 3)
            if result["tests_removed"] or result["tests_modified"]:
                result["baseline_suite_regressed"] = True
            return result
        command = self._verify_command()
        if not command:
            result["tamper_seconds"] = round(time.monotonic() - started, 3)
            shutil.rmtree(tamper_dir, ignore_errors=True)
            return result
        env = os.environ.copy()
        tamper_report = Path(step_dir) / "tamper-report.json"
        env["PEERFORGE_VERIFY_REPORT"] = str(tamper_report)
        prior_pythonpath = env.get("PYTHONPATH") or ""
        env["PYTHONPATH"] = (str(worktree) + (os.pathsep + prior_pythonpath
                                              if prior_pythonpath else ""))
        from adverge.subsystems.process_guard import spawn_with_process_guard

        try:
            outcome = spawn_with_process_guard(
                ["/bin/sh", "-lc", command], cwd=str(tamper_dir),
                timeout=float(self.settings["verify_timeout_s"]), env=env)
            exit_code = int(getattr(outcome, "returncode", 1) or 0)
            report = _read_json(tamper_report)
            if not isinstance(report, dict):
                report = self._parse_report_text(getattr(outcome, "stdout", "")) or {}
            result["baseline_suite_exit"] = exit_code
            baseline = self.baseline_report or {}
            tamper_failing = report.get("failing_tests")
            if baseline.get("passed") is True and exit_code != 0:
                result["baseline_suite_regressed"] = True
            elif isinstance(tamper_failing, list) and \
                    isinstance(baseline.get("failing_tests"), list) and \
                    set(tamper_failing) - set(baseline.get("failing_tests") or []):
                result["baseline_suite_regressed"] = True
        except OSError:
            result["tamper_check"] = "unavailable"
        finally:
            result["tamper_seconds"] = round(time.monotonic() - started, 3)
            shutil.rmtree(tamper_dir, ignore_errors=True)
            try:
                tamper_report.unlink()
            except OSError:
                pass
        return result


    def _committed_artifacts(self, commit: Optional[str], *,
                             limit_files: int = 50,
                             limit_chars: int = 60000) -> List[Dict[str, str]]:
        """The files a step actually committed, read from its commit.

        A sequential step's deliverable is what landed in the worktree, not the
        harness's account of what it did. The commit is the only artefact that
        cannot disagree with itself: `git diff-tree` names the paths and
        `git show <commit>:<path>` returns their bytes from that commit.
        """
        if not commit:
            return []
        code, out, _err = _git_code(self.repo_root, "diff-tree", "--no-commit-id",
                                    "--name-only", "-r", str(commit))
        if code != 0:
            return []
        rows: List[Dict[str, str]] = []
        spent = 0
        for path in [line.strip() for line in out.splitlines() if line.strip()][:limit_files]:
            code, text, _err = _git_code(self.repo_root, "show",
                                         "%s:%s" % (commit, path))
            if code != 0 or "\x00" in text:
                continue
            # A binary/non-text file is named as omitted, never carried as
            # replacement-character mojibake (PART 485 format-agnostic carry).
            if text.count("\ufffd") / float(max(1, len(text))) > 0.30:
                rows.append({"path": path, "text": "",
                             "note": "omitted: binary or non-text file"})
                continue
            if len(text) > 200000:
                text = text[:200000] + "\n\n[... file truncated at 200000 chars ...]\n"
            if spent + len(text) > limit_chars:
                rows.append({"path": path, "text": "",
                             "note": "omitted: the deliverable budget is exhausted"})
                continue
            rows.append({"path": path, "text": text})
            spent += len(text)
        return rows

    def _answer_step(self, status: str,
                     owner: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """The step whose content stands as the chain's answer, or None.

        1. the step that owns the chain tip, when there is one;
        2. else the last step the chain accepted (or that changed nothing);
        3. else, on ``no_improvement``, the last step that did **not** fail — a
           failed step produced no deliverable and is never promoted over one
           that answered.
        """
        if owner:
            match = next((step for step in self.steps
                          if int(step.get("n") or 0) == int(owner.get("step") or 0)),
                         None)
            if match is not None:
                return match
        accepted_or_same = [step for step in self.steps
                            if step.get("decision") in ("accepted", "no_change")
                            and step.get("commit")]
        if accepted_or_same:
            return accepted_or_same[-1]
        if status == "no_improvement":
            spawned = [step for step in self.steps if step.get("spawned")]
            # Only a step the chain accepted (or that changed nothing) can stand
            # as the answer. A failed step produced nothing; a rejected
            # regression produced something the chain refused.
            usable = [step for step in spawned
                      if step.get("decision") in ("accepted", "no_change")]
            return (usable or [None])[-1]
        return None

    def _write_final_answer(self, status: str, winner: Optional[Dict[str, Any]]) -> Optional[str]:
        """Write the chain's best current answer, but only for a finished chain.

        A sequential step may answer a definite question without touching the
        tree; that answer is still the user's answer, so ``no_lift`` and
        ``no_improvement`` materialise it. ``aborted``, ``failed``,
        ``interrupted`` and ``skipped`` do not: an aborted chain that published
        step 1 as ``final/stage_output.md`` looked like a completed answer and
        hid the fact that step 2 never landed. The records and step artifacts
        remain; the final answer is absent and the status names why. The final answer is the winning commit's
        changed files, with the step's message as an appendix; only when the
        commit has no readable file does it fall back to the message.
        """
        if status in ("aborted", "failed", "interrupted", "skipped"):
            return None
        if self.task_dir is None:
            return None
        spawned = [step for step in self.steps if step.get("spawned")]
        if spawned and all(step.get("decision") == "failed" for step in spawned):
            # Every harness failed: there is no answer to publish. Writing the
            # last failure's log as final/stage_output.md hid that.
            return None
        chosen = self._answer_step(status, winner)
        publish_commit = bool(chosen and chosen.get("decision")
                              in ("accepted", "no_change"))
        if chosen is None and status == "no_improvement":
            # Nothing was accepted, but a harness did answer: publish its report
            # — never its commit — so the operator can read the last attempt. A
            # failed step produced no report and is skipped.
            spawned = [step for step in self.steps if step.get("spawned")]
            usable = [step for step in spawned if step.get("decision") != "failed"]
            chosen = usable[-1] if usable else None
            publish_commit = False
        message = ""
        if chosen is not None:
            message_path = Path(str(chosen.get("message_path") or ""))
            if message_path.is_file():
                try:
                    message = message_path.read_text(encoding="utf-8").strip()
                except OSError:
                    message = ""
            if not message:
                step_dir = message_path.parent
                log = step_dir / "agent.log"
                if log.is_file():
                    try:
                        message = log.read_text(encoding="utf-8", errors="replace").strip()[-20000:]
                    except OSError:
                        message = ""
        artifacts = (self._committed_artifacts((chosen or {}).get("commit"))
                     if publish_commit else [])
        deliverable = ""
        for row in artifacts:
            if row.get("note"):
                deliverable += "\n### `%s`\n\n_%s_\n" % (row["path"], row["note"])
            else:
                deliverable += "\n### `%s`\n\n```\n%s\n```\n" % (
                    row["path"], row["text"].rstrip())
        if artifacts:
            text = ("## Deliverable\n" + deliverable +
                    "\n## Step report\n\n" + (message or "_No message recorded._"))
        elif chosen is not None and not publish_commit and message:
            text = ("## Step report\n\n" + message +
                    "\n\n_No step was accepted, so this is the last harness's "
                    "report rather than an accepted deliverable. The baseline "
                    "named above was retained._")
        elif chosen is None and status == "no_improvement":
            text = ("_No step was accepted, so no step's content is published as "
                    "the answer. The baseline named above was retained; every "
                    "attempt and its gate result is named in the step records "
                    "and reachable from the chain branch._")
        else:
            text = message or "No committed artifact or agent message was recorded for this chain."
        header = [
            "# Sequential result",
            "",
            "task: `%s`" % self.task_id,
            "status: `%s`" % status,
        ]
        if winner:
            header.append("promoted: step %s — %s (`%s`)" % (
                winner.get("step"), winner.get("agent"), winner.get("commit")))
        elif chosen is not None:
            header.append("last step: %s — %s" % (
                chosen.get("n"), chosen.get("agent")))
        else:
            header.append("last step: none")
        header.append("")
        body = text or "No agent message was recorded for this chain."
        final_dir = Path(self.task_dir) / "final"
        final_dir.mkdir(parents=True, exist_ok=True)
        path = final_dir / "stage_output.md"
        _atomic_write_text(path, "\n".join(header) + "\n" + body.rstrip() + "\n")
        return str(path)

    # -- finalise ---------------------------------------------------------
    def _finalise(self) -> None:
        status, stop_reason = self._status()
        # A sequential chain has no winning harness: the deliverable is the
        # chain's answer, produced by a *promoted* step (OPEN_GAPS §135.6).
        owner = None
        if self.head_commit != self.base_commit and self.head_owner is not None:
            owner = {
                "step": int(self.head_owner.get("n") or 0),
                "agent": self.head_owner.get("harness"),
                "harness": self.head_owner.get("harness"),
                "ref": self._baseline_ref(self.head_commit),
                "commit": self.head_commit,
            }
        chosen = self._answer_step(status, owner)
        promoted = None
        if chosen is not None:
            promoted = {
                "step": int(chosen.get("n") or 0),
                "agent": chosen.get("agent") or chosen.get("harness"),
                "harness": chosen.get("harness"),
                "commit": chosen.get("commit"),
                "ref": (self._baseline_ref(chosen.get("commit"))
                        if chosen.get("commit") else None),
                "reason": "chain tip" if owner else "last usable step",
            }
        final_output = self._write_final_answer(status, owner)
        self.result.update({
            "status": status,
            "final_output": final_output,
            "stop_reason": stop_reason,
            "winner": None, "promoted": None,
            "promoted": promoted,
            "steps": list(self.steps),
            "spawned_harnesses": self.spawned,
            "skipped_harnesses": self.skipped,
            "accepted_steps": self.accepted,
            "kept_steps": self.kept,
            "head_commit": self.head_commit,
            "base_commit": self.base_commit,
            "stop_rule": self._consecutive_no_lift,
            "handoff_truncated": bool(self._handoff_truncated),
            "cost": (self.cost_tracker.summary() if self.cost_tracker is not None
                     else None),
            "usage": (self.cost_tracker.usage_state()
                      if self.cost_tracker is not None else None),
            "members": [{"harness": record.get("harness"),
                         "agent": record.get("agent"),
                         "decision": record.get("decision")}
                        for record in self.steps],
            "record_hashes": {},
            "record_tampered": False,
            "applied_commit": None,
            "expectations_modified": self._expectations_modified,
        })
        if stop_reason not in STOP_REASONS:  # pragma: no cover - defensive
            self.result["stop_reason"] = stop_reason = None
        # A step that aborted the chain carries the error; the run record names
        # it when the chain ended for that step's reason.
        if self.result.get("error") is None:
            failed = [step for step in self.steps if step.get("error")]
            if failed and status != "completed":
                self.result["error"] = failed[-1]["error"]
                self.result["code"] = (failed[-1]["error"] or {}).get("code")
        if self._status_override == "interrupted":
            self._write_stale_record()
        self._write_handoff()
        self._finalise_launch_snapshot()
        self._record_hashes_finalise()
        self.result["exit_code"] = exit_code(self.result)
        self._write_result_json()
        self._emit("seq_done", {
            "task_id": self.task_id,
            "status": status,
            "stop_reason": stop_reason,
            "promoted": self.result.get("promoted"),
            "spawned_harnesses": self.spawned,
            "skipped_harnesses": self.skipped,
            "steps": len(self.steps),
            "pool_size": len(self.pool),
            "sequence": list(self.sequence),
        })
        if self.graph is not None:
            try:
                self.graph.add_node("SEQ_DONE", "result",
                                    {"status": status,
                                     "promoted": self.result.get("promoted")})
            except Exception:  # noqa: BLE001 - projection only
                pass

    def _status(self) -> Tuple[str, Optional[str]]:
        if self._status_override:
            return self._status_override, self._stop_reason
        planned = len(self.sequence)
        completed_evidence = any(step.get("decision") in ("accepted", "no_change")
                                 or (step.get("decision") == "rejected_regression"
                                     and step.get("kept_at_head"))
                                 for step in self.steps)
        if self.spawned == 0 and self.skipped >= planned:
            return "skipped", "health_skipped"
        if self.head_commit != self.base_commit and completed_evidence:
            return "completed", None
        if self.spawned > 0 and not completed_evidence:
            if all(step.get("decision") == "failed"
                   for step in self.steps if step.get("spawned")):
                return "failed", None
            return "no_improvement", None
        if self.head_commit != self.base_commit:
            return "completed", None
        if self.spawned > 0:
            return "no_improvement", None
        return "failed", None

    def _write_stale_record(self) -> None:
        observed = []
        for path in self._preserved_worktrees:
            observed.append({"worktree_path": path, "head": _git_head(path)})
        cleanup = "\n".join(
            ["git worktree remove --force %s" % row["worktree_path"]
             for row in observed]
            + ["git worktree prune"])
        _atomic_write_json(self.seq_dir / "stale.json", {
            "schema_version": SCHEMA_VERSION, "status": "interrupted",
            "stop_reason": "stale", "task_id": self.task_id,
            "observed": observed, "cleanup": cleanup,
            "recorded_at": _utc_now()})

    def _record_hashes_finalise(self) -> None:
        hashes: Dict[str, str] = {}
        tampered = False
        for path in sorted(self._written_hashes):
            observed = _sha256_file(path)
            recorded = self._written_hashes[path]
            hashes[path] = observed or "missing"
            if observed != recorded:
                tampered = True
        self._record_tampered = tampered
        self.result["record_hashes"] = hashes
        self.result["record_tampered"] = tampered

    def _write_result_json(self) -> None:
        payload = dict(self.result)
        _atomic_write_json(self.task_dir / "result.json", payload)


# ── public entry point ───────────────────────────────────────────────────
def exit_code(result: Mapping[str, Any]) -> int:
    """The CLI exit code for a chain result (plan §6.8).

    ``0`` only for ``completed``; ``2`` for ``failed`` (a pre-spawn refusal);
    ``1`` for every other non-completed status.
    """
    status = str(result.get("status") or "")
    if status == "completed":
        return 0
    if status == "failed":
        return 2
    return 1


def run(task_id: str, task_description: str, *,
        sequence: Optional[Sequence[str]] = None,
        config: Optional[Mapping[str, Any]] = None,
        session_config: Optional[Mapping[str, Any]] = None,
        graph: Any = None, cost_tracker: Any = None,
        repo_root: Optional[Path] = None,
        task_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Run one sequential chain. Always returns a dict for an expected refusal.

    The only exception that can escape is an unexpected programming error; every
    launch refusal, substrate refusal and policy abort is a result dict carrying
    a status, a ``stop_reason`` and an ``E_SEQ_*`` code where one applies.
    """
    chain = Chain(task_id, task_description, sequence=sequence, config=config,
                  session_config=session_config, graph=graph,
                  cost_tracker=cost_tracker, repo_root=repo_root,
                  task_dir=task_dir)
    refusal: Optional[SeqRefusal] = None
    chain.install_signal_handlers()
    try:
        try:
            chain.launch()
            chain.start()
            return chain.execute()
        except SeqRefusal as exc:
            refusal = exc
        except chain_lock.ChainLockError as exc:
            refusal = SeqRefusal("E_SEQ_BAD_CONFIG",
                                 "chain slot lock unavailable: %s" % exc)
    finally:
        chain.restore_signal_handlers()
        if chain.lock is not None:
            chain.lock.release()
    assert refusal is not None
    return _refusal_result(chain, refusal)


def _refusal_result(chain: Chain, exc: SeqRefusal) -> Dict[str, Any]:
    result = chain._blank_result()
    owner = None
    if (chain.head_commit and chain.head_commit != chain.base_commit
            and chain.head_owner is not None):
        owner = {"step": int(chain.head_owner.get("n") or 0)}
    chosen = chain._answer_step(result["status"], owner)
    if chosen is not None:
        result["promoted"] = {
            "step": int(chosen.get("n") or 0),
            "agent": chosen.get("agent") or chosen.get("harness"),
            "harness": chosen.get("harness"),
            "commit": chosen.get("commit"),
            "ref": (chain._baseline_ref(chosen.get("commit"))
                    if chosen.get("commit") else None),
            "reason": "chain tip" if owner else "last usable step",
        }
    result.update({
        "status": exc.status,
        "stop_reason": exc.stop_reason if exc.stop_reason in STOP_REASONS
        else None,
        "error": {"code": exc.code, "message": exc.message, **exc.detail},
        "code": exc.code,
        "steps": list(chain.steps),
        "spawned_harnesses": chain.spawned,
        "skipped_harnesses": chain.skipped,
        "branch": None,
        "task_dir": str(chain.task_dir) if chain._roots_resolved else None,
        "contract_sha256": chain.contract_sha256 or None,
        "expectations_sha256": (chain.expectations.sha256
                                if chain.expectations else None),
        "baseline_ref": chain.baseline_reference or None,
        "operator_head": chain.operator_head or None,
    })
    # A pre-spawn refusal abandons the branch. An abort after accepted work keeps
    # it: deleting the branch would discard the commits the operator may still
    # want, and §6.9 asks for "tip unchanged", not for a destroyed branch.
    has_work = bool(chain.head_commit) and \
        chain.head_commit != chain.base_commit and chain.branch_created
    if result["status"] == "failed":
        chain._abandon_branch()
    elif result["status"] == "aborted":
        if has_work:
            result["branch"] = "seq/%s" % chain.task_id
            result["head_commit"] = chain.head_commit
            result["base_commit"] = chain.base_commit
            if chain.head_owner is not None and not result.get("promoted"):
                result["promoted"] = {
                    "step": int(chain.head_owner.get("n") or 0),
                    "agent": chain.head_owner.get("harness"),
                    "harness": chain.head_owner.get("harness"),
                    "ref": chain._baseline_ref(chain.head_commit),
                    "commit": chain.head_commit,
                    "reason": "chain tip",
                }
        else:
            chain._abandon_branch()
    elif chain.branch_created:
        result["branch"] = "seq/%s" % chain.task_id
    if chain._preserved_worktrees:
        result["preserved_worktrees"] = list(chain._preserved_worktrees)
    result["exit_code"] = exit_code(result)
    chain.result = result
    try:
        chain._write_result_json()
    except Exception:  # noqa: BLE001 - a refusal must still return
        pass
    try:
        chain._emit("seq_done", {
            "task_id": chain.task_id, "status": result["status"],
            "stop_reason": result["stop_reason"], "winner": None, "promoted": None,
            "promoted": result.get("promoted"),
            "spawned_harnesses": result["spawned_harnesses"],
            "skipped_harnesses": result["skipped_harnesses"],
            "steps": len(result["steps"]), "pool_size": result["pool_size"],
            "sequence": list(result["sequence"])})
    except Exception:  # noqa: BLE001
        pass
    return result


__all__ = ["MODE", "STATUSES", "STOP_REASONS", "DECISIONS", "LIFTS",
           "ERROR_CODES", "DEFAULT_SETTINGS", "Chain", "SeqRefusal", "run",
           "exit_code", "validate_settings", "resolve_sequence"]
