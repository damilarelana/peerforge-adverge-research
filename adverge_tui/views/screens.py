"""Semantic screen builders for the six destinations.

Each builder consumes the unwrapped service payloads and returns the small
screen dictionary rendered by :mod:`adverge_tui.widgets.render`. None of the
builders invents missing values: absent counts render ``—``/``unknown``,
unavailable routes render ``unavailable`` with the route name, and a mode lane
that is not ported renders its named refusal instead of a generic dashboard.
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from adverge_tui import policy, primitives
from adverge_tui.state import model
from adverge_tui.widgets import render

DESTINATIONS = (
    ("1", "research", "Research", "ask/run"),
    ("2", "runs", "Runs", "runs+lanes"),
    ("3", "library", "Library", "reports"),
    ("4", "observatory", "Observatory", "health"),
    ("5", "settings", "Settings", "providers"),
    ("6", "guide", "Guide", "help"),
)
DESTINATION_NAMES = [row[1] for row in DESTINATIONS]
KEY_TO_DESTINATION = {row[0]: row[1] for row in DESTINATIONS}


def _dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def _text(value: Any, limit: int = 200) -> str:
    return model._text(value, limit)


def _num_text(value: Any, suffix: str = "") -> str:
    number = model._num(value)
    if number is None:
        return "not reported"
    if abs(number - int(number)) < 1e-9:
        return "%d%s" % (int(number), suffix)
    return "%.2f%s" % (number, suffix)


def _rail(active: str) -> List[Dict[str, Any]]:
    return [{"key": key, "label": label, "desc": desc,
             "active": name == active}
            for key, name, label, desc in DESTINATIONS]


def _errors(payloads: Mapping[str, Any]) -> Dict[str, Any]:
    return _dict(payloads.get("errors"))


def _source_state(payloads: Mapping[str, Any]) -> str:
    if payloads.get("paused"):
        return "paused"
    if payloads.get("disconnected"):
        return "disconnected"
    errors = _errors(payloads)
    if any(str(v) == "unreachable" for v in errors.values()):
        return "disconnected"
    sse = _dict(payloads.get("sse_state"))
    if sse.get("stale"):
        return "stale"
    if sse.get("connected"):
        return "live"
    if payloads.get("fixture"):
        return "fixture"
    if payloads.get("paused"):
        return "paused"
    return "polling"


def _provider_route(payloads: Mapping[str, Any]) -> str:
    routes = _dict(payloads.get("providers_routes"))
    mappings = _dict(routes.get("mappings"))
    providers = _dict(payloads.get("providers_status"))
    provider_rows = {str(row.get("id") or ""): row
                     for row in _list(providers.get("providers")) if isinstance(row, dict)}
    if mappings:
        harness, provider_id = next(iter(mappings.items()))
        row = provider_rows.get(str(provider_id), {})
        model_name = row.get("model")
        target = str(provider_id) + ("/" + str(model_name) if model_name else "")
        return "%s → %s" % (harness, target)
    if provider_rows:
        provider_id, row = next(iter(provider_rows.items()))
        model_name = row.get("model")
        return "%s → %s" % (provider_id, model_name or "—")
    return "unknown"


def _context(payloads: Mapping[str, Any], run_view: Mapping[str, Any],
             destination: str) -> Dict[str, str]:
    state = str(run_view.get("status_state") or "unknown")
    active_word = "active" if run_view.get("active") else (
        "none" if state != "unknown" else "unknown")
    task_id = str(run_view.get("task_id") or "—")
    if len(task_id) > 22:
        task_id = "…" + task_id[-21:]
    left = ("%s · %s  MODE %s  QUEUE %s"
            % (destination, task_id, run_view.get("mode") or "unknown",
               active_word))
    spend = run_view.get("spend_usd")
    budget = ("$%.2f" % spend) if spend is not None else "—"
    right = "provider route: %s  token/budget: %s" % (
        _provider_route(payloads), budget)
    return {"title": "◆ PeerForge Research", "left": left, "right": right}


def _inspector(payloads: Mapping[str, Any], run_view: Mapping[str, Any],
               destination: str, suggestion: Optional[Mapping[str, Any]] = None,
               extra: Optional[Sequence[str]] = None) -> List[str]:
    errors = _errors(payloads)
    lane = _dict(run_view.get("mode_lane"))
    lines = [
        "Selected facts",
        "task: %s" % (run_view.get("task_id") or "—"),
        "mode: %s (%s)" % (run_view.get("mode") or "unknown",
                           lane.get("kind") or "refusal"),
        "status: %s %s" % (run_view.get("status_badge") or "[unknown]",
                           run_view.get("status_state") or "unknown"),
        "phase: %s" % (run_view.get("phase") or "—"),
        "stage: %s" % (run_view.get("stage") or "—"),
        "round: %s" % (run_view.get("round") if run_view.get("round") is not None else "—"),
        "records: %s" % (run_view.get("records") if run_view.get("records") is not None else "—"),
        "elapsed: %s" % model.format_elapsed(run_view.get("elapsed_seconds")),
        "spend: %s" % (("$%.2f" % run_view["spend_usd"])
                       if run_view.get("spend_usd") is not None else "not reported"),
        "connection: %s" % _source_state(payloads),
        "service: %s" % (payloads.get("service") or policy.DEFAULT_SERVICE),
    ]
    if extra:
        lines.append("")
        lines.append("View details")
        lines.extend(str(row) for row in extra)
    if errors:
        lines.append("")
        lines.append("Route errors")
        for path, message in list(errors.items())[:5]:
            lines.append("%s: %s" % (path, message))
    if suggestion:
        lines.append("")
        lines.append("Next step")
        lines.append("text: %s" % suggestion.get("text"))
        lines.append("source: %s" % suggestion.get("source"))
        lines.append("state: %s" % suggestion.get("state"))
        lines.append("Tab accepts; typing replaces; Enter never auto-runs.")
    lines.extend([
        "",
        "Provenance",
        "sources: /api/v3/run-contract, /api/v3/runtime/status,",
        "         /api/v3/research/status, /api/v3/runs/status",
        "Limits",
        "read-only terminal client; service owns runs and files.",
        "no engine import, no direct task writes, no signals.",
        "loopback only; Origin header is never sent.",
        "thinking = recorded reasoning only, else activity.",
    ])
    return lines


def _activity_lines(payloads: Mapping[str, Any], width: int = 60) -> List[str]:
    raw_events = _list(payloads.get("events"))
    items = payloads.get("activity_items")
    if items is None:
        items = [model.activity_item(event) for event in raw_events]
    lines: List[str] = ["Activity / thinking trace (recorded)"]
    hidden = payloads.get("ring_hidden_marker") or ""
    if hidden:
        lines.append(str(hidden))
    if not items:
        lines.append("no recorded activity frames in this view")
        return lines
    for item in items[-6:]:
        badge = "[thinking]" if item.get("reasoning") else "[activity]"
        agent = (" @" + item["agent"]) if item.get("agent") else ""
        ts = (item.get("timestamp") or "--:--:--")
        lines.append("%s %s %s%s %s" % (ts, badge, item.get("stage") or item.get("event"),
                                        agent, item.get("message") or ""))
    return lines


def _lane_lines(run_view: Mapping[str, Any], width: int = 56) -> List[str]:
    lane = _dict(run_view.get("mode_lane"))
    kind = str(lane.get("kind") or "refusal")
    lines: List[str] = []
    if kind == "rounds":
        rounds = _dict(run_view.get("rounds"))
        lines.append("RoundDashboard")
        lines.append("round: %s   round phase: %s   lifecycle: %s"
                     % (rounds.get("round") if rounds.get("round") is not None else "—",
                        rounds.get("round_phase") or "—",
                        rounds.get("phase") or "unknown"))
        plan = _dict(run_view.get("mode_plan"))
        if all(isinstance(plan.get(key), bool)
               for key in ("critique", "revise", "verify")):
            phases = ["GENERATE"]
            if plan["critique"]:
                phases.append("CRITIQUE")
            if plan["revise"]:
                phases.append("REVISE")
            if plan["verify"]:
                phases.append("VERIFY")
            lines.append(" → ".join(phases))
        else:
            lines.append("GENERATE → CRITIQUE → REVISE → VERIFY (mode plan not reported)")
        writers = rounds.get("writers")
        critics = rounds.get("critics")
        lines.append("agents: writers=%s critics=%s"
                     % (writers if writers is not None else "—",
                        critics if critics is not None else "—"))
        lines.append("objections: %s   gate: %s"
                     % (rounds.get("objections") or "unknown",
                        rounds.get("gate") or "unknown"))
        stages = _list(run_view.get("stages"))
        if stages:
            lines.append("pipeline:")
            for row in stages:
                mark = {"complete": "[ok]", "running": "[running]",
                        "failed": "[FAIL]", "stopped": "[warn]",
                        "inactive": "[queued]", "unrecorded": "[unknown]"}.get(
                            str(row.get("status")), "[unknown]")
                lines.append("  %s %-20s %s" % (mark, row.get("label"), row.get("status")))
        else:
            lines.append("pipeline: not reported")
        units = _list(rounds.get("units"))
        if units:
            lines.append("runtime units:")
            for unit in units[:6]:
                lines.append("  %s %-12s %-10s %s"
                             % (unit.get("id"), unit.get("kind"), unit.get("state"),
                                unit.get("progress") or ""))
        else:
            lines.append("runtime units: unknown / not reported")
    elif kind == "chain":
        chain = _dict(run_view.get("chain"))
        lines.append("ChainView (swarm_sequential)")
        if chain.get("refusal_word"):
            lines.append("REFUSAL %s" % chain.get("refusal_word"))
        if chain.get("error_message"):
            lines.append("error: %s" % chain.get("error_message"))
        steps = _list(chain.get("steps"))
        if steps:
            lines.append("steps:")
            for row in steps:
                commit = (" commit=" + row["commit"]) if row.get("commit") else ""
                lift = row.get("lift")
                lift_text = (" lift=%s" % lift) if lift is not None else ""
                lines.append("  %s %-8s %-10s%s%s"
                             % (row.get("n"), row.get("agent"),
                                row.get("decision") or "unknown", commit, lift_text))
        else:
            lines.append("steps: not reported")
        lines.append("winner: %s   promoted: %s   branch: %s"
                     % (chain.get("winner") or "—", chain.get("promoted") or "—",
                        chain.get("branch") or "—"))
        lines.append("sequence: %s   spawned: %s   skipped: %s"
                     % (", ".join(str(x) for x in _list(chain.get("sequence"))) or "—",
                        chain.get("spawned_count") if chain.get("spawned_count") is not None else "—",
                        chain.get("skipped_count") if chain.get("skipped_count") is not None else "—"))
        failed = _dict(chain.get("failed_step"))
        if failed:
            lines.append("failed step: %s (%s)" % (failed.get("n"), failed.get("agent")))
        lines.append("[a] apply winner (confirmation: apply)")
    elif kind == "tree":
        tree = _dict(run_view.get("task_tree"))
        progress = _dict(tree.get("progress"))
        lines.append("TaskTreeView (%s)" % (run_view.get("mode") or lane.get("mode") or "swarm_tasktree"))
        if not tree:
            lines.append("task tree: not reported for this run")
        else:
            helpers = _list(run_view.get("helpers")) or _list(tree.get("helpers"))
            lines.append("root: %s   lead: %s   helpers: %s"
                         % (tree.get("root") or "—",
                            tree.get("lead") or run_view.get("lead") or "—",
                            ", ".join(str(x) for x in helpers) or "—"))
            lines.append("landed: %s/%s   ready: %s   max depth: %s"
                         % (progress.get("landed", "—"), progress.get("total", "—"),
                            progress.get("ready", "—"), progress.get("max_depth", "—")))
            if tree.get("source") == "coordination":
                lines.append("source: coordination summary (task_tree absent)")
        if run_view.get("final_output"):
            lines.append("final output: %s" % run_view.get("final_output"))
    elif kind == "phased":
        phased = _dict(run_view.get("phased"))
        lines.append("PhaseTimeline (swarm_phased)")
        for phase in _list(phased.get("phases")):
            lines.append("  %-20s %-10s %s"
                         % (phase.get("label") or phase.get("id"),
                            phase.get("status") or "unknown",
                            phase.get("detail") or ""))
        verdict = phased.get("verdict")
        if verdict is not None:
            lines.append("verdict: %s   reason: %s"
                         % (verdict, _text(phased.get("reason"), 80) or "—"))
        lines.append("attempts: %s   max retries: %s"
                     % (phased.get("attempts") if phased.get("attempts") is not None else "—",
                        phased.get("max_retries") if phased.get("max_retries") is not None else "—"))
        if phased.get("final_output"):
            lines.append("final output: %s" % phased.get("final_output"))
    else:
        lines.append("Mode refusal: %s" % (lane.get("refusal_code") or "UNKNOWN_MODE"))
        lines.append(lane.get("reason") or "mode is not supported")
        supported = _list(lane.get("supported")) or _list(run_view.get("mode_supported"))
        lines.append("supported modes: %s"
                     % (", ".join(str(x) for x in supported) or "unknown"))
        lines.append("No generic rounds view is shown for an unsupported mode.")
    return lines


def _run_list_lines(run_view: Mapping[str, Any], selected: int = 0) -> List[str]:
    rows = _list(run_view.get("recent"))
    unreadable = _list(run_view.get("unreadable"))
    lines: List[str] = ["Recent runs (bounded %d)" % (run_view.get("recent_limit") or 50)]
    if run_view.get("runs_unavailable"):
        lines.append("runs unavailable: %s" % run_view.get("runs_unavailable"))
        return lines
    if not rows and not unreadable:
        lines.append("no recorded runs")
    for index, row in enumerate(rows):
        marker = "▸" if index == selected else " "
        state = model.status_badge(str(row.get("status") or "unknown"))
        mode = row.get("mode") or "unknown"
        extra = ""
        if row.get("steps"):
            extra = " steps=%d" % len(_list(row.get("steps")))
        elif row.get("rounds") is not None:
            extra = " rounds=%s" % row.get("rounds")
        lines.append("%s %s %-12s %-20s %s%s"
                     % (marker, state, row.get("task_id"), mode,
                        row.get("status") or "unknown", extra))
    for row in unreadable:
        lines.append("  [unreadable] %s: %s"
                     % (row.get("task_id"), row.get("reason") or "unreadable"))
    return lines


def _common_bottom(payloads: Mapping[str, Any], run_view: Mapping[str, Any]) -> List[str]:
    return ["  ".join(model.build_bottom_strip(payloads, run_view))]


# ── destination screens ────────────────────────────────────────────────────


def research_screen(payloads: Mapping[str, Any], run_view: Mapping[str, Any],
                    suggestion: Optional[Mapping[str, Any]] = None,
                    draft: str = "", selected_mode: str = "",
                    plan: Optional[Mapping[str, Any]] = None,
                    message: str = "", pause_state: bool = False) -> Dict[str, Any]:
    payload = dict(payloads)
    if pause_state:
        payload["paused"] = True
    errors = _errors(payloads)
    focus: List[str] = ["Ask / run composer"]
    question_display = draft if draft else "type one research question…"
    focus.append("question: %s" % _text(question_display, 300))
    focus.append("mode: %s   [m] cycles supported modes   [Enter] preview plan"
                 % (selected_mode or run_view.get("mode") or "swarm_convergence"))
    if suggestion and not draft.strip():
        focus.append("next: [Tab] %s   (source: %s, state: %s)"
                     % (suggestion.get("text"), suggestion.get("source"),
                        suggestion.get("state")))
    elif draft.strip():
        focus.append("next: — (typing replaces the suggestion)")
    else:
        focus.append("next: —")
    focus.append("[s] steer  [x] stop  [c] run mode  ·  plan preview never starts a run")
    if message:
        focus.append("")
        focus.append("message: %s" % message)
    if plan:
        summary = model.plan_summary(plan)
        focus.append("")
        focus.append("Plan preview (no task created)")
        focus.append("question: %s" % _text(summary.get("question"), 200))
        focus.append("category: %s   version: %s   approved: %s"
                     % (summary.get("category") or "—",
                        summary.get("version") if summary.get("version") is not None else "—",
                        "yes" if summary.get("approved") else "no"))
        for item in summary.get("questions")[:3]:
            if isinstance(item, dict):
                focus.append("question: %s" % _text(item.get("question") or item.get("id"), 120))
            else:
                focus.append("question: %s" % _text(item, 120))
        facts = _dict(summary.get("facts"))
        for key in sorted(facts)[:5]:
            focus.append("fact %s: %s" % (key, _text(facts[key], 80)))
    focus.append("")
    if run_view.get("task_id"):
        focus.append("Current run: %s %s  mode=%s"
                     % (run_view.get("status_badge") or "[unknown]",
                        run_view.get("status_state"),
                        run_view.get("mode") or "unknown"))
        if run_view.get("question"):
            focus.append("run question: %s" % run_view.get("question"))
    focus.extend(_lane_lines(run_view))
    if errors.get("/api/v3/research/status") or errors.get("research"):
        focus.append("")
        focus.append("service error for /api/v3/research/status: %s"
                     % (errors.get("/api/v3/research/status") or errors.get("research")))
    focus.append("")
    focus.extend(_activity_lines(payloads))
    inspector = _inspector(payloads, run_view, "research", suggestion,
                           extra=["composer: draft preserved on refusal",
                                  "plan: POST /api/v3/research/plan (preview only)",
                                  "launch: POST /api/v3/research/ask (approval word: run)"])
    return {
        "destination": "research",
        "context": _context(payloads, run_view, "research"),
        "rail": _rail("research"),
        "focus_title": "Research — ask / run",
        "focus_lines": focus,
        "inspector_title": "Inspector",
        "inspector_lines": inspector,
        "bottom_lines": _common_bottom(payloads, run_view),
    }


def runs_screen(payloads: Mapping[str, Any], run_view: Mapping[str, Any],
                selected: int = 0,
                suggestion: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    focus = _run_list_lines(run_view, selected)
    focus.append("")
    focus.extend(_lane_lines(run_view))
    focus.append("")
    focus.append("keys: [o] report  [v] evidence  [l] logs  [F] final output  "
                 "[s] steer  [x] stop  [c] run mode  [a] apply")
    focus.extend(_activity_lines(payloads))
    inspector = _inspector(payloads, run_view, "runs", suggestion,
                           extra=["report: POST /api/v3/research/report",
                                  "evidence: POST /api/v3/research/tree",
                                  "final-output metadata: POST /api/v3/research/final-output",
                                  "open viewer: web/native console for HTML/PDF/3D"])
    return {
        "destination": "runs",
        "context": _context(payloads, run_view, "runs"),
        "rail": _rail("runs"),
        "focus_title": "Runs — mode-aware lane",
        "focus_lines": focus,
        "inspector_title": "Inspector",
        "inspector_lines": inspector,
        "bottom_lines": _common_bottom(payloads, run_view),
    }


def library_screen(payloads: Mapping[str, Any], run_view: Mapping[str, Any],
                   suggestion: Optional[Mapping[str, Any]] = None,
                   selected: int = 0) -> Dict[str, Any]:
    errors = _errors(payloads)
    focus: List[str] = ["Saved reports"]
    reports = _dict(payloads.get("library_reports"))
    report_rows = _list(reports.get("reports"))
    if errors.get("/api/v3/research/reports") or errors.get("library_reports"):
        focus.append("reports unavailable: %s"
                     % (errors.get("/api/v3/research/reports")
                        or errors.get("library_reports")))
    elif not report_rows:
        focus.append("no saved reports")
    for index, row in enumerate(report_rows[:10]):
        marker = "▸" if index == selected else " "
        focus.append("%s %s  %s  (%s bytes)"
                     % (marker, row.get("task_id"), row.get("title") or "untitled",
                        row.get("bytes") if row.get("bytes") is not None else "—"))
    focus.append("")
    focus.append("Recorded assets")
    assets_payload = _dict(payloads.get("library_assets"))
    assets = _list(assets_payload.get("assets"))
    if errors.get("/api/v3/research/assets") or errors.get("library_assets"):
        focus.append("assets unavailable: %s"
                     % (errors.get("/api/v3/research/assets") or errors.get("library_assets")))
    elif not assets:
        focus.append("no recorded assets")
    for row in assets[:8]:
        focus.append("  %s  %s %s  %s bytes  synthetic=%s"
                     % (row.get("id"), row.get("filename"), row.get("mime"),
                        row.get("bytes") if row.get("bytes") is not None else "—",
                        "yes" if row.get("synthetic") else "no"))
    focus.append("")
    focus.append("Paper-guided exploration (unverified proposals)")
    cards_payload = _dict(payloads.get("library_cards"))
    guidance = _dict(_dict(payloads.get("report")).get("report")).get("paper_guidance")
    if isinstance(guidance, dict):
        for row in _list(guidance.get("proposals"))[:4]:
            focus.append("  %s  %s  verified=%s"
                         % (row.get("id"), row.get("label"),
                            "yes" if row.get("verified") else "no"))
    else:
        focus.append("  not present in report payload")
    for row in _list(cards_payload.get("cards"))[:4]:
        focus.append("  card %s: %s" % (row.get("claim_id"), _text(row.get("text"), 100)))
    focus.append("")
    focus.append("Curated shelf / sources")
    refs = _dict(payloads.get("references_list"))
    if errors.get("/api/v3/references/list") or errors.get("references"):
        focus.append("sources unavailable: %s"
                     % (errors.get("/api/v3/references/list") or errors.get("references")))
    elif not _list(refs.get("items")):
        focus.append("no curated sources")
    for row in _list(refs.get("items"))[:8]:
        focus.append("  %s [%s] %s" % (row.get("id"), row.get("kind"),
                                       row.get("title") or row.get("url") or "untitled"))
    focus.append("palette (:): reference_remove (confirmation word: remove)")
    inspector = _inspector(payloads, run_view, "library", suggestion,
                           extra=["reports: POST /api/v3/research/reports",
                                  "assets: POST /api/v3/research/assets",
                                  "cards: POST /api/v3/research/cards",
                                  "sources: GET /api/v3/references/list",
                                  "destructive shelf actions require typed confirmation"])
    return {
        "destination": "library",
        "context": _context(payloads, run_view, "library"),
        "rail": _rail("library"),
        "focus_title": "Library — reports, assets, shelf",
        "focus_lines": focus,
        "inspector_title": "Inspector",
        "inspector_lines": inspector,
        "bottom_lines": _common_bottom(payloads, run_view),
    }


def observatory_screen(payloads: Mapping[str, Any], run_view: Mapping[str, Any],
                       suggestion: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    errors = _errors(payloads)
    focus: List[str] = ["Observatory (read-only)"]

    def section(label: str, key: str, path: str, rows: Sequence[str]) -> None:
        focus.append("")
        focus.append(label)
        if errors.get(path) or errors.get(key):
            focus.append("  unavailable: %s" % (errors.get(path) or errors.get(key)))
        elif rows:
            focus.extend("  " + row for row in rows)
        else:
            focus.append("  not reported")

    obs = _dict(payloads.get("observability"))
    section("Service metrics", "observability", "/api/v3/observability/status", [
        "latency p50: %s" % _num_text(obs.get("latency_p50_ms"), " ms"),
        "latency p99: %s" % _num_text(obs.get("latency_p99_ms"), " ms"),
        "error rate: %s" % _num_text(obs.get("error_rate")),
        "throughput: %s" % _num_text(obs.get("throughput_per_s"), "/s"),
        "samples: %s" % (obs.get("samples") if obs.get("samples") is not None else "not reported"),
    ])
    budget = _dict(payloads.get("part311_budget"))
    snapshot = _dict(budget.get("budget"))
    budget_rows = []
    for kind in sorted(snapshot):
        row = _dict(snapshot.get(kind))
        budget_rows.append("%s: used=%s limit=%s pct=%s"
                           % (kind, _num_text(row.get("used")),
                              _num_text(row.get("limit")),
                              _num_text(row.get("pct"))))
    if budget:
        budget_rows.append("over budget: %s" % (budget.get("over_budget") or "no"))
    section("Budget envelope", "part311_budget", "/api/v3/part311/budget", budget_rows)
    integrity = _dict(payloads.get("integrity"))
    section("Integrity", "integrity", "/api/v3/integrity/status", [
        "%s: %s" % (key, integrity.get(key) if integrity.get(key) is not None else "not reported")
        for key in ("status", "prohibited", "violations", "chain", "pool")
    ])
    architecture = _dict(payloads.get("architecture"))
    section("Architecture", "architecture", "/api/v3/architecture/status", [
        "cycles: %s" % (architecture.get("cycles") if architecture.get("cycles") is not None else "not reported"),
        "violations: %s" % (architecture.get("violations") if architecture.get("violations") is not None else "not reported"),
        "layers: %s" % (architecture.get("layers") if architecture.get("layers") is not None else "not reported"),
    ])
    calibration = _dict(payloads.get("calibration"))
    section("Calibration", "calibration", "/api/v3/calibration/report", [
        "%s: %s" % (key, calibration.get(key) if calibration.get(key) is not None else "not reported")
        for key in ("stale_count", "noise_count", "informative_count")
    ])
    lessons = _dict(payloads.get("lessons"))
    section("Lessons", "lessons", "/api/v3/lessons/stats", [
        "ledger entries: %s" % (lessons.get("ledger_size")
                                if lessons.get("ledger_size") is not None else "not reported")
    ])
    vitals = _dict(payloads.get("vitals"))
    section("Vitals", "vitals", "/api/v3/vitals", [
        "cells: %s" % (len(_list(vitals.get("cells"))) if vitals.get("cells") is not None else "not reported"),
        "phase: %s" % (vitals.get("phase") or "not reported"),
    ])
    trace = _dict(payloads.get("trace_timeline"))
    section("Trace timeline", "trace_timeline", "/api/v3/trace/timeline", [
        "buckets: %s" % (len(_list(trace.get("buckets"))) if trace.get("buckets") is not None else "not reported"),
        "total: %s" % (trace.get("total") if trace.get("total") is not None else "not reported"),
    ])
    inspector = _inspector(payloads, run_view, "observatory", suggestion,
                           extra=["read-only: no writes in v1",
                                  "sources: observability, part311, integrity,",
                                  "         architecture, calibration, lessons,",
                                  "         vitals, trace/timeline"])
    return {
        "destination": "observatory",
        "context": _context(payloads, run_view, "observatory"),
        "rail": _rail("observatory"),
        "focus_title": "Observatory — measured health",
        "focus_lines": focus,
        "inspector_title": "Inspector",
        "inspector_lines": inspector,
        "bottom_lines": _common_bottom(payloads, run_view),
    }


def settings_screen(payloads: Mapping[str, Any], run_view: Mapping[str, Any],
                    suggestion: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    errors = _errors(payloads)
    focus: List[str] = ["Settings (read-only config; provider writes confirmed)"]
    config = _dict(payloads.get("settings_config"))
    values = _dict(config.get("values"))
    context_field = values.get("context_field")
    focus.append("config: %s  editable=%s"
                 % (config.get("path") or "—",
                    "yes" if config.get("editable") else "no"))
    if isinstance(context_field, dict):
        focus.append("context_field: configured  enabled=%s max_wells=%s recall_k=%s"
                     % (context_field.get("enabled"), context_field.get("max_wells"),
                        context_field.get("recall_k")))
        focus.append("  per-run orbital memory state: unknown (engine-owned)")
    else:
        focus.append("context_field: unknown (not in config payload)")
    if config.get("reason"):
        focus.append("note: %s" % _text(config.get("reason"), 140))
    workspace = _dict(payloads.get("settings_workspace"))
    focus.append("")
    focus.append("Workspace")
    if errors.get("/api/v3/settings/workspace") or errors.get("settings_workspace"):
        focus.append("  unavailable: %s" % (errors.get("/api/v3/settings/workspace")
                                            or errors.get("settings_workspace")))
    else:
        focus.append("  mode: %s   badge: %s" % (workspace.get("mode") or "unknown",
                                                 workspace.get("badge") or "—"))
        focus.append("  active path: %s" % (workspace.get("active_path") or "—"))
        if workspace.get("error"):
            focus.append("  error: %s" % workspace.get("error"))
    focus.append("")
    focus.append("Provider records")
    providers = _dict(payloads.get("providers_status"))
    if errors.get("/api/v3/providers/status") or errors.get("providers_status"):
        focus.append("  unavailable: %s" % (errors.get("/api/v3/providers/status")
                                            or errors.get("providers_status")))
    elif not _list(providers.get("providers")):
        focus.append("  no provider records")
    for row in _list(providers.get("providers"))[:10]:
        focus.append("  %-10s key=%-8s model=%s models=%d bound=%s source=%s"
                     % (row.get("id"), row.get("key_state") or "unknown",
                        row.get("model") or "—", len(_list(row.get("models"))),
                        "yes" if row.get("bound") else "no",
                        row.get("record_source") or "unknown"))
    focus.append("")
    focus.append("Harness / mode mappings")
    routes = _dict(payloads.get("providers_routes"))
    mappings = _dict(routes.get("mappings"))
    if mappings:
        for harness, provider_id in sorted(mappings.items()):
            focus.append("  %s → %s" % (harness, provider_id))
    else:
        focus.append("  no mappings reported")
    modes = _dict(payloads.get("modes"))
    supported = []
    for row in _list(modes.get("modes")):
        if isinstance(row, dict) and row.get("ported", True):
            supported.append(str(row.get("id")))
    focus.append("supported modes: %s" % (", ".join(supported) or "unknown"))
    focus.append("")
    focus.append("Writes (all confirmed): [K] key (hidden) [A] add [d] remove "
                 "[P] promote [V] revert [S] route save [D] route remove "
                 "[w] use-user [O] workspace open")
    discover = _dict(payloads.get("providers_discover"))
    if discover:
        focus.append("Local engines (GET /api/v3/providers/discover):")
        rows = _list(discover.get("engines")) or _list(discover.get("providers"))
        if rows:
            for row in rows[:5]:
                if isinstance(row, dict):
                    focus.append("  %s  available=%s"
                                 % (row.get("id") or row.get("name"),
                                    row.get("available")))
        else:
            focus.append("  %s" % (_text(discover.get("reason"), 120)
                                   or "no engines reported"))
    connections = _dict(payloads.get("connections"))
    if connections.get("harness_error"):
        focus.append("connections: %s" % connections.get("harness_error"))
    inspector = _inspector(payloads, run_view, "settings", suggestion,
                           extra=["key entry: hidden/write-only; never echoed or logged",
                                  "provider writes: POST /api/v3/providers/records*",
                                  "route writes: POST /api/v3/providers/routes/{save,remove}",
                                  "workspace: POST /api/v3/settings/workspace/{open,use-user}"])
    return {
        "destination": "settings",
        "context": _context(payloads, run_view, "settings"),
        "rail": _rail("settings"),
        "focus_title": "Settings — providers, mappings, workspace",
        "focus_lines": focus,
        "inspector_title": "Inspector",
        "inspector_lines": inspector,
        "bottom_lines": _common_bottom(payloads, run_view),
    }


def guide_screen(payloads: Mapping[str, Any], run_view: Mapping[str, Any],
                 suggestion: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    focus = [
        "PeerForge Research TUI — guide",
        "",
        "Destinations  1 Research · 2 Runs · 3 Library · 4 Observatory · 5 Settings · 6 Guide",
        "Navigation    j/k or arrows move · g/G top/bottom · r refresh · Space pause/resume",
        "              / filter · i inspector detail · ? help · : command palette · q quit",
        "              Esc closes overlay/detail; at base view exits (never stops a run)",
        "Composer      type question · Enter previews plan (POST research/plan, no task)",
        "              m cycles mode · Tab accepts next-step suggestion (never auto-submits)",
        "              approval word 'run' launches POST research/ask (202 new, 200 replay)",
        "Run control   s steer (queued until applied_round) · x stop (word: stop)",
        "              c run mode (live/background/auto_kill) · a apply chain winner (word: apply)",
        "Inspection    o report · v evidence tree · l logs · F final output metadata",
        "              palette (:): export, final save, LaTeX source, advisory reviews",
        "Library       reports, recorded assets, paper-guided proposals, curated sources",
        "Settings      provider records/routes/workspace/context_field; [K] hidden key input",
        "Observatory   metrics, budget, integrity, architecture, calibration, lessons, traces",
        "Thinking      labelled 'thinking' only when recorded reasoning exists; else 'activity'",
        "Mode lanes    RoundDashboard · ChainView · PhaseTimeline; unsupported modes refuse",
        "              with MODE_NOT_PORTED / UNKNOWN_MODE and the supported mode list",
        "Report formats md, pdf, json, claims, tex, tex_pdf (compile blockers shown verbatim)",
        "Viewer        rich HTML/PDF/3D outputs open in the web/native console; terminal",
        "              shows artifact paths, compiler status and blockers only",
        "Connection    SSE /api/v3/events + polling fallback (2 s active / 10 s idle)",
        "              reconnect backoff capped 30 s; stale after 45 s heartbeat silence;",
        "              after reconnect contract/runtime/research status fill the gap",
        "Composer keys readline-style C-a/C-e/C-w/C-k/C-u/C-y/C-z, Alt-b/Alt-f words,",
        "              Alt-Enter multiline, paste collapse/expand, Up/Down history,",
        "              @ completion for modes/providers/runs; slash commands via : then /",
        "Permissions   read_only / confirm / auto_safe (Ctrl-P cycles, visible in inspector);",
        "              numbered approvals 1-5, Tab preview (redacted), deny with reason,",
        "              destructive actions (stop/apply/remove) cannot be always-allowed",
        "Session       Ctrl-O transcript/detail; /context context+compaction panel;",
        "              /session status|resume|fork|rewind|clear; /copy OSC52 clipboard;",
        "              z (or --fullscreen) focus-only layout; --attention opt-in cues",
        "Limits        stdlib-only client; loopback only; no engine import; no signals;",
        "              no direct task-file writes; explicit confirmation for every write;",
        "              event ring 10,000 (overflow visible); transcript ring 2,000 lines;",
        "              terminal minimum 80×24 (interactive exits 1 below minimum)",
        "Security      provider keys use hidden write-only input and are redacted from logs;",
        "              no Origin header; cross-origin/loopback refusals shown by name",
        "User guide    /docs/user-guide/index.html (web/native console)",
        "Allowlist     %d reviewed route(s) in this client" % len(policy.ALLOWED_ROUTES),
    ]
    inspector = _inspector(payloads, run_view, "guide", suggestion,
                           extra=["help overlay: ?",
                                  "command palette: :"])
    return {
        "destination": "guide",
        "context": _context(payloads, run_view, "guide"),
        "rail": _rail("guide"),
        "focus_title": "Guide — shortcuts and limits",
        "focus_lines": focus,
        "inspector_title": "Inspector",
        "inspector_lines": inspector,
        "bottom_lines": _common_bottom(payloads, run_view),
    }


def build_screen(destination: str, payloads: Mapping[str, Any],
                 run_view: Mapping[str, Any], **kwargs: Any) -> Dict[str, Any]:
    suggestion = kwargs.get("suggestion")
    if destination == "research":
        return research_screen(
            payloads, run_view, suggestion=suggestion,
            draft=kwargs.get("draft", ""),
            selected_mode=kwargs.get("selected_mode", ""),
            plan=kwargs.get("plan"), message=kwargs.get("message", ""),
            pause_state=bool(kwargs.get("pause_state")))
    if destination == "runs":
        return runs_screen(payloads, run_view, suggestion=suggestion,
                           selected=int(kwargs.get("selected", 0) or 0))
    if destination == "library":
        return library_screen(payloads, run_view, suggestion=suggestion,
                              selected=int(kwargs.get("selected", 0) or 0))
    if destination == "observatory":
        return observatory_screen(payloads, run_view, suggestion=suggestion)
    if destination == "settings":
        return settings_screen(payloads, run_view, suggestion=suggestion)
    if destination == "guide":
        return guide_screen(payloads, run_view, suggestion=suggestion)
    return research_screen(payloads, run_view, suggestion=suggestion,
                           draft=kwargs.get("draft", ""),
                           selected_mode=kwargs.get("selected_mode", ""),
                           plan=kwargs.get("plan"), message=kwargs.get("message", ""))


# ── overlays ───────────────────────────────────────────────────────────────


def help_overlay() -> Dict[str, Any]:
    return {
        "title": "Help / commands",
        "lines": [
            "Prompt-first: type in the bottom prompt · Enter preview/submit · Alt+Enter newline · Tab accepts suggestion",
            "Commands: /runs /library /observatory /settings /guide · : palette · ? help · i details · Esc cancel/close",
            "j/k arrows move · g/G top/bottom · / filter · r refresh · Space pause/resume",
            "f follow stream · i details · ? help · : palette · Ctrl-C quit (run continues)",
            "s steer · x stop · c run mode · a apply chain winner · o report · v evidence",
            "l logs · F final output metadata · m cycle run mode in composer",
            "Ctrl-O transcript/detail · Ctrl-P cycle permission mode · z fullscreen focus",
            "slash commands: : then / (/context /session /permissions /copy /fullscreen /help)",
            "Composer: readline keys (C-a/C-e/C-w/C-k/C-u/C-y/C-z), Alt-b/f words,",
            "          Alt-Enter newline, paste collapse/expand, Up/Down history, @ completion",
            "Approvals: 1 allow once · 2 session · 3 always (not destructive) · 4 deny ·",
            "           5 deny with reason · Tab toggles redacted preview",
            "Write confirmations: typed words (run, stop, apply, remove) or yes/no.",
            "Ctrl-C exits cleanly; no signal is sent to the service or the run.",
        ],
    }


def palette_overlay() -> Dict[str, Any]:
    return {
        "title": "Command palette",
        "lines": [
            "Prompt-first views: /runs /library /observatory /settings /guide · legacy keys 1-6 remain shortcuts",
            ":report  open report preview       :evidence  inspect evidence tree",
            ":logs    read bounded run log      :final     final-output metadata",
            ":plan    preview plan for draft    :run       confirm & launch draft",
            ":steer   open steering composer    :stop      confirm stop request",
            ":mode    change run mode           :apply     apply sequential winner",
            ":context  context / compaction     :transcript transcript/detail (Ctrl-O)",
            ":permissions cycle permissions     :copy      copy transcript (OSC52)",
            ":session status|resume|fork|rewind|clear · :fullscreen · :refresh · :help",
            "Press / for slash-command entry; Enter executes; Esc closes.",
        ],
    }


def report_overlay(payloads: Mapping[str, Any], width: int = 72) -> Dict[str, Any]:
    report_payload = _dict(payloads.get("report"))
    report = _dict(report_payload.get("report")) if report_payload else {}
    error = _dict(payloads.get("errors")).get("/api/v3/research/report")
    if error or not report:
        lines = ["Report unavailable: %s" % (error or "no report payload returned")]
    else:
        lines = [
            "task: %s   phase: %s" % (report_payload.get("task_id") or "—",
                                      report.get("phase") or "—"),
            "counts: %s" % (report.get("counts") or "not reported"),
            "",
        ]
        lines.extend(render.wrap_markdown(report.get("markdown") or "",
                                          max(20, width - 6), max_lines=18))
        blockers = _list(_dict(report.get("paper_grounding")).get("blockers"))
        if blockers:
            lines.append("blockers: " + ", ".join(str(b) for b in blockers))
    return {"title": "Report", "lines": lines}


def evidence_overlay(payloads: Mapping[str, Any], width: int = 72) -> Dict[str, Any]:
    tree = _dict(payloads.get("evidence_tree"))
    error = _dict(payloads.get("errors")).get("/api/v3/research/tree")
    if error:
        lines = ["Evidence tree unavailable: %s" % error]
    elif not _list(tree.get("nodes")):
        lines = ["No evidence nodes returned."]
    else:
        lines = ["task: %s" % (tree.get("task_id") or "—"), "nodes:"]
        for node in _list(tree.get("nodes"))[:14]:
            lines.append("  %-8s %-10s %s"
                         % (node.get("id"), node.get("kind") or "node",
                            _text(node.get("label"), width - 24)))
    return {"title": "Evidence tree", "lines": lines}


def logs_overlay(payloads: Mapping[str, Any], width: int = 72) -> Dict[str, Any]:
    logs = _dict(payloads.get("logs"))
    error = _dict(payloads.get("errors")).get("/api/v3/research/logs")
    if error:
        lines = ["Logs unavailable: %s" % error]
    else:
        lines = [str(line)[: max(20, width - 4)]
                 for line in _list(logs.get("lines"))[-16:]]
        if logs.get("ring_hidden_marker"):
            lines.append(str(logs.get("ring_hidden_marker")))
        if logs.get("truncated"):
            lines.append("(truncated by route tail limit)")
        if not lines:
            lines = ["No log lines returned."]
    return {"title": "Run logs (bounded)", "lines": lines}


def final_output_overlay(payloads: Mapping[str, Any]) -> Dict[str, Any]:
    payload = _dict(payloads.get("final_output"))
    error = _dict(payloads.get("errors")).get("/api/v3/research/final-output")
    if error:
        lines = ["Final output unavailable: %s" % error]
    else:
        lines = [
            "kind: %s   phase: %s" % (payload.get("kind") or "—",
                                      payload.get("phase") or "—"),
            "question: %s" % _text(payload.get("question"), 100),
            "source route: %s" % (payload.get("source_route") or "—"),
            "paper grounding: %s" % (_dict(payload.get("paper_grounding")).get("status")
                                     or "not reported"),
            "open viewer hint: web/native console renders HTML/PDF/3D; terminal shows metadata only.",
            "",
            "artifacts:",
        ]
        rows = _list(payload.get("artifacts"))
        if not rows:
            lines.append("  none reported")
        for row in rows[:10]:
            lines.append("  %s  status=%s  path=%s"
                         % (row.get("id") or "artifact", row.get("status") or "unknown",
                            row.get("path") or "—"))
        blockers = _list(_dict(payload.get("paper_grounding")).get("blockers"))
        if blockers:
            lines.append("blockers: " + ", ".join(str(b) for b in blockers))
        lines.append("")
        lines.append("No terminal rendering of rich HTML/PDF/3D output.")
    return {"title": "Final output metadata", "lines": lines}


def confirm_overlay(title: str, lines: Sequence[str], rule: str,
                    typed: str = "", input_kind: str = "confirm") -> Dict[str, Any]:
    """Confirmation modal. ``input_kind`` is confirm | word | secret."""
    body = list(lines)
    if rule.startswith("word:"):
        body.append("")
        body.append("Type '%s' and press Enter to confirm; Esc cancels."
                    % rule.split(":", 1)[1])
        body.append("token: %s" % (typed if input_kind != "secret" else
                                   ("•" * len(typed) if typed else "")))
    elif rule == "confirm":
        body.append("")
        body.append("Press y then Enter (or 'yes') to confirm; Esc cancels.")
        body.append("input: %s" % typed)
    else:
        body.append("")
        body.append("Press Enter to confirm; Esc cancels.")
    return {"title": title, "lines": body, "rule": rule,
            "typed": typed, "input_kind": input_kind}


def input_overlay(title: str, prompt: str, value: str = "",
                  secret: bool = False, hint: str = "") -> Dict[str, Any]:
    shown = ("•" * len(value)) if secret and value else value
    lines = [prompt]
    if hint:
        lines.append(hint)
    lines.append("")
    lines.append("> %s" % shown)
    if secret:
        lines.append("(hidden write-only input; never echoed or stored in scrollback)")
    lines.append("Enter submits; Esc cancels.")
    return {"title": title, "lines": lines, "secret": bool(secret),
            "value": value, "prompt": prompt, "hint": hint}


def plan_overlay(plan_payload: Any, width: int = 72) -> Dict[str, Any]:
    summary = model.plan_summary(plan_payload)
    lines = [
        "Question: %s" % _text(summary.get("question"), width - 4),
        "Category: %s   Version: %s   Approved: %s"
        % (summary.get("category") or "—",
           summary.get("version") if summary.get("version") is not None else "—",
           "yes" if summary.get("approved") else "no"),
        "",
        "Plan preview only: no task or run was created.",
        "Defaults used: %s" % ("yes" if summary.get("raw", {}).get("defaults_used") else "no"),
    ]
    questions = summary.get("questions")
    if questions:
        lines.append("Plan questions:")
        for item in questions[:6]:
            if isinstance(item, dict):
                lines.append("  - %s" % _text(item.get("question") or item.get("id"), 90))
            else:
                lines.append("  - %s" % _text(item, 90))
    facts = summary.get("facts")
    if facts:
        lines.append("Facts:")
        for key in sorted(facts)[:8]:
            lines.append("  %s: %s" % (key, _text(facts[key], 90)))
    lines.append("")
    lines.append("Enter opens approval (typed word: run); Esc keeps draft.")
    return {"title": "Plan preview", "lines": lines, "plan": summary.get("raw")}


def _context_usage(payloads: Mapping[str, Any]) -> Tuple[Optional[int], Optional[int], str]:
    """Read measured context token usage if a payload actually reports it."""
    def as_int(value: Any) -> Optional[int]:
        number = model._num(value)
        return None if number is None else max(0, int(number))

    research = _dict(payloads.get("research"))
    budget = _dict(payloads.get("part311_budget"))
    observability = _dict(payloads.get("observability"))
    for label, block in (("research/status", research),
                         ("part311/budget", budget),
                         ("observability/status", observability)):
        for key in ("context", "context_window", "context_usage"):
            value = block.get(key)
            if isinstance(value, dict):
                used = None
                limit = None
                for name in ("used", "context_used", "tokens_used",
                             "total_input_tokens", "input_tokens", "tokens"):
                    if value.get(name) is not None:
                        used = as_int(value.get(name))
                        break
                for name in ("limit", "context_window", "context_window_size",
                             "max_tokens", "capacity"):
                    if value.get(name) is not None:
                        limit = as_int(value.get(name))
                        break
                if used is not None and limit:
                    return used, limit, label
        flat_used = None
        flat_limit = None
        for name in ("context_tokens_used", "context_tokens"):
            if block.get(name) is not None:
                flat_used = as_int(block.get(name))
                break
        for name in ("context_tokens_limit", "context_window"):
            if block.get(name) is not None:
                flat_limit = as_int(block.get(name))
                break
        if flat_used is not None and flat_limit:
            return flat_used, flat_limit, label
    return None, None, "unknown"


def context_overlay(payloads: Mapping[str, Any], *,
                    transcript_lines: Sequence[str] = (),
                    transcript_hidden: int = 0,
                    activity_hidden: int = 0,
                    width: int = 72) -> Dict[str, Any]:
    """Context / compaction panel over existing config and status payloads.

    Uses unknown rather than zero when the service does not report token usage;
    integrates the ``context_field`` config block (SGF-inspired); applies
    head-and-tail trimming to the local transcript preview so newest entries
    stay visible; and reports both ring overflow and compaction notices.
    """
    used, limit, source = _context_usage(payloads)
    activity_hidden = max(
        int(activity_hidden or 0),
        int(_dict(payloads).get("activity_hidden")
            or _dict(payloads).get("ring_hidden") or 0))
    summary = primitives.context_summary(used, limit)
    lines: List[str] = ["Context / compaction (TUI panel; service task records remain source of truth)"]
    if summary["state"] == "unknown":
        lines.append("context usage: unknown (no measured used/limit tokens in payload; never shown as 0)")
    else:
        lines.append("context usage: %s/%s (%s%%) state=%s source=%s"
                     % (summary.get("used"), summary.get("limit"),
                        summary.get("percent"), summary.get("state"), source))
    if summary.get("threshold") is not None:
        lines.append("compaction threshold: %s tokens (state=%s, remaining=%s)"
                     % (summary.get("threshold"), summary.get("state"),
                        summary.get("remaining")))
    lines.append("")
    lines.append("context grid:")
    grid_w = max(16, min(40, int(width) - 8))
    for row in primitives.context_grid(used, limit, width=grid_w, height=4):
        lines.append("  " + row)
    lines.append("")
    lines.append("compaction: " + primitives.compaction_notice(
        used, limit, trimmed_chars=0, summary_written=True))

    config = _dict(_dict(payloads.get("settings_config")).get("values"))
    context_field = config.get("context_field")
    if isinstance(context_field, dict):
        lines.append("context_field (config, SGF-inspired): configured enabled=%s max_wells=%s "
                     "recall_k=%s memory_file=%s"
                     % (context_field.get("enabled"),
                        context_field.get("max_wells"),
                        context_field.get("recall_k"),
                        context_field.get("memory_file") or "context/orbital_memory.jsonl"))
    else:
        lines.append("context_field (config, SGF-inspired): unknown (not in settings/config payload)")
    research = _dict(payloads.get("research"))
    reported = research.get("context_field") or research.get("orbital_memory")
    if isinstance(reported, dict):
        lines.append("per-run orbital memory: reported status=%s wells=%s"
                     % (reported.get("status") or "reported",
                        reported.get("wells") or reported.get("max_wells") or "not reported"))
    else:
        lines.append("per-run orbital memory: unknown (engine-owned; TUI never reads task files)")
    lines.append("")

    entries = list(transcript_lines)
    lines.append("local transcript ring: %d line(s); %d hidden (ring limit)"
                 % (len(entries), max(0, int(transcript_hidden or 0))))
    lines.append("activity ring: %d event(s) hidden (ring limit)"
                 % max(0, int(activity_hidden or 0)))
    transcript_text = "\n".join(str(row) for row in entries)
    max_chars = max(200, min(1200, (int(width) - 8) * 8))
    trimmed_text, was_trimmed, removed = primitives.trim_preserving_edges(
        transcript_text, max_chars=max_chars, head_ratio=0.4)
    if was_trimmed:
        lines.append("transcript preview trimmed %d chars (head+tail kept; newest tail preserved)"
                     % removed)
        lines.append("local compaction: " + primitives.compaction_notice(
            used, limit, trimmed_chars=removed, summary_written=False))
    else:
        lines.append("transcript preview: %d chars (no trim needed)" % len(transcript_text))
    if trimmed_text:
        lines.append("")
        lines.append("Compacted head/tail preview:")
        wrapped = primitives.wrap_cells(
            trimmed_text, max(16, min(60, int(width) - 8)))
        if len(wrapped) <= 10:
            shown = wrapped
        else:
            shown = wrapped[:6] + ["  ..."] + wrapped[-4:]
        for row in shown:
            lines.append("  " + row)
    return {
        "title": "Context / compaction",
        "lines": lines,
        "context": summary,
        "trimmed_chars": removed,
        "context_source": source,
    }


def disconnected_screen(service: str, width: int = 80) -> Dict[str, Any]:
    payloads = {"fixture": "disconnected", "service": service, "disconnected": True,
                "errors": {"/api/v3/research/status": "unreachable",
                           "/api/v3/runs/status": "unreachable",
                           "research": "unreachable", "runs": "unreachable"}}
    run_view = model.build_run_view(payloads)
    focus = [
        "Service unreachable: %s" % service,
        "",
        "The TUI started in disconnected mode. No fake empty panes are shown:",
        "every destination names the missing route and the loopback service URL.",
        "",
        "Retry: press r to retry reads, or start the local service with",
        "  peerforge serve --headless",
        "",
        "Error: %s" % _dict(payloads["errors"]).get("/api/v3/research/status"),
    ]
    return {
        "destination": "research",
        "context": {"title": "◆ PeerForge Research", "left": "disconnected",
                    "right": "service: %s" % service},
        "rail": _rail("research"),
        "focus_title": "Disconnected — retry",
        "focus_lines": focus,
        "inspector_title": "Inspector",
        "inspector_lines": _inspector(payloads, run_view, "research"),
        "bottom_lines": _common_bottom(payloads, run_view),
    }
