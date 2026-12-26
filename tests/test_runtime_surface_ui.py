"""The research console draws the quiet runtime chip (PART 490 §490.7)."""
from pathlib import Path


def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


CHIP = _repo_root(1) / "development" / "code" / "gui" / "frontend" / "runtime-chip.js"
INDEX = _repo_root(1) / "development" / "code" / "gui" / "frontend" / "index.html"


def test_the_console_loads_a_runtime_chip_from_the_status_route():
    source = CHIP.read_text(encoding="utf-8")
    assert "/api/v3/runtime/status" in source
    assert "status_line" in source
    assert "unit.label" in source
    page = INDEX.read_text(encoding="utf-8")
    assert "runtime-chip.js" in page
    assert 'id="pf-run-runtime"' in page


# ── the native window's runtime cell ─────────────────────────────────────

def _native():
    import importlib.util
    root = _repo_root(1)
    spec = importlib.util.spec_from_file_location(
        "native_shell", root / "development" / "code" / "native-gui" / "native_shell.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_native_vitals_row_carries_a_runtime_cell(tmp_path):
    native = _native()
    directory = tmp_path / "tasks" / "run-1" / "runtime"
    directory.mkdir(parents=True)
    (directory / "events.jsonl").write_text(
        '{"event": "unit_created", "id": "job-1", "kind": "job", '
        '"owner": "run-1", "label": "item 001", "state": "queued"}\n'
        '{"event": "unit_started", "id": "job-1", "kind": "job", '
        '"owner": "run-1", "label": "item 001", "state": "running"}\n',
        encoding="utf-8")
    facts = native.vitals_facts(tmp_path, "research")
    runtime = [fact for fact in facts if fact[0] == "runtime"]
    assert len(runtime) == 1
    label, value, tone = runtime[0]
    assert value == "1 background job"
    assert tone == "ok"


def test_the_native_runtime_line_is_idle_without_a_run(tmp_path):
    native = _native()
    assert native.runtime_status_line(tmp_path) == ("idle", 0)
