"""Pure reducers and canonical views for the TUI.

Nothing in this module performs I/O or imports the research engine. Every
status word, mode lane, bottom-strip cell and next-step suggestion is computed
from payloads returned by the local service so the TUI cannot disagree with the
service's own contract. Unreadable or absent data stays named
(``unknown``/``not reported``/``unreadable``) and is never rendered as zero.
"""
from __future__ import annotations

import time
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from adverge_tui.client.sse import EventRing, SSEFrame
from adverge_tui.policy import redact_text, redact_value

#: Canonical lifecycle vocabulary, mirroring ``peerforge-run-contract/1``.
#: Live mode prefers the contract served by ``GET /api/v3/run-contract``; this
#: copy is the deterministic fallback used by fixtures and disconnected views.
DEFAULT_CONTRACT: Dict[str, Any] = {
    "schema": "peerforge-run-contract/1",
    "states": {
        "queued": {"label": "Queued", "terminal": False, "active": True,
                   "cancellable": True, "retryable": False, "successful": False},
        "starting": {"label": "Starting", "terminal": False, "active": True,
                     "cancellable": True, "retryable": False, "successful": False},
        "running": {"label": "Running", "terminal": False, "active": True,
                    "cancellable": True, "retryable": False, "successful": False},
        "cancelling": {"label": "Cancelling", "terminal": False, "active": True,
                       "cancellable": False, "retryable": False, "successful": False},
        "completed": {"label": "Completed", "terminal": True, "active": False,
                      "cancellable": False, "retryable": False, "successful": True},
        "partial": {"label": "Partially completed", "terminal": True, "active": False,
                    "cancellable": False, "retryable": True, "successful": False},
        "failed": {"label": "Failed", "terminal": True, "active": False,
                   "cancellable": False, "retryable": True, "successful": False},
        "blocked": {"label": "Blocked", "terminal": True, "active": False,
                    "cancellable": False, "retryable": True, "successful": False},
        "timeout": {"label": "Timed out", "terminal": True, "active": False,
                    "cancellable": False, "retryable": True, "successful": False},
        "interrupted": {"label": "Interrupted", "terminal": True, "active": False,
                        "cancellable": False, "retryable": True, "successful": False},
        "cancelled": {"label": "Cancelled", "terminal": True, "active": False,
                      "cancellable": False, "retryable": False, "successful": False},
        "unknown": {"label": "Unknown", "terminal": False, "active": False,
                    "cancellable": False, "retryable": False, "successful": False},
    },
    "aliases": {
        "submitted": "queued", "pending": "queued", "in_progress": "running",
        "started": "running", "stopping": "cancelling", "ok": "completed",
        "success": "completed", "winner_selected": "completed",
        "no_improvement": "completed", "no_lift": "completed", "error": "failed",
        "halted": "interrupted", "stopped": "cancelled", "absent": "unknown",
    },
}

#: The canonical swarm ids and legacy aliases the service accepts on read.
KNOWN_MODE_IDS = (
    "swarm_solo", "swarm_relay", "swarm_convergence", "swarm_sidekick",
    "swarm_verifier", "swarm_reviewer", "swarm_batch", "swarm_rsi",
    "swarm_system", "swarm_phased", "swarm_sequential", "swarm_tasktree",
)
MODE_ALIASES = {
    "no_ac": "swarm_solo", "partial_ac": "swarm_relay",
    "full_ac": "swarm_convergence", "main_sidekick_ac": "swarm_sidekick",
    "sidekick_ac": "swarm_sidekick", "llm_verifier_ac": "swarm_verifier",
    "reviewer_ac": "swarm_reviewer", "batch_ac": "swarm_batch",
    "rsi_ac": "swarm_rsi", "system_ac": "swarm_system",
    "noac": "swarm_solo", "main_sidekick": "swarm_sidekick",
    "llm_verifier": "swarm_verifier",
}
_SEPARATORS = " \t-./"


def normalize_mode(name: Any) -> str:
    """Fold spelling to a canonical id, mirroring the service alias contract."""
    if not isinstance(name, str):
        return ""
    text = name.strip().lower()
    folded = "".join("_" if ch in _SEPARATORS else ch for ch in text)
    while "__" in folded:
        folded = folded.replace("__", "_")
    folded = folded.strip("_")
    if folded in KNOWN_MODE_IDS:
        return folded
    if folded in MODE_ALIASES:
        return MODE_ALIASES[folded]
    if folded.startswith("swarm_"):
        bare = folded[len("swarm_"):]
        candidate = "swarm_" + bare
        if candidate in KNOWN_MODE_IDS:
            return candidate
    else:
        candidate = "swarm_" + folded
        if candidate in KNOWN_MODE_IDS:
            return candidate
    return folded


def _dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def _int(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _num(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def _text(value: Any, limit: int = 200) -> str:
    return redact_text(" ".join(str(value or "").split()))[:limit]


def format_elapsed(seconds: Any) -> str:
    value = _num(seconds)
    if value is None:
        return "—"
    total = max(0, int(round(value)))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return "%d:%02d:%02d" % (hours, minutes, secs)
    return "%02d:%02d" % (minutes, secs)


class ContractView:
    """Status vocabulary read from the service contract (fallback: default)."""

    def __init__(self, contract: Optional[Mapping[str, Any]] = None) -> None:
        source = _dict(contract)
        states = _dict(source.get("states"))
        aliases = _dict(source.get("aliases"))
        self.schema = str(source.get("schema") or DEFAULT_CONTRACT["schema"])
        self.states = states or dict(DEFAULT_CONTRACT["states"])
        self.aliases = aliases or dict(DEFAULT_CONTRACT["aliases"])
        self.terminal = frozenset(
            name for name, row in self.states.items()
            if isinstance(row, dict) and row.get("terminal"))
        self.active = frozenset(
            name for name, row in self.states.items()
            if isinstance(row, dict) and row.get("active"))
        self.cancellable = frozenset(
            name for name, row in self.states.items()
            if isinstance(row, dict) and row.get("cancellable"))
        self.retryable = frozenset(
            name for name, row in self.states.items()
            if isinstance(row, dict) and row.get("retryable"))

    def canonical(self, observed: Any) -> str:
        text = str(observed or "").strip().lower()
        if text in self.states:
            return text
        mapped = self.aliases.get(text)
        if isinstance(mapped, str) and mapped in self.states:
            return mapped
        return "unknown"

    def classify(self, observed: Any) -> Dict[str, Any]:
        word = str(observed or "")
        state = self.canonical(word)
        row = dict(_dict(self.states.get(state)))
        row.update({
            "schema": self.schema,
            "observed": word,
            "state": state,
            "label": str(row.get("label") or state.title()),
            "terminal": bool(row.get("terminal")),
            "active": bool(row.get("active")),
            "cancellable": bool(row.get("cancellable")),
            "retryable": bool(row.get("retryable")),
            "successful": bool(row.get("successful")),
        })
        return row


def status_badge(state: str, classified: Optional[Mapping[str, Any]] = None) -> str:
    info = _dict(classified)
    state = str(state or info.get("state") or "unknown")
    if info.get("successful") or state == "completed":
        return "[ok]"
    if state == "failed":
        return "[FAIL]"
    if state in ("blocked", "timeout", "interrupted", "partial"):
        return "[warn]"
    if state == "cancelled":
        return "[stopped]"
    if state in ("running",):
        return "[running]"
    if state in ("queued", "starting"):
        return "[queued]"
    if state == "cancelling":
        return "[stopping]"
    return "[unknown]"


def status_tone(state: str, classified: Optional[Mapping[str, Any]] = None) -> str:
    badge = status_badge(state, classified)
    return {"[ok]": "ok", "[FAIL]": "fail", "[warn]": "warn",
            "[running]": "info", "[queued]": "info", "[stopping]": "warn",
            "[stopped]": "warn", "[unknown]": "unknown"}.get(badge, "unknown")


class ModeLane:
    """Resolved mode lane with an explicit refusal when a mode is unsupported."""

    def __init__(self, mode: str, kind: str, label: str = "", reason: str = "",
                 refusal_code: str = "", supported: Optional[Sequence[str]] = None) -> None:
        self.mode = mode
        self.kind = kind  # rounds | chain | phased | refusal
        self.label = label
        self.reason = reason
        self.refusal_code = refusal_code
        self.supported = list(supported or ())

    @property
    def is_refusal(self) -> bool:
        return self.kind == "refusal"

    def as_dict(self) -> Dict[str, Any]:
        return {"mode": self.mode, "kind": self.kind, "label": self.label,
                "reason": self.reason, "refusal_code": self.refusal_code,
                "supported": list(self.supported)}


def supported_modes(modes_payload: Any) -> Tuple[List[str], Dict[str, Dict[str, Any]]]:
    """Return (supported ids, row map) from ``GET /api/v3/research/modes``."""
    payload = _dict(modes_payload)
    rows: Dict[str, Dict[str, Any]] = {}
    supported: List[str] = []
    for raw in _list(payload.get("modes")):
        row = _dict(raw)
        mode_id = normalize_mode(row.get("id"))
        if not mode_id:
            continue
        rows[mode_id] = row
        if row.get("ported", True) and row.get("selectable", True):
            supported.append(mode_id)
    if not supported and payload.get("default"):
        supported.append(normalize_mode(payload.get("default")))
    # Preserve service order while removing duplicates.
    seen = set()
    ordered = []
    for mode_id in supported:
        if mode_id not in seen:
            seen.add(mode_id)
            ordered.append(mode_id)
    return ordered, rows


def mode_lane(mode: Any, modes_payload: Any = None,
              modes_available: bool = True) -> ModeLane:
    """Pick the mode-specific visual language; unsupported modes refuse by name."""
    supported, rows = supported_modes(modes_payload)
    supported_set = set(supported)
    original = str(mode or "").strip()
    canonical = normalize_mode(original) if original else ""
    row = _dict(rows.get(canonical))
    label = str(row.get("label") or canonical or original or "unknown")
    if not canonical:
        return ModeLane("", "refusal", label="unknown", refusal_code="UNKNOWN_MODE",
                        reason="mode was not reported; supported: %s"
                        % ", ".join(supported or ["unknown"]),
                        supported=supported)
    if not modes_available:
        return ModeLane(canonical, "refusal", label=label,
                        refusal_code="MODE_REGISTRY_UNAVAILABLE",
                        reason="supported mode list unavailable "
                               "(/api/v3/research/modes); mode %s was not classified"
                               % canonical,
                        supported=[])
    if canonical in supported_set or (supported_set and row.get("ported") is True):
        if canonical == "swarm_sequential":
            return ModeLane(canonical, "chain", label=label, supported=supported)
        if canonical == "swarm_phased":
            return ModeLane(canonical, "phased", label=label, supported=supported)
        if canonical == "swarm_tasktree":
            return ModeLane(canonical, "tree", label=label, supported=supported)
        return ModeLane(canonical, "rounds", label=label, supported=supported)
    # A mode the service lists as defined-but-not-ported, or a known swarm id
    # that this harness does not offer, gets MODE_NOT_PORTED. Anything else is
    # UNKNOWN_MODE. Neither ever falls back to a generic rounds view.
    if row.get("ported") is False or canonical in KNOWN_MODE_IDS:
        return ModeLane(canonical, "refusal", label=label,
                        refusal_code="MODE_NOT_PORTED",
                        reason="%s is not ported to this harness; supported: %s"
                        % (canonical, ", ".join(supported or ["unknown"])),
                        supported=supported)
    return ModeLane(canonical, "refusal", label=label, refusal_code="UNKNOWN_MODE",
                    reason="Unknown mode '%s'; supported: %s"
                    % (original, ", ".join(supported or ["unknown"])),
                    supported=supported)


def _runtime_units(payloads: Mapping[str, Any]) -> Tuple[Optional[List[Dict[str, Any]]], str]:
    payload = _dict(payloads.get("runtime"))
    if not payload:
        return None, "unknown"
    runtime = payload.get("runtime")
    if not isinstance(runtime, dict):
        return None, "unknown"
    units = runtime.get("units")
    if not isinstance(units, list):
        return None, "unknown"
    return [row for row in units if isinstance(row, dict)], "measured"


def _stage_rows(research: Mapping[str, Any]) -> List[Dict[str, Any]]:
    pipeline = _dict(research.get("pipeline"))
    rows = []
    for raw in _list(pipeline.get("stages")):
        row = _dict(raw)
        rows.append({
            "id": str(row.get("id") or ""),
            "label": str(row.get("label") or row.get("id") or ""),
            "status": str(row.get("status") or "unrecorded"),
            "tone": str(row.get("tone") or "muted"),
            "detail": str(row.get("detail") or ""),
            "facts": list(_list(row.get("facts"))),
        })
    return rows


def _pipeline_current(research: Mapping[str, Any]) -> str:
    pipeline = _dict(research.get("pipeline"))
    return str(pipeline.get("current") or research.get("stage") or "")


def _chain_error(value: Any) -> Tuple[str, str]:
    if isinstance(value, dict):
        code = str(value.get("code") or "")
        message = str(value.get("message") or value.get("error") or "")
        if not code and "E_SEQ_" in message:
            code = message.split()[0]
        return code, message
    text = str(value or "")
    code = ""
    if "E_SEQ_" in text:
        code = max((part.strip(".,;:()[]") for part in text.split()
                    if part.startswith("E_SEQ_")), default="")
        if not code:
            idx = text.find("E_SEQ_")
            code = text[idx:].split()[0].strip(".,;:()[]")
    return code, text


def _chain_view(research: Mapping[str, Any], chain: Mapping[str, Any],
                last_run: Mapping[str, Any]) -> Dict[str, Any]:
    steps_raw = _list(research.get("steps")) or _list(chain.get("steps")) or _list(last_run.get("steps"))
    steps = []
    for raw in steps_raw:
        row = _dict(raw)
        steps.append({
            "n": row.get("n"),
            "agent": str(row.get("agent") or row.get("harness") or ""),
            "decision": str(row.get("decision") or row.get("status") or ""),
            "commit": str(row.get("commit") or ""),
            "lift": row.get("lift"),
            "spawned": bool(row.get("spawned")),
        })
    raw_error = (chain.get("error") if chain.get("error") is not None
                 else research.get("error") if research.get("error") is not None
                 else last_run.get("error"))
    error_code, error_message = _chain_error(raw_error)
    failed_step = _dict(chain.get("failed_step")) or next(
        (row for row in steps_raw if _dict(row).get("decision") == "failed"), {})
    failed = None
    if failed_step:
        row = _dict(failed_step)
        failed = {"n": row.get("n"), "agent": str(row.get("agent") or row.get("harness") or ""),
                  "decision": str(row.get("decision") or "failed")}
    winner = chain.get("winner") if chain.get("winner") is not None else research.get("winner")
    promoted = (chain.get("promoted") if chain.get("promoted") is not None
                else research.get("promoted"))
    return {
        "steps": steps,
        "winner": winner,
        "promoted": promoted,
        "branch": chain.get("branch") or research.get("branch"),
        "contract_sha256": chain.get("contract_sha256") or research.get("contract_sha256"),
        "sequence": list(_list(chain.get("sequence")) or _list(research.get("sequence"))),
        "spawned_count": chain.get("spawned_count"),
        "skipped_count": chain.get("skipped_count"),
        "pool_size": chain.get("pool_size") or research.get("pool_size"),
        "failed_step": failed,
        "error_code": error_code,
        "error_message": error_message,
        "refusal_word": error_code if error_code.startswith("E_SEQ_") else "",
    }


def _phased_view(research: Mapping[str, Any], chain: Mapping[str, Any],
                 status: Mapping[str, Any]) -> Dict[str, Any]:
    phased = _dict(research.get("phased")) or _dict(research.get("phases_summary")) or _dict(chain.get("phased"))
    if not phased:
        # Some payloads carry the summary fields directly.
        for key in ("attempt_rows", "archive", "explorers", "team", "verdict",
                    "attempts", "max_retries", "phase_calls"):
            if key in research:
                phased[key] = research[key]
    explicit = _list(research.get("phases"))
    rows: List[Dict[str, Any]] = []
    if explicit:
        for raw in explicit:
            row = _dict(raw)
            rows.append({str(k): row.get(k) for k in
                         ("id", "label", "status", "detail") if k in row})
    by_id = {str(row.get("id") or row.get("label") or "").lower(): row for row in rows}

    def _mark(pid: str, label: str, present: bool, detail: str) -> None:
        if pid in by_id:
            return
        rows.append({"id": pid, "label": label,
                     "status": "recorded" if present else "unknown",
                     "detail": detail if present else "not recorded"})

    explorers = phased.get("explorers")
    team = phased.get("team")
    verdict = phased.get("verdict")
    attempts = phased.get("attempts")
    _mark("exploration", "Exploration passes", explorers not in (None, 0, [], ""),
          "explorers=%s attempts=%s" % (explorers if explorers is not None else "—",
                                        attempts if attempts is not None else "—"))
    _mark("team", "Coupled team", team not in (None, 0, [], ""),
          "team=%s rounds=%s" % (team if team is not None else "—",
                                 phased.get("rounds", "—")))
    _mark("judge", "Independent judge", verdict not in (None, ""),
          "verdict=%s reason=%s" % (verdict if verdict is not None else "—",
                                    _text(phased.get("reason"), 80) or "—"))
    state_word = str(status.get("state") or "unknown")
    _mark("decision", "Final decision", state_word != "unknown",
          "status=%s verdict=%s" % (state_word, verdict if verdict is not None else "—"))
    order = {"exploration": 0, "team": 1, "judge": 2, "decision": 3}
    rows.sort(key=lambda row: order.get(str(row.get("id") or ""), 9))
    return {
        "phases": rows,
        "attempts": attempts,
        "max_retries": phased.get("max_retries"),
        "verdict": verdict,
        "reason": phased.get("reason"),
        "archive": list(_list(phased.get("archive"))),
        "final_output": phased.get("final_output"),
        "report_path": phased.get("report_path") or research.get("report_path"),
    }


def _round_view(research: Mapping[str, Any], runtime_units: Optional[List[Dict[str, Any]]],
                status: Mapping[str, Any]) -> Dict[str, Any]:
    units = runtime_units or []
    roles = {"writers": 0, "critics": 0, "reported": False}
    for unit in units:
        role = str(unit.get("role") or unit.get("kind") or "").lower()
        if role in ("writer", "generator", "author"):
            roles["writers"] += 1
            roles["reported"] = True
        elif role in ("critic", "reviewer"):
            roles["critics"] += 1
            roles["reported"] = True
    objections = research.get("objections")
    if isinstance(objections, list):
        objections_text = str(len(objections))
    elif objections not in (None, ""):
        objections_text = str(objections)
    else:
        objections_text = "unknown"
    gate = research.get("gate_state") or research.get("gate")
    if isinstance(gate, dict):
        gate_text = str(gate.get("status") or gate.get("state") or "unknown")
    elif gate not in (None, ""):
        gate_text = str(gate)
    else:
        gate_text = "unknown"
    verification = _dict(research.get("verification"))
    if gate_text == "unknown" and verification:
        gate_text = str(verification.get("status") or verification.get("verdict") or "unknown")
    return {
        "round": _int(research.get("round")),
        "records": _int(research.get("records")),
        "phase": status.get("state") or "unknown",
        "round_phase": str(research.get("round_phase") or research.get("stage_phase")
                           or "—"),
        "writers": roles["writers"] if roles["reported"] else None,
        "critics": roles["critics"] if roles["reported"] else None,
        "objections": objections_text,
        "gate": gate_text,
        "units": units,
    }


def build_run_view(payloads: Mapping[str, Any],
                   attach_run: Optional[str] = None) -> Dict[str, Any]:
    """Reduce service payloads into the canonical run view."""
    research = _dict(payloads.get("research"))
    contract = ContractView(payloads.get("contract") or _dict(research.get("contract")))
    runs_payload = _dict(payloads.get("runs"))
    runtime_units, runtime_source = _runtime_units(payloads)
    errors = _dict(payloads.get("errors"))

    chain = _dict(research.get("chain"))
    last_run = _dict(runs_payload.get("last_run"))
    recent = []
    for raw in _list(runs_payload.get("recent"))[:50]:
        row = _dict(raw)
        if row:
            recent.append(row)
    unreadable = [dict(_dict(row)) for row in _list(runs_payload.get("unreadable"))]

    task_id = str(attach_run or research.get("session") or research.get("task_id")
                  or last_run.get("task_id") or "")
    # A selected historical task must not borrow another task's research payload.
    if attach_run and str(research.get("session") or research.get("task_id") or "") not in ("", attach_run):
        research = {}
        chain = {}
    if attach_run and last_run and str(last_run.get("task_id") or "") != attach_run:
        last_run = next((row for row in recent
                         if str(_dict(row).get("task_id") or "") == attach_run), {})

    if research:
        observed = (chain.get("status") if chain.get("status") is not None
                    else research.get("phase"))
        if observed in (None, "") and last_run:
            observed = last_run.get("status")
    elif last_run:
        observed = last_run.get("status")
    else:
        observed = "unknown"
    classified = contract.classify(observed)
    status_state = classified["state"]

    mode_raw = (research.get("mode") or chain.get("mode")
                or (last_run.get("mode") if last_run else "")
                or str(_dict(_dict(research.get("plan")).get("facts")).get("mode") or ""))
    modes_payload = payloads.get("modes")
    if not str(mode_raw or "").strip() and isinstance(modes_payload, Mapping):
        # An idle console has no recorded run mode yet; show the same advertised
        # default the composer offers instead of a phantom UNKNOWN_MODE refusal.
        mode_raw = str(modes_payload.get("default") or "").strip()
    modes_unavailable = bool(
        errors.get("/api/v3/research/modes") or errors.get("modes"))
    lane = mode_lane(mode_raw, modes_payload,
                     modes_available=not modes_unavailable)
    stages = _stage_rows(research)
    pipeline = _dict(research.get("pipeline"))
    current = _pipeline_current(research)
    current_index = None
    for index, row in enumerate(stages, start=1):
        if row["id"] == current:
            current_index = index
            break
    elapsed = pipeline.get("elapsed_seconds")
    if elapsed is None:
        elapsed = research.get("elapsed_seconds")
    plan = _dict(research.get("plan"))
    question = str(research.get("question") or plan.get("question")
                   or _dict(research.get("task")).get("question") or "")
    report_available = bool(
        research.get("report_available")
        or (stages and any(row["id"] == "report" and row["status"] == "complete"
                           for row in stages)))
    budget_measured = bool(research.get("budget_measured"))
    budget_used = _num(research.get("budget_used_usd"))
    spend_usd = budget_used if budget_measured and budget_used is not None else None

    view: Dict[str, Any] = {
        "task_id": task_id,
        "mode": lane.mode or str(mode_raw or ""),
        "mode_lane": lane.as_dict(),
        "status": classified,
        "status_state": status_state,
        "status_badge": status_badge(status_state, classified),
        "status_tone": status_tone(status_state, classified),
        "phase": str(research.get("phase") or ""),
        "terminal": classified["terminal"],
        "active": classified["active"],
        "cancellable": classified["cancellable"],
        "retryable": classified["retryable"],
        "successful": classified["successful"],
        "round": _int(research.get("round")),
        "records": _int(research.get("records")),
        "stage": current or "—",
        "stage_index": current_index,
        "stage_total": len(stages) if stages else None,
        "stages": stages,
        "elapsed_seconds": _num(elapsed),
        "question": _text(question, 400),
        "spend_usd": spend_usd,
        "budget_measured": budget_measured,
        "report_available": report_available,
        "halted_reason": str(research.get("halted_reason") or ""),
        "failure": research.get("failure"),
        "run_error": research.get("error"),
        "recent": recent,
        "recent_limit": _int(runs_payload.get("recent_limit")) or 50,
        "unreadable": unreadable,
        "runs_unavailable": errors.get("/api/v3/runs/status")
        or errors.get("runs") or "",
        "research_unavailable": errors.get("/api/v3/research/status")
        or errors.get("research") or "",
        "runtime_unavailable": errors.get("/api/v3/runtime/status")
        or errors.get("runtime") or "",
        "runtime_source": runtime_source,
        "runtime_units": runtime_units or [],
        "runtime_task": str(_dict(payloads.get("runtime")).get("task") or ""),
        "mode_supported": list(lane.supported),
    }
    view["rounds"] = _round_view(research, runtime_units, classified)
    view["mode_plan"] = _mode_plan_row(view["mode"], payloads.get("modes"))
    view["chain"] = _chain_view(research, chain, last_run)
    view["phased"] = _phased_view(research, chain, classified)
    view["coordination"] = (_dict(research.get("coordination"))
                            or _dict(chain.get("coordination")))
    tree = _dict(research.get("task_tree")) or _dict(chain.get("task_tree"))
    if not tree and view["coordination"]:
        # Existing modes coordinate through the same task tree; if a payload
        # exposes only the coordination summary, show it with the same shape.
        coordination = view["coordination"]
        tree = {
            "root": coordination.get("root"),
            "lead": coordination.get("lead"),
            "progress": _dict(coordination.get("progress"))
            or _dict(_dict(coordination.get("board"))),
            "summary": _dict(coordination.get("board")),
            "source": "coordination",
        }
    view["task_tree"] = tree
    if isinstance(research.get("helpers"), list):
        view["helpers"] = list(research.get("helpers") or [])
    elif isinstance(chain.get("helpers"), list):
        view["helpers"] = list(chain.get("helpers") or [])
    elif tree.get("helpers") and isinstance(tree.get("helpers"), list):
        view["helpers"] = list(tree.get("helpers") or [])
    # A selected chain/run row contributes mode if the session didn't.
    if view["mode"] == "" and last_run.get("mode"):
        lane2 = mode_lane(last_run.get("mode"), payloads.get("modes"),
                          modes_available=not modes_unavailable)
        view["mode"] = lane2.mode
        view["mode_lane"] = lane2.as_dict()
        view["mode_supported"] = list(lane2.supported)
        view["mode_plan"] = _mode_plan_row(view["mode"], payloads.get("modes"))
        if lane2.is_refusal:
            view["chain"]["refusal_word"] = lane2.refusal_code
    return view


def _mode_plan_row(mode: Any, modes_payload: Any) -> Optional[Dict[str, Any]]:
    """The mode's recorded phase flags for the generic rounds lane."""
    _supported, rows = supported_modes(modes_payload)
    row = _dict(rows.get(str(mode or "")))
    flags = {key: row.get(key) for key in ("critique", "revise", "verify")}
    if not all(isinstance(value, bool) for value in flags.values()):
        return None
    return {
        "critique": flags["critique"],
        "revise": flags["revise"],
        "verify": flags["verify"],
        "roles": list(_list(row.get("roles"))),
        "select": str(row.get("select") or ""),
    }


def build_bottom_strip(payloads: Mapping[str, Any], run_view: Mapping[str, Any]) -> List[str]:
    """Semantic cells with measured values or honest absence words."""
    research = _dict(payloads.get("research"))
    contract = ContractView(payloads.get("contract"))
    state = str(run_view.get("status_state") or "unknown")
    classified = contract.classify(state)
    run_cell = "run:%s %s" % (state, status_badge(state, classified))
    stage_index = run_view.get("stage_index")
    stage_total = run_view.get("stage_total")
    if stage_index and stage_total:
        stage_cell = "stage:%d/%d" % (stage_index, stage_total)
    else:
        stage_cell = "stage:—"
    elapsed_cell = "elapsed:%s" % format_elapsed(run_view.get("elapsed_seconds"))
    units = _runtime_units(payloads)[0]
    if units is None:
        agents_cell = "agents:unknown"
    else:
        live = sum(1 for row in units
                   if str(row.get("state") or "") in ("queued", "running", "stopping"))
        agents_cell = "agents:%d/%d" % (live, len(units))
    # Measured run-queue depth (GET /api/v3/research/queue). A count is shown only
    # when the route answered with `measured: true`; a route that did not answer
    # falls back to the run state, and an unread stays `unknown` rather than 0.
    queue = _dict(payloads.get("research_queue"))
    measured_depth = _int(queue.get("depth")) if queue.get("measured") else None
    if queue.get("measured") and measured_depth is None:
        # Measured but no numeric depth: say unknown rather than fall back to
        # a run-state guess that would look measured.
        queue_cell = "queue:unknown"
    elif measured_depth is not None:
        queue_cell = "queue:%d" % measured_depth
    elif state == "unknown":
        queue_cell = "queue:unknown"
    elif classified.get("active"):
        queue_cell = "queue:active"
    else:
        queue_cell = "queue:none"
    spend = run_view.get("spend_usd")
    if spend is not None:
        spend_cell = "spend:$%.2f" % float(spend)
    else:
        budget_payload = _dict(payloads.get("part311_budget"))
        candidate = None
        for value in (budget_payload.get("spend_usd"), budget_payload.get("cost_usd"),
                      _dict(budget_payload.get("budget")).get("spend_usd"),
                      _dict(budget_payload.get("budget")).get("cost_usd")):
            if _num(value) is not None:
                candidate = _num(value)
                break
        spend_cell = ("spend:$%.2f" % candidate) if candidate is not None else "spend:not reported"
    config = _dict(_dict(payloads.get("settings_config")).get("values"))
    context = config.get("context_field") if isinstance(config, dict) else None
    if isinstance(context, dict) and "enabled" in context:
        if context.get("enabled"):
            wells = _int(context.get("max_wells"))
            context_cell = "context:field/%s wells" % (wells if wells is not None else "?")
        else:
            context_cell = "context:off"
    else:
        context_cell = "context:unknown"
    return [run_cell, stage_cell, elapsed_cell, agents_cell, queue_cell,
            spend_cell, context_cell]


def build_suggestion(payloads: Mapping[str, Any],
                     run_view: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    """One deterministic next step from measured state, with its source route."""
    errors = _dict(payloads.get("errors"))
    research_error = errors.get("/api/v3/research/status") or errors.get("research")
    state = str(run_view.get("status_state") or "unknown")
    if run_view.get("active") and not research_error:
        return {"text": "Follow active run", "action": "follow_run",
                "source": "/api/v3/research/status", "state": state}
    if state in ("failed", "blocked", "timeout", "interrupted", "partial"):
        blocker = (run_view.get("halted_reason")
                   or (run_view.get("run_error") and _text(run_view.get("run_error"), 60))
                   or (_dict(run_view.get("run_error")).get("code")
                       if isinstance(run_view.get("run_error"), dict) else "")
                   or state)
        return {"text": "Review named blocker: %s" % blocker,
                "action": "view_blocker", "source": "/api/v3/research/status",
                "state": state}
    if run_view.get("successful") and run_view.get("report_available"):
        return {"text": "Open report", "action": "open_report",
                "source": "/api/v3/research/report", "state": state}
    if run_view.get("successful"):
        return {"text": "Inspect evidence", "action": "inspect_evidence",
                "source": "/api/v3/research/tree", "state": state}
    if state == "unknown" and run_view.get("runs_unavailable"):
        return None
    if state in ("unknown", "queued", "starting", "cancelled") and not run_view.get("recent"):
        if errors.get("/api/v3/references/list") or errors.get("references"):
            return None
        return {"text": "Browse curated sources", "action": "browse_library",
                "source": "/api/v3/references/list", "state": "empty"}
    return None


def activity_item(frame: Any) -> Dict[str, Any]:
    """Convert one SSE frame/event into a bounded activity row.

    The word "thinking" is used only when the provider/service recorded actual
    reasoning text. Otherwise the row is labelled ``activity`` (recorded
    events), never a claim of observed hidden chain-of-thought.
    """
    if isinstance(frame, SSEFrame):
        event = frame.event
        payload = frame.payload
        received = frame.received_at
    elif isinstance(frame, Mapping):
        event = str(frame.get("event") or "activity")
        payload = _dict(frame.get("payload") if "payload" in frame else frame)
        received = frame.get("at") or frame.get("timestamp") or frame.get("received_at") or 0.0
    else:
        event = "activity"
        payload = {}
        received = 0.0
    at = payload.get("at") or payload.get("ts") or payload.get("timestamp") or received
    timestamp = ""
    number = _num(at)
    if number is not None and number > 0:
        try:
            timestamp = time.strftime("%H:%M:%S", time.localtime(number))
        except (OverflowError, OSError, ValueError):
            timestamp = ""
    reasoning = None
    for key in ("reasoning", "thinking", "reasoning_text"):
        if payload.get(key):
            reasoning = str(payload.get(key))
            break
    stage = str(payload.get("stage") or payload.get("phase") or event)
    agent = str(payload.get("agent") or payload.get("unit") or payload.get("unit_id")
                or payload.get("id") or "")
    severity = str(payload.get("severity") or payload.get("level") or "info")
    duration = payload.get("duration_s") if payload.get("duration_s") is not None else payload.get("elapsed_s")
    message = (payload.get("message") or payload.get("summary") or payload.get("detail")
               or payload.get("text") or payload.get("error") or "")
    return {
        "event": event,
        "label": "thinking" if reasoning else "activity",
        "timestamp": timestamp,
        "stage": _text(stage, 40),
        "agent": _text(agent, 40),
        "severity": severity,
        "duration": _num(duration),
        "message": _text(message, 200),
        "detail": redact_text(reasoning or message)[:2000],
        "reasoning": bool(reasoning),
    }


def activity_from_ring(ring: EventRing, limit: int = 500) -> Dict[str, Any]:
    frames = ring.frames(limit=limit)
    return {
        "items": [activity_item(frame) for frame in frames],
        "hidden": ring.hidden,
        "marker": ring.hidden_marker(),
        "truncated": len(ring) > len(frames),
    }


class SteeringTracker:
    """Pending vs applied steering, resolved only from recorded status.

    A steer receipt is ``status: queued``. It becomes ``applied`` only when the
    research status payload carries a matching intervention with a concrete
    ``applied_round``; the UI never optimistically flips the state.
    """

    def __init__(self) -> None:
        self._pending: List[Dict[str, Any]] = []
        self._history: List[Dict[str, Any]] = []

    def submit(self, instruction: str, receipt: Any, task_id: str = "") -> Dict[str, Any]:
        row = {
            "instruction": str(instruction),
            "task_id": str(task_id),
            "receipt": redact_value(receipt),
            "state": "queued",
            "applied_round": None,
        }
        receipt_dict = _dict(receipt)
        nested = _dict(receipt_dict.get("steer"))
        status = nested.get("status") or receipt_dict.get("status")
        if status:
            row["receipt_status"] = str(status)
        self._pending.append(row)
        self._history.append(row)
        return row

    def update(self, research_payload: Any) -> List[Dict[str, Any]]:
        """Apply recorded interventions; returns rows newly marked applied."""
        payload = _dict(research_payload)
        task_id = str(payload.get("session") or payload.get("task_id") or "")
        interventions = [row for row in _list(payload.get("interventions"))
                         if isinstance(row, dict)]
        newly: List[Dict[str, Any]] = []
        for pending in self._pending:
            if pending["state"] == "applied":
                continue
            if pending["task_id"] and task_id and pending["task_id"] != task_id:
                continue
            applied_round = None
            for row in interventions:
                same_text = (str(row.get("instruction") or "").strip()
                             == pending["instruction"].strip())
                if same_text and row.get("applied_round") is not None:
                    applied_round = row.get("applied_round")
                    break
            if applied_round is not None:
                pending["state"] = "applied"
                pending["applied_round"] = applied_round
                newly.append(pending)
        return newly

    def pending(self) -> List[Dict[str, Any]]:
        return [row for row in self._history if row["state"] != "applied"]

    def history(self) -> List[Dict[str, Any]]:
        return list(self._history)


def suggestion_accept(draft: str, suggestion: Optional[Mapping[str, Any]],
                      accepted: bool, typed: str = "") -> Dict[str, Any]:
    """Pure composer suggestion rule: typing replaces; Tab accepts; never submits."""
    if not suggestion:
        return {"accepted": False, "text": draft, "action": None, "submit": False}
    if typed or draft:
        # Typing replaces the suggestion; it can no longer be accepted.
        return {"accepted": False, "text": draft + typed, "action": None, "submit": False}
    if accepted:
        return {"accepted": True, "text": str(suggestion.get("text") or draft),
                "action": suggestion.get("action"), "submit": False}
    return {"accepted": False, "text": draft, "action": None, "submit": False}


def plan_summary(plan_payload: Any) -> Dict[str, Any]:
    """Normalize ``POST /research/plan`` preview without inventing fields."""
    payload = _dict(plan_payload)
    plan = _dict(payload.get("plan")) if "plan" in payload else payload
    return {
        "question": str(plan.get("question") or ""),
        "category": str(plan.get("category") or ""),
        "version": plan.get("version"),
        "approved": bool(plan.get("approved")),
        "questions": list(_list(plan.get("questions"))),
        "facts": _dict(plan.get("facts")),
        "raw": redact_value(plan),
    }


def ask_result_view(result: Any) -> Dict[str, Any]:
    """Map ask route responses (202/200/409/400/503) to a UI outcome."""
    payload = _dict(result)
    status = _int(payload.get("status")) or 0
    data = _dict(payload.get("data") if "data" in payload else payload.get("payload"))
    if status == 202:
        return {"outcome": "created", "task_id": str(data.get("task_id") or ""),
                "status_word": "submitted"}
    if status == 200:
        return {"outcome": "idempotent_replay", "task_id": str(data.get("task_id") or ""),
                "status_word": "submitted", "replay": True}
    if status == 409:
        error = str(payload.get("error") or data.get("error") or "")
        fields = payload.get("fields") if payload.get("fields") is not None else data.get("fields")
        if error == "run_active":
            holder = ""
            if isinstance(fields, list) and fields:
                holder = str(fields[0])
            return {"outcome": "run_active", "lock_holder": holder,
                    "error": error, "fields": fields,
                    "message": "Run already active%s" % (" (%s)" % holder if holder else ""),
                    "offer": ["follow", "attach"]}
        if error == "provider_key_missing":
            return {"outcome": "refused", "error": error, "fields": fields,
                    "message": "provider key missing: %s" % ", ".join(
                        str(f) for f in (fields or []))}
        if error == "research_disabled":
            return {"outcome": "refused", "error": error, "fields": fields,
                    "message": "research is disabled in config"}
        return {"outcome": "refused", "error": error or "conflict",
                "fields": fields, "message": str(payload.get("reason") or error or "conflict")}
    if status == 400:
        fields = payload.get("fields") or []
        reason = payload.get("error") or "validation_failed"
        return {"outcome": "refused", "error": str(reason), "fields": fields,
                "message": "validation failed: %s" % ", ".join(str(f) for f in fields)}
    if status == 503:
        error = str(payload.get("error") or "spawn_failed")
        return {"outcome": "refused", "error": error, "fields": payload.get("fields"),
                "message": "%s: %s" % (error, " ".join(str(x) for x in (payload.get("fields") or []))),
                "retry": False}
    if status == 0 or payload.get("disconnected"):
        return {"outcome": "disconnected", "error": str(payload.get("error") or "unreachable"),
                "message": "service unreachable: %s" % (payload.get("reason") or service_hint(payload))}
    return {"outcome": "error", "error": str(payload.get("error") or "error"),
            "fields": payload.get("fields"),
            "message": "%s %s" % (status or "", payload.get("error") or payload.get("message") or "")}


def service_hint(payload: Mapping[str, Any]) -> str:
    return str(payload.get("service") or payload.get("reason") or "")


def apply_result_view(result: Any) -> Dict[str, Any]:
    """Map ``POST /research/apply`` refusals/success verbatim."""
    payload = _dict(result)
    status = _int(payload.get("status")) or 0
    data = _dict(payload.get("data") if "data" in payload else payload.get("payload"))
    if 200 <= status < 300:
        return {"outcome": "applied", "applied": bool(data.get("applied", True)),
                "commit": data.get("commit"), "branch": data.get("branch"),
                "message": str(data.get("message") or "applied")}
    code = ""
    message = ""
    raw_error = data.get("error") if isinstance(data.get("error"), dict) else None
    if raw_error:
        code = str(raw_error.get("code") or "")
        message = str(raw_error.get("message") or "")
    if not code:
        parsed_code, parsed_message = _chain_error(
            payload.get("error") or data.get("error") or payload.get("fields"))
        if parsed_code.startswith("E_SEQ_"):
            code, message = parsed_code, parsed_message
        else:
            code = str(data.get("error") or payload.get("error") or "")
            message = parsed_message or str(payload.get("reason") or payload.get("message") or "")
    if status == 404 and code == "E_SEQ_NOTHING_TO_APPLY":
        return {"outcome": "refused", "code": "E_SEQ_NOTHING_TO_APPLY",
                "message": message or "nothing to apply", "retry": False}
    if status == 400 and code == "E_SEQ_BAD_CONFIG":
        return {"outcome": "refused", "code": "E_SEQ_BAD_CONFIG",
                "message": message or "bad chain config", "retry": False}
    if status == 0 or payload.get("disconnected"):
        return {"outcome": "disconnected", "error": str(payload.get("error") or "unreachable")}
    return {"outcome": "refused" if code else "error",
            "code": code or str(payload.get("error") or "error"),
            "message": message or str(payload.get("reason") or ""),
            "retry": False}


def status_error_view(result: Any) -> str:
    """Human line for a failed read/action; exact service error when present."""
    payload = _dict(result)
    status = _int(payload.get("status")) or 0
    if payload.get("disconnected"):
        return "disconnected (%s)" % (payload.get("error") or "unreachable")
    if status == 403:
        error = str(payload.get("error") or "forbidden")
        if error == "origin_rejected":
            return "origin_rejected: the service accepts loopback clients only"
        return "forbidden: the service rejected this request (loopback/origin policy)"
    error = str(payload.get("error") or "")
    fields = payload.get("fields")
    reason = str(payload.get("reason") or payload.get("message") or "")
    detail = str(payload.get("detail") or "")
    parts = [part for part in (error, reason, detail) if part]
    if fields:
        parts.append("fields=" + (",".join(str(x) for x in fields)
                                  if isinstance(fields, list) else str(fields)))
    return " ".join(parts) or ("HTTP %d" % status)
