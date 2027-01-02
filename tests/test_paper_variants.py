"""Stress-test the evidence-backed manuscript compiler on paper archetypes.

The five fixtures mirror the structural archetypes of real ML papers: a method
paper with ablations and scaling, a benchmark/dataset paper with a leaderboard
and metric audit, a systems/infrastructure paper with an empirical study, a
method/model paper with a real-world evaluation, and a theory paper with
recorded proofs and empirical validation. They use synthetic data; the point is
to prove what the compiler can build from artifacts and what it refuses to
invent when evidence is missing.
"""
from __future__ import annotations

import copy
import json
import shutil
import sys
from pathlib import Path

import pytest

from adverge.paper import compiler, manuscript
from adverge.paths import checkout_root

_BACKEND = checkout_root() / "development" / "code" / "gui" / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

CITATIONS = [
    {"key": "cite_a", "title": "Prior Method", "authors": ["A. Author"],
     "year": 2024, "venue": "Venue", "doi": "10.1000/a", "verified": True},
    {"key": "cite_b", "title": "Prior Benchmark", "authors": ["B. Builder"],
     "year": 2025, "venue": "Conference", "arxiv": "2612.00001", "verified": True},
]

AUTHORS = [{"name": "Ada Lovelace", "affiliation": "Lab"}]


def _base(kind: str, title: str) -> dict:
    return {
        "schema_version": 1,
        "paper_type": kind,
        "title": title,
        "authors": AUTHORS,
        "citations": copy.deepcopy(CITATIONS),
        "license": "CC-BY-4.0",
        "ethics": "No human subjects; synthetic experiments.",
        "release": {"code": "https://example.org/code",
                    "data": "https://example.org/data",
                    "project_page": "https://example.org/paper"},
    }


def method_360_jepa_like() -> dict:
    bundle = _base("method", "Latent Prediction Is All You Need")
    bundle.update({
        "abstract": "Ray-aligned latent prediction reaches 0.75 mIoU on the held-out benchmark.",
        "method": {"summary": "Predict student latents at corresponding physical rays.",
                   "hyperparameters": {"mask_ratio": 0.5, "epochs": 10}},
        "datasets": [{"id": "ds1", "name": "PanoramaBench",
                      "splits": {"train": 1000, "test": 200},
                      "license": "CC-BY-4.0", "protocol": "ray-aligned",
                      "evaluator": "mIoU", "hash": "dataset-hash"}],
        "experiments": [
            {"id": "exp1", "name": "360-JEPA", "config": {"mask_ratio": 0.5},
             "commit": "abc123", "environment": "python3.12", "seeds": [42, 43],
             "dataset": "ds1", "metrics": {"miou": 0.75, "latency": 0.2},
             "std": {"miou": 0.01}, "compute": {"gpu_hours": 10}},
        ],
        "baselines": [{"id": "base1", "name": "Baseline", "metrics": {"miou": 0.68}}],
        "ablations": [{"id": "abl1", "name": "No ray alignment", "setting": "remove",
                       "metrics": {"miou": 0.65}, "delta": -0.10}],
        "scaling": [{"id": "sc1", "model": "ViT-S", "params": 0.1,
                     "metrics": {"miou": 0.71}}],
        "tables": [{"id": "tab1", "caption": "Selected configurations.",
                    "columns": ["Setting", "mIoU"],
                    "rows": [["Main", "0.75"], ["Baseline", "0.68"]],
                    "source": ["exp1", "base1"], "section": "experiments"}],
        "figures": [
            {"id": "fig1", "caption": "Recorded panoramic metrics with error bars.",
             "kind": "grouped_bar", "labels": ["main", "baseline"],
             "xlabel": "Configuration", "ylabel": "Score",
             "series": [
                 {"name": "mIoU", "values": [0.75, 0.68], "errors": [0.01, 0.02]},
                 {"name": "Recall", "values": [0.80, 0.72], "errors": [0.015, 0.02]}],
             "source": ["exp1", "base1"], "section": "experiments"},
            {"id": "fig2", "caption": "Recorded metric trajectory across steps.",
             "kind": "line", "x": [1, 2, 3, 4],
             "xlabel": "Training step", "ylabel": "Accuracy",
             "series": [
                 {"name": "Train", "values": [0.50, 0.65, 0.78, 0.84],
                  "errors": [0.020, 0.015, 0.020, 0.010]},
                 {"name": "Validation", "values": [0.48, 0.61, 0.70, 0.72],
                  "errors": [0.020, 0.020, 0.015, 0.020]}],
             "source": ["exp1", "base1"], "section": "experiments"},
            {"id": "fig3", "caption": "Recorded condition matrix heatmap.",
             "kind": "heatmap",
             "matrix": [[0.10, 0.25, 0.40], [0.35, 0.75, 0.55], [0.20, 0.45, 0.60]],
             "x_labels": ["Low", "Mid", "High"], "y_labels": ["A", "B", "C"],
             "source": ["exp1", "abl1"], "section": "experiments"},
            {"id": "fig4", "caption": "Recorded multi-panel comparison.",
             "kind": "multi_panel", "source": ["exp1", "base1"],
             "section": "experiments",
             "panels": [
                 {"id": "fig4a", "kind": "bar", "caption": "Bar comparison",
                  "labels": ["main", "baseline"],
                  "series": [{"name": "mIoU", "values": [0.75, 0.68]}]},
                 {"id": "fig4b", "kind": "line", "caption": "Scaling curve",
                  "x": [1, 2, 3], "series": [
                      {"name": "mIoU", "values": [0.60, 0.71, 0.75]}]}]}],
        "sections": [
            {"id": "abstract", "claims": [
                {"id": "abs1", "text": "Ray-aligned latent prediction reaches 0.75 mIoU on the held-out benchmark.",
                 "evidence": ["exp1"]}]},
            {"id": "introduction", "claims": [
                {"id": "int1", "text": "We study panoramic representation learning.",
                 "evidence": ["exp1"], "citations": ["cite_a"]}]},
            {"id": "related_work", "claims": [
                {"id": "rel1", "text": "Prior panoramic representation work is recorded.",
                 "evidence": ["cite_a"], "citations": ["cite_a"]}]},
            {"id": "method", "claims": [
                {"id": "meth1", "text": "We train a ray-aligned latent predictor.",
                 "evidence": ["method"]}]},
            {"id": "experiments", "claims": [
                {"id": "expc1", "text": "The main run reaches the recorded mIoU.",
                 "evidence": ["exp1"]}]},
            {"id": "ablations", "claims": [
                {"id": "ablc1", "text": "Removing ray alignment lowers the recorded mIoU.",
                 "evidence": ["abl1"]}]},
            {"id": "scaling", "claims": [
                {"id": "scc1", "text": "The scaling table records one backbone size.",
                 "evidence": ["sc1"]}]},
            {"id": "limitations", "claims": [
                {"id": "lim1", "text": "The scope is the recorded benchmark.",
                 "evidence": ["exp1"]}]},
            {"id": "conclusion", "claims": [
                {"id": "con1", "text": "Latent prediction is a recorded option.",
                 "evidence": ["exp1"]}]},
            {"id": "reproducibility", "claims": [
                {"id": "rep1", "text": "The run records seeds, config and commit.",
                 "evidence": ["exp1"]}]},
        ],
        "limitations": ["The claim is limited to the recorded panoramic benchmark."],
    })
    return bundle


def benchmark_worldatlas_like() -> dict:
    bundle = _base("benchmark", "WorldAtlas: A Unified Benchmark")
    bundle.update({
        "abstract": "The benchmark records 5000 specifications and evaluates 44 model runs.",
        "benchmark": {"name": "Atlas", "n_specs": 5000, "n_models": 44},
        "datasets": [{"id": "ds1", "name": "AtlasCore",
                      "splits": {"dev": 800, "test": 200},
                      "license": "CC-BY-4.0", "protocol": "next-state",
                      "evaluator": "video-metrics", "hash": "dataset-hash"}],
        "model_runs": [
            {"id": "run1", "model": "ModelA", "metrics": {"score": 0.8},
             "seeds": [1, 2], "std": {"score": 0.02}},
            {"id": "run2", "model": "ModelB", "metrics": {"score": 0.7},
             "seeds": [1, 2], "std": {"score": 0.03}},
        ],
        "metric_audit": [{"metric": "score", "discriminative": 0.9,
                          "robustness": 0.8, "redundancy": 0.1,
                          "human_agreement": 0.85, "decision": "retain"}],
        "figures": [
            {"id": "fig1", "caption": "Recorded leaderboard scores with uncertainty.",
             "kind": "bar", "labels": ["ModelA", "ModelB"],
             "series": [{"name": "score", "values": [0.8, 0.7],
                         "errors": [0.02, 0.03]}],
             "xlabel": "Model", "ylabel": "Score",
             "source": ["run1", "run2"], "section": "leaderboard"},
            {"id": "fig2", "caption": "Recorded metric-audit scores.",
             "kind": "bar",
             "labels": ["Discriminative", "Robustness", "Redundancy",
                        "Human agreement"],
             "series": [{"name": "score", "values": [0.9, 0.8, 0.1, 0.85]}],
             "xlabel": "Metric", "ylabel": "Recorded score",
             "source": ["metric_audit"], "section": "metric_audit"}],
        "human_eval": {"raters": 30, "agreement": 0.82, "task": "pairwise"},
        "sections": [
            {"id": "abstract", "claims": [
                {"id": "abs1", "text": "The benchmark records 5000 specifications and evaluates 44 model runs.",
                 "evidence": ["benchmark"]}]},
            {"id": "introduction", "claims": [
                {"id": "int1", "text": "We benchmark world generation capabilities.",
                 "evidence": ["benchmark"], "citations": ["cite_b"]}]},
            {"id": "related_work", "claims": [
                {"id": "rel1", "text": "Prior benchmarks are recorded in the bibliography.",
                 "evidence": ["cite_b"], "citations": ["cite_b"]}]},
            {"id": "benchmark", "claims": [
                {"id": "bnch1", "text": "The benchmark specification is recorded.",
                 "evidence": ["benchmark"]}]},
            {"id": "dataset_curation", "claims": [
                {"id": "dat1", "text": "The dataset splits and protocol are recorded.",
                 "evidence": ["ds1"]}]},
            {"id": "evaluation", "claims": [
                {"id": "eval1", "text": "The evaluator and metric audit are recorded.",
                 "evidence": ["metric_audit"]}]},
            {"id": "metric_audit", "claims": [
                {"id": "aud1", "text": "The human-agreement figure is recorded.",
                 "evidence": ["metric_audit"]}]},
            {"id": "leaderboard", "claims": [
                {"id": "lead1", "text": "The leaderboard lists the recorded model runs.",
                 "evidence": ["run1", "run2"]}]},
            {"id": "human_eval", "claims": [
                {"id": "hum1", "text": "Human raters and agreement are recorded.",
                 "evidence": ["human_eval"]}]},
            {"id": "limitations", "claims": [
                {"id": "lim1", "text": "The benchmark scope is the recorded tasks.",
                 "evidence": ["benchmark"]}]},
            {"id": "conclusion", "claims": [
                {"id": "con1", "text": "The benchmark makes the tension measurable.",
                 "evidence": ["benchmark"]}]},
            {"id": "reproducibility", "claims": [
                {"id": "rep1", "text": "Runs and datasets record their protocol.",
                 "evidence": ["run1"]}]},
        ],
        "limitations": ["The benchmark covers the recorded tasks and metrics only."],
    })
    return bundle


def systems_recurva_like() -> dict:
    bundle = _base("systems", "Recurva: Nested Loops")
    bundle.update({
        "abstract": "The nested-loop harness improves reproduction from 0.2847 to 0.4287.",
        "protocol": {"name": "Nested loops", "layers": 2, "feedback": "visible"},
        "system": {"name": "Recurva runtime", "snapshots": True},
        "experiments": [
            {"id": "exp1", "name": "Harness2", "config": {"layers": 2},
             "commit": "def456", "environment": "python3.12", "seeds": [1, 2],
             "dataset": "CyberGym", "metrics": {"reproduction": 0.2847,
                                                 "improved": 0.4287},
             "std": {"improved": 0.01}, "compute": {"gpu_hours": 3}},
        ],
        "baselines": [{"id": "base1", "name": "Base harness",
                       "metrics": {"reproduction": 0.2847}}],
        "ablations": [{"id": "abl1", "name": "Retention rule threshold",
                       "setting": "ab", "metrics": {"reproduction": 0.4287},
                       "delta": 0.0}],
        "sections": [
            {"id": "abstract", "claims": [
                {"id": "abs1", "text": "The nested-loop harness improves reproduction from 0.2847 to 0.4287.",
                 "evidence": ["exp1"]}]},
            {"id": "introduction", "claims": [
                {"id": "int1", "text": "We study recursive self-improvement infrastructure.",
                 "evidence": ["exp1"], "citations": ["cite_a"]}]},
            {"id": "related_work", "claims": [
                {"id": "rel1", "text": "Prior self-improvement work is recorded.",
                 "evidence": ["cite_a"], "citations": ["cite_a"]}]},
            {"id": "protocol", "claims": [
                {"id": "prot1", "text": "A loop layer separates visible and held-out feedback.",
                 "evidence": ["protocol"]}]},
            {"id": "architecture", "claims": [
                {"id": "arch1", "text": "The runtime records snapshots and events.",
                 "evidence": ["system"]}]},
            {"id": "empirical_study", "claims": [
                {"id": "emp1", "text": "The case study is recorded on CyberGym and Harvey LAB.",
                 "evidence": ["exp1"]}]},
            {"id": "results", "claims": [
                {"id": "res1", "text": "The measured reproduction rates are recorded.",
                 "evidence": ["exp1", "base1"]}]},
            {"id": "limitations", "claims": [
                {"id": "lim1", "text": "The result is confined to the recorded benchmarks.",
                 "evidence": ["exp1"]}]},
            {"id": "conclusion", "claims": [
                {"id": "con1", "text": "The infrastructure makes the experiment diagnosable.",
                 "evidence": ["exp1"]}]},
            {"id": "reproducibility", "claims": [
                {"id": "rep1", "text": "The configuration and seeds are recorded.",
                 "evidence": ["exp1"]}]},
        ],
        "limitations": ["The reported case study covers the recorded benchmarks."],
    })
    return bundle


def method_phiwam_like() -> dict:
    bundle = _base("method", "Phi-WAM: A Latent World Action Model")
    bundle.update({
        "abstract": "The model reaches 0.772 success on the recorded manipulation task.",
        "method": {"summary": "Condition latent world transitions on control-relevant signals.",
                   "hyperparameters": {"steps": 1000}},
        "datasets": [{"id": "ds1", "name": "LIBERO-Plus",
                      "splits": {"train": 500, "test": 100},
                      "license": "Research-only", "protocol": "controlled",
                      "evaluator": "success-rate", "hash": "dataset-hash"}],
        "experiments": [
            {"id": "exp1", "name": "Phi-WAM", "config": {"steps": 1000},
             "commit": "ghi789", "environment": "python3.12", "seeds": [7],
             "dataset": "ds1", "metrics": {"success": 0.772},
             "std": {"success": 0.01}, "compute": {"gpu_hours": 4}},
        ],
        "baselines": [{"id": "base1", "name": "Pixel-space baseline",
                       "metrics": {"success": 0.55}}],
        "ablations": [{"id": "abl1", "name": "No control-conditioned foresight",
                       "setting": "remove", "metrics": {"success": 0.64},
                       "delta": -0.13}],
        "sections": [
            {"id": "abstract", "claims": [
                {"id": "abs1", "text": "The model reaches 0.772 success on the recorded manipulation task.",
                 "evidence": ["exp1"]}]},
            {"id": "introduction", "claims": [
                {"id": "int1", "text": "We study vision-language manipulation control.",
                 "evidence": ["exp1"], "citations": ["cite_a"]}]},
            {"id": "related_work", "claims": [
                {"id": "rel1", "text": "Prior world action models are recorded.",
                 "evidence": ["cite_a"], "citations": ["cite_a"]}]},
            {"id": "method", "claims": [
                {"id": "meth1", "text": "The model uses control-relevant transitions.",
                 "evidence": ["method"]}]},
            {"id": "experiments", "claims": [
                {"id": "expc1", "text": "The main run reaches the recorded success rate.",
                 "evidence": ["exp1"]}]},
            {"id": "ablations", "claims": [
                {"id": "ablc1", "text": "Removing the foresight lowers success.",
                 "evidence": ["abl1"]}]},
            {"id": "limitations", "claims": [
                {"id": "lim1", "text": "The evidence is the recorded manipulation benchmark.",
                 "evidence": ["exp1"]}]},
            {"id": "conclusion", "claims": [
                {"id": "con1", "text": "Latent control-conditioned transitions are useful.",
                 "evidence": ["exp1"]}]},
            {"id": "reproducibility", "claims": [
                {"id": "rep1", "text": "The run records its configuration and seed.",
                 "evidence": ["exp1"]}]},
        ],
        "limitations": ["The evaluation is the recorded manipulation benchmark."],
    })
    return bundle


def theory_geometric_like() -> dict:
    bundle = _base("theory", "Geometric Decomposition of Reasoning Logic")
    bundle.update({
        "abstract": "The geometric objective improves Pass@1 by 0.127 on the recorded setting.",
        "theorems": [{"id": "thm1", "label": "Decomposition",
                      "statement": "The latent reasoning chain decomposes into a principal direction and an orthogonal subspace.",
                      "proof": "Apply compact singular value decomposition to the recorded latent chain.",
                      "formal_verified": False}],
        "method": {"summary": "Align the principal direction and expand the orthogonal subspace.",
                   "hyperparameters": {"beta": 0.1}},
        "experiments": [
            {"id": "exp1", "name": "Geometric objective", "config": {"beta": 0.1},
             "commit": "jkl012", "environment": "python3.12", "seeds": [1, 2],
             "dataset": "MATH", "metrics": {"pass1": 0.127},
             "std": {"pass1": 0.01}, "compute": {"gpu_hours": 5}},
        ],
        "baselines": [{"id": "base1", "name": "Outcome-only", "metrics": {"pass1": 0.0}}],
        "sections": [
            {"id": "abstract", "claims": [
                {"id": "abs1", "text": "The geometric objective improves Pass@1 by 0.127 on the recorded setting.",
                 "evidence": ["exp1"]}]},
            {"id": "introduction", "claims": [
                {"id": "int1", "text": "We study latent chain-of-thought geometry.",
                 "evidence": ["exp1"], "citations": ["cite_a"]}]},
            {"id": "related_work", "claims": [
                {"id": "rel1", "text": "Prior latent reasoning methods are recorded.",
                 "evidence": ["cite_a"], "citations": ["cite_a"]}]},
            {"id": "preliminaries", "claims": [
                {"id": "pre1", "text": "We use compact singular value decomposition.",
                 "evidence": ["method"]}]},
            {"id": "theory", "claims": [
                {"id": "thc1", "text": "The decomposition separates the principal direction from the orthogonal subspace.",
                 "evidence": ["thm1"]}]},
            {"id": "experiments", "claims": [
                {"id": "expc1", "text": "The recorded experiment measures the improvement.",
                 "evidence": ["exp1"]}]},
            {"id": "limitations", "claims": [
                {"id": "lim1", "text": "The empirical setting is the recorded benchmark.",
                 "evidence": ["exp1"]}]},
            {"id": "conclusion", "claims": [
                {"id": "con1", "text": "The decomposition identifies a geometric objective.",
                 "evidence": ["thm1"]}]},
            {"id": "reproducibility", "claims": [
                {"id": "rep1", "text": "The experiment records its seeds and configuration.",
                 "evidence": ["exp1"]}]},
        ],
        "limitations": ["The theorem is recorded informally and empirical scope is the recorded benchmark."],
    })
    return bundle


def review_short_like() -> dict:
    bundle = _base("review", "A Short Review of Recorded Methods")
    bundle["abstract"] = "This review summarizes the recorded methods and their limits."
    bundle["limitations"] = "Only the two recorded citations are covered."
    claims = {
        "introduction": "The recorded methods motivate this short review.",
        "related_work": "Prior Method and Prior Benchmark are the recorded comparators.",
        "analysis": "The two recorded works address complementary questions.",
        "discussion": "Their differences are visible in the recorded venue metadata.",
        "limitations": "Only the two recorded citations are covered.",
        "conclusion": "The review is limited to the recorded evidence base.",
    }
    bundle["sections"] = [
        {"id": name, "claims": [{"id": name + "1", "text": text,
                                  "evidence": ["cite_a", "cite_b"],
                                  "citations": ["cite_a", "cite_b"]}]}
        for name, text in claims.items()
    ]
    return bundle


def prose_short_like() -> dict:
    return {
        **_base("prose", "A Short Recorded Note"),
        "abstract": "A recorded note without experimental artifacts.",
    }


VARIANTS = {
    "method_360_jepa": (method_360_jepa_like, "method"),
    "benchmark_worldatlas": (benchmark_worldatlas_like, "benchmark"),
    "systems_recurva": (systems_recurva_like, "systems"),
    "method_phiwam": (method_phiwam_like, "method"),
    "theory_geometric": (theory_geometric_like, "theory"),
    "review_short": (review_short_like, "review"),
    "prose_short": (prose_short_like, "prose"),
}


def _report() -> dict:
    return {"task_id": "variant-task", "question": "A recorded paper",
            "phase": "completed", "claim_source_map": [], "sources": [],
            "counts": {}}


@pytest.mark.parametrize("name", list(VARIANTS))
def test_all_paper_variants_compile_and_pass_checks(name, tmp_path):
    build, expected_type = VARIANTS[name]
    built = manuscript.render_manuscript(_report(), build())
    assert built["paper_type"] == expected_type
    assert built["checks"]["status"] == "pass", built["checks"]["blockers"]
    assert built["checks"]["paper_ready"] is True
    assert built["tex"].isascii()
    assert "\\begin{document}" in built["tex"]
    assert "\\begin{thebibliography}" in built["tex"]
    if expected_type in ("method", "benchmark", "systems", "theory"):
        assert built["tables"] >= 1
    # Every variant has its declared section/evidence requirements checked.
    assert built["checks"]["section_requirements"]["ok"] is True
    if shutil.which("pdflatex"):
        result = compiler.compile_tex(built["tex"], tmp_path / (name + ".pdf"))
        assert result["status"] == "built", result
        assert (tmp_path / (name + ".pdf")).stat().st_size > 1000


def test_method_without_ablations_is_blocked_not_filled():
    bundle = method_360_jepa_like()
    bundle["ablations"] = []
    built = manuscript.render_manuscript(_report(), bundle)
    assert "missing_evidence:ablations" in built["blockers"]
    assert built["checks"]["paper_ready"] is False


def test_unverified_number_and_citation_are_blocked():
    bundle = method_360_jepa_like()
    bundle["sections"][0]["claims"][0]["text"] = (
        "Ray-aligned latent prediction reaches 0.75 mIoU and 99.9% coverage.")
    bundle["citations"][0]["verified"] = False
    built = manuscript.render_manuscript(_report(), bundle)
    assert any(item.startswith("unverified_number:abstract:99.9")
               for item in built["blockers"])
    assert "citation_unverified:cite_a" in built["blockers"]
    assert "claim_citation_unverified:int1:cite_a" in built["blockers"]
    assert "\\cite{cite-a}" not in built["tex"]


def test_benchmark_without_human_eval_is_blocked():
    bundle = benchmark_worldatlas_like()
    bundle["human_eval"] = {}
    built = manuscript.render_manuscript(_report(), bundle)
    assert "missing_evidence:human_eval" in built["blockers"]
    assert built["checks"]["paper_ready"] is False


def test_overclaim_requires_bounded_limitations():
    bundle = method_360_jepa_like()
    bundle["title"] = "Latent Prediction Is All You Need"
    bundle["limitations"] = []
    bundle["sections"] = [s for s in bundle["sections"]
                          if s["id"] != "limitations"]
    built = manuscript.render_manuscript(_report(), bundle)
    assert any(item.startswith("overclaim_unbounded:") for item in built["blockers"])
    bundle["limitations"] = ["Bounded to the recorded benchmark."]
    bundle["sections"].append({"id": "limitations", "claims": [
        {"id": "lim1", "text": "Bounded to the recorded benchmark.",
         "evidence": ["exp1"]}]})
    built2 = manuscript.render_manuscript(_report(), bundle)
    assert not any(item.startswith("overclaim_unbounded:") for item in built2["blockers"])


def test_theory_proof_is_required_and_formal_check_is_reported():
    bundle = theory_geometric_like()
    bundle["theorems"][0]["proof"] = ""
    built = manuscript.render_manuscript(_report(), bundle)
    assert "theorem_missing_proof:thm1" in built["blockers"]
    bundle["theorems"][0]["proof"] = "Apply compact SVD."
    built2 = manuscript.render_manuscript(_report(), bundle)
    assert built2["checks"]["paper_ready"] is True
    assert "theorem_proof_not_formally_verified:thm1" in built2["warnings"]


def test_table_and_figure_require_recorded_sources():
    bundle = method_360_jepa_like()
    bundle["tables"][0]["source"] = []
    bundle["figures"][0]["source"] = []
    built = manuscript.render_manuscript(_report(), bundle)
    assert "table_without_source:tab1" in built["blockers"]
    assert "figure_without_source:fig1" in built["blockers"]


def test_benchmark_missing_core_evidence_names_each_gap():
    bundle = benchmark_worldatlas_like()
    bundle["datasets"] = []
    bundle["model_runs"] = []
    bundle["metric_audit"] = []
    built = manuscript.render_manuscript(_report(), bundle)
    for need in ("datasets", "model_runs", "metric_audit"):
        assert "missing_evidence:" + need in built["blockers"], (need, built["blockers"])
    assert built["checks"]["paper_ready"] is False


def test_system_without_protocol_or_reproducibility_is_blocked():
    bundle = systems_recurva_like()
    bundle["protocol"] = {}
    bundle["experiments"][0].pop("commit")
    bundle["license"] = ""
    built = manuscript.render_manuscript(_report(), bundle)
    assert "missing_evidence:protocol" in built["blockers"]
    assert "reproducibility_missing:exp1:commit" in built["blockers"]
    assert "missing_evidence:license" in built["blockers"]


def test_method_missing_statistics_and_authors_is_blocked():
    bundle = method_phiwam_like()
    bundle["experiments"][0]["seeds"] = []
    bundle["experiments"][0]["std"] = {}
    bundle["authors"] = []
    built = manuscript.render_manuscript(_report(), bundle)
    assert "statistics_missing_seeds" in built["blockers"]
    assert "statistics_missing_uncertainty" in built["blockers"]
    assert "missing_evidence:authors" in built["blockers"]


def test_unknown_evidence_reference_is_named():
    bundle = method_360_jepa_like()
    bundle["sections"][3]["claims"][0]["evidence"].append("ghost-artifact")
    built = manuscript.render_manuscript(_report(), bundle)
    assert any("unknown_evidence:meth1:ghost-artifact" == item
               for item in built["blockers"])


def test_route_writes_manuscript_sidecars_when_bundle_exists(tmp_path, monkeypatch):
    import research_routes
    import research_ux_routes as ux

    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)
    monkeypatch.setattr(ux, "_tasks_dir", lambda: tmp_path)
    task = tmp_path / "t"
    task.mkdir()
    (task / "report.json").write_text(json.dumps(_report()), encoding="utf-8")
    (task / "research_session.json").write_text("{}", encoding="utf-8")
    (task / "paper_artifacts.json").write_text(
        json.dumps(method_360_jepa_like()), encoding="utf-8")
    code, body = ux.h_research_export({"task_id": "t", "format": "tex"})
    assert code == 200, body
    payload = body["payload"]
    assert payload["paper_type"] == "method"
    assert payload["paper_ready"] is True
    assert (task / "references.bib").is_file()
    manifest = json.loads((task / "manuscript_manifest.json").read_text())
    assert manifest["paper_type"] == "method"
    assert manifest["checks"]["paper_ready"] is True
    assert "\\section{Experiments}" in (task / "report.tex").read_text()


def test_cli_export_uses_manuscript_bundle(tmp_path, monkeypatch):
    from adverge.retrieval import cli as cli_mod

    task = tmp_path / "t"
    task.mkdir()
    (task / "report.json").write_text(json.dumps(_report()), encoding="utf-8")
    (task / "paper_artifacts.json").write_text(
        json.dumps(benchmark_worldatlas_like()), encoding="utf-8")
    monkeypatch.setattr(cli_mod, "_task_dir_or_none", lambda task_id: task)
    rc = cli_mod.main(["export", "t", "--format", "tex"])
    assert rc == 0
    tex = (task / "report.tex").read_text()
    assert "\\section{Leaderboard and Analysis}" in tex
    assert (task / "references.bib").is_file()
    manifest = json.loads((task / "manuscript_manifest.json").read_text())
    assert manifest["paper_type"] == "benchmark"
    assert manifest["checks"]["compile"]["status"] == "not_run"


def test_identical_abstract_text_and_abstract_claim_render_once():
    bundle = method_360_jepa_like()
    built = manuscript.render_manuscript(_report(), bundle)
    assert built["tex"].count(
        "Ray-aligned latent prediction reaches 0.75 mIoU on the held-out benchmark."
    ) == 1


def test_duplicate_clean_citation_keys_are_blocked_without_duplicate_bibitems():
    bundle = method_360_jepa_like()
    bundle["citations"].extend([
        {"key": "collide a", "title": "Dup A", "authors": ["A"], "year": 2024,
         "doi": "10.1000/x", "verified": True},
        {"key": "collide-a", "title": "Dup B", "authors": ["B"], "year": 2024,
         "doi": "10.1000/y", "verified": True},
    ])
    built = manuscript.render_manuscript(_report(), bundle)
    assert "duplicate_citation_key:collide-a" in built["blockers"]
    assert built["tex"].count("\\bibitem{collide-a}") == 1


def test_empty_prose_is_blocked_and_recorded_prose_passes():
    bundle = {"paper_type": "prose", "title": "Empty"}
    built = manuscript.render_manuscript(_report(), bundle)
    assert "empty_manuscript" in built["blockers"]
    assert built["checks"]["paper_ready"] is False
    built2 = manuscript.render_manuscript(_report(), prose_short_like())
    assert built2["checks"]["paper_ready"] is True, built2["blockers"]


def test_malformed_bundle_is_reported_not_silently_ignored(tmp_path):
    task = tmp_path / "t"
    task.mkdir()
    (task / "paper_artifacts.json").write_text("{broken", encoding="utf-8")
    tex, built = manuscript.render_for_task(task, _report())
    assert tex is None
    assert built["blockers"] == ["invalid_paper_artifacts"]
    assert built["checks"]["paper_ready"] is False


def test_malformed_bundle_route_reports_blocker(tmp_path, monkeypatch):
    import research_routes
    import research_ux_routes as ux

    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)
    monkeypatch.setattr(ux, "_tasks_dir", lambda: tmp_path)
    task = tmp_path / "t"
    task.mkdir()
    (task / "report.json").write_text(json.dumps(_report()), encoding="utf-8")
    (task / "research_session.json").write_text("{}", encoding="utf-8")
    (task / "paper_artifacts.json").write_text("{broken", encoding="utf-8")
    code, body = ux.h_research_export({"task_id": "t", "format": "tex"})
    assert code == 200, body
    payload = body["payload"]
    assert payload["paper_ready"] is False
    assert payload["blockers"] == ["invalid_paper_artifacts"]
    manifest = json.loads((task / "manuscript_manifest.json").read_text())
    assert manifest["checks"]["paper_ready"] is False


def test_tex_pdf_route_records_compile_status_in_manifest(tmp_path, monkeypatch):
    import research_routes
    import research_ux_routes as ux

    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)
    monkeypatch.setattr(ux, "_tasks_dir", lambda: tmp_path)
    task = tmp_path / "t"
    task.mkdir()
    (task / "report.json").write_text(json.dumps(_report()), encoding="utf-8")
    (task / "research_session.json").write_text("{}", encoding="utf-8")
    (task / "paper_artifacts.json").write_text(
        json.dumps(method_360_jepa_like()), encoding="utf-8")
    code, body = ux.h_research_export({"task_id": "t", "format": "tex_pdf"})
    assert code == 200, body
    assert body["payload"]["paper_ready"] is True
    manifest = json.loads((task / "manuscript_manifest.json").read_text())
    assert manifest["checks"]["compile"]["status"] == "built"
    assert manifest["checks"]["compile"]["bytes"] > 1000
    assert manifest["release"]["code"] == "https://example.org/code"
