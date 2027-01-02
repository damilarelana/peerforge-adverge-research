"""Interactive stdlib curses application for ``adverge_tui``.

Keyboard-first: three-pane layout, six destinations, composer with a real text
entry mode, plan preview, approval confirmation, steering, stop, run-mode,
apply, report/evidence/logs/final-output overlays, observatory/settings/guide
views, hidden write-only provider key input, and terminal edge handling
(SIGWINCH redraw, minimum 80x24, restore on every exit path, non-TTY refusal).
"""
from __future__ import annotations

import json
import re
import signal
import sys
import threading
import time
from typing import Any, Dict, List, Mapping, Optional, Tuple

from adverge_tui import fixtures, policy, primitives
from adverge_tui.client import http as http_mod
from adverge_tui.session import SessionStore, default_session_root
from adverge_tui.client import runtime as runtime_mod
from adverge_tui.client import sse as sse_mod
from adverge_tui.state import model
from adverge_tui.views import screens
from adverge_tui.widgets import render

MIN_WIDTH = 80
MIN_HEIGHT = 24
MESSAGE_LIFETIME = 30.0

PALETTE_COMMANDS = (
    ("research", "Research destination"),
    ("runs", "Runs destination"),
    ("library", "Library destination"),
    ("observatory", "Observatory destination"),
    ("settings", "Settings destination"),
    ("guide", "Guide destination"),
    ("open_report", "Open report preview"),
    ("inspect_evidence", "Inspect evidence tree"),
    ("open_logs", "Read bounded run logs"),
    ("final_output", "Final-output metadata"),
    ("export", "Export report (md,pdf,json,claims,tex,tex_pdf)"),
    ("final_save", "Save final output (md,html,svg,artifact,tex)"),
    ("final_tex", "Generate LaTeX manuscript source"),
    ("final_review", "Run advisory final-output review"),
    ("final_review_decision", "Record review decision (acknowledge/dismiss)"),
    ("preview_plan", "Preview plan for composer draft"),
    ("launch_run", "Confirm & launch composer draft"),
    ("steer", "Open steering composer"),
    ("stop", "Confirm stop request"),
    ("run_mode", "Change run mode"),
    ("apply", "Apply sequential chain winner"),
    ("workspace_open", "Bind a design workspace path"),
    ("provider_add", "Add/replace provider record"),
    ("provider_discover", "Discover models for a provider record"),
    ("provider_save_models", "Save last discovered model list"),
    ("provider_revert", "Revert last provider write"),
    ("provider_promote", "Promote config provider into store"),
    ("route_save", "Save harness → provider mapping"),
    ("route_remove", "Remove harness mapping"),
    ("reference_remove", "Remove curated source (word: remove)"),
    ("context", "Context / compaction panel"),
    ("permissions", "Cycle permission mode (read_only/confirm/auto_safe)"),
    ("transcript", "Transcript / detail overlay (Ctrl-O)"),
    ("copy_transcript", "Copy transcript to clipboard (OSC52)"),
    ("session_status", "Session journal status / damaged records"),
    ("session_resume", "Resume saved TUI session journal"),
    ("session_fork", "Fork/copy the current TUI session"),
    ("session_rewind", "Rewind TUI UX state to last checkpoint"),
    ("session_clear", "Clear / roll over the TUI session"),
    ("fullscreen", "Toggle fullscreen focus mode"),
    ("refresh", "Refresh current view"),
    ("help", "Help overlay"),
)

SUPPORTED_RUN_MODES = ("live", "background", "auto_kill")

_MULTI_KEYS = frozenset({
    "ENTER", "ESC", "TAB", "BACKSPACE", "DELETE", "UP", "DOWN", "LEFT", "RIGHT",
    "HOME", "END", "PAGE_UP", "PAGE_DOWN", "RESIZE", "SHIFT_ENTER", "ALT_ENTER",
    "ALT_B", "ALT_F", "ALT_D", "ALT_Z", "ALT_K", "ALT_U", "ALT_Y", "ALT_W",
    "CTRL_A", "CTRL_B", "CTRL_C", "CTRL_D", "CTRL_E", "CTRL_F", "CTRL_J",
    "CTRL_K", "CTRL_L", "CTRL_N", "CTRL_O", "CTRL_P", "CTRL_R", "CTRL_S",
    "CTRL_U", "CTRL_V", "CTRL_W", "CTRL_Y", "CTRL_Z",
})


def _normalize_app_key(key: Any) -> str:
    if isinstance(key, bytes):
        key = key.decode("utf-8", errors="replace")
    if isinstance(key, str):
        if key.startswith("\x1b") and len(key) == 2 and key[1].isalpha():
            return "ALT_" + key[1].upper()
        if key.startswith("ALT_"):
            return key.upper()
        aliases = {"Tab": "TAB", "Enter": "ENTER", "Esc": "ESC",
                   "Backspace": "BACKSPACE", "PageUp": "PAGE_UP",
                   "PageDown": "PAGE_DOWN", "Home": "HOME", "End": "END"}
        if key in aliases:
            return aliases[key]
    return primitives.normalize_key(key)


def _looks_like_paste(key: Any) -> bool:
    if not isinstance(key, str) or len(key) <= 1:
        return False
    if (key in _MULTI_KEYS or key.startswith(("KEY_", "ALT_", "CTRL_"))
            or "\x1b" in key):
        return False
    return ("\n" in key or "\r" in key or any(ch.isprintable() for ch in key))


class PasteDecoder:
    """Decode bracketed paste and Alt-key sequences from raw curses keys.

    ``feed`` takes a raw ``getch()`` value and returns ``[("key", value), ...]``
    or ``[("paste", text)]`` items. A timeout (``-1``/``None``) flushes a lone
    ESC so Esc still works without a pasted payload.
    """

    START = b"\x1b[200~"
    END = b"\x1b[201~"

    def __init__(self) -> None:
        self._pending: List[int] = []
        self._paste: Optional[bytearray] = None

    def feed(self, raw: Any) -> List[Tuple[str, Any]]:
        items: List[Tuple[str, Any]] = []
        if raw is None or raw == -1:
            return self.flush()
        if not isinstance(raw, int):
            if self._pending:
                items.extend(self.flush())
            items.append(("key", raw))
            return items
        if self._paste is not None:
            if 0 <= raw <= 255:
                self._paste.append(raw)
                if bytes(self._paste).endswith(self.END):
                    data = bytes(self._paste[:-len(self.END)])
                    self._paste = None
                    items.append(("paste", data.decode("utf-8", errors="replace")))
                return items
            items.append(("paste", bytes(self._paste).decode("utf-8", errors="replace")))
            self._paste = None
            items.extend(self.feed(raw))
            return items
        if raw == 27:
            if self._pending == [27]:
                items.append(("key", 27))
                self._pending = [27]
                return items
            if self._pending:
                items.extend(self.flush())
            self._pending = [27]
            return items
        if self._pending:
            self._pending.append(raw)
            self._drain(items)
            return items
        items.append(("key", raw))
        return items

    def _drain(self, items: List[Tuple[str, Any]]) -> None:
        while self._pending:
            pending = self._pending
            can_bytes = all(0 <= item <= 255 for item in pending)
            raw_bytes = bytes(pending) if can_bytes else b""
            if raw_bytes == self.START:
                self._pending = []
                self._paste = bytearray()
                return
            if raw_bytes and self.START.startswith(raw_bytes):
                return
            if len(pending) >= 2 and pending[0] == 27:
                second = pending[1]
                if (65 <= second <= 90) or (97 <= second <= 122):
                    items.append(("key", "ALT_" + chr(second).upper()))
                    self._pending = pending[2:]
                    continue
                items.append(("key", 27))
                self._pending = pending[1:]
                continue
            first = self._pending.pop(0)
            items.append(("key", first))

    def flush(self) -> List[Tuple[str, Any]]:
        items: List[Tuple[str, Any]] = []
        if self._paste is not None:
            text = bytes(self._paste).decode("utf-8", errors="replace")
            self._paste = None
            if text:
                items.append(("paste", text))
            return items
        while self._pending:
            items.append(("key", self._pending.pop(0)))
        return items


def terminal_ok(width: int, height: int) -> bool:
    return int(width) >= MIN_WIDTH and int(height) >= MIN_HEIGHT


def terminal_reason(width: int, height: int) -> str:
    return ("adverge-tui: terminal is %dx%d; minimum supported size is %dx%d"
            % (int(width), int(height), MIN_WIDTH, MIN_HEIGHT))


class ResizeState:
    """SIGWINCH flag consumed by the draw loop."""

    def __init__(self) -> None:
        self.flag = threading.Event()

    def handle(self, _signum: int, _frame: Any) -> None:
        self.flag.set()

    def consume(self) -> bool:
        if self.flag.is_set():
            self.flag.clear()
            return True
        return False


def install_resize_handler(resize: ResizeState, signal_module: Any = signal) -> Any:
    """Install the SIGWINCH handler and return the previous one."""
    if not hasattr(signal_module, "SIGWINCH"):
        return None
    try:
        previous = signal_module.getsignal(signal_module.SIGWINCH)
        signal_module.signal(signal_module.SIGWINCH, resize.handle)
        return previous
    except (ValueError, OSError):
        return None


def restore_resize_handler(previous: Any, signal_module: Any = signal) -> None:
    if previous is None or not hasattr(signal_module, "SIGWINCH"):
        return
    try:
        signal_module.signal(signal_module.SIGWINCH, previous)
    except (ValueError, OSError):
        pass


class TerminalGuard:
    """Curses setup/teardown with guaranteed ``endwin`` on every exit path."""

    def __init__(self, curses_module: Any) -> None:
        self.curses = curses_module
        self.stdscr = None

    def __enter__(self):
        c = self.curses
        self.stdscr = c.initscr()
        c.noecho()
        c.cbreak()
        self.stdscr.keypad(True)
        self.stdscr.timeout(250)
        return self.stdscr

    def __exit__(self, *_exc) -> None:
        c = self.curses
        try:
            if self.stdscr is not None:
                self.stdscr.keypad(False)
        except Exception:
            pass
        try:
            c.noecho()
            c.nocbreak()
        except Exception:
            pass
        try:
            c.endwin()
        except Exception:
            pass


class App:
    """Pure-ish state machine + rendering for one interactive session."""

    def __init__(self, facade: runtime_mod.ServiceFacade, service: str,
                 destination: str = "research",
                 attach_run: Optional[str] = None,
                 interval: Optional[float] = None,
                 no_color: bool = False,
                 fixture: Optional[str] = None,
                 fullscreen: bool = False,
                 attention: bool = False,
                 session_store: Optional[SessionStore] = None) -> None:
        self.facade = facade
        self.service = service
        self.fixture = fixture
        self.destination = destination if destination in screens.DESTINATION_NAMES else "research"
        self.attach_run = attach_run
        self.interval = interval
        self.no_color = no_color
        self.fullscreen = bool(fullscreen)
        self.attention = bool(attention)
        self.session_store = (session_store if session_store is not None
                              else SessionStore(persist=False, session_id="ephemeral"))
        self.session_damaged = int(getattr(self.session_store, "damaged_records", 0))
        self.permissions = primitives.PermissionManager(
            "confirm",
            always_grants=self.session_store.load_permissions(),
            save_always=self._save_always_grant)
        self.renderer = primitives.DebouncedRenderer(min_interval=0.033)
        self.composer = primitives.LineEditor()
        self.composer_history: List[str] = []
        self.input_editor = primitives.LineEditor()
        self.input_history: List[str] = []
        self.transcript = sse_mod.LineRing(2000)
        self.palette_slash = False
        self.palette_query = ""
        self.completion_candidates: List[str] = []
        self.completion_index = 0
        self.last_osc52 = ""
        self.pending_terminal_output: List[str] = []
        self.last_denial: Optional[Dict[str, Any]] = None
        self._last_observed_state: Optional[str] = None
        self._last_observed_active: Optional[bool] = None
        self.payloads: Dict[str, Any] = {}
        self.lock = threading.Lock()
        self.dirty = threading.Event()
        self.quitting = False
        self.prompt_focused = False
        self.resize = ResizeState()
        self.pause_event = threading.Event()
        self.monitor: Optional[runtime_mod.LiveMonitor] = None

        self.selected = 0
        self.focus_offset = 0
        self._focus_len = 0
        self._focus_page = 20
        self.draft = ""
        self.selected_mode = ""
        self.plan_payload: Optional[Dict[str, Any]] = None
        self._plan_draft = ""
        self.message = ""
        self.message_at = 0.0
        self.filter_text = ""
        self.follow = True
        self.inspector_toggle = False
        self.editing_composer = False
        self.steering = model.SteeringTracker()
        self.log_ring = sse_mod.LineRing(2000)
        self.discovered_models: Optional[Dict[str, Any]] = None

        self.overlay_kind: Optional[str] = None
        self.overlay: Optional[Dict[str, Any]] = None
        self.overlay_input = ""
        self.overlay_meta: Dict[str, Any] = {}
        self.overlay_scroll = 0
        self.palette_index = 0
        self._pending_action: Optional[Tuple[str, Dict[str, Any]]] = None
        if (self.session_store is not None and self.session_store.persist
                and not self.session_store.resumed):
            self._journal("session_started", service=self.service,
                          destination=self.destination,
                          attach_run=self.attach_run)
            self._session_checkpoint("start")

    # ── session / permissions / transcript ------------------------------
    @property
    def permission_mode(self) -> str:
        return self.permissions.mode

    def _journal(self, event_type: str, **fields: Any) -> None:
        try:
            self.session_store.record(event_type, **fields)
        except OSError:
            pass

    def _session_state(self) -> Dict[str, Any]:
        return {
            "destination": self.destination,
            "attach_run": self.attach_run,
            "selected_mode": self.selected_mode,
            "permission_mode": self.permissions.mode,
            "draft": self.draft,
            "filter_text": self.filter_text,
            "fullscreen": bool(self.fullscreen),
            "selected": int(self.selected),
        }

    def _session_checkpoint(self, note: str = "") -> None:
        try:
            self.session_store.checkpoint(self._session_state(), note=note)
        except OSError:
            pass

    def _apply_session_state(self, state: Mapping[str, Any]) -> None:
        if not isinstance(state, Mapping):
            return
        dest = state.get("destination")
        if dest in screens.DESTINATION_NAMES:
            self.destination = str(dest)
        if "attach_run" in state:
            value = state.get("attach_run")
            self.attach_run = str(value) if value else None
            if self.monitor is not None:
                self.monitor.attach_run = self.attach_run
        if state.get("selected_mode"):
            self.selected_mode = str(state.get("selected_mode"))
        mode = state.get("permission_mode")
        if mode in primitives.PERMISSION_MODES:
            self.permissions.mode = str(mode)
        if "draft" in state:
            self.draft = str(state.get("draft") or "")
            self._sync_composer_from_draft()
        if "filter_text" in state:
            self.filter_text = str(state.get("filter_text") or "")
        if "fullscreen" in state:
            self.fullscreen = bool(state.get("fullscreen"))
        try:
            self.selected = max(0, int(state.get("selected") or 0))
        except (TypeError, ValueError):
            self.selected = 0
        self.dirty.set()

    def restore_session(self) -> bool:
        if not self.session_store.resumed:
            return False
        info = self.session_store.resume_info()
        self._apply_session_state(info.get("state") or {})
        self.session_damaged = int(info.get("damaged_records") or 0)
        note = ("resumed TUI session %s: %d event(s)"
                % (info.get("session_id"), info.get("events", 0)))
        if self.session_damaged:
            note += ", %d damaged record(s) skipped" % self.session_damaged
        if info.get("state_damaged"):
            note += "; saved state.json was damaged and replayed from journal"
        self._journal("session_resumed", damaged_records=self.session_damaged,
                      events=info.get("events", 0))
        self._set_message(note)
        return True

    def _save_always_grant(self, action: str) -> None:
        self._journal("permission_grant_always", action=str(action))
        try:
            self.session_store.save_permissions(
                sorted(self.permissions.always_grants))
        except OSError:
            self._set_message("permission grant could not be persisted")

    def cycle_permission_mode(self) -> str:
        mode = self.permissions.cycle_mode()
        self._journal("permission_mode", mode=mode)
        self._transcript("permissions: %s" % mode)
        self._set_message("permission mode: %s (Ctrl-P cycles read_only/confirm/auto_safe)"
                          % mode)
        self._session_checkpoint("permission_mode")
        return mode

    def set_permission_mode(self, mode: str) -> bool:
        value = str(mode or "").strip().lower()
        if value not in primitives.PERMISSION_MODES:
            self._set_message("permission mode must be read_only, confirm or auto_safe")
            return False
        self.permissions.mode = value
        self._journal("permission_mode", mode=value)
        self._transcript("permissions: %s" % value)
        self._set_message("permission mode: %s" % value)
        self._session_checkpoint("permission_mode")
        return True

    def _transcript(self, text: Any) -> str:
        line = policy.redact_text(str(text if text is not None else ""))
        line = " ".join(line.replace("\x1b", " ").split())[:500]
        if line:
            self.transcript.append(line)
        return line

    def take_terminal_output(self) -> str:
        if not self.pending_terminal_output:
            return ""
        text = "".join(self.pending_terminal_output)
        self.pending_terminal_output = []
        return text

    def _queue_terminal_output(self, sequence: str) -> None:
        if sequence:
            self.pending_terminal_output.append(str(sequence))

    def copy_text(self, text: Any, label: str = "detail") -> bool:
        value = primitives.strip_ansi(str(text or ""))
        sequence = primitives.osc52_copy(value)
        if not sequence:
            self._set_message("copy unavailable: %s is empty or larger than 100 KiB"
                              % label)
            return False
        self.last_osc52 = sequence
        self._queue_terminal_output(sequence)
        self._transcript("copied %s (%d chars, OSC52)" % (label, len(value)))
        self._set_message("copied %s (%d chars) to clipboard via OSC52"
                          % (label, len(value)))
        return True

    def copy_transcript(self) -> bool:
        lines = []
        if self.transcript.hidden:
            lines.append(self.transcript.hidden_marker())
        lines.extend(self.transcript.lines())
        return self.copy_text("\n".join(lines), "transcript")

    def _observe_attention(self, payloads: Mapping[str, Any]) -> None:
        run_view = model.build_run_view(payloads, self.attach_run)
        state = str(run_view.get("status_state") or "unknown")
        active = bool(run_view.get("active"))
        previous_state = self._last_observed_state
        was_active = self._last_observed_active
        self._last_observed_state = state
        self._last_observed_active = active
        if not self.attention:
            return
        failure_states = ("failed", "blocked", "timeout", "interrupted",
                          "partial", "error")
        if previous_state is None:
            if state in failure_states:
                self._queue_terminal_output(primitives.osc_activity("attention"))
            elif active:
                self._queue_terminal_output(primitives.osc_activity("running"))
            return
        if state == previous_state and not (was_active and not active):
            return
        task = str(run_view.get("task_id") or "unknown task")
        if state in failure_states:
            self._queue_terminal_output(
                primitives.terminal_bell()
                + primitives.desktop_notification(
                    "PeerForge Research", "run %s: %s" % (state, task))
                + primitives.osc_activity("attention"))
            self._transcript("attention: run %s (%s)" % (state, task))
        elif active:
            self._queue_terminal_output(primitives.osc_activity("running"))
        elif run_view.get("terminal"):
            self._queue_terminal_output(
                primitives.terminal_bell()
                + primitives.desktop_notification(
                    "PeerForge Research", "run %s: %s" % (state, task))
                + primitives.osc_activity("done"))
            self._transcript("attention: run %s (%s)" % (state, task))

    def record_session_start(self) -> None:
        self._journal("session_started", service=self.service,
                      destination=self.destination, attach_run=self.attach_run)
        self._session_checkpoint("start")

    # ── data ------------------------------------------------------------
    def _payload_snapshot(self) -> Dict[str, Any]:
        with self.lock:
            payloads = dict(self.payloads)
        payloads["paused"] = bool(self.pause_event.is_set())
        if self.filter_text and self.destination == "runs":
            payloads = self._filtered_payloads(payloads)
        return payloads

    def _filtered_payloads(self, payloads: Dict[str, Any]) -> Dict[str, Any]:
        runs = payloads.get("runs")
        if not isinstance(runs, dict):
            return payloads
        needle = self.filter_text.lower()
        filtered = dict(runs)
        rows = []
        for row in runs.get("recent") or []:
            if not isinstance(row, dict):
                continue
            hay = " ".join(str(row.get(key) or "") for key in
                           ("task_id", "mode", "status")).lower()
            if needle in hay:
                rows.append(row)
        filtered["recent"] = rows
        payloads = dict(payloads)
        payloads["runs"] = filtered
        return payloads

    def initial_load(self) -> None:
        if self.facade.is_fixture:
            payloads = self.facade.read_payloads(self.destination, task_id=self.attach_run)
            with self.lock:
                self.payloads = payloads
        else:
            payloads = self.facade.read_payloads(self.destination, include_extra=True,
                                                 task_id=self.attach_run)
            with self.lock:
                self.payloads = payloads
        if not self.selected_mode:
            modes_payload = payloads.get("modes")
            if isinstance(modes_payload, dict) and modes_payload.get("default"):
                self.selected_mode = str(modes_payload.get("default"))
            else:
                supported = self._supported_mode_list()
                self.selected_mode = supported[0] if supported else "swarm_convergence"
        self._observe_attention(payloads)

    def start_monitor(self) -> None:
        if self.facade.is_fixture:
            return
        self.monitor = runtime_mod.LiveMonitor(
            self.facade, lambda: self.destination,
            self._on_monitor_update, interval_override=self.interval,
            pause=self.pause_event, attach_run=self.attach_run)
        self.monitor.start()

    def stop_monitor(self) -> None:
        if self.monitor is not None:
            self.monitor.stop()
            self.monitor = None

    def _on_monitor_update(self, payloads: Dict[str, Any]) -> None:
        with self.lock:
            self.payloads = payloads
        self._observe_attention(payloads)
        self.dirty.set()

    def request_refresh(self) -> None:
        if self.facade.is_fixture:
            payloads = self.facade.read_payloads(self.destination, task_id=self.attach_run)
            with self.lock:
                self.payloads = payloads
            self.dirty.set()
        elif self.monitor is not None:
            self.monitor.request_refresh()
        else:
            self.initial_load()
            self.dirty.set()

    def _set_message(self, text: str) -> None:
        self.message = policy.redact_text(text)[:400]
        self.message_at = time.monotonic()
        if self.message:
            self._transcript("message: %s" % self.message)

    def _task_id(self, run_view: Mapping[str, Any]) -> str:
        return str(self.attach_run or run_view.get("task_id") or "")

    # ── overlays --------------------------------------------------------
    def _reset_input_editor(self, text: str = "", *, history: bool = False) -> None:
        history_rows = list(self.input_history) if (history and not text) else []
        self.input_editor = primitives.LineEditor(text, history=history_rows)
        self.input_editor.cursor = len(self.input_editor.text)

    def _sync_input_editor_from_overlay(self) -> None:
        if self.input_editor.text != self.overlay_input:
            self.input_editor.set_text(self.overlay_input)
            self.input_editor.cursor = len(self.input_editor.text)

    def _sync_composer_from_draft(self) -> None:
        if self.composer.text != self.draft:
            self.composer.set_text(self.draft)
            self.composer.cursor = len(self.composer.text)

    def _begin_composer_edit(self) -> None:
        self.editing_composer = True
        self.composer = primitives.LineEditor(self.draft,
                                              history=list(self.composer_history))
        self.composer.cursor = len(self.draft)

    def _invalidate_plan(self) -> None:
        self.plan_payload = None
        self._plan_draft = ""

    def close_overlay(self) -> None:
        if self.overlay_kind == "secret_input":
            # Secret input is write-only: clear it from memory immediately.
            self.overlay_input = ""
        self.overlay_kind = None
        self.overlay = None
        self.overlay_meta = {}
        self.overlay_input = ""
        self.overlay_scroll = 0
        self.palette_index = 0
        self.palette_slash = False
        self.palette_query = ""
        self._pending_action = None
        self._reset_input_editor()

    def open_help(self) -> None:
        self.overlay_kind = "help"
        self.overlay = screens.help_overlay()
        self.overlay_input = ""
        self._reset_input_editor()

    def open_palette(self) -> None:
        self.overlay_kind = "palette"
        self.palette_index = 0
        self.palette_slash = False
        self.palette_query = ""
        self.overlay_input = ""
        self._reset_input_editor()

    def open_confirm(self, title: str, lines: List[str], rule: str,
                     action: str, payload: Dict[str, Any],
                     *, destructive: bool = False) -> None:
        if not destructive:
            destructive = self._action_destructive(action, rule)
        safe_payload = policy.redact_value(payload)
        try:
            payload_preview = json.dumps(safe_payload, sort_keys=True, default=str)
        except (TypeError, ValueError):
            payload_preview = str(safe_payload)
        preview_lines = list(lines) + [""]
        if payload_preview and payload_preview != "{}":
            preview_lines.append("payload: " + payload_preview[:600])
        approval = primitives.ApprovalPrompt(
            action, preview="\n".join(preview_lines), destructive=destructive)
        self.overlay_kind = "confirm"
        self.overlay_input = ""
        self.overlay_meta = {"rule": rule, "action": action,
                             "payload": payload, "lines": list(lines),
                             "title": title, "destructive": destructive,
                             "approval": approval, "approval_choice": "",
                             "approval_choice_set": False,
                             "feedback_mode": False}
        self._reset_input_editor()
        self._refresh_input_overlay()

    def open_input(self, title: str, prompt: str, meta: Dict[str, Any],
                   initial: str = "", hint: str = "",
                   secret: bool = False) -> None:
        self.overlay_kind = "secret_input" if secret else "input"
        self.overlay_input = initial if not secret else ""
        self.overlay_meta = dict(meta)
        self.overlay_meta.update({"title": title, "prompt": prompt,
                                  "hint": hint,
                                  "secret": bool(secret)})
        self._reset_input_editor(self.overlay_input,
                                 history=not secret)
        self.overlay = screens.input_overlay(title, prompt, self.overlay_input,
                                             secret=secret, hint=hint)

    def open_text_overlay(self, kind: str, overlay: Mapping[str, Any]) -> None:
        self.overlay_kind = kind
        self.overlay = dict(overlay)
        self.overlay_input = ""
        self.overlay_scroll = 0
        self._reset_input_editor()

    def open_plan(self, plan_payload: Any) -> None:
        self.overlay_kind = "plan"
        self.overlay = screens.plan_overlay(plan_payload)
        self.overlay_meta = {"plan_raw": dict(self.overlay.get("plan") or {})}
        self.overlay_input = ""
        self._reset_input_editor()

    def open_context_overlay(self) -> Dict[str, Any]:
        payload = self._payload_snapshot()
        lines = list(self.transcript.lines())
        overlay = screens.context_overlay(
            payload, transcript_lines=lines,
            transcript_hidden=self.transcript.hidden,
            activity_hidden=int(payload.get("ring_hidden") or 0),
            width=72)
        self._journal("context_panel",
                      context_state=(overlay.get("context") or {}).get("state"),
                      context_source=overlay.get("context_source"),
                      trimmed_chars=overlay.get("trimmed_chars", 0))
        self._transcript("context panel opened (%s; trimmed %s chars)"
                         % ((overlay.get("context") or {}).get("state"),
                            overlay.get("trimmed_chars", 0)))
        self.open_text_overlay("context", overlay)
        return overlay

    def open_transcript(self) -> Dict[str, Any]:
        run_view = model.build_run_view(self._payload_snapshot(), self.attach_run)
        lines = [
            "detail: task=%s mode=%s status=%s"
            % (run_view.get("task_id") or "—", run_view.get("mode") or "unknown",
               run_view.get("status_state") or "unknown"),
        ]
        if self.transcript.hidden:
            lines.append(self.transcript.hidden_marker())
        entries = self.transcript.lines()
        if not entries:
            lines.append("no recorded transcript entries yet")
        else:
            lines.extend(entries)
        overlay = {"title": "Transcript / detail", "lines": lines}
        self.open_text_overlay("transcript", overlay)
        return overlay

    def copy_overlay(self) -> bool:
        overlay = self.overlay or {}
        lines = list(overlay.get("lines") or [])
        title = str(overlay.get("title") or "detail")
        return self.copy_text("\n".join(str(row) for row in lines), title)

    # ── session lifecycle ------------------------------------------------
    def session_status(self) -> Dict[str, Any]:
        info = self.session_store.resume_info()
        lines = [
            "Session journal (TUI UX state only; service task/run records remain source of truth)",
            "session: %s" % info.get("session_id"),
            "root: %s" % info.get("root"),
            "events: %d   checkpoints: %d   damaged records: %d   dropped: %d"
            % (info.get("events", 0), info.get("checkpoints", 0),
               info.get("damaged_records", 0), info.get("dropped_events", 0)),
            "permission mode: %s   always grants: %d"
            % (self.permissions.mode, info.get("permission_grants", 0)),
            "resumed this process: %s   saved state damaged: %s"
            % ("yes" if info.get("resumed") else "no",
               "yes" if info.get("state_damaged") else "no"),
            "commands: /session resume|fork|rewind|clear  (/fork /rewind /clear /resume)",
            "limits: journal keeps the newest %d events; no secret input is stored"
            % self.session_store.max_events,
            "",
            "Recent journal events:",
        ]
        events = self.session_store.recent_events(8)
        if not events:
            lines.append("  (none yet)")
        for event in events:
            summary = "  %s" % (event.get("type") or "event")
            if event.get("action"):
                summary += " action=%s" % policy.redact_text(event.get("action"))
            if event.get("decision"):
                summary += " decision=%s" % policy.redact_text(event.get("decision"))
            if event.get("mode"):
                summary += " mode=%s" % policy.redact_text(event.get("mode"))
            if event.get("damaged_records"):
                summary += " damaged=%s" % event.get("damaged_records")
            lines.append(summary)
        overlay = {"title": "Session journal", "lines": lines}
        self.open_text_overlay("session", overlay)
        return overlay

    def session_resume(self, session_id: Optional[str] = None) -> Dict[str, Any]:
        old_id = self.session_store.session_id
        try:
            if self.session_store.persist:
                target = (session_id or self.session_store.current_session_id()
                          or self.session_store.session_id)
                if target == self.session_store.session_id:
                    self.session_store.reload()
                    new_store = self.session_store
                else:
                    new_store = SessionStore(
                        self.session_store.root, session_id=target, persist=True,
                        max_events=self.session_store.max_events,
                        clock=self.session_store.clock)
                self.session_store = new_store
            else:
                self.session_store.resumed = True
        except OSError as exc:
            self._set_message("session resume failed: %s" % exc)
            return {"ok": False, "error": str(exc)}
        info = self.session_store.resume_info()
        self._apply_session_state(info.get("state") or {})
        self.session_damaged = int(info.get("damaged_records") or 0)
        note = "resumed session %s: %d event(s), %d damaged record(s) skipped" % (
            self.session_store.session_id, info.get("events", 0),
            self.session_damaged)
        if info.get("state_damaged"):
            note += "; damaged state.json replayed from journal"
        self._journal("session_resumed", from_session_id=old_id,
                      damaged_records=self.session_damaged,
                      events=info.get("events", 0))
        self._set_message(note)
        self.dirty.set()
        return {"ok": True, "session_id": self.session_store.session_id,
                "events": info.get("events", 0),
                "damaged_records": self.session_damaged,
                "state": dict(info.get("state") or {})}

    def session_fork(self) -> Dict[str, Any]:
        old_id = self.session_store.session_id
        try:
            new_store = self.session_store.fork()
        except OSError as exc:
            self._set_message("session fork failed: %s" % exc)
            return {"ok": False, "error": str(exc)}
        self.session_store = new_store
        self._session_checkpoint("fork")
        self._set_message("forked session %s from %s (service records untouched)"
                          % (new_store.session_id, old_id))
        return {"ok": True, "session_id": new_store.session_id,
                "parent_session_id": old_id}

    def session_rewind(self) -> Dict[str, Any]:
        try:
            result = self.session_store.rewind()
        except OSError as exc:
            self._set_message("session rewind failed: %s" % exc)
            return {"ok": False, "error": str(exc)}
        self._apply_session_state(result.get("state") or {})
        self._set_message("rewound session to last checkpoint: dropped %s event(s); "
                          "service records untouched"
                          % result.get("dropped_events"))
        self.dirty.set()
        return {"ok": True, **result}

    def session_clear(self) -> Dict[str, Any]:
        old_id = self.session_store.session_id
        try:
            new_store = self.session_store.rollover()
        except OSError as exc:
            self._set_message("session clear failed: %s" % exc)
            return {"ok": False, "error": str(exc)}
        self.session_store = new_store
        self.destination = "research"
        self.attach_run = None
        if self.monitor is not None:
            self.monitor.attach_run = None
        self.selected = 0
        self.focus_offset = 0
        self.filter_text = ""
        self.draft = ""
        self.composer = primitives.LineEditor()
        self._invalidate_plan()
        self.steering = model.SteeringTracker()
        self.fullscreen = False
        self.overlay_kind = None
        self.overlay = None
        self.overlay_meta = {}
        self.overlay_input = ""
        self.overlay_scroll = 0
        self.permissions = primitives.PermissionManager(
            "confirm",
            always_grants=self.session_store.load_permissions(),
            save_always=self._save_always_grant)
        self._session_checkpoint("clear")
        self._set_message("session cleared (new session %s); service task/run records untouched"
                          % new_store.session_id)
        self.dirty.set()
        return {"ok": True, "session_id": new_store.session_id,
                "previous_session_id": old_id}

    # ── actions ---------------------------------------------------------
    def _result_dict(self, result: http_mod.ApiResult) -> Dict[str, Any]:
        return {
            "status": result.status, "ok": result.ok, "data": result.data,
            "error": result.error, "fields": result.fields,
            "reason": result.reason, "message": result.message,
            "detail": result.detail,
            "disconnected": result.disconnected,
        }

    def _action_destructive(self, action: str, rule: str = "") -> bool:
        if action in ("stop", "apply", "provider_remove", "route_remove",
                      "reference_remove"):
            return True
        if rule.startswith("word:"):
            token = rule.split(":", 1)[1].lower()
            return token in ("stop", "apply", "remove", "trash")
        return False

    def _gate_write(self, action: str, title: str, lines: List[str], rule: str,
                    payload: Dict[str, Any], *, destructive: bool = False) -> bool:
        """Apply permission mode before a write confirmation/execution.

        Returns True when the action was already handled (executed or blocked)
        and False when a confirmation overlay was opened. Destructive actions
        and typed-word confirmations are never auto-allowed.
        """
        if not destructive:
            destructive = self._action_destructive(action, rule)
        if self.permissions.mode == "read_only":
            decision = "deny"
        elif destructive:
            decision = "ask"
        else:
            decision = self.permissions.evaluate(action, destructive=destructive)
        if decision == "allow" and (destructive or rule.startswith("word:")):
            decision = "ask"
        if decision == "deny":
            self._journal("action_blocked", action=action,
                          mode=self.permissions.mode, destructive=destructive)
            self._transcript("permission blocked: %s (mode %s)"
                             % (action, self.permissions.mode))
            self._set_message("permission mode %s blocked %s"
                              % (self.permissions.mode, action))
            return True
        if decision == "allow":
            self._journal("action_auto_allowed", action=action,
                          mode=self.permissions.mode)
            self._transcript("auto_safe allowed: %s" % action)
            self._execute_pending(action, dict(payload))
            return True
        self.open_confirm(title, lines, rule, action, payload,
                          destructive=destructive)
        return False

    def _deny_action(self, meta: Mapping[str, Any], choice: str,
                     reason: str = "") -> None:
        action = str(meta.get("action") or "")
        destructive = bool(meta.get("destructive"))
        reason_text = policy.redact_text(str(reason or "").strip())[:300]
        self.close_overlay()
        self.permissions.record(action, choice, feedback=reason_text)
        self.last_denial = {"action": action, "choice": choice,
                            "feedback": reason_text,
                            "destructive": destructive}
        self._journal("approval_decision", action=action, decision=choice,
                      feedback=reason_text, destructive=destructive)
        message = "denied: %s (%s)" % (action or "action", choice)
        if reason_text:
            message += " — %s" % reason_text
        self._transcript(message)
        self._set_message(message)

    def _approve_and_execute(self, meta: Mapping[str, Any], choice: str) -> None:
        action = str(meta.get("action") or "")
        payload = dict(meta.get("payload") or {})
        rule = str(meta.get("rule") or "")
        destructive = bool(meta.get("destructive"))
        if destructive and choice == "allow_always":
            self._deny_action(meta, "deny", "destructive cannot be always allowed")
            return
        if choice in ("deny", "deny_feedback"):
            self._deny_action(meta, choice, "")
            return
        self.permissions.record(action, choice)
        self._journal("approval_decision", action=action, decision=choice,
                      rule=rule, destructive=destructive)
        if choice in ("allow_session", "allow_always"):
            self._transcript("permission: %s granted (%s)" % (action, choice))
        self.close_overlay()
        self._execute_pending(action, payload)

    def _execute_pending(self, action: str, payload: Dict[str, Any]) -> None:
        self._journal("action", action=action)
        self._transcript("action: %s" % action)
        if action == "plan":
            self._preview_plan()
        elif action == "ask":
            self._launch_run(payload.get("plan_raw"))
        elif action == "follow":
            holder = str(payload.get("task_id") or "")
            if holder:
                self.attach_run = holder
                if self.monitor is not None:
                    self.monitor.attach_run = holder
                self._set_message("Following active run %s" % holder)
                self.request_refresh()
        elif action == "steer":
            self._submit_steer(str(payload.get("instruction") or ""))
        elif action == "stop":
            self._submit_stop()
        elif action == "run_mode":
            self._submit_run_mode(str(payload.get("run_mode") or ""))
        elif action == "apply":
            self._submit_apply()
        elif action == "provider_key":
            self._submit_provider_key(str(payload.get("id") or ""),
                                      str(payload.get("api_key") or ""))
        elif action == "provider_remove":
            self._submit_provider_remove(str(payload.get("id") or ""))
        elif action == "workspace_use_user":
            self._submit_workspace_use_user()
        elif action == "workspace_open":
            self._submit_workspace_open(str(payload.get("path") or ""))
        elif action == "provider_add":
            self._submit_provider_add(_dict(payload.get("body")))
        elif action == "provider_revert":
            self._submit_provider_revert()
        elif action == "provider_promote":
            self._submit_provider_promote(str(payload.get("id") or ""))
        elif action == "provider_discover":
            self._submit_provider_discover(str(payload.get("id") or ""))
        elif action == "provider_save_models":
            self._submit_provider_save_models(_dict(payload.get("data")))
        elif action == "reference_remove":
            self._submit_reference_remove(str(payload.get("id") or ""))
        elif action == "route_save":
            self._submit_route_save(_dict(payload.get("body")))
        elif action == "route_remove":
            self._submit_route_remove(str(payload.get("harness") or ""))
        elif action == "export":
            self._submit_export(str(payload.get("format") or "md"))
        elif action == "final_save":
            self._submit_final_save(str(payload.get("format") or "md"))
        elif action == "final_tex":
            self._submit_final_tex()
        elif action == "final_review":
            self._submit_final_review(str(payload.get("artifact_id") or ""))
        elif action == "review_decision":
            self._submit_review_decision(str(payload.get("artifact_id") or ""),
                                         str(payload.get("decision") or ""))

    def _preview_plan(self) -> None:
        draft = self.draft.strip()
        if not draft:
            self._set_message("Composer is empty; type a question first")
            return
        result = self.facade.post("/api/v3/research/plan", {
            "question": draft,
            "category": "general",
            "approve": False,
        })
        if result.ok:
            self.plan_payload = result.data if isinstance(result.data, dict) else {}
            self._plan_draft = draft
            self.open_plan(self.plan_payload)
            self._set_message("Plan preview ready (no task created)")
        else:
            # A failed preview invalidates any previous plan for this draft.
            self.plan_payload = None
            self._plan_draft = ""
            self.overlay_kind = None
            self.overlay = None
            error = model.status_error_view(self._result_dict(result))
            self._set_message("plan failed: %s" % error)
        self.request_refresh()

    def _launch_run(self, plan_raw: Optional[Dict[str, Any]] = None) -> None:
        draft = self.draft.strip()
        if not draft:
            self._set_message("Composer is empty; type a question first")
            return
        body: Dict[str, Any] = {
            "task": draft,
            "mode": self.selected_mode or "swarm_convergence",
            "category": "general",
        }
        if plan_raw:
            body["plan"] = plan_raw
        elif self.overlay_meta.get("plan_raw"):
            body["plan"] = self.overlay_meta["plan_raw"]
        elif self.plan_payload:
            summary = model.plan_summary(self.plan_payload)
            if summary.get("raw"):
                body["plan"] = summary["raw"]
            if summary.get("category"):
                body["category"] = summary["category"]
        result = self.facade.post("/api/v3/research/ask", body)
        outcome = model.ask_result_view(self._result_dict(result))
        if outcome["outcome"] in ("created", "idempotent_replay"):
            task_id = outcome.get("task_id") or ""
            self._set_message(
                ("Run submitted (idempotent replay): task %s" if outcome.get("replay")
                 else "Run submitted: task %s") % task_id)
            self.draft = ""
            self.plan_payload = None
            self._plan_draft = ""
            self.composer = primitives.LineEditor(history=list(self.composer_history))
            self.attach_run = task_id or self.attach_run
            if self.monitor is not None:
                self.monitor.attach_run = self.attach_run
            self._session_checkpoint("launch")
        elif outcome["outcome"] == "run_active":
            self._set_message(outcome.get("message") or "run active")
            lines = [
                "Run already active%s" % (
                    " — lock holder: %s" % outcome.get("lock_holder")
                    if outcome.get("lock_holder") else ""),
                "The TUI will not send a second start.",
                "Enter/y: Follow the active run. Esc: stay here (draft preserved).",
            ]
            self.open_confirm("Run already active", lines, "confirm", "follow",
                              {"task_id": outcome.get("lock_holder") or ""})
            return
        else:
            self._set_message("%s: %s" % (outcome.get("outcome"),
                                          outcome.get("message") or outcome.get("error")))
            # Preserve composer draft and plan on every refusal.
        self.request_refresh()

    def _submit_steer(self, instruction: str) -> None:
        payload = self._payload_snapshot()
        run_view = model.build_run_view(payload, self.attach_run)
        task_id = self._task_id(run_view)
        if not task_id:
            self._set_message("No run to steer")
            return
        result = self.facade.post("/api/v3/research/steer",
                                  {"task_id": task_id, "instruction": instruction})
        if result.ok:
            data = result.data if isinstance(result.data, dict) else {}
            self.steering.submit(instruction, data, task_id)
            self._set_message("steer queued: receipt status=%s; applied only when "
                              "applied_round appears in status"
                              % ((data.get("steer") or {}).get("status")
                                 if isinstance(data.get("steer"), dict)
                                 else data.get("status") or "queued"))
        else:
            self._set_message("steer failed: %s"
                              % model.status_error_view(self._result_dict(result)))
        self.request_refresh()

    def _submit_stop(self) -> None:
        payload = self._payload_snapshot()
        run_view = model.build_run_view(payload, self.attach_run)
        task_id = self._task_id(run_view)
        if not task_id:
            self._set_message("No run to stop")
            return
        result = self.facade.post("/api/v3/research/stop", {"task_id": task_id})
        if result.ok:
            self._set_message("stop requested for %s; polling canonical status "
                              "(not shown stopped until terminal)" % task_id)
        else:
            self._set_message("stop refused: %s"
                              % model.status_error_view(self._result_dict(result)))
        self.request_refresh()

    def _submit_run_mode(self, run_mode: str) -> None:
        payload = self._payload_snapshot()
        run_view = model.build_run_view(payload, self.attach_run)
        task_id = self._task_id(run_view)
        if not task_id:
            self._set_message("No run to change mode for")
            return
        result = self.facade.post("/api/v3/research/run-mode",
                                  {"task_id": task_id, "run_mode": run_mode,
                                   "reason": "operator"})
        if result.ok:
            data = result.data if isinstance(result.data, dict) else {}
            self._set_message("run mode requested: %s; %s"
                              % (data.get("run_mode") or run_mode,
                                 data.get("note") or "applies at next checkpoint"))
        else:
            self._set_message("run-mode refused: %s"
                              % model.status_error_view(self._result_dict(result)))
        self.request_refresh()

    def _submit_apply(self) -> None:
        payload = self._payload_snapshot()
        run_view = model.build_run_view(payload, self.attach_run)
        task_id = self._task_id(run_view)
        if not task_id:
            self._set_message("No task to apply")
            return
        result = self.facade.post("/api/v3/research/apply", {"task_id": task_id})
        outcome = model.apply_result_view(self._result_dict(result))
        if outcome["outcome"] == "applied":
            self._set_message("applied: %s" % (outcome.get("message") or outcome.get("commit")))
        else:
            code = outcome.get("code") or outcome.get("error") or "error"
            self._set_message("apply %s: %s %s"
                              % (outcome["outcome"], code, outcome.get("message") or ""))
        self.request_refresh()

    def _submit_provider_key(self, record_id: str, secret: str) -> None:
        if not record_id:
            self._set_message("provider id is required")
            return
        result = self.facade.post("/api/v3/providers/records/key",
                                  {"id": record_id, "api_key": secret})
        # Never include the key value in any message or log.
        if result.ok:
            data = result.data if isinstance(result.data, dict) else {}
            self._set_message("provider key for %s: %s"
                              % (record_id, data.get("message") or "key stored write-only"))
        else:
            self._set_message("provider key failed: %s"
                              % model.status_error_view(self._result_dict(result)))
        self.request_refresh()

    def _submit_provider_remove(self, record_id: str) -> None:
        if not record_id:
            self._set_message("provider id is required")
            return
        result = self.facade.post("/api/v3/providers/records/remove", {"id": record_id})
        if result.ok:
            self._set_message("provider record removed: %s" % record_id)
        else:
            self._set_message("provider remove failed: %s"
                              % model.status_error_view(self._result_dict(result)))
        self.request_refresh()

    def _submit_workspace_use_user(self) -> None:
        result = self.facade.post("/api/v3/settings/workspace/use-user", {})
        if result.ok:
            data = result.data if isinstance(result.data, dict) else {}
            self._set_message("workspace switched to user mode (%s)"
                              % (data.get("badge") or "saved"))
        else:
            self._set_message("workspace write failed: %s"
                              % model.status_error_view(self._result_dict(result)))
        self.request_refresh()

    def _submit_workspace_open(self, path: str) -> None:
        if not path.strip():
            self._set_message("workspace path is required")
            return
        result = self.facade.post("/api/v3/settings/workspace/open",
                                  {"path": path.strip()})
        if result.ok:
            data = result.data if isinstance(result.data, dict) else {}
            self._set_message("workspace bound: %s (%s)"
                              % (data.get("active_path") or path.strip(),
                                 data.get("badge") or "saved"))
        else:
            self._set_message("workspace open failed: %s"
                              % model.status_error_view(self._result_dict(result)))
        self.request_refresh()

    def _submit_provider_add(self, body: Dict[str, Any]) -> None:
        result = self.facade.post("/api/v3/providers/records", body)
        if result.ok:
            data = result.data if isinstance(result.data, dict) else {}
            self._set_message("provider record %s: %s"
                              % (body.get("id") or "?",
                                 "replaced" if data.get("replaced") else "saved"))
        else:
            self._set_message("provider add failed: %s"
                              % model.status_error_view(self._result_dict(result)))
        self.request_refresh()

    def _submit_provider_revert(self) -> None:
        result = self.facade.post("/api/v3/providers/records/revert", {})
        if result.ok:
            data = result.data if isinstance(result.data, dict) else {}
            self._set_message("provider write reverted: %s"
                              % (data.get("reverted") or data.get("id") or "ok"))
        else:
            self._set_message("provider revert failed: %s"
                              % model.status_error_view(self._result_dict(result)))
        self.request_refresh()

    def _submit_provider_promote(self, record_id: str) -> None:
        if not record_id.strip():
            self._set_message("provider id is required")
            return
        result = self.facade.post("/api/v3/providers/records/promote",
                                  {"id": record_id.strip()})
        if result.ok:
            self._set_message("provider promoted into store: %s" % record_id.strip())
        else:
            self._set_message("provider promote failed: %s"
                              % model.status_error_view(self._result_dict(result)))
        self.request_refresh()

    def _submit_provider_discover(self, record_id: str) -> None:
        if not record_id.strip():
            self._set_message("provider id is required")
            return
        record_id = record_id.strip().lower()
        result = self.facade.post("/api/v3/providers/discover", {"id": record_id})
        if result.ok:
            data = result.data if isinstance(result.data, dict) else {}
            models = []
            for row in _list(data.get("models")):
                if isinstance(row, dict) and row.get("id"):
                    models.append({"id": str(row.get("id")),
                                   "name": str(row.get("name") or row.get("id"))})
                elif isinstance(row, str) and row:
                    models.append({"id": row, "name": row})
            self.discovered_models = {"id": record_id, "models": models}
            lines = ["provider: %s" % record_id,
                     "discovered %d model(s)" % len(models)]
            for row in models[:20]:
                lines.append("  %s" % row["id"])
            if len(models) > 20:
                lines.append("  … %d more" % (len(models) - 20))
            lines.extend(["", "Save with palette command provider_save_models."])
            self.open_text_overlay("report", {"title": "Discovered provider models",
                                              "lines": lines})
            self._set_message("discovered %d model(s) for %s" % (len(models), record_id))
        else:
            self._set_message("provider discover failed: %s"
                              % model.status_error_view(self._result_dict(result)))
        self.request_refresh()

    def _submit_provider_save_models(self, data: Dict[str, Any]) -> None:
        record_id = str(data.get("id") or "").strip().lower()
        rows = [row for row in _list(data.get("models")) if isinstance(row, dict)
                and row.get("id")]
        if not record_id or not rows:
            self._set_message("discover a provider record with models first")
            return
        result = self.facade.post("/api/v3/providers/records/models",
                                  {"id": record_id, "models": rows})
        if result.ok:
            body = result.data if isinstance(result.data, dict) else {}
            self._set_message("saved %d model(s) for %s"
                              % (len(rows), record_id))
            if body.get("pruned"):
                self._set_message("saved %d model(s) for %s; pruned %s"
                                  % (len(rows), record_id, body.get("pruned")))
        else:
            self._set_message("provider models save failed: %s"
                              % model.status_error_view(self._result_dict(result)))
        self.request_refresh()

    def _submit_reference_remove(self, source_id: str) -> None:
        if not source_id.strip():
            self._set_message("source id is required")
            return
        result = self.facade.post("/api/v3/references/remove",
                                  {"id": source_id.strip()})
        if result.ok:
            self._set_message("curated source removed: %s (bytes kept in trash)"
                              % source_id.strip())
        else:
            self._set_message("source remove failed: %s"
                              % model.status_error_view(self._result_dict(result)))
        self.request_refresh()

    def _submit_route_save(self, body: Dict[str, Any]) -> None:
        result = self.facade.post("/api/v3/providers/routes/save", body)
        if result.ok:
            data = result.data if isinstance(result.data, dict) else {}
            self._set_message("route saved: %s → %s"
                              % (body.get("harness") or "?",
                                 data.get("provider_id") or body.get("provider_id") or ""))
        else:
            self._set_message("route save failed: %s"
                              % model.status_error_view(self._result_dict(result)))
        self.request_refresh()

    def _submit_route_remove(self, harness: str) -> None:
        if not harness.strip():
            self._set_message("harness id is required")
            return
        result = self.facade.post("/api/v3/providers/routes/remove",
                                  {"harness": harness.strip().lower()})
        if result.ok:
            self._set_message("route removed for %s" % harness.strip().lower())
        else:
            self._set_message("route remove failed: %s"
                              % model.status_error_view(self._result_dict(result)))
        self.request_refresh()

    def _current_task_id(self) -> str:
        payload = self._payload_snapshot()
        run_view = model.build_run_view(payload, self.attach_run)
        return self._task_id(run_view)

    def _submit_export(self, fmt: str) -> None:
        allowed = ("md", "pdf", "json", "claims", "tex", "tex_pdf")
        if fmt not in allowed:
            self._set_message("export format must be one of " + ", ".join(allowed))
            return
        task = self._current_task_id()
        if not task:
            self._set_message("No task available to export")
            return
        result = self.facade.post("/api/v3/research/export",
                                  {"task_id": task, "format": fmt})
        if result.ok:
            data = result.data if isinstance(result.data, dict) else {}
            blockers = data.get("blockers") or []
            ready = data.get("paper_ready")
            message = "export %s: %s (%s bytes)" % (
                fmt, data.get("path") or "written", data.get("bytes") or "?")
            if blockers:
                message += "; blockers: " + ", ".join(str(b) for b in blockers)
            elif ready is False:
                message += "; paper_ready=false"
            self._set_message(message)
        else:
            self._set_message("export failed: %s"
                              % model.status_error_view(self._result_dict(result)))
        self.request_refresh()

    def _submit_final_save(self, fmt: str) -> None:
        allowed = ("md", "html", "svg", "artifact", "tex")
        if fmt not in allowed:
            self._set_message("save format must be one of " + ", ".join(allowed))
            return
        task = self._current_task_id()
        if not task:
            self._set_message("No task available to save")
            return
        result = self.facade.post("/api/v3/research/final-output-save",
                                  {"task_id": task, "format": fmt})
        if result.ok:
            data = result.data if isinstance(result.data, dict) else {}
            self._set_message("final output saved: %s (%s)"
                              % (data.get("path") or "written", fmt))
        else:
            self._set_message("final save failed: %s"
                              % model.status_error_view(self._result_dict(result)))
        self.request_refresh()

    def _submit_final_tex(self) -> None:
        task = self._current_task_id()
        if not task:
            self._set_message("No task available for LaTeX")
            return
        result = self.facade.post("/api/v3/research/final-output-tex",
                                  {"task_id": task})
        if result.ok:
            data = result.data if isinstance(result.data, dict) else {}
            tex = str(data.get("tex") or "")
            lines = [
                "task: %s   filename: %s" % (data.get("task_id") or task,
                                             data.get("filename") or "report.tex"),
                "paper_type: %s   paper_ready: %s"
                % (data.get("paper_type") or "—",
                   data.get("paper_ready") if data.get("paper_ready") is not None else "—"),
                "paper grounding: %s"
                % (_dict(data.get("paper_grounding")).get("status") or "not reported"),
            ]
            blockers = data.get("blockers") or []
            if blockers:
                lines.append("blockers: " + ", ".join(str(b) for b in blockers))
            lines.append("")
            lines.extend(render.wrap_markdown(tex, 68, max_lines=18))
            self.open_text_overlay("final", {"title": "LaTeX manuscript source",
                                             "lines": lines})
            self._set_message("LaTeX manuscript generated (%d bytes)%s"
                              % (len(tex), ("; blockers: " + ", ".join(
                                  str(b) for b in blockers)) if blockers else ""))
        else:
            self._set_message("LaTeX failed: %s"
                              % model.status_error_view(self._result_dict(result)))
        self.request_refresh()

    def _submit_final_review(self, artifact_id: str) -> None:
        if not artifact_id.strip():
            self._set_message("artifact id is required")
            return
        task = self._current_task_id()
        if not task:
            self._set_message("No task available to review")
            return
        result = self.facade.post("/api/v3/research/final-output-review",
                                  {"task_id": task, "artifact_id": artifact_id.strip()})
        if result.ok:
            data = result.data if isinstance(result.data, dict) else {}
            lines = [
                "artifact: %s" % artifact_id.strip(),
                "advisory: %s   authorized_action: %s"
                % (data.get("advisory"), data.get("authorized_action")),
                "ok: %s   unavailable: %s"
                % (data.get("ok"), data.get("unavailable", False)),
                "reason: %s" % (data.get("reason") or "—"),
                "model: %s" % (data.get("model") or "—"),
                "recorded: %s" % (data.get("recorded", False)),
                "",
                "Advisory review only: it never accepts, rejects or rewrites output.",
            ]
            self.open_text_overlay("report", {"title": "Advisory artifact review",
                                              "lines": lines})
            self._set_message("advisory review: %s"
                              % ("unavailable: " + str(data.get("reason"))
                                 if data.get("unavailable") else "recorded"))
        else:
            self._set_message("review failed: %s"
                              % model.status_error_view(self._result_dict(result)))
        self.request_refresh()

    def _submit_review_decision(self, artifact_id: str, decision: str) -> None:
        if not artifact_id.strip() or decision not in ("acknowledge", "dismiss"):
            self._set_message("artifact id and decision (acknowledge|dismiss) are required")
            return
        task = self._current_task_id()
        if not task:
            self._set_message("No task available for review decision")
            return
        result = self.facade.post(
            "/api/v3/research/final-output-review-decision",
            {"task_id": task, "artifact_id": artifact_id.strip(),
             "decision": decision})
        if result.ok:
            data = result.data if isinstance(result.data, dict) else {}
            self._set_message("review decision recorded: %s for %s (advisory=%s, "
                              "authorized_action=%s)"
                              % (data.get("decision") or decision, artifact_id.strip(),
                                 data.get("advisory"), data.get("authorized_action")))
        else:
            self._set_message("review decision failed: %s"
                              % model.status_error_view(self._result_dict(result)))
        self.request_refresh()

    def _open_report(self, task_id: Optional[str] = None) -> None:
        payload = self._payload_snapshot()
        run_view = model.build_run_view(payload, self.attach_run)
        task = task_id or self._task_id(run_view)
        body = {"task_id": task} if task else {}
        data, error = self.facade.read_overlay("/api/v3/research/report", body)
        payload = self._payload_snapshot()
        errors = dict(payload.get("errors") or {})
        if error:
            errors["/api/v3/research/report"] = error
        else:
            payload["report"] = data if isinstance(data, dict) else {"report": data}
        payload["errors"] = errors
        with self.lock:
            merged = dict(self.payloads)
            merged["report"] = payload.get("report")
            merged_errors = dict(merged.get("errors") or {})
            if error:
                merged_errors["/api/v3/research/report"] = error
            else:
                merged_errors.pop("/api/v3/research/report", None)
            merged["errors"] = merged_errors
            self.payloads = merged
        self.open_text_overlay("report", screens.report_overlay(payload))

    def _open_evidence(self) -> None:
        payload = self._payload_snapshot()
        run_view = model.build_run_view(payload, self.attach_run)
        task = self._task_id(run_view)
        data, error = self.facade.read_overlay(
            "/api/v3/research/tree", {"task_id": task} if task else {})
        payload = self._payload_snapshot()
        errors = dict(payload.get("errors") or {})
        if error:
            errors["/api/v3/research/tree"] = error
        else:
            payload["evidence_tree"] = data if isinstance(data, dict) else {"nodes": []}
        payload["errors"] = errors
        with self.lock:
            merged = dict(self.payloads)
            if not error:
                merged["evidence_tree"] = payload.get("evidence_tree")
            merged_errors = dict(merged.get("errors") or {})
            if error:
                merged_errors["/api/v3/research/tree"] = error
            merged["errors"] = merged_errors
            self.payloads = merged
        self.open_text_overlay("evidence", screens.evidence_overlay(payload))

    def _open_logs(self) -> None:
        payload = self._payload_snapshot()
        run_view = model.build_run_view(payload, self.attach_run)
        task = self._task_id(run_view)
        data, error = self.facade.read_overlay(
            "/api/v3/research/logs", {"task_id": task, "tail": 200} if task else {})
        payload = self._payload_snapshot()
        errors = dict(payload.get("errors") or {})
        if error:
            errors["/api/v3/research/logs"] = error
        else:
            logs = data if isinstance(data, dict) else {"lines": []}
            self.log_ring.clear()
            self.log_ring.extend(_list(logs.get("lines")))
            logs = dict(logs)
            logs["lines"] = self.log_ring.lines()
            if self.log_ring.hidden:
                logs["ring_hidden_marker"] = self.log_ring.hidden_marker()
            payload["logs"] = logs
        payload["errors"] = errors
        with self.lock:
            merged = dict(self.payloads)
            if not error:
                merged["logs"] = payload.get("logs")
            merged_errors = dict(merged.get("errors") or {})
            if error:
                merged_errors["/api/v3/research/logs"] = error
            merged["errors"] = merged_errors
            self.payloads = merged
        self.open_text_overlay("logs", screens.logs_overlay(payload))

    def _open_final_output(self) -> None:
        payload = self._payload_snapshot()
        run_view = model.build_run_view(payload, self.attach_run)
        task = self._task_id(run_view)
        data, error = self.facade.read_overlay(
            "/api/v3/research/final-output", {"task_id": task} if task else {})
        payload = self._payload_snapshot()
        errors = dict(payload.get("errors") or {})
        if error:
            errors["/api/v3/research/final-output"] = error
        else:
            payload["final_output"] = data if isinstance(data, dict) else {}
        payload["errors"] = errors
        with self.lock:
            merged = dict(self.payloads)
            if not error:
                merged["final_output"] = payload.get("final_output")
            merged_errors = dict(merged.get("errors") or {})
            if error:
                merged_errors["/api/v3/research/final-output"] = error
            merged["errors"] = merged_errors
            self.payloads = merged
        self.open_text_overlay("final", screens.final_output_overlay(payload))

    # ── palette ---------------------------------------------------------
    def _run_palette_command(self, command: str) -> None:
        self.close_overlay()
        if command in screens.DESTINATION_NAMES:
            self.switch_destination(command)
        elif command == "open_report":
            self._open_report()
        elif command == "inspect_evidence":
            self._open_evidence()
        elif command == "open_logs":
            self._open_logs()
        elif command == "final_output":
            self._open_final_output()
        elif command == "preview_plan":
            self._preview_plan()
        elif command == "launch_run":
            self._start_launch_flow()
        elif command == "steer":
            self._start_steer_flow()
        elif command == "stop":
            self._start_stop_flow()
        elif command == "run_mode":
            self._start_run_mode_flow()
        elif command == "apply":
            self._start_apply_flow()
        elif command == "export":
            self._start_export_flow()
        elif command == "final_save":
            self._start_final_save_flow()
        elif command == "final_tex":
            self._start_final_tex_flow()
        elif command == "final_review":
            self._start_final_review_flow()
        elif command == "final_review_decision":
            self._start_review_decision_flow()
        elif command == "workspace_open":
            self._start_workspace_open_flow()
        elif command == "provider_add":
            self._start_provider_add_flow()
        elif command == "provider_discover":
            self._start_provider_discover_flow()
        elif command == "provider_save_models":
            self._start_provider_save_models_flow()
        elif command == "provider_revert":
            self._start_provider_revert_flow()
        elif command == "provider_promote":
            self._start_provider_promote_flow()
        elif command == "route_save":
            self._start_route_save_flow()
        elif command == "route_remove":
            self._start_route_remove_flow()
        elif command == "reference_remove":
            self._start_reference_remove_flow()
        elif command == "refresh":
            self._set_message("refresh requested")
            self.request_refresh()
        elif command == "context":
            self.open_context_overlay()
        elif command == "permissions":
            self.cycle_permission_mode()
        elif command == "transcript":
            self.open_transcript()
        elif command == "copy_transcript":
            self.copy_transcript()
        elif command == "session_status":
            self.session_status()
        elif command == "session_resume":
            self.session_resume()
        elif command == "session_fork":
            self.session_fork()
        elif command == "session_rewind":
            self.session_rewind()
        elif command == "session_clear":
            self.session_clear()
        elif command == "fullscreen":
            self.toggle_fullscreen()

    def toggle_fullscreen(self) -> bool:
        self.fullscreen = not self.fullscreen
        self._journal("fullscreen", enabled=self.fullscreen)
        self._set_message("fullscreen focus %s" % ("on" if self.fullscreen else "off"))
        self._session_checkpoint("fullscreen")
        self.dirty.set()
        return self.fullscreen

    _SLASH_ALIASES = {
        "report": "open_report", "open_report": "open_report",
        "evidence": "inspect_evidence", "tree": "inspect_evidence",
        "inspect_evidence": "inspect_evidence",
        "logs": "open_logs", "open_logs": "open_logs",
        "final": "final_output", "final_output": "final_output",
        "plan": "preview_plan", "preview_plan": "preview_plan",
        "run": "launch_run", "launch_run": "launch_run", "ask": "launch_run",
        "steer": "steer", "stop": "stop", "mode": "run_mode",
        "run_mode": "run_mode", "apply": "apply", "export": "export",
        "final_save": "final_save", "final_tex": "final_tex",
        "final_review": "final_review",
        "final_review_decision": "final_review_decision",
        "workspace_open": "workspace_open",
        "provider_add": "provider_add", "provider_discover": "provider_discover",
        "provider_save_models": "provider_save_models",
        "provider_revert": "provider_revert", "provider_promote": "provider_promote",
        "route_save": "route_save", "route_remove": "route_remove",
        "reference_remove": "reference_remove", "refresh": "refresh",
        "help": "help", "context": "context", "contexts": "context",
        "permissions": "permissions", "perms": "permissions",
        "transcript": "transcript", "detail": "transcript",
        "copy": "copy_transcript", "copy_transcript": "copy_transcript",
        "session": "session_status", "session_status": "session_status",
        "resume": "session_resume", "session_resume": "session_resume",
        "fork": "session_fork", "session_fork": "session_fork",
        "rewind": "session_rewind", "session_rewind": "session_rewind",
        "clear": "session_clear", "session_clear": "session_clear",
        "fullscreen": "fullscreen", "zen": "fullscreen",
        "quit": "__quit__", "exit": "__quit__",
    }

    def run_slash_command(self, text: str) -> bool:
        """Run a ``/`` or ``:`` command alias through the palette/session handlers."""
        raw = str(text or "").strip()
        if raw.startswith(("/", ":")):
            raw = raw[1:]
        parts = raw.split()
        if not parts:
            self._set_message("empty slash command; try /help")
            return False
        name = parts[0].lower()
        argument = " ".join(parts[1:]).strip()
        self._journal("slash_command", name=name, argument=argument)
        if name in ("help", "?"):
            self.open_help()
            return True
        if name in ("status", "session_status"):
            self.session_status()
            return True
        if name in ("quit", "exit"):
            self.quitting = True
            return True
        if name in screens.DESTINATION_NAMES:
            self._run_palette_command(name)
            return True
        if name in ("permissions", "perms"):
            if argument:
                return self.set_permission_mode(argument)
            self.cycle_permission_mode()
            return True
        if name == "session":
            if not argument:
                self.session_status()
                return True
            action = argument.split()[0].lower()
            if action in ("resume", "fork", "rewind", "clear", "status"):
                if action == "status":
                    self.session_status()
                elif action == "resume":
                    self.session_resume()
                elif action == "fork":
                    self.session_fork()
                elif action == "rewind":
                    self.session_rewind()
                elif action == "clear":
                    self.session_clear()
                return True
            self._set_message("unknown session command: %s" % action)
            return False
        command = self._SLASH_ALIASES.get(name)
        if command is None:
            self._set_message("unknown slash command: /%s" % name)
            return False
        if command == "__quit__":
            self.quitting = True
            return True
        self._run_palette_command(command)
        return True

    def open_slash_palette(self) -> None:
        self.open_palette()
        self.palette_slash = True
        self.overlay_input = ""
        self._reset_input_editor()

    def context_completions(self, prefix: str = "") -> List[str]:
        """Service-known ``@`` context tokens for composer completion."""
        payload = self._payload_snapshot()
        items: List[str] = ["@context-field"]
        supported, _rows = model.supported_modes(payload.get("modes"))
        for mode in supported:
            items.append("@mode:%s" % mode)
        providers = _dict(payload.get("providers_status"))
        for row in providers.get("providers") or []:
            if isinstance(row, dict) and row.get("id"):
                items.append("@provider:%s" % row.get("id"))
        runs = _dict(payload.get("runs"))
        for row in runs.get("recent") or []:
            if isinstance(row, dict) and row.get("task_id"):
                items.append("@run:%s" % row.get("task_id"))
        reports = _dict(payload.get("library_reports"))
        for row in reports.get("reports") or []:
            if isinstance(row, dict) and row.get("task_id"):
                items.append("@report:%s" % row.get("task_id"))
        seen = set()
        unique = []
        for item in items:
            if item not in seen:
                seen.add(item)
                unique.append(item)
        needle = ("@" + str(prefix or "")).lower()
        return [item for item in unique if item.lower().startswith(needle)]

    def _composer_context_prefix(self) -> str:
        text = self.draft
        match = re.search(r"(?:^|\s)@([A-Za-z0-9_.:/-]*)$", text)
        return match.group(1) if match else ""

    def _update_completions(self) -> None:
        if not self.editing_composer or "@" not in self.draft:
            self.completion_candidates = []
            self.completion_index = 0
            return
        prefix = self._composer_context_prefix()
        if prefix is None:
            self.completion_candidates = []
            return
        self.completion_candidates = self.context_completions(prefix)
        self.completion_index = 0

    def accept_completion(self) -> bool:
        if not self.completion_candidates:
            return False
        choice = self.completion_candidates[
            self.completion_index % len(self.completion_candidates)]
        self.completion_index += 1
        match = re.search(r"@[A-Za-z0-9_.:/-]*$", self.draft)
        if match:
            self.draft = self.draft[:match.start()] + choice
        else:
            self.draft = self.draft + choice
        self._sync_composer_from_draft()
        self.composer.cursor = len(self.draft)
        self._invalidate_plan()
        self._set_message("context completion: %s" % choice)
        return True

    # ── flow starters ---------------------------------------------------
    def switch_destination(self, destination: str) -> None:
        if destination not in screens.DESTINATION_NAMES:
            return
        self.destination = destination
        self.selected = 0
        self.focus_offset = 0
        self.inspector_toggle = False
        self.editing_composer = False
        self._set_message("")
        self._session_checkpoint("destination")
        self.request_refresh()

    def _supported_mode_list(self) -> List[str]:
        payload = self._payload_snapshot()
        supported, _rows = model.supported_modes(payload.get("modes"))
        return supported

    def _cycle_mode(self) -> None:
        supported = self._supported_mode_list()
        if not supported:
            self._set_message("supported mode list unavailable")
            return
        current = model.normalize_mode(self.selected_mode or "swarm_convergence")
        try:
            index = supported.index(current)
        except ValueError:
            index = -1
        self.selected_mode = supported[(index + 1) % len(supported)]
        self._set_message("run mode selected: %s" % self.selected_mode)

    def _start_preview_flow(self) -> None:
        if not self.draft.strip():
            self._begin_composer_edit()
            self._set_message("Composer editing: type the question; Enter previews plan; Esc leaves edit")
            return
        # Enter on an already-previewed draft opens the approval confirmation
        # (still requiring the typed word "run"); a changed draft re-previews.
        if self.plan_payload and self._plan_draft == self.draft.strip():
            self._start_launch_flow()
            return
        self._preview_plan()

    def _start_launch_flow(self) -> None:
        if not self.draft.strip():
            self._set_message("Composer is empty; type a question first")
            return
        if self.plan_payload:
            summary = model.plan_summary(self.plan_payload)
            plan_lines = [
                "Launch research run for the current plan.",
                "question: %s" % summary.get("question", self.draft)[:160],
                "mode: %s" % (self.selected_mode or "swarm_convergence"),
                "category: %s" % (summary.get("category") or "general"),
                "POST /api/v3/research/ask starts a new run when the lock is free.",
            ]
            self.overlay_meta = {"plan_raw": summary.get("raw") or {}}
        else:
            plan_lines = [
                "Launch research run? No plan preview has been opened yet.",
                "question: %s" % self.draft[:160],
                "mode: %s" % (self.selected_mode or "swarm_convergence"),
            ]
        self._gate_write("ask", "Confirm run launch", plan_lines, "word:run",
                         {"plan_raw": self.overlay_meta.get("plan_raw") or {}})

    def _start_steer_flow(self) -> None:
        payload = self._payload_snapshot()
        run_view = model.build_run_view(payload, self.attach_run)
        if not self._task_id(run_view):
            self._set_message("No run available to steer")
            return
        if run_view.get("terminal"):
            self._set_message("Run is terminal (%s); steering disabled" % run_view.get("status_state"))
            return
        self.open_input("Steer run", "Steering instruction (applies at next round boundary)",
                        {"next": "steer"})

    def _start_stop_flow(self) -> None:
        payload = self._payload_snapshot()
        run_view = model.build_run_view(payload, self.attach_run)
        task = self._task_id(run_view)
        if not task:
            self._set_message("No run available to stop")
            return
        lines = [
            "Request stop for %s?" % task,
            "The API writes research_stop.json; no signal is sent to any process.",
            "The TUI keeps polling until the canonical contract reaches terminal.",
        ]
        self._gate_write("stop", "Confirm stop", lines, "word:stop",
                         {"task_id": task}, destructive=True)

    def _start_run_mode_flow(self) -> None:
        payload = self._payload_snapshot()
        run_view = model.build_run_view(payload, self.attach_run)
        if not self._task_id(run_view):
            self._set_message("No run available for run-mode change")
            return
        self.open_input("Change run mode", "run mode: live, background or auto_kill",
                        {"next": "run_mode"}, initial="live")

    def _start_apply_flow(self) -> None:
        payload = self._payload_snapshot()
        run_view = model.build_run_view(payload, self.attach_run)
        task = self._task_id(run_view)
        if not task:
            self._set_message("No task available to apply")
            return
        lines = [
            "Fast-forward the finished sequential chain winner into the operator branch?",
            "task: %s   mode: %s   status: %s" % (task, run_view.get("mode"),
                                                 run_view.get("status_state")),
            "This is separate from run start and can change the current git branch.",
            "Refusals (E_SEQ_NOTHING_TO_APPLY, E_SEQ_BAD_CONFIG, E_SEQ_GIT_VIOLATION)",
            "are shown verbatim; the TUI never retries automatically.",
        ]
        self._gate_write("apply", "Confirm apply chain winner", lines, "word:apply",
                         {"task_id": task}, destructive=True)

    def _start_provider_key_flow(self) -> None:
        payload = self._payload_snapshot()
        providers = _dict(payload.get("providers_status"))
        rows = [row for row in (providers.get("providers") or []) if isinstance(row, dict)]
        default_id = ""
        for row in rows:
            if row.get("key_state") == "missing" and row.get("api_key_env"):
                default_id = str(row.get("id") or "")
                break
        if not default_id and rows:
            default_id = str(rows[0].get("id") or "")
        self.open_input("Provider key", "provider record id", {"next": "provider_key_id"},
                        initial=default_id,
                        hint="The key is requested next as hidden write-only input.")

    def _start_provider_remove_flow(self) -> None:
        payload = self._payload_snapshot()
        providers = _dict(payload.get("providers_status"))
        rows = [row for row in (providers.get("providers") or []) if isinstance(row, dict)]
        default_id = str(rows[0].get("id") or "") if rows else ""
        self.open_input("Remove provider record", "provider record id",
                        {"next": "provider_remove_id"}, initial=default_id)

    def _start_export_flow(self) -> None:
        self.open_input("Export report",
                        "format: md, pdf, json, claims, tex, tex_pdf",
                        {"next": "export_format"}, initial="md",
                        hint="Compilation errors (e.g. tex_pdf 503) are shown verbatim.")

    def _start_final_save_flow(self) -> None:
        self.open_input("Save final output",
                        "format: md, html, svg, artifact, tex",
                        {"next": "final_save_format"}, initial="md",
                        hint="Saved through POST /api/v3/research/final-output-save.")

    def _start_final_tex_flow(self) -> None:
        task = self._current_task_id()
        if not task:
            self._set_message("No task available for LaTeX")
            return
        lines = ["Generate the deterministic LaTeX manuscript source for %s?" % task,
                 "POST /api/v3/research/final-output-tex (no publication or citation insertion)."]
        self._gate_write("final_tex", "Confirm LaTeX generation", lines, "confirm",
                         {"task_id": task})

    def _start_final_review_flow(self) -> None:
        if not self._current_task_id():
            self._set_message("No task available to review")
            return
        self.open_input("Advisory artifact review", "artifact id",
                        {"next": "final_review_artifact"},
                        hint="Advisory only; never accepts/rejects/rewrites output.")

    def _start_review_decision_flow(self) -> None:
        if not self._current_task_id():
            self._set_message("No task available for review decision")
            return
        self.open_input("Review decision", "artifact id",
                        {"next": "review_decision_artifact"})

    def _start_workspace_open_flow(self) -> None:
        self.open_input("Bind workspace", "design workspace path",
                        {"next": "workspace_open_path"},
                        hint="POST /api/v3/settings/workspace/open; saved atomically.")

    def _start_provider_add_flow(self) -> None:
        self.open_input("Add provider record", "record id",
                        {"next": "provider_add_id", "data": {}},
                        hint="A record names id, provider, model; never a key value.")

    def _start_provider_revert_flow(self) -> None:
        lines = ["Restore the provider list from the most recent write receipt?",
                 "Refuses if the config changed after that write (no silent overwrite)."]
        self._gate_write("provider_revert", "Confirm provider revert", lines,
                         "confirm", {})

    def _start_provider_promote_flow(self) -> None:
        self.open_input("Promote provider record",
                        "configuration provider id to copy into the provider store",
                        {"next": "provider_promote_id"})

    def _start_route_save_flow(self) -> None:
        self.open_input("Save harness route", "harness id",
                        {"next": "route_save_harness", "data": {}})

    def _start_route_remove_flow(self) -> None:
        self.open_input("Remove harness route", "harness id",
                        {"next": "route_remove_harness"})

    def _start_provider_discover_flow(self) -> None:
        self.open_input("Discover provider models", "provider record id",
                        {"next": "provider_discover_id"})

    def _start_provider_save_models_flow(self) -> None:
        if not self.discovered_models or not self.discovered_models.get("models"):
            self._set_message("discover a provider record with models first")
            return
        data = {"id": self.discovered_models.get("id"),
                "models": list(self.discovered_models.get("models"))}
        lines = ["Save %d discovered model(s) for %s?"
                 % (len(data["models"]), data["id"]),
                 "POST /api/v3/providers/records/models"]
        self._gate_write("provider_save_models", "Confirm model list save", lines,
                         "confirm", {"data": data})

    def _start_reference_remove_flow(self) -> None:
        self.open_input("Remove curated source", "source id",
                        {"next": "reference_remove_id"},
                        hint="Marks removed; bytes stay in trash with 30-day retention.")

    # ── overlay key handling --------------------------------------------
    def _handle_overlay_key(self, key: Any) -> None:
        if self.overlay_kind is None:
            return
        if self.overlay_kind == "palette":
            self._handle_palette_key(key)
            return
        if self.overlay_kind in ("help", "report", "evidence", "logs", "final",
                                 "transcript", "context", "session"):
            self._handle_detail_overlay_key(key)
            return
        if self.overlay_kind == "plan":
            if key in ("ESC",):
                self.close_overlay()
                return
            if key == "ENTER":
                plan_raw = dict(self.overlay_meta.get("plan_raw") or {})
                self.overlay_kind = None
                self.overlay = None
                self.overlay_meta = {"plan_raw": plan_raw}
                self._start_launch_flow()
            return
        if self.overlay_kind == "confirm":
            self._handle_confirm_key(key)
            return
        if self.overlay_kind in ("input", "secret_input"):
            if key == "ESC":
                self.close_overlay()
                return
            self._delegate_input_key(key)
            return

    def _handle_detail_overlay_key(self, key: Any) -> None:
        if key == "ESC":
            self.close_overlay()
            return
        if key in ("j", "DOWN"):
            self.overlay_scroll += 1
        elif key in ("k", "UP"):
            self.overlay_scroll = max(0, self.overlay_scroll - 1)
        elif key == "PAGE_DOWN":
            self.overlay_scroll += 10
        elif key == "PAGE_UP":
            self.overlay_scroll = max(0, self.overlay_scroll - 10)
        elif key == "g":
            self.overlay_scroll = 0
        elif key == "G":
            lines = list((self.overlay or {}).get("lines") or [])
            self.overlay_scroll = max(0, len(lines) - 1)
        elif key == "c":
            self.copy_overlay()
        elif key in ("ENTER", "?"):
            self.close_overlay()

    def _handle_palette_key(self, key: Any) -> None:
        if self.palette_slash:
            if key == "ESC":
                self.palette_slash = False
                self.overlay_input = ""
                self._reset_input_editor()
                return
            result = self.input_editor.handle_key(key)
            if result.action == "submit":
                text = self.input_editor.expanded_text()
                self.close_overlay()
                self.run_slash_command(text)
                return
            if result.action == "cancel":
                self.close_overlay()
                return
            if result.action in ("changed", "history", "search"):
                self.overlay_input = self.input_editor.text
                self.palette_query = self.overlay_input
                self._refresh_input_overlay()
            return
        if key == "ESC":
            self.close_overlay()
            return
        if key in ("j", "DOWN"):
            self.palette_index = (self.palette_index + 1) % len(PALETTE_COMMANDS)
        elif key in ("k", "UP"):
            self.palette_index = (self.palette_index - 1) % len(PALETTE_COMMANDS)
        elif key == "ENTER":
            command = PALETTE_COMMANDS[self.palette_index][0]
            self._run_palette_command(command)
        elif key in screens.KEY_TO_DESTINATION:
            self._run_palette_command(screens.KEY_TO_DESTINATION[str(key)])
        elif key in (":", "?"):
            self.close_overlay()
        elif key == "/":
            self.palette_slash = True
            self.overlay_input = ""
            self._reset_input_editor()

    def _delegate_input_key(self, key: Any) -> None:
        self._sync_input_editor_from_overlay()
        result = self.input_editor.handle_key(key)
        if result.action == "submit":
            self.overlay_input = self.input_editor.expanded_text()
            if self.overlay_kind == "input":
                value = self.overlay_input.strip()
                if value and (not self.input_history or self.input_history[-1] != value):
                    self.input_history.append(value)
            self._submit_overlay_input()
            return
        if result.action == "cancel":
            self.close_overlay()
            return
        if result.action in ("changed", "history", "search", "newline"):
            self.overlay_input = self.input_editor.text
            self._refresh_input_overlay()

    def _handle_confirm_key(self, key: Any) -> None:
        meta = self.overlay_meta
        approval = meta.get("approval")
        if meta.get("feedback_mode"):
            if key == "ESC":
                meta["feedback_mode"] = False
                if approval is not None:
                    approval.feedback_mode = False
                self.overlay_input = ""
                self._reset_input_editor()
                self._refresh_input_overlay()
                return
            result = self.input_editor.handle_key(key)
            if result.action == "submit":
                reason = self.input_editor.expanded_text().strip()
                if not reason:
                    self._set_message("deny reason is empty; type a reason or Esc")
                    return
                self._deny_action(meta, "deny_feedback", reason)
                return
            if result.action == "cancel":
                meta["feedback_mode"] = False
                if approval is not None:
                    approval.feedback_mode = False
                self.overlay_input = ""
                self._reset_input_editor()
                self._refresh_input_overlay()
                return
            if result.action in ("changed",):
                self.overlay_input = self.input_editor.text
                self._refresh_input_overlay()
            return
        if key == "ESC":
            self.close_overlay()
            return
        if key == "TAB":
            if approval is not None:
                approval.preview_visible = not approval.preview_visible
                self._refresh_input_overlay()
            return
        if key in ("1", "2", "3", "4", "5") and approval is not None:
            index = int(key) - 1
            if index < len(approval.choices):
                choice = approval.choices[index]
                approval.selected = index
                choice_id = str(choice.get("id") or "")
                rule = str(meta.get("rule") or "confirm")
                if choice_id == "deny_feedback":
                    meta["approval_choice"] = choice_id
                    meta["feedback_mode"] = True
                    approval.feedback_mode = True
                    self.overlay_input = ""
                    self._reset_input_editor()
                    self._refresh_input_overlay()
                    return
                if choice_id == "deny":
                    self._deny_action(meta, "deny", "")
                    return
                meta["approval_choice"] = choice_id
                meta["approval_choice_set"] = True
                if rule.startswith("word:"):
                    self.overlay_input = ""
                    self._reset_input_editor()
                    self._set_message("approval choice %s; type '%s' to confirm"
                                      % (choice_id, rule.split(":", 1)[1]))
                    self._refresh_input_overlay()
                    return
                self._approve_and_execute(meta, choice_id)
                return
        self._sync_input_editor_from_overlay()
        result = self.input_editor.handle_key(key)
        if result.action == "submit":
            self.overlay_input = self.input_editor.expanded_text()
            self._submit_overlay_input()
            return
        if result.action == "cancel":
            self.close_overlay()
            return
        if result.action in ("changed", "history", "search"):
            self.overlay_input = self.input_editor.text
            self._refresh_input_overlay()

    def _refresh_input_overlay(self) -> None:
        if self.overlay_kind == "palette":
            self.overlay = None
            return
        if self.overlay_kind == "confirm":
            rule = str(self.overlay_meta.get("rule") or "")
            base_title = (self.overlay_meta.get("title")
                          or (self.overlay or {}).get("title") or "Confirm")
            lines = list(self.overlay_meta.get("lines") or [])
            if not lines:
                lines = ["Confirm this action?"]
            base = screens.confirm_overlay(base_title, lines, rule,
                                           self.overlay_input)
            body = list(base.get("lines") or [])
            approval = self.overlay_meta.get("approval")
            if approval is not None:
                body.append("")
                if self.overlay_meta.get("feedback_mode"):
                    body.append("Deny with reason — type the reason and press Enter "
                                "(Esc cancels feedback):")
                    body.append("> %s" % self.overlay_input)
                else:
                    body.append("Approval choice ([Tab] preview; 1-5 choose):")
                    for index, choice in enumerate(approval.choices):
                        marker = "▸" if index == approval.selected else " "
                        body.append("%s %s) %s" % (marker, choice.get("key"),
                                                   choice.get("label")))
                    if approval.preview_visible:
                        body.append("")
                        body.append("Preview (redacted; [Tab] hides):")
                        for row in str(approval.preview or "").splitlines()[:8]:
                            body.append("  " + row)
                    if self.overlay_meta.get("approval_choice"):
                        body.append("selected choice: %s"
                                    % self.overlay_meta.get("approval_choice"))
            base["lines"] = body
            self.overlay = base
        elif self.overlay_kind in ("input", "secret_input"):
            meta = self.overlay_meta
            self.overlay = screens.input_overlay(
                meta.get("title") or "Input", meta.get("prompt") or "",
                self.overlay_input,
                secret=(self.overlay_kind == "secret_input"),
                hint=meta.get("hint") or "")

    def _submit_overlay_input(self) -> None:
        if self.overlay_kind == "confirm":
            meta = self.overlay_meta
            rule = str(meta.get("rule") or "confirm")
            typed = self.overlay_input
            choice = str(meta.get("approval_choice") or "allow_once")
            destructive = bool(meta.get("destructive"))
            if destructive and choice == "allow_always":
                self._deny_action(meta, "deny", "destructive cannot be always allowed")
                return
            if choice in ("deny", "deny_feedback"):
                self._deny_action(meta, choice, "")
                return
            satisfied = policy.confirmation_satisfied(rule, typed)
            if not satisfied and not (
                    rule == "confirm" and meta.get("approval_choice_set")
                    and choice not in ("deny", "deny_feedback")):
                required = (rule.split(":", 1)[1] if rule.startswith("word:")
                            else "y/yes")
                self._set_message("confirmation token mismatch; enter '%s'" % required)
                self.overlay_input = ""
                self._reset_input_editor()
                self._refresh_input_overlay()
                return
            self._approve_and_execute(meta, choice)
            return
        if self.overlay_kind in ("input", "secret_input"):
            value = self.overlay_input
            meta = dict(self.overlay_meta)
            secret = self.overlay_kind == "secret_input"
            self.overlay_input = ""
            self.overlay_meta = {}
            self.overlay_kind = None
            self.overlay = None
            self._reset_input_editor()
            if meta.get("next") == "steer":
                if not value.strip():
                    self._set_message("steering instruction is empty")
                    return
                # Explicit confirmation before sending a write.
                lines = ["Send steering instruction to the active run?",
                         "instruction: %s" % value[:160],
                         "Receipt starts queued; applied only at a recorded round boundary."]
                self._gate_write("steer", "Confirm steer", lines, "confirm",
                                 {"instruction": value})
            elif meta.get("next") == "run_mode":
                run_mode = value.strip().lower()
                if run_mode not in SUPPORTED_RUN_MODES:
                    self._set_message("run mode must be live, background or auto_kill")
                    return
                lines = ["Change run mode to %s?" % run_mode,
                         "POST /api/v3/research/run-mode; applied at the next checkpoint."]
                self._gate_write("run_mode", "Confirm run mode", lines, "confirm",
                                 {"run_mode": run_mode})
            elif meta.get("next") == "provider_key_id":
                if not value.strip():
                    self._set_message("provider id is required")
                    return
                record_id = value.strip()
                self.overlay_meta = {}
                self.overlay_kind = None
                self.overlay = None
                self.open_input("Provider key (hidden)", "API key for %s" % record_id,
                                {"next": "provider_key_value",
                                 "title": "Provider key (hidden)",
                                 "prompt": "API key for %s" % record_id,
                                 "id": record_id},
                                secret=True,
                                hint="Write-only input: characters are masked and never logged.")
            elif meta.get("next") == "provider_key_value":
                record_id = str(meta.get("id") or "")
                if not value:
                    self._set_message("empty key; nothing sent")
                    return
                # Confirm without echoing the key.
                self.overlay_kind = None
                self.overlay = None
                self.overlay_meta = {}
                lines = ["Store the provider key for %s?" % record_id,
                         "POST /api/v3/providers/records/key (hidden write-only input).",
                         "The key value is never displayed, logged or retained."]
                self._gate_write("provider_key", "Confirm provider key", lines,
                                 "confirm", {"id": record_id, "api_key": value})
                # Clear the transient secret from local Python references as soon
                # as the confirmation payload is created; payload is cleared on
                # close/failure below.
                value = ""
                meta = {}
            elif meta.get("next") == "provider_discover_id":
                record_id = value.strip().lower()
                if not record_id:
                    self._set_message("provider id is required")
                    return
                lines = ["Discover models for provider record %s?" % record_id,
                         "POST /api/v3/providers/discover"]
                self._gate_write("provider_discover", "Confirm provider discovery",
                                 lines, "confirm", {"id": record_id})
            elif meta.get("next") == "reference_remove_id":
                source_id = value.strip()
                if not source_id:
                    self._set_message("source id is required")
                    return
                lines = ["Remove curated source %s?" % source_id,
                         "POST /api/v3/references/remove (moves to trash; bytes kept)."]
                self._gate_write("reference_remove", "Confirm source removal", lines,
                                 "word:remove", {"id": source_id}, destructive=True)
            elif meta.get("next") == "filter":
                self.filter_text = value.strip()
                self.selected = 0
                self._set_message("filter: %s" % (self.filter_text or "(cleared)"))
                self._session_checkpoint("filter")
                self.dirty.set()
            elif meta.get("next") == "provider_remove_id":
                record_id = value.strip()
                if not record_id:
                    self._set_message("provider id is required")
                    return
                lines = ["Remove provider record %s?" % record_id,
                         "POST /api/v3/providers/records/remove"]
                self._gate_write("provider_remove", "Confirm provider removal", lines,
                                 "word:remove", {"id": record_id}, destructive=True)
            elif meta.get("next") == "provider_add_id":
                ident = value.strip()
                if not ident:
                    self._set_message("provider record id is required")
                    return
                self.open_input("Add provider record", "provider (e.g. openrouter)",
                                {"next": "provider_add_provider",
                                 "data": {"id": ident}})
            elif meta.get("next") == "provider_add_provider":
                provider = value.strip()
                if not provider:
                    self._set_message("provider is required")
                    return
                data = dict(meta.get("data") or {})
                data["provider"] = provider
                self.open_input("Add provider record", "model id",
                                {"next": "provider_add_model", "data": data})
            elif meta.get("next") == "provider_add_model":
                model_id = value.strip()
                if not model_id:
                    self._set_message("model is required")
                    return
                data = dict(meta.get("data") or {})
                data["model"] = model_id
                self.open_input("Add provider record", "base_url (optional)",
                                {"next": "provider_add_base_url", "data": data},
                                hint="Leave blank to skip; credentials in URLs are refused.")
            elif meta.get("next") == "provider_add_base_url":
                data = dict(meta.get("data") or {})
                if value.strip():
                    data["base_url"] = value.strip()
                self.open_input("Add provider record",
                                "api_key_env (optional uppercase variable name)",
                                {"next": "provider_add_api_key_env", "data": data},
                                hint="Name the variable; never enter the key value here.")
            elif meta.get("next") == "provider_add_api_key_env":
                data = dict(meta.get("data") or {})
                if value.strip():
                    data["api_key_env"] = value.strip()
                lines = ["Save provider record %s?" % data.get("id"),
                         "provider: %s   model: %s"
                         % (data.get("provider"), data.get("model")),
                         "body: %s" % json.dumps(data, sort_keys=True)]
                self._gate_write("provider_add", "Confirm provider record", lines,
                                 "confirm", {"body": data})
            elif meta.get("next") == "provider_promote_id":
                ident = value.strip()
                if not ident:
                    self._set_message("provider id is required")
                    return
                lines = ["Copy configuration provider %s into the provider store?" % ident,
                         "POST /api/v3/providers/records/promote"]
                self._gate_write("provider_promote", "Confirm provider promote", lines,
                                 "confirm", {"id": ident})
            elif meta.get("next") == "route_save_harness":
                harness = value.strip().lower()
                if not harness:
                    self._set_message("harness id is required")
                    return
                data = dict(meta.get("data") or {})
                data["harness"] = harness
                self.open_input("Save harness route", "provider id",
                                {"next": "route_save_provider", "data": data})
            elif meta.get("next") == "route_save_provider":
                provider_id = value.strip().lower()
                if not provider_id:
                    self._set_message("provider id is required")
                    return
                data = dict(meta.get("data") or {})
                data["provider_id"] = provider_id
                self.open_input("Save harness route", "model id (optional)",
                                {"next": "route_save_model", "data": data},
                                hint="Leave blank to use the provider's default model.")
            elif meta.get("next") == "route_save_model":
                data = dict(meta.get("data") or {})
                if value.strip():
                    data["model_id"] = value.strip()
                lines = ["Save harness route %s → %s?"
                         % (data.get("harness"), data.get("provider_id")),
                         "POST /api/v3/providers/routes/save"]
                self._gate_write("route_save", "Confirm route save", lines, "confirm",
                                 {"body": data})
            elif meta.get("next") == "route_remove_harness":
                harness = value.strip().lower()
                if not harness:
                    self._set_message("harness id is required")
                    return
                lines = ["Remove harness route for %s?" % harness,
                         "POST /api/v3/providers/routes/remove"]
                self._gate_write("route_remove", "Confirm route removal", lines,
                                 "word:remove", {"harness": harness}, destructive=True)
            elif meta.get("next") == "workspace_open_path":
                path = value.strip()
                if not path:
                    self._set_message("workspace path is required")
                    return
                lines = ["Bind design workspace to %s?" % path,
                         "POST /api/v3/settings/workspace/open; writes workspace.json"]
                self._gate_write("workspace_open", "Confirm workspace binding", lines,
                                 "confirm", {"path": path})
            elif meta.get("next") == "export_format":
                fmt = value.strip().lower()
                allowed = ("md", "pdf", "json", "claims", "tex", "tex_pdf")
                if fmt not in allowed:
                    self._set_message("export format must be one of " + ", ".join(allowed))
                    return
                task = self._current_task_id()
                if not task:
                    self._set_message("No task available to export")
                    return
                lines = ["Export report for %s as %s?" % (task, fmt),
                         "POST /api/v3/research/export"]
                self._gate_write("export", "Confirm export", lines, "confirm",
                                 {"format": fmt})
            elif meta.get("next") == "final_save_format":
                fmt = value.strip().lower()
                allowed = ("md", "html", "svg", "artifact", "tex")
                if fmt not in allowed:
                    self._set_message("save format must be one of " + ", ".join(allowed))
                    return
                task = self._current_task_id()
                if not task:
                    self._set_message("No task available to save")
                    return
                lines = ["Save final output for %s as %s?" % (task, fmt),
                         "POST /api/v3/research/final-output-save"]
                self._gate_write("final_save", "Confirm final save", lines, "confirm",
                                 {"format": fmt})
            elif meta.get("next") == "final_review_artifact":
                artifact_id = value.strip()
                if not artifact_id:
                    self._set_message("artifact id is required")
                    return
                lines = ["Run advisory review for artifact %s?" % artifact_id,
                         "POST /api/v3/research/final-output-review",
                         "Advisory only; it never accepts, rejects or rewrites output."]
                self._gate_write("final_review", "Confirm artifact review", lines,
                                 "confirm", {"artifact_id": artifact_id})
            elif meta.get("next") == "review_decision_artifact":
                artifact_id = value.strip()
                if not artifact_id:
                    self._set_message("artifact id is required")
                    return
                self.open_input("Review decision", "decision: acknowledge or dismiss",
                                {"next": "review_decision_value",
                                 "artifact_id": artifact_id})
            elif meta.get("next") == "review_decision_value":
                decision = value.strip().lower()
                if decision not in ("acknowledge", "dismiss"):
                    self._set_message("decision must be acknowledge or dismiss")
                    return
                artifact_id = str(meta.get("artifact_id") or "")
                lines = ["Record %s for artifact %s?" % (decision, artifact_id),
                         "Advisory record only; changes nothing."]
                self._gate_write("review_decision", "Confirm review decision", lines,
                                 "confirm",
                                 {"artifact_id": artifact_id, "decision": decision})
            elif secret:
                # Secret input is never stored in message/history.
                self._set_message("secret input cancelled")
            return

    # ── base key handling -----------------------------------------------
    def handle_key(self, key: Any, curses_keys: Optional[Mapping[str, int]] = None) -> None:
        key = _normalize_app_key(key)
        if _looks_like_paste(key):
            self.handle_paste(key)
            return
        if self.overlay_kind is not None:
            self._handle_overlay_key(key)
            return
        if self.editing_composer:
            self._handle_composer_key(key)
            return
        if self.prompt_focused:
            if key in ("CTRL_C", "CTRL_D"):
                self.quitting = True
                return
            if key == "?":
                self.open_help()
                return
            if key == ":":
                self.open_palette()
                return
            if key == "CTRL_O":
                self.open_transcript()
                return
            if key == "CTRL_P":
                self.cycle_permission_mode()
                return
            if key == "ESC":
                if self.draft:
                    self.draft = ""
                    self._sync_composer_from_draft()
                    self._set_message("Prompt cleared")
                return
            if key in ("TAB", "UP", "DOWN", "LEFT", "RIGHT", "HOME", "END"):
                self._begin_composer_edit()
                self._handle_composer_key(key)
                return
            if isinstance(key, str) and len(key) == 1 and key.isprintable():
                self._begin_composer_edit()
                self._handle_composer_key(key)
                return
        if key in ("q", "Q"):
            self.quitting = True
            return
        if key == "ESC":
            # Base view: exit cleanly; never stops the service or an active run.
            self.quitting = True
            return
        if key == "?":
            self.open_help()
            return
        if key == ":":
            self.open_palette()
            return
        if key == "CTRL_O":
            self.open_transcript()
            return
        if key == "CTRL_P":
            self.cycle_permission_mode()
            return
        if key == "z":
            self.toggle_fullscreen()
            return
        if key in ("1", "2", "3", "4", "5", "6"):
            self.switch_destination(screens.KEY_TO_DESTINATION[str(key)])
            return
        if key == "i":
            self.inspector_toggle = not self.inspector_toggle
            self.focus_offset = 0
            return
        if key == " ":
            if self.pause_event.is_set():
                self.pause_event.clear()
                self._set_message("auto-refresh resumed")
            else:
                self.pause_event.set()
                self._set_message("auto-refresh paused (state visible: paused)")
            self.dirty.set()
            return
        if key in ("r", "R"):
            self._set_message("refresh requested")
            self.request_refresh()
            return
        if key == "F":
            self._open_final_output()
            return
        if key == "f":
            self.follow = not self.follow
            self._set_message("follow %s" % ("on" if self.follow else "paused"))
            return
        if key in ("j", "DOWN"):
            self._move_selection(1)
            return
        if key in ("k", "UP"):
            self._move_selection(-1)
            return
        if key in ("g", "HOME"):
            self.selected = 0
            self.focus_offset = 0
            return
        if key in ("G", "END"):
            self._move_selection(10_000)
            return
        if key == "PAGE_DOWN":
            self.focus_offset += max(5, int(self._focus_page))
            return
        if key == "PAGE_UP":
            self.focus_offset = max(0, self.focus_offset - max(5, int(self._focus_page)))
            return
        if key == "/":
            self.open_input("Filter list", "filter text (task, mode, status)",
                            {"next": "filter"}, initial=self.filter_text)
            return
        if key == "ENTER":
            if self.destination == "research":
                self._start_preview_flow()
            elif self.destination == "runs":
                self._attach_selected_run()
            elif self.destination == "library":
                self._open_selected_report()
            return
        if key == "TAB":
            self._accept_suggestion_key()
            return
        if key == "e" and self.destination == "research":
            self._begin_composer_edit()
            self._set_message("Composer editing: Enter previews plan; Esc leaves edit")
            return
        if key == "m":
            self._cycle_mode()
            return
        if key == "s":
            self._start_steer_flow()
            return
        if key == "x":
            self._start_stop_flow()
            return
        if key == "c":
            self._start_run_mode_flow()
            return
        if key == "a":
            self._start_apply_flow()
            return
        if key == "o":
            self._open_report()
            return
        if key == "v":
            self._open_evidence()
            return
        if key == "l":
            self._open_logs()
            return
        if self.destination == "settings":
            if key == "K":
                self._start_provider_key_flow()
            elif key == "d":
                self._start_provider_remove_flow()
            elif key == "w":
                lines = ["Switch workspace to user-data mode?",
                         "The curated corpus on disk is untouched."]
                self._gate_write("workspace_use_user", "Confirm workspace mode", lines,
                                 "confirm", {})
            elif key == "A":
                self._start_provider_add_flow()
            elif key == "P":
                self._start_provider_promote_flow()
            elif key == "V":
                self._start_provider_revert_flow()
            elif key == "S":
                self._start_route_save_flow()
            elif key == "D":
                self._start_route_remove_flow()
            elif key == "O":
                self._start_workspace_open_flow()
        if self.destination == "guide" and key == "h":
            self.open_help()

    def handle_paste(self, text: str) -> None:
        value = str(text or "")
        if not value:
            return
        if self.overlay_kind in ("input", "secret_input"):
            self._sync_input_editor_from_overlay()
            if self.overlay_kind == "secret_input":
                self.input_editor.insert(value.replace("\r", "").replace("\n", ""))
            else:
                self.input_editor.insert_paste(value)
            self.overlay_input = self.input_editor.text
            self._refresh_input_overlay()
            return
        if self.overlay_kind == "confirm":
            if self.overlay_meta.get("feedback_mode"):
                self.input_editor.insert_paste(value)
            else:
                self.input_editor.insert(value.replace("\r", "").replace("\n", " "))
            self.overlay_input = self.input_editor.text
            self._refresh_input_overlay()
            return
        if self.overlay_kind == "palette" and self.palette_slash:
            self.input_editor.insert(value.replace("\r", "").replace("\n", " "))
            self.overlay_input = self.input_editor.text
            self.palette_query = self.overlay_input
            return
        if not self.editing_composer and (
                self.destination == "research" or self.prompt_focused):
            self._begin_composer_edit()
        if self.editing_composer:
            self._sync_composer_from_draft()
            token = self.composer.insert_paste(value)
            self.draft = self.composer.text
            self._invalidate_plan()
            self._update_completions()
            if token.startswith("[Pasted"):
                self._set_message("paste collapsed: %s; press Enter to expand on submit"
                                  % token)
            else:
                self._set_message("pasted %d chars" % len(value))
            return
        self._set_message("paste ignored: no active text input")

    def _handle_composer_key(self, key: Any) -> None:
        if key == "ESC":
            if self.prompt_focused:
                if self.draft:
                    self.draft = ""
                    self._sync_composer_from_draft()
                    self.completion_candidates = []
                    self._set_message("Prompt cleared")
                else:
                    self._set_message("Prompt is empty; use /quit or Ctrl-C to exit")
                return
            self._sync_composer_from_draft()
            self.editing_composer = False
            self.completion_candidates = []
            self._set_message("composer edit closed; draft preserved")
            self._session_checkpoint("composer")
            return
        if key == "CTRL_D" and self.prompt_focused and not self.composer.text:
            self.quitting = True
            return
        if self.prompt_focused and not self.composer.text:
            if key == "?":
                self.open_help()
                return
            if key == ":":
                self.open_palette()
                return
        self._sync_composer_from_draft()
        if key == "TAB":
            if self.accept_completion():
                return
            self._accept_suggestion_key()
            return
        result = self.composer.handle_key(key)
        if result.action == "submit":
            self.draft = self.composer.expanded_text()
            self.composer.remember_history()
            self.composer_history = list(self.composer.history)
            self.completion_candidates = []
            if self.draft.strip().startswith(("/", ":")):
                command = self.draft
                self.draft = ""
                self.composer = primitives.LineEditor(history=list(self.composer_history))
                self.editing_composer = bool(self.prompt_focused)
                self.run_slash_command(command)
                return
            self.editing_composer = bool(self.prompt_focused)
            self._preview_plan()
            return
        if result.action == "newline":
            self.draft = self.composer.text
            self._invalidate_plan()
            self._update_completions()
            return
        if result.action == "cancel":
            self.editing_composer = False
            self.completion_candidates = []
            self._set_message("composer edit closed; draft preserved")
            return
        if result.action in ("changed", "history"):
            new_text = self.composer.text
            if new_text != self.draft:
                self.draft = new_text
                self._invalidate_plan()
            self._update_completions()
            return

    def _move_selection(self, delta: int) -> None:
        payload = self._payload_snapshot()
        run_view = model.build_run_view(payload, self.attach_run)
        if self.destination == "runs":
            count = len(run_view.get("recent") or [])
        elif self.destination == "library":
            count = len(_dict(payload.get("library_reports")).get("reports") or [])
        else:
            count = 0
        if count <= 0:
            self.selected = 0
            if delta >= 10_000:
                self.focus_offset = max(0, self._focus_len - self._focus_page)
            else:
                self.focus_offset = max(0, self.focus_offset + delta)
            return
        if delta >= 10_000:
            self.selected = count - 1
        else:
            self.selected = max(0, min(count - 1, self.selected + delta))

    def _attach_selected_run(self) -> None:
        payload = self._payload_snapshot()
        run_view = model.build_run_view(payload, self.attach_run)
        recent = run_view.get("recent") or []
        if not recent:
            return
        row = recent[min(self.selected, len(recent) - 1)]
        task_id = str(row.get("task_id") or "")
        if not task_id:
            return
        self.attach_run = task_id
        if self.monitor is not None:
            self.monitor.attach_run = task_id
        self._set_message("Attached to run %s" % task_id)
        self._session_checkpoint("attach_run")
        self.request_refresh()

    def _open_selected_report(self) -> None:
        payload = self._payload_snapshot()
        reports = _dict(payload.get("library_reports")).get("reports") or []
        if not reports:
            self._open_report()
            return
        row = reports[min(self.selected, len(reports) - 1)]
        self._open_report(str(row.get("task_id") or ""))

    def _accept_suggestion_key(self) -> None:
        if self.draft.strip():
            self._set_message("typing replaced the suggestion; Tab accepted nothing")
            return
        payload = self._payload_snapshot()
        run_view = model.build_run_view(payload, self.attach_run)
        suggestion = model.build_suggestion(payload, run_view)
        if not suggestion:
            self._set_message("no measured next-step suggestion")
            return
        decision = model.suggestion_accept(self.draft, suggestion, True)
        if decision.get("text") and not self.draft:
            # Show the accepted suggestion as a hint; it never submits a run.
            self.draft = str(decision.get("text") or "")
        action = suggestion.get("action")
        self._set_message("suggestion accepted: %s (source %s); not auto-submitted"
                          % (suggestion.get("text"), suggestion.get("source")))
        if action == "follow_run":
            self.selected_mode = self.selected_mode
        elif action == "open_report":
            self._open_report()
        elif action == "inspect_evidence":
            self._open_evidence()
        elif action == "view_blocker":
            self._set_message("blocker: %s" % (suggestion.get("text") or ""))
        elif action == "browse_library":
            self.switch_destination("library")

    # ── rendering -------------------------------------------------------
    def build_screen(self, width: int, height: int) -> Dict[str, Any]:
        payload = self._payload_snapshot()
        run_view = model.build_run_view(payload, self.attach_run)
        # Apply tracked steering: only recorded applied_round flips state.
        newly_applied = self.steering.update(payload.get("research"))
        if newly_applied and not self.overlay_kind:
            self._set_message("steer applied at round %s"
                              % newly_applied[-1].get("applied_round"))
        suggestion = model.build_suggestion(payload, run_view)
        if payload.get("disconnected") and self.destination == "research":
            screen = screens.disconnected_screen(self.service, width)
        elif payload.get("disconnected"):
            screen = screens.disconnected_screen(self.service, width)
            screen["rail"] = screens._rail(self.destination)
            screen["destination"] = self.destination
        else:
            screen = screens.build_screen(
                self.destination, payload, run_view, suggestion=suggestion,
                draft=self.draft, selected_mode=self.selected_mode,
                plan=self.plan_payload, message=self.message,
                pause_state=self.pause_event.is_set(),
                selected=self.selected)
        screen["fullscreen"] = bool(self.fullscreen)
        screen["prompt_text"] = str(self.draft or "")
        # Merge non-empty message into focus in disconnected mode too.
        if self.message and payload.get("disconnected"):
            screen["focus_lines"].append("")
            screen["focus_lines"].append("message: %s" % self.message)
        if (self.destination == "research" and self.editing_composer
                and self.completion_candidates):
            screen["focus_lines"].append(
                "context completion (@): %s  [Tab] accepts/cycles"
                % ", ".join(self.completion_candidates[:4]))
        inspector = list(screen.get("inspector_lines") or [])
        session_info = self.session_store.resume_info()
        mode_line = ("permissions: %s ([Ctrl-P] cycles read_only/confirm/auto_safe)"
                     % self.permissions.mode)
        session_line = ("session: %s (events=%d, damaged=%d, journal newest %d)"
                        % (session_info.get("session_id"),
                           session_info.get("events", 0),
                           session_info.get("damaged_records", 0),
                           self.session_store.max_events))
        insert_at = len(inspector)
        for idx, line in enumerate(inspector):
            if line == "Provenance":
                insert_at = idx
                break
        inspector[insert_at:insert_at] = [mode_line, session_line]
        screen["inspector_lines"] = inspector
        if self.steering.history() and self.destination in ("research", "runs"):
            receipts = ["Steering receipts"]
            for row in self.steering.history()[-4:]:
                applied = ("applied@round %s" % row.get("applied_round")
                           if row.get("state") == "applied" else "queued")
                receipts.append("%s — %s"
                                % (applied, _text(row.get("instruction"), 40)))
            inspector = list(screen.get("inspector_lines") or [])
            if inspector:
                screen["inspector_lines"] = ([inspector[0]] + receipts
                                             + inspector[1:])
            else:
                screen["inspector_lines"] = receipts
            screen["focus_lines"] = receipts + [""] + list(
                screen.get("focus_lines") or [])
        total_focus = len(screen.get("focus_lines") or [])
        self._focus_len = total_focus
        self._focus_page = max(5, int(height) - 11)
        max_offset = max(0, total_focus - self._focus_page)
        if self.focus_offset > max_offset:
            self.focus_offset = max_offset
        if self.focus_offset > 0 and total_focus:
            offset = self.focus_offset
            screen["focus_lines"] = [
                "… %d line(s) above — g to top" % offset
            ] + list(screen["focus_lines"])[offset:]
        if self.inspector_toggle:
            inspector = list(screen.get("inspector_lines") or [])
            self._focus_len = len(inspector)
            max_offset = max(0, len(inspector) - self._focus_page)
            if self.focus_offset > max_offset:
                self.focus_offset = max_offset
            if self.focus_offset > 0:
                offset = self.focus_offset
                screen["inspector_lines"] = [
                    "… %d line(s) above — g to top" % offset
                ] + inspector[offset:]
        if self.overlay_kind == "palette":
            if self.palette_slash:
                query = self.overlay_input.strip().lstrip("/").lower()
                lines = [
                    "Slash command (Enter runs; Esc returns to palette)",
                    "> /%s" % self.overlay_input,
                    "",
                ]
                for command, label in PALETTE_COMMANDS:
                    if not query or query in command or query in label.lower():
                        lines.append("/%s  %s" % (command, label))
                if len(lines) == 3:
                    lines.append("no matching slash command")
                screen["overlay"] = {"title": "Slash command", "lines": lines}
            else:
                lines = ["%s %s" % ("▸" if idx == self.palette_index else " ",
                                    label)
                         for idx, (_command, label) in enumerate(PALETTE_COMMANDS)]
                lines.append("")
                lines.append("Press / for slash-command entry.")
                screen["overlay"] = {"title": "Command palette", "lines": lines}
        elif self.overlay is not None:
            overlay = dict(self.overlay)
            rows = list(overlay.get("lines") or [])
            if rows and self.overlay_scroll:
                self.overlay_scroll = min(self.overlay_scroll, max(0, len(rows) - 1))
                if self.overlay_scroll:
                    overlay["lines"] = rows[self.overlay_scroll:]
            screen["overlay"] = overlay
        return screen

    def render_lines(self, width: int, height: int) -> List[str]:
        screen = self.build_screen(width, height)
        return render.render_screen(screen, width, height, color=False,
                                    inspector_toggle=self.inspector_toggle)


def _dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def _text(value: Any, limit: int = 200) -> str:
    return policy.redact_text(" ".join(str(value or "").split()))[:limit]


# ── curses driver ──────────────────────────────────────────────────────────


def _init_curses_colors(stdscr: Any, curses: Any) -> Dict[str, int]:
    attrs = {"text": 0, "accent": 0, "ok": 0, "warn": 0, "alert": 0, "border": 0}
    try:
        if not curses.has_colors():
            return attrs
        curses.start_color()
        try:
            curses.use_default_colors()
            bg = -1
        except Exception:
            bg = curses.COLOR_BLACK
        curses.init_pair(1, curses.COLOR_CYAN, bg)
        curses.init_pair(2, curses.COLOR_GREEN, bg)
        curses.init_pair(3, curses.COLOR_YELLOW, bg)
        curses.init_pair(4, curses.COLOR_RED, bg)
        curses.init_pair(5, curses.COLOR_BLUE, bg)
        attrs["accent"] = curses.color_pair(1)
        attrs["ok"] = curses.color_pair(2)
        attrs["warn"] = curses.color_pair(3)
        attrs["alert"] = curses.color_pair(4)
        attrs["border"] = curses.color_pair(5)
    except Exception:
        return attrs
    return attrs


def _row_attr(line: str, attrs: Mapping[str, int], curses: Any, color: bool) -> int:
    if not color:
        return 0
    if "[FAIL]" in line or "MODE_NOT_PORTED" in line or "UNKNOWN_MODE" in line:
        return attrs.get("alert") or 0
    if "[warn]" in line or "disconnected" in line.lower():
        return attrs.get("warn") or 0
    if "[ok]" in line:
        return attrs.get("ok") or 0
    if "[running]" in line or "[queued]" in line:
        return attrs.get("accent") or 0
    if line and line[0] in ("╭", "╰", "│", "├", "┤"):
        return attrs.get("border") or 0
    return 0


def _draw_lines(stdscr: Any, curses: Any, lines: List[str], width: int,
                height: int, attrs: Mapping[str, int], color: bool) -> None:
    stdscr.erase()
    for y, line in enumerate(lines[:height]):
        text = line[: max(0, width)]
        attr = _row_attr(text, attrs, curses, color)
        try:
            stdscr.addnstr(y, 0, text, max(0, width - 1), attr)
        except Exception:
            pass
    try:
        stdscr.refresh()
    except Exception:
        pass


def _write_terminal(text: str) -> None:
    if not text:
        return
    try:
        sys.stdout.write(text)
        sys.stdout.flush()
    except (OSError, ValueError):
        pass


def _flush_app_output(app: App) -> None:
    try:
        pending = app.take_terminal_output()
    except Exception:
        pending = ""
    if pending:
        _write_terminal(pending)


def _inner_loop(stdscr: Any, curses: Any, app: App, no_color: bool,
                resize: ResizeState, size_fn) -> int:
    color = (not no_color) and bool(getattr(curses, "has_colors", lambda: False)())
    attrs = _init_curses_colors(stdscr, curses) if color else {}
    try:
        curses.curs_set(0)
    except Exception:
        pass
    renderer = getattr(app, "renderer", primitives.DebouncedRenderer(min_interval=0.033))
    decoder = PasteDecoder()
    result = 0
    first_frame = True
    event_seq = 0
    stop_requested = False
    while not app.quitting and not stop_requested:
        resized = resize.consume()
        if resized:
            width, height = size_fn()
            if not terminal_ok(width, height):
                result = 1
                app.quitting = True
                app._set_message(terminal_reason(width, height))
                break
        width, height = size_fn()
        if not terminal_ok(width, height):
            result = 1
            app.quitting = True
            break
        dirty_event = getattr(app, "dirty", None)
        if dirty_event is not None and dirty_event.is_set():
            dirty_event.clear()
            renderer.mark_dirty()
        marker = (width, height, event_seq)
        if renderer.due(time.monotonic(), key=marker,
                        force=first_frame or resized):
            lines = app.render_lines(width, height)
            _draw_lines(stdscr, curses, lines, width, height, attrs, color)
            first_frame = False
        _flush_app_output(app)
        try:
            raw = stdscr.getch()
        except KeyboardInterrupt:
            break
        except Exception:
            raw = -1
        items = decoder.flush() if raw in (-1, None) else decoder.feed(raw)
        for kind, value in items:
            if kind == "paste":
                app.handle_paste(value)
            else:
                key = _map_curses_key(value, curses) if not isinstance(value, str) else value
                if key == "CTRL_C":
                    stop_requested = True
                    break
                app.handle_key(key)
            event_seq += 1
        _flush_app_output(app)
    _flush_app_output(app)
    return result


def _map_curses_key(key: Any, curses: Any) -> Any:
    if key == getattr(curses, "KEY_UP", -999):
        return "UP"
    if key == getattr(curses, "KEY_DOWN", -998):
        return "DOWN"
    if key == getattr(curses, "KEY_ENTER", -997):
        return "ENTER"
    if key in (10, 13):
        return "ENTER"
    if key in (27,):
        return "ESC"
    if key in (3,):  # Ctrl-C in cbreak mode
        return "CTRL_C"
    if key == getattr(curses, "KEY_BACKSPACE", -996):
        return "BACKSPACE"
    if isinstance(key, int) and 32 <= key <= 126:
        return chr(key)
    return key


def run_interactive(args: Any, *, tty_in: Optional[bool] = None,
                    tty_out: Optional[bool] = None,
                    size_fn: Optional[Any] = None,
                    curses_module: Any = None) -> int:
    """Run the curses UI. Returns process exit code."""
    import shutil as _shutil
    tty_in = sys.stdin.isatty() if tty_in is None else tty_in
    tty_out = sys.stdout.isatty() if tty_out is None else tty_out
    if not (tty_in and tty_out):
        print("adverge-tui: interactive mode requires a TTY; use --once for plain output",
              file=sys.stderr)
        return 1
    if size_fn is None:
        def size_fn():
            size = _shutil.get_terminal_size((MIN_WIDTH, MIN_HEIGHT))
            return size.columns, size.lines
    width, height = size_fn()
    if not terminal_ok(width, height):
        print(terminal_reason(width, height), file=sys.stderr)
        return 1
    if curses_module is None:
        import curses as curses_module  # type: ignore

    fixture = getattr(args, "fixture", None)
    if fixture is None and getattr(args, "mock", False):
        fixture = "convergence"
    service = args.service
    if fixture:
        facade = runtime_mod.ServiceFacade(fixture=fixtures.build_fixture(fixture),
                                           fixture_name=fixture, service=service)
    else:
        client = http_mod.HttpClient(service)
        facade = runtime_mod.ServiceFacade(client=client, service=client.service)
    destination = getattr(args, "destination", "research") or "research"
    if destination in screens.KEY_TO_DESTINATION:
        destination = screens.KEY_TO_DESTINATION[destination]
    session_store = None
    session_dir = getattr(args, "session_dir", None)
    try:
        if session_dir:
            session_store = SessionStore(root=session_dir)
        elif not fixture:
            session_store = SessionStore(root=default_session_root())
    except OSError:
        session_store = None
    app = App(facade, service, destination=destination,
              attach_run=getattr(args, "attach_run", None),
              interval=getattr(args, "interval", None),
              no_color=bool(getattr(args, "no_color", False)),
              fixture=fixture,
              fullscreen=bool(getattr(args, "fullscreen", False)),
                      attention=bool(getattr(args, "attention", False)),
                      session_store=session_store)
    if app.session_store is not None and app.session_store.resumed:
        app.restore_session()
    app.initial_load()
    app.prompt_focused = True
    if not app.editing_composer:
        app._begin_composer_edit()
    if (app.session_store is not None and app.session_store.persist
            and not app.session_store.resumed):
        app._session_checkpoint("loaded")
    app.start_monitor()
    resize = app.resize
    previous_handler = install_resize_handler(resize)
    result = 0
    try:
        with TerminalGuard(curses_module) as stdscr:
            try:
                _write_terminal("\x1b[?2004h")
                result = _inner_loop(stdscr, curses_module, app,
                                     bool(getattr(args, "no_color", False)),
                                     resize, size_fn)
            finally:
                _write_terminal("\x1b[?2004l")
    except KeyboardInterrupt:
        result = 0
    except Exception as exc:  # noqa: BLE001 - restore terminal then report
        result = 1
        print("adverge-tui: %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
    finally:
        restore_resize_handler(previous_handler)
        app.stop_monitor()
    if result == 1 and not app.quitting:
        return 1
    if app.quitting:
        width, height = size_fn()
        if not terminal_ok(width, height):
            print(terminal_reason(width, height), file=sys.stderr)
            return 1
    return result
