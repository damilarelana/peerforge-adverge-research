"""Semantic gravity field prompt stack: exact memory + bounded resident field."""
from __future__ import annotations

import json
from pathlib import Path

from adverge.runner import context_field as cf


def _entries():
    rows = [
        {"id": "anchor", "role": "system", "anchor": True,
         "text": "SYSTEM: answer with grounded evidence and do not invent citations."},
    ]
    for index in range(1, 31):
        topic = "retrieval gap" if index % 3 == 0 else (
            "method ablation" if index % 3 == 1 else "experiment result")
        rows.append({
            "id": "m%02d" % index,
            "role": "window" if index > 26 else "context",
            "kind": "window" if index > 26 else "context",
            "seq": index,
            "refs": ["artifact-%02d" % index] if index == 5 else [],
            "text": ("record %02d records %s with exact value %d and "
                     "provenance pointer artifact-%02d." % (index, topic, index, index)),
        })
    return rows


def test_orbital_memory_persists_exact_records_and_recalls_by_query(tmp_path):
    path = tmp_path / "context" / "orbital_memory.jsonl"
    memory = cf.OrbitalMemory(path)
    first = memory.add(cf.normalize_entries(_entries()))
    again = memory.add(cf.normalize_entries(_entries()))
    assert first and again == []
    lines = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    assert len(lines) == len(_entries())
    assert all("text" in row and "sha256" in row and "id" in row for row in lines)
    hits = memory.recall("which record mentions artifact-05", limit=2)
    assert hits and any(row["id"] == "m05" for row in hits)
    assert any("artifact-05" in row["text"] for row in hits)
    assert memory.stats()["bytes"] > 0


def test_compact_keeps_anchor_recent_and_bounded_wells_while_storing_all(tmp_path):
    path = tmp_path / "orbital.jsonl"
    entries = _entries()
    text, facts = cf.compact(
        entries, budget_chars=1100, query="retrieval gap experiment",
        memory_path=path, max_wells=3, recall_k=2)
    assert facts["applied"] is True
    assert facts["truncated"] is True
    assert len(text) <= 1100
    assert "SYSTEM: answer with grounded evidence" in text
    assert facts["gist_wells"] <= 3
    assert facts["anchor_ids"] == ["anchor"]
    assert facts["recent_ids"]
    assert set(facts["recent_ids"]).issubset({row["id"] for row in entries[1:]})
    stored = cf.OrbitalMemory(path).records()
    assert len(stored) >= len(entries)
    assert {row["id"] for row in entries} <= {row["id"] for row in stored}
    assert facts["orbital_records"] >= len(entries)
    assert facts["orbital_bytes"] > 0
    assert "SYSTEM: answer with grounded evidence" in text
    assert facts["recalled_ids"]
    assert "ORBITAL RECALL" in text or "recalled" in text


def test_compact_text_preserves_both_ends_and_hard_cap(tmp_path):
    text = "HEAD\n\n" + "\n\n".join(
        "paragraph %d about retrieval gaps and method experiments." % index
        for index in range(120)) + "\n\nTAIL"
    out, facts = cf.compact_text(
        text, 1200, query="paragraph 42 retrieval gaps",
        memory_path=tmp_path / "orbital.jsonl")
    assert len(out) <= 1200
    assert out.startswith("HEAD")
    assert out.endswith("TAIL")
    assert facts["truncated"] is True
    assert "characters omitted" in out
    assert facts["field"]["applied"] is True
    assert facts["field"]["recalled_ids"]


def test_compact_does_not_rewrite_text_that_fits(tmp_path):
    path = tmp_path / "orbital.jsonl"
    out, facts = cf.compact_text("short context", 500, query="context",
                                 memory_path=path)
    assert out == "short context"
    assert facts["truncated"] is False
    assert facts["field"] if "field" in facts else True
    assert not path.exists()


def test_recall_prefers_rare_terms_and_excludes_recent(tmp_path):
    path = tmp_path / "orbital.jsonl"
    entries = _entries()
    text, facts = cf.compact(
        entries, budget_chars=900, query="rare artifact-05 retrieval",
        memory_path=path, max_wells=2, recall_k=2)
    assert len(text) <= 900
    recalled = set(facts["recalled_ids"])
    assert recalled & {"m05"}
    assert not (recalled & set(facts["recent_ids"]))


def test_field_config_is_opt_in_and_helper_paths(tmp_path):
    from adverge.runner import context_plan as cp

    assert cp.field_options({})["enabled"] is False
    opts = cp.field_options({"context_field": {"enabled": True,
                                               "max_wells": 4,
                                               "recall_k": 2,
                                               "memory_file": "custom/mem.jsonl"}})
    assert opts["enabled"] is True and opts["max_wells"] == 4 and opts["recall_k"] == 2
    assert cp.memory_path_for(tmp_path, {"context_field": opts}) == \
        tmp_path / "custom/mem.jsonl"


def test_context_plan_prepare_prompt_and_plan_use_field_when_enabled(tmp_path):
    from adverge.runner import context_plan as cp

    prompt = "HEAD\n\n" + "\n\n".join(
        "paragraph %d about retrieval gaps and method experiments." % index
        for index in range(100)) + "\n\nTAIL"
    memory = tmp_path / "orbital.jsonl"
    bound, facts = cp.bound_text(prompt, max_chars=900, memory_path=memory,
                                 query="paragraph 50 retrieval", use_field=True)
    assert len(bound) <= 900
    assert bound.startswith("HEAD") and bound.endswith("TAIL")
    assert facts["field"]["stack"] == cf.STACK_NAME
    assert memory.exists()
    planned, plan_facts = cp.plan(prompt, 1024, memory_path=memory,
                                  query="paragraph 50 retrieval", use_field=True)
    assert len(planned) <= 1024 * 4
    assert plan_facts["field_stack"] == cf.STACK_NAME
    assert plan_facts["field_truncated"] is True
    # The legacy path without use_field is unchanged.
    legacy, legacy_facts = cp.bound_text(prompt, max_chars=900)
    assert "field" not in legacy_facts
    assert len(legacy) <= 900
