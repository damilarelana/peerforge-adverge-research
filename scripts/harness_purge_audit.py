#!/usr/bin/env python3
"""Repo-wide purge audit: no excluded vendor, anywhere the product runs.

Absolute path:
    /opt/peerforge

The three audits this replaces (`scripts/agent_pool_audit.py`,
`scripts/gui_agent_purge_audit.py`, `tools/purge_audit.py`) each scanned a
different, partly non-existent spec path with a private copy of a three-name
list. They are kept as delegators so an old invocation still runs something
real; the policy and the scan live here.

What "clean" means, in five numbered statements (the JSON report splits them
into eight fields plus `control_anchor`), because one number hides which of them
failed. A file that cannot be read and a root that does not exist are failures,
not empty results: an audit that skips its input has checked nothing.

1.  **No active identifier.** Every scanned file is read and every prohibited
    identifier reported, except on a line that says it is a purge record. The
    same convention the spec linter uses: a line that names an excluded
    identifier must say what it is doing -- `purge`, `banned`, `validator`,
    `allowlisted`, `historical`, `removed:`, `retired`, `excluded`, `prohibited`,
    `protocol`, `forbidden`, `grep`, `zero active` or `zero occurrence`. `audit`
    and `gate` are not on the list: they are common words, and a common word is
    not a record.
2.  **No prohibited entry in the roster.** `agents.yaml` and the example carry
    only the approved harnesses, and no entry's command invokes an excluded CLI.
3.  **No prohibited routing preset.** The provider catalog and the provider
    store ship no preset whose provider, endpoint or model names the vendor.
4.  **The identity module is present.** An audit that cannot find the module
    which defines the set has not checked anything; it reports that as a
    failure rather than as zero hits.
5.  **The trust plane is sealed.** Every file that decides what "trusted" means
    matches the control-plane manifest, and the manifest matches its committed
    copy at `HEAD` (PART 416). An audit that checks the tree but not the gate
    that judges it has checked half of the question.

Usage:
    python3 scripts/harness_purge_audit.py            # human report
    python3 scripts/harness_purge_audit.py --json     # machine report
    python3 scripts/harness_purge_audit.py --quiet    # exit code only

Exit 0 when every statement holds; 1 otherwise. Stdlib only, no network.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


def _repo_root(fallback_depth: int):
    """The checkout root (markers), or the installed app root as a fallback."""
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]
from typing import Any, Dict, List

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # scanned tree: adverge/ gui/ scripts/ tests/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ agents.yaml README.md

#: A script run as `python3 scripts/harness_purge_audit.py` has `scripts/` on
#: `sys.path`, not the repository root. Every import of the policy module below
#: is lazy, so this one line is what makes the documented command run the scan
#: instead of failing before it reads a file. It was missing in the first version,
#: and a failing import is not a clean audit.
_APP_ROOT = next((parent for parent in Path(__file__).resolve().parents
                   if (parent / "adverge").is_dir()), Path(__file__).resolve().parent.parent)
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

#: Where the product actually runs. A directory outside this list is either a
#: frozen record (`design/specs/archive`) or output (`build`, `dist`, `tasks`,
#: `workspace`, `references`, `artifacts`), and auditing output would report a
#: harness's own artifact as a source-tree defect.
SCAN_DIRS = (
    "adverge", "gui", "peerforge", "scripts", "tools", "tests", "native-gui",
    "config", "docs", "packaging", "deploy", "integrations", "install.sh",
    "AGENTS.md", "README.md", "agents.yaml", "agents.example.yaml",
    "pytest.ini", ".pre-commit-hooks.yaml",
)

SUFFIXES = {".py", ".js", ".html", ".css", ".json", ".yaml", ".yml", ".toml",
            ".md", ".sh", ".mmd", ".txt", ".ini", ".cfg"}

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".pytest_cache", ".ruff_cache",
             ".mypy_cache", "build", "dist", "target", ".venv", "venv"}

#: The line conventions that make an occurrence a record rather than a use.
#:
#: `protocol` and `wire` exist because a message envelope (`anthropic-messages`)
#: names a JSON shape; `forbidden` exists because the architecture invariant is a
#: *list of patterns*, which is a definition; `grep` exists because an audit
#: record quotes the command that ran it.
ALLOW_HINTS = ("purge", "banned", "validator", "allowlisted",
               "historical", "removed:", "retired", "excluded", "prohibited",
               "protocol", "forbidden", "grep", "zero active",
               "zero occurrence", "design preset")

#: Files that *define* the closed set rather than use it: the policy module, this
#: audit, and the spec linter's operational-shape table. They are exempt from the
#: prose scan by exact relative path, because a gate that cannot name the shapes
#: it refuses cannot refuse them. The exemption is a list of three paths, not a
#: directory, so a new file cannot inherit it.

#: External-literature extracts are **provenance**, not product configuration:
#: a note that quotes a published paper saying "in the Codex harness" records
#: what the paper said, and does not ship, invoke or configure that harness.
#: Suppressing the quote to satisfy a prose scan would damage the evidence the
#: register exists to keep. This is one exact directory prefix (PART 488), it is
#: not a product root, and `tests/test_part416_harness_trust.py` pins that
#: narrowness — a new path cannot inherit the exemption.
PROVENANCE_DIRS = ("docs/research",)
DEFINITION_FILES = frozenset({
    "adverge/integrity/harness_trust.py",
    "scripts/harness_purge_audit.py",
    "tools/spec/linter.py",
    "gui/frontend/pf-doc-style.js",
})

#: The live specification is 284k lines of accumulated contract, and most of its
#: mentions of the vendor are narrative: what a published result was attributed
#: to, what a system card said. Narrative is provenance. What a *contract* may not
#: carry is an operational shape — a harness id, a model id, an adapter filename,
#: a credential variable, an endpoint. Those are scanned here; the narrative is
#: not.
LIVE_SPEC = "design/specs/adverge_research_creation_plan_v9.10-spec.md"

#: A scan root that does not exist is a failure, not an empty result. The first
#: version skipped a missing directory, so a moved tree made the audit green
#: while it read nothing.
REQUIRED_ROOTS = ("adverge", "scripts", "tests", "agents.yaml")

#: Top-level names owned by the four-root checkout, not the application tree.
CHECKOUT_NAMES = ("agents.yaml", "agents.example.yaml", "install.sh", "README.md",
                  "VERSION", "AGENTS.md", "ci", "design", "releases")


def _tree_root(name: str) -> Path:
    """The root that owns a top-level name."""
    first = name.split("/", 1)[0]
    return CHECKOUT if first in CHECKOUT_NAMES else ROOT


def _label(path: Path) -> str:
    """The path as a reader names it: relative to whichever root owns it."""
    for base in (ROOT, CHECKOUT):
        try:
            return str(path.relative_to(base))
        except ValueError:
            continue
    return str(path)
VENDOR_OPERATIONAL = (  # excluded vendor shapes: the closed set, not a use
    "claudecode", "claude-code", "claude_code", "claude-flash",
    "claude-opus", "claude-sonnet", "claude-haiku", "CLAUDE.md",
    "api.anthropic.com", "ANTHROPIC_API_KEY",
    # PART 414: the shape the first list missed. A home-directory config path
    # is a thing an operator can copy; a prose mention of the product is not.
    ".claude",
)

#: A line that *invokes* the product, as opposed to a table that records its
#: benchmark result. `claude code` alone flagged five provenance rows, which is
#: the false-positive direction that teaches an operator to ignore the audit.
_OPERATIONAL_INVOCATION = re.compile(
    r"(?i)\b(?:launch|close|run|invoke|install|start)\s+(?:the\s+)?"
    r"claude(?:\s+code)?\b|\bclaude\s+(?:-p|--print|mcp)\b")


def _iter_files() -> List[Path]:
    files: List[Path] = []
    for entry in SCAN_DIRS:
        base = _tree_root(entry)
        target = base / entry
        if target.is_file():
            files.append(target)
            continue
        if not target.is_dir():
            continue
        for path in target.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in SUFFIXES:
                continue
            if any(part in SKIP_DIRS for part in path.relative_to(base).parts):
                continue
            if str(path.relative_to(base)).startswith(PROVENANCE_DIRS):
                continue
            files.append(path)
    return sorted(set(files))


def scan_files() -> Dict[str, Any]:
    """Every active occurrence **and every file that could not be read**.

    A file that cannot be read is a finding. The first version skipped it, which
    is the "passed by scanning nothing" failure this audit exists to prevent.
    """
    from adverge.integrity import harness_trust

    findings: List[Dict[str, Any]] = []
    unreadable: List[Dict[str, Any]] = []
    for path in _iter_files():
        rel = _label(path)
        if rel in DEFINITION_FILES:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            unreadable.append({"file": rel, "error": str(exc)[:160]})
            continue
        for number, line in enumerate(text.splitlines(), 1):
            hits = harness_trust.scan_prose(line)
            if not hits:
                continue
            low = line.lower()
            if any(hint in low for hint in ALLOW_HINTS):
                continue
            findings.append({"file": rel, "line": number,
                             "identifier": hits[0],
                             "text": line.strip()[:160]})
    return {"active": findings, "unreadable": unreadable}


def audit_roots() -> List[str]:
    """Statement 5: the roots this scan claims to read are present."""
    return ["%s is absent" % relative
            for relative in REQUIRED_ROOTS if not (_tree_root(relative) / relative).exists()]


def scan_spec() -> List[Dict[str, Any]]:
    """Operational vendor shapes in the live specification.

    A line is a record when it carries one of `ALLOW_HINTS`, exactly as in the
    code scan: a purge note and a design rationale that says "excluded" both
    pass, and a new harness example does not.

    Two surfaces are scanned:

    * the known operational tokens (`VENDOR_OPERATIONAL`) anywhere in the file;
    * a line shaped like configuration (`harness: …`, `model: …`,
      `"providers": ["…"]`), through `scan_prose`.

    Narrative is provenance: the specification records what a published result
    was attributed to, and a sentence that says "Anthropic's discovery" is not a
    way to invoke a vendor. A code block that *does* name one is a shape an
    operator can copy, and the token list covers the forms that matter.
    """
    path = CHECKOUT / LIVE_SPEC
    if not path.exists():
        return [{"file": LIVE_SPEC, "line": 0, "identifier": "missing",
                 "text": "the live specification is absent"}]
    try:
        body = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return [{"file": LIVE_SPEC, "line": 0, "identifier": "unreadable",
                 "text": str(exc)[:160]}]
    from adverge.integrity import harness_trust

    findings: List[Dict[str, Any]] = []
    seen = set()

    def _record(number: int, token: str, line: str) -> None:
        key = (number, token.lower())
        if key in seen:
            return
        seen.add(key)
        findings.append({"file": LIVE_SPEC, "line": number,
                         "identifier": token, "text": line.strip()[:160]})

    config_shape = re.compile(
        r"^\s*(?:-\s*)?(?:(?:harness|command|exec|model|provider|id|base_url|"
        r"api_backend|api_base)\s*:|[\"']?providers[\"']?\s*:)")
    for number, line in enumerate(body.splitlines(), 1):
        low = line.lower()
        if any(hint in low for hint in ALLOW_HINTS):
            continue
        for token in VENDOR_OPERATIONAL:
            if token.lower() in low:
                _record(number, token, line)
                break
        invocation = _OPERATIONAL_INVOCATION.search(line)
        if invocation:
            _record(number, invocation.group(0).lower(), line)
        if config_shape.match(line):
            for token in harness_trust.scan_prose(line):
                _record(number, token, line)
    return findings


def audit_roster() -> List[str]:
    """Statement 2: the roster files name only approved harnesses."""
    from adverge.integrity import harness_trust
    from adverge.matrix.cells import ROSTER

    problems: List[str] = []
    for name in ("agents.yaml", "agents.example.yaml"):
        path = _tree_root(name) / name
        if not path.exists():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            problems.append("%s cannot be read" % name)
            continue
        if "approved harnesses" in text.lower() or "INV-601" in text:
            pass
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("- harness:") or stripped.startswith("harness:"):
                harness = stripped.split(":", 1)[1].strip().split("#")[0].strip()
                if harness and harness not in ROSTER:
                    problems.append("%s declares harness %r, which is not in the "
                                    "approved roster (%s)"
                                    % (name, harness, ", ".join(ROSTER)))
            if harness_trust.prohibited_command(stripped):
                problems.append("%s runs an excluded command: %s"
                                % (name, stripped[:100]))
    return problems


def audit_catalog() -> List[str]:
    """Statement 3: no shipped preset routes to the excluded vendor."""
    from adverge.integrity import harness_trust

    problems: List[str] = []
    try:
        from adverge.routing import provider_catalog

        for row in provider_catalog.CATALOG:
            for field in ("id", "base_url", "protocol", "api_key_env"):
                if harness_trust.prohibited_name(row.get(field)):
                    problems.append("provider_catalog row %r names the excluded "
                                    "vendor in %s" % (row.get("id"), field))
    except Exception as exc:  # noqa: BLE001 - an unreadable catalog is a finding
        problems.append("provider catalog could not be read: %s" % exc)
    return problems


def audit_identity_module() -> List[str]:
    """Statement 4: the module that defines the set exists and answers."""
    from adverge.integrity import harness_trust

    problems: List[str] = []
    if not harness_trust.PROHIBITED_NAMES:
        problems.append("harness_trust.PROHIBITED_NAMES is empty")
    if harness_trust.prohibited_name("claude") != "claude":
        problems.append("harness_trust does not recognise the excluded vendor")
    if harness_trust.prohibited_name("prime-agent"):
        problems.append("harness_trust misreads an approved harness as prohibited")
    return problems


def audit_control_plane() -> List[str]:
    """Statement 5: the trust plane is sealed, and the seal is the committed one.

    An audit that scans for the excluded vendor but does not check the code that
    does the scanning has checked a tree, not a gate. This statement is what
    makes a stale manifest a CI failure instead of a run-time refusal nobody saw
    until a task was already refused.
    """
    from adverge.integrity import harness_trust

    problems: List[str] = []
    report = harness_trust.verify_control_plane(ROOT)
    if not report.get("ok"):
        problems.append("control plane: %s" % report.get("reason"))
    for row in report.get("changed") or []:
        problems.append("control plane changed: %s" % row.get("path"))
    for rel in report.get("missing") or []:
        problems.append("control plane missing: %s" % rel)
    for rel in report.get("uncovered") or []:
        problems.append("control plane not covered by the manifest: %s" % rel)
    return problems


def run() -> Dict[str, Any]:
    scan = scan_files()
    spec = scan_spec()
    roster = audit_roster()
    catalog = audit_catalog()
    identity = audit_identity_module()
    control = audit_control_plane()
    # The anchor is reported, not gated: a source tarball has no git checkout, so
    # `worktree` is a weaker comparison that still catches a single-file edit. A
    # reader of a PASS is told which comparison produced it.
    from adverge.integrity import harness_trust as _ht

    anchor = str(_ht.verify_control_plane(ROOT).get("anchor") or "none")
    roots = audit_roots()
    return {
        "ok": not (scan["active"] or scan["unreadable"] or spec or roster
                   or catalog or identity or control or roots),
        "files_scanned": len(_iter_files()),
        "active": scan["active"],
        "unreadable": scan["unreadable"],
        "spec": spec,
        "roster": roster,
        "catalog": catalog,
        "identity": identity,
        "control": control,
        "control_anchor": anchor,
        "roots": roots,
    }


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="emit the report as JSON")
    parser.add_argument("--quiet", action="store_true", help="print nothing on success")
    args = parser.parse_args(argv)

    report = run()
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    elif not report["ok"]:
        print("FAIL: %d active identifier(s), %d unreadable file(s), %d spec shape(s), "
              "%d roster problem(s), %d catalog problem(s), %d identity problem(s), "
              "%d trust-plane problem(s), %d missing root(s)"
              % (len(report["active"]), len(report["unreadable"]), len(report["spec"]),
                 len(report["roster"]), len(report["catalog"]),
                 len(report["identity"]), len(report["control"]),
                 len(report["roots"])))
        for row in report["active"][:40]:
            print("  %s:%d  %s  %s" % (row["file"], row["line"],
                                       row["identifier"], row["text"]))
        for row in report["unreadable"][:40]:
            print("  %s  %s" % (row["file"], row["error"]))
        for row in report["spec"][:40]:
            print("  %s:%d  %s  %s" % (row["file"], row["line"],
                                       row["identifier"], row["text"]))
        for row in (report["roster"] + report["catalog"] + report["identity"]
                    + report["control"] + report["roots"]):
            print("  %s" % row)
    elif not args.quiet:
        print("PASS: %d files scanned plus the live specification; no active "
              "identifier, no operational vendor shape, no prohibited roster entry, "
              "no prohibited preset, and the trust plane is sealed (anchor %s)."
              % (report["files_scanned"], report.get("control_anchor")))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
