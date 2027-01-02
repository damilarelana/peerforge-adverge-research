"""Shared native prompt-first TUI shell geometry.

This module deliberately contains no product state. Every TUI builds a small
view model (header, transcript lines, composer, footer) and calls this module so
the five products share one terminal-native shell: a scrollback transcript,
a persistent bottom prompt, one compact header and one footer line. It never
draws a permanent rail or inspector column.
"""
from __future__ import annotations

import unicodedata
from typing import Iterable, List, Optional, Sequence


def _char_width(char: str) -> int:
    if not char or unicodedata.combining(char):
        return 0
    if unicodedata.category(char) in ("Mn", "Me", "Cf"):
        return 0
    return 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1


def display_width(text: object) -> int:
    return sum(_char_width(char) for char in str(text if text is not None else ""))


def clip_cells(text: object, width: int) -> str:
    """Clip one line to ``width`` terminal cells without adding ANSI escapes."""
    value = str(text if text is not None else "")
    width = max(1, int(width))
    out: List[str] = []
    cells = 0
    for char in value:
        step = _char_width(char)
        if cells + step > width:
            break
        out.append(char)
        cells += step
    return "".join(out)


def _pad_to_width(text: str, width: int) -> str:
    return text + " " * max(0, int(width) - display_width(text))


def wrap_cells(text: object, width: int) -> List[str]:
    """Wrap one value into cell-safe lines, preserving explicit newlines."""
    width = max(1, int(width))
    result: List[str] = []
    for raw in str(text if text is not None else "").splitlines() or [""]:
        if not raw:
            result.append("")
            continue
        current = ""
        cells = 0
        for char in raw:
            step = _char_width(char)
            if current and cells + step > width:
                result.append(current)
                current = ""
                cells = 0
            current += char
            cells += step
        result.append(current)
    return result or [""]


def _transcript_lines(transcript: Sequence[object], width: int,
                      height: int, *, tail: bool = True) -> List[str]:
    lines: List[str] = []
    for item in transcript:
        if item is None:
            continue
        if isinstance(item, str):
            lines.extend(wrap_cells(item, width))
        elif isinstance(item, (tuple, list)) and item:
            prefix = str(item[0] or "")
            body = str(item[1] if len(item) > 1 else "")
            piece_lines = wrap_cells(body, max(1, width - len(prefix))) if body else [""]
            lines.append(clip_cells(prefix + (piece_lines[0] if piece_lines else ""), width))
            for extra in piece_lines[1:]:
                lines.append(clip_cells(" " * len(prefix) + extra, width))
        else:
            lines.extend(wrap_cells(str(item), width))
    if height <= 0:
        return []
    if len(lines) > height:
        lines = lines[-height:] if tail else lines[:height]
    if len(lines) < height:
        padding = [""] * (height - len(lines))
        lines = padding + lines if tail else lines + padding
    return [clip_cells(line, width) for line in lines]


def render_shell(*, header: str, transcript: Sequence[object],
                 width: int = 120, height: int = 40,
                 prompt_text: str = "", prompt_placeholder: str = "",
                 chips: Iterable[object] = (), hint: str = "",
                 overlay: Optional[Sequence[object]] = None,
                 footer: str = "", composer_label: str = "prompt",
                 composer_active: bool = True, tail: bool = True) -> List[str]:
    """Render one native prompt-first frame.

    Layout: one header line, a bounded transcript (tail), a persistent bottom
    composer block, and one footer line. ``overlay`` replaces the transcript
    area while open; it never creates a permanent side pane.
    """
    width = max(20, int(width or 120))
    height = max(6, int(height or 40))
    prompt_placeholder = prompt_placeholder or "Ask, run, steer, or type / for commands"
    chips_text = " · ".join(str(item) for item in chips if str(item or "").strip())
    if overlay is not None:
        transcript = list(overlay)

    # Composer is the one bordered surface. Keep it four lines on normal
    # terminals and collapse to three on short frames.
    compact = height < 12
    composer_h = 3 if compact else 4
    transcript_h = max(0, height - 1 - composer_h - 1)
    rows: List[str] = [clip_cells(header, width)]
    rows.extend(_transcript_lines(transcript, width, transcript_h, tail=tail))

    label = str(composer_label or "prompt")
    border = "─ " + label + " " + "─" * max(0, width - len(label) - 3)
    rows.append(clip_cells(border, width))
    marker = "› " if composer_active else "  "
    shown = prompt_text if str(prompt_text or "").strip() else prompt_placeholder
    rows.append(clip_cells(marker + shown, width))
    if not compact:
        rows.append(clip_cells("  " + chips_text, width))
    rows.append(clip_cells("  " + (hint or "Enter send · Alt+Enter newline · Esc cancel · Ctrl-P palette"), width))
    rows.append(clip_cells(footer, width))

    # Guarantee exact height without inventing state.
    if len(rows) > height:
        rows = rows[:height]
    while len(rows) < height:
        rows.append("")
    return [_pad_to_width(clip_cells(row, width), width) for row in rows]


def render_shell_text(**kwargs: object) -> str:
    return "\n".join(render_shell(**kwargs))


PROMPT_COMMON_COMMANDS = (
    ("/help", "show the key legend and commands"),
    ("/status", "show current view, run and connection status"),
    ("/runs", "open the runs view"),
    ("/settings", "open settings / providers"),
    ("/copy", "copy the transcript or selection (OSC52)"),
    ("/clear", "clear the session/context (product-defined)"),
    ("/resume", "resume the saved session"),
    ("/quit", "quit the TUI client"),
)

PROMPT_COMMAND_ALIASES = {
    "?": "help", "h": "help", "commands": "help",
    "q": "quit", "exit": "quit",
    "status": "status", "runtime": "status",
    "run": "runs", "runs": "runs",
    "settings": "settings", "providers": "settings",
    "copy": "copy", "clear": "clear",
    "resume": "resume",
}

PROMPT_KEY_HINT = (
    "Enter send · Alt+Enter newline · Tab accept · Esc cancel · "
    "/ commands · : palette · Ctrl-C quit"
)


def parse_prompt_command(text: object) -> Optional[dict]:
    """Parse one ``/command`` or ``:command`` prompt submission."""
    raw = str(text if text is not None else "").strip()
    if not raw or raw[0] not in "/:":
        return None
    body = raw[1:].strip()
    if not body:
        return {"raw": raw, "name": "", "args": ""}
    parts = body.split(None, 1)
    name = parts[0].lower()
    args = parts[1].strip() if len(parts) > 1 else ""
    return {
        "raw": raw,
        "name": PROMPT_COMMAND_ALIASES.get(name, name),
        "args": args,
    }


def command_hint_lines(extra: Sequence[str] = ()) -> List[str]:
    rows = ["%s - %s" % pair for pair in PROMPT_COMMON_COMMANDS]
    rows.extend(str(row) for row in extra)
    return rows


__all__ = ["clip_cells", "display_width", "wrap_cells", "render_shell",
           "render_shell_text", "PROMPT_COMMON_COMMANDS",
           "PROMPT_COMMAND_ALIASES", "PROMPT_KEY_HINT",
           "parse_prompt_command", "command_hint_lines"]
