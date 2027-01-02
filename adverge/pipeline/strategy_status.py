"""Read-only Strategy / Publication Co-Lead status for CLI and TUI surfaces.

This module never writes task state, never calls a model, and never publishes.
It reads the backend two-lead artifacts beside a task:

    strategy_lead.json      final approval / hold record
    strategy_charter.json   charter and stopping conditions fixed before dispatch
    strategy_mailbox.jsonl  append-only two-way mailbox
    repair_lineage.json     owning-stage repair lineage

The CLI and TUI panel both render the same normalized snapshot.  Missing
artifacts are reported honestly as unavailable; no placeholder verdict is
invented.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import textwrap
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

SCHEMA = "adverge.strategy_status/1"
LEAD_FILE = "strategy_lead.json"
CHARTER_FILE = "strategy_charter.json"
MAILBOX_FILE = "strategy_mailbox.jsonl"
LINEAGE_FILE = "repair_lineage.json"
GATE_FILE = "adversarial_review.json"
ARTIFACT_NAMES = (LEAD_FILE, CHARTER_FILE, MAILBOX_FILE, LINEAGE_FILE)


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    try:
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    rows.append(row)
    except OSError:
        pass
    return rows


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _list(value: Any) -> List[Any]:
    return list(value) if isinstance(value, list) else []


def _text(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def _path_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _task_id_from(path: Path, artifacts: Mapping[str, Any]) -> str:
    for source in (artifacts.get("lead"), artifacts.get("charter")):
        if isinstance(source, Mapping) and source.get("task_id"):
            return _text(source.get("task_id"))
    return path.name


def load_status(task_dir: Path) -> Dict[str, Any]:
    """Read one task directory into a deterministic, JSON-safe snapshot."""
    root = Path(task_dir).expanduser()
    lead = _mapping(_read_json(root / LEAD_FILE))
    charter = _mapping(_read_json(root / CHARTER_FILE))
    mailbox = _read_jsonl(root / MAILBOX_FILE)
    lineage = _read_json(root / LINEAGE_FILE)
    gate = _mapping(_read_json(root / GATE_FILE))

    present = {
        "lead": bool(lead),
        "charter": bool(charter),
        "mailbox": bool(mailbox),
        "lineage": bool(lineage),
    }
    decision = _text(lead.get("decision")) or "unknown"
    status = _text(lead.get("status")) or ("unavailable" if not lead else "unknown")
    reasons = [_text(item) for item in _list(lead.get("reasons")) if _text(item)]
    artifact = _mapping(lead.get("artifact_check"))
    substantive = _mapping(lead.get("substantive_evidence"))
    final = _mapping(lead.get("final_verification"))
    charter_conditions = _mapping(charter.get("stopping_conditions"))

    summary = {
        "schema": SCHEMA,
        "found": any(present.values()),
        "complete": bool(lead) and bool(charter),
        "task_id": _task_id_from(root, {"lead": lead, "charter": charter}),
        "task_dir": str(root),
        "present": present,
        "decision": decision,
        "status": status,
        "approved": bool(lead.get("approved")) if lead else False,
        "gate_verdict": _text(lead.get("gate_verdict")) or _text(gate.get("verdict")),
        "gate_blocked": bool(gate.get("blocked")),
        "artifact_ok": bool(artifact.get("ok")) if artifact else False,
        "artifact_path": _path_text(artifact.get("path")),
        "artifact_sha256": _text(artifact.get("actual")),
        "artifact_reason": _text(artifact.get("reason")),
        "substantive_status": _text(substantive.get("status")),
        "substantive_ok": substantive.get("ok"),
        "substantive_reasons": [_text(item) for item in _list(substantive.get("reasons")) if _text(item)],
        "final_status": _text(final.get("status")),
        "final_applicable": final.get("applicable"),
        "final_blocked": bool(final.get("blocked")),
        "reasons": reasons,
        "recorded_at": _text(lead.get("recorded_at")),
        "charter_present": bool(charter),
        "charter_lead": _text(charter.get("lead")),
        "coordinator": _text(charter.get("coordinator")),
        "human_contact": _text(charter.get("human_contact")),
        "chartered_at": _text(charter.get("chartered_at")),
        "stopping_conditions": dict(charter_conditions),
        "mailbox_count": len(mailbox),
        "mailbox": mailbox,
        "lineage": lineage if isinstance(lineage, (dict, list)) else {},
        "gate": dict(gate),
    }
    # Compatibility aliases for callers that inspect raw lead fields.
    summary["mailbox_entries"] = mailbox
    return summary


def _walk_task_dirs(root: Path, max_depth: int = 4) -> Iterable[Path]:
    root = root.expanduser()
    if not root.is_dir():
        return
    base_parts = len(root.parts)
    for current, dirs, files in os.walk(root):
        path = Path(current)
        depth = len(path.parts) - base_parts
        if depth > max_depth:
            dirs[:] = []
            continue
        if any(name in files for name in ARTIFACT_NAMES):
            yield path
        # Avoid descending into known huge dependency trees.
        dirs[:] = [d for d in dirs if d not in {
            ".git", "node_modules", "site-packages", "__pycache__",
            "dist", "build", "releases", ".venv", "venv",
        }]


def _search_roots(extra: Sequence[str] = ()) -> List[Path]:
    roots: List[Path] = []
    env_dir = os.environ.get("PEERFORGE_STRATEGY_TASK_DIR", "").strip()
    if env_dir:
        roots.append(Path(env_dir))
    for key in ("ADVERGE_STATE_DIR", "PEERFORGE_STATE_DIR", "SUPERVISOR_PREP_STATE_DIR"):
        raw = os.environ.get(key, "").strip()
        if raw:
            base = Path(raw)
            roots.extend((base, base / "tasks", base / "workspace" / "tasks"))
    xdg = os.environ.get("XDG_STATE_HOME", "").strip()
    state_home = Path(xdg) if xdg else Path.home() / ".local" / "state"
    roots.extend([
        Path.cwd(),
        Path.cwd() / "tasks",
        Path.cwd() / "workspace" / "tasks",
        state_home / "peerforge",
        state_home / "peerforge" / "tasks",
        state_home / "peerforge-adverge-research" / "tasks",
        state_home / "peerforge-adverge-coding" / "tasks",
        state_home / "peerforge-job-search" / "tasks",
        state_home / "supervisor-prep" / "tasks",
        state_home / "study-prep" / "tasks",
        state_home / "peerforge" / "study-prep" / "tasks",
    ])
    for item in extra:
        if item:
            roots.append(Path(item).expanduser())
    seen: List[Path] = []
    unique: List[Path] = []
    for root in roots:
        try:
            key = root.resolve()
        except OSError:
            key = root
        if key in seen:
            continue
        seen.append(key)
        unique.append(root)
    return unique


def resolve_task_dir(
    *,
    task_dir: Optional[str] = None,
    task_id: Optional[str] = None,
    extra_roots: Sequence[str] = (),
) -> Optional[Path]:
    """Resolve an explicit task dir, a named task, or the newest task record."""
    if task_dir:
        path = Path(task_dir).expanduser()
        return path if path.exists() else None
    roots = _search_roots(extra_roots)
    if task_id:
        for root in roots:
            for candidate in (root / task_id, root / "tasks" / task_id):
                if candidate.exists() and any((candidate / name).is_file() for name in ARTIFACT_NAMES):
                    return candidate
        for root in roots:
            for candidate in _walk_task_dirs(root):
                if candidate.name == task_id:
                    return candidate
        return None
    candidates: List[Path] = []
    for root in roots:
        candidates.extend(_walk_task_dirs(root))
    if not candidates:
        return None

    def _mtime(path: Path) -> float:
        stamps = []
        for name in ARTIFACT_NAMES:
            try:
                stamps.append((path / name).stat().st_mtime)
            except OSError:
                pass
        return max(stamps) if stamps else 0.0

    return max(candidates, key=_mtime)


def _clip(text: str, width: int) -> str:
    text = str(text or "").replace("\t", "  ")
    if width <= 0:
        return text
    return textwrap.shorten(text, width=width, placeholder="…")


def render_lines(status: Mapping[str, Any], width: int = 100) -> List[str]:
    """Render a compact human-readable panel; no ANSI, safe for plain snapshots."""
    lines: List[str] = []
    lines.append("Strategy / Publication Co-Lead")
    lines.append(_clip("task: %s (%s)" % (status.get("task_id") or "-",
                                         status.get("task_dir") or "-"), width))
    lines.append("decision: %s   status: %s   approved: %s"
                 % (status.get("decision") or "unknown",
                    status.get("status") or "unavailable",
                    "yes" if status.get("approved") else "no"))
    present = status.get("present") if isinstance(status.get("present"), Mapping) else {}
    lines.append("artifacts: lead=%s charter=%s mailbox=%s lineage=%s"
                 % ("yes" if present.get("lead") else "no",
                    "yes" if present.get("charter") else "no",
                    "yes" if present.get("mailbox") else "no",
                    "yes" if present.get("lineage") else "no"))
    gate = status.get("gate_verdict") or "—"
    lines.append(_clip("gate: %s%s   recorded: %s"
                       % (gate, " (blocked)" if status.get("gate_blocked") else "",
                          status.get("recorded_at") or "—"), width))
    if status.get("artifact_ok"):
        lines.append(_clip("artifact: verified  sha256=%s" % status.get("artifact_sha256", ""), width))
    elif status.get("artifact_reason"):
        lines.append(_clip("artifact: not verified  %s" % status.get("artifact_reason"), width))
    else:
        lines.append("artifact: not verified")
    if status.get("substantive_status"):
        lines.append(_clip("evidence: %s%s" % (
            status.get("substantive_status"),
            (" · " + "; ".join(status.get("substantive_reasons") or []))
            if status.get("substantive_reasons") else ""), width))
    if status.get("final_status"):
        lines.append(_clip("final verification: %s%s" % (
            status.get("final_status"), " (blocked)" if status.get("final_blocked") else ""), width))
    reasons = status.get("reasons") or []
    if reasons:
        lines.append("reasons:")
        for reason in reasons:
            lines.append("  - " + _clip(str(reason), max(20, width - 4)))
    charter = status.get("charter_present")
    lines.append("charter: %s" % ("present" if charter else "absent"))
    if charter:
        lines.append(_clip("  lead=%s coordinator=%s chartered=%s" % (
            status.get("charter_lead") or "—",
            status.get("coordinator") or "—",
            status.get("chartered_at") or "—"), width))
        if status.get("human_contact"):
            lines.append(_clip("  human contact: %s" % status.get("human_contact"), width))
        conditions = status.get("stopping_conditions") or {}
        if isinstance(conditions, Mapping) and conditions:
            for key in sorted(conditions):
                value = conditions[key]
                if isinstance(value, (list, tuple)):
                    value = "; ".join(str(item) for item in value)
                lines.append(_clip("  stop %s: %s" % (key, value), width))
    entries = status.get("mailbox") or []
    lines.append("mailbox: %d entr%s" % (len(entries), "y" if len(entries) == 1 else "ies"))
    for row in entries[-5:]:
        if not isinstance(row, Mapping):
            continue
        lines.append(_clip("  %s  %s -> %s  %s  %s" % (
            row.get("ts") or row.get("at") or "—",
            row.get("sender") or "?",
            row.get("recipient") or "?",
            row.get("kind") or row.get("type") or "",
            row.get("message") or row.get("text") or ""), max(20, width - 2)))
    lineage = status.get("lineage")
    if isinstance(lineage, Mapping) and lineage:
        summary = []
        for key in ("status", "stop_reason", "rounds", "best_revision", "changed_stages"):
            if key in lineage:
                value = lineage[key]
                if isinstance(value, (list, tuple)):
                    value = ",".join(str(v) for v in value)
                summary.append("%s=%s" % (key, value))
        lines.append(_clip("repair lineage: %s" % (", ".join(summary) or "present"), width))
    elif isinstance(lineage, list) and lineage:
        lines.append("repair lineage: %d record%s" % (len(lineage), "" if len(lineage) == 1 else "s"))
    else:
        lines.append("repair lineage: absent")
    return [line.rstrip() for line in lines]


def render_text(status: Mapping[str, Any], width: int = 100) -> str:
    return "\n".join(render_lines(status, width=width)) + "\n"


def _run_panel_tui(lines: Sequence[str]) -> int:
    """Scrollable read-only curses panel; falls back to plain text off-TTY."""
    try:
        import curses
    except Exception:  # pragma: no cover - stdlib normally present
        sys.stdout.write("\n".join(lines) + "\n")
        return 0
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        sys.stdout.write("\n".join(lines) + "\n")
        return 0

    def _loop(stdscr: Any) -> None:
        try:
            curses.curs_set(0)
        except Exception:
            pass
        stdscr.nodelay(False)
        top = 0
        while True:
            height, width = stdscr.getmaxyx()
            body_h = max(1, height - 2)
            max_top = max(0, len(lines) - body_h)
            top = max(0, min(top, max_top))
            try:
                stdscr.erase()
            except Exception:
                pass
            title = " Strategy / Publication Co-Lead  (q quit · ↑/↓ scroll) "
            try:
                stdscr.addnstr(0, 0, title[:max(1, width - 1)], max(1, width - 1),
                               curses.A_BOLD)
            except Exception:
                pass
            for row, line in enumerate(lines[top:top + body_h], start=1):
                try:
                    stdscr.addnstr(row, 0, line[:max(1, width - 1)], max(1, width - 1))
                except Exception:
                    pass
            try:
                stdscr.refresh()
                key = stdscr.getch()
            except Exception:
                return
            if key in (ord("q"), 27):
                return
            if key in (curses.KEY_DOWN, ord("j")):
                top += 1
            elif key in (curses.KEY_UP, ord("k")):
                top = max(0, top - 1)
            elif key == curses.KEY_NPAGE or key == ord(" "):
                top += body_h
            elif key == curses.KEY_PPAGE:
                top = max(0, top - body_h)

    try:
        curses.wrapper(_loop)
    except Exception:
        sys.stdout.write("\n".join(lines) + "\n")
    return 0


def add_arguments(parser: argparse.ArgumentParser, *, include_json: bool = True) -> None:
    parser.add_argument("--task-dir", default=None, metavar="DIR",
                        help="task directory containing strategy_lead.json and related artifacts")
    parser.add_argument("--task-id", default=None, metavar="ID",
                        help="task id to resolve under known state/task roots")
    parser.add_argument("--search-root", action="append", default=[], metavar="DIR",
                        help="additional root to search for task artifacts (repeatable)")
    parser.add_argument("--width", type=int, default=100, help="text panel width")
    parser.add_argument("--tui", action="store_true",
                        help="open the scrollable terminal panel instead of printing")
    if include_json:
        parser.add_argument("--json", action="store_true",
                            help="emit the full snapshot as JSON")


def build_parser(prog: str = "strategy-status") -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=prog,
        description="Read-only Strategy / Publication Co-Lead status for a task.")
    add_arguments(parser)
    return parser


def _run(args: Any) -> int:
    task_dir = getattr(args, "task_dir", None)
    task_id = getattr(args, "task_id", None)
    extra_roots = list(getattr(args, "search_root", None) or [])
    resolved = resolve_task_dir(
        task_dir=task_dir, task_id=task_id, extra_roots=extra_roots)
    as_json = bool(getattr(args, "json", False))
    if resolved is None:
        message = "strategy lead: no task record found"
        if task_dir:
            message += " at %s" % task_dir
        if task_id:
            message += " for task %s" % task_id
        if as_json:
            print(json.dumps({"schema": SCHEMA, "found": False,
                              "task_id": task_id or "",
                              "task_dir": task_dir or "",
                              "status": "unavailable", "decision": "unknown"},
                             indent=2, sort_keys=True))
        else:
            print(message, file=sys.stderr)
        return 1
    status = load_status(resolved)
    width = max(40, int(getattr(args, "width", 100) or 100))
    if as_json:
        print(json.dumps(status, indent=2, sort_keys=True))
        return 0
    if getattr(args, "tui", False):
        return _run_panel_tui(render_lines(status, width=width))
    sys.stdout.write(render_text(status, width=width))
    return 0


def from_namespace(args: Any) -> int:
    """Run from an argparse namespace that used ``add_arguments``."""
    return _run(args)


def main(argv: Optional[Sequence[str]] = None, prog: str = "strategy-status") -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    args = build_parser(prog).parse_args(raw)
    return _run(args)


if __name__ == "__main__":
    raise SystemExit(main())
