#!/usr/bin/env python3
"""The `BaselineStore` adapter (plan §6.0, T-SEQ-41).

The mode is defined against a *baseline*, not against git: the baseline may be a
repository, a document, a prompt, a dataset or an artifact bundle. This module is
the seam that keeps that promise. The chain stores a `baseline_ref`, calls
`snapshot`/`commit`/`restore` through the adapter, and never has to know that v1
materialises the baseline as a git worktree.

Protocol (the §6.0 interface, one method per line of the plan's table)::

    snapshot(ref) -> ref          identify the current baseline
    materialize(ref, path)        give the expert a working copy
    diff(a, b) -> change_set      paths, stats, content hashes
    stage(path, pathspec, guard)  stage only the step's paths, apply deny/size rules
    commit(path, message, *, pathspec=None, guard=True) -> ref
    restore(ref) -> path          revert to a prior baseline
    exists(ref) -> bool

Two implementations ship in v1:

*   :class:`GitWorktreeBaseline` — the v1 adapter. `snapshot` is
    `"git:<40-hex>"`, `materialize` is `git worktree add --detach`, and
    `stage`/`commit` are the §6.5 rule-4 sequence (clear the index, add the
    literal pathspec, assert the staged set, `commit --only` with the global
    `--literal-pathspecs`). The chain passes its deny/size guard in as a
    callback, so the adapter can refuse a path without owning the policy.
*   :class:`DirectoryBaseline` — the non-git fixture the plan asks for
    (T-SEQ-41). It snapshots a directory of text/prompt files into a
    content-addressed manifest, materialises a copy, diffs two manifests,
    stages/commits a pathspec, and restores the directory from a manifest.
    Nothing in it assumes git.

`build_baseline()` is the factory. The chain refuses to *execute* a non-git
adapter (its steps are git worktrees, §6.5); the directory adapter exists for
the adapter-contract test and for a future `DirectoryBaseline` execution mode.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

try:  # Protocol/runtime_checkable are stdlib on 3.8+
    from typing import Protocol, runtime_checkable
except ImportError:  # pragma: no cover - Python < 3.8 is not supported anyway
    Protocol = object  # type: ignore[assignment]
    runtime_checkable = lambda cls: cls  # type: ignore[assignment]

GUARD = Optional[Callable[[Sequence[str]], None]]

GIT_WORKTREE = "git-worktree"
DIRECTORY = "directory"

GIT_SAFE = ("-c", "core.hooksPath=/dev/null",
            "-c", "core.fsmonitor=false",
            "-c", "commit.gpgSign=false",
            "-c", "advice.detachedHead=false")
GIT_IDENT = ("-c", "user.name=peerforge-sequential",
             "-c", "user.email=peerforge-sequential@localhost")


class BaselineError(RuntimeError):
    """The adapter could not answer an operation; never a silent fallback."""


def git_env() -> Dict[str, str]:
    env = dict(os.environ)
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    env["GIT_CONFIG_SYSTEM"] = os.devnull
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env.pop("GIT_DIR", None)
    env.pop("GIT_WORK_TREE", None)
    return env


def _git_run(repo: Path | str, *args: str,
             literal: bool = False) -> subprocess.CompletedProcess:
    cmd = ["git", "-C", str(repo)]
    if literal:
        cmd.append("--literal-pathspecs")
    cmd.extend(GIT_SAFE)
    cmd.extend(args)
    return subprocess.run(cmd, capture_output=True, text=True, env=git_env())


def _git(repo: Path | str, *args: str, literal: bool = False) -> str:
    result = _git_run(repo, *args, literal=literal)
    if result.returncode != 0:
        raise BaselineError("git %s failed: %s"
                            % (" ".join(args), (result.stderr or "").strip()[:300]))
    return result.stdout


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _split_ref(ref: str) -> Tuple[str, str]:
    kind, _sep, value = str(ref or "").partition(":")
    if not _sep or not value:
        raise BaselineError("not a baseline ref: %r" % (ref,))
    return kind, value


@runtime_checkable
class BaselineStore(Protocol):
    """The §6.0 baseline interface. One implementation per substrate."""

    def snapshot(self, ref: Optional[str] = None) -> str: ...

    def materialize(self, ref: str, path: Path) -> Path: ...

    def diff(self, a: str, b: str) -> Dict[str, Any]: ...

    def stage(self, path: Path, pathspec: Sequence[str],
              guard: GUARD = None) -> None: ...

    def commit(self, path: Path, message: str, *,
               pathspec: Optional[Sequence[str]] = None,
               guard: GUARD = None) -> str: ...

    def restore(self, ref: str) -> Path: ...

    def exists(self, ref: str) -> bool: ...


class GitWorktreeBaseline:
    """The v1 adapter: a git worktree per step, one branch, literal commits."""

    name = GIT_WORKTREE

    def __init__(self, repo_root: Path | str):
        self.repo_root = Path(repo_root).resolve()

    # -- refs ------------------------------------------------------------
    def _sha(self, ref: str) -> str:
        kind, value = _split_ref(ref)
        if kind != "git":
            raise BaselineError("git adapter cannot address ref %r" % (ref,))
        return value

    def snapshot(self, ref: Optional[str] = None) -> str:
        target = str(ref) if ref else "HEAD"
        if target.startswith("git:"):
            target = self._sha(target)
        result = _git_run(self.repo_root, "rev-parse", "--verify",
                          "--quiet", "%s^{commit}" % target)
        if result.returncode != 0 or not result.stdout.strip():
            raise BaselineError("not a baseline commit: %r (%s)"
                                % (ref, (result.stderr or "").strip()[:200]))
        return "git:%s" % result.stdout.strip()

    def exists(self, ref: str) -> bool:
        try:
            sha = self._sha(ref)
        except BaselineError:
            return False
        result = _git_run(self.repo_root, "cat-file", "-e", "%s^{commit}" % sha)
        return result.returncode == 0

    # -- materialisation -------------------------------------------------
    def materialize(self, ref: str, path: Path) -> Path:
        sha = self._sha(ref)
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise BaselineError("materialize target already exists: %s" % target)
        _git(self.repo_root, "worktree", "add", "--detach", str(target), sha)
        try:
            os.chmod(target, 0o700)
        except OSError:
            pass
        return target

    # -- change set ------------------------------------------------------
    def diff(self, a: str, b: str) -> Dict[str, Any]:
        base, head = self._sha(a), self._sha(b)
        result = _git_run(self.repo_root, "diff", "--name-status",
                          "%s..%s" % (base, head))
        rows: List[Dict[str, str]] = []
        if result.returncode == 0:
            for line in result.stdout.splitlines():
                parts = line.split("\t")
                if len(parts) >= 2:
                    rows.append({"status": parts[0].strip(), "path": parts[-1]})
        stat = _git(self.repo_root, "diff", "--shortstat",
                    "%s..%s" % (base, head)).strip()
        return {"base": "git:%s" % base, "head": "git:%s" % head,
                "paths": rows, "stat": stat or "no files changed"}

    # -- stage / commit --------------------------------------------------
    def stage(self, path: Path, pathspec: Sequence[str],
              guard: GUARD = None) -> None:
        worktree = Path(path)
        named = [str(item) for item in pathspec]
        if guard is not None:
            guard(named)
        result = _git_run(worktree, "reset", "--mixed")
        if result.returncode != 0:
            raise BaselineError("git reset --mixed failed in %s: %s"
                                % (worktree, (result.stderr or "").strip()[:300]))
        add = _git_run(worktree, "add", "--", *named, literal=True)
        if add.returncode != 0:
            raise BaselineError("git add failed for the step pathspec: %s"
                                % (add.stderr or "").strip()[:300])
        staged_out = _git(worktree, "diff", "--cached", "--name-only", "-z")
        staged = sorted({item for item in staged_out.split("\0") if item})

        # A pathspec may name a directory (`docs/research/`); `git diff --cached`
        # always names files inside it. Comparing the two strings aborted every
        # step whose change was new files in a new directory — the normal case —
        # with "staged pathspec mismatch". Compare containment instead, and
        # still refuse a staged path that lies outside every pathspec.
        def inside(item: str, spec: str) -> bool:
            clean = spec.rstrip("/")
            return bool(clean) and (item == clean or item.startswith(clean + "/"))

        unexpected = [item for item in staged
                      if not any(inside(item, spec) for spec in named)]
        if unexpected or not staged:
            raise BaselineError(
                "staged pathspec mismatch: staged=%s pathspec=%s unexpected=%s"
                % (staged, sorted(named), unexpected))

    def commit(self, path: Path, message: str, *,
               pathspec: Optional[Sequence[str]] = None,
               guard: GUARD = None) -> str:
        worktree = Path(path)
        named = None if pathspec is None else [str(item) for item in pathspec]
        if named is not None:
            self.stage(worktree, named, guard)
        fd, message_file = tempfile.mkstemp(prefix=".seq-commit-", suffix=".txt")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(str(message))
            args = ["commit", "--no-verify", "-F", message_file]
            if named is not None:
                args += ["--only", "--", *named]
            result = _git_run(worktree, *GIT_IDENT, *args, literal=True)
            if result.returncode != 0:
                raise BaselineError("git commit failed: %s"
                                    % (result.stderr or "").strip()[:400])
        finally:
            try:
                os.unlink(message_file)
            except OSError:
                pass
        head = _git(worktree, "rev-parse", "HEAD").strip()
        return "git:%s" % head

    # -- restore ---------------------------------------------------------
    def restore(self, ref: str) -> Path:
        """Revert to a prior baseline.

        For the git adapter the branch tip *is* the baseline: a rejected step is
        reverted by not advancing the tip, so restoring is asserting the commit
        exists and naming the operator tree the baseline lives in. No ref moves.
        """
        if not self.exists(ref):
            raise BaselineError("cannot restore missing baseline %r" % (ref,))
        return self.repo_root

    # -- convenience -----------------------------------------------------
    def ref_for(self, commit: str) -> str:
        return "git:%s" % str(commit)


class DirectoryBaseline:
    """A non-git adapter over a directory of text/prompt files (T-SEQ-41)."""

    name = DIRECTORY

    def __init__(self, root: Path | str):
        self.root = Path(root).resolve()
        self._manifests: Dict[str, Dict[str, str]] = {}
        self._blobs: Dict[str, bytes] = {}
        self._staged: Optional[Dict[str, Any]] = None
        self._last_commit: Optional[str] = None
        #: worktree path -> the baseline it was materialised from. `stage` uses
        #: it as the parent so a partial pathspec commit keeps the untouched
        #: files of the baseline instead of dropping them from the new manifest.
        self._worktree_parent: Dict[str, str] = {}

    # -- manifests -------------------------------------------------------
    @staticmethod
    def _manifest_of(root: Path) -> Dict[str, str]:
        rows: Dict[str, str] = {}
        base = Path(root)
        if not base.exists():
            return rows
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            rows[str(path.relative_to(base)).replace(os.sep, "/")] = \
                _sha256_bytes(path.read_bytes())
        return rows

    def _remember(self, manifest: Mapping[str, str]) -> str:
        ref = "dir:" + _sha256_bytes(
            json.dumps(dict(manifest), sort_keys=True).encode("utf-8"))
        self._manifests[ref] = dict(manifest)
        return ref

    def snapshot(self, ref: Optional[str] = None) -> str:
        manifest = self._manifest_of(self.root)
        for path in sorted(self.root.rglob("*")):
            if path.is_file():
                self._blobs[_sha256_bytes(path.read_bytes())] = path.read_bytes()
        return self._remember(manifest)

    def exists(self, ref: str) -> bool:
        return str(ref) in self._manifests

    # -- materialisation -------------------------------------------------
    def materialize(self, ref: str, path: Path) -> Path:
        manifest = self._manifests.get(str(ref))
        if manifest is None:
            raise BaselineError("unknown directory baseline %r" % (ref,))
        target = Path(path)
        target.mkdir(parents=True, exist_ok=True)
        self._worktree_parent[str(target.resolve())] = str(ref)
        for rel, blob in manifest.items():
            data = self._blobs.get(blob)
            if data is None:
                raise BaselineError("baseline %r is missing content for %r"
                                    % (ref, rel))
            dest = target / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        return target

    # -- change set ------------------------------------------------------
    def diff(self, a: str, b: str) -> Dict[str, Any]:
        left = self._manifests.get(str(a))
        right = self._manifests.get(str(b))
        if left is None or right is None:
            raise BaselineError("diff on an unknown directory baseline")
        rows: List[Dict[str, str]] = []
        for rel in sorted(set(left) | set(right)):
            if rel not in left:
                rows.append({"status": "A", "path": rel})
            elif rel not in right:
                rows.append({"status": "D", "path": rel})
            elif left[rel] != right[rel]:
                rows.append({"status": "M", "path": rel})
        return {"base": str(a), "head": str(b), "paths": rows,
                "stat": "%d file(s) changed" % len(rows)}

    # -- stage / commit --------------------------------------------------
    def stage(self, path: Path, pathspec: Sequence[str],
              guard: GUARD = None) -> None:
        workdir = Path(path)
        named = [str(item) for item in pathspec]
        if guard is not None:
            guard(named)
        manifest = self._manifest_of(workdir)
        missing = [item for item in named if item not in manifest]
        if missing:
            raise BaselineError("cannot stage paths absent from the baseline: %s"
                                % ", ".join(sorted(missing)))
        staged_manifest = {rel: manifest[rel] for rel in named}
        for rel in named:
            blob = staged_manifest[rel]
            self._blobs[blob] = (workdir / rel).read_bytes()
        parent_ref = self._worktree_parent.get(str(workdir.resolve()))
        if parent_ref is None and self._last_commit is not None:
            parent_ref = self._last_commit
        parent_manifest = dict(self._manifests.get(str(parent_ref)) or {})
        self._staged = {"root": workdir, "pathspec": named,
                        "manifest": staged_manifest,
                        "parent": parent_ref,
                        "parent_manifest": parent_manifest}

    def commit(self, path: Path, message: str, *,
               pathspec: Optional[Sequence[str]] = None,
               guard: GUARD = None) -> str:
        workdir = Path(path)
        if pathspec is not None:
            self.stage(workdir, pathspec, guard)
        elif self._staged is None:
            self.stage(workdir, sorted(self._manifest_of(workdir)), guard)
        assert self._staged is not None
        # A commit is the parent baseline plus the staged paths: an unstaged
        # edit or an untracked file is not part of it, and an untouched file
        # from the parent is not silently deleted.
        result_manifest = dict(self._staged.get("parent_manifest") or {})
        result_manifest.update(self._staged["manifest"])
        ref = self._remember(result_manifest)
        self._last_commit = ref
        self._staged = None
        return ref

    # -- restore ---------------------------------------------------------
    def restore(self, ref: str) -> Path:
        manifest = self._manifests.get(str(ref))
        if manifest is None:
            raise BaselineError("cannot restore unknown baseline %r" % (ref,))
        keep = set(manifest)
        for path in sorted(self.root.rglob("*"), reverse=True):
            if path.is_file():
                rel = str(path.relative_to(self.root)).replace(os.sep, "/")
                if rel not in keep:
                    path.unlink()
        for rel, blob in manifest.items():
            data = self._blobs.get(blob)
            if data is None:
                raise BaselineError("baseline %r is missing content for %r"
                                    % (ref, rel))
            dest = self.root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        return self.root


def build_baseline(adapter: str, repo_root: Path | str,
                   *, root: Optional[Path] = None):
    """The adapter named by `baseline_adapter`, or ``None`` when unregistered."""
    name = str(adapter or GIT_WORKTREE)
    if name in ("", GIT_WORKTREE, "git"):
        return GitWorktreeBaseline(repo_root)
    if name == DIRECTORY:
        return DirectoryBaseline(root if root is not None else repo_root)
    return None


__all__ = ["BaselineStore", "GitWorktreeBaseline", "DirectoryBaseline",
           "BaselineError", "build_baseline", "GIT_WORKTREE", "DIRECTORY"]
