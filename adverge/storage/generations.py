"""Immutable task generations committed through one atomic pointer.

Every report or manuscript sidecar set is written into an immutable
``.generations/<kind>/<generation>/`` directory.  The directory is completed
(including a manifest) before a single ``current.json`` pointer is atomically
replaced.  A crash before that replacement leaves only an orphan generation
that readers ignore; a crash after it leaves the new generation authoritative
even if the compatibility mirror in the task root was not refreshed yet.

Readers use :func:`read_file` / :class:`~adverge.storage.snapshots.TaskSnapshot`
to pin one generation for the duration of a read.  Legacy direct files remain
supported: a direct file newer than the committed pointer is treated as an
explicit external write, while a missing or older direct file is healed from
the generation.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
import uuid
from pathlib import Path, PurePosixPath
from typing import Any, Dict, Iterable, List, Mapping, Optional, Set, Tuple

from . import atomic, cas, index, paths
from ..observability import typed_metrics as _metrics

GENERATION_SCHEMA = "peerforge.generation/1"
POINTER_SCHEMA = "peerforge.generation-pointer/1"
MANIFEST_NAME = "manifest.json"
POINTER_NAME = "current.json"
GENERATIONS_DIR = ".generations"


def _safe_name(name: str) -> str:
    if not isinstance(name, str) or not name.strip():
        raise ValueError("generation file name must be non-empty")
    candidate = name.replace("\\", "/")
    pure = PurePosixPath(candidate)
    if pure.is_absolute() or any(part in ("", ".", "..") for part in pure.parts):
        raise ValueError("unsafe generation file name: %s" % name)
    return pure.as_posix()


def _safe_generation(name: str) -> str:
    if not isinstance(name, str) or not name or "/" in name or "\\" in name or name in (".", ".."):
        raise ValueError("unsafe generation id")
    if any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for ch in name):
        raise ValueError("unsafe generation id")
    return name


def _kind_dir(task_dir: Path | str, kind: str) -> Path:
    kind = _safe_generation(str(kind or "report"))
    return Path(task_dir) / GENERATIONS_DIR / kind


def pointer_path(task_dir: Path | str, kind: str = "report") -> Path:
    return _kind_dir(task_dir, kind) / POINTER_NAME


def generation_dir(task_dir: Path | str, kind: str, generation: str) -> Path:
    return _kind_dir(task_dir, kind) / _safe_generation(generation)


def _write_sync(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _fsync_tree(root: Path) -> None:
    """Fsync every directory under a staged generation, bottom-up."""
    if not root.is_dir():
        return
    for directory, _subdirs, _files in os.walk(root, topdown=False):
        atomic.fsync_dir(Path(directory))


def _canonical_manifest(manifest: Mapping[str, Any]) -> bytes:
    return json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _payload(value: Any) -> bytes:
    if isinstance(value, bytes):
        return value
    if isinstance(value, bytearray):
        return bytes(value)
    return str(value).encode("utf-8")


def current_pointer(task_dir: Path | str, kind: str = "report") -> Optional[Dict[str, Any]]:
    """The committed pointer for ``kind`` or None when absent/invalid."""
    path = pointer_path(task_dir, kind)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    if data.get("schema") != POINTER_SCHEMA:
        return None
    if not str(data.get("generation") or "") or not str(data.get("manifest_sha256") or ""):
        return None
    return data


def _load_manifest(task_dir: Path | str, kind: str,
                   pointer: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    try:
        gen = _safe_generation(str(pointer.get("generation") or ""))
    except ValueError:
        return None
    path = generation_dir(task_dir, kind, gen) / MANIFEST_NAME
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if hashlib.sha256(raw).hexdigest() != str(pointer.get("manifest_sha256") or ""):
        return None
    try:
        manifest = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(manifest, dict) or manifest.get("schema") != GENERATION_SCHEMA:
        return None
    return manifest


def current_manifest(task_dir: Path | str,
                     kind: str = "report") -> Optional[Dict[str, Any]]:
    pointer = current_pointer(task_dir, kind)
    if not pointer:
        return None
    return _load_manifest(task_dir, kind, pointer)


def _cas_store(task_dir: Path, payload: bytes) -> Optional[str]:
    try:
        result = cas.put_bytes(paths.cas_root_for(task_dir), payload)
        return str(result.get("sha256") or "")
    except Exception:
        return None


def commit_generation(task_dir: Path | str, files: Mapping[str, Any], *,
                      kind: str = "report", task_id: Optional[str] = None,
                      extra: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Write ``files`` immutably and atomically publish one generation pointer."""
    started = time.time()
    root = Path(task_dir)
    kind = _safe_generation(str(kind or "report"))
    tid = str(task_id or root.name)
    previous = current_pointer(root, kind)
    now = time.time()
    generation = "%s-%s" % (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now)),
                            uuid.uuid4().hex[:10])
    base = _kind_dir(root, kind)
    temp_dir = base / (".tmp-%s-%d" % (generation, os.getpid()))
    final_dir = base / generation
    base.mkdir(parents=True, exist_ok=True)
    file_rows: Dict[str, Dict[str, Any]] = {}
    payloads: Dict[str, bytes] = {}
    try:
        for raw_name in sorted(files):
            name = _safe_name(raw_name)
            payload = _payload(files[raw_name])
            digest = hashlib.sha256(payload).hexdigest()
            _write_sync(temp_dir / name, payload)
            cas_digest = _cas_store(root, payload)
            file_rows[name] = {
                "sha256": digest,
                "bytes": len(payload),
                "cas_sha256": cas_digest or "",
                "path": name,
            }
            payloads[name] = payload
        manifest: Dict[str, Any] = {
            "schema": GENERATION_SCHEMA,
            "task_id": tid,
            "kind": kind,
            "generation": generation,
            "parent": str((previous or {}).get("generation") or ""),
            "created_at": now,
            "files": file_rows,
        }
        if extra:
            manifest["extra"] = dict(extra)
        raw_manifest = _canonical_manifest(manifest)
        _write_sync(temp_dir / MANIFEST_NAME, raw_manifest)
        # Publish the complete directory before the pointer can name it.
        _fsync_tree(temp_dir)
        os.replace(temp_dir, final_dir)
        atomic.fsync_dir(base)
        manifest_sha = hashlib.sha256(raw_manifest).hexdigest()
        committed_at_ns = time.time_ns()
        pointer = {
            "schema": POINTER_SCHEMA,
            "kind": kind,
            "generation": generation,
            "manifest_sha256": manifest_sha,
            "committed_at": now,
            "committed_at_ns": committed_at_ns,
        }
        atomic.atomic_write_json(pointer_path(root, kind), pointer)
        # Compatibility mirror (derived view; never the commit point).
        for name, payload in payloads.items():
            try:
                atomic.atomic_write_bytes(root / name, payload)
            except OSError:
                pass
        result = dict(manifest)
        result["manifest_sha256"] = manifest_sha
        result["committed_at_ns"] = committed_at_ns
        try:
            index.record_generation(root, result)
        except Exception:
            pass
        _metrics.counter("storage", "generation.commits", 1, {"kind": kind})
        _metrics.observe("storage.generation.files", len(file_rows), {"kind": kind})
        _metrics.observe("storage.generation.bytes",
                         sum(row["bytes"] for row in file_rows.values()),
                         {"kind": kind})
        _metrics.latency("storage.generation.commit_ms", started, {"kind": kind})
        _metrics.gauge("storage.generation.active",
                       len([p for p in base.iterdir() if p.is_dir() and not p.name.startswith(".")]))
        return result
    except Exception:
        _metrics.counter("storage", "generation.errors", 1, {"kind": kind})
        if temp_dir.exists():
            shutil.rmtree(temp_dir, ignore_errors=True)
        raise


def generation_file(task_dir: Path | str, kind: str, generation: str,
                    name: str) -> Optional[Path]:
    """Validate one generation file against its manifest; return its path."""
    gen = _safe_generation(generation)
    manifest_path = generation_dir(task_dir, kind, gen) / MANIFEST_NAME
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    row = (manifest.get("files") or {}).get(_safe_name(name))
    if not isinstance(row, dict):
        return None
    path = generation_dir(task_dir, kind, gen) / _safe_name(name)
    if not path.is_file():
        return None
    try:
        if hashlib.sha256(path.read_bytes()).hexdigest() != str(row.get("sha256") or ""):
            return None
    except OSError:
        return None
    return path


def read_from_generation(task_dir: Path | str, kind: str, generation: str,
                         name: str) -> Optional[bytes]:
    path = generation_file(task_dir, kind, generation, name)
    if path is None:
        return None
    try:
        return path.read_bytes()
    except OSError:
        return None


def _direct_path(task_dir: Path | str, name: str) -> Path:
    return Path(task_dir) / _safe_name(name)


def read_file(task_dir: Path | str, name: str, *,
              kind: str = "report", heal: bool = True) -> bytes:
    """Read ``name`` with generation precedence and legacy fallback.

    * matching direct mirror -> generation bytes (same content)
    * direct file newer than the commit -> explicit external write wins
    * missing/older/stale direct mirror -> generation bytes, mirror healed
    * no valid pointer -> legacy direct file
    """
    safe = _safe_name(name)
    root = Path(task_dir)
    direct = root / safe
    pointer = current_pointer(root, kind)
    generation = str((pointer or {}).get("generation") or "")
    manifest = _load_manifest(root, kind, pointer) if pointer else None
    if pointer and manifest and isinstance(manifest.get("files"), Mapping) and safe in manifest["files"]:
        row = manifest["files"][safe]
        gen_data = read_from_generation(root, kind, generation, safe)
        if gen_data is not None and hashlib.sha256(gen_data).hexdigest() == str(row.get("sha256") or ""):
            if direct.is_file():
                try:
                    direct_bytes = direct.read_bytes()
                    direct_sha = hashlib.sha256(direct_bytes).hexdigest()
                    direct_mtime_ns = direct.stat().st_mtime_ns
                except OSError:
                    direct_bytes, direct_sha, direct_mtime_ns = None, "", 0
                if direct_sha == str(row.get("sha256") or ""):
                    return gen_data
                # An explicit write after the commit is the newest fact.
                if direct_mtime_ns > int(pointer.get("committed_at_ns") or 0):
                    return direct_bytes if direct_bytes is not None else gen_data
                if heal:
                    try:
                        atomic.atomic_write_bytes(direct, gen_data)
                    except OSError:
                        pass
                return gen_data
            if heal:
                try:
                    atomic.atomic_write_bytes(direct, gen_data)
                except OSError:
                    pass
            return gen_data
    return direct.read_bytes()


def read_text(task_dir: Path | str, name: str, *,
              kind: str = "report", encoding: str = "utf-8", heal: bool = True) -> str:
    return read_file(task_dir, name, kind=kind, heal=heal).decode(encoding)


def read_json(task_dir: Path | str, name: str, *,
              kind: str = "report", heal: bool = True) -> Any:
    return json.loads(read_text(task_dir, name, kind=kind, heal=heal))


def materialize(task_dir: Path | str, kind: str = "report") -> Dict[str, Any]:
    """Heal the compatibility mirror from the committed generation."""
    root = Path(task_dir)
    pointer = current_pointer(root, kind)
    manifest = _load_manifest(root, kind, pointer) if pointer else None
    if not pointer or not manifest:
        return {"kind": kind, "materialized": [], "status": "no_generation"}
    healed: List[str] = []
    for name in sorted(manifest.get("files") or {}):
        try:
            payload = read_file(root, name, kind=kind, heal=False)
            direct = _direct_path(root, name)
            if not direct.is_file() or direct.read_bytes() != payload:
                atomic.atomic_write_bytes(direct, payload)
                healed.append(name)
        except Exception:
            continue
    return {"kind": kind, "materialized": healed, "status": "ok",
            "generation": pointer.get("generation")}


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def recover(task_dir: Path | str) -> Dict[str, Any]:
    """Clean dead temporary generations, validate pointers and heal mirrors."""
    root = Path(task_dir)
    base = root / GENERATIONS_DIR
    cleaned: List[str] = []
    kinds: Dict[str, Any] = {}
    if not base.is_dir():
        return {"cleaned_temp": cleaned, "kinds": kinds}
    for kind_dir in sorted(base.iterdir()):
        if not kind_dir.is_dir():
            continue
        for entry in sorted(kind_dir.iterdir()):
            if not entry.is_dir() or not entry.name.startswith(".tmp-"):
                continue
            parts = entry.name.rsplit("-", 1)
            pid = int(parts[-1]) if len(parts) == 2 and parts[-1].isdigit() else 0
            try:
                age = time.time() - entry.stat().st_mtime
            except OSError:
                age = 0.0
            if not _pid_alive(pid) or age > 3600:
                shutil.rmtree(entry, ignore_errors=True)
                cleaned.append(str(entry.relative_to(root)))
        ptr_path = pointer_path(root, kind_dir.name)
        pointer = current_pointer(root, kind_dir.name)
        corrupt_pointer = ptr_path.exists() and (
            pointer is None
            or _load_manifest(root, kind_dir.name, pointer) is None)
        if corrupt_pointer:
            # Keep the corrupt pointer as evidence and let legacy reads work.
            corrupt = kind_dir / "current.corrupt"
            try:
                os.replace(ptr_path, corrupt)
            except OSError:
                pass
            kinds[kind_dir.name] = {"status": "corrupt_pointer_quarantined"}
        elif pointer:
            healed = materialize(root, kind_dir.name)
            kinds[kind_dir.name] = {"status": "ok", **healed}
        else:
            kinds[kind_dir.name] = {"status": "no_pointer"}
    return {"cleaned_temp": cleaned, "kinds": kinds}


def prune(task_dir: Path | str, kind: Optional[str] = None,
          keep: int = 10) -> List[str]:
    """Remove old non-current generation directories, retaining ``keep``."""
    root = Path(task_dir)
    base = root / GENERATIONS_DIR
    removed: List[str] = []
    if not base.is_dir():
        return removed
    kind_dirs = [base / kind] if kind else [p for p in base.iterdir() if p.is_dir()]
    for directory in kind_dirs:
        if not directory.is_dir():
            continue
        names = [p for p in directory.iterdir()
                 if p.is_dir() and not p.name.startswith(".")]
        names.sort(key=lambda p: p.stat().st_mtime if p.exists() else 0.0, reverse=True)
        current = current_pointer(root, directory.name) or {}
        current_gen = str(current.get("generation") or "")
        keep_names = {p.name for p in names[:max(1, int(keep))]}
        if current_gen:
            keep_names.add(current_gen)
        for entry in names:
            if entry.name in keep_names:
                continue
            shutil.rmtree(entry, ignore_errors=True)
            removed.append(str(entry.relative_to(root)))
    return removed


def referenced_digests(task_dir: Path | str) -> Set[str]:
    """All CAS digests named by a task's generation and artifact manifests."""
    root = Path(task_dir)
    out: Set[str] = set()
    base = root / GENERATIONS_DIR
    if base.is_dir():
        for manifest_path in base.glob("*/*/manifest.json"):
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            for row in (manifest.get("files") or {}).values():
                if isinstance(row, dict):
                    for key in ("cas_sha256", "sha256"):
                        if row.get(key):
                            out.add(str(row[key]).lower())
    artifact_manifest = root / "final_artifacts" / "manifest.json"
    if artifact_manifest.is_file():
        try:
            data = json.loads(artifact_manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        for row in data.get("artifacts") or []:
            if isinstance(row, dict):
                for key in ("cas_sha256", "sha256"):
                    if row.get(key):
                        out.add(str(row[key]).lower())
    return out


def collect_referenced(state_base: Path | str) -> Set[str]:
    """Collect referenced digests for every task under ``<state_base>/tasks``."""
    base = Path(state_base)
    tasks_dir = base / "tasks" if (base / "tasks").is_dir() else base
    out: Set[str] = set()
    if tasks_dir.is_dir():
        for entry in tasks_dir.iterdir():
            if entry.is_dir():
                out.update(referenced_digests(entry))
    return out


__all__ = [
    "GENERATION_SCHEMA", "GENERATIONS_DIR", "MANIFEST_NAME", "POINTER_NAME",
    "POINTER_SCHEMA", "collect_referenced", "commit_generation",
    "current_manifest", "current_pointer", "generation_dir", "generation_file",
    "materialize", "pointer_path", "prune", "read_file", "read_from_generation",
    "read_json", "read_text", "recover", "referenced_digests",
]
