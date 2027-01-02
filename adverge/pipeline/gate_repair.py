"""Automatic gate -> owning-stage repair for `run_pipeline`.

`apply_workflow_gate` is fail-closed: a blocked result stays blocked when the
adversarial verdict is ``FAIL`` or ``NEEDS_REVIEW``.  This module wires the
next step into the canonical pipeline entry: when the gate reviewed a research
report and blocked it, the adversarial findings are routed to the owning stage
(the research synthesis stage), a bounded option-1 repair loop re-enters only
that stage with the original stage output, canonical upstream claims and the
structured problems/suggested solutions, and the workflow gate is re-run on the
repaired report.

The loop preserves untouched artifacts, records one lineage (parent/child
hashes, changed stages, resolved/new/persistent tickets), stops on PASS, no
progress or oscillation, restores the best revision, and never manufactures a
PASS.  Findings that belong to a stage this pipeline does not own (references,
dataset, integrity screen, security/process) stay blocking/escalated rather
than being sent to a prose rewrite.  When no owning stage is available the
result stays blocked and records why.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from adverge.literature import repair as stage_repair

SCHEMA = "adverge.pipeline_gate_repair/1"
DEFAULT_MAX_ROUNDS = 2
HARD_BLOCKING_MAX_ROUNDS = 4


def _repair_settings(config: Optional[Mapping[str, Any]],
                     session_config: Optional[Mapping[str, Any]]) -> Tuple[bool, int, str]:
    if os.environ.get("ADVERGE_ADVERSARIAL_AUTO", "").strip().lower() in {
            "0", "false", "off", "no"}:
        return False, 0, "env_disabled"
    if isinstance(session_config, Mapping) and session_config.get("_skip_adversarial_repair"):
        return False, 0, "session_disabled"
    block = ((config or {}).get("adversarial_gate")
             if isinstance(config, Mapping) else None)
    block = block if isinstance(block, Mapping) else {}
    repair_cfg = block.get("repair")
    repair_cfg = repair_cfg if isinstance(repair_cfg, Mapping) else {}
    if repair_cfg.get("enabled") is False or block.get("repair") is False:
        return False, 0, "config_disabled"
    raw = repair_cfg.get("max_rounds", block.get("max_repair_rounds",
                                                 DEFAULT_MAX_ROUNDS))
    try:
        rounds = int(raw)
    except (TypeError, ValueError):
        rounds = DEFAULT_MAX_ROUNDS
    rounds = max(0, min(HARD_BLOCKING_MAX_ROUNDS, rounds))
    if rounds <= 0:
        return False, 0, "zero_rounds"
    return True, rounds, ""


def _blocking_verdicts(config: Optional[Mapping[str, Any]]) -> set:
    block = ((config or {}).get("adversarial_gate")
             if isinstance(config, Mapping) else None)
    block = block if isinstance(block, Mapping) else {}
    configured = block.get("blocking_verdicts")
    if block.get("blocking") is False:
        return set()
    if configured is None:
        return {"FAIL", "NEEDS_REVIEW"}
    if isinstance(configured, str):
        return {configured.upper()}
    return {str(value).upper() for value in configured}


def _route_report(report: Mapping[str, Any]) -> Dict[str, Any]:
    """Route adversarial findings for the pipeline's synthesis-owned report."""
    return stage_repair.route_adversarial_report(
        report, default_stage="synthesis",
        stage_map={"claims": "synthesis"})


def _evaluation_from_report(report: Mapping[str, Any]) -> Dict[str, Any]:
    routed = _route_report(report)
    verdict = str(report.get("verdict") or "FAIL").upper()
    blocking_count = int(report.get("blocking_count") or 0)
    if verdict not in ("PASS", "PASS_WITH_NOTES") and blocking_count == 0:
        blocking_count = len(routed.get("tickets") or [])
    return {
        "verdict": verdict,
        "blocking_count": blocking_count,
        "tickets": list(routed.get("tickets") or []),
        "limits": [],
        "spec_gaps": list(routed.get("spec_gaps") or []),
        "escalations": [],
    }


def _resolve_path(value: Any, base: Optional[Path] = None) -> Optional[Path]:
    text = str(value or "").strip()
    if not text:
        return None
    path = Path(text).expanduser()
    if not path.is_absolute() and base is not None:
        candidate = base / path
        if candidate.exists():
            path = candidate
    return path


def _reviewed_report_path(report: Mapping[str, Any],
                          result: Mapping[str, Any],
                          base: Optional[Path] = None) -> Optional[Path]:
    artifact = report.get("artifact")
    if isinstance(artifact, Mapping):
        path = _resolve_path(artifact.get("path"), base)
        if path is not None:
            return path
    final_output = result.get("final_output")
    if isinstance(final_output, (str, Path)) and str(final_output).strip():
        return _resolve_path(final_output, base)
    return None


def _same_file(first: Path, second: Path) -> bool:
    try:
        return first.resolve() == second.resolve()
    except OSError:
        return str(first) == str(second)


def _synthesis_context(result: Mapping[str, Any],
                       task_dir: Optional[Path]) -> Tuple[Optional[Dict[str, Any]], str]:
    """Collect the owning synthesis stage for a gate-reviewed research report."""
    report_receipt = result.get("adversarial_review")
    if not isinstance(report_receipt, Mapping):
        return None, "no_adversarial_receipt"
    research = result.get("research")
    research = research if isinstance(research, Mapping) else {}
    report_meta = research.get("report") if isinstance(research.get("report"), Mapping) else {}
    base = Path(task_dir) if task_dir is not None else Path.cwd()
    report_path = _resolve_path(report_meta.get("path"), base)
    if report_path is None or not report_path.is_file():
        fallback = base / "report.md"
        if fallback.is_file():
            report_path = fallback
    if report_path is None or not report_path.is_file():
        return None, "no_research_report"
    reviewed = _reviewed_report_path(report_receipt, result, base)
    if reviewed is None or not reviewed.is_file():
        return None, "reviewed_artifact_unknown"
    if not _same_file(reviewed, report_path):
        return None, "reviewed_artifact_not_report"

    session_dir = report_path.parent
    session_file = session_dir / "research_session.json"
    if not session_file.is_file():
        session_file = base / "research_session.json"
    if not session_file.is_file():
        return None, "no_research_session"
    try:
        state = json.loads(session_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, "unreadable_research_session"
    if not isinstance(state, dict):
        return None, "unreadable_research_session"
    if session_file.parent != session_dir:
        session_dir = session_file.parent

    synthesis = state.get("synthesis")
    if not isinstance(synthesis, Mapping) or not synthesis.get("sections"):
        synthesis_path = session_dir / "synthesis.json"
        try:
            loaded = json.loads(synthesis_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            loaded = None
        synthesis = loaded if isinstance(loaded, Mapping) else synthesis
    if not isinstance(synthesis, Mapping) or not synthesis.get("sections"):
        return None, "no_synthesis_stage_output"

    try:
        from adverge.retrieval import report as report_mod
        from adverge.retrieval import synthesize
    except ImportError:
        return None, "retrieval_unavailable"
    records = report_mod._ok_records(state)
    question = str(state.get("question") or "").strip()
    claims = synthesize._claims(records, question) if records else []
    if not records or not claims:
        return None, "no_canonical_claims"

    plan = state.get("stage_plan") if isinstance(state.get("stage_plan"), Mapping) else {}
    mode = str(plan.get("synthesis_mode") or state.get("mode") or "swarm_solo")
    return {
        "session_file": session_file,
        "session_dir": session_dir,
        "report_path": report_path,
        "synthesis_path": session_dir / "synthesis.json",
        "state": state,
        "synthesis": copy.deepcopy(dict(synthesis)),
        "records": records,
        "claims": claims,
        "question": question,
        "output_format": str(state.get("output_format") or "prose"),
        "task_id": str(state.get("task_id") or session_dir.name),
        "mode": mode,
        "judge_mode": str(plan.get("judge_mode") or mode),
        "utility": bool(plan.get("utility")),
        "mode_source": str(plan.get("synthesis_source") or "global"),
        "judge_source": str(plan.get("judge_source") or "global"),
        "report_receipt": dict(report_receipt),
        "initial_report_text": "",
    }, ""


def _digest(value: Any) -> str:
    if isinstance(value, str):
        payload = value
    else:
        payload = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _artifact_sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _snapshot_files(paths: Sequence[Path]) -> Dict[str, bytes]:
    out: Dict[str, bytes] = {}
    for path in paths:
        try:
            if path.is_file():
                out[str(path)] = path.read_bytes()
        except OSError:
            pass
    return out


def _restore_files(snapshot: Mapping[str, bytes]) -> None:
    for name, data in snapshot.items():
        try:
            Path(name).write_bytes(data)
        except OSError:
            pass


def _write_session_state(path: Path, state: Mapping[str, Any]) -> None:
    try:
        from adverge.storage import atomic
        atomic.atomic_write_text(path, json.dumps(dict(state), indent=2))
    except Exception:
        try:
            tmp = path.with_suffix(path.suffix + ".tmp")
            tmp.write_text(json.dumps(dict(state), indent=2), encoding="utf-8")
            tmp.replace(path)
        except OSError:
            pass


def _candidate_for_gate(result: Mapping[str, Any], report_path: Path) -> Dict[str, Any]:
    candidate = dict(result)
    for key in ("adversarial_review", "adversarial_review_blocked",
                "gate_repair", "previous_status"):
        candidate.pop(key, None)
    candidate["status"] = str(result.get("previous_status")
                              or result.get("status") or "completed")
    candidate["final_output"] = str(report_path)
    return candidate


def _synthesis_packet_upstream(context: Mapping[str, Any]) -> Dict[str, Any]:
    return {
        "question": context.get("question") or "",
        "claims": context.get("claims") or [],
        "record_count": len(context.get("records") or []),
    }


def _write_review_receipt(task_dir: Optional[Path], report: Mapping[str, Any]) -> str:
    from adverge.adversarial import workflow as workflow_mod

    path = workflow_mod._write_reports(
        Path(task_dir).resolve() if task_dir is not None else None, report)
    return path or ""


def _apply_gate_verdict(result: Dict[str, Any], report: Mapping[str, Any],
                        task_dir: Optional[Path],
                        config: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    original_status = result.get("previous_status")
    blocking = _blocking_verdicts(config)
    verdict = str(report.get("verdict") or "").upper()
    blockers = [
        row for row in (result.get("blockers") or [])
        if not (isinstance(row, Mapping)
                and str(row.get("code") or "").startswith("ADVERSARIAL_REVIEW_"))
    ]
    result["adversarial_review"] = dict(report)
    review_path = _write_review_receipt(task_dir, report)
    if review_path:
        result["adversarial_review"]["artifact_path"] = review_path
    if verdict in blocking:
        result["status"] = "blocked"
        prior = original_status or result.get("previous_status")
        if prior and prior != "blocked":
            result["previous_status"] = prior
        blockers.append({
            "code": "ADVERSARIAL_REVIEW_%s" % verdict,
            "detail": "automatic adversarial review returned %s for the delivered artifact"
                      % verdict,
            "verdict": verdict,
            "review_path": review_path,
        })
        result["blockers"] = blockers
        result["adversarial_review_blocked"] = True
        return result
    if original_status:
        result["status"] = original_status
    result.pop("previous_status", None)
    result.pop("adversarial_review_blocked", None)
    if blockers:
        result["blockers"] = blockers
    else:
        result.pop("blockers", None)
    return result


def _unavailable(result: Dict[str, Any], reason: str,
                 initial_report: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    out = dict(result)
    routed = _route_report(initial_report) if isinstance(initial_report, Mapping) else {}
    out["gate_repair"] = {
        "schema": SCHEMA,
        "status": "unavailable",
        "reason": reason,
        "tickets": len(routed.get("tickets") or []),
        "escalations": sum(1 for row in (routed.get("tickets") or [])
                           if row.get("stage") == "escalate"),
    }
    return out


def repair_after_workflow_gate(
    task_id: str,
    task_description: str,
    result: Any,
    *,
    config: Optional[Mapping[str, Any]] = None,
    session_config: Optional[Mapping[str, Any]] = None,
    task_dir: Optional[Path] = None,
) -> Any:
    """Automatically route a blocked workflow gate into its owning stage.

    Returns a new result.  A PASS after bounded repair restores the previous
    success status; any remaining blocking verdict stays blocked with the best
    revision and a lineage receipt.  A repair error or missing owning stage
    leaves the original gate block intact and adds a ``gate_repair`` record.
    """
    if not isinstance(result, dict):
        return result
    report = result.get("adversarial_review")
    if isinstance(report, Mapping) and result.get("adversarial_review_blocked"):
        try:
            from .strategy_lead import append_mailbox

            append_mailbox(
                task_dir, "pipeline_coordinator", "strategy_publication",
                "gate_blocked", "Workflow gate blocked; routing to owning stage",
                data={"verdict": str(report.get("verdict") or "")})
        except Exception:  # noqa: BLE001 - mailbox is bookkeeping
            pass
    if not isinstance(report, Mapping) or not result.get("adversarial_review_blocked"):
        return result
    run_mode = str(result.get("mode")
                   or (session_config or {}).get("mode") or "")
    if run_mode in ("swarm_sequential", "swarm_tasktree"):
        out = dict(result)
        out["gate_repair"] = {"schema": SCHEMA, "status": "skipped",
                              "reason": "chain_mode_owns_artifact"}
        return out
    enabled, max_rounds, reason = _repair_settings(config, session_config)
    if not enabled:
        out = dict(result)
        out["gate_repair"] = {"schema": SCHEMA, "status": "skipped", "reason": reason}
        return out

    context, unavailable_reason = _synthesis_context(result, task_dir)
    if context is None:
        return _unavailable(dict(result), unavailable_reason, report)

    base_task_dir = Path(task_dir).resolve() if task_dir is not None else Path.cwd()
    report_path: Path = context["report_path"]
    session_file: Path = context["session_file"]
    session_dir: Path = context["session_dir"]
    initial_report_text = report_path.read_text(encoding="utf-8", errors="replace")
    context["initial_report_text"] = initial_report_text
    from adverge.retrieval import ac as ac_mod
    from adverge.retrieval import report as report_mod

    snapshot = _snapshot_files([
        report_path,
        session_file,
        context["synthesis_path"],
        session_dir / "report.json",
        session_dir / "claims.json",
        session_dir / "verification_result.json",
    ])
    initial_synthesis = context["synthesis"]
    initial_digest = _digest(initial_synthesis)
    initial_eval = _evaluation_from_report(report)
    evaluated: Dict[str, Dict[str, Any]] = {
        _artifact_sha(initial_report_text): {
            "report": dict(report),
            "evaluation": initial_eval,
            "markdown": initial_report_text,
        }
    }
    runtime: Dict[str, Any] = {"latest_state": dict(context["state"])}

    def assemble(state: Mapping[str, Any]) -> str:
        synthesis = state.get("synthesis")
        if _digest(synthesis) == initial_digest:
            return initial_report_text
        state_copy = dict(context["state"])
        state_copy["synthesis"] = synthesis
        built = report_mod.write_report(
            session_dir, state_copy, context["output_format"])
        runtime["latest_state"] = state_copy
        runtime["latest_report"] = built
        return report_path.read_text(encoding="utf-8", errors="replace")

    def evaluate(artifact_md: str) -> Dict[str, Any]:
        from adverge.adversarial.workflow import apply_workflow_gate

        candidate = _candidate_for_gate(result, report_path)
        reviewed = apply_workflow_gate(
            task_id, task_description, candidate, config=config,
            session_config=session_config, task_dir=base_task_dir)
        new_report = reviewed.get("adversarial_review")
        if not isinstance(new_report, Mapping):
            new_report = {
                "verdict": "NEEDS_REVIEW", "blocking_count": 1,
                "violations": [], "gaps": ["workflow gate returned no receipt"],
            }
        evaluation = _evaluation_from_report(new_report)
        sha = _artifact_sha(artifact_md)
        evaluated[sha] = {
            "report": dict(new_report),
            "evaluation": evaluation,
            "markdown": artifact_md,
        }
        return evaluation

    def validate_stage(stage: str, before: Any, after: Any,
                       packet: Mapping[str, Any]) -> Optional[Sequence[str]]:
        if stage != "synthesis":
            return ["unexpected stage: %s" % stage]
        if not isinstance(after, Mapping):
            return ["synthesis stage output is not a synthesis block"]
        if not isinstance(after.get("sections"), list) or not after.get("sections"):
            return ["synthesis stage produced no grounded sections"]
        if str(after.get("status") or "").lower() != "ok":
            return ["synthesis stage status is %r, expected 'ok'"
                    % after.get("status")]
        return []

    def synthesis_handler(packet: Mapping[str, Any]) -> Dict[str, Any]:
        out = ac_mod.run_panel(
            context["question"], context["records"], config,
            mode=context["mode"], judge_mode=context["judge_mode"],
            utility=context["utility"], mode_source=context["mode_source"],
            judge_source=context["judge_source"], task_id=context["task_id"],
            task_dir=session_dir,
            prior_synthesis=packet.get("original_output"),
            repair_tickets=packet.get("tickets") or [])
        tickets = packet.get("tickets") or []
        return {
            "artifact": out,
            "mode": "synthesis_stage_reentry",
            "notes": ["re-entered synthesis stage for %d ticket(s)" % len(tickets)],
            "usage": out.get("usage") if isinstance(out, Mapping) else None,
        }

    repair_result = stage_repair.run_repair_loop(
        task=task_description,
        contract=str(task_description or ""),
        upstream=_synthesis_packet_upstream(context),
        stages={"synthesis": initial_synthesis},
        assemble=assemble,
        evaluate=evaluate,
        stage_handlers={"synthesis": synthesis_handler},
        stage_order=["synthesis"],
        validate_stage=validate_stage,
        max_rounds=max_rounds,
        lineage_id="",
        workdir=base_task_dir,
        initial_evaluation=initial_eval,
    )

    best_revision = int(repair_result.get("best_revision") or 0)
    best_sha = str(repair_result.get("best_sha256") or "")
    best_entry = evaluated.get(best_sha) or evaluated.get(_artifact_sha(initial_report_text))
    final_report = dict((best_entry or {}).get("report") or report)
    if best_revision == 0:
        _restore_files(snapshot)
    else:
        best_synthesis = (repair_result.get("stages") or {}).get("synthesis")
        new_state = dict(context["state"])
        new_state["synthesis"] = best_synthesis
        _write_session_state(session_file, new_state)
        try:
            synthesis_doc = copy.deepcopy(dict(best_synthesis))
            synthesis_doc["path"] = str(context["synthesis_path"])
            context["synthesis_path"].write_text(
                json.dumps(synthesis_doc, indent=2, sort_keys=True),
                encoding="utf-8")
        except (OSError, TypeError, ValueError):
            pass
        # The gate reviewed the exact bytes produced by the assembly step.
        # Rewriting the report here would mint a new generated_at timestamp and
        # invalidate the approved artifact hash for the Strategy Lead.
        best_markdown = str((best_entry or {}).get("markdown") or "")
        if best_markdown:
            try:
                report_path.write_text(best_markdown, encoding="utf-8")
            except OSError:
                pass
        runtime["latest_state"] = new_state
        final_report = dict(best_entry.get("report") or final_report)

    # Output repair must keep the original prompt understanding and workflow
    # mapping in view: the repaired synthesis is constrained by the same
    # question, work kind, mode and axes that planned the run. Record the
    # reconciliation (never a silent rewrite; never a new gate by itself).
    try:
        from adverge.phases import workflow_mapping as _workflow_mapping

        _state = context.get("state") or {}
        _plan = _state.get("task_plan") if isinstance(
            _state.get("task_plan"), Mapping) else {}
        _mapping = ((_plan.get("workflow_mapping")
                     if isinstance(_plan, Mapping) else None)
                    or _state.get("workflow_mapping"))
        if not isinstance(_mapping, Mapping):
            _mapping = _workflow_mapping.build(
                task_description, _state.get("query_understanding") or {},
                "", mode=context.get("mode") or "swarm_solo",
                config=config, session=_state)
        _repair_reconciliation = _workflow_mapping.reconcile(
            _state.get("query_understanding") or {}, _mapping,
            phase="repair", repair=True,
            findings=_evaluation_from_report(report).get("tickets") or [],
            mode=context.get("mode") or "")
        try:
            (base_task_dir / "understanding_reconciliation.json").write_text(
                json.dumps(_repair_reconciliation, indent=2, sort_keys=True),
                encoding="utf-8")
        except OSError:
            pass
    except Exception:  # noqa: BLE001 - reconciliation is evidence, not a gate
        _repair_reconciliation = {}
    out = dict(result)
    out["final_output"] = str(report_path)
    research = out.get("research")
    if isinstance(research, dict):
        report_meta = research.get("report")
        if isinstance(report_meta, dict):
            built_report = runtime.get("latest_report")
            if isinstance(built_report, Mapping):
                counts = built_report.get("counts") or {}
                report_meta.update({
                    "path": str(report_path),
                    "claims": counts.get("claims", report_meta.get("claims")),
                    "sources_cited": counts.get("sources_cited",
                                                report_meta.get("sources_cited")),
                    "gaps": len(built_report.get("gaps") or []),
                    "method": built_report.get("method", report_meta.get("method")),
                })
        research["synthesis_repair"] = {
            "stage": "synthesis",
            "status": repair_result.get("status"),
            "best_revision": best_revision,
        }
    out = _apply_gate_verdict(out, final_report, base_task_dir, config)
    revisions = list(repair_result.get("revisions") or [])
    changed_stages: List[str] = []
    for row in revisions:
        for stage in row.get("changed_stages") or []:
            if stage not in changed_stages:
                changed_stages.append(stage)
    repair_ledger = repair_result.get("claim_ledger")
    repair_ledger = repair_ledger if isinstance(repair_ledger, Mapping) else {}
    repair_claims = [row for row in (repair_ledger.get("claims") or [])
                     if isinstance(row, Mapping)]
    final_claim_status = str((repair_claims[-1] if repair_claims else {}).get("status") or "")
    out["gate_repair"] = {
        "schema": SCHEMA,
        "status": repair_result.get("status"),
        "lineage_id": repair_result.get("lineage_id"),
        "best_revision": best_revision,
        "revision_count": len(revisions),
        "changed_stages": changed_stages,
        "verdict": final_report.get("verdict"),
        "blocking_count": final_report.get("blocking_count"),
        "initial_verdict": report.get("verdict"),
        "initial_blocking_count": report.get("blocking_count"),
        "max_rounds": max_rounds,
        "lineage_path": str(base_task_dir / "repair_lineage.json"),
        "unresolved_tickets": len(repair_result.get("unresolved_tickets") or []),
        "limits": list(repair_result.get("limits") or []),
        "spec_gaps": list(repair_result.get("spec_gaps") or []),
        "claim_status": final_claim_status,
        "retraction_count": len(repair_ledger.get("retractions") or []),
        "reconciliation": _repair_reconciliation,
    }
    return out
