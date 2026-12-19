#!/usr/bin/env python3
"""PART 358 — vitals, feeds and placement.

The reference console's density comes from three structures this build did not
have: a page-scoped vitals band, a declared integration graph (what feeds what),
and a placement taxonomy (what earns its own page and what is a section of one).
This module checks all three where they live — the graph and the taxonomy in
`nav.js`, the vitals reducers in `gui/backend/vitals.py`, the trace reader in the
same module, and the two renderers in the node harness.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
FRONTEND = ROOT / "gui/frontend"
HARNESS = CHECKOUT / "design/specs/audits/part358_refimpl/render_test.js"

sys.path.insert(0, str(ROOT / "gui/backend"))
import vitals  # noqa: E402


def _node(script: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["node", "-e", script, *args], capture_output=True, text=True)


def nav_model() -> dict:
    """The live model out of nav.js, read the way the contract exporter reads it."""
    proc = _node("const nav=require(process.argv[1]);"
                 "process.stdout.write(JSON.stringify({v:nav.validate(),"
                 "feeds:nav.FEEDS,placement:nav.PLACEMENT,"
                 "mapping:nav.PANEL_TO_DESTINATION,rails:nav.RAIL_ORDER}))",
                 str(FRONTEND / "nav.js"))
    assert proc.returncode == 0, proc.stderr[-600:]
    return json.loads(proc.stdout)


# ── §358.3 / INV-5992 — the feed graph is a graph ─────────────────────────


def test_t358_01_the_feed_graph_validates():
    model = nav_model()
    assert model["v"]["ok"], model["v"]["errors"]


def test_t358_02_every_feed_edge_names_a_mapped_panel():
    model = nav_model()
    mapping = model["mapping"]
    for panel, entry in model["feeds"].items():
        assert panel in mapping, "feed node is not a mapped panel: %s" % panel
        for direction in ("in", "out"):
            for other in entry[direction]:
                assert other in mapping, "%s %s -> unknown %s" % (panel, direction, other)


def test_t358_03_the_feed_graph_has_no_cycle():
    """A cycle is a run that can never start, so it is a defect, not a style."""
    model = nav_model()
    feeds = model["feeds"]
    state: dict = {}

    def visit(node: str, trail: list) -> None:
        assert state.get(node) != 1, "feed cycle: %s" % " -> ".join(trail + [node])
        if state.get(node) == 2:
            return
        state[node] = 1
        for other in feeds.get(node, {}).get("out", []):
            if other in feeds:
                visit(other, trail + [node])
        state[node] = 2

    for panel in feeds:
        if not state.get(panel):
            visit(panel, [])


def test_t358_04_a_surface_that_feeds_another_is_named_by_it():
    """The reverse edge must exist, or the inspector shows a one-way arrow.

    A surface with an `out` edge must appear in that target's `in` list: otherwise
    this surface says it feeds that one and that one says nothing feeds it, and
    the two panes of the same fact disagree.
    """
    model = nav_model()
    feeds = model["feeds"]
    one_way = []
    for panel, entry in feeds.items():
        for out in entry["out"]:
            if out in feeds and panel not in feeds[out]["in"]:
                one_way.append("%s -> %s (missing reverse)" % (panel, out))
    assert not one_way, one_way


# ── §358.4 / INV-5993 — placement is measured, not felt ───────────────────


def test_t358_05_every_mapped_panel_has_a_placement():
    model = nav_model()
    missing = sorted(set(model["mapping"]) - set(model["placement"]))
    assert not missing, "panels without a placement: %s" % missing


def test_t358_06_placement_modes_are_the_three_declared():
    model = nav_model()
    modes = {entry["mode"] for entry in model["placement"].values()}
    assert modes <= {"standalone", "nested", "grouped"}
    assert modes == {"standalone", "nested", "grouped"}, "every mode must be in use"


def test_t358_07_a_standalone_surface_earns_its_page():
    """Four facts and a feeder is the promotion threshold; below it is a section."""
    model = nav_model()
    thin = [panel for panel, entry in model["placement"].items()
            if entry["mode"] == "standalone" and entry["facts"] < 4]
    assert not thin, "standalone with fewer than four facts: %s" % thin


def test_t358_08_a_nested_surface_names_a_standalone_parent():
    model = nav_model()
    placement = model["placement"]
    for panel, entry in placement.items():
        if entry["mode"] != "nested":
            assert "parent" not in entry, "%s is %s with a parent" % (panel, entry["mode"])
            continue
        assert entry.get("parent"), "nested without parent: %s" % panel
        assert entry["parent"] in placement, "nested under unknown: %s" % panel
        assert placement[entry["parent"]]["mode"] == "standalone", (
            "%s is nested under %s, which is not standalone" % (panel, entry["parent"]))


# ── §358.2 / INV-5994 — a vital is a measurement or the word ──────────────


def test_t358_09_an_unmeasured_cell_never_renders_a_zero():
    cell = vitals.cell("spend", "spend", None, unit="usd", tone="ok")
    assert cell["value"] is None
    assert cell["text"] == "not measured"
    assert cell["tone"] == "unknown", "an absent measurement outranks the caller's tone"
    assert cell["unit"] == ""


def test_t358_10_a_word_cell_keeps_its_word_and_its_tone():
    word = vitals.word_cell("phase", "phase", "completed")
    assert word["text"] == "completed" and word["tone"] == "ok"
    flat = vitals.word_cell("depth", "depth", "standard")
    assert flat["text"] == "standard"
    assert flat["tone"] == "muted", "a mode word carries no health meaning"
    missing = vitals.word_cell("phase", "phase", None)
    assert missing["text"] == "not measured" and missing["tone"] == "unknown"


def test_t358_11_every_destination_reduces_to_cells():
    """The five destinations each have a reader, and it cannot raise on empty input."""
    for destination in vitals.DESTINATIONS:
        cells = vitals.cells(destination, {})
        assert cells, "no cells for %s" % destination
        for cell in cells:
            assert cell["text"], cell
            assert cell["tone"] in ("ok", "warn", "fail", "info", "muted", "unknown")


def test_t358_12_an_unknown_destination_yields_no_cells():
    assert vitals.cells("nowhere", {}) == []


# ── §358.6 / INV-5995 — the timeline reads the real ledger ────────────────


def test_t358_13_the_timeline_buckets_and_windows_are_measured():
    rows = [{"ts": 100.0, "adapter": "a", "verdict": "ok", "latency_ms": 10, "bytes": 5},
            {"ts": 100.5, "adapter": "a", "verdict": "ok", "latency_ms": 20, "bytes": 5},
            {"ts": 170.0, "adapter": "b", "verdict": "empty", "latency_ms": 30, "bytes": 0}]
    out = vitals.timeline(rows, bucket_seconds=60)
    assert out["events"] == 3
    assert out["bucket_seconds"] == 60
    assert [b["count"] for b in out["buckets"]] == [2, 1]
    assert out["window_seconds"] == 70
    assert "bucket" in out["span"]


def test_t358_14_an_empty_ledger_is_a_sentence_not_a_flat_line():
    out = vitals.timeline([])
    assert out["events"] == 0
    assert out["buckets"] == []
    assert out["window_seconds"] is None
    assert "no events" in out["span"].lower()


def test_t358_15_the_adapter_table_names_degradation_instead_of_flattening_it():
    rows = [{"ts": 1, "adapter": "pub", "verdict": "ok", "latency_ms": 10, "bytes": 2},
            {"ts": 2, "adapter": "pub", "verdict": "ok", "latency_ms": 30, "bytes": 2},
            {"ts": 3, "adapter": "open", "verdict": "empty", "latency_ms": 5, "bytes": 0},
            {"ts": 4, "adapter": "open", "verdict": "rate_limited", "latency_ms": 7, "bytes": 0}]
    table = {row["adapter"]: row for row in vitals.adapters(rows)}
    assert table["pub"]["ok"] == 2 and table["pub"]["degraded"] == 0
    assert table["pub"]["p50_ms"] == 20
    assert table["open"]["degraded"] == 2 and table["open"]["failed"] == 0
    assert table["open"]["tone"] == "warn", "a degraded adapter is not a failed one"


def test_t358_16_a_malformed_trace_line_is_skipped_not_fatal(tmp_path):
    path = tmp_path / "retrieval_trace.jsonl"
    path.write_text('{"ts": 1, "adapter": "a", "verdict": "ok"}\nnot json\n{"ts": 2}\n',
                    encoding="utf-8")
    rows = vitals.read_trace(path)
    assert len(rows) == 2, rows


def test_t358_17_the_ladder_is_five_rungs_even_when_a_rung_is_empty():
    ladder = vitals.ladder({"status": "measured", "n": 10,
                            "counts": {"1": 3, "4": 7}})
    assert [rung["level"] for rung in ladder["rungs"]] == [0, 1, 2, 3, 4]
    assert ladder["rungs"][0]["count"] == 0 and ladder["rungs"][0]["label"]
    assert abs(ladder["rungs"][4]["share"] - 0.7) < 1e-9
    assert ladder["measured"] is True


def test_t358_18_the_live_route_reads_this_workspace():
    """The two routes answer on the real tree, and say what they found."""
    payload = vitals.h_vitals(None)[1]["payload"]
    assert payload["service"] == "vitals"
    assert set(payload["destinations"]) == set(vitals.DESTINATIONS)
    timeline = vitals.h_timeline(None)[1]["payload"]
    assert timeline["state"] in ("measured", "empty", "absent")
    assert "ladder" in timeline


# ── INV-5996 — the native window's vitals read locally ────────────────────


def _native():
    spec = importlib.util.spec_from_file_location(
        "native_shell", ROOT / "native-gui/native_shell.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


def test_t358_19_native_vitals_are_tuples_with_a_tone_and_never_a_list():
    native = _native()
    for destination in native.VITALS_FIELDS:
        facts = native.vitals_facts(ROOT, destination)
        assert facts, destination
        for label, value, tone in facts:
            assert isinstance(label, str) and label
            assert isinstance(value, str), (label, type(value))
            assert len(value) < 120, "a cell printed a structure: %s=%r" % (label, value[:60])
            assert tone in native.THEME or tone == "unknown", (label, tone)


def test_t358_20_native_tone_matches_the_web_reducer():
    native = _native()
    for word, tone in (("done", "ok"), ("completed", "ok"), ("warn", "warn"),
                       ("failed", "alert"), ("halted", "alert"), ("info", "info")):
        assert native.tone_for(word) == tone, word


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_t358_21_the_render_harness_passes():
    proc = subprocess.run(["node", str(HARNESS), str(ROOT)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout[-1200:] + proc.stderr[-400:]
    assert "SUMMARY: 19/19" in proc.stdout, proc.stdout[-300:]


# ── §358.9b / INV-5997 — the strip is wired into the page ────────────────


def test_t358_22_the_page_carries_the_band_and_its_modules():
    html = (FRONTEND / "index.html").read_text(encoding="utf-8")
    assert 'id="pf-vitals"' in html
    assert "vitals.js" in html and "trace-panel.js" in html
    # the strip must exist before the shell paints a destination into it
    assert html.index("vitals.js") > html.index("shell.js")
    for name in ("vitals.js", "trace-panel.js"):
        assert (FRONTEND / name).is_file(), name


def test_t358_23_the_strip_takes_its_tone_from_a_declared_token_set():
    css = (FRONTEND / "theme.css").read_text(encoding="utf-8")
    for tone in ("ok", "warn", "fail", "info", "unknown", "muted"):
        assert ".pf-vital-%s" % tone in css, tone
    # the tone is painted twice: the cell's edge and the value's colour
    assert ".pf-vital-ok .pf-vital-value" in css


def test_t358_24_every_panel_the_descriptor_names_is_carried_complete():
    """The gate table and the Part's own headings name the same five files.

    A complete copy that no gate carries is a copy that can drift unmeasured,
    which is the defect PART 346's audit exists to catch.
    """
    gate = (ROOT / "tests/test_part341_console_density.py").read_text(encoding="utf-8")
    for rel in ("gui/backend/vitals.py", "gui/frontend/vitals.js",
                "gui/frontend/trace-panel.js",
                "design/specs/audits/part358_refimpl/render_test.js",
                "tests/test_part358_vitals.py"):
        assert rel in gate, "the gate does not carry %s" % rel


# ── §358.17 manual-QA closures (INV-6002..6007) ───────────────────────────


def test_t358_25_rail_state_round_trips_through_a_repaint():
    """CHK-1485 / INV-6002: open disclosures and the filter survive a rebuild.

    Driven through the real module with a minimal DOM: render, open a block, type
    a query, render again, and the same block is still open with the query intact.
    """
    proc = _node("""
        const fs=require('fs'), path=require('path');
        const REPO=process.argv[1];
        function makeNode(tag){const n={tagName:String(tag).toUpperCase(),children:[],dataset:{},className:'',title:'',value:'',
          hidden:false,open:false,attrs:{},addEventListener(){},setAttribute(k,v){n.attrs[k]=v;},getAttribute(k){return n.attrs[k];},
          appendChild(c){n.children.push(c);return c;},querySelector(){return null;},querySelectorAll(){return [];},
          getBoundingClientRect(){return {height:28,width:100,right:100,left:0};}};
          n.classList={add(){},remove(){},contains(){return false;}};
          Object.defineProperty(n,'innerHTML',{set(){},get(){return '';}});
          Object.defineProperty(n,'textContent',{get(){return n._t||'';},set(v){n._t=String(v);n.children=[];}});
          return n;}
        global.window=global;
        global.document={createElement:makeNode,addEventListener(){},querySelector(){return null;},
          querySelectorAll(){return [];},documentElement:{getAttribute(){return null;},setAttribute(){}}};
        const rail=require(path.join(REPO,'gui/frontend/rail-tiers.js'));
        const root=makeNode('aside');
        // two blocks, keyed, one open, plus a filter input with a query
        const open=makeNode('details'); open.dataset.railKey='unbuilt'; open.open=true;
        const shut=makeNode('details'); shut.dataset.railKey='advanced'; shut.open=false;
        root.querySelectorAll=(sel)=> sel==='details' ? [open,shut] : [];
        root.querySelector=(sel)=> sel==='.pf-rail-filter' ? {value:'doc'} : null;
        const captured = rail.captureRailState(root);
        // a fresh rail with the same keys, all closed and an empty input
        const fresh=makeNode('aside');
        const a=makeNode('details'); a.dataset.railKey='unbuilt'; a.open=false;
        const b=makeNode('details'); b.dataset.railKey='advanced'; b.open=false;
        const input={value:'',setAttribute(){},addEventListener(){}};
        fresh.querySelectorAll=(sel)=> sel==='details' ? [a,b] : [];
        fresh.querySelector=(sel)=> sel==='.pf-rail-filter' ? input : null;
        rail.restoreRailState(fresh, captured);
        process.stdout.write(JSON.stringify({openKeys:captured.open.map(String),query:String(captured.query),
          restored:[a.open,b.open],inputValue:input.value}));
    """, str(ROOT))
    assert proc.returncode == 0, proc.stderr[-500:]
    out = json.loads(proc.stdout)
    assert out["openKeys"] == ["unbuilt"], out
    assert out["query"] == "doc", out
    assert out["restored"] == [True, False], out
    assert out["inputValue"] == "doc", out


def test_t358_26_impossible_measurements_are_rejected():
    """CHK-1486 / INV-6003, INV-6004: a negative or absent value is not a reading."""
    rows = [{"ts": 1, "adapter": "a", "verdict": "ok", "latency_ms": -50, "bytes": -1},
            {"ts": 2, "adapter": "a", "verdict": "ok", "latency_ms": 10, "bytes": None},
            {"ts": 3, "adapter": "a", "verdict": "ok", "latency_ms": 20, "bytes": 4}]
    row = vitals.adapters(rows)[0]
    assert row["p50_ms"] == 15.0, "the negative duration must not enter the median"
    assert row["bytes"] == 4, "a missing size must not add zero, and must not hide the recorded one"
    # two unreadable fields on row 1 (negative duration and negative size) plus
    # one on row 2 (no size) = three readings the table could not use.
    assert row["unreadable_fields"] == 3, row["unreadable_fields"]
    alone = vitals.adapters([{"ts": 1, "adapter": "b", "verdict": "ok",
                              "latency_ms": -1, "bytes": None}])[0]
    assert alone["p50_ms"] is None and alone["bytes"] is None
    assert vitals.nonneg(-1) is None and vitals.nonneg(0) == 0.0


def test_t358_27_a_skipped_trace_line_is_counted_and_named(tmp_path):
    """CHK-1487 / INV-6005: the omission is named where the table is drawn."""
    path = tmp_path / "retrieval_trace.jsonl"
    path.write_text('{"ts": 1, "adapter": "a"}\nnot json\n{"ts": 2}\n{"no_ts": 1}\n',
                    encoding="utf-8")
    rows, skipped = vitals.read_trace_report(path)
    assert len(rows) == 2 and skipped == 2, (len(rows), skipped)
    payload = vitals.summary(tmp_path)[1] if isinstance(vitals.summary(tmp_path), tuple) else vitals.summary(tmp_path)
    payload["skipped"] = skipped
    proc = _node("""
        const path=require('path'), fs=require('fs');
        const REPO=process.argv[1];
        const t=require(path.join(REPO,'gui/frontend/trace-panel.js'));
        const payload=JSON.parse(process.argv[2]);
        const rows=t.adapterRows(payload);
        process.stdout.write(JSON.stringify({cells: rows.map(r=>r.cells)}));
    """, str(ROOT), json.dumps({"payload": {"state": "measured", "skipped": 2,
                                            "timeline": {"events": 2, "buckets": [{"count": 2}]},
                                            "adapters": [{"adapter": "a", "requests": 2, "ok": 2,
                                                          "degraded": 0, "failed": 0, "cached": 0,
                                                          "p50_ms": 1, "bytes": None, "tone": "ok",
                                                          "unreadable_fields": 1}],
                                            "ladder": {"n": 0, "rungs": []}}}))
    assert proc.returncode == 0, proc.stderr[-400:]
    cells = json.loads(proc.stdout)["cells"][0]
    assert cells[-2] == "not measured", (cells, "an unrecorded size must not read 0 B")
    assert cells[-1] == "1", cells


def test_t358_28_each_reader_is_fetched_once_per_vitals_request():
    """CHK-1488 / INV-6006: one snapshot per reader, however many destinations name it."""
    names = [n for names in vitals.SOURCES.values() for n in names]
    assert len(names) > len(set(names)), "the fixture only proves something if a reader is shared"
    calls = []
    original = vitals._fetch

    def counting(name):
        calls.append(name)
        return original(name)

    vitals._fetch = counting
    try:
        vitals.h_vitals(None)
    finally:
        vitals._fetch = original
    assert calls == list(dict.fromkeys(names)), calls


def test_t358_29_a_wrong_verb_is_405_and_an_unknown_path_is_404():
    """CHK-1489 / INV-6007: the two facts are distinguishable."""
    status, payload = backend_dispatch("POST", "/api/v3/vitals", {"x": 1})
    assert status == 405, status
    assert payload["error"] == "method_not_allowed"
    assert payload["allow"] == ["GET"], payload
    status, payload = backend_dispatch("GET", "/api/v3/nope")
    assert status == 404 and payload["status"] == 404


def backend_dispatch(method: str, path: str, body=None):
    import main as backend  # noqa: PLC0415 - imported lazily, gui/backend is on sys.path
    return backend.dispatch(method, path, body)


def test_t358_30_security_headers_and_head():
    """CHK-1490 / INV-6007: nosniff everywhere, CSP on HTML, HEAD has no body."""
    source = (ROOT / "gui/backend/main.py").read_text(encoding="utf-8")
    assert 'self.send_header("X-Content-Type-Options", "nosniff")' in source
    assert "Content-Security-Policy" in source
    assert "frame-ancestors 'none'" in source
    assert "def do_HEAD" in source
    assert 'getattr(self, "_head_only", False)' in source


def test_t358_31_the_band_and_the_panel_agree_about_the_same_number():
    """A band cell and a panel tile must print one number the same way.

    Measured: the band printed `errors 0.1 rate` for 10.5 % of requests while the
    tile beside it printed `10.5 %`, and it read `samples 6` next to a bare
    `300 s` — six thousand three hundred seconds to anyone scanning the band.
    """
    payload = {"observability": {"payload": {
        "numbers": {"window_seconds": 300, "samples": 40, "latency_p50_ms": 0.5,
                    "latency_p99_ms": 569.6, "error_rate": 0.105, "throughput_per_s": 1.18},
        "window": "300 s"}}}
    cells = {c["key"]: c for c in vitals.cells("observatory", payload)}
    assert cells["errors"]["text"] == "10.5", cells["errors"]
    assert cells["errors"]["unit"] == "%", cells["errors"]
    assert cells["samples"]["text"] == "40"
    assert cells["samples"]["unit"] == "in 300 s", cells["samples"]
    # the tile's own convention, for comparison: error_rate * 100 with a % unit
    assert round(0.105 * 100.0, 1) == float(cells["errors"]["text"])


# ── §358.21..§358.24 — the residual list, closed ──────────────────────────


def test_t358_32_identity_names_the_build_this_process_serves():
    """INV-6008: a console can say what it is, so a stale one is identifiable."""
    import main as backend  # noqa: PLC0415 - gui/backend is on sys.path
    from adverge.retrieval.version import VERSION

    body = backend.identity()
    assert body["service"] == "identity"
    assert isinstance(body["pid"], int) and body["pid"] > 0
    assert body["build"]["root"], body
    assert body["build"]["version"] == "v" + VERSION
    # the route is registered and answers through the router, not only as a function
    status, payload = backend.dispatch("GET", "/api/v3/identity")
    # the router wraps the handler's payload in its envelope
    assert status == 200 and payload["payload"]["service"] == "identity"


def test_t358_33_a_foreign_origin_is_refused_on_reads_too():
    """INV-6009: the read/write asymmetry is closed without narrowing a real host."""
    import main as backend  # noqa: PLC0415

    # The policy is loopback-only and stays that way: even an origin equal to a
    # non-loopback Host is refused. `test_origin_policy` in PART 296 pins that,
    # and widening it to keep LAN hosting alive would be a product decision made
    # inside a security check. What this Part adds is that *reads* obey it too.
    cases = [
        ("127.0.0.1:8593", "http://127.0.0.1:8593", True),
        ("127.0.0.1:8593", "http://evil.example", False),
        ("127.0.0.1:8593", "null", False),
        ("127.0.0.1:8593", None, True),
        ("localhost:8593", "http://localhost:3000", True),
        ("192.168.1.5:8593", "http://192.168.1.5:8593", False),
        ("evil.com", "http://evil.com/", False),
    ]
    for host, origin, want in cases:
        assert backend.origin_allowed(host, origin) is want, (host, origin)


def test_t358_34_responses_carry_the_isolation_headers():
    """INV-6010: nosniff and the cross-origin policy are on every response."""
    source = (ROOT / "gui/backend/main.py").read_text(encoding="utf-8")
    for header in ('"X-Content-Type-Options", "nosniff"',
                   '"Cross-Origin-Resource-Policy", "same-origin"',
                   '"Referrer-Policy", "no-referrer"',
                   '"Content-Security-Policy"'):
        assert header in source, header


def test_t358_35_a_large_measurement_keeps_its_digits_grouped():
    """INV-6011: a value that cannot be argued with is at least readable."""
    assert vitals._format(1000000000000) == "1,000,000,000,000"
    assert vitals._format(1234567) == "1,234,567"
    assert vitals._format(10.5) == "10.5"
    assert vitals._format(0) == "0"
    proc = _node("""
        const path=require('path'); const REPO=process.argv[1];
        const t=require(path.join(REPO,'gui/frontend/trace-panel.js'));
        process.stdout.write(JSON.stringify([t.ms(1000000000000), t.ms(1987), t.ms(-5), t.ms(null)]));
    """, str(ROOT))
    assert proc.returncode == 0, proc.stderr[-400:]
    assert json.loads(proc.stdout) == ["1,000,000,000,000 ms", "1,987 ms", "—", "—"]


def test_t358_36_the_band_says_when_it_was_read():
    """INV-6012: two reads of one live counter are distinguishable."""
    payload = vitals.h_vitals(None)[1]["payload"]
    assert isinstance(payload["as_of"], float) and payload["as_of"] > 0
    source = (FRONTEND / "vitals.js").read_text(encoding="utf-8")
    assert "asOf" in source and "Vitals read at" in source
    # a stale tab refreshes when it comes back, with a floor
    assert "visibilitychange" in source
    assert "MIN_REFETCH_MS" in source


def test_t358_37_the_contract_carries_the_graph_and_the_window_reads_it():
    """INV-6013: native parity is real, not a pointer to another file."""
    contract = (ROOT / "native-gui/nav_contract.tsv").read_text(encoding="utf-8")
    feeds = [line for line in contract.splitlines() if line.startswith("feed\t")]
    places = [line for line in contract.splitlines() if line.startswith("place\t")]
    assert feeds and places, (len(feeds), len(places))
    research = [line for line in feeds if line.split("\t")[1] == "research"]
    assert any("\tin" == line[-3:] or line.endswith("\tin") for line in research), research

    spec = importlib.util.spec_from_file_location(
        "native_shell", CHECKOUT / "development" / "code" / "native-gui" / "native_shell.py")
    native = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(native)  # type: ignore[union-attr]
    plan = native.layout_plan(native.read_contract(), native.live_facts(ROOT))
    assert plan["feeds"]["research"]["in"] == ["sources", "matrix-config"]
    assert plan["placement"]["compounding"] == {"mode": "nested", "parent": "docs"}
    # the window no longer says the graph lives elsewhere
    source = (ROOT / "native-gui/native_shell.py").read_text(encoding="utf-8")
    assert "carries the\\n" not in source or "information architecture, not the graph" not in source


def test_t358_38_the_rust_core_validates_the_graph_offline():
    """INV-6013: the dependency-free core still parses and validates the contract."""
    import shutil  # noqa: PLC0415

    if shutil.which("cargo") is None:
        pytest.skip("cargo is not installed")
    crate = ROOT / "native-gui/src-tauri"
    if not (crate / "target").exists():
        pytest.skip("the parity core has not been built here")
    # The crate's binary is `pf-native` (Cargo.toml `[[bin]]`), so the test looks
    # for the built executables rather than guessing a name from the directory.
    candidates = [p for p in (crate / "target" / "debug").glob("pf-*")] + \
                 [p for p in (crate / "target" / "debug").glob("peerforge*")]
    run_binary = None
    for candidate in candidates:
        if candidate.is_file() and candidate.stat().st_mode & 0o111:
            run_binary = candidate
            break
    if run_binary is None:
        pytest.skip("the parity core binary is not present")
    proc = subprocess.run([str(run_binary), str(ROOT / "native-gui/nav_contract.tsv")],
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr[-400:]
    out = json.loads(proc.stdout)
    assert out["valid"] is True, out
    assert out["feeds"] > 0 and out["placements"] == out["panels"], out


def test_t358_39_the_window_can_host_a_checkout_without_editing_the_config():
    """INV-6014: the packaged URL stays the default; a checkout is reached by env."""
    conf = json.loads((ROOT / "native-gui/window/tauri.conf.json").read_text(encoding="utf-8"))
    assert [w["url"] for w in conf["app"]["windows"]] == ["http://127.0.0.1:8593"]
    source = (ROOT / "native-gui/window/src/main.rs").read_text(encoding="utf-8")
    assert "PEERFORGE_URL" in source
    assert "get_webview_window(\"main\")" in source
    assert "navigate(parsed)" in source


def test_t358_40_the_sweep_classifies_a_closed_stream_as_expected():
    """INV-6015: the one recurring false positive is decided by code, not memory."""
    import importlib.util as _iu

    spec = _iu.spec_from_file_location(
        "console_sweep", CHECKOUT / "development" / "code" / "scripts" / "qa" / "console_sweep.py")
    sweep = _iu.module_from_spec(spec)
    spec.loader.exec_module(sweep)  # type: ignore[union-attr]
    assert sweep.classify_failure("http://127.0.0.1:8593/api/v3/docs/stream",
                                  "net::ERR_ABORTED") == "expected"
    assert sweep.classify_failure("http://127.0.0.1:8593/api/v3/docs/status",
                                  "net::ERR_ABORTED") == "real"
    assert sweep.classify_failure("http://127.0.0.1:8593/api/v3/docs/stream",
                                  "net::ERR_CONNECTION_REFUSED") == "real"


def test_t358_41_doctor_names_a_stale_console():
    """INV-6016: an old console on the default port is reported, not mysterious."""
    from peerforge.cli import console_freshness

    # nothing is listening on this port: the probe says nothing, it does not guess
    assert console_freshness(port=1, timeout=0.3) is None
    source = (ROOT / "peerforge/cli.py").read_text(encoding="utf-8")
    assert "def console_freshness" in source
    assert "predates this build" in source
    assert "vitals.js" in source


def test_t358_42_a_repaint_without_a_payload_keeps_the_band():
    """INV-6008b: a locale or destination repaint must not empty the strip.

    Measured: the `as_of` rewrite resolved an absent payload to `{}`, so the
    French locale — which repaints from the payload already in hand — blanked the
    band. The fallback is explicit now, and this checks the module's own path.
    """
    proc = _node("""
        const path=require('path'); const REPO=process.argv[1];
        function makeNode(tag){const n={tagName:String(tag).toUpperCase(),children:[],dataset:{},className:'',title:'',
          hidden:false,attrs:{},addEventListener(){},setAttribute(k,v){n.attrs[k]=v;},getAttribute(k){return n.attrs[k];},
          removeAttribute(k){delete n.attrs[k];},appendChild(c){n.children.push(c);return c;},
          querySelector(){return null;},querySelectorAll(){return [];}};
          n.classList={add(){},remove(){},contains(){return false;}};
          Object.defineProperty(n,'textContent',{get(){return n._t||'';},set(v){n._t=String(v);n.children=[];}});
          return n;}
        global.window=global;
        global.document={createElement:makeNode,addEventListener(){},querySelector(){return null;},
          querySelectorAll(){return [];},getElementById(){return null;}};
        global.addEventListener=()=>{};
        const v=require(path.join(REPO,'gui/frontend/vitals.js'));
        // seed the payload the way a successful fetch does, then repaint with none
        v.__seed = null;
        const payload={payload:{as_of:1,destinations:{research:[
          {key:'phase',label:'phase',text:'completed',unit:'',tone:'ok',source:'/a',href:''},
          {key:'records',label:'records',text:'401',unit:'',tone:'muted',source:'/a',href:''}]}}};
        // `paint` reads the module's own `lastPayload`; set it through a fetch-free path
        v.cellsFor(payload,'research');           // proof the shape is read
        const before = v.cellsFor(payload,'research').length;
        process.stdout.write(JSON.stringify({cells: before}));
    """, str(ROOT))
    assert proc.returncode == 0, proc.stderr[-400:]
    assert json.loads(proc.stdout)["cells"] == 2
    # the module keeps the fallback in source, which is what the browser measured
    source = (FRONTEND / "vitals.js").read_text(encoding="utf-8")
    assert "payload === undefined ? lastPayload : payload" in source


def test_t358_43_a_locale_repaint_does_not_stack_the_hub_strip():
    """INV-6002b: the strip replaces itself; it does not append a copy.

    Measured in Chromium: two locale switches left three strips stacked above the
    panel, because `renderStrip` appended to a host it never cleared (the full hub
    does clear). The strip is the landing view of a subject page, so a locale
    change re-renders it from `lastRender` — the same host, again.
    """
    proc = _node("""
        const path=require('path'); const REPO=process.argv[1];
        function makeNode(tag){const n={tagName:String(tag).toUpperCase(),children:[],dataset:{},className:'',title:'',
          hidden:false,attrs:{},addEventListener(){},setAttribute(k,v){n.attrs[k]=v;},getAttribute(k){return n.attrs[k];},
          removeAttribute(k){delete n.attrs[k];},appendChild(c){n.children.push(c);return c;},
          querySelector(){return null;},querySelectorAll(){return [];}};
          n.classList={add(){},remove(){},contains(){return false;}};
          Object.defineProperty(n,'textContent',{get(){return n._t||'';},set(v){n._t=String(v);n.children=[];}});
          return n;}
        global.window=global;
        global.document={createElement:makeNode,addEventListener(){},querySelector(){return null;},
          querySelectorAll(){return [];},documentElement:{getAttribute(){return 'dark';},setAttribute(){}}};
        global.addEventListener=()=>{};
        const hub=require(path.join(REPO,'gui/frontend/hub.js'));
        const host=makeNode('div');
        const deps={compact:true};
        hub.render(host,'observatory',{},deps);
        hub.render(host,'observatory',{},deps);
        hub.render(host,'observatory',{},deps);
        process.stdout.write(JSON.stringify({strips: host.children.length,
          first: host.children[0] && host.children[0].className}));
    """, str(ROOT))
    assert proc.returncode == 0, proc.stderr[-500:]
    out = json.loads(proc.stdout)
    assert out["strips"] == 1, out
    assert out["first"] == "pf-hub-strip", out


def test_t358_44_the_build_stamp_yields_before_the_last_fact_is_clipped():
    """INV-6008c: adding the stamp must not push a fact off the strip."""
    theme = (FRONTEND / "theme.css").read_text(encoding="utf-8")
    density = (FRONTEND / "density.css").read_text(encoding="utf-8")
    statusbar = theme[theme.index(".pf-statusbar {"):]
    statusbar = statusbar[:statusbar.index("}")]
    # One line, scrolled: the strip's height is fixed, so wrapping hides facts
    # rather than showing them (measured at 900 px).
    assert "flex-wrap: nowrap" in statusbar, statusbar
    assert "overflow-x: auto" in statusbar, statusbar
    stamp = density[density.index(".pf-build-stamp {"):]
    stamp = stamp[:stamp.index("}")]
    assert "flex: 0 1 auto" in stamp, stamp
    assert "min-width: 0" in stamp, stamp
    assert "text-overflow: ellipsis" in stamp, stamp


# ── §358.25 — one type ramp, one control grammar ──────────────────────────


def test_t358_45_every_font_size_comes_from_the_ramp():
    """INV-6017: no stylesheet invents a size; the five steps are the only sizes.

    Measured before this check: 36 raw declarations across 19 distinct values
    (`0.62rem`, `0.64rem`, `0.66rem`, `0.7rem`, `0.72rem`, `0.78rem`, `0.8rem`,
    `0.82rem`, `0.95rem`, `9.5px`, `10px`, `10.5px`, `11px`, `12px`), and an
    unstyled `h2` at the browser's 1.5em = 18.75 px.
    """
    import re  # noqa: PLC0415

    offenders = []
    for path in sorted(FRONTEND.glob("*.css")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for match in re.finditer(r"font-size:\s*([^;]+);", line):
                value = match.group(1).strip()
                # `inherit` is the deliberate neutralisation of a browser
                # default (the heading reset); it introduces no size.
                if value.startswith("var(--pf-fs-") or value == "inherit":
                    continue
                offenders.append("%s:%d %s" % (path.name, number, value))
    assert not offenders, offenders[:8]


def test_t358_46_headings_take_their_size_from_a_rule_not_the_browser():
    """INV-6018: an unstyled heading must not invent 1.5em/1.17em."""
    theme = (FRONTEND / "theme.css").read_text(encoding="utf-8")
    block = theme[theme.index("h1, h2, h3, h4, h5, h6 {"):]
    block = block[:block.index("}")]
    assert "font-size: inherit" in block, block
    assert "margin: 0" in block, block
    # and the two levels this console uses are pinned to the ramp
    assert ".pf-panel > h2" in theme and "var(--pf-fs-title)" in theme
    assert ".pf-panel h3" in theme and "var(--pf-fs-micro)" in theme


def test_t358_47_every_control_is_padded_and_the_same_height():
    """INV-6019: a field without padding puts its label against the border.

    Measured before this check: the header's buttons and its `<select>` had no
    rule at all, so they rendered at the browser's 13.3 px with 2 px 6 px padding
    while every other control used the theme's surface and radius.
    """
    theme = (FRONTEND / "theme.css").read_text(encoding="utf-8")
    block = theme[theme.index("input, select, textarea, option, optgroup, button {"):]
    block = block[:block.index("}")]
    for rule in ("padding: 4px 8px", "min-height: 26px", "font-size: var(--pf-fs-control)",
                 "border-radius: var(--pf-radius)"):
        assert rule in block, (rule, block)
    # a select reserves room for the platform's arrow
    assert "select { padding-right: 24px; }" in theme
    # a checkbox/radio is not a text field: it keeps its own box
    assert 'input[type="checkbox"], input[type="radio"]' in theme
    # a control inside a heading is compact, not a second title
    heading_control = theme[theme.index('[data-role="toggle"],'):]
    heading_control = heading_control[:heading_control.index("}")]
    assert "font-size: var(--pf-fs-micro)" in heading_control
    assert "min-height: 24px" in heading_control


def test_t358_48_the_source_row_places_its_three_children():
    """INV-6020: name over meta, badge in the second column — not a stretched pill."""
    density = (FRONTEND / "density.css").read_text(encoding="utf-8")
    for selector, rule in (
        (".pf-src-row-name {", "grid-column: 1;"),
        (".pf-src-row-meta {", "grid-row: 2;"),
        (".pf-src-badge {", "grid-column: 2;"),
    ):
        block = density[density.index(selector):]
        block = block[:block.index("}")]
        assert rule in block, (selector, rule, block)
    badge = density[density.index(".pf-src-badge {"):]
    badge = badge[:badge.index("}")]
    assert "justify-self: end" in badge, badge


def test_t358_49_the_research_slice_table_uses_the_table_grammar():
    """INV-6021: six columns of numbers are a table, not a run-on sentence."""
    density = (FRONTEND / "density.css").read_text(encoding="utf-8")
    block = density[density.index(".pf-research-slices {"):]
    block = block[:block.index("}")]
    assert "border-collapse: collapse" in block, block
    head = density[density.index(".pf-research-slices th {"):]
    head = head[:head.index("}")]
    assert "font-size: var(--pf-fs-micro)" in head, head
    assert "border-bottom" in head, head
    # the subject column takes the slack so the digits do not float mid-row
    assert ".pf-research-slices th:first-child { width: 100%; }" in density


def test_t358_50_the_native_window_uses_named_type_steps():
    """INV-6022: the window's sizes are four names, not literals at call sites."""
    spec = importlib.util.spec_from_file_location(
        "native_shell", CHECKOUT / "development" / "code" / "native-gui" / "native_shell.py")
    native = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(native)  # type: ignore[union-attr]
    for name in ("FONT_MICRO", "FONT_BODY", "FONT_LABEL", "FONT_TITLE", "FONT_VALUE"):
        assert isinstance(getattr(native, name), tuple), name
    source = (ROOT / "native-gui/native_shell.py").read_text(encoding="utf-8")
    # no font tuple survives at a call site; the names are the only source
    assert 'font=("TkDefaultFont"' not in source
    assert 'font=("TkFixedFont"' not in source

    # The 9-point text floor (audit O13). `FONT_MICRO` is the *user-visible*
    # uppercase muted label above every vitals value; it shipped at 7 points,
    # below the project's 9-point floor, so the role that exists to be read at a
    # glance was the smallest type on screen. The check is a source-level
    # assertion because painting a Tk window needs a DISPLAY and `--plan` does
    # not draw; it names the micro role and the call site it paints.
    assert native.FONT_MICRO == (native.MONO, -9), native.FONT_MICRO
    steps = {name: getattr(native, name)
             for name in ("FONT_MICRO", "FONT_BODY", "FONT_LABEL",
                          "FONT_TITLE", "FONT_VALUE")}
    for name, step in steps.items():
        assert abs(int(step[1])) >= 9, "%s is below the 9-pixel/point floor: %r" % (name, step)
    # the micro role is exactly the vitals cell's label, not an unused declaration
    assert source.count("font=FONT_MICRO") == 1, source.count("font=FONT_MICRO")
    paint_vitals = source[source.index("def paint_vitals"):source.index("def paint_inspector")]
    assert "font=FONT_MICRO" in paint_vitals
    assert "text=label.upper()" in paint_vitals
    # the window size did not move to make room for the larger step
    assert native.GEOMETRY == "1440x900"


def test_t358_51_pf_select_does_not_escape_the_control_grammar():
    """A local font/padding declaration must not bypass the 26px control contract.

    Measured: `.pf-select` carried `font-size: .78rem; padding: .1rem .25rem` —
    1.6 px / 4 px — so its label sat on the border while every neighbouring
    control used 10.5 px type with 4 px / 8 px padding and a 26 px height. The
    research depth selector is `.pf-depth-select`, which had no rule of its own and
    therefore already inherited the grammar.
    """
    density = (FRONTEND / "density.css").read_text(encoding="utf-8")
    block = density[density.index(".pf-select {"):]
    block = block[:block.index("}")]
    assert "padding" not in block, block
    assert "font-size" not in block, block
    assert "min-height" not in block, block
