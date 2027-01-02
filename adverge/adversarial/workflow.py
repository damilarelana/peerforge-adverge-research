"""Automatic workflow completion gate for the adversarial reviewer.

Every completed product run gets one read-only adversarial review of its
delivered artifact/text against the operator's task and the packaged product
contract.  Critic lanes use the product's configured provider by default; no
external harness command or per-run paths are required from a nominal user.

The gate is fail-closed: ``FAIL`` and ``NEEDS_REVIEW`` block acceptance by
default.  An operator can tune it under ``adversarial_gate`` in config or set
``ADVERGE_ADVERSARIAL_AUTO=0`` for a one-off opt-out.
"""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

from . import evidence as _evidence
from . import formal_strictness as _formal
from . import providers as _providers
from . import review as _review

SUCCESS_STATUSES = {"completed", "winner_selected", "success", "ok", "done"}
DEFAULT_BLOCKING = ("FAIL", "NEEDS_REVIEW")
DEFAULT_MAX_ARTIFACT_CHARS = 120_000
DEFAULT_MAX_ARTIFACT_LINES = 3_500


def _config_block(config: Optional[Mapping[str, Any]]) -> Mapping[str, Any]:
    block = (config or {}).get("adversarial_gate") if isinstance(config, Mapping) else None
    return block if isinstance(block, Mapping) else {}


def _skip_reason(config: Optional[Mapping[str, Any]],
                 session_config: Optional[Mapping[str, Any]]) -> str:
    if os.environ.get("ADVERGE_ADVERSARIAL_AUTO", "").strip().lower() in {
            "0", "false", "off", "no"}:
        return "env_disabled"
    if isinstance(session_config, Mapping) and session_config.get("_skip_adversarial_gate"):
        return "session_disabled"
    block = _config_block(config)
    if block.get("enabled") is False:
        return "config_disabled"
    return ""


def _contract_path() -> Optional[Path]:
    root = Path(__file__).resolve().parents[2]
    for candidate in (root / "docs" / "adversarial_contract.md",
                      Path.cwd() / "docs" / "adversarial_contract.md"):
        if candidate.is_file():
            return candidate
    return None


def _read_bounded(path: Path, max_chars: int = DEFAULT_MAX_ARTIFACT_CHARS) -> str:
    try:
        if not path.is_file() or path.stat().st_size > 4 * 1024 * 1024:
            return ""
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    text = raw.strip()
    if len(text) > max_chars:
        return text[:max_chars] + "\n... [truncated; artifact exceeds review bound]"
    return text


def _artifact_text(result: Mapping[str, Any],
                   task_dir: Optional[Path]) -> tuple[str, str, str]:
    for key in ("final_output", "final_artifact"):
        value = result.get(key)
        if isinstance(value, (str, Path)) and str(value).strip():
            path = Path(str(value)).expanduser()
            if path.is_file():
                text = _read_bounded(path)
                if text:
                    return text, path.name, str(path)
    for key in ("report", "report_text", "final_report", "output", "final_answer",
                "answer", "summary", "text", "message"):
        value = result.get(key)
        if isinstance(value, Mapping):
            text = json.dumps(value, indent=2, sort_keys=True, default=str)
            if text.strip() and text.strip() != "{}":
                return text[:DEFAULT_MAX_ARTIFACT_CHARS], "%s.json" % key, ""
        elif isinstance(value, str) and len(value.strip()) >= 20:
            return value.strip()[:DEFAULT_MAX_ARTIFACT_CHARS], "%s.md" % key, ""
    if isinstance(task_dir, Path):
        for rel in ("final/stage_output.md", "final_output.md", "report.md",
                    "result.md", "output.md"):
            path = task_dir / rel
            if path.is_file():
                text = _read_bounded(path)
                if text:
                    return text, path.name, str(path)
    return "", "", ""


def _artifact_file_path(result: Mapping[str, Any],
                        task_dir: Optional[Path]) -> Optional[Path]:
    for key in ("final_output", "final_artifact"):
        value = result.get(key)
        if isinstance(value, (str, Path)) and str(value).strip():
            path = Path(str(value)).expanduser()
            if path.is_file():
                return path
    if isinstance(task_dir, Path):
        for rel in ("final/stage_output.md", "final_output.md", "report.md",
                    "result.md", "output.md"):
            path = task_dir / rel
            if path.is_file():
                return path
    return None


def _substantive_violations(check: Mapping[str, Any]) -> list:
    reasons = [str(row) for row in (check.get("reasons") or []) if str(row).strip()]
    if not reasons:
        reasons = ["artifact lacks substantive content or concrete evidence"]
    violations = []
    for reason in reasons:
        material = "content_evidence|%s" % reason
        violations.append({
            "id": "content-%s" % hashlib.sha256(material.encode("utf-8")).hexdigest()[:12],
            "severity": "high",
            "category": "content_evidence",
            "title": "Substantive evidence gate: %s" % reason,
            "file": "",
            "line": 0,
            "contract": "The artifact must contain substantive, readable content and at least one concrete evidence unit.",
            "impact": "An empty, stub or no-research artifact must not be published.",
            "remediation": "Re-enter the owning content stage and produce a substantive artifact with concrete evidence; do not merely relabel a stub.",
            "test_requirement": "Re-run the workflow gate and publication approval after repairing the artifact.",
            "evidence": reason[:400],
            "lane": "content_evidence",
            "deterministic": True,
            "sources": ["content_evidence", "substantive_evidence"],
        })
    return violations


def _builder_family(result: Mapping[str, Any], provider_info: Mapping[str, Any]) -> str:
    for key in ("builder_family", "model_family", "producer_family"):
        value = str(result.get(key) or "").strip()
        if value:
            return value
    provider = result.get("provider")
    if isinstance(provider, Mapping):
        for key in ("model", "model_family", "provider_id"):
            value = str(provider.get(key) or "").strip()
            if value:
                return value
    for key in ("model", "provider_id"):
        value = str(provider_info.get(key) or "").strip()
        if value:
            return value
    return ""


def _attach_gate_evidence(report: Dict[str, Any],
                          task_dir: Optional[Path],
                          task_id: str) -> Dict[str, Any]:
    """Attach evidence-bound receipts for each deterministic gate component."""
    artifact = report.get("artifact") if isinstance(report.get("artifact"), Mapping) else {}
    artifact_sha = str(artifact.get("sha256") or "").lower()
    receipts: list = []

    verdict = str(report.get("verdict") or "").upper()
    review_payload = {
        "task_id": task_id,
        "verdict": verdict,
        "blocking_count": int(report.get("blocking_count") or 0),
        "lanes": [
            {"lane": row.get("lane"), "status": row.get("status"),
             "verdict": row.get("verdict")}
            for row in (report.get("lanes") or [])
            if isinstance(row, Mapping)
        ],
        "deterministic_checks": list(
            (report.get("deterministic") or {}).get("checks") or []),
        "violation_ids": [
            str(row.get("id") or "")
            for row in (report.get("violations") or [])
            if isinstance(row, Mapping)
        ][:100],
    }
    receipts.append(_evidence.bind_receipt(
        check="adversarial_review",
        cmd="in-process:adverge.adversarial.workflow.apply_workflow_gate:adversarial_review",
        rc=0 if verdict in ("PASS", "PASS_WITH_NOTES") else 1,
        payload=review_payload,
        task_dir=task_dir,
        artifact_sha256=artifact_sha,
        name="%s-adversarial_review" % task_id,
    ))

    substantive = report.get("substantive_evidence")
    if isinstance(substantive, Mapping):
        sub_ok = substantive.get("status") in {"disabled", "skip", "not_applicable"} \
            or bool(substantive.get("ok"))
        receipts.append(_evidence.bind_receipt(
            check="substantive_evidence",
            cmd="in-process:adverge.pipeline.substantive_evidence.evaluate_substantive_evidence",
            rc=0 if sub_ok else 1,
            payload={
                "task_id": task_id,
                "status": substantive.get("status"),
                "ok": bool(substantive.get("ok")),
                "reasons": list(substantive.get("reasons") or []),
                "metrics": dict(substantive.get("metrics") or {}),
            },
            task_dir=task_dir,
            artifact_sha256=artifact_sha,
            name="%s-substantive_evidence" % task_id,
        ))

    formal = report.get("formal_strictness")
    if isinstance(formal, Mapping):
        formal_failed = bool(formal.get("blocked")) or \
            str(formal.get("status") or "").lower() in {"error", "fail", "failed"}
        receipts.append(_evidence.bind_receipt(
            check="formal_strictness",
            cmd="in-process:adverge.adversarial.formal_strictness.evaluate_formal_strictness",
            rc=1 if formal_failed else 0,
            payload={
                "task_id": task_id,
                "applicable": formal.get("applicable"),
                "status": formal.get("status"),
                "blocked": bool(formal.get("blocked")),
                "checks": [
                    {"name": row.get("name"), "status": row.get("status")}
                    for row in (formal.get("checks") or [])
                    if isinstance(row, Mapping)
                ],
                "violation_ids": [
                    str(row.get("id") or "")
                    for row in (formal.get("violations") or [])
                    if isinstance(row, Mapping)
                ][:100],
                "signals": list(formal.get("signals") or []),
            },
            task_dir=task_dir,
            artifact_sha256=artifact_sha,
            name="%s-formal_strictness" % task_id,
        ))

    final = report.get("final_verification")
    if isinstance(final, Mapping):
        final_status = str(final.get("status") or "").lower()
        final_failed = bool(final.get("blocked")) or \
            final_status in {"error", "failed", "findings"}
        receipts.append(_evidence.bind_receipt(
            check="final_verification",
            cmd="in-process:adverge.pipeline.final_verification.evaluate_final_verification",
            rc=1 if final_failed else 0,
            payload={
                "task_id": task_id,
                "applicable": final.get("applicable"),
                "status": final.get("status"),
                "ok": final.get("ok"),
                "blocked": bool(final.get("blocked")),
                "checks": [
                    {"name": row.get("name"), "status": row.get("status")}
                    for row in (final.get("checks") or [])
                    if isinstance(row, Mapping)
                ],
                "violation_ids": [
                    str(row.get("id") or "")
                    for row in (final.get("violations") or [])
                    if isinstance(row, Mapping)
                ][:100],
            },
            task_dir=task_dir,
            artifact_sha256=artifact_sha,
            name="%s-final_verification" % task_id,
        ))

    report["evidence_receipts"] = receipts
    report["evidence_bound"] = _evidence.summarize_receipts(receipts, task_dir)
    return report


def _blocked_content_report(task_id: str, task_description: str,
                            artifact_path: Path, name: str,
                            check: Mapping[str, Any],
                            violations: list,
                            task_dir: Optional[Path] = None) -> Dict[str, Any]:
    raw = b""
    try:
        raw = artifact_path.read_bytes()
    except OSError:
        pass
    not_applicable = {
        "applicable": False, "status": "not_applicable", "ok": True,
        "blocked": False, "violations": [], "checks": [], "signals": [],
    }
    report = {
        "schema": _review.REVIEW_SCHEMA,
        "id": "workflow-%s" % task_id,
        "scope": "workflow:%s" % task_id,
        "verdict": "FAIL",
        "blocking_count": len(violations),
        "violations": violations,
        "contracts": {"title": "workflow-output", "sources": []},
        "files_reviewed": [],
        "lanes": [],
        "notes": ["Critic lanes skipped because the reviewed artifact is empty or a stub."],
        "gaps": [],
        "deterministic": {"violations": violations, "checks": ["substantive_evidence"]},
        "substantive_evidence": dict(check),
        "formal_strictness": dict(not_applicable),
        "final_verification": dict(not_applicable),
        "topology": _review.topology_payload([]),
        "provenance": {"identity_separated": False},
        "artifact": {
            "name": name,
            "path": str(artifact_path),
            "sha256": hashlib.sha256(raw).hexdigest(),
        },
    }
    _attach_gate_evidence(report, task_dir, task_id)
    return report


def _synthetic_diff(name: str, text: str) -> str:
    lines = text.splitlines()[:DEFAULT_MAX_ARTIFACT_LINES]
    if not lines:
        return ""
    added = "\n".join("+" + line for line in lines)
    return ("diff --git a/%s b/%s\n--- /dev/null\n+++ b/%s\n@@ -0,0 +1,%d @@\n%s\n"
            % (name, name, name, len(lines), added))


def _materialized_review_diff(result: Mapping[str, Any]) -> str:
    """Add the final winner's materialized files and verification outcome.

    Only the last stage's winning agent is part of the delivered artifact.
    Earlier rounds, losing agents and stale workspaces are not reviewed: their
    failed attempts are history, not the deliverable.
    """
    if not isinstance(result, Mapping):
        return ""
    stages = result.get("stages")
    if not isinstance(stages, list):
        return ""
    last_stage = next((row for row in reversed(stages)
                       if isinstance(row, Mapping)), None)
    if last_stage is None:
        return ""
    winner = str(last_stage.get("winner") or "")
    verification = last_stage.get("verification")
    if not winner or not isinstance(verification, Mapping):
        return ""
    info = verification.get(winner)
    if not isinstance(info, Mapping):
        return ""
    workspace = info.get("workspace")
    materialization = info.get("materialization")
    if not isinstance(materialization, Mapping):
        return ""
    blocks: list[str] = []
    seen: set[str] = set()
    for row in (materialization.get("files") or []):
        if not isinstance(row, Mapping):
            continue
        rel = str(row.get("path") or "").strip()
        if not rel or rel in seen or Path(rel).is_absolute():
            continue
        disk = (Path(str(workspace)) / rel) if workspace else None
        if disk is None or not disk.is_file():
            continue
        text = _read_bounded(disk, 24000)
        if text:
            seen.add(rel)
            blocks.append(_synthetic_diff(rel, text))
    summary = {key: info.get(key) for key in (
        "pytest", "pytest_output", "mypy_exit", "mypy_output",
        "ruff_exit", "ruff_output", "coverage_line", "coverage_branch",
        "canary_all_failed", "tests_present", "verification_passed",
        "failure_reason", "gate_states",
    ) if key in info}
    summary["winner"] = winner
    summary["files"] = [
        str(item.get("path") or "") for item in (materialization.get("files") or [])
        if isinstance(item, Mapping) and item.get("path")
    ]
    if summary:
        blocks.append(_synthetic_diff(
            "verification/%s-stage%s.json" % (winner, last_stage.get("stage", 0)),
            json.dumps(summary, indent=2, sort_keys=True, default=str)))
    return "\n".join(block for block in blocks if block)


def _write_reports(task_dir: Optional[Path], report: Mapping[str, Any]) -> str:
    if not isinstance(task_dir, Path):
        return ""
    try:
        if not task_dir.is_dir():
            return ""
        json_path = task_dir / "adversarial_review.json"
        md_path = task_dir / "adversarial_review.md"
        json_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                             encoding="utf-8")
        md_path.write_text(_review.render_markdown(report), encoding="utf-8")
        return str(json_path)
    except OSError:
        return ""


def _default_identities(invoke: Any) -> Dict[str, Dict[str, str]]:
    if invoke is None:
        return {}
    return {
        str(lane["id"]): {
            "harness": "custom",
            "model": "custom",
            "session": "adversarial-%s-%s" % (lane["id"], uuid.uuid4().hex[:10]),
        }
        for lane in _review.LANES
    }


def apply_workflow_gate(
    task_id: str,
    task_description: str,
    result: Any,
    *,
    config: Optional[Mapping[str, Any]] = None,
    session_config: Optional[Mapping[str, Any]] = None,
    task_dir: Optional[Path] = None,
    invoke: Any = None,
    critic_identities: Optional[Mapping[str, Any]] = None,
    timeout: float = _review.DEFAULT_TIMEOUT,
) -> Any:
    """Run one automatic adversarial review on a completed workflow result.

    Returns the same result object with an ``adversarial_review`` receipt.
    ``FAIL``/``NEEDS_REVIEW`` turn an otherwise completed result into
    ``status="blocked"`` with a structured blocker unless the caller supplies
    ``blocking_verdicts`` in config or overrides the gate.
    """
    if not isinstance(result, dict):
        return result
    if result.get("adversarial_review"):
        return result
    reason = _skip_reason(config, session_config)
    if reason:
        result["adversarial_review"] = {"status": "skipped", "reason": reason}
        return result
    if str(result.get("status") or "").lower() not in SUCCESS_STATUSES:
        result["adversarial_review"] = {"status": "skipped", "reason": "non_success_result"}
        return result

    tdir = Path(task_dir).resolve() if task_dir is not None else None
    if tdir is not None and not tdir.is_dir():
        tdir = None
    artifact, name, artifact_path = _artifact_text(result, tdir)
    if not artifact:
        empty_path = _artifact_file_path(result, tdir)
        if empty_path is not None:
            try:
                from adverge.pipeline.substantive_evidence import evaluate_substantive_evidence
                check = evaluate_substantive_evidence(
                    artifact_path=empty_path, task_dir=tdir, config=config,
                    session_config=session_config)
            except Exception as exc:  # noqa: BLE001 - fail closed
                check = {"schema": "adverge.substantive_evidence/1",
                         "status": "error", "ok": False,
                         "reasons": ["substantive gate error: %s" % exc],
                         "metrics": {}}
            if check.get("status") not in {"disabled", "skip"} and not check.get("ok"):
                violations = _substantive_violations(check)
                report = _blocked_content_report(
                    task_id, str(task_description or ""), empty_path,
                    empty_path.name, check, violations, tdir)
                path = _write_reports(tdir, report)
                if path:
                    report["artifact_path"] = path
                result["adversarial_review"] = report
                block = _config_block(config)
                configured = block.get("blocking_verdicts")
                if block.get("blocking") is False:
                    blocking = set()
                elif configured is None:
                    blocking = set(DEFAULT_BLOCKING)
                elif isinstance(configured, str):
                    blocking = {configured.upper()}
                else:
                    blocking = {str(v).upper() for v in configured}
                if str(report.get("verdict") or "").upper() in blocking:
                    result["previous_status"] = result.get("status")
                    result["status"] = "blocked"
                    result.setdefault("blockers", []).append({
                        "code": "ADVERSARIAL_REVIEW_FAIL",
                        "detail": "automatic adversarial review returned FAIL for an empty/stub artifact",
                        "verdict": "FAIL",
                        "review_path": path or "",
                    })
                    result["adversarial_review_blocked"] = True
                return result
        result["adversarial_review"] = {"status": "skipped", "reason": "no_reviewable_artifact"}
        return result

    provider_info: Dict[str, Any] = {}
    if invoke is None:
        invoke, provider_identities, provider_info = _providers.build_provider_invoke(
            saved_only=False, timeout=timeout)
        if critic_identities is None:
            critic_identities = provider_identities or None
    if critic_identities is None:
        critic_identities = _default_identities(invoke)

    contract_doc = _contract_path()
    constitution_texts: Dict[str, str] = {}
    if contract_doc is not None:
        text = _read_bounded(contract_doc, 24_000)
        if text:
            constitution_texts[contract_doc.name] = text
    if artifact_path:
        try:
            artifact_location = Path(str(artifact_path)).resolve()
        except OSError:
            artifact_location = Path(str(artifact_path))
        inside = False
        if tdir is not None:
            try:
                inside = artifact_location == tdir or tdir in artifact_location.parents
            except (OSError, AttributeError):
                inside = False
        location_note = (
            "The reviewed diff is a synthetic rendering of the delivered "
            "artifact stored at %s; task directory: %s." % (artifact_location, tdir or "(none)"))
        if inside:
            location_note += (
                " The artifact is inside the task directory, which is under "
                "the configured user data/state root; this satisfies the "
                "user-data/state-root contract.")
        constitution_texts["workflow_artifact_location.md"] = location_note
    diff_text = _synthetic_diff(name or "workflow_output.md", artifact)
    materialized_diff = _materialized_review_diff(result)
    if materialized_diff:
        diff_text = (diff_text + "\n" + materialized_diff).strip()
    # The retrieved evidence is data appended to the task prompt for the
    # generator, not a specification. Parsing it as spec made ordinary quoted
    # lines containing "never" become negation constraints and blocked a
    # completed task-tree artifact for quote text (false positive).
    operator_task = (session_config or {}).get("_operator_task")
    if not isinstance(operator_task, str) or not operator_task.strip():
        operator_task = str(task_description or "")
    marker = "\n\n## RETRIEVED EVIDENCE"
    spec_text = (operator_task.split(marker, 1)[0]
                 if marker in operator_task else operator_task)
    report = _review.run_adversarial_review(
        spec_text=spec_text,
        diff_text=diff_text,
        contract={"title": "workflow-output", "require_tests": False},
        constitution_texts=constitution_texts,
        builder_identity={"harness": "workflow", "model": "workflow",
                          "session": "workflow-%s-%s" % (task_id, uuid.uuid4().hex[:10])},
        critic_identities=critic_identities,
        invoke=invoke,
        scope="workflow:%s" % task_id,
        timeout=timeout,
    )
    # Formal/math strictness is part of this same gate, not a parallel route:
    # non-math work passes through untouched; math-shaped work gets mechanical
    # Lean/zero-float/LaTeX findings that compound the critic verdict.
    try:
        formal = _formal.evaluate_formal_strictness(
            artifact_text=artifact, task_dir=tdir, config=config,
            task_description=str(task_description or ""))
    except Exception as exc:  # noqa: BLE001 - fail closed for math, named error
        formal = {
            "schema": _formal.SCHEMA,
            "applicable": True,
            "status": "error",
            "blocked": True,
            "violations": [_formal._violation(
                category="formal_strictness_error",
                title="Formal strictness gate failed",
                clause="math-shaped work must pass formal strictness checks",
                impact="No formal verdict exists for this run; an absent verdict is never a clean verdict.",
                remediation="Inspect the gate error and re-run the gate.",
                evidence="%s: %s" % (type(exc).__name__, exc),
            )],
            "checks": [],
            "sources": [],
            "signals": [],
            "residual_trust": [],
            "error": "%s: %s" % (type(exc).__name__, exc),
        }
    report["formal_strictness"] = formal
    extra_violations = list(formal.get("violations") or [])

    # Content evidence gate: stacked into the same receipt so an empty/stub
    # artifact is a repairable adversarial failure rather than a silent pass.
    substantive_check: Dict[str, Any] = {
        "schema": "adverge.substantive_evidence/1",
        "status": "not_applicable", "ok": True, "reasons": [], "metrics": {},
    }
    if artifact_path:
        try:
            from adverge.pipeline.substantive_evidence import evaluate_substantive_evidence
            substantive_check = evaluate_substantive_evidence(
                artifact_path=Path(artifact_path), task_dir=tdir, config=config,
                session_config=session_config)
        except Exception as exc:  # noqa: BLE001 - fail closed
            substantive_check = {
                "schema": "adverge.substantive_evidence/1",
                "status": "error", "ok": False,
                "reasons": ["substantive gate error: %s" % exc], "metrics": {},
            }
        if substantive_check.get("status") not in {"disabled", "skip", "not_applicable"} \
                and not substantive_check.get("ok"):
            extra_violations.extend(_substantive_violations(substantive_check))
    report["substantive_evidence"] = substantive_check

    # Executable final verification is math-scoped and stacked inside this
    # same gate: non-math is untouched; math adds replay/Lean/referee checks.
    final_check: Dict[str, Any] = {
        "schema": "adverge.final_verification/1",
        "applicable": False, "status": "not_applicable", "ok": True,
        "blocked": False, "violations": [], "checks": [], "signals": [],
    }
    try:
        from adverge.pipeline.final_verification import evaluate_final_verification
        final_check = evaluate_final_verification(
            artifact_text=artifact, task_dir=tdir, config=config,
            task_description=str(task_description or ""),
            builder_family=_builder_family(result, provider_info))
    except Exception as exc:  # noqa: BLE001 - fail closed for math work
        final_check = {
            "schema": "adverge.final_verification/1",
            "applicable": True, "status": "error", "ok": False,
            "blocked": True,
            "violations": [{
                "id": "final-gate-error",
                "severity": "high", "category": "final_verification",
                "title": "Final verification gate failed: %s: %s" % (type(exc).__name__, exc),
                "file": "", "line": 0,
                "contract": "math work must pass executable final verification",
                "impact": "No executable verification verdict exists; an absent verdict is not a pass.",
                "remediation": "Inspect the final-verification error and re-run the gate.",
                "test_requirement": "Re-run the workflow gate after fixing the error.",
                "evidence": "%s: %s" % (type(exc).__name__, exc),
                "lane": "final_verification", "deterministic": True,
                "sources": ["final_verification"],
            }],
            "checks": [], "sources": [], "signals": [], "residual_trust": [],
        }
    report["final_verification"] = final_check
    extra_violations.extend(list(final_check.get("violations") or []))

    if extra_violations:
        combined = _review._dedupe_violations(
            list(report.get("violations") or []) + extra_violations)
        report["violations"] = combined
        blocking = [
            item for item in combined
            if _review._contract.SEVERITY_RANK.get(
                str(item.get("severity")), 2) >= 2
        ]
        report["blocking_count"] = len(blocking)
        if blocking:
            report["verdict"] = "FAIL"
        det = dict(report.get("deterministic") or {})
        det["violations"] = list(det.get("violations") or []) + extra_violations
        checks = list(det.get("checks") or [])
        for name in ("formal_strictness", "substantive_evidence", "final_verification"):
            if name not in checks:
                checks.append(name)
        det["checks"] = checks
        report["deterministic"] = det
    if provider_info:
        report["provider"] = provider_info
    artifact_bytes = artifact.encode("utf-8")
    if artifact_path:
        try:
            candidate = Path(artifact_path)
            if candidate.is_file():
                artifact_bytes = candidate.read_bytes()
        except OSError:
            pass
    report["artifact"] = {
        "name": name or "",
        "path": artifact_path or "",
        "sha256": hashlib.sha256(artifact_bytes).hexdigest(),
    }
    _attach_gate_evidence(report, tdir, task_id)
    path = _write_reports(tdir, report)
    if path:
        report["artifact_path"] = path
    result["adversarial_review"] = report

    block = _config_block(config)
    configured = block.get("blocking_verdicts")
    if configured is None:
        blocking = set(DEFAULT_BLOCKING)
    elif isinstance(configured, str):
        blocking = {configured.upper()}
    else:
        blocking = {str(v).upper() for v in configured}
    if block.get("blocking") is False:
        blocking = set()

    if str(report.get("verdict") or "").upper() in blocking:
        verdict = str(report.get("verdict") or "").upper()
        result["previous_status"] = result.get("status")
        result["status"] = "blocked"
        blockers = list(result.get("blockers") or [])
        blockers.append({
            "code": "ADVERSARIAL_REVIEW_%s" % verdict,
            "detail": "automatic adversarial review returned %s for the delivered artifact"
                      % verdict,
            "verdict": verdict,
            "review_path": path or "",
        })
        result["blockers"] = blockers
        result["adversarial_review_blocked"] = True
    return result
