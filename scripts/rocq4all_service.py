#!/usr/bin/env python3
"""Launch the shared Rocq4All warm loopback checker service."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT, ROOT / "lib", Path("/opt/rocq4all/lib")):
    if (candidate / "adverge" / "rocq4all_service.py").is_file() or (candidate / "rocq4all_service.py").is_file():
        if str(candidate) not in sys.path:
            sys.path.insert(0, str(candidate))

try:
    from adverge.rocq4all_service import main  # noqa: E402
except ModuleNotFoundError:
    from rocq4all_service import main  # type: ignore # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
