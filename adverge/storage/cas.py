"""Local content-addressed artifact store.

Blobs are immutable files named by their SHA-256 digest.  A write always lands
in a temporary sibling and becomes visible through ``os.replace``; an existing
blob is reused rather than copied again, which gives cross-task deduplication.
``gc()`` removes unreferenced blobs older than a grace period; callers pass the
digests referenced by live generation manifests and artifact manifests.
"""
from __future__ import annotations

import hashlib
import os
import secrets
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Set

from . import atomic, paths
from ..observability import typed_metrics as _metrics


def _root(root: Path | str) -> Path:
    return Path(root)


def blob_path(root: Path | str, digest: str) -> Path:
    digest = str(digest).strip().lower()
    if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
        raise ValueError("invalid sha256 digest")
    return _root(root) / "blobs" / digest[:2] / digest


def _scan_stats(root: Path) -> Dict[str, int]:
    blobs = 0
    total = 0
    base = _root(root) / "blobs"
    if base.is_dir():
        for prefix in base.iterdir():
            if not prefix.is_dir():
                continue
            for entry in prefix.iterdir():
                if entry.is_file():
                    try:
                        total += entry.stat().st_size
                    except OSError:
                        continue
                    blobs += 1
    return {"blobs": blobs, "bytes": total}


def _publish_metrics(root: Path) -> None:
    stats = _scan_stats(root)
    _metrics.gauge("storage.cas.blobs", stats["blobs"])
    _metrics.gauge("storage.cas.bytes", stats["bytes"])


def put_bytes(root: Path | str, data: bytes,
              *, labels: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Store bytes by digest; return the digest, size and path."""
    started = time.time()
    payload = bytes(data)
    digest = hashlib.sha256(payload).hexdigest()
    target = blob_path(root, digest)
    created = False
    if not target.is_file():
        atomic.atomic_write_bytes(target, payload)
        created = True
        _metrics.counter("storage", "cas.puts", 1, labels)
        _metrics.counter("storage", "cas.bytes_written", len(payload), labels)
    else:
        _metrics.counter("storage", "cas.hits", 1, labels)
    _metrics.latency("storage.cas.put_ms", started, labels)
    _publish_metrics(root)
    return {"sha256": digest, "bytes": len(payload), "path": str(target),
            "created": created}


def put_file(root: Path | str, source: Path | str,
             *, labels: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Store a file by digest without loading a large file into memory."""
    started = time.time()
    path = Path(source)
    if not path.is_file():
        raise FileNotFoundError(str(path))
    root_path = _root(root)
    staging_dir = root_path / "blobs" / ".staging"
    staging_dir.mkdir(parents=True, exist_ok=True)
    temp = staging_dir / ("put-%d-%s" % (os.getpid(), secrets.token_hex(6)))
    hasher = hashlib.sha256()
    size = 0
    try:
        with open(path, "rb") as reader, open(temp, "wb") as writer:
            while True:
                chunk = reader.read(1024 * 1024)
                if not chunk:
                    break
                hasher.update(chunk)
                writer.write(chunk)
                size += len(chunk)
            writer.flush()
            os.fsync(writer.fileno())
        digest = hasher.hexdigest()
        target = blob_path(root_path, digest)
        created = False
        if not target.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(temp, target)
            atomic.fsync_dir(target.parent)
            created = True
            _metrics.counter("storage", "cas.puts", 1, labels)
            _metrics.counter("storage", "cas.bytes_written", size, labels)
        else:
            _metrics.counter("storage", "cas.hits", 1, labels)
            try:
                temp.unlink()
            except OSError:
                pass
        _metrics.latency("storage.cas.put_ms", started, labels)
        _publish_metrics(root_path)
        return {"sha256": digest, "bytes": size, "path": str(target),
                "created": created}
    finally:
        if temp.exists():
            try:
                temp.unlink()
            except OSError:
                pass


def get_bytes(root: Path | str, digest: str) -> bytes:
    """Read a blob by digest and verify its bytes still match the name."""
    data = blob_path(root, digest).read_bytes()
    if hashlib.sha256(data).hexdigest() != str(digest).lower():
        raise ValueError("corrupt blob: %s" % digest)
    return data


def has(root: Path | str, digest: str) -> bool:
    try:
        return blob_path(root, digest).is_file()
    except ValueError:
        return False


def stats(root: Path | str) -> Dict[str, int]:
    result = _scan_stats(root)
    result["blobs_dir"] = str(_root(root) / "blobs")
    return result


def gc(root: Path | str, referenced: Iterable[str], *,
       min_age_seconds: float = 0.0, dry_run: bool = False) -> Dict[str, Any]:
    """Delete unreferenced blobs older than ``min_age_seconds``.

    ``referenced`` is the set of SHA-256 digests still named by live manifests.
    A blob younger than the grace period is kept so an artifact being written
    by another process is never reclaimed mid-flight.
    """
    keep: Set[str] = {str(item).strip().lower() for item in referenced if item}
    cutoff = time.time() - max(0.0, float(min_age_seconds))
    removed: List[str] = []
    kept_ref: List[str] = []
    kept_young: List[str] = []
    bytes_freed = 0
    base = _root(root) / "blobs"
    if not base.is_dir():
        return {"removed": [], "kept_referenced": 0, "kept_young": 0,
                "bytes_freed": 0, "dry_run": bool(dry_run)}
    for prefix in sorted(base.iterdir()):
        if not prefix.is_dir() or prefix.name.startswith("."):
            continue
        for entry in sorted(prefix.iterdir()):
            if not entry.is_file():
                continue
            digest = entry.name
            try:
                mtime = entry.stat().st_mtime
                size = entry.stat().st_size
            except OSError:
                continue
            if digest in keep:
                kept_ref.append(digest)
                continue
            if mtime > cutoff:
                kept_young.append(digest)
                continue
            removed.append(digest)
            bytes_freed += size
            if not dry_run:
                try:
                    entry.unlink()
                except OSError:
                    pass
    _publish_metrics(root)
    return {"removed": removed, "kept_referenced": len(kept_ref),
            "kept_young": len(kept_young), "bytes_freed": bytes_freed,
            "dry_run": bool(dry_run)}


__all__ = ["blob_path", "gc", "get_bytes", "has", "put_bytes", "put_file",
           "stats"]


def cas_root_for(task_dir: Path | str) -> Path:
    return paths.cas_root_for(task_dir)
