"""Bounded Swarm Activity projection, route and frontend contract."""
from __future__ import annotations

import json
import os
import subprocess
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


def _fixture(tasks: Path) -> Path:
    task = tasks / "run-activity"
    _write(task / "result.json", {
        "task_id": "run-activity", "mode": "swarm_convergence",
        "status": "completed", "verdict": "converged",
        "winner": "hermes", "rounds": 1,
        "members": [{"harness": "hermes", "state": "active", "decided_at": 200.0},
                    {"harness": "pi", "state": "quarantined",
                     "decided_at": 201.0}],
        "agent_plan": {"selected": ["hermes", "pi"]},
        "agent_attempts": [
            {"agent": "hermes", "phase": "generate", "round": 1, "ok": True},
            {"agent": "pi", "phase": "generate", "round": 1, "ok": False},
        ],
        "route": {"answered_by": {"hermes": "llm-a"}},
    }, 300.0)
    _write(task / "activation.json", {
        "frozen_at": 100.0,
        "cells": [{"harness": "hermes", "llm": "llm-a", "eligible": True},
                  {"harness": "pi", "llm": "llm-b", "eligible": True}],
    }, 300.0)
    _write(task / "invocations" / "i1" / "start.json", {
        "invocation_id": "i1", "harness": "hermes", "phase": "generate",
        "started_at": 110.0,
    }, 300.0)
    _write(task / "invocations" / "i1" / "summary.json", {
        "invocation_id": "i1", "harness": "hermes", "phase": "generate",
        "status": "spawned", "ok": True, "effects": 2, "observations": 1,
    }, 300.0)
    _write(task / "invocations" / "i1" / "handoff.json", {
        "harness": "hermes", "phase": "generate", "status": "completed",
        "finished_at": "1970-01-01T00:02:40Z", "effects": [{"ts": 160.0}],
    }, 300.0)
    _write(task / "invocations" / "i2" / "start.json", {
        "invocation_id": "i2", "harness": "pi", "phase": "critique",
        "started_at": 120.0,
    }, 300.0)
    _write(task / "invocations" / "i2" / "summary.json", {
        "invocation_id": "i2", "harness": "pi", "phase": "critique",
        "status": "failed", "ok": False, "effects": 0, "reason": "exit 1",
    }, 300.0)
    _write(task / "invocations" / "i2" / "handoff.json", {
        "harness": "pi", "phase": "critique", "status": "failed",
        "finished_at": "1970-01-01T00:02:41Z", "effects": [],
    }, 300.0)
    (task / "ledger").mkdir(parents=True, exist_ok=True)
    (task / "ledger" / "agent_membership.jsonl").write_text(
        json.dumps({"harness": "hermes", "state": "active", "event": "membership.active",
                    "ts": 100.0, "llm": "llm-a"}) + "\n" +
        json.dumps({"harness": "pi", "state": "quarantined",
                    "event": "membership.quarantined", "cause": "l_provider_outage",
                    "ts": 201.0, "llm": "llm-b"}) + "\n",
        encoding="utf-8")
    (task / "session.jsonl").write_text(
        json.dumps({"type": "phase", "timestamp": "1970-01-01T00:02:05Z",
                    "payload": {"name": "generate", "status": "running"}}) + "\n",
        encoding="utf-8")
    _write(task / "runtime" / "events.jsonl",
           json.dumps({"id": "u1", "kind": "subagent", "owner": "run-activity",
                       "label": "hermes", "state": "running"}) + "\n", 300.0)
    return task


def test_swarm_activity_projects_agents_flows_events_and_summary(tmp_path):
    from adverge.observability.swarm_activity import build_swarm_activity

    tasks = tmp_path / "tasks"
    _fixture(tasks)
    payload = build_swarm_activity(tasks)
    assert payload["available"] is True
    assert payload["task_id"] == "run-activity"
    assert payload["mode"] == "swarm_convergence"
    assert payload["activity_source"] == "invocations"
    assert payload["summary"]["agents"] == 2
    assert payload["summary"]["invocations"] == 2
    assert payload["summary"]["invocations_ok"] == 1
    assert payload["summary"]["invocations_failed"] == 1
    assert payload["summary"]["phases"] == 2
    assert payload["summary"]["live_units"] == 1
    agents = {row["agent"]: row for row in payload["agents"]}
    assert agents["hermes"]["winner"] is True
    assert agents["hermes"]["state"] == "active"
    assert agents["pi"]["state"] == "quarantined"
    assert agents["pi"]["failed"] == 1
    assert {row["phase"] for row in payload["flows"]} == {"generate", "critique"}
    assert payload["window"]["duration_s"] is not None
    assert payload["truncated"] is False
    assert payload["unreadable"] == []


def test_swarm_activity_is_bounded_and_reports_unreadable(tmp_path):
    from adverge.observability.swarm_activity import build_swarm_activity

    tasks = tmp_path / "tasks"
    bad = tasks / "bad"
    _write(bad / "result.json", "{not json", 500.0)
    _fixture(tasks)
    payload = build_swarm_activity(tasks)
    assert payload["task_id"] == "bad"
    assert payload["detail"] if "detail" in payload else True
    assert payload["unreadable"][0]["source"] == "result.json"

    many = tasks / "many"
    _write(many / "result.json", {
        "task_id": "many",
        "agent_attempts": [{"agent": "a%d" % (i % 70), "phase": "generate",
                            "ok": True} for i in range(700)],
    }, 600.0)
    payload = build_swarm_activity(tasks, task_id="many")
    assert payload["truncated"] is True
    assert len(payload["agents"]) <= 64
    missing = build_swarm_activity(tmp_path / "missing")
    assert missing["available"] is False
    assert "no task directory" in missing["detail"]


def test_swarm_activity_normalizes_sequential_phased_pattern_and_tasktree(tmp_path):
    """The same projection reads every ported mode's own record shape."""
    from adverge.observability.swarm_activity import build_swarm_activity

    tasks = tmp_path / "tasks"

    # Sequential chain: result.json steps + nested seq/invocations.
    seq = tasks / "seq-run"
    _write(seq / "result.json", {
        "task_id": "seq-run", "mode": "swarm_sequential", "status": "completed",
        "steps": [{"n": 1, "harness": "hermes", "decision": "accepted"},
                  {"n": 2, "harness": "omp", "decision": "failed",
                   "error": {"code": "E_SEQ_FAILED"}}],
        "members": [{"harness": "hermes"}, {"harness": "omp"}],
    }, 400.0)
    _write(seq / "seq" / "invocations" / "step-1-hermes" / "start.json",
           {"harness": "hermes", "phase": "sequential_step", "started_at": 1.0},
           400.0)
    _write(seq / "seq" / "invocations" / "step-1-hermes" / "summary.json",
           {"status": "ok", "ok": True, "effects": 1}, 400.0)
    payload = build_swarm_activity(tasks, task_id="seq-run")
    assert payload["available"] is True
    assert payload["mode"] == "swarm_sequential"
    assert payload["stage_label"] == "steps"
    assert {row["agent"] for row in payload["agents"]} == {"hermes", "omp"}
    assert {row["phase"] for row in payload["phases"]} == {"step-01", "step-02"}
    assert {row["phase"] for row in payload["flows"]} == {"step-01", "step-02"}

    # Phased: report-only task (no result.json), report is an older artifact.
    phased = tasks / "phased-run"
    _write(phased / "phases" / "report.json", {
        "mode": "swarm_phased", "status": "completed", "verdict": "ACCEPT",
        "explorers": 1, "team": 1, "rounds": 1, "attempts": 1,
        "max_retries": 0,
        "phase_calls": {
            "explore": [{"phase": "explore", "role": "explorer-01",
                         "attempt": 1, "status": "completed"}],
            "prove": [{"phase": "prove", "role": "member-01",
                       "attempt": 1, "round": 1, "status": "failed",
                       "error": "no text"}],
        },
    }, 300.0)
    _write(phased / "phases" / "attempt-01" / "explore" / "explorer-01" /
           "invocations" / "inv-1" / "start.json",
           {"harness": "phased", "phase": "explore", "started_at": 2.0}, 300.0)
    _write(phased / "phases" / "attempt-01" / "explore" / "explorer-01" /
           "invocations" / "inv-1" / "summary.json",
           {"status": "completed", "ok": True}, 300.0)
    payload = build_swarm_activity(tasks, task_id="phased-run")
    assert payload["available"] is True
    assert payload["mode"] == "swarm_phased"
    assert payload["status"] == "completed" and payload["verdict"] == "ACCEPT"
    assert payload["stage_label"] == "phases"
    agents = {row["agent"]: row for row in payload["agents"]}
    assert set(agents) == {"explorer-01", "member-01"}
    assert agents["member-01"]["state"] == "failed"
    assert {row["phase"] for row in payload["phases"]} == {"explore", "prove"}

    # Pattern report (no result.json): calls carry step + role.
    pattern = tasks / "pattern-run"
    _write(pattern / "pattern" / "review_a_draft" / "report.json", {
        "pattern": "review_a_draft", "work_kind": "review",
        "status": "completed", "retries": 0, "attempts": [],
        "calls": [{"step": "critics", "role": "critics-01",
                   "status": "completed"},
                  {"step": "verify", "role": "verify-check",
                   "status": "failed", "error": "rejected"}],
    }, 200.0)
    payload = build_swarm_activity(tasks, task_id="pattern-run")
    assert payload["mode"] == "swarm_phased"
    assert payload["stage_label"] == "steps"
    assert {row["phase"] for row in payload["phases"]} == {"critics", "verify"}
    assert {row["agent"] for row in payload["agents"]} == {"critics-01", "verify-check"}

    # Task-tree result: real call phases and role/lead/helper identities.
    tree = tasks / "tree-run"
    _write(tree / "result.json", {
        "task_id": "tree-run", "mode": "swarm_tasktree", "status": "completed",
        "verdict": "ACCEPT",
        "roles": {"lead": "pi", "helper-1": "hermes"},
        "helpers": ["hermes"], "lead": "pi",
        "agents": [{"name": "pi"}, {"name": "hermes"}],
        "agent_plan": {"selected": ["pi", "hermes"]},
        "agent_attempts": [
            {"agent": "pi", "phase": "plan", "kind": "lead_plan", "ok": True},
            {"agent": "hermes", "phase": "statement", "kind": "helper",
             "ok": False},
        ],
    }, 500.0)
    payload = build_swarm_activity(tasks, task_id="tree-run")
    assert payload["stage_label"] == "phases"
    assert {row["phase"] for row in payload["phases"]} == {"plan", "statement"}
    assert {row["agent"] for row in payload["agents"]} == {"pi", "hermes"}


def test_swarm_map_falls_back_to_activity_for_modes_without_graph_or_units(tmp_path):
    from adverge.observability.swarm_map import build_swarm_map

    tasks = tmp_path / "tasks"
    task = tasks / "tree-run"
    _write(task / "result.json", {
        "task_id": "tree-run", "mode": "swarm_tasktree", "status": "completed",
        "roles": {"lead": "pi", "helper-1": "hermes"},
        "agent_attempts": [
            {"agent": "pi", "phase": "plan", "ok": True},
            {"agent": "hermes", "phase": "statement", "ok": True},
        ],
    }, 300.0)
    payload = build_swarm_map(tasks)
    assert payload["available"] is True
    assert payload["task_id"] == "tree-run"
    assert payload["counts"]["total"] >= 4
    ids = {component["id"] for component in payload["components"]}
    assert {"agent:pi", "agent:hermes", "stage:plan", "stage:statement"} <= ids
    assert any(edge["source"] == "agent:hermes" and
               edge["target"] == "stage:statement" for edge in payload["edges"])
    assert payload["unreadable"] == []


def test_swarm_activity_route_is_registered_and_bounded(tmp_path, monkeypatch):
    from gui.backend.main import dispatch

    _fixture(tmp_path / "tasks")
    monkeypatch.chdir(tmp_path)
    code, body = dispatch("GET", "/api/v3/runs/swarm-activity", {})
    assert code == 200
    payload = body["payload"]
    assert payload["available"] is True
    assert payload["task_id"] == "run-activity"
    assert len(payload["agents"]) == 2


def test_frontend_static_and_dom_contract_for_swarm_activity():
    index = (FRONTEND / "index.html").read_text(encoding="utf-8")
    assert '<script src="swarm-activity.js"></script>' in index
    assert index.index('src="swarm-map.js"') < index.index('src="swarm-activity.js"')
    assert index.index('src="swarm-activity.js"') < index.index('src="agents-panels.js"')
    start = index.index('id="panel-agents-view"')
    block = index[start:index.index("</section>", start)]
    assert 'data-role="pf-swarm-activity"' in block
    assert index.count('data-panel="') == 17
    source = (FRONTEND / "swarm-activity.js").read_text(encoding="utf-8")
    assert "createElementNS" in source
    assert "textContent" in source
    assert "innerHTML" not in source
    assert "animate" not in source
    assert "rotateX" not in source and "rotateY" not in source
    assert "aria-label" in source
    panels = (FRONTEND / "agents-panels.js").read_text(encoding="utf-8")
    assert "pf-swarm-activity" in panels
    assert "AdvergeSwarmActivity" in panels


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
    removeAttribute(k) { delete this.attributes[k]; },
    appendChild(child) { child.parentNode = this; this.childNodes.push(child); return child; },
    removeChild(child) { const i = this.childNodes.indexOf(child); if (i >= 0) { this.childNodes.splice(i, 1); child.parentNode = null; } return child; },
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
const SA = require(process.argv[1]);
const payload = {
  available: true, task_id: "t1", mode: "swarm_convergence", status: "completed",
  activity_source: "invocations", window: {duration_s: 12.5},
  summary: {agents: 2, invocations: 3, phases: 2, effects: 1},
  agents: [
    {agent: "hermes", state: "active", shape: "circle", invocations: 2, ok: 2,
     failed: 0, effects: 1, phases: ["generate", "critique"], winner: true,
     latest: {phase: "critique", status: "spawned", detail: "1 effect"}},
    {agent: "pi", state: "quarantined", invocations: 1, ok: 0, failed: 1,
     phases: ["generate"]}
  ],
  phases: [{phase: "generate", count: 2, ok: 1, failed: 1, agents: ["hermes", "pi"]},
           {phase: "critique", count: 1, ok: 1, failed: 0, agents: ["hermes"]}],
  flows: [{agent: "hermes", phase: "generate", count: 1, ok: 1, failed: 0},
          {agent: "hermes", phase: "critique", count: 1, ok: 1, failed: 0},
          {agent: "pi", phase: "generate", count: 1, ok: 0, failed: 1}],
  events: [{at: 160, kind: "invocation", agent: "hermes", phase: "generate",
            state: "ok", label: "spawned", detail: ""}],
  unreadable: []
};
const host = node("div");
const model = SA.activityModel(payload);
if (model.agents.length !== 2 || model.flows.length !== 3) {
  throw new Error("model normalization failed");
}
const rendered = SA.render(host, payload);
const nodes = walk(host);
const svg = nodes.filter((n) => n.tagName === "svg" && n.getAttribute("class") === "pf-activity-svg")[0];
if (!svg) { throw new Error("no activity svg"); }
if (svg.getAttribute("role") !== "img") { throw new Error("svg role missing"); }
if (!svg.getAttribute("aria-label").includes("2 agents")) { throw new Error("svg label missing"); }
const flows = nodes.filter((n) => n.tagName === "path" &&
  (n.getAttribute("class") || "").includes("pf-activity-flow"));
if (flows.length !== 3) { throw new Error("flow paths: " + flows.length); }
const agentList = nodes.filter((n) => (n.getAttribute("class") || "").includes("pf-activity-agent-list"))[0];
if (!agentList || agentList.childNodes.length !== 2) { throw new Error("agent list missing"); }
const shapeNodes = nodes.filter((n) => (n.getAttribute("class") || "").includes("pf-activity-shape"));
const shapeTags = new Set(shapeNodes.filter((n) => ["circle", "rect", "polygon"].includes(n.tagName)).map((n) => n.tagName));
if (shapeTags.size < 2) { throw new Error("shape encoding missing: " + Array.from(shapeTags)); }
const buttons = nodes.filter((n) => n.tagName === "button" && n.getAttribute("data-view-choice"));
if (buttons.length !== 2) { throw new Error("view buttons missing"); }
const agentView = nodes.filter((n) => n.getAttribute("data-view") === "agents")[0];
if (!agentView || !agentView.getAttribute("hidden")) { throw new Error("per-agent view must start hidden"); }
const textAll = nodes.map((n) => n.textContent).join(" | ");
if (!textAll.includes("hermes") || !textAll.includes("quarantined") ||
    !textAll.includes("Per-agent") || !textAll.includes("Recorded events")) {
  throw new Error("rendered text missing: " + textAll);
}
const big = SA.activityModel({available: true, agents: Array.from({length: 80}, (_, i) => ({agent: "a" + i, state: "active"}))});
if (big.agents.length !== SA.MAX_AGENTS || !big.truncated) { throw new Error("frontend cap failed"); }
const stepPayload = {
  available: true, task_id: "seq", mode: "swarm_sequential", status: "completed",
  stage_label: "steps", stage_label_singular: "step",
  activity_source: "attempts",
  summary: {agents: 1, attempts: 1, phases: 1},
  agents: [{agent: "hermes", state: "completed"}],
  phases: [{phase: "step-01", count: 1, ok: 1, failed: 0, agents: ["hermes"]}],
  flows: [], events: [], unreadable: []
};
const stepModel = SA.activityModel(stepPayload);
if (stepModel.stage_label !== "steps") { throw new Error("stage label ignored"); }
const stepHost = node("div");
SA.render(stepHost, stepPayload);
const stepNodes = walk(stepHost);
const stepSvg = stepNodes.filter((n) => n.tagName === "svg" &&
  n.getAttribute("class") === "pf-activity-svg")[0];
if (!stepSvg) { throw new Error("no-flow activity svg missing"); }
const stepText = stepNodes.map((n) => n.textContent).join(" | ");
if (!stepText.includes("step-01") || !stepText.includes("hermes") ||
    !stepText.includes("No agent-to-step flows recorded.") ||
    !stepText.includes("step-01 (1)")) {
  throw new Error("step/no-flow text missing: " + stepText);
}
const emptyHost = node("div");
SA.render(emptyHost, {available: false, detail: "no tasks"});
const emptyText = walk(emptyHost).map((n) => n.textContent).join(" ");
if (!emptyText.includes("Activity unavailable") || !emptyText.includes("no tasks")) {
  throw new Error("unavailable state missing");
}
process.stdout.write("OK");
"""


def test_frontend_dom_contract_for_swarm_activity():
    proc = subprocess.run(
        ["node", "-e", NODE_DOM, str(FRONTEND / "swarm-activity.js")],
        capture_output=True, text=True, timeout=30,
    )
    assert proc.returncode == 0, proc.stderr[-1200:] + proc.stdout[-400:]
    assert proc.stdout.strip() == "OK"
