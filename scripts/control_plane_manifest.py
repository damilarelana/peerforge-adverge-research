#!/usr/bin/env python3
"""Write or check the control-plane manifest (PART 416).

Absolute path:
    /opt/peerforge

The manifest is the list of files that decide what *trusted* means in this
repository — the policy module, the run engine, the prompt builders, the process
guard, the registry and the tests that pin their contract. A harness runs as the
same user as the runner, so it can edit any of them. A run compares each file
with the digest the manifest records, and the manifest itself with its copy at
`HEAD`; the two comparisons together are what make an edited gate refuse the
next dispatch instead of judging it.

Usage:
    python3 scripts/control_plane_manifest.py --write    # after a deliberate edit
    python3 scripts/control_plane_manifest.py --check    # exit 0 when intact
    python3 scripts/control_plane_manifest.py            # report only

`--write` is a deliberate act: it must be run *after* the change is committed,
because the manifest is anchored to `HEAD`. Writing before committing produces a
manifest that the next run reports as `differ from HEAD`, which is exactly the
refusal this file exists to make.

Stdlib only; no network.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path


def _repo_root(fallback_depth: int):
    """The checkout root (markers), or the installed app root as a fallback."""
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]
from typing import Any, Dict, List

ROOT = _repo_root(1)
_APP_ROOT = next((parent for parent in Path(__file__).resolve().parents
                   if (parent / "adverge").is_dir()), Path(__file__).resolve().parent.parent)
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

PART = "416"
GENERATED_BY = "scripts/control_plane_manifest.py"


def _policy():
    from adverge.integrity import harness_trust
    return harness_trust


def build() -> Dict[str, Any]:
    """The manifest payload, refusing to seal a file that cannot be read."""
    ht = _policy()
    files = ht.control_plane_snapshot(ROOT)
    unreadable = sorted(rel for rel, digest in files.items() if not digest)
    if unreadable:
        raise SystemExit("FAIL: cannot read %s; refusing to write a manifest that "
                         "seals nothing for them" % ", ".join(unreadable))
    return {"part": PART, "generated_by": GENERATED_BY, "files": files}


def write() -> int:
    payload = build()
    target = ROOT / "development" / "code" / "adverge" / "integrity" / "control_plane.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=".control-plane-")
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, target)
    # `mkstemp` creates 0600; the manifest is a shipped, readable file.
    os.chmod(target, 0o644)
    print("PASS: sealed %d trust file(s) in %s"
          % (len(payload["files"]), target.relative_to(ROOT)))
    return 0


def check() -> Dict[str, Any]:
    ht = _policy()
    return ht.verify_control_plane(ROOT)


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Write or check the control-plane manifest (PART 416).")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--write", action="store_true",
                       help="seal the current trust files (run after committing)")
    group.add_argument("--check", action="store_true",
                       help="exit non-zero when a trust file differs from the manifest")
    parser.add_argument("--json", action="store_true", help="machine-readable report")
    args = parser.parse_args(argv)

    if args.write:
        return write()

    report = check()
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print("%s: %d file(s) checked, anchor %s"
              % ("PASS" if report.get("ok") else "FAIL",
                 int(report.get("checked") or 0), report.get("anchor")))
        print("  %s" % report.get("reason"))
        for row in report.get("changed") or []:
            print("  changed  %s  manifest %s  disk %s"
                  % (row.get("path"), row.get("expected"), row.get("actual")))
        for rel in report.get("missing") or []:
            print("  missing  %s" % rel)
        for rel in report.get("uncovered") or []:
            print("  uncovered  %s" % rel)
    if args.check:
        return 0 if report.get("ok") else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
