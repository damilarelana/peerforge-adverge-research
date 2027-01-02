"""Adversarial code-review gate: fresh critics, moderator synthesis, deterministic veto.

Adapts the ASDLC adversarial-code-review pattern with a strict fail-closed
boundary:

1. contracts are loaded before the diff (spec + constitution + explicit JSON);
2. deterministic checks back the negation-heavy clauses model review misses;
3. each critic lane runs in an isolated session with its own provenance;
4. critics are read-only and run in parallel;
5. a moderator deduplicates/prioritises violations into one verdict;
6. deterministic failures and provenance failures cannot be overruled by PASS.

The orchestrator is harness-neutral: callers inject an ``invoke(lane_id,
prompt, context)`` callable, so any configured harness/CLI can supply a lane.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from . import contract as _contract

REVIEW_SCHEMA = "adverge.adversarial_review/1"
LANES: Tuple[Dict[str, str], ...] = (
    {
        "id": "spec_compliance",
        "title": "Spec compliance",
        "focus": "Check the diff strictly against every spec clause, must-have, definition of done and regression guardrail.",
    },
    {
        "id": "architecture_security",
        "title": "Architecture and security",
        "focus": "Check AGENTS.md/architecture constraints, security (injection, exposed secrets, auth bypass), performance (unbounded loads, N+1), type safety and error handling.",
    },
    {
        "id": "correctness_edges",
        "title": "Correctness and edge cases",
        "focus": "Check logic errors, off-by-one bugs, races, empty/null/boundary inputs, dead code and regression risk to existing behavior.",
    },
)
LANE_BY_ID = {row["id"]: row for row in LANES}
VERDICTS = ("PASS", "PASS_WITH_NOTES", "FAIL", "NEEDS_REVIEW")
DEFAULT_TIMEOUT = 180.0


def _bounded(text: Any, cap: int) -> str:
    value = str(text or "")
    if len(value) <= cap:
        return value
    return value[:max(0, cap - 80)] + "\n... [truncated; %d chars omitted]" % (len(value) - cap)


def _digest(text: Any) -> str:
    return hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()


def _severity(value: Any) -> str:
    sev = str(value or "medium").strip().lower()
    return sev if sev in _contract.SEVERITIES else "medium"


def _normalise_violation(raw: Any, lane: str) -> Dict[str, Any]:
    if not isinstance(raw, Mapping):
        raw = {"title": str(raw)}
    title = str(raw.get("title") or raw.get("description") or raw.get("violation") or "Unspecified violation").strip()
    file = str(raw.get("file") or raw.get("path") or "").strip()
    line = raw.get("line") or raw.get("line_number") or raw.get("line_no") or 0
    try:
        line_num = int(line or 0)
    except (TypeError, ValueError):
        line_num = 0
    clause = str(raw.get("contract") or raw.get("contract_broken") or raw.get("spec_violation") or raw.get("violated") or "").strip()
    impact = str(raw.get("impact") or raw.get("impact_analysis") or "").strip()
    remediation = str(raw.get("remediation") or raw.get("remediation_path") or raw.get("suggestion") or "").strip()
    test_req = str(raw.get("test_requirement") or raw.get("test_requirements") or "").strip()
    category = str(raw.get("category") or raw.get("lens") or lane).strip()
    material = "%s|%s|%s|%s|%s" % (lane, category, title, file, line_num)
    return {
        "id": "rev-%s" % hashlib.sha256(material.encode("utf-8")).hexdigest()[:12],
        "severity": _severity(raw.get("severity")),
        "category": category,
        "title": title,
        "file": file,
        "line": line_num,
        "contract": clause,
        "impact": impact,
        "remediation": remediation,
        "test_requirement": test_req,
        "evidence": str(raw.get("evidence") or raw.get("quote") or "")[:400],
        "lane": lane,
        "deterministic": False,
        "sources": [lane],
    }


def build_lane_prompt(lane: Mapping[str, str], *, spec_text: str = "", diff_text: str = "",
                      contract: Mapping[str, Any], constitution_texts: Optional[Mapping[str, str]] = None,
                      max_context_chars: int = 48000) -> str:
    """Build a bounded read-only prompt with contracts before the diff."""
    lane_id = str(lane.get("id") or "")
    title = str(lane.get("title") or lane_id)
    focus = str(lane.get("focus") or "")
    papers = []
    for name, text in (constitution_texts or {}).items():
        if str(text or "").strip():
            papers.append((str(name), str(text)))
    if str(spec_text or "").strip():
        papers.insert(0, ("spec", str(spec_text)))
    contract_payload = _contract.contract_summary(contract)
    constraints = contract.get("negated_constraints") or []
    summary_lines = [
        "## Loaded contracts (read these before the diff)",
        json.dumps(contract_payload, indent=2, sort_keys=True),
    ]
    if constraints:
        summary_lines.append("### Deterministic negation constraints already checked")
        for row in constraints[:80]:
            summary_lines.append("- [%s] %s" % (row.get("kind"), row.get("clause")))
    for name, text in papers:
        summary_lines.append("\n### %s\n%s" % (name, _bounded(text, max(1200, max_context_chars // 3))))
    contract_block = "\n".join(summary_lines)
    # Allocate remaining context to the diff after preserving contract space.
    diff_budget = max(2000, max_context_chars - len(contract_block) - 4000)
    diff_block = _bounded(diff_text, diff_budget)
    return "\n".join([
        "# Adversarial Code Review — %s" % title,
        "You are a rigorous Critic Agent. Assume the code is broken until the evidence proves otherwise.",
        "Your job is to reject code that violates the loaded spec, constitution or architectural contracts, even if it 'works'.",
        "Favor false positives over false negatives.",
        "",
        "## Hard rules",
        "- READ-ONLY: do not modify, create, stage, commit or delete any file. Report only; do not emit replacement code blocks.",
        "- Review only the supplied spec/contracts and diff. Load contracts before reading the diff.",
        "- Every violation must cite a specific contract clause or file:line. 'Looks wrong' is not a violation.",
        "- Check negation clauses explicitly (`MUST NOT`, `NEVER`, `DO NOT`, `FORBIDDEN`); do not assume absence of a match means compliance.",
        "- If no spec applies or a contract is ambiguous, record it under `gaps`, not as an invented violation.",
        "- Focus lens: %s — %s" % (title, focus),
        "",
        "## Inputs",
        contract_block,
        "",
        "## Code diff (review scope)",
        "```diff",
        diff_block,
        "```",
        "",
        "## Required output",
        "Return ONLY one JSON object, no prose or markdown fence:",
        """{
  "lane": "%s",
  "verdict": "PASS | PASS_WITH_NOTES | FAIL",
  "violations": [
    {"severity": "high|medium|low", "category": "spec|security|architecture|performance|correctness|tests",
     "title": "short defect", "file": "path", "line": 1,
     "contract": "specific clause cited", "impact": "why it matters",
     "remediation": "fix direction, no code rewrite", "test_requirement": "regression test",
     "evidence": "short quote or location"}
  ],
  "notes": ["non-blocking observations"],
  "gaps": ["missing/ambiguous spec or contract gaps"]
}""" % lane_id,
    ])


def _parse_json_object(text: Any) -> Optional[Dict[str, Any]]:
    raw = str(text or "").strip()
    if not raw:
        return None
    if raw.startswith("```"):
        lines = raw.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        raw = "\n".join(lines).strip()
    start, end = raw.find("{"), raw.rfind("}")
    if start >= 0 and end > start:
        try:
            value = json.loads(raw[start:end + 1])
            if isinstance(value, dict):
                return value
        except json.JSONDecodeError:
            pass
    # Recover a single valid JSON object when the reply has prose before or
    # after it, or when it contains several brace-delimited blocks.
    decoder = json.JSONDecoder()
    fallback: Optional[Dict[str, Any]] = None
    for index, char in enumerate(raw):
        if char != "{":
            continue
        try:
            value, _end = decoder.raw_decode(raw, index)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            if "verdict" in value:
                return value
            if fallback is None:
                fallback = value
    return fallback


def parse_lane_result(raw: Any, lane_id: str) -> Dict[str, Any]:
    """Validate one lane's structured output; invalid output fails closed."""
    if isinstance(raw, Mapping):
        parsed = dict(raw)
    else:
        parsed = _parse_json_object(raw)
    base = {"lane": lane_id, "status": "error", "verdict": "NEEDS_REVIEW",
            "violations": [], "notes": [], "gaps": [], "error": ""}
    if parsed is None:
        base["error"] = "lane returned no valid JSON verdict"
        return base
    verdict = str(parsed.get("verdict") or "").strip().upper().replace(" ", "_")
    if verdict not in ("PASS", "PASS_WITH_NOTES", "FAIL"):
        base["error"] = "invalid lane verdict: %r" % parsed.get("verdict")
        return base
    violations = parsed.get("violations")
    if violations is None:
        violations = []
    if not isinstance(violations, list):
        base["error"] = "lane violations must be a list"
        return base
    if verdict == "FAIL" and not violations:
        violations = [{
            "severity": "high",
            "category": "lane_verdict",
            "title": "Critic lane reported FAIL without listing violations",
            "impact": "A fail verdict cannot be overruled or converted to PASS, even when the lane omitted structured details.",
            "remediation": "Re-run the lane with structured violations or inspect the lane transcript manually.",
            "test_requirement": "Keep malformed FAIL output fail-closed.",
        }]
    notes = parsed.get("notes") or []
    gaps = parsed.get("gaps") or []
    if not isinstance(notes, list) or not isinstance(gaps, list):
        base["error"] = "lane notes/gaps must be lists"
        return base
    base.update({
        "status": "completed",
        "verdict": verdict,
        "violations": [_normalise_violation(row, lane_id) for row in violations],
        "notes": [str(row) for row in notes if str(row).strip()],
        "gaps": [str(row) for row in gaps if str(row).strip()],
    })
    return base


def _dedupe_violations(rows: Iterable[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    merged: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        item = dict(row)
        title = str(item.get("title") or "").strip().lower()
        file = str(item.get("file") or "").strip().lower()
        line = int(item.get("line") or 0)
        category = str(item.get("category") or "").strip().lower()
        key = "%s|%s|%s|%s" % (file, line, category, title)
        if key in merged:
            existing = merged[key]
            sources = set(existing.get("sources") or []) | set(item.get("sources") or [])
            existing["sources"] = sorted(sources)
            if not existing.get("evidence") and item.get("evidence"):
                existing["evidence"] = item["evidence"]
            if not existing.get("contract") and item.get("contract"):
                existing["contract"] = item["contract"]
            continue
        merged[key] = item
    return sorted(
        merged.values(),
        key=lambda row: (-_contract.SEVERITY_RANK.get(str(row.get("severity")), 2),
                         str(row.get("file") or ""), int(row.get("line") or 0),
                         str(row.get("title") or "")),
    )


def _dedupe_strings(rows: Iterable[Any]) -> List[str]:
    seen = set()
    result = []
    for row in rows:
        text = str(row or "").strip()
        key = text.lower()
        if text and key not in seen:
            seen.add(key)
            result.append(text)
    return result


def topology_payload(lane_ids: Sequence[str]) -> Dict[str, Any]:
    return {
        "name": "parallel_critic_fan_in",
        "critics": "read-only isolated critic lanes fan out in parallel",
        "moderator": "single synthesis with deterministic veto",
        "fresh_context_per_lane": True,
        "read_only_critics": True,
        "critic_lanes": list(lane_ids),
        "gate_order": ["deterministic_contract_gate", "critic_lanes", "moderator_synthesis"],
        "deterministic_veto": True,
    }


def run_adversarial_review(
    *,
    spec_text: str = "",
    diff_text: str = "",
    contract: Optional[Any] = None,
    constitution_texts: Optional[Mapping[str, str]] = None,
    builder_identity: Any = None,
    critic_identities: Optional[Mapping[str, Any]] = None,
    invoke: Optional[Callable[[str, str, Dict[str, Any]], Any]] = None,
    lanes: Optional[Sequence[str]] = None,
    scope: str = "",
    quality_gate_result: Optional[Mapping[str, Any]] = None,
    workers: int = 3,
    max_context_chars: int = 48000,
    timeout: float = DEFAULT_TIMEOUT,
) -> Dict[str, Any]:
    """Run one fail-closed adversarial code-review gate.

    ``invoke`` is harness-neutral; if it is absent the gate still runs the
    deterministic checks and returns NEEDS_REVIEW (or FAIL on deterministic
    violations) rather than fabricating a critic PASS.
    """
    contract_doc = _contract.load_contract(
        spec_text=spec_text, contract=contract,
        constitution_texts=constitution_texts or {})
    contract_doc = {**contract_doc,
                    "diff_sha256": _digest(diff_text),
                    "spec_sha256": _digest(spec_text)}
    parsed_diff = _contract.parse_diff(diff_text)
    deterministic = _contract.check_diff(diff_text, contract_doc)
    if isinstance(quality_gate_result, Mapping) and not quality_gate_result.get("passed", True):
        deterministic.append(_contract._violation(
            severity="high", category="quality_gate",
            title="Repository quality gate failed",
            clause="quality gate must pass before review",
            impact="The change does not compile/typecheck/lint/test cleanly, so semantic review is premature.",
            remediation="Fix the quality gate failure and re-run the review.",
            test_requirement="Re-run the repository's quality gate until green.",
            evidence=str(quality_gate_result.get("output") or quality_gate_result.get("error") or "exit_code=%s" % quality_gate_result.get("exit_code")),
            source="quality_gate",
        ))

    lane_ids = list(lanes) if lanes is not None else [row["id"] for row in LANES]
    unknown = [lane for lane in lane_ids if lane not in LANE_BY_ID]
    if unknown:
        raise ValueError("unknown critic lane(s): %s" % ", ".join(unknown))
    critic_id_map = dict(critic_identities or {})
    identity_viols, identity_notes = _contract.identity_violations(
        builder_identity, critic_id_map)
    gap_rows: List[str] = list(contract_doc.get("gaps") or [])
    if not parsed_diff["files"]:
        gap_rows.append("diff is empty: no changed files to review")
    if not lane_ids:
        gap_rows.append("no critic lanes requested")
    if invoke is None:
        gap_rows.append("no critic invocation configured: deterministic-only result")

    lane_results: List[Dict[str, Any]] = []
    if invoke is not None and lane_ids:
        lock = threading.Lock()

        def run_lane(lane_id: str) -> Dict[str, Any]:
            lane = LANE_BY_ID[lane_id]
            identity = _contract.normalize_identity(critic_id_map.get(lane_id))
            prompt = build_lane_prompt(
                lane, spec_text=spec_text, diff_text=diff_text,
                contract=contract_doc, constitution_texts=constitution_texts,
                max_context_chars=max_context_chars)
            context = {
                "lane": lane_id,
                "read_only": True,
                "fresh_context": True,
                "identity": identity,
                "spec_sha256": _digest(spec_text),
                "diff_sha256": _digest(diff_text),
                "scope": scope,
                "timeout": timeout,
            }
            try:
                raw = invoke(lane_id, prompt, context)
                result = parse_lane_result(raw, lane_id)
                if result.get("status") != "completed":
                    # One review-layer retry with a strict JSON reminder
                    # recovers malformed/prose replies that the transport-level
                    # retry already exhausted.
                    retry_prompt = (
                        prompt
                        + "\n\nIMPORTANT: your previous reply was not a valid "
                          "lane JSON verdict. Return ONLY one JSON object "
                          "matching the schema above: no prose, no fences.")
                    retry_raw = invoke(lane_id, retry_prompt, context)
                    retry_result = parse_lane_result(retry_raw, lane_id)
                    if retry_result.get("status") == "completed":
                        result = retry_result
            except Exception as exc:  # noqa: BLE001 - lane failure is named, not hidden
                result = {"lane": lane_id, "status": "error", "verdict": "NEEDS_REVIEW",
                          "violations": [], "notes": [], "gaps": [],
                          "error": "%s: %s" % (type(exc).__name__, exc)}
            result["identity"] = identity
            with lock:
                lane_results.append(result)
            return result

        with ThreadPoolExecutor(max_workers=max(1, min(int(workers or 1), len(lane_ids)))) as pool:
            futures = [pool.submit(run_lane, lane_id) for lane_id in lane_ids]
            for future in futures:
                future.result()
        order = {lane_id: index for index, lane_id in enumerate(lane_ids)}
        lane_results.sort(key=lambda row: order.get(str(row.get("lane")), 99))
    elif lane_ids and invoke is None:
        # No fabricated lane outputs; keep requested lanes visible as skipped.
        for lane_id in lane_ids:
            lane_results.append({
                "lane": lane_id, "status": "skipped", "verdict": "NEEDS_REVIEW",
                "violations": [], "notes": [], "gaps": [],
                "error": "no critic invocation configured",
                "identity": _contract.normalize_identity(critic_id_map.get(lane_id)),
            })

    incomplete = [row["lane"] for row in lane_results if row.get("status") != "completed"]
    for row in lane_results:
        if row.get("status") != "completed":
            error = row.get("error") or row.get("status")
            gap_rows.append("lane %s did not complete: %s" % (row.get("lane"), error))
        gap_rows.extend(row.get("gaps") or [])

    all_violations = list(deterministic)
    all_violations.extend(identity_viols)
    for row in lane_results:
        if row.get("status") == "completed":
            all_violations.extend(row.get("violations") or [])
    violations = _dedupe_violations(all_violations)
    blocking = [row for row in violations
                if _contract.SEVERITY_RANK.get(str(row.get("severity")), 2) >= 2]
    notes = _dedupe_strings(identity_notes + [n for row in lane_results for n in row.get("notes") or []])
    gaps = _dedupe_strings(gap_rows)

    if blocking:
        verdict = "FAIL"
    elif incomplete or invoke is None or not lane_ids:
        verdict = "NEEDS_REVIEW"
    elif not contract_doc.get("has_contract"):
        verdict = "NEEDS_REVIEW"
    elif contract_doc.get("gaps") or notes or gaps:
        verdict = "PASS_WITH_NOTES"
    else:
        verdict = "PASS"

    report_id = "adv-%s-%s" % (time.strftime("%Y%m%d-%H%M%S"), uuid.uuid4().hex[:6])
    return {
        "schema": REVIEW_SCHEMA,
        "id": report_id,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "scope": scope,
        "verdict": verdict,
        "blocking_count": len(blocking),
        "violations": violations,
        "notes": notes,
        "gaps": gaps,
        "contracts": _contract.contract_summary(contract_doc),
        "files_reviewed": parsed_diff["files"],
        "added_lines": parsed_diff["added_count"],
        "lanes": lane_results,
        "deterministic": {
            "checks": ["negated_constraints", "forbidden_paths", "test_requirement",
                       "size_limit", "required_terms"],
            "violations": deterministic,
            "quality_gate": dict(quality_gate_result) if isinstance(quality_gate_result, Mapping) else None,
        },
        "provenance": {
            "builder": _contract.normalize_identity(builder_identity),
            "critics": {row.get("lane"): _contract.normalize_identity(
                critic_id_map.get(str(row.get("lane")))) for row in lane_results},
            "identity_violations": identity_viols,
            "identity_separated": not identity_viols,
        },
        "topology": topology_payload(lane_ids),
        "inputs": {
            "spec_sha256": _digest(spec_text),
            "diff_sha256": _digest(diff_text),
            "diff_files": parsed_diff["files"],
            "diff_added_lines": parsed_diff["added_count"],
        },
    }


def render_markdown(report: Mapping[str, Any]) -> str:
    contract_sources = ", ".join((report.get("contracts") or {}).get("sources") or [])
    lines = [
        "# Adversarial Review — %s" % (report.get("scope") or report.get("id") or "changeset"),
        "",
        "**Verdict:** %s" % report.get("verdict"),
        "**Contracts:** %s" % (contract_sources or "(none)"),
        "**Files reviewed:** %d" % len(report.get("files_reviewed") or []),
        "**Blocking violations:** %d" % int(report.get("blocking_count") or 0),
        "",
    ]
    violations = report.get("violations") or []
    if violations:
        lines.append("## Violations")
        for item in violations:
            location = str(item.get("file") or "")
            if item.get("line"):
                location += ":%s" % item.get("line")
            lines.extend([
                "",
                "### [%s] %s — %s" % (item.get("severity"), item.get("category"), item.get("title")),
                "- **Lane:** %s%s" % (item.get("lane"), " (deterministic)" if item.get("deterministic") else ""),
                "- **File:** %s" % (location or "(not specified)"),
                "- **Contract broken:** %s" % (item.get("contract") or "(not cited)"),
                "- **Impact:** %s" % (item.get("impact") or "(not stated)"),
                "- **Remediation:** %s" % (item.get("remediation") or "(not stated)"),
                "- **Test requirement:** %s" % (item.get("test_requirement") or "(not stated)"),
            ])
            if item.get("evidence"):
                lines.append("- **Evidence:** `%s`" % str(item.get("evidence")).replace("`", "'"))
    if report.get("notes"):
        lines.extend(["", "## Notes"] + ["- %s" % note for note in report["notes"]])
    if report.get("gaps"):
        lines.extend(["", "## Gaps"] + ["- %s" % gap for gap in report["gaps"]])
    substantive = report.get("substantive_evidence") or {}
    if substantive:
        lines.extend([
            "", "## Content evidence",
            "- **Status:** %s" % substantive.get("status"),
            "- **Reasons:** %s" % ("; ".join(str(r) for r in substantive.get("reasons") or []) or "none"),
        ])
    final = report.get("final_verification") or {}
    if final:
        checks = ", ".join(
            "%s=%s" % (row.get("name"), row.get("status"))
            for row in final.get("checks") or []) or "none"
        lines.extend([
            "", "## Final verification (math-scoped)",
            "- **Applicable:** %s" % final.get("applicable"),
            "- **Status:** %s" % final.get("status"),
            "- **Checks:** %s" % checks,
        ])
        for note in final.get("residual_trust") or []:
            lines.append("- **Residual trust:** %s" % note)
    formal = report.get("formal_strictness") or {}
    if formal:
        checks = ", ".join(
            "%s=%s" % (row.get("name"), row.get("status"))
            for row in formal.get("checks") or []) or "none"
        lines.extend([
            "", "## Formal strictness",
            "- **Applicable:** %s" % formal.get("applicable"),
            "- **Status:** %s" % formal.get("status"),
            "- **Signals:** %s" % (", ".join(formal.get("signals") or []) or "none"),
            "- **Checks:** %s" % checks,
        ])
        for note in formal.get("residual_trust") or []:
            lines.append("- **Residual trust:** %s" % note)
    receipts = report.get("evidence_receipts") or []
    if receipts:
        lines.extend(["", "## Evidence receipts (command-bound)"])
        for receipt in receipts:
            if not isinstance(receipt, Mapping):
                continue
            lines.append("- `%s` rc=%s log=`%s` sha256=`%s`" % (
                receipt.get("check") or "check",
                receipt.get("rc"),
                receipt.get("log_path") or "(inline)",
                receipt.get("log_sha256") or "",
            ))
    topology = report.get("topology") or {}
    lines.extend([
        "", "## Topology and provenance",
        "- Topology: `%s` — %s" % (topology.get("name"), topology.get("moderator")),
        "- Critics read-only: %s; fresh context per lane: %s; deterministic veto: %s" % (
            topology.get("read_only_critics"), topology.get("fresh_context_per_lane"),
            topology.get("deterministic_veto")),
        "- Identity separated: %s" % (report.get("provenance") or {}).get("identity_separated"),
    ])
    return "\n".join(lines).rstrip() + "\n"
