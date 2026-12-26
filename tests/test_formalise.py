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


ROOT=_repo_root(1)
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from adverge import formalise as f

class Composer:
    def __init__(self,text): self.text=text
    def compose(self,prompt,timeout): return self.text

def test_typechecked_proposal_requires_human_and_rejects_sorry():
    ok=f.formalise("1+1=2",Composer("```lean\ntheorem t : (1:Nat)+1=2 := rfl\n```"),checker=lambda code:{"ok":True,"status":"typechecked"})
    assert ok["ok"] and ok["status"]=="proposed_typechecked" and ok["requires_human_confirmation"]
    bad=f.formalise("x",Composer("```lean\ntheorem t : False := by sorry\n```"),checker=lambda code:{"ok":True})
    assert bad["status"]=="rejected" and "forbidden" in bad["reason"]

def test_missing_binding_is_typed_unavailable(monkeypatch, tmp_path):
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path / "empty-state"))
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    out = f.formalise("x", config={"modes": {"swarm_solo": {"min_agents": 1}}})
    assert out["status"] == "unavailable"
    assert "route_unavailable" in out["reason"]


def test_lean_binary_is_overridable_and_a_missing_tool_is_typed(tmp_path, monkeypatch):
    exe = tmp_path / "lean"
    exe.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    exe.chmod(0o755)
    monkeypatch.setenv("PEERFORGE_LEAN", str(exe))
    ok = f.check_lean("theorem t : True := trivial")
    assert ok["ok"] is True and ok["status"] == "typechecked"

    monkeypatch.setenv("PEERFORGE_LEAN", str(tmp_path / "missing-lean"))
    missing = f.check_lean("theorem t : True := trivial")
    assert missing["ok"] is False and missing["status"] == "unavailable"
