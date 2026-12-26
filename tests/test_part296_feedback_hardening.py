"""Agent-feedback hardening regressions: AST sandbox gate, recursive redaction, origin policy."""
from __future__ import annotations


def test_ast_blocks_execution_primitives(tmp_path):
    from adverge.tools.code_act import execute_code_act
    for src in ("eval('1+1')", "exec('x=1')", "compile('1','','exec')",
                "open('/etc/passwd')", "import os", "from os import system",
                "import subprocess", "getattr(x, 'y')", "setattr(x, 'y', 1)",
                "().__class__.__base__.__subclasses__()"):
        r = execute_code_act(src, tmp_path)
        assert not r["success"], src


def test_ast_allows_legitimate_scripts(tmp_path):
    from adverge.tools.code_act import execute_code_act
    r = execute_code_act("import math, json\nprint(json.dumps({'v': math.floor(2.5)}))", tmp_path)
    assert r["success"] and '"v": 2' in r["stdout"]


def test_redaction_recursive_and_precise(tmp_path):
    from adverge.ledger.state_manager import serialize_state, load_state
    state = {"current_goal": "g",
             "artifact_refs": {"blob": "sha:1",
                               "cfg": {"session_key": "K", "note": "n", "author": "ada"}}}
    s = serialize_state("a", 1, state, tmp_path / "b", tmp_path / "p.jsonl")
    assert s["ok"] is True
    loaded = load_state("a", 1, tmp_path / "b", tmp_path / "p.jsonl")
    assert loaded["artifact_refs"] == {"blob": "sha:1", "cfg": {"note": "n", "author": "ada"}}


def test_origin_policy():
    from gui.backend.main import origin_allowed
    assert origin_allowed(None) is True
    assert origin_allowed("127.0.0.1:8593") is True
    assert origin_allowed("localhost:8593", "http://localhost:3000/") is True
    assert origin_allowed("evil.com", "http://evil.com/") is False
    assert origin_allowed("127.0.0.1", "http://evil.com/") is False


def test_csp_meta_present():
    from pathlib import Path
def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


    html = (_repo_root(1) / "development" / "code" / "gui" / "frontend" / "index.html").read_text()
    assert 'Content-Security-Policy' in html
    assert "connect-src 'self'" in html
