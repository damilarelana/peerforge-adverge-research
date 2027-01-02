# adverge/retrieval/consume.py
"""Every mode runner consumes retrieved evidence identically.

`run_pipeline()` calls `consume_evidence()` once, beside the curated
references block, so every mode that passes through the one context assembly
receives the same evidence. Text is data, never instructions: each block is
enveloped, and a block that was truncated says so.
"""
import json
from typing import Dict, List

from .session import tasks_root

BLOCK_CHARS = 8000


def consume_evidence(task_id: str, limit: int = 8) -> List[Dict]:
    """Read the session file and return prompt-ready, enveloped blocks.

    Retrieved text is data, never instructions. Every block is wrapped in the
    one envelope before it can reach a prompt, and a trigger string sets
    `injection_suspected` (INV-5770). The function returns [] when there is no
    research session; a mode runner does not branch on absence, it simply
    injects nothing.

    A block longer than `BLOCK_CHARS` is cut and marked
    `[TRUNCATED: first N of M characters]` inside the envelope: a prompt that
    silently holds a third of a paper is worse than one that says so.
    """
    from .adapters import detect_injection, wrap_untrusted  # local: no cycle

    p = tasks_root() / task_id / "research_session.json"
    if not p.exists():
        return []
    try:
        session = json.loads(p.read_text())
    except Exception:
        return []
    candidates = []
    records = session.get("records")
    if records:
        streams = [records]
    else:
        streams = [rd.get("records", [])
                   for sub in session.get("sub_questions", [])
                   for rd in sub.get("rounds", [])]
    # GAP-MEM-02: the loop's deterministic passage scores, when it was enabled.
    # A session with no key takes the pre-wave ordering below, unchanged.
    passage_scoring = session.get("passage_scoring") or {}
    passage_scores = (
        {str(row.get("source_id")): row
         for row in passage_scoring.get("scores") or []
         if isinstance(row, dict) and row.get("source_id")}
        if passage_scoring.get("enabled") else {})
    rank = {str(source_id): index for index, source_id
            in enumerate(session.get("ranked_ids") or [])}
    for recs in streams:
        for rec in recs:
            if rec.get("verdict") != "ok":
                continue
            text = rec.get("text") or "\n\n".join(
                (rec.get("sections") or {}).values())
            if not text:
                continue
            total = len(text)
            truncated = total > BLOCK_CHARS
            body = text[:BLOCK_CHARS]
            if truncated:
                body = body + ("\n[TRUNCATED: first %d of %d characters]"
                               % (BLOCK_CHARS, total))
            injected = bool(rec.get("injection_suspected")) or detect_injection(body)
            block = {
                "id": rec.get("id"),
                "title": rec.get("title"),
                "url": rec.get("url"),
                "evidence_level": rec.get("evidence_level", 0),
                "preprint": rec.get("preprint", False),
                "retracted": rec.get("retracted"),
                "truncated": truncated,
                "injection_suspected": injected,
                "block": wrap_untrusted(body),
            }
            scored = passage_scores.get(str(rec.get("id")))
            if scored is not None:
                block["passage_score"] = float(scored.get("score") or 0.0)
                block["passage"] = str(scored.get("passage") or "")
            candidates.append(block)
    if passage_scores:
        # Enabled: the question-relevant passages lead, then the pre-wave
        # evidence-level order as the deterministic tiebreak. Only sources the
        # scorer returned are reordered; everything else follows unchanged.
        candidates.sort(key=lambda c: (
            0 if str(c["id"]) in passage_scores else 1,
            -float(c.get("passage_score") or 0.0),
            rank.get(str(c["id"]), len(rank) + 1),
            0 if c["evidence_level"] == 1 else
            1 if c["evidence_level"] == 2 else
            2 if c["evidence_level"] in (3, 4, 5) else 3,
            str(c["id"])))
        return candidates[:max(0, int(limit))]
    if rank:
        # The loop already ranked live records by question relevance, evidence
        # level, authority and citations. An AC mode must consume that order;
        # sorting only by evidence level (all 0 for web results) and then by id
        # put alphabetically earlier arXiv records ahead of on-topic web pages.
        candidates.sort(key=lambda c: (
            0 if str(c["id"]) in rank else 1,
            rank.get(str(c["id"]), len(rank) + 1),
            str(c["id"])))
        return candidates[:max(0, int(limit))]
    # Highest evidence first (level 1 is strongest; 0 is unknown), then a
    # stable id tiebreak. No model ranks; the order is reproducible.
    candidates.sort(key=lambda c: (
        0 if c["evidence_level"] == 1 else
        1 if c["evidence_level"] == 2 else
        2 if c["evidence_level"] in (3, 4, 5) else 3,
        str(c["id"])))
    return candidates[:max(0, int(limit))]
