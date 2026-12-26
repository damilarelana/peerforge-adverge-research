"""Cell-safe terminal rendering for the native prompt-first TUI shell.

All sizing is done in display cells (wide CJK/emoji = 2, combining marks = 0)
before any escape sequence is added, so wide characters in reports or logs can
never break a pane border. ``--once``/plain snapshots pass ``color=False`` and
receive no ANSI sequences at all; monochrome terminals still carry every status
word in brackets.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from adverge_tui import primitives
from adverge_tui.prompt_shell import render_shell

# Research slate palette (gui/frontend/style.css / theme.css).
PALETTE_HEX: Dict[str, str] = {
    "bg": "#0b1421", "surface": "#0f1826", "surface2": "#172131",
    "border": "#293548", "text": "#e2e8f0", "muted": "#94a3b8",
    "ok": "#4dd4a8", "warn": "#e8a55c", "alert": "#e8736e", "accent": "#38bdf8",
}

BORDER = {"tl": "╭", "tr": "╮", "bl": "╰", "br": "╯",
          "h": "─", "v": "│", "ml": "├", "mr": "┤"}


def _hex_rgb(value: str) -> Tuple[int, int, int]:
    text = value.lstrip("#")
    return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)


def paint(text: str, role: str = "text", color: bool = False) -> str:
    if not color or role not in PALETTE_HEX:
        return str(text)
    r, g, b = _hex_rgb(PALETTE_HEX[role])
    return "\x1b[38;2;%d;%d;%dm%s\x1b[0m" % (r, g, b, str(text))


def sanitize_text(value: Any) -> str:
    """Strip ANSI/control sequences and normalize whitespace for one line."""
    text = primitives.strip_ansi(str(value if value is not None else ""))
    out = []
    for ch in text:
        code = ord(ch)
        if ch == "\t":
            out.append("    ")
        elif ch in ("\n", "\r"):
            out.append(" ")
        elif code < 32 or code == 127:
            continue
        elif ch == "\x1b":
            continue
        else:
            out.append(ch)
    return "".join(out)


def char_width(ch: str) -> int:
    if not ch:
        return 0
    if unicodedata.combining(ch):
        return 0
    category = unicodedata.category(ch)
    if category in ("Mn", "Me", "Cf"):
        return 0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2
    return 1


def display_width(text: Any) -> int:
    return sum(char_width(ch) for ch in sanitize_text(text))


def clip_cells(text: Any, width: int, ellipsis: str = "…") -> str:
    """Clip to at most ``width`` terminal cells, never splitting a wide char."""
    clean = sanitize_text(text)
    width = max(0, int(width))
    if display_width(clean) <= width:
        return clean
    if width <= 0:
        return ""
    marker_width = display_width(ellipsis)
    if marker_width > width:
        ellipsis = ""
        marker_width = 0
    budget = width - marker_width
    out: List[str] = []
    used = 0
    for ch in clean:
        w = char_width(ch)
        if used + w > budget:
            break
        out.append(ch)
        used += w
    return "".join(out) + ellipsis


def pad_cells(text: Any, width: int, align: str = "left") -> str:
    clean = clip_cells(text, width)
    missing = max(0, int(width) - display_width(clean))
    if align == "right":
        return (" " * missing) + clean
    if align == "center":
        left = missing // 2
        return (" " * left) + clean + (" " * (missing - left))
    return clean + (" " * missing)


def wrap_cells(text: Any, width: int, max_lines: Optional[int] = None) -> List[str]:
    """Wrap a paragraph to cell width; never drops characters silently."""
    width = max(1, int(width))
    clean = sanitize_text(text)
    if not clean:
        return [""]
    words = clean.split(" ")
    lines: List[str] = []
    current = ""
    for word in words:
        candidate = word if not current else current + " " + word
        if display_width(candidate) <= width:
            current = candidate
            continue
        if current:
            lines.append(current)
            current = ""
        while display_width(word) > width:
            piece = clip_cells(word, width, ellipsis="")
            if not piece:
                break
            lines.append(piece)
            word = word[len(piece):] if word.startswith(piece) else ""
            # Fall back to cell-clipping for combining/wide edge shapes.
            if display_width(word) > width and not piece:
                break
        current = word
    if current or not lines:
        lines.append(current)
    if max_lines is not None and len(lines) > max_lines:
        kept = lines[:max_lines]
        if kept:
            kept[-1] = clip_cells(kept[-1] + " …", width)
        return kept
    return lines


def wrap_markdown(markdown: Any, width: int, max_lines: Optional[int] = None) -> List[str]:
    """Bounded terminal-safe Markdown renderer (headings/lists/tables/quotes)."""
    width = max(4, int(width))
    text = str(markdown or "")
    lines: List[str] = []
    in_code = False
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.strip().startswith("```"):
            in_code = not in_code
            lines.append(clip_cells("┄ code ┄", width))
            continue
        if not line.strip():
            lines.append("")
            continue
        if in_code:
            lines.append(clip_cells("  " + line, width))
            continue
        stripped = line.lstrip()
        if stripped.startswith("#"):
            level = len(stripped) - len(stripped.lstrip("#"))
            title = stripped[level:].strip()
            prefix = "#" * max(1, min(level, 3)) + " "
            for row in wrap_cells(prefix + title, width):
                lines.append(row)
            continue
        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [cell.strip() for cell in stripped.strip("|").split("|")]
            if all(set(cell) <= set("-: ") for cell in cells if cell):
                continue  # separator row
            lines.append(clip_cells(" │ ".join(cells), width))
            continue
        if stripped.startswith(("- ", "* ")):
            body = stripped[2:]
            wrapped = wrap_cells(body, max(1, width - 2))
            lines.append(clip_cells("• " + (wrapped[0] if wrapped else ""), width))
            for extra in wrapped[1:]:
                lines.append(clip_cells("  " + extra, width))
            continue
        if stripped.startswith(">"):
            for row in wrap_cells("▌ " + stripped.lstrip("> ").strip(), width):
                lines.append(row)
            continue
        lines.extend(wrap_cells(line, width))
    if max_lines is not None and len(lines) > max_lines:
        extra = len(lines) - max_lines
        kept = lines[:max_lines]
        if kept:
            kept[-1] = clip_cells("… %d more line(s) in detail" % extra, width)
        return kept
    return lines


def draw_pane(title: str, lines: Sequence[Any], width: int, height: int,
              focused: bool = False, color: bool = False,
              tone: str = "border") -> List[str]:
    """One bordered pane of exact ``width`` x ``height`` cells."""
    width = max(2, int(width))
    height = max(2, int(height))
    role = "accent" if focused else tone
    inner = width - 2
    title_text = clip_cells(" " + sanitize_text(title) + " ", max(0, width - 3))
    fill = max(0, width - 3 - display_width(title_text))
    top = BORDER["tl"] + BORDER["h"] + title_text + BORDER["h"] * fill + BORDER["tr"]
    bottom = BORDER["bl"] + BORDER["h"] * inner + BORDER["br"]
    content_h = height - 2
    plain: List[str] = []
    source = [sanitize_text(row) for row in lines]
    clipped = False
    if len(source) > content_h:
        clipped = True
        visible = source[:max(0, content_h - 1)]
        extra = len(source) - len(visible)
        visible.append("… %d more line(s) — open detail (i)" % extra)
    else:
        visible = source
    while len(visible) < content_h:
        visible.append("")
    for row in visible:
        plain.append(BORDER["v"] + pad_cells(row, inner) + BORDER["v"])
    out = [pad_cells(top, width), *plain, pad_cells(bottom, width)]
    out = [pad_cells(row, width) for row in out[:height]]
    if not color:
        return out
    colored = []
    for row in out:
        if row and row[0] in (BORDER["tl"], BORDER["bl"], BORDER["ml"]):
            colored.append(paint(row, role, True))
        elif row and row[0] == BORDER["v"]:
            colored.append(paint(row[0], role, True) + paint(row[1:-1], "text", True)
                          + paint(row[-1], role, True))
        else:
            colored.append(row)
    return colored


def _compose_row(left: Sequence[str], right: Sequence[str]) -> List[str]:
    return [a + b for a, b in zip(left, right)]


def _blank_block(width: int, height: int) -> List[str]:
    return [" " * width for _ in range(max(0, height))]


def render_screen(screen: Mapping[str, Any], width: int = 80, height: int = 24,
                  color: bool = False, inspector_toggle: bool = False) -> List[str]:
    """Render one native prompt-first frame from a semantic screen dict."""
    width = max(20, int(width))
    height = max(8, int(height))
    context = dict(screen.get("context") or {})
    title = str(context.get("title") or "◆ PeerForge Research")
    sub_left = str(context.get("left") or "")
    sub_right = str(context.get("right") or "")
    header = " · ".join(part for part in (title, sub_left) if part)
    overlay = screen.get("overlay")
    focus_lines = [str(line) for line in (screen.get("focus_lines") or [])]
    inspector_lines = [str(line) for line in (screen.get("inspector_lines") or [])]
    body_height = max(0, height - 6)
    if isinstance(overlay, dict):
        transcript = [str(overlay.get("title") or "Dialog")]
        transcript.extend(str(line) for line in (overlay.get("lines") or []))
    elif inspector_toggle and inspector_lines:
        transcript = ["Inspector"] + list(inspector_lines)
        if focus_lines:
            transcript.extend(["", "View"] + list(focus_lines))
    else:
        transcript = list(focus_lines)
    if transcript and body_height > 0 and len(transcript) > body_height:
        keep = max(0, body_height - 1)
        transcript = transcript[:keep] + [
            "... %d more line(s) (PgUp/PgDn scroll)" % (len(transcript) - keep)]
    bottom = screen.get("bottom_lines") or screen.get("bottom") or []
    if isinstance(bottom, str):
        bottom = [bottom]
    footer_lines = [str(x) for x in bottom]
    footer = "  ".join(footer_lines)
    prompt = str(screen.get("prompt_text") or "")
    if isinstance(overlay, dict):
        if overlay.get("secret"):
            prompt = "[hidden input]"
        elif overlay.get("value"):
            prompt = str(overlay.get("value"))
        elif overlay.get("prompt") and not prompt:
            prompt = str(overlay.get("prompt"))
    footer_text = " ".join(line for line in footer_lines if line.strip())
    footer_text = re.sub(r"\s+", " ", footer_text).strip()
    context_match = re.search(r"context:[^\s]+(?:\s+wells)?", footer_text)
    chips = []
    if context_match:
        chips.append(context_match.group(0))
        footer_text = re.sub(r"\s+", " ", footer_text.replace(
            context_match.group(0), "")).strip()
    if len(footer_text) > width:
        footer_text = re.sub(r"^(run:\S+)\s+\[[^\]]+\]", r"\1", footer_text)
    footer = footer_text
    if sub_right:
        chips.append(sub_right)
    if screen.get("fullscreen"):
        chips.append("fullscreen")
    return render_shell(
        header=header, transcript=transcript, width=width, height=height,
        prompt_text=prompt, chips=chips,
        hint="Enter preview/send · Alt+Enter newline · Tab accept · Esc clear · / commands · : palette · Ctrl-C quit",
        footer=footer, tail=False,
    )


def _overlay(lines: List[str], overlay: Mapping[str, Any], width: int, height: int,
             color: bool = False) -> List[str]:
    modal_w = min(max(30, width - 6), 76, width)
    modal_h = min(max(6, min(len(list(overlay.get("lines") or [])) + 4, height - 2)),
                  height, 18)
    title = str(overlay.get("title") or "Dialog")
    modal = draw_pane(title, list(overlay.get("lines") or []), modal_w, modal_h,
                      focused=True, color=color, tone="accent")
    top = max(0, (height - modal_h) // 2)
    left = max(0, (width - modal_w) // 2)
    out = list(lines)
    for idx, row in enumerate(modal):
        y = top + idx
        if y >= height:
            break
        base = out[y]
        # Slice by display cells using a simple rebuild.
        prefix = clip_cells(_plain_slice(base, 0, left), left, ellipsis="")
        suffix = _plain_slice(base, left + modal_w, width - left - modal_w)
        out[y] = pad_cells(prefix, left) + pad_cells(row, modal_w) + suffix
        out[y] = pad_cells(out[y], width)
    return out


def _plain_slice(line: str, start: int, width: int) -> str:
    """Slice a rendered line by display cells (escapes already absent here)."""
    if width <= 0:
        return ""
    out = []
    pos = 0
    used = 0
    for ch in str(line):
        w = char_width(ch)
        if pos >= start:
            if used + w > width:
                break
            out.append(ch)
            used += w
        pos += w
    return "".join(out)


def screen_text(screen: Mapping[str, Any], width: int, height: int,
                inspector_toggle: bool = False) -> str:
    return "\n".join(render_screen(screen, width, height, color=False,
                                   inspector_toggle=inspector_toggle))
