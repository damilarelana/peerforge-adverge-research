"""Stdlib-only helpers shared by :mod:`adverge.assurance`.

This module exists so the assurance checkers agree on one definition of
"the artifact": one hash, one traversal order, one comment-stripping rule,
one clean subprocess environment.  Every public checker in the package is
built on these helpers, so a fact reported by ``proof_manifest`` is the
same fact ``assess`` composes.

Guarantees
----------
* **No network.**  Nothing here imports ``socket``, ``ssl``, ``urllib``,
  ``http`` or any HTTP client; the checkers never fetch a tool, a lemma or
  a version from the network.
* **Symlink-safe traversal.**  Directory walks never follow symlinked
  directories; file symlinks are skipped (recorded under ``skipped``); and
  every accepted file's real path is re-checked to lie inside the real
  artifact root.  A symlink cannot make a scan read outside the tree it
  was pointed at.
* **Bounded reads.**  Files above ``DEFAULT_MAX_FILE_BYTES`` and files
  that are not UTF-8 text (or that contain a NUL byte) are skipped *and
  reported*, never truncated silently into a clean scan.
* **Deterministic order.**  Traversal is sorted by relative POSIX path and
  every digest is computed over sorted ``(path, sha256)`` pairs, so two
  runs over unchanged bytes produce the same hash.
* **Clean, bounded subprocesses.**  :func:`run_command` always passes a
  timeout, never uses a shell, captures bounded output, and accepts only
  an environment built by :func:`clean_env` (home, temp and cache dirs
  point inside the run's private directory).

Limits
------
* Comment stripping understands the comment syntaxes of the six formal
  languages named in :data:`FORMAL_EXTENSIONS` plus a small generic set.
  It is lexical, not a parser: a comment marker inside an exotic string
  literal or a preprocessor macro could still confuse it, which is why the
  finding is evidence, never a proof of correctness.
* The hash identifies bytes, not meaning.  Two artifacts with different
  whitespace have different hashes; two artifacts with the same bytes may
  still be semantically wrong.
"""

from __future__ import annotations

import hashlib
import os
import shlex
import shutil
import subprocess
import time
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

#: Formal-artifact source suffixes this package understands.  File type is
#: inferred from the suffix only; a text file with another suffix is out of
#: scope and is not silently treated as a formal source.
FORMAL_EXTENSIONS: Tuple[str, ...] = (
    ".lean",   # Lean 4
    ".v",      # Coq / Rocq
    ".thy",    # Isabelle/HOL
    ".agda",   # Agda
    ".smt2",   # SMT-LIB 2
    ".tla",    # TLA+
)

DEFAULT_MAX_FILE_BYTES = 4_000_000
DEFAULT_TAIL_CHARS = 4_000
MAX_OUTPUT_BYTES = 1_048_576

#: Directories that never contain formal source worth scanning and are large
#: enough to dominate a walk.  VCS metadata and compiled-object caches are
#: excluded everywhere; ``build``/``dist`` are *not* excluded because an
#: artifact may legitimately keep proof sources there.
WALK_EXCLUDED_DIRS = frozenset({
    ".git", ".hg", ".svn",
    ".lake", "_build", "target", "node_modules",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".tox", ".venv", "venv",
})

#: Compiled object suffixes excluded when making a fresh copy for a recheck
#: or a second checker.  Their bytes are build output, not source.
OBJECT_SUFFIXES = (
    ".olean", ".ilean", ".o", ".a", ".so", ".dylib", ".dll",
    ".vo", ".vok", ".vos", ".vio", ".glob", ".aux", ".pyc", ".pyo",
)

_COMMENT_RULES: Dict[str, Dict[str, Any]] = {
    ".lean": {"line": ("--",), "block": (("/-", "-/", True),)},
    ".v": {"line": (), "block": (("(*", "*)", True),)},
    # Isabelle ``text {* ... *}`` documentation blocks are prose, not code;
    # stripping them keeps documentation mentions out of the token scan.
    ".thy": {"line": (), "block": (("(*", "*)", True), ("{*", "*}", False))},
    ".agda": {"line": ("--",), "block": (("{-", "-}", True),)},
    ".smt2": {"line": (";",), "block": ()},
    ".tla": {"line": ("\\*",), "block": (("(*", "*)", False),)},
}

_GENERIC_COMMENTS: Dict[str, Any] = {
    "line": ("--", "//", "#"),
    "block": (
        ("/*", "*/", False),
        ("(*", "*)", True),
        ("{-", "-}", True),
        ("/-", "-/", True),
    ),
}


# ---------------------------------------------------------------------------
# Small pure helpers
# ---------------------------------------------------------------------------

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: "os.PathLike[str] | str") -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def digest_file_set(entries: Iterable[Tuple[str, str]]) -> str:
    """Digest a set of ``(relative_path, sha256)`` pairs deterministically.

    Paths are normalised to POSIX separators and sorted, so the digest is
    independent of traversal order (and of the OS separator).
    """
    lines = sorted("%s\0%s" % (str(rel).replace(os.sep, "/"), sha)
                   for rel, sha in entries)
    return sha256_bytes("\n".join(lines).encode("utf-8"))


def tail(text: Optional[str], limit: int = DEFAULT_TAIL_CHARS) -> str:
    """Return the last ``limit`` characters, never the whole unbounded stream."""
    if not text:
        return ""
    return text[-max(0, int(limit)):]


def normalize_command(command: "str | Sequence[str]") -> List[str]:
    """Turn a shell-ish command string into an argv list without a shell.

    A string is split with :func:`shlex.split`; a sequence is copied.  The
    result is never passed to ``shell=True``.  An empty command raises
    ``ValueError`` so a missing checker can never silently "pass".
    """
    if isinstance(command, str):
        argv = shlex.split(command)
    elif isinstance(command, (list, tuple)):
        argv = [str(part) for part in command]
    else:
        raise ValueError("command must be a string or a sequence of strings")
    if not argv:
        raise ValueError("command must not be empty")
    return argv


def bounded_timeout(timeout: Any, default: float = 60.0) -> float:
    """Clamp a caller timeout into a sane, always-positive bound."""
    try:
        value = float(timeout)
    except (TypeError, ValueError):
        value = default
    if value != value or value <= 0:  # NaN or non-positive
        value = default
    return max(0.05, min(value, 3600.0))


# ---------------------------------------------------------------------------
# Symlink-safe traversal and bounded text reads
# ---------------------------------------------------------------------------

def _real_root(root: "os.PathLike[str] | str") -> str:
    return os.path.realpath(os.fspath(root))


def _inside(root_real: str, path: str) -> bool:
    try:
        common = os.path.commonpath([root_real, os.path.realpath(path)])
    except (ValueError, OSError):
        return False
    return common == root_real


def iter_source_paths(
    root: "os.PathLike[str] | str",
    *,
    extensions: Sequence[str] = FORMAL_EXTENSIONS,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_files: Optional[int] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, str]]]:
    """Yield formal source files under ``root`` with symlink/type bounds.

    Returns ``(accepted, skipped)``.  ``accepted`` entries are
    ``{"path": abs, "rel": posix-relative, "size": int}`` sorted by ``rel``;
    ``skipped`` entries are ``{"path", "reason"}``.  A missing root or a root
    that is not a directory yields empty lists with a skip reason.
    """
    root_abs = os.path.abspath(os.fspath(root))
    root_real = _real_root(root_abs)
    accepted: List[Dict[str, Any]] = []
    skipped: List[Dict[str, str]] = []
    if not os.path.isdir(root_real):
        return [], [{"path": root_abs, "reason": "root is not a directory"}]

    suffix_set = tuple(ext if ext.startswith(".") else "." + ext for ext in extensions)
    for current, dirnames, filenames in os.walk(root_real, followlinks=False):
        # Prune VCS/object dirs and symlinked dirs before descending.
        pruned: List[str] = []
        for name in sorted(dirnames):
            full = os.path.join(current, name)
            if name in WALK_EXCLUDED_DIRS or os.path.islink(full):
                if os.path.islink(full):
                    skipped.append({"path": os.path.relpath(full, root_real),
                                    "reason": "symlinked directory not followed"})
                pruned.append(name)
        dirnames[:] = [name for name in sorted(dirnames) if name not in pruned]
        for name in sorted(filenames):
            full = os.path.join(current, name)
            rel = os.path.relpath(full, root_real).replace(os.sep, "/")
            if not name.endswith(suffix_set):
                continue
            if os.path.islink(full):
                skipped.append({"path": rel, "reason": "symlinked file not followed"})
                continue
            if not _inside(root_real, full):
                skipped.append({"path": rel, "reason": "resolves outside the artifact root"})
                continue
            try:
                size = os.path.getsize(full)
            except OSError as exc:
                skipped.append({"path": rel, "reason": "cannot stat: %s" % exc})
                continue
            if max_file_bytes and size > max_file_bytes:
                skipped.append({"path": rel,
                                "reason": "size %d exceeds cap %d" % (size, max_file_bytes)})
                continue
            accepted.append({"path": full, "rel": rel, "size": size})
            if max_files is not None and len(accepted) >= max_files:
                break
        if max_files is not None and len(accepted) >= max_files:
            break
    accepted.sort(key=lambda item: item["rel"])
    skipped.sort(key=lambda item: item["path"])
    return accepted, skipped


BINARY_PROBE_BYTES = 64 * 1024


def read_text_capped(
    path: "os.PathLike[str] | str",
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
) -> Tuple[Optional[str], Optional[str]]:
    """Read a small UTF-8 text file; return ``(text, skip_reason)``.

    Binary data (NUL byte) or undecodable bytes are skipped rather than
    decoded with ``errors="replace"``, because replacement characters would
    let a byte-level evasion hide inside a scan.  The first
    :data:`BINARY_PROBE_BYTES` are inspected before the rest of the file is
    read, so a misnamed binary is refused without paying for the whole read.
    """
    try:
        with open(path, "rb") as handle:
            head = handle.read(min(BINARY_PROBE_BYTES, max_file_bytes + 1))
            if b"\x00" in head:
                return None, "not a text file (NUL byte)"
            if len(head) > max_file_bytes:
                return None, "size exceeds cap %d" % max_file_bytes
            data = head + handle.read(max_file_bytes + 1 - len(head))
    except OSError as exc:
        return None, "cannot read: %s" % exc
    if len(data) > max_file_bytes:
        return None, "size exceeds cap %d" % max_file_bytes
    if b"\x00" in data[len(head):]:
        return None, "not a text file (NUL byte)"
    try:
        return data.decode("utf-8"), None
    except UnicodeDecodeError as exc:
        return None, "not UTF-8 text: %s" % exc


def iter_text_sources(
    root: "os.PathLike[str] | str",
    *,
    extensions: Sequence[str] = FORMAL_EXTENSIONS,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_files: Optional[int] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, str]]]:
    """Read every accepted formal source; dropped reads are reported, not hidden."""
    accepted, skipped = iter_source_paths(
        root, extensions=extensions, max_file_bytes=max_file_bytes, max_files=max_files)
    sources: List[Dict[str, Any]] = []
    for entry in accepted:
        text, reason = read_text_capped(entry["path"], max_file_bytes=max_file_bytes)
        if text is None:
            skipped.append({"path": entry["rel"], "reason": reason or "unreadable"})
            continue
        sources.append({"path": entry["path"], "rel": entry["rel"],
                        "size": entry["size"], "text": text})
    skipped.sort(key=lambda item: item["path"])
    return sources, skipped


# ---------------------------------------------------------------------------
# Manifest / digest / copy helpers
# ---------------------------------------------------------------------------

def source_tree_digest(
    root: "os.PathLike[str] | str",
    *,
    extensions: Sequence[str] = FORMAL_EXTENSIONS,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
) -> Optional[str]:
    """Digest all readable formal sources under ``root``; ``None`` when none.

    This is the same file set :func:`adverge.assurance.proof_manifest.scan`
    reads (readable text sources), so the two modules report the same hash.
    ``None`` (rather than the SHA-256 of an empty string) keeps a caller from
    reporting a hash for an artifact that contains no formal source at all.
    """
    sources, _ = iter_text_sources(root, extensions=extensions,
                                   max_file_bytes=max_file_bytes)
    if not sources:
        return None
    pairs = [(source["rel"], sha256_file(source["path"])) for source in sources]
    return digest_file_set(pairs)


def _excluded_copy_name(name: str) -> bool:
    if name in WALK_EXCLUDED_DIRS:
        return True
    return name.endswith(OBJECT_SUFFIXES)


def tree_manifest(
    root: "os.PathLike[str] | str",
    *,
    exclude_dirs: Iterable[str] = WALK_EXCLUDED_DIRS,
    exclude_suffixes: Sequence[str] = OBJECT_SUFFIXES,
) -> Dict[str, str]:
    """Hash every regular, non-symlinked file under ``root`` (sorted keys).

    Used to detect mutation of a fresh copy by an unchecked verifier, which
    is a stricter question than "did the formal source files change": a
    verifier that edits *any* file in its copy has done something the
    receipt must record.
    """
    root_real = _real_root(root)
    manifest: Dict[str, str] = {}
    if not os.path.isdir(root_real):
        return manifest
    excluded = set(exclude_dirs)
    suffix_set = tuple(exclude_suffixes)
    for current, dirnames, filenames in os.walk(root_real, followlinks=False):
        dirnames[:] = sorted(
            name for name in dirnames
            if name not in excluded and not os.path.islink(os.path.join(current, name)))
        for name in sorted(filenames):
            if name.endswith(suffix_set):
                continue
            full = os.path.join(current, name)
            if os.path.islink(full) or not _inside(root_real, full):
                continue
            rel = os.path.relpath(full, root_real).replace(os.sep, "/")
            try:
                manifest[rel] = sha256_file(full)
            except OSError:
                manifest[rel] = "unreadable"
    return dict(sorted(manifest.items()))


def manifest_digest(manifest: Mapping[str, str]) -> str:
    """Digest a :func:`tree_manifest` mapping."""
    return digest_file_set(manifest.items())


def diff_tree_manifest(before: Mapping[str, str],
                       after: Mapping[str, str]) -> List[Dict[str, str]]:
    """Report ``added``/``removed``/``modified`` paths between two manifests."""
    changes: List[Dict[str, str]] = []
    for path in sorted(set(before) | set(after)):
        if path not in after:
            changes.append({"path": path, "change": "removed"})
        elif path not in before:
            changes.append({"path": path, "change": "added"})
        elif before[path] != after[path]:
            changes.append({"path": path, "change": "modified"})
    return changes


def copy_fresh_tree(
    src: "os.PathLike[str] | str",
    dst: "os.PathLike[str] | str",
) -> Dict[str, Any]:
    """Copy ``src`` to a new ``dst`` excluding VCS metadata and object files.

    Symlinks are never copied (they would let the copy alias the original or
    escape it).  Returns ``{"copied": bool, "excluded_dirs": [...],
    "skipped_symlinks": [...]}``; a missing source is an error the caller
    must turn into a fail-closed verdict, not an empty tree that "passes".
    """
    src_abs = os.path.abspath(os.fspath(src))
    if not os.path.isdir(src_abs):
        raise FileNotFoundError("artifact directory does not exist: %s" % src_abs)
    skipped_symlinks: List[str] = []

    def _ignore(directory: str, names: List[str]) -> List[str]:
        ignored: List[str] = []
        for name in names:
            full = os.path.join(directory, name)
            if os.path.islink(full):
                skipped_symlinks.append(os.path.relpath(full, src_abs))
                ignored.append(name)
            elif name in WALK_EXCLUDED_DIRS or name.endswith(OBJECT_SUFFIXES):
                ignored.append(name)
        return ignored

    os.makedirs(os.fspath(dst), exist_ok=False)
    shutil.copytree(src_abs, os.fspath(dst), symlinks=False,
                    ignore=_ignore, dirs_exist_ok=True)
    return {"copied": True, "skipped_symlinks": sorted(skipped_symlinks)}


# ---------------------------------------------------------------------------
# Comment stripping (lexical; see module limits)
# ---------------------------------------------------------------------------

def comments_for_suffix(suffix: str) -> Dict[str, Any]:
    """Return the comment syntax for a formal-source suffix (or a generic set)."""
    return _COMMENT_RULES.get(suffix.lower(), _GENERIC_COMMENTS)


def strip_comments(text: str, suffix: str) -> str:
    """Blank comments and string-literal contents, preserving offsets/newlines.

    A lexical state machine walks the text once.  Line comments run to the
    next newline; block comments may nest where the language nests them
    (Lean ``/- -/``, Coq/Isabelle ``(* *)``, Agda ``{- -}``); double-quoted
    string contents are blanked so a ``"sorry"`` in a diagnostic string is
    not a finding.  Offsets and line numbers are preserved because comment
    characters are replaced with spaces, never removed.

    If the text contains none of this suffix's comment markers and no
    double-quote character, stripping is provably the identity and the text
    is returned unchanged.  That one substring probe is the cheap prefilter
    that lets a comment-marker-free source tree be scanned without the
    per-character walk.
    """
    rules = comments_for_suffix(suffix)
    line_markers = tuple(rules.get("line") or ())
    block_pairs = tuple((op, cl, nested) for op, cl, nested in (rules.get("block") or ()))
    if '"' not in text and not any(
            marker in text for marker in line_markers
            + tuple(opener for opener, _closer, _nested in block_pairs)):
        return text
    chars = list(text)
    count = len(chars)
    i = 0
    while i < count:
        char = chars[i]
        if char == "\n":
            i += 1
            continue
        # Line comment?
        matched_line = None
        for marker in line_markers:
            if text.startswith(marker, i):
                matched_line = marker
                break
        if matched_line is not None:
            end = text.find("\n", i)
            if end == -1:
                end = count
            for j in range(i, end):
                chars[j] = " "
            i = end
            continue
        # Block comment?
        matched_block = None
        for opener, closer, nested in block_pairs:
            if text.startswith(opener, i):
                matched_block = (opener, closer, nested)
                break
        if matched_block is not None:
            opener, closer, nested = matched_block
            depth = 1
            j = i + len(opener)
            while j < count and depth > 0:
                if nested and text.startswith(opener, j):
                    depth += 1
                    j += len(opener)
                    continue
                if text.startswith(closer, j):
                    depth -= 1
                    j += len(closer)
                    continue
                j += 1
            for k in range(i, min(j, count)):
                if chars[k] != "\n":
                    chars[k] = " "
            i = min(j, count)
            continue
        # String literal?  Blank it so tokens inside diagnostics do not hit.
        if char == '"':
            j = i + 1
            while j < count:
                if chars[j] == "\\" and j + 1 < count and chars[j + 1] != "\n":
                    j += 2
                    continue
                if chars[j] == '"':
                    j += 1
                    break
                if chars[j] == "\n":  # unterminated: stop at the line end
                    break
                j += 1
            for k in range(i, min(j, count)):
                if chars[k] != "\n":
                    chars[k] = " "
            i = j
            continue
        i += 1
    return "".join(chars)


def code_lines(text: str, suffix: str) -> List[str]:
    """Return comment- and string-stripped lines, line numbers preserved."""
    return [line.rstrip("\r") for line in strip_comments(text, suffix).split("\n")]


def is_formal_suffix(name: str) -> bool:
    return name.lower().endswith(FORMAL_EXTENSIONS)


# ---------------------------------------------------------------------------
# Subprocess env + runner
# ---------------------------------------------------------------------------

def clean_env(base_dir: "os.PathLike[str] | str") -> Dict[str, str]:
    """A minimal environment with no inherited caches or Python paths.

    ``PATH`` is kept (a checker must be findable), but ``PYTHONPATH`` /
    ``PYTHONHOME`` / proxy variables and every user cache are dropped, and
    ``HOME`` / ``TMPDIR`` / ``XDG_*_HOME`` point inside ``base_dir``.  Two
    recheck runs therefore cannot share a home-directory cache, and a
    checker cannot read the invoking agent's environment secrets.
    """
    base = os.path.abspath(os.fspath(base_dir))
    for name in ("", "tmp", "cache", "config", "data"):
        try:
            os.makedirs(os.path.join(base, name) if name else base, exist_ok=True)
        except OSError:
            pass
    path = os.environ.get("PATH") or "/usr/local/bin:/usr/bin:/bin"
    env = {
        "PATH": path,
        "HOME": base,
        "TMPDIR": os.path.join(base, "tmp"),
        "TMP": os.path.join(base, "tmp"),
        "TEMP": os.path.join(base, "tmp"),
        "XDG_CACHE_HOME": os.path.join(base, "cache"),
        "XDG_CONFIG_HOME": os.path.join(base, "config"),
        "XDG_DATA_HOME": os.path.join(base, "data"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONHASHSEED": "0",
        "PYTHONNOUSERSITE": "1",
        "LC_ALL": "C.UTF-8",
        "LANG": "C.UTF-8",
        "SOURCE_DATE_EPOCH": "0",
    }
    return env


def run_command(
    command: "str | Sequence[str]",
    *,
    cwd: "os.PathLike[str] | str",
    env: Mapping[str, str],
    timeout: float,
    tail_chars: int = DEFAULT_TAIL_CHARS,
) -> Dict[str, Any]:
    """Run one argv command without a shell and with a hard timeout.

    Always returns a record; never raises for a missing binary, a timeout or
    a non-zero exit.  A spawn failure reports ``spawn_error`` and
    ``available: False`` so the caller can say ``unavailable`` instead of
    inventing a verdict.
    """
    argv = normalize_command(command)
    cwd_str = os.fspath(cwd)
    bound = bounded_timeout(timeout)
    started = time.monotonic()
    record: Dict[str, Any] = {
        "command": argv,
        "cwd": cwd_str,
        "exit": None,
        "timed_out": False,
        "stdout_tail": "",
        "stderr_tail": "",
        "duration_s": 0.0,
        "spawn_error": None,
        "available": False,
    }
    try:
        completed = subprocess.run(
            argv,
            cwd=cwd_str,
            env=dict(env),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=bound,
            check=False,
        )
    except FileNotFoundError as exc:
        record["spawn_error"] = "command not found: %s" % (exc.filename or argv[0])
        record["duration_s"] = round(time.monotonic() - started, 6)
        return record
    except subprocess.TimeoutExpired as exc:
        record["timed_out"] = True
        record["spawn_error"] = "timed out after %.3fs" % bound
        record["duration_s"] = round(time.monotonic() - started, 6)
        record["stdout_tail"] = tail(_decode(exc.stdout), tail_chars)
        record["stderr_tail"] = tail(_decode(exc.stderr), tail_chars)
        return record
    except OSError as exc:
        record["spawn_error"] = "cannot execute: %s" % exc
        record["duration_s"] = round(time.monotonic() - started, 6)
        return record
    record["available"] = True
    record["exit"] = completed.returncode
    record["duration_s"] = round(time.monotonic() - started, 6)
    record["stdout_tail"] = tail(_decode(completed.stdout), tail_chars)
    record["stderr_tail"] = tail(_decode(completed.stderr), tail_chars)
    return record


def _decode(raw: Optional[bytes]) -> str:
    if not raw:
        return ""
    if len(raw) > MAX_OUTPUT_BYTES:
        raw = raw[:MAX_OUTPUT_BYTES]
    return raw.decode("utf-8", errors="replace")
