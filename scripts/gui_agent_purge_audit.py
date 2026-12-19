"""GUI and diagram purge audit (PART 271 §271.3) — delegates to the repo-wide audit.

Absolute path:
    /opt/peerforge

The repo-wide audit already scans `gui/` and `assets/`, so this entry point is a
delegator. Keeping one implementation is the point: the previous revision had its
own list and its own file set, and the two audits disagreed the day a name was
added.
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
