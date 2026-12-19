"""The pattern benchmark's deterministic parts: tasks, coverage, no provider."""
from __future__ import annotations

import importlib.util
from pathlib import Path

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


SPEC = _repo_root(1) / "development" / "code" / "scripts" / "benchmark_patterns.py"


def _module():
    spec = importlib.util.spec_from_file_location("benchmark_patterns", SPEC)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_task_carries_its_own_checkable_facts():
    module = _module()
    tasks = module.REVIEW_TASKS + module.MINUTES_TASKS
    assert len(tasks) == 6
    assert {task["kind"] for task in tasks} == {"review", "minutes_extraction"}
    for task in tasks:
        assert task["checks"], task["id"]
        assert task["baseline_prompt"].count("%s") == 1, task["id"]
        assert task["pattern"] in ("review_a_draft", "prepare_meeting_minutes")


def test_coverage_counts_only_planted_facts_that_appear():
    module = _module()
    task = module.REVIEW_TASKS[0]
    perfect = "The sample is small (12 users) and there is no control group."
    result = module.coverage(task, perfect)
    assert result["coverage"] == 1.0 and result["passed"] == 2
    partial = module.coverage(task, "This draft has a small sample.")
    assert partial["passed"] == 1 and partial["coverage"] == 0.5
    assert module.coverage(task, "")["coverage"] == 0.0


def test_the_review_inputs_are_the_drafts_the_checks_describe():
    module = _module()
    for task in module.REVIEW_TASKS:
        assert "Draft:" in task["input"]
        assert task["pattern"] == "review_a_draft"
    for task in module.MINUTES_TASKS:
        assert any(name in task["input"] for name in ("Ava", "Mia", "Lee"))
        assert task["pattern"] == "prepare_meeting_minutes"


def test_the_adversarial_tasks_are_dense_enough_to_overload_one_pass():
    module = _module()
    assert len(module.HARD_TASKS) == 3
    for task in module.HARD_TASKS:
        # The transcripts carry 11-13 checkable facts; the dense review carries
        # six planted flaws. That density is the point of the adversarial sample.
        assert len(task["checks"]) >= 6, task["id"]
    transcripts = [task for task in module.HARD_TASKS
                   if task["kind"] == "minutes_extraction"]
    assert len(transcripts) == 2
    assert all(len(task["checks"]) >= 11 for task in transcripts)
    assert all(task["pattern"] in ("review_a_draft", "prepare_meeting_minutes")
               for task in module.HARD_TASKS)
    assert {task["id"] for task in module.HARD_TASKS} == {
        "hard-minutes-launch", "hard-review-data", "hard-minutes-incident"}


def test_the_replication_sample_is_independent_and_dense():
    module = _module()
    assert len(module.HARD2_TASKS) == 3
    assert {task["id"] for task in module.HARD2_TASKS} == {
        "hardml2-minutes-support", "hardml2-minutes-legal",
        "hardml2-review-security"}
    transcripts = [task for task in module.HARD2_TASKS
                   if task["kind"] == "minutes_extraction"]
    assert len(transcripts) == 2
    assert all(len(task["checks"]) >= 11 for task in transcripts)
    assert all(len(task["checks"]) >= 6 for task in module.HARD2_TASKS)
    # A replication sample must not reuse the first sample's task ids.
    assert not ({task["id"] for task in module.HARD2_TASKS}
                & {task["id"] for task in module.HARD_TASKS})


def test_the_media_sample_has_checkable_image_and_story_tasks():
    module = _module()
    assert len(module.IMAGE_TASKS) == 3 and len(module.STORY_TASKS) == 3
    assert all(task["pattern"] == "create_an_image" for task in module.IMAGE_TASKS)
    assert all(task["pattern"] == "write_a_story" for task in module.STORY_TASKS)
    assert all(len(task["checks"]) == 6 for task in module.IMAGE_TASKS)
    assert all(len(task["required"]) == 4 for task in module.STORY_TASKS)
    # the story grade counts required elements, the word window and a title
    text = ("Title: The Map\n\n" + "lighthouse letter compass sister " + "word " * 600)
    score = module.coverage(module.STORY_TASKS[0], text)
    assert score["total"] == 6
    assert score["passed"] >= 5


def test_the_rubric_accepts_a_paraphrase_the_keyword_check_would_miss():
    module = _module()
    task = module.HARD_TASKS[1]  # hard-review-data
    # "nine requests ... too few" is the same fact as "9 requests / small
    # sample", but it contains neither keyword the strict check looks for.
    paraphrase = "The sample is nine requests, far too few to support the claim."
    strict = module.coverage(task, paraphrase)
    loose = module.rubric_coverage(task, paraphrase)
    assert strict["passed"] == 0, strict
    assert loose["total"] == 6
    assert loose["checks"][0]["hit"] is True, loose
    assert loose["passed"] >= 1


def test_the_rubric_is_defined_for_the_review_and_extraction_samples():
    module = _module()
    for task in module.REVIEW_TASKS + module.HARD_TASKS:
        assert module.RUBRIC.get(task["id"]), task["id"]
