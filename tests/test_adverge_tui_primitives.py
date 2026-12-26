"""Deterministic tests for the Ante-inspired TUI primitives integration.

Covers composer readline/paste/history/@ completion and slash commands,
permission modes/numbered approvals/previews/redaction, persisted session
journal resume/damage/fork/rewind/clear/rollover, context/compaction telemetry,
fullscreen/transcript/OSC52/attention/debounced rendering, adaptive polling,
the bounded subprocess primitive, and CLI/launcher flag pass-through. Every
test uses fixtures, fake transports or an isolated temp state root.
"""
from __future__ import annotations

import base64
import copy
import json
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from adverge_tui import app as tui_app
from adverge_tui import fixtures, policy, primitives, session as session_mod, snapshot
from adverge_tui.__main__ import main as tui_main
from adverge_tui.client import http as http_mod
from adverge_tui.client import runtime as runtime_mod
from adverge_tui.client import sse as sse_mod
from adverge_tui.views import screens
from adverge_tui.widgets import render

SERVICE = "http://127.0.0.1:8593"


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
        calls.append({"method": method, "path": path,
                      "headers": dict(headers), "body": parsed,
                      "timeout": timeout})
        value = responses.get((method, path))
        if value is None:
            value = responses.get(path)
        if value is None:
            value = (404, {"status": 404, "error": "not_found"})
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


def _envelope(payload):
    return {"status": 200, "payload": payload}


def _live_app(overrides=None, *, destination="research", session_store=None,
              attention=False):
    payloads = fixtures.build_fixture("convergence")
    responses = {}
    for (method, path), key in runtime_mod.FIXTURE_PATH_KEYS.items():
        if key in payloads:
            responses[(method, path)] = (200, _envelope(payloads[key]))
    if overrides:
        responses.update(overrides)
    transport, calls = _transport(responses)
    client = http_mod.HttpClient(SERVICE, transport=transport)
    limiter = runtime_mod.RateLimiter(max_per_second=1e9, clock=lambda: 0.0,
                                      sleep=lambda _s: None)
    facade = runtime_mod.ServiceFacade(client=client, service=client.service,
                                       limiter=limiter)
    app = tui_app.App(facade, client.service, destination=destination,
                      session_store=session_store, attention=attention)
    app.initial_load()
    return app, calls, responses


def _fixture_app(**kwargs):
    facade = runtime_mod.ServiceFacade(fixture=fixtures.build_fixture("convergence"),
                                       fixture_name="convergence")
    app = tui_app.App(facade, SERVICE, fixture="convergence", **kwargs)
    app.initial_load()
    return app


def _type(app, text):
    for ch in text:
        app.handle_key(ch)


def _paste_bytes(text):
    return list(b"\x1b[200~" + text.encode("utf-8") + b"\x1b[201~")


# ── composer / readline / paste / key grammar ──────────────────────────────


def test_composer_readline_editing_history_multiline_and_undo():
    app = _fixture_app()
    app.handle_key("e")
    assert app.editing_composer
    _type(app, "alpha beta gamma")
    assert app.draft == "alpha beta gamma"

    # Ctrl-A / Ctrl-E, Alt-b / Alt-f and readline kills/yanks.
    app.handle_key("\x01")  # Ctrl-A home
    _type(app, ">")
    assert app.draft == ">alpha beta gamma"
    app.handle_key("\x05")  # Ctrl-E end
    _type(app, "!")
    assert app.draft == ">alpha beta gamma!"
    app.handle_key("\x1bb")  # Alt-b previous word
    _type(app, "X")
    assert app.draft == ">alpha beta Xgamma!"
    app.handle_key("\x17")  # Ctrl-W kills previous word
    assert app.draft == ">alpha beta gamma!"
    app.handle_key("\x19")  # Ctrl-Y yanks it back
    assert app.draft == ">alpha beta Xgamma!"
    app.handle_key("\x01")  # home
    app.handle_key("\x0b")  # Ctrl-K kill to end
    assert app.draft == ""
    app.handle_key("\x19")  # yank full line back
    assert app.draft == ">alpha beta Xgamma!"
    app.handle_key("\x15")  # Ctrl-U kill to start
    assert app.draft == ""
    app.handle_key("\x19")
    assert app.draft == ">alpha beta Xgamma!"
    app.handle_key("\x1a")  # Ctrl-Z undo
    assert app.draft != ">alpha beta Xgamma!"
    app.handle_key("ALT_Z")  # redo
    assert app.draft == ">alpha beta Xgamma!"

    # Multiline Alt-Enter keeps the newline in the draft.
    app.handle_key("ESC")
    assert not app.editing_composer
    app.editing_composer = False
    app.draft = "line one"
    app._begin_composer_edit()
    app.handle_key("ALT_ENTER")
    _type(app, "line two")
    assert app.draft == "line one\nline two"
    app.handle_key("ESC")
    assert app.draft == "line one\nline two"

    # History: submitting remembers the expanded draft; Up/Down recalls it.
    app._begin_composer_edit()
    app.handle_key("ENTER")  # previews plan (never launches)
    assert app.overlay_kind == "plan"
    app.handle_key("ESC")
    app.draft = ""
    app._begin_composer_edit()
    app.handle_key("UP")
    assert app.draft == "line one\nline two"
    app.handle_key("DOWN")
    assert app.draft == ""
    app.handle_key("ESC")


def test_composer_paste_collapse_and_expand_and_overlay_readline():
    app = _fixture_app()
    app.handle_key("e")
    big = "one\ntwo\nthree\nfour\nfive\nsix"
    app.handle_paste(big)
    assert "[Pasted text #1" in app.draft
    assert app.composer.expanded_text() == big
    app.handle_key("ENTER")
    assert app.overlay_kind == "plan"
    assert app.draft == big
    app.handle_key("ESC")

    # A multi-line string passed as a key is treated as a paste.
    app._begin_composer_edit()
    app.draft = ""
    app._sync_composer_from_draft()
    app.handle_key("a\nb\nc\nd\ne\nf")
    assert "[Pasted text #" in app.draft
    app.handle_key("ESC")

    # Overlay input uses the same LineEditor readline keys.
    app.handle_key("/")  # base filter input
    assert app.overlay_kind == "input"
    _type(app, "hello world")
    assert app.overlay_input == "hello world"
    app.handle_key("\x17")  # Ctrl-W kill previous word
    assert app.overlay_input == "hello "
    app.handle_key("\x01")  # Ctrl-A
    _type(app, "X")
    assert app.overlay_input == "Xhello "
    app.handle_key("\x05")  # Ctrl-E
    _type(app, "Y")
    assert app.overlay_input == "Xhello Y"
    app.handle_key("\x15")  # Ctrl-U kill to start
    assert app.overlay_input == ""
    _type(app, "older")
    app.handle_key("ENTER")
    assert app.filter_text == "older"


def test_slash_commands_and_context_completion():
    app = _fixture_app()
    app.handle_key(":")
    assert app.overlay_kind == "palette"
    app.handle_key("/")
    assert app.palette_slash
    _type(app, "context")
    assert "/context" in "\n".join(app.render_lines(120, 40))
    app.handle_key("ENTER")
    assert app.overlay_kind == "context"
    assert "Context / compaction" in "\n".join(app.render_lines(120, 40))
    assert app.session_store.events[-1]["type"] == "context_panel"
    app.handle_key("ESC")

    assert app.run_slash_command("/permissions") is True
    assert app.permission_mode == "auto_safe"
    assert app.run_slash_command("/permissions read_only") is True
    assert app.permission_mode == "read_only"
    assert app.run_slash_command("/permissions bogus") is False
    assert "must be read_only" in app.message
    assert app.run_slash_command("/permissions auto_safe") is True
    assert app.run_slash_command("/nope") is False
    assert "unknown slash command" in app.message

    # @ completion uses service-known context tokens and Tab cycles/accepts.
    app.switch_destination("research")
    app.handle_key("e")
    app.draft = ""
    app._sync_composer_from_draft()
    _type(app, "check @mode:sw")
    assert app.completion_candidates
    assert all(item.startswith("@mode:sw") for item in app.completion_candidates)
    app.handle_key("TAB")
    assert app.draft.startswith("check @mode:swarm_")
    assert app.overlay_kind is None  # completion never submits
    app.handle_key("ESC")


# ── permission modes / approval prompt / preview redaction ─────────────────


def test_permission_modes_approvals_deny_feedback_and_preview_redaction(tmp_path):
    store = session_mod.SessionStore(tmp_path, session_id="perm")
    app, calls, _ = _live_app({
        ("POST", "/api/v3/research/export"): (200, _envelope({
            "path": "/tmp/report.md", "bytes": 12})),
        ("POST", "/api/v3/settings/workspace/use-user"): (200, _envelope({
            "saved": True, "badge": "User data"})),
    }, session_store=store)

    # Previews are redacted and Tab toggles them.
    secret = "sk-" + "previewsecret12345"
    app.open_confirm("Secret action", ["line one"], "confirm", "steer",
                     {"api_key": secret,
                      "header": "Authorization: Bearer abcdefgh12345678"})
    approval = app.overlay_meta["approval"]
    assert approval.preview
    assert secret not in approval.preview
    assert "abcdefgh12345678" not in approval.preview
    assert "[redacted]" in approval.preview
    app.handle_key("TAB")
    rendered = "\n".join(app.render_lines(120, 40))
    assert "Preview (redacted" in rendered
    assert secret not in rendered
    app.handle_key("TAB")
    assert "Preview (redacted" not in "\n".join(app.overlay["lines"])
    app.handle_key("ESC")

    # Deny with feedback never executes and redacts secret-shaped reasons.
    before = len(calls)
    app.open_confirm("Deny test", ["line"], "confirm", "steer", {"instruction": "x"})
    app.handle_key("5")
    assert app.overlay_meta.get("feedback_mode") is True
    _type(app, "token=supersecret123")
    app.handle_key("ENTER")
    assert app.overlay_kind is None
    assert app.last_denial["choice"] == "deny_feedback"
    assert "supersecret123" not in app.message
    assert "denied: steer" in app.message
    assert len(calls) == before
    assert any(event.get("type") == "approval_decision"
               and event.get("decision") == "deny_feedback"
               for event in store.events)

    # Numbered deny 4 closes without a write.
    app.open_confirm("Deny test 2", ["line"], "confirm", "steer", {})
    app.handle_key("4")
    assert app.overlay_kind is None
    assert app.last_denial["choice"] == "deny"
    assert len(calls) == before

    # Numbered allow-once executes a confirm-rule action immediately.
    app._run_palette_command("export")
    app.handle_key("ENTER")  # prefilled md -> approval confirm
    assert app.overlay_kind == "confirm"
    app.handle_key("1")
    exports = [c for c in calls if c["path"] == "/api/v3/research/export"]
    assert len(exports) == 1
    assert app.overlay_kind is None
    first_exports = len(exports)

    # Numbered allow-session records the grant and skips the next prompt.
    app._run_palette_command("export")
    app.handle_key("ENTER")
    assert app.overlay_kind == "confirm"
    app.handle_key("2")
    assert "export" in app.permissions.session_grants
    app._run_palette_command("export")
    app.handle_key("ENTER")  # auto-allowed by session grant
    assert app.overlay_kind is None
    assert len([c for c in calls
                if c["path"] == "/api/v3/research/export"]) == first_exports + 2

    # Numbered allow-always persists under the user state root (temp here).
    app._run_palette_command("final_save")
    app.handle_key("ENTER")
    assert app.overlay_kind == "confirm"
    app.handle_key("3")
    assert app.overlay_kind is None
    perms_file = tmp_path / "permissions.json"
    assert perms_file.exists()
    perms_payload = json.loads(perms_file.read_text(encoding="utf-8"))
    assert "final_save" in perms_payload["always_grants"]
    assert secret not in perms_file.read_text(encoding="utf-8")

    # Read-only mode blocks writes before any confirmation or POST.
    assert app.set_permission_mode("read_only")
    before_x = len(calls)
    app.handle_key("x")  # stop flow
    assert app.overlay_kind is None
    assert "permission mode read_only blocked stop" in app.message
    assert len(calls) == before_x
    app.run_slash_command("/permissions confirm")


def test_destructive_approvals_cannot_be_always_allowed_and_word_tokens_stay(tmp_path):
    store = session_mod.SessionStore(tmp_path, session_id="destructive")
    app, calls, _ = _live_app({
        ("POST", "/api/v3/research/stop"): (200, _envelope({
            "stopped": True, "task_id": "task"})),
        ("POST", "/api/v3/settings/workspace/use-user"): (200, _envelope({
            "saved": True, "badge": "User data"})),
    }, session_store=store)
    app.handle_key("x")
    assert app.overlay_kind == "confirm"
    approval = app.overlay_meta["approval"]
    assert app.overlay_meta.get("destructive") is True
    third = approval.choices[2]
    assert third["id"] == "deny"
    assert "cannot be always allowed" in third["label"]
    assert store.load_permissions() == []
    # Key 3 on a destructive confirm denies; no stop POST is sent.
    app.handle_key("3")
    assert app.overlay_kind is None
    assert not [c for c in calls if c["path"] == "/api/v3/research/stop"]
    assert app.last_denial["choice"] == "deny"

    # auto_safe still asks for destructive stop; typed word is still required.
    assert app.set_permission_mode("auto_safe")
    app.handle_key("x")
    assert app.overlay_kind == "confirm"
    app.handle_key("1")  # allow once selection, word token still required
    assert app.overlay_kind == "confirm"
    assert "type 'stop' to confirm" in app.message
    _type(app, "stop")
    app.handle_key("ENTER")
    stop_calls = [c for c in calls if c["path"] == "/api/v3/research/stop"]
    assert len(stop_calls) == 1
    assert app.overlay_kind is None

    # Non-destructive confirm-rule actions auto-allow in auto_safe.
    app.switch_destination("settings")
    app.handle_key("w")
    assert any(c["path"] == "/api/v3/settings/workspace/use-user" for c in calls)
    assert app.overlay_kind is None
    assert "workspace switched to user mode" in app.message

    # A destructive action already session-granted is still blocked in read_only.
    app.set_permission_mode("confirm")
    app.permissions.session_grants.add("workspace_use_user")
    app.set_permission_mode("read_only")
    before = len(calls)
    app.handle_key("w")
    assert len(calls) == before
    assert "permission mode read_only blocked workspace_use_user" in app.message


# ── persisted session lifecycle ────────────────────────────────────────────


def test_session_journal_resume_damage_fork_rewind_clear_and_bounds(tmp_path):
    root = tmp_path / "state"
    store = session_mod.SessionStore(root, session_id="s1")
    app = _fixture_app(session_store=store)
    app.switch_destination("runs")
    app.draft = "saved draft question"
    app.selected_mode = "swarm_phased"
    app.set_permission_mode("auto_safe")
    app.toggle_fullscreen()
    app._session_checkpoint("snapshot-a")

    session_dir = root / "sessions" / "s1"
    assert (session_dir / "events.jsonl").exists()
    assert (session_dir / "state.json").exists()
    current = json.loads((root / "current.json").read_text(encoding="utf-8"))
    assert current["session_id"] == "s1"
    # Only TUI state under the user state root; no task/run files are written.
    written = sorted(p.relative_to(root).as_posix()
                     for p in root.rglob("*") if p.is_file())
    assert written == ["current.json", "sessions/s1/events.jsonl",
                       "sessions/s1/state.json"]

    # Resume from a fresh store applies UX state and reports event counts.
    store2 = session_mod.SessionStore(root, session_id="s1")
    app2 = _fixture_app(session_store=store2)
    result = app2.session_resume()
    assert result["ok"] is True
    assert result["damaged_records"] == 0
    assert app2.destination == "runs"
    assert app2.draft == "saved draft question"
    assert app2.selected_mode == "swarm_phased"
    assert app2.permission_mode == "auto_safe"
    assert app2.fullscreen is True
    assert "resumed session s1" in app2.message
    assert "0 damaged record(s) skipped" in app2.message

    # Damaged journal records are counted and reported, not hidden.
    journal_path = session_dir / "events.jsonl"
    with journal_path.open("a", encoding="utf-8") as handle:
        handle.write("{not-json\n[1,2,3]\n")
    store3 = session_mod.SessionStore(root, session_id="s1")
    assert store3.damaged_records == 2
    app3 = _fixture_app(session_store=store3)
    resumed = app3.session_resume()
    assert resumed["damaged_records"] == 2
    assert "2 damaged record(s) skipped" in app3.message
    app3.session_status()
    status_text = "\n".join(app3.render_lines(120, 40))
    assert "damaged records: 2" in status_text
    app3.handle_key("ESC")

    # Fork copies the journal and state into a new session id; old stays intact.
    old_id = app3.session_store.session_id
    old_events = (session_dir / "events.jsonl").read_text(encoding="utf-8")
    forked = app3.session_fork()
    assert forked["ok"] is True
    new_id = forked["session_id"]
    assert new_id != old_id
    new_dir = root / "sessions" / new_id
    assert (new_dir / "events.jsonl").exists()
    assert (new_dir / "state.json").exists()
    assert (session_dir / "events.jsonl").read_text(encoding="utf-8") == old_events
    fork_events = [json.loads(line) for line in
                   (new_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
                   if line.startswith("{") and line.endswith("}")]
    assert any(row.get("type") == "session_forked" for row in fork_events)
    assert json.loads((root / "current.json").read_text(encoding="utf-8"))["session_id"] == new_id

    # Rewind drops post-checkpoint events and restores the last checkpoint state.
    app3.destination = "library"
    app3._session_checkpoint("snapshot-b")
    app3._journal("note", marker="after-1")
    app3._journal("note", marker="after-2")
    app3.destination = "settings"
    rewound = app3.session_rewind()
    assert rewound["ok"] is True
    assert rewound["dropped_events"] == 2
    assert app3.destination == "library"
    assert app3.draft == "saved draft question"
    assert "rewound session" in app3.message

    # Clear rolls over to a new session and resets TUI UX state; old files remain.
    old_id = app3.session_store.session_id
    cleared = app3.session_clear()
    assert cleared["ok"] is True
    assert cleared["session_id"] != old_id
    assert (root / "sessions" / old_id).exists()
    assert app3.destination == "research"
    assert app3.draft == ""
    assert app3.attach_run is None
    assert app3.permission_mode == "confirm"
    assert app3.fullscreen is False
    assert "session cleared" in app3.message
    new_state = json.loads((root / "sessions" / cleared["session_id"] /
                            "state.json").read_text(encoding="utf-8"))
    assert new_state["state"]["destination"] == "research"

    # Bounded journal rollover keeps the newest events with a visible dropped count.
    bounded_root = tmp_path / "bounded"
    bounded = session_mod.SessionStore(bounded_root, session_id="b1", max_events=16)
    for index in range(30):
        bounded.record("note", index=index)
    assert len(bounded.events) <= 16
    assert bounded.dropped_events >= 14
    assert bounded.events[-1]["index"] == 29
    lines = (bounded_root / "sessions" / "b1" / "events.jsonl").read_text(
        encoding="utf-8").splitlines()
    assert len(lines) <= 16
    info = bounded.resume_info()
    assert info["dropped_events"] >= 14


def test_session_resume_from_launcher_session_dir_and_no_live_state_for_fixture(
        tmp_path, monkeypatch, capsys):
    state_root = tmp_path / "live-state"
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(state_root))

    args = type("Args", (), {
        "service": SERVICE, "fixture": "convergence", "mock": True,
        "destination": "research", "attach_run": None, "interval": None,
        "no_color": True, "fullscreen": False, "attention": False,
        "session_dir": None})()
    assert tui_app.run_interactive(
        args, tty_in=True, tty_out=True, size_fn=lambda: (80, 24),
        curses_module=_QOnlyCurses()) == 0
    # Fixture default mode must not create live user state.
    assert not state_root.exists()

    session_dir = tmp_path / "tui-sessions"
    args.session_dir = str(session_dir)
    assert tui_app.run_interactive(
        args, tty_in=True, tty_out=True, size_fn=lambda: (80, 24),
        curses_module=_QOnlyCurses()) == 0
    assert (session_dir / "current.json").exists()
    sessions = list((session_dir / "sessions").iterdir())
    assert sessions
    assert (sessions[0] / "events.jsonl").exists()


# ── context / compaction panel ─────────────────────────────────────────────


def test_context_panel_unknown_measured_grid_trim_ring_and_compaction():
    payload = fixtures.build_fixture("convergence")
    unknown = screens.context_overlay(payload)
    assert unknown["context"]["state"] == "unknown"
    text = "\n".join(unknown["lines"])
    assert "context usage: unknown" in text
    assert "context: unknown" in text  # grid renders unknown rather than zero
    assert "context_field (config, SGF-inspired): configured" in text
    assert "max_wells=12" in text
    assert "per-run orbital memory: unknown" in text
    assert "compaction: context: unknown" in text

    measured_payload = copy.deepcopy(payload)
    measured_payload["research"]["context"] = {"used": 850, "limit": 1000}
    measured = screens.context_overlay(measured_payload, width=60)
    assert measured["context"]["state"] == "compact"
    assert measured["context"]["used"] == 850
    assert measured["context"]["limit"] == 1000
    measured_text = "\n".join(measured["lines"])
    assert "850/1000" in measured_text
    assert "compaction: context 850/1000" in measured_text
    assert any("█" in row for row in measured["lines"])
    assert "summary written" in measured_text

    # Head-and-tail trimming preserves head and newest tail with a visible notice.
    transcript = ["HEAD-MARKER"] + ["row %03d" % i for i in range(160)] + ["TAIL-MARKER"]
    trimmed = screens.context_overlay(payload, transcript_lines=transcript,
                                      width=40)
    assert trimmed["trimmed_chars"] > 0
    trimmed_text = "\n".join(trimmed["lines"])
    assert "transcript preview trimmed" in trimmed_text
    assert "head+tail kept; newest tail preserved" in trimmed_text
    assert "HEAD-MARKER" in trimmed_text
    assert "TAIL-MARKER" in trimmed_text
    assert "[trimmed" in trimmed_text or "trimmed" in trimmed_text
    assert "local compaction:" in trimmed_text

    hidden_payload = copy.deepcopy(payload)
    hidden_payload["ring_hidden"] = 4
    overflow = screens.context_overlay(
        hidden_payload, transcript_lines=["a"] * 5, transcript_hidden=2)
    overflow_text = "\n".join(overflow["lines"])
    assert "local transcript ring: 5 line(s); 2 hidden" in overflow_text
    assert "activity ring: 4 event(s) hidden" in overflow_text

    # App slash command records the panel in the journal and sees ring overflow.
    app = _fixture_app()
    app.transcript = sse_mod.LineRing(3)
    for idx in range(5):
        app.transcript.append("transcript line %d" % idx)
    app.run_slash_command("/context")
    assert app.overlay_kind == "context"
    rendered = "\n".join(app.overlay["lines"])
    assert "2 hidden (ring limit)" in rendered
    assert any(ev.get("type") == "context_panel"
               for ev in app.session_store.events)


# ── fullscreen / transcript / OSC52 / attention / paste decoder ────────────


def test_fullscreen_transcript_scroll_osc52_copy_and_redaction(capsys):
    app = _fixture_app()
    normal = "\n".join(app.render_lines(80, 24))
    assert "─ prompt" in normal
    assert "Destinations" not in normal
    app.handle_key("z")
    assert app.fullscreen is True
    full = app.render_lines(80, 24)
    full_text = "\n".join(full)
    assert "─ prompt" in full_text
    assert "Destinations" not in full_text
    assert "Research" in "\n".join(full)
    assert len(full) == 24
    assert all(render.display_width(line) == 80 for line in full)

    # Transcript overlay via Ctrl-O, page keys, and redacted OSC52 copy.
    app._set_message("first transcript event")
    app._set_message("second transcript event")
    app._set_message("Authorization: Bearer abcdefgh12345678")
    app.handle_key("CTRL_O")
    assert app.overlay_kind == "transcript"
    overlay_text = "\n".join(app.render_lines(120, 40))
    assert "second transcript event" in overlay_text
    assert "abcdefgh12345678" not in overlay_text
    assert "\x1b" not in overlay_text
    app.handle_key("c")
    assert app.last_osc52.startswith("\x1b]52;c;")
    payload = app.last_osc52[len("\x1b]52;c;"):-1]
    copied = base64.b64decode(payload).decode("utf-8")
    assert "second transcript event" in copied
    assert "abcdefgh12345678" not in copied
    assert app.last_osc52 in app.pending_terminal_output
    assert "copied" in app.message
    app.take_terminal_output()
    app.handle_key("ESC")

    # Page/scroll keys operate on long detail overlays.
    app.open_text_overlay("logs", {"title": "Logs",
                                   "lines": ["line %02d" % i for i in range(25)]})
    app.handle_key("PAGE_DOWN")
    assert app.overlay_scroll == 10
    app.handle_key("g")
    assert app.overlay_scroll == 0
    app.handle_key("G")
    assert app.overlay_scroll == 24
    app.handle_key("ESC")

    app.run_slash_command("/copy")
    assert app.last_osc52.startswith("\x1b]52;c;")
    assert "OSC52" in app.message

    # --once --fullscreen stays plain, deterministic and exact-sized.
    rc = tui_main(["--once", "--fixture", "convergence", "--fullscreen",
                   "--width", "120", "--height", "40"])
    out = capsys.readouterr()
    assert rc == 0
    assert "\x1b" not in out.out
    lines = out.out.splitlines()
    assert len(lines) == 40
    assert all(render.display_width(line) == 120 for line in lines)
    assert "─ prompt" in out.out
    assert "Destinations" not in out.out


def test_attention_cues_opt_in_and_paste_decoder():
    off = _fixture_app(attention=False)
    updated = copy.deepcopy(fixtures.build_fixture("convergence"))
    updated["research"]["phase"] = "completed"
    off._on_monitor_update(updated)
    assert off.take_terminal_output() == ""

    on = _fixture_app(attention=True)
    assert "\x1b]7501;running\x07" in on.take_terminal_output()
    on._on_monitor_update(updated)
    output = on.take_terminal_output()
    assert "\a" in output
    assert "\x1b]9;" in output
    assert "\x1b]7501;done\x07" in output

    decoder = tui_app.PasteDecoder()
    items = []
    for raw in _paste_bytes("hello\nworld"):
        items.extend(decoder.feed(raw))
    assert items == [("paste", "hello\nworld")]
    alt = tui_app.PasteDecoder()
    assert alt.feed(27) == []
    assert alt.feed(ord("b")) == [("key", "ALT_B")]
    lone = tui_app.PasteDecoder()
    assert lone.feed(27) == []
    assert lone.flush() == [("key", 27)]


# ── rendering debounce / adaptive polling / bounded subprocess ─────────────


class _QOnlyCurses:
    KEY_UP = 1000
    KEY_DOWN = 1001
    KEY_ENTER = 1002
    KEY_BACKSPACE = 1003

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
            return 3

    def __init__(self, keys=None):
        self.stdscr = self.Stdscr()
        if keys is not None:
            self.stdscr.keys = list(keys)

    def initscr(self):
        return self.stdscr

    def noecho(self):
        pass

    def cbreak(self):
        pass

    def nocbreak(self):
        pass

    def endwin(self):
        pass

    def has_colors(self):
        return False

    def curs_set(self, value):
        pass


def test_debounced_renderer_suppresses_redundant_frames():
    renderer = primitives.DebouncedRenderer(min_interval=0.033)
    assert renderer.due(0.0, key=1) is True
    assert renderer.due(0.01, key=1) is False
    assert renderer.due(0.01, key=2) is True
    renderer.mark_dirty()
    assert renderer.due(0.011, key=2) is True

    refreshes = []

    class CountingStdscr(_QOnlyCurses.Stdscr):
        def __init__(self):
            self.keys = [-1, -1, -1, -1, -1, 3]

        def refresh(self):
            refreshes.append(1)

        def getch(self):
            return self.keys.pop(0) if self.keys else 3

    class CountingCurses(_QOnlyCurses):
        def __init__(self):
            self.stdscr = CountingStdscr()

    args = type("Args", (), {
        "service": SERVICE, "fixture": "convergence", "mock": True,
        "destination": "research", "attach_run": None, "interval": None,
        "no_color": True, "fullscreen": False, "attention": False,
        "session_dir": None})()
    rc = tui_app.run_interactive(args, tty_in=True, tty_out=True,
                                 size_fn=lambda: (80, 24),
                                 curses_module=CountingCurses())
    assert rc == 0
    assert 1 <= len(refreshes) <= 2


def test_adaptive_polling_backoff_and_bounded_subprocess_primitive():
    class FlakyFacade:
        def __init__(self):
            self.is_fixture = False
            self.client = None
            self.ok = False

        def read_payloads(self, destination="research", include_extra=True,
                          task_id=None):
            if not self.ok:
                return {"disconnected": True,
                        "errors": {"/api/v3/research/status": "unreachable"}}
            return {"research": {"phase": "running"}, "errors": {}}

    facade = FlakyFacade()
    monitor = runtime_mod.LiveMonitor(facade, lambda: "research",
                                      lambda payloads: None,
                                      pause=__import__("threading").Event(),
                                      use_sse=False)
    assert monitor._runtime_wait(False) == 10.0
    assert monitor._runtime_wait(True) == 2.0
    assert monitor._read_every(False) == 30.0
    monitor._poll_once(include_extra=False)
    assert monitor.error_count == 1
    assert monitor._runtime_wait(False) == pytest.approx(15.0)
    assert monitor._runtime_wait(True) == pytest.approx(3.0)
    assert monitor._read_every(True) > 5.0
    monitor.error_count = 6
    assert monitor._runtime_wait(False) <= 60.0
    facade.ok = True
    monitor._poll_once(include_extra=False)
    assert monitor.error_count == 0
    assert monitor._runtime_wait(False) == 10.0

    bounded = primitives.run_bounded(
        [__import__("sys").executable, "-c",
         "import sys; sys.stdout.write('x'*200); sys.stderr.write('e'*200)"],
        timeout=5.0, max_output_bytes=64)
    assert bounded.returncode == 0
    assert bounded.truncated is True
    assert len(bounded.stdout) <= 64
    assert len(bounded.stderr) <= 64
    timed = primitives.run_bounded(
        [__import__("sys").executable, "-c", "import time; time.sleep(5)"],
        timeout=0.25)
    assert timed.timed_out is True
    assert timed.returncode < 0 or timed.returncode != 0


def test_cli_and_launcher_pass_new_flags_and_defaults(monkeypatch):
    from peerforge import cli as peerforge_cli
    from peerforge import launcher

    args = launcher.build_parser().parse_args([
        "--tui", "--fullscreen", "--attention", "--session-dir", "/tmp/tsess",
        "--service", SERVICE])
    argv = launcher._tui_argv(args, None, [])
    for expected in (["--fullscreen"], ["--attention"],
                     ["--session-dir", "/tmp/tsess"], ["--service", SERVICE]):
        assert expected == argv[argv.index(expected[0]):argv.index(expected[0]) + len(expected)]

    cli_args = peerforge_cli.build_parser().parse_args([
        "tui", "--fullscreen", "--attention", "--session-dir", "/tmp/tsess"])
    assert cli_args.tui_fullscreen is True
    assert cli_args.tui_attention is True
    assert cli_args.tui_session_dir == "/tmp/tsess"

    captured = []
    import adverge_tui.__main__ as tui_main_mod
    monkeypatch.setattr(tui_main_mod, "main",
                        lambda argv: captured.append(list(argv)) or 0)
    assert peerforge_cli.cmd_tui(cli_args) == 0
    assert "--fullscreen" in captured[0]
    assert "--attention" in captured[0]
    assert "--session-dir" in captured[0]

    # Default session root resolves under the product user state root, not the CWD.
    monkeypatch.delenv("PEERFORGE_TUI_STATE_DIR", raising=False)
    monkeypatch.setenv("ADVERGE_STATE_DIR", "/tmp/pf-tui-state")
    assert session_mod.default_session_root() == Path("/tmp/pf-tui-state") / "tui"
    monkeypatch.setenv("PEERFORGE_TUI_STATE_DIR", "/tmp/pf-tui-override")
    assert session_mod.default_session_root() == Path("/tmp/pf-tui-override")


def test_normalized_alt_keys_are_not_treated_as_pasted_text():
    assert tui_app._looks_like_paste("ALT_Q") is False
    assert tui_app._looks_like_paste("CTRL_Q") is False
    app = _fixture_app()
    app.handle_key("ALT_Q")
    assert app.draft == ""
    assert "pasted" not in app.message.lower()
