# adverge/retrieval/merge.py
"""Identity merge (INV-5743, CHK-1187). Union-find over every identifier.

Two records join when they share any identifier — the one implied by `id` or
any entry in `identifiers`. A title conflict refuses the merge and keeps both.
A preprint and its published twin are likewise kept apart: collapsing them
would label a peer-reviewed paper as a preprint at evidence level 0, which is
the opposite of what the evidence model exists to say.
"""
import re
from typing import Dict, List, Tuple

from .contract import SourceRecord

_ID_RE = re.compile(r"^(doi:|pmid:|pmcid:|arxiv:|trial:|label:|openalex:|web:|fetch:)")
_PREFER_ORDER = ("pmcid:", "doi:", "pmid:", "arxiv:", "trial:", "label:")


def _normalise_title(t: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", (t or "").lower()).strip()


def _keys(record: SourceRecord) -> List[str]:
    """Every union key this record carries: its own `id` plus each identifier.

    The raw `id` is a key in its own right so two records with the same
    `web:<url>` id from different adapters collapse to one source (E64) even
    though a URL is not an identifier the record publishes.
    """
    keys: List[str] = []
    if record.id and _ID_RE.match(record.id):
        keys.append(record.id)
    for key, value in record.all_identifiers().items():
        candidate = f"{key}:{value}"
        if candidate not in keys:
            keys.append(candidate)
    return keys


def merge(records: List[SourceRecord],
          prefer: str = "pmcid") -> Tuple[List[SourceRecord], List[Dict]]:
    if not records:
        return [], []

    parent: Dict[str, str] = {}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for r in records:
        keys = _keys(r)
        for key in keys:
            parent.setdefault(key, key)
        for i in range(1, len(keys)):
            union(keys[0], keys[i])

    groups: Dict[str, List[SourceRecord]] = {}
    for r in records:
        rep = None
        for key in _keys(r):
            if key in parent:
                rep = find(key)
                break
        if rep is None:
            rep = f"__solo__{id(r)}"
        groups.setdefault(rep, []).append(r)

    merged: List[SourceRecord] = []
    conflicts: List[Dict] = []
    prefer_prefix = prefer + ":"
    for rep, group in groups.items():
        if len(group) == 1:
            merged.append(group[0])
            continue
        titles = {_normalise_title(r.title) for r in group if r.title}
        if len(titles) > 1:
            conflicts.append({
                "reason": "title_mismatch",
                "titles": sorted(titles),
                "record_ids": [r.id for r in group],
                "kept_separately": True,
            })
            merged.extend(group)
            continue
        if len({bool(r.preprint) for r in group}) > 1:
            # A preprint and its published version are two evidence states of
            # the same work. Keeping both lets the peer-reviewed record outrank
            # the preprint by evidence level instead of quietly demoting it.
            conflicts.append({
                "reason": "preprint_status_conflict",
                "record_ids": [r.id for r in group],
                "kept_separately": True,
            })
            merged.extend(group)
            continue

        chosen_id = next(
            (r.id for r in group if r.id.startswith(prefer_prefix)), None)
        if chosen_id is None:
            for prefix in _PREFER_ORDER:
                chosen_id = next(
                    (r.id for r in group if r.id.startswith(prefix)), None)
                if chosen_id:
                    break
        chosen_id = chosen_id or group[0].id

        # Union of fields: longest text, most specific evidence level,
        # retracted: true dominates, preprint: every member agrees by now.
        best_text = max((r.text for r in group), key=len)
        best_sections: Dict[str, str] = {}
        for r in group:
            for k, v in r.sections.items():
                if k not in best_sections or len(v) > len(best_sections[k]):
                    best_sections[k] = v
        # The ladder is inverted: 1 is a systematic review and 5 is expert
        # opinion (`_grade_pubtypes` sorts the same way, and `score_record`
        # inverts the level so 1 scores highest). "Most specific" is therefore
        # the lowest positive level, not the highest: `max` merged a level-1
        # systematic review with a level-5 letter and shipped level 5, which
        # demoted the strongest evidence in the group. 0 means unknown, so it
        # never outranks a level that was actually graded.
        graded = [r.evidence_level for r in group if r.evidence_level > 0]
        ev = min(graded) if graded else 0
        retracted = True if any(r.retracted is True for r in group) else (
            False if any(r.retracted is False for r in group) else None)
        preprint = any(r.preprint for r in group)
        # The title is the first member's *non-empty* title: a PubMed record
        # carries ids only, and taking `group[0].title` dropped the real title
        # whenever PubMed happened to be first in the group.
        title = next((r.title for r in group if r.title), "")
        retrieved_by = "+".join(sorted({r.retrieved_by for r in group}))
        authority = next((r.authority for r in group if r.authority is not None),
                         None)
        rerank_values = [r.rerank for r in group if r.rerank is not None]
        rerank = max(rerank_values) if rerank_values else None
        # GAP-CITE-09 / GAP-UI-05: a merged source keeps the provider-reported
        # citation count (the highest one any member reported) and the first
        # member that carries author names. Dropping them here would make the
        # signal disappear exactly when two providers agreed on a paper.
        counts = [r.citation_count for r in group if r.citation_count is not None]
        citation_count = max(counts) if counts else None
        authors = next((list(r.authors) for r in group if r.authors), [])

        # A merged record is `ok` only when a member was: a source that failed
        # on every round was promoted to `ok` by the unconditional verdict
        # below, which turned three blocked attempts into one "source".
        verdicts = [r.verdict for r in group]
        merged_verdict = "ok" if "ok" in verdicts else verdicts[0]
        merged_reason = "" if merged_verdict == "ok" else group[0].verdict_reason
        merged_ids: Dict[str, str] = {}
        for r in group:
            for key, value in r.all_identifiers().items():
                if key not in merged_ids:
                    merged_ids[key] = value
        merged_refs = sorted({ref for r in group for ref in r.references})
        retained = [r.retained_until for r in group if r.retained_until is not None]
        merged.append(SourceRecord(
            id=chosen_id,
            title=title,
            url=next((r.url for r in group if r.url), ""),
            retrieved_by=retrieved_by,
            retrieved_at=max(r.retrieved_at for r in group),
            verdict=merged_verdict,
            verdict_reason=merged_reason,
            authority=authority,
            rerank=rerank,
            citation_count=citation_count,
            authors=authors,
            evidence_level=ev,
            retracted=retracted,
            preprint=preprint,
            peer_reviewed=next((r.peer_reviewed for r in group
                                if r.peer_reviewed is not None), None),
            text=best_text,
            sections=best_sections,
            identifiers=merged_ids,
            kind=next((r.kind for r in group if r.kind), ""),
            lang=next((r.lang for r in group if r.lang), ""),
            license=next((r.license for r in group
                          if r.license and r.license != "unknown"), "unknown"),
            source_url=next((r.source_url for r in group if r.source_url), ""),
            origin=("discovered" if any(r.origin == "discovered" for r in group)
                    else "curated"),
            injection_suspected=any(r.injection_suspected for r in group),
            # Any member that came from cache means merged content is partly
            # cached; `all` under-reported a cache hit (E44).
            cached=any(r.cached for r in group),
            references=merged_refs,
            retained_until=max(retained) if retained else None,
        ))
    return merged, conflicts
