"""Swarm communication topologies: complete, mesh, ring, star, debate.

These tests pin the control-plane axis that sits beside the AC mode id:

* every topology has a deterministic, validated pair set;
* concurrency is decided from provider locality (remote parallel, local serial);
* the engine honours ring/mesh/star visibility for critique and revision;
* parallel critique calls actually overlap in wall-clock time;
* the shared stream records the run and topology can be refused cleanly.
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass

import pytest

from adverge.runner.engine import plan_for, run_plan
from adverge.swarm import topology as topo
from adverge.swarm.stream import SwarmStream
from tests.test_part330_budget import _config, _workspace


@dataclass
class _Proc:
    stdout: str
    returncode: int = 0


def _run(tmp_path, *, topology, texts, spawn=None, harnesses=None, task="t-top"):
    harnesses = tuple(texts)
    _workspace(tmp_path, harnesses)
    config = _config(harnesses, max_rounds=1)
    if harnesses and harnesses[0] == "hermes" and topology is not None:
        pass
    if spawn is None:
        def spawn(spec, invocation, prompt, task_dir):
            if "PHASE: CRITIQUE" in prompt:
                return _Proc("NO_OBJECTIONS\nCHECKED: %s" % texts[spec.harness][:20])
            if "PHASE: REVISE" in prompt:
                return _Proc("# revised %s" % spec.harness)
            return _Proc(texts.get(spec.harness, "# draft"))
    result = run_plan(
        task, "Answer the task.", config=config,
        session_config={"mode": "swarm_convergence",
                        "topology": topology},
        plan=plan_for("swarm_convergence"), spawn=spawn, root=tmp_path)
    return result


# ── topology unit contract ──────────────────────────────────────────────────
def test_topology_names_parse_including_aliases():
    assert topo.parse_topology("mesh").name == "mesh"
    assert topo.parse_topology("all-pairs").name == "complete"
    assert topo.parse_topology("hub").name == "star"
    assert topo.parse_topology({"name": "mesh", "mesh_degree": 2,
                                "concurrency": "serialized"}).mesh_degree == 2
    with pytest.raises(topo.TopologyError):
        topo.parse_topology("bogus-topology")
    with pytest.raises(topo.TopologyError):
        topo.parse_topology({"name": "ring", "ring_direction": "sideways"})


def test_from_config_precedence_session_over_mode_block():
    config = {"modes": {"swarm_convergence": {"topology": "ring"}}}
    assert topo.from_config({}, config, "swarm_convergence").name == "ring"
    assert topo.from_config({"topology": "star"}, config,
                            "swarm_convergence").name == "star"


def test_critique_pairs_per_topology():
    ids = ["a", "b", "c", "d"]
    complete = topo.critique_pairs(ids, topo.parse_topology("complete"))
    assert len(complete) == 12 and all(c != t for c, t in complete)
    mesh = topo.critique_pairs(ids, topo.parse_topology("mesh"))
    assert len(mesh) == 12
    sparse = topo.critique_pairs(
        ids, topo.parse_topology({"name": "mesh", "mesh_degree": 2}))
    assert len(sparse) == 8
    ring = topo.critique_pairs(ids, topo.parse_topology("ring"))
    assert ring == [("a", "b"), ("b", "c"), ("c", "d"), ("d", "a")]
    reverse = topo.critique_pairs(
        ids, topo.parse_topology({"name": "ring", "ring_direction": "reverse"}))
    assert reverse == [("a", "d"), ("b", "a"), ("c", "b"), ("d", "c")]
    star = topo.critique_pairs(
        ids, topo.parse_topology({"name": "star", "hub": "b"}))
    assert len(star) == 6
    assert topo.visible_peers(ids, "b", topo.parse_topology("ring")) == ["c"]
    assert set(topo.critics_for(ids, "b", topo.parse_topology("ring"))) == {"a"}


def test_federated_combines_complete_across_with_mesh_inside():
    ids = ["a", "b", "c", "d", "e", "f", "g", "h"]
    assert topo.parse_topology("hybrid").name == "federated"
    full = topo.parse_topology({"name": "federated", "subgroup_count": 2})
    groups = topo.federated_groups(ids, full)
    assert groups == [["a", "b", "c", "d"], ["e", "f", "g", "h"]]
    full_pairs = topo.critique_pairs(ids, full)
    complete_pairs = topo.critique_pairs(ids, topo.parse_topology("complete"))
    assert set(full_pairs) == set(complete_pairs)

    sparse = topo.parse_topology(
        {"name": "federated", "subgroup_count": 2, "mesh_degree": 2})
    sparse_pairs = topo.critique_pairs(ids, sparse)
    assert len(sparse_pairs) < len(complete_pairs)
    # every cross-subgroup ordered pair is present (complete layer)
    for critic in ids:
        for target in ids:
            if critic != target and (critic in groups[0]) != (target in groups[0]):
                assert (critic, target) in sparse_pairs
    # intra-subgroup is the bounded mesh (degree 2 on 4 nodes is a 4-cycle)
    assert ("a", "b") in sparse_pairs and ("b", "a") in sparse_pairs
    assert ("a", "d") in sparse_pairs and ("a", "c") not in sparse_pairs
    assert set(topo.visible_peers(ids, "a", sparse)) == {
        "b", "d", "e", "f", "g", "h"}
    assert set(topo.critics_for(ids, "e", sparse)) == {
        "f", "h", "a", "b", "c", "d"}
    graph = topo.topology_graph(ids, sparse)
    assert graph["subgroups"] == groups
    assert graph["edge_count"] == len(sparse_pairs)
    with pytest.raises(topo.TopologyError):
        topo.parse_topology({"name": "federated", "subgroup_count": 0})
    with pytest.raises(topo.TopologyError):
        topo.parse_topology({"name": "federated", "subgroups": []})


def test_star_hub_reads_all_and_leaves_read_only_hub():
    ids = ["a", "b", "c"]
    star = topo.parse_topology({"name": "star", "hub": "a"})
    assert topo.visible_peers(ids, "a", star) == ["b", "c"]
    assert topo.visible_peers(ids, "b", star) == ["a"]


def test_concurrency_auto_parallel_remote_and_serialized_for_local():
    remote = topo.parse_topology("mesh")
    assert topo.resolve_concurrency(remote, 4, []) == ("parallel", 4)
    assert topo.resolve_concurrency(remote, 4, ["local-one"]) == ("serialized", 1)
    forced = topo.parse_topology({"name": "mesh", "concurrency": "serialized"})
    assert topo.resolve_concurrency(forced, 4, []) == ("serialized", 1)
    capped = topo.parse_topology({"name": "mesh", "parallel_cap": 2})
    assert topo.resolve_concurrency(capped, 5, []) == ("parallel", 2)


def test_local_policy_skip_removes_local_members_from_cross_critique():
    pairs = topo.critique_pairs(["a", "b", "c"], topo.parse_topology("mesh"))
    filtered = topo.filter_pairs_for_local(pairs, ["b"], "skip")
    assert all("b" not in pair for pair in filtered)
    assert len(filtered) == 2  # a <-> c only


def test_phase_schedule_overrides_topology_per_phase():
    config = topo.parse_topology({
        "name": "mesh",
        "schedule": [{"phase": "critique", "topology": "ring"}]})
    assert config.for_phase("generate").name == "mesh"
    assert config.for_phase("critique").name == "ring"


def test_phase_prompt_suffix_is_debate_only():
    assert topo.phase_prompt_suffix(topo.parse_topology("mesh"), "critique") == ""
    text = topo.phase_prompt_suffix(topo.parse_topology("debate"), "critique")
    assert "crux" in text


def test_stream_is_thread_safe_ordered_and_bounded(tmp_path):
    stream = SwarmStream(run_id="r1", task_dir=tmp_path, log_cap=5)

    def publish(index):
        stream.publish("draft", "agent-%d" % index, {"index": index})

    threads = [threading.Thread(target=publish, args=(i,)) for i in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert stream.seq == 20
    assert len(stream.events()) == 5
    assert stream.dropped_count == 15
    seqs = [row["seq"] for row in stream.events()]
    assert seqs == sorted(seqs)
    saved = stream.save()
    assert saved["saved"] is True
    payload = json.loads((tmp_path / "swarm_stream.json").read_text(encoding="utf-8"))
    assert payload["seq"] == 20


# ── engine integration ─────────────────────────────────────────────────────
def test_invalid_topology_is_refused_before_any_spawn(tmp_path):
    calls = []

    def spawn(spec, invocation, prompt, task_dir):
        calls.append(spec.harness)
        return _Proc("# draft")

    result = _run(tmp_path, topology="not-a-topology",
                  texts={"hermes": "# h", "pi": "# p"}, spawn=spawn)
    assert result["status"] == "failed"
    assert result["error"] == "topology_invalid"
    assert calls == []


def test_ring_topology_scopes_critique_and_revision(tmp_path):
    texts = {"hermes": "# H", "pi": "# P", "opencode": "# O"}
    seen = []

    def spawn(spec, invocation, prompt, task_dir):
        seen.append({"harness": spec.harness, "prompt": prompt})
        if "PHASE: CRITIQUE" in prompt:
            return _Proc("OBJECTION: flaw from %s" % spec.harness)
        if "PHASE: REVISE" in prompt:
            return _Proc("# revised %s" % spec.harness)
        return _Proc(texts[spec.harness])

    result = _run(tmp_path, topology="ring", texts=texts, spawn=spawn)
    assert result["status"] == "completed"
    assert result["topology"]["name"] == "ring"
    assert result["topology"]["resolved"]["graph"]["topology"] == "ring"
    pairs = {row["critic"]: row["target"]
             for row in result["topology"]["resolved"]["graph"]["pairs"]}
    assert len(pairs) == 3
    critique_prompts = [row["prompt"] for row in seen if "PHASE: CRITIQUE" in row["prompt"]]
    assert len(critique_prompts) == 3
    for critic, target in pairs.items():
        prompt = next(row["prompt"] for row in seen
                      if row["harness"] == critic
                      and "PHASE: CRITIQUE" in row["prompt"])
        assert ("peer %s" % target) in prompt
        for other in texts:
            if other != target:
                assert ("peer %s" % other) not in prompt
    revise_prompts = {row["harness"]: row["prompt"] for row in seen
                      if "PHASE: REVISE" in row["prompt"]}
    for critic, target in pairs.items():
        assert ("flaw from %s" % critic) in revise_prompts[target]
        for other_critic in pairs:
            if other_critic != critic:
                assert ("flaw from %s" % other_critic) not in revise_prompts[target]


def test_parallel_critique_calls_overlap_for_remote_providers(tmp_path):
    texts = {"hermes": "# H", "pi": "# P", "opencode": "# O"}
    barrier = threading.Barrier(3, timeout=5)
    overlap = {"ok": False}

    def spawn(spec, invocation, prompt, task_dir):
        if "PHASE: CRITIQUE" in prompt:
            try:
                barrier.wait()
                overlap["ok"] = True
            except threading.BrokenBarrierError:
                overlap["ok"] = False
            return _Proc("NO_OBJECTIONS")
        if "PHASE: REVISE" in prompt:
            return _Proc("# revised %s" % spec.harness)
        return _Proc(texts[spec.harness])

    result = _run(tmp_path, topology="mesh", texts=texts, spawn=spawn)
    assert result["status"] == "completed"
    assert result["topology"]["resolved"]["concurrency"] == "parallel"
    assert overlap["ok"] is True


def test_local_gpu_lease_serializes_auto_concurrency(tmp_path):
    texts = {"hermes": "# H", "pi": "# P"}
    _workspace(tmp_path, tuple(texts))
    path = tmp_path / "agents.yaml"
    text = path.read_text(encoding="utf-8").replace(
        "  - id: a1", "  - id: a1\n    gpu_lease: local", 1)
    path.write_text(text, encoding="utf-8")
    spawn_members = []

    def spawn(spec, invocation, prompt, task_dir):
        spawn_members.append(spec.harness)
        if "PHASE: CRITIQUE" in prompt:
            return _Proc("NO_OBJECTIONS")
        if "PHASE: REVISE" in prompt:
            return _Proc("# revised %s" % spec.harness)
        return _Proc(texts[spec.harness])

    result = run_plan(
        "local", "Answer.", config=_config(tuple(texts), max_rounds=1),
        session_config={"mode": "swarm_convergence", "topology": "mesh"},
        plan=plan_for("swarm_convergence"), spawn=spawn, root=tmp_path)
    assert result["status"] == "completed"
    assert result["topology"]["resolved"]["concurrency"] == "serialized"
    assert result["topology"]["resolved"]["local_members"] == ["hermes"]


def test_debate_topology_adds_crux_protocol_and_stream():
    assert topo.parse_topology("debate").name == "debate"


def test_convergence_defaults_to_mesh_topology(tmp_path):
    result = _run(tmp_path, topology=None,
                  texts={"hermes": "# H", "pi": "# P"})
    assert result["status"] == "completed"
    assert result["topology"]["name"] == "mesh"
    assert result["topology"]["applied"] is True


def test_federated_topology_runs_in_convergence_pipeline(tmp_path):
    texts = {"hermes": "# H", "pi": "# P", "opencode": "# O"}
    seen = []

    def spawn(spec, invocation, prompt, task_dir):
        seen.append({"harness": spec.harness, "prompt": prompt})
        if "PHASE: CRITIQUE" in prompt:
            return _Proc("OBJECTION: flaw from %s" % spec.harness)
        if "PHASE: REVISE" in prompt:
            return _Proc("# revised %s" % spec.harness)
        return _Proc(texts[spec.harness])

    result = _run(tmp_path,
                  topology={"name": "federated", "subgroup_count": 2},
                  texts=texts, spawn=spawn)
    assert result["status"] == "completed"
    assert result["topology"]["name"] == "federated"
    assert result["topology"]["applied"] is True
    graph = result["topology"]["resolved"]["graph"]
    # engine member order is alphabetical: [hermes, opencode, pi]
    assert graph["subgroups"] == [["hermes", "opencode"], ["pi"]]
    assert graph["edge_count"] == 6
    critique_prompts = {row["harness"]: row["prompt"] for row in seen
                        if "PHASE: CRITIQUE" in row["prompt"]}
    assert "peer pi" in critique_prompts["hermes"]
    assert "peer pi" in critique_prompts["opencode"]
    assert "peer hermes" in critique_prompts["pi"]
    assert "peer opencode" in critique_prompts["pi"]


def test_parallel_paths_duplicates_members_and_reconciles_per_member(tmp_path):
    texts = {"hermes": "# H", "omp": "# M", "opencode": "# O", "pi": "# P"}
    seen = []

    def spawn(spec, invocation, prompt, task_dir):
        seen.append({"harness": spec.harness, "prompt": prompt})
        if "PHASE: CRITIQUE" in prompt:
            return _Proc("OBJECTION: flaw from %s" % spec.harness)
        if "PHASE: REVISE" in prompt:
            return _Proc("# revised %s" % spec.harness)
        return _Proc(texts[spec.harness])

    result = _run(tmp_path, topology={"name": "parallel_paths"},
                  texts=texts, spawn=spawn)
    assert result["status"] == "completed"
    assert result["topology"]["name"] == "parallel_paths"
    assert result["topology"]["applied"] is True
    graph = result["topology"]["resolved"]["graph"]
    # engine member order is alphabetical: hermes, omp, opencode, pi
    assert graph["merge"] == "same_member_reconciliation_revision"
    assert graph["duplicated_members"] is True
    assert [row["name"] for row in graph["paths"]] == ["a", "b"]
    assert all(row["members"] == ["hermes", "omp", "opencode", "pi"]
               for row in graph["paths"])
    assert [row["topology"] for row in graph["paths"]] == ["complete", "mesh"]

    critique_rows = [row for row in seen if "PHASE: CRITIQUE" in row["prompt"]]
    assert len(critique_rows) == 8  # two branches, four critics each
    for harness in texts:
        rows = [row for row in critique_rows if row["harness"] == harness]
        assert len(rows) == 2
        others = set(texts) - {harness}
        for row in rows:
            for peer in others:
                assert ("peer %s" % peer) in row["prompt"]
    reconciled = [row for row in seen
                  if "PARALLEL-PATH RECONCILIATION" in row["prompt"]]
    assert len(reconciled) == 4
    assert {row["harness"] for row in reconciled} == set(texts)
    for row in reconciled:
        assert "Branch a (complete)" in row["prompt"]
        assert "Branch b (mesh)" in row["prompt"]


def test_verifier_records_star_hub_selection_without_critique(tmp_path):
    texts = {"hermes": "# H", "pi": "# P", "opencode": "# O"}
    _workspace(tmp_path, tuple(texts))

    def spawn(spec, invocation, prompt, task_dir):
        if "You are the verifier" in prompt:
            return _Proc("CANDIDATE: 2")
        return _Proc(texts[spec.harness])

    result = run_plan(
        "verifier-shape", "Answer.", config=_config(tuple(texts), max_rounds=1),
        session_config={"mode": "swarm_verifier"},
        plan=plan_for("swarm_verifier"), spawn=spawn, root=tmp_path)
    assert result["status"] == "completed"
    assert result["topology"]["selection_shape"] == "star_hub_selection"
    assert result["topology"]["applied"] is False


def test_phased_ring_topology_limits_peer_notes(tmp_path, monkeypatch):
    from adverge.modes import swarm_phased

    prompts = []

    def fake(sub_id, description, category, config, force=False, options=None):
        prompts.append((sub_id, description))
        report = tmp_path / sub_id / "report.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        if "Result under review" in description:
            body = "VERDICT: ACCEPT\nthe decisive step re-derives\n"
        elif ("Synthesize the team's work" in description
              or "Candidate answers to select from" in description):
            body = "# team proof\n\nA proof of the claim.\n"
        else:
            body = "# candidate %s\n\nA candidate answer.\n" % sub_id
        report.write_text(body, encoding="utf-8")
        return {"research": {"phase": "completed",
                              "report": {"path": str(report)}}}

    monkeypatch.setattr("adverge.retrieval.session.tasks_root", lambda: tmp_path)
    result = swarm_phased.run_swarm_phased(
        "phased-ring", "prove the claim",
        {"modes": {"swarm_phased": {"explorers": 1, "team": 3, "rounds": 2,
                                    "workers": 1, "max_retries": 0}}},
        {"category": "general", "topology": "ring"},
        pre_generate_fn=fake,
        judge_fn=lambda role, prompt, meta, scope: {
            "text": "VERDICT: ACCEPT\nthe decisive step re-derives"})
    assert result["status"] == "completed"
    assert result["topology"]["name"] == "ring"
    assert result["topology"]["resolved"]["applied"] is True
    round_two = [desc for _sub, desc in prompts
                 if "Your note from the previous round:" in desc]
    assert len(round_two) == 3
    assert all(desc.count("Peer note ") == 1 for desc in round_two)


def test_streaming_releases_member_revision_before_all_critiques_finish(tmp_path):
    texts = {"hermes": "# H", "pi": "# P", "opencode": "# O"}
    revision_started = threading.Event()
    state = {"slow_waited": False}

    def spawn(spec, invocation, prompt, task_dir):
        if "PHASE: CRITIQUE" in prompt:
            if spec.harness == "pi":
                state["slow_waited"] = revision_started.wait(timeout=5.0)
            return _Proc("OBJECTION: flaw from %s" % spec.harness)
        if "PHASE: REVISE" in prompt:
            revision_started.set()
            return _Proc("# revised %s" % spec.harness)
        return _Proc(texts.get(spec.harness, "# draft"))

    result = _run(tmp_path, topology={"name": "ring", "streaming": True},
                  texts=texts, spawn=spawn)
    assert result["status"] == "completed"
    assert result["topology"]["resolved"]["concurrency"] == "parallel"
    assert state["slow_waited"] is True


def test_debate_engine_prompt_and_stream_record(tmp_path):
    texts = {"hermes": "# H", "pi": "# P", "opencode": "# O"}
    prompts = []

    def spawn(spec, invocation, prompt, task_dir):
        prompts.append(prompt)
        if "PHASE: CRITIQUE" in prompt:
            return _Proc("NO_OBJECTIONS")
        if "PHASE: REVISE" in prompt:
            return _Proc("# revised %s" % spec.harness)
        return _Proc(texts[spec.harness])

    result = _run(tmp_path, topology="debate", texts=texts, spawn=spawn)
    assert result["status"] == "completed"
    assert any("DEBATE PROTOCOL" in prompt for prompt in prompts)
    stream_summary = result["stream"]
    assert stream_summary["kinds"].get("draft", 0) >= 3
    stream_file = tmp_path / "tasks" / "t-top" / "swarm_stream.json"
    assert stream_file.exists()
    payload = json.loads(stream_file.read_text(encoding="utf-8"))
    assert any(row["kind"] == "topology" for row in payload["events"])
