#!/usr/bin/env python3
"""Export the navigation contract from `nav.js` for the native shell (PART 318 §318.6).

The native shell must not re-declare the five destinations, the rail order or the
panel partition: two declarations of one information architecture drift, and the
drift is invisible until a user sees a link that leads nowhere. This exporter
reads the authoritative model out of `gui/frontend/nav.js` with Node and writes a
flat, tab-separated contract that a dependency-free Rust binary can parse.

Format (one record per line, `#` lines ignored):

    dest   <id>   <label>   <path>   <icon>
    rail   <destination>   <panel>
    panel  <panel>   <destination>
    feed   <panel>   <other>   in|out
    place  <panel>   standalone|nested|grouped   <parent-or-empty>

Usage:

    python3 scripts/gui/export_nav_contract.py            # write the contract
    python3 scripts/gui/export_nav_contract.py --check     # fail if it drifted
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


from adverge.paths import app_root

ROOT = app_root()  # the files these tools write live beside adverge/, not at the checkout
NAV = ROOT / "gui/frontend/nav.js"
CONTRACT = ROOT / "native-gui/nav_contract.tsv"
HEADER = ("# peerforge nav contract — generated from gui/frontend/nav.js by "
          "scripts/gui/export_nav_contract.py; do not edit by hand")

NODE_DUMP = (
    "const nav = require(process.argv[1]);"
    "process.stdout.write(JSON.stringify(nav.model()));"
)


def read_model() -> dict:
    proc = subprocess.run(["node", "-e", NODE_DUMP, str(NAV)],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit("node could not read nav.js: %s" % proc.stderr.strip()[:400])
    return json.loads(proc.stdout)


def render(model: dict) -> str:
    destinations = model.get("destinations") or []
    rail = model.get("railOrder") or {}
    mapping = model.get("panelToDestination") or {}
    lines = [HEADER]
    for destination in destinations:
        lines.append("dest\t%s\t%s\t%s\t%s" % (destination["id"], destination["label"],
                                              destination["path"], destination["icon"]))
    for destination in destinations:
        for panel in rail.get(destination["id"], []):
            lines.append("rail\t%s\t%s" % (destination["id"], panel))
    for panel in sorted(mapping):
        lines.append("panel\t%s\t%s" % (panel, mapping[panel]))
    # PART 358 §358.22: the integration graph travels with the information
    # architecture. A native window that could not name what a surface reads had
    # to say "the edges are declared somewhere else", which is a hole in the
    # answer, not a scope decision.
    feeds = model.get("feeds") or {}
    for panel in sorted(feeds):
        entry = feeds[panel] or {}
        for upstream in entry.get("in") or []:
            lines.append("feed\t%s\t%s\tin" % (panel, upstream))
        for downstream in entry.get("out") or []:
            lines.append("feed\t%s\t%s\tout" % (panel, downstream))
    placement = model.get("placement") or {}
    for panel in sorted(placement):
        entry = placement[panel] or {}
        lines.append("place\t%s\t%s\t%s" % (panel, entry.get("mode", "grouped"),
                                               entry.get("parent") or ""))
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true",
                        help="compare with the checked-in contract instead of writing")
    parser.add_argument("--out", default=str(CONTRACT))
    args = parser.parse_args(argv)

    text = render(read_model())
    target = Path(args.out)
    if args.check:
        if not target.exists():
            print("contract missing: %s" % target, file=sys.stderr)
            return 1
        current = target.read_text(encoding="utf-8")
        if current != text:
            print("contract drifted from nav.js; re-run the exporter", file=sys.stderr)
            return 1
        print(json.dumps({"ok": True, "path": str(target),
                          "lines": text.count("\n")}, indent=2))
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    print(json.dumps({"written": str(target), "lines": text.count("\n"),
                      "bytes": len(text.encode())}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
