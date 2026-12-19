#!/usr/bin/env python3
# adverge/architecture/runtime_callgraph.py — v9.2 PART 281
# Diagnostic: log intra-process call edges between declared packages.
# Invariants: INV-4878 (diagnostic exists), INV-4879 (never gates)

import sys
import threading
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Set, Tuple

_EDGES: Set[Tuple[str, str]] = set()
_LOCK = threading.Lock()
_LOG_PATH: Optional[Path] = None
_ENABLED = False


def enable(log_path: Path) -> None:
    global _LOG_PATH, _ENABLED
    _LOG_PATH = log_path
    _ENABLED = True


def disable() -> None:
    global _ENABLED
    _ENABLED = False


def _caller_module() -> str:
    import inspect
    frame = inspect.currentframe()
    if frame is None:
        return "unknown"
    try:
        f = frame.f_back
        if f is None or f.f_back is None:
            return "unknown"
        outer = f.f_back
        return outer.f_globals.get("__name__", "unknown")
    finally:
        del frame


def record_target(target_module: str) -> None:
    if not _ENABLED:
        return
    caller = _caller_module()
    with _LOCK:
        _EDGES.add((caller, target_module))


def flush() -> None:
    if not _ENABLED or _LOG_PATH is None:
        return
    import json
    import time
    try:
        _LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with _LOG_PATH.open("a", encoding="utf-8") as fh:
            with _LOCK:
                for src, tgt in sorted(_EDGES):
                    fh.write(json.dumps({
                        "timestamp": time.time(),
                        "source_module": src,
                        "target_module": tgt,
                    }, sort_keys=True) + "\n")
                _EDGES.clear()
    except Exception:
        pass
