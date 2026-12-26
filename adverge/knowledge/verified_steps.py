"""Verified steps: what a run established, in a form the next round reads.

A confirmed step that is re-derived every round costs a round. This ledger makes
it durable, and it is append-only for a reason: a step that is later contradicted
must remain visible as having once been confirmed, or the run's own history
becomes a story about how it was right.

Three rules, and each one exists because the opposite is tempting:

* **INV-RES-24 — confirmation is earned, not asserted.** A step is `confirmed`
  only when a claim citing it is `grounded` *and* no `contradicted` claim cites the
  same evidence. A contradiction on the same evidence withholds confirmation even
  when another claim on it is grounded: one grounded reading does not clear a
  contradiction of the same source.
* **INV-RES-25 — the context is bounded.** A round receives at most `LIMIT` steps,
  newest first, and the count withheld is recorded (`steps_omitted`) rather than
  silently dropped.
* **INV-RES-26 — invalidation is transitive and non-destructive.** A reversal marks
  the step and, via `DependencyGraph`, every dependent, `invalidated`. No row is
  ever deleted or rewritten; the ledger is a log.

A same-statement step recorded against different evidence gets a different id
(`step_id` = content sha + evidence sha), because two identical sentences from two
sources are two steps and collapsing them would lose which source held.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

from .evidence_dependency import DependencyGraph

LEDGER_NAME = "verified_steps.jsonl"

#: Bounded context (INV-RES-25). Twenty is a budget, not a claim about how many
#: steps matter.
LIMIT = 20

STATES = ("confirmed", "invalidated")


def ledger_path(task_dir: Path | str) -> Path:
    return Path(task_dir) / LEDGER_NAME


def _norm(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip().lower()


def content_sha(text: Any) -> str:
    return hashlib.sha1(_norm(text).encode("utf-8")).hexdigest()


def evidence_sha(*parts: Any) -> str:
    joined = "|".join(str(part or "") for part in parts)
    return hashlib.sha1(joined.encode("utf-8")).hexdigest()


def step_id(statement: Any, evidence: Any) -> str:
    """Content sha + evidence sha: two sources of one sentence are two steps."""
    return "%s:%s" % (content_sha(statement)[:16], str(evidence or "")[:16])


def confirmation_state(claims: Iterable[Mapping[str, Any]],
                       evidence: str = "") -> Dict[str, Any]:
    """Is a step confirmable? (INV-RES-24)

    `evidence` scopes the contradiction check: when given, only claims citing that
    evidence are consulted, so a contradiction elsewhere does not withhold a
    confirmation here. When empty, every claim in the group is consulted.
    """
    rows = [row for row in claims or [] if isinstance(row, Mapping)]
    if evidence:
        rows = [row for row in rows
                if str(row.get("evidence_sha") or row.get("source_id") or "") == evidence]
    if not rows:
        return {"state": "withheld", "reason": "no_claims"}
    grounded = [row for row in rows
                if str(row.get("verification_status") or "") == "grounded"]
    contradicted = [row for row in rows
                    if str(row.get("verification_status") or "") == "contradicted"]
    if contradicted:
        return {"state": "withheld", "reason": "evidence_contradicted",
                "contradicting": [str(row.get("claim_id") or "") for row in contradicted]}
    if not grounded:
        return {"state": "withheld", "reason": "no_grounded_claim"}
    return {"state": "confirmed", "reason": "",
            "claim_ids": [str(row.get("claim_id") or "") for row in grounded]}


def entries_from_findings(findings: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """Build ledger rows from a report's findings. Nothing is written here."""
    rows: List[Dict[str, Any]] = []
    for finding in findings or []:
        if not isinstance(finding, Mapping):
            continue
        statement = str(finding.get("text") or "").strip()
        if not statement:
            continue
        evidence = evidence_sha(finding.get("source_id"), finding.get("text_span"))
        # The finding carries a source id, not the ledger's evidence digest; the
        # scoped check needs the digest on the row it filters.
        claim = dict(finding)
        claim["evidence_sha"] = evidence
        state = confirmation_state([claim], evidence)
        rows.append({
            "step_id": step_id(statement, evidence),
            "kind": "finding",
            "statement": statement,
            "evidence_sha": evidence,
            "claim_ids": list(state.get("claim_ids") or []),
            "confirmed_by": "claims_gate",
            "state": state["state"],
            "reason": state["reason"],
            "at": time.time(),
        })
    return rows


def record(task_dir: Path | str, rows: Iterable[Mapping[str, Any]],
           path: Optional[Path] = None) -> int:
    """Append rows. Idempotent per `step_id` + `state`; never rewrites."""
    target = path or ledger_path(task_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    existing = {(row.get("step_id"), row.get("state")) for row in read(task_dir, path)}
    written = 0
    with target.open("a", encoding="utf-8", newline="\n") as handle:
        for row in rows or []:
            if not isinstance(row, Mapping) or not row.get("step_id"):
                continue
            key = (row.get("step_id"), row.get("state") or "confirmed")
            if key in existing:
                continue
            handle.write(json.dumps(dict(row, state=key[1]), sort_keys=True) + "\n")
            existing.add(key)
            written += 1
    return written


def read(task_dir: Path | str, path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Every row, in file order. A malformed line is skipped, not fatal."""
    source = path or ledger_path(task_dir)
    if not source.is_file():
        return []
    rows: List[Dict[str, Any]] = []
    for line in source.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("step_id"):
            rows.append(row)
    return rows


def current(rows: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """The latest row per `step_id` — an invalidation supersedes a confirmation."""
    latest: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []
    for row in rows or []:
        if not isinstance(row, Mapping):
            continue
        key = str(row.get("step_id"))
        if key not in latest:
            order.append(key)
        latest[key] = dict(row)
    return [latest[key] for key in order]


def bound(rows: Sequence[Mapping[str, Any]], limit: int = LIMIT) -> Dict[str, Any]:
    """INV-RES-25: at most `limit` steps, newest first, with the withheld count."""
    confirmed = [row for row in current(rows)
                 if str(row.get("state") or "confirmed") == "confirmed"]
    confirmed.sort(key=lambda row: float(row.get("at") or 0.0), reverse=True)
    kept = confirmed[:max(0, int(limit))]
    return {"steps": kept, "steps_omitted": max(0, len(confirmed) - len(kept)),
            "limit": int(limit)}


def invalidate(task_dir: Path | str, step: str, reason: str = "",
               dependents: Mapping[str, Iterable[str]] | None = None,
               path: Optional[Path] = None) -> Dict[str, Any]:
    """INV-RES-26: mark a step and its transitive dependents, appending rows."""
    rows = read(task_dir, path)
    graph = DependencyGraph()
    for row in current(rows):
        graph.add(str(row.get("step_id")))
    # `depends_on` runs the other way from `dependents`: the map says "b is a
    # dependent of a", so the edge must be added as b-depends-on-a. Getting this
    # backwards invalidates upstream instead of downstream and looks correct.
    for node, kids in (dependents or {}).items():
        for kid in kids or []:
            try:
                graph.add(str(kid), [str(node)])
            except ValueError:
                # a cycle in a declared dependency map is refused, not repaired
                continue
    affected = sorted(graph.invalidate(step))
    stamp = time.time()
    appended = [{"step_id": node, "kind": "finding", "statement": "",
                 "evidence_sha": "", "claim_ids": [], "confirmed_by": "invalidation",
                 "state": "invalidated",
                 # The root keeps the given reason; a dependent names what it fell
                 # with, because "source_retracted" is not why *it* was invalidated.
                 "reason": (reason or "invalidated") if node == step
                           else "invalidated_by:" + step,
                 "invalidated_by": step, "at": stamp}
                for node in affected]
    written = record(task_dir, appended, path)
    return {"invalidated": affected, "written": written}


def bind_round_context(session: Any, limit: int = LIMIT) -> Dict[str, Any]:
    """Put the bounded ledger on the session so a round can read it (INV-RES-25)."""
    state = getattr(session, "state", None)
    if not isinstance(state, dict):
        return {"steps": [], "steps_omitted": 0, "limit": limit}
    try:
        block = bound(read(session.task_dir), limit)
    except Exception:
        # a ledger fault must never stop a run: absent context is the safe failure
        block = {"steps": [], "steps_omitted": 0, "limit": limit,
                 "reason": "ledger_unreadable"}
    state["verified_steps"] = block["steps"]
    state["verified_steps_omitted"] = block["steps_omitted"]
    return block


def harvest(session: Any, findings: Sequence[Mapping[str, Any]]) -> int:
    """Append one row per step after a round. Never raises into the run."""
    try:
        rows = [row for row in entries_from_findings(findings)
                if row["state"] == "confirmed"]
        return record(session.task_dir, rows)
    except Exception:
        return 0


__all__ = ["LEDGER_NAME", "LIMIT", "STATES", "bind_round_context", "bound",
           "confirmation_state", "content_sha", "current", "entries_from_findings",
           "evidence_sha", "harvest", "invalidate", "ledger_path", "read", "record",
           "step_id"]
