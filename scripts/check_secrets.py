#!/usr/bin/env python3
"""Secret gate: fail the build/commit when a live credential would ship.

This is a standard-library-only scanner with no third-party dependencies.  It
walks the files a repository is about to publish and rejects known credential
shapes.  It is deliberately identical in every PeerForge-derived repository so
one rule set, one allowlist and one test suite describe the policy everywhere.

What it scans
-------------
* default: every file tracked by git plus every untracked file that is not
  gitignored (``git ls-files`` + ``git ls-files --others --exclude-standard``).
  Ignored files (``.env``, provider credential stores) are local secret
  material on purpose; they are protected by the permission/ignore rules, and a
  secret gate that fires on them could never pass.  Force-adding one is caught
  by ``--staged``.
* ``--staged``: the content staged in the git index (a pre-commit gate), read
  from the index blobs rather than from the working tree, so an unstaged fix
  cannot mask a staged leak.
* explicit ``PATH`` arguments: scan those files/directories regardless of git
  (used by the tests and by an operator doing a one-off audit).

Detections
----------
OpenAI/OpenRouter/DeepSeek style ``sk-`` keys, GitHub tokens
(``ghp_``/``gho_``/``ghu_``/``ghs_``/``ghr_`` and ``github_pat_``), AWS access
key ids (``AKIA...``), Slack tokens (``xox[baprs]-``), ``Bearer`` tokens,
Google API keys, GitLab personal access tokens, Stripe secret keys, PEM private
key blocks (a header *with* a base64 body: quoting just the header in docs is
not a leak), and live ``API_KEY=``/``SECRET=``/``TOKEN=``/``PASSWORD=`` style
assignments whose value is not an obvious placeholder.

Explicit allowlist
------------------
* Example/test/fixture/documentation homes are exempt by path: committed
  ``.env.example``/``.env.sample``/``.env.template`` files, ``fixtures/``,
  ``testdata/``, ``examples/``, reference-implementation trees (``*_refimpl/``)
  and JavaScript ``__tests__/`` fixtures.  The scanner source itself is exempt
  because it necessarily contains the patterns it searches for.
* Placeholder values are exempt everywhere: ``example``, ``sample``, ``test``,
  ``fake``, ``dummy``, ``placeholder``, ``changeme``, ``redacted``, ``your``,
  ``xxxx``, ``abcd``, ``foobar``, ``should-not``, ``notreal``, ``invalid``,
  ``deadbeef``, ``123456``, ``qwerty``, template syntax (``<...>``, ``${...}``,
  ``{{...}}``) and low-entropy tokens (one or two repeated characters).
* A line can be explicitly exempted with a comment containing
  ``check_secrets: allow`` or ``pragma: allowlist secret``, with the reason
  recorded on the same line.

Output and exit status
----------------------
Every finding is printed as ``path:line: pattern: <REDACTED>`` -- the value
itself is never echoed.  Exit status is 0 when clean, 1 when a finding exists,
2 for usage/git errors.

Known limits
------------
Binary files (compiled artefacts, PDFs, databases, images) and files larger
than ``--max-size`` (default 32 MiB; ``0`` disables the cap) are not scanned.
The live-assignment rule requires a digit plus both letter cases in the value,
so a word-like password with no digits/case mix can pass; provider keys of the
known shapes above are still caught by their own shape rules.  Ignored local
secret files are not scanned by the default mode by design (see above).
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import re
import subprocess
import sys
from pathlib import Path

SCANNER_VERSION = "1.0.0"
DEFAULT_MAX_BYTES = 32 * 1024 * 1024

# A token match is reported as this marker; the raw value is never printed.
REDACTED = "<REDACTED>"

# Cheap byte prefilter: a file must contain one of these substrings before the
# (more expensive) per-line pattern set runs.  One C-speed pass over the whole
# file is dramatically cheaper than a regex call per line on multi-megabyte
# spec/ledger trees.
_CANDIDATE_PREFIXES: tuple[bytes, ...] = (
    b"sk-", b"ghp_", b"gho_", b"ghu_", b"ghs_", b"ghr_",
    b"github_pat_", b"akia", b"xox", b"bearer", b"private key",
    b"api_key", b"api-key", b"apikey", b"secret", b"token", b"passwd",
    b"password", b"client_secret", b"glpat-", b"aiza",
    b"sk_live_", b"sk_test_", b"rk_live_", b"rk_test_",
)

# Token patterns: (name, expression).  Each expression captures group 1, the
# value, and is applied only to candidate lines (see _CANDIDATE_PREFIXES), so
# the per-line regex cost stays trivial even on multi-megabyte spec trees.
_TOKEN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("openai_style_key",
     re.compile(r"(?<![A-Za-z0-9_-])(sk-[A-Za-z0-9_-]{16,})")),
    ("github_token",
     re.compile(r"(?<![A-Za-z0-9_])(gh[pousr]_[A-Za-z0-9]{20,})")),
    ("github_pat",
     re.compile(r"(?<![A-Za-z0-9_])(github_pat_[A-Za-z0-9_]{20,})")),
    ("aws_access_key_id",
     re.compile(r"(?<![A-Z0-9])(AKIA[0-9A-Z]{16})(?![0-9A-Z])")),
    ("slack_token",
     re.compile(r"(?<![A-Za-z0-9])(xox[baprs]-[A-Za-z0-9-]{8,})")),
    ("bearer_token",
     re.compile(r"(?<![A-Za-z0-9])[Bb]earer[ \t]+([A-Za-z0-9._-]{20,})")),
    ("google_api_key",
     re.compile(r"(?<![A-Za-z0-9])(AIza[0-9A-Za-z_-]{30,})")),
    ("gitlab_token",
     re.compile(r"(?<![A-Za-z0-9])(glpat-[A-Za-z0-9_-]{16,})")),
    ("stripe_key",
     re.compile(r"(?<![A-Za-z0-9])((?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,})")),
)

# Live assignments: API_KEY=..., API_KEY: "...", SECRET=..., TOKEN=...
_ASSIGNMENT = re.compile(
    r"(?i)(?<![a-z0-9])"
    r"(?:api[_-]?key|apikey|secret[_-]?key|client[_-]?secret|"
    r"access[_-]?token|auth[_-]?token|refresh[_-]?token|token|password|"
    r"passwd|secret)"
    r"(?![a-z0-9])\s*[=:]\s*[\"']?([A-Za-z0-9_+/=.-]{16,})[\"']?"
)

# PEM private keys: the header alone is documentation, a header followed by a
# base64 body is a leaked key.
_PEM_BEGIN = re.compile(rb"^-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[ \t]*$")
_PEM_BODY = re.compile(rb"^[A-Za-z0-9+/=]{32,}$")
_PEM_END = re.compile(rb"^-----END [A-Z0-9 ]*PRIVATE KEY-----[ \t]*$")

# Inline opt-outs, always with a reason on the same line.
_INLINE_ALLOW = re.compile(
    r"(?i)(?:check_secrets:\s*allow|pragma:\s*allowlist\s*secret|"
    r"gitleaks:\s*allow|nosec)"
)

# Values that are visibly not credentials.  Checked case-insensitively against
# the whole matched value, so a token containing "test"/"example" is exempt.
_PLACEHOLDER_MARKERS: tuple[str, ...] = (
    "example", "sample", "demo", "test", "fake", "dummy", "placeholder",
    "changeme", "change-me", "change_me", "redacted", "your", "xxxx", "abcd",
    "foobar", "should-not", "shouldnot", "notreal", "not-real", "invalid",
    "deadbeef", "123456", "qwerty", "000000", "todo", "tbd", "replace-me",
    "replace_me", "insert-", "insert_",
)


# Path exemptions: committed examples, fixtures, testdata and refimpl trees.
# Matched with fnmatch against the POSIX path relative to the scanned root.
_ALLOWLISTED_PATH_GLOBS: tuple[str, ...] = (
    ".env.example", ".env.sample", ".env.template", ".env.dist",
    "*.example", "*.sample", "*.template",
    "*/fixtures/*", "*/fixture/*", "*/testdata/*", "*/test_data/*",
    "*/test-data/*", "*/test_vectors/*", "*/__fixtures__/*",
    "*/examples/*", "*/example/*",
    "*/_refimpl/*", "*_refimpl/*", "*/refimpl/*",
    "*/__tests__/*", "*/mocks/*",
    # Recorded benchmark results are evidence, not product: their replay
    # harnesses legitimately hold sentinel strings ("Bearer fixture-...").
    "*/bench/results/*", "bench/results/*",
    # The scanner necessarily contains the pattern text it searches for.
    "*/check_secrets.py", "check_secrets.py",
)


def _is_placeholder(value: str) -> bool:
    """True when a matched value is an obvious placeholder, not a credential."""
    low = value.lower()
    if any(marker in low for marker in _PLACEHOLDER_MARKERS):
        return True
    if "<" in value or ">" in value or "${" in value or "{{" in value or "%s" in value:
        return True
    # Low entropy: the part after the prefix separator uses <= 2 distinct chars
    # (AKIAIOSFODNN7EXAMPLE-style documentation values, ghp_AAAA..., sk-xxxx...).
    rest = value
    for separator in ("-", "_"):
        if separator in value:
            rest = value.split(separator, 1)[1]
            break
    if len(rest) >= 8 and len(set(rest)) <= 2:
        return True
    return False


def _is_live_assignment_value(value: str) -> bool:
    """True when an assignment value looks like a real credential, not code.

    Code references are the common false-positive source: ``token =
    request_headers``, ``secret: config_value``, paths and filenames.  Those are
    lower-case or dotted/snake_case identifiers with no digits, and a live key
    virtually always mixes digits with letters.  Values that fall through are
    treated as live; the cost of a false positive is an explicit allowlist line.
    """
    if _is_placeholder(value):
        return False
    # A live key mixes digits with both letter cases; code references, paths,
    # lower-case words and upper-case hex snippets do not.
    if not any(c.isdigit() for c in value):
        return False
    if not any(c.islower() for c in value):
        return False
    if not any(c.isupper() for c in value):
        return False
    if "_" in value or "." in value:
        return False  # snake_case identifier or dotted name/file
    return True


def _is_allowlisted_path(relpath: str) -> bool:
    """True when the POSIX relative path is an explicit example/fixture home."""
    posix = relpath.replace(os.sep, "/")
    name = posix.rsplit("/", 1)[-1]
    for glob in _ALLOWLISTED_PATH_GLOBS:
        if fnmatch.fnmatchcase(posix, glob) or fnmatch.fnmatchcase(name, glob):
            return True
    return False


def _is_binary(head: bytes) -> bool:
    return b"\x00" in head[:8192]


def _scan_content(content: bytes, display: str, max_bytes: int) -> list[str]:
    """Return formatted findings for one file's raw content."""
    if max_bytes and len(content) > max_bytes:
        return []
    if _is_binary(content):
        return []
    lowered = content.lower()
    starts: set[int] = set()
    for prefix in _CANDIDATE_PREFIXES:
        found = lowered.find(prefix)
        while found != -1:
            starts.add(found)
            found = lowered.find(prefix, found + 1)
    if not starts:
        return []

    findings: list[str] = []
    last_line_start = -1
    lines_so_far = 0
    counted_upto = 0
    length = len(content)
    for start in sorted(starts):
        line_start = content.rfind(b"\n", 0, start) + 1
        if line_start == last_line_start:
            continue  # one pass per candidate line
        last_line_start = line_start
        line_end = content.find(b"\n", start)
        if line_end == -1:
            line_end = length
        lines_so_far += content.count(b"\n", counted_upto, line_start)
        counted_upto = line_start
        lineno = lines_so_far + 1

        raw_line = content[line_start:line_end]
        line = raw_line.decode("utf-8", "replace")
        if _INLINE_ALLOW.search(line):
            continue

        # PEM blocks are the only multi-line shape: a header must be followed
        # immediately by a base64 body line to count as a key.
        stripped = raw_line.strip()
        if _PEM_BEGIN.match(stripped):
            body_start = line_end + 1
            if body_start < length:
                body_end = content.find(b"\n", body_start)
                if body_end == -1:
                    body_end = length
                body = content[body_start:body_end].strip()
                if _PEM_BODY.match(body):
                    findings.append(
                        f"{display}:{lineno}: pem_private_key: {REDACTED}")
                    continue

        for name, pattern in _TOKEN_PATTERNS:
            found = False
            for pattern_match in pattern.finditer(line):
                value = pattern_match.group(1)
                if _is_placeholder(value):
                    continue
                findings.append(f"{display}:{lineno}: {name}: {REDACTED}")
                found = True
                break
            if found:
                break  # one finding per line is enough to fail the gate
        else:
            for assignment_match in _ASSIGNMENT.finditer(line):
                value = assignment_match.group(1)
                if not _is_live_assignment_value(value):
                    continue
                findings.append(
                    f"{display}:{lineno}: live_assignment: {REDACTED}")
                break
    return findings


def _scan_file(path: Path, display: str, max_bytes: int) -> list[str]:
    """Return findings for one worktree file, or [] when skipped."""
    try:
        stat = path.lstat()
    except OSError:
        return []
    if not path.is_file() or path.is_symlink():
        return []
    if max_bytes and stat.st_size > max_bytes:
        return []
    try:
        content = path.read_bytes()
    except OSError:
        return []
    return _scan_content(content, display, max_bytes)


def _git(repo: Path, *args: str, text: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=text, check=False)


def _git_root(repo: Path) -> Path:
    result = _git(repo, "rev-parse", "--show-toplevel")
    if result.returncode != 0:
        print(f"check_secrets: not a git repository: {repo}", file=sys.stderr)
        raise SystemExit(2)
    return Path(result.stdout.strip())


def _list_default_files(root: Path) -> list[str]:
    seen: list[str] = []
    tracked = _git(root, "ls-files", "-z")
    untracked = _git(root, "ls-files", "-z", "--others", "--exclude-standard")
    for result in (tracked, untracked):
        if result.returncode != 0:
            print("check_secrets: git ls-files failed", file=sys.stderr)
            raise SystemExit(2)
        for raw in result.stdout.split("\0"):
            if raw and raw not in seen:
                seen.append(raw)
    return seen


def _list_staged_files(root: Path) -> list[str]:
    result = _git(root, "diff", "--cached", "--name-only", "-z",
                  "--diff-filter=ACMR")
    if result.returncode != 0:
        print("check_secrets: git diff --cached failed", file=sys.stderr)
        raise SystemExit(2)
    return [raw for raw in result.stdout.split("\0") if raw]


def _scan_worktree(root: Path, max_bytes: int) -> tuple[list[str], int]:
    findings: list[str] = []
    files = _list_default_files(root)
    for rel in files:
        if _is_allowlisted_path(rel):
            continue
        findings.extend(_scan_file(root / rel, rel, max_bytes))
    return findings, len(files)


def _scan_staged(root: Path, max_bytes: int) -> tuple[list[str], int]:
    findings: list[str] = []
    files = _list_staged_files(root)
    for rel in files:
        if _is_allowlisted_path(rel):
            continue
        result = _git(root, "show", f":{rel}", text=False)
        if result.returncode != 0:
            # A staged delete or submodule entry has no blob to scan.
            continue
        findings.extend(_scan_content(result.stdout, rel, max_bytes))
    return findings, len(files)


def _scan_directory_tree(root: Path, max_bytes: int) -> tuple[list[str], int]:
    """Scan every file under *root*, including gitignored ones (build payload gate).

    The default worktree scan deliberately skips gitignored files; a package
    stage has no git semantics, so a staged payload is scanned wholesale.
    """
    findings: list[str] = []
    scanned = 0
    root = root.resolve()
    for dirpath, dirnames, filenames in os.walk(root):
        # Vendor trees are third-party code, not operator product: their
        # documentation and test fixtures legitimately contain token-shaped
        # strings (`node_modules/debug/.coveralls.yml`, whatwg-url's URL test
        # vectors). The name-based scrub still removes `.env`/`credentials*`/
        # `id_rsa*` from these trees; only the content scan skips them.
        dirnames[:] = sorted(d for d in dirnames
                             if d not in {".git", "__pycache__", "node_modules",
                                          ".venv", "venv", "site-packages"})
        for filename in sorted(filenames):
            path = Path(dirpath) / filename
            try:
                rel = path.relative_to(root).as_posix()
            except ValueError:  # pragma: no cover - os.walk always stays under root
                rel = path.name
            if _is_allowlisted_path(rel):
                continue
            scanned += 1
            findings.extend(_scan_file(path, rel, max_bytes))
    return findings, scanned


def _iter_explicit(paths: list[str]):
    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            for dirpath, dirnames, filenames in os.walk(path):
                dirnames[:] = sorted(
                    d for d in dirnames
                    if d not in {".git", "__pycache__", ".venv", "node_modules"})
                for filename in sorted(filenames):
                    yield Path(dirpath) / filename
        else:
            yield path


def _display_for(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except (ValueError, OSError):
        return str(path)


def _scan_explicit(paths: list[str], max_bytes: int) -> tuple[list[str], int]:
    findings: list[str] = []
    scanned = 0
    for path in _iter_explicit(paths):
        if not path.is_file():
            continue
        display = _display_for(path)
        if _is_allowlisted_path(display) and not display.startswith("/"):
            continue
        scanned += 1
        findings.extend(_scan_file(path, display, max_bytes))
    return findings, scanned


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fail when a live credential would ship (stdlib-only gate).")
    parser.add_argument(
        "paths", nargs="*",
        help="explicit files/directories to scan instead of the git worktree")
    parser.add_argument(
        "--staged", nargs="?", const=True, default=False, metavar="DIR",
        help="scan content staged in the git index (pre-commit gate), or every "
             "file under DIR including gitignored ones (build payload gate)")
    parser.add_argument(
        "--repo", default=".", type=Path,
        help="repository root to scan (default: current directory)")
    parser.add_argument(
        "--max-size", type=int, default=DEFAULT_MAX_BYTES,
        help="skip files larger than this many bytes; 0 disables the cap "
             f"(default: {DEFAULT_MAX_BYTES})")
    parser.add_argument(
        "--version", action="version", version=f"check_secrets {SCANNER_VERSION}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.paths:
        findings, scanned = _scan_explicit(args.paths, args.max_size)
        scope = "explicit path"
    elif isinstance(args.staged, str):
        tree = Path(args.staged)
        if not tree.is_dir():
            print(f"check_secrets: --staged DIR is not a directory: {tree}",
                  file=sys.stderr)
            return 2
        findings, scanned = _scan_directory_tree(tree, args.max_size)
        scope = "staged-tree"
    else:
        root = _git_root(args.repo)
        if args.staged:
            findings, scanned = _scan_staged(root, args.max_size)
            scope = "staged"
        else:
            findings, scanned = _scan_worktree(root, args.max_size)
            scope = "worktree"

    for finding in findings:
        print(finding)
    if findings:
        print(
            f"check_secrets: FAILED — {len(findings)} finding(s) in "
            f"{scanned} {scope} file(s). Rotate the credential and remove it "
            f"from the tree; never commit a live key.", file=sys.stderr)
        return 1
    print(f"check_secrets: clean — {scanned} {scope} file(s) scanned.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
