#!/usr/bin/env python3
# adverge/pipeline/entry.py — v9.2 PART 281
# Canonical pipeline entry. Registers itself as the PipelineInvoker at import time.
# Invariants: INV-4861 (entry location), INV-4862 (registers invoker)

import json
from pathlib import Path
from typing import Any, Dict, Optional

from adverge.config.loader import read_global_config
from adverge.bus.events import emit_event
from adverge.pipeline.invoker import PipelineInvoker, set_invoker
from adverge.runner import mode_handoff


# ── The dispatcher is imported lazily to preserve the boot order: entry
#    imports the dispatcher, dispatcher imports modes, modes import invoker.
#    This is the correct direction: L6 → L5 → L4 → L2. No cycle.
def _dispatch(mode: str, task_id: str, task_description: str, config: Dict[str, Any],
              session_config: Dict[str, Any], graph: Any, cost_tracker: Any) -> Dict[str, Any]:
    # Import here, not at module top, because the dispatcher itself needs
    # config/loader and bus/events which are already imported above.
    from adverge.modes.aliases import normalize_mode
    from adverge.orchestrator import _MODES_REGISTRY, refusal_for_mode

    canonical = normalize_mode(mode)
    refusal = refusal_for_mode(canonical)
    if refusal is not None:
        return {"task_id": task_id, "status": "error", "error": refusal["error"],
                "code": refusal["code"], "mode": refusal["mode"],
                "label": refusal.get("label"), "supported": refusal["supported"]}
    handler = _MODES_REGISTRY.get(canonical)
    if handler is None:
        return {"task_id": task_id, "status": "error",
                "error": f"invalid mode: {canonical}", "mode": canonical}
    session_config = dict(session_config or {}, mode=canonical)
    return handler(task_id, task_description, config, session_config, graph, cost_tracker)



def prepare_task_kind(task_description, config, task_dir):
    """The deterministic preflight, once per run, before any mode dispatches.

    Returns ``(advisory, refusal)``. The advisory carries the task kind and the
    route; it is written to ``task_kind.json`` even when empty. A refusal exists
    only when the config sets ``task_kind.preflight: "refuse"`` and the prompt is
    outside the declared domain. The default is advisory, so an existing
    accepted run is not refused by this call.

    This is the one place every mode passes through, which is why the record is
    mode-independent: there is no per-mode branch to forget.
    """
    advisory = {}
    try:
        from adverge.phases import task_kind
        advisory = task_kind.preflight(task_description, config)
    except Exception:  # noqa: BLE001 - a record is not a gate
        return {}, None
    try:
        (task_dir / "task_kind.json").write_text(
            json.dumps(advisory, indent=2, sort_keys=True), encoding="utf-8")
    except OSError:
        pass
    refusal = None
    if advisory.get("task_kind_refuse"):
        refusal = {"code": "TASK_KIND_REFUSED",
                   "detail": advisory.get("task_kind_reason")
                             or "the task is outside this product's declared domain"}
    return advisory, refusal


def record_task_kind(result, advisory):
    """Merge the advisory into the run result without changing its shape."""
    if not advisory:
        return result
    try:
        from adverge.phases import task_kind
        return task_kind.record(result, dict(advisory))
    except Exception:  # noqa: BLE001 - a record must not fail a completed run
        return result


def run_pipeline(task_id: str, task_description: str,
                 session_config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    # PART 486: the task text is prompt context too. Strip inline payloads and
    # credential shapes once at ingress so a pasted-data key is neither stored in
    # the record nor re-sent to every phase of every round.
    try:
        from adverge.runner import context_plan as _context_plan

        task_description, _task_facts = _context_plan.prepare_prompt(task_description)
    except Exception:  # noqa: BLE001 - a scrub must never refuse a run
        pass
    # A design task (carousel/flyer, website/landing/portfolio) carries the
    # local design kit's rules and finish checklist into every mode's prompt.
    # Non-design tasks are byte-identical to before.
    try:
        from adverge.design_kit import apply_to_task as _apply_design

        task_description = _apply_design(task_description)
    except Exception:  # noqa: BLE001 - routing is additive, never a gate
        pass
    """
    Canonical pipeline entry. Identical contract to the previous
    `adverge.orchestrator.run_pipeline`. Delegates to the dispatcher.
    """
    config, config_read = read_global_config()

    # ── PART 329 §329.2: a config file that exists and cannot be read is a
    #    refusal, not an empty config. Every later consumer would otherwise
    #    read defaults: no providers, no budgets, no mode rules, and a run
    #    that looks like a normal run. No task directory is created, so a
    #    refused run leaves no debris behind it.
    if config_read["state"] == "unreadable":
        detail = "%s: %s" % (config_read["path"], config_read["error"])
        emit_event("config_unreadable", {"task_id": task_id, "path": config_read["path"],
                                         "error": config_read["error"]})
        return {"task_id": task_id, "status": "error", "error": "config_unreadable",
                "detail": detail, "config": dict(config_read)}

    from adverge.retrieval.session import tasks_root
    task_dir = Path(tasks_root()) / task_id
    task_dir.mkdir(parents=True, exist_ok=True)

    # ── v9.6 PART 288 pre-dispatch invariant gate (additive; default-on) ──
    from adverge.v96_wiring import pre_dispatch_gate
    blocked = pre_dispatch_gate(task_dir, config)
    if blocked is not None:
        blocked["task_id"] = task_id
        return blocked

    from adverge.subsystems.execugraph import ExecuGraph
    from adverge.subsystems.cost_tracker import CostTracker
    graph = ExecuGraph(task_id, task_dir)
    cost_tracker = CostTracker(task_id)

    session_config = dict(session_config or {})
    from adverge.modes.aliases import normalize_mode

    mode = normalize_mode(session_config.get("mode") or config.get("mode")
                          or "swarm_convergence")
    session_config["mode"] = mode

    # The operator's task is what the automatic research trigger must read.
    # Curated references and a handoff prefix are context, not a request to run
    # the deep-research loop; a reference title containing "research" must not
    # turn a simple task into a long retrieval run.
    operator_task = task_description

    # W4 continuation: every AC mode gets a resumable mode-level handoff, not
    # only the sequential chain. A resumed run receives the compact handoff
    # prefix instead of the prior transcript; a failed/partial run keeps the
    # pending work and artifact refs for the next process.
    _handoff, task_description = mode_handoff.prepare(
        task_dir, task_id=task_id, mode=mode, task_description=task_description,
        resume=bool(session_config.get("resume_from_handoff")))

    session_config["_operator_task"] = operator_task

    # The deterministic task-kind preflight, once per run and before any mode
    # dispatches. It also computes the route. Advisory by default; only a
    # config with `task_kind.preflight: "refuse"` blocks here.
    task_advisory, task_refusal = prepare_task_kind(operator_task, config, task_dir)
    session_config["task_kind"] = task_advisory

    # Prompt understanding at the entry, on the deterministic floor only. The
    # retrieval hook may refine the source route later with the local models;
    # this record is the floor the plan is built from, so a plan exists before
    # dispatch and never waits on a model.
    understanding = {}
    try:
        from adverge.retrieval import query_understanding as _understanding
        floor_config = dict(config)
        retrieval = dict(floor_config.get("retrieval") or {})
        retrieval["query_understanding"] = {"enabled": False}
        floor_config["retrieval"] = retrieval
        understanding = _understanding.understand(
            operator_task, str(config.get("category") or "general"), floor_config)
        (task_dir / "query_understanding.json").write_text(
            json.dumps(understanding, indent=2, sort_keys=True), encoding="utf-8")
        session_config["query_understanding"] = understanding
    except Exception:  # noqa: BLE001 - understanding is evidence, not a gate
        understanding = {}

    task_plan_record = {}
    try:
        from adverge import task_plan as _task_plan
        task_plan_record = _task_plan.build(
            operator_task, task_advisory.get("route") or {}, understanding, mode,
            config=config, session=session_config)
        _task_plan.write(task_plan_record, task_dir)
        mapping_record = task_plan_record.get("workflow_mapping") or {}
        if mapping_record:
            (task_dir / "workflow_mapping.json").write_text(
                json.dumps(mapping_record, indent=2, sort_keys=True),
                encoding="utf-8")
            session_config["workflow_mapping"] = mapping_record
        session_config["task_plan"] = task_plan_record
    except Exception:  # noqa: BLE001 - a plan record must not block a run
        task_plan_record = {}

    if task_refusal is not None:
        mode_handoff.finish(task_dir, status="blocked",
                            pending=["rephrase the task for this product or set "
                                     "task_kind.preflight=advisory"],
                            error="TASK_KIND_REFUSED")
        return {"task_id": task_id, "status": "blocked",
                "blockers": [task_refusal], "mode": mode,
                "task_kind": task_advisory.get("task_kind") or {},
                "task_route": task_advisory.get("route") or {},
                "task_plan": task_plan_record}

    # A simulation task delegates to AutoSim; when no ready broker is reachable
    # the run is refused explicitly instead of reporting a plan coverage gap
    # and continuing with another executor.
    autosim_refusal = None
    try:
        from adverge import task_plan as _task_plan_gate
        autosim_refusal = _task_plan_gate.refusal(task_plan_record)
    except Exception:  # noqa: BLE001 - a broken gate must not invent a refusal
        autosim_refusal = None
    if autosim_refusal is not None:
        mode_handoff.finish(
            task_dir, status="blocked",
            pending=["start a ready AutoSim broker (systemctl --user start "
                     "peerforge-autosim, or provision it with "
                     "scripts/autosim_provision.py --check) or reroute the task "
                     "as research/code"],
            error=autosim_refusal["code"])
        return {"task_id": task_id, "status": "blocked",
                "blockers": [autosim_refusal], "mode": mode,
                "task_plan": task_plan_record}

    # ── PART 329 §329.4: the curated shelf reaches the run it was vouched for,
    #    and a shelf that cannot be read is named rather than arriving as an
    #    empty block. The call is skipped when there is no shelf directory at
    #    all, so a run in a fresh tree touches nothing.
    ref_report = {"state": "empty", "reason": "", "ids": []}
    # The same resolution `shelf_from_config` uses, so a shelf dropped into the
    # operator's XDG data directory is not skipped by a checkout-relative check.
    from adverge.references.curated import shelf_root_for
    ref_dir = shelf_root_for(config)
    if ref_dir.exists():
        from adverge.orchestrator import references_context

        ref_text, _ref_ids, ref_report = references_context(task_id, config)
        if ref_text:
            task_description = task_description + "\n\n" + ref_text
        if ref_report.get("state") == "unavailable":
            emit_event("references_unavailable", {"task_id": task_id,
                                                  "reason": ref_report.get("reason", "")})

    # ── PART 317 §317.6: freeze the activation snapshot at dispatch (additive) ──
    # One file, written once, before any agent spawns. A later matrix edit bumps
    # the matrix revision and cannot change what this run was allowed to use.
    # Failure here is bookkeeping only: the run continues with an unpersisted
    # snapshot rather than failing on an optional record.
    if (config.get("agent_matrix", {}) or {}).get("enabled", True):
        try:
            from adverge.matrix.cells import freeze_at_dispatch

            activation = freeze_at_dispatch(task_dir, config,
                                            dict(session_config, task_id=task_id))
            emit_event("agent_activation.frozen", {
                "task_id": task_id, "mode": activation.get("mode"),
                "revision": activation.get("revision"),
                "eligible": activation.get("eligible", []),
            })
        except Exception:  # noqa: BLE001 - an optional record must not fail a run
            activation = {"persisted": False}

    # ── v9.9.2 PART 311 runtime context (additive; best-effort) ──
    # The context is created only when enabled and never blocks dispatch: a
    # failure here is recorded in the task's session log and the pipeline
    # continues with its pre-PART-311 behaviour.
    runtime = None
    if (config.get("part311", {}) or {}).get("enabled", True):
        try:
            from adverge.integration.part311_runtime import Part311Runtime
            runtime = Part311Runtime.bootstrap(task_id, task_dir, config)
            runtime.record("phase", {"name": "dispatch", "mode": mode})
        except Exception:  # noqa: BLE001 - observability must not break a run
            runtime = None

    # ── Strategic Co-Lead charter: stopping conditions fixed before dispatch ──
    try:
        from adverge.pipeline.strategy_lead import open_strategy_charter

        open_strategy_charter(
            task_id, task_description, config=config,
            session_config=session_config, task_dir=task_dir)
    except Exception:  # noqa: BLE001 - charter bookkeeping must not block a run
        pass

    # ── Config receipts (PART 280 Gap 2) are emitted by the *mode runner*,
    #    not here, to keep the entry a thin delegator. ──
    try:
        result = _dispatch(mode, task_id, task_description, config, session_config,
                           graph, cost_tracker)
    except Exception as exc:
        mode_handoff.finish(task_dir, status="failed",
                            pending=["retry this mode from the handoff"],
                            error="%s: %s" % (type(exc).__name__, exc))
        raise

    # ── Pre-PART-379 assurance gate (additive; default-off) ──
    # The formal-artifact assurance library is wired into the one place every
    # dispatched run passes through. With no `assurance` config block and no
    # run override, apply_assurance_gate returns the result untouched and adds
    # no key. When enabled it may downgrade THIS proof-shaped result's status
    # under `assurance.strict` (see docs/assurance.md); it never upgrades a
    # verdict. The module catches its own errors; the wrapper is the last line
    # of defence so a gate bug can never fail a run.
    if isinstance(result, dict):
        result = record_task_kind(result, task_advisory)
        result.setdefault("query_understanding", understanding)
        try:
            from adverge import task_plan as _task_plan
            _task_plan.attach(task_plan_record, result, task_dir)
        except Exception:  # noqa: BLE001 - the run is complete without a plan record
            pass
        try:
            from adverge.assurance.commit_gate import apply_commit_gate

            result = apply_commit_gate(task_dir, result, config,
                                       session_config=session_config)
        except Exception:  # noqa: BLE001 - the gate is additive, never fatal
            pass
        try:
            from adverge.adversarial.workflow import apply_workflow_gate

            result = apply_workflow_gate(
                task_id, task_description, result, config=config,
                session_config=session_config, task_dir=task_dir)
        except Exception as exc:  # noqa: BLE001 - fail closed, name the error
            result["adversarial_review"] = {"status": "error", "reason": str(exc)}
            if str(result.get("status")) in ("completed", "winner_selected"):
                result["previous_status"] = result.get("status")
                result["status"] = "blocked"
                result.setdefault("blockers", []).append({
                    "code": "ADVERSARIAL_REVIEW_ERROR",
                    "detail": "adversarial workflow gate failed: %s" % exc})
        # Automatic gate -> owning-stage repair. A blocked adversarial verdict
        # routes its structured findings into the stage that owns the reviewed
        # artifact (research synthesis for a reviewed report), re-evaluates the
        # bounded repair lineage, and restores best revision or stays blocked.
        if isinstance(result, dict) and result.get("adversarial_review_blocked"):
            try:
                from adverge.pipeline.gate_repair import repair_after_workflow_gate

                result = repair_after_workflow_gate(
                    task_id, task_description, result, config=config,
                    session_config=session_config, task_dir=task_dir)
            except Exception as exc:  # noqa: BLE001 - fail closed, keep the block
                result["gate_repair"] = {
                    "status": "error",
                    "reason": "%s: %s" % (type(exc).__name__, exc),
                }
        # Two-lead separation: only the separate Strategy/Publication Lead
        # approves promotion after reading the gate receipt and artifact hash.
        try:
            from adverge.pipeline.strategy_lead import apply_strategy_lead

            result = apply_strategy_lead(
                task_id, result, config=config,
                session_config=session_config, task_dir=task_dir)
        except Exception as exc:  # noqa: BLE001 - fail closed, name the error
            result["strategy_lead"] = {
                "status": "error",
                "reason": "%s: %s" % (type(exc).__name__, exc),
            }
            if str(result.get("status")) in (
                    "completed", "winner_selected", "success", "ok", "done"):
                result["previous_status"] = result.get("status")
                result["status"] = "blocked"
                result.setdefault("blockers", []).append({
                    "code": "STRATEGY_LEAD_ERROR",
                    "detail": "strategy lead failed: %s" % exc,
                })

    # A shelf that was used, or that could not be read, is a fact about this
    # run; an empty shelf is not, and adds no key. PART 329 §329.4.
    if isinstance(result, dict) and ref_report.get("state") in ("used", "unavailable"):
        result.setdefault("references", dict(ref_report))

    # PART 331 §331.4: the run result says what was measured, when anything was.
    # `usage` is accounting; `budget` (set by the engine on a halt) is the ceiling.
    usage_state = cost_tracker.usage_state()
    if isinstance(result, dict) and usage_state.get("records"):
        result.setdefault("usage", usage_state)

    if runtime is not None:
        try:
            runtime.finalize(result)
        except Exception:  # noqa: BLE001 - post-task observability is additive
            pass

    emit_event("pipeline_completed", {
        "task_id": task_id, "mode": mode, "status": result.get("status"),
    })

    # ── v9.6 PART 290 post-task calibration observe (additive; verdicts untouched) ──
    from adverge.v96_wiring import post_task_observe
    post_task_observe(task_id, session_config, result, config)
    mode_handoff.finish_result(task_dir, result)
    if isinstance(result, dict):
        result.setdefault("mode_handoff", str(mode_handoff.path_for(task_dir)))
    return result


# ── Register the invoker at import time. Idempotent — the last import wins. ──
class _EntryInvoker:
    def run(self, task_id: str, task_description: str,
            session_config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return run_pipeline(task_id, task_description, session_config)


set_invoker(_EntryInvoker())
