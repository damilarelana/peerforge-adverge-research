"""The local-llm arbiter contract (the three briefs in ~/.local/share/local-llm).

Two tuned engines share one 8 GiB card: Magnitude on 10100 and Strata on 8080.
Only the arbiter may change state (`use`, `ensure`); a harness never starts a
model directly. These tests pin the rules the caller implements.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from scripts import local_engine


@pytest.fixture(autouse=True)
def _clear_cache():
    local_engine._ready_until.clear()
    yield
    local_engine._ready_until.clear()


def _fake_arbiter(tmp_path: Path, body: str) -> Path:
    script = tmp_path / "arbiter"
    script.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    script.chmod(0o755)
    return script


def test_engine_for_url_recognises_only_the_two_local_engines():
    assert local_engine.engine_for_url("http://127.0.0.1:10100/inference/v1") == "magnitude"
    assert local_engine.engine_for_url("http://localhost:10100/inference/v1") == "magnitude"
    assert local_engine.engine_for_url("http://127.0.0.1:8080/v1") == "strata"
    assert local_engine.engine_for_url("http://[::1]:8080/v1") == "strata"
    assert local_engine.engine_for_url("http://127.0.0.1:11434/v1") == ""
    assert local_engine.engine_for_url("http://127.0.0.1:8081/v1") == ""
    assert local_engine.engine_for_url("https://api.deepseek.com/v1") == ""


def test_ensure_claims_the_other_engine_then_caches(tmp_path, monkeypatch):
    log = tmp_path / "calls.log"
    arbiter = _fake_arbiter(tmp_path, (
        'echo "$@" >> "%s"\n'
        'if [ "$1" = "use" ]; then echo "$2" > "%s/engine"; fi\n'
        'if [ "$1" = "ensure" ]; then exit 0; fi\n'
    ) % (log, tmp_path))
    monkeypatch.setattr(local_engine, "arbiter", lambda: arbiter)
    (tmp_path / "engine").write_text("magnitude", encoding="utf-8")

    local_engine.ensure_ready("strata")
    local_engine.ensure_ready("strata")  # cached: no second arbiter call
    lines = log.read_text(encoding="utf-8").splitlines()
    assert lines == ["use strata", "ensure"]
    assert local_engine.current_engine() == "strata"


def test_when_the_engine_is_already_on_record_only_ensure_runs(tmp_path, monkeypatch):
    log = tmp_path / "calls.log"
    arbiter = _fake_arbiter(tmp_path, 'echo "$@" >> "%s"\nexit 0\n' % log)
    monkeypatch.setattr(local_engine, "arbiter", lambda: arbiter)
    (tmp_path / "engine").write_text("magnitude", encoding="utf-8")
    local_engine.ensure_ready("magnitude")
    assert log.read_text(encoding="utf-8").splitlines() == ["ensure"]


def test_lock_held_exit_2_waits_and_retries(tmp_path, monkeypatch):
    counter = tmp_path / "count"
    counter.write_text("0", encoding="utf-8")
    log = tmp_path / "calls.log"
    arbiter = _fake_arbiter(tmp_path, (
        'echo "$@" >> "%s"\n'
        'n=$(cat "%s")\n'
        'n=$((n+1)); echo "$n" > "%s"\n'
        'if [ "$n" -eq 1 ]; then exit 2; fi\n'
        'exit 0\n'
    ) % (log, counter, counter))
    monkeypatch.setattr(local_engine, "arbiter", lambda: arbiter)
    monkeypatch.setenv("PEERFORGE_LOCAL_LLM_RETRY_S", "0")
    (tmp_path / "engine").write_text("strata", encoding="utf-8")
    local_engine.ensure_ready("strata", retries=2)
    assert log.read_text(encoding="utf-8").splitlines() == ["ensure", "ensure"]


def test_failure_names_the_engine_and_the_brief(tmp_path, monkeypatch):
    arbiter = _fake_arbiter(tmp_path, "echo 'not ready' >&2\nexit 1\n")
    monkeypatch.setattr(local_engine, "arbiter", lambda: arbiter)
    (tmp_path / "engine").write_text("magnitude", encoding="utf-8")
    with pytest.raises(local_engine.LocalEngineError) as caught:
        local_engine.ensure_ready("magnitude")
    text = str(caught.value)
    assert "magnitude" in text and "HARNESS-MAGNITUDE.md" in text


def test_recovery_matches_the_briefs(monkeypatch):
    called = []
    monkeypatch.setattr(local_engine, "ensure_ready",
                        lambda engine, force=False: called.append((engine, force)))
    monkeypatch.setenv("PEERFORGE_LOCAL_LLM_RECOVERY_S", "0")
    assert local_engine.recovery_delay("magnitude", 422, '{"error":"model_does_not_fit"}') is not None
    assert local_engine.recovery_delay("strata", 503, "") is not None
    assert local_engine.recovery_delay("strata", 0, "") is not None
    assert local_engine.recovery_delay("strata", 400, "") is None
    assert called == [("magnitude", True), ("strata", True), ("strata", True)]
