"""RES-03: a refusal is a decision with a code, and a decision can be reviewed.

The failure this closes: a pipeline that refuses is indistinguishable from a
pipeline that is broken, and nobody can say how often a refusal was wrong. The
TheoPhysEval finding is the same shape — agents "incorrectly rejected as being
impossible to solve" problems they could solve.

The four properties pinned here are the ones that make the rate mean anything:
the code decides the kind (a caller cannot self-certify), an input refusal cannot
be overturned, a rate with no review is null, and a post-terminal refusal is not
evidence about the run's ability.
"""
from __future__ import annotations

import json

import pytest

from adverge.retrieval import refusals as R


def _task(tmp_path, name="task-1"):
    path = tmp_path / name
    path.mkdir(parents=True)
    return path


def test_the_code_decides_the_kind_and_a_caller_cannot_choose(tmp_path):
    """There is no `kind=` argument: the code is the whole input."""
    task = _task(tmp_path)
    row = R.record(task, "no_results", stage="literature_review")
    assert row["kind"] == "content"
    assert row["overturnable"] is True
    import inspect
    signature = inspect.signature(R.record)
    assert "kind" not in signature.parameters
    assert "overturnable" not in signature.parameters


def test_an_unknown_code_is_refused(tmp_path):
    with pytest.raises(R.RefusalError) as exc:
        R.record(_task(tmp_path), "maybe_later")
    assert "unknown refusal code" in str(exc.value)


def test_the_closed_enum_covers_the_kinds_the_loop_writes():
    assert R.CODES["empty_task"] == "input"
    assert R.CODES["source_types_empty"] == "input"
    assert R.CODES["no_results"] == "content"
    assert R.CODES["no_full_text"] == "content"
    assert R.CODES["auto_kill"] == "operational"
    assert R.CODES["internal_error"] == "operational"
    # only content refusals are overturnable
    assert [code for code in R.CODES if R.overturnable(code)] == [
        "no_results", "no_full_text"]


def test_an_input_refusal_cannot_be_overturned(tmp_path):
    task = _task(tmp_path)
    row = R.record(task, "empty_question", stage="prompt")
    assert row["overturnable"] is False
    with pytest.raises(R.RefusalError) as exc:
        R.adjudicate(task, row["refusal_id"], "wrong", "would_have_answered", "op")
    assert "cannot be overturned" in str(exc.value)


def test_a_content_refusal_can_be_reviewed_and_the_rate_follows(tmp_path):
    task = _task(tmp_path)
    row = R.record(task, "no_results", stage="literature_review")
    R.adjudicate(task, row["refusal_id"], "wrong", "would_have_answered", "operator")
    report = R.audit([task])
    assert report["reviewed"] == 1 and report["wrong"] == 1
    assert report["false_refusal_rate"] == 1.0


def test_a_rate_with_no_review_is_null_and_unreviewed_is_counted(tmp_path):
    task = _task(tmp_path)
    R.record(task, "no_results", stage="literature_review")
    R.record(task, "no_full_text", stage="round_2")
    report = R.audit([task])
    assert report["unreviewed"] == 2
    assert report["reviewed"] == 0
    assert report["false_refusal_rate"] is None
    assert report["false_refusal_rate"] != 0.0


def test_two_refusals_in_one_task_both_count_and_each_is_reviewed_once(tmp_path):
    task = _task(tmp_path)
    first = R.record(task, "no_results", stage="literature_review")
    second = R.record(task, "no_results", stage="round_3")
    assert first["refusal_id"] != second["refusal_id"]
    R.adjudicate(task, first["refusal_id"], "correct", "recovered_by_later_run", "op")
    R.adjudicate(task, second["refusal_id"], "wrong", "would_have_answered", "op")
    report = R.audit([task])
    assert report["refusals"] == 2
    assert report["reviewed"] == 2 and report["wrong"] == 1
    assert report["false_refusal_rate"] == 0.5


def test_a_post_terminal_refusal_is_excluded_from_the_rate(tmp_path):
    task = _task(tmp_path)
    (task / "report.json").write_text(json.dumps({"findings": []}))
    row = R.record(task, "no_results", stage="report")
    R.adjudicate(task, row["refusal_id"], "wrong", "would_have_answered", "op")
    report = R.audit([task])
    assert report["post_terminal"] == 1
    assert report["reviewed"] == 0
    assert report["false_refusal_rate"] is None


def test_a_foreign_id_is_counted_not_a_crash(tmp_path):
    real = _task(tmp_path)
    R.record(real, "no_results")
    report = R.audit([real, tmp_path / "does-not-exist"])
    assert report["foreign_ids"] == 1
    assert report["refusals"] == 1


def test_a_review_of_an_unknown_refusal_is_refused(tmp_path):
    task = _task(tmp_path)
    R.record(task, "no_results")
    with pytest.raises(R.RefusalError) as exc:
        R.adjudicate(task, "nope", "wrong", "would_have_answered", "op")
    assert "no refusal" in str(exc.value)


def test_a_review_must_name_a_checker_and_a_known_basis(tmp_path):
    task = _task(tmp_path)
    row = R.record(task, "no_results")
    with pytest.raises(R.RefusalError):
        R.adjudicate(task, row["refusal_id"], "wrong", "would_have_answered", "")
    with pytest.raises(R.RefusalError):
        R.adjudicate(task, row["refusal_id"], "wrong", "vibes", "op")
    with pytest.raises(R.RefusalError):
        R.adjudicate(task, row["refusal_id"], "maybe", "would_have_answered", "op")


def test_the_register_is_append_only(tmp_path):
    task = _task(tmp_path)
    R.record(task, "no_results")
    R.record(task, "no_full_text")
    rows = R.read(task)
    assert len(rows) == 2
    assert [row["code"] for row in rows] == ["no_results", "no_full_text"]
    assert all(row["schema"] == R.SCHEMA for row in rows)


def test_a_malformed_line_is_reported_not_skipped(tmp_path):
    task = _task(tmp_path)
    (task / R.REFUSALS).write_text("{not json\n")
    with pytest.raises(R.RefusalError) as exc:
        R.read(task)
    assert "is not JSON" in str(exc.value)


def test_the_cli_audits_and_reviews(tmp_path):
    import subprocess
    import sys

    root = tmp_path / "tasks"
    task = root / "t1"
    task.mkdir(parents=True)
    row = R.record(task, "no_results", stage="literature_review")
def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


    project = _repo_root(1)
    audit = subprocess.run([sys.executable, str(project / "development" / "code" / "scripts" / "refusal_audit.py"),
                            "--root", str(root), "--json"],
                           capture_output=True, text=True, timeout=120)
    assert audit.returncode == 0, audit.stderr[-400:]
    assert json.loads(audit.stdout)["false_refusal_rate"] is None

    review = subprocess.run([sys.executable, str(project / "development" / "code" / "scripts" / "refusal_audit.py"),
                             "--root", str(root), "--review", "t1",
                             row["refusal_id"], "--verdict", "wrong",
                             "--basis", "would_have_answered", "--checker", "op",
                             "--json"],
                            capture_output=True, text=True, timeout=120)
    assert review.returncode == 0, review.stderr[-400:]
    again = subprocess.run([sys.executable, str(project / "development" / "code" / "scripts" / "refusal_audit.py"),
                            "--root", str(root), "--json"],
                           capture_output=True, text=True, timeout=120)
    assert json.loads(again.stdout)["false_refusal_rate"] == 1.0
