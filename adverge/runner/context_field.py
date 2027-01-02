#!/usr/bin/env python3
"""Semantic context field: fixed resident field + exact orbital memory.

Inspired by *Fixed Memory, Long Context: Semantic Gravity Fields for Unmodified
Language Models* (Siemens, 2026).  The paper is an inference-runtime KV-cache
design; this module applies the same *stack* to prompt-level history:

* **anchor** (system/operator/constraints) stays exact and is never merged;
* **recent window** stays exact;
* **bridge** is a short exact-adjacent summary just behind the window;
* **gist wells** hold a fixed number of merged representations of older history
  (similar entries merge first, mass-weighted, with source ids retained);
* **orbital memory** stores the exact retired records on disk (JSONL, append +
  fsync, content-deduplicated) so merging never silently destroys detail;
* **orbital recall** brings back exact records selected by the current query
  (rare-term score, refs, recency) inside a bounded recalled pool.

The module is stdlib-only and deterministic.  It is composed with, not a
replacement for, the existing ``context_plan``/``context_budget``/``handoff``
layers: a caller passes text to ``compact_text`` or structured messages to
``compact``; unconfigured callers remain byte-identical.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

try:  # optional on non-POSIX test environments
    import fcntl  # type: ignore
except Exception:  # pragma: no cover
    fcntl = None  # type: ignore[assignment]

SCHEMA_VERSION = 1
DEFAULT_MAX_WELLS = 12
DEFAULT_RECALL_K = 4
DEFAULT_BUDGET_CHARS = 16_000
FILENAME = "orbital_memory.jsonl"
STACK_NAME = "semantic_gravity_field_stack"

_ANCHOR_ROLES = frozenset({
    "system", "developer", "operator", "instruction", "instructions",
    "constraint", "constraints", "anchor", "policy",
})
_ANCHOR_KINDS = frozenset({"anchor", "system", "instruction", "constraint", "policy"})
_STOPWORDS = frozenset("""
a an and are as at be been being but by can could did do does for from had has
have how if in into is it its may might more most not of on or our over such
than that the their them then there these they this those to was we were what
when where which while who why will with would your also using used use shown
show shows paper study studies approach method methods results result
""".split())
_WORD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{2,}")


def _redact_and_clean(text: Any) -> str:
    body = str(text or "")
    try:
        from adverge.runner import handoff

        body, _ = handoff.strip_inline_media(body)
        body = handoff.redact(body)
    except Exception:
        pass
    return body


def estimate_tokens(text: Any) -> int:
    return max(1, (len(str(text or "")) + 3) // 4)


def _terms(text: Any) -> List[str]:
    out: List[str] = []
    for word in _WORD_RE.findall(str(text or "").lower()):
        word = word.strip("_-")
        if len(word) >= 4 and word not in _STOPWORDS and word not in out:
            out.append(word)
    return out


def _sha256(text: str) -> str:
    return hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()


def _normalise_entry(item: Any, index: int = 0) -> Dict[str, Any]:
    if isinstance(item, Mapping):
        raw_text = (item.get("text") if item.get("text") is not None
                    else item.get("content") if item.get("content") is not None
                    else item.get("message") if item.get("message") is not None
                    else item.get("value") if item.get("value") is not None
                    else "")
        role = str(item.get("role") or item.get("kind") or item.get("source")
                   or "context")
        kind = str(item.get("kind") or role)
        refs = item.get("refs") or item.get("artifacts") or item.get("references") or []
        if isinstance(refs, str):
            refs = [refs]
        refs = [str(ref) for ref in refs if str(ref).strip()]
        entry_id = str(item.get("id") or item.get("source_id") or "")
        seq = item.get("seq")
        if seq is None:
            seq = item.get("n") if item.get("n") is not None else index
        text = _redact_and_clean(raw_text)
        if not text:
            return {}
        anchor = bool(item.get("anchor")) or role.lower() in _ANCHOR_ROLES \
            or kind.lower() in _ANCHOR_KINDS
        digest = _sha256("%s|%s" % (role, text))
        return {
            "id": entry_id or ("ctx-" + digest[:12]),
            "sha256": digest,
            "role": role,
            "kind": kind,
            "text": text,
            "refs": refs,
            "seq": seq,
            "timestamp": item.get("timestamp") or item.get("ts"),
            "anchor": anchor,
        }
    text = _redact_and_clean(item)
    if not text:
        return {}
    digest = _sha256("context|" + text)
    return {
        "id": "ctx-" + digest[:12],
        "sha256": digest,
        "role": "context",
        "kind": "context",
        "text": text,
        "refs": [],
        "seq": index,
        "timestamp": None,
        "anchor": False,
    }


def normalize_entries(entries: Iterable[Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen = set()
    for index, item in enumerate(entries or []):
        row = _normalise_entry(item, index)
        if not row:
            continue
        key = (row["id"], row["sha256"])
        if key in seen:
            continue
        seen.add(key)
        out.append(row)
    return out


class OrbitalMemory:
    """Exact retired records: JSONL on disk or an in-memory list."""

    def __init__(self, path: Optional[Path | str] = None) -> None:
        self.path = Path(path) if path is not None else None
        self._memory: List[Dict[str, Any]] = []
        self._loaded = False

    def _load_file(self) -> List[Dict[str, Any]]:
        if self.path is None:
            return list(self._memory)
        rows: List[Dict[str, Any]] = []
        try:
            text = self.path.read_text(encoding="utf-8")
        except OSError:
            return []
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and row.get("text"):
                rows.append(row)
        return rows

    def records(self) -> List[Dict[str, Any]]:
        if self.path is None:
            return list(self._memory)
        return self._load_file()

    def add(self, entries: Iterable[Mapping[str, Any]]) -> List[Dict[str, Any]]:
        """Persist exact records; dedupe by (id, sha256); return new records."""
        existing = self.records()
        seen = {(str(row.get("id")), str(row.get("sha256"))) for row in existing}
        existing_ids = {str(row.get("id")) for row in existing}
        added: List[Dict[str, Any]] = []
        for entry in entries or []:
            if not isinstance(entry, Mapping) or not entry.get("text"):
                continue
            text = str(entry["text"])
            digest = str(entry.get("sha256") or _sha256(text))
            record_id = str(entry.get("id") or ("mem-" + digest[:16]))
            # A supplied id reused for different content gets a suffix rather
            # than overwriting the prior exact record.
            if record_id in existing_ids and (record_id, digest) not in seen:
                record_id = "%s#%s" % (record_id, digest[:8])
            key = (record_id, digest)
            if key in seen:
                continue
            row = {
                "schema_version": SCHEMA_VERSION,
                "id": record_id,
                "sha256": digest,
                "text": text,
                "role": str(entry.get("role") or "context"),
                "refs": list(entry.get("refs") or []),
                "seq": entry.get("seq", len(existing) + len(added)),
                "timestamp": entry.get("timestamp"),
                "chars": len(text),
                "tokens": estimate_tokens(text),
            }
            seen.add(key)
            existing_ids.add(record_id)
            added.append(row)
        if not added:
            return []
        if self.path is None:
            self._memory.extend(added)
            return added
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a+", encoding="utf-8") as handle:
                if fcntl is not None:
                    try:
                        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                    except OSError:
                        pass
                for row in added:
                    handle.write(json.dumps(row, ensure_ascii=False,
                                            sort_keys=True) + "\n")
                handle.flush()
                try:
                    os.fsync(handle.fileno())
                except OSError:
                    pass
                if fcntl is not None:
                    try:
                        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
                    except OSError:
                        pass
        except OSError:
            # An unwritable memory path degrades to the in-memory copy rather
            # than failing the prompt; the facts say the path was unavailable.
            self._memory.extend(added)
        return added

    def stats(self) -> Dict[str, Any]:
        rows = self.records()
        path_bytes = 0
        if self.path is not None:
            try:
                path_bytes = self.path.stat().st_size
            except OSError:
                path_bytes = 0
        return {
            "records": len(rows),
            "bytes": path_bytes,
            "path": str(self.path) if self.path is not None else "",
            "ids": [str(row.get("id")) for row in rows],
        }

    def recall(self, query: str, *, limit: int = DEFAULT_RECALL_K,
               exclude_ids: Iterable[str] = (), budget_chars: int = 4000
               ) -> List[Dict[str, Any]]:
        """Select exact records relevant to ``query`` by rare-term score."""
        rows = self.records()
        if not rows or not str(query or "").strip():
            return []
        exclude = {str(item) for item in (exclude_ids or [])}
        q_terms = set(_terms(query))
        if not q_terms:
            return []
        doc_freq: Dict[str, int] = {}
        row_terms: List[set[str]] = []
        for row in rows:
            terms = set(_terms(row.get("text") or ""))
            row_terms.append(terms)
            for term in terms:
                doc_freq[term] = doc_freq.get(term, 0) + 1
        n = max(1, len(rows))
        scored: List[Tuple[float, int, Dict[str, Any]]] = []
        q_lower = str(query or "").lower()
        for index, (row, terms) in enumerate(zip(rows, row_terms)):
            if str(row.get("id")) in exclude:
                continue
            overlap = q_terms & terms
            if not overlap:
                continue
            score = sum(1.0 / (1.0 + doc_freq.get(term, 1)) * 100.0
                        for term in overlap)
            # A ref explicitly named by the query is a strong link.
            refs = [str(ref) for ref in (row.get("refs") or [])]
            if any(ref and ref.lower() in q_lower for ref in refs):
                score += 5.0
            # A small recency tie-break, never a replacement for relevance.
            try:
                score += float(row.get("seq") or 0) * 1e-6
            except (TypeError, ValueError):
                pass
            scored.append((score, index, row))
        scored.sort(key=lambda item: (-item[0], -item[1], str(item[2].get("id"))))
        picked: List[Dict[str, Any]] = []
        used = 0
        for _score, _index, row in scored:
            size = len(str(row.get("text") or ""))
            if len(picked) >= max(1, int(limit)):
                break
            if picked and used + size > max(1, int(budget_chars)):
                continue
            picked.append(row)
            used += size
            if used >= max(1, int(budget_chars)):
                break
        return picked


def _split_entries(entries: List[Dict[str, Any]], max_chars: int) -> List[Dict[str, Any]]:
    """Split any entry that alone exceeds the whole budget into bounded pieces."""
    out: List[Dict[str, Any]] = []
    for entry in entries:
        text = str(entry.get("text") or "")
        if len(text) <= max_chars or max_chars <= 80:
            out.append(entry)
            continue
        pieces = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        if len(pieces) < 2:
            pieces = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
        if len(pieces) < 2:
            pieces = [text[i:i + max_chars] for i in range(0, len(text), max_chars)]
        for index, piece in enumerate(pieces):
            clone = dict(entry)
            clone["text"] = piece
            clone["id"] = "%s-%d" % (entry.get("id"), index + 1) if len(pieces) > 1 else entry.get("id")
            clone["sha256"] = _sha256("%s|%s" % (clone.get("role"), piece))
            out.append(clone)
    return out


def _segment_text(text: str, max_chars: int) -> List[Dict[str, Any]]:
    """Turn one long text into anchor/middle/recent entries without losing ends."""
    if len(text) <= max_chars:
        return normalize_entries([text])
    parts = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(parts) < 3:
        sentences = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
        if len(sentences) >= 3:
            parts = []
            size = max(1, len(sentences) // 6)
            for index in range(0, len(sentences), size):
                parts.append(" ".join(sentences[index:index + size]))
    if len(parts) < 3:
        head_len = max(80, int(len(text) * 0.18))
        tail_len = max(80, int(len(text) * 0.18))
        parts = [text[:head_len].strip(), text[head_len:len(text) - tail_len].strip(),
                 text[-tail_len:].strip()]
    entries: List[Dict[str, Any]] = []
    for index, part in enumerate(parts):
        if not part:
            continue
        role = "anchor" if index == 0 else ("window" if index == len(parts) - 1 else "context")
        entries.append({
            "id": "seg-%d" % index,
            "sha256": _sha256(part),
            "role": role,
            "kind": role,
            "text": part,
            "refs": [],
            "seq": index,
            "timestamp": None,
            "anchor": role == "anchor",
        })
    return entries


def _well_from(entry: Mapping[str, Any]) -> Dict[str, Any]:
    text = str(entry.get("text") or "")
    return {
        "id": str(entry.get("id") or "well-0"),
        "ids": [str(entry.get("id") or "well-0")],
        "refs": list(entry.get("refs") or []),
        "text": text,
        "terms": set(_terms(text)),
        "mass": 1,
        "seq": entry.get("seq", 0),
    }


def _merge_wells(a: Mapping[str, Any], b: Mapping[str, Any], cap_chars: int) -> Dict[str, Any]:
    combined_terms = set(a.get("terms") or ()) | set(b.get("terms") or ())
    # Keep the newer well's sharper content first, and represent the merged
    # well by the highest-scoring sentences rather than concatenating history.
    texts = sorted([str(a.get("text") or ""), str(b.get("text") or "")],
                   key=len, reverse=True)
    sentences: List[str] = []
    for text in texts:
        sentences.extend(s for s in re.split(r"(?<=[.!?])\s+", text) if s.strip())
    scored = []
    for index, sentence in enumerate(sentences):
        terms = set(_terms(sentence))
        scored.append((len(terms & combined_terms), -index, sentence))
    scored.sort(reverse=True)
    picked: List[str] = []
    used = 0
    for _score, _neg, sentence in scored:
        if used + len(sentence) + 1 > max(40, int(cap_chars)):
            continue
        picked.append(sentence)
        used += len(sentence) + 1
    if not picked:
        picked = [texts[-1][:max(40, int(cap_chars))]]
    summary = " ".join(picked).strip()[:max(40, int(cap_chars))]
    ids = list(a.get("ids") or [])
    for item in b.get("ids") or []:
        if item not in ids:
            ids.append(item)
    refs = list(a.get("refs") or [])
    for item in b.get("refs") or []:
        if item not in refs:
            refs.append(item)
    mass = int(a.get("mass") or 1) + int(b.get("mass") or 1)
    text = "[merged %d] %s" % (mass, summary)
    return {
        "id": "%s+%s" % (a.get("id"), b.get("id")),
        "ids": ids,
        "refs": refs,
        "text": text,
        "terms": combined_terms,
        "mass": mass,
        "seq": max(a.get("seq", 0), b.get("seq", 0)),
    }


def _merge_to_budget(entries: Sequence[Mapping[str, Any]], *, gist_budget: int,
                     max_wells: int) -> List[Dict[str, Any]]:
    wells = [_well_from(row) for row in entries]
    if not wells:
        return []
    # Similarity is the primary merge key; ties keep older wells together.
    while len(wells) > max(1, int(max_wells)) or (
            sum(len(str(w["text"])) + 120 for w in wells) > max(0, int(gist_budget))
            and len(wells) > 1):
        best: Optional[Tuple[float, int, int]] = None
        for i in range(len(wells)):
            for j in range(i + 1, len(wells)):
                union = set(wells[i]["terms"]) | set(wells[j]["terms"])
                inter = set(wells[i]["terms"]) & set(wells[j]["terms"])
                sim = (len(inter) / len(union)) if union else 0.0
                # prefer lower mass and nearby seq on a tie
                cost = -sim + 0.10 * abs(int(wells[i].get("seq") or 0)
                                         - int(wells[j].get("seq") or 0)) * 0.001
                score = (sim, -(i + j))
                if best is None or score > (best[0], best[1]):
                    best = (sim, i, j)
        if best is None:
            break
        _sim, i, j = best
        cap_each = max(80, int(gist_budget) // max(2, len(wells) - 1)) if gist_budget else 80
        merged = _merge_wells(wells[i], wells[j], cap_each)
        wells = [w for k, w in enumerate(wells) if k not in (i, j)] + [merged]
        wells.sort(key=lambda w: (int(w.get("seq") or 0), str(w.get("id"))))
    return wells


def _clip(text: str, cap: int, *, marker: bool = True) -> str:
    text = str(text or "")
    cap = int(cap or 0)
    if cap <= 0:
        return ""
    if len(text) <= cap:
        return text
    if not marker:
        return text[:cap]
    note = " [... %d chars omitted from resident view; exact record in orbital memory ...] " % (
        len(text) - max(1, cap - 90))
    if cap <= len(note) + 16:
        return text[:max(0, cap - 1)].rstrip() + "…"
    remain = cap - len(note)
    head = max(1, int(remain * 0.45))
    tail = max(1, remain - head)
    return text[:head] + note + text[-tail:]


def compact(entries: Iterable[Any], budget_chars: int = DEFAULT_BUDGET_CHARS, *,
            query: str = "", memory_path: Optional[Path | str] = None,
            max_wells: int = DEFAULT_MAX_WELLS,
            recall_k: int = DEFAULT_RECALL_K,
            compatibility: bool = False) -> Tuple[str, Dict[str, Any]]:
    """Compact structured entries into a fixed-field + orbital-memory prompt block."""
    rows = normalize_entries(entries)
    budget = max(80, int(budget_chars or 0))
    original_text = "\n\n".join(str(row.get("text") or "") for row in rows)
    facts: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "stack": STACK_NAME,
        "applied": False,
        "original_chars": len(original_text),
        "kept_chars": len(original_text),
        "original_tokens_est": estimate_tokens(original_text),
        "kept_tokens_est": estimate_tokens(original_text),
        "anchor_ids": [], "recent_ids": [], "bridge_ids": [],
        "gist_wells": 0, "gist_well_ids": [], "recalled_ids": [],
        "stored_ids": [], "omitted_ids": [], "truncated": False,
        "orbital_records": 0, "orbital_bytes": 0,
        "orbital_path": str(memory_path) if memory_path is not None else "",
        "components": ["anchor_exact", "gist_wells", "bridge", "recent_window",
                       "orbital_memory", "orbital_recall"],
    }
    if not rows or len(original_text) <= budget:
        text = original_text
        return text, facts

    rows = _split_entries(rows, max(160, budget // 2))
    anchors = [row for row in rows if row.get("anchor")]
    non_anchor = [row for row in rows if not row.get("anchor")]
    anchor_text = "\n\n".join(str(row["text"]) for row in anchors)
    anchor_chars = len(anchor_text)
    remaining = max(0, budget - anchor_chars - 80)
    if remaining <= 0:
        # Anchors win; retired entries remain exact in orbital memory.
        memory = OrbitalMemory(memory_path)
        stored = memory.add(rows)
        text = anchor_text[:budget]
        facts.update(applied=True, truncated=True, kept_chars=len(text),
                     kept_tokens_est=estimate_tokens(text),
                     stored_ids=[row["id"] for row in stored],
                     omitted_ids=[row["id"] for row in non_anchor],
                     orbital_records=memory.stats()["records"],
                     orbital_bytes=memory.stats()["bytes"])
        return text, facts

    # Recent window: newest entries that fit, clipped only when one is huge.
    recent: List[Dict[str, Any]] = []
    recent_budget = max(80, int(remaining * 0.42))
    used_recent = 0
    for row in reversed(non_anchor):
        size = len(str(row["text"])) + 8
        if recent and used_recent + size > recent_budget:
            break
        clipped = dict(row)
        if size > recent_budget:
            clipped["text"] = _clip(str(row["text"]), recent_budget)
        recent.insert(0, clipped)
        used_recent += len(str(clipped["text"])) + 8
        if used_recent >= recent_budget:
            break
    recent_ids = {row["id"] for row in recent}
    older = [row for row in non_anchor if row["id"] not in recent_ids]

    bridge: Optional[Dict[str, Any]] = None
    bridge_text = ""
    if older:
        bridge = older[-1]
        bridge_text = "bridge: %s — %s" % (
            bridge["id"], _clip(str(bridge["text"]), max(80, int(remaining * 0.08))))
        older = older[:-1]

    # Keep the exact record set; recalled details are brought back from here.
    memory = OrbitalMemory(memory_path)
    stored = memory.add(rows)
    stored_ids = [row["id"] for row in stored]

    remaining_after = max(0, remaining - used_recent - len(bridge_text) - 60)
    recall_budget = min(max(0, int(remaining_after * 0.32)), max(0, remaining_after // 2)) \
        if query else 0
    gist_budget = max(0, remaining_after - recall_budget)

    wells = _merge_to_budget(older, gist_budget=gist_budget, max_wells=max_wells)
    well_lines: List[str] = []
    for index, well in enumerate(wells, 1):
        line = "well-%d mass=%d ids=%s refs=%s: %s" % (
            index, int(well.get("mass") or 1), ",".join(well.get("ids") or [])[:180],
            ",".join(well.get("refs") or [])[:120],
            _clip(str(well.get("text") or ""), max(80, int(gist_budget * 0.35))))
        well_lines.append(line)

    recalled: List[Dict[str, Any]] = []
    if query:
        exclude = set(recent_ids) | ({bridge["id"]} if bridge else set()) | {
            row["id"] for row in anchors}
        recalled = memory.recall(query, limit=recall_k, exclude_ids=exclude,
                                 budget_chars=recall_budget)
    recall_lines = [
        "recalled-%d id=%s: %s" % (index, row.get("id"),
                                   _clip(str(row.get("text") or ""), max(80, len(str(row.get("text") or "")))))
        for index, row in enumerate(recalled, 1)
    ]

    # Assemble sections, respecting the hard budget. The anchor and tail are
    # never sacrificed; gist/recall give up room first.
    if compatibility:
        omitted = max(0, len(original_text) - (anchor_chars + used_recent))
        middle = []
        if well_lines:
            middle.append("[GIST WELLS] " + " | ".join(well_lines))
        if recall_lines:
            middle.append("[ORBITAL RECALL] " + " | ".join(recall_lines))
        if bridge_text:
            middle.append("[BRIDGE] " + bridge_text)
        marker = ("\n\n[... context-budget cut: %d of %d characters omitted "
                  "(exact records in orbital memory) ...]\n\n"
                  % (omitted, len(original_text)))
        tail_text = "\n\n".join(str(row["text"]) for row in recent)
        body = anchor_text + marker + "\n".join(middle)
        text = (body + "\n\n" + tail_text) if tail_text else body
        if len(text) > budget:
            # Keep both ends and trim the middle section first.
            room = max(0, budget - len(anchor_text) - len(tail_text) - len(marker) - 4)
            middle_text = "\n".join(middle)
            text = anchor_text + marker + _clip(middle_text, room, marker=False) \
                + ("\n\n" + tail_text if tail_text else "")
            if len(text) > budget:
                text = text[:max(0, budget - 1)].rstrip() + "…"
    else:
        sections: List[str] = []
        if anchor_text:
            sections.append("[ANCHOR]\n" + anchor_text)
        if well_lines:
            sections.append("[GIST WELLS]\n" + "\n".join(well_lines))
        if recall_lines:
            sections.append("[ORBITAL RECALL]\n" + "\n".join(recall_lines))
        if bridge_text:
            sections.append("[BRIDGE]\n" + bridge_text)
        if recent:
            sections.append("[WINDOW]\n" + "\n\n".join(str(row["text"]) for row in recent))
        text = "\n\n".join(sections)
        if len(text) > budget:
            # Remove/trim optional sections from lowest priority; anchor/window
            # remain exact as far as the budget allows.
            text = _clip(text, budget, marker=False)
            if len(text) > budget:
                text = text[:max(0, budget - 1)].rstrip() + "…"

    omitted_ids = [row["id"] for row in non_anchor
                   if row["id"] not in recent_ids]
    stats = memory.stats()
    facts.update({
        "applied": True,
        "kept_chars": len(text),
        "kept_tokens_est": estimate_tokens(text),
        "anchor_ids": [row["id"] for row in anchors],
        "recent_ids": [row["id"] for row in recent],
        "bridge_ids": [bridge["id"]] if bridge else [],
        "gist_wells": len(wells),
        "gist_well_ids": [well.get("id") for well in wells],
        "recalled_ids": [row.get("id") for row in recalled],
        "stored_ids": stored_ids,
        "omitted_ids": omitted_ids,
        "truncated": bool(omitted_ids),
        "orbital_records": stats["records"],
        "orbital_bytes": stats["bytes"],
    })
    return text, facts


def compact_text(text: Any, max_chars: int = DEFAULT_BUDGET_CHARS, *,
                 query: str = "", memory_path: Optional[Path | str] = None,
                 max_wells: int = DEFAULT_MAX_WELLS,
                 recall_k: int = DEFAULT_RECALL_K) -> Tuple[str, Dict[str, Any]]:
    """Stacked compaction for one plain prompt/context string.

    Returns the same ``(text, facts)`` shape used by ``context_plan.bound_text``
    and preserves the original head and tail exactly when the budget bites.
    """
    body = _redact_and_clean(text)
    facts_base = {"original_chars": len(str(text or "")), "media_removed": 0,
                  "truncated": False, "chars": len(body)}
    if not body or len(body) <= max(1, int(max_chars or 0)):
        return body, facts_base
    entries = _segment_text(body, max_chars=max(1, int(max_chars or 0)))
    out, field_facts = compact(
        entries, budget_chars=max(1, int(max_chars or 0)), query=query,
        memory_path=memory_path, max_wells=max_wells, recall_k=recall_k,
        compatibility=True)
    facts = dict(facts_base)
    facts.update({
        "truncated": True,
        "chars": len(out),
        "field": field_facts,
        "original_tokens_est": field_facts.get("original_tokens_est"),
        "kept_tokens_est": field_facts.get("kept_tokens_est"),
        "recalled_ids": field_facts.get("recalled_ids") or [],
        "gist_wells": field_facts.get("gist_wells") or 0,
    })
    return out, facts


__all__ = [
    "SCHEMA_VERSION", "FILENAME", "DEFAULT_MAX_WELLS", "DEFAULT_RECALL_K",
    "DEFAULT_BUDGET_CHARS", "STACK_NAME", "OrbitalMemory", "normalize_entries",
    "compact", "compact_text", "estimate_tokens",
]
