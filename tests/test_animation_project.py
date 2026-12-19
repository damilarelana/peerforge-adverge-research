"""G6: animation project/version persistence and reopen."""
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

from adverge import animation, animation_project
from tests.test_animation_svg import SCENE


def test_a_project_saves_versions_and_reopens_after_session(tmp_path):
    project = animation_project.create("p1", SCENE)
    svg = animation.render_svg(SCENE, animated=True)
    animation_project.add_version(project, svg)
    path = tmp_path / "project.json"
    animation_project.save(project, path)
    loaded = animation_project.load(path)
    assert loaded.project_id == "p1"
    assert loaded.versions[0].sha256
    assert animation_project.reopen(path)["latest_source"].startswith("<svg")
    # identical source is idempotent
    animation_project.add_version(project, svg)
    assert len(project.versions) == 1


def test_invalid_scene_is_refused_on_create_and_load(tmp_path):
    bad = dict(SCENE)
    bad["subjects"] = []
    try:
        animation_project.create("p2", bad)
        assert False, "expected ValueError"
    except ValueError:
        pass
    path = tmp_path / "project.json"
    project = animation_project.create("p3", SCENE)
    animation_project.save(project, path)
    data = path.read_text(encoding="utf-8").replace('"subjects": [', '"subjects": [] , "x": [', 1)
    path.write_text(data, encoding="utf-8")
    try:
        animation_project.load(path)
        assert False, "expected ValueError"
    except ValueError:
        pass
