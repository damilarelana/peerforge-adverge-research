#!/usr/bin/env python3
"""Fail when operator or third-party material would be published.

The four-root layout (`design/`, `development/`, `production/`, `releases/`)
governs what each folder *means*; it does not govern what git publishes. Only
the index does. This gate reads ``git ls-files`` and refuses three classes:

1. **operator directories** - a place where a CV, statement, run output or
   provider state is written. They are gitignored, so the only way one gets
   published is if it was tracked before the rule existed, which is exactly
   how the first leak happened;
2. **document formats outside docs/** - a tracked PDF is either a personal
   document or a generated guide. The guides live under ``docs/``; anything
   else is a question for the operator, not a default yes;
3. **identity** - the name, email and account the local git config and ``$USER``
   name, appearing in a tracked text file. Reading them from local config means
   the check knows who you are without the repository ever containing it.

Exit 0 clean, 1 findings, 2 usage. Install the hook once per clone::

    python3 scripts/check_tracked_data.py --install          # core.hooksPath
    python3 scripts/check_tracked_data.py                    # check now
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]

# Paths that hold operator data. Written relative to the repository root;
# `.gitignore` carries the same list, and this gate is the enforcement of it.
PRIVATE_DIRS = (
    "development/code/local/",
    "development/code/misc/",
    "development/code/results/merged/",
    "development/code/tasks/",
    "development/code/workspace/provider_state/",
    "development/code/data/exam-wiki/raw/",
    "design/data/design-kit/reference-sites/",
    # A corpus is operator material: the bank embeds paid text, absolute source
    # paths and sometimes an institution name. The repository tracks the
    # directory's README and a synthetic sample instead, and the loader reads
    # whatever sits at the historical path.
    "development/code/server/seeds/",
    "development/code/data/",
    "design/data/seed/",
    # The owner's curated corpus in design mode. Only the workspace marker is
    # tracked; private sources, uploads, profiles and wiki/context are refused.
    "design/data/work/",
    # The staged copy is disposable and a release is a built artifact. Neither
    # belongs in history; a `.deb` is published as a release asset.
    "production/",
    "releases/v",
    "releases/work/",
)

# The contract file beside a data directory is tracked on purpose: it states
# the shape to place there and why the data itself stays out of git.
CONTRACT_FILE = "README.md"

# The design workspace marker is the one tracked file inside its private
# directory; everything else under design/data/work/ is refused above.
WORKSPACE_MARKER = "design/data/work/.peerforge-workspace.json"
ALLOWED_PRIVATE_FILES = frozenset({WORKSPACE_MARKER})

# A generated user guide is the one PDF the product ships; it lives here.
DOC_PREFIX = "docs/"
DOCUMENT_SUFFIXES = (".pdf", ".doc", ".docx", ".odt", ".rtf", ".pages")

TEXT_SUFFIXES = (
    ".md", ".txt", ".py", ".js", ".ts", ".tsx", ".jsx", ".json", ".jsonl",
    ".yaml", ".yml", ".toml", ".cfg", ".ini", ".sh", ".html", ".htm", ".css",
    ".csv", ".tsv", ".service", ".desktop", ".mmd", ".svg",
)
MAX_SCAN_BYTES = 8_000_000

# A guide may name a placeholder account, a generic mount, or an example person.
# A real account may not ship. The boundary before `/` keeps a path that merely
# *contains* the word (a URL route, `/tmp/media/videos/…`) from matching.
PLACEHOLDER_USERS = frozenset({
    "user", "operator", "username", "youruser", "your-user", "you", "me",
    "<user>", "<name>", "<maintainer>", "$user", "$username", "%user%", "...",
    "<builder>", "<service-user>",
    "usb", "cdrom", "floppy", "disk", "sdcard", "mount",
    "alice", "bob", "jane", "john", "someone", "someoneelse", "example",
})
_HOME = re.compile(r"(?<![\w./-])/(?:home|Users)/([A-Za-z0-9_.<>$-]+)")
_MEDIA = re.compile(r"(?<![\w./-])/media/([A-Za-z0-9_.-]+)/")
_URL_CONTEXT = re.compile(
    r"""(?:href|src|srcset|action|poster)\s*=\s*["']?$|url\(\s*["']?$""", re.I)
# `/home/style.css` is a console route to an asset, not someone's account. A
# filesystem path never ends the account segment with a web-asset extension.
_ASSET_SEGMENT = re.compile(
    r"\.(?:css|js|mjs|cjs|ts|tsx|jsx|png|jpe?g|gif|svg|ico|woff2?|ttf|json|"
    r"html?|map|webp)$", re.I)


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(ROOT), *args],
                          capture_output=True, text=True)


# `git ls-files` reports paths relative to the invocation directory (this
# checkout); `git diff --name-only` reports them relative to the repository
# root. The gate reads files as `ROOT / path`, so a staged path must be
# normalised or the identity rules would silently read nothing.
def _repo_offset() -> str:
    top = _git("rev-parse", "--show-toplevel").stdout.strip()
    if not top:
        return ""
    try:
        return str(ROOT.relative_to(Path(top))) + "/"
    except ValueError:
        return ""


def _from_root(path: str) -> str:
    offset = _repo_offset()
    return path[len(offset):] if offset and path.startswith(offset) else path


def tracked_files() -> list[str]:
    done = _git("ls-files", "-z")
    if done.returncode != 0:
        return []
    return [_from_root(name) for name in done.stdout.split("\0") if name]


def operator_identity() -> set[str]:
    """Names and addresses to keep out of tracked text, from local config only."""

    project_name = ROOT.parents[1].name.lower()
    project_parts = set(project_name.split("-"))

    def product(value: str) -> bool:
        lowered = value.lower()
        return lowered == project_name or lowered in project_parts

    values: set[str] = set()
    done = _git("config", "--get", "user.name")
    name = (done.stdout or "").strip()
    # A repository may set user.name to the project ("study-prep"); that is not
    # a person and would fire on every mention of the product. A personal name
    # has a space in it.
    if name and " " in name and not product(name):
        values.add(name)
    done = _git("config", "--get", "user.email")
    email = (done.stdout or "").strip()
    if email:
        values.add(email)
        if "@" in email:
            local = email.split("@", 1)[0]
            if not product(local):
                values.add(local)
    user = os.environ.get("USER", "").strip()
    if user and not product(user):
        values.add(user)
    # Short values ("me") prove nothing.
    return {value for value in values if len(value) >= 4}


def scan_gitlinks() -> list[str]:
    """Refuse a gitlink that a clone cannot resolve.

    A tracked submodule entry is mode 160000. If `.gitmodules` does not name the
    path, a clone gets a dangling entry and an empty directory; if it does name
    it, the pinned commit must exist in that remote. The check here is the part
    that is cheap and certain: an entry with no `.gitmodules` must not ship.
    """
    listing = _git("ls-files", "-s")
    if listing.returncode != 0:
        return []
    modules = set()
    config = ROOT / ".gitmodules"
    if config.is_file():
        for line in config.read_text(encoding="utf-8", errors="ignore").splitlines():
            stripped = line.strip()
            if stripped.startswith("path"):
                modules.add(stripped.split("=", 1)[-1].strip())
    findings: list[str] = []
    for line in listing.stdout.splitlines():
        parts = line.split(None, 3)
        if len(parts) == 4 and parts[0] == "160000" and parts[3] not in modules:
            findings.append(
                f"{parts[3]}: gitlink without a .gitmodules entry - a clone "
                "cannot resolve it")
    return findings


def scan_path(path: str) -> list[str]:
    findings: list[str] = []
    for prefix in PRIVATE_DIRS:
        if not path.startswith(prefix):
            continue
        if path.endswith("/" + CONTRACT_FILE) or path in ALLOWED_PRIVATE_FILES:
            continue
        findings.append(f"{path}: operator path must not be tracked")
        break
    lowered = path.lower()
    # A built package is an installed binary, not source: it carries whatever
    # the tree held when it was built, including paths that were fixed since.
    if lowered.endswith((".deb", ".rpm", ".appimage")):
        findings.append(f"{path}: a built package must not be tracked")
        return findings
    # Under `design/` a PDF or a docx is a research reference or a plan. The
    # personal-document risk lives where the operator works, so the rule is
    # scoped there; third-party references are untracked by name instead.
    if (lowered.endswith(DOCUMENT_SUFFIXES)
            and path.startswith("development/")
            and not path.startswith(DOC_PREFIX)):
        findings.append(
            f"{path}: a document outside {DOC_PREFIX} is personal, not product")
    return findings


def scan_content(path: str, identity: set[str]) -> list[str]:
    suffix = Path(path).suffix.lower()
    if suffix not in TEXT_SUFFIXES:
        return []
    full = ROOT / path
    try:
        if full.stat().st_size > MAX_SCAN_BYTES:
            return []
        text = full.read_text(encoding="utf-8", errors="strict")
    except (OSError, UnicodeDecodeError):
        return []

    findings: list[str] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for label, pattern in (("developer home path", _HOME),
                               ("developer media path", _MEDIA)):
            for match in pattern.finditer(line):
                account = match.group(1)
                if account.lower() in PLACEHOLDER_USERS:
                    continue
                if _ASSET_SEGMENT.search(account):
                    continue
                if account[:1] in "$<%{":
                    continue
                if len(account) < 2:
                    continue
                before = line[max(0, match.start() - 16):match.start()]
                if _URL_CONTEXT.search(before):
                    continue
                findings.append(
                    f"{path}:{lineno}: {label} {account!r}")
                break
        for value in identity:
            pattern = (r"(?<![A-Za-z0-9_.@-])%s(?![A-Za-z0-9_.@-])"
                       % re.escape(value))
            for match in re.finditer(pattern, line):
                # The account handle is public in a repository URL - that is the
                # address of the published project, not private data. It stays
                # forbidden everywhere else.
                before = line[max(0, match.start() - 24):match.start()]
                if re.search(r"github\.com/$", before):
                    continue
                findings.append(
                    f"{path}:{lineno}: local identity {value!r} would publish")
                break
    return findings


def scan_document(path: str) -> list[str]:
    """Host paths inside a document's bytes.

    A PDF is not text, so the text rules never see it — and a printed page
    carries its links: Chrome turns a relative ``file:`` href into an absolute
    ``/Launch`` action naming the builder's home. That is how a shipped guide
    kept the maintainer's path after every Markdown copy was sanitised.
    """

    if not path.lower().endswith(".pdf"):
        return []
    try:
        raw = (ROOT / path).read_bytes()
    except OSError:
        return []
    text = raw.decode("latin-1", "ignore")
    findings: list[str] = []
    for label, pattern in (("developer home path", _HOME),
                           ("developer media path", _MEDIA)):
        for match in pattern.finditer(text):
            account = match.group(1)
            if account.lower() in PLACEHOLDER_USERS:
                continue
            if account[:1] in "$<%{" or len(account) < 2:
                continue
            findings.append(f"{path}: {label} {account!r} inside the document")
            break
    return findings


def scan() -> tuple[list[str], int]:
    identity = operator_identity()
    findings: list[str] = []
    files = tracked_files()
    for path in files:
        findings.extend(scan_path(path))
        findings.extend(scan_content(path, identity))
        findings.extend(scan_document(path))
    return findings, len(files)


HOOK = """#!/bin/sh
# Installed by scripts/check_tracked_data.py --install. The gate sits beside the
# checkout, not at the repository root, so resolve it from this hook's location.
exec python3 "$(cd "$(dirname "$0")/.." && pwd)/scripts/check_tracked_data.py" \\
    --staged-only
"""


def install_hook() -> int:
    """Write .githooks/pre-commit and point git at it.

    ``core.hooksPath`` is resolved from the repository root, not from this
    script's directory: the checkout is ``<repo>/development/code``, so the
    settings must name that relative path or the hook never runs.
    """

    top = _git("rev-parse", "--show-toplevel").stdout.strip()
    if not top:
        print("check_tracked_data: not inside a git worktree", file=sys.stderr)
        return 2
    hooks = ROOT / ".githooks"
    hooks.mkdir(exist_ok=True)
    target = hooks / "pre-commit"
    target.write_text(HOOK, encoding="utf-8")
    target.chmod(0o755)
    relative = hooks.relative_to(Path(top))
    done = _git("config", "core.hooksPath", str(relative))
    if done.returncode != 0:
        print(f"check_tracked_data: cannot set core.hooksPath: {done.stderr.strip()}",
              file=sys.stderr)
        return 2
    print(f"check_tracked_data: hook installed at {target.relative_to(Path(top))} "
          f"(core.hooksPath={relative})")
    return main([])


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true",
                        help="write .githooks/pre-commit and point git at it")
    parser.add_argument("--staged-only", action="store_true",
                        help="check the staged file list (used by the hook)")
    parser.add_argument("--quiet", action="store_true",
                        help="print nothing when clean")
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.install:
        return install_hook()

    if args.staged_only:
        done = _git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
        staged = [_from_root(n) for n in done.stdout.split("\0") if n]
        identity = operator_identity()
        findings: list[str] = []
        for path in staged:
            findings.extend(scan_path(path))
            findings.extend(scan_content(path, identity))
            findings.extend(scan_document(path))
        findings.extend(scan_gitlinks())
        scanned = len(staged)
        scope = "staged"
    else:
        findings, scanned = scan()
        findings.extend(scan_gitlinks())
        scope = "tracked"

    for finding in findings:
        print(finding)
    if findings:
        print(
            f"check_tracked_data: FAILED - {len(findings)} finding(s) in "
            f"{scanned} {scope} file(s). Move operator data to "
            f"development/code/local/ (gitignored), or sanitise the identity. "
            f"A published repository cannot take it back.",
            file=sys.stderr)
        return 1
    if not args.quiet:
        print(f"check_tracked_data: clean - {scanned} {scope} file(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
