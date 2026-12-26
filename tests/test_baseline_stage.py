"""The baseline stage accepts a directory pathspec.

`docs/` or `src/` is the normal pathspec a step commits. `git diff --cached`
names files, so an exact-string comparison aborted every step that touched a
directory with "staged pathspec mismatch" — which is what a sequential step
producing one new file in one new directory looks like. This test pins
containment and the outside-path refusal.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from adverge.runner.baseline import BaselineError, GitWorktreeBaseline


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True,
                   capture_output=True, text=True)


def _repo(tmp: Path) -> Path:
    _git(tmp, "init", "-q")
    _git(tmp, "config", "user.email", "test@example.test")
    _git(tmp, "config", "user.name", "Test")
    (tmp / "src").mkdir()
    (tmp / "src" / "main.py").write_text("def add(a, b):\n    return a + b\n")
    _git(tmp, "add", "-A")
    _git(tmp, "commit", "-q", "-m", "base")
    return tmp


def test_a_directory_pathspec_stages_its_files(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    (repo / "src" / "main.py").write_text("def add(a, b):\n    return a + b + 0\n")
    baseline = GitWorktreeBaseline(repo)
    baseline.stage(repo, ["src/"])
    staged = subprocess.run(["git", "diff", "--cached", "--name-only"],
                            cwd=repo, capture_output=True, text=True,
                            check=True).stdout.split()
    assert staged == ["src/main.py"]


def test_a_new_directory_reported_with_a_trailing_slash_stages(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    (repo / "development" / "code" / "docs").mkdir(parents=True)
    (repo / "development" / "code" / "docs" / "answer.md").write_text("# answer\n")
    baseline = GitWorktreeBaseline(repo)
    baseline.stage(repo, ["development/code/docs/"])
    staged = subprocess.run(["git", "diff", "--cached", "--name-only"],
                            cwd=repo, capture_output=True, text=True,
                            check=True).stdout.split()
    assert staged == ["development/code/docs/answer.md"]


def test_a_path_outside_the_pathspec_is_refused(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    (repo / "outside.py").write_text("x = 1\n")
    baseline = GitWorktreeBaseline(repo)
    with pytest.raises(BaselineError):
        baseline.stage(repo, ["src/"])
