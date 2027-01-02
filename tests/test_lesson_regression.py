"""SHR-05 / RES-09: a lesson must emit a search, and the search must be replayed.

A lesson that cannot be searched for is a story. Three behaviours carry the item,
and each one exists because the opposite looks like success:

* a prose lesson is **skipped**, never a pass — a sentence from an agent draft is not
  in the tree, so replaying it matches nothing and reports a success it did not earn;
* an uncompilable spec fails the whole replay with **no partial result** — half a
  verification is a silent claim about the half that never ran;
* a lesson whose test was deleted fails until it is **retired with a reason**, and
  retirement is a ledger row, not a deletion.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from adverge.learning import lesson_capture as L

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


sys.path.insert(0, str(_repo_root(1) / "development" / "code" / "scripts"))
import lesson_regression as G  # noqa: E402


VERIFICATION = {"pytest": 0, "coverage_line": 0.9, "coverage_branch": 0.8,
                "canary_all_failed": True, "mypy_exit": 0, "ruff_exit": 0}


def _capture(tmp_path, winner="    if retries > 3: give_up()", loser="    pass",
             task_id="t1", **kwargs):
    return L.capture_lesson(task_id, "coding", "agent-a", winner, [loser],
                            VERIFICATION,
                            ledger=tmp_path / "lessons.jsonl",
                            rejections=tmp_path / "rejections.jsonl", **kwargs)


# --- the search spec ---------------------------------------------------------

def test_a_code_shaped_lesson_gets_a_real_pattern():
    spec = L.recurrence_spec(["    if retries > 3: give_up()"])
    assert spec["scope"] == "tree"
    assert "retries" in spec["pattern"]
    assert spec["exclude"], "E1: the ledger cannot be searched by its own lesson"


def test_a_prose_lesson_is_declared_unsearchable_rather_than_faked():
    spec = L.recurrence_spec(["Write the abstract before the results section."])
    assert spec["scope"] == "none"
    assert spec["reason"] == "lesson_is_prose"
    assert spec["pattern"] == ""


def test_evidence_too_short_to_be_a_signal_has_no_spec():
    assert L.recurrence_spec(["ok", "fine"]) is None
    assert L.recurrence_spec([]) is None


def test_the_pattern_is_escaped_so_it_cannot_be_a_surprise_regex():
    spec = L.recurrence_spec(["if a.b(c) == d[0]: boom()"])
    assert "\\." in spec["pattern"] and "\\(" in spec["pattern"]


# --- capture ----------------------------------------------------------------

def test_a_captured_lesson_carries_a_search_and_a_test_slot(tmp_path):
    lesson = _capture(tmp_path)
    assert lesson["search"]["scope"] == "tree"
    assert lesson["test"] is None
    assert lesson["count"] == 1 and lesson["state"] == "active"


def test_inv_shr_10_a_lesson_without_a_search_is_rejected_with_a_reason(tmp_path):
    assert _capture(tmp_path, winner="ok", loser="fine") is None
    rows = [json.loads(line) for line in
            (tmp_path / "rejections.jsonl").read_text().splitlines()]
    assert rows[0]["code"] == "no_recurrence_spec"
    assert rows[0]["detail"]


def test_inv_shr_11_a_declared_test_node_must_exist():
    assert L._node_exists("tests/test_lesson_regression.py::test_the_pattern_is_escaped_so_it_cannot_be_a_surprise_regex")
    assert not L._node_exists("tests/test_lesson_regression.py::test_nope")
    assert not L._node_exists("tests/absent.py::test_x")
    assert not L._node_exists("no-node-id")


def test_e3_the_same_lesson_twice_is_a_no_op_that_counts(tmp_path):
    first = _capture(tmp_path)
    second = _capture(tmp_path)
    assert first["lesson_id"] == second["lesson_id"]
    rows = [json.loads(line) for line in
            (tmp_path / "lessons.jsonl").read_text().splitlines()]
    assert len(rows) == 1, "a duplicate must not append a second row"
    assert rows[0]["count"] == 2


def test_e5_a_refusal_is_part_of_the_lesson_key(tmp_path):
    clean = _capture(tmp_path / "a", task_id="t1")
    refused = _capture(tmp_path / "b", task_id="t1", refusal="insufficient_budget")
    assert clean["lesson_id"] != refused["lesson_id"]


def test_emit_writes_the_search_once(tmp_path):
    lesson = _capture(tmp_path)
    target = tmp_path / "searches.jsonl"
    assert L.emit_search(lesson, target)["scope"] == "tree"
    L.emit_search(lesson, target)
    assert len(target.read_text().splitlines()) == 1


def test_emit_refuses_a_lesson_with_no_usable_spec(tmp_path):
    assert L.emit_search({"lesson_id": "x", "search": None}, tmp_path / "s") is None
    assert L.emit_search({"lesson_id": "x", "search": {"scope": "tree",
                                                       "pattern": ""}},
                         tmp_path / "s") is None


def test_e4_retirement_is_a_row_with_a_reason_never_a_delete(tmp_path):
    lesson = _capture(tmp_path)
    ledger = tmp_path / "lessons.jsonl"
    before = ledger.read_text()
    row = L.retire(lesson["lesson_id"], "the test was deleted on purpose",
                   ledger=ledger)
    assert row["state"] == "retired"
    assert ledger.read_text().startswith(before), "the original row must survive"
    assert L.retire(lesson["lesson_id"], "   ", ledger=ledger) is None
    assert L.retire("not-a-lesson", "reason", ledger=ledger) is None


# --- the replay gate --------------------------------------------------------

def _tree(tmp_path, files: dict) -> Path:
    for name, body in files.items():
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body)
    return tmp_path


def test_inv_shr_12_a_recurrence_fails_once_per_file_with_the_lines(tmp_path):
    _tree(tmp_path, {"adverge/a.py": "x = 1\nif retries > 3: give_up()\n",
                     "adverge/b.py": "if retries > 3: give_up()\n"})
    result = G.replay(tmp_path, [{"lesson_id": "L1", "scope": "tree",
                                  "pattern": "if retries > 3"}])
    assert G.verdict(result)["status"] == "FAIL"
    files = {hit["file"]: hit for hit in result["matches"][0]["files"]}
    assert set(files) == {"adverge/a.py", "adverge/b.py"}
    assert files["adverge/a.py"]["lines"] == [2]


def test_a_clean_tree_passes(tmp_path):
    _tree(tmp_path, {"adverge/a.py": "x = 1\n"})
    result = G.replay(tmp_path, [{"lesson_id": "L1", "scope": "tree",
                                  "pattern": "never_present"}])
    assert G.verdict(result) == {"status": "PASS", "reason": ""}


def test_e1_the_ledger_is_excluded_by_path(tmp_path):
    _tree(tmp_path, {"adverge/ledger/lesson_searches.jsonl":
                     json.dumps({"pattern": "if retries > 3"}) + "\n"})
    result = G.replay(tmp_path, [{"lesson_id": "L1", "scope": "tree",
                                  "pattern": "if retries > 3",
                                  "exclude": ["adverge/ledger/"]}])
    assert result["matches"] == []


def test_e2_an_invalid_spec_fails_without_a_partial_replay(tmp_path):
    _tree(tmp_path, {"adverge/a.py": "x = 1\n"})
    result = G.replay(tmp_path, [
        {"lesson_id": "L1", "scope": "tree", "pattern": "x = 1"},
        {"lesson_id": "L2", "scope": "tree", "pattern": "([unclosed"}])
    assert G.verdict(result)["reason"] == "invalid_spec"
    assert result["invalid"][0]["lesson_id"] == "L2"


def test_a_prose_lesson_is_skipped_and_never_counted_as_a_pass(tmp_path):
    result = G.replay(tmp_path, [{"lesson_id": "L3", "scope": "none",
                                  "reason": "lesson_is_prose"}])
    assert result["skipped"][0]["reason"] == "lesson_is_prose"
    assert result["checked"] == 0
    # nothing searched is INFO, never PASS
    assert G.verdict(result) == {"status": "INFO", "reason": "nothing_searchable"}


def test_e4_a_retired_lesson_is_not_replayed(tmp_path):
    _tree(tmp_path, {"adverge/a.py": "if retries > 3: give_up()\n"})
    result = G.replay(tmp_path,
                      [{"lesson_id": "L1", "scope": "tree",
                        "pattern": "if retries > 3"}],
                      [{"lesson_id": "L1", "state": "retired",
                        "reason": "fixed upstream"}])
    assert result["matches"] == []
    assert result["retired"][0]["reason"] == "fixed upstream"


def test_a_missing_test_node_fails_the_gate(tmp_path):
    _tree(tmp_path, {"adverge/a.py": "x = 1\n"})
    result = G.replay(tmp_path, [{"lesson_id": "L1", "scope": "tree",
                                  "pattern": "never_present",
                                  "test": "tests/gone.py::test_x"}])
    assert G.verdict(result)["reason"] == "test_missing"


def test_render_names_files_and_lines(tmp_path):
    _tree(tmp_path, {"adverge/a.py": "x = 1\nif retries > 3: give_up()\n"})
    text = G.render(G.replay(tmp_path, [{"lesson_id": "L1", "scope": "tree",
                                         "pattern": "if retries > 3"}]))
    assert "RECURRED L1 in adverge/a.py" in text
    assert "line(s): 2" in text


def test_the_cli_refuses_evidence_that_is_still_in_the_tree(tmp_path):
    """The evidence is the line that was removed, not the guard that names it."""
    root = tmp_path / "tree"
    (root / "tests").mkdir(parents=True)
    evidence = "    if " + "zz_live_probe" + "_token > 3: give_up()"
    (root / "tests" / "sample.py").write_text(evidence + "\n", encoding="utf-8")
    proc = subprocess.run(
        [sys.executable,
         str(_repo_root(1) / "development" / "code" / "scripts" / "lesson_regression.py"),
         "--add", "--evidence", evidence, "--root", str(root)],
        capture_output=True, text=True)
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "evidence_present" in proc.stderr
    assert not (root / "development" / "code" / "adverge" / "ledger" / "lessons.jsonl").exists()


def test_the_cli_exits_one_on_a_recurrence_and_zero_on_a_clean_tree(tmp_path):
    _tree(tmp_path, {"adverge/a.py": "if retries > 3: give_up()\n"})
    searches = tmp_path / "adverge/ledger/lesson_searches.jsonl"
    searches.parent.mkdir(parents=True, exist_ok=True)
    searches.write_text(json.dumps({"lesson_id": "L1", "scope": "tree",
                                    "pattern": "if retries > 3"}) + "\n")
    script = str(Path(G.__file__))
    bad = subprocess.run([sys.executable, script, "--root", str(tmp_path)],
                         capture_output=True, text=True)
    assert bad.returncode == 1 and "FAIL" in bad.stdout
    searches.write_text(json.dumps({"lesson_id": "L1", "scope": "tree",
                                    "pattern": "never_present"}) + "\n")
    good = subprocess.run([sys.executable, script, "--root", str(tmp_path)],
                          capture_output=True, text=True)
    assert good.returncode == 0 and "PASS" in good.stdout
