"""Failure fingerprints: 10,000 identical failures are one bug.

The migration account is the reason this exists. A Rust port differed from the
Python API on a large fraction of production requests, and the useful instrument
was not the count — it was a record that said **where** the diff was (`step`,
`piece`, first differing byte, length delta) and that could be **grouped**. Hundreds
of thousands of near-identical records became a handful of bug classes, each owned
by one agent.

This tree already counts failures: `eval_rigor` slices recall by system slice, and
the trace records a verdict per adapter per round. Nothing grouped two failures as
the same class, so every run's failures were new failures.

A fingerprint is derived **only from fields the record carries**. When a field is
absent the row is `unfingerprintable` with a reason and is counted — an invented
fingerprint merges two bugs into one, which is worse than leaving them apart.

Two shapes exist today, and they are declared rather than guessed:

* `trace` — a retrieval failure. Where: the adapter and the verdict; the round is
  part of the piece because the same adapter can fail differently in round 2.
* `claim` — a claim the gate did not accept. Where: the verdict, the span basis and
  the source identity, because "unverified because the span was sanitized" and
  "unverified because the entailment abstained" are different failures.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping

#: The shapes a fingerprint knows. A row of another shape is unfingerprintable.
KINDS = ("trace", "claim")

#: Fields that identify *where* a failure is, per shape. The first present one is
#: used, so an older record without the newest field still fingerprints.
PIECES = {
    "trace": ("adapter", "source_id", "route", "provider_id"),
    "claim": ("source_id", "adapter", "route"),
}

#: A field that is absent makes the row unfingerprintable, not a wildcard.
REQUIRED = {"trace": ("verdict",), "claim": ("verification_status",)}


def _text(value: Any) -> str:
    return str(value) if value not in (None, "") else ""


def _family(value: Any) -> str:
    """The source *family*, not the source: `pmid:123` and `pmid:456` are one place.

    Grouping by the full identifier would give every claim its own class and make
    the triage a list of one — the opposite of a fingerprint.
    """
    text = _text(value)
    return text.split(":", 1)[0].strip().lower() if text else ""


def fingerprint(kind: str, row: Mapping[str, Any]) -> Dict[str, Any]:
    """`{fingerprint, reason}`. `reason` is non-empty when nothing was derived."""
    if kind not in KINDS:
        return {"fingerprint": None, "reason": "unknown_kind:%s" % (kind,)}
    missing = [field for field in REQUIRED[kind] if not _text(row.get(field))]
    if missing:
        return {"fingerprint": None,
                "reason": "missing:%s" % ",".join(missing)}
    if kind == "trace":
        verdict = _text(row.get("verdict")).lower()
        piece = next((_text(row.get(field)) for field in PIECES["trace"]
                      if _text(row.get(field))), "")
        if not piece:
            return {"fingerprint": None, "reason": "missing:adapter"}
        round_num = _text(row.get("round"))
        stage = "round%s" % round_num if round_num else "round"
        return {"fingerprint": "%s:%s:%s" % (stage, piece, verdict), "reason": ""}
    verdict = _text(row.get("verification_status")).lower()
    piece = next((_family(row.get(field)) for field in PIECES["claim"]
                  if _family(row.get(field))), "")
    if not piece:
        return {"fingerprint": None, "reason": "missing:source_id"}
    basis = _text(row.get("span_basis")) or "span_unknown"
    return {"fingerprint": "claim:%s:%s:%s" % (verdict, basis, piece), "reason": ""}


def triage(kind: str, rows: Iterable[Mapping[str, Any]],
           task_of: Any = None) -> Dict[str, Any]:
    """Group rows by fingerprint, ordered by count then fingerprint.

    `unfingerprintable` is counted with its reasons: a failure that could not be
    placed is not evidence that the failure did not happen.
    """
    groups: Dict[str, Dict[str, Any]] = {}
    unfingerprintable = 0
    reasons: Dict[str, int] = {}
    total = 0
    for index, row in enumerate(rows):
        total += 1
        derived = fingerprint(kind, row)
        task = ""
        if task_of is not None:
            try:
                task = str(task_of(row, index) or "")
            except Exception:
                task = ""
        if derived["fingerprint"] is None:
            unfingerprintable += 1
            reasons[derived["reason"]] = reasons.get(derived["reason"], 0) + 1
            continue
        key = derived["fingerprint"]
        group = groups.setdefault(key, {"fingerprint": key, "count": 0,
                                        "first_seen": "", "last_seen": "",
                                        "tasks": []})
        group["count"] += 1
        stamp = _text(row.get("ts"))
        if stamp and not group["first_seen"]:
            group["first_seen"] = stamp
        if stamp:
            group["last_seen"] = stamp
        if task and task not in group["tasks"] and len(group["tasks"]) < 20:
            group["tasks"].append(task)
    ordered = sorted(groups.values(),
                     key=lambda item: (-item["count"], item["fingerprint"]))
    return {"kind": kind, "failures": total, "classes": len(ordered),
            "unfingerprintable": unfingerprintable,
            "unfingerprintable_reasons": dict(sorted(reasons.items())),
            "groups": ordered}


def load_trace_failures(rows: Iterable[Mapping[str, Any]]
                        ) -> List[Mapping[str, Any]]:
    """The rows of a retrieval trace that are not a success."""
    # Everything that is not a success stays in: a row with no verdict is a
    # malformed trace row, and dropping it here would make it invisible. It comes
    # through as `unfingerprintable: missing:verdict` instead.
    return [row for row in rows
            if str(row.get("verdict") or "").lower() not in ("ok", "ready")]


def load_claim_failures(document: Mapping[str, Any]) -> List[Mapping[str, Any]]:
    """The claims a verification result did not accept."""
    rows = document.get("claim_source_map") if isinstance(document, Mapping) else None
    return [row for row in rows or []
            if str(row.get("verification_status") or "") != "grounded"]


__all__ = ["KINDS", "PIECES", "REQUIRED", "fingerprint", "load_claim_failures",
           "load_trace_failures", "triage"]
