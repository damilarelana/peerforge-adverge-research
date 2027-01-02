"""CHK-131..136: orchestrator/doctor/sse shims (PART 281 §281.13)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


def test_chk131_run_pipeline_forwards(monkeypatch):
    import adverge.orchestrator as orch
    import adverge.pipeline.entry as entry
    calls = []
    monkeypatch.setattr(entry, "run_pipeline",
                        lambda tid, desc, cfg=None: calls.append((tid, desc, cfg)) or {"status": "ok"})
    assert orch.run_pipeline("t", "d") == {"status": "ok"}
    assert calls == [("t", "d", None)]


def test_chk132_loader_shim_is_canonical():
    from adverge.config.loader import load_global_config
    import adverge.orchestrator as orch
    assert orch.load_global_config is load_global_config


def test_chk133_emit_shim_is_canonical():
    from adverge.bus.events import emit_event
    import adverge.orchestrator as orch
    assert orch.emit_event is emit_event


def test_chk134_registry_shim_is_canonical():
    from adverge.invariants.registry import register_check
    import adverge.doctor as doctor
    assert doctor.register_check is register_check


def test_chk135_sse_shim_forwards():
    from adverge.bus import events
    from adverge.gui import sse_bus
    assert sse_bus.publish is events.publish and sse_bus.emit_event is events.emit_event
    received = []
    before = len(events._SUBSCRIBERS)
    events._SUBSCRIBERS.append(lambda e, p: received.append((e, p)))
    try:
        sse_bus.publish("probe_event", {"k": 1})
    finally:
        del events._SUBSCRIBERS[before:]
    assert ("probe_event", {"k": 1}) in received


def test_chk136_old_import_path_works():
    proc = subprocess.run(
        [sys.executable, "-c",
         "from adverge.orchestrator import run_pipeline, load_global_config, emit_event, register_check;"
         "print(callable(run_pipeline))"],
        capture_output=True, text=True, cwd=str(_repo_root(1)))
    assert proc.returncode == 0 and proc.stdout.strip() == "True", proc.stderr
