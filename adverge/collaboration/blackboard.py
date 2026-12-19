"""Shared namespaced blackboard with an append-only event log.

Absolute path:
    /opt/peerforge

Concurrency note: this class is intentionally NOT thread-safe for
writes. Concurrent writers must coordinate through an external file
lock; :meth:`Blackboard.save` and :meth:`Blackboard.load` accept an
optional ``lock_path`` sidecar and use it on a best-effort basis
(create + exclusive create, stale-lock expiry). Reads from snapshots
are safe to share. Subscriber callbacks always receive deep copies, so
subscribers are effectively read-only.

Hardware envelope: at most ``MAX_CONCURRENT_AGENTS`` (4) subscribers
may be registered; further subscriptions raise ``ValueError``.

This module is self-contained and imports only the Python standard library.
"""

from __future__ import annotations

import collections
import contextlib
import copy
import json
import os
import tempfile
import time

LOG_CAP_DEFAULT = 10000
MAX_CONCURRENT_AGENTS = 4
_LOCK_STALE_SECONDS = 30.0


def _check_namespace(namespace: str) -> str:
    if not isinstance(namespace, str) or not namespace:
        raise ValueError("namespace must be a non-empty string")
    if "/" in namespace or "\\" in namespace or ".." in namespace:
        raise ValueError("namespace must not contain path separators")
    return namespace


def _check_key(key: str) -> str:
    if not isinstance(key, str) or not key:
        raise ValueError("key must be a non-empty string")
    if "/" in key or "\\" in key or ".." in key:
        raise ValueError("key must not contain path separators")
    return key


def _acquire_file_lock(lock_path: str) -> bool:
    """Best-effort exclusive lock file; True when acquired by this call."""
    if not isinstance(lock_path, str) or not lock_path:
        return False
    parent = os.path.dirname(os.path.abspath(lock_path))
    try:
        os.makedirs(parent, exist_ok=True)
    except OSError:
        return False
    try:
        descriptor = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        try:
            age = time.time() - os.path.getmtime(lock_path)
        except OSError:
            return False
        if age < _LOCK_STALE_SECONDS:
            return False
        try:
            os.remove(lock_path)
        except OSError:
            return False
        try:
            descriptor = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except OSError:
            return False
    except OSError:
        return False
    try:
        os.write(descriptor, str(os.getpid()).encode("utf-8"))
    except OSError:
        try:
            os.close(descriptor)
        except OSError:
            descriptor = -1
        return False
    try:
        os.close(descriptor)
    except OSError:
        descriptor = -1
    return True


def _release_file_lock(lock_path: str, owned: bool) -> None:
    if not owned or not isinstance(lock_path, str) or not lock_path:
        return
    try:
        os.remove(lock_path)
    except OSError:
        return None


class Blackboard:
    """Namespaced key/value store plus a capped append-only log."""

    def __init__(self, log_cap: int = LOG_CAP_DEFAULT, max_subscribers: int = MAX_CONCURRENT_AGENTS) -> None:
        if not isinstance(log_cap, int) or log_cap < 1:
            raise ValueError("log_cap must be a positive int")
        if not isinstance(max_subscribers, int) or max_subscribers < 1:
            raise ValueError("max_subscribers must be a positive int")
        if max_subscribers > MAX_CONCURRENT_AGENTS:
            raise ValueError("max_subscribers must not exceed MAX_CONCURRENT_AGENTS (%d)" % MAX_CONCURRENT_AGENTS)
        self._log_cap = int(log_cap)
        self._max_subscribers = int(max_subscribers)
        self._store: dict[str, dict[str, object]] = {}
        self._log: collections.deque[dict] = collections.deque()
        self._dropped_count = 0
        self._subscribers: list = []
        self._seq = 0

    def _append_log(self, entry: dict) -> dict:
        self._seq += 1
        record = {"seq": self._seq, "ts": time.time()}
        record.update(entry)
        if len(self._log) >= self._log_cap:
            self._log.popleft()
            self._dropped_count += 1
        self._log.append(record)
        for callback in list(self._subscribers):
            try:
                callback(copy.deepcopy(record))
            except Exception:
                continue
        return copy.deepcopy(record)

    def write(self, namespace: str, key: str, value, actor: str = "system") -> dict:
        """Write a namespaced key idempotently; returns the log record."""
        _check_namespace(namespace)
        _check_key(key)
        if not isinstance(actor, str) or not actor:
            raise ValueError("actor must be a non-empty string")
        try:
            stored = copy.deepcopy(value)
            json.dumps(stored)
        except (TypeError, ValueError) as exc:
            raise ValueError("value must be JSON-serialisable") from exc
        space = self._store.setdefault(namespace, {})
        space[key] = stored
        return self._append_log(
            {"op": "write", "namespace": namespace, "key": key, "value": stored, "actor": actor}
        )

    def read(self, namespace: str, key: str, default=None):
        """Return a deep copy of a value, or ``default`` when missing."""
        _check_namespace(namespace)
        _check_key(key)
        space = self._store.get(namespace, {})
        if key not in space:
            return copy.deepcopy(default)
        return copy.deepcopy(space[key])

    def delete(self, namespace: str, key: str, actor: str = "system") -> bool:
        """Delete a key; returns True when a key was removed."""
        _check_namespace(namespace)
        _check_key(key)
        space = self._store.get(namespace, {})
        if key not in space:
            return False
        del space[key]
        self._append_log({"op": "delete", "namespace": namespace, "key": key, "actor": actor})
        return True

    def list_namespace(self, namespace: str) -> dict:
        """Return a deep copy of every key in a namespace ({} when empty)."""
        _check_namespace(namespace)
        return copy.deepcopy(self._store.get(namespace, {}))

    def namespaces(self) -> list[str]:
        """Return sorted namespace names."""
        return sorted(self._store.keys())

    def log(self, limit: int | None = None) -> list[dict]:
        """Return log records oldest-first, optionally capped to newest N."""
        records = [copy.deepcopy(record) for record in self._log]
        if limit is None:
            return records
        try:
            count = int(limit)
        except (TypeError, ValueError) as exc:
            raise ValueError("limit must be an int or None") from exc
        if count < 0:
            raise ValueError("limit must be non-negative")
        if count == 0:
            return []
        return records[-count:]

    def subscribe(self, callback) -> int:
        """Register a read-only subscriber; returns the subscriber count."""
        if not callable(callback):
            raise TypeError("callback must be callable")
        if len(self._subscribers) >= self._max_subscribers:
            raise ValueError("subscriber limit reached (%d)" % self._max_subscribers)
        self._subscribers.append(callback)
        return len(self._subscribers)

    def unsubscribe(self, callback) -> bool:
        """Remove a subscriber; returns True when one was removed."""
        if callback in self._subscribers:
            self._subscribers.remove(callback)
            return True
        return False

    @property
    def dropped_count(self) -> int:
        """Log records dropped via drop-oldest overflow."""
        return self._dropped_count

    @property
    def subscriber_count(self) -> int:
        """Current number of registered subscribers."""
        return len(self._subscribers)

    def to_dict(self) -> dict:
        """Serialise the full board (store + log tail) deterministically."""
        return {
            "store": copy.deepcopy(self._store),
            "log": [copy.deepcopy(record) for record in self._log],
            "seq": self._seq,
            "dropped_count": self._dropped_count,
            "log_cap": self._log_cap,
        }

    def save(self, path: str, lock_path: str | None = None) -> dict:
        """Atomically persist the board (tmp file + rename, mode 0o600)."""
        if not isinstance(path, str) or not path:
            raise ValueError("path must be a non-empty string")
        owned = _acquire_file_lock(lock_path) if lock_path else False
        try:
            parent = os.path.dirname(os.path.abspath(path))
            os.makedirs(parent, exist_ok=True)
            payload = json.dumps(self.to_dict(), sort_keys=True, indent=2)
            descriptor, tmp_path = tempfile.mkstemp(dir=parent, prefix=".blackboard-", suffix=".tmp")
            try:
                with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                    handle.write(payload + "\n")
                os.chmod(tmp_path, 0o600)
                os.replace(tmp_path, path)
            except BaseException:
                with contextlib.suppress(OSError):
                    os.remove(tmp_path)
                raise
            with contextlib.suppress(OSError):
                os.chmod(path, 0o600)
        except OSError as exc:
            return {"saved": False, "path": path, "error": str(exc), "lock_acquired": owned}
        finally:
            _release_file_lock(lock_path, owned)
        return {"saved": True, "path": path, "lock_acquired": owned}

    def load(self, path: str, lock_path: str | None = None) -> dict:
        """Load board state; missing files and corrupt JSON handled safely."""
        if not isinstance(path, str) or not path:
            raise ValueError("path must be a non-empty string")
        if not os.path.exists(path):
            return {"loaded": False, "missing": True, "path": path}
        owned = _acquire_file_lock(lock_path) if lock_path else False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                text = handle.read()
            if not text.strip():
                return {"loaded": False, "missing": False, "path": path, "error": "empty file"}
            try:
                data = json.loads(text)
            except (json.JSONDecodeError, ValueError) as exc:
                return {"loaded": False, "missing": False, "path": path, "error": "corrupt JSON: %s" % exc}
            if not isinstance(data, dict):
                return {"loaded": False, "missing": False, "path": path, "error": "top-level JSON must be an object"}
            store = data.get("store", {})
            log_entries = data.get("log", [])
            if not isinstance(store, dict) or not isinstance(log_entries, list):
                return {"loaded": False, "missing": False, "path": path, "error": "invalid schema"}
            rebuilt: dict[str, dict[str, object]] = {}
            for namespace, keys in store.items():
                if not isinstance(namespace, str) or not isinstance(keys, dict):
                    return {"loaded": False, "missing": False, "path": path, "error": "invalid store schema"}
                rebuilt[namespace] = dict(keys)
            self._store = copy.deepcopy(rebuilt)
            self._log = collections.deque()
            for record in log_entries[-self._log_cap :]:
                if isinstance(record, dict):
                    self._log.append(copy.deepcopy(record))
            try:
                self._seq = int(data.get("seq", len(self._log)))
            except (TypeError, ValueError):
                self._seq = len(self._log)
            try:
                self._dropped_count = int(data.get("dropped_count", 0))
            except (TypeError, ValueError):
                self._dropped_count = 0
        except OSError as exc:
            return {"loaded": False, "missing": False, "path": path, "error": str(exc)}
        finally:
            _release_file_lock(lock_path, owned)
        return {"loaded": True, "missing": False, "path": path, "keys": sum(len(v) for v in self._store.values())}

    def clear(self) -> None:
        """Remove all keys and log records (keeps subscribers and config)."""
        self._store.clear()
        self._log.clear()
        self._dropped_count = 0
        self._seq = 0
