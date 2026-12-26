"""Small stdlib-only TUI primitives shared by the PeerForge consoles.

The module captures the interaction and operational patterns we adopted from
Ante's public TUI/architecture documentation without adding dependencies:
readline-style composer editing, paste handling, approval policies, event
journals, context/compaction telemetry, attention/copy escapes, debounced
rendering, and bounded subprocess execution.

It is deliberately dependency-free so every product can vendor this file beside
its existing TUI modules and keep its existing curses loop/state model.
"""
from __future__ import annotations

import base64
import json
import os
import re
import selectors
import signal
import subprocess
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# Cell-safe text helpers
# ---------------------------------------------------------------------------

_ANSI_RE = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\)|[@-_])")


def strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", str(text or ""))


def char_width(ch: str) -> int:
    if not ch:
        return 0
    if unicodedata.combining(ch):
        return 0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2
    return 1


def display_width(text: str) -> int:
    return sum(char_width(ch) for ch in str(text or ""))


def clip_cells(text: str, width: int, ellipsis: str = "") -> str:
    """Clip to at most ``width`` terminal cells; never split a wide glyph."""
    if width <= 0:
        return ""
    out: List[str] = []
    used = 0
    limit = max(0, width - display_width(ellipsis)) if ellipsis else width
    for ch in str(text or ""):
        w = char_width(ch)
        if used + w > limit:
            break
        out.append(ch)
        used += w
    result = "".join(out)
    if ellipsis and display_width(str(text or "")) > width:
        return result + ellipsis
    return result


def wrap_cells(text: str, width: int) -> List[str]:
    """First-fit cell-aware wrapping, preserving explicit newlines."""
    if width <= 0:
        return [""]
    lines: List[str] = []
    for raw_line in str(text or "").splitlines() or [""]:
        if raw_line == "":
            lines.append("")
            continue
        current: List[str] = []
        used = 0
        for ch in raw_line:
            w = char_width(ch)
            if w and used + w > width:
                lines.append("".join(current))
                current = []
                used = 0
            current.append(ch)
            used += w
        lines.append("".join(current))
    return lines or [""]


# ---------------------------------------------------------------------------
# Keys and composer
# ---------------------------------------------------------------------------

_KEY_NAMES = {
    1: "CTRL_A", 2: "CTRL_B", 3: "CTRL_C", 4: "CTRL_D", 5: "CTRL_E",
    6: "CTRL_F", 8: "BACKSPACE", 9: "TAB", 10: "ENTER", 11: "CTRL_K",
    12: "CTRL_L", 13: "ENTER", 14: "CTRL_N", 15: "CTRL_O", 16: "CTRL_P",
    18: "CTRL_R", 19: "CTRL_S", 21: "CTRL_U", 22: "CTRL_V", 23: "CTRL_W",
    25: "CTRL_Y", 26: "CTRL_Z", 27: "ESC", 127: "BACKSPACE",
    258: "DOWN", 259: "UP", 260: "LEFT", 261: "RIGHT", 262: "HOME",
    263: "BACKSPACE", 330: "DELETE", 338: "PAGE_DOWN", 339: "PAGE_UP",
    360: "END", 410: "RESIZE",
}


def normalize_key(key: Any) -> str:
    """Normalize common curses ints, bytes/str key names, or chars.

    Unknown ints become ``KEY_<n>``; bytes/str are decoded and common names
    such as ``"\\x1b[Z"``/``"ESC"`` are left to the caller's existing decoder.
    """
    if isinstance(key, bytes):
        key = key.decode("utf-8", errors="replace")
    if isinstance(key, int):
        return _KEY_NAMES.get(key, "KEY_%d" % key)
    text = str(key if key is not None else "")
    aliases = {
        "\x1b": "ESC", "\r": "ENTER", "\n": "ENTER", "\t": "TAB",
        "\x7f": "BACKSPACE", "\x08": "BACKSPACE", "\x03": "CTRL_C",
        "\x01": "CTRL_A", "\x05": "CTRL_E", "\x02": "CTRL_B", "\x06": "CTRL_F",
        "\x0b": "CTRL_K", "\x15": "CTRL_U", "\x17": "CTRL_W", "\x19": "CTRL_Y",
        "\x1a": "CTRL_Z", "\x12": "CTRL_R", "\x0f": "CTRL_O", "\x10": "CTRL_P",
        "\x0c": "CTRL_L", "\x04": "CTRL_D", "\x13": "CTRL_S", "\x16": "CTRL_V",
    }
    if text in aliases:
        return aliases[text]
    if len(text) == 1 and ord(text) < 32:
        return "CTRL_" + chr(ord(text) + 64)
    return text


@dataclass
class KeyResult:
    action: str
    payload: Any = None


class LineEditor:
    """Readline-style multiline composer with history, undo/redo, paste blocks.

    ``handle_key`` accepts curses ints or canonical names/chars. It returns a
    ``KeyResult`` whose action is one of ``changed``, ``submit``, ``newline``,
    ``history``, ``search``, ``cancel``, or ``ignore``. Callers keep ownership
    of drawing and submission policy.
    """

    def __init__(self, text: str = "", history: Optional[Sequence[str]] = None,
                 *, collapse_paste: bool = True,
                 paste_lines: int = 5, paste_chars: int = 300) -> None:
        self.text = str(text or "")
        self.cursor = len(self.text)
        self.history: List[str] = list(history or [])
        self.history_pos = len(self.history)
        self._draft = self.text
        self.undo_stack: List[Tuple[str, int]] = []
        self.redo_stack: List[Tuple[str, int]] = []
        self.kill_buffer = ""
        self.paste_blocks: Dict[str, str] = {}
        self._paste_seq = 0
        self.collapse_paste = bool(collapse_paste)
        self.paste_lines = int(paste_lines)
        self.paste_chars = int(paste_chars)
        self.reverse_search = False
        self.search_term = ""

    # -- state ---------------------------------------------------------
    def snapshot(self) -> None:
        state = (self.text, self.cursor)
        if not self.undo_stack or self.undo_stack[-1] != state:
            self.undo_stack.append(state)
            self.undo_stack = self.undo_stack[-100:]
            self.redo_stack.clear()

    def set_text(self, text: str, cursor: Optional[int] = None) -> None:
        self.snapshot()
        self.text = str(text or "")
        self.cursor = len(self.text) if cursor is None else max(0, min(len(self.text), int(cursor)))
        if self.history_pos == len(self.history):
            self._draft = self.text

    def clear(self) -> None:
        self.set_text("", 0)

    def expanded_text(self, text: Optional[str] = None) -> str:
        value = self.text if text is None else str(text)
        for token, body in self.paste_blocks.items():
            value = value.replace(token, body)
        return value

    # -- editing -------------------------------------------------------
    def insert(self, value: str, *, record: bool = True) -> None:
        if not value:
            return
        if record:
            self.snapshot()
        self.text = self.text[:self.cursor] + value + self.text[self.cursor:]
        self.cursor += len(value)
        if self.history_pos == len(self.history):
            self._draft = self.text

    def insert_paste(self, value: str) -> str:
        """Insert pasted text, collapsing large multi-line/long pastes by default."""
        value = str(value or "")
        lines = value.count("\n") + 1
        if self.collapse_paste and (lines >= self.paste_lines or len(value) >= self.paste_chars):
            self._paste_seq += 1
            token = "[Pasted text #%d +%d lines]" % (self._paste_seq, max(0, lines - 1))
            self.paste_blocks[token] = value
            self.insert(token)
            return token
        self.insert(value)
        return value

    def backspace(self) -> None:
        if self.cursor <= 0:
            return
        self.snapshot()
        self.text = self.text[:self.cursor - 1] + self.text[self.cursor:]
        self.cursor -= 1

    def delete(self) -> None:
        if self.cursor >= len(self.text):
            return
        self.snapshot()
        self.text = self.text[:self.cursor] + self.text[self.cursor + 1:]

    def _word_left(self, pos: int) -> int:
        while pos > 0 and self.text[pos - 1].isspace():
            pos -= 1
        while pos > 0 and not self.text[pos - 1].isspace():
            pos -= 1
        return pos

    def _word_right(self, pos: int) -> int:
        n = len(self.text)
        while pos < n and self.text[pos].isspace():
            pos += 1
        while pos < n and not self.text[pos].isspace():
            pos += 1
        if pos < n and not self.text[pos:].strip():
            return n
        return pos

    def kill_to_start(self) -> None:
        if self.cursor <= 0:
            return
        self.snapshot()
        self.kill_buffer = self.text[:self.cursor]
        self.text = self.text[self.cursor:]
        self.cursor = 0

    def kill_to_end(self) -> None:
        if self.cursor >= len(self.text):
            return
        self.snapshot()
        self.kill_buffer = self.text[self.cursor:]
        self.text = self.text[:self.cursor]

    def kill_previous_word(self) -> None:
        start = self._word_left(self.cursor)
        if start == self.cursor:
            return
        self.snapshot()
        self.kill_buffer = self.text[start:self.cursor]
        self.text = self.text[:start] + self.text[self.cursor:]
        self.cursor = start

    def kill_next_word(self) -> None:
        end = self._word_right(self.cursor)
        if end == self.cursor:
            return
        self.snapshot()
        self.kill_buffer = self.text[self.cursor:end]
        self.text = self.text[:self.cursor] + self.text[end:]

    def yank(self) -> None:
        if self.kill_buffer:
            self.insert(self.kill_buffer)

    def undo(self) -> bool:
        if not self.undo_stack:
            return False
        self.redo_stack.append((self.text, self.cursor))
        self.text, self.cursor = self.undo_stack.pop()
        return True

    def redo(self) -> bool:
        if not self.redo_stack:
            return False
        self.undo_stack.append((self.text, self.cursor))
        self.text, self.cursor = self.redo_stack.pop()
        return True

    def history_up(self) -> bool:
        if not self.history or self.history_pos <= 0:
            return False
        if self.history_pos == len(self.history):
            self._draft = self.text
        self.history_pos -= 1
        self.text = self.history[self.history_pos]
        self.cursor = len(self.text)
        return True

    def history_down(self) -> bool:
        if not self.history or self.history_pos >= len(self.history):
            return False
        self.history_pos += 1
        self.text = self._draft if self.history_pos == len(self.history) else self.history[self.history_pos]
        self.cursor = len(self.text)
        return True

    def remember_history(self) -> None:
        value = self.expanded_text()
        if value.strip() and (not self.history or self.history[-1] != value):
            self.history.append(value)
        self.history_pos = len(self.history)
        self._draft = ""

    def handle_key(self, key: Any) -> KeyResult:
        name = normalize_key(key)
        if self.reverse_search:
            if name == "ESC":
                self.reverse_search = False
                self.search_term = ""
                return KeyResult("search", "")
            if name == "ENTER":
                self.reverse_search = False
                return KeyResult("search", self.search_term)
            if name == "BACKSPACE":
                self.search_term = self.search_term[:-1]
                return KeyResult("search", self.search_term)
            if isinstance(key, int) and 32 <= key < 127:
                self.search_term += chr(key)
                return KeyResult("search", self.search_term)
            if isinstance(key, str) and len(name) == 1 and name.isprintable():
                self.search_term += name
                return KeyResult("search", self.search_term)
            return KeyResult("search", self.search_term)
        if name == "ENTER":
            return KeyResult("submit", self.expanded_text())
        if name in ("ALT_ENTER", "SHIFT_ENTER", "CTRL_J"):
            self.insert("\n")
            return KeyResult("newline")
        if name in ("BACKSPACE",):
            self.backspace(); return KeyResult("changed")
        if name in ("DELETE", "CTRL_D"):
            self.delete(); return KeyResult("changed")
        if name in ("LEFT", "CTRL_B"):
            self.cursor = max(0, self.cursor - 1); return KeyResult("changed")
        if name in ("RIGHT", "CTRL_F"):
            self.cursor = min(len(self.text), self.cursor + 1); return KeyResult("changed")
        if name in ("HOME", "CTRL_A"):
            self.cursor = 0; return KeyResult("changed")
        if name in ("END", "CTRL_E"):
            self.cursor = len(self.text); return KeyResult("changed")
        if name == "UP":
            return KeyResult("history") if self.history_up() else KeyResult("ignore")
        if name == "DOWN":
            return KeyResult("history") if self.history_down() else KeyResult("ignore")
        if name == "CTRL_W":
            self.kill_previous_word(); return KeyResult("changed")
        if name == "ALT_D":
            self.kill_next_word(); return KeyResult("changed")
        if name == "CTRL_K":
            self.kill_to_end(); return KeyResult("changed")
        if name == "CTRL_U":
            self.kill_to_start(); return KeyResult("changed")
        if name == "CTRL_Y":
            self.yank(); return KeyResult("changed")
        if name == "CTRL_Z":
            return KeyResult("changed") if self.undo() else KeyResult("ignore")
        if name == "ALT_Z":
            return KeyResult("changed") if self.redo() else KeyResult("ignore")
        if name == "ALT_B":
            self.cursor = self._word_left(self.cursor); return KeyResult("changed")
        if name == "ALT_F":
            self.cursor = self._word_right(self.cursor); return KeyResult("changed")
        if name == "CTRL_R":
            self.reverse_search = True; self.search_term = ""
            return KeyResult("search", "")
        if name == "CTRL_C":
            return KeyResult("cancel")
        if name == "ESC":
            return KeyResult("cancel")
        if isinstance(key, int) and 32 <= key < 127:
            self.insert(chr(key)); return KeyResult("changed")
        if isinstance(key, str) and len(name) == 1 and name.isprintable():
            self.insert(name); return KeyResult("changed")
        return KeyResult("ignore")


# ---------------------------------------------------------------------------
# Approval / permission model
# ---------------------------------------------------------------------------

PERMISSION_MODES = ("read_only", "confirm", "auto_safe")


def approval_labels(action: str, *, destructive: bool = False) -> List[Dict[str, str]]:
    """Choices shown in the numbered Ante-style approval prompt."""
    labels = [
        {"key": "1", "id": "allow_once", "label": "Yes"},
        {"key": "2", "id": "allow_session", "label": "Yes, allow for this session"},
        {"key": "3", "id": "allow_always", "label": "Yes, always allow"},
        {"key": "4", "id": "deny", "label": "No"},
        {"key": "5", "id": "deny_feedback", "label": "No, tell me what to do differently"},
    ]
    for item in labels:
        if destructive and item["id"] == "allow_always":
            item["label"] = "No, destructive action cannot be always allowed"
            item["id"] = "deny"
    return labels


_SECRET_PREVIEW_PATTERNS = (
    (re.compile(r"Bearer\s+[A-Za-z0-9._~+/-]+=*", re.I), "Bearer [redacted]"),
    (re.compile(r"sk-[A-Za-z0-9_-]{8,}"), "[redacted]"),
    (re.compile(r"(?i)((?:api[_-]?key|token|password|secret)\s*[:=]\s*)[^\s,;]+"), r"\1[redacted]"),
    (re.compile(r"(https?://[^/\s:@]+:)[^@\s/]+(@)"), r"\1[redacted]\2"),
)


def redact_preview(text: str) -> str:
    value = str(text or "")
    for pattern, replacement in _SECRET_PREVIEW_PATTERNS:
        value = pattern.sub(replacement, value)
    return value


@dataclass
class ApprovalPrompt:
    action: str
    preview: str = ""
    destructive: bool = False
    selected: int = 0
    feedback_mode: bool = False
    feedback: str = ""
    choices: List[Dict[str, str]] = field(default_factory=list)
    preview_visible: bool = False

    def __post_init__(self) -> None:
        self.choices = approval_labels(self.action, destructive=self.destructive)
        self.preview = redact_preview(self.preview)

    def move(self, delta: int) -> None:
        self.selected = (self.selected + delta) % len(self.choices)

    def choose(self, choice_id: str) -> str:
        self.feedback_mode = choice_id == "deny_feedback"
        return choice_id

    def handle_key(self, key: Any) -> Tuple[str, Any]:
        name = normalize_key(key)
        if self.feedback_mode:
            if name == "ESC":
                self.feedback_mode = False
                self.feedback = ""
                return ("prompt", None)
            if name == "ENTER":
                reason = self.feedback.strip()
                if not reason:
                    return ("ignore", None)
                return ("decision", ("deny_feedback", reason[:2000]))
            if name == "BACKSPACE":
                self.feedback = self.feedback[:-1]
                return ("feedback", self.feedback)
            if isinstance(key, int) and 32 <= key < 127:
                self.feedback += chr(key)
                return ("feedback", self.feedback)
            if isinstance(key, str) and len(key) == 1 and key.isprintable():
                self.feedback += key
                return ("feedback", self.feedback)
            return ("ignore", None)
        if name == "TAB":
            self.preview_visible = not self.preview_visible
            return ("preview", self.preview if self.preview_visible else "")
        if name == "ESC":
            return ("decision", ("deny", ""))
        if name in ("UP", "k"):
            self.move(-1); return ("prompt", None)
        if name in ("DOWN", "j"):
            self.move(1); return ("prompt", None)
        if name == "ENTER" or name == "y":
            choice = self.choices[self.selected]["id"]
            if choice == "deny_feedback":
                self.feedback_mode = True
                return ("feedback", self.feedback)
            return ("decision", (choice, ""))
        if name in ("1", "2", "3", "4", "5"):
            index = int(name) - 1
            if index < len(self.choices):
                self.selected = index
                return self.handle_key("ENTER")
        return ("ignore", None)


class PermissionManager:
    """Pure permission state; callers persist ``always`` grants via callback."""

    def __init__(self, mode: str = "confirm", *,
                 session_grants: Optional[Iterable[str]] = None,
                 always_grants: Optional[Iterable[str]] = None,
                 save_always: Optional[Callable[[str], None]] = None) -> None:
        self.mode = mode if mode in PERMISSION_MODES else "confirm"
        self.session_grants = set(session_grants or ())
        self.always_grants = set(always_grants or ())
        self.save_always = save_always

    def evaluate(self, action: str, *, destructive: bool = False) -> str:
        if action in self.always_grants or action in self.session_grants:
            return "allow"
        if self.mode == "read_only":
            return "deny"
        if self.mode == "auto_safe" and not destructive:
            return "allow"
        return "ask"

    def record(self, action: str, decision: str, *, feedback: str = "") -> None:
        if decision == "allow_session":
            self.session_grants.add(action)
        elif decision == "allow_always":
            self.always_grants.add(action)
            if self.save_always:
                self.save_always(action)

    def cycle_mode(self) -> str:
        order = ("read_only", "confirm", "auto_safe")
        self.mode = order[(order.index(self.mode) + 1) % len(order)] if self.mode in order else "confirm"
        return self.mode


# ---------------------------------------------------------------------------
# Event journal / atomic state
# ---------------------------------------------------------------------------

def atomic_write_text(path: os.PathLike | str, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp.%d" % os.getpid())
    with tmp.open("w", encoding="utf-8") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def atomic_write_json(path: os.PathLike | str, payload: Any) -> None:
    atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


class EventJournal:
    """Append-only JSONL event log with damaged-record tolerant replay."""

    def __init__(self, path: os.PathLike | str) -> None:
        self.path = Path(path)

    def append(self, event: Mapping[str, Any]) -> Dict[str, Any]:
        row = dict(event)
        row.setdefault("ts", time.time())
        line = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except OSError:
                pass
        return row

    def read(self) -> Tuple[List[Dict[str, Any]], int]:
        events: List[Dict[str, Any]] = []
        skipped = 0
        try:
            lines = self.path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return events, 0
        for line in lines:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError:
                skipped += 1
                continue
            if isinstance(row, dict):
                events.append(row)
            else:
                skipped += 1
        return events, skipped

    def rewrite(self, events: Sequence[Mapping[str, Any]]) -> None:
        atomic_write_text(self.path, "".join(
            json.dumps(dict(row), ensure_ascii=False, separators=(",", ":")) + "\n"
            for row in events
        ))

    def fork_to(self, target: os.PathLike | str) -> "EventJournal":
        target_path = Path(target)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            atomic_write_text(target_path, self.path.read_text(encoding="utf-8"))
        except OSError:
            atomic_write_text(target_path, "")
        return EventJournal(target_path)

    def size(self) -> int:
        try:
            return self.path.stat().st_size
        except OSError:
            return 0


# ---------------------------------------------------------------------------
# Context / compaction telemetry
# ---------------------------------------------------------------------------

def compact_threshold(limit: int) -> int:
    """Ante-style adaptive auto-compaction threshold (tokens)."""
    limit = max(1, int(limit))
    if limit >= 1_000_000:
        return min(600_000, limit)
    return max(1, int(limit * 0.85))


def context_summary(used: Optional[int], limit: Optional[int]) -> Dict[str, Any]:
    if used is None or not limit:
        return {"used": used, "limit": limit, "percent": None,
                "remaining": None, "threshold": compact_threshold(limit) if limit else None,
                "state": "unknown"}
    used = max(0, int(used))
    limit = max(1, int(limit))
    pct = max(0.0, min(999.0, (used / limit) * 100.0))
    threshold = compact_threshold(limit)
    state = "overflow" if used > limit else ("compact" if used >= threshold else "ok")
    return {"used": used, "limit": limit, "percent": round(pct, 1),
            "remaining": max(0, limit - used), "threshold": threshold, "state": state}


def context_grid(used: Optional[int], limit: Optional[int], width: int = 24,
                 height: int = 4, *, cells: str = " ░▒▓█") -> List[str]:
    """Render a compact colored-capable context usage grid (ASCII-safe)."""
    summary = context_summary(used, limit)
    width = max(8, min(80, int(width)))
    height = max(1, min(12, int(height)))
    if summary["state"] == "unknown":
        return ["context: unknown"] * height
    total = width * height
    filled = 0 if not summary["limit"] else int(round(total * min(1.0, (summary["used"] or 0) / summary["limit"])))
    out: List[str] = []
    mark = cells[-1] if cells else "#"
    empty = cells[0] if cells else " "
    for row in range(height):
        line = []
        for col in range(width):
            idx = row * width + col
            line.append(mark if idx < filled else empty)
        out.append("".join(line))
    out[0] = out[0]  # shape stable; callers colorize
    return out


def trim_preserving_edges(text: str, max_chars: int, *, head_ratio: float = 0.5,
                          marker: str = "\n... [trimmed %d chars] ...\n") -> Tuple[str, bool, int]:
    """Trim oversized text by keeping head and tail; return (text, trimmed, removed)."""
    value = str(text or "")
    if max_chars <= 0 or len(value) <= max_chars:
        return value, False, 0
    marker_sample = marker % len(value)
    room = max(0, max_chars - len(marker_sample))
    if room <= 0:
        clipped = value[:max_chars]
        return clipped, True, len(value) - len(clipped)
    head = int(room * max(0.0, min(1.0, head_ratio)))
    tail = room - head
    removed = len(value) - head - tail
    result = value[:head] + (marker % removed) + (value[-tail:] if tail else "")
    return result, True, removed


def compaction_notice(used: Optional[int], limit: Optional[int], *,
                      trimmed_chars: int = 0, summary_written: bool = True) -> str:
    s = context_summary(used, limit)
    if s["state"] == "unknown":
        return "context: unknown"
    if s["state"] == "compact":
        suffix = ("summary written" if summary_written else "summary unavailable; newest material kept")
        if trimmed_chars:
            suffix += "; trimmed %d chars" % trimmed_chars
        return "context %s/%s (%s%%) · compaction %s" % (s["used"], s["limit"], s["percent"], suffix)
    return "context %s/%s (%s%%)" % (s["used"], s["limit"], s["percent"])


# ---------------------------------------------------------------------------
# Attention / clipboard
# ---------------------------------------------------------------------------

def osc52_copy(text: str, *, max_bytes: int = 100 * 1024) -> str:
    raw = str(text or "").encode("utf-8")
    if not raw or len(raw) > max_bytes:
        return ""
    return "\x1b]52;c;%s\x07" % base64.b64encode(raw).decode("ascii")


def terminal_bell() -> str:
    return "\a"


def osc_activity(state: str) -> str:
    clean = re.sub(r"[^a-z0-9_-]", "", str(state or "idle").lower()) or "idle"
    return "\x1b]7501;%s\x07" % clean


def desktop_notification(title: str, body: str = "") -> str:
    """Return an OSC 9/777-style notification escape (terminal may ignore it)."""
    safe_t = re.sub(r"[\x07\x1b\r\n]", " ", str(title or "PeerForge"))[:120]
    safe_b = re.sub(r"[\x07\x1b\r\n]", " ", str(body or ""))[:240]
    return "\x1b]9;%s\x07" % (("%s: %s" % (safe_t, safe_b) if safe_b else safe_t))


# ---------------------------------------------------------------------------
# Rendering / polling helpers
# ---------------------------------------------------------------------------

class DebouncedRenderer:
    """Suppress redundant/high-frequency redraws while forcing size/key changes."""

    def __init__(self, min_interval: float = 0.033) -> None:
        self.min_interval = max(0.0, float(min_interval))
        self.last_time = 0.0
        self.last_key: Any = None
        self.dirty = True
        self.dropped = 0

    def mark_dirty(self) -> None:
        self.dirty = True

    def due(self, now: Optional[float] = None, key: Any = None, *, force: bool = False) -> bool:
        now = time.monotonic() if now is None else float(now)
        if force or self.dirty or key != self.last_key or (now - self.last_time) >= self.min_interval:
            self.last_time = now
            self.last_key = key
            self.dirty = False
            return True
        self.dropped += 1
        return False


def adaptive_interval(active: bool, *, active_s: float = 2.0, idle_s: float = 10.0,
                      error_count: int = 0, max_s: float = 60.0) -> float:
    base = float(active_s if active else idle_s)
    if error_count > 0:
        base *= min(8.0, 1.5 ** min(6, int(error_count)))
    return max(0.2, min(float(max_s), base))


# ---------------------------------------------------------------------------
# Bounded subprocess execution / request compression
# ---------------------------------------------------------------------------

@dataclass
class BoundedResult:
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool = False
    truncated: bool = False
    duration_ms: float = 0.0


def run_bounded(argv: Sequence[Any], *, cwd: Optional[os.PathLike | str] = None,
                timeout: float = 60.0, max_output_bytes: int = 1_000_000,
                env: Optional[Mapping[str, str]] = None,
                input_bytes: Optional[bytes] = None) -> BoundedResult:
    """Run a child with bounded output, timeout, and Unix process-group cleanup."""
    started = time.monotonic()
    proc = subprocess.Popen(
        [str(item) for item in argv],
        cwd=str(cwd) if cwd is not None else None,
        env=dict(os.environ, **{str(k): str(v) for k, v in (env or {}).items()}) if env else None,
        stdin=subprocess.PIPE if input_bytes is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=(os.name == "posix"),
    )
    if input_bytes is not None and proc.stdin is not None:
        try:
            proc.stdin.write(input_bytes)
            proc.stdin.close()
        except OSError:
            pass
    assert proc.stdout is not None and proc.stderr is not None
    sel = selectors.DefaultSelector()
    sel.register(proc.stdout, selectors.EVENT_READ, "stdout")
    sel.register(proc.stderr, selectors.EVENT_READ, "stderr")
    buffers = {"stdout": bytearray(), "stderr": bytearray()}
    truncated = False
    deadline = started + max(0.1, float(timeout))
    timed_out = False
    while sel.get_map():
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            timed_out = True
            break
        events = sel.select(min(0.1, remaining))
        if not events:
            if proc.poll() is not None:
                # one final nonblocking read is pending; let select report EOF
                continue
            continue
        for key, _ in events:
            try:
                chunk = os.read(key.fileobj.fileno(), 65536)
            except OSError:
                chunk = b""
            if not chunk:
                sel.unregister(key.fileobj)
                continue
            name = key.data
            buf = buffers[name]
            room = max(0, int(max_output_bytes) - len(buf))
            if len(chunk) > room:
                truncated = True
                chunk = chunk[:room]
            buf.extend(chunk)
            if not room:
                truncated = True
    sel.close()
    if timed_out or proc.poll() is None:
        _terminate_group(proc)
        try:
            proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            _kill_group(proc)
            try:
                proc.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                pass
    try:
        proc.stdout.close()
    except OSError:
        pass
    try:
        proc.stderr.close()
    except OSError:
        pass
    return BoundedResult(
        returncode=proc.returncode if proc.returncode is not None else -1,
        stdout=bytes(buffers["stdout"]).decode("utf-8", errors="replace"),
        stderr=bytes(buffers["stderr"]).decode("utf-8", errors="replace"),
        timed_out=timed_out,
        truncated=truncated,
        duration_ms=(time.monotonic() - started) * 1000.0,
    )


def _terminate_group(proc: subprocess.Popen) -> None:
    if os.name == "posix":
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            return
        except OSError:
            pass
    try:
        proc.terminate()
    except OSError:
        pass


def _kill_group(proc: subprocess.Popen) -> None:
    if os.name == "posix":
        try:
            os.killpg(proc.pid, signal.SIGKILL)
            return
        except OSError:
            pass
    try:
        proc.kill()
    except OSError:
        pass


__all__ = [
    "strip_ansi", "char_width", "display_width", "clip_cells",
    "wrap_cells", "normalize_key", "KeyResult", "LineEditor", "PERMISSION_MODES",
    "approval_labels", "redact_preview", "ApprovalPrompt", "PermissionManager",
    "atomic_write_text", "atomic_write_json", "EventJournal", "compact_threshold",
    "context_summary", "context_grid", "trim_preserving_edges", "compaction_notice",
    "osc52_copy", "terminal_bell", "osc_activity", "desktop_notification",
    "DebouncedRenderer", "adaptive_interval", "BoundedResult", "run_bounded",
]
