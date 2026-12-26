"""State-root resolution for the local storage primitives.

A real task lives at ``<state>/tasks/<task_id>``; its CAS, metadata index and
generations share the state root beside ``tasks/``.  Tests and ad-hoc callers
often pass a bare temporary directory as the task directory, so the fallback
is that directory itself (keeping test state isolated).
"""
from __future__ import annotations

from pathlib import Path


def state_base_for(task_dir: Path | str) -> Path:
    """The state root that owns a task directory.

    Walk up until an ancestor is literally named ``tasks``.  The directory
    containing it is the state root.  If no such ancestor exists, treat the
    task directory as its own isolated state root.
    """
    root = Path(task_dir).resolve()
    for candidate in (root, *root.parents):
        if candidate.name == "tasks":
            return candidate.parent
    return root


def store_root_for(task_dir: Path | str) -> Path:
    """The hidden local store root beside the task directory's state root."""
    return state_base_for(task_dir) / ".peerforge-store"


def cas_root_for(task_dir: Path | str) -> Path:
    """The content-addressed blob store for a task's state root."""
    return store_root_for(task_dir) / "cas"


def index_path_for(task_dir: Path | str) -> Path:
    """The SQLite WAL metadata index for a task's state root."""
    return store_root_for(task_dir) / "index.sqlite3"
