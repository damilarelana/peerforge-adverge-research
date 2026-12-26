"""The optional Lean IR client: explicit mapping, honest absence."""
from __future__ import annotations

import json

from adverge import lean_ir_client


def _mapped(tmp_path):
    (tmp_path / "lean_ir_map.json").write_text(json.dumps({
        "version": 1,
        "artifacts": {"final/Proof.lean": "Outputs"},
    }), encoding="utf-8")


def test_mapping_is_artifact_to_page_and_absent_is_empty(tmp_path):
    assert lean_ir_client.mapping(tmp_path) == {}
    _mapped(tmp_path)
    assert lean_ir_client.mapping(tmp_path) == {"final/Proof.lean": "Outputs"}


def test_gloss_requires_an_explicit_mapping(tmp_path, monkeypatch):
    _mapped(tmp_path)
    seen = []
    monkeypatch.setattr(lean_ir_client, "page",
                        lambda name, timeout=2.0: seen.append(name) or "Let n be a number.")
    assert lean_ir_client.gloss_for(tmp_path, "final/Proof.lean") == {
        "page": "Outputs", "text": "Let n be a number."}
    assert seen == ["Outputs"]
    assert lean_ir_client.gloss_for(tmp_path, "work/Unmapped.lean") is None
    assert seen == ["Outputs"]


def test_an_unreachable_service_is_absence_not_a_guess(tmp_path, monkeypatch):
    _mapped(tmp_path)
    monkeypatch.setattr(lean_ir_client, "page",
                        lambda name, timeout=2.0: None)
    assert lean_ir_client.gloss_for(tmp_path, "final/Proof.lean") is None
