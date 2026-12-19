#!/usr/bin/env python3
"""The activation matrix: harness → LLM, with four explicit enablement layers.

The operator's question this module answers is one sentence: *may this
harness-LLM pair be used in this workflow right now, and if not, which decision
turned it off?* It answers with a resolution record, never with a bare boolean,
because "off" has four different meanings that need four different repairs.

Layers, resolved in this fixed order (the first failure is the reported reason):

    L1 matrix   the harness has an assigned LLM record          `unassigned`
    L2 switch   the cell is switched on                          `cell_disabled`
    L3 workflow the cell is a member of this workflow            `not_in_workflow`
                and is not draining                              `draining`
    L4 runtime  health says the cell may spawn now               `withdrawn`, `failed`,
                                                                  `paused`, `quarantined`,
                                                                  `circuit_open`,
                                                                  `harness_missing`

Two modes, and the distinction is what keeps this Part non-breaking:

    legacy          no cell has ever been configured (`cells == {}`), or the block
                    is disabled. Every roster harness resolves as eligible and the
                    pipeline behaves exactly as it did before this Part.
    authoritative   at least one cell exists. From that moment the matrix is the
                    operator's expressed intent, so a harness with no assigned LLM
                    is *deliberately off*, not "unconfigured, use the default chain".

The ROSTER is the seven approved harnesses of INV-601 (Part 359). The matrix never adds to it;
`add_harness` re-admits a roster harness the operator removed, and refuses any
other identifier (INV-602). Removing a harness from the matrix is therefore not
the same act as removing it from the roster: the roster is a product decision,
the matrix cells are an operator decision.

One cell per harness. `agents.yaml` requires unique `harness` values (POOL-2), so
the harness id is the cell key and the LLM is an attribute. A second agent on the
same harness would violate that invariant and is not expressible here on purpose.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

ROSTER = (
    "opencode",
    "pi",
    "omp",
    "hermes",
    "dsh",
    "prime-agent",
    "ante",
)

MODE_LEGACY = "legacy"
MODE_AUTHORITATIVE = "authoritative"

MEMBER_ACTIVE = "active"
MEMBER_DRAINING = "draining"
MEMBER_INACTIVE = "inactive"
MEMBER_STATES = (MEMBER_ACTIVE, MEMBER_DRAINING, MEMBER_INACTIVE)

LAYER_MATRIX = "matrix"
LAYER_WORKFLOW = "workflow"
LAYER_RUNTIME = "runtime"
LAYER_OK = "ok"

REASON_UNASSIGNED = "unassigned"
REASON_CELL_DISABLED = "cell_disabled"
REASON_NOT_IN_WORKFLOW = "not_in_workflow"
REASON_DRAINING = "draining"
REASON_ELIGIBLE = "eligible"
REASON_LEGACY = "legacy_unconfigured"
REASON_NOT_IN_ROSTER = "not_in_roster"
REASON_NOT_CONFIGURED = "not_configured"

DEFAULT_WORKFLOW = "default"

# None means "ask the config loader", which honours ADVERGE_CONFIG and the
# packaged state directory. A test (or an embedding caller) may pin the path by
# assigning this module attribute; that is why it is not resolved at import.
CONFIG_PATH = None


def config_target(path: Optional[Path] = None) -> Path:
    """The file a matrix read or write targets."""
    if path is not None:
        return Path(path)
    if CONFIG_PATH is not None:
        return Path(CONFIG_PATH)
    from adverge.config.loader import default_config_path

    return default_config_path()


@dataclass
class Cell:
    """One harness bound to at most one LLM record."""

    harness: str
    llm: Optional[str] = None
    enabled: bool = True
    notes: str = ""
    updated_at: float = 0.0

    @property
    def assigned(self) -> bool:
        return bool(self.llm)

    @property
    def cell_id(self) -> str:
        return self.harness

    def to_dict(self) -> Dict[str, Any]:
        return {"harness": self.harness, "llm": self.llm,
                "enabled": bool(self.enabled), "notes": self.notes,
                "updated_at": float(self.updated_at)}

    @classmethod
    def from_dict(cls, row: Mapping[str, Any]) -> "Cell":
        harness = str(row.get("harness") or "")
        llm = row.get("llm")
        return cls(harness=harness,
                   llm=str(llm) if llm else None,
                   enabled=bool(row.get("enabled", True)),
                   notes=str(row.get("notes") or ""),
                   updated_at=float(row.get("updated_at") or 0.0))


@dataclass
class Resolution:
    """One cell's answer for one workflow. Every field is derived, none invented."""

    harness: str
    llm: Optional[str]
    eligible: bool
    expected: bool
    layer: str
    reason: str
    harness_ok: bool = True
    llm_ok: bool = True
    runtime_state: str = "active"

    def to_dict(self) -> Dict[str, Any]:
        return {"harness": self.harness, "cell_id": self.harness, "llm": self.llm,
                "eligible": bool(self.eligible), "expected": bool(self.expected),
                "layer": self.layer, "reason": self.reason,
                "harness_ok": bool(self.harness_ok), "llm_ok": bool(self.llm_ok),
                "runtime_state": self.runtime_state}


def _atomic_write(path: Path, payload: Dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".agent_matrix-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class MatrixState:
    """The matrix as a value: cells, workflow memberships, revision.

    Construct from configuration (`from_config`), from disk (`load`), or from a
    plain block (`__init__`). Every mutation bumps `revision`; consumers record
    the revision they froze so a later edit is provably an edit, not a mystery.
    """

    def __init__(self, block: Optional[Mapping[str, Any]] = None, clock=None):
        block = dict(block or {})
        self._clock = clock or time.time
        self.enabled = bool(block.get("enabled", True))
        self.revision = int(block.get("revision") or 0)
        self._cells: Dict[str, Cell] = {}
        for harness, row in (block.get("cells") or {}).items():
            cell = Cell.from_dict(dict(row or {}, harness=harness))
            self._cells[cell.harness] = cell
        self._workflows: Dict[str, Dict[str, str]] = {}
        for name, flow in (block.get("workflows") or {}).items():
            members = {}
            for harness, state in ((flow or {}).get("members") or {}).items():
                members[str(harness)] = str(state)
            self._workflows[str(name)] = members

    # -- construction ------------------------------------------------------
    @classmethod
    def from_config(cls, config: Optional[Mapping[str, Any]], clock=None) -> "MatrixState":
        block = (config or {}).get("agent_matrix", {}) if isinstance(config, Mapping) else {}
        return cls(block or {}, clock=clock)

    @classmethod
    def load(cls, path: Optional[Path] = None, clock=None) -> "MatrixState":
        """Read the active config. A missing or malformed file is empty config."""
        target = config_target(path)
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        return cls(data.get("agent_matrix") or {}, clock=clock)

    # -- persistence -------------------------------------------------------
    def to_block(self) -> Dict[str, Any]:
        return {
            "enabled": self.enabled,
            "revision": self.revision,
            "cells": {h: self._cells[h].to_dict() for h in sorted(self._cells)},
            "workflows": {name: {"members": dict(sorted(self._workflows[name].items()))}
                          for name in sorted(self._workflows)},
        }

    def save(self, path: Optional[Path] = None) -> Path:
        """Write only the `agent_matrix` block, preserving every other config key.

        Configuration is the operator's file: this method reads the existing
        document, replaces one key, and writes atomically. A reader of any other
        section sees no change, which is what makes a matrix edit safe to make
        while a run is in flight.
        """
        target = config_target(path)
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                data = {}
        except (OSError, ValueError):
            data = {}
        data["agent_matrix"] = self.to_block()
        _atomic_write(target, data)
        # The config loader caches per path. A write that does not invalidate the
        # cache is invisible to the same process: the console reported
        # "Assign — saved." and then re-read the old `llm` (measured on
        # /settings#matrix-config, 2026-11-23). Import here to keep this module
        # independent of the loader at import time.
        try:
            from adverge.config.loader import clear_config_cache

            clear_config_cache()
        except Exception:  # noqa: BLE001 - a cache that cannot be cleared is not a write failure
            pass
        return target

    # -- state -------------------------------------------------------------
    def mode(self) -> str:
        """`legacy` until the operator configures the first cell, then authoritative."""
        if not self.enabled:
            return MODE_LEGACY
        return MODE_AUTHORITATIVE if self._cells else MODE_LEGACY

    def _touch(self, cell: Optional[Cell] = None) -> None:
        self.revision += 1
        if cell is not None:
            cell.updated_at = self._clock()

    def cells(self) -> List[Cell]:
        return [self._cells[h] for h in sorted(self._cells)]

    def cell(self, harness: str) -> Optional[Cell]:
        return self._cells.get(str(harness or ""))

    def roster(self) -> List[str]:
        return list(ROSTER)

    # -- cell mutations ----------------------------------------------------
    def add_harness(self, harness: str, llm: Optional[str] = None) -> Cell:
        """Re-admit a roster harness. Not in the roster is refused, not coerced."""
        name = str(harness or "")
        if name not in ROSTER:
            raise ValueError("harness %r is not in the approved roster (INV-601)" % name)
        cell = self._cells.get(name)
        if cell is None:
            cell = Cell(harness=name, llm=str(llm) if llm else None,
                        enabled=True, updated_at=self._clock())
            self._cells[name] = cell
        elif llm:
            cell.llm = str(llm)
            cell.enabled = True
        self._touch(cell)
        return cell

    def remove_harness(self, harness: str) -> bool:
        """Remove the cell (and every workflow membership) but never the roster entry."""
        name = str(harness or "")
        if name not in self._cells:
            return False
        del self._cells[name]
        for members in self._workflows.values():
            members.pop(name, None)
        self._touch()
        return True

    def assign(self, harness: str, llm: str) -> Cell:
        """Bind a harness to an LLM record id. Assigning does not withdraw anything."""
        if not str(llm or "").strip():
            raise ValueError("assign() requires a non-empty llm id; use unassign() to clear")
        cell = self._cells.get(str(harness))
        if cell is None:
            cell = self.add_harness(harness, llm)
            return cell
        cell.llm = str(llm).strip()
        cell.enabled = True
        self._touch(cell)
        return cell

    def unassign(self, harness: str) -> Cell:
        """Clear the LLM binding: the cell becomes *unassigned*, which is off.

        This is deliberately not a withdrawal. Re-assigning restores the cell
        without an operator restore, because the operator never said "stop using
        this harness" — they said "this harness has no model right now".
        """
        cell = self._cells.get(str(harness))
        if cell is None:
            raise KeyError("harness %r has no cell" % harness)
        cell.llm = None
        self._touch(cell)
        return cell

    def set_enabled(self, harness: str, enabled: bool) -> Cell:
        """The switch. Independent of assignment so an operator can park a cell
        without losing which LLM it was bound to."""
        cell = self._cells.get(str(harness))
        if cell is None:
            raise KeyError("harness %r has no cell" % harness)
        cell.enabled = bool(enabled)
        self._touch(cell)
        return cell

    # -- workflow membership ----------------------------------------------
    def workflows(self) -> List[str]:
        return sorted(self._workflows)

    def members(self, workflow: str = DEFAULT_WORKFLOW) -> Dict[str, str]:
        return dict(self._workflows.get(str(workflow), {}))

    def create_workflow(self, workflow: str) -> str:
        name = str(workflow or "")
        if not name:
            raise ValueError("workflow name must be non-empty")
        self._workflows.setdefault(name, {})
        self._touch()
        return name

    def set_member(self, workflow: str, harness: str, state: str) -> str:
        """Set one membership state: active, draining or inactive."""
        if state not in MEMBER_STATES:
            raise ValueError("membership state %r is not one of %s"
                             % (state, ", ".join(MEMBER_STATES)))
        if str(harness) not in ROSTER:
            raise ValueError("harness %r is not in the approved roster" % harness)
        name = self.create_workflow(workflow)
        self._workflows[name][str(harness)] = str(state)
        self._touch()
        return str(state)

    def add_member(self, workflow: str, harness: str) -> str:
        return self.set_member(workflow, harness, MEMBER_ACTIVE)

    def remove_member(self, workflow: str, harness: str, mode: str = "drain") -> str:
        """Remove from a workflow. `drain` lets in-flight work finish; `now` does not.

        `drain` writes state `draining`: the cell is no longer scheduled but its
        current phase is not aborted. `now` writes `inactive` directly and is the
        only form that can strand an in-flight spawn, so it is opt-in.
        """
        if mode not in ("drain", "now"):
            raise ValueError("remove mode must be 'drain' or 'now'")
        return self.set_member(workflow, harness,
                               MEMBER_DRAINING if mode == "drain" else MEMBER_INACTIVE)

    def membership_map(self, workflow: str = DEFAULT_WORKFLOW) -> Dict[str, str]:
        """Effective membership, resolving the empty-means-inherit rule.

        An empty workflow never means "nobody may run": it means "inherit every
        configured cell". The first explicit membership entry makes the workflow
        authoritative, so removing the last member is expressed as `inactive`,
        not by emptying the map.
        """
        explicit = self._workflows.get(str(workflow), {})
        if explicit:
            return dict(explicit)
        return {h: MEMBER_ACTIVE for h, c in self._cells.items()
                if c.assigned and c.enabled}

    # -- resolution --------------------------------------------------------
    def resolve(self, harness: str,
                workflow: str = DEFAULT_WORKFLOW,
                runtime: Optional[Mapping[str, Mapping[str, Any]]] = None) -> Resolution:
        """Resolve one cell through all four layers, reporting the first failure.

        `runtime` is a mapping keyed by harness with any of `state`, `circuit`
        (`closed`/`open`/`half_open`), `harness_ok`, `cause`. A missing entry
        means "no evidence of a problem", which is the same default the health
        probe uses before it has run.
        """
        name = str(harness or "")
        live = dict((runtime or {}).get(name, {}) or {})
        runtime_state = str(live.get("state") or "active")
        circuit = str(live.get("circuit") or "closed")
        harness_ok = bool(live.get("harness_ok", True))
        llm_ok = circuit != "open"
        cell = self._cells.get(name)

        def out(eligible: bool, expected: bool, layer: str, reason: str,
                llm: Optional[str]) -> Resolution:
            return Resolution(harness=name, llm=llm, eligible=eligible,
                              expected=expected, layer=layer, reason=reason,
                              harness_ok=harness_ok, llm_ok=llm_ok,
                              runtime_state=runtime_state)

        if name not in ROSTER:
            return out(False, False, LAYER_MATRIX, REASON_NOT_IN_ROSTER, None)

        if self.mode() == MODE_LEGACY:
            return out(True, True, LAYER_OK, REASON_LEGACY, None)

        if cell is None:
            return out(False, False, LAYER_MATRIX, REASON_NOT_CONFIGURED, None)

        if not cell.assigned:
            return out(False, False, LAYER_MATRIX, REASON_UNASSIGNED, None)

        if not cell.enabled:
            return out(False, False, LAYER_MATRIX, REASON_CELL_DISABLED, cell.llm)

        membership = self.membership_map(workflow)
        member_state = membership.get(name, MEMBER_INACTIVE)
        if member_state == MEMBER_INACTIVE:
            return out(False, False, LAYER_WORKFLOW, REASON_NOT_IN_WORKFLOW, cell.llm)
        if member_state == MEMBER_DRAINING:
            # Expected but not schedulable: it is being removed, and its current
            # phase is allowed to finish.
            return out(False, True, LAYER_WORKFLOW, REASON_DRAINING, cell.llm)

        if runtime_state != "active":
            return out(False, True, LAYER_RUNTIME, runtime_state, cell.llm)
        if not llm_ok:
            return out(False, True, LAYER_RUNTIME, "circuit_open", cell.llm)
        if not harness_ok:
            return out(False, True, LAYER_RUNTIME, "harness_missing", cell.llm)

        return out(True, True, LAYER_OK, REASON_ELIGIBLE, cell.llm)

    def inventory(self, workflow: str = DEFAULT_WORKFLOW,
                  runtime: Optional[Mapping[str, Mapping[str, Any]]] = None) -> List[Resolution]:
        """Resolve every roster harness, member or not. For an editor, not a scheduler.

        `effective` answers "who may run in this workflow"; this answers "what is
        the state of each approved harness", which is what a matrix view must show
        so an operator can see the nine cells they have not configured. The two are
        different questions and are kept as different calls on purpose.
        """
        return [self.resolve(h, workflow, runtime) for h in ROSTER]

    def effective(self, workflow: str = DEFAULT_WORKFLOW,
                  runtime: Optional[Mapping[str, Mapping[str, Any]]] = None,
                  reasons: Optional[List[str]] = None) -> List[Resolution]:
        """Resolve every candidate cell for a workflow, in roster order.

        In authoritative mode the candidates are the workflow's membership, so a
        harness the operator removed is absent rather than present-and-failing.
        `reasons` optionally filters to specific reason codes.
        """
        if self.mode() == MODE_LEGACY:
            names = list(ROSTER)
        else:
            names = [h for h in ROSTER if h in self.membership_map(workflow)]
        rows = [self.resolve(h, workflow, runtime) for h in names]
        # A harness the workflow does not list is not a candidate here; it is
        # still visible in `inventory()` for the editor. Keeping it would make
        # "who may run" and "who is configured" the same list, which is the
        # confusion this Part exists to remove.
        rows = [r for r in rows if r.reason != REASON_NOT_IN_WORKFLOW]
        if reasons:
            wanted = set(reasons)
            rows = [r for r in rows if r.reason in wanted]
        return rows

    def eligible(self, workflow: str = DEFAULT_WORKFLOW,
                 runtime: Optional[Mapping[str, Mapping[str, Any]]] = None) -> List[str]:
        """Harness ids that may spawn now. Order is roster order, never dict order."""
        return [r.harness for r in self.effective(workflow, runtime) if r.eligible]

    def summary(self, workflow: str = DEFAULT_WORKFLOW,
                runtime: Optional[Mapping[str, Mapping[str, Any]]] = None) -> Dict[str, Any]:
        rows = self.effective(workflow, runtime)
        counts: Dict[str, int] = {}
        for row in rows:
            counts[row.reason] = counts.get(row.reason, 0) + 1
        return {
            "mode": self.mode(),
            "revision": self.revision,
            "workflow": str(workflow),
            "roster": len(ROSTER),
            "configured": sum(1 for r in rows if r.expected),
            "eligible": sum(1 for r in rows if r.eligible),
            "by_reason": dict(sorted(counts.items())),
            "measured_at": self._clock(),
        }


def freeze_at_dispatch(task_dir: Path, config: Optional[Mapping[str, Any]],
                       session_config: Optional[Mapping[str, Any]] = None,
                       runtime: Optional[Mapping[str, Mapping[str, Any]]] = None,
                       restrict_to: Optional[Sequence[str]] = None,
                       clock=None) -> Dict[str, Any]:
    """Snapshot the activation decision at dispatch, once, to the task directory.

    The file is the run's record of what it was allowed to use. A later matrix
    edit bumps `revision`; the run's own snapshot stays at the revision it froze,
    so "was this run allowed to use kimi?" is answerable after the fact without
    reconstructing history from a chat log.

    Never raises on an optional subsystem: a task directory that cannot be
    written returns the snapshot with `persisted: False`, because a run must not
    fail because a bookkeeping file did.

    `restrict_to` is the set of harnesses that actually have a command. The
    snapshot must not claim a harness the runner cannot spawn: a record that
    overstates the run's capability is worse than no record.
    """
    stamp = (clock or time.time)()
    state = MatrixState.from_config(config, clock=clock)
    workflow = str((session_config or {}).get("workflow") or DEFAULT_WORKFLOW)
    rows = state.effective(workflow, runtime)
    if restrict_to is not None:
        allowed = {str(name) for name in restrict_to}
        rows = [row for row in rows if row.harness in allowed]
    snapshot = {
        "task_id": (session_config or {}).get("task_id") or Path(task_dir).name,
        "workflow": workflow,
        "mode": state.mode(),
        "revision": state.revision,
        "frozen_at": stamp,
        "cells": [r.to_dict() for r in rows],
        "eligible": [r.harness for r in rows if r.eligible],
    }
    try:
        _atomic_write(Path(task_dir) / "activation.json", snapshot)
        snapshot["persisted"] = True
    except OSError:
        snapshot["persisted"] = False
    return snapshot
