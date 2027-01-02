"""Deterministic tests for the additive ``adverge_tui`` terminal client.

Covers the pure model/reducers, fixed-fixture snapshots at 80x24 and 120x40,
SSE parsing/ring overflow, route/error contract handling, policy/redaction,
secret input, terminal edge handling and source-level invariants (no engine
imports, no signals sent, no direct task writes).
"""
from __future__ import annotations

import ast
import io
import json
import socket
import sys
import urllib.error
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from adverge_tui import app as tui_app
from adverge_tui import fixtures, policy, session as tui_session, snapshot
from adverge_tui.__main__ import main as tui_main
from adverge_tui.client import http as http_mod
from adverge_tui.client import runtime as runtime_mod
from adverge_tui.client import sse as sse_mod
from adverge_tui.state import model
from adverge_tui.views import screens
from adverge_tui.widgets import render

TUI_DIR = Path(__file__).resolve().parents[1] / "adverge_tui"


def test_session_store_auto_resumes_previous_checkpoint(tmp_path):
    first = tui_session.SessionStore(root=tmp_path)
    first.checkpoint({
        "destination": "runs",
        "attach_run": "task-9",
        "selected_mode": "swarm_convergence",
        "permission_mode": "confirm",
        "draft": "saved draft",
        "filter_text": "deep",
        "fullscreen": False,
        "selected": 2,
    }, note="ui")
    restarted = tui_session.SessionStore(root=tmp_path)
    assert restarted.resumed is True
    info = restarted.resume_info()
    assert info["state"]["destination"] == "runs"
    assert info["state"]["attach_run"] == "task-9"
    assert info["state"]["draft"] == "saved draft"


def _transport(responses):
    calls = []

    def _call(method, url, headers, body, timeout):
        path = urlsplit(url).path
        calls.append({"method": method, "url": url, "path": path,
                      "headers": dict(headers), "body": body, "timeout": timeout})
        value = responses.get((method, path))
        if value is None:
            value = responses.get(path)
        if isinstance(value, Exception):
            raise value
        if callable(value):
            value = value(method, path, body)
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


# ── pure contract/model ──────────────────────────────────────────────────────


def test_default_contract_matches_run_contract_module():
    from adverge.run_contract import ALIASES, STATES
    view = model.ContractView(None)
    assert set(view.states) == set(STATES)
    assert view.aliases == ALIASES
    assert view.canonical("winner_selected") == "completed"
    assert view.canonical("halted") == "interrupted"
    assert view.canonical("totally_unknown") == "unknown"


def test_contract_classification_and_badges():
    view = model.ContractView()
    running = view.classify("running")
    assert running["active"] and not running["terminal"]
    assert model.status_badge("running", running) == "[running]"
    failed = view.classify("error")
    assert failed["terminal"] and failed["state"] == "failed"
    assert model.status_badge("failed", failed) == "[FAIL]"
    assert model.status_badge("completed", view.classify("completed")) == "[ok]"
    assert model.status_badge("blocked", view.classify("blocked")) == "[warn]"
    assert model.status_badge("mystery") == "[unknown]"


def test_mode_lanes_are_distinct_and_refuse_by_name():
    modes = fixtures.build_fixture("convergence")["modes"]
    assert model.mode_lane("swarm_convergence", modes).kind == "rounds"
    assert model.mode_lane("no_ac", modes).kind == "rounds"
    assert model.mode_lane("swarm_sequential", modes).kind == "chain"
    assert model.mode_lane("swarm_phased", modes).kind == "phased"
    assert model.mode_lane("swarm_tasktree", modes).kind == "tree"
    unported = model.mode_lane("swarm_batch", modes)
    assert unported.kind == "refusal"
    assert unported.refusal_code == "MODE_NOT_PORTED"
    assert "swarm_convergence" in unported.supported
    unknown = model.mode_lane("mystery", modes)
    assert unknown.kind == "refusal"
    assert unknown.refusal_code == "UNKNOWN_MODE"
    missing = model.mode_lane("", modes)
    assert missing.refusal_code == "UNKNOWN_MODE"
    idle = model.build_run_view({
        "research": {"phase": "absent"},
        "runs": {"recent": [], "last_run": None},
        "modes": modes,
        "errors": {},
    })
    assert idle["mode_lane"]["kind"] == "rounds"
    assert idle["mode"] == modes.get("default", "swarm_convergence")


def test_run_views_for_all_three_lanes_and_refusals():
    convergence = model.build_run_view(fixtures.build_fixture("convergence"))
    assert convergence["mode_lane"]["kind"] == "rounds"
    assert convergence["status_state"] == "running"
    assert convergence["active"] and convergence["round"] == 2
    assert convergence["rounds"]["round_phase"] == "CRITIQUE"
    assert convergence["rounds"]["writers"] == 2
    assert convergence["rounds"]["critics"] == 2
    assert convergence["rounds"]["objections"] == "3"
    assert convergence["unreadable"][0]["task_id"].endswith("corrupt-run")

    sequential = model.build_run_view(fixtures.build_fixture("sequential"))
    assert sequential["mode_lane"]["kind"] == "chain"
    assert sequential["status_state"] == "completed"
    assert [row["agent"] for row in sequential["chain"]["steps"]] == [
        "alpha", "beta", "gamma"]
    assert sequential["chain"]["winner"] == "step-2"
    assert sequential["chain"]["refusal_word"] == ""

    refusal = model.build_run_view(fixtures.build_fixture("sequential_refusal"))
    assert refusal["chain"]["refusal_word"] == "E_SEQ_NOTHING_TO_APPLY"

    phased = model.build_run_view(fixtures.build_fixture("phased"))
    assert phased["mode_lane"]["kind"] == "phased"
    labels = [row["label"] for row in phased["phased"]["phases"]]
    assert labels == ["Exploration passes", "Coupled team", "Independent judge",
                      "Final decision"]
    assert all(row["status"] == "recorded" for row in phased["phased"]["phases"])
    assert phased["phased"]["verdict"] == "ACCEPT"

    unported = model.build_run_view(fixtures.build_fixture("unported"))
    assert unported["mode_lane"]["kind"] == "refusal"
    assert unported["mode_lane"]["refusal_code"] == "MODE_NOT_PORTED"


def test_unreadable_and_missing_runtime_are_never_zero():
    payloads = fixtures.build_fixture("convergence")
    payloads["runtime"] = {}
    payloads["research"]["budget_measured"] = False
    payloads["settings_config"]["values"].pop("context_field")
    run_view = model.build_run_view(payloads)
    assert run_view["runtime_source"] == "unknown"
    strip = model.build_bottom_strip(payloads, run_view)
    joined = "  ".join(strip)
    assert "agents:unknown" in joined
    assert "spend:not reported" in joined
    assert "context:unknown" in joined

    disconnected = model.build_run_view({"disconnected": True, "errors": {
        "/api/v3/research/status": "unreachable"}})
    assert disconnected["status_state"] == "unknown"
    assert "agents:unknown" in "  ".join(
        model.build_bottom_strip({"disconnected": True}, disconnected))
    assert "queue:unknown" in "  ".join(
        model.build_bottom_strip({"disconnected": True}, disconnected))

    # An unreadable run row is preserved in the run view, not dropped.
    payloads = fixtures.build_fixture("convergence")
    payloads["runs"]["unreadable"] = [{"task_id": "bad", "reason": "invalid JSON"}]
    view = model.build_run_view(payloads)
    assert view["unreadable"] == [{"task_id": "bad", "reason": "invalid JSON"}]
    assert any(row["task_id"] == "bad" for row in view["unreadable"])
    assert payloads["runs"]["runs"] == 2


def test_suggestions_depend_on_measured_state():
    payloads = fixtures.build_fixture("convergence")
    view = model.build_run_view(payloads)
    assert model.build_suggestion(payloads, view)["action"] == "follow_run"

    payloads = fixtures.build_fixture("sequential_refusal")
    view = model.build_run_view(payloads)
    suggestion = model.build_suggestion(payloads, view)
    assert suggestion["action"] == "view_blocker"
    assert "E_SEQ_NOTHING_TO_APPLY" in suggestion["text"]
    assert suggestion["source"] == "/api/v3/research/status"

    payloads = fixtures.build_fixture("phased")
    view = model.build_run_view(payloads)
    assert model.build_suggestion(payloads, view)["action"] == "open_report"

    empty = {"errors": {}, "runs": {"recent": [], "last_run": None},
             "research": {"phase": "absent"}, "modes": fixtures.build_fixture()["modes"]}
    view = model.build_run_view(empty)
    assert model.build_suggestion(empty, view)["action"] == "browse_library"
    unreadable = {"errors": {"references": "unreadable"}}
    view = model.build_run_view(unreadable)
    assert model.build_suggestion(unreadable, view) is None


def test_activity_label_is_activity_unless_reasoning_recorded_and_redacts():
    plain = model.activity_item({
        "event": "round.completed", "payload": {
            "stage": "literature_review", "agent": "retriever",
            "message": "found records token=supersecretvalue123"}})
    assert plain["label"] == "activity"
    assert plain["reasoning"] is False
    assert "supersecretvalue123" not in plain["message"]
    assert "[redacted]" in plain["message"]
    reasoning = model.activity_item({
        "event": "model.call", "payload": {
            "reasoning": "provider-reported reasoning text", "message": "x"}})
    assert reasoning["label"] == "thinking"
    assert reasoning["reasoning"] is True
    assert reasoning["detail"] == "provider-reported reasoning text"


def test_steering_tracker_waits_for_applied_round():
    tracker = model.SteeringTracker()
    row = tracker.submit("Focus on K-12 studies", {"steer": {"status": "queued"}},
                         "task-1")
    assert row["state"] == "queued"
    # A status without a matching applied_round does not flip it.
    tracker.update({"session": "task-1", "interventions": [
        {"instruction": "Focus on K-12 studies", "applied_round": None}]})
    assert tracker.history()[0]["state"] == "queued"
    newly = tracker.update({"session": "task-1", "interventions": [
        {"instruction": "Other", "applied_round": 1},
        {"instruction": "Focus on K-12 studies", "applied_round": 2}]})
    assert len(newly) == 1
    assert tracker.history()[0]["state"] == "applied"
    assert tracker.history()[0]["applied_round"] == 2


def test_ask_and_apply_result_mapping():
    created = model.ask_result_view({"status": 202, "data": {"task_id": "t1"}})
    assert created["outcome"] == "created" and created["task_id"] == "t1"
    replay = model.ask_result_view({"status": 200, "data": {
        "task_id": "t1", "idempotent_replay": True}})
    assert replay["outcome"] == "idempotent_replay" and replay["replay"] is True
    active = model.ask_result_view({"status": 409, "error": "run_active",
                                    "fields": ["holder-9"]})
    assert active["outcome"] == "run_active"
    assert active["lock_holder"] == "holder-9"
    assert active["offer"] == ["follow", "attach"]
    missing_key = model.ask_result_view({"status": 409, "error": "provider_key_missing",
                                         "fields": ["OPENAI_API_KEY"]})
    assert missing_key["outcome"] == "refused" and "OPENAI_API_KEY" in missing_key["message"]
    disabled = model.ask_result_view({"status": 409, "error": "research_disabled"})
    assert disabled["error"] == "research_disabled"
    bad = model.ask_result_view({"status": 400, "error": "validation_failed",
                                 "fields": ["task", "mode"]})
    assert "task, mode" in bad["message"]
    spawn = model.ask_result_view({"status": 503, "error": "spawn_failed",
                                   "fields": ["boom"]})
    assert spawn["retry"] is False and "spawn_failed" in spawn["message"]

    nothing = model.apply_result_view({
        "status": 404, "data": {"error": {"code": "E_SEQ_NOTHING_TO_APPLY",
                                          "message": "no winner"}}})
    assert nothing["outcome"] == "refused"
    assert nothing["code"] == "E_SEQ_NOTHING_TO_APPLY" and nothing["retry"] is False
    bad_config = model.apply_result_view({
        "status": 400, "data": {"error": {"code": "E_SEQ_BAD_CONFIG",
                                          "message": "bad config"}}})
    assert bad_config["code"] == "E_SEQ_BAD_CONFIG"
    applied = model.apply_result_view({"status": 200, "data": {
        "applied": True, "commit": "abc123", "branch": "seq/t", "message": "ok"}})
    assert applied["outcome"] == "applied" and applied["commit"] == "abc123"


def test_suggestion_accept_never_submits():
    suggestion = {"text": "Open report", "action": "open_report"}
    decision = model.suggestion_accept("", suggestion, True)
    assert decision["accepted"] is True and decision["submit"] is False
    typed = model.suggestion_accept("", suggestion, False, typed="hello")
    assert typed["text"] == "hello" and typed["accepted"] is False
    assert typed["submit"] is False


# ── SSE / ring ───────────────────────────────────────────────────────────────


def test_event_ring_keeps_newest_and_reports_hidden_count():
    ring = sse_mod.EventRing(capacity=3)
    for index in range(5):
        ring.append(sse_mod.SSEFrame(event="e%d" % index, payload={"n": index}))
    assert [frame.event for frame in ring.frames()] == ["e2", "e3", "e4"]
    assert ring.dropped == 2
    assert ring.hidden_marker() == "2 events hidden (ring limit)"


def test_sse_parser_frames_comments_and_malformed_json():
    now = [100.0]
    parser = sse_mod.SSEParser(now=lambda: now[0])
    assert parser.feed_line(": ping") is None
    assert parser.last_heartbeat == 100.0
    now[0] = 110.0
    parser.feed_line(": ping")
    assert parser.last_heartbeat == 110.0
    assert parser.feed_line("event: run.halted") is None
    assert parser.feed_line("data: " + json.dumps({
        "event": "run.halted", "payload": {"message": "halted", "token": "abc"}})) is None
    frame = parser.feed_line("")
    assert frame is not None
    assert frame.event == "run.halted"
    assert frame.payload["message"] == "halted"
    assert frame.payload["token"] == "[redacted]"
    parser.feed_line("event: raw")
    parser.feed_line("data: not-json")
    raw = parser.feed_line("")
    assert raw is not None and raw.payload == {"raw": "not-json"}
    parser.feed_line("data: line1")
    parser.feed_line("data: line2")
    multi = parser.feed_line("")
    assert multi is not None and multi.raw_data == "line1\nline2"


def test_sse_client_reads_stream_and_backoff_is_capped():
    class FakeStream:
        def __init__(self, lines):
            self.lines = lines
            self.closed = False

        def __iter__(self):
            return iter(self.lines)

        def close(self):
            self.closed = True

    class FakeHttp:
        def __init__(self):
            self.stream = FakeStream([
                b"event: run.started\n",
                b"data: {\"event\": \"run.started\", \"payload\": {\"stage\": \"prompt\"}}\n",
                b"\n",
            ])

        def open_sse(self, timeout=30.0):
            return self.stream

    http = FakeHttp()
    ring = sse_mod.EventRing(capacity=10)
    client = sse_mod.SSEClient(http, ring=ring)
    assert client.run_once() == 1
    assert [frame.event for frame in ring.frames()] == ["run.started"]
    assert http.stream.closed is True
    assert sse_mod.backoff_delay(0) == 1.0
    assert sse_mod.backoff_delay(5) == 30.0
    assert sse_mod.backoff_delay(50) == 30.0


# ── policy and HTTP ──────────────────────────────────────────────────────────


def test_policy_allowlist_is_exact_and_writes_require_confirmation():
    from gui.backend import main as backend
    server = {(row["method"], row["path"]) for row in backend.ROUTES.values()}
    allowed = set(policy.ALLOWED_ROUTES)
    # SSE is answered before the route table; every other call must be exact.
    assert allowed - server == {("GET", policy.SSE_PATH)}
    assert server & {("POST", "/api/v3/research/ask")} <= allowed
    for method, path in allowed:
        route = policy.route_for(method, path)
        if route.kind == "write":
            assert route.confirmation or route.path in {
                "/api/v3/research/ask"}  # ask always carries word:run
            assert policy.requires_confirmation(method, path)
        else:
            assert policy.requires_confirmation(method, path) == ""
    assert policy.route_for("POST", "/api/v3/research/ask").confirmation == "word:run"
    assert policy.route_for("POST", "/api/v3/research/apply").confirmation == "word:apply"
    assert policy.route_for("POST", "/api/v3/research/stop").confirmation == "word:stop"
    assert policy.is_secret_route("POST", "/api/v3/providers/records/key") is True
    assert policy.is_secret_route("POST", "/api/v3/research/ask") is False
    assert policy.confirmation_satisfied("word:stop", "stop")
    assert not policy.confirmation_satisfied("word:stop", "yes")
    assert policy.confirmation_satisfied("confirm", "yes")
    assert not policy.confirmation_satisfied("confirm", "nope")
    with pytest.raises(policy.PolicyError):
        policy.route_for("POST", "/api/v3/research/not-a-route")
    with pytest.raises(policy.PolicyError):
        policy.route_for("GET", "/api/v3/research/status?task_id=x")


def test_service_url_is_loopback_only():
    assert policy.validate_service_url("http://127.0.0.1:8593/") == "http://127.0.0.1:8593"
    assert policy.validate_service_url("http://localhost:9000") == "http://localhost:9000"
    assert policy.validate_service_url("http://[::1]:8593") == "http://[::1]:8593"
    for bad in ("http://example.com:8593", "ftp://127.0.0.1:8593",
                "http://user:pass@127.0.0.1:8593", "http://127.0.0.1:8593/path",
                "http://127.0.0.1:8593?x=1", ""):
        with pytest.raises(policy.PolicyError):
            policy.validate_service_url(bad)


def test_http_client_contract_codes_and_no_origin_header():
    responses = {
        ("POST", "/api/v3/research/ask"): (202, {
            "status": 202, "payload": {"task_id": "t-202", "status": "submitted"}}),
        ("POST", "/api/v3/research/apply"): (404, {
            "status": 404, "payload": {
                "task_id": "t-1", "status": "refused",
                "error": {"code": "E_SEQ_NOTHING_TO_APPLY", "message": "no winner"}}}),
    }
    transport, calls = _transport(responses)
    client = http_mod.HttpClient("http://127.0.0.1:8593", transport=transport)
    created = client.post("/api/v3/research/ask", {"task": "q", "mode": "swarm_solo"})
    assert created.status == 202 and created.ok
    assert created.data["task_id"] == "t-202"
    call = calls[-1]
    assert "Origin" not in call["headers"] and "origin" not in {
        key.lower() for key in call["headers"]}
    assert call["headers"]["Accept"] == "application/json"
    assert call["timeout"] == http_mod.DEFAULT_TIMEOUT
    assert json.loads(call["body"].decode())["task"] == "q"
    refused = client.post("/api/v3/research/apply", {"task_id": "t-1"})
    assert refused.status == 404 and not refused.ok
    outcome = model.apply_result_view({
        "status": refused.status, "data": refused.data, "ok": refused.ok,
        "error": refused.error, "fields": refused.fields,
        "reason": refused.reason, "message": refused.message,
        "disconnected": refused.disconnected})
    assert outcome["code"] == "E_SEQ_NOTHING_TO_APPLY"
    with pytest.raises(policy.PolicyError):
        client.get("/api/v3/not-allowlisted")
    assert http_mod.SSE_TIMEOUT == 30.0


def test_http_client_maps_409_400_503_403_and_transport_failures():
    responses = {
        ("POST", "/api/v3/research/ask"): (409, {
            "status": 409, "error": "run_active", "fields": ["holder-1"]}),
        ("POST", "/api/v3/research/plan"): (400, {
            "status": 400, "error": "validation_failed", "fields": ["question"]}),
        ("POST", "/api/v3/research/steer"): (503, {
            "status": 503, "error": "spawn_failed", "fields": ["disk full"]}),
        ("GET", "/api/v3/research/status"): (403, {
            "status": 403, "error": "origin_rejected", "message": "loopback only"}),
        ("GET", "/api/v3/runs/status"): (200, b"{not json"),
        ("GET", "/api/v3/runtime/status"): socket.timeout("slow"),
        ("GET", "/api/v3/run-contract"): urllib.error.URLError("refused"),
        ("GET", "/api/v3/research/modes"): (200, {
            "status": 200, "payload": {"default": "swarm_convergence", "modes": []}}),
    }
    transport, _calls = _transport(responses)
    client = http_mod.HttpClient("http://127.0.0.1:8593", transport=transport)
    active = client.post("/api/v3/research/ask", {"task": "q"})
    assert active.status == 409 and active.error == "run_active"
    assert active.fields == ["holder-1"]
    assert model.ask_result_view(active.as_dict())["lock_holder"] == "holder-1"
    bad = client.post("/api/v3/research/plan", {"question": ""})
    assert bad.status == 400 and bad.fields == ["question"]
    spawn = client.post("/api/v3/research/steer", {"task_id": "t"})
    assert spawn.status == 503 and model.ask_result_view(spawn.as_dict())["retry"] is False
    forbidden = client.get("/api/v3/research/status")
    assert forbidden.status == 403 and forbidden.error == "origin_rejected"
    malformed = client.get("/api/v3/runs/status")
    assert malformed.status == 200 and malformed.error == "invalid_json"
    timed = client.get("/api/v3/runtime/status")
    assert timed.disconnected and timed.error == "timeout"
    unreachable = client.get("/api/v3/run-contract")
    assert unreachable.disconnected and unreachable.error == "unreachable"
    modes = client.get("/api/v3/research/modes")
    assert modes.ok and modes.data["default"] == "swarm_convergence"


def test_redirect_handler_refuses_non_loopback():
    import urllib.request
    from urllib.parse import urlparse
    handler = http_mod.LoopbackRedirectHandler()
    req = urllib.request.Request("http://127.0.0.1:8593/x")
    with pytest.raises(urllib.error.URLError):
        handler.redirect_request(req, None, 302, "Found", {}, "http://example.com/x")
    # A loopback redirect is delegated to stdlib and does not hit the refusal.
    try:
        handler.redirect_request(req, None, 302, "Found", {}, "http://127.0.0.1:8593/y")
    except Exception as exc:  # stdlib needs a real fp/headers; refusal must not be ours
        assert "non-loopback" not in str(exc)


def test_facade_fixture_is_read_only_for_writes_and_deterministic():
    facade = runtime_mod.ServiceFacade(fixture=fixtures.build_fixture("convergence"),
                                       fixture_name="convergence")
    result = facade.post("/api/v3/research/ask", {"task": "q"})
    assert result.status == 409 and result.error == "mock_read_only"
    assert not result.ok
    preview = facade.post("/api/v3/research/plan", {"question": "q"})
    assert preview.ok and preview.data["plan"]["question"]
    first = facade.read_payloads("runs")
    second = facade.read_payloads("runs")
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


def test_poll_cadence_and_rate_limiter_bounds():
    cadence = runtime_mod.PollCadence()
    assert cadence.runtime_interval(True) == 2.0
    assert cadence.runtime_interval(False) == 10.0
    assert cadence.read_interval(True) == 5.0
    assert cadence.read_interval(False) == 30.0
    assert cadence.metadata_interval() == 30.0
    clock = [0.0]
    slept = []

    def sleep(seconds):
        slept.append(seconds)
        clock[0] += seconds

    limiter = runtime_mod.RateLimiter(max_per_second=10.0, clock=lambda: clock[0],
                                      sleep=sleep)
    assert limiter.acquire() == 0.0
    delay = limiter.acquire()
    assert delay == pytest.approx(0.1)
    assert limiter.total == 2


def test_live_read_payloads_names_disconnected_and_route_errors():
    transport, _calls = _transport({
        ("GET", "/api/v3/run-contract"): urllib.error.URLError("refused"),
    })
    client = http_mod.HttpClient("http://127.0.0.1:8593", transport=transport)
    facade = runtime_mod.ServiceFacade(client=client, service=client.service)
    payloads = facade.read_payloads("research")
    assert payloads["disconnected"] is True
    assert payloads["errors"]["/api/v3/research/status"] == "unreachable"
    # A non-disconnected read error is named per route instead of fabricating data.
    transport2, _ = _transport({
        ("GET", "/api/v3/run-contract"): (200, {"status": 200, "payload": {
            "schema": "peerforge-run-contract/1", "states": {}, "aliases": {}}}),
        ("GET", "/api/v3/research/modes"): (500, {"status": 500, "error": "boom"}),
        ("GET", "/api/v3/research/status"): (200, {"status": 200, "payload": {
            "phase": "completed", "session": "t1"}}),
        ("GET", "/api/v3/runtime/status"): (200, {"status": 200, "payload": {
            "runtime": {"units": []}}}),
        ("GET", "/api/v3/runs/status"): (200, {"status": 200, "payload": {
            "recent": [], "last_run": None}}),
        ("GET", "/api/v3/settings/config"): (200, {"status": 200, "payload": {
            "values": {}}}),
        ("GET", "/api/v3/part311/budget"): (200, {"status": 200, "payload": {}}),
    })
    client2 = http_mod.HttpClient("http://127.0.0.1:8593", transport=transport2)
    facade2 = runtime_mod.ServiceFacade(client=client2, service=client2.service)
    payloads2 = facade2.read_payloads("research")
    assert not payloads2.get("disconnected")
    assert "boom" in payloads2["errors"]["/api/v3/research/modes"]
    assert payloads2["research"]["session"] == "t1"


# ── source-level invariants ──────────────────────────────────────────────────


def test_source_has_no_engine_imports_no_process_signals_no_file_writes():
    forbidden_signal_attrs = {"SIGTERM", "SIGKILL", "SIGINT", "SIGQUIT", "SIGUSR1",
                              "SIGUSR2", "kill", "killpg"}
    for path in TUI_DIR.rglob("*.py"):
        if path.name == "primitives.py":
            # The vendored shared stdlib primitives own the bounded subprocess
            # and process-group cleanup helpers (run_bounded) used nowhere else
            # in the client; every product module stays clean.
            continue
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not (alias.name == "adverge"
                                or alias.name.startswith("adverge.")), (path, alias.name)
                    assert alias.name not in ("subprocess", "multiprocessing"), (path, alias.name)
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                assert not (module == "adverge" or module.startswith("adverge.")), (path, module)
                assert module not in ("subprocess", "multiprocessing"), (path, module)
            elif isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Name):
                    assert func.id != "open", ("direct file open in TUI", path)
                if isinstance(func, ast.Attribute):
                    if isinstance(func.value, ast.Name) and func.value.id in ("os", "signal"):
                        assert func.attr not in forbidden_signal_attrs, (path, func.attr)
                    assert func.attr not in ("write_text", "write_bytes", "unlink",
                                             "remove", "kill", "killpg"), (path, func.attr)
                    if func.attr == "open" and isinstance(func.value, ast.Name):
                        assert func.value.id == "self", ("direct file open", path)
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                if node.value.id == "signal":
                    assert node.attr in ("signal", "getsignal", "SIGWINCH"), (
                        path, node.attr)
                    assert path.name == "app.py", ("signal use outside app.py", path)


def test_policy_redacts_secret_shaped_values():
    payload = {"api_key": "sk-" + "abcdefgh12345678", "nested": {"token": "tok"},
               "message": "Authorization: Bearer abcdefgh12345678",
               "safe": "plain"}
    redacted = policy.redact_value(payload)
    assert redacted["api_key"] == "[redacted]"
    assert redacted["nested"]["token"] == "[redacted]"
    assert "abcdefgh" not in redacted["message"]
    assert redacted["safe"] == "plain"


# ── snapshots ────────────────────────────────────────────────────────────────


def _assert_lines(text, width, height):
    lines = text.splitlines()
    assert len(lines) == height, (len(lines), height, text[:200])
    for line in lines:
        assert "\x1b" not in line
        assert render.display_width(line) == width, (
            render.display_width(line), width, repr(line))


def test_once_snapshot_convergence_at_80x24_and_120x40():
    payloads = fixtures.build_fixture("convergence")
    small = snapshot.render_once(payloads, destination="research",
                                 width=80, height=24)
    _assert_lines(small, 80, 24)
    assert "RoundDashboard" in small
    assert "RoundDashboard" in small and "run:running" in small
    assert "[running]" in small and "question:" in small
    assert "MODE swarm_convergence" in small
    assert "context:field/12 wells" in small
    assert "spend:$0.42" in small
    large = snapshot.render_once(payloads, destination="research",
                                 width=120, height=40)
    _assert_lines(large, 120, 40)
    assert "Inspector" not in large
    assert "─ prompt" in large
    assert "next: [Tab]" in large
    inspected = snapshot.render_once(payloads, destination="research",
                                     width=120, height=40,
                                     inspector_toggle=True)
    assert "Inspector" in inspected
    assert "Next step" in inspected
    assert "source: /api/v3/research/status" in inspected
    # deterministic
    assert small == snapshot.render_once(payloads, destination="research",
                                         width=80, height=24)


def test_once_snapshots_chain_phases_and_refusals():
    sequential = snapshot.render_once(fixtures.build_fixture("sequential"),
                                      destination="runs", width=120, height=40)
    _assert_lines(sequential, 120, 40)
    assert "ChainView (swarm_sequential)" in sequential
    assert "alpha" in sequential and "beta" in sequential and "gamma" in sequential
    assert "winner: step-2" in sequential
    assert "confirmation: apply" in sequential
    assert "activity" in sequential and "[thinking]" not in sequential.lower()

    refused = snapshot.render_once(fixtures.build_fixture("sequential_refusal"),
                                   destination="runs", width=120, height=40)
    _assert_lines(refused, 120, 40)
    assert "E_SEQ_NOTHING_TO_APPLY" in refused

    phased = snapshot.render_once(fixtures.build_fixture("phased"),
                                  destination="runs", width=120, height=40)
    _assert_lines(phased, 120, 40)
    assert "PhaseTimeline (swarm_phased)" in phased
    for label in ("Exploration passes", "Coupled team", "Independent judge",
                  "Final decision"):
        assert label in phased
    assert "verdict: ACCEPT" in phased

    unported = snapshot.render_once(fixtures.build_fixture("unported"),
                                    destination="runs", width=100, height=32)
    _assert_lines(unported, 100, 32)
    assert "MODE_NOT_PORTED" in unported
    assert "swarm_batch" in unported
    assert "supported modes: swarm_solo" in unported
    assert "RoundDashboard" not in unported

    unknown = snapshot.render_once(fixtures.build_fixture("unknown_mode"),
                                   destination="runs", width=100, height=32)
    assert "UNKNOWN_MODE" in unknown
    assert "No generic rounds view" in unknown


def test_tasktree_lane_and_switching_modes_never_breaks_the_view():
    tasktree = model.build_run_view(fixtures.build_fixture("tasktree"))
    assert tasktree["mode_lane"]["kind"] == "tree"
    assert tasktree["task_tree"]["progress"]["landed"] == 3
    assert tasktree["helpers"] == ["opencode", "hermes"]
    rendered = snapshot.render_once(fixtures.build_fixture("tasktree"),
                                    destination="runs", width=120, height=40)
    _assert_lines(rendered, 120, 40)
    assert "TaskTreeView (swarm_tasktree)" in rendered
    assert "landed: 3/4" in rendered
    assert "pi" in rendered and "hermes" in rendered

    # Changing the swarm mode switches to that mode's own lane; task-tree
    # payload fields left beside it must neither crash nor leak into the view.
    for mode, expected in (("swarm_convergence", "rounds"),
                           ("swarm_phased", "phased"),
                           ("swarm_sequential", "chain")):
        payloads = fixtures.build_fixture("tasktree")
        payloads["research"]["mode"] = mode
        view = model.build_run_view(payloads)
        assert view["mode_lane"]["kind"] == expected
        text = snapshot.render_once(payloads, destination="runs",
                                    width=120, height=40)
        _assert_lines(text, 120, 40)
        assert "TaskTreeView" not in text

    # The generic rounds lane follows the selected mode's real phase plan, not
    # a fixed convergence string: Solo has no critique/revise, Relay no
    # critique/revise, Convergence has all four.
    for mode, expected, absent in (
        ("swarm_solo", "GENERATE → VERIFY", "GENERATE → CRITIQUE"),
        ("swarm_relay", "GENERATE → VERIFY", "GENERATE → CRITIQUE"),
        ("swarm_convergence", "GENERATE → CRITIQUE → REVISE → VERIFY", None),
    ):
        payloads = fixtures.build_fixture("convergence")
        payloads["research"]["mode"] = mode
        payloads["research"].pop("round_phase", None)
        text = snapshot.render_once(payloads, destination="runs",
                                    width=120, height=40)
        assert expected in text
        if absent is not None:
            assert absent not in text

    # Task Tree lane with no task_tree/coordination says so instead of crash.
    missing = fixtures.build_fixture("tasktree")
    missing["research"].pop("task_tree", None)
    missing["research"].pop("coordination", None)
    text = snapshot.render_once(missing, destination="runs",
                                width=120, height=40)
    assert "task tree: not reported" in text

    # Other modes that coordinate through the tree expose only coordination:
    # the lane still shows its recorded root/progress.
    coordinated = fixtures.build_fixture("tasktree")
    coordinated["research"].pop("task_tree", None)
    view = model.build_run_view(coordinated)
    assert view["task_tree"]["source"] == "coordination"
    text = snapshot.render_once(coordinated, destination="runs",
                                width=120, height=40)
    assert "source: coordination summary" in text
    assert "landed: 3/4" in text


def test_once_snapshot_disconnected_is_honest_and_all_destinations_render():
    disconnected = snapshot.render_once(fixtures.build_fixture("disconnected"),
                                        destination="research", width=80, height=24)
    _assert_lines(disconnected, 80, 24)
    assert "http://127.0.0.1:8593" in disconnected
    assert "disconnected" in disconnected.lower()
    assert "Retry" in disconnected
    assert "run:unknown" in disconnected
    assert "agents:unknown" in disconnected
    assert "queue:unknown" in disconnected
    assert "spend:not reported" in disconnected

    for destination in screens.DESTINATION_NAMES:
        for width, height in ((80, 24), (120, 40)):
            text = snapshot.render_once(fixtures.build_fixture("convergence"),
                                        destination=destination,
                                        width=width, height=height)
            _assert_lines(text, width, height)
            text2 = snapshot.render_once(fixtures.build_fixture("phased"),
                                         destination=destination,
                                         width=width, height=height)
            _assert_lines(text2, width, height)
            disc = snapshot.render_once(fixtures.build_fixture("disconnected"),
                                        destination=destination,
                                        width=width, height=height)
            _assert_lines(disc, width, height)


def test_once_cli_warns_below_minimum_and_never_emits_ansi(capsys):
    rc = tui_main(["--once", "--fixture", "convergence", "--width", "60",
                   "--height", "20"])
    out = capsys.readouterr()
    assert rc == 0
    assert "below 80x24" in out.err
    assert "\x1b" not in out.out
    lines = out.out.splitlines()
    assert len(lines) == 20
    assert all(render.display_width(line) == 60 for line in lines)


def test_unicode_is_cell_safe_and_never_breaks_borders():
    payloads = fixtures.build_fixture("convergence")
    payloads["library_reports"]["reports"][0]["title"] = (
        "日本語のタイトル — 长标题测试 emoji 🧪 and accents ééé")
    payloads["logs"]["lines"] = ["ログ行 " * 20, "emoji 🧪" * 20]
    text = snapshot.render_once(payloads, destination="library",
                                width=80, height=24)
    _assert_lines(text, 80, 24)
    screen = {
        "destination": "library",
        "context": {"title": "Title 日本語", "left": "左" * 60, "right": "右" * 60},
        "rail": screens._rail("library"),
        "focus_title": "Focus 日本語 🧪",
        "focus_lines": ["コンテンツ" * 20, "🧪" * 40],
        "inspector_title": "Inspector",
        "inspector_lines": ["詳細" * 30],
        "bottom_lines": ["状態: " + "日本語" * 30],
        "overlay": {"title": "Overlay 日本語", "lines": ["本文" * 30]},
    }
    lines = render.render_screen(screen, 80, 24)
    assert len(lines) == 24
    for line in lines:
        assert render.display_width(line) == 80
    # Full detail remains in the wrapped markdown available to overlays.
    wrapped = render.wrap_markdown("# 日本語の見出し\n\n" + "長い行" * 30, 20)
    assert all(render.display_width(row) <= 20 for row in wrapped)
    assert any("日本語の見出し" in row for row in wrapped)


# ── interactive edge handling / keyboard / secret ───────────────────────────


def test_non_tty_and_small_terminal_are_refused_with_reason(capsys, monkeypatch):
    args = type("Args", (), {"service": "http://127.0.0.1:8593",
                             "fixture": "convergence", "mock": True,
                             "destination": "research", "attach_run": None,
                             "interval": None, "no_color": True})()
    rc = tui_app.run_interactive(args, tty_in=False, tty_out=False)
    err = capsys.readouterr().err
    assert rc == 1 and "requires a TTY" in err
    rc = tui_app.run_interactive(args, tty_in=True, tty_out=True,
                                 size_fn=lambda: (70, 20))
    err = capsys.readouterr().err
    assert rc == 1 and "70x20" in err and "80x24" in err
    assert tui_app.terminal_ok(80, 24)
    assert not tui_app.terminal_ok(79, 24)
    assert not tui_app.terminal_ok(80, 23)


def test_resize_handler_install_restore_and_consume():
    events = []

    class FakeSignal:
        SIGWINCH = 28

        @staticmethod
        def getsignal(signum):
            events.append(("get", signum))
            return "previous"

        @staticmethod
        def signal(signum, handler):
            events.append(("set", signum, handler))

    resize = tui_app.ResizeState()
    previous = tui_app.install_resize_handler(resize, FakeSignal)
    assert previous == "previous"
    assert ("set", 28, resize.handle) in events
    resize.handle(28, None)
    assert resize.consume() is True
    assert resize.consume() is False
    tui_app.restore_resize_handler(previous, FakeSignal)
    assert ("set", 28, "previous") in events


def test_terminal_guard_restores_on_exception():
    calls = []

    class FakeStdscr:
        def keypad(self, flag):
            calls.append(("keypad", flag))

        def timeout(self, ms):
            calls.append(("timeout", ms))

    class FakeCurses:
        def __init__(self):
            self.stdscr = FakeStdscr()

        def initscr(self):
            calls.append(("initscr",))
            return self.stdscr

        def noecho(self):
            calls.append(("noecho",))

        def cbreak(self):
            calls.append(("cbreak",))

        def nocbreak(self):
            calls.append(("nocbreak",))

        def endwin(self):
            calls.append(("endwin",))

    with pytest.raises(RuntimeError):
        with tui_app.TerminalGuard(FakeCurses()) as stdscr:
            assert stdscr is not None
            raise RuntimeError("boom")
    assert ("endwin",) in calls


def test_curses_loop_exits_cleanly_on_q_and_restores():
    calls = []

    class Stdscr:
        def __init__(self):
            self.keys = [3]

        def keypad(self, flag):
            calls.append(("keypad", flag))

        def timeout(self, ms):
            calls.append(("timeout", ms))

        def erase(self):
            pass

        def addnstr(self, *args):
            pass

        def refresh(self):
            pass

        def getch(self):
            return self.keys.pop(0) if self.keys else 3

    class FakeCurses:
        KEY_UP = 1000
        KEY_DOWN = 1001
        KEY_ENTER = 1002
        KEY_BACKSPACE = 1003
        COLOR_CYAN = 1
        COLOR_GREEN = 2
        COLOR_YELLOW = 3
        COLOR_RED = 4
        COLOR_BLUE = 5
        COLOR_BLACK = 6

        def __init__(self):
            self.stdscr = Stdscr()

        def initscr(self):
            return self.stdscr

        def noecho(self):
            pass

        def cbreak(self):
            pass

        def nocbreak(self):
            pass

        def endwin(self):
            calls.append(("endwin",))

        def has_colors(self):
            return False

        def curs_set(self, value):
            calls.append(("curs_set", value))

    args = type("Args", (), {"service": "http://127.0.0.1:8593",
                             "fixture": "convergence", "mock": True,
                             "destination": "research", "attach_run": None,
                             "interval": None, "no_color": True})()
    rc = tui_app.run_interactive(args, tty_in=True, tty_out=True,
                                 size_fn=lambda: (80, 24),
                                 curses_module=FakeCurses())
    assert rc == 0
    assert ("endwin",) in calls


def test_app_keyboard_navigation_composer_plan_confirmation_and_filter():
    facade = runtime_mod.ServiceFacade(fixture=fixtures.build_fixture("convergence"),
                                       fixture_name="convergence")
    app = tui_app.App(facade, "http://127.0.0.1:8593", fixture="convergence")
    app.initial_load()
    app.handle_key("2")
    assert app.destination == "runs"
    app.handle_key("1")
    assert app.destination == "research"
    app.handle_key("?")
    assert app.overlay_kind == "help"
    app.handle_key("ESC")
    assert app.overlay_kind is None
    app.handle_key(":")
    assert app.overlay_kind == "palette"
    app.handle_key("ENTER")  # first palette command is Research
    assert app.overlay_kind is None and app.destination == "research"
    app.handle_key("e")
    assert app.editing_composer
    for ch in "Does sleep help memory?":
        app.handle_key(ch)
    assert app.draft == "Does sleep help memory?"
    app.handle_key("ESC")
    assert not app.editing_composer and app.draft == "Does sleep help memory?"
    app.handle_key("ENTER")  # plan preview (fixture provides preview)
    assert app.overlay_kind == "plan"
    assert "Plan preview" in "\n".join(app.render_lines(80, 24))
    app.handle_key("ENTER")  # approval prompt requires word:run
    assert app.overlay_kind == "confirm"
    app.handle_key("ENTER")  # empty token rejected
    assert app.overlay_kind == "confirm"
    assert "token mismatch" in app.message
    for ch in "run":
        app.handle_key(ch)
    app.handle_key("ENTER")
    # Fixture is read-only: the write is refused by name, draft is preserved.
    assert app.overlay_kind is None
    assert "mock_read_only" in app.message
    assert app.draft == "Does sleep help memory?"

    # Stop requires the typed word `stop`.
    app.handle_key("x")
    assert app.overlay_kind == "confirm"
    for ch in "yes":
        app.handle_key(ch)
    app.handle_key("ENTER")
    assert app.overlay_kind == "confirm"
    for _ in range(3):
        app.handle_key("BACKSPACE")
    for ch in "stop":
        app.handle_key(ch)
    app.handle_key("ENTER")
    assert app.overlay_kind is None
    assert "mock_read_only" in app.message

    # Filter input applies to the Runs list.
    app.handle_key("/")
    assert app.overlay_kind == "input"
    for ch in "older":
        app.handle_key(ch)
    app.handle_key("ENTER")
    assert app.filter_text == "older"
    app.destination = "runs"
    filtered = app.build_screen(80, 24)
    assert "older-run" in "\n".join(filtered["focus_lines"]) or \
        "older" in "\n".join(filtered["focus_lines"])
    assert "swarm-convergence" not in "\n".join(filtered["focus_lines"])

    # Every destination/build at min and recommended size is exact.
    for destination in screens.DESTINATION_NAMES:
        app.destination = destination
        for width, height in ((80, 24), (120, 40)):
            lines = app.render_lines(width, height)
            assert len(lines) == height
            assert all(render.display_width(line) == width for line in lines)


def test_app_hidden_provider_key_input_is_never_echoed_or_retained():
    facade = runtime_mod.ServiceFacade(fixture=fixtures.build_fixture("convergence"),
                                       fixture_name="convergence")
    app = tui_app.App(facade, "http://127.0.0.1:8593", fixture="convergence")
    app.initial_load()
    app.switch_destination("settings")
    app.handle_key("K")
    assert app.overlay_kind == "input"
    # accept default provider id (remote) and move to hidden key input
    app.handle_key("ENTER")
    assert app.overlay_kind == "secret_input"
    secret = "sk-" + "super-secret-value-12345"
    for ch in secret:
        app.handle_key(ch)
    rendered = "\n".join(app.render_lines(120, 40))
    assert secret not in rendered
    assert "•" in rendered
    app.handle_key("ENTER")  # opens confirmation without echoing
    assert app.overlay_kind == "confirm"
    rendered = "\n".join(app.render_lines(120, 40))
    assert secret not in rendered
    app.handle_key("y")
    app.handle_key("ENTER")
    # The fixture refuses the write; the secret is still never in message/state.
    assert app.overlay_kind is None
    assert secret not in app.message
    assert secret not in repr(app.overlay_meta)
    assert secret not in repr(app.overlay)
    assert "mock_read_only" in app.message


def test_cli_entry_via_peerforge_delegates():
    from peerforge import cli as peerforge_cli
    parser = peerforge_cli.build_parser()
    args = parser.parse_args(["tui", "--once", "--fixture", "sequential",
                              "--destination", "runs", "--width", "120",
                              "--height", "40"])
    assert args.func is peerforge_cli.cmd_tui
    assert args.tui_fixture == "sequential"
    assert args.tui_once is True


def test_prompt_first_typing_clears_and_slash_commands():
    facade = runtime_mod.ServiceFacade(
        fixture=fixtures.build_fixture("convergence"),
        fixture_name="convergence")
    app = tui_app.App(facade, "http://127.0.0.1:8593", fixture="convergence")
    app.initial_load()
    app.prompt_focused = True
    app._begin_composer_edit()
    app.handle_key("h")
    app.handle_key("i")
    assert app.draft == "hi"
    app.handle_key("ESC")
    assert app.draft == "" and app.editing_composer is True
    app.handle_key(":")
    assert app.overlay_kind == "palette"
    app.handle_key("ESC")
    for ch in "/runs":
        app.handle_key(ch)
    app.handle_key("ENTER")
    assert app.destination == "runs"
    assert app.draft == ""
    app.handle_key("x")
    assert app.draft == "x" and app.editing_composer is True
