"""Paper-guided exploration (PESTO-inspired) is additive and evidence-scoped."""
from __future__ import annotations

import json
from pathlib import Path

from adverge.research import paper_guidance as pg
from adverge.retrieval import report as report_mod


def _records():
    return [
        {
            "id": "doi:10.1/sparse",
            "title": "Sparse attention study",
            "verdict": "ok",
            "text": (
                "Prior work on sparse attention shows scaling limits. Existing "
                "transformers suffer from memory bottlenecks and missing long-range "
                "paths. We propose a routing architecture with dynamic sparsity. "
                "We evaluate on long-context benchmarks with ablations and baselines. "
                "Results show 12% accuracy improvement over baselines. Analysis "
                "indicates routing reduces attention cost because fewer tokens are "
                "attended. Future work should test robustness."
            ),
        },
        {
            "id": "doi:10.1/retrieval",
            "title": "Retrieval augmented reasoning",
            "verdict": "ok",
            "sections": {
                "Introduction": "Prior work on retrieval methods has limited recall.",
                "Limitations": "The method fails on unseen domains and lacks calibrated uncertainty.",
                "Method": "We propose a verifier-guided retrieval method.",
                "Experiments": "We compare on three benchmarks with ablations.",
                "Results": "The method improves accuracy by 8%.",
                "Discussion": "Analysis suggests uncertainty calibration explains gains.",
                "Future work": "Future direction is to test long-horizon agents.",
            },
        },
    ]


def test_graph_has_roles_dependencies_and_deterministic_shape():
    graph = pg.build_graph(_records())
    assert len(graph["papers"]) == 2
    roles = graph["roles"]
    assert roles.get("gap", 0) >= 1
    assert roles.get("method", 0) >= 1
    assert roles.get("experiment", 0) >= 1
    assert graph["edges"]
    assert all(edge["from"] != edge["to"] for edge in graph["edges"])
    assert graph == pg.build_graph(_records())


def test_selection_rules_cover_pesto_operations_with_provenance():
    graph = pg.build_graph(_records())
    tasks = pg.select_tasks(graph, max_tasks=12)
    rules = {task["rule"] for task in tasks}
    assert "literature_to_gap" in rules
    assert "gap_to_method" in rules
    assert "method_to_experiments" in rules
    assert "results_to_analysis" in rules
    for task in tasks:
        assert task["question"]
        assert task["context_node_ids"]
        assert task["reference_node_ids"]
        assert task["rubric"]
        node_ids = {node["id"] for node in graph["nodes"]}
        assert set(task["context_node_ids"]) <= node_ids
        assert set(task["reference_node_ids"]) <= node_ids
        assert task["paper_ids"]


def test_rubric_scores_relevant_candidate_above_unrelated_candidate():
    task = pg.select_tasks(pg.build_graph(_records()), max_tasks=1)[0]
    relevant = (
        "Propose a routing architecture that addresses sparse attention memory "
        "bottlenecks and test it on long-context benchmarks with a baseline, "
        "ablations, and accuracy metrics."
    )
    unrelated = "Bake a chocolate cake and decorate it with strawberries."
    good = pg.score_candidate(relevant, task)
    bad = pg.score_candidate(unrelated, task)
    assert good["score"] > bad["score"]
    assert good["satisfied"] > bad["satisfied"]


def test_paper_guidance_is_not_applicable_to_web_only_culture_runs():
    assert pg.applies(domain="culture", source_types=["web"]) is False
    assert pg.applies(domain="sports", source_types=["web"]) is False
    assert pg.applies(domain="academic", source_types=["academic", "web"]) is True
    assert pg.applies(domain="biomedical", source_types=["biomedical"]) is True


def test_explore_is_additive_writes_artifact_and_labels_unverified(tmp_path: Path):
    block = pg.explore("How can sparse attention improve long-context reasoning?",
                       _records(), {"paper_guidance": {"enabled": True,
                                                        "max_tasks": 4,
                                                        "max_candidates": 2}},
                       task_dir=tmp_path)
    assert block["status"] == "ok"
    assert block["enabled"] is True
    assert block["unverified_exploration"] is True
    assert "unverified" in block["note"].lower()
    assert block["tasks"]
    for task in block["tasks"]:
        assert task["candidates"]
        assert task["candidates"][0]["rubric"]["score"] >= task["candidates"][-1]["rubric"]["score"]
    artifact = tmp_path / pg.FILENAME
    assert artifact.is_file()
    payload = json.loads(artifact.read_text(encoding="utf-8"))
    assert payload["schema_version"] == pg.SCHEMA_VERSION
    assert payload["counts"]["tasks"] == len(block["tasks"])
    assert "claim" not in json.dumps(payload["tasks"]).lower() or "not evidence claims" in block["note"].lower()


def test_explore_can_be_disabled_and_empty_is_safe(tmp_path: Path):
    disabled = pg.explore("q", _records(), {"paper_guidance": {"enabled": False}},
                          task_dir=tmp_path)
    assert disabled["status"] == "disabled" and disabled["tasks"] == []
    assert not (tmp_path / pg.FILENAME).exists()
    empty = pg.explore("q", [], {"paper_guidance": {"enabled": True}},
                       task_dir=tmp_path)
    assert empty["status"] == "empty" and empty["tasks"] == []


def test_explore_accepts_model_generated_candidates_when_supplied(tmp_path: Path):
    seen = []

    def generate(question, task):
        seen.append((question, task["rule"]))
        return ["Test a routing architecture with a baseline and accuracy metric."]

    block = pg.explore("q", _records(), {"paper_guidance": {"enabled": True,
                                                             "max_tasks": 1,
                                                             "max_candidates": 1}},
                       task_dir=tmp_path, generate_fn=generate)
    assert seen and seen[0][1]
    candidate = block["tasks"][0]["candidates"][0]
    assert candidate["origin"] == "model"
    assert candidate["rubric"]["score"] > 0


def test_report_carries_paper_guidance_section_without_changing_claims():
    block = pg.explore("How do sparse attention and retrieval interact?",
                       _records(), {"paper_guidance": {"max_tasks": 2}})
    state = {
        "task_id": "t-pg", "question": "How do sparse attention and retrieval interact?",
        "phase": "completed", "category": "general", "records": _records(),
        "ranked_ids": [r["id"] for r in _records()],
        "paper_guidance": block,
    }
    report = report_mod.build_report(state)
    assert report["paper_guidance"] == block
    assert "## Paper-guided exploration" in report["markdown"]
    assert "unverified research proposals" in report["markdown"].lower()
    # The new path is additive: the evidence claim list remains the report's
    # own grounded claim map.
    assert isinstance(report["claim_source_map"], list)
    assert report["counts"]["claims"] == len(report["claim_source_map"])


def test_markdown_render_is_empty_for_disabled_or_empty_block():
    assert pg.render_markdown(None) == ""
    assert pg.render_markdown({"status": "empty", "tasks": []}) == ""
    assert pg.render_markdown({"status": "disabled", "tasks": []}) == ""
