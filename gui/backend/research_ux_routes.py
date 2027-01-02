#!/usr/bin/env python3
"""Research workbench routes (PART 373).

The status route answers "what is happening"; these answer "what was produced,
where did this sentence come from, and can I change direction". They are thin:
each handler reads the same files the loop wrote and returns the schema in
`adverge/retrieval/workbench.py` or `report.py`. No route owns a second copy of
the state, and no route starts an engine.

Every handler is POST except the two "latest" reads. The stdlib router does not
parse a query string, and a task id is a fact the caller should name rather
than hope the server guesses. The GET forms exist for a browser's first load
and always mean "the newest session".
"""
from __future__ import annotations

from pathlib import Path
import re
from typing import Any, Mapping

try:  # script invocation: gui/backend is on sys.path
    from research_routes import (_bad, _ok, _tasks_dir, _read_json,
                                 _chain_summary)
except ImportError:  # package invocation
    from gui.backend.research_routes import (_bad, _ok, _tasks_dir, _read_json,
                                             _chain_summary)

TERMINAL = ("completed", "failed", "halted", "error", "cancelled", "absent")


def _task_dir(task_id: str):
    if not task_id:
        return None
    path = _tasks_dir() / str(task_id)
    return path if path.is_dir() else None


def _latest_task():
    root = _tasks_dir()
    try:
        rows = sorted(root.glob("*/research_session.json"),
                      key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return None
    return rows[0].parent if rows else None


def _state(task_dir) -> dict:
    return _read_json(Path(task_dir) / "research_session.json") or {}


def _resolve(body):
    body = body if isinstance(body, dict) else {}
    task_id = str(body.get("task_id") or "")
    task_dir = _task_dir(task_id) if task_id else _latest_task()
    if task_dir is None:
        return None, (404, {"status": 404, "error": "unknown_task",
                            "fields": [task_id or "task_id"]})
    return task_dir, None


# ── plan ────────────────────────────────────────────────────────────────────


def h_research_plan(body):
    from adverge.retrieval.plan import (PlanError, build_plan, validate_plan)
    from adverge.retrieval.source_types import SourceTypeError, validate

    if not isinstance(body, dict):
        return _bad(["body"])
    question = str(body.get("question") or body.get("task") or "").strip()
    if not question:
        return _bad(["question"])
    category = str(body.get("category") or "general")
    try:
        source_types = validate(body.get("source_types")) if body.get("source_types") else None
    except SourceTypeError as exc:
        return _bad([exc.field], exc.reason)
    try:
        plan = build_plan(question, category,
                          answers=body.get("answers") if isinstance(body.get("answers"), dict) else None,
                          source_types=source_types,
                          depth=body.get("depth"),
                          breadth=body.get("breadth"),
                          output_format=body.get("output_format"))
        if body.get("approve"):
            plan = validate_plan(plan)
    except PlanError as exc:
        return _bad([exc.field], exc.reason)
    return _ok({"plan": plan})


# ── steering and run mode ──────────────────────────────────────────────────


def h_research_steer(body):
    from adverge.retrieval.steering import SteeringError, request
    from adverge.retrieval.session import lock_is_live

    if not isinstance(body, dict) or not str(body.get("instruction") or "").strip():
        return _bad(["instruction"])
    task_dir, error = _resolve(body)
    if error:
        return error
    state = _state(task_dir)
    if state.get("phase") in TERMINAL and not lock_is_live(task_dir / "research.lock"):
        return 409, {"status": 409, "error": "not_running",
                     "fields": [str(state.get("phase") or "absent")]}
    try:
        receipt = request(task_dir, str(body["instruction"]))
    except SteeringError as exc:
        return _bad(["instruction"], exc.reason)
    return _ok({"steer": receipt, "task_id": task_dir.name,
                "note": "applied at the next round boundary"})


def h_research_run_mode(body):
    import json
    import time

    if not isinstance(body, dict) or not body.get("run_mode"):
        return _bad(["run_mode"])
    mode = str(body["run_mode"])
    if mode not in ("live", "background", "auto_kill"):
        return _bad(["run_mode"], "expected live, background or auto_kill")
    task_dir, error = _resolve(body)
    if error:
        return error
    state = _state(task_dir)
    if state.get("phase") in TERMINAL:
        return 409, {"status": 409, "error": "not_running",
                     "fields": [str(state.get("phase") or "absent")]}
    path = task_dir / "research_run_mode.json"
    path.write_text(json.dumps({"run_mode": mode, "reason": str(body.get("reason") or ""),
                                "requested_at": time.time()}, indent=2),
                    encoding="utf-8")
    return _ok({"task_id": task_dir.name, "run_mode": mode,
                "note": "the loop applies the switch at its next checkpoint"})


# ── tree, evidence, report, logs, export ───────────────────────────────────


#: The step fields a tree row exposes (§6.6.1 renders these; the full record
#: stays on disk under `seq/step-<n>-<agent>/record.json`).
CHAIN_STEP_FIELDS = ("n", "agent", "decision", "commit", "lift")


def _step_row(step) -> dict:
    """One chain step in the fields the strip and the tree display."""
    if not isinstance(step, dict):
        return {}
    return {"n": step.get("n"),
            "agent": step.get("agent") or step.get("harness"),
            "decision": step.get("decision"),
            "commit": step.get("commit"),
            "lift": step.get("lift")}


def _question_for(task_dir: Path) -> str:
    """The run's question, as the file the run was started from holds it."""
    try:
        text = (Path(task_dir) / "task.md").read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    return text.splitlines()[0][:120] if text else ""


def _chain_tree(payload: dict, chain: dict, task_dir: Path) -> dict:
    """The `swarm_sequential` tree: the chain's recorded steps as nodes (§6.12).

    A chain is not the deep-research loop and writes no `research_session.json`,
    so the session-derived tree would claim an untitled `absent` question. The
    recorded step list is authoritative here: one node per decided step, and the
    same fact keys the status reader exposes, so a consumer can read either
    surface without a second poller.
    """
    rows = [_step_row(step) for step in chain.get("steps") or []]
    question = _question_for(task_dir) or "swarm_sequential run"
    nodes = [{
        "id": "root", "kind": "question", "parent": None,
        "label": question,
        "status": str(chain.get("status") or "absent"),
        "detail": {"mode": chain.get("mode"),
                   "pool_size": chain.get("pool_size"),
                   "sequence_length": chain.get("sequence_length")},
    }]
    for step in rows:
        nodes.append({
            "id": "step-%s" % step.get("n"), "kind": "step", "parent": "root",
            "label": "Step %s · %s · %s" % (step.get("n"), step.get("agent"),
                                            step.get("decision")),
            "status": str(step.get("decision") or "pending"),
            "detail": dict(step),
        })
    failed = chain.get("failed_step")
    # §6.12: the records hold counts (`spawned_harnesses: 2`), so the raw values
    # pass through and the derived counts are read from the summary, never
    # `len()` of an integer.
    spawned = chain.get("spawned_harnesses")
    skipped = chain.get("skipped_harnesses")
    payload.update({
        "task_id": task_dir.name,
        "phase": chain.get("status"),
        "mode": chain.get("mode"),
        "status": chain.get("status"),
        "stop_reason": chain.get("stop_reason"),
        "spawned_harnesses": spawned if spawned is not None else [],
        "skipped_harnesses": skipped if skipped is not None else [],
        "spawned_count": chain.get("spawned_count", 0),
        "skipped_count": chain.get("skipped_count", 0),
        "winner": None,
        "promoted": chain.get("promoted") or chain.get("winner"),
        "error": chain.get("error"),
        "failed_step": _step_row(failed) if isinstance(failed, dict) else None,
        "steps": rows,
        "chain": chain,
        "root": "root",
        "nodes": nodes,
        "counts": {"nodes": len(nodes), "steps": len(rows),
                   "spawned": chain.get("spawned_count", 0),
                   "skipped": chain.get("skipped_count", 0)},
    })
    return payload


def h_research_tree(body):
    from adverge.retrieval.workbench import tree

    task_dir, error = _resolve(body)
    if error:
        return error
    chain = _chain_summary(task_dir)
    if chain is not None:
        return _ok(_chain_tree(tree({}, task_dir), chain, task_dir))
    # A non-chain task keeps exactly the session-derived tree it always had.
    return _ok(tree(_state(task_dir), task_dir))


def h_research_evidence(body):
    from adverge.retrieval.workbench import node_evidence

    if not isinstance(body, dict) or not body.get("node_id"):
        return _bad(["node_id"])
    task_dir, error = _resolve(body)
    if error:
        return error
    return _ok(node_evidence(task_dir, _state(task_dir), str(body["node_id"])))


def h_research_report(body):
    from adverge.retrieval import report as report_mod

    body = body if isinstance(body, dict) else {}
    # GAP-UI-05: `format: cards` is the same read with the bounded projection
    # instead of the whole report. One route, one artifact, two shapes.
    if str(body.get("format") or "") == "cards":
        return h_research_cards(body)
    task_dir, error = _resolve(body)
    if error:
        return error
    report = report_mod.ensure_report(task_dir)
    if report is None:
        return 404, {"status": 404, "error": "no_report",
                     "fields": ["report.json"]}
    return _ok({"report": report})


#: GAP-UI-05: the card list is bounded at the route as well as in the
#: projection, so a caller cannot ask one task for an unbounded payload.
MAX_CARDS_PER_REQUEST = 40


def h_research_cards(body):
    """Prefab paper cards for the evidence drawer, bounded and record-free."""
    from adverge.retrieval import report as report_mod

    body = body if isinstance(body, dict) else {}
    task_dir, error = _resolve(body)
    if error:
        return error
    report = report_mod.ensure_report(task_dir)
    if report is None:
        return 404, {"status": 404, "error": "no_report",
                     "fields": ["report.json"]}
    try:
        limit = int(body.get("limit") or 20)
    except (TypeError, ValueError):
        return _bad(["limit"], "must be an integer")
    if limit < 1 or limit > MAX_CARDS_PER_REQUEST:
        return _bad(["limit"], "expected 1..%d" % MAX_CARDS_PER_REQUEST)
    rows = report_mod.cards(report, limit=limit)
    return _ok({"task_id": task_dir.name, "cards": rows, "count": len(rows),
                "limit": limit, "total": len(report.get("sources") or [])})



def h_research_claim(body):
    from adverge.retrieval import report as report_mod

    if not isinstance(body, dict) or not body.get("claim_id"):
        return _bad(["claim_id"])
    task_dir, error = _resolve(body)
    if error:
        return error
    report_mod.ensure_report(task_dir)
    claim = report_mod.find_claim(task_dir, str(body["claim_id"]))
    if claim is None:
        return 404, {"status": 404, "error": "unknown_claim",
                     "fields": [str(body["claim_id"])]}
    return _ok({"claim": claim, "task_id": task_dir.name})


#: The pipeline may emit a self-contained interactive deliverable beside the
#: report. HTML wins over the prose synthesis because an animation cannot be
#: represented as sections; the file is read as text and handed to a sandboxed
#: iframe. The cap is a local-host safety bound, not a contract on the content.
FINAL_OUTPUT_NAMES = ("final_output.html", "output.html", "report.html",
                      "synthesis.html")
MAX_FINAL_OUTPUT_BYTES = 5_000_000

FORMAL_SUFFIXES = {
    ".lean": ("lean", "Lean 4"),
    ".v": ("coq", "Coq"),
    ".thy": ("isabelle", "Isabelle"),
    ".agda": ("agda", "Agda"),
    ".smt2": ("smt2", "SMT-LIB"),
    ".tla": ("tla", "TLA+"),
}
FORMAL_TEXT_CAP = 65536
FORMAL_FILE_CAP = 8


def _formal_artifacts(task_dir: Path):
    """Formal source files the run wrote, bounded for the final reader.

    A report stays the answer. These rows let the reader show a Lean/Coq/…
    artifact beside it without turning a file extension into a proof claim.
    """
    from adverge import lean_ir_client

    mapped = lean_ir_client.mapping(task_dir)
    rows = []
    try:
        paths = sorted(task_dir.rglob("*"))
    except OSError:
        return rows
    for path in paths:
        if len(rows) >= FORMAL_FILE_CAP:
            break
        if not path.is_file():
            continue
        formal = FORMAL_SUFFIXES.get(path.suffix.lower())
        if not formal:
            continue
        try:
            raw = path.read_bytes()
            size = path.stat().st_size
        except OSError:
            continue
        try:
            relative = str(path.relative_to(task_dir))
        except ValueError:
            relative = path.name
        page_name = mapped.get(relative)
        gloss = lean_ir_client.page(page_name) if page_name else None
        rows.append({
            "path": relative,
            "name": path.name,
            "lang": formal[0],
            "label": formal[1],
            "bytes": size,
            "text": raw[:FORMAL_TEXT_CAP].decode("utf-8", errors="replace"),
            "truncated": len(raw) > FORMAL_TEXT_CAP,
            "gloss_page": page_name or None,
            "gloss": gloss,
        })
    return rows

#: The parent console's CSP forbids inline scripts, and a ``srcdoc`` frame
#: inherits that policy. The HTML route below sends its own policy for this one
#: sandboxed document, so an animation can execute; the resize shim is added
#: here because the parent cannot reach into an opaque-origin frame.
FINAL_RESIZE_SCRIPT = (
    "<script>(function(){"
    "function send(){var d=document.documentElement,b=document.body;"
    "var h=Math.max(d?d.scrollHeight:0,b?b.scrollHeight:0);"
    "try{parent.postMessage({type:'pf-final-height',height:h},'*')}catch(e){}}"
    "if(window.ResizeObserver){try{new ResizeObserver(send).observe("
    "document.body||document.documentElement)}catch(e){}}"
    "window.addEventListener('load',send);var n=0;"
    "var t=setInterval(function(){send();if(++n>20)clearInterval(t)},250);"
    # The sandboxed frame owns keyboard focus while the reader is inside it;
    # key events never bubble to the parent document. Forward Escape so the
    # modal's documented close key works there too.
    "document.addEventListener('keydown',function(e){"
    "if(e.key==='Escape'){e.preventDefault();"
    "try{parent.postMessage({type:'pf-final-key',key:'Escape'},'*')}catch(_e){}}"
    "});"
    "})();</script>"
)


def _read_final_html(task_dir):
    """(status, payload) for the first text/HTML deliverable, or (None, None)."""
    for name in FINAL_OUTPUT_NAMES:
        path = task_dir / name
        if not path.is_file():
            continue
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        if len(raw) > MAX_FINAL_OUTPUT_BYTES:
            return 413, {"status": 413, "error": "final_output_too_large",
                         "fields": [name], "bytes": len(raw),
                         "limit": MAX_FINAL_OUTPUT_BYTES}
        return 200, {"task_id": task_dir.name, "kind": "html", "name": name,
                     "html": raw.decode("utf-8", "replace"), "bytes": len(raw),
                     "limit": MAX_FINAL_OUTPUT_BYTES}
    return None, None


def _with_resize(html):
    if "</body>" in html.lower():
        at = html.lower().rfind("</body>")
        return html[:at] + FINAL_RESIZE_SCRIPT + html[at:]
    return html + FINAL_RESIZE_SCRIPT


def _paper_grounding(task_dir: Path, report: Any) -> dict:
    """The report's M1-M6 gate record, evaluated on demand for older reports."""
    if isinstance(report, Mapping):
        recorded = report.get("paper_grounding")
        if isinstance(recorded, Mapping) and recorded:
            return dict(recorded)
        try:
            from adverge.paper import readiness as paper_readiness
            return paper_readiness.evaluate(report, _state(task_dir))
        except Exception as exc:  # noqa: BLE001 - surface the failure, never pass
            return {"ran": False, "status": "failed", "non_blocking": False,
                    "measures": {}, "paper_ready": False,
                    "reasons": ["paper_gate_error:" + type(exc).__name__]}
    return {}


def _report_with_grounding(task_dir: Path, report: Any) -> dict:
    """Copy the report with its gate attached, so old reports render it too."""
    out = dict(report) if isinstance(report, Mapping) else {}
    gate = _paper_grounding(task_dir, report)
    if gate:
        out["paper_grounding"] = gate
    return out


def _task_plan(task_dir: Path) -> dict:
    """The run's plan when the orchestrator wrote one; {} otherwise."""
    try:
        import json
        data = json.loads((task_dir / "task_plan.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _source_route(task_dir: Path):
    """The recorded routing explanation, when the run has one."""
    state = _read_json(task_dir / "research_session.json")
    state = state if isinstance(state, dict) else {}
    route = state.get("query_understanding")
    if not isinstance(route, dict):
        return {}
    keys = ("domain", "coverage", "ambiguous", "confidence", "senses",
            "entities", "source_types", "adapters", "reason", "method",
            "tool_plan", "controller_plan", "executor", "executor_source",
            "applied", "domain_signals", "academic_withheld", "medical_floor")
    out = {key: route.get(key) for key in keys if key in route}
    # Which class of model read the prompt. The console shows this so a run can
    # explain why its route differs from an earlier one.
    decision = route.get("decision") if isinstance(route.get("decision"), dict) else {}
    if decision:
        out["understanding"] = {"harness": decision.get("harness") or "",
                                "model": decision.get("model") or "",
                                "provider": decision.get("provider") or ""}
    return out


def h_research_final_output(body):
    """The terminal deliverable: an HTML artifact when present, else synthesis.

    One route, two shapes. The caller does not need to know which form the run
    produced; the response names it so the modal can choose a text renderer or
    a sandboxed frame. A task with no report and no HTML is a 404, not an empty
    document. The HTML itself is fetched through ``final_output_html_response``
    over GET, which can carry the frame's own CSP.
    """
    from adverge.retrieval import report as report_mod

    task_dir, error = _resolve(body if isinstance(body, dict) else {})
    if error:
        return error
    status, payload = _read_final_html(task_dir)
    if status is not None:
        if status != 200:
            return status, payload
        # The frame reads the document from the GET route; do not send the
        # same 5 MB through the JSON probe just to learn that it is HTML.
        payload = dict(payload)
        payload.pop("html", None)
        payload["source_route"] = _source_route(task_dir)
        payload["task_plan"] = _task_plan(task_dir)
        payload["formal"] = _formal_artifacts(task_dir)
        # The text answer travels beside the deliverable. The reader prefers
        # the answer and offers the HTML one click away; without these fields a
        # run that wrote both could only show the HTML, which is how a
        # generator's captured console became the "final output".
        report = report_mod.ensure_report(task_dir)
        if report is not None:
            payload.update({
                "question": report.get("question") or "",
                "phase": report.get("phase") or "",
                "synthesis": report.get("synthesis") or {},
                "markdown": report.get("markdown") or "",
                "counts": report.get("counts") or {},
                "diagrams": _run_diagrams(task_dir, report),
                "artifacts": _run_artifact_plan(task_dir, report),
                "paper_grounding": _paper_grounding(task_dir, report),
            })
        return _ok(payload)
    report = report_mod.ensure_report(task_dir)
    if report is None:
        return 404, {"status": 404, "error": "no_final_output",
                     "fields": ["report.json"] + list(FINAL_OUTPUT_NAMES)}
    # The floor: when the grounded answer is empty or its claims share none of
    # the question's vocabulary, ask the routed model directly and label the
    # answer ungrounded. The grounded report is still returned beside it, so the
    # reader can see both and knows which is which. Cached beside the session.
    direct = None
    floor = {}
    if report.get("external_handoff"):
        # An external engine's hand-off (AutoSim) is not a grounded research
        # answer: it has no claims, so the floor would "need" a model call every
        # time a reader opens the task. The invariant is that a read spends
        # nothing; the route renders the hand-off and says where the detail is.
        floor = {"needed": False, "reason": "external_handoff"}
    else:
        try:
            from adverge.config.loader import load_global_config
            from adverge.retrieval import direct_answer
            question = str(report.get("question") or "")
            floor = direct_answer.maybe(task_dir, question, report,
                                        load_global_config())
            direct = floor.get("answer")
        except Exception:  # noqa: BLE001 - the floor never blocks the grounded answer
            direct, floor = None, {}
    return _ok({"task_id": task_dir.name, "kind": "text",
                "question": report.get("question") or "",
                "phase": report.get("phase") or "",
                "synthesis": report.get("synthesis") or {},
                "markdown": report.get("markdown") or "",
                "counts": report.get("counts") or {},
                "diagrams": _run_diagrams(task_dir, report),
                "artifacts": _run_artifact_plan(task_dir, report),
                "source_route": _source_route(task_dir),
                "task_plan": _task_plan(task_dir),
                "formal": _formal_artifacts(task_dir),
                "paper_grounding": _paper_grounding(task_dir, report),
                "direct": direct,
                "floor": {"needed": bool(floor.get("needed")),
                          "reason": floor.get("reason") or "",
                          "overlap": floor.get("overlap") or {}}})


def final_output_html_response(task_id):
    """(status, html) for the GET frame route, with the resize shim."""
    task_dir, error = _resolve({"task_id": task_id})
    if error:
        return error[0], error[1]
    status, payload = _read_final_html(task_dir)
    if status is None:
        return 404, {"status": 404, "error": "no_final_output",
                     "fields": list(FINAL_OUTPUT_NAMES)}
    if status != 200:
        return status, payload
    return 200, _with_resize(payload["html"])


def _built_final_artifact(task_id, artifact_id):
    """(row, error) for one built final-output artifact.

    The id is resolved against the same planner the save route uses; a client
    never supplies a path. ``error`` is the ``(status, payload)`` pair the
    caller should return.
    """
    from adverge.retrieval import artifacts, progress, report as report_mod

    task_dir, resolve_error = _resolve({"task_id": task_id})
    if resolve_error:
        return None, None, resolve_error
    report = report_mod.ensure_report(task_dir)
    if report is None:
        return task_dir, None, (404, {"status": 404, "error": "no_report",
                                      "fields": ["report.json"]})
    state = _read_json(task_dir / "research_session.json")
    state = state if isinstance(state, dict) else {}
    pipeline = progress.derive(task_dir, state)
    built = artifacts.build(task_dir, str(report.get("question") or ""),
                            report, state, pipeline,
                            str(report.get("output_format") or "prose"))
    row = next((item for item in built
                if str(item.get("id")) == str(artifact_id)), None)
    if row is None:
        return task_dir, None, (404, {"status": 404, "error": "no_such_artifact",
                                      "fields": ["artifact"]})
    if row.get("status") != "built":
        return task_dir, None, (409, {"status": 409, "error": "artifact_not_built",
                                      "detail": row.get("reason") or ""})
    return task_dir, row, None


def final_output_artifact_response(task_id, artifact_id):
    """(status, bytes, mime, filename) for one built final-output artifact.

    The browser GET is read-only in intent but may build on demand (the artifact
    is a deliverable, not task state). It never accepts a path from the client:
    the id is resolved against the same planner used by the save route.
    """
    _task_dir, row, error = _built_final_artifact(task_id, artifact_id)
    if error:
        status, payload = error
        return status, payload, "application/json", ""
    try:
        body = Path(str(row["path"])).read_bytes()
    except OSError as exc:
        return 500, {"status": 500, "error": "artifact_unreadable",
                     "detail": str(exc)[:200]}, "application/json", ""
    return 200, body, str(row.get("mime") or "application/octet-stream"), str(row.get("filename") or "")


def _advisory_backend():
    """The selected local decision backend; a seam for tests and operators."""
    from adverge.decision.backends import OllamaTypedBackend

    return OllamaTypedBackend()


def _advisory_record(task_dir: Path, record: dict) -> None:
    """Append one advisory review/decision to the task's audit ledger."""
    import json
    import time

    payload = {"at": time.time(), **record}
    path = task_dir / "advisory_reviews.jsonl"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, sort_keys=True) + "\n")


def h_research_final_output_review(body):
    """Run the optional local vision check on one rendered artifact.

    Advisory only: the result is recorded, never used to accept, reject, delete
    or rewrite anything. The response carries `advisory: true` and
    `authorized_action: false`; a non-image artifact is a typed `unsupported_kind`.
    """
    from adverge.decision.artifact_qa import review_artifact
    from adverge.decision.policy import DecisionCache

    if not isinstance(body, dict):
        return _bad(["body"])
    artifact_id = str(body.get("artifact_id") or body.get("artifact") or "")
    if not artifact_id:
        return _bad(["artifact_id"])
    task_dir, row, error = _built_final_artifact(
        str(body.get("task_id") or ""), artifact_id)
    if error:
        return error
    mime = str(row.get("mime") or "")
    if not mime.startswith("image/"):
        return _ok({"ok": False, "advisory": True, "authorized_action": False,
                    "artifact": artifact_id, "unavailable": True,
                    "reason": "unsupported_kind", "mime": mime})
    backend = _advisory_backend()
    status = backend.available()
    if not status.get("ok"):
        reason = str(status.get("reason") or "unavailable")
        _advisory_record(task_dir, {"kind": "review", "artifact": artifact_id,
                                    "ok": False, "reason": reason})
        return _ok({"ok": False, "advisory": True, "authorized_action": False,
                    "artifact": artifact_id, "unavailable": True,
                    "reason": reason})
    review = review_artifact(
        backend, Path(str(row["path"])),
        subject=str(row.get("title") or row.get("caption") or "the artifact"),
        min_confidence=float(body.get("min_confidence") or 0.5),
        cache=DecisionCache(ttl_seconds=300.0))
    _advisory_record(task_dir, {"kind": "review", "artifact": artifact_id,
                                "model": str(getattr(backend, "model_id", "")),
                                "mime": mime, "ok": bool(review.get("ok")),
                                "reason": str(review.get("reason") or ""),
                                "results": review.get("results") or []})
    return _ok({"ok": bool(review.get("ok")), "advisory": True,
                "authorized_action": False, "artifact": artifact_id,
                "model": str(getattr(backend, "model_id", "")),
                "review": review, "recorded": True})


def h_research_final_output_review_decision(body):
    """Record the operator's advisory decision; it changes nothing."""
    if not isinstance(body, dict):
        return _bad(["body"])
    artifact_id = str(body.get("artifact_id") or body.get("artifact") or "")
    decision = str(body.get("decision") or "")
    if not artifact_id:
        return _bad(["artifact_id"])
    if decision not in ("acknowledge", "dismiss"):
        return _bad(["decision"], "expected acknowledge or dismiss")
    task_dir, row, error = _built_final_artifact(
        str(body.get("task_id") or ""), artifact_id)
    if error:
        return error
    note = str(body.get("note") or "")[:500]
    _advisory_record(task_dir, {"kind": "decision", "artifact": artifact_id,
                                "decision": decision, "note": note})
    return _ok({"recorded": True, "advisory": True, "authorized_action": False,
                "artifact": artifact_id, "decision": decision})


def h_research_logs(body):
    if not isinstance(body, dict):
        body = {}
    task_dir, error = _resolve(body)
    if error:
        return error
    limit = max(1, min(int(body.get("tail") or 120), 1000))
    lines = []
    for name in ("run.log", "retrieval_trace.jsonl"):
        path = task_dir / name
        if path.exists():
            try:
                lines.extend(path.read_text(encoding="utf-8", errors="replace")
                             .splitlines())
            except OSError:
                continue
    return _ok({"task_id": task_dir.name, "lines": lines[-limit:],
                "truncated": len(lines) > limit})


def h_research_export(body):
    from adverge.paper import compiler as compiler_mod
    from adverge.paper import latex as latex_mod
    from adverge.paper import manuscript as manuscript_mod
    from adverge.retrieval import report as report_mod

    if not isinstance(body, dict):
        return _bad(["body"])
    fmt = str(body.get("format") or "md")
    if fmt not in ("md", "pdf", "json", "claims", "tex", "tex_pdf"):
        return _bad(["format"], "expected md, pdf, json, claims, tex or tex_pdf")
    task_dir, error = _resolve(body)
    if error:
        return error
    report = report_mod.ensure_report(task_dir)
    if report is None:
        return 404, {"status": 404, "error": "no_report",
                     "fields": ["report.json"]}
    grounded_report = _report_with_grounding(task_dir, report)
    name = {"md": "report.md", "pdf": "report.pdf", "json": "report.json",
            "claims": "claims.json", "tex": "report.tex",
            "tex_pdf": "report-paper.pdf"}[fmt]
    path = task_dir / name
    manuscript_built = None
    tex_source = ""
    if fmt in ("tex", "tex_pdf"):
        manuscript_tex, manuscript_built = manuscript_mod.render_for_task(
            task_dir, grounded_report)
        tex_source = manuscript_tex or latex_mod.render_latex(grounded_report)
        if manuscript_built is not None:
            manuscript_mod.write_sidecars(task_dir, manuscript_built)
    from adverge.storage import atomic as _storage_atomic
    if fmt == "md":
        from adverge.retrieval import diagrams as diagram_mod

        body = str(report.get("markdown", ""))
        figures = diagram_mod.markdown_figures(_run_diagrams(task_dir, report))
        _storage_atomic.atomic_write_text(
            path, body + ("\n\n" + figures if figures else ""))
    elif fmt == "pdf":
        report_mod.export_pdf(report.get("markdown", ""), path)
    elif fmt == "tex":
        _storage_atomic.atomic_write_text(path, tex_source)
    elif fmt == "tex_pdf":
        result = compiler_mod.compile_tex(tex_source, path, resource_dir=task_dir)
        if manuscript_built is not None:
            manuscript_mod.record_compile(task_dir, manuscript_built, result)
        if result.get("status") != "built":
            error = ("paper_compiler_unavailable"
                     if result.get("status") == "unavailable"
                     else "paper_compile_failed")
            return 503, {"status": 503, "error": error,
                         "fields": ["format"],
                         "detail": result.get("reason") or "",
                         "compiler": result.get("compiler") or ""}
    elif fmt == "json":
        import json
        _storage_atomic.atomic_write_text(path, json.dumps(report, indent=2))
    else:
        import json
        _storage_atomic.atomic_write_text(path, json.dumps({
            "schema_version": 1, "task_id": task_dir.name,
            "claim_source_map": report.get("claim_source_map", []),
            "counts": report.get("counts", {})}, indent=2))
    payload = {"task_id": task_dir.name, "format": fmt, "path": str(path),
               "bytes": path.stat().st_size}
    if fmt in ("tex", "tex_pdf"):
        payload["paper_grounding"] = grounded_report.get("paper_grounding") or {}
        if manuscript_built is not None:
            payload["paper_type"] = manuscript_built.get("paper_type")
            payload["paper_ready"] = bool(
                (manuscript_built.get("checks") or {}).get("paper_ready"))
            payload["blockers"] = list(manuscript_built.get("blockers") or [])
            payload["manuscript_manifest"] = manuscript_built.get("manifest") or {}
    return _ok(payload)


def _downloads_dir() -> Path:
    """A place the person who reads the file can actually open.

    The native Tauri webview has no download handler for an `<a download>`, so
    the console writes the file itself. The installed service runs as the
    `peerforge` account, whose home is `/var/lib/peerforge`; writing to
    `/var/lib/peerforge/Downloads` succeeds but is not visible to the desktop
    user. Prefer an explicit `PEERFORGE_DOWNLOAD_DIR`, then a normal user's
    `Downloads/`, and finally a world-readable `/tmp/peerforge-downloads/`.
    """
    import os
    import tempfile

    candidates = []
    override = os.environ.get("PEERFORGE_DOWNLOAD_DIR")
    if override:
        candidates.append(Path(override).expanduser())
    home = Path.home()
    if str(home).startswith("/home/"):
        candidates.append(home / "Downloads")
    # The installed unit uses PrivateTmp=true, so its /tmp is not the desktop's
    # /tmp. /dev/shm is shared and writable by the service (the unit already
    # permits it); use it before the private temp directory.
    candidates.append(Path("/dev/shm") / "peerforge-downloads")
    candidates.append(Path(tempfile.gettempdir()) / "peerforge-downloads")
    for target in candidates:
        try:
            target.mkdir(parents=True, exist_ok=True)
            # The packaged service writes as `peerforge`; make the directory
            # traversable so the desktop user can open the file it names.
            os.chmod(target, 0o755)
            if os.access(target, os.W_OK):
                return target
        except OSError:
            continue
    return Path(tempfile.gettempdir())


def _run_artifact_plan(task_dir: Path, report: Mapping[str, Any] | None):
    try:
        from adverge.retrieval import artifacts, progress

        state = _read_json(task_dir / "research_session.json")
        state = state if isinstance(state, dict) else {}
        pipeline = progress.derive(task_dir, state)
        report = report if isinstance(report, Mapping) else {}
        return artifacts.plan(str(report.get("question") or ""), report, state,
                              pipeline, str(report.get("output_format") or "prose"),
                              task_dir=Path(task_dir))
    except Exception:  # noqa: BLE001 - a suggestion is additive
        return []


def _run_diagrams(task_dir: Path, report: Mapping[str, Any] | None):
    """The diagrams selected for this run, or [] when the data cannot support one."""
    try:
        from adverge.retrieval import diagrams as diagram_mod
        from adverge.retrieval import progress as progress_mod

        state = _read_json(task_dir / "research_session.json")
        state = state if isinstance(state, dict) else {}
        pipeline = progress_mod.derive(task_dir, state)
        report = report if isinstance(report, Mapping) else {}
        return diagram_mod.select(report, state, pipeline)
    except Exception:  # noqa: BLE001 - a diagram is additive; its failure never fails the report
        return []


def h_research_final_save(body):
    """Save the final output beside the user, not inside the task store."""
    from adverge.retrieval import report as report_mod

    if not isinstance(body, dict):
        return _bad(["body"])
    fmt = str(body.get("format") or "md").lower()
    if fmt not in ("md", "html", "svg", "artifact", "tex"):
        return _bad(["format"], "expected md, html, svg, artifact or tex")
    task_dir, error = _resolve(body)
    if error:
        return error
    from adverge.retrieval import diagrams as diagram_mod

    report = None
    if fmt == "artifact":
        report = report_mod.ensure_report(task_dir)
        if report is None:
            return 404, {"status": 404, "error": "no_report",
                         "fields": ["report.json"]}
        from adverge.retrieval import artifacts

        state = _read_json(task_dir / "research_session.json")
        state = state if isinstance(state, dict) else {}
        from adverge.retrieval import progress
        pipeline = progress.derive(task_dir, state)
        built = artifacts.build(task_dir, str(report.get("question") or ""),
                               report, state, pipeline,
                               str(report.get("output_format") or "prose"))
        wanted = str(body.get("artifact_id") or "")
        row = next((item for item in built if str(item.get("id")) == wanted), None)
        if row is None or row.get("status") != "built":
            return 404, {"status": 404, "error": "artifact_not_built",
                         "fields": ["artifact_id"],
                         "detail": (row or {}).get("reason", "")}
        source = Path(str(row.get("path")))
        target = _downloads_dir() / str(row.get("filename") or source.name)
        try:
            target.write_bytes(source.read_bytes())
            target.chmod(0o644)
        except OSError as exc:
            return 500, {"status": 500, "error": "save_failed",
                         "detail": str(exc)[:200]}
        return _ok({"task_id": task_dir.name, "format": "artifact",
                    "artifact": wanted, "path": str(target),
                    "bytes": target.stat().st_size})
    if fmt == "svg":
        report = report_mod.ensure_report(task_dir)
        if report is None:
            return 404, {"status": 404, "error": "no_report",
                         "fields": ["report.json"]}
        wanted = str(body.get("diagram_id") or "")
        selected = _run_diagrams(task_dir, report)
        row = next((item for item in selected
                    if str(item.get("id")) == wanted), None)
        if row is None:
            return 404, {"status": 404, "error": "no_such_diagram",
                         "fields": ["diagram_id"]}
        text = str(row.get("svg") or "")
        suffix = ".svg"
        name = str(row.get("id") or "diagram")
    elif fmt == "html":
        status, payload = _read_final_html(task_dir)
        if status is None:
            return 404, {"status": 404, "error": "no_final_output",
                         "fields": list(FINAL_OUTPUT_NAMES)}
        if status != 200:
            return status, payload
        text = payload.get("html") or ""
        name = payload.get("name") or "final.html"
        suffix = Path(name).suffix or ".html"
    elif fmt == "tex":
        from adverge.paper import latex as latex_mod
        from adverge.paper import manuscript as manuscript_mod

        report = report_mod.ensure_report(task_dir)
        if report is None:
            return 404, {"status": 404, "error": "no_report",
                         "fields": ["report.json"]}
        grounded = _report_with_grounding(task_dir, report)
        manuscript_tex, manuscript_built = manuscript_mod.render_for_task(
            task_dir, grounded)
        if manuscript_built is not None:
            manuscript_mod.write_sidecars(task_dir, manuscript_built)
        text = manuscript_tex or latex_mod.render_latex(grounded)
        suffix = ".tex"
    else:
        report = report_mod.ensure_report(task_dir)
        if report is None:
            return 404, {"status": 404, "error": "no_report",
                         "fields": ["report.json"]}
        text = str(report.get("markdown") or "")
        suffix = ".md"
    figures = diagram_mod.markdown_figures(_run_diagrams(task_dir, report))
    if figures and fmt == "md":
        text = text + "\n\n" + figures
    elif figures and fmt == "html":
        marker = "</body>"
        if marker in text.lower():
            at = text.lower().rfind(marker)
            text = text[:at] + figures + text[at:]
        else:
            text = text + figures
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", task_dir.name).strip("-") or "final-output"
    if fmt == "svg":
        safe = safe + "-" + re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-")
    target = _downloads_dir() / ("peerforge-" + safe + suffix)
    try:
        target.write_text(text, encoding="utf-8")
        # The service writes as its own account; the desktop user must be able
        # to open the file it names.
        target.chmod(0o644)
    except OSError as exc:
        return 500, {"status": 500, "error": "save_failed",
                     "detail": str(exc)[:200]}
    return _ok({"task_id": task_dir.name, "format": fmt, "path": str(target),
                "bytes": target.stat().st_size})


def h_research_assets(body):
    """List the recorded multimodal assets with their provenance."""
    from adverge.paper import assets as assets_mod

    task_dir, error = _resolve(body if isinstance(body, dict) else {})
    if error:
        return error
    try:
        manifest = assets_mod.load_manifest(task_dir)
    except assets_mod.AssetError as exc:
        return 400, {"status": 400, "error": exc.code,
                     "fields": ["assets/manifest.json"]}
    return _ok({"task_id": task_dir.name,
                "schema": manifest.get("schema") or assets_mod.SCHEMA,
                "assets": manifest.get("assets") or [],
                "counts": manifest.get("counts") or {}})


def h_research_asset_ingest(body):
    """Import one base64 media file into the task with provenance.

    Real media is supplied by the caller as base64 (the stdlib router has no
    multipart parser); nothing is generated. The compiler resolves the
    recorded ``asset_id`` from ``assets/manifest.json``.
    """
    import base64
    import binascii
    import tempfile

    from adverge.paper import assets as assets_mod

    if not isinstance(body, dict):
        return _bad(["body"])
    task_id = str(body.get("task_id") or "").strip()
    if not task_id:
        return _bad(["task_id"])
    task_dir = _task_dir(task_id)
    if task_dir is None:
        return 404, {"status": 404, "error": "unknown_task", "fields": [task_id]}
    encoded = body.get("content_b64")
    if not isinstance(encoded, str) or not encoded:
        return _bad(["content_b64"])
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        return _bad(["content_b64"], "invalid_base64:" + type(exc).__name__)
    if not raw:
        return _bad(["content_b64"])
    name = Path(str(body.get("name") or "asset.bin")).name or "asset.bin"
    poster_raw = None
    poster_name = "poster.png"
    if isinstance(body.get("poster_b64"), str) and body.get("poster_b64"):
        try:
            poster_raw = base64.b64decode(body["poster_b64"], validate=True)
        except (binascii.Error, ValueError) as exc:
            return _bad(["poster_b64"], "invalid_base64:" + type(exc).__name__)
        poster_name = Path(str(body.get("poster_name") or "poster.png")).name or "poster.png"
    with tempfile.TemporaryDirectory(prefix="pf-asset-upload-") as directory:
        work = Path(directory)
        source = work / name
        source.write_bytes(raw)
        poster_source = None
        if poster_raw is not None:
            poster_source = work / poster_name
            poster_source.write_bytes(poster_raw)
        try:
            record = assets_mod.ingest_asset(
                task_dir, source,
                asset_id=body.get("asset_id") or body.get("id"),
                kind=body.get("kind"),
                caption=str(body.get("caption") or ""),
                source_uri=str(body.get("source_uri") or ""),
                captured_at=str(body.get("captured_at") or ""),
                operator=str(body.get("operator") or ""),
                device=str(body.get("device") or ""),
                license=str(body.get("license") or ""),
                notes=str(body.get("notes") or ""),
                poster_source=poster_source)
            figure = None
            if body.get("add_figure") is True:
                source_refs = body.get("source_refs") or []
                if isinstance(source_refs, str):
                    source_refs = [source_refs]
                if not isinstance(source_refs, list) or not source_refs:
                    return _bad(["source_refs"],
                                "at least one recorded evidence ref is required")
                figure = assets_mod.figure_from_asset(
                    record,
                    figure_id=body.get("figure_id"),
                    caption=str(body.get("caption") or "") or None,
                    section=str(body.get("section") or "experiments"),
                    source=[str(item) for item in source_refs])
                assets_mod.add_figure_to_bundle(task_dir, figure)
        except assets_mod.AssetError as exc:
            status = 413 if exc.code == "asset_too_large" else (
                409 if exc.code == "asset_id_conflict" else 400)
            payload = {"status": status, "error": exc.code,
                       "fields": [str(exc.detail)[:200]] if exc.detail else []}
            return status, payload
    return _ok({"task_id": task_dir.name, "asset": record,
                "figure": figure})


def h_research_asset_capture(body):
    """Capture a real screen/camera/URL into the task with provenance."""
    from adverge.paper import assets as assets_mod

    if not isinstance(body, dict):
        return _bad(["body"])
    task_id = str(body.get("task_id") or "").strip()
    if not task_id:
        return _bad(["task_id"])
    task_dir = _task_dir(task_id)
    if task_dir is None:
        return 404, {"status": 404, "error": "unknown_task", "fields": [task_id]}
    mode = str(body.get("mode") or "").strip().lower()
    if mode not in ("screen", "camera", "camera_video", "url"):
        return _bad(["mode"], "mode must be screen, camera, camera_video or url")
    source_refs = body.get("source_refs") or []
    if isinstance(source_refs, str):
        source_refs = [source_refs]
    try:
        record = assets_mod.capture_asset(
            task_dir, mode,
            target=str(body.get("target") or ""),
            name=str(body.get("name") or ""),
            device=str(body.get("device") or "/dev/video0"),
            duration=float(body.get("duration") or 3.0),
            width=int(body.get("width") or 1280),
            height=int(body.get("height") or 800),
            asset_id=body.get("asset_id") or body.get("id"),
            kind=body.get("kind"),
            caption=str(body.get("caption") or ""),
            operator=str(body.get("operator") or ""),
            license=str(body.get("license") or ""),
            notes=str(body.get("notes") or ""),
            add_figure=body.get("add_figure") is True,
            figure_id=body.get("figure_id"),
            section=str(body.get("section") or "experiments"),
            source_refs=[str(item) for item in source_refs] if isinstance(source_refs, list) else [],
        )
    except (assets_mod.AssetError, ValueError, TypeError) as exc:
        if isinstance(exc, assets_mod.AssetError):
            code = exc.code
            detail = exc.detail
        else:
            code = "capture_arguments_invalid"
            detail = str(exc)
        status = 413 if code == "asset_too_large" else (
            409 if code == "asset_id_conflict" else 400)
        return status, {"status": status, "error": code,
                        "fields": [str(detail)[:200]] if detail else []}
    return _ok({"task_id": task_dir.name, "asset": record,
                "figure": record.get("figure")})


def h_research_final_output_tex(body):
    """Return the deterministic LaTeX manuscript for one terminal task.

    The browser has no filesystem download path in the native shell, so this
    route sends the exact text the save/export routes write. It reads the
    report only; an unknown task or a task with no report is an explicit 404.
    """
    from adverge.paper import latex as latex_mod
    from adverge.retrieval import report as report_mod

    task_dir, error = _resolve(body if isinstance(body, dict) else {})
    if error:
        return error
    report = report_mod.ensure_report(task_dir)
    if report is None:
        return 404, {"status": 404, "error": "no_report",
                     "fields": ["report.json"]}
    from adverge.paper import manuscript as manuscript_mod
    grounded_report = _report_with_grounding(task_dir, report)
    manuscript_tex, manuscript_built = manuscript_mod.render_for_task(
        task_dir, grounded_report)
    if manuscript_built is not None:
        manuscript_mod.write_sidecars(task_dir, manuscript_built)
    payload = {"task_id": task_dir.name, "filename": "report.tex",
               "tex": manuscript_tex or latex_mod.render_latex(grounded_report),
               "paper_grounding": grounded_report.get("paper_grounding") or {}}
    if manuscript_built is not None:
        payload["paper_type"] = manuscript_built.get("paper_type")
        payload["paper_ready"] = bool(
            (manuscript_built.get("checks") or {}).get("paper_ready"))
        payload["blockers"] = list(manuscript_built.get("blockers") or [])
        payload["manuscript_manifest"] = manuscript_built.get("manifest") or {}
    return _ok(payload)


ROUTES_EXTENSION = {
    "research/plan": {"method": "POST", "path": "/api/v3/research/plan",
                      "handler": h_research_plan},
    "research/steer": {"method": "POST", "path": "/api/v3/research/steer",
                       "handler": h_research_steer},
    "research/run-mode": {"method": "POST", "path": "/api/v3/research/run-mode",
                          "handler": h_research_run_mode},
    "research/tree": {"method": "POST", "path": "/api/v3/research/tree",
                      "handler": h_research_tree},
    "research/evidence": {"method": "POST", "path": "/api/v3/research/evidence",
                          "handler": h_research_evidence},
    "research/report": {"method": "POST", "path": "/api/v3/research/report",
                        "handler": h_research_report},
    "research/cards": {"method": "POST", "path": "/api/v3/research/cards",
                       "handler": h_research_cards},
    "research/claim": {"method": "POST", "path": "/api/v3/research/claim",
                       "handler": h_research_claim},
    "research/logs": {"method": "POST", "path": "/api/v3/research/logs",
                      "handler": h_research_logs},
    "research/final-output": {"method": "POST",
                              "path": "/api/v3/research/final-output",
                              "handler": h_research_final_output},
    "research/export": {"method": "POST", "path": "/api/v3/research/export",
                        "handler": h_research_export},
    "research/final-output-tex": {
        "method": "POST", "path": "/api/v3/research/final-output-tex",
        "handler": h_research_final_output_tex},
    "research/final-output-save": {"method": "POST",
                                   "path": "/api/v3/research/final-output-save",
                                   "handler": h_research_final_save},
    "research/final-output-review": {"method": "POST",
                                     "path": "/api/v3/research/final-output-review",
                                     "handler": h_research_final_output_review},
    "research/final-output-review-decision": {
        "method": "POST",
        "path": "/api/v3/research/final-output-review-decision",
        "handler": h_research_final_output_review_decision},
    "research/assets": {"method": "POST", "path": "/api/v3/research/assets",
                        "handler": h_research_assets},
    "research/assets/ingest": {
        "method": "POST", "path": "/api/v3/research/assets/ingest",
        "handler": h_research_asset_ingest},
    "research/assets/capture": {
        "method": "POST", "path": "/api/v3/research/assets/capture",
        "handler": h_research_asset_capture},
}
