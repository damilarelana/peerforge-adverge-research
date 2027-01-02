# adverge/retrieval/report.py
"""The run's report and its claim-level provenance (PART 373).

The evidence list is **extractive**. Every finding is a sentence that appears
verbatim in a retrieved source; its character span is recorded and its source
identity is the record's id. That remains the artifact a reader can check
without trusting a model.

PART 390 adds the synthesis pass above it. `adverge/retrieval/synthesize.py`
asks a model to write the answer from the numbered claims only, and this module
publishes that answer only when every paragraph cites a real claim and carries
no number absent from the claim it cites. A rejected or unavailable synthesis
is an extractive report with a named reason, never a silent paraphrase. The two
surfaces share one claim selector (`select_claims`), so prose cannot cite a
claim the evidence list does not contain.

The other choice this module makes is to publish gaps instead of hiding them.
A run that retrieved nothing says so; a run whose sources are all abstracts says
"abstract only" per claim; a retracted source is marked and its claim is
`contradicted`; a halted run says which phase stopped it. A report that cannot
be trusted is still useful when it says why.

Artifacts written beside the session (all in `tasks/<task_id>/`):

    report.md              the reading surface, citations preserved
    report.json            the same report as structured data
    claims.json            the claim_source_map alone
    verification_result.json  counts, sources, gaps and the map
    report.pdf             only when the caller exports it (stdlib writer)
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

SCHEMA_VERSION = 1
MAX_FINDINGS = 10
MAX_PER_SOURCE = 2
MIN_SENTENCE = 40
MAX_SENTENCE = 360
MAX_EXPORT_BYTES = 1_000_000

#: GAP-CITE-05/11: the citation-graph artifact written beside a task by
#: `adverge/references/s2_client.py`. The report never performs a network read:
#: it enriches from this file when it is present and records an explicit
#: `unavailable` reason when it is not.
CITATION_GRAPH_NAME = "citation_graph.json"
MAX_CLAIM_CITING_CONTEXTS = 5
MAX_CLAIM_CONTEXT_CHARS = 400
LITERATURE_PROVIDER = "semantic_scholar"

#: GAP-CITE-10: the deterministic post-report literature-gap pass. The list is
#: additive beside `gaps`, bounded, and derived only from the claim map and the
#: retrieved records — no model call and no taxonomy guess.
MAX_RESEARCH_GAPS = 10
MAX_GAP_SCAN_RECORDS = 40
MAX_GAP_SCAN_CHARS = 20000

# The loop's live phases. The report is the loop's product and it is written
# when the loop finishes; a read that arrives during one of these phases must
# answer "no report yet" rather than build a provisional one from records the
# run has not finished assessing. Measured 2026-11-18: opening the workbench
# during `acquiring` wrote a report whose claims were page boilerplate, and the
# loop's own report replaced it minutes later — two reports for one run, and the
# first one is what a reader had already believed.
# The list is live-phase rather than terminal so a legacy session that carries
# no phase still backfills, which is the reason `ensure_report` exists.
LIVE_PHASES = ("planning", "searching", "acquiring", "assessing", "binding",
               "reporting", "running")

_CONTRARY = re.compile(
    r"\b(no effect|no benefit|failed to replicate|non-?significant|"
    r"not associated|no significant difference|contradict|retract)\b", re.I)
_RESULT = re.compile(
    r"(%|\bCI\b|confidence interval|p\s*[<=>]|hazard ratio|odds ratio|"
    r"reduc|increas|associat|found|showed|demonstrat|conclusion|"
    r"\d+\s*(mg|mcg|g|kg|ml|mmol|days?|weeks?|months?|years?))", re.I)
_EVIDENCE_NAMES = {
    0: "unknown", 1: "systematic review / meta-analysis",
    2: "randomised controlled trial", 3: "cohort / case-control",
    4: "case series / case report", 5: "expert opinion / mechanistic",
}
_SECTION_ORDER = ("abstract", "results", "discussion", "conclusion",
                  "methods", "introduction")

#: The question-relevance gate. `_score_sentence` scores *quality* (a
#: result-flavoured sentence), never relevance, so before this gate any
#: retrieved source with one confident sentence became a claim: a run about a
#: damped travelling wave quoted a collared-flycatcher migration study. The
#: gate is lexical and deliberately blunt — a source is off-topic only when
#: neither its text nor its title shares a stem with the question.
_QUERY_STOP = frozenset("""
about above after again against also among because before being below between
both cannot compared compare comparison could describe discuss do does did
each explain few from further has had have having here into is are was were
be been being can could shall should will would may might must list many more
most much only other over same show some such summarise summarize tell than
that their them then there these they this those through under until very
versus vs what when where which while who whom why with within without your
""".split())


def _word_key(word: str) -> str:
    """A five-character stem: `waves`/`wave` and `damped`/`damping` agree."""
    w = (word or "").lower()
    for suffix in ("ations", "ation", "ings", "ing", "ed", "es", "s"):
        if len(w) > len(suffix) + 3 and w.endswith(suffix):
            w = w[:-len(suffix)]
            break
    return w[:5]


def _query_keys(question: str) -> frozenset:
    words = re.findall(r"[a-z0-9]{4,}", (question or "").lower())
    return frozenset(_word_key(w) for w in words if w not in _QUERY_STOP)


def _shares_query(text: str, title: str, keys: frozenset) -> bool:
    """Whether a source/sentence is plausibly on-topic for the question.

    A single shared stem used to admit a whole source: "Cosmic Garou versus
    Kaido" matched every cosmic-ray paper through the adjective "cosmic" and a
    MATLAB paper through the author surname "Kaido". A multi-term question now
    needs at least two of its content stems and at least a third of them; a
    one-term question still matches on that term. The rule is lexical and
    conservative: it drops noise before synthesis/publish, and an empty result
    is reported as no on-topic evidence rather than hidden behind a fallback.
    """
    if not keys:
        return True
    words = re.findall(r"[a-z0-9]{4,}", ("%s %s" % (text or "", title or "")).lower())
    hits = {_word_key(w) for w in words} & set(keys)
    if not hits:
        return False
    if len(keys) == 1:
        return True
    return len(hits) >= 2 and (len(hits) / float(len(keys))) >= 0.34


#: Tokens whose trailing period is an abbreviation, not a sentence end. The
#: list is deliberately small and lowercase; `e.g.` and `i.e.` are caught by
#: their inner period having no following space, so only the outer token needs
#: to be here.
_ABBREVIATIONS = frozenset({
    "e", "g", "i", "vs", "dr", "mr", "mrs", "ms", "prof", "fig", "figs",
    "no", "nos", "approx", "al", "etc", "st", "jr", "sr", "dept", "vol",
    "pp", "ca", "cf", "eq", "eqs", "ref", "refs", "tab", "sec", "suppl",
})


def _abbreviation_before(text: str, index: int) -> bool:
    """True when the period at ``index`` closes an abbreviation or a number."""
    if index <= 0:
        return False
    if text[index - 1].isdigit():
        # `1.2`: a decimal point, not a sentence end.
        return True
    window = text[max(0, index - 12):index]
    match = re.search(r"([A-Za-z]{1,6})$", window)
    return bool(match and match.group(1).lower() in _ABBREVIATIONS)


def _sentences(text: str) -> List[Tuple[str, int, int]]:
    """Sentences with their offsets in `text`. Offsets are the evidence span.

    A sentence ends at `.`, `!` or `?` only when the next non-space character
    starts a new one (uppercase, a quote, a bracket, a digit, or end of text).
    The earlier pattern split at every period, so a citation for "reduced
    HbA1c by 1.2 percentage points" began at "2 percentage points" — the number
    was cut in half and the span was not the sentence a reader sees. Newlines
    and blank lines remain boundaries.
    """
    body = str(text or "")
    out: List[Tuple[str, int, int]] = []
    start = 0
    index = 0
    length = len(body)

    def emit(end: int) -> None:
        nonlocal start
        raw = body[start:end]
        stripped = raw.strip()
        if stripped:
            offset = start + (len(raw) - len(raw.lstrip()))
            out.append((stripped, offset, offset + len(stripped)))
        start = end

    while index < length:
        char = body[index]
        if char == "\n":
            emit(index)
            start = index + 1
            index += 1
            continue
        if char in ".!?":
            end = index + 1
            while end < length and body[end] in ".!?":
                end += 1
            probe = end
            while probe < length and body[probe] in " \t":
                probe += 1
            boundary = (probe >= length or body[probe] in "\"'\u201c\u201d([{"
                        or body[probe].isupper() or body[probe].isdigit())
            if boundary and not _abbreviation_before(body, index):
                emit(end)
                while start < length and body[start] in " \t":
                    start += 1
                index = start
                continue
            index = end
            continue
        index += 1
    emit(length)
    return out


_TAG = re.compile(r"<[^>]{1,200}>")


def _visible_text(text: str) -> str:
    """Retrieved text as a reader sees it: tags removed, entities decoded.

    Adapters return whole HTML for some providers. A citation that displays
    `<h4>Background</h4>Although...` is not readable, and a span measured in the
    tagged string cannot be checked against the sentence a reader sees. The
    span is therefore measured in this sanitized text; the claim records
    `span_basis: "sanitized_html"` and the SHA-256 of the original when the two
    differ, so the transformation is on the record rather than silent.
    """
    raw = str(text or "")
    if "<" not in raw and "&" not in raw:
        return raw
    return html.unescape(_TAG.sub(" ", raw))


def _source_text(rec: Dict[str, Any]) -> Tuple[str, str]:
    """The richest text this record carries, and the section it came from."""
    sections = rec.get("sections") or {}
    if isinstance(sections, dict):
        for name in _SECTION_ORDER:
            value = sections.get(name)
            if isinstance(value, str) and value.strip():
                return value, name
        for name in sorted(sections):
            value = sections.get(name)
            if isinstance(value, str) and value.strip():
                return value, str(name)
    return str(rec.get("text") or ""), "full_text"


def _score_sentence(sentence: str) -> int:
    score = 0
    if _RESULT.search(sentence):
        score += 4
    if re.search(r"\d", sentence):
        score += 1
    if 80 <= len(sentence) <= 320:
        score += 2
    if sentence.lower().startswith(("background", "objective", "aim", "purpose")):
        score -= 3
    return score


def _ok_records(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    records = [r for r in (state.get("records") or []) if isinstance(r, dict)]
    by_id: Dict[str, Dict[str, Any]] = {}
    for rec in records:
        if rec.get("verdict") != "ok" or not rec.get("id"):
            continue
        # Identity merge already prevents most duplicates; a resumed run can
        # still carry the same id twice. The first record wins and the later
        # copy is not a second source.
        by_id.setdefault(str(rec["id"]), rec)
    order = [str(i) for i in (state.get("ranked_ids") or [])]
    ordered: List[Dict[str, Any]] = []
    for rid in order:
        if rid in by_id and by_id[rid] not in ordered:
            ordered.append(by_id[rid])
    for rec in by_id.values():
        if rec not in ordered:
            ordered.append(rec)
    return ordered


def _pick_findings(records: List[Dict[str, Any]], question: str = "",
                   diagnostics: Optional[Dict[str, Any]] = None
                   ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Return (findings, sources). Findings are direct quotations.

    With a question, a source (and then a sentence) must share a stem with it.
    If that would empty the evidence list, the ungated selection is used and the
    diagnostics say so: a lexical gate is allowed to filter noise, never to
    turn a run with material into a run with none.
    """
    keys = _query_keys(question)
    findings, used_sources, dropped = _select_findings(records, keys)
    gate = "off"
    if keys:
        # There is deliberately no "fallback_no_overlap": when every retrieved
        # source is about a different subject, publishing the closest-looking
        # sentences is how the final output became an aggregation of unrelated
        # papers. An empty evidence list lets the direct-model floor answer
        # honestly (or the report say none of the material addressed the
        # question), instead of presenting off-topic text as evidence.
        gate = "lexical" if findings else "no_on_topic_evidence"
    if diagnostics is not None:
        diagnostics["relevance_gate"] = gate
        diagnostics["off_topic_dropped"] = dropped
    return findings, used_sources


def _select_findings(records: List[Dict[str, Any]], keys: frozenset
                     ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], int]:
    findings: List[Dict[str, Any]] = []
    used_sources: List[Dict[str, Any]] = []
    seen_numbers: Dict[str, int] = {}
    seen_sentences: set[str] = set()
    dropped = 0
    for rec in records:
        if len(findings) >= MAX_FINDINGS:
            break
        raw_text, section = _source_text(rec)
        text = _visible_text(raw_text)
        if not text.strip():
            continue
        if not _shares_query(text, str(rec.get("title") or ""), keys):
            dropped += 1
            continue
        sanitized = text != raw_text
        source_sha = (hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
                      if sanitized else "")
        candidates = []
        for sentence, start, end in _sentences(text):
            if len(sentence) < MIN_SENTENCE or len(sentence) > MAX_SENTENCE:
                continue
            key = re.sub(r"\s+", " ", sentence.lower())
            if key in seen_sentences:
                continue
            # Relevance orders sentences inside a source; it does not drop one.
            # A trial's "adverse events in both arms" sentence is context for a
            # question that names only the drug and the endpoint, so the gate
            # that removes a whole source must not remove this sentence.
            relevant = 0 if _shares_query(sentence, "", keys) else 1
            candidates.append((relevant, _score_sentence(sentence),
                               sentence, start, end, key))
        if not candidates:
            continue
        candidates.sort(key=lambda row: (row[0], -row[1], row[3]))
        taken = 0
        for _relevant, score, sentence, start, end, key in candidates:
            if taken >= MAX_PER_SOURCE or len(findings) >= MAX_FINDINGS:
                break
            if score < 0:
                continue
            seen_sentences.add(key)
            source_id = str(rec.get("id"))
            if source_id not in seen_numbers:
                seen_numbers[source_id] = len(used_sources) + 1
                used_sources.append(rec)
            number = seen_numbers[source_id]
            retracted = rec.get("retracted") is True
            finding = {
                "claim_id": "c%04d" % (len(findings) + 1),
                "text": sentence,
                "text_span": [int(start), int(end)],
                "section": section,
                "scope": "abstract" if section == "abstract" else "full_text",
                "source_id": source_id,
                "source_number": number,
                "source_url": str(rec.get("url") or rec.get("source_url") or ""),
                "source_title": str(rec.get("title") or source_id),
                "snippet": sentence[:280],
                "verification_status": "contradicted" if retracted else "grounded",
                "contradicting_sources": [source_id] if retracted else [],
                "citation_context": "contrasting" if _CONTRARY.search(sentence)
                                    else "supporting",
                "span_basis": "sanitized_html" if sanitized else "source_text",
                "source_text_sha256": source_sha,
            }
            findings.append(finding)
            taken += 1
    return findings, used_sources, dropped


def select_claims(records: List[Dict[str, Any]], question: str = "",
                  diagnostics: Optional[Dict[str, Any]] = None
                  ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """The public entry to the extractive claim selector.

    Synthesis needs the same claims the report will publish, in the same order,
    with the same ids. Exporting the selector is how the two stay one source of
    truth; a second implementation would let the prose cite a claim the report
    does not contain.
    """
    return _pick_findings(records, question, diagnostics)


def _conflict_notes(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    notes: List[Dict[str, Any]] = []
    for conflict in (state.get("conflicts") or [])[:10]:
        if not isinstance(conflict, dict):
            continue
        # `title_mismatch` is an identity-merge decision, not a scientific
        # contradiction. Calling it one would put a scary word on a normal
        # duplicate record.
        notes.append({
            "kind": "identity" if conflict.get("reason") == "title_mismatch"
                    else "contradiction",
            "reason": str(conflict.get("reason") or "record_conflict"),
            "records": list(conflict.get("record_ids") or [])[:6],
        })
    return notes


def _is_medical_scope(state: Mapping[str, Any]) -> bool:
    """Whether the clinical evidence hierarchy wording applies to this run."""
    understanding = state.get("query_understanding")
    domain = ""
    if isinstance(understanding, Mapping):
        domain = str(understanding.get("domain") or "").lower()
    domain = domain or str(state.get("domain") or "").lower()
    category = str(state.get("category") or "").lower()
    source_types = {str(item) for item in (state.get("source_types") or [])}
    return (domain in {"biomedical", "medical", "medicine", "clinical"}
            or category in {"biomedical", "medical", "medicine", "clinical"}
            or bool(source_types & {"biomedical", "clinical_trials", "regulatory"}))


def _gaps(state: Dict[str, Any], records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    gaps: List[Dict[str, Any]] = []
    phase = str(state.get("phase") or "absent")
    if not records:
        gaps.append({"id": "no_sources", "text": "No source was retrieved for this question."})
    if state.get("failure") == "no_full_text":
        gaps.append({"id": "no_full_text",
                     "text": "Sources were found but none carried text this run could read."})
    if records and all(int(r.get("evidence_level") or 0) not in (1, 2, 3) for r in records):
        if _is_medical_scope(state):
            gaps.append({"id": "no_high_evidence",
                         "text": "No systematic review, trial, cohort or case-control record was retrieved."})
        else:
            gaps.append({"id": "no_high_evidence",
                         "text": "No high-authority or peer-reviewed source was retrieved; the findings rest on general web or community sources."})
    if phase != "completed":
        gaps.append({"id": "run_" + phase,
                     "text": "The run ended in phase '%s'%s." % (
                         phase,
                         (" (" + str(state.get("halted_reason")) + ")")
                         if state.get("halted_reason") else "")})
    if state.get("refutation") == "not_run":
        gaps.append({"id": "refutation_not_run",
                     "text": "The mandatory refutation round did not run, so absence of contrary evidence is not established."})
    retracted = [r for r in records if r.get("retracted") is True]
    if retracted:
        gaps.append({"id": "retracted_sources",
                     "text": "%d retrieved source(s) are retracted; their claims are marked contradicted."
                             % len(retracted)})
    if not gaps:
        gaps.append({"id": "none_identified",
                     "text": "No gap is identified from the artifacts this run wrote."})
    return gaps


# ── GAP-CITE-05 / GAP-CITE-11: the claim map's literature side ──────────────
# The report is extractive and offline. A citation-graph artifact, when one was
# written beside the task, adds two additive fields to every claim row:
# `citing_contexts` (the excerpts the graph provider returned for the claimed
# source) and `literature_verification` (an explicit state and, when a graph was
# read, the counts). Without the artifact the state is `unavailable` with a
# reason — the report never claims a literature check it did not perform.


def load_citation_graph(task_dir: Path | str) -> Optional[Dict[str, Any]]:
    """The citation-graph artifact beside a task, or None. Never raises."""
    try:
        data = json.loads(
            (Path(task_dir) / CITATION_GRAPH_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _graph_unavailable(reason: str) -> Dict[str, Any]:
    return {"state": "unavailable", "provider": LITERATURE_PROVIDER,
            "reason": str(reason)}


def _claim_literature(source_id: Any,
                      citation_graph: Optional[Dict[str, Any]]
                      ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """(citing_contexts, literature_verification) for one claim's source.

    `checked` is only ever returned when the graph artifact names this source,
    the paper lookup succeeded and the citing-paper read succeeded. Every other
    path is `unavailable` with the named reason. The supporting/contrasting
    counts are the same lexical rule the claim-level `citation_context` uses;
    they classify the provider's citation contexts, not the truth of the claim.
    """
    if not isinstance(citation_graph, dict) or not citation_graph:
        return [], _graph_unavailable("citation_graph_absent")
    papers = citation_graph.get("papers")
    if not isinstance(papers, dict):
        return [], _graph_unavailable("citation_graph_absent")
    entry = papers.get(str(source_id))
    if not isinstance(entry, dict):
        lowered = str(source_id or "").lower()
        entry = next((value for key, value in papers.items()
                      if str(key).lower() == lowered), None)
    if not isinstance(entry, dict):
        return [], _graph_unavailable("source_not_in_citation_graph")
    if entry.get("status") != "ok":
        return [], _graph_unavailable(
            str(entry.get("reason") or "provider_unavailable"))
    if entry.get("citing_status") != "ok":
        return [], _graph_unavailable(
            "citing_lookup_failed:" + str(entry.get("citing_reason") or "unavailable"))
    rows: List[Dict[str, Any]] = []
    citing_papers = 0
    total_contexts = 0
    supporting = 0
    contrasting = 0
    for citing in entry.get("citing_contexts") or []:
        if not isinstance(citing, dict):
            continue
        citing_papers += 1
        for context in citing.get("contexts") or []:
            text = re.sub(r"\s+", " ", str(context or "")).strip()
            if not text:
                continue
            text = text[:MAX_CLAIM_CONTEXT_CHARS]
            total_contexts += 1
            if _CONTRARY.search(text):
                contrasting += 1
            else:
                supporting += 1
            if len(rows) >= MAX_CLAIM_CITING_CONTEXTS:
                continue
            rows.append({
                "citing_paper_id": str(citing.get("paper_id") or "")[:60],
                "title": str(citing.get("title") or "")[:300],
                "context": text,
                "intents": [str(i)[:40] for i in (citing.get("intents") or [])][:6],
                "is_influential": bool(citing.get("is_influential")),
            })
    verification = {
        "state": "checked",
        "provider": LITERATURE_PROVIDER,
        "basis": "citation_contexts",
        "citing_papers": citing_papers,
        "citing_contexts": total_contexts,
        "supporting_contexts": supporting,
        "contrasting_contexts": contrasting,
        "method": "lexical_context_classification",
        "note": ("Citation contexts supplied by the graph provider; the "
                 "supporting/contrasting split is a lexical rule over those "
                 "contexts, not a truth verdict about the claim."),
    }
    graph_at = citation_graph.get("generated_at")
    if isinstance(graph_at, (int, float)) and not isinstance(graph_at, bool):
        verification["generated_at"] = float(graph_at)
    return rows, verification


# ── GAP-CITE-10: deterministic research gaps ────────────────────────────────
# A second, additive list beside `gaps`. `gaps` names run-artifact facts (no
# source, no full text, a halt); `research_gaps` names literature-level
# observations the claim map supports: disagreement between retrieved records,
# claims whose only support is retracted or abstract-only, claims no other
# retrieved record corroborates, and a missing population/outcome field on a
# record that carries the other one. Every entry is derived deterministically
# from the artifacts this run wrote; no model is asked what the literature
# "lacks".

_GAP_STOPWORDS = frozenset(
    "about above after again against also among because been before being "
    "below between both could does doing down during each from further have "
    "having here into itself more most other over same should some such than "
    "that their them then there these they this those through under until "
    "very were what when where which while with would your".split())


def _claim_terms(text: str) -> List[str]:
    """Up to three distinctive terms of a claim, in reading order. Deterministic."""
    terms: List[str] = []
    for word in re.findall(r"[a-z][a-z0-9\-]{4,}", str(text or "").lower()):
        if word in _GAP_STOPWORDS or word in terms:
            continue
        terms.append(word)
        if len(terms) >= 3:
            break
    return terms


def _gap_text(record: Dict[str, Any]) -> str:
    """One bounded, visible, lower-cased record text for the corroboration scan."""
    raw, _section = _source_text(record)
    return _visible_text(raw)[:MAX_GAP_SCAN_CHARS].lower()


def _research_gaps(state: Dict[str, Any], records: List[Dict[str, Any]],
                   findings: List[Dict[str, Any]],
                   conflicts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The bounded, deterministic `research_gaps` list. Pure."""
    gaps: List[Dict[str, Any]] = []
    seen: set = set()

    def add(kind: str, key: str, text: str, claim_ids=(),
            source_ids=()) -> None:
        marker = (kind, str(key))
        if marker in seen or len(gaps) >= MAX_RESEARCH_GAPS:
            return
        seen.add(marker)
        gaps.append({"id": kind, "kind": kind, "text": text,
                     "claim_ids": [str(c) for c in claim_ids][:6],
                     "source_ids": [str(s) for s in source_ids][:6]})

    # 1. Contradictions the identity merge recorded between retrieved records.
    for note in conflicts:
        if not isinstance(note, dict) or note.get("kind") != "contradiction":
            continue
        source_ids = list(note.get("records") or [])
        add("contradiction", ",".join(source_ids),
            "Retrieved records disagree (%s); the run did not resolve which "
            "one the literature supports." % str(note.get("reason") or "conflict"),
            source_ids=source_ids)

    retracted = {str(record.get("id")) for record in records
                 if record.get("retracted") is True}
    # 2. A claim whose only support is a retracted record.
    for finding in findings:
        if str(finding.get("source_id")) not in retracted:
            continue
        add("retracted_only_support", finding.get("claim_id"),
            "Claim %s is supported only by retracted source %s."
            % (finding.get("claim_id"), finding.get("source_id")),
            claim_ids=[finding.get("claim_id")],
            source_ids=[finding.get("source_id")])

    # 3. Support that is an abstract only.
    for finding in findings:
        if finding.get("scope") != "abstract":
            continue
        add("missing_full_text", finding.get("claim_id"),
            "Claim %s is supported by an abstract only; the full text was not "
            "retrieved." % (finding.get("claim_id"),),
            claim_ids=[finding.get("claim_id")],
            source_ids=[finding.get("source_id")])

    # 4. Population/outcome coverage, only where the record carries either
    # field: a record schema that has neither is not judged on them.
    for record in records:
        population = str(record.get("population") or "").strip()
        outcome = str(record.get("outcomes") or record.get("outcome") or "").strip()
        record_id = str(record.get("id"))
        if population and not outcome:
            add("missing_outcome_field", record_id,
                "Record %s carries a population field but no outcome field."
                % record_id, source_ids=[record_id])
        elif outcome and not population:
            add("missing_population_field", record_id,
                "Record %s carries an outcome field but no population field."
                % record_id, source_ids=[record_id])

    # 5. A claim no other retrieved record corroborates: no other record
    # contains all of the claim's distinctive terms. This is a co-occurrence
    # test over the retrieved text, not a semantic judgement.
    scanned = [(str(record.get("id")), _gap_text(record))
               for record in records[:MAX_GAP_SCAN_RECORDS]
               if str(record.get("id"))]
    for finding in findings:
        terms = _claim_terms(str(finding.get("text") or ""))
        if not terms:
            continue
        others = [source_id for source_id, text in scanned
                  if source_id != str(finding.get("source_id"))
                  and all(term in text for term in terms)]
        if others:
            continue
        add("single_source_claim", finding.get("claim_id"),
            "Claim %s has no corroborating retrieved source: no other record "
            "contains its key terms (%s)."
            % (finding.get("claim_id"), ", ".join(terms)),
            claim_ids=[finding.get("claim_id")],
            source_ids=[finding.get("source_id")])
    return gaps


_SCHOLARLY_ADAPTERS = frozenset({
    "europe_pmc", "pubmed", "openalex", "crossref", "arxiv", "biorxiv",
    "medrxiv", "huggingface_papers", "clinical_trials", "openfda",
    "semantic_scholar",
})
_COMMUNITY_HOSTS = (
    "fandom.com", "wikia.com", "reddit.com", "comicvine.gamespot.com",
    "vsbattles.com", "spacebattles.com", "gamefaqs.gamespot.com",
    "quora.com", "stackexchange.com", "instagram.com", "facebook.com",
    "twitter.com", "x.com", "youtube.com", "tiktok.com", "discord.com",
    "tumblr.com", "pinterest.com",
)
_COMMUNITY_PATH = re.compile(
    r"/(f|forums?|threads?|community|discussion|comments?)(/|$)", re.I)


def _source_kind(url: str, retrieved_by: str) -> str:
    """A reader-facing venue label: community forum is not a peer-reviewed paper."""
    match = re.match(r"https?://([^/:?#]+)", str(url or ""), re.I)
    host = (match.group(1) if match else "").lower()
    if (any(host == name or host.endswith("." + name)
            for name in _COMMUNITY_HOSTS)
            or host.startswith("forums.")
            or _COMMUNITY_PATH.search(str(url or ""))):
        return "community forum"
    if retrieved_by == "wikipedia" or host == "wikipedia.org" or host.endswith(".wikipedia.org"):
        return "encyclopedia"
    if retrieved_by in _SCHOLARLY_ADAPTERS:
        return "scholarly"
    return "web page"


def _source_row(rec: Dict[str, Any], number: int) -> Dict[str, Any]:
    url = str(rec.get("url") or rec.get("source_url") or "")
    retrieved_by = str(rec.get("retrieved_by") or "")
    return {
        "number": number,
        "source_id": str(rec.get("id")),
        "title": str(rec.get("title") or rec.get("id")),
        "url": url,
        "retrieved_by": retrieved_by,
        "source_kind": _source_kind(url, retrieved_by),
        "authors": _names(rec.get("authors")),
        # GAP-CITE-09: carried as the provider reported it, or None. A source
        # row that says 0 is a source with 0 reported citations; a source row
        # that says None is "not measured" and the drawer prints "—".
        "citation_count": _count(rec.get("citation_count")),
        "evidence_level": int(rec.get("evidence_level") or 0),
        "evidence_level_name": _EVIDENCE_NAMES.get(int(rec.get("evidence_level") or 0), "unknown"),
        "authority": rec.get("authority"),
        "retracted": rec.get("retracted"),
        "preprint": bool(rec.get("preprint", False)),
        "section_used": str(rec.get("_section_used") or ""),
    }


def _count(value: Any) -> Optional[int]:
    """A reported citation count, or None. Never turns "absent" into 0."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _names(value: Any) -> List[str]:
    """Author names, deduplicated and bounded; [] when none were reported."""
    if not isinstance(value, (list, tuple)):
        return []
    out: List[str] = []
    for name in value:
        text = re.sub(r"\s+", " ", str(name or "")).strip()[:120]
        if text and text not in out:
            out.append(text)
    return out[:6]


def _http_url(value: Any) -> str:
    """A URL only when the record already carried a well-formed http(s) one."""
    text = str(value or "").strip()
    if not text:
        return ""
    parsed = re.match(r"https?://[^\s]+$", text)
    return text[:400] if parsed else ""


#: GAP-UI-05: the prefab card's exact key set. A card is a projection, never a
#: raw record: adding a field to the session does not leak it onto the card.
CARD_KEYS = ("number", "source_id", "title", "authors", "source",
             "verification", "url", "evidence_level", "citation_count")
MAX_CARDS = 40
MAX_CARD_AUTHORS = 3


def cards(report_or_state: Dict[str, Any], limit: int = MAX_CARDS) -> List[Dict[str, Any]]:
    """The prefab paper cards for a report (or a session state).

    A bounded projection over the source rows and the claim map: title, up to
    three authors, the adapter that retrieved it, the claim verification state,
    the URL and the reported citation count. No `text`, no `sections`, no
    `identifiers` — a caller that wants the record reads the evidence route.
    """
    report = report_or_state or {}
    if not (isinstance(report.get("sources"), list)
            and isinstance(report.get("claim_source_map"), list)):
        report = build_report(report if isinstance(report, dict) else {})
    verdicts: Dict[Any, List[str]] = {}
    for claim in report.get("claim_source_map") or []:
        if not isinstance(claim, dict):
            continue
        verdicts.setdefault(claim.get("source_number"), []).append(
            str(claim.get("verification_status") or "unverified"))
    try:
        wanted = max(0, min(int(limit), MAX_CARDS))
    except (TypeError, ValueError):
        wanted = MAX_CARDS
    rows: List[Dict[str, Any]] = []
    for row in (report.get("sources") or [])[:wanted]:
        if not isinstance(row, dict):
            continue
        states = verdicts.get(row.get("number")) or []
        verification = ("contradicted" if "contradicted" in states
                        else ("grounded" if states else "unverified"))
        rows.append({
            "number": row.get("number"),
            "source_id": str(row.get("source_id") or "")[:300],
            "title": str(row.get("title") or "")[:160],
            "authors": _names(row.get("authors"))[:MAX_CARD_AUTHORS],
            "source": str(row.get("retrieved_by") or "")[:80],
            "verification": verification,
            "url": _http_url(row.get("url")),
            "evidence_level": int(row.get("evidence_level") or 0),
            "citation_count": _count(row.get("citation_count")),
        })
    return rows



def build_report(state: Dict[str, Any], output_format: str = "prose",
                 citation_graph: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Build the report and its provenance from a session state. Pure.

    `citation_graph` is the optional artifact `adverge/references/s2_client.py`
    writes beside a task. When it is absent (the default) every claim row says
    `literature_verification.state == "unavailable"` with the reason; when it
    is present the rows whose source it covers are `checked` and carry the
    provider's bounded citing contexts.
    """
    question = str(state.get("question") or "").strip() or "Untitled question"
    records = _ok_records(state)
    relevance: Dict[str, Any] = {}
    findings, sources_used = _pick_findings(records, question, relevance)
    graph = citation_graph if isinstance(citation_graph, dict) else None
    for finding in findings:
        contexts, verification = _claim_literature(
            finding.get("source_id"), graph)
        finding["citing_contexts"] = contexts
        finding["literature_verification"] = verification
    sources = [_source_row(rec, i + 1) for i, rec in enumerate(sources_used)]
    counts = {
        "sources_retrieved": len(records),
        "sources_cited": len(sources),
        "claims": len(findings),
        "grounded": sum(1 for f in findings if f["verification_status"] == "grounded"),
        "contradicted": sum(1 for f in findings if f["verification_status"] == "contradicted"),
        "unverified": sum(1 for f in findings if f["verification_status"] == "unverified"),
    }
    counts.update(relevance)
    gaps = _gaps(state, records)
    conflicts = _conflict_notes(state)
    research_gaps = _research_gaps(state, records, findings, conflicts)
    synth_state = state.get("synthesis") if isinstance(state.get("synthesis"), dict) else {}
    synthesis = _synthesis_block(synth_state, findings)
    if synthesis["status"] == "ok":
        method = "synthesis"
        method_note = (
            "A model wrote the answer from the numbered claims only. Every "
            "paragraph cites the claims it uses; a paragraph with an invented "
            "citation or number was dropped. The verbatim evidence list follows.")
        entail = synthesis.get("entailment") or {}
        if entail.get("status") == "ok" and int(entail.get("checked") or 0):
            method_note += (
                " A second model checked every paragraph against its cited "
                "claims and dropped %d paragraph(s) it judged not entailed."
                % int(entail.get("not_entailed") or 0))
    elif synthesis["status"] == "fallback":
        method = "extractive"
        if not findings and relevance.get("relevance_gate") == "no_on_topic_evidence":
            method_note = (
                "No synthesis answer was accepted (%s). No on-topic claim "
                "survived the question relevance gate (%d off-topic source(s) "
                "dropped); no answer text was invented."
                % (synthesis.get("reason") or "model unavailable",
                   int(relevance.get("off_topic_dropped") or 0)))
        else:
            method_note = ("No synthesis answer was accepted (%s). Every finding is "
                           "a sentence from a retrieved source." % (synthesis.get("reason") or "model unavailable"))
    elif synthesis["status"] == "disabled":
        method = "extractive"
        method_note = ("Synthesis is disabled in configuration. Every finding is "
                       "a sentence from a retrieved source.")
    else:
        method = "extractive"
        method_note = ("No synthesis model was run, so no claim is paraphrased. "
                       "Every finding is a sentence from a retrieved source.")
    dropped_sources = int(relevance.get("off_topic_dropped") or 0)
    if findings and dropped_sources:
        method_note += (" %d off-topic source(s) were pruned by the question "
                        "relevance gate before publishing." % dropped_sources)
    counts["synthesis_paragraphs"] = synthesis.get("paragraphs", 0)
    counts["synthesis_blocks"] = synthesis.get("blocks", 0)
    counts["synthesis_dropped"] = (synthesis.get("validation") or {}).get("dropped", 0)
    counts["synthesis_entailment_dropped"] = int(
        (synthesis.get("entailment") or {}).get("not_entailed") or 0)
    counts["synthesis_cost_usd"] = (synthesis.get("cost") or {}).get("cost_usd")
    warnings: List[str] = []
    if relevance.get("relevance_gate") == "no_on_topic_evidence":
        warnings.append("no_on_topic_evidence")
    if dropped_sources:
        warnings.append("off_topic_sources_pruned")
    if synthesis.get("status") == "fallback":
        warnings.append("synthesis_fallback:" + str(synthesis.get("reason") or "unknown"))
    convergence = {
        "policy": "prune-off-topic-then-ground-or-fallback",
        "relevance_gate": relevance.get("relevance_gate") or "off",
        "off_topic_dropped": dropped_sources,
        "on_topic_sources": len(sources),
        "synthesis_status": synthesis.get("status") or "none",
        "warnings": warnings,
    }
    report = {
        "schema_version": SCHEMA_VERSION,
        "task_id": str(state.get("task_id") or ""),
        "question": question,
        "category": str(state.get("category") or "general"),
        "phase": str(state.get("phase") or "absent"),
        "halted_reason": state.get("halted_reason"),
        "generated_at": time.time(),
        "output_format": output_format if output_format in ("prose", "table", "both") else "prose",
        "method": method,
        "method_note": method_note,
        "claim_source_map": findings,
        "sources": sources,
        "conflicts": conflicts,
        "gaps": gaps,
        # GAP-CITE-10: additive; `gaps` above is unchanged.
        "research_gaps": research_gaps,
        "synthesis": synthesis,
        "counts": counts,
        # The smell test: what was pruned, and whether the final answer is
        # grounded/written or a named fallback. A consumer can refuse to show
        # an answer whose warnings contain no_on_topic_evidence.
        "convergence": convergence,
        # RES-10: the declared sub-questions travel with the report so the
        # necessity block can ask whether any finding answers one.
        "sub_questions": [{"id": str(row.get("id") or ""),
                           "question": str(row.get("question") or "")}
                          for row in (state.get("sub_questions") or [])
                          if isinstance(row, Mapping)],
    }
    if isinstance(state.get("paper_guidance"), Mapping) and state.get("paper_guidance"):
        report["paper_guidance"] = state["paper_guidance"]
    from .report_necessity import measure as _necessity, summary_line
    # Reported only: nothing here removes a finding (INV-RES-22), and an orphan is
    # a finding nothing cites, not a finding that is wrong (INV-RES-23).
    report["necessity"] = _necessity(report)
    report["necessity_line"] = summary_line(report["necessity"])
    report["markdown"] = render_markdown(report)
    return report


def _synthesis_block(state: Mapping[str, Any],
                     findings: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """The report-facing synthesis, with claim ids mapped to source numbers."""
    by_claim = {str(f.get("claim_id")): f for f in findings}
    sections: List[Dict[str, Any]] = []
    paragraphs = 0
    blocks = 0
    for section in state.get("sections") or []:
        if not isinstance(section, Mapping):
            continue
        rows: List[Dict[str, Any]] = []
        for para in section.get("paragraphs") or []:
            if not isinstance(para, Mapping):
                continue
            ids = [str(item) for item in (para.get("citations") or [])]
            numbers = sorted({int(by_claim[item]["source_number"])
                              for item in ids if item in by_claim})
            if not numbers:
                continue
            rows.append({"text": str(para.get("text") or ""),
                         "citations": ids,
                         "source_numbers": numbers})
            paragraphs += 1
        block_rows: List[Dict[str, Any]] = []
        for raw_block in section.get("blocks") or []:
            if not isinstance(raw_block, Mapping):
                continue
            kind = str(raw_block.get("type") or "").strip().lower()
            if kind not in ("chart", "mermaid", "stats", "timeline"):
                continue
            ids = [str(item) for item in (raw_block.get("citations") or [])
                   if isinstance(item, str)]
            ids = list(dict.fromkeys(ids))
            # Every accepted block must still resolve to a published claim.
            # A legacy/foreign state that names an unknown claim is dropped
            # here rather than leaking an ungrounded figure into the reader.
            if not ids or any(item not in by_claim for item in ids):
                continue
            numbers = sorted({int(by_claim[item]["source_number"])
                              for item in ids})
            if not numbers:
                continue
            row: Dict[str, Any] = {"type": kind, "citations": ids,
                                   "source_numbers": numbers}
            if kind == "mermaid":
                text = str(raw_block.get("text") or "").strip()
                if not text:
                    continue
                row["text"] = text
            elif kind == "chart":
                spec = raw_block.get("spec")
                if not isinstance(spec, Mapping) or not spec:
                    continue
                row["spec"] = dict(spec)
            else:
                items = raw_block.get("items")
                if not isinstance(items, list) or not items:
                    continue
                row["items"] = list(items)
            block_rows.append(row)
            blocks += 1
        if rows or block_rows:
            entry: Dict[str, Any] = {
                "heading": str(section.get("heading") or "Answer"),
                "paragraphs": rows}
            if block_rows:
                entry["blocks"] = block_rows
            sections.append(entry)
    return {
        "status": str(state.get("status") or "skipped"),
        "reason": str(state.get("reason") or ""),
        "provider_id": str(state.get("provider_id") or ""),
        "model": str(state.get("model") or ""),
        "sections": sections,
        "uncertainties": [str(item) for item in (state.get("uncertainties") or [])][:6],
        "validation": state.get("validation") or {},
        "entailment": state.get("entailment") or {},
        "cost": state.get("cost") or {},
        "usage": state.get("usage") or {},
        "duration_ms": int(state.get("duration_ms") or 0),
        "claims": int(state.get("claims") or 0),
        "paragraphs": paragraphs,
        "blocks": blocks,
        "generated_at": state.get("generated_at"),
    }


def _md_escape(text: str) -> str:
    return str(text or "").replace("|", "\\|").replace("\n", " ").strip()


_CLAIM_MARK = re.compile(r"\[(c\d{4})\]")


def _synthesis_markdown(synthesis: Mapping[str, Any]) -> List[str]:
    """Render the grounded answer. Citations become source numbers."""
    lines: List[str] = []
    status = synthesis.get("status")
    if status != "ok":
        return lines
    lines.append("## Answer")
    lines.append("")
    for section in synthesis.get("sections") or []:
        heading = str(section.get("heading") or "").strip()
        if heading and heading.lower() != "answer":
            lines.append("### " + _md_escape(heading))
            lines.append("")
        for para in section.get("paragraphs") or []:
            numbers = [int(n) for n in para.get("source_numbers") or []]
            text = html.escape(str(para.get("text") or ""), quote=False)
            text = _CLAIM_MARK.sub("", text)
            # A marker removed from "factors [c0004], but" leaves "factors , but".
            text = re.sub(r"\s+([.,;:!?])", r"\1", text)
            text = re.sub(r"\s{2,}", " ", text).strip()
            if numbers:
                text += " " + "".join("[%d]" % n for n in numbers)
            lines.append(text)
            lines.append("")
        for block in section.get("blocks") or []:
            kind = str(block.get("type") or "").lower()
            numbers = [int(n) for n in block.get("source_numbers") or []]
            if kind == "mermaid":
                lines.extend(["```mermaid", str(block.get("text") or ""), "```", ""])
            elif kind == "chart":
                lines.extend(["```chart",
                              json.dumps(block.get("spec") or {}, ensure_ascii=False),
                              "```", ""])
            elif kind == "stats":
                lines.extend(["```stats",
                              json.dumps(block.get("items") or [], ensure_ascii=False),
                              "```", ""])
            elif kind == "timeline":
                lines.extend(["```timeline",
                              json.dumps(block.get("items") or [], ensure_ascii=False),
                              "```", ""])
            if numbers:
                lines.append(" ".join("[%d]" % n for n in numbers))
                lines.append("")
    uncertainties = synthesis.get("uncertainties") or []
    if uncertainties:
        lines.append("### What the claims do not settle")
        lines.append("")
        for item in uncertainties:
            lines.append("- " + html.escape(str(item), quote=False))
        lines.append("")
    entail = synthesis.get("entailment") or {}
    if entail.get("status") == "ok" and int(entail.get("checked") or 0):
        lines.append("_Model-written from the numbered claims; a paragraph with "
                     "an invented citation or number, or one a second model "
                     "judged not entailed, was dropped._")
    else:
        lines.append("_Model-written from the numbered claims; a paragraph with "
                     "an invented citation or number was dropped._")
    lines.append("")
    return lines


def render_markdown(report: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append("# " + _md_escape(report["question"]))
    lines.append("")
    lines.append("_%s_  " % report["method_note"])
    lines.append("_Run `%s` · phase `%s` · %d source(s) cited._" % (
        report.get("task_id") or "-", report.get("phase") or "-",
        report["counts"]["sources_cited"]))
    lines.append("")
    # RES-02: three states as rates, because a count cannot be compared between
    # two runs of different size. `unverified` is the abstention and is shown as
    # a rate of its own; no credit is applied here — that is an eval function
    # (`eval_rigor.credited_score`) and never a runtime reward.
    from .eval_rigor import claim_state_rates
    rates = claim_state_rates({"counts": report["counts"]})
    if rates.get("n"):
        lines.append("_Claims: %d · grounded %.2f · contradicted %.2f · "
                     "unverified %.2f._  "
                     % (rates["n"], rates["grounded"], rates["contradicted"],
                        rates["unverified"]))
        lines.append("")
    lines.extend(_synthesis_markdown(report.get("synthesis") or {}))
    lines.append("## What the sources say")
    lines.append("")
    if not report["claim_source_map"]:
        if report.get("counts", {}).get("relevance_gate") == "no_on_topic_evidence":
            lines.append(
                "No on-topic claim survived the question relevance gate (%d "
                "off-topic source(s) dropped). The gaps below say why."
                % int(report.get("counts", {}).get("off_topic_dropped") or 0))
        else:
            lines.append("No extractable finding was produced. The gaps below say why.")
    for finding in report["claim_source_map"]:
        marker = "[%d]" % finding["source_number"]
        note = ""
        if finding["verification_status"] == "contradicted":
            note = " **(retracted source)**"
        elif finding["scope"] == "abstract":
            note = " _(abstract only)_"
        lines.append("- %s %s%s" % (_md_escape(finding["text"]), marker, note))
    lines.append("")
    if report["output_format"] in ("table", "both"):
        lines.append("## Extracted table")
        lines.append("")
        lines.append("| Claim | Source | Evidence level | Retracted | Verification |")
        lines.append("|---|---|---|---|---|")
        by_number = {s["number"]: s for s in report["sources"]}
        for f in report["claim_source_map"]:
            src = by_number.get(f["source_number"], {})
            lines.append("| %s | [%d] %s | %s | %s | %s |" % (
                _md_escape(f["text"]),
                f["source_number"], _md_escape(src.get("title", "")),
                _md_escape(src.get("evidence_level_name", "unknown")),
                "yes" if src.get("retracted") is True else "no",
                f["verification_status"]))
        lines.append("")
    lines.append("## Contradictions and limits")
    lines.append("")
    # `identity` rows are duplicate-record merge decisions, not contradictory
    # evidence. They belong in the run's diagnostics, not in the answer a reader
    # saves or prints.
    rows = [c for c in report["conflicts"] if c.get("kind") != "identity"]
    if rows:
        for conflict in rows:
            lines.append("- %s: %s (%s)" % (
                conflict["kind"], _md_escape(conflict["reason"]),
                ", ".join(_md_escape(r) for r in conflict["records"][:3]) or "-"))
    else:
        lines.append("- No contradictory evidence was recorded this run.")
    lines.append("")
    lines.append("## Gaps")
    lines.append("")
    for gap in report["gaps"]:
        lines.append("- **%s** — %s" % (gap["id"], _md_escape(gap["text"])))
    lines.append("")
    lines.append("## Research gaps")
    lines.append("")
    research_gaps = report.get("research_gaps") or []
    if not research_gaps:
        lines.append("- None identified from the claim map.")
    # One line per gap kind. Ten `missing_full_text` rows for ten claims is the
    # same fact ten times; the count is the fact a reader can act on.
    seen_gaps = []
    counts = {}
    for gap in research_gaps:
        key = str(gap.get("id") or "")
        if key not in counts:
            seen_gaps.append(gap)
            counts[key] = 0
        counts[key] += 1
    for gap in seen_gaps:
        key = str(gap.get("id") or "")
        suffix = ""
        if counts[key] > 1:
            same = [row for row in research_gaps if str(row.get("id") or "") == key]
            claim_ids = []
            for row in same:
                for claim_id in (row.get("claim_ids") or []):
                    value = str(claim_id)
                    if value and value not in claim_ids:
                        claim_ids.append(value)
            if claim_ids:
                suffix = " — claims: " + ", ".join(claim_ids[:8])
                if len(claim_ids) > 8:
                    suffix += ", …"
            else:
                suffix = " (%d claims)" % counts[key]
        lines.append("- **%s** — %s%s" % (key, _md_escape(gap["text"]), suffix))
    lines.append("")
    lines.append("## Sources")
    lines.append("")
    if not report["sources"]:
        lines.append("_None._")
    for src in report["sources"]:
        url = src.get("url") or ""
        link = " — " + url if url else ""
        level = src.get("evidence_level_name") or "unknown"
        kind = str(src.get("source_kind") or "")
        if kind == "scholarly" and level != "unknown":
            venue = level + " · scholarly"
        elif kind and level == "unknown":
            venue = kind
        elif kind and kind not in ("web page", "scholarly"):
            venue = level + " · " + kind
        else:
            venue = level
        authority = src.get("authority")
        authority_text = ("%d/4" % authority) if isinstance(authority, int) else "unknown"
        lines.append("[%d] %s%s · %s · authority %s" % (
            src["number"], _md_escape(src["title"]), link, venue, authority_text))
    lines.append("")
    try:
        from adverge.research import paper_guidance as _paper_guidance
        block = _paper_guidance.render_markdown(report.get("paper_guidance"))
        if block:
            lines.append(block)
    except Exception:  # noqa: BLE001 - an optional section never breaks a report
        pass
    if report.get("necessity_line"):
        lines.append("## Method and diagnostics")
        lines.append("")
        lines.append("- " + str(report["necessity_line"]))
        lines.append("")
    return "\n".join(lines) + "\n"


def _atomic_write(path: Path, text: str) -> None:
    from adverge.storage import atomic as _storage_atomic

    _storage_atomic.atomic_write_text(path, text)


def _attribution_markdown(attribution: Dict[str, Any]) -> str:
    """One block for the reading surface, or the reason it is absent."""
    if not attribution.get("attribution_ready"):
        return ("## Where the evidence came from\n\n"
                "Not measured: %s. A comparison against an arm that produced no\n"
                "report is not evidence.\n" % (attribution.get("reason") or "unknown"))
    return ("## Where the evidence came from\n\n"
            "The same request was run a second time with every evidence source\n"
            "disabled. %s finding(s) with retrieval, %s without; the evidence is\n"
            "responsible for %s of them, and both arms produced %s.\n"
            % (attribution.get("n_on"), attribution.get("without_retrieval"),
               attribution.get("only_on"), attribution.get("shared")))


def _ambiguity_markdown(document: Dict[str, Any],
                        understanding: Optional[Mapping[str, Any]] = None) -> str:
    """`How this request was read`: what it left unstated, and what that changed."""
    from .request import ambiguities as _ambiguities
    gaps = _ambiguities(document, understanding)
    if not gaps:
        return ""
    lines = ["## How this request was read", "",
             "The request left %d thing(s) unstated. Each is disclosed rather than "
             "silently resolved:" % len(gaps), ""]
    for gap in gaps:
        if gap["state"] == "resolved_by_plan":
            mark = " (resolved by the approved plan)"
        elif gap["state"] == "resolved_by_understanding":
            mark = " (resolved by query understanding)"
        else:
            mark = ""
        lines.append("- `%s` — %s%s" % (gap["code"], gap["consequence"], mark))
    lines.append("")
    return "\n".join(lines)


def _paper_grounding_markdown(gate: Mapping[str, Any]) -> str:
    """One compact, honest block for the M1-M6 paper gate."""
    measures = gate.get("measures") if isinstance(gate.get("measures"), Mapping) else {}
    bits = []
    for key in ("M1", "M2", "M3", "M4", "M5", "M6"):
        value = measures.get(key)
        bits.append("%s=%s" % (key, "not_computed" if value is None else value))
    lines = ["## Paper grounding", "",
             "- **status** — %s" % str(gate.get("status") or "failed"),
             "- **measures** — " + ", ".join(bits)]
    reasons = [str(item) for item in (gate.get("reasons") or []) if str(item).strip()]
    if reasons:
        lines.append("- **reasons** — " + "; ".join(reasons))
    if gate.get("draft_source"):
        lines.append("- **scope** — %s (artifact %s)" % (
            str(gate.get("draft_source")),
            str(gate.get("artifact_type") or "scientific_paper")))
    lines.append("")
    return "\n".join(lines)


def _adjudication_markdown(summary: Dict[str, Any]) -> str:
    """The reversal block: what the gate said, what a review concluded, and on what basis."""
    if not summary.get("reversed"):
        return ""
    lines = ["## Verdicts a review changed", "",
             "%d claim(s) were adjudicated and %d moved. The gate's own counts above "
             "are unchanged: this is an overlay on them, not a rewrite."
             % (summary.get("claims_touched", 0), summary.get("reversed", 0)), ""]
    for row in summary.get("rows") or []:
        lines.append("- `%s` %s → %s (%s; reviewed by %s)"
                     % (row["claim_id"], row["from"], row["to"], row["basis"],
                        " and ".join(str(name) for name in row["checkers"])))
    lines.append("")
    return "\n".join(lines)


def write_report(task_dir: Path | str, state: Dict[str, Any],
                 output_format: str = "prose",
                 citation_graph: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Build and persist every report artifact. Returns the structured report.

    The citation-graph artifact beside the task is read when the caller does not
    pass one, so a report rebuilt by `ensure_report` keeps the literature
    fields the artifact carries. No network call happens here.
    """
    task_dir = Path(task_dir)
    task_dir.mkdir(parents=True, exist_ok=True)
    if citation_graph is None:
        citation_graph = load_citation_graph(task_dir)
    report = build_report(state, output_format, citation_graph)
    # RES-01: the retrieval-off pair, when this run produced one. Read from the
    # artifact rather than passed in, so a report rebuilt by `ensure_report`
    # keeps the attribution the run recorded.
    from .ablation import attribution_for
    attribution = attribution_for(task_dir)
    if attribution is not None:
        report["retrieval_attribution"] = attribution
        report["markdown"] = (report["markdown"].rstrip() + "\n\n"
                              + _attribution_markdown(attribution))
    # RES-07: record this arm so a comparison can be made, and render the delta when
    # one has already been computed for this task. The record is this task's own
    # file; a neutral arm's verdicts are never written here (INV-RES-19).
    try:
        from .framing import attribution_for, record_arm, render as _render_framing
        state_doc = state if isinstance(state, Mapping) else {}
        record_arm(task_dir, state_doc.get("framing") or "neutral",
                   state_doc.get("question") or report.get("question") or "",
                   state_doc.get("queries") or [],
                   (report.get("counts") or {}).get("grounded"),
                   prompt="",
                   refused=state_doc.get("framing_refused"))
        report["framing"] = str(state_doc.get("framing") or "neutral")
        if state_doc.get("framing_refused"):
            report["framing_refused"] = state_doc["framing_refused"]
        pair = attribution_for(task_dir)
        if pair is not None:
            report["framing_delta"] = pair.get("framing_delta")
            report["framing_pair"] = pair
            block = _render_framing(pair)
            if block:
                report["markdown"] = report["markdown"].rstrip() + "\n\n" + block
    except Exception:
        pass

    # RES-11: a confirmed finding becomes a step the next round can read instead of
    # re-deriving. Append-only and best-effort: a ledger fault must not fail a report.
    try:
        from ..knowledge.verified_steps import harvest
        harvested = harvest(type("S", (), {"task_dir": task_dir})(),
                            report.get("claim_source_map") or [])
        if harvested:
            report["necessity"] = report.get("necessity") or {}
            report["verified_steps_written"] = harvested
    except Exception:
        pass

    # RES-06: an underspecified request is disclosed, never completed by a default
    # the reader cannot see. The block is rendered from the request the run read.
    from .request import read as _read_request
    from .request import request_path as _request_path
    request_document = {}
    if _request_path(task_dir).is_file():
        try:
            request_document = _read_request(task_dir)
        except Exception:
            request_document = {}
    understanding = (state.get("query_understanding")
                     if isinstance(state.get("query_understanding"), Mapping) else {})
    ambiguity_block = (_ambiguity_markdown(request_document, understanding)
                       if request_document else "")
    if ambiguity_block:
        from .request import ambiguities as _ambiguities
        report["ambiguities"] = _ambiguities(request_document, understanding)
        report["markdown"] = report["markdown"].rstrip() + "\n\n" + ambiguity_block

    # RES-04: a verification verdict is a claim too. The overlay never overwrites
    # what the gate said (INV-RES-13): it adds the adjudicated verdict beside it,
    # so a reader sees both and the counts keep describing the gate.
    from .adjudication import overlay as _adjudication_overlay
    from .adjudication import summary as _adjudication_summary
    latest = _adjudication_overlay(task_dir)
    if latest:
        for claim in report["claim_source_map"]:
            row = latest.get(str(claim.get("claim_id")))
            if not row:
                continue
            claim["adjudicated_verdict"] = row.get("verdict")
            claim["adjudicated_from"] = row.get("from")
            claim["adjudicated_basis"] = row.get("basis")
            claim["adjudicators"] = [row.get("checker"), row.get("second_checker")]
            # the span basis and source SHA stay: a reversal must be re-checkable
            claim["adjudicated_evidence_sha"] = row.get("evidence_sha")
        report["adjudication"] = _adjudication_summary(task_dir)
        report["markdown"] = (report["markdown"].rstrip() + "\n\n"
                              + _adjudication_markdown(report["adjudication"]))
        # RES-11 / INV-RES-26, wired: a reversal invalidates the ledger steps that
        # rest on the reversed claim, transitively and without deleting the row. The
        # invariant existed before this call did, which made it a claim about a
        # function nobody ran.
        try:
            from ..knowledge import verified_steps as _steps
            reversed_claims = {
                str(row.get("claim_id"))
                for row in latest.values()
                if str(row.get("verdict")) != str(row.get("from"))
                and str(row.get("verdict")) != "grounded"}
            invalidated = []
            for entry in _steps.current(_steps.read(task_dir)):
                if str(entry.get("state") or "confirmed") != "confirmed":
                    continue
                carriers = {str(c) for c in (entry.get("claim_ids") or [])}
                hit = sorted(carriers & reversed_claims)
                if hit:
                    _steps.invalidate(task_dir, str(entry.get("step_id")),
                                      reason="reversal:" + ",".join(hit))
                    invalidated.append(str(entry.get("step_id")))
            if invalidated:
                report["verified_steps_invalidated"] = invalidated
        except Exception:
            pass
    try:
        from ..paper import readiness as _paper_readiness
        report["paper_grounding"] = _paper_readiness.evaluate(report, state)
    except Exception as exc:  # noqa: BLE001 - record the gate error, never pass
        report["paper_grounding"] = {
            "ran": False, "status": "failed", "non_blocking": False,
            "measures": {}, "paper_ready": False,
            "reasons": ["paper_gate_error:" + type(exc).__name__],
        }
    if report["paper_grounding"].get("ran"):
        report["markdown"] = (report["markdown"].rstrip() + "\n\n"
                              + _paper_grounding_markdown(report["paper_grounding"]))

    claims = {
        "schema_version": SCHEMA_VERSION,
        "task_id": report["task_id"],
        "claim_source_map": report["claim_source_map"],
        "counts": report["counts"],
        "generated_at": report["generated_at"],
    }
    verification = {
        "schema_version": SCHEMA_VERSION,
        "task_id": report["task_id"],
        "question": report["question"],
        "generated_at": report["generated_at"],
        "claim_source_map": report["claim_source_map"],
        "sources": report["sources"],
        "gaps": report["gaps"],
        "research_gaps": report["research_gaps"],
        "conflicts": report["conflicts"],
        "counts": report["counts"],
        "method": report["method"],
        "method_note": report["method_note"],
    }
    if attribution is not None:
        verification["retrieval_attribution"] = attribution
    if report.get("paper_grounding"):
        verification["paper_grounding"] = report["paper_grounding"]
    if report.get("paper_guidance"):
        verification["paper_guidance"] = report["paper_guidance"]
    from adverge.storage import generations as _generations

    task_dir = Path(task_dir)
    # One atomic generation commit replaces four separate file replacements:
    # data files land first in an immutable generation, then a single pointer
    # becomes authoritative. The compatibility files are mirrored afterwards.
    manifest = _generations.commit_generation(
        task_dir,
        {
            "report.md": report["markdown"],
            "report.json": json.dumps(report, indent=2),
            "claims.json": json.dumps(claims, indent=2),
            "verification_result.json": json.dumps(verification, indent=2),
        },
        kind="report",
        task_id=str(report.get("task_id") or task_dir.name),
        extra={"counts": report.get("counts") or {},
               "generated_at": report.get("generated_at")},
    )
    try:
        from adverge.storage import index as _index
        _index.record_generation(task_dir, manifest, state=state, report=report)
    except Exception:
        pass
    state["report_path"] = str(task_dir / "report.md")
    state["claims_path"] = str(task_dir / "claims.json")
    state["verification_path"] = str(task_dir / "verification_result.json")
    state["report_generation"] = manifest.get("generation", "")
    state["report_generated_at"] = report["generated_at"]
    state["report_counts"] = report["counts"]
    return report


def enrich_report(task_dir: Path | str) -> Optional[Dict[str, Any]]:
    """Rebuild a task's report from its session state and its citation graph.

    The one caller that needs this is the citation-graph route: it writes the
    graph artifact beside a task, and the claim map only carries the literature
    fields once the report is rebuilt. A task with no readable session is left
    alone (None); a report write failure raises to the caller as always.
    """
    task_dir = Path(task_dir)
    graph = load_citation_graph(task_dir)
    if graph is None:
        return None
    try:
        state = json.loads(
            (task_dir / "research_session.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(state, dict):
        return None
    return write_report(task_dir, state,
                        state.get("output_format", "prose"),
                        citation_graph=graph)


def ensure_report(task_dir: Path | str,
                  output_format: str = "prose") -> Optional[Dict[str, Any]]:
    """The report on disk, or one built from the session and written.

    A task created before this Part has no `report.json`. Its evidence is still
    on disk, so the first read builds the report rather than answering "none";
    that is the difference between an old run being readable and being lost.
    """
    report = load_report(task_dir)
    if report is not None:
        return report
    state_path = Path(task_dir) / "research_session.json"
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(state, dict):
        return None
    if str(state.get("phase") or "") in LIVE_PHASES:
        # A live run has not produced its report. Building one here would make
        # the reader the author of a document the loop is about to replace, and
        # the route's 404 (`no_report`) is the answer the workbench already
        # renders as "No report yet."
        return None
    return write_report(task_dir, state,
                        state.get("output_format", output_format))


def load_report(task_dir: Path | str) -> Optional[Dict[str, Any]]:
    try:
        from adverge.storage import cache as _cache
        data = _cache.get_cache().get_json(task_dir, "report.json", kind="report")
    except Exception:
        data = None
    if not isinstance(data, dict):
        # Fall back to a direct legacy read if the cache/storage layer failed.
        try:
            data = json.loads((Path(task_dir) / "report.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
    return data if isinstance(data, dict) else None


def load_claims(task_dir: Path | str) -> List[Dict[str, Any]]:
    report = load_report(task_dir)
    return list((report or {}).get("claim_source_map") or [])


def find_claim(task_dir: Path | str, claim_id: str) -> Optional[Dict[str, Any]]:
    wanted = str(claim_id or "").strip()
    for claim in load_claims(task_dir):
        if claim.get("claim_id") == wanted:
            return claim
    # A one-based index is accepted too, because the CLI's `--claim <n>` is
    # typed by a person reading the numbered list.
    if wanted.isdigit():
        index = int(wanted) - 1
        claims = load_claims(task_dir)
        if 0 <= index < len(claims):
            return claims[index]
    return None


def _pdf_escape(text: str) -> str:
    out = []
    for ch in str(text):
        if ch in "()\\":
            out.append("\\" + ch)
        elif 32 <= ord(ch) <= 126 or 160 <= ord(ch) <= 255 or ch in "\t":
            out.append(ch)
        else:
            out.append("?")
    return "".join(out)


def export_pdf(markdown: str, path: Path | str) -> Path:
    """A small, valid PDF of the report.

    This is deliberately a plain text PDF: Helvetica, 10 pt, 50 lines per page.
    It preserves every citation because it prints the markdown text, and it
    makes no layout claim the renderer cannot keep. A media-rich export is a
    separate feature with a separate dependency; this one has none.
    """
    path = Path(path)
    lines: List[str] = []
    for raw in str(markdown).splitlines():
        if not raw:
            lines.append("")
            continue
        for chunk in re.findall(r".{1,92}(?:\s+|$)", raw) or [raw]:
            lines.append(chunk.rstrip())
    pages = [lines[i:i + 50] for i in range(0, max(1, len(lines)), 50)]
    objects: List[bytes] = []

    def add(obj: bytes) -> int:
        objects.append(obj)
        return len(objects)

    font_id = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    page_ids: List[int] = []
    content_ids: List[int] = []
    for page_lines in pages:
        body = ["BT", "/F1 10 Tf", "50 790 Td", "14 TL"]
        for line in page_lines:
            body.append("(%s) Tj T*" % _pdf_escape(line))
        body.append("ET")
        stream = "\n".join(body).encode("latin-1", "replace")
        content_ids.append(add(b"<< /Length %d >>\nstream\n" % len(stream)
                               + stream + b"\nendstream"))
    page_ids = []
    pages_id_placeholder = len(objects) + len(pages) + 1
    for content_id in content_ids:
        page_ids.append(add(
            ("<< /Type /Page /Parent %d 0 R /MediaBox [0 0 595 842] "
             "/Resources << /Font << /F1 %d 0 R >> >> /Contents %d 0 R >>"
             % (pages_id_placeholder, font_id, content_id)).encode("ascii")))
    kids = " ".join("%d 0 R" % pid for pid in page_ids)
    pages_id = add(("<< /Type /Pages /Kids [%s] /Count %d >>"
                    % (kids, len(page_ids))).encode("ascii"))
    catalog_id = add(("<< /Type /Catalog /Pages %d 0 R >>" % pages_id).encode("ascii"))
    if pages_id != pages_id_placeholder:  # defensive: the placeholder is computed
        # The page objects were written before /Pages existed, so their Parent
        # number must be the actual one. Rewrite them if the arithmetic above
        # and the insertion order ever disagree.
        for i, page_id in enumerate(page_ids):
            objects[page_id - 1] = objects[page_id - 1].replace(
                b"Parent %d 0 R" % pages_id_placeholder,
                b"Parent %d 0 R" % pages_id)
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += ("%d 0 obj\n" % i).encode("ascii") + obj + b"\nendobj\n"
    xref = len(out)
    out += ("xref\n0 %d\n" % (len(objects) + 1)).encode("ascii")
    out += b"0000000000 65535 f \n"
    for offset in offsets[1:]:
        out += ("%010d 00000 n \n" % offset).encode("ascii")
    out += ("trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n"
            % (len(objects) + 1, catalog_id, xref)).encode("ascii")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(out))
    return path
