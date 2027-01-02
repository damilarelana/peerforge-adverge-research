"""Tests for :mod:`adverge.assurance.second_checker`."""

from __future__ import annotations

import sys

from adverge.assurance import second_checker

PASS = [sys.executable, "-c", "print('ACCEPT')"]
FAIL = [sys.executable, "-c", "print('REJECT'); raise SystemExit(1)"]


def test_agreeing_checkers(artifact):
    root = artifact({"Main.lean": "theorem t : True := by trivial\n"})
    report = second_checker.compare(root, PASS, PASS)
    assert report["agree"] is True
    assert report["verdict"] == "agreed_pass"
    assert report["unavailable"] == []
    assert report["primary"]["exit"] == 0
    assert report["secondary"]["exit"] == 0
    assert report["artifact_sha256"]


def test_agreeing_failures_are_agreement_not_pass(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    report = second_checker.compare(root, FAIL, FAIL)
    assert report["agree"] is True
    assert report["verdict"] == "agreed_fail"


def test_disagreeing_checkers(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    report = second_checker.compare(root, PASS, FAIL)
    assert report["agree"] is False
    assert report["verdict"] == "disagreement"
    assert report["primary"]["verdict"] == "pass"
    assert report["secondary"]["verdict"] == "fail"


def test_missing_secondary_is_unavailable_never_agree(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    report = second_checker.compare(root, PASS, None)
    assert report["agree"] is False
    assert report["verdict"] == "unavailable"
    assert "secondary" in report["unavailable"]
    assert report["secondary"]["verdict"] == "unavailable"


def test_missing_binary_is_unavailable(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    report = second_checker.compare(root, PASS, ["definitely-not-a-real-checker-xyz"])
    assert report["agree"] is False
    assert "secondary" in report["unavailable"]
    assert report["secondary"]["available"] is False


def test_missing_primary_is_unavailable(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    report = second_checker.compare(root, ["nope-not-a-checker"], PASS)
    assert report["agree"] is False
    assert "primary" in report["unavailable"]


def test_timeout_is_unavailable(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    report = second_checker.compare(
        root, PASS, [sys.executable, "-c", "import time; time.sleep(5)"], timeout=0.2)
    assert report["agree"] is False
    assert "secondary" in report["unavailable"]
    assert report["secondary"]["timed_out"] is True


def test_mutating_secondary_is_unavailable(artifact):
    script = ("import pathlib\n"
              "p = pathlib.Path('Main.lean')\n"
              "p.write_text('theorem fake : True := by trivial\\n')\n"
              "print('ACCEPT')\n")
    root = artifact({"Main.lean": "def a := 1\n"})
    report = second_checker.compare(root, PASS, [sys.executable, "-c", script])
    assert report["agree"] is False
    assert "secondary" in report["unavailable"]
    assert report["secondary"]["verdict"] == "mutated"
    assert report["secondary"]["changed_paths"]


def test_missing_artifact_is_unavailable(tmp_path):
    report = second_checker.compare(tmp_path / "absent", PASS, PASS)
    assert report["agree"] is False
    assert report["verdict"] == "unavailable"
    assert report["unavailable"] == ["primary", "secondary"]


def test_invalid_primary_command_is_unavailable(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    report = second_checker.compare(root, [], PASS)
    assert report["agree"] is False
    assert report["any_unavailable"] is True
    assert "primary" in report["unavailable"]


def test_report_records_hashes_and_durations(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    report = second_checker.compare(root, PASS, PASS)
    for receipt in (report["primary"], report["secondary"]):
        assert receipt["artifact_sha256_before"] == receipt["artifact_sha256_after"]
        assert receipt["duration_s"] >= 0
        assert receipt["command"]
