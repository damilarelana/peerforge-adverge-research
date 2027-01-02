"""PART 401: the stage-mode registry, the judge panel and the stage matrix.

The two model-call stages research has are synthesis and the entailment judge.
This suite pins the contract the registry, request, CLI, console and loop share:
a stage override is persisted, the judge mode changes the number and route of
judge calls, and the deterministic grounding gate still rejects unentailed
prose.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(CHECKOUT / "development" / "code" / "gui" / "backend"))

from adverge.inference import chat  # noqa: E402
from adverge.retrieval import ac, entailment, request as request_mod, stage_modes  # noqa: E402
from adverge.retrieval import cli as retrieval_cli  # noqa: E402


PAYLOAD = {"sections": [{"heading": "Answer", "paragraphs": [{
    "text": "Metformin reduced HbA1c by 1.2 percentage points.",
    "citations": ["c1"]}]}], "uncertainties": []}
CLAIMS = [{"id": "c1",
           "text": "Metformin reduced HbA1c by 1.2 percentage points."}]


def _route(role, ident, model=None):
    return {"role": role,
            "record": {"id": ident, "model": model or "m-" + ident,
                       "key_required": False},
            "provider_id": ident, "model": model or "m-" + ident}


def _good(record, prompt, **kwargs):
    return {"text": json.dumps({"verdicts": [{
        "index": 0, "entailed": True, "confidence": 0.9,
        "support": "Metformin reduced HbA1c by 1.2 percentage points.",
        "reason": "ok"}]}),
        "usage": {"input_tokens": 2, "output_tokens": 3}, "model": "m"}


def _bad(record, prompt, **kwargs):
    return {"text": json.dumps({"verdicts": [{
        "index": 0, "entailed": False, "confidence": 0.9,
        "reason": "wrong number"}]}),
        "usage": {"input_tokens": 2, "output_tokens": 3}, "model": "m"}


def _config(second_opinion=True):
    return {"retrieval": {"synthesis": {"enabled": True,
                                       "entailment": {"enabled": True,
                                                      "second_opinion": second_opinion}}}}


def test_the_registry_controls_only_model_stages_and_counts_the_ladder():
    rows = stage_modes.stage_catalog("swarm_convergence", utility_enabled=True)
    controls = [row for row in rows if row["control"]]
    assert [row["id"] for row in controls] == ["synthesis", "entailment_judge"]
    assert controls[0]["kind"] == "M"
    assert controls[1]["scope"] == "utility"
    assert stage_modes.calls_for("synthesis", "swarm_solo") == 1
    assert stage_modes.calls_for("synthesis", "swarm_convergence") == 3
    assert stage_modes.calls_for("entailment_judge", "swarm_convergence") == 3
    assert stage_modes.judge_worst_calls("swarm_solo", True) == 2
    assert stage_modes.pipeline_worst_calls(
        "swarm_solo", "swarm_solo", True, True) == 3
    assert stage_modes.pipeline_worst_calls(
        "swarm_convergence", "swarm_convergence", True, True) == 12


def test_stage_and_utility_scopes_are_validated_by_the_registry():
    assert stage_modes.normalize_stage_modes(
        {"synthesis": "solo"}) == {"synthesis": "swarm_solo"}
    assert stage_modes.normalize_utility_modes(
        {"entailment_judge": "convergence"}) == {
            "entailment_judge": "swarm_convergence"}
    for bad in ({"entailment_judge": "swarm_solo"}, {"gate": "swarm_solo"}):
        with pytest.raises(stage_modes.StageModeError):
            stage_modes.normalize_stage_modes(bad)
    with pytest.raises(stage_modes.StageModeError):
        stage_modes.normalize_utility_modes({"synthesis": "swarm_solo"})
    with pytest.raises(stage_modes.StageModeError):
        stage_modes.normalize_stage_modes({"synthesis": "not_a_mode"})


def test_the_request_carries_both_overrides_and_refuses_unknown_names():
    out = request_mod.normalize(
        stage_modes={"synthesis": "swarm_solo"},
        utility_modes={"entailment_judge": "swarm_convergence"})
    assert out["stage_modes"] == {"synthesis": "swarm_solo"}
    assert out["utility_modes"] == {"entailment_judge": "swarm_convergence"}
    with pytest.raises(request_mod.RequestError) as exc:
        request_mod.normalize(stage_modes={"judge": "swarm_solo"})
    assert exc.value.field == "stage_modes"
    with pytest.raises(request_mod.RequestError) as exc:
        request_mod.normalize(utility_modes={"entailment_judge": "ghost"})
    assert exc.value.field.startswith("utility_modes")


def test_a_solo_judge_makes_one_call_and_a_convergence_judge_makes_three():
    seen = []

    def client(record, prompt, **kwargs):
        seen.append((record["id"], kwargs.get("system")))
        return _good(record, prompt, **kwargs)

    solo = entailment.check(
        PAYLOAD, CLAIMS, _config(), client=client,
        routes=[_route("judge-1", "solo")], mode="swarm_solo")
    assert solo["judge_calls_made"] == 1
    assert solo["judge_panel"][0]["provider_id"] == "solo"
    assert solo["entailed"] == 1

    seen.clear()
    panel = entailment.check(
        PAYLOAD, CLAIMS, _config(second_opinion=False), client=client,
        routes=[_route("judge-1", "a"), _route("judge-2", "b"),
                _route("judge-3", "c")], mode="swarm_convergence")
    assert [row[0] for row in seen] == ["a", "b", "c"]
    assert panel["judge_calls_made"] == 3
    assert panel["judge_calls_planned"] == 3
    assert panel["panel_status"] == "ok"
    assert [row["provider_id"] for row in panel["judge_panel"]] == ["a", "b", "c"]
    assert panel["entailed"] == 1


def test_judge_disagreement_abstains_and_unanimous_rejection_withholds():
    disagreement = entailment.check(
        PAYLOAD, CLAIMS, _config(second_opinion=False), client=lambda r, p, **k:
        _good(r, p, **k) if r["id"] == "a" else _bad(r, p, **k),
        routes=[_route("judge-1", "a"), _route("judge-2", "b")],
        mode="swarm_convergence")
    assert disagreement["sections"] == []
    assert disagreement["evidence_sections"][0]["paragraphs"]
    assert disagreement["abstained"] == 1
    assert disagreement["not_entailed"] == 0

    rejected = entailment.check(
        PAYLOAD, CLAIMS, _config(second_opinion=False), client=_bad,
        routes=[_route("judge-1", "a"), _route("judge-2", "b"),
                _route("judge-3", "c")], mode="swarm_verifier")
    assert rejected["not_entailed"] == 1
    assert rejected["sections"] == []
    assert rejected["evidence_sections"] == []


def test_a_failed_judge_is_named_and_does_not_cast_a_vote():
    def flaky(record, prompt, **kwargs):
        if record["id"] == "down":
            raise chat.ChatError("network", "reset")
        return _good(record, prompt, **kwargs)

    block = entailment.check(
        PAYLOAD, CLAIMS, _config(second_opinion=False), client=flaky,
        routes=[_route("judge-1", "up"), _route("judge-2", "down")],
        mode="swarm_convergence")
    assert block["panel_status"] == "degraded"
    assert block["entailed"] == 1
    assert block["judge_panel"][1]["status"] == "unavailable"
    assert block["judge_panel"][1]["reason"] == "model_network"


def test_the_panel_ledger_records_synthesis_and_judge_calls(monkeypatch):
    routes = [_route("judge-1", "a"), _route("judge-2", "b"),
              _route("judge-3", "c")]
    monkeypatch.setattr(ac, "resolve_panel", lambda config, mode: (routes, "model"))

    def fake_run(question, records, config, **kwargs):
        return {"status": "ok", "sections": [{"heading": "A", "paragraphs": []}],
                "role": kwargs.get("role"), "provider_id": "p",
                "model": "m", "usage": {"input_tokens": 1, "output_tokens": 1},
                "duration_ms": 1,
                "entailment": {"status": "ok", "panel_status": "ok",
                               "mode": "swarm_convergence",
                               "judge_calls_made": 3,
                               "judge_panel": [
                                   {"role": "judge-%d" % i, "provider_id": r["provider_id"],
                                    "model": r["model"], "status": "ok",
                                    "calls": 1, "usage": {"input_tokens": 1,
                                                          "output_tokens": 1}}
                                   for i, r in enumerate(routes, 1)]}}

    monkeypatch.setattr(ac.synthesize, "run", fake_run)
    out = ac.run_panel("q", [], {}, mode="swarm_convergence", utility=True,
                       judge_mode="swarm_convergence")
    assert out["calls_made"] == 12
    assert len([row for row in out["stage_ledger"]
                if row["stage"] == "entailment_judge"]) == 9
    assert out["judge_calls_planned"] == 3


def test_cli_keeps_an_attached_scope_when_the_flag_is_absent():
    parser = retrieval_cli.build_parser()
    absent = parser.parse_args(["run", "q"])
    assert "ac_scope" not in retrieval_cli._options_from_args(absent)
    parser = retrieval_cli.build_parser()
    parsed = parser.parse_args([
        "run", "q", "--utility", "--stage-mode", "synthesis=swarm_solo",
        "--utility-mode", "entailment_judge=swarm_convergence"])
    options = retrieval_cli._options_from_args(parsed)
    assert options["ac_scope"] == {"utility": True}
    assert options["stage_modes"] == {"synthesis": "swarm_solo"}
    assert options["utility_modes"] == {
        "entailment_judge": "swarm_convergence"}


def test_ask_persists_the_stage_matrix(monkeypatch, tmp_path):
    import ask_routes
    tasks = tmp_path / "tasks"
    tasks.mkdir()
    monkeypatch.setattr(ask_routes, "_tasks_dir", lambda: tasks)
    from adverge.retrieval import cli as cli_mod
    monkeypatch.setattr(cli_mod, "tasks_root", lambda: tasks)
    monkeypatch.setattr(ask_routes, "_spawn", lambda *a, **k: type(
        "P", (), {"pid": 1})())
    monkeypatch.setattr(ask_routes, "_research_enabled", lambda: True)
    monkeypatch.setattr(ask_routes, "_key_facts", lambda: {
        "configured": 0, "keys_declared": 0, "missing_env": [], "usable": True})
    monkeypatch.setattr(ask_routes, "active_run", lambda: None)
    monkeypatch.setattr(ask_routes, "_roster_ids", lambda: {"agent-a"})
    monkeypatch.setattr(ask_routes, "_IDEMPOTENT", {})
    monkeypatch.setattr(ask_routes, "_ACTIVE", {})
    status, payload = ask_routes.h_research_ask({
        "task": "stage matrix", "ac_scope": {"utility": True},
        "stage_modes": {"synthesis": "swarm_solo"},
        "utility_modes": {"entailment_judge": "swarm_convergence"}})
    assert status == 202
    request = json.loads((Path(payload["payload"]["task_dir"]) /
                          "research_request.json").read_text())
    assert request["stage_modes"] == {"synthesis": "swarm_solo"}
    assert request["utility_modes"] == {
        "entailment_judge": "swarm_convergence"}


def test_the_modes_payload_and_console_expose_only_model_stage_controls():
    import ask_routes
    status, payload = ask_routes.h_research_modes(None)
    assert status == 200
    body = payload["payload"]
    assert [row["id"] for row in body["stages"]] == [
        "synthesis", "entailment_judge"]
    assert all(row["control"] for row in body["stages"])
    assert any(row["id"] == "verification" for row in body["gates"])
    index = (ROOT / "gui/frontend/index.html").read_text(encoding="utf-8")
    composer = (ROOT / "gui/frontend/ask-composer.js").read_text(encoding="utf-8")
    assert 'data-role="ask-stage-matrix"' in index
    assert "renderStageMatrix" in composer
    assert "payload.stage_modes" in composer
    assert "payload.utility_modes" in composer



def test_a_run_mode_change_relabels_the_inherit_option():
    """The inherit option names the run mode; changing it must rebuild the row.

    A text-only update left "inherit · Convergence" beside a Solo run mode.
    """
    composer = (ROOT / "gui/frontend/ask-composer.js").read_text(encoding="utf-8")
    start = composer.index('modeSelect.addEventListener("change"')
    block = composer[start:start + 500]
    assert "renderStageMatrix(form)" in block, block
    assert "updateStageMatrix(form)" not in block.split("}")[0]


def test_part_402_is_terminal_and_allocates_a_contiguous_range():
    """PART 402 repointed this gate; the Part 401 content assertions below stay.

    The terminal Part is a moving constant (INV-5625): each append repoints this
    assertion at the new terminal and its own contiguous INV range.
    """
    import re
    live = (CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md")
    archive = (CHECKOUT / "design/specs/archive/adverge_research_creation_plan_v9.10-spec.md")
    text = live.read_text(encoding="utf-8")
    assert live.read_bytes() == archive.read_bytes()
    # Repointed per INV-5625: a gate that pins a superseded terminal constant
    # reddens on the next append for the only reason the append happens. What
    # this gate owns is that its Part is present and that a later Part is the
    # terminal one, so the number is derived and the ownership is asserted.
    match = re.search(r"PART (\d+) TERMINAL", text.splitlines()[0])
    assert match, text.splitlines()[0]
    assert int(match.group(1)) >= 411, match.group(0)
    headings = [int(n) for n in re.findall(r"^# PART (\d+)\b", text, re.M)]
    # INV-5625: the terminal Part is a moving constant, so the assertion is "at least
    # 411", not "exactly 411". Pinning equality reddened this gate on the next append
    # for the only reason the append happens.
    assert max(headings) >= 411, max(headings)
    marker = text.index("# END-SPEC ADDENDUM — PART 411")
    heading = text.index("# PART 411 —")
    assert marker < heading
    # PART 411's own section, not "everything after its heading": a later Part's INV
    # table would otherwise be read as PART 411's and the id assertion would fail for
    # a reason that has nothing to do with PART 411.
    nxt = text.find("# END-SPEC ADDENDUM — PART 412", heading)
    part = text[heading:nxt if nxt != -1 else len(text)]
    assert "PART 411; INV-6579..6579 (1); CHK-1651..1651 (1)" in part
    ids = [int(re.sub(r"\D", "", n)) for n in re.findall(r"^\|\s*(INV-\d+)\s*\|", part, re.M)]
    assert ids == [6579], ids
    for token in ("TODO", "FIXME", "TBD", "STUB"):
        assert token not in part

def test_a_false_beside_an_abstention_is_unknown_not_a_rejection():
    def client(record, prompt, **kwargs):
        if record["id"] == "no":
            return _bad(record, prompt, **kwargs)
        return {"text": json.dumps({"verdicts": [
            {"index": 0, "entailed": "maybe", "reason": "unsure"}]}),
            "usage": {"input_tokens": 1, "output_tokens": 1}, "model": "m"}

    block = entailment.check(
        PAYLOAD, CLAIMS, _config(second_opinion=False), client=client,
        routes=[_route("judge-1", "no"), _route("judge-2", "unsure")],
        mode="swarm_convergence")
    assert block["not_entailed"] == 0
    assert block["abstained"] == 1
    assert block["sections"] == []
    assert block["evidence_sections"][0]["paragraphs"]

def test_the_loop_resolves_the_effective_stage_plan():
    from types import SimpleNamespace
    from adverge.retrieval import loop

    session = SimpleNamespace(state={
        "mode": "swarm_convergence",
        "stage_modes": {"synthesis": "swarm_solo"},
        "utility_modes": {"entailment_judge": "swarm_verifier"},
        "ac_scope": {"utility": True},
    })
    plan = loop.stage_plan(session, _config())
    assert plan["synthesis_mode"] == "swarm_solo"
    assert plan["synthesis_source"] == "override"
    assert plan["judge_mode"] == "swarm_verifier"
    assert plan["judge_source"] == "override"
    assert plan["utility"] is True

    session.state["ac_scope"] = {"utility": False}
    off = loop.stage_plan(session, _config())
    assert off["judge_mode"] == "swarm_solo"
    assert off["judge_source"] == "utility_off"



def test_the_sequential_label_matches_the_console_transport(monkeypatch, tmp_path):
    """The console passes --sequence to the CLI, which dispatches the chain.

    The synthesis panel is a one-step fallback for direct callers; the label
    must describe the transport the operator actually uses, not the fallback.
    """
    import argparse
    import ask_routes

    seen = {}

    class _Proc:
        pid = 1
        stdout = None

        def poll(self):
            return None

    def fake_popen(argv, **kwargs):
        seen["argv"] = argv
        return _Proc()

    monkeypatch.setattr(ask_routes.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(ask_routes.threading, "Thread",
                        lambda *a, **k: argparse.Namespace(start=lambda: None))
    monkeypatch.setattr(ask_routes, "_tasks_dir", lambda: tmp_path)
    ask_routes._spawn("t-seq", tmp_path, "swarm_sequential", "general", [],
                      ["agent-a", "agent-b"])
    assert "--sequence" in seen["argv"]
    assert "agent-a,agent-b" in seen["argv"]
    index = (ROOT / "gui/frontend/index.html").read_text(encoding="utf-8")
    i18n = (ROOT / "gui/frontend/i18n.js").read_text(encoding="utf-8")
    for text in (index, i18n):
        assert "Modes change the panel; gates stay final." in text
