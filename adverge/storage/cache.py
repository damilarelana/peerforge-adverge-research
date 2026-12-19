"""LRU reader cache with generation + direct-file tokens.

The token includes the committed pointer bytes and the compatibility mirror's
stat.  Any writer in another process that commits a generation or explicitly
replaces the direct file changes the token, so the next read in this process
reloads instead of serving stale data.  Returned JSON documents are deep-copied
so a caller cannot mutate another caller's cached value.
"""
from __future__ import annotations

import copy
import hashlib
import json
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any, Callable, Hashable, Optional, Tuple

from . import generations
from ..observability import typed_metrics as _metrics


def _token(task_dir: Path | str, name: str, kind: str) -> Tuple[Hashable, ...]:
    root = Path(task_dir)
    pointer_hash = ""
    pointer_path = generations.pointer_path(root, kind)
    try:
        pointer_hash = hashlib.sha256(pointer_path.read_bytes()).hexdigest()
    except OSError:
        pointer_hash = ""
    direct = root / name
    try:
        stat = direct.stat()
        direct_token = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
    except OSError:
        direct_token = (0, 0, 0)
    return (str(root.resolve()), kind, name, pointer_hash, direct_token)


class TaskCache:
    """Small thread-safe LRU keyed by task path, kind, name and change token."""

    def __init__(self, max_entries: int = 256) -> None:
        self.max_entries = max(1, int(max_entries))
        self._lock = threading.RLock()
        self._rows: "OrderedDict[Tuple[str, str, str], Tuple[Tuple[Hashable, ...], Any]]" = OrderedDict()

    def _get_cached(self, key: Tuple[str, str, str], token: Tuple[Hashable, ...]):
        with self._lock:
            entry = self._rows.get(key)
            if entry is None or entry[0] != token:
                if entry is not None:
                    self._rows.pop(key, None)
                return False, None
            self._rows.move_to_end(key)
            return True, entry[1]

    def _store(self, key: Tuple[str, str, str], token: Tuple[Hashable, ...], value: Any) -> None:
        with self._lock:
            self._rows[key] = (token, value)
            self._rows.move_to_end(key)
            while len(self._rows) > self.max_entries:
                self._rows.popitem(last=False)
            _metrics.gauge("storage.cache.entries", len(self._rows))

    def get_json(self, task_dir: Path | str, name: str, *,
                 kind: str = "report") -> Optional[Any]:
        key = (str(Path(task_dir).resolve()), kind, name)
        token = _token(task_dir, name, kind)
        hit, value = self._get_cached(key, token)
        if hit:
            _metrics.interval("storage.cache.hits", 1)
            return copy.deepcopy(value)
        _metrics.interval("storage.cache.misses", 1)
        try:
            value = json.loads(generations.read_text(task_dir, name, kind=kind))
        except (OSError, ValueError):
            return None
        self._store(key, token, value)
        return copy.deepcopy(value)

    def get_bytes(self, task_dir: Path | str, name: str, *,
                  kind: str = "report") -> Optional[bytes]:
        key = (str(Path(task_dir).resolve()), kind, name)
        token = _token(task_dir, name, kind)
        hit, value = self._get_cached(key, token)
        if hit:
            _metrics.interval("storage.cache.hits", 1)
            return bytes(value)
        _metrics.interval("storage.cache.misses", 1)
        try:
            value = generations.read_file(task_dir, name, kind=kind)
        except OSError:
            return None
        self._store(key, token, bytes(value))
        return bytes(value)

    def invalidate(self, task_dir: Optional[Path | str] = None,
                   kind: Optional[str] = None) -> int:
        with self._lock:
            if task_dir is None:
                count = len(self._rows)
                self._rows.clear()
            else:
                root = str(Path(task_dir).resolve())
                keys = [key for key in self._rows
                        if key[0] == root and (kind is None or key[1] == kind)]
                count = len(keys)
                for key in keys:
                    self._rows.pop(key, None)
            _metrics.gauge("storage.cache.entries", len(self._rows))
            return count

    def size(self) -> int:
        with self._lock:
            return len(self._rows)


_LOCK = threading.RLock()
_CACHE: Optional[TaskCache] = None


def get_cache() -> TaskCache:
    global _CACHE
    with _LOCK:
        if _CACHE is None:
            _CACHE = TaskCache()
        return _CACHE


def reset_cache_for_tests(max_entries: int = 256) -> TaskCache:
    global _CACHE
    with _LOCK:
        _CACHE = TaskCache(max_entries=max_entries)
        return _CACHE


__all__ = ["TaskCache", "get_cache", "reset_cache_for_tests"]
