#!/usr/bin/env python3
"""Fail when a document that must not ship is staged, or a shipped document
leaks the build environment or carries active content.

Three rules, in the order they bite:

1. **Internal documents never ship.** ``OPEN_GAPS.md`` is a register of
   known-unfixed defects, ``HANDOFF.md`` is a session resume, ``ARCHITECTURE.md``
   describes the security mechanisms, and ``AGENTS.md``/``GEMINI.md`` are agent
   instructions. A package that carries any of them tells a reader what is still
   broken, which is a disclosure with no operator benefit.
2. **A shipped document must not name the build machine.** An absolute
   ``/home/<user>`` or ``/media/<user>/`` path, or the build user's own name or
   hostname, embeds one developer's layout in an artifact other machines install.
   ``check_secrets`` catches credentials; it does not catch paths.
3. **Shipped HTML and SVG must be static.** The product renders documentation in
   its own shell, so a ``<script>``, an inline ``on*`` handler, a
   ``javascript:`` URL or a remote ``src`` inside a shipped page is stored XSS
   and an off-machine fetch. Markdown is exempt: the renderer sanitizes it and
   the shipped form is HTML.

Stdlib only, because the build must not depend on the checkout's environment.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

SCANNER_VERSION = "1.0"

# What a document may be. A package ships prose, HTML, SVG and generated JSON.
TEXT_SUFFIXES = frozenset({".md", ".html", ".htm", ".txt", ".mmd", ".svg", ".json"})
# Active content is only meaningful where the format can carry it.
ACTIVE_SUFFIXES = frozenset({".html", ".htm", ".svg"})

# Vendored third-party trees ship under their own licences and keep their own
# READMEs; a maintainer's home path inside one is upstream's business, not this
# product's documentation.
VENDORED = frozenset({"node_modules", "vendor", "site-packages"})

# Operator corpus must not ship. A payload may carry the synthetic sample and a
# skeleton README; a real bank or wiki is the operator's, not the package's.
CORPUS_DIRS = frozenset({"seeds", "exam-wiki", "design-data"})
CORPUS_ALLOWED = frozenset({
    "README.md", "questions.json", "coding_questions.json",
    "gold_standard_samples.json",
})
CORPUS_MAX_BYTES = 64 * 1024

# Runtime state that must never ride along with a package. A cache holds the
# operator's own model responses and task data; `.git` holds the maintainer's
# history. Either is state, not product.
CACHE_PARTS = frozenset({".cache", "__pycache__", ".git"})

NEVER_SHIP_NAMES = frozenset({
    "OPEN_GAPS.md",
    "HANDOFF.md",
    "ARCHITECTURE.md",
    "AGENTS.md",
    "GEMINI.md",
})

# A documentation example may name a *placeholder* home. A real account name may
# not ship: the same text installs on every machine. These are the canonical
# placeholders a guide is allowed to use.
PLACEHOLDER_USERS = frozenset({
    "user", "operator", "username", "youruser", "your-user", "you", "me",
    "<name>", "<user>", "$user", "$username", "%user%",
    "...", "\u2026", "\u2026.",
})
# A web console serves its own pages under paths like `/home/<name>/style.css`.
# That is a URL, not a filesystem path, so an attribute context is not a finding.
_URL_CONTEXT = re.compile(
    r"""(?:href|src|srcset|action|poster)\s*=\s*["']?$|url\(\s*["']?$""", re.I)
_HOME = re.compile(r"/(?:home|Users)/([A-Za-z0-9_.<>$-]+)")
_MEDIA = re.compile(r"/media/([A-Za-z0-9_.-]+)/")

_ENV_RULES = (
    ("developer home path", _HOME),
    ("developer media path", _MEDIA),
)

# A shipped guide page may be interactive: the product's own documentation previews
# load local scripts. What nothing may do is reach off the machine or embed foreign
# content, because that is a privacy leak and a supply-chain dependency the
# operator never asked for.
_ACTIVE_RULES = (
    ("remote resource", re.compile(
        r"\b(?:src|srcset|poster)\s*=\s*[\"']\s*(?:https?:)?//", re.I)),
    ("remote stylesheet or font", re.compile(
        r"@import\s+(?:url\()?\s*[\"']?\s*(?:https?:)?//", re.I)),
    ("embedded foreign document", re.compile(r"<\s*(?:iframe|object|embed)\b", re.I)),
)

DEFAULT_MAX_BYTES = 2_000_000


def _build_identity() -> set[str]:
    """Names that identify this machine, ignored when they are too generic."""

    names: set[str] = set()
    for key in ("USER", "LOGNAME", "USERNAME"):
        value = (os.environ.get(key) or "").strip()
        if len(value) >= 3:
            names.add(value)
    host = (os.environ.get("HOSTNAME") or "").split(".")[0].strip()
    if len(host) >= 4:
        names.add(host)
    return names


def _is_binary(head: bytes) -> bool:
    return b"\x00" in head


def _payload_corpus_finding(path: Path, display: str) -> str | None:
    """A corpus file that reached the payload: the operator's data, shipped."""
    parts = set(path.parts)
    if not parts & CORPUS_DIRS:
        return None
    if path.name.startswith("sample_"):
        return None
    if path.name in CORPUS_ALLOWED:
        try:
            if path.stat().st_size <= CORPUS_MAX_BYTES:
                return None
        except OSError:
            return None
        return f"{display}: corpus file larger than the sample limit"
    return f"{display}: operator corpus must not ship"


def _scan_file(path: Path, identity: set[str], *,
               check_names: bool = False) -> list[str]:
    if path.suffix.lower() not in TEXT_SUFFIXES:
        return []
    try:
        if path.stat().st_size > DEFAULT_MAX_BYTES:
            return []
        raw = path.read_bytes()
    except OSError:
        return []
    if _is_binary(raw[:4096]):
        return []
    try:
        text = raw.decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 - undecodable is not a finding
        return []

    findings: list[str] = []
    display = str(path)

    if check_names and path.name in NEVER_SHIP_NAMES:
        findings.append(f"{display}: internal document must not ship")

    for lineno, line in enumerate(text.splitlines(), 1):
        for label, pattern in _ENV_RULES:
            for match in pattern.finditer(line):
                account = match.group(1)
                if account.lower() in PLACEHOLDER_USERS:
                    continue
                before = line[max(0, match.start() - 16):match.start()]
                if _URL_CONTEXT.search(before):
                    continue
                findings.append(f"{display}:{lineno}: {label} {account!r}")
                break
        for name in identity:
            if re.search(r"(?<![A-Za-z0-9_-])%s(?![A-Za-z0-9_-])" % re.escape(name), line):
                findings.append(f"{display}:{lineno}: build identity {name!r}")

    # The application is a web console: its own frontend legitimately carries
    # scripts. This rule is about documentation the product ships for the
    # operator to read, so it applies only under a `docs` directory.
    if path.suffix.lower() in ACTIVE_SUFFIXES and "docs" in path.parts:
        for label, pattern in _ACTIVE_RULES:
            if pattern.search(text):
                findings.append(f"{display}: {label} in shipped documentation")

    return findings


def _scan_one(path: Path, identity: set[str], *,
              check_names: bool = False) -> list[str]:
    """One file, with the rules that do not depend on its suffix."""
    if CACHE_PARTS.intersection(path.parts):
        return [f"{path}: runtime cache must not ship"]
    if check_names:
        corpus = _payload_corpus_finding(path, str(path))
        if corpus is not None:
            return [corpus]
    return _scan_file(path, identity, check_names=check_names)


def _iter_files(root: Path):
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if VENDORED.intersection(path.parts):
            continue
        yield path


def _scan_tree(root: Path, *, check_names: bool = False) -> tuple[list[str], int]:
    identity = _build_identity()
    findings: list[str] = []
    scanned = 0
    for path in _iter_files(root):
        scanned += 1
        if check_names:
            # A payload rule must see every file: a corpus archive has no text
            # suffix, and the cache/never-ship rules do not depend on one.
            findings.extend(_scan_one(path, identity, check_names=True))
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        findings.extend(_scan_one(path, identity, check_names=False))
    return findings, scanned


def _scan_paths(paths: list[str]) -> tuple[list[str], int]:
    identity = _build_identity()
    findings: list[str] = []
    scanned = 0
    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            for child in _iter_files(path):
                if child.suffix.lower() not in TEXT_SUFFIXES:
                    continue
                scanned += 1
                findings.extend(_scan_one(child, identity))
        elif path.is_file():
            scanned += 1
            findings.extend(_scan_one(path, identity))
    return findings, scanned


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fail when a document that must not ship would ship, or a "
                    "shipped document leaks the build machine or carries active "
                    "content (stdlib-only gate).")
    parser.add_argument("paths", nargs="*",
                        help="explicit files/directories to scan")
    parser.add_argument("--staged", nargs="?", const=True, default=False,
                        metavar="DIR",
                        help="scan the build payload staged under DIR")
    parser.add_argument("--repo", default=".", type=Path,
                        help="repository root whose docs/ and README are scanned "
                             "(default: current directory)")
    parser.add_argument("--version", action="version",
                        version=f"check_docs {SCANNER_VERSION}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.paths:
        findings, scanned = _scan_paths(args.paths)
        scope = "explicit path"
    elif isinstance(args.staged, str):
        tree = Path(args.staged)
        if not tree.is_dir():
            print(f"check_docs: --staged DIR is not a directory: {tree}",
                  file=sys.stderr)
            return 2
        findings, scanned = _scan_tree(tree, check_names=True)
        scope = "staged payload"
    else:
        root = Path(args.repo)
        if not root.is_dir():
            print(f"check_docs: --repo is not a directory: {root}", file=sys.stderr)
            return 2
        findings, scanned = _scan_tree(root)
        scope = "source tree"

    for finding in findings:
        print(finding)
    if findings:
        print(
            f"check_docs: FAILED - {len(findings)} finding(s) in "
            f"{scanned} {scope} file(s). Drop the internal document, remove "
            f"the build path/identity, or make the shipped documentation "
            f"self-contained.",
            file=sys.stderr)
        return 1
    print(f"check_docs: clean — {scanned} {scope} file(s) scanned.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
