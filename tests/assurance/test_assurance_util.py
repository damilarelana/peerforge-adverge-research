"""Unit tests for the shared :mod:`adverge.assurance._util` primitives.

These cover the failure paths the higher-level modules rely on: symlink
refusal, size/text caps, comment stripping per language, fresh-tree copying,
timeouts and the clean subprocess environment.
"""

from __future__ import annotations

import os
import sys

import pytest

from adverge.assurance import _util


def test_normalize_command_shapes_and_errors():
    assert _util.normalize_command("python3 -c 'print(1)'")[0] == "python3"
    assert _util.normalize_command(("a", "b")) == ["a", "b"]
    with pytest.raises(ValueError):
        _util.normalize_command("")
    with pytest.raises(ValueError):
        _util.normalize_command([])
    with pytest.raises(ValueError):
        _util.normalize_command(42)


def test_bounded_timeout_clamps_bad_input():
    assert _util.bounded_timeout(0) > 0
    assert _util.bounded_timeout(-5, default=3) == 3
    assert _util.bounded_timeout(float("nan"), default=4) == 4
    assert _util.bounded_timeout(10_000) == 3600.0


def test_run_command_success_missing_binary_and_timeout(tmp_path):
    env = _util.clean_env(tmp_path / "env")
    ok = _util.run_command([sys.executable, "-c", "print('hi')"],
                           cwd=tmp_path, env=env, timeout=10)
    assert ok["available"] is True
    assert ok["exit"] == 0
    assert "hi" in ok["stdout_tail"]

    missing = _util.run_command(["definitely-not-a-real-binary"],
                                cwd=tmp_path, env=env, timeout=10)
    assert missing["available"] is False
    assert "not found" in missing["spawn_error"]

    timed = _util.run_command([sys.executable, "-c", "import time; time.sleep(5)"],
                              cwd=tmp_path, env=env, timeout=0.2)
    assert timed["timed_out"] is True
    assert timed["exit"] is None


def test_clean_env_drops_inherited_state(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", "/should/not/leak")
    monkeypatch.setenv("ASSURANCE_SECRET", "leak")
    env = _util.clean_env(tmp_path / "run")
    assert "PYTHONPATH" not in env
    assert "ASSURANCE_SECRET" not in env
    assert env["HOME"] == str((tmp_path / "run").resolve())
    assert os.path.isdir(tmp_path / "run" / "tmp")
    assert env["PYTHONDONTWRITEBYTECODE"] == "1"


def test_strip_comments_per_language_and_offsets():
    cases = {
        ".lean": "def a := 1 -- sorry\n/- axiom /- x -/ -/ def b := 2\n",
        ".v": "Definition a := 1. (* axiom *) Definition b := 2.\n",
        ".thy": "theory A imports B (* axiom *) begin end\n",
        ".agda": "a = 1 -- postulate\n{- axiom -} b = 2\n",
        ".tla": "x == 1 \\* axiom\n(* admit *)\n",
        ".smt2": "(assert true) ; axiom\n",
    }
    for suffix, text in cases.items():
        stripped = _util.strip_comments(text, suffix)
        assert len(stripped) == len(text)
        assert stripped.count("\n") == text.count("\n")
        assert "axiom" not in stripped.lower()
        assert "sorry" not in stripped.lower()
        assert "postulate" not in stripped.lower()
        assert "admit" not in stripped.lower()


def test_strip_comments_blanks_string_literals():
    text = 'def message := "sorry axiom /- nope -/"\n'
    stripped = _util.strip_comments(text, ".lean")
    assert "sorry" not in stripped
    assert stripped.startswith("def message := ")
    assert len(stripped) == len(text)


def test_unknown_suffix_uses_generic_comments():
    assert "axiom" not in _util.strip_comments("# axiom\nx = 1\n", ".txt")
    assert "admit" not in _util.strip_comments("// admit\nx = 1\n", ".txt")
    assert _util.is_formal_suffix("X.lean") is True
    assert _util.is_formal_suffix("X.py") is False


def test_iter_text_sources_caps_and_symlinks(tmp_path):
    root = tmp_path / "artifact"
    root.mkdir()
    (root / "A.lean").write_text("def a := 1\n")
    (root / "Big.lean").write_text("def b := 2\n" * 100)
    (root / "Binary.lean").write_bytes(b"\x00\x01")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "Evil.lean").write_text("def evil := 1\n")
    os.symlink(outside, root / "linked-dir")
    os.symlink(outside / "Evil.lean", root / "linked-file.lean")
    sources, skipped = _util.iter_text_sources(root, max_file_bytes=100)
    assert [source["rel"] for source in sources] == ["A.lean"]
    reasons = {entry["path"]: entry["reason"] for entry in skipped}
    assert "symlinked directory" in reasons["linked-dir"]
    assert "exceeds cap" in reasons["Big.lean"]
    assert "not a text file" in reasons["Binary.lean"]
    assert "symlinked file" in reasons["linked-file.lean"]

    limited, _ = _util.iter_text_sources(root, max_files=1)
    assert len(limited) == 1


def test_iter_text_sources_missing_root(tmp_path):
    sources, skipped = _util.iter_text_sources(tmp_path / "absent")
    assert sources == []
    assert skipped and "not a directory" in skipped[0]["reason"]


def test_copy_fresh_tree_excludes_and_reports(tmp_path):
    source = tmp_path / "src"
    source.mkdir()
    (source / "A.lean").write_text("def a := 1\n")
    (source / ".git").mkdir()
    (source / ".git" / "config").write_text("secret")
    (source / "C.olean").write_bytes(b"\x00")
    (source / "linked.lean").symlink_to(source / "A.lean")
    target = tmp_path / "copy"
    info = _util.copy_fresh_tree(source, target)
    assert info["copied"] is True
    assert (target / "A.lean").exists()
    assert not (target / ".git").exists()
    assert not (target / "C.olean").exists()
    assert not (target / "linked.lean").exists()
    assert info["skipped_symlinks"]
    with pytest.raises(FileNotFoundError):
        _util.copy_fresh_tree(tmp_path / "absent", tmp_path / "copy2")


def test_tree_manifest_and_diff(tmp_path):
    root = tmp_path / "tree"
    root.mkdir()
    (root / "A.lean").write_text("def a := 1\n")
    (root / "B.lean").write_text("def b := 1\n")
    before = _util.tree_manifest(root)
    assert list(before) == ["A.lean", "B.lean"]
    (root / "A.lean").write_text("def a := 2\n")
    (root / "B.lean").unlink()
    (root / "C.lean").write_text("def c := 1\n")
    after = _util.tree_manifest(root)
    changes = _util.diff_tree_manifest(before, after)
    assert {"path": "A.lean", "change": "modified"} in changes
    assert {"path": "B.lean", "change": "removed"} in changes
    assert {"path": "C.lean", "change": "added"} in changes
    assert _util.manifest_digest(before) != _util.manifest_digest(after)


def test_source_tree_digest_none_for_empty_and_deterministic(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    assert _util.source_tree_digest(empty) is None
    root = tmp_path / "artifact"
    root.mkdir()
    (root / "A.lean").write_text("def a := 1\n")
    (root / "B.lean").write_text("def b := 2\n")
    first = _util.source_tree_digest(root)
    second = _util.source_tree_digest(root)
    assert first == second
    assert _util.digest_file_set([("b", "2"), ("a", "1")]) == _util.digest_file_set(
        [("a", "1"), ("b", "2")])


def test_tail_and_hash_helpers(tmp_path):
    assert _util.tail("abcdef", 2) == "ef"
    assert _util.tail(None) == ""
    path = tmp_path / "f"
    path.write_bytes(b"hello")
    assert _util.sha256_file(path) == _util.sha256_bytes(b"hello")
