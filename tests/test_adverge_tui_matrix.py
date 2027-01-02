"""Feature-matrix tests for the research TUI (destinations, actions, edges).

Complements ``test_adverge_tui.py`` with live-write contract tests against a
fake HTTP transport, overlays, all Settings/provider/workspace flows,
export/final-output actions, SSE reconnect/stale behaviour, monitor cadence and
publish, mode-registry unavailability, terminal resize/restore, CLI errors and
a safe live read/preview smoke against the real stdlib router on an ephemeral
loopback port. No writes touch real task data; previews and reads are safe.
"""
from __future__ import annotations

import copy
import io
import json
import socket
import subprocess
import sys
import threading
import time
import urllib.error
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from adverge_tui import app as tui_app
from adverge_tui import fixtures, policy, snapshot
from adverge_tui.__main__ import main as tui_main
from adverge_tui.client import http as http_mod
from adverge_tui.client import runtime as runtime_mod
from adverge_tui.client import sse as sse_mod
from adverge_tui.state import model
from adverge_tui.views import screens
from adverge_tui.widgets import render

SERVICE = "http://127.0.0.1:8593"


def _fast_limiter():
    return runtime_mod.RateLimiter(max_per_second=1e9, clock=lambda: 0.0,
                                   sleep=lambda _s: None)


def _envelope(payload):
    return {"status": 200, "payload": payload}


def _transport(responses):
    calls = []

    def _call(method, url, headers, body, timeout):
        path = urlsplit(url).path
        parsed = None
        if body:
            try:
                parsed = json.loads(body.decode("utf-8"))
            except Exception:
                parsed = None
        calls.append({"method": method, "path": path, "url": url,
                      "headers": dict(headers), "body": parsed,
                      "timeout": timeout})
        value = responses.get((method, path))
        if value is None:
            value = responses.get(path)
        if value is None:
            value = (404, {"status": 404, "error": "not_found", "path": path})
        if isinstance(value, Exception):
            raise value
        if callable(value):
            value = value(method, path, parsed)
        if isinstance(value, tuple) and len(value) == 2:
            status, payload = value
        else:
            status, payload = 200, value
        if isinstance(payload, (bytes, bytearray)):
            raw = bytes(payload)
        elif isinstance(payload, str):
            raw = payload.encode("utf-8")
        else:
            raw = json.dumps(payload).encode("utf-8")
        return status, raw

    return _call, calls


def _live_app(overrides=None, destination="research", attach_run=None):
    payloads = fixtures.build_fixture("convergence")
    responses = {}
    for (method, path), key in runtime_mod.FIXTURE_PATH_KEYS.items():
        if key in payloads:
            responses[(method, path)] = (200, _envelope(payloads[key]))
    if overrides:
        responses.update(overrides)
    transport, calls = _transport(responses)
    client = http_mod.HttpClient(SERVICE, transport=transport)
    facade = runtime_mod.ServiceFacade(client=client, service=client.service,
                                       limiter=_fast_limiter())
    app = tui_app.App(facade, client.service, destination=destination,
                      attach_run=attach_run)
    app.initial_load()
    return app, calls, responses


def _type(app, text):
    for ch in text:
        app.handle_key(ch)


def _enter_text(app, text):
    _type(app, text)
    app.handle_key("ENTER")


def _confirm(app, token="y"):
    _type(app, token)
    app.handle_key("ENTER")


def _writes(calls):
    return [call for call in calls
            if call["method"] == "POST" and call["path"] not in {
                "/api/v3/research/plan", "/api/v3/research/status",
                "/api/v3/research/report", "/api/v3/research/tree",
                "/api/v3/research/logs", "/api/v3/research/final-output",
                "/api/v3/research/reports", "/api/v3/research/assets",
                "/api/v3/research/cards",
            }]


def _wrapped_payload(key, value):
    return {"status": 200, "payload": value}


# ── destination views ───────────────────────────────────────────────────────


def test_destination_views_cover_required_panels_and_empty_error_states():
    fixture = fixtures.build_fixture("convergence")
    library = snapshot.render_once(fixture, "library", width=120, height=40)
    for text in ("Saved reports", "Recorded assets", "Paper-guided exploration",
                 "Curated shelf / sources", "shot.png", "p1", "ref-1"):
        assert text in library, text
    empty = copy.deepcopy(fixture)
    empty["library_reports"] = {"reports": []}
    empty["library_assets"] = {"assets": []}
    empty["library_cards"] = {"cards": []}
    empty["report"] = {"report": {"markdown": "plain"}}
    empty["references_list"] = {"items": []}
    empty_text = snapshot.render_once(empty, "library", width=120, height=40)
    assert "no saved reports" in empty_text
    assert "no recorded assets" in empty_text
    assert "no curated sources" in empty_text
    assert "not present in report payload" in empty_text

    errors = copy.deepcopy(fixture)
    errors["errors"] = {
        "/api/v3/research/reports": "HTTP 500 boom",
        "/api/v3/research/assets": "unreachable",
        "/api/v3/references/list": "forbidden",
    }
    error_text = snapshot.render_once(errors, "library", width=120, height=40)
    assert "reports unavailable" in error_text
    assert "assets unavailable" in error_text
    assert "sources unavailable" in error_text

    view = model.build_run_view(fixture)
    observatory_screen = screens.observatory_screen(fixture, view)
    observatory_all = "\n".join(observatory_screen["focus_lines"])
    for section in ("Service metrics", "Budget envelope", "Integrity",
                    "Architecture", "Calibration", "Lessons", "Vitals",
                    "Trace timeline"):
        assert section in observatory_all, section
    assert "latency p50: not reported" in observatory_all
    assert "over budget: no" in observatory_all
    observatory = snapshot.render_once(fixture, "observatory", width=120, height=40)
    assert "Service metrics" in observatory
    assert "more line(s)" in observatory
    # App focus scrolling reaches the lower sections instead of hiding them.
    scroll_app = tui_app.App(
        runtime_mod.ServiceFacade(fixture=fixtures.build_fixture("convergence")),
        SERVICE, fixture="convergence", destination="observatory")
    scroll_app.initial_load()
    scroll_app.handle_key("j")
    scrolled = "\n".join(scroll_app.render_lines(120, 40))
    assert "line(s) above" in scrolled
    scroll_app.handle_key("G")
    bottom = "\n".join(scroll_app.render_lines(120, 40))
    assert "Trace timeline" in bottom
    scroll_app.handle_key("g")
    assert scroll_app.focus_offset == 0
    obs_errors = copy.deepcopy(fixture)
    obs_errors["errors"] = {"/api/v3/observability/status": "unreachable"}
    assert "unavailable: unreachable" in snapshot.render_once(
        obs_errors, "observatory", width=120, height=40)

    settings = snapshot.render_once(fixture, "settings", width=120, height=40)
    for text in ("context_field: configured", "per-run orbital memory state: unknown",
                 "mode: user", "Provider records", "pi → local",
                 "supported modes:", "Local engines", "Writes (all confirmed)"):
        assert text in settings, text

    guide = snapshot.render_once(fixture, "guide", width=120, height=40)
    assert "Destinations" in guide and "more line(s)" in guide
    guide_all = "\n".join(screens.guide_screen(fixture, view)["focus_lines"])
    for text in ("Destinations", "RoundDashboard", "Report formats",
                 "Allowlist", "terminal minimum", "hidden write-only"):
        assert text in guide_all, text


# ── overlays / inspector / help / palette ───────────────────────────────────


def test_runs_report_evidence_logs_final_output_overlays_and_inspector():
    facade = runtime_mod.ServiceFacade(fixture=fixtures.build_fixture("convergence"),
                                       fixture_name="convergence")
    app = tui_app.App(facade, SERVICE, fixture="convergence")
    app.initial_load()
    app.switch_destination("runs")

    app.handle_key("o")
    assert app.overlay_kind == "report"
    report = "\n".join(app.render_lines(120, 40))
    assert "Report" in report and "spaced repetition" in report.lower()
    assert "Spaced repetition and long-term retention" in report
    app.handle_key("j")
    assert app.overlay_scroll == 1
    app.handle_key("k")
    assert app.overlay_scroll == 0
    app.handle_key("ESC")
    assert app.overlay_kind is None

    app.handle_key("v")
    assert app.overlay_kind == "evidence"
    evidence = "\n".join(app.render_lines(120, 40))
    assert "Evidence tree" in evidence and "src-1" in evidence and "claim-c1" in evidence
    app.handle_key("ESC")

    app.handle_key("l")
    assert app.overlay_kind == "logs"
    logs = "\n".join(app.render_lines(120, 40))
    assert "Run logs (bounded)" in logs and "[10:15:00] run started" in logs
    app.handle_key("ESC")

    app.handle_key("F")
    assert app.overlay_kind == "final"
    final = "\n".join(app.render_lines(120, 40))
    assert "Final output metadata" in final
    assert "report.pdf" in final
    assert "No terminal rendering" in final
    app.handle_key("ESC")

    # Library Enter opens the selected saved report.
    app.switch_destination("library")
    app.handle_key("ENTER")
    assert app.overlay_kind == "report"
    app.handle_key("ESC")

    # Inspector toggle collapses into the full detail pane at 80x24.
    app.switch_destination("research")
    app.handle_key("i")
    assert app.inspector_toggle is True
    detail = "\n".join(app.render_lines(80, 24))
    assert "Inspector" in detail and "Selected facts" in detail
    app.handle_key("G")
    detail_bottom = "\n".join(app.render_lines(80, 24))
    assert "Provenance" in detail_bottom and "Limits" in detail_bottom
    lines = app.render_lines(80, 24)
    assert len(lines) == 24 and all(render.display_width(row) == 80 for row in lines)
    app.handle_key("i")
    assert app.inspector_toggle is False


def test_help_palette_keys_and_base_esc_never_stop_a_run():
    app, calls, _responses = _live_app()
    app.handle_key("?")
    assert app.overlay_kind == "help"
    assert "Help / commands" in "\n".join(app.render_lines(80, 24))
    app.handle_key("ESC")
    assert app.overlay_kind is None
    app.handle_key(":")
    assert app.overlay_kind == "palette"
    app.handle_key("j")
    assert app.palette_index == 1
    app.handle_key("k")
    assert app.palette_index == 0
    app.handle_key("3")
    assert app.destination == "library"
    app.handle_key(":")
    app.handle_key("ENTER")
    assert app.destination == "research"
    # Base-view Esc exits cleanly and never issues a stop/write.
    before = len(_writes(calls))
    app.handle_key("ESC")
    assert app.quitting is True
    assert len(_writes(calls)) == before
    assert not any(call["path"] == "/api/v3/research/stop" for call in calls)


# ── composer / plan / approval / live ask outcomes ──────────────────────────


def test_composer_suggestion_typing_replaces_and_plan_enter_retains_flow():
    facade = runtime_mod.ServiceFacade(fixture=fixtures.build_fixture("convergence"),
                                       fixture_name="convergence")
    app = tui_app.App(facade, SERVICE, fixture="convergence")
    app.initial_load()
    # Empty composer: Enter enters edit mode; typing replaces suggestion.
    app.handle_key("ENTER")
    assert app.editing_composer
    _type(app, "my question")
    app.handle_key("ESC")
    assert app.draft == "my question"
    app.handle_key("Tab")
    assert "typing replaced the suggestion" in app.message
    assert app.overlay_kind is None
    # Plan preview requires Enter; Enter again on the same draft opens approval.
    app.handle_key("ENTER")
    assert app.overlay_kind == "plan"
    plan_text = "\n".join(app.render_lines(120, 40))
    assert "Plan preview" in app.overlay["title"]
    assert "Defaults used:" in "\n".join(app.overlay["lines"])
    app.handle_key("ENTER")
    assert app.overlay_kind == "confirm"
    assert app.overlay_meta.get("action") == "ask"
    assert app.overlay_meta.get("rule") == "word:run"
    app.handle_key("ESC")
    assert app.overlay_kind is None
    # Plan is remembered for this draft: Esc then Enter opens confirmation.
    app.handle_key("ENTER")
    assert app.overlay_kind == "confirm"
    assert app.overlay_meta.get("action") == "ask"
    app.handle_key("ESC")
    # Editing the draft invalidates the plan and requires a fresh preview.
    app.handle_key("e")
    app.handle_key("x")
    app.handle_key("ESC")
    app.handle_key("ENTER")
    assert app.overlay_kind == "plan"
    app.handle_key("ESC")
    # Empty Enter + Tab on phased fixture accepts "Open report" without submitting.
    phased = runtime_mod.ServiceFacade(fixture=fixtures.build_fixture("phased"),
                                       fixture_name="phased")
    app2 = tui_app.App(phased, SERVICE, fixture="phased")
    app2.initial_load()
    app2.destination = "research"
    app2.handle_key("Tab")
    assert app2.overlay_kind == "report"
    assert "not auto-submitted" in app2.message


def test_live_plan_ask_created_replay_and_refusals():
    plan = copy.deepcopy(fixtures.build_fixture("convergence")["plan_preview"])
    question = plan["plan"]["question"]

    def ask_app(response):
        app, calls, _ = _live_app(overrides={
            ("POST", "/api/v3/research/plan"): (200, _envelope(plan)),
            ("POST", "/api/v3/research/ask"): response,
        })
        app.draft = question
        app.handle_key("ENTER")  # preview
        assert app.overlay_kind == "plan"
        app.handle_key("ENTER")  # approval confirm
        assert app.overlay_kind == "confirm"
        _confirm(app, "run")
        return app, calls

    created, calls = ask_app((202, {"status": 202, "payload": {
        "task_id": "task-202", "status": "submitted"}}))
    assert created.overlay_kind is None
    assert "Run submitted" in created.message and "task-202" in created.message
    assert created.draft == ""
    assert created.plan_payload is None
    assert created.attach_run == "task-202"
    asks = [call for call in calls if call["path"] == "/api/v3/research/ask"]
    assert len(asks) == 1
    body = asks[0]["body"]
    assert body["task"] == question
    assert body["mode"] == "swarm_convergence"
    assert body["plan"]["answers"]["scope"] == question
    assert body["plan"]["source_types"] if "source_types" in body["plan"] else True

    replay, calls = ask_app((200, {"status": 200, "payload": {
        "task_id": "task-old", "status": "submitted", "idempotent_replay": True}}))
    assert "idempotent replay" in replay.message.lower()
    assert "task-old" in replay.message
    assert len([c for c in calls if c["path"] == "/api/v3/research/ask"]) == 1

    active, calls = ask_app((409, {"status": 409, "error": "run_active",
                                   "fields": ["holder-7"]}))
    assert active.overlay_kind == "confirm"
    assert active.overlay_meta.get("action") == "follow"
    assert "holder-7" in active.message
    assert active.attach_run is None
    _confirm(active, "y")
    assert active.attach_run == "holder-7"
    assert "Following active run holder-7" in active.message
    assert len([c for c in calls if c["path"] == "/api/v3/research/ask"]) == 1

    missing, _ = ask_app((409, {"status": 409, "error": "provider_key_missing",
                                "fields": ["DEMO_KEY"]}))
    assert "provider key missing" in missing.message
    assert "DEMO_KEY" in missing.message
    assert missing.draft == question

    disabled, _ = ask_app((409, {"status": 409, "error": "research_disabled"}))
    assert "research is disabled" in disabled.message

    bad, _ = ask_app((400, {"status": 400, "error": "validation_failed",
                            "fields": ["task", "mode"]}))
    assert "validation failed" in bad.message and "task" in bad.message and "mode" in bad.message
    assert bad.draft == question

    spawn, calls = ask_app((503, {"status": 503, "error": "spawn_failed",
                                  "fields": ["no space"]}))
    assert "spawn_failed" in spawn.message
    assert len([c for c in calls if c["path"] == "/api/v3/research/ask"]) == 1


# ── steer / stop / run mode / apply ─────────────────────────────────────────


def test_live_steer_pending_then_applied_and_stop_waits_for_contract():
    payloads = fixtures.build_fixture("convergence")
    app, calls, _ = _live_app(overrides={
        ("POST", "/api/v3/research/steer"): (200, _envelope({
            "steer": {"status": "queued", "instruction": "focus"},
            "task_id": payloads["research"]["session"], "note": "next round"})),
        ("POST", "/api/v3/research/stop"): (200, _envelope({
            "stopped": True, "task_id": payloads["research"]["session"],
            "note": "round loop halts"})),
    })
    app.handle_key("s")
    assert app.overlay_kind == "input"
    _enter_text(app, "focus on trials")
    assert app.overlay_kind == "confirm"
    assert app.overlay_meta.get("action") == "steer"
    _confirm(app, "y")
    steer_calls = [c for c in calls if c["path"] == "/api/v3/research/steer"]
    assert len(steer_calls) == 1
    body = steer_calls[0]["body"]
    assert body["instruction"] == "focus on trials"
    assert body["task_id"]
    assert "queued" in app.message
    assert app.steering.history()[0]["state"] == "queued"
    assert "Steering receipts" in "\n".join(app.render_lines(120, 40))

    # Recorded applied_round flips state; no optimistic applied before.
    updated = copy.deepcopy(app._payload_snapshot())
    updated["research"] = copy.deepcopy(payloads["research"])
    updated["research"]["interventions"] = [
        {"instruction": "focus on trials", "applied_round": 3}]
    app._on_monitor_update(updated)
    rendered = "\n".join(app.render_lines(120, 40))
    assert "applied@round 3" in rendered
    assert "steer applied at round 3" in app.message

    # Stop: wrong token rejected; correct typed word posts once and UI does not
    # claim stopped until the canonical status is terminal.
    app.handle_key("x")
    assert app.overlay_kind == "confirm"
    assert app.overlay_meta.get("rule") == "word:stop"
    _enter_text(app, "yes")
    assert app.overlay_kind == "confirm"
    assert "token mismatch" in app.message
    _enter_text(app, "stop")
    stop_calls = [c for c in calls if c["path"] == "/api/v3/research/stop"]
    assert len(stop_calls) == 1
    assert "stop requested" in app.message
    view = model.build_run_view(app._payload_snapshot(), app.attach_run)
    assert view["status_state"] == "running"
    updated["research"]["phase"] = "completed"
    app._on_monitor_update(updated)
    view = model.build_run_view(app._payload_snapshot(), app.attach_run)
    assert view["status_state"] == "completed"


def test_live_run_mode_validation_refusal_and_apply_refusals():
    payloads = fixtures.build_fixture("convergence")
    task = payloads["research"]["session"]
    app, calls, _ = _live_app(overrides={
        ("POST", "/api/v3/research/run-mode"): (200, _envelope({
            "task_id": task, "run_mode": "background",
            "note": "applied at next checkpoint"})),
        ("POST", "/api/v3/research/apply"): (404, {
            "status": 404, "payload": {
                "task_id": task, "status": "refused",
                "error": {"code": "E_SEQ_NOTHING_TO_APPLY",
                          "message": "no winner is available"}}}),
    })
    app.handle_key("c")
    assert app.overlay_kind == "input"
    for _ in range(len("live")):
        app.handle_key("BACKSPACE")
    _enter_text(app, "bogus")
    assert app.overlay_kind is None
    assert "must be live, background or auto_kill" in app.message
    app.handle_key("c")
    for _ in range(len("live")):
        app.handle_key("BACKSPACE")
    _enter_text(app, "background")
    assert app.overlay_kind == "confirm"
    _confirm(app, "y")
    mode_calls = [c for c in calls if c["path"] == "/api/v3/research/run-mode"]
    assert len(mode_calls) == 1
    assert mode_calls[0]["body"]["run_mode"] == "background"
    assert "run mode requested: background" in app.message

    app.handle_key("a")
    assert app.overlay_kind == "confirm"
    assert app.overlay_meta.get("rule") == "word:apply"
    _confirm(app, "apply")
    apply_calls = [c for c in calls if c["path"] == "/api/v3/research/apply"]
    assert len(apply_calls) == 1
    assert apply_calls[0]["body"]["task_id"] == task
    assert "E_SEQ_NOTHING_TO_APPLY" in app.message
    assert "no winner is available" in app.message

    # A later server refusal is shown verbatim; no automatic retry.
    app2, calls2, _ = _live_app(overrides={
        ("POST", "/api/v3/research/run-mode"): (409, {
            "status": 409, "error": "not_running", "fields": ["completed"]}),
        ("POST", "/api/v3/research/apply"): (400, {
            "status": 400, "payload": {
                "task_id": task, "status": "refused",
                "error": {"code": "E_SEQ_BAD_CONFIG",
                          "message": "not a chain task"}}}),
    })
    app2.handle_key("c")
    for _ in range(len("live")):
        app2.handle_key("BACKSPACE")
    _enter_text(app2, "auto_kill")
    _confirm(app2, "y")
    assert "not_running" in app2.message and "completed" in app2.message
    app2.handle_key("a")
    _confirm(app2, "apply")
    assert "E_SEQ_BAD_CONFIG" in app2.message
    assert len([c for c in calls2 if c["path"] == "/api/v3/research/apply"]) == 1
    assert len([c for c in calls2 if c["path"] == "/api/v3/research/run-mode"]) == 1


# ── Settings/provider/workspace writes + hidden key ─────────────────────────


def test_live_settings_provider_route_workspace_writes_and_hidden_key():
    secret = "sk-" + "live-secret-value-987654"
    overrides = {
        ("POST", "/api/v3/providers/records/key"): (200, _envelope({
            "ok": True, "message": "key stored write-only"})),
        ("POST", "/api/v3/providers/records"): (200, _envelope({
            "record": {"id": "demo"}, "replaced": False})),
        ("POST", "/api/v3/providers/records/remove"): (200, _envelope({
            "record": {}, "replaced": False})),
        ("POST", "/api/v3/providers/records/revert"): (200, _envelope({
            "reverted": "remote"})),
        ("POST", "/api/v3/providers/records/promote"): (200, _envelope({
            "promoted": True, "id": "remote"})),
        ("POST", "/api/v3/providers/discover"): (200, _envelope({
            "ok": True,
            "models": [{"id": "m1", "name": "Model 1"},
                       {"id": "m2", "name": "Model 2"}]})),
        ("POST", "/api/v3/providers/records/models"): (200, _envelope({
            "record": {"id": "local"}, "model_count": 2,
            "default": "m1", "pruned": []})),
        ("POST", "/api/v3/providers/routes/save"): (200, _envelope({
            "harness": "pi", "provider_id": "local"})),
        ("POST", "/api/v3/providers/routes/remove"): (200, _envelope({
            "harness": "pi"})),
        ("POST", "/api/v3/settings/workspace/use-user"): (200, _envelope({
            "saved": True, "badge": "User data"})),
        ("POST", "/api/v3/settings/workspace/open"): (200, _envelope({
            "saved": True, "active_path": "/tmp/ws", "badge": "Local workspace"})),
        ("POST", "/api/v3/references/remove"): (200, _envelope({
            "id": "ref-1", "status": "removed"})),
    }
    app, calls, _ = _live_app(overrides=overrides, destination="settings")

    # Hidden key: masked input, not echoed, not in message/state.
    app.handle_key("K")
    assert app.overlay_kind == "input"
    app.handle_key("ENTER")  # default id remote
    assert app.overlay_kind == "secret_input"
    _type(app, secret)
    rendered = "\n".join(app.render_lines(120, 40))
    assert secret not in rendered and "•" in rendered
    app.handle_key("ENTER")
    assert app.overlay_kind == "confirm"
    assert secret not in "\n".join(app.render_lines(120, 40))
    _confirm(app, "y")
    key_calls = [c for c in calls if c["path"] == "/api/v3/providers/records/key"]
    assert len(key_calls) == 1
    assert key_calls[0]["body"]["api_key"] == secret
    assert "key stored write-only" in app.message
    assert secret not in app.message and secret not in repr(app.overlay_meta)

    # Provider add flow: sequential fields, then confirm.
    app.handle_key("A")
    _enter_text(app, "demo")
    _enter_text(app, "openrouter")
    _enter_text(app, "model-1")
    app.handle_key("ENTER")  # blank base_url
    _enter_text(app, "DEMO_API_KEY")
    assert app.overlay_kind == "confirm"
    confirm_text = "\n".join(app.render_lines(120, 40))
    assert "provider record" in confirm_text.lower()
    _confirm(app, "y")
    add_calls = [c for c in calls if c["path"] == "/api/v3/providers/records"
                 and c["method"] == "POST"]
    assert len(add_calls) == 1
    assert add_calls[0]["body"] == {
        "id": "demo", "provider": "openrouter", "model": "model-1",
        "api_key_env": "DEMO_API_KEY"}
    assert "provider record demo: saved" in app.message

    # Revert (confirm), promote (id + confirm), route save (three fields + confirm).
    app.handle_key("V")
    assert app.overlay_kind == "confirm"
    _confirm(app, "y")
    assert any(c["path"] == "/api/v3/providers/records/revert"
               and c["body"] == {} for c in calls)

    app.handle_key("P")
    _enter_text(app, "remote")
    assert app.overlay_kind == "confirm"
    _confirm(app, "y")
    assert any(c["path"] == "/api/v3/providers/records/promote"
               and c["body"] == {"id": "remote"} for c in calls)

    app.handle_key("S")
    _enter_text(app, "pi")
    _enter_text(app, "LOCAL")  # normalised lower-case
    app.handle_key("ENTER")    # blank model
    assert app.overlay_kind == "confirm"
    _confirm(app, "y")
    route_calls = [c for c in calls if c["path"] == "/api/v3/providers/routes/save"]
    assert route_calls and route_calls[-1]["body"] == {
        "harness": "pi", "provider_id": "local"}
    assert "route saved: pi → local" in app.message

    # Route remove requires the word remove; wrong token rejected first.
    app.handle_key("D")
    _enter_text(app, "pi")
    assert app.overlay_kind == "confirm"
    _enter_text(app, "yes")
    assert app.overlay_kind == "confirm" and "token mismatch" in app.message
    _enter_text(app, "remove")
    assert any(c["path"] == "/api/v3/providers/routes/remove"
               and c["body"] == {"harness": "pi"} for c in calls)

    # Workspace use-user and workspace open.
    app.handle_key("w")
    _confirm(app, "y")
    assert any(c["path"] == "/api/v3/settings/workspace/use-user" for c in calls)
    assert "workspace switched to user mode" in app.message

    app.handle_key("O")
    _enter_text(app, "/tmp/ws")
    assert app.overlay_kind == "confirm"
    _confirm(app, "y")
    assert any(c["path"] == "/api/v3/settings/workspace/open"
               and c["body"] == {"path": "/tmp/ws"} for c in calls)
    assert "workspace bound: /tmp/ws" in app.message

    # Provider remove: prefilled default id, edited to remote, word remove.
    app.handle_key("d")
    for _ in range(len("local")):
        app.handle_key("BACKSPACE")
    _enter_text(app, "remote")
    assert app.overlay_kind == "confirm"
    _confirm(app, "remove")
    assert any(c["path"] == "/api/v3/providers/records/remove"
               and c["body"] == {"id": "remote"} for c in calls)

    # Provider discovery shows the fetched list, then saves it after confirmation.
    app._run_palette_command("provider_discover")
    _enter_text(app, "local")
    assert app.overlay_kind == "confirm"
    _confirm(app, "y")
    assert app.overlay_kind == "report"
    discover_overlay = "\n".join(app.render_lines(120, 40))
    assert "Discovered provider models" in discover_overlay and "m1" in discover_overlay
    assert "discovered 2 model(s) for local" in app.message
    app.handle_key("ESC")
    app._run_palette_command("provider_save_models")
    assert app.overlay_kind == "confirm"
    _confirm(app, "y")
    models_calls = [c for c in calls
                    if c["path"] == "/api/v3/providers/records/models"]
    assert models_calls and models_calls[-1]["body"] == {
        "id": "local",
        "models": [{"id": "m1", "name": "Model 1"},
                   {"id": "m2", "name": "Model 2"}]}
    assert "saved 2 model(s) for local" in app.message

    # Curated source removal requires the word remove and keeps bytes in trash.
    app.switch_destination("library")
    app._run_palette_command("reference_remove")
    _enter_text(app, "ref-1")
    assert app.overlay_kind == "confirm"
    assert app.overlay_meta.get("rule") == "word:remove"
    _confirm(app, "remove")
    assert any(c["path"] == "/api/v3/references/remove"
               and c["body"] == {"id": "ref-1"} for c in calls)
    assert "curated source removed: ref-1" in app.message


# ── export / final save / LaTeX / review ────────────────────────────────────


def test_live_export_final_save_tex_and_advisory_review_flows():
    overrides = {
        ("POST", "/api/v3/research/export"): (503, {
            "status": 503, "error": "paper_compiler_unavailable",
            "fields": ["format"], "detail": "pdflatex is not installed",
            "compiler": "pdflatex"}),
        ("POST", "/api/v3/research/final-output-save"): (200, _envelope({
            "task_id": "task", "format": "md", "path": "/tmp/final.md",
            "bytes": 123})),
        ("POST", "/api/v3/research/final-output-tex"): (200, _envelope({
            "task_id": "task", "filename": "report.tex",
            "tex": "\\documentclass{article}\n\\begin{document}ok\\end{document}\n",
            "paper_type": "method", "paper_ready": False,
            "blockers": ["missing figure fig5"],
            "paper_grounding": {"status": "passed"}})),
        ("POST", "/api/v3/research/final-output-review"): (200, _envelope({
            "ok": False, "advisory": True, "authorized_action": False,
            "artifact": "fig-1", "unavailable": True,
            "reason": "unsupported_kind"})),
        ("POST", "/api/v3/research/final-output-review-decision"): (200, _envelope({
            "recorded": True, "advisory": True, "authorized_action": False,
            "artifact": "fig-1", "decision": "acknowledge"})),
    }
    app, calls, _ = _live_app(overrides=overrides, destination="runs")
    task = app._current_task_id()
    assert task

    # Export: palette -> format input -> confirmation -> 503 compiler blocker.
    app._run_palette_command("export")
    assert app.overlay_kind == "input"
    for _ in range(len("md")):
        app.handle_key("BACKSPACE")
    _enter_text(app, "tex_pdf")
    assert app.overlay_kind == "confirm"
    _confirm(app, "y")
    export_calls = [c for c in calls if c["path"] == "/api/v3/research/export"]
    assert len(export_calls) == 1
    assert export_calls[0]["body"] == {"task_id": task, "format": "tex_pdf"}
    assert "paper_compiler_unavailable" in app.message
    assert "pdflatex is not installed" in app.message
    assert app.overlay_kind is None

    # Invalid export format rejected before any service call.
    before = len([c for c in calls if c["path"] == "/api/v3/research/export"])
    app._run_palette_command("export")
    for _ in range(len("md")):
        app.handle_key("BACKSPACE")
    _enter_text(app, "paper_pdf")
    assert "export format must be one of" in app.message
    assert len([c for c in calls if c["path"] == "/api/v3/research/export"]) == before

    # Final save succeeds with confirmation and shows path.
    app._run_palette_command("final_save")
    app.handle_key("ENTER")  # prefilled md
    assert app.overlay_kind == "confirm"
    _confirm(app, "y")
    assert any(c["path"] == "/api/v3/research/final-output-save"
               and c["body"] == {"task_id": task, "format": "md"} for c in calls)
    assert "final output saved: /tmp/final.md" in app.message

    # LaTeX source opens a metadata/tex overlay and reports blockers honestly.
    app._run_palette_command("final_tex")
    assert app.overlay_kind == "confirm"
    _confirm(app, "y")
    assert app.overlay_kind == "final"
    tex_overlay = "\n".join(app.render_lines(120, 40))
    assert "LaTeX manuscript source" in tex_overlay
    assert "missing figure fig5" in tex_overlay
    assert "\\documentclass" in tex_overlay
    app.handle_key("ESC")

    # Advisory review shows unsupported_kind and never claims authorization.
    app._run_palette_command("final_review")
    _enter_text(app, "fig-1")
    assert app.overlay_kind == "confirm"
    _confirm(app, "y")
    assert app.overlay_kind == "report"
    review_overlay = "\n".join(app.render_lines(120, 40))
    assert "Advisory artifact review" in review_overlay
    assert "unsupported_kind" in review_overlay
    assert "authorized_action: False" in review_overlay
    assert "never accepts" in review_overlay
    assert "advisory review: unavailable: unsupported_kind" in app.message
    app.handle_key("ESC")

    # Review decision records only advisory acknowledgement.
    app._run_palette_command("final_review_decision")
    _enter_text(app, "fig-1")
    _enter_text(app, "acknowledge")
    assert app.overlay_kind == "confirm"
    _confirm(app, "y")
    decision_calls = [c for c in calls
                      if c["path"] == "/api/v3/research/final-output-review-decision"]
    assert decision_calls and decision_calls[-1]["body"] == {
        "task_id": task, "artifact_id": "fig-1", "decision": "acknowledge"}
    assert "review decision recorded: acknowledge" in app.message
    assert "advisory=True" in app.message


# ── mode registry unavailable + attach-run live ─────────────────────────────


def test_mode_registry_unavailable_refuses_without_generic_rounds():
    payloads = fixtures.build_fixture("convergence")
    payloads["errors"] = {"/api/v3/research/modes": "HTTP 500"}
    view = model.build_run_view(payloads)
    assert view["mode_lane"]["kind"] == "refusal"
    assert view["mode_lane"]["refusal_code"] == "MODE_REGISTRY_UNAVAILABLE"
    assert "supported mode list unavailable" in view["mode_lane"]["reason"]
    screen = snapshot.render_once(payloads, "runs", width=120, height=40)
    assert "MODE_REGISTRY_UNAVAILABLE" in screen
    assert "RoundDashboard" not in screen
    assert (screens.runs_screen(payloads, view)["focus_lines"]
            and any("MODE_REGISTRY_UNAVAILABLE" in line
                    for line in screens.runs_screen(payloads, view)["focus_lines"]))


def test_live_attach_run_reads_attached_status_via_post():
    override_payloads = fixtures.build_fixture("convergence")
    attached = copy.deepcopy(override_payloads["research"])
    attached["session"] = "task-attached"
    attached["phase"] = "halted"
    attached["halted_reason"] = "operator_stop"
    attached["mode"] = "swarm_solo"
    app, calls, _ = _live_app(overrides={
        ("POST", "/api/v3/research/status"): (200, _envelope(attached)),
    }, attach_run="task-attached")
    status_calls = [c for c in calls if c["path"] == "/api/v3/research/status"
                    and c["method"] == "POST"]
    assert status_calls
    assert status_calls[0]["body"] == {"task_id": "task-attached"}
    view = model.build_run_view(app._payload_snapshot(), "task-attached")
    assert view["task_id"] == "task-attached"
    assert view["status_state"] == "interrupted"
    assert view["mode"] == "swarm_solo"
    assert "operator_stop" in view["halted_reason"]


# ── SSE / monitor / bounded rings ───────────────────────────────────────────


def test_sse_stale_heartbeat_detection_and_reconnect_callback():
    clock = [0.0]
    states = []

    class StaleStream:
        def __init__(self):
            self.closed = False

        def __iter__(self):
            yield b": ping\n"
            clock[0] = 10.0
            yield b"event: one\n"
            yield b'data: {"event":"one","payload":{"message":"first"}}\n'
            yield b"\n"
            clock[0] = 60.0
            yield b"event: late\n"

        def close(self):
            self.closed = True

    stream = StaleStream()

    class StaleHttp:
        def open_sse(self, timeout=30.0):
            return stream

    ring = sse_mod.EventRing(capacity=10)
    client = sse_mod.SSEClient(StaleHttp(), ring=ring, now=lambda: clock[0],
                               on_state=states.append, stale_after=45.0)
    assert client.run_once() == 1
    assert [frame.event for frame in ring.frames()] == ["one"]
    assert client.stale is True
    assert client.connected is False
    assert "stale" in states
    assert stream.closed is True

    # Reconnect loop calls on_reconnect and increments reconnects.
    frames = [
        [b": ping\n", b"event: a\n", b'data: {"event":"a","payload":{}}\n', b"\n"],
        [],
    ]
    reconnects = []

    class LoopHttp:
        def __init__(self):
            self.n = 0

        def open_sse(self, timeout=30.0):
            idx = min(self.n, len(frames) - 1)
            self.n += 1
            lines = frames[idx]
            if idx == len(frames) - 1:
                loop_client._stop.set()

            class S:
                def __iter__(self):
                    return iter(lines)

                def close(self):
                    pass

            return S()

    loop_http = LoopHttp()
    loop_client = sse_mod.SSEClient(loop_http, ring=sse_mod.EventRing(10),
                                    on_reconnect=lambda: reconnects.append(1),
                                    cap=0.01)
    loop_client.start()
    loop_client._thread.join(timeout=2.0)
    assert loop_client.reconnects >= 1
    assert reconnects


def test_line_ring_bounds_and_monitor_publish_cadence():
    ring = sse_mod.LineRing(3)
    for idx in range(5):
        ring.append("line-%d" % idx)
    assert ring.lines() == ["line-2", "line-3", "line-4"]
    assert ring.dropped == 2
    assert ring.hidden_marker() == "2 lines hidden (ring limit)"

    class FakeFacade:
        def __init__(self):
            self.is_fixture = False
            self.client = None
            self.reads = []

        def read_payloads(self, destination="research", include_extra=True,
                          task_id=None):
            self.reads.append((destination, include_extra, task_id))
            return {"research": {"phase": "running", "session": "t1"},
                    "errors": {}}

    facade = FakeFacade()
    updates = []
    monitor = runtime_mod.LiveMonitor(facade, lambda: "runs", updates.append,
                                      pause=threading.Event(), use_sse=False,
                                      cadence=runtime_mod.PollCadence())
    monitor.last_payloads = {"activity_items": [], "service": SERVICE}
    frame = sse_mod.SSEFrame(event="run.step", payload={"stage": "synthesis",
                                                        "message": "working"})
    monitor.ring.append(frame)
    monitor._on_frame(frame)
    assert len(facade.reads) == 0, "frame publish must not issue HTTP reads"
    assert updates and updates[-1]["activity_items"][0]["event"] == "run.step"
    assert updates[-1]["ring_hidden"] == 0

    monitor._on_reconnect()
    assert monitor._backfill.is_set() and monitor._wake.is_set()
    monitor._backfill.clear()
    assert monitor._read_every(True) == 5.0
    assert monitor._read_every(False) == 30.0
    monitor._last_destination = "runs"
    monitor._last_extra = 100.0
    monitor._last_active = True
    assert monitor._include_extra("runs", 104.0) is False
    assert monitor._include_extra("runs", 105.0) is True
    assert monitor._include_extra("library", 101.0) is True
    monitor._last_active = False
    assert monitor._include_extra("runs", 120.0) is False
    assert monitor._include_extra("runs", 130.0) is True
    monitor._backfill.set()
    assert monitor._include_extra("runs", 100.5) is True
    monitor._backfill.clear()
    monitor.interval_override = 1.0
    assert monitor._read_every(True) == 1.0
    assert monitor._read_every(False) == 1.0
    payloads = monitor._poll_once(include_extra=False)
    assert facade.reads == [("runs", False, None)]
    assert "sse_state" in payloads and "ring_hidden_marker" in payloads
    assert payloads["paused"] is False


# ── terminal edges / resize / Unicode ───────────────────────────────────────


def test_curses_resize_below_min_exits_one_restores_terminal_and_reports(capsys):
    calls = []

    class Stdscr:
        def keypad(self, flag):
            pass

        def timeout(self, ms):
            pass

        def erase(self):
            pass

        def addnstr(self, *args):
            pass

        def refresh(self):
            pass

        def getch(self):
            return -1

    class FakeCurses:
        KEY_UP = 1000
        KEY_DOWN = 1001
        KEY_ENTER = 1002
        KEY_BACKSPACE = 1003

        def initscr(self):
            return Stdscr()

        def noecho(self):
            pass

        def cbreak(self):
            pass

        def nocbreak(self):
            pass

        def endwin(self):
            calls.append("endwin")

        def has_colors(self):
            return False

        def curs_set(self, value):
            pass

    sizes = [(80, 24), (60, 20)]

    def size_fn():
        return sizes.pop(0) if len(sizes) > 1 else sizes[0]

    args = type("Args", (), {"service": SERVICE, "fixture": "convergence",
                             "mock": True, "destination": "research",
                             "attach_run": None, "interval": None,
                             "no_color": True})()
    rc = tui_app.run_interactive(args, tty_in=True, tty_out=True,
                                 size_fn=size_fn, curses_module=FakeCurses())
    err = capsys.readouterr().err
    assert rc == 1
    assert "60x20" in err and "80x24" in err
    assert "endwin" in calls


def test_unicode_overlays_and_markdown_keep_cell_width():
    payloads = fixtures.build_fixture("convergence")
    payloads["report"]["report"]["markdown"] = (
        "# 日本語の見出し\n\n"
        "長い主張のテキスト " * 20 + "\n\n"
        "| 列 | 値 |\n| --- | --- |\n| 日本語 | 🧪 |\n"
    )
    payloads["logs"]["lines"] = ["ログ行 " * 30, "emoji 🧪 " * 20]
    payloads["evidence_tree"]["nodes"] = [
        {"id": "n-1", "kind": "source", "label": "日本語の資料 🧪" * 5}]
    payloads["final_output"]["artifacts"] = [
        {"id": "日本語-artifact", "status": "built",
         "path": "tasks/日本語/成果物.pdf"}]
    payloads["library_reports"]["reports"][0]["title"] = "日本語のタイトル 🧪 " * 4
    facade = runtime_mod.ServiceFacade(fixture=payloads, fixture_name="convergence")
    app = tui_app.App(facade, SERVICE, fixture="convergence")
    app.initial_load()
    app.switch_destination("runs")
    for key in ("o", "v", "l", "F"):
        app.handle_key(key)
        lines = app.render_lines(80, 24)
        assert len(lines) == 24
        assert all(render.display_width(row) == 80 for row in lines)
        assert "\x1b" not in "\n".join(lines)
        app.handle_key("ESC")
    app.switch_destination("library")
    lines = app.render_lines(80, 24)
    assert all(render.display_width(row) == 80 for row in lines)


# ── CLI / snapshots / live ephemeral router ─────────────────────────────────


def test_once_cli_error_handling_version_and_peerforge_entry(capsys):
    assert tui_main(["--once", "--fixture", "convergence",
                     "--service", "http://example.com"]) == 2
    assert "loopback" in capsys.readouterr().err
    assert tui_main(["--once", "--fixture", "convergence", "--width", "0"]) == 2
    assert "positive" in capsys.readouterr().err
    assert tui_main(["--once", "--fixture", "convergence", "--height", "0"]) == 2
    capsys.readouterr()
    assert tui_main(["--once", "--fixture", "convergence", "--interval", "0"]) == 2
    assert "positive" in capsys.readouterr().err
    with pytest.raises(SystemExit) as exc:
        tui_main(["--once", "--fixture", "does-not-exist"])
    assert exc.value.code == 2
    with pytest.raises(SystemExit) as exc:
        tui_main(["--version"])
    assert exc.value.code == 0
    assert "adverge-tui" in capsys.readouterr().out

    # Installed-style entry delegates and produces plain fixed-size output.
    code_root = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        [sys.executable, "-m", "peerforge.cli", "tui", "--once", "--fixture",
         "sequential", "--destination", "runs", "--width", "80", "--height", "24"],
        cwd=str(code_root), capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert "\x1b" not in proc.stdout
    lines = proc.stdout.splitlines()
    assert len(lines) == 24
    assert all(render.display_width(line) == 80 for line in lines)
    assert "ChainView (swarm_sequential)" in proc.stdout


def test_live_ephemeral_router_safe_reads_preview_and_once(capsys):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from gui.backend.main import Handler
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = "http://127.0.0.1:%d" % port
        client = http_mod.HttpClient(url)
        facade = runtime_mod.ServiceFacade(client=client, service=url,
                                           limiter=_fast_limiter())
        payloads = facade.read_payloads("research", include_extra=True)
        assert not payloads.get("disconnected")
        assert payloads["contract"]["schema"] == "peerforge-run-contract/1"
        supported, _rows = model.supported_modes(payloads["modes"])
        assert "swarm_convergence" in supported
        # Preview is read-only: it validates a plan without creating a task.
        preview = facade.post("/api/v3/research/plan", {
            "question": "Does a TUI plan preview create a task?",
            "category": "general", "approve": False})
        assert preview.ok, preview.error
        assert preview.data["plan"]["question"] == "Does a TUI plan preview create a task?"
        rc = tui_main(["--once", "--service", url, "--width", "80",
                       "--height", "24"])
        out = capsys.readouterr()
        assert rc == 0, out.err
        assert "\x1b" not in out.out
        lines = out.out.splitlines()
        assert len(lines) == 24
        assert all(render.display_width(line) == 80 for line in lines)
        assert "PeerForge Research" in out.out
    finally:
        server.shutdown()
        server.server_close()


def test_policy_origin_errors_are_named_in_ui():
    assert "origin_rejected" in model.status_error_view({
        "status": 403, "error": "origin_rejected"})
    assert "loopback" in model.status_error_view({
        "status": 403, "error": "origin_rejected"}).lower()
    assert "forbidden" in model.status_error_view({
        "status": 403, "error": "forbidden"})
    assert "disconnected" in model.status_error_view({
        "status": 0, "disconnected": True, "error": "unreachable"})
    payloads = fixtures.build_fixture("convergence")
    payloads["errors"] = {"/api/v3/research/status": "origin_rejected"}
    # Missing research payload is named, not represented as a fake empty run.
    render_text = snapshot.render_once({"disconnected": True,
                                        "service": SERVICE,
                                        "errors": payloads["errors"]},
                                       "research", width=80, height=24)
    assert "Service unreachable" in render_text and SERVICE in render_text
