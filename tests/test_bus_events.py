"""CHK-139..142: event bus (PART 281 §281.13)."""

from __future__ import annotations

import json

import pytest

from adverge.bus import events


@pytest.fixture(autouse=True)
def _isolate_bus():
    subs_before = list(events._SUBSCRIBERS)
    fallback_before = events._FALLBACK_LOG
    events._SUBSCRIBERS[:] = []
    events._FALLBACK_LOG = None
    try:
        yield
    finally:
        events._SUBSCRIBERS[:] = subs_before
        events._FALLBACK_LOG = fallback_before


def test_chk139_subscriber_notified():
    received = []
    events.register_subscriber(lambda e, p: received.append((e, p)))
    events.emit_event("ev", {"k": 1})
    assert received == [("ev", {"k": 1})]


def test_chk140_faulty_subscriber_isolated():
    received = []

    def _bad(event_type, payload):
        raise RuntimeError("boom")

    events.register_subscriber(_bad)
    events.register_subscriber(lambda e, p: received.append((e, p)))
    events.emit_event("ev", {"k": 1})
    assert received == [("ev", {"k": 1})]


def test_chk141_silent_drop():
    events.emit_event("ev", {"k": 1})  # no subscribers, no fallback: must not raise


def test_chk142_fallback_log(tmp_path):
    events.set_fallback_log(tmp_path / "bus.jsonl")
    events.emit_event("ev", {"k": 1})
    lines = (tmp_path / "bus.jsonl").read_text().splitlines()
    assert len(lines) == 1 and json.loads(lines[0])["event"] == "ev"
