"""Part 372 — a measured refusal, pinned so it is not undone by a good intention.

The coding console's GTK shell blanks its webview on a window state change when
accelerated compositing is unavailable. This repository's Tauri window drives the
same engine and does NOT: an unpatched binary survived the identical maximise
sequence. Adding the compositing override here would cost every GPU-capable
machine its acceleration to prevent a failure that was measured not to happen.

These tests exist so the next reader meets the measurement, not the intuition.
"""
from pathlib import Path

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
MAIN_RS = ROOT / "development" / "code" / "native-gui" / "window" / "src" / "main.rs"
SPEC = ROOT / "design" / "specs" / "adverge_research_creation_plan_v9.10-spec.md"


def test_the_window_ships_no_compositing_override():
    source = MAIN_RS.read_text(encoding="utf-8")
    assert "WEBKIT_DISABLE_COMPOSITING_MODE" not in source


def test_the_spec_records_both_binaries_of_the_ab():
    text = SPEC.read_text(encoding="utf-8")
    part = text[text.index("## PART 372"):]
    assert "9.10.5" in part, "the unpatched binary is named"
    assert "painted in full" in part, "the outcome of the unpatched run is stated"
    assert "does not occur" in part or "do not occur" in part


def test_the_spec_keeps_the_guard_in_the_repository_that_reproduced_it():
    part = SPEC.read_text(encoding="utf-8").split("## PART 372", 1)[1]
    assert "peerforge_native.py" in part
    assert "coding repository" in part or "coding's GTK shell" in part
