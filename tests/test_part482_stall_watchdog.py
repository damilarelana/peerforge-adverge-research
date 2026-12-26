"""The liveness bound beside the wall-clock deadline (PART 482 follow-up)."""
from __future__ import annotations

import time

from adverge.subsystems.process_guard import spawn_with_process_guard


def test_a_silent_child_is_killed_by_the_stall_bound(monkeypatch):
    monkeypatch.setenv("PEERFORGE_STALL_TIMEOUT_S", "1")
    started = time.monotonic()
    result = spawn_with_process_guard(["/bin/sh", "-c", "sleep 5"], timeout=30)
    elapsed = time.monotonic() - started
    assert result.stalled is True
    assert result.timed_out is False
    assert result.returncode == 124
    assert elapsed < 3.5, elapsed


def test_a_talkative_child_is_not_stalled(monkeypatch):
    monkeypatch.setenv("PEERFORGE_STALL_TIMEOUT_S", "1")
    result = spawn_with_process_guard(
        ["/usr/bin/python3", "-u", "-c",
         "import time\nfor i in range(3):\n print(i, flush=True); time.sleep(0.4)"],
        timeout=10)
    assert result.stalled is False
    assert result.returncode == 0
