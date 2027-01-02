#!/usr/bin/env python3
"""Move the operator's keys out of the checkout, once.

Four of the five products shipped live provider keys inside their packages because
the keys were stored *in the working tree*:

    peerforge-adverge-research/workspace/provider_state/credentials.json
    peerforge-adverge-coding/ledger/credentials.json
    job-search/.cache/provider_state/credentials.json
    supervisor-prep/data/provider_state/credentials.json
    exam-prep/study-prep/server/.env

This script moves each one to the shared config home and prints what moved. It is
deliberately conservative:

*   it never overwrites an existing destination file — a second run is a no-op;
*   it moves, not copies, so the checkout stops holding the key;
*   it leaves a marker (``.relocated``) recording where it went, so a later reader
    of the old path is told where to look instead of silently finding nothing;
*   it chmods 0600 on the destination and 0700 on the directory;
*   ``--dry-run`` prints the plan and touches nothing.

The format is unchanged: the provider seam keeps its ``credentials.json`` shape, and
an env-style file keeps ``NAME=value`` lines, one per line — the names the engine
already exports into a harness.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path


def _repo_root(fallback_depth: int):
    """The checkout root (markers), or the installed app root as a fallback."""
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from adverge.security import secrets_store  # noqa: E402

HOME = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "peerforge"
STATE = HOME / "state"

#: (source, destination) — every place a key was found in a checkout.
SOURCES = (
    ("peerforge-adverge-research/workspace/provider_state", STATE / "peerforge-adverge-research"),
    ("peerforge-adverge-coding/ledger", STATE / "peerforge-adverge-coding"),
    ("job-search/.cache/provider_state", STATE / "job-search"),
    ("supervisor-prep/data/provider_state", STATE / "supervisor-prep"),
    ("exam-prep/study-prep/.cache/provider_state", STATE / "study-prep"),
)

#: env-style files, which move to the secrets file rather than the state dir.
ENV_SOURCES = (
    ("peerforge-adverge-research/.env", HOME / "env" / "peerforge-adverge-research.env"),
    ("peerforge-adverge-coding/.env", HOME / "env" / "peerforge-adverge-coding.env"),
    ("job-search/.env", HOME / "env" / "job-search.env"),
    ("supervisor-prep/.env", HOME / "env" / "supervisor-prep.env"),
    ("exam-prep/study-prep/.env", HOME / "env" / "study-prep.env"),
    ("exam-prep/study-prep/server/.env", HOME / "env" / "study-prep.env"),
)


def _chmod(path: Path, mode: int) -> None:
    try:
        path.chmod(mode)
    except OSError:
        pass


def relocate(source: Path, destination: Path, dry_run: bool) -> str:
    if not source.exists():
        return "absent   %s" % source
    if destination.exists():
        return "kept     %s (destination exists)" % destination
    if dry_run:
        return "would    %s -> %s" % (source, destination)
    secrets_store.ensure_dir(destination.parent, 0o700)
    shutil.move(str(source), str(destination))
    _chmod(destination, 0o600)
    marker = source.with_name(source.name + ".relocated")
    try:
        marker.write_text(
            "moved to %s by scripts/relocate_secrets.py\n" % destination,
            encoding="utf-8")
    except OSError:
        pass
    return "moved    %s -> %s" % (source, destination)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path,
                        default=_repo_root(2),
                        help="the directory that holds the checkouts")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    lines = []
    for rel, dest in SOURCES:
        place = args.workspace / rel
        if place.is_file():                       # a state dir, not a directory
            lines.append(relocate(place, dest / place.name, args.dry_run))
        elif place.is_dir():
            for name in ("credentials.json", "provider_records.json",
                         "harness_mappings.json"):
                source = place / name
                if source.exists():
                    lines.append(relocate(source, dest / name, args.dry_run))
    for rel, dest in ENV_SOURCES:
        source = args.workspace / rel
        if source.is_file():
            lines.append(relocate(source, dest, args.dry_run))

    if not lines:
        lines.append("nothing to move: no key file was found in a checkout")
    print("\n".join(lines))
    print("\ndestination: %s" % STATE)
    print("secrets file: %s" % (HOME / "secrets.env"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
