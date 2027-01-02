"""Tests for :mod:`adverge.assurance.recheck` (independent re-check)."""

from __future__ import annotations

import sys

from adverge.assurance import recheck

OK = [sys.executable, "-c", "print('VERIFIED')"]
FAIL = [sys.executable, "-c", "print('REJECTED'); raise SystemExit(1)"]


def test_consistent_pass(artifact):
    root = artifact({"Main.lean": "theorem t : True := by trivial\n"})
    report = recheck.recheck(root, OK)
    assert report["consistent"] is True
    assert report["verdict"] == "pass"
    assert report["changes"] == []
    assert len(report["runs"]) == 2
    assert [run["exit"] for run in report["runs"]] == [0, 0]
    assert all(run["cwd_kind"] == "fresh_copy" for run in report["runs"])
    assert report["artifact_sha256"]


def test_identical_failure_is_consistent_but_not_pass(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    report = recheck.recheck(root, FAIL)
    assert report["consistent"] is True
    assert report["verdict"] == "fail"


def test_divergent_checker_is_inconsistent(artifact, tmp_path):
    counter = tmp_path / "counter.txt"
    script = (
        "import pathlib, sys\n"
        "p = pathlib.Path(%r)\n"
        "seen = p.exists()\n"
        "p.write_text('x')\n"
        "print('first' if not seen else 'second')\n"
        "sys.exit(0 if not seen else 1)\n" % str(counter))
    root = artifact({"Main.lean": "def a := 1\n"})
    report = recheck.recheck(root, [sys.executable, "-c", script])
    assert report["consistent"] is False
    assert report["verdict"] == "inconsistent"
    assert any(change["change"] == "exit-mismatch" for change in report["changes"])
    assert any(change["change"] == "stdout-mismatch" for change in report["changes"])


def test_checker_that_mutates_its_copy_fails(artifact):
    script = (
        "import pathlib\n"
        "p = pathlib.Path('Main.lean')\n"
        "p.write_text(p.read_text() + '-- silently patched\\n')\n"
        "print('VERIFIED')\n")
    root = artifact({"Main.lean": "theorem t : True := by sorry\n"})
    report = recheck.recheck(root, [sys.executable, "-c", script])
    assert report["consistent"] is False
    assert report["verdict"] == "inconsistent"
    assert any(change["change"] == "modified" for change in report["changes"])
    # The second run must still start from the ORIGINAL artifact bytes.
    assert all(run["artifact_sha256_before"] == report["artifact_sha256"]
               for run in report["runs"])
    # The mutation happened only inside a discarded copy.
    assert (root / "Main.lean").read_text().endswith("sorry\n")


def test_timeout_is_unavailable(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    report = recheck.recheck(root, [sys.executable, "-c", "import time; time.sleep(5)"],
                             timeout=0.2)
    assert report["consistent"] is False
    assert report["verdict"] == "unavailable"
    assert all(run["timed_out"] for run in report["runs"])


def test_missing_artifact_is_unavailable(tmp_path):
    report = recheck.recheck(tmp_path / "absent", OK)
    assert report["consistent"] is False
    assert report["verdict"] == "unavailable"
    assert report["error"]


def test_empty_command_is_unavailable(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    report = recheck.recheck(root, [])
    assert report["verdict"] == "unavailable"
    assert "invalid verify command" in report["error"]


def test_clean_environment_does_not_inherit_secrets(artifact, monkeypatch):
    monkeypatch.setenv("ASSURANCE_TEST_SECRET", "leak-me")
    script = ("import os; print('secret=' + repr(os.environ.get('ASSURANCE_TEST_SECRET'))"
              " + ' pythonpath=' + repr(os.environ.get('PYTHONPATH')))")
    root = artifact({"Main.lean": "def a := 1\n"})
    report = recheck.recheck(root, [sys.executable, "-c", script])
    assert report["verdict"] == "pass"
    assert "leak-me" not in report["runs"][0]["stdout_tail"]
    assert "pythonpath=None" in report["runs"][0]["stdout_tail"]


def test_fresh_tree_false_runs_in_artifact_dir(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    report = recheck.recheck(root, OK, fresh_tree=False)
    assert report["verdict"] == "pass"
    assert all(run["cwd_kind"] == "artifact_dir" for run in report["runs"])


def test_no_temporary_directories_are_left_behind(artifact):
    import os
    import tempfile
    before = set(os.listdir(tempfile.gettempdir()))
    root = artifact({"Main.lean": "def a := 1\n"})
    recheck.recheck(root, OK)
    after = set(os.listdir(tempfile.gettempdir()))
    leftovers = {name for name in after - before if name.startswith("adverge-recheck-")}
    assert leftovers == set()


def test_missing_executable_is_unavailable(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    report = recheck.recheck(root, ["definitely-not-a-real-checker-xyz"])
    assert report["verdict"] == "unavailable"
    assert all(run["spawn_error"] for run in report["runs"])


def test_whitespace_command_is_unavailable(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    report = recheck.recheck(root, "   ")
    assert report["verdict"] == "unavailable"


def test_fresh_tree_false_mutation_of_original_is_caught(artifact):
    script = ("import pathlib\n"
              "p = pathlib.Path('Main.lean')\n"
              "p.write_text('mutation\\n')\n"
              "print('VERIFIED')\n")
    root = artifact({"Main.lean": "def a := 1\n"})
    report = recheck.recheck(root, [sys.executable, "-c", script], fresh_tree=False)
    assert report["verdict"] == "inconsistent"
    assert (root / "Main.lean").read_text() == "mutation\n"


def test_report_has_changed_paths_alias(artifact):
    script = ("import pathlib\n"
              "pathlib.Path('Main.lean').write_text('x\\n')\n"
              "print('VERIFIED')\n")
    root = artifact({"Main.lean": "def a := 1\n"})
    report = recheck.recheck(root, [sys.executable, "-c", script])
    assert "Main.lean" in report["changed_paths"]
