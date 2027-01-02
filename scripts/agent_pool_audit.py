"""Agent-pool audit (PART 270 W12) — delegates to the repo-wide audit.

Absolute path:
    /opt/peerforge

This script used to scan `design/spec/adverge_research_creation_plan_v9.2-spec.md`,
a path that has not existed for several releases, with a private copy of a
three-name list. It therefore either crashed or passed by scanning nothing.
PART 413 replaces the body with a call to `scripts/harness_purge_audit.py`, which
reads the live tree, the live specification and the policy module.

The entry point is kept so an old invocation still runs something real.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_purge_audit import main as purge_main  # noqa: E402


def main() -> int:
    return purge_main([])


if __name__ == "__main__":
    sys.exit(main())
