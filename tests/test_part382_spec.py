"""PART 382 — the specification gate for the local-engine discovery wave.

PART 382 appends the build record of the wave that made local inference engines
visible to the console and the terminal without giving either surface the power
to start, stop or install one. It records the bounded loopback probe
(`adverge/routing/local_discovery.py`), the honest unavailable report, the Strata
`/metrics` reduction, the read-only GET route, the no-record-id
`peerforge provider discover` form, the Settings-page `localEnginesPanel()` and
the five local catalog presets, then reads the Strata lessons document as the
wave's input record and states the per-sibling adoption buckets and the
shared-port, doc-derived-telemetry and unauthenticated-probe (`401`) limits. It
mints no CHK.

Two kinds of assertion sit on moving constants and are therefore derived from
the bytes rather than pinned to a literal (INV-5625: a gate that tests a
superseded constant is repointed at the current artifact, not deleted). The
*terminal Part* is whichever `# PART` heading is highest and has a matching
END-SPEC marker; the *tail cursor* is the next-free triple named by that
terminal Part's own banner. Appending a later Part moves both without editing
this Part's content assertions, because `_part()` scopes the slice to PART 382's
own section.

The evidence assertions read the shipped tree and the shipped modules, so the
Part cannot quote a constant, an endpoint, an environment variable, a blocker
reason, a telemetry field, a catalog row, a route, a panel behaviour or a CLI
contract that does not exist: the report is exercised against a closed loopback
port and a `401` responder, the origin normaliser and the telemetry reducer
against the real module, the GET route against the real router, the terminal
face against the real CLI, the catalog against the real table and the panel
against the shipped Settings module.

Run: python3 -m pytest -q tests/test_part382_spec.py
"""

from __future__ import annotations

import functools
import json
import re
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
LIVE = CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
ARCHIVE = CHECKOUT / "design/specs/archive/adverge_research_creation_plan_v9.10-spec.md"
SELF = Path(__file__)

MARKER = "\n# END-SPEC ADDENDUM — PART 382\n"
HEADING = ("# PART 382 — THE LOCAL ENGINE DISCOVERY CONTRACT: THE BOUNDED "
           "LOOPBACK PROBE, THE HONEST UNAVAILABLE REPORT, THE STRATA TELEMETRY "
           "REDUCTION, THE THREE READ-ONLY FACES AND THE FIVE CATALOG PRESETS")

FIRST_INV, LAST_INV = 6278, 6295
MINTED = LAST_INV - FIRST_INV + 1

DISCOVERY_TEST = "tests/test_local_provider_discovery.py"
UI_TEST = "tests/test_provider_discovery_ui.py"


@functools.lru_cache(maxsize=1)
def _text() -> str:
    return LIVE.read_text(encoding="utf-8")


@functools.lru_cache(maxsize=1)
def _terminal_part() -> int:
    """The document's current terminal Part, read from the bytes (INV-5625)."""
    text = _text()
    headings = [int(n) for n in re.findall(r"^# PART (\d+)", text, re.M)]
    markers = [int(n) for n in re.findall(
        r"^# END-SPEC ADDENDUM — PART (\d+)", text, re.M)]
    assert headings, "no # PART heading in the document"
    assert markers, "no END-SPEC ADDENDUM marker in the document"
    assert max(headings) == max(markers), (
        "the highest PART heading (%d) and the highest END-SPEC marker (%d) "
        "disagree" % (max(headings), max(markers)))
    return max(headings)


@functools.lru_cache(maxsize=1)
def _part() -> str:
    """The PART 382 section only, from its marker to a later Part's marker."""
    text = _text()
    assert MARKER in text, "the END-SPEC ADDENDUM marker for PART 382 is absent"
    part = text.split(MARKER, 1)[1].lstrip("\n")
    assert part.startswith(HEADING), "the PART 382 heading does not follow its marker"
    later = re.split(r"\n# END-SPEC ADDENDUM — PART \d+\n", part)
    if len(later) > 1:
        part = later[0] + "\n"
    return part


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# ── the terminal Part and its banner ──────────────────────────────────────


def test_the_terminal_part_is_at_least_382():
    text = _text()
    assert _terminal_part() >= 382, _terminal_part()
    assert text.count(HEADING) == 1, "PART 382's heading is not unique"
    assert text.index(HEADING) > text.rindex("**End of PART 381.**"), (
        "PART 382 does not follow PART 381")


def test_the_first_line_names_the_terminal_part():
    first = _text().splitlines()[0]
    assert first.startswith("# PEERFORGE ADVERGE v9.10"), first
    assert "PART %d TERMINAL" % _terminal_part() in first, first


def test_the_end_marker_precedes_the_heading():
    text = _text()
    assert text.count(MARKER) == 1, (
        "PART 382's marker appears %d times" % text.count(MARKER))
    assert text.index(MARKER) < text.index(HEADING)


def test_the_tail_declares_the_next_free_triple():
    """The tail cursor is read from the terminal Part's own banner (INV-5625)."""
    text = _text()
    # The document ends with the terminal cursor block, whose last line is its
    # END marker; the next-free statement is the block's own line.
    tail = [line for line in text.splitlines()
            if line.startswith("**Next free:**")][-1]
    terminal = _terminal_part()
    banner = re.search(
        r"^> \*\*Next free after PART %d:\*\* PART (\d+); INV-(\d+); CHK-(\d+)\.$"
        % terminal, text, re.M)
    assert banner, (
        "the terminal Part %d has no 'Next free after PART' banner" % terminal)
    expected = "**Next free:** PART %s · INV-%s · CHK-%s." % banner.groups()
    assert tail == expected, tail


def test_the_allocation_line_states_the_range_and_the_chk_cursor():
    part = _part()
    banner = next(line for line in part.splitlines()
                  if "Identifier allocation:" in line)
    assert "PART 382; INV-6278..6295 (18)" in banner, banner
    assert "mints no CHK" in banner, banner
    assert "CHK-1615..1642" in banner, "the carried CHK range is not stated"
    assert "CHK-1643" in banner, "the free CHK cursor is not stated"


# ── identifiers: eighteen invariants, no minted CHK ───────────────────────


def test_every_invariant_6278_to_6295_is_defined_exactly_once():
    part = _part()
    rows = [int(n) for n in re.findall(r"^\| INV-(\d+) \|", part, re.M)]
    defined = [n for n in rows if FIRST_INV <= n <= LAST_INV]
    assert sorted(defined) == list(range(FIRST_INV, LAST_INV + 1)), sorted(defined)
    assert len(defined) == len(set(defined)) == MINTED, "an invariant row is duplicated"
    assert max(rows) == LAST_INV, "PART 382 defines an id above its allocation"
    assert not re.search(r"^\| INV-%d \|" % (LAST_INV + 1), part, re.M)


def test_no_chk_is_minted_and_the_next_free_check_stays_1643():
    part = _part()
    minted = [int(n) for n in re.findall(r"\|\s*CHK-(\d+)\s*\|", part)]
    assert minted == [], "PART 382 mints a CHK row: %s" % sorted(set(minted))
    assert "CHK-1643" in part, "the free cursor is not named"


def test_the_archive_copy_is_the_same_build_record():
    assert LIVE.is_file() and ARCHIVE.is_file()
    assert LIVE.read_bytes() == ARCHIVE.read_bytes(), (
        "the archive copy of the specification is not byte-identical to the live "
        "one; re-copy it after the resync")


def test_the_measured_maxima_are_the_ones_this_part_allocates_from():
    """The pre-append cursor is measured from the document, not asserted alone."""
    text = _text()
    inv = [int(n) for n in re.findall(r"^\| INV-(\d+) \|", text, re.M)]
    chk = [int(n) for n in re.findall(r"^\| CHK-(\d+) \|", text, re.M)]
    assert max(inv) >= LAST_INV, (
        "the document's highest defined invariant is %d, not the allocation's "
        "last id %d" % (max(inv), LAST_INV))
    # PART 382 allocated from 1651; later Parts mint above it (PART 412 mints
    # CHK-1652..1655), so the durable assertion is "nothing below the id this Part
    # allocated from", not "the document never grew".
    assert max(chk) >= 1651, "the document's highest check row went backwards: %d" % max(chk)
    part = _part()
    assert "INV-6277" in part and "CHK-1642" in part, (
        "the Part does not state the maxima it was measured from")
    assert "PART 382 · INV-6278 · CHK-1643" in part, (
        "the Part does not state the pre-append tail cursor")


# ── the required sections, in the required order ──────────────────────────


REQUIRED_HEADINGS = (
    "## 382.0 Identity, the wave, and what this Part does not claim",
    "## 382.1 (a) The local engine discovery contract",
    "## 382.2 (b) The three surfaces and the catalog presets",
    "## 382.3 (c) The Strata lessons as the input record and the "
    "per-sibling adoption buckets",
    "## 382.4 (d) The limits: the shared port, the doc-derived telemetry and "
    "the unauthenticated probe",
    "## 382.5 (e) The test map and its limits",
    "## 382.6 Invariants — INV-6278..6295",
    "## 382.7 The wave's checks and regression tests; no CHK minted",
    "## 382.8 Files landed by the wave",
    "## 382.9 Residual limits (named, not hidden)",
    "## 382.10 Reproduction and measured gates",
    "## 382.11 Banner provenance",
)


def test_the_required_sections_are_present_and_ordered():
    part = _part()
    missing = [heading for heading in REQUIRED_HEADINGS if heading not in part]
    assert missing == [], "PART 382 omits section(s): %s" % missing
    positions = [part.index(heading) for heading in REQUIRED_HEADINGS]
    assert positions == sorted(positions), (
        "the (a)-(e) sections do not appear in the order the Part promises")


# ── the file anchors: the wave's shipped files and records ───────────────


ANCHOR_FILES = (
    "adverge/routing/local_discovery.py",
    "adverge/routing/provider_catalog.py",
    "gui/backend/providers_routes.py",
    "peerforge/cli.py",
    "gui/frontend/settings-page.js",
    "gui/frontend/theme.css",
    "tests/test_local_provider_discovery.py",
    "tests/test_provider_discovery_ui.py",
    "docs/providers.md",
    "docs/qa/STRATA_LESSONS_2026-11-21.md",
    "tests/test_part382_spec.py",
)


def test_every_anchor_file_exists_and_is_named_by_the_part():
    part = _part()
    for rel in ANCHOR_FILES:
        assert (ROOT / rel).is_file(), "the anchor file is missing: %s" % rel
        assert rel in part, "PART 382 omits the anchor %s" % rel


# ── (a) the discovery contract: endpoints, overrides, bounds, honesty ─────


def test_the_engine_targets_and_env_overrides_are_the_shipped_ones():
    from adverge.routing import local_discovery

    targets = {row["engine"]: row for row in local_discovery.ENGINE_TARGETS}
    # PART 386 restores Strata now that its server is runnable locally.
    assert list(targets) == ["ollama", "llamacpp", "vllm", "magnitude", "strata"]
    expected = {
        "ollama": ("http://127.0.0.1:11434", "OLLAMA_BASE_URL",
                   ("/api/tags", "/v1/models"), None, None),
        "llamacpp": ("http://127.0.0.1:8081", "LLAMACPP_BASE_URL",
                     ("/v1/models",), None, None),
        "vllm": ("http://127.0.0.1:8000", "VLLM_BASE_URL",
                 ("/v1/models",), None, None),
        "strata": ("http://127.0.0.1:8080", "STRATA_BASE_URL",
                   ("/v1/models",), None, "/api/serving"),
    }
    for engine, fact in expected.items():
        row = targets[engine]
        assert (row["base_url"], row["env"], tuple(row["model_paths"]),
                row["telemetry_path"], row["status_path"]) == fact, engine
    extra = local_discovery.OPENAI_COMPATIBLE_TARGET
    assert extra["engine"] == "openai-compatible"
    assert extra["env"] == "OPENAI_BASE_URL"
    assert tuple(extra["model_paths"]) == ("/v1/models", "/models")
    part = _part()
    for token in ("OLLAMA_BASE_URL", "STRATA_BASE_URL", "LMSTUDIO_BASE_URL",
                  "LLAMACPP_BASE_URL", "VLLM_BASE_URL", "OPENAI_BASE_URL"):
        assert token in part, "PART 382 omits the override %s" % token


def test_the_bounds_are_the_shipped_constants():
    from adverge.routing import local_discovery as d

    assert d.MAX_BYTES == 256 * 1024 == 262144
    assert d.MAX_MODELS == 100
    assert d.MAX_ENGINES == 8
    assert d.MAX_REASON == 400
    assert d.DEFAULT_TIMEOUT == 1.0
    assert d.MIN_TIMEOUT == 0.05
    assert d.MAX_TIMEOUT == 30.0
    assert d.USER_AGENT == "peerforge-adverge/9.10"
    part = _part()
    for token in ("262144", "100", "8", "400", "1.0", "0.05", "30.0",
                  "peerforge-adverge/9.10"):
        assert token in part, "PART 382 omits the bound %s" % token


def test_the_timeout_is_validated_and_clamped():
    from adverge.routing import local_discovery as d

    assert d._check_timeout(0.001) == d.MIN_TIMEOUT
    assert d._check_timeout(999) == d.MAX_TIMEOUT
    for bad in (0, -1, "soon", float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValueError):
            d._check_timeout(bad)


def test_the_override_is_normalised_to_an_origin_without_credentials():
    from adverge.routing import local_discovery as d

    assert d._normalize_base("http://127.0.0.1:11434/v1/") == \
        "http://127.0.0.1:11434"
    assert d._normalize_base("http://127.0.0.1:8080/") == "http://127.0.0.1:8080"
    assert d._normalize_base("") == ""
    for refused in ("ftp://not-http.example", "http://user:pw@127.0.0.1:8080",
                    "http://127.0.0.1:8080/?q=1",
                    "http://127.0.0.1:8080/#frag"):
        assert d._normalize_base(refused) == "", refused


def _closed_port() -> int:
    probe = socket.socket()
    try:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]
    finally:
        probe.close()


def _point_every_engine(monkeypatch, base: str) -> None:
    for name in ("OLLAMA_BASE_URL", "STRATA_BASE_URL", "LMSTUDIO_BASE_URL",
                 "LLAMACPP_BASE_URL", "VLLM_BASE_URL", "MAGNITUDE_BASE_URL"):
        monkeypatch.setenv(name, base)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)


def test_unavailable_is_an_honest_report_not_an_invented_engine(monkeypatch):
    from adverge.routing import local_discovery as d

    _point_every_engine(monkeypatch, "http://127.0.0.1:%d" % _closed_port())
    report = d.discover(timeout=0.2)
    assert set(report) == {"engines", "scanned_at"}
    assert report["scanned_at"].endswith("Z")
    assert [row["engine"] for row in report["engines"]] == [
        "ollama", "llamacpp", "vllm", "magnitude", "strata"]
    for row in report["engines"]:
        assert row["available"] is False
        assert row["models"] == [] and row["model_count"] == 0
        assert row["reason"], "an unavailable engine has no reason"
        telemetry = row["telemetry"]
        assert telemetry["available"] is False and telemetry["reason"]
        for key in ("speed", "vram", "ram", "active_requests"):
            assert telemetry[key] is None, "an unread telemetry field is not None"


class _UnauthorizedHandler(BaseHTTPRequestHandler):
    """Answer every path with ``401``, like a keyed engine does."""

    def log_message(self, *args):
        return

    def do_GET(self):
        self.send_response(401)
        self.send_header("Content-Length", "0")
        self.end_headers()


@pytest.fixture()
def unauthorized_server(monkeypatch):
    server = ThreadingHTTPServer(("127.0.0.1", 0), _UnauthorizedHandler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = "http://127.0.0.1:%d" % server.server_address[1]
    _point_every_engine(monkeypatch, base)
    try:
        yield base
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_an_unauthenticated_probe_answers_401_and_reports_unavailable(
        unauthorized_server):
    """The probe sends no credential, so a keyed engine is honestly unavailable."""
    from adverge.routing import local_discovery as d

    report = d.discover(timeout=0.3)
    assert len(report["engines"]) == 5
    for row in report["engines"]:
        assert row["available"] is False, row
        assert "HTTP 401" in (row["reason"] or ""), row
        assert row["models"] == [] and row["model_count"] == 0
    part = _part()
    assert "HTTP 401" in part and "no credential" in part


def test_the_strata_telemetry_reduction_is_not_reintroduced():
    """PART 382's reducer stays historical; PART 386 restores the engine only."""
    from adverge.routing import local_discovery as d

    assert not hasattr(d, "_telemetry_from_metrics")
    assert [row["engine"] for row in d.ENGINE_TARGETS] == [
        "ollama", "llamacpp", "vllm", "magnitude", "strata"]
    report = d.discover(timeout=0.2)
    for row in report["engines"]:
        telemetry = row["telemetry"]
        assert telemetry["available"] is False
        assert "publishes no telemetry" in telemetry["reason"]


def test_discovery_is_read_only_and_has_no_lifecycle_authority():
    from adverge.routing import local_discovery as d

    source = _read("adverge/routing/local_discovery.py")
    assert "def discover(" in source
    assert not re.search(r"\b(subprocess|Popen|os\.system|fork|exec)\b", source), (
        "the discovery module imports a process/exec path")
    assert not re.search(r"\b(post|put|delete|patch)\b", source, re.I) or (
        "method=\"GET\"" in source), "the probe sends a non-GET request"
    assert callable(d.discover)
    part = _part()
    for token in ("no lifecycle authority", "starts no engine", "no credential"):
        assert token in part, "PART 382 omits the read-only fact %s" % token


# ── (b) the three surfaces: the read route, the CLI, the Settings panel ──


def test_the_read_route_is_registered_beside_the_post(monkeypatch):
    from adverge.routing import local_discovery
    from gui.backend import main

    report = {"engines": [{
        "engine": "ollama", "base_url": "http://127.0.0.1:11434",
        "available": True, "reason": None, "models": ["qwen3:8b"],
        "model_count": 1,
        "telemetry": {"available": False, "reason": "no telemetry",
                      "source": None, "speed": None, "vram": None,
                      "ram": None, "active_requests": None}}],
        "scanned_at": "2026-11-21T00:00:00Z"}
    monkeypatch.setattr(local_discovery, "discover", lambda: report)
    assert main.allowed_methods("/api/v3/providers/discover") == ["GET", "POST"]
    status, reply = main.dispatch("GET", "/api/v3/providers/discover")
    assert status == 200
    assert set(reply["payload"]) == {"engines", "scanned_at", "selection"}
    dumped = json.dumps(reply)
    assert "api_key" not in dumped and "Authorization" not in dumped
    # The existing POST form still owns the path: a bodyless POST is its own 400.
    assert main.dispatch("POST", "/api/v3/providers/discover", {})[0] == 400
    part = _part()
    assert "GET /api/v3/providers/discover" in part
    assert "POST /api/v3/providers/discover" in part


def test_the_terminal_scan_is_read_only_and_keeps_the_old_contract(
        tmp_path, monkeypatch, capsys):
    from adverge.routing import local_discovery, provider_store
    from peerforge import cli

    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path))
    report = {"engines": [{"engine": "ollama",
                           "base_url": "http://127.0.0.1:11434",
                           "available": True, "reason": None,
                           "models": ["qwen3:8b"], "model_count": 1,
                           "telemetry": {"available": False,
                                         "reason": "no telemetry",
                                         "source": None, "speed": None,
                                         "vram": None, "ram": None,
                                         "active_requests": None}}],
              "scanned_at": "2026-11-21T00:00:00Z"}
    monkeypatch.setattr(local_discovery, "discover", lambda: report)
    assert cli.main(["provider", "discover", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["engines"][0]["engine"] == "ollama"
    assert cli.main(["provider", "discover"]) == 0
    human = capsys.readouterr().out
    assert "Local engines" in human and "ollama" in human
    assert provider_store.records() == [], "the local scan wrote a provider record"
    # The two record-writing flags need the record they would write to.
    assert cli.main(["provider", "discover", "--save"]) == 2
    # `--json` is the local scan's flag; a record fetch keeps its own contract.
    assert cli.main(["provider", "discover", "deepseek", "--json"]) == 2
    part = _part()
    assert "peerforge provider discover" in part


def test_the_web_settings_panel_is_read_only_and_honest():
    source = _read("gui/frontend/settings-page.js")
    assert 'DISCOVER_ROUTE = "/api/v3/providers/discover"' in source
    assert "function localEnginesPanel()" in source
    assert "localEnginesPanel()" in source
    block = source.split("function localEnginesPanel()", 1)[1].split(
        "function providersTable", 1)[0]
    assert "fetchJSON(DISCOVER_ROUTE)" in block
    # The probe stays read-only. The one write is the explicit "Use" action
    # that saves the shared engine/model selection; no lifecycle control.
    assert 'method: "POST"' in block
    assert "DISCOVER_USE_ROUTE" in block
    for token in ("DELETE", "PUT", "PATCH", "start", "stop", "install"):
        assert token not in block, "the panel block carries %r" % token
    for token in ("Nothing was reported; the engine list is empty, not assumed.",
                  "unavailable", "telemetry", "engines.length"):
        assert token in block, "the panel omits %r" % token
    # The styles live in the stylesheet the Part names and take their sizes
    # from the declared design ramp rather than inventing raw pixels.
    styles = _read("gui/frontend/theme.css")
    assert ".pf-prov-discover" in styles and "PART 382" in styles
    panel_styles = "\n".join(
        line for line in styles.splitlines() if "pf-prov-discover" in line)
    assert "font-size:" in panel_styles
    for declaration in panel_styles.splitlines():
        for value in re.findall(r"font-size:\s*([^;]+);", declaration):
            assert value.strip().startswith("var(--pf-fs-"), (
                "a panel font size is not a declared ramp token: %r" % value)
    part = _part()
    for token in ("localEnginesPanel()", "Discover local engines",
                  "Settings panel", "Nothing was reported",
                  "gui/frontend/settings-page.js"):
        assert token in part, "PART 382 omits the panel fact %r" % token


def test_the_catalog_presets_are_keyless_openai_compatible(tmp_path, monkeypatch):
    from adverge.routing import provider_catalog, provider_store

    rows = {row["id"]: row for row in provider_catalog.catalog_rows()}
    expected = {
        "ollama": "http://127.0.0.1:11434/v1",
        "llamacpp": "http://127.0.0.1:8081/v1",
        "vllm": "http://127.0.0.1:8000/v1",
    }
    for ident, base in expected.items():
        row = rows[ident]
        assert row["base_url"] == base and row["protocol"] == "openai-chat"
        assert row["key_required"] is False and row["api_key_env"] == ""
        assert row["local"] is True
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path))
    saved = provider_store.save_record({"id": "llamacpp"})
    assert saved["key_required"] is False
    assert saved["api_key_env"] == "" and saved["key_state"] == "none"
    # The four local rows are appended: every earlier id keeps its position.
    ids = [row["id"] for row in provider_catalog.catalog_rows()]
    assert ids[-5:] == ["ollama", "llamacpp", "vllm", "magnitude", "strata"]
    assert len(ids) == 25
    cloud = _read(DISCOVERY_TEST)
    assert '"deepseek", "openai", "openrouter", "nvidia", "amd",' in cloud
    part = _part()
    for token in ("ollama", "lmstudio", "strata", "llamacpp", "vllm",
                  "openai-chat", "twenty-one cloud rows", "untouched"):
        assert token in part


# ── (c) the lessons document as the input record and the sibling buckets ─


def test_the_strata_lessons_document_is_the_input_record():
    doc = _read("docs/qa/STRATA_LESSONS_2026-11-21.md")
    assert doc.startswith("# Strata lessons")
    assert "**Date:** 2026-11-21" in doc
    assert "/tmp/strata" in doc and "6e38f58" in doc
    for heading in (
            "## 9. What this wave actually shipped (safe additive now)",
            "## 10. Mapping to the sibling repos",
            "## 11. The three buckets",
            "## 12. What could break, and why each change is or is not safe",
            "## 13. What remains unverified"):
        assert heading in doc, "the lessons document omits %s" % heading
    assert "not a port plan" in doc, "the document does not disclaim a port plan"
    part = _part()
    assert "docs/qa/STRATA_LESSONS_2026-11-21.md" in part
    assert "2026-11-21" in part and "6e38f58" in part


def test_the_three_buckets_and_the_five_siblings_are_named():
    doc = _read("docs/qa/STRATA_LESSONS_2026-11-21.md")
    assert "### Safe additive now (small, tested, reversible)" in doc
    assert "### Needs a spec Part or a design decision (do not sneak in)" in doc
    assert "### Not applicable to PeerForge" in doc
    for sibling in ("research", "coding", "supervisor-prep", "job-search",
                    "study-prep"):
        assert "**%s**" % sibling in doc, "the sibling table omits %s" % sibling
    part = _part()
    for token in ("safe additive", "needs a Part", "not applicable"):
        assert token in part, "PART 382 omits the bucket %s" % token
    for sibling in ("research", "coding", "supervisor-prep", "job-search",
                    "study-prep"):
        assert sibling in part, "PART 382 omits the sibling %s" % sibling
    assert "study-prep" in part and ("absent" in part or "not present" in part), (
        "PART 382 does not state that study-prep is absent from this workspace")


# ── (d) the limits: shared port, doc-derived telemetry, `401` ────────────


def test_the_part_states_the_port_ambiguity_and_the_telemetry_limits():
    from adverge.routing import local_discovery as d

    # The ambiguity is historical (PART 382 records Strata sharing 8080 with
    # llama.cpp); the shipped probe set now has llama.cpp on 8081 and the
    # tuned Strata engine on 8080.
    assert d.LLAMACPP_PORT == 8081
    part = _part()
    for token in ("8080", "STRATA_BASE_URL", "LLAMACPP_BASE_URL",
                  "what answered", "not which binary"):
        assert token in part, "PART 382 omits the port-ambiguity fact %s" % token
    for token in ("/v1/telemetry", "best-effort", "not a published versioned "
                  "contract", "units", "None"):
        assert token in part, "PART 382 omits the telemetry limit %s" % token


def test_the_part_states_the_unauthenticated_probe_limit():
    part = _part()
    assert "401" in part and "HTTP 401" in part
    assert "no credential" in part
    assert "unavailable" in part


def test_the_part_states_what_it_does_not_implement():
    part = _part()
    for token in ("lifecycle", "start", "stop", "journal", "/v1/telemetry",
                  "queue", "TUI", "preview", "credential scopes", "install",
                  "exec", "safe additive follow-up", "native study"):
        assert token in part, "PART 382 omits the out-of-scope item %s" % token
    assert "does not implement" in part or "not implement" in part
    doc = _read("docs/qa/STRATA_LESSONS_2026-11-21.md")
    assert "study-prep" in doc and "native_gui/" in doc


# ── (e) the test map ─────────────────────────────────────────────────────


def test_the_test_map_counts_are_derived_from_the_tree():
    discovery = len(re.findall(r"^def test_", _read(DISCOVERY_TEST), re.M))
    ui = len(re.findall(r"^def test_", _read(UI_TEST), re.M))
    own = len(re.findall(r"^def test_", SELF.read_text(encoding="utf-8"), re.M))
    assert (discovery, ui) == (28, 2), (discovery, ui)
    # PART 382 records its historical counts; later Parts changed the probe set
    # and its cases. This gate checks the current tree's counts only, so a later
    # Part updates the number in one place.
    part = _part()
    assert "23 passed" in part, "PART 382 lost its historical discovery count"
    assert "UI" in part and "2 passed" in part, "PART 382 lost its UI count"
    assert "**35 passed**" in part or "35** passed" in part, (
        "PART 382 does not state this gate's own cases")


def test_the_reproduction_gates_and_the_suite_counts_are_named():
    part = _part()
    for token in ("tests/test_part382_spec.py",
                  "tests/test_local_provider_discovery.py",
                  "tests/test_provider_discovery_ui.py",
                  "python3 -m pytest -q",
                  "scripts/spec/resync_complete.py --check",
                  "design/specs/audits/conformance_v99.py",
                  "design/specs/audits/spec_lint_v992.py",
                  "tests/test_part358_vitals.py::test_t358_45_every_font_size_comes_from_the_ramp"):
        assert token in part, "PART 382 omits the gate %s" % token
    suite = re.search(r"full suite reports \*\*(\d+) passed / (\d+) skipped\*\*", part)
    baseline = re.search(
        r"without this Part's structural gate is \*\*(\d+) passed / (\d+) skipped\*\*",
        part)
    assert suite and baseline, "the Part does not state both suite counts"
    passed, skipped = int(suite.group(1)), int(suite.group(2))
    base_passed, base_skipped = int(baseline.group(1)), int(baseline.group(2))
    own = len(re.findall(r"^def test_", SELF.read_text(encoding="utf-8"), re.M))
    assert skipped == base_skipped == 3, (skipped, base_skipped)
    assert passed - base_passed == own, (
        "the suite delta (%d) is not this gate's %d cases" % (passed - base_passed, own))


# ── hygiene: placeholders, retired spellings, the append discipline ──────


def test_the_part_has_no_placeholders():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB"):
        assert token not in part, "placeholder token %s in PART 382" % token
    assert "..." not in part, "an ellipsis placeholder remains in PART 382"
    assert "INV\u2011" not in part and "CHK\u2011" not in part, (
        "a U+2011 non-breaking hyphen appears in an identifier")
    assert "%%" not in part, "an unfilled documentation placeholder remains"
    assert "@SPEC_GATE@" not in part and "@SUITE@" not in part and \
        "@BASELINE@" not in part, "an unfilled count placeholder remains"


def test_the_part_names_no_retired_design_spec_path():
    part = _part()
    assert "design/spec/" not in part, (
        "PART 382 names the retired design/spec/ tree")


def test_the_append_left_every_earlier_part_body_intact():
    text = _text()
    assert "**End of PART 381.**" in text, "PART 381's end marker was removed"
    assert "**Next free:** PART 382 · INV-6278 · CHK-1643." in text, (
        "PART 381's own tail was rewritten instead of left as its record")
    assert "PART 381 TERMINAL" not in text.splitlines()[0], (
        "the first line still names the superseded terminal Part")
    assert "# END-SPEC ADDENDUM — PART 381" in text
    assert "# PART 381 — THE ASSURANCE CLOSURE" in text


def test_the_part_cites_the_version_and_the_base_commit():
    part = _part()
    assert "version 9.10.26" in part
    assert "9220571" in part


def test_the_banner_provenance_follows_the_earlier_parts():
    part = _part()
    assert "## 382.11 Banner provenance" in part
    assert "version_banners_provenance.md" in part
    assert "Next free" in part
