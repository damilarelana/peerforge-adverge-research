"""Isolation-hardened re-check: bwrap when usable, honest fallback otherwise."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from adverge.assurance import recheck

ARTIFACT = {"artifact.txt": "ok\n", "check.sh": "#!/bin/sh\nset -eu\ntest \"$(cat artifact.txt)\" = ok\n"}


@pytest.fixture()
def artifact(tmp_path):
    for name, body in ARTIFACT.items():
        path = tmp_path / name
        path.write_text(body, encoding="utf-8")
        if name.endswith(".sh"):
            path.chmod(0o755)
    return tmp_path


def _status():
    return recheck.bwrap_status()


def test_bwrap_status_is_an_honest_mapping():
    status = _status()
    assert set(status) >= {"available", "path", "version", "reason"}
    assert isinstance(status["available"], bool)


def test_fresh_copy_fallback_passes_and_says_it_is_not_isolated(artifact):
    report = recheck.isolated_recheck(
        artifact,
        ["/bin/sh", "-c", 'test "$(cat artifact.txt)" = ok'],
        use_bwrap=False,
    )
    assert report["verdict"] == "pass"
    assert report["isolation"]["used"] is False
    assert report["isolation"]["kind"] == "fresh_copy"
    assert report["changed_paths"] == []


def test_failing_checker_is_fail(artifact):
    report = recheck.isolated_recheck(
        artifact, ["/bin/sh", "-c", "exit 3"], use_bwrap=False)
    assert report["verdict"] == "fail"
    assert report["exit"] == 3


def test_mutating_checker_is_inconsistent(artifact):
    command = ["/bin/sh", "-c", "echo tampered > artifact.txt; exit 0"]
    report = recheck.isolated_recheck(artifact, command, use_bwrap=False)
    assert report["verdict"] == "inconsistent"
    assert report["changed_paths"]


def test_invalid_command_is_unavailable(artifact):
    report = recheck.isolated_recheck(artifact, [], use_bwrap=False)
    assert report["verdict"] == "unavailable"


def test_bwrap_runs_when_available_or_skips_honestly(artifact):
    status = _status()
    if not status["available"]:
        pytest.skip("bwrap unavailable: %s" % status["reason"])
    report = recheck.isolated_recheck(
        artifact, ["/bin/sh", "-c", 'test "$(cat artifact.txt)" = ok'],
        use_bwrap=True)
    assert report["verdict"] == "pass"
    assert report["isolation"]["used"] is True
    assert report["isolation"]["kind"] == "bwrap"
    assert report["isolation"]["network"] == "unshared"


def test_bwrap_checker_cannot_see_a_host_marker(artifact, tmp_path, monkeypatch):
    marker = tmp_path / "host-only-marker"
    marker.write_text("x", encoding="utf-8")
    monkeypatch.setenv("HOST_MARKER", str(marker))
    status = _status()
    if not status["available"]:
        pytest.skip("bwrap unavailable: %s" % status["reason"])
    # The sandbox's fresh HOME is empty and the host tmp path is not mounted.
    command = ["/bin/sh", "-c", 'test ! -e "$HOST_MARKER" && test -z "$(ls -A "$HOME")"']
    report = recheck.isolated_recheck(artifact, command, use_bwrap=True)
    assert report["verdict"] == "pass", report
