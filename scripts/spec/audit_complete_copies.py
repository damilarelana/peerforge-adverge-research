#!/usr/bin/env python3
"""Document-wide: does every "complete" fence match the file it names?

Walks every heading in the specification that claims a complete copy — the
stylesheets, the modules, the harnesses, the "**File:**" blocks — takes the
first fence under it and compares it with the file on disk. Four verdicts:
identical, DRIFTED, file missing, no file named.

Run: python3 scripts/spec/audit_complete_copies.py [--quiet] [--strict]
Exit 1 when anything has drifted or a named file is absent, unless the absence is
recorded in `design/specs/audits/declared_not_built.json`. `--strict` also fails on
a declared absence, for a release gate that wants zero known gaps.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from repo_paths import app_root, repo_root

REPO = repo_root()
SPEC = REPO / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
REGISTER = REPO / "design/specs/audits/declared_not_built.json"

#: First components owned by the four-root checkout rather than the app tree.
CHECKOUT_NAMES = ("design/", "releases/", "ci/", ".github/", "production/", "README.md",
                  "VERSION", "agents.yaml", "agents.example.yaml", "install.sh",
                  ".pre-commit-hooks.yaml", ".gitignore")


def declared_not_built() -> set[str]:
    """Paths the document carries but the tree deliberately has not built."""
    if not REGISTER.is_file():
        return set()
    data = json.loads(REGISTER.read_text(encoding="utf-8"))
    return {row["path"] for row in data.get("declared_not_built", [])}


def resolve(name: str) -> Path:
    """A heading's path, mapped to where the file actually lives.

    Headings from Parts 316-358 name ``design/spec/…``; the tree was renamed to
    ``design/specs/`` without rewriting those historical headings (PART 361
    §361.3). The audit reports the name the document uses and reads the file at
    its current location, so a moved directory is not reported as a missing
    file and a genuine drift is still a drift.
    """
    name = name.replace("design/spec/", "design/specs/", 1)
    # Headings name files in both trees: design/ is checkout-level, everything
    # else (adverge/, gui/, docs/, scripts/, tests/, README.md's siblings) is
    # application-level. Resolve by which root owns the first component.
    base = REPO if name.startswith(CHECKOUT_NAMES) else app_root()
    return base / name

# "Complete <anything> module|stylesheet|page" is the document's own phrase for a
# file carried whole, with the qualifier in the middle: "Complete navigation
# module", "Complete stylesheet", "Complete page". The first version of this
# regex required the words to be adjacent, which is why nav.js was carried,
# drifted, and never reported.
HEADING = re.compile(
    r"^#{2,4} .*(Complete(?: [A-Za-z0-9_/`.-]+){0,4} (?:module|modules|stylesheet|page|document)\b|"
    r"complete copy|full source|full implementation|"
    r"The shell, complete|The checks, complete|harness, complete|gate, complete|"
    r"\*\*File:\*\*)", re.I)
PATH_RE = re.compile(r"`([A-Za-z0-9_./-]+\.(?:py|js|css|ts|tsx|json|md|sh|html|rs))`")


def fence_after(lines, index):
    """The first fenced block at or after `index`, as (lang, body, first_line).

    A code file is carried inside ```<lang>; a document is carried inside
    ````markdown because it contains fenced blocks of its own. The closer must be
    as long as the opener, or a document's first inner fence would end it.
    """
    j = index
    while j < len(lines) and not lines[j].startswith("```"):
        j += 1
    if j >= len(lines):
        return None
    ticks = len(lines[j]) - len(lines[j].lstrip("`"))
    marker = "`" * ticks
    lang = lines[j][ticks:].strip()
    k = j + 1
    while k < len(lines) and not lines[k].startswith(marker):
        k += 1
    return lang, lines[j + 1:k], j + 1


def scan():
    """Every claim, as (line number, heading, names, verdict, body lines)."""
    declared = declared_not_built()
    lines = SPEC.read_text(encoding="utf-8").split("\n")
    rows = []
    for i, line in enumerate(lines):
        if not HEADING.match(line):
            continue
        names = PATH_RE.findall(line)
        if not names:
            for extra in lines[i + 1:i + 4]:
                names = PATH_RE.findall(extra)
                if names:
                    break
        got = fence_after(lines, i)
        if got is None:
            rows.append((i + 1, line, names, "no fence", 0))
            continue
        _, body, _ = got
        body_text = "\n".join(body).rstrip("\n")
        if not names:
            rows.append((i + 1, line, [], "no file named", len(body)))
            continue
        for name in names:
            path = resolve(name)
            if not path.exists():
                if name in declared:
                    rows.append((i + 1, line, [name], "declared-not-built", len(body)))
                else:
                    rows.append((i + 1, line, [name], "file missing", len(body)))
                continue
            disk = path.read_text(encoding="utf-8").rstrip("\n")
            rows.append((i + 1, line, [name],
                         "identical" if disk == body_text else "DRIFTED", len(body)))
    return rows


def counts(rows) -> dict:
    out: dict = {}
    for _, _, _, verdict, _ in rows:
        out[verdict] = out.get(verdict, 0) + 1
    return out


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    rows = scan()
    tally = counts(rows)
    print("headings claiming a complete copy: %d" % len(rows))
    for verdict, n in sorted(tally.items()):
        print("  %-14s %d" % (verdict, n))
    print()
    if "--quiet" not in argv:
        for line_no, heading, names, verdict, _ in rows:
            if verdict == "identical":
                continue
            print("L%-7d %-11s %-46s %s"
                  % (line_no, verdict, ",".join(names) or "-", heading[:80]))
    bad = tally.get("DRIFTED", 0) + tally.get("file missing", 0)
    if "--strict" in argv:
        bad += tally.get("declared-not-built", 0)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
