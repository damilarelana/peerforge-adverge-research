#!/usr/bin/env python3
"""Task-tree coordination adapter for existing orchestration runners.

`adverge.swarm.task_tree.TaskBoard` is the shared primitive (lead/helper roles,
five tables, bounded split/claim/lease/land roll-up, reminders).  This module is
the runner-facing seam that lets *existing* modes use it without changing their
phase plans or topology:

* `engine.run_plan` wraps each spawned phase attempt as a claimed leaf under a
  phase node, lands successful work, and persists `coordination/board.json`;
* `swarm_phased` / pattern runs wrap every agent call the same way;
* failures are recorded as notes/releases (never fabricated as landed work), so
  progress honestly stays below 100% when work did not finish;
* wall-clock reminders are mirrored onto the board at the same thresholds the
  budget uses (when a wall ceiling is armed).

Default-on for the existing runners with an explicit opt-out
(`coordination: false` or `coordination: {"task_tree": false}`), because the
goal is to improve the planned/recommended workflows rather than leaving the
tree as an unused library. Coordination failures never abort a run: they are
bounded and reported in the result's `coordination` block.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Sequence

from adverge.swarm.task_tree import (
    DEFAULT_MAX_CHILDREN,
    DEFAULT_MAX_DEPTH,
    DEFAULT_MAX_NODES,
    TaskBoard,
    TaskBoardError,
)

ADAPTER = "task_tree"
BOARD_RELATIVE = "coordination/board.json"
DEFAULT_LEASE_SECONDS = 300.0


def _flag(value: Any) -> Optional[bool]:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("off", "none", "false", "0", "disabled", "no"):
            return False
        if text in ("on", "true", "1", "enabled", "yes", "task_tree", "task-tree",
                    "tree"):
            return True
        if text in ("", "auto"):
            return None
    return None


def coordination_settings(config: Optional[Mapping[str, Any]],
                          session: Optional[Mapping[str, Any]] = None,
                          *, default_enabled: bool = True) -> Dict[str, Any]:
    """Parse the optional `coordination` block (session outranks config).

    Returns `{enabled, adapter, lease_seconds, max_depth, max_nodes,
    max_children, reason}`.  An unknown adapter string disables the adapter
    with a named reason rather than pretending it ran; no configuration can
    change a mode's phase plan or topology.
    """
    raw = None
    if isinstance(session, Mapping) and "coordination" in session:
        raw = session.get("coordination")
    elif isinstance(config, Mapping):
        raw = config.get("coordination")
    settings: Dict[str, Any] = {
        "enabled": bool(default_enabled),
        "adapter": ADAPTER,
        "lease_seconds": DEFAULT_LEASE_SECONDS,
        "max_depth": DEFAULT_MAX_DEPTH,
        "max_nodes": DEFAULT_MAX_NODES,
        "max_children": DEFAULT_MAX_CHILDREN,
        "reason": "",
    }
    if raw is None:
        return settings
    if isinstance(raw, bool):
        settings["enabled"] = raw
        return settings
    if isinstance(raw, str):
        flag = _flag(raw)
        if flag is None:
            settings["enabled"] = False
            settings["reason"] = "unknown_coordination_adapter:%s" % raw[:40]
        else:
            settings["enabled"] = flag
        return settings
    if not isinstance(raw, Mapping):
        settings["enabled"] = False
        settings["reason"] = "coordination must be a boolean, string or object"
        return settings
    adapter = str(raw.get("adapter") or raw.get("mode") or ADAPTER).strip().lower()
    if adapter not in (ADAPTER, "task-tree", "tree", "on", "auto", "off", "none"):
        settings["enabled"] = False
        settings["adapter"] = adapter[:40]
        settings["reason"] = "unknown_coordination_adapter:%s" % adapter[:60]
        return settings
    if adapter in ("off", "none"):
        settings["enabled"] = False
        return settings
    enabled = raw.get("enabled", True)
    if not isinstance(enabled, bool):
        enabled = bool(enabled)
    settings["enabled"] = enabled
    for key in ("lease_seconds", "max_depth", "max_nodes", "max_children"):
        if key in raw:
            try:
                value = float(raw[key]) if key == "lease_seconds" else int(raw[key])
            except (TypeError, ValueError):
                continue
            if key == "lease_seconds" and value <= 0:
                continue
            if key != "lease_seconds" and value < 1:
                continue
            settings[key] = value
    return settings


class TaskTreeRun:
    """A run-scoped task-tree board used by existing orchestration runners."""

    def __init__(self, task_id: str, task_dir: Path | str, *,
                 enabled: bool = True, lead: str = "coordinator",
                 goal: str = "", lease_seconds: float = DEFAULT_LEASE_SECONDS,
                 max_depth: int = DEFAULT_MAX_DEPTH,
                 max_nodes: int = DEFAULT_MAX_NODES,
                 max_children: int = DEFAULT_MAX_CHILDREN,
                 reason: str = "", existing: Optional[TaskBoard] = None) -> None:
        self.task_id = str(task_id)
        self.task_dir = Path(task_dir)
        self.path = self.task_dir / BOARD_RELATIVE
        self.lead = str(lead or "coordinator")
        self.goal = str(goal or "")[:500]
        self.lease_seconds = float(lease_seconds or DEFAULT_LEASE_SECONDS)
        self.enabled = bool(enabled)
        self.reason = str(reason or "")
        self._lock = threading.Lock()
        self.board: Optional[TaskBoard] = None
        self.root_id = ""
        self._phase_nodes: Dict[str, str] = {}
        self.reminder_messages: int = 0
        if not self.enabled:
            return
        try:
            if existing is not None:
                self.board = existing
                self.lead = existing.lead
            else:
                self.board = TaskBoard(
                    self.task_id, lead=self.lead, max_depth=int(max_depth),
                    max_nodes=int(max_nodes), max_children=int(max_children),
                    auto_rollup=False)
            if self.board is not None and not self.board._order:
                root = self.board.add_task(self.lead, self.goal[:240] or self.task_id)
                self.root_id = root["id"]
                self.board.announce(
                    self.lead,
                    ("Goal: %s. Coordination: five-table lead/helper task tree; "
                     "helpers claim ready leaves, split work that is too large, "
                     "and land results." % (self.goal[:300] or self.task_id)))
            elif self.board is not None and self.board._order:
                roots = [row["id"] for row in self.board.tasks()
                         if row.get("parent") is None]
                self.root_id = roots[0] if roots else ""
                for row in self.board.tasks():
                    if row.get("parent") == self.root_id and row["state"] == "split":
                        self._phase_nodes[row["title"]] = row["id"]
        except (TaskBoardError, OSError, ValueError) as exc:
            self.enabled = False
            self.board = None
            self.reason = "task_tree_init_failed:%s" % exc
            return
        self._save()

    @classmethod
    def for_run(cls, *, config: Optional[Mapping[str, Any]],
                session: Optional[Mapping[str, Any]] = None,
                task_id: str, task_dir: Path | str, goal: str = "",
                lead: str = "coordinator",
                default_enabled: bool = True) -> "TaskTreeRun":
        settings = coordination_settings(config, session,
                                         default_enabled=default_enabled)
        return cls(task_id, task_dir,
                   enabled=bool(settings["enabled"]), lead=lead, goal=goal,
                   lease_seconds=float(settings["lease_seconds"]),
                   max_depth=int(settings["max_depth"]),
                   max_nodes=int(settings["max_nodes"]),
                   max_children=int(settings["max_children"]),
                   reason=str(settings.get("reason") or ""))

    def _save(self) -> None:
        if not self.enabled or self.board is None:
            return
        try:
            self.board.save(self.path)
        except Exception:  # noqa: BLE001 - coordination must not fail a run
            pass

    def _phase_node(self, phase: str) -> str:
        """Find or create the phase parent under the run root (caller holds lock)."""
        assert self.board is not None
        key = str(phase or "work")[:120] or "work"
        existing = self._phase_nodes.get(key)
        if existing and existing in {row["id"] for row in self.board.tasks()}:
            return existing
        # Reuse an existing child with the same title after a resume or retry.
        for row in self.board.tasks():
            if row.get("parent") == self.root_id and row.get("title") == key:
                if row["state"] == "landed":
                    continue
                self._phase_nodes[key] = row["id"]
                return row["id"]
        task = self.board.add_task(self.lead, key, parent=self.root_id or None,
                                   note="phase node")
        self._phase_nodes[key] = task["id"]
        return task["id"]

    def claim_leaf(self, actor: str, *, phase: str, label: str = "") -> str:
        """Create/claim one leaf task for an agent work attempt.

        Returns the task id, or the empty string when coordination is disabled.
        Never raises into the caller.
        """
        if not self.enabled or self.board is None:
            return ""
        try:
            with self._lock:
                parent = self._phase_node(phase)
                title = (str(label or actor or phase)[:240] or "work")
                if not parent:
                    return ""
                task = self.board.add_task(actor if actor else self.lead, title,
                                           parent=parent, note="claimed for work")
                claimed = self.board.claim(actor if actor else self.lead,
                                           task["id"], seconds=self.lease_seconds,
                                           now=time.time())
                if not claimed.get("ok"):
                    # Re-read ready/retry once; a unique label should not lease-
                    # conflict, but a resumed board can already hold this leaf.
                    self._save()
                    return ""
                self._save()
                return task["id"]
        except Exception:  # noqa: BLE001 - coordination is observational here
            return ""

    def land_leaf(self, actor: str, task_id: str, *, ok: bool,
                  evidence: str = "", result: str = "") -> None:
        """Land successful work; a failure is recorded honestly, not landed."""
        if not self.enabled or self.board is None or not task_id:
            return
        try:
            with self._lock:
                if ok:
                    self.board.land(actor if actor else self.lead, task_id,
                                    evidence=str(evidence or "")[:600],
                                    result=str(result or "")[:600])
                else:
                    self.board.note(
                        actor if actor else self.lead,
                        "attempt failed for %s: %s"
                        % (task_id, str(evidence or "no result")[:300]))
                    self.board.release(actor if actor else self.lead, task_id)
                self._save()
        except Exception:  # noqa: BLE001
            pass

    def note(self, actor: str, text: str, *, dst: str = "") -> None:
        if not self.enabled or self.board is None or not text:
            return
        try:
            with self._lock:
                self.board.note(actor if actor else self.lead,
                                str(text)[:1200], dst=dst)
                self._save()
        except Exception:  # noqa: BLE001
            pass

    def assign(self, helper: str, target: str, *, note: str = "") -> None:
        if not self.enabled or self.board is None:
            return
        try:
            with self._lock:
                self.board.assign(self.lead, str(helper), str(target), note=note)
                self._save()
        except Exception:  # noqa: BLE001
            pass

    def remind(self, *, elapsed_s: float, budget_s: Optional[float]) -> int:
        """Mirror budget time reminders onto the board; returns new messages."""
        if not self.enabled or self.board is None or not budget_s:
            return 0
        try:
            with self._lock:
                rows = self.board.remind(elapsed_s=float(elapsed_s),
                                         budget_s=float(budget_s))
                if rows:
                    self.reminder_messages += len(rows)
                    self._save()
                return len(rows)
        except Exception:  # noqa: BLE001
            return 0

    def save(self) -> None:
        self._save()

    def finish(self, actor: Optional[str] = None) -> None:
        """Roll up every completed container now that the run is closing."""
        if not self.enabled or self.board is None:
            return
        try:
            with self._lock:
                self.board.rollup_finished(actor or self.lead)
                self._save()
        except Exception:  # noqa: BLE001
            pass

    def summary(self) -> Dict[str, Any]:
        if not self.enabled or self.board is None:
            return {"enabled": False, "adapter": ADAPTER, "reason": self.reason}
        try:
            with self._lock:
                self.board.rollup_finished(self.lead)
                self._save()
                progress = self.board.progress()
                board_summary = self.board.summary()
                root_tree = (self.board.tree(self.root_id)
                             if self.root_id else None)
                return {
                    "enabled": True,
                    "adapter": ADAPTER,
                    "path": BOARD_RELATIVE,
                    "root": self.root_id,
                    "lead": self.lead,
                    "progress": progress,
                    "board": board_summary,
                    "assignments": len(self.board.assignments()),
                    "reminders": self.reminder_messages,
                    "tree": _bounded_tree(root_tree),
                }
        except Exception as exc:  # noqa: BLE001
            return {"enabled": True, "adapter": ADAPTER, "path": BOARD_RELATIVE,
                    "error": "%s: %s" % (type(exc).__name__, exc)}


def _bounded_tree(node: Optional[Mapping[str, Any]], *, depth: int = 0,
                  limit: int = 400) -> Any:
    """A bounded projection of the tree for the run result (full file on disk)."""
    if not isinstance(node, Mapping) or depth > 10:
        return None
    children = node.get("children") if isinstance(node.get("children"), list) else []
    shown = []
    for child in children[:limit]:
        projected = _bounded_tree(child, depth=depth + 1, limit=max(1, limit // 2))
        if projected is not None:
            shown.append(projected)
    return {
        "id": str(node.get("id") or ""),
        "title": str(node.get("title") or "")[:240],
        "parent": node.get("parent"),
        "depth": int(node.get("depth") or depth),
        "state": str(node.get("state") or ""),
        "owner": str(node.get("owner") or ""),
        "landed_by": str(node.get("landed_by") or ""),
        "evidence": str(node.get("evidence") or "")[:240],
        "children": shown,
        "truncated": len(children) > len(shown),
    }


__all__ = ["TaskTreeRun", "coordination_settings", "ADAPTER", "BOARD_RELATIVE"]
