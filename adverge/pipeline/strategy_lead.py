"""Two-lead separation: Strategic Co-Lead charter, mailbox and publication approval.

The Strategic/Publication Co-Lead is separate from the discovery/repair loop:
it fixes stopping conditions before dispatch, communicates through a file
mailbox, and approves publication only after the gate receipt and artifact
hash are verified. Discovery and repair produce candidate artifacts only.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from adverge.adversarial import evidence as _gate_evidence
from adverge.pipeline import provenance_ledger as _claim_ledger
from adverge.pipeline.substantive_evidence import evaluate_substantive_evidence

SCHEMA = "adverge.strategy_lead/1"
CHARTER_SCHEMA = "adverge.strategy_charter/1"
MAILBOX_SCHEMA = "adverge.strategy_mailbox/1"
LEAD_NAME = "strategy_publication"
COORDINATOR_NAME = "pipeline_coordinator"
SUCCESS_STATUSES = {"completed", "winner_selected", "success", "ok", "done"}
PASS_VERDICTS = {"PASS", "PASS_WITH_NOTES"}
REPORT_NAME = "strategy_lead.json"
CHARTER_NAME = "strategy_charter.json"
MAILBOX_NAME = "strategy_mailbox.jsonl"


def _config_block(config: Optional[Mapping[str, Any]]) -> Mapping[str, Any]:
    block = (config or {}).get("strategy_lead") if isinstance(config, Mapping) else None
    return block if isinstance(block, Mapping) else {}


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _digest(value: Any) -> str:
    if isinstance(value, str):
        payload = value
    else:
        payload = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _resolve(value: Any, task_dir: Optional[Path]) -> Optional[Path]:
    text = str(value or "").strip()
    if not text:
        return None
    path = Path(text).expanduser()
    if not path.is_absolute() and task_dir is not None:
        candidate = Path(task_dir) / path
        if candidate.exists():
            path = candidate
    return path


def _read_json(path: Optional[Path]) -> Any:
    if path is None:
        return None
    try:
        if not Path(path).is_file():
            return None
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None


def _write_json(path: Path, payload: Mapping[str, Any]) -> str:
    try:
        directory = Path(path).parent
        if not directory.is_dir():
            return ""
        tmp = directory / (Path(path).name + ".tmp")
        tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n",
                       encoding="utf-8")
        os.replace(tmp, path)
        return str(path)
    except OSError:
        return ""


def _stopping_conditions(config: Optional[Mapping[str, Any]],
                         session_config: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    cfg = _mapping(config)
    sess = _mapping(session_config)
    loop = _mapping(cfg.get("loop"))
    gate = _mapping(cfg.get("adversarial_gate"))
    repair = _mapping(gate.get("repair"))
    budget = _mapping(cfg.get("budget"))
    limits = _mapping(cfg.get("limits"))
    meta = _mapping(cfg.get("meta"))
    budget_cap = budget.get("limit_usd", budget.get("limit"))
    if budget_cap is None:
        budget_cap = meta.get("max_cost_per_run")
    if budget_cap is None:
        budget_cap = sess.get("max_cost_usd", sess.get("budget"))
    return {
        "max_rounds": sess.get("max_rounds", loop.get("max_rounds", cfg.get("max_rounds"))),
        "max_repair_rounds": repair.get("max_rounds", 2),
        "budget_cap_usd": budget_cap,
        "time_limit_s": limits.get("time_limit_s", sess.get("time_limit_s")),
        "gate_required": bool(gate.get("enabled", True)),
        "human_contact": "strategy_lead_only",
    }


def append_mailbox(task_dir: Optional[Path], sender: str, recipient: str,
                   kind: str, message: str,
                   *, data: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Append one record to the file mailbox shared by the two leads."""
    if task_dir is None:
        return {}
    directory = Path(task_dir)
    if not directory.is_dir():
        return {}
    entry = {
        "schema": MAILBOX_SCHEMA,
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "sender": sender,
        "recipient": recipient,
        "kind": kind,
        "message": str(message),
        "data": dict(data or {}),
    }
    try:
        with (directory / MAILBOX_NAME).open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, sort_keys=True) + "\n")
    except OSError:
        return {}
    return entry


def read_mailbox(task_dir: Optional[Path]) -> List[Dict[str, Any]]:
    if task_dir is None:
        return []
    path = Path(task_dir) / MAILBOX_NAME
    try:
        if not path.is_file():
            return []
        rows = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                rows.append(row)
        return rows
    except OSError:
        return []


def open_strategy_charter(
    task_id: str,
    task_description: str,
    *,
    config: Optional[Mapping[str, Any]] = None,
    session_config: Optional[Mapping[str, Any]] = None,
    task_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Write the co-lead's pre-dispatch strategy charter and stopping rules."""
    directory = Path(task_dir) if task_dir is not None else None
    if directory is not None:
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            directory = None
    if directory is not None:
        existing = _read_json(directory / CHARTER_NAME)
        if isinstance(existing, Mapping) and existing.get("lead") == LEAD_NAME:
            return dict(existing)
    record = {
        "schema": CHARTER_SCHEMA,
        "lead": LEAD_NAME,
        "coordinator": COORDINATOR_NAME,
        "task_id": task_id,
        "task_sha256": _digest(task_description or ""),
        "written_before_dispatch": True,
        "stopping_conditions": _stopping_conditions(config, session_config),
        "human_contact": {"owner": LEAD_NAME, "discovery_contact": "none"},
        "chartered_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    if directory is not None:
        _write_json(directory / CHARTER_NAME, record)
        append_mailbox(
            directory, LEAD_NAME, COORDINATOR_NAME, "charter",
            "Stopping conditions fixed before dispatch",
            data={"stopping_conditions": record["stopping_conditions"]})
    return record


def _lifecycle(task_dir: Optional[Path], record: Dict[str, Any],
               *, gate_data: Optional[Mapping[str, Any]] = None) -> None:
    charter = _read_json(Path(task_dir) / CHARTER_NAME) if task_dir is not None else None
    record["charter_present"] = isinstance(charter, Mapping) and charter.get("lead") == LEAD_NAME
    if isinstance(charter, Mapping):
        record["charter_sha256"] = _digest(dict(charter))
        record["stopping_conditions"] = dict(_mapping(charter.get("stopping_conditions")))
    if gate_data is not None:
        append_mailbox(
            task_dir, COORDINATOR_NAME, LEAD_NAME, "gate_result",
            "Gate result recorded for publication decision", data=gate_data)
    append_mailbox(
        task_dir, LEAD_NAME, COORDINATOR_NAME, "decision",
        "Publication decision: %s" % record.get("status"),
        data={"decision": record.get("decision"), "status": record.get("status"),
              "reasons": list(record.get("reasons") or [])})
    record["mailbox_count"] = len(read_mailbox(task_dir)) if task_dir is not None else 0


def _verify_artifact(report: Mapping[str, Any], result: Mapping[str, Any],
                     task_dir: Optional[Path]) -> Dict[str, Any]:
    artifact = report.get("artifact") if isinstance(report.get("artifact"), Mapping) else {}
    expected = str(artifact.get("sha256") or "").strip().lower()
    path = _resolve(artifact.get("path"), task_dir)
    if path is None:
        final = result.get("final_output")
        path = _resolve(final, task_dir)
    actual = ""
    if path is not None and path.is_file():
        try:
            raw = path.read_bytes()
            actual = hashlib.sha256(raw).hexdigest().lower() if raw.strip() else ""
        except OSError:
            actual = ""
    if not expected:
        return {"ok": False, "expected": "", "actual": actual,
                "path": str(path) if path is not None else "",
                "reason": "receipt carries no artifact sha"}
    if not actual:
        return {"ok": False, "expected": expected, "actual": "",
                "path": str(path) if path is not None else "",
                "reason": "reviewed artifact file is missing, empty or unreadable"}
    if actual != expected:
        return {"ok": False, "expected": expected, "actual": actual,
                "path": str(path) if path is not None else "",
                "reason": "reviewed artifact changed after the gate receipt"}
    return {"ok": True, "expected": expected, "actual": actual,
            "path": str(path) if path is not None else "", "reason": ""}


def _write_report(task_dir: Optional[Path], record: Mapping[str, Any]) -> str:
    if task_dir is None:
        return ""
    return _write_json(Path(task_dir) / REPORT_NAME, record)


def _gate_evidence_errors(receipt: Mapping[str, Any],
                          task_dir: Optional[Path]) -> List[str]:
    receipts = receipt.get("evidence_receipts")
    if not isinstance(receipts, list) or not receipts:
        return []
    errors: List[str] = []
    for row in receipts:
        result = _gate_evidence.validate_receipt(row, task_dir)
        if not result["ok"]:
            errors.append("gate evidence receipt %s invalid: %s" % (
                result.get("check") or "receipt", "; ".join(result["errors"])))
    bound = receipt.get("evidence_bound")
    if isinstance(bound, Mapping) and bound.get("ok") is False:
        for err in bound.get("errors") or []:
            errors.append("gate evidence summary: %s" % err)
    return errors


def _acceptance_component_status(decision: str, receipt: Mapping[str, Any],
                                 artifact_check: Optional[Mapping[str, Any]],
                                 substantive_check: Optional[Mapping[str, Any]],
                                 final_check: Optional[Mapping[str, Any]],
                                 reasons: list) -> str:
    if decision == "approve":
        return "STAGED_AUDITED"
    if decision == "hold":
        verdict = str((receipt or {}).get("verdict") or "").upper()
        text = " ".join(str(r) for r in reasons).lower()
        if (verdict == "FAIL"
                or bool(artifact_check and not artifact_check.get("ok"))
                or bool(substantive_check
                        and substantive_check.get("status") not in {"disabled", "skip", "not_applicable"}
                        and not substantive_check.get("ok"))
                or bool(final_check and final_check.get("blocked"))
                or "blockers" in text or "changed" in text):
            return "SUSPENDED"
        return "UNREVIEWED"
    return "UNREVIEWED"


def _build_claim_ledger(task_id: str, decision: str, receipt: Optional[Mapping[str, Any]],
                        reasons: list, artifact_check: Optional[Mapping[str, Any]],
                        substantive_check: Optional[Mapping[str, Any]],
                        final_check: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    ledger = _claim_ledger.new_ledger()
    components: List[tuple] = []

    def add_component(claim_id: str, status: str, value: Any,
                      instrument: str) -> None:
        _claim_ledger.add_claim(ledger, _claim_ledger.make_claim(
            claim_id, value=value, instrument=instrument, scope=task_id,
            status=status))
        components.append((claim_id, status))

    verdict = str((receipt or {}).get("verdict") or "").upper() if receipt else ""
    gate_status = {
        "PASS": "STAGED_AUDITED",
        "PASS_WITH_NOTES": "STAGED_AUDITED",
        "FAIL": "SUSPENDED",
        "NEEDS_REVIEW": "UNREVIEWED",
    }.get(verdict, "UNREVIEWED")
    add_component("gate_verdict", gate_status, verdict or "missing",
                  "adversarial_review")

    if isinstance(substantive_check, Mapping):
        sub_status = str(substantive_check.get("status") or "").lower()
        if sub_status not in {"", "disabled", "skip", "not_applicable"}:
            add_component(
                "substantive_evidence",
                "STAGED_AUDITED" if substantive_check.get("ok") else "SUSPENDED",
                sub_status, "substantive_evidence")

    if isinstance(final_check, Mapping) and final_check.get("applicable") is not False:
        final_status = str(final_check.get("status") or "").lower()
        if final_status not in {"", "disabled", "not_required", "not_applicable"}:
            passed = (final_status in {"passed", "ok"}
                      and not final_check.get("blocked")
                      and final_check.get("ok") is not False)
            add_component("final_verification",
                          "STAGED_AUDITED" if passed else "SUSPENDED",
                          final_status, "final_verification")

    if isinstance(artifact_check, Mapping):
        add_component(
            "artifact_hash",
            "STAGED_AUDITED" if artifact_check.get("ok") else "SUSPENDED",
            str(artifact_check.get("actual") or ""), "artifact_hash")

    acceptance_status = _acceptance_component_status(
        decision, receipt or {}, artifact_check, substantive_check,
        final_check, reasons)
    add_component("acceptance", acceptance_status, decision, "strategy_lead")

    input_ids = [claim_id for claim_id, _ in components]
    input_statuses = [status for _, status in components]
    artifact_status = _claim_ledger.derive_status(input_statuses)
    _claim_ledger.add_claim(ledger, _claim_ledger.make_claim(
        "artifact", value=str((artifact_check or {}).get("actual") or task_id),
        instrument="strategy_lead", scope=task_id, status=artifact_status,
        inputs=input_ids, input_statuses=input_statuses))
    ledger["acceptance"] = {
        "decision": decision,
        "status": "approved" if decision == "approve" else "held",
        "gate_receipt_sha256": _digest(dict(receipt)) if receipt else "",
    }
    return ledger


def _record(*, task_id: str, decision: str, status: str,
            receipt: Optional[Mapping[str, Any]], reasons: list,
            artifact_check: Optional[Mapping[str, Any]] = None,
            substantive_check: Optional[Mapping[str, Any]] = None,
            final_check: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    gate_verdict = str((receipt or {}).get("verdict") or "") if receipt else ""
    gate_hash = _digest(dict(receipt)) if receipt else ""
    ledger = _build_claim_ledger(
        task_id, decision, receipt, list(reasons or []),
        artifact_check, substantive_check, final_check)
    return {
        "schema": SCHEMA,
        "lead": LEAD_NAME,
        "task_id": task_id,
        "decision": decision,
        "status": status,
        "approved": decision == "approve",
        "gate_verdict": gate_verdict,
        "gate_receipt_sha256": gate_hash,
        "artifact_check": dict(artifact_check or {}),
        "substantive_evidence": dict(substantive_check or {}),
        "final_verification": dict(final_check or {}),
        "reasons": [str(r) for r in reasons if str(r).strip()],
        "claim_ledger": ledger,
        "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def apply_strategy_lead(
    task_id: str,
    result: Any,
    *,
    config: Optional[Mapping[str, Any]] = None,
    session_config: Optional[Mapping[str, Any]] = None,
    task_dir: Optional[Path] = None,
) -> Any:
    """Apply the separate strategy/publication approval boundary to a result."""
    if not isinstance(result, dict):
        return result
    if os.environ.get("ADVERGE_STRATEGY_LEAD", "").strip().lower() in {
            "0", "false", "off", "no"}:
        record = _record(task_id=task_id, decision="not_enforced", status="disabled",
                         receipt=None, reasons=["env_disabled"])
        _lifecycle(task_dir, record)
        result["strategy_lead"] = record
        _write_report(task_dir, record)
        return result
    if isinstance(session_config, Mapping) and session_config.get("_skip_strategy_lead"):
        record = _record(task_id=task_id, decision="not_enforced", status="disabled",
                         receipt=None, reasons=["session_disabled"])
        _lifecycle(task_dir, record)
        result["strategy_lead"] = record
        _write_report(task_dir, record)
        return result
    block = _config_block(config)
    if block.get("enabled") is False:
        record = _record(task_id=task_id, decision="not_enforced", status="disabled",
                         receipt=None, reasons=["config_disabled"])
        _lifecycle(task_dir, record)
        result["strategy_lead"] = record
        _write_report(task_dir, record)
        return result

    receipt = result.get("adversarial_review")
    if not isinstance(receipt, Mapping) or not receipt.get("verdict"):
        reason = ("gate skipped" if isinstance(receipt, Mapping)
                  else "no gate receipt")
        record = _record(task_id=task_id, decision="not_gated", status="not_gated",
                         receipt=None, reasons=[reason])
        _lifecycle(task_dir, record, gate_data={
            "verdict": "", "status": str(receipt.get("status") or "skipped")
            if isinstance(receipt, Mapping) else "missing"})
        result["strategy_lead"] = record
        result["promotion"] = {"approved": False, "by": LEAD_NAME,
                               "status": "not_gated", "reasons": record["reasons"]}
        _write_report(task_dir, record)
        return result

    reasons = []
    if result.get("adversarial_review_blocked"):
        reasons.append("adversarial gate blocked the artifact")
    if result.get("blockers"):
        reasons.append("result carries open blockers")
    verdict = str(receipt.get("verdict") or "").upper()
    if verdict not in PASS_VERDICTS:
        reasons.append("gate verdict %s does not approve promotion" % (verdict or "UNKNOWN"))
    if str(result.get("status") or "").lower() not in SUCCESS_STATUSES:
        reasons.append("result status is %s" % (result.get("status") or "unknown"))

    artifact_check = _verify_artifact(receipt, result, task_dir)
    if not artifact_check["ok"]:
        reasons.append(artifact_check["reason"])
    reasons.extend(_gate_evidence_errors(receipt, task_dir))
    reviewed_path = _resolve(artifact_check.get("path"), task_dir)
    substantive_check = evaluate_substantive_evidence(
        artifact_path=reviewed_path,
        task_dir=task_dir,
        config=config,
        session_config=session_config,
    )
    if substantive_check.get("status") not in {"disabled", "skip"} and not substantive_check.get("ok"):
        reasons.append("substantive evidence: " +
                       "; ".join(str(r) for r in substantive_check.get("reasons") or []))
    final_check = receipt.get("final_verification")
    final_check = final_check if isinstance(final_check, Mapping) else {}
    if final_check and final_check.get("applicable") is not False:
        final_status = str(final_check.get("status") or "").lower()
        if final_status not in {"passed", "disabled", "not_required", "not_applicable"} \
                or final_check.get("blocked"):
            final_reasons = [str(v.get("title") or v.get("evidence") or "")
                             for v in (final_check.get("violations") or [])
                             if isinstance(v, Mapping)]
            reasons.append("final verification: " +
                           ("; ".join(r for r in final_reasons if r)
                            or "status %s" % (final_status or "missing")))

    gate_data = {
        "verdict": verdict,
        "blocked": bool(result.get("adversarial_review_blocked")),
        "status": str(result.get("status") or ""),
    }
    if reasons:
        record = _record(task_id=task_id, decision="hold", status="held",
                         receipt=receipt, reasons=reasons,
                         artifact_check=artifact_check,
                         substantive_check=substantive_check,
                         final_check=final_check)
        _lifecycle(task_dir, record, gate_data=gate_data)
        result["strategy_lead"] = record
        result["promotion"] = {"approved": False, "by": LEAD_NAME,
                               "status": "held", "reasons": list(reasons)}
        if str(result.get("status") or "").lower() in SUCCESS_STATUSES:
            result["previous_status"] = result.get("status")
            result["status"] = "blocked"
        if "artifact changed" in " ".join(reasons) or not artifact_check["ok"]:
            result.setdefault("blockers", []).append({
                "code": "STRATEGY_LEAD_HOLD",
                "detail": "; ".join(reasons),
            })
        if substantive_check.get("status") not in {"disabled", "skip"} and not substantive_check.get("ok"):
            result.setdefault("blockers", []).append({
                "code": "SUBSTANTIVE_EVIDENCE_HOLD",
                "detail": "; ".join(str(r) for r in substantive_check.get("reasons") or []),
            })
        _write_report(task_dir, record)
        return result

    record = _record(task_id=task_id, decision="approve", status="approved",
                     receipt=receipt, reasons=[], artifact_check=artifact_check,
                     substantive_check=substantive_check,
                     final_check=final_check)
    _lifecycle(task_dir, record, gate_data=gate_data)
    result["strategy_lead"] = record
    result["promotion"] = {"approved": True, "by": LEAD_NAME,
                           "status": "approved",
                           "gate_receipt_sha256": record["gate_receipt_sha256"],
                           "artifact_sha256": artifact_check.get("actual") or "",
                           "substantive_evidence_status": substantive_check.get("status") or "",
                           "final_verification_status": final_check.get("status") or ""}
    _write_report(task_dir, record)
    return result
