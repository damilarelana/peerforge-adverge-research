"""Final-output diagrams: chosen from data, labelled inside the SVG."""
from __future__ import annotations

import json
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


ROOT = _repo_root(1)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.retrieval import diagrams


def _report():
    return {
        "task_id": "task-1",
        "phase": "completed",
        "question": "Who is Saitama?",
        "sources": [
            {"number": 1, "retrieved_by": "wikipedia", "title": "Saitama (One-Punch Man)"},
            {"number": 2, "retrieved_by": "openalex", "title": "A paper"},
        ],
        "claim_source_map": [
            {"claim_id": "c0001", "source_number": 1, "text": "Saitama is the protagonist."},
            {"claim_id": "c0002", "source_number": 2, "text": "A paper is a paper."},
        ],
    }


def _state():
    return {"task_id": "task-1", "sub_questions": [{"rounds": [
        {"round": 1, "status": "complete", "records": [{"id": "a"}]},
        {"round": 2, "status": "complete", "records": [{"id": "b"}]},
    ]}]}


def _pipeline():
    return {"phase": "completed", "elapsed_seconds": 12,
            "stages": [{"id": "prompt", "label": "Prompt", "status": "complete"},
                       {"id": "report", "label": "Report", "status": "complete"}]}


def test_selection_uses_the_data_and_has_a_stable_order():
    rows = diagrams.select(_report(), _state(), _pipeline())
    assert [row["type"] for row in rows] == ["pipeline", "timeline", "bar", "graph"]
    assert diagrams.select(_report(), _state(), _pipeline(), cap=2)[0]["type"] == "pipeline"


def test_every_svg_carries_its_title_subtitle_and_source_footnote():
    for row in diagrams.select(_report(), _state(), _pipeline()):
        svg = row["svg"]
        assert row["title"] in svg
        assert "<title" in svg and "<desc" in svg
        assert "Run task-1" in svg
        # No external image/font/script requests in a saved figure.
        assert "http://" not in svg.replace("http://www.w3.org/2000/svg", "")
        assert "https://" not in svg
        assert "font-size=\"9\"" in svg or "font-size=\"10\"" in svg


def test_labels_are_embedded_and_captions_are_not_required():
    rows = diagrams.select(_report(), _state(), _pipeline())
    pipeline = next(row for row in rows if row["type"] == "pipeline")
    assert "Research pipeline" in pipeline["svg"]
    assert "stages colour-coded" in pipeline["svg"]
    assert any("Prompt" in label for label in pipeline["labels"])


def test_markdown_figures_are_self_contained_svg():
    rows = diagrams.select(_report(), _state(), _pipeline())
    text = diagrams.markdown_figures(rows)
    assert text.count("### Figure:") == len(rows)
    assert text.count("<svg") == len(rows)
