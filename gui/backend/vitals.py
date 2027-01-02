#!/usr/bin/env python3
"""Workflow vitals and the trace timeline (PART 358 §358.2, §358.6).

The reference console puts the page's vital signs in the header and the
workflow's own event ledger in the middle pane: micro-label, tabular value,
tone. This module is the reader behind both, and it is deliberately two pure
reducers plus one root-picker — no timers, no globals, no network.

Two rules, the same two the rest of this console keeps:

  * a vital is a **measurement or "not measured"**. A payload that did not carry
    a field produces `None` in `value` and the word "not measured" in `text`;
    it never produces a zero, because a zero is a claim about the world.
  * the tone is derived from the fact, never assigned by the caller, and the
    word is always printed beside the colour. A red cell with no word is a
    puzzle, not a status.

`cells()` is the header strip, `timeline()` is the bucketed ledger, and
`adapters()` is the per-adapter table (the reference's JOBS table, keyed by the
adapter that did the work). All three take plain payloads and return plain
dicts, so every branch is testable without a server.
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

ROOT = Path(__file__).resolve().parents[2]

# The four tones the design system counts ("ok · warn · fail · info"), plus the
# two words that are not tones: "muted" for a number with no health meaning and
# "unknown" for a fact that was not measured. A missing measurement is not a
# failure — it is an absence, and it is toned as one.
TONE_UNKNOWN = "unknown"
TONE_MUTED = "muted"


def num(value: Any) -> Optional[float]:
    """A finite number, or None. Booleans are not numbers here."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and math.isfinite(float(value)):
        return float(value)
    return None


def nonneg(value: Any) -> Optional[float]:
    """A finite **non-negative** number, or None.

    A latency of -21 ms and a payload of -1 byte are not small measurements, they
    are not measurements: nothing takes negative time and nothing weighs a
    negative number of bytes. The reducer used `num()` for both, so one corrupt
    row moved an adapter's median below zero and the table printed it as if it
    had been observed.
    """
    measured = num(value)
    return measured if measured is not None and measured >= 0 else None


def cell(key: str, label: str, value: Any, unit: str = "", tone: str = "",
         source: str = "", href: str = "") -> Dict[str, Any]:
    """One header cell. `value` None means "not measured", never zero.

    An absent measurement outranks the caller's tone: a cell that reads
    "not measured" cannot also read green or amber, because those tones are
    claims *about* a reading and there is no reading to claim anything about.
    """
    measured = num(value)
    text = "not measured" if measured is None else _format(measured)
    if measured is None:
        resolved = TONE_UNKNOWN
    else:
        resolved = tone or TONE_MUTED
    return {
        "key": key,
        "label": label,
        "value": None if measured is None else measured,
        "text": text,
        "unit": unit if measured is not None else "",
        "tone": resolved,
        "source": source,
        "href": href,
        "kind": "number",
    }


def word_cell(key: str, label: str, value: Any, tone: str = "", source: str = "",
              href: str = "") -> Dict[str, Any]:
    """A cell whose reading is a word, not a number — `phase: completed`.

    The reference's `RUN STATUS idle` cell is this shape. A word is never
    formatted as a number and never toned as one: its tone comes from the word's
    own state vocabulary, and an absent word reads "not measured" like any other
    absence.
    """
    present = value not in (None, "")
    derived = _tone_for_state(value) if present else TONE_UNKNOWN
    return {
        "key": key,
        "label": label,
        "value": value if present else None,
        "text": str(value) if present else "not measured",
        "unit": "",
        "tone": tone or (TONE_MUTED if derived == TONE_UNKNOWN and present else derived),
        "source": source,
        "href": href,
        "kind": "word",
    }


def _format(value: float) -> str:
    """Tabular-numeral formatting.

    Under a hundred, one decimal is kept (a rate of 10.5 % is not a rate of
    10 %); at a hundred and above the decimal is noise on a cell that has 92 px
    to print it. A trailing `.0` is always dropped, so a count reads as a count.
    """
    if abs(value) >= 100:
        # Group the digits: `1000000000000 ms` is a wall, `1,000,000,000,000 ms`
        # is the same measurement rendered so a reader can see its magnitude.
        return "{:,}".format(int(round(value)))
    text = ("%.1f" % value)
    return text[:-2] if text.endswith(".0") else text


def _payload(value: Any) -> Dict[str, Any]:
    """Unwrap the router envelope exactly once."""
    if isinstance(value, dict) and isinstance(value.get("payload"), dict):
        return value["payload"]
    return value if isinstance(value, dict) else {}


def _tone_for_state(state: Any) -> str:
    word = str(state or "").lower()
    if word in ("ok", "done", "completed", "measured", "present", "verified", "pass"):
        return "ok"
    if word in ("warn", "warning", "degraded", "stale", "partial"):
        return "warn"
    if word in ("fail", "failed", "error", "halted", "refused", "missing"):
        return "fail"
    if word in ("info", "not_run", "idle", "pending", "queued"):
        return "info"
    return TONE_UNKNOWN


# ─────────────────────────────────────────────────────────────── header strip

#: One line per destination: the six facts a reader needs while working there.
#: `href` is the panel that owns the number, so the strip is a navigation as
#: well as a readout — the reference's header cells behave the same way.
def cells(destination: str, payloads: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The header vitals for one destination. Pure; tolerant of missing data."""
    reader = _READERS.get(destination)
    if reader is None:
        return []
    return [c for c in reader(payloads) if c]


def _research(payloads: Dict[str, Any]) -> List[Dict[str, Any]]:
    p = _payload(payloads.get("research"))
    # The header is the at-a-glance band, not the metrics dashboard. Spend,
    # depth, fetch ceiling and pattern counts all have an owner in Observatory;
    # repeating them above every research page is the information overload the
    # 2026-12-11 UX pass removed. Four run facts remain: what the run is doing,
    # its round, its records, and whether refutation ran.
    return [
        word_cell("phase", "phase", p.get("phase"), source="/api/v3/research/status"),
        cell("round", "round", p.get("round"), source="/api/v3/research/status"),
        cell("records", "records", p.get("records"), source="/api/v3/research/status"),
        word_cell("refutation", "refutation", p.get("refutation"),
                  source="/api/v3/research/status"),
    ]


def _runs(payloads: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The Runs strip: a recorded run if there is one, else the live session.

    No `tasks/<id>/result.json` is a workspace with no completed run record — a
    real state, not a broken read. The research session file is still the only
    thing that knows a run is in flight, so the strip reads it for phase, round
    and records and labels the source accordingly; the cost cells stay "not
    measured", because a usage block nobody wrote is not a zero.
    """
    p = _payload(payloads.get("runs"))
    run = p.get("last_run") or {}
    if run:
        usage = run.get("usage") or {}
        return [
            word_cell("run", "last run", run.get("status"), source="/api/v3/runs/status"),
            cell("exit", "exit", run.get("exit_code"), source="/api/v3/runs/status"),
            cell("tokens", "tokens",
                 (num(usage.get("tokens_in")) or 0) + (num(usage.get("tokens_out")) or 0)
                 if usage else None, source="/api/v3/runs/status"),
            cell("cost", "cost", usage.get("cost_usd"), unit="usd",
                 tone="ok" if num(usage.get("cost_usd")) is not None else TONE_UNKNOWN,
                 source="/api/v3/runs/status"),
            cell("unreadable", "unreadable", len(p.get("unreadable") or []),
                 tone="warn" if p.get("unreadable") else "ok",
                 source="/api/v3/runs/status"),
        ]
    live = _payload(payloads.get("research"))
    return [
        word_cell("run", "live session", live.get("phase"),
                  source="/api/v3/research/status"),
        cell("round", "round", live.get("round"), source="/api/v3/research/status"),
        cell("records", "records", live.get("records"), source="/api/v3/research/status"),
        word_cell("refutation", "refutation", live.get("refutation"),
                  source="/api/v3/research/status"),
        cell("recorded", "recorded run(s)", p.get("runs"),
             tone="warn" if (num(p.get("runs")) or 0) == 0 else "ok",
             source="/api/v3/runs/status"),
        cell("unreadable", "unreadable", len(p.get("unreadable") or []),
             tone="warn" if p.get("unreadable") else "ok",
             source="/api/v3/runs/status"),
    ]

def _library(payloads: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The Library strip: the shelf inventory, in the reference's shape.

    `references/stats` is the workspace's own inventory — `items`, `bytes`, the
    per-status and per-kind histograms, and the two quotas. The reference's
    "CONTEXT FILES / CONTEXT SIZE" header cells are the same two facts about a
    different shelf, so the cells are read straight from the histogram and the
    quota rather than recomputed from a listing.
    """
    refs = _payload(payloads.get("references"))
    docs = _payload(payloads.get("docs"))
    by_status = refs.get("by_status") if isinstance(refs.get("by_status"), dict) else {}
    by_kind = refs.get("by_kind") if isinstance(refs.get("by_kind"), dict) else {}
    ready = num(by_status.get("ready"))
    total = num(refs.get("items"))
    unreadable = total - ready if (total is not None and ready is not None) else None
    return [
        cell("sources", "sources", total, source="/api/v3/references/stats",
             tone="warn" if total == 0 else "muted"),
        cell("ready", "ready", ready, source="/api/v3/references/stats"),
        cell("unreadable", "not ready", unreadable, source="/api/v3/references/stats",
             tone="warn" if (unreadable or 0) > 0 else "ok"),
        cell("kinds", "kinds", len(by_kind) or None, source="/api/v3/references/stats"),
        cell("pages", "wiki pages", docs.get("indexed"), source="/api/v3/docs/status"),
        {"key": "bytes", "label": "shelf size",
         "value": num(refs.get("bytes")), "text": _bytes(refs.get("bytes")),
         "unit": "", "tone": "muted", "source": "/api/v3/references/stats",
         "href": "", "kind": "word"},
    ]


def _bytes(value: Any) -> str:
    """A byte count in the two units a shelf is read in. `None` is not 0 B."""
    size = num(value)
    if size is None:
        return "not measured"
    for unit, scale in (("TiB", 1024 ** 4), ("GiB", 1024 ** 3),
                        ("MiB", 1024 * 1024), ("KiB", 1024)):
        if size >= scale:
            return "%.1f %s" % (size / scale, unit)
    return "%d B" % int(size)


def _observatory(payloads: Dict[str, Any]) -> List[Dict[str, Any]]:
    p = _payload(payloads.get("observability"))
    n = p.get("numbers") or {}
    samples = num(n.get("samples"))
    errors = num(n.get("error_rate"))
    return [
        cell("p50", "p50", n.get("latency_p50_ms"), unit="ms",
             source="/api/v3/observability/status"),
        cell("p99", "p99", n.get("latency_p99_ms"), unit="ms",
             tone="warn" if (num(n.get("latency_p99_ms")) or 0) > 1000 else "",
             source="/api/v3/observability/status"),
        # The rate is a fraction; a reader reads it as a percentage. Printing
        # `0.1 rate` for 10.5 % of requests was a number the panel beside it
        # contradicted (the tile prints `10.5 %`), so the band converts once and
        # says the unit it converted to.
        cell("errors", "errors",
             None if errors is None else round(errors * 100.0, 1), unit="%",
             tone="ok" if errors == 0 else ("warn" if errors is not None else TONE_UNKNOWN),
             source="/api/v3/observability/status"),
        cell("throughput", "throughput", n.get("throughput_per_s"), unit="req/s",
             source="/api/v3/observability/status"),
        # The window is a period, not a unit: `6` beside `300 s` read as
        # "6300 s". It is printed as the phrase it is.
        cell("samples", "samples", samples,
             unit=("in " + str(p.get("window"))) if p.get("window") else "",
             tone="warn" if samples == 0 else "ok",
             source="/api/v3/observability/status"),
    ]


def _settings(payloads: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The Settings strip: the provider matrix's own totals.

    `totals` is the resolver's vocabulary (roster / enabled / schedulable /
    keys_missing), so the strip reads those names rather than inventing a second
    set beside them.
    """
    prov = _payload(payloads.get("providers"))
    totals = prov.get("totals") if isinstance(prov.get("totals"), dict) else {}
    enabled = num(totals.get("enabled"))
    routable = num(totals.get("schedulable"))
    missing = num(totals.get("keys_missing"))
    present = num(totals.get("keys_present"))
    return [
        cell("enabled", "enabled", enabled, source="/api/v3/providers/status",
             tone="warn" if enabled == 0 else "ok"),
        cell("routable", "routable", routable, source="/api/v3/providers/status"),
        cell("roster", "roster", totals.get("roster"), source="/api/v3/providers/status"),
        cell("keys", "keys present", present, source="/api/v3/providers/status",
             tone="ok" if (present or 0) > 0 else "warn"),
        cell("missing", "keys missing", missing, source="/api/v3/providers/status",
             tone="fail" if (missing or 0) > 0 else "ok"),
        word_cell("mode", "routing", prov.get("mode"), source="/api/v3/providers/status"),
    ]


_READERS = {
    "research": _research,
    "runs": _runs,
    "library": _library,
    "observatory": _observatory,
    "settings": _settings,
}

#: The routes the vitals route reads, per destination. The handler fetches only
#: these, so the strip is one request against readers the page already trusts.
#: The keys used here are the payload names the readers below unwrap; ROUTE_KEYS
#: maps them to the router's own table so a rename has one place to happen.
SOURCES = {
    "research": ("research", "depth"),
    "runs": ("runs", "research"),
    "library": ("references", "docs"),
    "observatory": ("observability",),
    "settings": ("providers",),
}

#: payload name -> router key. `references` is served at `references/stats` and
#: `providers` at `providers/status`; the readers use the short name.
ROUTE_KEYS = {
    "research": "research",
    "depth": "depth",
    "authority": "authority",
    "runs": "runs/status",
    "references": "references/stats",
    "docs": "docs",
    "observability": "observability",
    "providers": "providers/status",
}

DESTINATIONS = tuple(_READERS)


# ─────────────────────────────────────────────────────────────── evidence ladder

LADDER_LABELS = {
    0: "asserted",
    1: "single source",
    2: "corroborated",
    3: "primary",
    4: "primary + cross-checked",
}


def ladder(authority: Any) -> Dict[str, Any]:
    """The authority histogram as a five-rung ladder.

    The reference draws a data-flow chain whose nodes carry a count and a size.
    Our retrieval records every claim with an authority level, so the same shape
    is available: five rungs, each a count, each a share of the total. A rung
    with no count is drawn at zero width but still labelled — an empty rung is a
    fact about the evidence, not a missing row.
    """
    data = _payload(authority)
    counts = data.get("counts") if isinstance(data.get("counts"), dict) else {}
    total = num(data.get("n"))
    rungs: List[Dict[str, Any]] = []
    summed = 0
    for level in range(5):
        raw = counts.get(str(level), counts.get(level))
        count = int(num(raw) or 0)
        summed += count
        rungs.append({"level": level, "label": LADDER_LABELS[level], "count": count})
    if total is None:
        total = float(summed) if summed else None
    for rung in rungs:
        rung["share"] = (rung["count"] / total) if total else 0.0
    return {"rungs": rungs, "n": None if total is None else int(total),
            "measured": data.get("status") == "measured"}


# ─────────────────────────────────────────────────────────────── trace timeline

TRACE_NAME = "retrieval_trace.jsonl"
DEFAULT_BUCKET_SECONDS = 360  # six minutes, the reference's bucket


def tasks_root(root: Optional[Path] = None) -> Path:
    """The directory that holds `tasks/<id>/`. Never raises."""
    base = Path(root) if root is not None else ROOT
    candidate = base / "tasks"
    return candidate if candidate.is_dir() else candidate


def newest_trace(root: Optional[Path] = None) -> Optional[Path]:
    """The most recently modified `tasks/*/retrieval_trace.jsonl`, or None."""
    base = tasks_root(root)
    if not base.is_dir():
        return None
    traces = [p for p in base.glob("*/" + TRACE_NAME) if p.is_file()]
    if not traces:
        return None
    return max(traces, key=lambda p: p.stat().st_mtime)


def read_trace_report(path: Optional[Path], limit: int = 5000) -> tuple:
    """(rows, skipped) from a trace file. A malformed line is skipped, not raised.

    One bad line is a truncated write at the end of a killed run; refusing the
    whole file would turn that into "no events", which is a different fact. The
    skip is **counted**, because an omitted row is an omission the panel can
    name — the alternative is a table that silently reads fewer calls than the
    run made.
    """
    if path is None or not Path(path).is_file():
        return [], 0
    rows: List[Dict[str, Any]] = []
    skipped = 0
    try:
        with Path(path).open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    skipped += 1
                    continue
                if isinstance(row, dict) and num(row.get("ts")) is not None:
                    rows.append(row)
                else:
                    skipped += 1
                if len(rows) >= limit:
                    break
    except OSError:
        return [], 0
    return rows, skipped


def read_trace(path: Optional[Path], limit: int = 5000) -> List[Dict[str, Any]]:
    """Rows only. Kept for callers that do not report the skip count."""
    return read_trace_report(path, limit)[0]


def timeline(rows: Iterable[Dict[str, Any]], bucket_seconds: int = DEFAULT_BUCKET_SECONDS,
             now: Optional[float] = None) -> Dict[str, Any]:
    """Bucket trace rows by time and summarise them. Pure.

    The window is the span the rows actually cover, not a nominal 24h: a ledger
    with three events in ninety seconds has a ninety-second span, and printing
    "0 events in the last hour" for it would be inventing quiet.
    """
    ordered = sorted((r for r in rows if num(r.get("ts")) is not None),
                     key=lambda r: num(r.get("ts")))
    stamps = [num(r.get("ts")) for r in ordered]
    if not stamps:
        return {"events": 0, "window_seconds": None, "buckets": [], "start": None,
                "end": None, "span": "no events recorded"}
    start, end = stamps[0], stamps[-1]
    if now is not None:
        end = max(end, float(now))
    span = max(end - start, 1.0)
    size = max(int(bucket_seconds), 1)
    count = int(math.ceil(span / size)) or 1
    buckets = [0] * count
    for stamp in stamps:
        index = min(count - 1, int((stamp - start) // size))
        buckets[index] += 1
    return {
        "events": len(stamps),
        "window_seconds": int(span),
        "bucket_seconds": size,
        "buckets": [{"start": start + i * size, "count": n}
                    for i, n in enumerate(buckets)],
        "start": start,
        "end": end,
        "span": _span_words(span) + " · %d bucket(s) of %ds" % (count, size),
    }


def _span_words(seconds: float) -> str:
    if seconds < 90:
        return "%ds" % int(round(seconds))
    if seconds < 5400:
        return "%dm" % int(round(seconds / 60.0))
    return "%dh" % int(round(seconds / 3600.0))


#: The verdict vocabulary the retrieval adapters actually emit, mapped to the
#: four tones. A read that returned nothing (`empty`) is degraded, not failed: the
#: call worked and the corpus had no answer. Transport pressure (`rate_limited`,
#: `breaker_open`) is degraded for the same reason. Only a verdict with no
#: reading at all is a failure, and an unknown verdict is said out loud rather
#: than toned as healthy.
VERDICT_TONE = {
    "ok": "ok", "ready": "ok", "cached": "ok", "hit": "ok",
    "empty": "warn", "rate_limited": "warn", "breaker_open": "warn",
    "timeout": "warn", "skipped": "info",
    "failed": "fail", "error": "fail", "refused": "fail", "invalid": "fail",
}


def adapters(rows: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One row per adapter: requests, verdicts, cache hits, p50 latency, bytes.

    This is the reference's JOBS table with the adapter as its subject. A row is
    printed for every adapter that appears in the ledger, and `p50_ms` is the
    middle of the latencies the adapter actually recorded — not a mean, which a
    single slow call drags. `tone` is the worst tone any of its verdicts earned,
    so a table row reads red when one call in nine failed.
    """
    rank = {"ok": 0, "info": 1, "warn": 2, "fail": 3, TONE_UNKNOWN: 4}
    table: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        name = str(row.get("adapter") or "unknown")
        entry = table.setdefault(name, {"adapter": name, "requests": 0, "ok": 0,
                                        "degraded": 0, "failed": 0, "cached": 0,
                                        "bytes": None, "_latencies": [], "tone": "ok",
                                        "_verdicts": {}, "_invalid": 0})
        verdict = str(row.get("verdict") or "").lower()
        tone = VERDICT_TONE.get(verdict, TONE_UNKNOWN)
        entry["_verdicts"][verdict] = entry["_verdicts"].get(verdict, 0) + 1
        entry["requests"] += 1
        if tone == "ok":
            entry["ok"] += 1
        elif tone == "fail":
            entry["failed"] += 1
        elif tone == "warn":
            entry["degraded"] += 1
        if row.get("cached") is True:
            entry["cached"] += 1
        # A missing byte count is not zero bytes. The column sums the rows that
        # recorded one and says "not measured" while none did.
        recorded = nonneg(row.get("bytes"))
        if recorded is None:
            entry["_invalid"] += 1
        else:
            entry["bytes"] = (entry["bytes"] or 0) + int(recorded)
        latency = nonneg(row.get("latency_ms"))
        if latency is None:
            entry["_invalid"] += 1
        else:
            entry["_latencies"].append(latency)
        if rank.get(tone, 0) > rank.get(entry["tone"], 0):
            entry["tone"] = tone
    out: List[Dict[str, Any]] = []
    for entry in sorted(table.values(), key=lambda e: (-e["requests"], e["adapter"])):
        latencies = sorted(entry.pop("_latencies"))
        # The median of an even sample averages the two middle readings: taking
        # the upper one reported 30 ms for a two-call adapter that made one 10 ms
        # call and one 30 ms call.
        if not latencies:
            entry["p50_ms"] = None
        elif len(latencies) % 2:
            entry["p50_ms"] = latencies[len(latencies) // 2]
        else:
            middle = len(latencies) // 2
            entry["p50_ms"] = (latencies[middle - 1] + latencies[middle]) / 2.0
        if entry["p50_ms"] is not None:
            entry["p50_ms"] = round(entry["p50_ms"], 1)
        entry["verdicts"] = entry.pop("_verdicts")
        # A row whose duration or size could not be used is a data problem, and
        # the table says how many readings it could not use instead of dropping
        # them silently.
        entry["unreadable_fields"] = entry.pop("_invalid")
        out.append(entry)
    return out


def summary(root: Optional[Path] = None) -> Dict[str, Any]:
    """The whole timeline payload the route serves. One read, three views."""
    path = newest_trace(root)
    rows, skipped = read_trace_report(path)
    out = {"trace": str(path) if path else None,
           "timeline": timeline(rows),
           "adapters": adapters(rows),
           "skipped": skipped}
    if path is None:
        out["state"] = "absent"
        out["note"] = "no tasks/*/%s in this workspace" % TRACE_NAME
    elif not rows:
        out["state"] = "empty"
        out["note"] = "the newest trace exists and records no readings"
    else:
        out["state"] = "measured"
    return out


# ──────────────────────────────────────────────────────────────────────── routes


def _ok(payload: Dict[str, Any]) -> tuple[int, Dict[str, Any]]:
    return 200, {"status": 200, "payload": payload}


def _fetch(name: str) -> Dict[str, Any]:
    """Read one existing route's handler. Import forms match main.py's."""
    try:  # script invocation: gui/backend is on sys.path
        import main as _main
    except ImportError:  # package invocation
        from gui.backend import main as _main  # type: ignore
    key = ROUTE_KEYS.get(name, name)
    if key == "depth":
        try:
            return _main._depth_fact() or {}
        except Exception as exc:
            return {"_error": "%s: %s" % (type(exc).__name__, exc)}
    if key == "authority":
        try:
            return _main._authority_counts() or {}
        except Exception as exc:
            return {"_error": "%s: %s" % (type(exc).__name__, exc)}
    entry = _main.ROUTES.get(key)
    if entry is None:
        return {"_error": "no route named %r in this build" % key}
    try:
        status, payload = entry["handler"](None)
    except Exception as exc:  # a reader that raises is a fact, not a crash
        return {"_error": "%s: %s" % (type(exc).__name__, exc)}
    return _payload(payload) if status == 200 else {}


def h_vitals(_body):
    """The header strip for every destination in one answer.

    One request per page load instead of five: the strip is always visible, so
    it must not wait on a destination change to have something to say. A reader
    that fails leaves its cells "not measured" rather than taking the strip down.
    """
    # Each reader is called once, however many destinations name it. `research`
    # is an input to both the research strip and the runs strip; fetching it
    # twice cost double and could put two different snapshots of the same file
    # in one payload — a strip whose cells disagree about the same run.
    payloads: Dict[str, Any] = {}
    read_at = time.time()
    for name in dict.fromkeys(n for names in SOURCES.values() for n in names):
        payloads[name] = _fetch(name)
    # `as_of` is part of the answer: the band is one read and the panel beside
    # it is another, and two reads of a live counter differ by whatever arrived
    # between them. Naming the moment makes a 0.1 pp difference explainable
    # instead of suspicious.
    return _ok({"service": "vitals", "as_of": read_at,
                "destinations": {d: cells(d, payloads) for d in DESTINATIONS},
                "errors": {k: v["_error"] for k, v in payloads.items()
                           if isinstance(v, dict) and "_error" in v}})


def h_timeline(_body):
    """The newest run's trace as buckets, adapters and the evidence ladder."""
    payload = summary()
    # The ladder needs the authority histogram and nothing else. Reading it out
    # of `research_facts` meant two audit-report reads per timeline request for
    # one counter; `_authority_counts()` is the function that owns that count.
    payload["ladder"] = ladder(_fetch("authority"))
    return _ok(dict(payload, service="trace/timeline"))


ROUTES_EXTENSION = {
    "vitals": {"method": "GET", "path": "/api/v3/vitals", "handler": h_vitals},
    "trace/timeline": {"method": "GET", "path": "/api/v3/trace/timeline",
                       "handler": h_timeline},
}
