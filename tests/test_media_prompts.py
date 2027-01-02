"""B5: deterministic media prompt forge/critique/revise."""
from __future__ import annotations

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

from adverge import media_prompts


def test_a_prompt_spec_is_deterministic_and_has_negative_and_safety():
    a = media_prompts.build("animation", "penguin riding a bicycle",
                            motion=["wheels rotate"], labels=["Penguin"])
    b = media_prompts.build("animation", "penguin riding a bicycle",
                            motion=["wheels rotate"], labels=["Penguin"])
    assert a["kind"] == "animation"
    assert media_prompts.validate(a)["ok"] is True
    assert media_prompts.snapshot(a) == media_prompts.snapshot(b)
    assert "no fabricated citations" in a["negative"]
    assert any("consent" in x for x in a["safety"])


def test_animation_without_motion_is_refused():
    spec = {"kind": "animation", "subject": "x", "output": {}, "negative": ["x"],
            "safety": ["consent"], "motion": []}
    assert media_prompts.validate(spec)["ok"] is False


def test_critique_then_revise_fixes_missing_citation_labels_safety():
    spec = {"kind": "image", "subject": "a graph", "output": {"formats": ["png"]},
            "negative": ["no text"], "safety": []}
    review = media_prompts.critique(spec)
    assert review["ok"] is False
    revised = media_prompts.revise(spec, review["issues"])
    assert media_prompts.critique(revised)["ok"] is True
    assert media_prompts.snapshot(revised) == media_prompts.snapshot(revised)
    assert "Avoid:" in media_prompts.prompt_text(revised)


def test_ac_review_is_deterministic_advisory_and_records_both_snapshots():
    spec = {"kind": "image", "subject": "a graph", "output": {"formats": ["png"]},
            "negative": ["no text"], "safety": []}
    review = media_prompts.ac_review(spec)
    assert review["advisory"] is True
    assert review["authoritative"] is False
    assert review["model"] == ""
    assert review["issues"]
    assert review["clean"] is True
    assert review["before_sha256"] != review["after_sha256"]
    assert review["after_sha256"] == media_prompts.snapshot(review["revised"])
    assert "no fabricated citations" in review["revised"]["negative"]
