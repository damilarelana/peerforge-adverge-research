#!/usr/bin/env python3
"""Run the warm SpecDeck loopback service.

    python3 scripts/specdeck_service.py --port 8797

The provision service installs the pinned runtime under ``/opt/specdeck`` and
the main service runs as the ``peerforge`` account with state under
``/var/lib/peerforge-specdeck``.  See docs/SPEC_DECK_SERVICE.md.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.specdeck_service import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
