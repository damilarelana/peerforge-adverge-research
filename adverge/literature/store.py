"""Bounded on-disk store for literature audit and curation artifacts."""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

MAX_RUNS_PER_KIND = 100


def literature_root() -> Path:
    """Resolve the bounded literature store across all PeerForge products.

    An explicit ``PF_LITERATURE_ROOT`` wins; then each product's state-dir
    override; then its own state-root helper when present; finally the shared
    XDG peerforge literature directory. This keeps the portable package identical
    while each installed app writes under its own state root.
    """
    override = os.environ.get("PF_LITERATURE_ROOT", "").strip()
    if override:
        return Path(override).expanduser()
    for name in ("ADVERGE_STATE_DIR", "JOB_SEARCH_STATE_DIR",
                 "SUPERVISOR_PREP_STATE_DIR", "STUDY_STATE_DIR",
                 "STUDY_LAUNCHER_STATE_DIR"):
        value = os.environ.get(name, "").strip()
        if value:
            return Path(value).expanduser() / "literature"
    for getter in _product_state_root:
        try:
            root = getter()
        except Exception:
            root = None
        if root:
            return Path(root).expanduser() / "literature"
    base = os.environ.get("XDG_STATE_HOME", "").strip()
    parent = Path(base).expanduser() if base else Path.home() / ".local" / "state"
    return parent / "peerforge" / "literature"


def _paths_state_root():
    from adverge.paths import state_root
    return state_root()


def _workspace_state_root():
    from adverge.workspace import state_root
    return state_root()


def _workspace_default_state_root():
    from adverge.workspace import default_user_state_root
    return default_user_state_root()


def _lib_state_root():
    from adverge import lib
    getter = getattr(lib, "_state_root", None)
    return getter() if callable(getter) else None


def _secrets_state_root():
    from adverge.security import secrets_store
    return secrets_store.state_dir()


_product_state_root = (_paths_state_root, _lib_state_root, _workspace_state_root,
                       _workspace_default_state_root, _secrets_state_root)


def _safe_id(value: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", str(value or "").strip())[:80]
    return clean or "run"


def _atomic_write(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _kind_dir(kind: str) -> Path:
    if kind not in ("citations", "datasets"):
        raise ValueError("unknown literature kind: %s" % kind)
    return literature_root() / kind


def _prune(directory: Path) -> None:
    files = sorted(directory.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in files[MAX_RUNS_PER_KIND:]:
        try:
            old.unlink()
        except OSError:
            pass


def save_run(kind: str, payload: Mapping[str, Any],
             *, run_id: Optional[str] = None) -> Dict[str, Any]:
    """Persist one result and return the stored document with its id."""
    prefix = "cit" if kind == "citations" else "ds"
    ident = run_id or "%s-%s-%s" % (prefix, time.strftime("%Y%m%d-%H%M%S"), uuid.uuid4().hex[:6])
    ident = _safe_id(ident)
    stored = dict(payload)
    stored["id"] = ident
    path = _kind_dir(kind) / (ident + ".json")
    _atomic_write(path, stored)
    _prune(path.parent)
    return stored


def load_run(kind: str, run_id: str) -> Optional[Dict[str, Any]]:
    path = _kind_dir(kind) / (_safe_id(run_id) + ".json")
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _summary(kind: str, payload: Mapping[str, Any]) -> Dict[str, Any]:
    base = {
        "id": payload.get("id"),
        "kind": kind,
        "created_at": payload.get("created_at"),
    }
    if kind == "citations":
        source = ((payload.get("extraction") or {}).get("source") or {}).get("name", "")
        base.update({"name": source, "summary": payload.get("summary") or {}})
    else:
        base.update({"name": (payload.get("schema_definition") or {}).get("title", ""),
                     "summary": payload.get("summary") or {}})
    return base


def list_runs(kind: str, limit: int = 25) -> List[Dict[str, Any]]:
    directory = _kind_dir(kind)
    if not directory.is_dir():
        return []
    rows: List[Dict[str, Any]] = []
    files = sorted(directory.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in files[:max(1, min(int(limit), MAX_RUNS_PER_KIND))]:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            rows.append(_summary(kind, data))
    return rows


def status() -> Dict[str, Any]:
    return {
        "root": str(literature_root()),
        "citations": len(list_runs("citations", MAX_RUNS_PER_KIND)),
        "datasets": len(list_runs("datasets", MAX_RUNS_PER_KIND)),
        "latest_citation": (list_runs("citations", 1) or [None])[0],
        "latest_dataset": (list_runs("datasets", 1) or [None])[0],
    }
