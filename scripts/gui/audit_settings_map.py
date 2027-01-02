#!/usr/bin/env python3
"""Settings-partition gate (PART 323 §323.8).

`gui/frontend/settings-map.js` claims to classify every configuration key into
one of five sections and one of two tiers. This gate checks the claim against
the configuration file itself, so the next key added to `adverge/config.json`
cannot silently land in no section at all and the next "just one more toggle"
cannot push a section past six everyday rows.

It runs `settings-map.js` through Node rather than re-implementing the prefix
matching in Python: one implementation, and the one that ships is the one the
page uses.

Usage
    python3 scripts/gui/audit_settings_map.py [config.json] [--json]

Exit 1 on any problem, so it works as a commit gate and as a numbered step in
the conformance run.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def _repo_root(fallback_depth: int):
    """The checkout root (markers), or the installed app root as a fallback."""
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]

ROOT = _repo_root(2)
MAP = ROOT / "development" / "code" / "gui" / "frontend" / "settings-map.js"
NODE_CHECK = """
const path = process.argv[1];
const keys = JSON.parse(process.argv[2]);
const map = require(path);
const verdict = map.validate(keys);
process.stdout.write(JSON.stringify({
  ok: verdict.ok,
  problems: verdict.problems,
  summary: map.summary(keys),
  rows: keys.map(function (key) {
    const entry = map.entryFor(key);
    return entry ? { key: key, section: entry.section, tier: entry.tier,
                     label: entry.label, hint: entry.hint } : { key: key, entry: null };
  })
}));
"""


def leaf_keys(value, prefix: str = "") -> list[str]:
    out: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            out.extend(leaf_keys(child, prefix + "." + key if prefix else key))
    else:
        out.append(prefix)
    return out


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("config", nargs="?", default=str(ROOT / "development" / "code" / "adverge" / "config.json"))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    config_path = Path(args.config)
    if not config_path.exists():
        print("cannot read %s" % config_path, file=sys.stderr)
        return 1
    keys = leaf_keys(json.loads(config_path.read_text(encoding="utf-8")))
    if not keys:
        print("no leaf keys in %s" % config_path, file=sys.stderr)
        return 1
    if not MAP.exists():
        print("missing %s" % MAP, file=sys.stderr)
        return 1

    proc = subprocess.run(
        ["node", "-e", NODE_CHECK, str(MAP), json.dumps(keys)],
        capture_output=True, text=True, cwd=str(ROOT),
    )
    if proc.returncode != 0:
        print(proc.stderr.strip() or "node failed", file=sys.stderr)
        return 1
    data = json.loads(proc.stdout)

    problems = list(data["problems"])
    # A row whose hint is shorter than a phrase is a label, not an explanation.
    for row in data["rows"]:
        if not row.get("entry"):
            continue
        if len(row["hint"] or "") < 20:
            problems.append("hint too short: " + row["key"])
        if len(row["label"] or "") > 40:
            problems.append("label too long: " + row["key"])

    payload = {
        "keys": len(keys),
        "sections": data["summary"],
        "problems": problems,
        "ok": not problems,
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print("%d key(s) across %d section(s), %d problem(s)"
              % (len(keys), len(data["summary"]), len(problems)))
        for section, counts in data["summary"].items():
            print("  %-13s %d everyday · %d advanced"
                  % (section, counts["primary"], counts["advanced"]))
        for problem in problems:
            print("  FAIL " + problem)
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
