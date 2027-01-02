#!/usr/bin/env python3
"""Purge audit — delegates to `scripts/harness_purge_audit.py`.

The original body read `design/spec/adverge_research_creation_plan_v9.5-spec.md`,
a path that no longer exists, and searched for three literal names with a
`[REMOVED:…]` convention of its own. Both are gone: the closed set is
`adverge/integrity/harness_trust.py` and the scan is
`scripts/harness_purge_audit.py`. This entry point is kept so a stored command
still runs the real gate.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from harness_purge_audit import main as purge_main  # noqa: E402

if __name__ == "__main__":
    sys.exit(purge_main([]))
