"""swarm_sequential is a self-healing chain, not an all-or-nothing one.

The chain exists to raise quality by adding harnesses, not to require every
harness to succeed. A step that fails is skipped; the next step still runs and
still receives the context accumulated from the steps that did answer. The last
skill in the chain is the deliverable only if it produced one: when it fails, the
previous usable step is promoted. Only when *every* spawned step failed is there
no answer at all.

These cases are pinned here because the opposite behaviour shipped in the
sibling repositories: the last spawned step was published even when it had
failed, and a chain of failures still wrote a "final" made of error text.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_swarm_sequential_chain import make_repo  # noqa: E402


def test_a_failed_last_step_promotes_the_previous_usable_step(tmp_path):
    """step 1 answers, step 2 fails -> step 1's message is the deliverable."""
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"message": "answer from hermes"},
                                "omp": {"exit": 9, "message": "omp blew up"}})
    result = repo.run(sequence=["hermes", "omp"])

    assert result["status"] in ("no_improvement", "completed"), result["status"]
    assert result["final_output"], "a usable step exists, so an answer must be published"
    text = Path(result["final_output"]).read_text(encoding="utf-8")
    assert "answer from hermes" in text
    assert "omp blew up" not in text, (
        "the failed step's report must not be promoted over the usable one"
    )
    decisions = [step["decision"] for step in result["steps"]]
    assert decisions == ["no_change", "failed"], decisions


def test_every_step_failing_publishes_nothing(tmp_path):
    """All harnesses fail -> status failed and no final/stage_output.md."""
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"exit": 7},
                                "omp": {"exit": 8}})
    result = repo.run(sequence=["hermes", "omp"])

    assert result["status"] == "failed", result
    assert result["final_output"] is None
    assert not (repo.path() / "final" / "stage_output.md").exists()
    assert [step["decision"] for step in result["steps"]] == ["failed", "failed"]


def test_a_failed_step_does_not_stop_the_chain(tmp_path):
    """step 1 fails, step 2 answers -> step 2 runs and its answer is published."""
    repo = make_repo(tmp_path, harnesses=("hermes", "omp", "prime-agent"),
                     scenarios={"hermes": {"exit": 5},
                                "omp": {"message": "answer from omp"},
                                "prime-agent": {"message": "answer from prime"}})
    result = repo.run(sequence=["hermes", "omp", "prime-agent"])

    decisions = [step["decision"] for step in result["steps"]]
    assert decisions == ["failed", "no_change", "no_change"], decisions
    assert result["spawned_harnesses"] == 3
    assert result["final_output"]
    text = Path(result["final_output"]).read_text(encoding="utf-8")
    assert "answer from prime" in text, (
        "the last usable step is the deliverable when no step changed the tree"
    )


def test_an_abort_after_accepted_work_still_names_the_promoted_step(tmp_path):
    """A refusal after step 1 committed must not resurrect `winner`."""
    repo = make_repo(tmp_path, harnesses=("hermes", "omp"),
                     scenarios={"hermes": {"append": ["DONE"]},
                                "omp": {"commit_operator": str(tmp_path / "repo")}})
    result = repo.run(sequence=["hermes", "omp"])

    assert result["status"] == "aborted", result
    assert result["code"] == "E_SEQ_OPERATOR_MOVED"
    assert result["winner"] is None
    assert result["promoted"]["step"] == 1
    assert result["promoted"]["reason"] == "chain tip"
