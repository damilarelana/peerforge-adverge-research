"""A verdict can be wrong, and the record must be able to say so.

TheoPhysEval's account is explicit: *"we initially assessed that Astra had made
errors in several additional problems. However, upon closer examination and
consultation with the experts, we found that there were subtle errors in the
original solutions. In all these cases, after the experts corrected their
solutions, Astra's solution was found to be correct."* A verification verdict is
therefore a claim too, and a claim needs a revision path.

Four rules make the revision trustworthy, and each is a way the naive version lies:

* a reversal names a **basis** from a closed set — a source was retracted or
  corrected, the extraction was wrong, or the entailment was wrong. "I disagree" is
  not a basis;
* a reversal needs **two distinct checker identities**. One checker reviewing its
  own verdict is not a review;
* the reversal cites an **evidence SHA that the task actually holds**. A reversal
  that points at a document nobody retrieved is an assertion;
* the **original verdict is never overwritten**. The report keeps what the gate
  said; the adjudication is an overlay, so a reader can always see both, and the
  gate's own counts stay describing the gate.

Two reversals of one claim are both recorded; the last one governs the display.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

SCHEMA = "peerforge-adjudication/1"
FILE = "adjudications.jsonl"

#: A reversal states *what* was wrong. "I disagree" is not in the set.
BASES = ("source_retracted", "source_corrected", "extraction_error",
         "entailment_error")

#: The states a claim can be adjudicated to. The same three the gate writes.
VERDICTS = ("grounded", "contradicted", "unverified")


class AdjudicationError(ValueError):
    """A reversal this record refuses. The code says which rule failed."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__("%s: %s" % (code, detail) if detail else code)
        self.code = code
        self.detail = detail


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def claims_of(task_dir: Path | str) -> List[Dict[str, Any]]:
    """The report's claim rows, or an empty list when there is no report."""
    try:
        document = json.loads((Path(task_dir) / "report.json").read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = document.get("claim_source_map")
    return [row for row in rows or [] if isinstance(row, dict)]


def _evidence_shas(task_dir: Path | str) -> set:
    """Every source-text SHA the task recorded, plus any reported source id hash."""
    shas = set()
    for claim in claims_of(task_dir):
        value = str(claim.get("source_text_sha256") or "")
        if value:
            shas.add(value)
    try:
        document = json.loads((Path(task_dir) / "report.json").read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        document = {}
    for source in document.get("sources") or []:
        if not isinstance(source, dict):
            continue
        identifier = str(source.get("source_id") or "")
        if identifier:
            shas.add(hashlib.sha256(identifier.encode("utf-8")).hexdigest())
    return shas


def read(task_dir: Path | str) -> List[Dict[str, Any]]:
    path = Path(task_dir) / FILE
    if not path.is_file():
        return []
    rows: List[Dict[str, Any]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            document = json.loads(line)
        except ValueError as exc:
            raise AdjudicationError("malformed", "%s line %d: %s"
                                    % (path, number, exc))
        if isinstance(document, dict):
            rows.append(document)
    return rows


def adjudicate(task_dir: Path | str, claim_id: str, verdict: str, basis: str,
               checker: str, second_checker: str, evidence_sha: str
               ) -> Dict[str, Any]:
    """Record one reversal. Every refusal here is a named code."""
    task_dir = Path(task_dir)
    if verdict not in VERDICTS:
        raise AdjudicationError("unknown_verdict", repr(verdict))
    if basis not in BASES:
        raise AdjudicationError("unknown_basis", repr(basis))
    if not str(checker or "").strip() or not str(second_checker or "").strip():
        raise AdjudicationError("missing_checker",
                                "a reversal names both checkers")
    if str(checker) == str(second_checker):
        raise AdjudicationError("self_adjudication",
                                "one checker reviewing its own verdict is not a review")
    claims = claims_of(task_dir)
    if not claims:
        raise AdjudicationError("no_report", str(task_dir / "report.json"))
    claim = next((row for row in claims if str(row.get("claim_id")) == str(claim_id)), None)
    if claim is None:
        raise AdjudicationError("unknown_claim", str(claim_id))
    if str(evidence_sha or "") not in _evidence_shas(task_dir):
        raise AdjudicationError("evidence_absent",
                                "the cited SHA is not held by this task")
    row = {"schema": SCHEMA, "at": _now(), "task_id": task_dir.name or "unknown",
           "claim_id": str(claim_id),
           "from": str(claim.get("verification_status") or ""),
           "verdict": str(verdict), "basis": str(basis),
           "checker": str(checker), "second_checker": str(second_checker),
           "evidence_sha": str(evidence_sha)}
    row["adjudication_id"] = hashlib.sha256(
        "|".join([row["task_id"], row["claim_id"], row["verdict"], basis,
                  row["at"]]).encode("utf-8")).hexdigest()[:16]
    with (task_dir / FILE).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, sort_keys=True) + "\n")
    return row


def overlay(task_dir: Path | str) -> Dict[str, Dict[str, Any]]:
    """`{claim_id: last adjudication}` — the display overlay, not the history."""
    latest: Dict[str, Dict[str, Any]] = {}
    for row in read(task_dir):
        latest[str(row.get("claim_id"))] = row
    return latest


def summary(task_dir: Path | str) -> Dict[str, Any]:
    """The overlay as the report renders it: how many claims were moved, and to what."""
    rows = read(task_dir)
    latest = overlay(task_dir)
    moved = [row for row in latest.values()
             if str(row.get("verdict")) != str(row.get("from"))]
    return {"adjudications": len(rows),
            "claims_touched": len(latest),
            "reversed": len(moved),
            "by_basis": {basis: sum(1 for row in rows if row.get("basis") == basis)
                         for basis in BASES
                         if any(row.get("basis") == basis for row in rows)},
            "rows": [{"claim_id": row.get("claim_id"), "from": row.get("from"),
                      "to": row.get("verdict"), "basis": row.get("basis"),
                      "checkers": [row.get("checker"), row.get("second_checker")]}
                     for row in sorted(moved, key=lambda item: str(item.get("claim_id")))]}


__all__ = ["AdjudicationError", "BASES", "FILE", "SCHEMA", "VERDICTS", "adjudicate",
           "claims_of", "overlay", "read", "summary"]
