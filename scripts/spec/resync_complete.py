#!/usr/bin/env python3
"""Re-sync every complete copy the console gate knows about.

The gate in `tests/test_part341_console_density.py` maps each carried file to the
heading that owns its copy. Updating a file therefore means editing a fence in the
specification by hand, and doing that by hand is how a copy drifts: the heading is
found by eye, the fence boundaries are counted by eye, and a four-backtick wrapper
around a markdown document has different boundaries than a three-backtick code
block.

This script reads the same table the gate reads, so there is one list of what is
carried and no second copy of it to disagree with. It is idempotent: running it
twice changes nothing the second time.

    python3 scripts/spec/resync_complete.py            # rewrite drifted copies
    python3 scripts/spec/resync_complete.py --check    # report, change nothing
"""
from __future__ import annotations

import argparse
import ast
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from repo_paths import repo_root

ROOT = repo_root()
# The specification lives in design/specs/ since PART 341; the stale design/spec path
# made this tool unusable exactly when it was needed.
#: Keys owned by the four-root checkout rather than the application tree.
#: Mirrors the gate's _CHECKOUT_KEYS / audit_complete_copies.py so a split
#: README.md (workspace architect README vs development/code public README)
#: resolves to the same file in every tool.
CHECKOUT_NAMES = (
    "design/", "releases/", "ci/", ".github/", "production/", "README.md",
    "VERSION", "agents.yaml", "agents.example.yaml", "install.sh",
    ".pre-commit-hooks.yaml", ".gitignore",
)
CHECKOUT_PREFIXES = tuple(n for n in CHECKOUT_NAMES if n.endswith("/"))


def _source_path(path: Path) -> Path:
    """A carried file as it lives now (root or development/code)."""
    try:
        relative = Path(path).relative_to(ROOT)
    except ValueError:
        return Path(path)
    name = relative.as_posix()
    if name in CHECKOUT_NAMES or name.startswith(CHECKOUT_PREFIXES):
        return Path(path)
    candidate = ROOT / "development" / "code" / relative
    return candidate if candidate.exists() else Path(path)


SPEC = ROOT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
GATE = _source_path(ROOT / "tests/test_part341_console_density.py")


def load_complete() -> dict:
    """The gate's own table: file -> (heading, language).

    Read with `ast`, not by importing the test module: the table is a literal and
    importing it would drag pytest into a tool that has no other dependency.
    """
    tree = ast.parse(GATE.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "COMPLETE" for t in node.targets):
            table = ast.literal_eval(node.value)
            assert isinstance(table, dict)
            return table
    raise SystemExit("COMPLETE not found in %s" % GATE)


def fence_span(lines: list[str], heading: str, lang: str) -> tuple[int, int, str]:
    """(opener, closer, marker) for the fence the heading owns, or raise."""
    try:
        start = next(n for n, line in enumerate(lines) if line.startswith(heading))
    except StopIteration:
        raise SystemExit("heading not found: %s" % heading)
    opener: int | None = None
    marker = "```"
    for n in range(start, min(start + 40, len(lines))):
        if n > start and lines[n].startswith("## "):
            break
        if lines[n].startswith("````" + lang):
            opener, marker = n, "````"
            break
        if lines[n].startswith("```" + lang):
            opener, marker = n, "```"
            break
    if opener is None:
        raise SystemExit("no fence for %s under %s" % (lang, heading))
    for n in range(opener + 1, len(lines)):
        if lines[n].startswith(marker):
            return opener, n, marker
    raise SystemExit("fence opened at line %d never closes" % (opener + 1))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="report drift and exit 1 instead of rewriting")
    args = parser.parse_args()

    complete = load_complete()
    text = SPEC.read_text(encoding="utf-8")
    lines = text.split("\n")
    changed, same = [], []

    # Bottom-up so an earlier replacement cannot shift a later heading.
    spans = []
    for rel, (heading, lang) in complete.items():
        target = _source_path(ROOT / rel)
        if not target.is_file():
            print("skip (not in the tree): %s" % rel)
            continue
        opener, closer, marker = fence_span(lines, heading, lang)
        spans.append((opener, closer, marker, rel, heading))

    for opener, closer, marker, rel, heading in sorted(spans, reverse=True):
        body = _source_path(ROOT / rel).read_text(encoding="utf-8").rstrip("\n").split("\n")
        if lines[opener + 1:closer] == body:
            same.append(rel)
            continue
        if args.check:
            changed.append(rel)
            continue
        lines[opener + 1:closer] = body
        changed.append(rel)

    if changed and not args.check:
        SPEC.write_text("\n".join(lines), encoding="utf-8")

    print("carried files: %d   identical: %d   %s: %d"
          % (len(same) + len(changed), len(same),
             "drifted" if args.check else "rewritten", len(changed)))
    for rel in changed:
        print("  %s %s" % ("DRIFT" if args.check else "RESYNC", rel))
    return 1 if (args.check and changed) else 0


if __name__ == "__main__":
    raise SystemExit(main())
