#!/usr/bin/env python3
"""PeerForge Adverge — stdlib native shell (PART 319 §319.7).

A real desktop window, not a browser tab: Tk renders the same information
architecture as the web shell from the same contract
(`native-gui/nav_contract.tsv`), which is generated from `nav.js`. There is no
second declaration of the five destinations anywhere in this file — it reads the
contract and lays out what the contract says.

Two halves, so each can be checked where it belongs:

    layout_plan(text)   pure: contract text -> the widget plan. Testable with no
                        display, and asserted against the real contract.
    run(plan)           Tk: builds the window from the plan. Returns a typed
                        refusal when there is no display, because a GUI that
                        crashes on a headless host is a GUI nobody can script.

This is the dependency-free native path. `native-gui/window/` is the Tauri
binding, which needs system WebKit development packages; see
`scripts/native_deps.sh`.
"""

from __future__ import annotations

import json
import os
import sys
import webbrowser
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "native-gui/nav_contract.tsv"

APP_TITLE = "PeerForge Adverge"
GEOMETRY = "1440x900"
# The window's status row is a claim about the workspace, so its defaults claim
# nothing: "run: idle" was printed whether or not a run existed, and "agents: —"
# was never read from anywhere (PART 342). `live_facts()` replaces these with
# what the workspace holds; when it cannot read, the words say so.
STATUS_FACTS = ("run: unknown", "workspace: unknown", "research: unknown")

# Dark theme mirroring the web shell's tokens (gui/frontend/theme.css). The
# native window is the same instrument in the same palette; the hex literals
# are repeated here because Tk cannot read CSS custom properties, and a native
# window that drifts from the web surface is a second design to regress.
THEME = {
    "bg": "#0b1421",
    "surface": "#0f1826",
    "surface_2": "#172131",
    "border": "#293548",
    "text": "#e2e8f0",
    "muted": "#94a3b8",
    "accent": "#38bdf8",
    "accent_ink": "#0b1421",
    "ok": "#4dd4a8",
    "warn": "#e8a55c",
    "alert": "#e8736e",
    "info": "#38bdf8",
}

# A status fact like "health: warn" carries a tone; the row is tinted with it so
# a failing check is visible before it is read — the native twin of the web
# shell's field ring. The lookup is pure so it can be tested without a display.
# The window's type ramp (PART 358 §358.25). Tk takes font tuples, so the steps
# are named once here instead of being typed at each call site: the web shell's
# five-step ramp collapses to four in a desktop window (there is no 21 px
# display title), and a call site that wants a different size has to say so.
# The micro step is 9, not 7: 7 points rendered the vitals' uppercase labels
# below the project's 9-point text floor, so the one role that exists to be read
# at a glance was the smallest type on screen.
MONO = "DejaVu Sans Mono"
FONT_MICRO = (MONO, -9)
FONT_BODY = (MONO, -11)
FONT_LABEL = (MONO, -12)
FONT_TITLE = (MONO, -15, "bold")
FONT_VALUE = (MONO, -13, "bold")

TONE = {"ok": "ok", "warn": "warn", "fail": "alert", "failed": "alert",
        "alert": "alert", "error": "alert", "missing": "alert", "info": "info",
        "halted": "alert", "refused": "alert", "degraded": "warn", "stale": "warn"}


def tone_for(fact: str) -> str:
    """Return the theme key for a status fact's tone, or "muted" when the fact
    carries no health signal. Colour is never the only label: the fact text is
    still printed, and the tone only picks the colour it is printed in."""
    text = (fact or "").lower()
    for word, tone in TONE.items():
        if word in text:
            return tone
    # The same vocabulary the web reducer uses (`_tone_for_state` in
    # gui/backend/vitals.py): the native row and the header band must never
    # disagree about whether "done" is green.
    for good in ("ok", "complete", "completed", "measured", "present", "done",
                 "verified", "pass", "ready"):
        if good in text:
            return "ok"
    return "muted"


#: The header vitals row (PART 358 §358.9) — the native twin of the web band.
#: Each destination names the local files its cells are read from, so the row is
#: a measurement or the words "not measured" and never a zero it invented. The
#: web band reads /api/v3/vitals; there is no server in a native window, so the
#: same facts are read from the same files the server would have read.
VITALS_FIELDS = {
    "research": ("phase", "round", "records", "refutation", "sources"),
    "runs": ("phase", "round", "records", "refutation", "recorded"),
    "library": ("sources", "bytes", "kinds", "pages"),
    "observatory": ("readings", "adapters", "ladder", "sessions"),
    "settings": ("providers", "enabled", "keys"),
}


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _newest_session(base: Path) -> dict:
    if not (base / "tasks").is_dir():
        return {}
    sessions = sorted((base / "tasks").glob("*/research_session.json"),
                      key=lambda p: p.stat().st_mtime, reverse=True)
    return _read_json(sessions[0]) if sessions else {}


def _trace_rows(base: Path) -> list:
    if not (base / "tasks").is_dir():
        return []
    traces = [p for p in (base / "tasks").glob("*/retrieval_trace.jsonl") if p.is_file()]
    if not traces:
        return []
    rows = []
    try:
        with max(traces, key=lambda p: p.stat().st_mtime).open("r", encoding="utf-8") as handle:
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
        return []
    return rows


def runtime_status_line(root: Path | None = None):
    """(line, live) for the newest run's runtime log, or (None, 0) when unreadable.

    The window reads the same append-only ``tasks/<id>/runtime/events.jsonl`` the
    console route replays (PART 490 §490.7): a native status row that reported a
    run it did not read would be worse than one that says it cannot read it, so
    an unavailable module/log returns ``(None, 0)`` and the cell says
    "not measured".
    """
    base = Path(root) if root is not None else ROOT
    try:
        if str(base) not in sys.path:
            sys.path.insert(0, str(base))
        from adverge.orchestration.runtime import (snapshot_from_events,
                                                  status_line_from_events)
        logs = sorted((base / "tasks").glob("*/runtime/events.jsonl"),
                      key=lambda path: path.stat().st_mtime, reverse=True)
        if not logs:
            return "idle", 0
        events = logs[0]
        return status_line_from_events(events), int(
            snapshot_from_events(events).get("live") or 0)
    except Exception:  # noqa: BLE001 - a status cell must never break the window
        return None, 0


def vitals_facts(root: Path | None = None, destination: str = "research") -> List[tuple]:
    """(label, value, tone) per cell for one destination. Pure, testable, no Tk.

    A field that cannot be read becomes the word "not measured" with the
    `unknown` tone, which the theme paints muted. That is the same rule the web
    band keeps, and it is the reason this function returns tuples rather than a
    formatted string: the tone has to stay attached to the fact.
    """
    base = Path(root) if root is not None else ROOT
    session = _newest_session(base)
    shelf = _read_json(base / "references" / "index.json")
    items = shelf.get("items") if isinstance(shelf.get("items"), dict) else {}
    rows = _trace_rows(base)
    adapters = {str(row.get("adapter") or "?") for row in rows}

    def measured(value, label, tone="muted"):
        if value is None or value == "":
            return (label, "not measured", "unknown")
        # `records` and `conflicts` are lists of evidence rows, not counters: the
        # session file stores the rows and the web route reduces them with len().
        # Printing the list here was a 2.2 MB status cell — the defect this
        # comment exists to keep fixed.
        if isinstance(value, (list, tuple, dict)):
            value = len(value)
        return (label, str(value), tone)

    facts: List[tuple] = []
    for name in VITALS_FIELDS.get(destination, ()):
        if name == "phase":
            phase = session.get("phase")
            facts.append((name, str(phase) if phase else "not measured",
                          tone_for(str(phase or ""))))
        elif name == "round":
            # The session file is written per round; the newest session is the
            # round, and `round` itself is not a stored key.
            facts.append(measured(session.get("round") or session.get("rounds"), name))
        elif name == "records":
            facts.append(measured(session.get("records"), name))
        elif name == "refutation":
            ref = session.get("refutation")
            facts.append((name, str(ref) if ref else "not measured",
                          tone_for(str(ref or ""))))
        elif name == "recorded":
            # A recorded run is a `tasks/<id>/result.json`; a session file alone
            # is a run that never wrote a result, which is a different fact.
            count = len(list((base / "tasks").glob("*/result.json"))) \
                if (base / "tasks").is_dir() else None
            facts.append(measured(count, name, "warn" if not count else "muted"))
        elif name == "sources":
            facts.append(measured(len(items),
                                  name, "warn" if not items else "muted"))
        elif name == "bytes":
            total = 0
            for key in items:
                size = items[key].get("bytes") if isinstance(items[key], dict) else None
                if isinstance(size, (int, float)):
                    total += int(size)
            facts.append((name, "%.1f MiB" % (total / 1048576.0) if total else "not measured",
                          "muted" if total else "unknown"))
        elif name == "kinds":
            kinds = {items[k].get("kind") for k in items if isinstance(items[k], dict)}
            kinds.discard(None)
            facts.append(measured(len(kinds), name))
        elif name == "pages":
            docs = [p for p in (base / "docs").rglob("*.md")] if (base / "docs").is_dir() else []
            facts.append(measured(len(docs), name))
        elif name == "readings":
            facts.append(measured(len(rows), name,
                                  "warn" if not rows else "muted"))
        elif name == "adapters":
            facts.append(measured(len(adapters), name))
        elif name == "ladder":
            graded = session.get("records")
            facts.append(measured(graded, name))
        elif name == "sessions":
            count = len(list((base / "tasks").glob("*/research_session.json"))) \
                if (base / "tasks").is_dir() else 0
            facts.append(measured(count, name))
        elif name in ("providers", "enabled", "keys"):
            # The engine's own matrix record, not a second file: `agent_matrix`
            # holds the cells, and its `enabled` flag is the matrix's state.
            matrix = _read_json(base / "adverge" / "config.json").get("agent_matrix") or {}
            cells = matrix.get("cells") if isinstance(matrix, dict) else None
            if not isinstance(cells, dict) or cells is None:
                facts.append((name, "not measured", "unknown"))
            elif name == "providers":
                facts.append(measured(len(cells), name))
            elif name == "enabled":
                live = [c for c in cells.values() if isinstance(c, dict) and c.get("enabled")]
                facts.append(measured(len(live), name, "ok" if live else "warn"))
            else:
                present = [c for c in cells.values()
                           if isinstance(c, dict) and c.get("key_present") is True]
                facts.append(measured(len(present), name, "ok" if present else "warn"))
    # The live runtime unit (PART 490 §490.7): the native twin of the console's
    # quiet chip — one cell, details on demand in the inspector row.
    line, live = runtime_status_line(base)
    if line is None:
        facts.append(("runtime", "not measured", "unknown"))
    else:
        facts.append(("runtime", line, "ok" if live else "muted"))
    return facts


def read_contract(path: Path | None = None) -> str:
    target = Path(path) if path is not None else CONTRACT
    return target.read_text(encoding="utf-8")


def live_facts(root: Path | None = None) -> List[str]:
    """The status row's facts, read from the workspace.

    No server, no network: the newest `tasks/*/research_session.json` carries
    the phase, round and refutation of the last run, and the shelf file carries
    the source count. Anything unreadable stays `unknown` rather than guessing a
    number — a native window that reports a run it did not read is worse than a
    window that says it cannot read.
    """
    base = Path(root) if root is not None else ROOT
    facts: List[str] = []

    sessions = sorted((base / "tasks").glob("*/research_session.json"),
                      key=lambda p: p.stat().st_mtime, reverse=True) if (base / "tasks").is_dir() else []
    if not sessions:
        facts.append("run: no session")
    else:
        try:
            state = json.loads(sessions[0].read_text(encoding="utf-8"))
            facts.append("run: %s" % (state.get("phase") or "unknown"))
            facts.append("refutation: %s" % (state.get("refutation") or "not_run"))
            # The panel says "not measured (no declared price)" for a zero
            # accumulator; the session records whether a price was ever declared,
            # so the native row can say the same thing without recomputing it.
            measured = state.get("budget_measured")
            if measured is True:
                facts.append("spend: measured")
            elif measured is False:
                facts.append("spend: not measured (no declared price)")
        except (OSError, ValueError):
            facts.append("run: unreadable session")

    # The shelf keeps its records in `<root>/index.json` under "items"
    # (adverge/references/curated.py); the count is the number of curated
    # sources the research loop would read.
    shelf = base / "references" / "index.json"
    try:
        data = json.loads(shelf.read_text(encoding="utf-8"))
        items = data.get("items") if isinstance(data, dict) else None
        facts.append("sources: %d" % len(items) if isinstance(items, dict) else "sources: unknown")
    except FileNotFoundError:
        # No shelf file is an empty shelf, which is what `peerforge refs list`
        # says in the same state; it is not an unreadable measurement.
        facts.append("sources: 0")
    except (OSError, ValueError):
        facts.append("sources: unknown")

    facts.append("workspace: %s" % (base / "tasks").name)
    return facts


def layout_plan(text: str, facts: List[str] | None = None) -> Dict[str, object]:
    """Turn the contract into the widget plan. Pure; raises on a broken contract."""
    destinations: List[Dict[str, object]] = []
    by_id: Dict[str, Dict[str, object]] = {}
    owners: Dict[str, str] = {}
    rail: List[tuple] = []
    # PART 358 §358.22: the integration graph and the placement taxonomy travel
    # with the contract, so the native inspector can name what a surface reads
    # instead of pointing at another file.
    feeds: Dict[str, Dict[str, List[str]]] = {}
    placement: Dict[str, Dict[str, str]] = {}

    for number, raw in enumerate(str(text or "").splitlines(), 1):
        line = raw.rstrip("\r")
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split("\t")
        kind = fields[0]
        if kind == "dest" and len(fields) == 5:
            row = {"id": fields[1], "label": fields[2], "path": fields[3],
                   "icon": fields[4], "rail": []}
            by_id[fields[1]] = row
            destinations.append(row)
        elif kind == "panel" and len(fields) == 3:
            owners[fields[1]] = fields[2]
        elif kind == "rail" and len(fields) == 3:
            rail.append((fields[1], fields[2]))
        elif kind == "feed" and len(fields) == 4:
            if fields[3] not in ("in", "out"):
                raise ValueError("line %d: feed direction %r is not in or out"
                                 % (number, fields[3]))
            entry = feeds.setdefault(fields[1], {"in": [], "out": []})
            entry[fields[3]].append(fields[2])
        elif kind == "place" and len(fields) == 4:
            mode = fields[2]
            if mode not in ("standalone", "nested", "grouped"):
                raise ValueError("line %d: placement mode %r is not a mode" % (number, mode))
            placement[fields[1]] = {"mode": mode, "parent": fields[3]}
        else:
            raise ValueError("line %d: unrecognised contract record %r" % (number, kind))

    if len(destinations) != 5:
        raise ValueError("expected 5 destinations, found %d" % len(destinations))

    for destination, panel in rail:
        row = by_id.get(destination)
        if row is None:
            raise ValueError("rail entry names unknown destination %r" % (destination,))
        if owners.get(panel) != destination:
            raise ValueError("rail panel %r is owned by %r, not %r"
                             % (panel, owners.get(panel), destination))
        row["rail"].append(panel)

    empty = [row["id"] for row in destinations if not row["rail"]]
    if empty:
        raise ValueError("destinations without a rail: %s" % ", ".join(empty))

    # The graph must name panels this contract maps, or a link in the inspector
    # leads nowhere. Checked here because the contract is the only authority the
    # window has.
    for panel, entry in feeds.items():
        if panel not in owners:
            raise ValueError("feed names unmapped panel %r" % panel)
        for other in entry["in"] + entry["out"]:
            if other not in owners:
                raise ValueError("feed %r names unmapped panel %r" % (panel, other))
    for panel, entry in placement.items():
        if panel not in owners:
            raise ValueError("place names unmapped panel %r" % panel)
        parent = entry["parent"]
        if entry["mode"] == "nested":
            if not parent or parent not in placement:
                raise ValueError("nested panel %r names unknown parent %r" % (panel, parent))
        elif parent:
            raise ValueError("%s panel %r carries a parent" % (entry["mode"], panel))

    return {
        "title": APP_TITLE,
        "geometry": GEOMETRY,
        "destinations": destinations,
        "panels": len(owners),
        "feeds": feeds,
        "placement": placement,
        "status": list(facts) if facts else list(STATUS_FACTS),
        "footer": "Source: nav_contract.tsv, generated from gui/frontend/nav.js",
    }


def run(plan: Dict[str, object], selector: str = "research") -> Dict[str, object]:
    """Open the window. Without a display, return a typed refusal instead of raising."""
    if not os.environ.get("DISPLAY") and os.name == "posix":
        return {"ok": False, "reason": "no_display",
                "detail": "set DISPLAY, or run under a display server; the layout "
                          "plan is still valid and tested"}
    try:
        import tkinter as tk
        from tkinter import ttk
    except ImportError as exc:  # pragma: no cover - Tk is stdlib, but not always built
        return {"ok": False, "reason": "no_tkinter", "detail": str(exc)}

    destinations = plan.get("destinations") or []
    root = tk.Tk()
    root.title(str(plan.get("title") or APP_TITLE))
    root.geometry(str(plan.get("geometry") or GEOMETRY))
    root.configure(bg=THEME["bg"])

    # ttk needs a theme that honours background/foreground; "clam" does, and
    # the map recolours the pressed/active states so a hover reads as the
    # accent the web shell uses for its active destination.
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("TButton", background=THEME["surface_2"],
                    foreground=THEME["text"], borderwidth=0, focusthickness=0,
                    focuscolor=THEME["surface_2"], padding=(10, 4))
    style.map("TButton",
              background=[("active", THEME["accent"]), ("pressed", THEME["accent"])],
              foreground=[("active", THEME["accent_ink"]),
                          ("pressed", THEME["accent_ink"])])

    header = tk.Frame(root, bg=THEME["surface"], height=40)
    header.pack(side="top", fill="x")
    header.pack_propagate(False)
    tk.Label(header, text=APP_TITLE, bg=THEME["surface"], fg=THEME["text"],
             font=FONT_TITLE).pack(side="left", padx=10)

    # PART 358 §358.9: the vitals row. The web band's native twin — one cell per
    # fact, micro-label above a value, the cell's left edge painted with the
    # fact's tone. The tone is a cue, never the label: every cell still prints
    # its word and its number.
    vitals = tk.Frame(root, bg=THEME["surface"], height=52)
    vitals.pack(side="top", fill="x")
    vitals.pack_propagate(False)

    body = tk.Frame(root, bg=THEME["bg"])
    body.pack(side="top", fill="both", expand=True)
    rail = tk.Listbox(body, width=28, exportselection=False,
                      bg=THEME["surface"], fg=THEME["text"],
                      selectbackground=THEME["accent"],
                      selectforeground=THEME["accent_ink"],
                      highlightthickness=0, borderwidth=0, relief="flat",
                      font=FONT_LABEL)
    rail.pack(side="left", fill="y", padx=(0, 1), pady=1)
    main = tk.Text(body, wrap="word", bg=THEME["surface_2"], fg=THEME["text"],
                   insertbackground=THEME["text"], highlightthickness=0,
                   borderwidth=0, relief="flat", padx=12, pady=12,
                   font=FONT_LABEL)
    main.pack(side="left", fill="both", expand=True)

    # The inspector: facts about the selected surface, not a second copy of the
    # rail. The web shell's third column; a native window with two panes was the
    # one structural difference between the two shells.
    inspector = tk.Frame(body, bg=THEME["surface"], width=260)
    inspector.pack(side="right", fill="y", padx=(1, 0), pady=1)
    inspector.pack_propagate(False)
    inspector_text = tk.Text(inspector, wrap="word", bg=THEME["surface"],
                             fg=THEME["text"], highlightthickness=0,
                             borderwidth=0, relief="flat", padx=10, pady=10,
                             font=FONT_BODY, width=30)
    inspector_text.pack(fill="both", expand=True)

    state = {"destination": selector, "panel": None}

    def paint_vitals(destination_id: str) -> None:
        for child in vitals.winfo_children():
            child.destroy()
        for label, value, tone in vitals_facts(ROOT, destination_id):
            colour = THEME.get(tone if tone in THEME else "muted", THEME["muted"])
            cell = tk.Frame(vitals, bg=THEME["surface"],
                            highlightbackground=colour, highlightthickness=1)
            cell.pack(side="left", fill="y", padx=(6, 0), pady=4)
            tk.Label(cell, text=label.upper(), bg=THEME["surface"],
                     fg=THEME["muted"], font=FONT_MICRO).pack(
                         anchor="w", padx=6, pady=(1, 0))
            tk.Label(cell, text=value, bg=THEME["surface"], fg=colour,
                     font=FONT_VALUE).pack(anchor="w", padx=6)

    def paint_inspector(current, panel) -> None:
        inspector_text.delete("1.0", "end")
        inspector_text.insert("end", "INSPECTOR\n")
        inspector_text.insert("end", "destination  %s\n" % current["id"])
        inspector_text.insert("end", "surface      %s\n" % (panel or "—"))
        inspector_text.insert("end", "route        %s\n" % current["path"])
        inspector_text.insert("end", "panels       %d\n\n"
                              % len(current["rail"]))
        inspector_text.insert("end", "WORKSPACE FACTS\n")
        for fact in plan.get("status") or []:
            tone = tone_for(fact)
            tag = "insp-" + tone
            inspector_text.tag_configure(tag, foreground=THEME.get(tone, THEME["text"]))
            inspector_text.insert("end", "  %s\n" % fact, (tag,))
        # The integration graph and the placement mode travel in the contract,
        # exported from nav.js, so the window reads the same declaration the web
        # shell prints instead of pointing at another file (PART 358 §358.22).
        place = (plan.get("placement") or {}).get(panel or "", {})
        if place:
            inspector_text.insert("end", "\nPLACEMENT\n")
            inspector_text.insert("end", "  mode    %s\n" % place.get("mode", "grouped"))
            if place.get("parent"):
                inspector_text.insert("end", "  section of %s\n" % place["parent"])
        edges = (plan.get("feeds") or {}).get(panel or "", {}) if panel else {}
        inspector_text.insert("end", "\nFEEDS IN\n")
        upstream = edges.get("in") or []
        if not upstream:
            inspector_text.insert("end", "  reads nothing — a root surface\n")
        for other in upstream:
            inspector_text.insert("end", "  <- %s\n" % other)
        inspector_text.insert("end", "\nFEEDS OUT\n")
        downstream = edges.get("out") or []
        if not downstream:
            inspector_text.insert("end", "  nothing consumes it\n")
        for other in downstream:
            inspector_text.insert("end", "  -> %s\n" % other)

    def render_rail() -> None:
        rail.delete(0, "end")
        current = next((row for row in destinations if row["id"] == state["destination"]),
                       destinations[0] if destinations else None)
        if current is None:
            return
        for panel in current["rail"]:
            # Listbox has no internal padding; without this the label sits on
            # the window edge and reads as clipped in a window capture.
            rail.insert("end", "  %s" % panel)
        main.delete("1.0", "end")
        main.insert("end", "%s — %s\n\n" % (current["label"], current["path"]))
        facts = plan.get("status") or []
        if facts:
            main.insert("end", "workspace facts\n")
            for fact in facts:
                # A tinted tag marks the tone; the word is always printed too,
                # so colour alone is never the label.
                tone = tone_for(fact)
                tag = "tone-" + tone
                main.tag_configure(tag, foreground=THEME.get(tone, THEME["text"]))
                main.insert("end", "  %s\n" % fact, (tag,))
            main.insert("end", "\n")
        main.insert("end", "%d panel%s in this rail:\n" %
                    (len(current["rail"]), "" if len(current["rail"]) == 1 else "s"))
        for panel in current["rail"]:
            main.insert("end", "  %s\n" % panel)
        main.insert("end", "\nNavigation shell — this window lists the same "
                           "destinations and recorded facts as the console; it "
                           "does not render the panels. Open the console at %s "
                           "to use them.\n" % current["path"])
        paint_vitals(state["destination"])
        paint_inspector(current, state["panel"])

    def on_rail(_event=None) -> None:
        selection = rail.curselection()
        current = next((row for row in destinations if row["id"] == state["destination"]),
                       destinations[0] if destinations else None)
        if not selection or current is None:
            return
        state["panel"] = current["rail"][selection[0]]
        paint_inspector(current, state["panel"])

    rail.bind("<<ListboxSelect>>", on_rail)

    def select(destination_id: str) -> None:
        state["destination"] = destination_id
        state["panel"] = None
        status_destination.config(text="destination: " + destination_id)
        render_rail()

    for destination in destinations:
        button = ttk.Button(header, text="%s %s" % (destination["icon"],
                                                    destination["label"]),
                            command=lambda d=destination["id"]: select(d))
        button.pack(side="left", padx=2, pady=4)

    console_url = str(plan.get("console_url") or "http://127.0.0.1:8593/")
    ttk.Button(header, text="Open console", command=lambda: webbrowser.open(console_url)).pack(
        side="right", padx=6, pady=4)

    status = tk.Frame(root, bg=THEME["surface_2"], height=28)
    status.pack(side="bottom", fill="x")
    status.pack_propagate(False)
    status_destination = tk.Label(status, text="destination: " + selector,
                                  bg=THEME["surface_2"], fg=THEME["muted"])
    status_destination.pack(side="left", padx=(10, 4))
    for fact in (plan.get("status") or [])[:-1]:
        tk.Label(status, text=" · " + fact, bg=THEME["surface_2"],
                 fg=THEME.get(tone_for(fact), THEME["muted"])).pack(side="left")

    render_rail()

    # The console chip polls every 3 s; the native row repaints only when the
    # runtime line actually changes, so a quiet run does not flicker the vitals.
    last_runtime = {"line": runtime_status_line(ROOT)[0]}

    def refresh_runtime() -> None:
        try:
            line, _live = runtime_status_line(ROOT)
            if line != last_runtime["line"]:
                last_runtime["line"] = line
                paint_vitals(state["destination"])
                render_rail()
        finally:
            root.after(3000, refresh_runtime)

    root.after(3000, refresh_runtime)
    root.mainloop()
    return {"ok": True, "destination": state["destination"]}


def main(argv: List[str] | None = None) -> int:
    # `main()` from the command line must see the arguments: defaulting to an empty
    # list made `--plan` invisible and sent every invocation down the window path.
    args = list(argv if argv is not None else sys.argv[1:])
    # The first positional is a contract path only when it is not a flag; passing
    # `--plan` used to be read as a filename and produced a contract error.
    positional = [arg for arg in args if not arg.startswith("-")]
    contract_path = Path(positional[0]) if positional else None
    try:
        plan = layout_plan(read_contract(contract_path), live_facts())
    except (OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "reason": "contract", "detail": str(exc)}))
        return 1
    if "--plan" in args:
        print(json.dumps(plan, indent=2, sort_keys=True))
        return 0
    result = run(plan)
    print(json.dumps(result))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
