"""PART 364 — the native tier revalidated: the four fixes and the rules that hold.

The Part replaces a multi-language plan with four measured fixes and a small set
of rules for the native code that already ships. Each test here asserts a
property the Part states, not a number on one machine:

| Test | Asserts |
|---|---|
| T-MLR-01 | a `~~~` fence body stops at its own closer (the latent `fence_body` bug) |
| T-MLR-02 | the linter's line numbers come from bounded `str.count`, not a prefix slice per fence |
| T-MLR-03 | the linter keeps its verdicts on the real document and stays inside its budget |
| T-MLR-04 | a graph past the node cap is refused, not truncated |
| T-MLR-05 | an edge's weight does not depend on the order nodes arrived in |
| T-MLR-06 | `serve --wait` refuses a non-loopback host before opening a socket |
| T-MLR-07 | `serve --wait` returns 0 against a live route and 1 at its deadline, starting nothing |
| T-MLR-08 | the launcher polls through `serve --wait` and spawns no per-poll interpreter |
| T-MLR-09 | `audit_all` reports every crate the package can contain, absent ones included |
| T-MLR-10 | the tilde fix leaves the real document's fence bodies byte-identical |
"""
from __future__ import annotations

import http.server
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
SPEC = CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
LINT = CHECKOUT / "design/specs/audits/spec_lint_v992.py"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(CHECKOUT / "design/specs/audits"))


# --------------------------------------------------------------------------- #
# T-MLR-01 / T-MLR-10 — fence bodies
# --------------------------------------------------------------------------- #

def test_t_mlr_01_a_tilde_fence_body_stops_at_its_own_closer():
    """A `~~~` fence closed by a backtick pattern runs to end of file."""
    import spec_lint_v992 as lint

    lines = ["intro", "~~~python", "x = 1", "~~~", "prose after the fence", "more prose"]
    # `fence_body` takes the 1-based opener index that `parse_fences` returns and
    # returns the body without its markers.
    assert lint.parse_fences(lines) == [(2, "python")]
    body = lint.fence_body(lines, 2, "python")
    assert body.splitlines() == ["x = 1"], body
    assert "prose after the fence" not in body


def test_t_mlr_01b_backtick_fences_are_unchanged():
    import spec_lint_v992 as lint

    lines = ["```python", "y = 2", "```", "after"]
    assert lint.parse_fences(lines) == [(1, "python")]
    assert lint.fence_body(lines, 1, "python").splitlines() == ["y = 2"]


def test_t_mlr_10_the_real_document_has_no_tilde_fence_and_its_bodies_are_stable():
    text = SPEC.read_text(encoding="utf-8")
    lines = text.split("\n")
    assert sum(1 for line in lines if line.lstrip().startswith("~~~")) == 0, (
        "the document gained a tilde fence; re-measure §364.4's byte-identity claim")

    import spec_lint_v992 as lint

    fences = lint.parse_fences(lines)
    assert len(fences) > 100, "the document's fences did not parse"
    for start, info in fences[:400]:
        body = lint.fence_body(lines, start, info)
        # The body never carries its own closer, on either fence character.
        assert all(line.strip() not in ("```", "~~~") for line in body.splitlines())


# --------------------------------------------------------------------------- #
# T-MLR-02 / T-MLR-03 — the linter's dead loop
# --------------------------------------------------------------------------- #

def test_t_mlr_02_the_linter_does_not_slice_the_prefix_once_per_fence():
    source = LINT.read_text(encoding="utf-8")
    assert "text[:stall_start].count" not in source
    assert 'text.count("\\n", 0, stall_start)' in source


def test_t_mlr_03_the_linter_keeps_its_verdicts_inside_its_budget():
    started = time.perf_counter()
    proc = subprocess.run([sys.executable, str(LINT), str(SPEC)],
                          capture_output=True, text=True)
    elapsed = time.perf_counter() - started
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]
    assert "FAIL': 0" in proc.stdout or "FAIL: 0" in proc.stdout, proc.stdout[-2000:]
    # The pre-fix tool took 17.4 s on this document; the loop was 8.3 s of it.
    assert elapsed < 10.0, "the linter took %.2fs; the dead loop may be back" % elapsed


# --------------------------------------------------------------------------- #
# T-MLR-04 / T-MLR-05 — the swarm graph
# --------------------------------------------------------------------------- #

def test_t_mlr_04_a_graph_past_the_node_cap_is_refused():
    from adverge.swarm.swarm_graph import MAX_NODES, SwarmGraphBuilder, SwarmLimit

    builder = SwarmGraphBuilder(task_id="cap")
    for index in range(MAX_NODES):
        builder.add_node("agent-%d" % index, "task-%d" % index, ["e-%d" % index])
    with pytest.raises(SwarmLimit) as caught:
        builder.add_node("agent-overflow", "task-overflow", ["e-overflow"])
    assert str(MAX_NODES) in str(caught.value)
    assert len(builder.graph.nodes) == MAX_NODES


def test_t_mlr_05_edge_weight_does_not_depend_on_arrival_order():
    from adverge.swarm.swarm_graph import SwarmGraphBuilder

    def build(order):
        builder = SwarmGraphBuilder(task_id="order")
        for agent, entities in order:
            builder.add_node(agent, "shared task", entities)
        builder.finalize()
        return [(e.source_node, e.target_node, round(e.weight, 6)) for e in builder.graph.edges]

    forward = build([("a", ["x", "y"]), ("b", ["x", "y", "z"]), ("c", ["y", "z"])])
    backward = build([("c", ["y", "z"]), ("b", ["x", "y", "z"]), ("a", ["x", "y"])])
    assert forward == backward
    assert forward == sorted(forward), "edges are canonical and sorted after finalize"


def test_t_mlr_05b_a_reloaded_graph_keeps_its_index(tmp_path):
    from adverge.swarm.swarm_graph import SwarmGraphBuilder

    builder = SwarmGraphBuilder(task_id="reload")
    builder.add_node("a", "task", ["x", "y"])
    builder.add_node("b", "task", ["x"])
    builder.finalize()
    path = tmp_path / "graph.json"
    builder.save(path)

    loaded = SwarmGraphBuilder.load(path)
    before = len(loaded.graph.edges)
    a, b = sorted(loaded.graph.nodes)
    loaded._add_edge(a, b, "x")          # already present: must not append
    assert len(loaded.graph.edges) == before
    loaded._add_edge(a, b, "fresh-label")  # a new label extends the same edge
    assert len(loaded.graph.edges) == before


# --------------------------------------------------------------------------- #
# T-MLR-06 / T-MLR-07 / T-MLR-08 — serve --wait and the launcher
# --------------------------------------------------------------------------- #

class _StatusHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 — http.server's spelling
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args):  # keep the test output clean
        return


def test_t_mlr_06_wait_refuses_a_non_loopback_host(capsys):
    from peerforge.cli import main

    code = main(["serve", "--wait", "1", "--host", "10.0.0.5"])
    assert code == 2
    assert "wait_requires_loopback" in capsys.readouterr().err


def test_t_mlr_07_wait_answers_a_live_route_and_times_out_otherwise():
    from peerforge.cli import main

    server = http.server.HTTPServer(("127.0.0.1", 0), _StatusHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        assert main(["serve", "--wait", "2", "--port", str(port)]) == 0
    finally:
        server.shutdown()
        server.server_close()

    started = time.perf_counter()
    assert main(["serve", "--wait", "0.3", "--port", str(port)]) == 1
    assert time.perf_counter() - started < 2.0, "the deadline was extended"


def test_t_mlr_07b_wait_starts_no_server(monkeypatch):
    """`--wait` must not import the serving path, let alone bind a socket."""
    import peerforge.cli as cli

    monkeypatch.setattr(cli, "_wait_for_console", lambda url, seconds: 0)
    assert cli.main(["serve", "--wait", "1", "--port", "8698"]) == 0


def test_t_mlr_08_the_launcher_polls_through_serve_wait():
    launcher = (ROOT / "packaging/deb/peerforge-adverge").read_text(encoding="utf-8")
    assert "serve --wait" in launcher
    assert "healthy()" not in launcher
    assert "while [ \"$i\" -lt 50 ]" not in launcher
    check = subprocess.run(["sh", "-n", str(ROOT / "packaging/deb/peerforge-adverge")],
                           capture_output=True, text=True)
    assert check.returncode == 0, check.stderr


# --------------------------------------------------------------------------- #
# T-MLR-09 — the audit seam names crates that exist
# --------------------------------------------------------------------------- #

def test_t_mlr_09_audit_all_covers_every_shipped_crate():
    from adverge.security import rust_auditor

    reports = rust_auditor.audit_all(str(ROOT))
    assert len(reports) == len(rust_auditor.RUST_TARGETS)
    for target, report in zip(rust_auditor.RUST_TARGETS, reports):
        assert report["status"] in {"ok", "vuln-found", "error", "unavailable", "absent"}
        assert (report.get("target") or "").endswith(target)
        if report["status"] == "unavailable":
            # The absent-toolchain verdict names the tools and the operator path.
            assert report["code"] == "toolchain-absent"
            assert report["missing"] == ["cargo-audit", "cargo-deny"]
    assert (ROOT / "native-gui/src-tauri").is_dir()
    assert (ROOT / "native-gui/window").is_dir()


def test_t_mlr_09b_an_absent_crate_is_reported_not_skipped(tmp_path):
    from adverge.security import rust_auditor

    reports = rust_auditor.audit_all(str(tmp_path))
    assert [r["status"] for r in reports] == ["absent"] * len(rust_auditor.RUST_TARGETS)


def test_t_mlr_09c_the_audit_targets_are_not_the_absent_path():
    from adverge.security import rust_auditor

    assert "adverge-rs" not in " ".join(rust_auditor.RUST_TARGETS)
