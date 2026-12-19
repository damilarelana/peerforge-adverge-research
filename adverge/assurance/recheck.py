"""Independent re-check: run a verification command twice from fresh copies.

The RH/Lean review's lesson is that a checker run in the generator's own
tree and environment is not an independent check.  ``recheck`` copies the
artifact to two independent temporary trees, runs the same command in each
with a clean environment (private home/temp/cache, no ``PYTHONPATH``, no
shell), and records exit status, stdout/stderr tails, artifact hashes and
durations.  The second run always starts from a **fresh copy of the
original artifact**, never from the first run's tree.

:func:`isolated_recheck` is the isolation-hardened variant.  When bubblewrap
(``bwrap``) is usable it runs the checker once inside a bwrap sandbox: fresh
empty ``HOME`` and ``TMPDIR``, read-only system directories, only a writable
*fresh copy* of the artifact mounted, and no network unless the caller
explicitly allows it.  The report records whether the sandbox was actually
used.  If bwrap is absent or unusable it falls back to the same fresh-copy
process as :func:`recheck` and says so; it never silently claims isolation it
did not have.

Guarantees
----------
* **Fail-closed on mismatch.**  Differing exit status, differing normalised
  output, a spawn failure/timeout, a copy whose hash is not the original, or
  any file the checker mutated in its copy makes ``consistent`` false and the
  verdict ``inconsistent``/``unavailable`` — never ``pass``.
* **Mutation is detected, not hidden.**  A checker that edits its own copy
  (for example "fixes" the proof and returns 0) leaves ``changed_paths`` and
  a changed artifact hash; the verdict is ``inconsistent``.
* **No shared state.**  Each run gets its own copied tree and its own
  ``HOME``/``TMPDIR``/``XDG_CACHE_HOME``; VCS metadata and compiled objects
  are excluded from the copy.
* Deterministic report shape; no network and no writes outside the two
  temporary directories (removed before returning).

Limits
------
* Two runs on one host are *reproducibility evidence*, not cross-machine
  reproduction and not kernel correctness: the checker itself may be wrong,
  and a deterministic wrong answer is still wrong.
* The command is trusted to be the intended verifier; this module cannot
  prove its code was not tampered with.
* With ``fresh_tree=False`` the command runs directly in ``artifact_dir`` —
  a deliberate escape hatch that is weaker (and destructive if the command
  writes); the default and all tests use ``True``.
"""

from __future__ import annotations

import os
import tempfile
import shutil
from typing import Any, Dict, List, Mapping, Sequence

from . import _util


def _normalized_text(text: str, cwd: str, base: str) -> str:
    """Make per-run temp paths comparable across the two independent trees."""
    value = text or ""
    for needle, replacement in ((cwd, "<TREE>"), (base, "<RUN>")):
        if needle:
            value = value.replace(needle, replacement)
    return value


def _unavailable_report(root: str, reason: str, command: Any = None) -> Dict[str, Any]:
    return {
        "consistent": False,
        "runs": [],
        "changes": [{"run": 0, "change": "unavailable", "path": root}],
        "verdict": "unavailable",
        "artifact_sha256": None,
        "command": command,
        "fresh_tree": None,
        "error": reason,
    }


def _run_once(run_index: int, root: str, argv: List[str], *, fresh_tree: bool,
              timeout: float, original_digest: str,
              original_manifest: Mapping[str, str]) -> Dict[str, Any]:
    """Run the verifier once; always returns a record, never raises."""
    base = tempfile.mkdtemp(prefix="adverge-recheck-run%d-" % run_index)
    try:
        if fresh_tree:
            tree_dir = os.path.join(base, "tree")
            try:
                copy_info = _util.copy_fresh_tree(root, tree_dir)
                copy_error = None
            except OSError as exc:
                return {
                    "run": run_index,
                    "command": argv,
                    "cwd_kind": "fresh_copy",
                    "unavailable": True,
                    "reason": "cannot copy artifact: %s" % exc,
                    "exit": None,
                    "timed_out": False,
                    "spawn_error": "cannot copy artifact",
                    "stdout_tail": "",
                    "stderr_tail": "",
                    "duration_s": 0.0,
                    "artifact_sha256_before": None,
                    "artifact_sha256_after": None,
                    "changed_paths": [],
                }
        else:
            tree_dir = root
            copy_info = {"copied": False, "skipped_symlinks": []}
            copy_error = None
        before_manifest = _util.tree_manifest(tree_dir)
        before_digest = _util.manifest_digest(before_manifest)
        env = _util.clean_env(os.path.join(base, "env"))
        run = _util.run_command(argv, cwd=tree_dir, env=env, timeout=timeout)
        after_manifest = _util.tree_manifest(tree_dir)
        after_digest = _util.manifest_digest(after_manifest)
        changed = _util.diff_tree_manifest(before_manifest, after_manifest)
        for entry in changed:
            entry["run"] = run_index
        copy_matches_original = (before_digest == original_digest)
        if not copy_matches_original:
            changed.append({
                "run": run_index,
                "change": "copy-not-original",
                "path": "<tree>",
                "expected": original_digest,
                "observed": before_digest,
            })
        return {
            "run": run_index,
            "command": argv,
            "cwd_kind": "fresh_copy" if fresh_tree else "artifact_dir",
            "unavailable": (not run["available"]) or run["timed_out"],
            "reason": run["spawn_error"],
            "exit": run["exit"],
            "timed_out": run["timed_out"],
            "spawn_error": run["spawn_error"],
            "stdout_tail": _normalized_text(run["stdout_tail"], tree_dir, base),
            "stderr_tail": _normalized_text(run["stderr_tail"], tree_dir, base),
            "duration_s": run["duration_s"],
            "artifact_sha256_before": before_digest,
            "artifact_sha256_after": after_digest,
            "changed_paths": changed,
            "copy_matches_original": copy_matches_original,
            "skipped_symlinks": copy_info.get("skipped_symlinks", []),
        }
    finally:
        shutil.rmtree(base, ignore_errors=True)


def recheck(
    artifact_dir: "os.PathLike[str] | str",
    verify_cmd: "str | Sequence[str]",
    *,
    fresh_tree: bool = True,
    timeout: float = 300.0,
) -> Dict[str, Any]:
    """Run ``verify_cmd`` twice from independent fresh copies of the artifact.

    Returns ``{consistent, runs, changes, verdict, artifact_sha256, command,
    fresh_tree, error}``.  ``verdict`` is ``pass`` only when both independent
    runs exit 0 with the same normalised output and neither copy changed;
    identical non-zero exits yield ``fail``; any mismatch yields
    ``inconsistent``; a missing artifact or unusable command yields
    ``unavailable``.  A mismatch is fail-closed: it can never be ``pass``.
    """
    root = os.path.abspath(os.fspath(artifact_dir))
    if not os.path.isdir(root):
        return _unavailable_report(root, "artifact directory does not exist: %s" % root)
    try:
        argv = _util.normalize_command(verify_cmd)
    except ValueError as exc:
        return _unavailable_report(root, "invalid verify command: %s" % exc,
                                   command=verify_cmd)
    original_manifest = _util.tree_manifest(root)
    original_digest = _util.manifest_digest(original_manifest)
    runs = [
        _run_once(index, root, argv, fresh_tree=fresh_tree, timeout=timeout,
                  original_digest=original_digest,
                  original_manifest=original_manifest)
        for index in (1, 2)
    ]

    changes: List[Dict[str, Any]] = []
    for run in runs:
        changes.extend(run.get("changed_paths") or [])
    unavailable = [run["run"] for run in runs if run.get("unavailable")]
    first, second = runs
    exit_mismatch = first.get("exit") != second.get("exit")
    stdout_mismatch = first.get("stdout_tail") != second.get("stdout_tail")
    if exit_mismatch:
        changes.append({"run": 0, "change": "exit-mismatch",
                        "expected": first.get("exit"), "observed": second.get("exit")})
    if stdout_mismatch:
        changes.append({"run": 0, "change": "stdout-mismatch"})
    consistent = bool(
        not unavailable
        and not exit_mismatch
        and not stdout_mismatch
        and not changes
    )
    if unavailable:
        verdict = "unavailable"
    elif not consistent:
        verdict = "inconsistent"
    elif first.get("exit") == 0 and second.get("exit") == 0:
        verdict = "pass"
    elif first.get("exit") is not None:
        verdict = "fail"
    else:
        verdict = "inconsistent"
    ordered_changes = sorted(changes, key=lambda entry: (entry.get("run", 0),
                                                       entry.get("path", ""),
                                                       entry.get("change", "")))
    return {
        "consistent": consistent,
        "runs": runs,
        "changes": ordered_changes,
        "changed_paths": sorted({entry["path"] for entry in ordered_changes
                                 if entry.get("path")}),
        "verdict": verdict,
        "artifact_sha256": original_digest,
        "command": argv,
        "fresh_tree": bool(fresh_tree),
        "timeout_s": _util.bounded_timeout(timeout),
        "error": None,
    }


# ---------------------------------------------------------------------------
# Isolation-hardened single re-check (bubblewrap when available)
# ---------------------------------------------------------------------------

ISOLATED_SCHEMA = "adverge.assurance.isolated_recheck/1"

#: The bubblewrap executable name looked up on ``PATH``.
BWRAP_BIN = "bwrap"

#: Host directories mounted read-only inside the bwrap sandbox.  Only those
#: that exist are bound; the checker needs its interpreter/binaries, nothing
#: writable from the host.
SANDBOX_RO_DIRS = ("/usr", "/bin", "/sbin", "/lib", "/lib64", "/etc")

#: Sentinel paths inside the sandbox (never host paths).
SANDBOX_HOME = "/home"
SANDBOX_ARTIFACT = "/work"
SANDBOX_TMP = "/tmp"

_ISOLATED_RESIDUAL_TRUST = (
    "bubblewrap shares the host kernel and CPU; it is not a different machine",
    "the checker binary is trusted as installed; its own provenance is not verified",
    "a same-host isolated pass is reproducibility evidence, not cross-machine reproduction",
    "bwrap isolation constrains the filesystem and network, not the checker's logic",
)

_BWRAP_CACHE: Dict[Optional[str], Dict[str, Any]] = {}


def _bwrap_path() -> Optional[str]:
    """Resolve ``bwrap`` on the current ``PATH`` (a seam tests can patch)."""
    return shutil.which(BWRAP_BIN)


def _minimal_outer_env() -> Dict[str, str]:
    return {"PATH": os.environ.get("PATH") or "/usr/local/bin:/usr/bin:/bin",
            "LC_ALL": "C.UTF-8"}


def bwrap_status(refresh: bool = False) -> Dict[str, Any]:
    """Return ``{available, path, executable, version, reason}`` for bwrap.

    Availability means *usable*, not just present: a version probe and a tiny
    unprivileged sandbox probe must both succeed.  This is what lets a test
    (or an operator) skip the bwrap case honestly instead of pretending.
    Results are cached per resolved executable; ``refresh=True`` re-probes.
    """
    path = _bwrap_path()
    if not refresh and path in _BWRAP_CACHE:
        return dict(_BWRAP_CACHE[path])
    if not path:
        status = {"available": False, "path": None, "executable": None,
                  "version": None, "reason": "bwrap not found on PATH"}
        _BWRAP_CACHE[path] = status
        return dict(status)
    version_run = _util.run_command([path, "--version"], cwd=os.path.dirname(path) or "/",
                                    env=_minimal_outer_env(), timeout=5.0)
    version = None
    if version_run["available"] and version_run["exit"] == 0:
        output = (version_run["stdout_tail"] or version_run["stderr_tail"] or "").strip()
        version = output.splitlines()[0].strip() if output else None
    probe = _util.run_command(
        [path, "--die-with-parent", "--unshare-all", "--ro-bind", "/", "/",
         "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
         "--", "/bin/sh", "-c", "exit 0"],
        cwd="/", env=_minimal_outer_env(), timeout=10.0)
    usable = bool(probe["available"] and probe["exit"] == 0)
    reason = None
    if not usable:
        if not probe["available"]:
            reason = "bwrap could not be executed: %s" % (probe["spawn_error"] or "unknown")
        else:
            first = ((probe["stderr_tail"] or "").strip().splitlines() or [""])[0]
            reason = "bwrap unprivileged sandbox probe failed (exit %s): %s" % (
                probe["exit"], first or "no stderr")
    status = {"available": usable, "path": path,
              "executable": os.path.basename(path), "version": version,
              "reason": reason}
    _BWRAP_CACHE[path] = status
    return dict(status)


def _sandbox_environment() -> Dict[str, str]:
    """Environment passed *inside* the sandbox; nothing inherited from the host.

    ``HOME``/``TMPDIR``/``XDG_*`` point at the fresh empty mounts, Python
    user-site/cache and bytecode are disabled, and locale/timezone are fixed
    so two hosts produce comparable output.  No host environment variable is
    copied except ``PATH`` (needed to find the checker's interpreter).
    """
    return {
        "PATH": os.environ.get("PATH") or "/usr/local/bin:/usr/bin:/bin",
        "HOME": SANDBOX_HOME,
        "TMPDIR": SANDBOX_TMP,
        "TMP": SANDBOX_TMP,
        "TEMP": SANDBOX_TMP,
        "XDG_CACHE_HOME": SANDBOX_HOME + "/.cache",
        "XDG_CONFIG_HOME": SANDBOX_HOME + "/.config",
        "XDG_DATA_HOME": SANDBOX_HOME + "/.local/share",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONHASHSEED": "0",
        "PYTHONNOUSERSITE": "1",
        "LC_ALL": "C.UTF-8",
        "LANG": "C.UTF-8",
        "SOURCE_DATE_EPOCH": "0",
    }


def _sandbox_argv(bwrap: str, tree: str, home: str, argv: Sequence[str],
                  allow_network: bool) -> List[str]:
    """Build the bwrap argv: read-only system, private home/tmp, writable copy."""
    command: List[str] = [bwrap, "--die-with-parent", "--unshare-all"]
    if allow_network:
        command.append("--share-net")
    for system_path in SANDBOX_RO_DIRS:
        if os.path.exists(system_path):
            command.extend(["--ro-bind", system_path, system_path])
    command.extend([
        "--dev", "/dev",
        "--proc", "/proc",
        "--tmpfs", SANDBOX_TMP,
        "--bind", home, SANDBOX_HOME,
        "--bind", tree, SANDBOX_ARTIFACT,
        "--chdir", SANDBOX_ARTIFACT,
        "--clearenv",
    ])
    sandbox_env = _sandbox_environment()
    for key in sorted(sandbox_env):
        command.extend(["--setenv", key, sandbox_env[key]])
    command.append("--")
    command.extend(argv)
    return command


def _sandbox_text(text: str, tree: str, base: str) -> str:
    value = text or ""
    for needle, replacement in ((tree, "<TREE>"), (base, "<RUN>"),
                                (SANDBOX_ARTIFACT, "<WORK>"),
                                (SANDBOX_HOME, "<HOME>")):
        if needle:
            value = value.replace(needle, replacement)
    return value


def _fresh_copy(base: str, root: str, tag: str) -> str:
    tree = os.path.join(base, tag)
    if os.path.isdir(tree):
        shutil.rmtree(tree)
    _util.copy_fresh_tree(root, tree)
    return tree


def _plain_run(base: str, tree: str, argv: List[str], timeout: float) -> Dict[str, Any]:
    return _util.run_command(argv, cwd=tree,
                             env=_util.clean_env(os.path.join(base, "env")),
                             timeout=timeout)


def _sandbox_run(bwrap: str, base: str, home: str, tree: str, argv: List[str],
                 timeout: float, allow_network: bool) -> Dict[str, Any]:
    """Run ``argv`` inside bwrap; always returns a record, never raises.

    ``setup_error`` is set when bwrap itself could not start the sandbox (as
    opposed to the checker exiting non-zero), so the caller can fall back to a
    plain fresh-copy process honestly instead of reporting a bogus verdict.
    """
    command = _sandbox_argv(bwrap, tree, home, argv, allow_network)
    run = _util.run_command(command, cwd=base, env=_minimal_outer_env(),
                            timeout=timeout)
    setup_error = None
    if not run["available"] and not run["timed_out"]:
        setup_error = run["spawn_error"] or "bwrap could not be executed"
    elif run["exit"] not in (0, None):
        first_line = ((run["stderr_tail"] or "").strip().splitlines() or [""])[0]
        if first_line.startswith("bwrap:"):
            setup_error = "bwrap refused the sandbox (exit %s): %s" % (
                run["exit"], first_line[:200])
    run["setup_error"] = setup_error
    return run


def _isolated_isolation(used: bool, *, requested: str, kind: str,
                        reason: Optional[str], status: Mapping[str, Any],
                        network: str) -> Dict[str, Any]:
    return {
        "used": bool(used),
        "kind": kind,
        "requested": requested,
        "reason": reason,
        "executable": status.get("executable"),
        "version": status.get("version"),
        "network": network,
        "home": "fresh empty directory at %s" % SANDBOX_HOME,
        "tmpdir": "fresh empty tmpfs at %s" % SANDBOX_TMP,
        "artifact": "writable fresh copy at %s (original never mounted)"
                    % SANDBOX_ARTIFACT,
        "system_dirs": "read-only binds of %s" % ", ".join(SANDBOX_RO_DIRS),
    }


def _isolated_unavailable(root: str, reason: str, command: Any,
                          requested: str) -> Dict[str, Any]:
    return {
        "schema": ISOLATED_SCHEMA,
        "consistent": False,
        "verdict": "unavailable",
        "isolated": False,
        "isolation": {
            "used": False,
            "kind": "fresh_copy",
            "requested": requested,
            "reason": reason,
            "executable": None,
            "version": None,
            "network": "host",
            "home": "not started",
            "tmpdir": "not started",
            "artifact": "not started",
            "system_dirs": "host",
        },
        "command": command,
        "identity": "isolated-recheck",
        "runs": [],
        "exit": None,
        "timed_out": False,
        "spawn_error": reason,
        "stdout_tail": "",
        "stderr_tail": "",
        "duration_s": 0.0,
        "artifact_sha256": None,
        "artifact_sha256_before": None,
        "artifact_sha256_after": None,
        "changed_paths": [],
        "changes": [{"run": 1, "change": "unavailable", "path": root}],
        "copy_matches_original": False,
        "timeout_s": None,
        "allow_network": False,
        "error": reason,
        "residual_trust": list(_ISOLATED_RESIDUAL_TRUST),
    }


def isolated_recheck(
    artifact_dir: "os.PathLike[str] | str",
    verify_cmd: "str | Sequence[str]",
    *,
    use_bwrap: bool = True,
    timeout: float = 300.0,
    allow_network: bool = False,
) -> Dict[str, Any]:
    """Run ``verify_cmd`` once, inside bubblewrap when it is usable.

    Isolation facts recorded in ``isolation``:

    * ``used``/``kind`` — whether bwrap actually ran the checker, or the
      honest ``fresh_copy`` fallback did;
    * ``network`` — ``unshared`` (default) or ``host`` (only with
      ``allow_network=True``);
    * fresh empty ``HOME`` and ``TMPDIR``, read-only system directories, and
      only a writable copy of the artifact mounted at ``/work`` (the original
      artifact is never mounted).

    The returned ``verdict`` is ``pass`` only when the checker ran (sandboxed
    or fallback), exited 0 and mutated none of the files in its copy.  A
    non-zero exit is ``fail``; a timeout/spawn failure is ``unavailable``; a
    mutated copy or a copy that does not match the original is
    ``inconsistent``.  A mismatch is fail-closed and can never be ``pass``.

    A caller building a receipt passes this report as the ``checker`` argument:
    its ``identity``, ``command``, ``exit``, ``verdict`` and ``isolation`` are
    what the receipt records.  When bwrap is unavailable the report says
    ``isolation.used: false`` with a reason; tests skip the bwrap case rather
    than pretending.
    """
    root = os.path.abspath(os.fspath(artifact_dir))
    requested = "bwrap" if use_bwrap else "none"
    if not os.path.isdir(root):
        return _isolated_unavailable(root, "artifact directory does not exist",
                                     verify_cmd, requested)
    try:
        argv = _util.normalize_command(verify_cmd)
    except ValueError as exc:
        return _isolated_unavailable(root, "invalid verify command: %s" % exc,
                                     verify_cmd, requested)
    original_manifest = _util.tree_manifest(root)
    original_digest = _util.manifest_digest(original_manifest)
    base = tempfile.mkdtemp(prefix="adverge-isolated-recheck-")
    try:
        home = os.path.join(base, "home")
        os.makedirs(home, exist_ok=True)
        tree = _fresh_copy(base, root, "work")
        before_manifest = _util.tree_manifest(tree)
        before_digest = _util.manifest_digest(before_manifest)
        status: Mapping[str, Any]
        if not use_bwrap:
            status = {"available": False, "executable": None, "version": None,
                      "reason": "use_bwrap=False"}
            isolation = _isolated_isolation(
                False, requested=requested, kind="fresh_copy",
                reason="use_bwrap=False; ran a fresh-copy process",
                status=status, network="host")
            run = _plain_run(base, tree, argv, timeout)
        else:
            status = bwrap_status()
            if status["available"]:
                isolation = _isolated_isolation(
                    True, requested=requested, kind="bwrap", reason=None,
                    status=status,
                    network="host" if allow_network else "unshared")
                sandboxed = _sandbox_run(status["path"], base, home, tree, argv,
                                         timeout, allow_network)
                if sandboxed.get("setup_error"):
                    # bwrap is present but not usable for this run: fall back
                    # to a fresh-copy process and record the honest reason.
                    tree = _fresh_copy(base, root, "work-fallback")
                    before_manifest = _util.tree_manifest(tree)
                    before_digest = _util.manifest_digest(before_manifest)
                    isolation = _isolated_isolation(
                        False, requested=requested, kind="fresh_copy",
                        reason=sandboxed["setup_error"], status=status,
                        network="host")
                    run = _plain_run(base, tree, argv, timeout)
                else:
                    run = sandboxed
            else:
                isolation = _isolated_isolation(
                    False, requested=requested, kind="fresh_copy",
                    reason=status.get("reason") or "bwrap unavailable",
                    status=status, network="host")
                run = _plain_run(base, tree, argv, timeout)
        after_manifest = _util.tree_manifest(tree)
        after_digest = _util.manifest_digest(after_manifest)
        changed = _util.diff_tree_manifest(before_manifest, after_manifest)
        for entry in changed:
            entry["run"] = 1
        copy_matches_original = before_digest == original_digest
        if not copy_matches_original:
            changed.append({"run": 1, "change": "copy-not-original",
                            "path": "<tree>", "expected": original_digest,
                            "observed": before_digest})
        unavailable = bool((not run["available"]) or run["timed_out"])
        exited_zero = run["exit"] == 0
        if unavailable:
            verdict = "unavailable"
        elif changed or not copy_matches_original:
            verdict = "inconsistent"
        elif exited_zero:
            verdict = "pass"
        elif run["exit"] is not None:
            verdict = "fail"
        else:
            verdict = "inconsistent"
        consistent = bool(not unavailable and not changed and copy_matches_original)
        return {
            "schema": ISOLATED_SCHEMA,
            "consistent": consistent,
            "verdict": verdict,
            "isolated": bool(isolation["used"]),
            "isolation": isolation,
            "command": argv,
            "identity": "isolated-recheck",
            "runs": [{
                "run": 1,
                "command": argv,
                "exit": run["exit"],
                "timed_out": run["timed_out"],
                "spawn_error": run["spawn_error"],
                "duration_s": run["duration_s"],
                "cwd_kind": "sandbox_copy" if isolation["used"] else "fresh_copy",
            }],
            "exit": run["exit"],
            "timed_out": run["timed_out"],
            "spawn_error": run["spawn_error"],
            "stdout_tail": _sandbox_text(run["stdout_tail"], tree, base),
            "stderr_tail": _sandbox_text(run["stderr_tail"], tree, base),
            "duration_s": run["duration_s"],
            "artifact_sha256": original_digest,
            "artifact_sha256_before": before_digest,
            "artifact_sha256_after": after_digest,
            "changed_paths": sorted({entry["path"] for entry in changed
                                     if entry.get("path")}),
            "changes": sorted(changed, key=lambda entry: (entry.get("run", 0),
                                                         entry.get("path", ""),
                                                         entry.get("change", ""))),
            "copy_matches_original": copy_matches_original,
            "timeout_s": _util.bounded_timeout(timeout),
            "allow_network": bool(allow_network),
            "error": None,
            "residual_trust": list(_ISOLATED_RESIDUAL_TRUST),
        }
    finally:
        shutil.rmtree(base, ignore_errors=True)
