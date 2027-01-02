# adverge/retrieval/pipeline_hook.py
"""Pipeline trigger. Additive. Does not modify the AC engine.
Called from run_pipeline() before mode dispatch when the task is research-shaped."""
from typing import Dict

from .atlas import BlindSpotAtlas
from .magero import MageroCycle
from .session import ResearchSession, SessionLocked, tasks_root
from . import plan as plan_mod
from . import report as report_mod
from . import request as request_mod
from .query_understanding import understand as understand_query


RESEARCH_TRIGGERS = ("research", "investigate", "study", "literature",
                     "systematic review", "meta-analysis", "what does the evidence say")

#: The AC modes the research CLI delegates to `run_pipeline`: the sequential
#: chain (PART 374) and the Task Tree lead/helper mode. A request naming one of
#: these runs through its mode runner, never through the deep-research loop as
#: well.
AC_DELEGATED_MODES = ("swarm_sequential", "swarm_tasktree")


def is_research_shaped(task_description: str) -> bool:
    lower = (task_description or "").lower()
    return any(t in lower for t in RESEARCH_TRIGGERS)


def _internal_error(task_id: str, exc: BaseException,
                    session: ResearchSession | None) -> Dict:
    """A defect is named, persisted when a session exists, and never blocks a run.

    `loop.run` records this lesson for its own handler: a missing helper was
    once reported as "the literature has nothing", and the traceback went in
    the bin. This hook had the same shape — every unexpected exception became
    `no_viable_path` and `phase: "absent"` — so a defect looked like an empty
    corpus to the operator. `no_viable_path` is left to the loop's own `_NoPath`,
    which is a verdict the sources earned.
    """
    detail = "%s: %s" % (type(exc).__name__, exc)
    if session is not None:
        try:
            session.state["convergence_blocked"] = True
            session.state["refutation"] = "not_run"
            session.state["failure"] = "internal_error"
            session.state["error"] = detail
            session.set_phase("halted", "internal_error")
            session.save()
        except Exception:  # noqa: BLE001 - the summary below is still the record
            pass
    return {"research": {"phase": "halted",
                         "halted_reason": "internal_error",
                         "error": detail,
                         "session": task_id}}


def pre_generate(task_id: str, task_description: str,
                 category: str, config: Dict, force: bool = False,
                 options: Dict | None = None,
                 trigger_text: str | None = None) -> Dict:
    """Create or resume the session, run the loop, return its summary.

    A retrieval failure never blocks a coding task: an unexpected exception is
    recorded and returned as `halted/internal_error` naming the exception, and
    the pipeline continues without evidence. It is **not** returned as
    `absent` or as `no_viable_path`: `absent` means the task was not
    research-shaped, and `no_viable_path` is the loop's own verdict about the
    sources (PART 470). The session file is only written by the session object,
    and a lock held by another live run is reported as `halted/locked` without
    touching the live file.
    """
    r = config.get("retrieval", {}) or {}
    if not r.get("enabled", True):
        return {"research": {"phase": "absent"}}
    # `is_research_shaped` decides *automatic* invocation from a coding task's
    # text. An explicit request — `peerforge research run`, the eval harness —
    # passes `force=True`, because a keyword heuristic must not be able to
    # refuse the capability its own operator asked for. The eval set proved the
    # point: none of its thirty natural questions ("Does semaglutide reduce …?")
    # contains a trigger word, so every row returned `absent`.
    subject = task_description if trigger_text is None else trigger_text
    if not force and not is_research_shaped(subject):
        return {"research": {"phase": "absent"}}

    budget = r.get("budget", {}) or {}
    # PART 470: the pre-session block is guarded too. It used to sit outside the
    # handler, so a defect in the classifier or the request reader escaped this
    # function entirely and the engine's last-resort net had to describe it.
    # One contract is simpler to keep: everything after the two early returns
    # either returns a summary or returns a named internal error.
    try:
        magero = MageroCycle(config)
        phase = magero.current_phase()

        task_dir = tasks_root() / task_id
        # PART 374: the request is read before the session exists. A request whose
        # mode is an AC mode is owned by `adverge.pipeline.entry.run_pipeline` (the
        # chain); this hook returns a named `delegated` phase instead of running the
        # deep-research loop as a second engine for the same task.
        request = request_mod.read(task_dir)
        force_research_for_ac = bool((options or {}).get("research_for_ac"))
        if options:
            clean_options = {key: value for key, value in options.items()
                             if key != "research_for_ac"}
            request = request_mod.normalize(**{**request, **clean_options})
        # Prompt understanding happens before the session is constructed and before
        # any plan default is materialised: the request's source types are the
        # contract the loop's adapter gate reads. An explicit selection is never
        # overridden; only a request that named none is classified.
        # Classify the wording for the record and for a request that named no
        # source types. An explicit selection is preserved, but the classifier's
        # domain answer still travels with the session as evidence of *why* the
        # route was chosen.
        classified = understand_query(task_description, category, config)
        auto_route = (request.get("source_types") is None
                      or bool(request.get("source_types_defaulted")))
        if auto_route and classified.get("source_types"):
            request = request_mod.normalize(**{**request,
                                               "source_types": classified["source_types"]})
            try:
                # The request record must describe the route the run actually
                # used. The old record kept the default source families while
                # the session narrowed to the classified route, so a reader
                # could not tell which sources were in play.
                request_mod.write(task_dir, **request)
            except Exception:  # noqa: BLE001 - the record write is evidence, not a gate
                pass
        if (str(request.get("mode") or "") in AC_DELEGATED_MODES
                and not force_research_for_ac):
            return {"research": {"phase": "delegated",
                                 "delegated_to": "adverge.pipeline.entry.run_pipeline",
                                 "session": task_id}}
        brief = classified.get("prompt_brief") if isinstance(classified, dict) else {}
        executor = ((brief or {}).get("executor")
                    or (classified.get("executor") if isinstance(classified, dict) else "")
                    or "")
        try:
            from adverge import task_plan as _task_plan_gate
            autosim_refusal = _task_plan_gate.refusal_for_executor(executor)
        except Exception:  # noqa: BLE001 - a broken gate must not invent a refusal
            autosim_refusal = None
        if autosim_refusal is not None:
            return {"research": {
                "phase": "halted",
                "halted_reason": "autosim_unavailable",
                "error": autosim_refusal["code"],
                "detail": autosim_refusal.get("detail", ""),
                "blockers": [autosim_refusal],
                "session": task_id,
                "stage": "autosim",
            }}
    except Exception as exc:  # noqa: BLE001 - research never blocks a run
        return _internal_error(task_id, exc, None)

    # PART 470: bound before the constructor so a constructor failure reaches
    # the handler as `session=None` instead of an UnboundLocalError in the
    # handler and again in the `finally`.
    session: ResearchSession | None = None
    try:
        session = ResearchSession(
            task_id=task_id,
            task_dir=task_dir,
            max_requests=int(budget.get("max_requests_per_run", 120)),
            max_fetches=fetch_ceiling(config),
            max_usd=float(budget.get("max_cost_usd", 0.50)),
            resume=True,
            lock_stale_seconds=float(budget.get("lock_stale_seconds", 3600)),
        )
    except SessionLocked:
        return {"research": {"phase": "halted", "halted_reason": "locked",
                             "session": task_id}}
    except Exception as exc:  # noqa: BLE001 - research never blocks a run
        # The constructor opens the lock and the session file; a store that
        # cannot do that is an internal error, not a locked run and not a
        # verdict about the sources.
        return _internal_error(task_id, exc, None)

    try:
        if (session.state.get("phase") == "halted"
                and session.state.get("halted_reason") == "corrupt_session"):
            return {"research": {"phase": "halted",
                                 "halted_reason": "corrupt_session",
                                 "session": task_id}}
        # PART 373: the request record carries the six run facts. An explicit
        # `options` argument wins (tests and the eval harness call this
        # function directly); otherwise the file written by the CLI or the
        # console is the contract. It was read above, before the session was
        # constructed, so a delegated AC request never opens a research session.
        plan = request.get("plan") or plan_mod.load_plan(task_dir)
        if not isinstance(plan, dict):
            plan = plan_mod.defaults_plan(task_description, category)
        session.state["question"] = task_description
        session.state["category"] = category
        session.state["magero_phase"] = phase
        session.state["plan"] = plan
        session.state["plan_version"] = plan.get("version")
        session.state["source_types"] = request.get("source_types")
        if classified is not None:
            session.state["query_understanding"] = classified
            if auto_route and classified.get("adapter_route"):
                session.state["adapter_route"] = classified["adapter_route"]
        session.state["run_mode"] = request.get("run_mode", "live")
        session.state["output_format"] = request.get("output_format", "prose")
        session.state["depth"] = request.get("depth", "standard")
        # GAP-STEER-10: the request normaliser always carries the validated
        # integer; an older request file falls back to the planner's ceiling.
        session.state["breadth"] = request.get(
            "breadth", plan_mod.DEFAULT_BREADTH)
        # PART 399: the selected AC mode is the synthesis panel plan. It is
        # stored on the session before the first round so a resumed run uses the
        # mode it was started with, not a later UI default.
        session.state["mode"] = str(request.get("mode") or "swarm_solo")
        # PART 400: the utility scope travels with the run. It defaults off, so
        # every older request and every request that never mentions it keeps the
        # exact pre-switch route.
        session.state["ac_scope"] = request.get("ac_scope") or {"utility": False}
        session.state["stage_modes"] = request.get("stage_modes") or {}
        session.state["utility_modes"] = request.get("utility_modes") or {}
        try:
            if (task_dir / "research_ac_dispatch.json").is_file():
                session.state["synthesis_suppressed"] = "ac_engine"
        except OSError:
            pass
        try:
            from .loop import stage_plan as _stage_plan
            session.state["stage_plan"] = _stage_plan(session, config)
        except Exception:  # noqa: BLE001 - the plan is a record, not a gate
            session.state["stage_plan"] = {}
        session.save()

        # Pre-run blind-spot query. The region itself is stored, not only its
        # message, because round 3 dispatches on `failure_type`. The warn and
        # refuse floors are the Atlas's own configured counts: a hard-coded 3
        # made `blind_spots.warn_count` a key nothing read.
        atlas = BlindSpotAtlas(config)
        hits = atlas.query(task_description, category)
        if hits:
            top = hits[0]
            count = int(top.get("count", 0))
            if count >= atlas.warn_count:
                region = {k: v for k, v in top.items() if k != "embedding"}
                session.state["blind_spot_warning"] = [region]
                session.state["blind_spot_message"] = (
                    f"{top.get('failure_type')} (seen {count} times, "
                    f"distance {float(top.get('distance', 0)):.2f})")
                session.save()
            if atlas.refuse_enabled and count >= atlas.refuse_count:
                session.state["convergence_blocked"] = True
                session.state["refutation"] = "not_run"
                session.set_phase("halted", "blind_spot")
                return {"research": {"phase": "halted",
                                     "halted_reason": "blind_spot",
                                     "session": task_id,
                                     "blind_spot_warning": session.state.get("blind_spot_warning")}}

        session.set_phase("planning")
        from .loop import run as run_loop

        summary = run_loop(session, config, task_description, category)
        # The report is written for every outcome, including a halt: what was
        # gathered before the halt is still evidence, and the report names the
        # halt in its Gaps section. A report failure is recorded, never allowed
        # to turn a completed run into an absent one.
        try:
            session.set_stage("report")
            built = report_mod.write_report(task_dir, session.state,
                                            session.state.get("output_format", "prose"))
            session.save()
            summary = dict(summary or {})
            summary["report"] = {
                "path": session.state.get("report_path"),
                "claims": built["counts"]["claims"],
                "sources_cited": built["counts"]["sources_cited"],
                "gaps": len(built["gaps"]),
                "method": built["method"],
            }
        except Exception as exc:  # noqa: BLE001 - a report is a surface, not a gate
            summary = dict(summary or {})
            summary["report_error"] = "%s: %s" % (type(exc).__name__, exc)
            try:
                session.state["report_error"] = summary["report_error"]
                session.save()
            except Exception:  # noqa: BLE001 - the error is already returned
                pass
        return {"research": summary}
    except Exception as exc:  # noqa: BLE001 - research never blocks a run
        return _internal_error(task_id, exc, session)
    finally:
        if session is not None:
            session.close()


def fetch_ceiling(config: Dict) -> int:
    """How many fetches this run is allowed (PART 353).

    Depth is a budget policy, and this is the only place it can act: the ceiling is
    fixed when the session is constructed, before `loop.run` sees it. `standard` uses
    the configured ceiling; `deep` doubles it, so a stubborn page can be retried
    against a second adapter. The number is validated rather than trusted — an
    unknown mode is a configuration error, not a silent fall back to standard, because
    a run that says "deep" and budgets like "standard" is a false claim.

    PART 356: this definition sat *inside* `pre_generate`, between its last
    statement and the session block. Python ends the enclosing function at a
    module-level `def`, so `pre_generate` fell off its own end and returned
    `None` for every enabled, forced call — and the session block below became
    unreachable code inside this function, after its `return`. The hook is the
    entry point PART 339, 349, 353 and 355 all describe, so nothing they claim
    ran. `test_t356_19` forbids both shapes.
    """
    budget = (config.get("retrieval") or {}).get("budget") or {}
    base = int(budget.get("max_fetches_per_run", 80))
    depth = ((config.get("retrieval") or {}).get("depth") or {})
    mode = str(depth.get("mode", "standard"))
    if mode not in ("standard", "deep"):
        raise ValueError("retrieval.depth.mode must be 'standard' or 'deep', got %r" % mode)
    return max(1, base * (2 if mode == "deep" else 1))
