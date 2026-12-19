"""CHK-127..130: pipeline invoker (PART 281 §281.13)."""

from __future__ import annotations

import pytest

import adverge.pipeline.invoker as invoker
from adverge.pipeline.invoker import get_invoker, has_invoker, set_invoker


@pytest.fixture(autouse=True)
def _isolate_invoker():
    saved = invoker._INVOKER
    invoker._INVOKER = None
    try:
        yield
    finally:
        invoker._INVOKER = saved


def test_chk127_unregistered_raises():
    with pytest.raises(RuntimeError):
        get_invoker()


def test_chk128_register_roundtrip():
    class _Fake:
        def run(self, task_id, task_description, session_config=None):
            return {"task_id": task_id, "status": "ok"}
    set_invoker(_Fake())
    assert get_invoker().run("t", "d") == {"task_id": "t", "status": "ok"}
    assert has_invoker() is True


def test_chk129_entry_import_registers():
    import importlib
    import adverge.pipeline.entry as entry_mod
    importlib.reload(entry_mod)  # re-execute: import-time registration is the assertion
    assert has_invoker() is True


def test_chk130_invalid_mode_errors():
    from adverge.pipeline.entry import _dispatch
    out = _dispatch("no_such_mode", "t", "d", {}, {}, None, None)
    assert out["status"] == "error"
    assert "invalid mode" in out["error"] or out.get("code") == "UNKNOWN_MODE"
