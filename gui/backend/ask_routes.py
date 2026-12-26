#!/usr/bin/env python3
"""Ask and run: start a research run from the console (PART 365).

The console could read a run but not start one: the hub said "a run starts from one
paragraph" and pointed at a panel with no input, because the only entry point was
`peerforge research run`. These routes close that gap without adding a second engine.

Contract notes, each a deliberate choice:

* **The run is a subprocess, not a thread.** A loop holds a session lock for minutes to
  hours; a crash or a memory spike must not take the console with it. The console then
  observes exactly what it observes for a CLI-started run — state on disk.
* **The answer is 202, never the run.** A synchronous answer would hold an HTTP thread
  for the whole loop and make a timeout look like a failure.
* **One run at a time.** Two loops on one keyboard double provider spend, and nothing
  arbitrates between two tasks. `409 run_active` names the run that holds the lock.
* **Stop is a file.** `research_stop.json` is what `peerforge research stop` writes and
  what the loop checks; a signal would leave the session lock behind.
* **A value that was not read is never guessed.** Key presence comes from
  `provider_store.key_state`, which distinguishes "no key required" from "missing".
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

try:  # script invocation: gui/backend is on sys.path
    from research_routes import _bad, _ok, _tasks_dir, _read_json
except ImportError:  # package invocation
    from gui.backend.research_routes import _bad, _ok, _tasks_dir, _read_json

try:
    from adverge.modes.aliases import normalize_mode
    from adverge.modes.registry import modes_payload
except ImportError:  # pragma: no cover - package layout drift
    from peerforge.adverge.modes.aliases import normalize_mode  # type: ignore
    from peerforge.adverge.modes.registry import modes_payload  # type: ignore

try:
    from adverge.retrieval.source_types import SourceTypeError, validate as validate_source_types
    from adverge.retrieval.request import RequestError, RUN_MODES, normalize as normalize_request
    from adverge.retrieval.plan import PlanError, validate_plan
    from adverge.retrieval import request as request_mod
except ImportError:  # pragma: no cover - package layout drift
    from peerforge.adverge.retrieval.source_types import (  # type: ignore
        SourceTypeError, validate as validate_source_types)
    from peerforge.adverge.retrieval.request import (  # type: ignore
        RequestError, RUN_MODES, normalize as normalize_request)
    from peerforge.adverge.retrieval.plan import PlanError, validate_plan  # type: ignore
    from peerforge.adverge.retrieval import request as request_mod  # type: ignore

TASK_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
CATEGORY_RE = re.compile(r"^[a-z0-9_-]{1,40}$")
SEQUENTIAL_MODE = "swarm_sequential"

#: Chain statuses after which a `swarm_sequential` run is no longer live. The
#: chain writes `result.json` at the end; until it does, the task is stoppable.
CHAIN_TERMINAL_STATUSES = ("completed", "no_lift", "no_improvement", "skipped",
                           "aborted", "failed", "interrupted")
#: Terminal `result.json` statuses across every AC mode (convergence engine,
#: sequential, phased/pattern, task tree). Liveness and stop decisions read
#: this generic set instead of one mode's status list.
RESULT_TERMINAL_STATUSES = CHAIN_TERMINAL_STATUSES + (
    "exhausted", "parked", "completed", "cancelled", "error")
TASK_MAX_CHARS = 20000
LOG_CAP_BYTES = 5 * 1024 * 1024
DEDUPE_WINDOW_SECONDS = 10.0
CONFIG_PATH = Path("adverge/config.json")
MAX_RESTARTS = 3

# Terminal phases: a session in one of these is not a live run, whatever its lock says.
TERMINAL_PHASES = ("completed", "failed", "halted", "error", "cancelled", "absent")

# task_id -> {pid, started_at, mode, category}. Repopulated from disk on first use so a
# console restart does not forget the run it started.
_ACTIVE: Dict[str, Dict[str, Any]] = {}
_IDEMPOTENT: Dict[str, Dict[str, Any]] = {}
_STATE_LOCK = threading.Lock()


# ── shared facts ─────────────────────────────────────────────────────────────


def _modes() -> tuple:
    """The engine's own mode list — one source, never a second literal."""
    try:
        from adverge.retrieval.cli import MODES
    except ImportError:  # pragma: no cover - package layout drift
        from peerforge.adverge.retrieval.cli import MODES  # type: ignore
    return tuple(MODES)


def _lock_stale_seconds() -> float:
    cfg = _read_json(CONFIG_PATH) or {}
    budget = ((cfg.get("retrieval") or {}).get("budget") or {})
    try:
        return float(budget.get("lock_stale_seconds", 3600))
    except (TypeError, ValueError):
        return 3600.0


def _lock_is_live(lock_path: Path) -> bool:
    try:
        from adverge.retrieval.session import lock_is_live
    except ImportError:  # pragma: no cover
        from peerforge.adverge.retrieval.session import lock_is_live  # type: ignore
    return lock_is_live(lock_path, _lock_stale_seconds())


def active_run() -> Optional[Dict[str, Any]]:
    """The run that holds a live lock, if any. Read from disk, every call."""
    root = _tasks_dir()
    newest = None
    try:
        candidates = sorted((p for p in root.iterdir() if p.is_dir()),
                            key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return None
    for task_dir in candidates:
        lock_path = task_dir / "research.lock"
        if not lock_path.exists() or not _lock_is_live(lock_path):
            continue
        info = _read_json(lock_path) or {}
        row = {"task_id": task_dir.name, "pid": info.get("pid"),
               "started_at": info.get("at")}
        if newest is None:
            newest = row
    return newest


def _research_enabled() -> bool:
    cfg = _read_json(CONFIG_PATH) or {}
    return bool((cfg.get("retrieval") or {}).get("enabled", True))


def _key_facts() -> Dict[str, Any]:
    """Which provider keys are declared, and whether any of them is present.

    `usable` is True when a record is present, or needs no key at all. An empty record
    store is not a refusal: the run may dispatch through config-declared providers, and
    a console that refused on a fact it could not read would be inventing one.
    """
    try:
        from adverge.routing import provider_store
    except ImportError:  # pragma: no cover
        from peerforge.adverge.routing import provider_store  # type: ignore
    try:
        records = provider_store.effective_records()
    except Exception:
        return {"configured": None, "keys_declared": None, "missing_env": [],
                "usable": True}
    declared: List[str] = []
    missing: List[str] = []
    usable = False
    for record in records:
        env = str(record.get("api_key_env") or "")
        if env:
            declared.append(env)
        try:
            state = str(provider_store.key_state(record).get("state") or "")
        except Exception:
            usable = True  # unreadable is not a refusal (PART 350's rule)
            continue
        if state in ("present", "none"):
            usable = True
        elif state == "missing" and env:
            missing.append(env)
    return {"configured": len(records), "keys_declared": len(set(declared)),
            "missing_env": sorted(set(missing)),
            "usable": usable or not records}


def _roster_ids() -> Optional[set]:
    """Agent ids a run may name: the harness roster, or None when it cannot be read."""
    try:
        from adverge.agents.registry import load_registry
        from adverge.config.loader import load_global_config
        cfg = load_global_config() or {}
        registry = load_registry(cfg)
        # A run names either a harness (`harnesses()`) or a spec id; both are accepted
        # by `AgentRegistry.get`, so both are known here. An empty registry is a file
        # this console could not read, not a roster of zero agents.
        known = set(registry.harnesses()) | {str(spec.id) for spec in registry.specs()}
        return known or None
    except Exception:
        return None


def _refuse(status: int, error: str, fields: Optional[List[str]] = None) -> tuple:
    payload: Dict[str, Any] = {"status": status, "error": error}
    if fields:
        payload["fields"] = list(fields)
    return status, payload


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


# ── run plumbing ─────────────────────────────────────────────────────────────


def _pump(stream, log_path: Path, cap: int) -> None:
    """Copy the child's output into the log, stopping at `cap` and draining after.

    A loop prints per fetch and per round; without a cap one run fills the disk. After
    the cap the pipe is still read, so the child never blocks on a full buffer.
    """
    written = 0
    truncated = False
    try:
        with log_path.open("ab") as log:
            while True:
                chunk = stream.read(8192)
                if not chunk:
                    break
                if written < cap:
                    room = cap - written
                    log.write(chunk[:room])
                    log.flush()
                    written += min(len(chunk), room)
                if written >= cap and not truncated:
                    log.write(b"\n[truncated at %d bytes]\n" % cap)
                    log.flush()
                    truncated = True
    except (OSError, ValueError):
        pass


def _spawn(task_id: str, task_dir: Path, mode: str, category: str,
           agents: List[str], sequence: Optional[List[str]] = None,
           restart_count: int = 0) -> subprocess.Popen:
    try:
        (task_dir / "ask_launch.json").write_text(json.dumps({
            "task_id": task_id,
            "mode": mode,
            "category": category,
            "agents": list(agents or []),
            "sequence": list(sequence or []),
            "restart_count": int(restart_count),
            "updated_at": time.time(),
        }, indent=2), encoding="utf-8")
    except OSError:
        pass
    argv = [sys.executable, "-m", "peerforge.cli", "research", "run",
            "--task-id", task_id,
            "--file", str(task_dir / "task.md"),
            "--mode", mode,
            "--category", category]
    if agents:
        argv += ["--agents", *agents]
    # PART 374: the ordered list is the chain's input. `--sequence` goes last so
    # its nargs="+" cannot swallow a following option.
    if sequence:
        argv += ["--sequence", ",".join(sequence)]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(_repo_root()) + (
        os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    log_path = task_dir / "run.log"
    # The child must resolve the same `tasks/` root the console just wrote.
    # `tasks_root()` walks up from cwd; running from the repo made an installed
    # service look in `/opt/<app>/tasks` while the console wrote
    # `/var/lib/peerforge/tasks`, so every accepted ask died as `unknown_task`.
    # The state root is the common ancestor of the task directory in both a
    # checkout and the packaged service.
    child_cwd = str(_tasks_dir().parent)
    proc = subprocess.Popen(argv, cwd=child_cwd, env=env,
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, start_new_session=True)
    threading.Thread(target=_pump, args=(proc.stdout, log_path, LOG_CAP_BYTES),
                     daemon=True).start()
    threading.Thread(target=_reap, args=(task_id, task_dir, proc), daemon=True).start()
    return proc


def recover_interrupted() -> Dict[str, Any]:
    """Restart console-started runs left active without a live process/lock.

    A run with a receipt, a terminal research phase, an operator stop file, or
    a live lock is never duplicated. Recovery is bounded by ``MAX_RESTARTS`` and
    reuses the persisted launch arguments so the session resumes from disk.
    """
    root = _tasks_dir()
    if not root.is_dir():
        return {"ok": True, "requeued": []}
    requeued: List[str] = []
    candidates = sorted((path for path in root.iterdir() if path.is_dir()),
                        key=lambda path: path.stat().st_mtime, reverse=True)
    for task_dir in candidates:
        launch = _read_json(task_dir / "ask_launch.json") or {}
        if not isinstance(launch, dict) or not launch:
            continue
        if (task_dir / "ask_receipt.json").exists():
            continue
        if (task_dir / "research_stop.json").exists():
            continue
        lock_path = task_dir / "research.lock"
        if lock_path.exists() and _lock_is_live(lock_path):
            continue
        state = _read_json(task_dir / "research_session.json") or {}
        if str(state.get("phase") or "") in TERMINAL_PHASES:
            continue
        if (task_dir / "seq.json").is_file():
            result = _read_json(task_dir / "result.json") or {}
            if str(result.get("status") or "") in CHAIN_TERMINAL_STATUSES:
                continue
        if (task_dir / "result.json").is_file():
            result = _read_json(task_dir / "result.json") or {}
            if str(result.get("status") or "") in RESULT_TERMINAL_STATUSES:
                continue
        if not (task_dir / "task.md").exists() or not (task_dir / "research_request.json").exists():
            continue
        task_id = task_dir.name
        with _STATE_LOCK:
            if task_id in _ACTIVE:
                continue
        count = int(launch.get("restart_count") or 0)
        if count >= MAX_RESTARTS:
            continue
        request = _read_json(task_dir / "research_request.json") or {}
        mode = str(launch.get("mode") or request.get("mode") or "swarm_convergence")
        category = str(launch.get("category") or request.get("category") or "general")
        agents = list(launch.get("agents") or request.get("agents") or [])
        sequence = launch.get("sequence") or request.get("sequence") or None
        if sequence is not None and not isinstance(sequence, list):
            sequence = [str(item).strip() for item in str(sequence).split(",")
                        if str(item).strip()]
        try:
            proc = _spawn(task_id, task_dir, mode, category, agents,
                          sequence=sequence, restart_count=count + 1)
        except Exception:  # noqa: BLE001 - bootstrap must not crash the server
            continue
        with _STATE_LOCK:
            _ACTIVE[task_id] = {"pid": proc.pid, "started_at": time.time(),
                                "mode": mode, "category": category,
                                "restart_count": count + 1}
        requeued.append(task_id)
    return {"ok": True, "requeued": requeued}


def _reap(task_id: str, task_dir: Path, proc: subprocess.Popen) -> None:
    """Record how the run ended, then stop calling it active."""
    code = proc.wait()
    with _STATE_LOCK:
        _ACTIVE.pop(task_id, None)
    if code not in (0, None) and not (task_dir / "research_stop.json").exists():
        try:
            recovered = recover_interrupted()
        except Exception:  # noqa: BLE001 - receipt below still records the exit
            recovered = {}
        if task_id in (recovered.get("requeued") or []):
            return
    receipt = {"task_id": task_id, "pid": proc.pid, "exit_code": code,
               "finished_at": time.time()}
    try:
        (task_dir / "ask_receipt.json").write_text(json.dumps(receipt, indent=2),
                                                   encoding="utf-8")
    except OSError:
        pass


def _chain_running(task_dir: Path) -> bool:
    """True when a `swarm_sequential` run on this task has not finished yet."""
    if not (task_dir / "seq.json").is_file():
        return False
    result = _read_json(task_dir / "result.json") or {}
    return str(result.get("status") or "") not in CHAIN_TERMINAL_STATUSES


def _result_running(task_dir: Path) -> bool:
    """True when any AC-mode task exists and has no terminal result.

    Reads the generic result status instead of one mode's list; a coordination
    board without a result is still an in-flight task-tree-coordinated run.
    """
    result = _read_json(task_dir / "result.json") or {}
    if result:
        return str(result.get("status") or "") not in RESULT_TERMINAL_STATUSES
    return (task_dir / "coordination" / "board.json").is_file()


def _tasktree_running(task_dir: Path) -> bool:
    return _result_running(task_dir)


def _apply_module():
    """`adverge.pipeline.apply`, with the package-layout fallback the tree uses."""
    try:
        from adverge.pipeline import apply as apply_mod
    except ImportError:  # pragma: no cover - package layout drift
        from peerforge.adverge.pipeline import apply as apply_mod  # type: ignore
    return apply_mod


# ── handlers ─────────────────────────────────────────────────────────────────


def h_research_modes(_body):
    """The modes a run can be started with, and what each one costs in agents.

    `min_agents` and the critique/revise flags come from the engine's own tables
    (`membership/policy.py`, `runner/engine.py`), so the composer cannot offer a mode
    the engine would refuse or describe it as something it is not.
    """
    try:
        from adverge.retrieval import ac, stage_modes
        from adverge.membership.policy import MODE_MIN_AGENTS
        from adverge.runner.engine import PLANS
    except ImportError:  # pragma: no cover
        from peerforge.adverge.retrieval import ac, stage_modes  # type: ignore
        from peerforge.adverge.membership.policy import MODE_MIN_AGENTS  # type: ignore
        from peerforge.adverge.runner.engine import PLANS  # type: ignore
    rows = []
    offered = set(_modes())
    for payload in modes_payload():
        if payload["id"] not in offered:
            continue
        mode = payload["id"]
        plan = PLANS.get(mode)
        rows.append(dict(
            payload,
            min_agents=int(MODE_MIN_AGENTS.get(mode, 1)),
            critique=bool(getattr(plan, "critique", False)),
            revise=bool(getattr(plan, "revise", False)),
            verify=bool(getattr(plan, "verify", False)),
            select=getattr(plan, "select", None),
            max_rounds=int(getattr(plan, "max_rounds", 1) or 1),
            roles=list(getattr(plan, "roles", ()) or ()),
            panel=ac.plan(mode),
            judge=ac.plan_judge(mode),
            default=mode == "swarm_convergence",
        ))
    return _ok({"default": "swarm_convergence", "modes": rows,
                "utility_default": False,
                "utility_calls": [
                    {"id": key, "description": value}
                    for key, value in sorted(ac.UTILITY_CALLS.items())
                ],
                "stages": [
                    row for row in stage_modes.stage_catalog(
                        "swarm_convergence", utility_enabled=False)
                    if row.get("control")
                ],
                "gates": [row for row in stage_modes.stage_catalog(
                    "swarm_convergence", utility_enabled=False)
                    if not row.get("control")]})


def h_research_ask(body):
    """Queue one paragraph as a run. Answers 202 with the id; never waits."""
    if not isinstance(body, dict):
        return _bad(["body"])
    fields: List[str] = []
    task = str(body.get("task") or "").strip()
    if not task:
        fields.append("task")
    elif len(task) > TASK_MAX_CHARS:
        fields.append("task:too_long:%d" % TASK_MAX_CHARS)
    modes = _modes()
    mode = str(normalize_mode(body.get("mode") or "swarm_convergence"))
    if mode not in modes:
        fields.append("mode:" + "|".join(modes))
    category = str(body.get("category") or "general")
    if not CATEGORY_RE.match(category):
        fields.append("category")
    agents = body.get("agents") or []
    if not isinstance(agents, list) or any(not isinstance(a, str) for a in agents):
        fields.append("agents")
    else:
        known = _roster_ids()
        if known is not None:
            unknown = [a for a in agents if a not in known]
            if unknown:
                fields.append("agents:" + ",".join(sorted(unknown)))
    # PART 400: the utility scope travels with the run. Absent means off; a
    # malformed value is refused before a task directory exists.
    scope = body.get("ac_scope")
    if scope is None:
        scope = {"utility": False}
    elif not isinstance(scope, dict):
        fields.append("ac_scope")
        scope = {"utility": False}
    else:
        unknown = sorted(set(scope) - {"utility"})
        if unknown:
            fields.append("ac_scope:" + ",".join(unknown))
        if not isinstance(scope.get("utility", False), bool):
            fields.append("ac_scope.utility")
        scope = {"utility": bool(scope.get("utility", False))}
    # PART 374: the ordered sequence is a separate field, never a reinterpreted
    # `agents`. Validated here, before a task directory exists, in the same
    # `fields` shape every other refused value uses.
    sequence: Optional[List[str]] = None
    if "sequence" in body:
        raw_sequence = body.get("sequence")
        if not isinstance(raw_sequence, list):
            fields.append("sequence")
        else:
            cleaned: List[str] = []
            for entry in raw_sequence:
                if not isinstance(entry, str) or not entry.strip():
                    fields.append("sequence")
                    break
                cleaned.append(entry.strip())
            else:
                sequence = cleaned
    if mode == SEQUENTIAL_MODE and agents:
        # `--sequence` is this mode's input; a submit that carries `agents`
        # instead is a conflict, not something to reinterpret.
        fields.append("agents")
    if sequence is not None and mode != SEQUENTIAL_MODE:
        fields.append("sequence:mode")
    # PART 373: the six run facts. Each is validated here, before a task
    # directory exists, so a refused value cannot leave half a run behind.
    try:
        source_types = validate_source_types(body.get("source_types")) \
            if body.get("source_types") else None
    except SourceTypeError as exc:
        fields.append(exc.field + ":" + exc.reason)
        source_types = None
    request_kwargs: Dict[str, Any] = dict(
        mode=mode, category=category, agents=list(agents),
        source_types=source_types,
        depth=body.get("depth"),
        breadth=body.get("breadth"),
        output_format=body.get("output_format"),
        run_mode=body.get("run_mode"),
        ac_scope=scope,
        stage_modes=body.get("stage_modes"),
        utility_modes=body.get("utility_modes"))
    if sequence is not None:
        request_kwargs["sequence"] = sequence
    try:
        options = normalize_request(**request_kwargs)
    except RequestError as exc:
        fields.append(exc.field + ":" + exc.reason)
        options = None
    plan = body.get("plan")
    if plan is not None:
        try:
            plan = validate_plan(plan)
        except PlanError as exc:
            fields.append("plan." + exc.field + ":" + exc.reason)
    if fields:
        return _bad(fields)

    if not _research_enabled():
        # A run that would report `phase: absent` is refused here instead of being
        # queued and looking broken a second later.
        return _refuse(409, "research_disabled")
    # A run over the curated shelf dispatches no model provider: the library
    # adapter reads local text. Requiring a provider key for it would refuse a
    # run that cannot use one, which is the "no usable key" gate applied to the
    # wrong surface. Every other selection keeps the gate.
    local_only = bool(source_types) and set(source_types) <= {"library", "user_documents"}
    if not local_only:
        facts = _key_facts()
        if facts["configured"] and not facts["usable"]:
            return _refuse(409, "provider_key_missing", facts["missing_env"])

    key = str(body.get("idempotency_key") or "")
    digest = "%s|%s|%s|%s|%s|%s|%s" % (
        mode, task, ",".join(source_types or []),
        (options or {}).get("run_mode", "live"),
        ",".join(sequence or []),
        json.dumps((options or {}).get("stage_modes") or {}, sort_keys=True),
        json.dumps((options or {}).get("utility_modes") or {}, sort_keys=True))
    now = time.time()
    with _STATE_LOCK:
        if key and key in _IDEMPOTENT:
            seen = _IDEMPOTENT[key]
            return 200, {"status": 200, "payload": {
                "task_id": seen["task_id"], "status": "submitted",
                "idempotent_replay": True}}
        for seen in _IDEMPOTENT.values():
            if (not key and seen.get("digest") == digest
                    and now - float(seen.get("at") or 0) <= DEDUPE_WINDOW_SECONDS):
                return 200, {"status": 200, "payload": {
                    "task_id": seen["task_id"], "status": "submitted",
                    "idempotent_replay": True}}
        running = active_run()
        if running is None and _ACTIVE:
            # The subprocess writes its lock a few milliseconds after it starts. Measured
            # in the browser: a second ask in that window was accepted and two loops ran at
            # once. A run this console spawned is active before its lock exists.
            task_id = next(iter(_ACTIVE))
            running = {"task_id": task_id}
        if running is not None:
            return _refuse(409, "run_active", [str(running.get("task_id"))])

    try:
        from adverge.retrieval.cli import _submit_task
    except ImportError:  # pragma: no cover
        from peerforge.adverge.retrieval.cli import _submit_task  # type: ignore
    receipt = _submit_task(task, mode, list(agents), None, options=options)
    task_id = receipt["task_id"]
    task_dir = Path(receipt["task_dir"])
    try:
        if plan is not None:
            from adverge.retrieval.plan import save_plan
            save_plan(task_dir, plan)
            options["plan"] = plan
        else:
            from adverge.retrieval.plan import defaults_plan, save_plan
            defaults = defaults_plan(
                task, category,
                source_types=options.get("source_types"),
                depth=options.get("depth"),
                breadth=options.get("breadth"),
                output_format=options.get("output_format"))
            save_plan(task_dir, defaults)
        existing = {}
        try:
            existing = json.loads((task_dir / "research_request.json")
                                  .read_text(encoding="utf-8")) or {}
        except (OSError, ValueError):
            existing = {}
        record = request_mod.normalize(**options)
        for field in ("origin", "requested_at", "attached_at"):
            if field in existing:
                record[field] = existing[field]
        (task_dir / "research_request.json").write_text(
            json.dumps(record, indent=2), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001 - a missing record is recoverable
        try:
            (task_dir / "request_error.txt").write_text(str(exc), encoding="utf-8")
        except OSError:
            pass
    try:
        proc = _spawn(task_id, task_dir, mode, category, list(agents),
                      sequence=sequence)
    except Exception as exc:  # spawn failed: say so, keep the evidence
        try:
            (task_dir / "ask_receipt.json").write_text(json.dumps(
                {"task_id": task_id, "spawn_failed": str(exc),
                 "finished_at": time.time()}, indent=2), encoding="utf-8")
        except OSError:
            pass
        return _refuse(503, "spawn_failed", [str(exc)])
    with _STATE_LOCK:
        _ACTIVE[task_id] = {"pid": proc.pid, "started_at": time.time(),
                            "mode": mode, "category": category}
        _IDEMPOTENT[key or ("auto-" + uuid.uuid4().hex)] = {
            "task_id": task_id, "digest": digest, "at": time.time()}
    return 202, {"status": 202, "payload": {
        "task_id": task_id, "status": "submitted",
        "task_dir": str(task_dir), "log": str(task_dir / "run.log"),
        "mode": mode, "category": category}}


def h_research_stop(body):
    """Halt a run at its own checkpoint — the file the loop reads, not a signal."""
    if not isinstance(body, dict) or not body.get("task_id"):
        return _bad(["task_id"])
    task_id = str(body.get("task_id"))
    if not TASK_ID_RE.match(task_id):
        return _refuse(400, "invalid_task_id", ["task_id"])
    task_dir = _tasks_dir() / task_id
    if not task_dir.is_dir():
        return _refuse(404, "unknown_task", [task_id])
    state = _read_json(task_dir / "research_session.json") or {}
    phase = str(state.get("phase") or "absent")
    # A run this console has just spawned may not have written its session file yet
    # (the subprocess is milliseconds old). It is still stoppable: the stop file is
    # checked by the loop's first round, so honour it instead of answering 409.
    with _STATE_LOCK:
        spawned = task_id in _ACTIVE
    # A `swarm_sequential` task has no research_session.json: its liveness is
    # `seq.json` without a terminal `result.json` status. It stops the same way
    # — `research_stop.json` is what the chain checks at its step boundary.
    if (phase in TERMINAL_PHASES and not spawned
            and not _lock_is_live(task_dir / "research.lock")
            and not _chain_running(task_dir)
            and not _result_running(task_dir)):
        return _refuse(409, "not_running", [phase])
    try:
        (task_dir / "research_stop.json").write_text(
            json.dumps({"requested_at": time.time(), "reason": "operator"}, indent=2),
            encoding="utf-8")
    except OSError as exc:
        return _refuse(500, "state_unwritable", [str(exc)])
    return _ok({"stopped": True, "task_id": task_id,
                "note": "the round loop halts with operator_stop"})


#: HTTP status per apply refusal. "Nothing to apply" is a 404 (the task exists
#: but has no applicable winner); a bad body is a 400; every other precondition
#: makes the fast-forward unsafe, which is a 409 conflict with the tree state.
APPLY_HTTP_STATUS = {
    "E_SEQ_NOTHING_TO_APPLY": 404,
    "E_SEQ_BAD_CONFIG": 400,
}


def h_research_apply(body):
    """Fast-forward a finished chain's winner into the operator's branch.

    The five §6.8.1 preconditions and `git merge --ff-only` live in
    `adverge/pipeline/apply.py`; this handler validates the body, calls it, and
    maps a refusal to a 4xx with the named `E_SEQ_*` code — never a 200 whose
    payload quietly rewrites a refusal as success.
    """
    if not isinstance(body, dict):
        return _bad(["body"])
    fields: List[str] = []
    task_id = str(body.get("task_id") or "").strip()
    if not task_id or not TASK_ID_RE.match(task_id):
        fields.append("task_id")
    delete_branch = body.get("delete_branch")
    if delete_branch is not None and not isinstance(delete_branch, bool):
        fields.append("delete_branch")
    if fields:
        return _bad(fields)
    keep_branch = None if delete_branch is None else (not delete_branch)
    try:
        module = _apply_module()
    except Exception as exc:  # noqa: BLE001 - the route must answer, never raise
        return _refuse(503, "apply_unavailable", [str(exc)])
    try:
        result = module.apply(task_id, tasks_dir=_tasks_dir(),
                              keep_branch=keep_branch)
    except module.ApplyRefusal as exc:
        status = APPLY_HTTP_STATUS.get(exc.code, 409)
        return status, {"status": status, "payload": dict(
            exc.to_payload(), task_id=task_id, status="refused")}
    except module.ApplyError as exc:
        return 500, {"status": 500, "payload": {
            "applied": False, "task_id": task_id, "status": "error",
            "error": {"code": "E_SEQ_GIT_VIOLATION", "message": str(exc)}}}
    except Exception as exc:  # noqa: BLE001 - the route must answer, never raise
        return _refuse(500, "apply_failed", [str(exc)])
    return _ok({"applied": True,
                "task_id": task_id,
                "commit": result.get("apply_commit"),
                "branch_deleted": not bool(result.get("kept_branch")),
                "branch": result.get("branch"),
                "operator_branch": result.get("operator_branch"),
                "apply_json": result.get("apply_json"),
                "message": "fast-forwarded %s to %s" % (
                    result.get("operator_branch"), result.get("apply_commit"))})


ROUTES_EXTENSION = {
    "research/ask": {"method": "POST",
                     "path": "/api/v3/research/ask",
                     "handler": h_research_ask},
    "research/modes": {"method": "GET",
                       "path": "/api/v3/research/modes",
                       "handler": h_research_modes},
    "research/stop": {"method": "POST",
                      "path": "/api/v3/research/stop",
                      "handler": h_research_stop},
    "research/apply": {"method": "POST",
                       "path": "/api/v3/research/apply",
                       "handler": h_research_apply},
}
