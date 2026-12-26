#!/usr/bin/env python3
"""Lead/helper task tree and five-table coordination board.

The shared :mod:`adverge.swarm.blackboard` module is the transport primitive
(bounded messages, per-agent cursors, expiring leases).  This module is the
small coordination process the multi-agent team-scaling study built on top of its
database:

* **Roles.** One lead writes ``announce`` and ``assign``; helpers read them.
  Helpers and the lead write ``notes``, ``subtasks`` and ``landed``.  A helper
  cannot rewrite the lead's orders or pretend to be the lead.
* **Task tree.** A task that is too large is split into children, up to a
  bounded depth and node count.  Leaves are claimable; a split task is a
  container whose state rolls up only when all of its children have landed.
  This is the structure the team used for the hardest statement in the
  experiment (2,418 tasks, ten levels deep), made explicit instead of inferred
  afterwards from a text label.
* **Claims and leases.** The first helper to claim an open leaf owns it until
  its lease expires.  An expired claim becomes ready again; a landed claim is
  never reopened implicitly.
* **Landed receipts.** Landing records evidence and rolls a finished subtree up
  to its parent, so a root piece can "assume the pieces beneath it".
* **Time reminders.** The harness can post monotonically increasing
  time-remaining reminders to the board at budget thresholds.  The experiment
  sent its lead 19 such reminders; helpers that gave up early on hard pieces
  were often wrong about feasibility.

The board is data, not an executor: it never spawns an agent or edits task
files outside its own snapshot.  Persistence is one atomic JSON document
(board + tree) so a resumed run reads the same state it wrote.  Stdlib-only.
"""
from __future__ import annotations

import copy
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

from adverge.swarm.blackboard import Blackboard, BlackboardError, DEFAULT_LOG_CAP

DEFAULT_MAX_DEPTH = 10
DEFAULT_MAX_NODES = 4096
DEFAULT_MAX_CHILDREN = 64
MAX_TITLE = 240
MAX_EVIDENCE = 600
MAX_ACTOR = 80

ROLE_LEAD = "lead"
ROLE_HELPER = "helper"
ROLE_SYSTEM = "system"

#: Which role may post which board kind.  ``notes`` and ``subtasks`` are the
#: two-way tables: both lead and helpers write them.  ``landed`` is written by
#: whoever finished the piece (helpers in the experiment); the lead reads it.
PERMISSIONS: Dict[str, Sequence[str]] = {
    "announce": (ROLE_LEAD,),
    "assign": (ROLE_LEAD,),
    "notes": (ROLE_LEAD, ROLE_HELPER),
    "subtasks": (ROLE_LEAD, ROLE_HELPER),
    "landed": (ROLE_LEAD, ROLE_HELPER),
    "control": (ROLE_LEAD,),
}

TASK_STATES = ("open", "claimed", "split", "landed")
REMINDER_THRESHOLDS = (0.25, 0.5, 0.75, 0.9)


class TaskBoardError(ValueError):
    """An invalid role, task-tree operation, or persisted snapshot."""


def _text(value: Any, limit: int) -> str:
    out = str(value if value is not None else "").strip()
    return out[:limit]


def _number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TaskBoardError("%s must be a number" % name)
    number = float(value)
    if number != number or number in (float("inf"), float("-inf")):
        raise TaskBoardError("%s must be finite" % name)
    return number


class TaskBoard:
    """Role-aware task tree and five-table coordination log over Blackboard."""

    def __init__(self, run_id: str = "", *, lead: str = "lead",
                 log_cap: int = DEFAULT_LOG_CAP,
                 max_depth: int = DEFAULT_MAX_DEPTH,
                 max_nodes: int = DEFAULT_MAX_NODES,
                 max_children: int = DEFAULT_MAX_CHILDREN,
                 auto_rollup: bool = True) -> None:
        self.run_id = str(run_id or "")
        self.lead = _text(lead, MAX_ACTOR) or "lead"
        if max_depth < 0 or max_nodes < 1 or max_children < 1:
            raise TaskBoardError("tree bounds must be positive (depth may be zero)")
        self.max_depth = int(max_depth)
        self.max_nodes = int(max_nodes)
        self.max_children = int(max_children)
        #: A run-scoped adapter may add phases across rounds after an earlier
        #: phase completed; that caller turns automatic parent roll-up off and
        #: calls `rollup_finished()` when the run closes. The default preserves
        #: the primitive's blog behaviour (a completed child tree lands parent).
        self.auto_rollup = bool(auto_rollup)
        self.board = Blackboard(self.run_id, log_cap=log_cap)
        self._tasks: Dict[str, Dict[str, Any]] = {}
        self._order: List[str] = []
        self._next = 0
        self._reminders_sent: List[str] = []

    # ── roles and posting ────────────────────────────────────────────────
    def role_of(self, actor: Any) -> str:
        name = _text(actor, MAX_ACTOR)
        if not name:
            raise TaskBoardError("actor is required")
        return ROLE_LEAD if name == self.lead else ROLE_HELPER

    def _check_permission(self, actor: Any, kind: str,
                          allowed_roles: Optional[Sequence[str]] = None) -> str:
        if kind not in PERMISSIONS:
            raise TaskBoardError("unknown board kind %r" % (kind,))
        role = self.role_of(actor)
        roles = tuple(allowed_roles or PERMISSIONS[kind])
        if role not in roles:
            raise TaskBoardError("%s (%s) may not write %s; allowed: %s"
                                 % (actor, role, kind, ", ".join(roles)))
        return role

    def _post(self, actor: Any, kind: str, payload: Mapping[str, Any], *,
              dst: str = "", allowed_roles: Optional[Sequence[str]] = None,
              correlation_id: str = "") -> Dict[str, Any]:
        name = _text(actor, MAX_ACTOR)
        if not name:
            raise TaskBoardError("actor is required")
        self._check_permission(name, kind, allowed_roles)
        return self.board.post(kind, name, dict(payload), dst=dst,
                               correlation_id=correlation_id)

    def announce(self, actor: str, text: str, *, correlation_id: str = "") -> Dict[str, Any]:
        body = _text(text, 1200)
        if not body:
            raise TaskBoardError("announce text is required")
        return self._post(actor, "announce", {"text": body},
                          correlation_id=correlation_id)

    def assign(self, actor: str, helper: str, target: str, *,
               note: str = "", deputize: bool = False) -> Dict[str, Any]:
        helper_name = _text(helper, MAX_ACTOR)
        target_name = _text(target, 240)
        if not helper_name or not target_name:
            raise TaskBoardError("helper and target are required")
        return self._post(actor, "assign", {
            "helper": helper_name,
            "target": target_name,
            "note": _text(note, MAX_EVIDENCE),
            "deputize": bool(deputize),
        })

    def assignments(self) -> Dict[str, Dict[str, Any]]:
        """Latest assignment per helper, reconstructed from the assign table."""
        latest: Dict[str, Dict[str, Any]] = {}
        for row in self.board.messages(kinds=["assign"]):
            payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
            helper = _text(payload.get("helper"), MAX_ACTOR)
            if not helper:
                continue
            latest[helper] = {
                "helper": helper,
                "target": _text(payload.get("target"), 240),
                "note": _text(payload.get("note"), MAX_EVIDENCE),
                "deputize": bool(payload.get("deputize")),
                "by": _text(row.get("src"), MAX_ACTOR),
                "seq": int(row.get("seq") or 0),
                "at": row.get("ts"),
            }
        return latest

    def assign_many(self, actor: str, rows: Iterable[Mapping[str, Any]]) -> List[Dict[str, Any]]:
        """Bulk assignment (the experiment's lead wrote 999 rows at once)."""
        out: List[Dict[str, Any]] = []
        for row in rows:
            if not isinstance(row, Mapping):
                raise TaskBoardError("each assignment must be an object")
            out.append(self.assign(actor, str(row.get("helper") or ""),
                                   str(row.get("target") or ""),
                                   note=str(row.get("note") or ""),
                                   deputize=bool(row.get("deputize"))))
        return out

    def note(self, actor: str, text: str, *, dst: str = "") -> Dict[str, Any]:
        body = _text(text, 1200)
        if not body:
            raise TaskBoardError("note text is required")
        return self._post(actor, "notes", {"text": body}, dst=_text(dst, MAX_ACTOR))

    # ── task tree ─────────────────────────────────────────────────────────
    def _require_task(self, task_id: str) -> Dict[str, Any]:
        key = _text(task_id, 80)
        task = self._tasks.get(key)
        if task is None:
            raise TaskBoardError("unknown task %r" % (task_id,))
        return task

    def _new_task(self, actor: str, title: str, parent: Optional[str]) -> Dict[str, Any]:
        if len(self._order) >= self.max_nodes:
            raise TaskBoardError("task tree cap reached (%d nodes)" % self.max_nodes)
        parent_id = _text(parent, 80) if parent is not None else ""
        parent_task = self._require_task(parent_id) if parent_id else None
        depth = 0 if parent_task is None else int(parent_task["depth"]) + 1
        if depth > self.max_depth:
            raise TaskBoardError("task tree depth cap reached (%d levels)" % self.max_depth)
        if parent_task is not None:
            children = [child for child in self._order
                        if self._tasks[child]["parent"] == parent_id]
            if len(children) >= self.max_children:
                raise TaskBoardError("split cap reached (%d children)" % self.max_children)
            if parent_task["state"] == "landed":
                raise TaskBoardError("cannot split a landed task %r" % parent_id)
        clean = _text(title, MAX_TITLE)
        if not clean:
            raise TaskBoardError("task title is required")
        self._next += 1
        task_id = "t%d" % self._next
        task = {
            "id": task_id,
            "title": clean,
            "parent": parent_id or None,
            "depth": depth,
            "state": "open",
            "owner": "",
            "created_by": _text(actor, MAX_ACTOR),
            "evidence": "",
            "created_at": None,
            "landed_at": None,
            "landed_by": "",
        }
        self._tasks[task_id] = task
        self._order.append(task_id)
        if parent_task is not None:
            self._mark_split(parent_task, actor)
        return task

    def _mark_split(self, task: Dict[str, Any], actor: str) -> None:
        if task["state"] == "split":
            return
        if task["state"] == "landed":
            raise TaskBoardError("cannot split a landed task %r" % task["id"])
        owner = task.get("owner") or ""
        if owner:
            self.board.release(owner, "task:" + task["id"])
        task["state"] = "split"
        task["owner"] = ""

    def add_task(self, actor: Any, title: str, *, parent: Optional[str] = None,
                 note: str = "") -> Dict[str, Any]:
        """Add one leaf task; with ``parent`` it splits that parent."""
        self.role_of(actor)
        task = self._new_task(actor, title, parent)
        self._post(actor, "subtasks", {
            "op": "add", "task_id": task["id"], "parent": task["parent"],
            "title": task["title"], "depth": task["depth"],
            "note": _text(note, MAX_EVIDENCE),
        })
        return self.task(task["id"])

    def split_task(self, actor: Any, task_id: str, titles: Sequence[str], *,
                   note: str = "") -> List[Dict[str, Any]]:
        """Split a too-large task into child leaves (the blog's task tree)."""
        role = self.role_of(actor)
        parent = self._require_task(task_id)
        if parent["state"] == "landed":
            raise TaskBoardError("cannot split a landed task %r" % parent["id"])
        if role == ROLE_HELPER and parent.get("owner") and parent["owner"] != _text(actor, MAX_ACTOR):
            raise TaskBoardError("helper %s does not own task %r" % (actor, parent["id"]))
        clean_titles = [_text(title, MAX_TITLE) for title in titles or []
                        if _text(title, MAX_TITLE)]
        if not clean_titles:
            raise TaskBoardError("split requires at least one child title")
        existing = [child for child in self._order
                    if self._tasks[child]["parent"] == parent["id"]]
        if len(existing) + len(clean_titles) > self.max_children:
            raise TaskBoardError("split cap reached (%d children)" % self.max_children)
        if parent["depth"] + 1 > self.max_depth:
            raise TaskBoardError("task tree depth cap reached (%d levels)" % self.max_depth)
        if len(self._order) + len(clean_titles) > self.max_nodes:
            raise TaskBoardError("task tree cap reached (%d nodes)" % self.max_nodes)
        self._mark_split(parent, actor)
        self._post(actor, "subtasks", {
            "op": "split", "task_id": parent["id"], "parent": parent["parent"],
            "children": list(clean_titles), "note": _text(note, MAX_EVIDENCE),
        })
        children = [self._new_task(actor, title, parent["id"])
                    for title in clean_titles]
        return [self.task(child["id"]) for child in children]

    def claim(self, actor: Any, task_id: str, *, seconds: float = 300.0,
              now: Optional[float] = None) -> Dict[str, Any]:
        """Claim an open leaf with an expiring lease; first live claim wins."""
        name = _text(actor, MAX_ACTOR)
        self.role_of(name)
        task = self._require_task(task_id)
        if task["state"] == "split":
            raise TaskBoardError("task %r is a container; claim a leaf" % task["id"])
        if task["state"] == "landed":
            return {"ok": False, "reason": "landed", "task": self.task(task["id"])}
        lease = self.board.claim(name, "task:" + task["id"], seconds=seconds, now=now)
        if not lease.get("ok"):
            return {"ok": False, "reason": "leased", "owner": lease.get("owner"),
                    "expires": lease.get("expires"), "task": self.task(task["id"])}
        task["state"] = "claimed"
        task["owner"] = name
        self._post(name, "subtasks", {"op": "claim", "task_id": task["id"],
                                      "title": task["title"]})
        return {"ok": True, "owner": name, "expires": lease.get("expires"),
                "task": self.task(task["id"])}

    def release(self, actor: Any, task_id: str) -> bool:
        name = _text(actor, MAX_ACTOR)
        self.role_of(name)
        task = self._require_task(task_id)
        if not self.board.release(name, "task:" + task["id"]):
            return False
        if task["state"] == "claimed" and task["owner"] == name:
            task["state"] = "open"
            task["owner"] = ""
        self._post(name, "subtasks", {"op": "release", "task_id": task["id"]})
        return True

    def land(self, actor: Any, task_id: str, *, evidence: str = "",
             result: Any = None) -> Dict[str, Any]:
        """Mark a task landed, post a receipt, and roll finished parents up."""
        name = _text(actor, MAX_ACTOR)
        role = self.role_of(name)
        task = self._require_task(task_id)
        if task["state"] == "landed":
            return self.task(task["id"])
        if task["state"] == "split":
            pending = [child for child in self._children(task["id"])
                       if self._tasks[child]["state"] != "landed"]
            if pending:
                raise TaskBoardError("task %r still has %d unlanded child task(s)"
                                     % (task["id"], len(pending)))
        if task.get("owner") and task["owner"] != name and role != ROLE_LEAD:
            raise TaskBoardError("helper %s does not own task %r" % (name, task["id"]))
        self._land_one(name, task, evidence=evidence, result=result, rollup=False)
        self._rollup(task, name)
        return self.task(task["id"])

    def _land_one(self, actor: str, task: Dict[str, Any], *, evidence: str = "",
                  result: Any = None, rollup: bool = False) -> None:
        if task.get("owner"):
            self.board.release(task["owner"], "task:" + task["id"])
        task["state"] = "landed"
        task["owner"] = ""
        task["landed_by"] = actor
        task["landed_at"] = round(time.time(), 3)
        task["evidence"] = _text(evidence, MAX_EVIDENCE)
        self._post(actor, "landed", {
            "op": "landed", "task_id": task["id"], "parent": task["parent"],
            "title": task["title"], "rollup": bool(rollup),
            "evidence": task["evidence"],
            "result": _text(result, MAX_EVIDENCE) if result is not None else "",
        })

    def rollup_finished(self, actor: Optional[str] = None) -> List[Dict[str, Any]]:
        """Land every split task whose children all landed, deepest first.

        Used by callers that defer roll-up until a run closes (so a new phase or
        round can still be added under a shared root). Already landed tasks are
        untouched; incomplete subtrees stay split and are not fabricated.
        """
        actor_name = _text(actor, MAX_ACTOR) or self.lead
        landed: List[Dict[str, Any]] = []
        changed = True
        while changed:
            changed = False
            candidates = [task for task in self._tasks.values()
                          if task["state"] == "split"]
            candidates.sort(key=lambda task: int(task["depth"]), reverse=True)
            for task in candidates:
                children = self._children(task["id"])
                if not children or any(self._tasks[child]["state"] != "landed"
                                       for child in children):
                    continue
                self._land_one(actor_name, task,
                               evidence="all %d child task(s) landed" % len(children),
                               rollup=True)
                landed.append(self.task(task["id"]))
                changed = True
                break
        return landed

    def _rollup(self, task: Dict[str, Any], actor: str) -> None:
        if not self.auto_rollup:
            return
        parent_id = task.get("parent")
        while parent_id:
            parent = self._tasks.get(str(parent_id))
            if parent is None or parent["state"] == "landed":
                return
            children = self._children(parent["id"])
            if not children or any(self._tasks[child]["state"] != "landed"
                                   for child in children):
                return
            self._land_one(actor, parent,
                           evidence="all %d child task(s) landed" % len(children),
                           rollup=True)
            parent_id = parent.get("parent")

    def _children(self, task_id: str) -> List[str]:
        return [child for child in self._order
                if self._tasks[child]["parent"] == task_id]

    def refresh(self, *, now: Optional[float] = None) -> List[Dict[str, Any]]:
        """Expire elapsed leases, returning tasks that became ready again."""
        leases = self.board.leases(now=now)
        reopened: List[Dict[str, Any]] = []
        for task_id in self._order:
            task = self._tasks[task_id]
            if task["state"] == "claimed" and ("task:" + task_id) not in leases:
                task["state"] = "open"
                task["owner"] = ""
                reopened.append(self.task(task_id))
        return reopened

    def ready(self, *, now: Optional[float] = None) -> List[Dict[str, Any]]:
        """Unclaimed leaf tasks, shallowest first then creation order."""
        self.refresh(now=now)
        rows = [self.task(task_id) for task_id in self._order
                if self._tasks[task_id]["state"] == "open"
                and not self._children(task_id)]
        rows.sort(key=lambda row: (row["depth"], row["id"]))
        return rows

    def task(self, task_id: str) -> Dict[str, Any]:
        task = copy.deepcopy(self._require_task(task_id))
        children = self._children(task["id"])
        task["children"] = children
        task["leaf"] = not children
        return task

    def tasks(self, *, root: Optional[str] = None) -> List[Dict[str, Any]]:
        if root is None:
            return [self.task(task_id) for task_id in self._order]
        root_task = self._require_task(root)
        out: List[Dict[str, Any]] = []

        def walk(task_id: str) -> None:
            out.append(self.task(task_id))
            for child in self._children(task_id):
                walk(child)

        walk(root_task["id"])
        return out

    def tree(self, root: Optional[str] = None) -> Dict[str, Any]:
        """Nested dict for one root task (or a synthetic forest root)."""
        if root is None:
            return {
                "title": "(forest)",
                "children": [self.tree(task_id)
                             for task_id in self._order
                             if self._tasks[task_id]["parent"] is None],
            }
        task = self.task(root)

        def build(row: Dict[str, Any]) -> Dict[str, Any]:
            node = {key: row[key] for key in
                    ("id", "title", "parent", "depth", "state", "owner",
                     "landed_by", "evidence", "children")}
            node["children"] = [build(self.task(child))
                                for child in row["children"]]
            return node

        return build(task)

    def progress(self, *, now: Optional[float] = None) -> Dict[str, Any]:
        self.refresh(now=now)
        counts = {state: 0 for state in TASK_STATES}
        max_depth = 0
        for task_id in self._order:
            task = self._tasks[task_id]
            counts[task["state"]] = counts.get(task["state"], 0) + 1
            max_depth = max(max_depth, int(task["depth"]))
        roots = [task_id for task_id in self._order
                 if self._tasks[task_id]["parent"] is None]
        ready = len([task_id for task_id in self._order
                     if self._tasks[task_id]["state"] == "open"
                     and not self._children(task_id)])
        total = len(self._order)
        return {
            "total": total,
            "open": counts["open"],
            "claimed": counts["claimed"],
            "split": counts["split"],
            "landed": counts["landed"],
            "ready": ready,
            "roots": len(roots),
            "max_depth": max_depth,
            "complete": bool(total) and counts["landed"] == total,
            "percent_landed": round(100.0 * counts["landed"] / total, 1) if total else 0.0,
        }

    # ── time reminders ────────────────────────────────────────────────────
    def remind(self, *, elapsed_s: float, budget_s: float,
               thresholds: Sequence[float] = REMINDER_THRESHOLDS,
               now: Optional[float] = None) -> List[Dict[str, Any]]:
        """Post one lead reminder for each newly crossed time threshold.

        Idempotent: a fraction once announced is not posted again.  Returns only
        the new messages.  Thresholds are fractions of the budget used, sorted
        ascending; invalid thresholds are refused rather than clamped.
        """
        elapsed = _number(elapsed_s, "elapsed_s")
        budget = _number(budget_s, "budget_s")
        if elapsed < 0:
            raise TaskBoardError("elapsed_s must be non-negative")
        if budget <= 0:
            raise TaskBoardError("budget_s must be positive")
        clean: List[float] = []
        for value in thresholds:
            fraction = _number(value, "threshold")
            if fraction <= 0 or fraction > 1:
                raise TaskBoardError("reminder thresholds must be in (0, 1]")
            clean.append(fraction)
        fraction_used = elapsed / budget
        remaining = max(0.0, budget - elapsed)
        posted: List[Dict[str, Any]] = []
        for fraction in sorted(set(clean)):
            if fraction_used < fraction:
                continue
            key = "%.4f@%.3f" % (fraction, budget)
            if key in self._reminders_sent:
                continue
            self._reminders_sent.append(key)
            text = ("%s remaining of %.0fs budget (%.0f%% used). Keep going: "
                    "do not abandon a hard piece while time remains."
                    % (_duration(remaining), budget, min(100.0, fraction_used * 100.0)))
            message = self.board.post(
                "announce", "harness", {
                    "reminder": "time_remaining",
                    "threshold": fraction,
                    "fraction_used": round(fraction_used, 4),
                    "elapsed_s": round(elapsed, 3),
                    "budget_s": round(budget, 3),
                    "remaining_s": round(remaining, 3),
                    "text": text,
                }, correlation_id="reminder:%s" % key)
            posted.append(message)
        return posted

    def reminders_sent(self) -> List[str]:
        return list(self._reminders_sent)

    # ── control and summary ───────────────────────────────────────────────
    def control(self, actor: Any, action: str, *, target: str = "",
                reason: str = "") -> Dict[str, Any]:
        name = _text(actor, MAX_ACTOR)
        self._check_permission(name, "control")
        return self.board.control(name, action, target=target, reason=reason)

    def state_for(self, agent: Any) -> str:
        return self.board.state_for(_text(agent, MAX_ACTOR))

    def messages(self, *, kinds: Optional[Iterable[str]] = None,
                 limit: Optional[int] = None) -> List[Dict[str, Any]]:
        return self.board.messages(kinds=kinds, limit=limit)

    def read(self, agent: str, **kwargs: Any) -> List[Dict[str, Any]]:
        return self.board.read(_text(agent, MAX_ACTOR), **kwargs)

    def summary(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "lead": self.lead,
            "board": self.board.summary(),
            "tasks": self.progress(),
            "assignments": len(self.assignments()),
            "reminders": len(self._reminders_sent),
        }

    # ── persistence ───────────────────────────────────────────────────────
    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": 1,
            "run_id": self.run_id,
            "lead": self.lead,
            "max_depth": self.max_depth,
            "max_nodes": self.max_nodes,
            "max_children": self.max_children,
            "auto_rollup": self.auto_rollup,
            "board": self.board.to_dict(),
            "tasks": copy.deepcopy(self._tasks),
            "order": list(self._order),
            "next": self._next,
            "reminders_sent": list(self._reminders_sent),
        }

    def save(self, path: Any) -> Dict[str, Any]:
        target = Path(path)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(self.to_dict(), indent=2, sort_keys=True,
                                 default=str) + "\n"
            descriptor, tmp = tempfile.mkstemp(dir=str(target.parent),
                                               prefix=".task-board-", suffix=".tmp")
            try:
                with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                    handle.write(payload)
                os.chmod(tmp, 0o600)
                os.replace(tmp, target)
            except BaseException:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                raise
        except OSError as exc:
            return {"saved": False, "path": str(target), "error": str(exc)}
        return {"saved": True, "path": str(target), "tasks": len(self._order)}

    @classmethod
    def load(cls, path: Any, *, run_id: str = "") -> "TaskBoard":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise TaskBoardError("task board file is not an object")
        board = cls(run_id or str(data.get("run_id") or ""),
                    lead=str(data.get("lead") or "lead"),
                    max_depth=int(data.get("max_depth") or DEFAULT_MAX_DEPTH),
                    max_nodes=int(data.get("max_nodes") or DEFAULT_MAX_NODES),
                    max_children=int(data.get("max_children") or DEFAULT_MAX_CHILDREN),
                    auto_rollup=bool(data.get("auto_rollup", True)))
        raw_board = data.get("board") if isinstance(data.get("board"), dict) else {}
        try:
            board.board = Blackboard.load_dict(raw_board) if hasattr(Blackboard, "load_dict") \
                else _board_from_dict(raw_board)
        except (BlackboardError, ValueError, TypeError) as exc:
            raise TaskBoardError("board snapshot is invalid: %s" % exc) from exc
        tasks = data.get("tasks") if isinstance(data.get("tasks"), dict) else {}
        for task_id, task in tasks.items():
            if not isinstance(task, dict):
                raise TaskBoardError("invalid task row %r" % (task_id,))
            board._tasks[str(task_id)] = copy.deepcopy(task)
        board._order = [str(task_id) for task_id in (data.get("order") or [])
                        if str(task_id) in board._tasks]
        board._next = int(data.get("next") or len(board._order))
        board._reminders_sent = [str(item) for item in (data.get("reminders_sent") or [])]
        return board


def _board_from_dict(data: Mapping[str, Any]) -> Blackboard:
    """Rebuild a Blackboard from ``to_dict`` output without trusting paths."""
    board = Blackboard(str(data.get("run_id") or ""),
                       log_cap=int(data.get("log_cap") or DEFAULT_LOG_CAP))
    board._seq = int(data.get("seq") or 0)
    board._dropped = int(data.get("dropped") or 0)
    for row in data.get("messages") or []:
        if isinstance(row, dict):
            board._messages.append(copy.deepcopy(row))
    board._cursors.update({str(k): int(v)
                           for k, v in (data.get("cursors") or {}).items()})
    board._leases.update(copy.deepcopy(data.get("leases") or {}))
    board._controls.update(copy.deepcopy(data.get("controls") or {}))
    return board


def _duration(seconds: float) -> str:
    total = int(max(0.0, seconds))
    if total >= 3600:
        return "%dh%02dm" % (total // 3600, (total % 3600) // 60)
    if total >= 60:
        return "%dm%02ds" % (total // 60, total % 60)
    return "%ds" % total


__all__ = [
    "TaskBoard",
    "TaskBoardError",
    "PERMISSIONS",
    "TASK_STATES",
    "REMINDER_THRESHOLDS",
    "DEFAULT_MAX_DEPTH",
    "DEFAULT_MAX_NODES",
    "DEFAULT_MAX_CHILDREN",
]
