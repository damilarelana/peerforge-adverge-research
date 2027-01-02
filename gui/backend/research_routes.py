#!/usr/bin/env python3
"""Deep-research API for the stdlib GUI router (PART 339 §339.22).

`gui/backend/main.py` is a stdlib-only router: each handler takes a parsed JSON
body (or None) and returns `(status, payload)`. This module supplies the
research routes in that shape and exports `ROUTES_EXTENSION`, which `main.py`
merges into `ROUTES`.

Contract notes, each a deliberate choice:

* **No query parsing.** This router strips a query string before dispatch, so a
  filter that needs an argument is a POST body. `GET /api/v3/research/status`
  answers the latest session; `POST /api/v3/research/status {"task_id": ...}`
  answers that task. Both call the same handler.
* **No literal.** A fresh install answers `{"phase": "absent", "session": null}`.
  A value that was not read is never guessed.
* **`items` carries the state.** `main.panel_items` passes an `items` list
  through untouched, so `{"items": [state]}` is the honest way to send the
  structured state to the panel over the existing stream.
"""

from __future__ import annotations

import json
from pathlib import Path

try:
    from adverge.retrieval import progress as research_progress
except ImportError:  # pragma: no cover - package layout drift
    from peerforge.adverge.retrieval import progress as research_progress  # type: ignore

TASKS_DIR = Path("tasks")
PATTERN_DIR = Path("adverge/retrieval/pattern_data")
BLIND_SPOT_DIR = Path("adverge/retrieval/blind_spots")
MAGERO_STATE = Path("adverge/retrieval/magero_state.json")


def _magero_state_path() -> Path:
    """The state file, honouring `ADVERGE_STATE_DIR`; default unchanged."""
    try:
        from adverge.retrieval.magero import state_path
    except ImportError:  # pragma: no cover - package layout drift
        return MAGERO_STATE
    return state_path()


CONFIG_PATH = Path("adverge/config.json")

HALT_REPAIRS = {
    "budget": "increase the budget, then resume",
    "timeout": "resume",
    "corrupt_session": "edit the question and start a new run",
    "locked": "release the lock, then resume",
    "blind_spot": "edit the question or allow a high-confidence blind spot",
    "no_viable_path": "edit the question",
    "operator_stop": "resume when ready",
    # Never "the sources failed": this one means the code did. The repair is the
    # exception in `research_session.json -> error`, and §339.35's probes are how
    # it is reproduced.
    "internal_error": "read `error` in the session and run `doctor --probes`",
    "auto_kill": "start a new run, or raise retrieval.budget.auto_kill_seconds",
}


def _tasks_dir() -> Path:
    """The one tasks root (`session.tasks_root`), so the panel, the CLI and the
    run record cannot disagree about where a session lives.

    The earlier draft imported `find_tasks_root` from
    `adverge.observability.run_record`; no module in this document defines that
    function, so every call fell through to a cwd-relative default and the
    panel could show a different task than the CLI."""
    try:
        from adverge.retrieval.session import tasks_root

        return tasks_root()
    except Exception:
        return TASKS_DIR


def _ok(payload: dict) -> tuple:
    return 200, {"status": 200, "payload": payload}


def _bad(fields: list, reason: str = "validation_failed") -> tuple:
    return 400, {"status": 400, "error": reason, "fields": list(fields)}


def _session_path(task_id: str) -> Path:
    return _tasks_dir() / str(task_id) / "research_session.json"


def _latest_session_path() -> Path | None:
    tasks = _tasks_dir()
    if not tasks.exists():
        return None
    candidates = [p for p in tasks.glob("*/research_session.json")]
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)


def _latest_chain_path() -> Path | None:
    """The newest chain task's `result.json`, or None.

    A chain runs through the AC engine, not the deep-research loop, so it writes
    `result.json` and `seq.json` but no `research_session.json`. Without this a
    chain started from the CLI is invisible in the Research destination after a
    reload: `runs/status` sees it, the reader the strip polls does not. The
    caller compares mtimes so a chain is only "latest" when it really is.
    """
    tasks = _tasks_dir()
    if not tasks.exists():
        return None
    candidates = []
    for path in tasks.glob("*/result.json"):
        try:
            record = _read_json(path) or {}
        except Exception:  # noqa: BLE001 - an unreadable record is not a candidate
            continue
        if isinstance(record, dict) and record.get("mode") == "swarm_sequential":
            candidates.append(path)
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)


def _latest_tasktree_path() -> Path | None:
    """The newest Task Tree run's `result.json`, or None."""
    tasks = _tasks_dir()
    if not tasks.exists():
        return None
    candidates = []
    for path in tasks.glob("*/result.json"):
        try:
            record = _read_json(path) or {}
        except Exception:  # noqa: BLE001 - an unreadable record is not a candidate
            continue
        if isinstance(record, dict) and record.get("mode") == "swarm_tasktree":
            candidates.append(path)
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)


def _tasktree_summary(task_dir: Path) -> dict | None:
    """The Task Tree run record as the Research status surface reads it."""
    result = _read_json(Path(task_dir) / "result.json") or {}
    if not isinstance(result, dict) or result.get("mode") != "swarm_tasktree":
        return None
    tree = result.get("task_tree") if isinstance(result.get("task_tree"), dict) else {}
    tree = dict(tree)
    tree.setdefault("lead", result.get("lead"))
    tree.setdefault("helpers", list(result.get("helpers") or []))
    progress = tree.get("progress") if isinstance(tree.get("progress"), dict) else {}
    running = str(result.get("status") or "") in ("running", "queued")
    status = str(result.get("status") or "")
    return {
        "mode": "swarm_tasktree",
        "status": status,
        "verdict": str(result.get("verdict") or ""),
        "error": result.get("error"),
        "reason": result.get("reason") or "",
        "requires_decision": bool(result.get("requires_decision")),
        "lead": result.get("lead") or "",
        "helpers": list(result.get("helpers") or []),
        "roles": dict(result.get("roles") or {}),
        "calls_count": result.get("calls_count"),
        "progress": progress,
        "task_tree": tree,
        "final_output": result.get("final_output") or "",
        "board_path": result.get("board_path") or "",
        "coordination": result.get("coordination"),
        "agent_plan": result.get("agent_plan"),
        "running": running or status not in ("completed", "failed", "exhausted",
                                             "parked"),
    }


def _phased_summary(task_dir: Path) -> dict | None:
    """The phased run record, from result.json or its report artifact.

    Phased runs (general or pattern) write result.json now; older task
    directories only have phases/report.json or pattern/<id>/report.json.
    Reading all three keeps the TUI PhaseTimeline and status surface working
    when the operator switches the swarm mode.
    """
    task_dir = Path(task_dir)
    source = "result.json"
    doc = _read_json(task_dir / "result.json")
    if not isinstance(doc, dict):
        candidates = [task_dir / "phases" / "report.json"]
        try:
            candidates.extend(sorted((task_dir / "pattern").glob("*/report.json"))[:4])
        except OSError:
            pass
        doc = None
        for candidate in candidates:
            data = _read_json(candidate)
            if isinstance(data, dict):
                doc = data
                source = str(candidate.relative_to(task_dir))
                break
    if not isinstance(doc, dict):
        return None
    mode = str(doc.get("mode") or ("swarm_phased" if source != "result.json" else ""))
    if mode and mode != "swarm_phased":
        return None
    phased = doc.get("phased") if isinstance(doc.get("phased"), dict) else {}
    if not phased:
        keys = ("explorers", "team", "rounds", "attempts", "max_retries",
                "verdict", "reason", "archive", "attempt_rows", "phase_calls",
                "calls", "call_count", "pattern", "pattern_name", "retries",
                "unresolved", "final_output", "report_path")
        phased = {key: doc[key] for key in keys if key in doc}
    if not phased and mode != "swarm_phased":
        return None
    if doc.get("verdict") is not None:
        phased.setdefault("verdict", doc.get("verdict"))
    if doc.get("reason"):
        phased.setdefault("reason", doc.get("reason"))
    if doc.get("final_output"):
        phased.setdefault("final_output", doc.get("final_output"))
    report_path = phased.get("report_path") or doc.get("pattern_report")
    if not report_path and source != "result.json":
        report_path = str(task_dir / source)
    return {
        "mode": "swarm_phased",
        "status": doc.get("status") or phased.get("status"),
        "verdict": doc.get("verdict") or phased.get("verdict"),
        "reason": doc.get("reason") or phased.get("reason"),
        "final_output": doc.get("final_output") or phased.get("final_output"),
        "report_path": report_path,
        "phased": phased,
    }


def _latest_phased_task() -> tuple[Path, float] | None:
    """Newest task directory carrying phased output, with its mtime."""
    tasks = _tasks_dir()
    if not tasks.exists():
        return None
    best: tuple[Path, float] | None = None
    candidates: list[tuple[Path, Path]] = []
    for path in tasks.glob("*/result.json"):
        record = _read_json(path)
        if isinstance(record, dict) and record.get("mode") == "swarm_phased":
            candidates.append((path.parent, path))
    for path in tasks.glob("*/phases/report.json"):
        candidates.append((path.parent.parent, path))
    try:
        for path in tasks.glob("*/pattern/*/report.json"):
            candidates.append((path.parents[2], path))
    except OSError:
        pass
    for task_dir, artifact in candidates:
        try:
            mtime = artifact.stat().st_mtime
        except OSError:
            continue
        if best is None or mtime > best[1]:
            best = (task_dir, mtime)
    return best


def _engine_summary(task_dir: Path) -> dict | None:
    """A generic AC-engine result.json record (rounds lane modes)."""
    doc = _read_json(Path(task_dir) / "result.json")
    if not isinstance(doc, dict):
        return None
    mode = str(doc.get("mode") or "")
    if not mode or mode in ("swarm_sequential", "swarm_tasktree", "swarm_phased"):
        return None
    return {
        "mode": mode,
        "status": doc.get("status"),
        "verdict": doc.get("verdict"),
        "rounds": doc.get("rounds"),
        "run_class": doc.get("run_class"),
        "final_output": doc.get("final_output") or "",
        "error": doc.get("error"),
        "reason": doc.get("reason") or "",
    }


def _latest_engine_task() -> tuple[Path, float] | None:
    """Newest task directory with an engine (non-chain/phased/tree) result."""
    tasks = _tasks_dir()
    if not tasks.exists():
        return None
    best: tuple[Path, float] | None = None
    for path in tasks.glob("*/result.json"):
        if _engine_summary(path.parent) is None:
            continue
        try:
            mtime = path.stat().st_mtime
        except OSError:
            continue
        if best is None or mtime > best[1]:
            best = (path.parent, mtime)
    return best


def _current_round(state: dict):
    max_round = None
    for sub in state.get("sub_questions", []):
        for rd in sub.get("rounds", []):
            if rd.get("status") == "complete":
                max_round = max(max_round or 0, rd.get("round", 0))
    return max_round


def _count_records(state: dict) -> int:
    return sum(len(rd.get("records", []))
               for sub in state.get("sub_questions", [])
               for rd in sub.get("rounds", []))


def _refutation_state(state: dict) -> str:
    for sub in state.get("sub_questions", []):
        for rd in sub.get("rounds", []):
            if rd.get("round") == 3:
                if rd.get("status") == "complete":
                    return "done_no_contrary" if not rd.get("contradicts") else "done"
                return "running"
    return "not_run"


def _read_json(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def _observatory_summary() -> dict:
    if not PATTERN_DIR.exists():
        return {"patterns": 0, "latest_at": None}
    files = sorted(PATTERN_DIR.glob("*.json"))
    latest = None
    if files:
        latest = max(f.stat().st_mtime for f in files)
    return {"patterns": len(files), "latest_at": latest}


def _blind_spot_summary() -> dict:
    regions = []
    if BLIND_SPOT_DIR.exists():
        for f in sorted(BLIND_SPOT_DIR.glob("*.json")):
            d = _read_json(f)
            if not isinstance(d, dict):
                continue
            regions.append({"region_id": d.get("region_id"),
                            "failure_type": d.get("failure_type"),
                            "count": d.get("count", 0)})
    regions.sort(key=lambda r: (-r.get("count", 0), str(r.get("region_id"))))
    return {"regions": regions[:50], "refuse": _refuse_flag()}


def _refuse_flag() -> bool:
    cfg = _read_json(CONFIG_PATH) or {}
    return bool(cfg.get("retrieval", {}).get("blind_spots", {})
                .get("refuse_on_high_confidence", False))


def _profile() -> str:
    cfg = _read_json(CONFIG_PATH) or {}
    return str(cfg.get("retrieval", {}).get("profile", "general"))


def _magero_summary() -> dict:
    magero = {"phase": "blind", "sessions_since_rotate": 0,
              "cycle_length": 10, "degraded": False}
    state = _read_json(_magero_state_path())
    if isinstance(state, dict):
        magero.update({k: state[k] for k in
                       ("phase", "sessions_since_rotate", "cycle_length")
                       if k in state})
    cfg = _read_json(CONFIG_PATH) or {}
    retrieval = cfg.get("retrieval", {})
    magero["cycle_length"] = int(
        retrieval.get("magero", {}).get("cycle_length",
                                        magero.get("cycle_length", 10)))
    magero["degraded"] = not (
        retrieval.get("observatory", {}).get("enabled", True)
        and retrieval.get("blind_spots", {}).get("enabled", True))
    return magero


#: Chain statuses that mean the run has stopped (§6.8). A `seq.json` without
#: one of these — and without a `result.json` — is a step in flight.
CHAIN_TERMINAL_STATUSES = ("completed", "no_lift", "no_improvement", "skipped",
                           "aborted", "failed", "interrupted")

CHAIN_SUMMARY_KEYS = ("mode", "status", "stop_reason", "steps", "winner", "promoted",
                      "spawned_harnesses", "skipped_harnesses", "spawned_count",
                      "skipped_count", "pool_size", "sequence_length",
                      "sequence", "branch", "contract_sha256", "error",
                      "failed_step")


def _first_present(*values):
    """The first value that is not absent-empty; `0` and `False` are values."""
    for value in values:
        if value is None or value == "" or value == [] or value == {}:
            continue
        return value
    return None


def _harness_count(value, steps, predicate) -> int:
    """A spawn/skip count from a chain record that holds a count *or* names.

    The records the chain writes carry counts (`spawned_harnesses: 2`,
    T-SEQ-31 / plan §6.12), while older fixtures and the console's own tests
    carry name lists. Both are read; when the record omits the key the count is
    derived from the authoritative step array rather than printed as a zero.
    """
    if isinstance(value, bool):  # bool is an int subclass; never a count
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, list):
        return len(value)
    if value is None:
        return sum(1 for step in steps
                   if isinstance(step, dict) and predicate(step))
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _chain_summary(task_dir: Path) -> dict | None:
    """The chain's step list and status, read from its own records (§6.12).

    `seq.json` names the mode; `handoff.json` is the authoritative step array;
    `result.json` is the run record. Reading `handoff.json` directly when
    `seq.json` says `swarm_sequential` is the plan's rule: there is no second
    summary to drift.
    """
    seq_data = _read_json(Path(task_dir) / "seq.json")
    result = _read_json(Path(task_dir) / "result.json") or {}
    handoff = _read_json(Path(task_dir) / "seq" / "handoff.json") or {}
    # A launch refusal returns before the snapshot exists (`seq.json`), but the
    # run record still names the mode and the status. The surface must show that
    # refusal, not "absent": the operator asked for a chain and it was refused.
    mode = (seq_data or {}).get("mode") if isinstance(seq_data, dict) else None
    if mode != "swarm_sequential":
        mode = result.get("mode") or handoff.get("mode")
    if mode != "swarm_sequential":
        return None
    seq = seq_data if isinstance(seq_data, dict) else {}
    status = _first_present(result.get("status"), handoff.get("status"),
                            seq.get("status"))
    steps = _first_present(handoff.get("steps"), result.get("steps")) or []
    spawned = _first_present(result.get("spawned_harnesses"),
                             handoff.get("spawned_harnesses"),
                             seq.get("spawned_harnesses"))
    skipped = _first_present(result.get("skipped_harnesses"),
                             handoff.get("skipped_harnesses"),
                             seq.get("skipped_harnesses"))
    sequence = seq.get("sequence") or []
    steps = steps if isinstance(steps, list) else []
    spawned_count = _harness_count(spawned, steps,
                                   lambda step: bool(step.get("spawned")))
    skipped_count = _harness_count(
        skipped, steps, lambda step: step.get("decision") == "skipped")
    # §6.6.1: the strip shows a named failure, not just a status. The chain's
    # `error` object carries the `E_SEQ_*` code; `failed_step` is the step whose
    # decision is `failed` (a step that failed after spawning is a step fact,
    # not the chain's `error`).
    failed_step = None
    for step in steps:
        if isinstance(step, dict) and step.get("decision") == "failed":
            failed_step = step
            break
    summary = {
        "mode": "swarm_sequential",
        "status": status,
        "stop_reason": _first_present(handoff.get("stop_reason"),
                                      result.get("stop_reason")),
        "error": _first_present(result.get("error"), handoff.get("error"),
                                seq.get("error")),
        "failed_step": failed_step,
        "steps": steps,
        "winner": None,
        "promoted": _first_present(result.get("promoted"), result.get("winner"),
                                   handoff.get("promoted"), handoff.get("winner"),
                                   seq.get("promoted"), seq.get("winner")),
        # §6.12 records counts, not name lists: pass the recorded value through
        # (a reader that wants names uses `steps`) and publish the derived
        # counts so a real two-harness run never displays as zero/empty.
        "spawned_harnesses": spawned if spawned is not None else [],
        "skipped_harnesses": skipped if skipped is not None else [],
        "spawned_count": spawned_count,
        "skipped_count": skipped_count,
        "pool_size": _first_present(result.get("pool_size"),
                                    handoff.get("pool_size"), seq.get("pool_size")),
        "sequence_length": _first_present(seq.get("sequence_length"),
                                          len(sequence) or None),
        "sequence": sequence if isinstance(sequence, list) else [],
        "branch": _first_present(result.get("branch"), seq.get("branch")),
        "contract_sha256": _first_present(seq.get("contract_sha256"),
                                          result.get("contract_sha256")),
        "task_dir": str(task_dir),
        "running": status not in CHAIN_TERMINAL_STATUSES,
    }
    return summary


def _state_for(task_id: str, path: Path) -> dict:
    """One session file as the panel's state, including the three compounding
    readings. The readings live *inside* the state because the panel stream
    forwards only `panel_items(payload)`, which returns the `items` list; a
    reading kept as a sibling of `items` would never reach the renderer."""
    state = _read_json(path)
    if not isinstance(state, dict):
        corrupt = {"phase": "error", "session": task_id,
                   "error": "corrupt_session",
                   "repair": HALT_REPAIRS["corrupt_session"],
                   "observatory": _observatory_summary(),
                   "blind_spots": _blind_spot_summary(),
                   "magero": _magero_summary()}
        corrupt["pipeline"] = research_progress.derive(path.parent, corrupt)
        return corrupt
    phase = state.get("phase", "absent")
    out = {
        "phase": phase,
        "session": task_id,
        "round": _current_round(state),
        "records": _count_records(state),
        "budget_used_usd": (state.get("budget") or {}).get("usd", 0.0),
        # A run with no declared price has no measured spend; the panel prints
        # the sentence, never "$0.0000" (PART 333 §333.5).
        "budget_measured": bool(state.get("budget_measured", False)),
        "refutation": _refutation_state(state),
        "magero_phase": state.get("magero_phase", "blind"),
        # The run's own chosen profile, not the config default: a general
        # question uses the general weighting even when the file names another
        # profile, and the panel must print what the run used.
        "profile": state.get("profile") or _profile(),
        "blind_spot_warning": state.get("blind_spot_warning"),
        "blind_spot_message": state.get("blind_spot_message"),
        "halted_reason": state.get("halted_reason"),
        "failure": state.get("failure"),
        # The machine token the loop recorded. `error` states print it verbatim
        # (research-panel.js), and dropping it here left the panel saying
        # "Error" with nothing to act on — measured in the browser, 2026-11-05.
        "error": state.get("error"),
        "conflicts": len(state.get("conflicts", [])),
        "observatory_phase": state.get("observatory", "pending"),
        "saturated_round": state.get("saturated_round"),
        # PART 373: the six facts the run was started with, and the provenance
        # artifacts it produced. A console that cannot tell which plan produced
        # a report is showing a result it cannot attribute.
        "plan_version": state.get("plan_version"),
        "source_types": state.get("source_types"),
        "run_mode": state.get("run_mode", "live"),
        "output_format": state.get("output_format", "prose"),
        "depth": state.get("depth", "standard"),
        "interventions": list(state.get("interventions") or []),
        "report_available": (path.parent / "report.json").exists(),
        "claims_path": state.get("claims_path"),
        "verification_path": state.get("verification_path"),
        "report_counts": state.get("report_counts"),
        "report_error": state.get("report_error"),
        "stage": state.get("stage"),
        "observatory": _observatory_summary(),
        "blind_spots": _blind_spot_summary(),
        "magero": _magero_summary(),
    }
    # PART 385: the pipeline is derived from the session and the artifacts it
    # wrote, so the status frame and a reloaded page cannot disagree about which
    # stage a run reached.
    out["pipeline"] = research_progress.derive(path.parent, state)
    if phase == "halted":
        out["repair"] = HALT_REPAIRS.get(state.get("halted_reason") or "", "resume")
    chain = _chain_summary(path.parent)
    if chain is not None:
        out["chain"] = chain
    return out


ARTIFACT_NAMES = ("report.md", "research_report.md", "final.md")


def _provider_facts() -> dict:
    """The six provider facts the hub reads, each either read or absent.

    Cheap enough for the status poll: one records file and the matrix state the
    provider page already builds. A store that cannot be read leaves the keys out
    rather than reporting zeros (PART 350: an absent count is not a zero).
    """
    facts: dict = {}
    try:
        from adverge.matrix.cells import ROSTER, MatrixState
        from adverge.config.loader import load_global_config
        cfg = load_global_config() or {}
        state = MatrixState.from_config(cfg)
        cells = list(state.cells())
        facts["providers_roster"] = len(ROSTER)
        # A matrix with no saved cells has nothing to switch: reporting "0 enabled"
        # would read as "nothing can run" beside six schedulable harnesses. The count
        # is published only when cells exist.
        if cells:
            facts["providers_enabled"] = sum(1 for cell in cells if bool(cell.enabled))
        try:
            from providers_routes import provider_status
        except ImportError:  # package layout
            from gui.backend.providers_routes import provider_status
        facts["providers_schedulable"] = int(
            (provider_status(cfg).get("totals") or {}).get("schedulable", 0))
    except Exception:
        pass
    try:
        from adverge.routing import provider_store
        records = provider_store.effective_records()
        declared = [str(r.get("api_key_env") or "") for r in records
                    if r.get("api_key_env")]
        missing = 0
        for record in records:
            try:
                if str(provider_store.key_state(record).get("state")) == "missing":
                    missing += 1
            except Exception:
                continue
        facts["providers_configured"] = len(records)
        facts["providers_keys_declared"] = len(set(declared))
        facts["providers_missing_key"] = missing
    except Exception:
        pass
    return facts


def _newest_session_run() -> dict:
    """The newest terminal session, as the hub's `last_run` — or {} when none."""
    root = _tasks_dir()
    try:
        sessions = sorted(root.glob("*/research_session.json"),
                          key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return {}
    for path in sessions:
        state = _read_json(path)
        if not isinstance(state, dict):
            continue
        phase = str(state.get("phase") or "")
        if phase not in ("completed", "failed", "halted", "error"):
            continue
        task_id = path.parent.name
        row = {"task_id": task_id, "status": phase,
               "finished_at": state.get("updated_at")}
        for name in ARTIFACT_NAMES:
            candidate = path.parent / name
            if candidate.exists():
                row["artifact"] = str(candidate)
                break
        return row
    return {}


def _hub_context(task_id, state: dict) -> dict:
    """The twelve facts `shell.js` maps onto the research destination.

    Before PART 365 none of them was produced by any route, so the hub could never
    advance a step or print the missing-key warning: `num(absent)` is 0 and the panel
    looked honest while being decorative. Each field here is read, never defaulted;
    a fact this console cannot read is left out.
    """
    ctx: dict = {}
    # The raw session file, not the panel's transformed state: `question` and `records`
    # are what the file holds, and the panel's copy has already reduced `records` to a
    # count.
    raw = _read_json(_session_path(task_id)) if task_id else None
    session = raw if isinstance(raw, dict) else (state if isinstance(state, dict) else {})
    question = str(session.get("question") or "").strip()
    if not question and task_id:
        task_file = _tasks_dir() / str(task_id) / "task.md"
        try:
            question = task_file.read_text(encoding="utf-8").strip()
        except OSError:
            question = ""
    ctx["prompt_present"] = bool(question)
    if task_id:
        request = _read_json(_tasks_dir() / str(task_id) / "research_request.json")
        if isinstance(request, dict) and request.get("mode"):
            from adverge.modes.aliases import normalize_mode

            ctx["mode"] = str(normalize_mode(request["mode"]))
    if "mode" not in ctx and isinstance(state, dict) and state.get("mode"):
        ctx["mode"] = str(state.get("mode"))
    try:
        from ask_routes import active_run
    except ImportError:
        try:
            from gui.backend.ask_routes import active_run
        except Exception:
            active_run = None
    if active_run is not None:
        running = active_run()
        if running:
            ctx["active_run"] = str(running.get("task_id"))
    last = _newest_session_run()
    if last:
        ctx["last_run"] = last
        if last.get("artifact"):
            ctx["final_artifact"] = last["artifact"]
    records = session.get("records")
    if isinstance(records, list):
        ctx["reference_count"] = len(records)
    elif isinstance(records, int):
        ctx["reference_count"] = records
    ctx.update(_provider_facts())
    return ctx


def h_research_status(body):
    """The latest session (body None) or one task's session (body task_id)."""
    task_id = body.get("task_id") if isinstance(body, dict) else None
    tasktree = None
    phased = None
    engine = None
    if task_id:
        path = _session_path(task_id)
        tasktree = _tasktree_summary(_tasks_dir() / str(task_id))
    else:
        path = _latest_session_path()
        chain_path = _latest_chain_path()
        tasktree_path = _latest_tasktree_path()
        phased_hit = _latest_phased_task()
        engine_hit = _latest_engine_task()
        # The newest recorded run wins, whether it is a deep-research session,
        # a sequential chain, a Task Tree or a phased run; a stale result must
        # not shadow a newer run of another kind. Engine-run tasks have no
        # research_session.json, so `path` keeps the task directory name and
        # the missing-session branch below reports the engine status.
        chosen = path
        chosen_kind = "session"
        chosen_mtime = None
        if chosen is not None:
            try:
                chosen_mtime = chosen.stat().st_mtime
            except OSError:
                chosen_mtime = None
        for kind, candidate in (("chain", chain_path), ("tasktree", tasktree_path)):
            if candidate is None:
                continue
            try:
                candidate_mtime = candidate.stat().st_mtime
            except OSError:
                continue
            if chosen is None or chosen_mtime is None or candidate_mtime > chosen_mtime:
                chosen = candidate
                chosen_kind = kind
                chosen_mtime = candidate_mtime
        if phased_hit is not None:
            phased_dir, phased_mtime = phased_hit
            if chosen is None or chosen_mtime is None or phased_mtime > chosen_mtime:
                chosen = phased_dir / "research_session.json"
                chosen_kind = "phased"
                chosen_mtime = phased_mtime
        if engine_hit is not None:
            engine_dir, engine_mtime = engine_hit
            if chosen is None or chosen_mtime is None or engine_mtime > chosen_mtime:
                chosen = engine_dir / "research_session.json"
                chosen_kind = "engine"
                chosen_mtime = engine_mtime
        if chosen_kind in ("chain", "tasktree", "phased", "engine"):
            path = chosen.parent / "research_session.json"
        if chosen_kind == "tasktree":
            tasktree = _tasktree_summary(chosen.parent)
        elif chosen_kind == "phased":
            phased = _phased_summary(chosen.parent)
        elif chosen_kind == "engine":
            engine = _engine_summary(chosen.parent)
        task_id = path.parent.name if path is not None else None
    chain = _chain_summary(_tasks_dir() / str(task_id)) if task_id else None
    if tasktree is None and task_id and not path.exists():
        tasktree = _tasktree_summary(_tasks_dir() / str(task_id))
    if (phased is None and tasktree is None and chain is None and engine is None
            and task_id and not path.exists()):
        phased = _phased_summary(_tasks_dir() / str(task_id))
        if phased is None:
            engine = _engine_summary(_tasks_dir() / str(task_id))
    if path is None or not path.exists() or task_id is None:
        state = {"phase": "absent", "session": task_id,
                 "profile": _profile(), "budget_measured": False,
                 "pipeline": research_progress.empty(),
                 "observatory": _observatory_summary(),
                 "blind_spots": _blind_spot_summary(),
                 "magero": _magero_summary()}
        # A chain/task-tree task has no research_session.json. Its phase is the
        # engine status, not `absent`: the run happened, and a reader that said
        # "nothing ran" would be wrong.
        if chain is not None:
            state["phase"] = chain.get("status") or "absent"
            state["chain"] = chain
            # A chain runs through the AC engine and writes no research
            # session; its own step strip is the chain composer's. The pipeline
            # stays empty rather than claiming research stages the chain did
            # not execute.
            state["pipeline"] = research_progress.empty()
        elif tasktree is not None:
            state["phase"] = tasktree.get("status") or "absent"
            state["mode"] = "swarm_tasktree"
            state["task_tree"] = tasktree.get("task_tree") or {}
            state["lead"] = tasktree.get("lead") or ""
            state["helpers"] = list(tasktree.get("helpers") or [])
            state["roles"] = dict(tasktree.get("roles") or {})
            state["calls_count"] = tasktree.get("calls_count")
            state["final_output"] = tasktree.get("final_output") or ""
            if tasktree.get("error"):
                state["error"] = tasktree.get("error")
            if tasktree.get("reason"):
                state["reason"] = tasktree.get("reason")
            state["pipeline"] = research_progress.empty()
        elif phased is not None:
            state["phase"] = phased.get("status") or "absent"
            state["mode"] = "swarm_phased"
            state["verdict"] = phased.get("verdict")
            state["phased"] = phased.get("phased") or {}
            if phased.get("reason"):
                state["reason"] = phased.get("reason")
            if phased.get("final_output"):
                state["final_output"] = phased.get("final_output")
            state["pipeline"] = research_progress.empty()
        elif engine is not None:
            state["phase"] = engine.get("status") or "absent"
            state["mode"] = engine.get("mode") or ""
            if engine.get("status"):
                state["status"] = engine.get("status")
            if engine.get("verdict"):
                state["verdict"] = engine.get("verdict")
                state["gate"] = engine.get("verdict")
            if engine.get("rounds") is not None:
                state["round"] = engine.get("rounds")
            if engine.get("run_class"):
                state["run_class"] = engine.get("run_class")
            if engine.get("reason"):
                state["reason"] = engine.get("reason")
            if engine.get("final_output"):
                state["final_output"] = engine.get("final_output")
            if engine.get("error"):
                state["error"] = engine.get("error")
            state["pipeline"] = research_progress.empty()
    else:
        state = _state_for(str(task_id), path)
    payload = {"service": "research"}
    payload.update(state)
    if tasktree is not None:
        payload["task_tree"] = tasktree.get("task_tree") or payload.get("task_tree") or {}
        for key in ("mode", "status", "verdict", "error", "reason",
                    "requires_decision", "lead", "helpers", "roles",
                    "calls_count", "final_output", "board_path", "coordination",
                    "agent_plan"):
            if key in tasktree and tasktree[key] is not None:
                if key in ("status", "mode") and payload.get(key):
                    continue
                payload[key] = tasktree[key]
        payload.setdefault("mode", "swarm_tasktree")
    if phased is not None and tasktree is None and chain is None:
        payload["phased"] = phased.get("phased") or payload.get("phased") or {}
        for key in ("mode", "status", "verdict", "reason", "final_output",
                    "report_path"):
            if phased.get(key) is not None:
                if key in ("status", "mode") and payload.get(key):
                    continue
                payload[key] = phased[key]
        payload.setdefault("mode", "swarm_phased")
    if engine is not None and tasktree is None and chain is None and phased is None:
        for key in ("mode", "status", "verdict", "rounds", "run_class",
                    "reason", "final_output", "error"):
            if engine.get(key) is not None:
                if key in ("status", "mode") and payload.get(key):
                    continue
                payload[key] = engine[key]
        if engine.get("rounds") is not None:
            payload["round"] = engine.get("rounds")
        if engine.get("verdict"):
            payload.setdefault("gate", engine.get("verdict"))
        payload.setdefault("mode", engine.get("mode") or "")
    if chain is not None:
        payload["chain"] = chain
        for key in CHAIN_SUMMARY_KEYS:
            if key in ("error", "failed_step"):
                # Present even when null: "no named failure" and "not read"
                # are different facts, and §6.6.1 renders the difference.
                payload[key] = chain.get(key)
            elif chain.get(key) is not None:
                payload[key] = chain[key]
        steps = chain.get("steps")
        payload["steps"] = steps if isinstance(steps, list) else []
        # `or []` here would turn a real count of 0 into an empty list; the
        # recorded value (a count, §6.12) is passed through unchanged.
        if chain.get("spawned_harnesses") is not None:
            payload["spawned_harnesses"] = chain["spawned_harnesses"]
        if chain.get("skipped_harnesses") is not None:
            payload["skipped_harnesses"] = chain["skipped_harnesses"]
    # PART 353: the depth this run would use, read from the configuration the run
    # would read. A surface showing a depth the engine does not apply would be the
    # decorative control this Part exists to avoid.
    try:
        from adverge.retrieval.pipeline_hook import fetch_ceiling
    except Exception:
        fetch_ceiling = None
    if fetch_ceiling is not None:
        cfg = _read_json(CONFIG_PATH) or {}
        payload["depth"] = {
            "mode": str(((cfg.get("retrieval") or {}).get("depth") or {}).get("mode", "standard")),
            "fetch_ceiling": fetch_ceiling(cfg),
        }
    payload.update(_hub_context(task_id, state))
    payload["items"] = [state]
    return _ok(payload)


def h_research_blind_spots_refuse(body):
    if not isinstance(body, dict) or "refuse" not in body:
        return _bad(["refuse"])
    cfg = _read_json(CONFIG_PATH) or {}
    cfg.setdefault("retrieval", {}).setdefault("blind_spots", {})[
        "refuse_on_high_confidence"] = bool(body["refuse"])
    try:
        CONFIG_PATH.write_text(json.dumps(cfg, indent=2, sort_keys=True))
    except OSError as exc:
        return 500, {"status": 500, "error": "config_unwritable",
                     "fields": [str(exc)]}
    return _ok({"refuse": bool(body["refuse"])})


def h_research_magero_rotate(_body):
    state = _read_json(_magero_state_path()) or {}
    order = ["blind", "observe", "informed"]
    current = state.get("phase", "blind")
    if current not in order:
        current = "blind"
    state["phase"] = order[(order.index(current) + 1) % len(order)]
    state["sessions_since_rotate"] = 0
    try:
        path = _magero_state_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state, indent=2))
    except OSError as exc:
        return 500, {"status": 500, "error": "state_unwritable",
                     "fields": [str(exc)]}
    return _ok({"phase": state["phase"]})


def h_research_depth(body):
    """PART 354: set the depth the next run will use (write path).

    `standard` and `deep` only; anything else is a 400 with the field named, because a
    mode stored but not understood would be applied as `standard` by a later run while
    the panel showed the word that was typed.
    """
    mode = (body or {}).get("mode") if isinstance(body, dict) else None
    if mode not in ("standard", "deep"):
        return _bad(["mode"])
    # PART 354: one key changes, so one line changes. Reading and re-serialising the
    # whole document rewrote 351 lines of a file this handler touched one value of —
    # a diff nobody can review. The text is edited in place and re-parsed to prove it.
    import re as _re
    cfg = _read_json(CONFIG_PATH) or {}
    text = CONFIG_PATH.read_text(encoding="utf-8")
    pattern = _re.compile(r'("depth"\s*:\s*\{[^}]*?"mode"\s*:\s*")([a-z]+)(")')
    if not pattern.search(text):
        return 500, {"status": 500, "error": "config_shape", "fields": ["retrieval.depth.mode"]}
    updated = pattern.sub(lambda m: m.group(1) + mode + m.group(3), text, count=1)
    try:
        cfg = json.loads(updated)
    except ValueError as exc:
        return 500, {"status": 500, "error": "config_unwritable", "fields": [str(exc)]}
    try:
        CONFIG_PATH.write_text(updated, encoding="utf-8")
    except OSError as exc:
        return 500, {"status": 500, "error": "config_unwritable", "fields": [str(exc)]}
    try:
        from adverge.retrieval.pipeline_hook import fetch_ceiling
        ceiling = fetch_ceiling(cfg)
    except Exception:
        ceiling = None
    return _ok({"depth": {"mode": mode, "fetch_ceiling": ceiling}})


def h_research_reports(body):
    """The cited report a finished run wrote — list, or read one.

    The console showed the run's phase and the path of its report, but no read
    served the report's text, so "read what the last run produced" had no
    destination. This is that read: a POST (the router strips query strings), a
    task id resolved under the tasks root (never a client path), and markdown
    returned as text after the file is size-capped. A request with no task id
    lists the newest reports so the Library can offer every run, not just the
    last one.
    """
    import re as _re

    body = body if isinstance(body, dict) else {}
    task_id = str(body.get("task_id") or "").strip()
    root = _tasks_dir()
    if task_id:
        if not _re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,200}", task_id):
            return _bad(["task_id"])
        path = (root / task_id / ARTIFACT_NAMES[0]).resolve()
        try:
            path.relative_to(root.resolve())
        except (ValueError, OSError):
            return _bad(["task_id"])
        if not path.is_file():
            return 404, {"status": 404, "error": "report_not_found",
                        "fields": ["task_id"]}
        try:
            raw = path.read_bytes()[:262144]
        except OSError as exc:
            return 500, {"status": 500, "error": "report_unreadable",
                         "fields": [type(exc).__name__]}
        return _ok({"task_id": task_id, "name": path.name,
                    "bytes": len(raw),
                    "markdown": raw.decode("utf-8", errors="replace")})
    rows = []
    try:
        candidates = list(root.glob("*/" + ARTIFACT_NAMES[0]))
    except OSError:
        candidates = []
    def _mtime(candidate):
        try:
            return candidate.stat().st_mtime
        except OSError:
            return 0.0

    candidates.sort(key=_mtime, reverse=True)
    for path in candidates[:25]:
        try:
            raw = path.read_bytes()[:4096].decode("utf-8", errors="replace")
        except OSError:
            continue
        title = ""
        for line in raw.splitlines():
            if line.startswith("# "):
                title = line[2:].strip()
                break
        try:
            size = path.stat().st_size
            written = path.stat().st_mtime
        except OSError:
            continue
        rows.append({"task_id": path.parent.name,
                     "title": title or path.parent.name,
                     "path": "%s/%s" % (path.parent.name, path.name),
                     "bytes": size,
                     "written_at": written})
    return _ok({"reports": rows})


def h_research_queue(body=None):
    """Measured run-queue depth from the live `research.lock` leases (GET).

    The TUI strip previously had no route to read and printed
    ``queue:active|none|unknown`` from the run state instead of a count. The
    facts already exist on disk: every task directory carries a ``research.lock``
    plus a heartbeat, and `adverge.storage.leases` owns the staleness rules. This
    handler counts them and names the live ones. A lock directory that cannot be
    read is reported as an error, never as zero — an unread is not an absence.
    """
    try:
        from adverge.storage import leases as _leases
    except ImportError:  # pragma: no cover - package layout drift
        try:
            from peerforge.adverge.storage import leases as _leases  # type: ignore
        except ImportError:
            return _ok({"depth": None, "live": [], "measured": False,
                        "reason": "leases_unavailable"})
    tasks = _tasks_dir()
    locks = []
    try:
        if tasks.exists() and not tasks.is_dir():
            return _ok({"depth": None, "live": [], "measured": False,
                        "reason": "tasks_not_a_directory"})
        if tasks.is_dir():
            locks = sorted(tasks.glob("*/research.lock"))
    except OSError as exc:
        return _ok({"depth": None, "live": [], "measured": False,
                    "reason": "tasks_unreadable",
                    "error": type(exc).__name__})
    live = []
    for lock in locks:
        try:
            record = _leases.read_lease(lock)
        except (OSError, ValueError, TypeError):
            continue
        if not record.get("live"):
            continue
        live.append({"task_id": lock.parent.name,
                     "state": record.get("state") or "running",
                     "pid": record.get("pid")})
    return _ok({"depth": len(live), "live": live, "measured": True,
                "lock_count": len(locks)})


ROUTES_EXTENSION = {
    "research/queue": {"method": "GET",
                       "path": "/api/v3/research/queue",
                       "handler": h_research_queue},
    "research/reports": {"method": "POST",
                         "path": "/api/v3/research/reports",
                         "handler": h_research_reports},
    "research/depth": {"method": "POST",
                       "path": "/api/v3/research/depth",
                       "handler": h_research_depth},
    "research/status/post": {"method": "POST",
                             "path": "/api/v3/research/status",
                             "handler": h_research_status},
    "research/blind-spots/refuse": {"method": "POST",
                                    "path": "/api/v3/research/blind-spots/refuse",
                                    "handler": h_research_blind_spots_refuse},
    "research/magero/rotate": {"method": "POST",
                               "path": "/api/v3/research/magero/rotate",
                               "handler": h_research_magero_rotate},
}
