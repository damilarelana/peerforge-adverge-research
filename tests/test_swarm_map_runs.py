"""Live Swarm Map projection, recent runs, and the declared-not-built routes.

Covers the bounded backend projection (`adverge/observability/swarm_map.py`),
the capped deterministic recent-runs list, the honesty fixes for the stubbed
write/measurement routes, and the frontend static/DOM contract.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from adverge.paths import app_root

ROOT = app_root()
FRONTEND = ROOT / "gui" / "frontend"


def _write(path: Path, payload, mtime: float | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload), encoding="utf-8")
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def _graph(task_id: str) -> dict:
    return {
        "task_id": task_id,
        "phase": "convergence",
        "nodes": [
            {"id": "node_a", "agent_id": "agent-a", "degree": 1, "cluster_id": "c1",
             "verification": {"passed": True}},
            {"id": "node_b", "agent_id": "agent-b", "degree": 1, "cluster_id": "c1",
             "verification": {"status": "failed"}},
        ],
        "edges": [
            {"source": "node_a", "target": "node_b", "label": "shared_entity:x"},
            {"source": "node_a", "target": "node_missing", "label": "dangling"},
        ],
        "clusters": [{"id": "c1", "members": ["node_a", "node_b"], "size": 2}],
    }


def _events(path: Path, mtime: float | None = None) -> None:
    lines = [
        json.dumps({"id": "unit-1", "kind": "subagent", "owner": "t",
                    "label": "scout", "state": "running", "progress": "reading"}),
        json.dumps({"id": "unit-2", "kind": "job", "owner": "t",
                    "label": "verify", "state": "failed", "error": "exit 1"}),
        "not-json",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if mtime is not None:
        os.utime(path, (mtime, mtime))


def test_swarm_map_projects_bounded_graph_and_runtime_units(tmp_path):
    from adverge.observability.swarm_map import build_swarm_map

    tasks = tmp_path / "tasks"
    task = tasks / "run-1"
    _write(task / "swarm_graph.json", _graph("run-1"), 200.0)
    _events(task / "runtime" / "events.jsonl", 200.0)
    _write(task / "result.json", {"task_id": "run-1", "status": "completed",
                                  "mode": "swarm_convergence"}, 200.0)
    older = tasks / "run-old"
    _write(older / "swarm_graph.json", _graph("run-old"), 100.0)

    payload = build_swarm_map(tasks)
    assert payload["available"] is True
    assert payload["task_id"] == "run-1"
    assert payload["phase"] == "convergence"
    assert payload["run"]["status"] == "completed"
    statuses = {c["id"]: c["status"] for c in payload["components"]}
    assert statuses == {"unit-1": "running", "unit-2": "failed",
                        "node_a": "completed", "node_b": "failed"}
    assert payload["counts"]["total"] == 4
    assert payload["counts"]["by_status"]["failed"] == 2
    assert payload["edges"] == [{"source": "node_a", "target": "node_b",
                                 "label": "shared_entity:x"}]
    assert payload["clusters"] == ["c1"]
    assert payload["unreadable"] == []
    assert payload["truncated"] is False


def test_swarm_map_is_bounded_and_reports_unreadable_artifacts(tmp_path):
    from adverge.observability.swarm_map import MAX_COMPONENTS, build_swarm_map

    tasks = tmp_path / "tasks"
    task = tasks / "run-big"
    nodes = [{"id": "n%d" % i, "agent_id": "a%d" % i} for i in range(MAX_COMPONENTS + 6)]
    _write(task / "swarm_graph.json", {"task_id": "run-big", "nodes": nodes,
                                       "edges": [], "clusters": []}, 300.0)
    _events(task / "runtime" / "events.jsonl", 300.0)
    bad = tasks / "run-bad"
    _write(bad / "swarm_graph.json", "{not json", 400.0)

    payload = build_swarm_map(tasks)
    assert payload["task_id"] == "run-bad"
    assert payload["available"] is True
    assert payload["components"] == []
    assert payload["unreadable"][0]["source"] == "swarm_graph.json"
    assert "not valid JSON" in payload["unreadable"][0]["reason"]

    payload = build_swarm_map(tasks, task_id="run-big")
    assert payload["available"] is True
    assert len(payload["components"]) == MAX_COMPONENTS
    assert payload["truncated"] is True

    missing = build_swarm_map(tmp_path / "nope")
    assert missing["available"] is False
    assert "no task directory" in missing["detail"]


def test_recent_runs_are_capped_newest_first_and_keep_unreadable(tmp_path):
    from adverge.observability.run_record import RECENT_LIMIT, latest_run

    tasks = tmp_path / "tasks"
    base = time.time() - 1000
    for index in range(55):
        _write(tasks / ("run-%02d" % index) / "result.json",
               {"task_id": "run-%02d" % index, "status": "completed"},
               base + index)
    _write(tasks / "bad-1" / "result.json", "{broken", base + 500)
    _write(tasks / "bad-2" / "result.json", "[]", base + 501)
    # Same mtime tie: task id decides deterministically (descending).
    _write(tasks / "tie-a" / "result.json", {"task_id": "tie-a", "status": "completed"}, base + 10)
    _write(tasks / "tie-b" / "result.json", {"task_id": "tie-b", "status": "completed"}, base + 10)

    report = latest_run(tasks)
    assert len(report["recent"]) == RECENT_LIMIT
    assert report["runs"] == 57
    assert report["recent_limit"] == RECENT_LIMIT
    ids = [row["task_id"] for row in report["recent"]]
    assert ids[:2] == ["run-54", "run-53"]
    assert "run-07" in ids and "run-06" not in ids
    assert ids.index("tie-b") < ids.index("tie-a")
    assert report["last_run"]["task_id"] == "run-54"
    assert {row["task_id"] for row in report["unreadable"]} == {"bad-1", "bad-2"}
    assert any("not an object" in row["reason"] for row in report["unreadable"])


def test_routes_expose_recent_and_swarm_map(tmp_path, monkeypatch):
    from gui.backend.main import dispatch

    tasks = tmp_path / "tasks"
    task = tasks / "run-route"
    _write(task / "swarm_graph.json", _graph("run-route"))
    _events(task / "runtime" / "events.jsonl")
    _write(task / "result.json", {"task_id": "run-route", "status": "completed"})
    monkeypatch.chdir(tmp_path)

    code, body = dispatch("GET", "/api/v3/runs/status", {})
    assert code == 200
    assert body["payload"]["recent"][0]["task_id"] == "run-route"
    assert body["payload"]["last_run"]["task_id"] == "run-route"

    code, body = dispatch("GET", "/api/v3/runs/swarm-map", {})
    assert code == 200
    payload = body["payload"]
    assert payload["available"] is True
    assert payload["task_id"] == "run-route"
    assert len(payload["components"]) == 4


def test_declared_not_built_routes_do_not_fabricate_success():
    from gui.backend.main import (h_admission, h_admission_status,
                                  h_compaction_schedule, h_compaction_status,
                                  h_tests)

    status, body = h_tests({})
    assert status == 200
    payload = body["payload"]
    assert payload["declared"] is False and payload["measured"] is True
    assert payload["built"] is True
    assert payload["passed"] is None or isinstance(payload["passed"], int)
    assert payload["failed"] is None or isinstance(payload["failed"], int)
    assert isinstance(payload["min_required"], int)
    assert payload["status"] in ("no_marker", "unreadable", "failed",
                                 "below_minimum", "passed")

    status, body = h_admission({"subject": "build-1", "decision": "admit"})
    assert status == 501
    assert body["error"] == "declared_not_built"
    assert body["payload"]["built"] is False
    assert body["payload"]["measured"] is False
    assert "recorded" not in body["payload"]

    status, body = h_compaction_schedule({"window": "nightly", "policy": "retain-30d"})
    assert status == 501
    assert body["error"] == "declared_not_built"
    assert "scheduled" not in body["payload"]
    assert body["payload"]["built"] is False

    assert h_admission({"subject": "x"})[0] == 400
    assert h_admission({"subject": "x", "decision": "maybe"})[0] == 400
    assert h_compaction_schedule({"window": "nightly"})[0] == 400

    for status_handler in (h_admission_status, h_compaction_status):
        code, body = status_handler({})
        assert code == 200
        assert body["payload"]["built"] is False
        assert body["payload"]["measured"] is False


def test_frontend_static_contract_for_map_and_recent_runs():
    index = (FRONTEND / "index.html").read_text(encoding="utf-8")
    assert '<script src="swarm-map.js"></script>' in index
    assert index.index('src="swarm-map.js"') < index.index('src="agents-panels.js"')
    start = index.index('id="panel-agents-view"')
    block = index[start:index.index("</section>", start)]
    assert 'data-role="pf-swarm-map"' in block
    assert 'data-role="pf-recent-runs"' in block
    # No new panel container or destination was added.
    assert index.count('data-panel="') == 17

    source = (FRONTEND / "swarm-map.js").read_text(encoding="utf-8")
    assert "createElementNS" in source
    assert "textContent" in source
    assert "innerHTML" not in source
    assert "animate" not in source
    assert "rotateX" not in source and "rotateY" not in source
    assert 'role", "img"' in source or '"role": "img"' in source or 'setAttribute("role", "img")' in source
    assert "aria-label" in source
    assert "pf-swarm-list" in source


NODE_DOM = r"""
const fs = require("fs");
function node(tag, ns) {
  var cls = "";
  var self = {
    tagName: tag, namespaceURI: ns || null, attributes: {}, childNodes: [],
    textContent: "", parentNode: null,
    get className() { return cls; },
    set className(v) { cls = String(v); self.attributes["class"] = cls; },
    get firstChild() { return this.childNodes[0] || null; },
    setAttribute(k, v) { this.attributes[k] = String(v); if (k === "class") { self.className = String(v); } },
    getAttribute(k) { return this.attributes[k]; },
    appendChild(child) { child.parentNode = this; this.childNodes.push(child); return child; },
    removeChild(child) {
      const i = this.childNodes.indexOf(child);
      if (i >= 0) { this.childNodes.splice(i, 1); child.parentNode = null; }
      return child;
    },
    addEventListener() {},
    querySelector() { return null; },
    get innerHTML() { throw new Error("innerHTML must not be used"); },
    set innerHTML(v) { throw new Error("innerHTML must not be used"); }
  };
  return self;
}
global.document = {
  createElement(tag) { return node(tag); },
  createElementNS(ns, tag) { return node(tag, ns); }
};
function walk(root, out) {
  out = out || [];
  out.push(root);
  (root.childNodes || []).forEach((child) => walk(child, out));
  return out;
}
const SM = require(process.argv[1]);
const payload = {
  available: true, task_id: "t1", phase: "fanout",
  components: [
    {id: "u1", label: "scout", kind: "subagent", status: "running"},
    {id: "u2", label: "verify", kind: "job", status: "failed"},
    {id: "n1", label: "agent-a", kind: "agent", status: "completed"},
    {id: "n2", label: "agent-b", kind: "agent", status: "unknown"}
  ],
  edges: [{source: "u1", target: "n1", label: "e"},
          {source: "u1", target: "missing", label: "drop"}],
  counts: {total: 4}
};
const host = node("div");
const model = SM.mapModel(payload);
const rendered = SM.render(host, payload);
const nodes = walk(host);
const svg = nodes.filter((n) => n.tagName === "svg")[0];
if (!svg) { throw new Error("no svg"); }
if (svg.getAttribute("role") !== "img") { throw new Error("svg not role img"); }
if (!svg.getAttribute("aria-label").includes("4 components")) { throw new Error("missing svg label"); }
const groups = nodes.filter((n) => n.tagName === "g" && n.getAttribute("role") === "listitem");
if (groups.length !== 4) { throw new Error("expected 4 node groups, got " + groups.length); }
const labels = groups.map((g) => g.getAttribute("aria-label"));
if (!labels.some((l) => l.includes("scout") && l.includes("running") && l.includes("circle"))) {
  throw new Error("running label/shape missing: " + JSON.stringify(labels));
}
if (!labels.some((l) => l.includes("agent-b") && l.includes("unknown") && l.includes("dashed-square"))) {
  throw new Error("unknown label/shape missing");
}
const shapeTags = new Set(nodes.filter((n) => (n.getAttribute("class") || "").includes("pf-swarm-shape"))
  .filter((n) => n.tagName === "circle" || n.tagName === "rect" || n.tagName === "polygon")
  .map((n) => n.tagName));
if (shapeTags.size < 3) { throw new Error("shapes not distinct: " + Array.from(shapeTags)); }
const lines = nodes.filter((n) => n.tagName === "line" && (n.getAttribute("class") || "").includes("pf-swarm-edge"));
if (lines.length !== 1) { throw new Error("edge filter failed: " + lines.length); }
const list = nodes.filter((n) => (n.getAttribute("class") || "").includes("pf-swarm-list") &&
  n.tagName === "ul")[0];
if (!list || list.childNodes.length !== 4) { throw new Error("list fallback missing"); }
if (!model.truncated === false) { throw new Error("unexpected truncation"); }
const big = SM.mapModel({available: true, components: Array.from({length: 70}, (_, i) =>
  ({id: "c" + i, label: "c" + i, status: "queued"}))});
if (big.components.length !== SM.MAX_RENDER || !big.truncated) { throw new Error("frontend cap failed"); }
const emptyHost = node("div");
SM.render(emptyHost, {available: false, detail: "no tasks"});
const emptyText = walk(emptyHost).map((n) => n.textContent).join(" ");
if (!emptyText.includes("Map unavailable") || !emptyText.includes("no tasks")) {
  throw new Error("unavailable state missing");
}

const AP = require(process.argv[2]);
const runsHost = node("div");
AP.renderRecentRuns(runsHost, {
  payload: {
    runs: 3, recent_limit: 50,
    recent: [
      {task_id: "r-new", status: "completed", mode: "swarm_sequential", rounds: 2,
       cost_usd: 0.25},
      {task_id: "r-old", status: "failed", cost_usd: null}
    ],
    unreadable: [{task_id: "r-bad", reason: "not valid JSON"}]
  }
});
const runText = walk(runsHost).map((n) => n.textContent).join(" | ");
if (!runText.includes("r-new") || !runText.includes("$0.2500") ||
    !runText.includes("r-old") || !runText.includes("cost not measured") ||
    !runText.includes("r-bad") || !runText.includes("unreadable: not valid JSON")) {
  throw new Error("recent runs render missing: " + runText);
}
const modelRecent = AP.recentRunsModel({payload: {recent: [], runs: 0}});
if (!modelRecent.supported) { throw new Error("recent supported flag lost"); }
process.stdout.write("OK");
"""


def test_frontend_dom_contract_for_map_and_recent_runs():
    proc = subprocess.run(
        ["node", "-e", NODE_DOM, str(FRONTEND / "swarm-map.js"),
         str(FRONTEND / "agents-panels.js")],
        capture_output=True, text=True, timeout=30,
    )
    assert proc.returncode == 0, proc.stderr[-1200:] + proc.stdout[-400:]
    assert proc.stdout.strip() == "OK"
