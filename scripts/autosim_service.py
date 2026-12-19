#!/usr/bin/env python3
"""Run the warm AutoSim loopback broker.

    python3 scripts/autosim_service.py --port 8795

The token is written to ``~/.local/state/peerforge-autosim/token`` (0600).
See docs/AUTOSIM_SERVICE.md. The broker never starts a search on its own.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.autosim_service import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
