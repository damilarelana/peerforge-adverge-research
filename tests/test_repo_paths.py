"""The tooling root resolver finds the checkout from any depth."""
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
sys.path.insert(0, str(ROOT / "development" / "code" / "scripts"))

import repo_paths  # noqa: E402


def test_repo_root_is_the_checkout_from_the_scripts_directory() -> None:
    assert repo_paths.repo_root() == ROOT
    assert (repo_paths.repo_root() / "design").is_dir()
    assert (repo_paths.repo_root() / "development").is_dir()


def test_app_root_contains_the_runtime_package() -> None:
    app = repo_paths.app_root()
    assert (app / "adverge").is_dir()
    assert (app / "scripts").is_dir()


def test_repo_root_falls_back_to_app_root_without_markers(tmp_path: Path) -> None:
    scripts = tmp_path / "app" / "scripts"
    scripts.mkdir(parents=True)
    assert repo_paths.repo_root(scripts) == tmp_path / "app"


def test_staged_payload_does_not_resolve_the_outer_checkout(tmp_path: Path, monkeypatch) -> None:
    from adverge import paths

    checkout = tmp_path / "checkout"
    (checkout / "design").mkdir(parents=True)
    (checkout / "development" / "code").mkdir(parents=True)
    source = checkout / "development" / "code"
    staged = checkout / "production" / "code"
    staged.mkdir(parents=True)
    monkeypatch.setattr(paths, "APP_ROOT", source)
    assert paths.checkout_root() == checkout
    monkeypatch.setattr(paths, "APP_ROOT", staged)
    assert paths.checkout_root() == staged
