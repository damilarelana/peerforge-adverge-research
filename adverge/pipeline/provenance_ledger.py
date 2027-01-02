"""Claim status vocabulary, provenance closure and retraction receipts.

Every claim record names its value, instrument, scope and status.  Derived
claims are closed: a derived record can never report a stronger status than
the weakest source it rests on.  Retractions carry an evidence-bound execution
receipt and a closed reason code -- never a free-form causal story.
"""
from __future__ import annotations

import time
from typing import Any, Dict, Iterable, List, Mapping, Optional

from adverge.adversarial import evidence as _evidence

SCHEMA = "adverge.claim_provenance_ledger/1"

#: Weakest first.  Normalization accepts lower-case spellings.
CLAIM_STATUSES = (
    "KILLED",
    "SUSPENDED",
    "MODELLED",
    "UNREVIEWED",
    "THIRD_PARTY",
    "LOCAL_MEASURED",
    "STAGED_AUDITED",
    "LIVE_ACCEPTED",
)
STATUS_RANK = {name: index for index, name in enumerate(CLAIM_STATUSES)}

RETRACTION_REASON_CODES = frozenset({
    "counterexample",
    "recomputation_mismatch",
    "source_contradiction",
    "superseded_evidence",
    "invalid_assumption",
    "validation_rejected",
    "gate_regression",
    "oscillation",
    "verification_error",
})

#: Fields that would smuggle an unverified causal narrative into a retraction.
BANNED_RETRACTION_KEYS = frozenset({
    "cause",
    "causal_story",
    "narrative",
    "story",
    "explanation",
    "ai_explanation",
    "analysis",
})


def _utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def normalize_status(value: Any) -> str:
    text = str(value or "").strip().upper().replace("-", "_").replace(" ", "_")
    if text in STATUS_RANK:
        return text
    return "UNREVIEWED"


def status_rank(value: Any) -> int:
    return STATUS_RANK[normalize_status(value)]


def derive_status(statuses: Iterable[Any]) -> str:
    """Return the weakest status in the input set (provenance closure)."""
    values = [normalize_status(value) for value in statuses if str(value or "").strip()]
    if not values:
        return "UNREVIEWED"
    return min(values, key=status_rank)


def new_ledger() -> Dict[str, Any]:
    return {
        "schema": SCHEMA,
        "claims": [],
        "retractions": [],
    }


def make_claim(
    claim_id: str,
    *,
    value: Any = "",
    instrument: str = "",
    scope: str = "",
    status: Optional[str] = None,
    inputs: Optional[Iterable[str]] = None,
    input_statuses: Optional[Iterable[Any]] = None,
    notes: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Build one claim row.  Missing status derives from input statuses."""
    input_ids = [str(item) for item in (inputs or []) if str(item).strip()]
    in_statuses = [normalize_status(item) for item in (input_statuses or [])]
    resolved = normalize_status(status) if status is not None else derive_status(in_statuses)
    row: Dict[str, Any] = {
        "id": str(claim_id),
        "value": value if isinstance(value, (int, float, bool, type(None))) else str(value),
        "instrument": str(instrument or ""),
        "scope": str(scope or ""),
        "inputs": input_ids,
        "input_statuses": in_statuses,
        "status": resolved,
    }
    note_rows = [str(note) for note in (notes or []) if str(note).strip()]
    if note_rows:
        row["notes"] = note_rows
    return row


def add_claim(ledger: Dict[str, Any], claim: Mapping[str, Any]) -> Dict[str, Any]:
    if not isinstance(ledger, dict):
        raise TypeError("ledger must be a dict")
    ledger.setdefault("schema", SCHEMA)
    ledger.setdefault("claims", [])
    ledger.setdefault("retractions", [])
    row = dict(claim)
    row["status"] = normalize_status(row.get("status"))
    ledger["claims"].append(row)
    return row


def _validate_claim_closure(ledger: Mapping[str, Any]) -> List[str]:
    errors: List[str] = []
    claims = [row for row in ledger.get("claims") or [] if isinstance(row, Mapping)]
    by_id = {str(row.get("id") or ""): row for row in claims}
    for row in claims:
        claim_id = str(row.get("id") or "")
        status = str(row.get("status") or "")
        if status not in STATUS_RANK:
            errors.append("claim %s has unknown status %r" % (claim_id, status))
        input_statuses = [str(s) for s in (row.get("input_statuses") or [])]
        for linked in row.get("inputs") or []:
            source = by_id.get(str(linked))
            if source is not None:
                input_statuses.append(str(source.get("status") or ""))
            elif not linked:
                continue
        if input_statuses:
            weakest = derive_status(input_statuses)
            if status_rank(status) > status_rank(weakest):
                errors.append(
                    "claim %s status %s outranks its weakest input %s" % (
                        claim_id, status, weakest))
    return errors


def make_retraction(
    claim_id: str,
    *,
    reason_code: str,
    receipt: Mapping[str, Any],
    previous_status: str = "UNREVIEWED",
    reopening_condition: str = "",
    task_dir: Optional[Any] = None,
) -> Dict[str, Any]:
    """Build a receipt-bound retraction record with no causal narrative fields."""
    if reason_code not in RETRACTION_REASON_CODES:
        raise ValueError("unknown retraction reason_code: %r" % reason_code)
    validation = _evidence.validate_receipt(receipt, task_dir)
    if not validation["ok"]:
        raise ValueError("retraction receipt is invalid: %s" % "; ".join(validation["errors"]))
    row: Dict[str, Any] = {
        "schema": "adverge.claim_retraction/1",
        "claim_id": str(claim_id),
        "previous_status": normalize_status(previous_status),
        "status": "KILLED",
        "reason_code": str(reason_code),
        "evidence_receipt": dict(receipt),
        "recorded_at": _utc_now(),
    }
    if str(reopening_condition or "").strip():
        row["reopening_condition"] = str(reopening_condition).strip()
    # Guard against callers sneaking an unverified causal story into a
    # retraction record.  Only the structured reason code and receipt are
    # allowed to explain why a claim was killed.
    for key in BANNED_RETRACTION_KEYS:
        if key in row:
            raise ValueError("retraction record may not contain %s" % key)
    return row


def record_retraction(
    ledger: Dict[str, Any],
    claim_id: str,
    **kwargs: Any,
) -> Dict[str, Any]:
    row = make_retraction(claim_id, **kwargs)
    if not isinstance(ledger, dict):
        raise TypeError("ledger must be a dict")
    ledger.setdefault("schema", SCHEMA)
    ledger.setdefault("claims", [])
    ledger.setdefault("retractions", [])
    ledger["retractions"].append(row)
    for claim in ledger.get("claims") or []:
        if isinstance(claim, dict) and str(claim.get("id") or "") == str(claim_id):
            claim["status"] = "KILLED"
    return row


def validate_retraction(row: Any, task_dir: Optional[Any] = None) -> List[str]:
    errors: List[str] = []
    if not isinstance(row, Mapping):
        return ["retraction row is not an object"]
    for key in BANNED_RETRACTION_KEYS:
        if key in row:
            errors.append("retraction contains forbidden narrative field %s" % key)
    if str(row.get("reason_code") or "") not in RETRACTION_REASON_CODES:
        errors.append("retraction reason_code is invalid: %r" % row.get("reason_code"))
    if str(row.get("status") or "") != "KILLED":
        errors.append("retraction status must be KILLED")
    if str(row.get("previous_status") or "") not in STATUS_RANK:
        errors.append("retraction previous_status is unknown: %r" % row.get("previous_status"))
    receipt = row.get("evidence_receipt")
    if not isinstance(receipt, Mapping):
        errors.append("retraction has no evidence_receipt")
    else:
        result = _evidence.validate_receipt(receipt, task_dir)
        if not result["ok"]:
            errors.extend("retraction receipt: %s" % err for err in result["errors"])
    return errors


def validate_ledger(ledger: Any, task_dir: Optional[Any] = None) -> List[str]:
    if not isinstance(ledger, Mapping):
        return ["ledger is not an object"]
    errors: List[str] = []
    if ledger.get("schema") != SCHEMA:
        errors.append("ledger schema is %r, expected %s" % (ledger.get("schema"), SCHEMA))
    if not isinstance(ledger.get("claims"), list):
        errors.append("ledger claims must be a list")
    else:
        errors.extend(_validate_claim_closure(ledger))
    retractions = ledger.get("retractions")
    if retractions is not None and not isinstance(retractions, list):
        errors.append("ledger retractions must be a list")
    elif isinstance(retractions, list):
        for index, row in enumerate(retractions):
            for err in validate_retraction(row, task_dir):
                errors.append("retraction[%d]: %s" % (index, err))
    return errors
