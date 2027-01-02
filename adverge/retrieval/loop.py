# adverge/retrieval/loop.py
"""The three-round research driver (PART 339 §339.16.2).

The loop owns: query planning, per-adapter token buckets, the accountant,
the per-run cache, the trace, identity merge, acquisition, saturation, the
mandatory refutation round, and the Observatory/Magero hand-off. It never
writes the report and never decides claim support; binding and the slop gate
run after GENERATE.

On a budget, timeout or operator stop, the session is `halted` with a named
reason and is resumable from the last complete round (INV-5750).
"""
from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from typing import Iterable, Any, Dict, List, Mapping, Optional, Tuple

from .acquisition import acquire_best, purge_expired, store_acquired
from .augment import round1_weights, round3_queries
from .cache import PromptCache
from .contract import SourceRecord
from .magero import MageroCycle
from .merge import merge
from .plan import (BREADTH_MAX, DEFAULT_BREADTH, is_biomedical,
                   normalise_breadth)
from .observatory import ResearchPatternObservatory
from .registry import RetrievalRegistry
from .session import ResearchSession
from .trace import TraceEmitter
from . import steering
from . import stage_modes
from . import prompt_optimizer
from .literature import enrich as enrich_literature
from .source_types import adapters_for

IDENTIFIER = re.compile(
    r"\b(doi:\S+|pmid:\d+|pmcid:(?:PMC)?\d+|arxiv:[\w.\-]+|NCT\d{8})\b",
    re.IGNORECASE)
CONTRARY_TERMS = ("no effect", "failed to replicate", "non-significant",
                  "contradict", "retract", "no benefit", "not associated",
                  "no significant difference")
# A verdict that means the request was not a successful call; a reserved
# price is refunded for these and kept for `ok`/`empty` (an empty answer is a
# successful, billable call).
FAILURE_VERDICTS = frozenset({"error", "blocked", "rate_limited", "too_large",
                              "key_unset", "endpoint_unset", "budget_exhausted",
                              "policy_blocked", "unsupported", "disabled"})


class _Budget(Exception):
    """The accountant refused the next request; halt with `budget`."""


class _InsufficientBudget(Exception):
    """The configured ceiling cannot reserve one synthesis call before the run."""


class _Timeout(Exception):
    """The round or session deadline passed; halt with `timeout`."""


class _Stop(Exception):
    """An operator wrote `research_stop.json`; halt with `operator_stop`."""


class _NoPath(Exception):
    """No adapter returned an `ok` record; halt with `no_viable_path`."""


class _AutoKill(Exception):
    """The auto-kill policy's deadline passed; halt with `auto_kill`."""


def identifier_first(question: str) -> Optional[str]:
    match = IDENTIFIER.search(question or "")
    if not match:
        return None
    raw = match.group(1)
    if raw.lower().startswith("nct"):
        return "trial:" + raw.upper()
    return raw


# The frame, not the content: an interrogative plus the articles and
# prepositions that follow it ("What is the status of …" -> "status …"). Only
# the leading run is removed; a preposition inside the question stays.
_FRAME = re.compile(
    r"^(?:(?:does|do|is|are|was|were|what|which|how|why|when|where|who|can|could"
    r"|should|would|will|has|have|had|the|a|an|of|in|for|to|on|with)\s+)+",
    re.IGNORECASE)


def normalise_question(question: str) -> str:
    """Strip the interrogative frame, keep the concepts.

    A provider's search field is not a grammar: "Does semaglutide reduce major
    adverse cardiovascular events in adults with type 2 diabetes?" was sent
    verbatim, question mark and all, and the term "does" competed with
    "semaglutide". The frame carries no evidence, so it is removed; the words
    that name the population, intervention and outcome stay in the order the
    operator wrote them.
    """
    text = (question or "").strip().rstrip("?")
    text = _FRAME.sub("", text).strip()
    return re.sub(r"\s{2,}", " ", text) or (question or "").strip()


def merge_lead_query(queries: List[str], lead: str) -> List[str]:
    """Prepend a query-understanding lead without dropping planned queries."""
    if lead and lead.lower() not in {q.lower() for q in queries}:
        return [lead] + list(queries)
    return list(queries)


def plan_queries(question: str) -> List[str]:
    """Identifier-first, otherwise up to three clause queries."""
    ident = identifier_first(question)
    if ident:
        return [ident]
    raw = str(question or "")
    numbered: List[str] = []
    for line in raw.splitlines():
        text = line.strip()
        if not text:
            continue
        marker = re.match(r"^(?:\d+[.)]|[-*])\s+(.*)$", text)
        if marker:
            candidate = re.sub(
                r"\s+", " ", normalise_question(marker.group(1))
            )
            candidate = candidate.strip(" ,;.")
            if len(candidate) > 3:
                numbered.append(candidate)
        elif numbered and re.match(
                r"^(?:requirements?|constraints?|instructions?|notes?)\s*:",
                text, re.IGNORECASE):
            break
    if numbered:
        return list(dict.fromkeys(numbered))[:3]
    base = normalise_question(question)
    clauses = [c.strip(" ,;.") for c in re.split(r"[;?]|\band\b", base)]
    clauses = [c for c in clauses if len(c) > 3]
    return (clauses or [base or "research"])[:3]


def _question_keys(question: str) -> frozenset:
    """The content stems of the question; empty when no question is given."""
    if not str(question or "").strip():
        return frozenset()
    try:
        from .report import _query_keys
        return _query_keys(question)
    except Exception:  # noqa: BLE001 - ranking stays deterministic on a bad question
        return frozenset()


def _lexical_relevance(record: SourceRecord, keys: frozenset) -> Optional[float]:
    """Question overlap on a 0..3 scale, used only when provider rerank is absent.

    OpenAlex/Crossref/arXiv adapters do not return a rerank score, so every
    such record used to receive the same neutral relevance and the quality
    terms (authority/citations) put high-authority off-topic papers first. A
    deterministic stem overlap with the title/text/sections restores the
    question as the primary ranking signal without inventing a provider score.
    """
    if not keys:
        return None
    from .report import _word_key
    text = " ".join(part for part in (
        record.title or "",
        " ".join(str(value or "") for value in (record.sections or {}).values()),
        record.text or "",
    ) if part)
    words = re.findall(r"[a-z0-9]{4,}", text.lower())
    hits = {_word_key(word) for word in words} & set(keys)
    if not hits:
        return 0.0
    return min(3.0, 3.0 * len(hits) / len(keys))


def score_record(record: SourceRecord, profile_weights: Dict[str, float],
                 question_keys: Optional[frozenset] = None) -> float:
    """The profile's weighted quality score, every term deterministic.

    `relevance` is the provider's rerank normalised to 0..1; when the provider
    supplied no rerank and question keys are available, a deterministic lexical
    overlap with the question supplies it. `evidence_level` is inverted so
    level 1 scores highest; `authority` is the host's 0..4 divided by 4;
    `citations` is the declared reference count saturating at 20. An unknown
    field scores the neutral 0.5, never the lowest tier, so an uncompared
    record is not punished for what the provider did not return (INV-5740).
    `recency` is neutral by construction in this build: no adapter collects a
    publication date, and deriving recency from the retrieval time would score
    a 2010 paper as fresh because it was fetched today.
    """
    w = profile_weights or {}
    if record.rerank is not None:
        relevance = record.rerank / 3.0
    elif question_keys:
        lexical = _lexical_relevance(record, question_keys)
        relevance = (lexical / 3.0) if lexical is not None else 0.5
    else:
        relevance = 0.5
    level = ((6 - record.evidence_level) / 5.0
             if record.evidence_level else 0.5)
    authority = (record.authority / 4.0) if record.authority is not None else 0.5
    citations = min(1.0, len(record.references) / 20.0)
    recency = 0.5
    return (w.get("relevance", 0.35) * relevance
            + w.get("evidence_level", 0.25) * level
            + w.get("recency", 0.15) * recency
            + w.get("authority", 0.15) * authority
            + w.get("citations", 0.10) * citations)


def adapter_of(record: SourceRecord) -> str:
    return (record.retrieved_by or "").split("+")[0]


def rank(records: List[SourceRecord], profile_weights: Dict[str, float],
         adapter_weights: Dict[str, float],
         question: str = "") -> List[SourceRecord]:
    """Live records, best first. The profile score is the primary key and the
    adapter weight from the compounding layer breaks ties, so a learned
    preference cannot outrank a systematically better source. When the
    question is supplied, a missing provider rerank falls back to lexical
    overlap so authority/citation count cannot put an off-topic record first."""
    live = [r for r in records if r.verdict == "ok" and r.retracted is not True]
    keys = _question_keys(question)
    return sorted(
        live,
        key=lambda r: (-round(score_record(r, profile_weights, keys) * 6, 6),
                       -float(adapter_weights.get(adapter_of(r), 0.1)),
                       r.id))


def is_contrary(records: List[SourceRecord]) -> bool:
    """A deterministic contradiction test; no model is asked to agree."""
    for record in records:
        if record.retracted is True:
            return True
        blob = ((record.title or "") + " " + (record.text or "")).lower()
        if any(term in blob for term in CONTRARY_TERMS):
            return True
    return False


def _gap_queries(records: List[SourceRecord], base: List[str]) -> List[str]:
    answered = " ".join((r.title or "").lower() for r in records if r.verdict == "ok")
    gaps = [q + " systematic review" for q in base
            if not all(t in answered for t in re.findall(r"[a-z]{4,}", q.lower())[:3])]
    snowball = sorted({ref for r in records for ref in r.references
                       if ref.startswith("doi:")})[:5]
    return list(dict.fromkeys(gaps + snowball)) or list(base)


#: The adapters that answer only a medical question. They are withheld from a
#: run with no recorded source selection; an explicit `biomedical`,
#: `clinical_trials` or `regulatory` selection, or a medical question routed by
#: `query_understanding`, is what makes them applicable.
MEDICAL_ADAPTERS = frozenset(adapters_for(("biomedical", "clinical_trials",
                                           "regulatory")))


def _dispatchable(active: Iterable[str], allowed: Optional[set],
                  tripped: Optional[set] = None) -> List[str]:
    """The adapter ids a dispatch may use, with medicine withheld by default.

    A `None` filter means "no explicit selection", not "all": the medical family
    is removed here so no bare session can reach it. Fake registries used by the
    tests keep their own ids (they are not medical), so this rule changes only
    the real medical adapters.
    """
    blocked = set(tripped or ())
    if allowed is None:
        blocked |= MEDICAL_ADAPTERS
    return [str(a) for a in active if a not in blocked
            and (allowed is None or a in allowed)]


def _fan_out(registry: RetrievalRegistry, session: ResearchSession,
             trace: TraceEmitter, cache: PromptCache, queries: List[str],
             round_num: int, adapter_weights: Dict[str, float],
             deadline: float, fanout: int = 4,
             tripped: Optional[set] = None,
             allowed: Optional[set] = None) -> List[SourceRecord]:
    """Issue every (adapter, query) pair with at most `fanout` in flight.

    `tripped` is the per-run circuit breaker: an adapter whose every answer in
    an earlier round was a failure verdict is skipped for the later rounds. The
    plan requires a breaker and the earlier draft had none, which is how one
    provider answering 503 for minutes cost 45-86 s per query, three times per
    round.
    """
    tripped = tripped if tripped is not None else set()
    adapters = sorted((a for a in _dispatchable(registry.active(), allowed, tripped)),
                      key=lambda a: (-adapter_weights.get(a, 0.0), a))
    tasks = [(adapter_id, query) for adapter_id in adapters
             for query in queries]

    def one(task) -> List[SourceRecord]:
        adapter_id, query = task
        if session.stop_requested():
            raise _Stop
        if time.monotonic() > deadline:
            raise _Timeout
        adapter = registry.get(adapter_id)
        key = cache.key(adapter_id, query,
                        registry.max_results_for(adapter_id))
        cached = cache.get(key)
        if cached is not None:
            # A cache hit is not a request: it neither spends budget nor
            # consumes a request slot, and it is recorded as `cached: true`.
            records = [replace(r, cached=True) for r in cached]
            trace.emit(session.task_id, round_num, adapter_id, query,
                       records[0].verdict if records else "empty", 0, True, 0)
            return records
        price = registry.price_for(adapter_id)
        if not session.accountant.before_request(price, source=adapter_id):
            raise _Budget
        registry.bucket(adapter_id).acquire()
        started = time.monotonic()
        try:
            records = adapter.search(query)
        except Exception as exc:  # a broken adapter is one verdict
            records = [SourceRecord(
                id="error:%s" % adapter_id, retrieved_by=adapter_id,
                retrieved_at=time.time(), verdict="error",
                verdict_reason="adapter_exception:%s" % type(exc).__name__)]
        if all(r.verdict in FAILURE_VERDICTS for r in records):
            session.accountant.refund(price)
        cache.put(key, records)
        latency = int((time.monotonic() - started) * 1000)
        verdict = records[0].verdict if records else "empty"
        trace.emit(session.task_id, round_num, adapter_id, query, verdict,
                   latency, False,
                   sum(len((r.text or "").encode()) for r in records))
        return records

    if not tasks:
        return []
    with ThreadPoolExecutor(max_workers=max(1, int(fanout))) as pool:
        chunks = list(pool.map(one, tasks))
    out: List[SourceRecord] = []
    for chunk in chunks:
        out.extend(chunk)
    return out


def _store_all(records: List[SourceRecord], config: Dict,
               extractors: Dict[int, str]) -> Tuple[List[SourceRecord], int]:
    """Store every `ok` record that carries content, and count the new rows.

    An adapter abstract is a discovered source as much as a fetched page is, so
    the shelf receives both. The content-addressed id makes a second store of
    the same bytes a no-op, which is what lets the loop call this on every run
    without growing the shelf.
    """
    stored = 0
    for record in records:
        if record.verdict != "ok" or not (record.text or record.sections):
            continue
        extractor = extractors.get(id(record), "native")
        if store_acquired(record, config, extractor=extractor):
            stored += 1
    return records, stored


def _trip(records: List[SourceRecord], registry: RetrievalRegistry,
          trace: TraceEmitter, session: ResearchSession, round_num: int,
          tripped: set) -> None:
    """Open the breaker on an adapter that failed every query this round."""
    by_adapter: Dict[str, List[str]] = {}
    for record in records:
        by_adapter.setdefault(adapter_of(record), []).append(record.verdict)
    for adapter_id, verdicts in by_adapter.items():
        if adapter_id in tripped or not verdicts:
            continue
        if all(v in FAILURE_VERDICTS for v in verdicts):
            tripped.add(adapter_id)
            trace.emit(session.task_id, round_num, adapter_id, "breaker",
                       "breaker_open", 0, False, 0)


def _acquire(records: List[SourceRecord], registry: RetrievalRegistry,
             session: ResearchSession, config: Dict, round_num: int,
             trace: TraceEmitter, concurrency: int,
             deadline: float) -> Tuple[List[SourceRecord], int]:
    """Acquire full text for every `ok` record that has none, then store.

    Three paths, chosen by the record: PMC XML by PMCID, a PDF by its suffix,
    HTML otherwise. A record that already carries text is never fetched again
    (INV-5776). The fetch slot is reserved before the call, so a run cannot
    exceed `max_fetches_per_run` by one request.
    """
    fetch_adapter = registry.get("deepseek_fetch")
    target = [r for r in records
              if r.verdict == "ok" and not r.text and not r.sections]
    if not target:
        return _store_all(records, config, {})

    def one(record: SourceRecord):
        if time.monotonic() > deadline:
            return record, "", 0
        if not session.accountant.before_fetch(registry.price_for("deepseek_fetch")):
            return record, "", 0
        started = time.monotonic()
        fetched, status, extractor = acquire_best(record, config,
                                                  fetch_adapter=fetch_adapter)
        trace.emit(session.task_id, round_num, "acquire",
                   record.url or record.id, status,
                   int((time.monotonic() - started) * 1000), False,
                   len((fetched.text or "").encode()))
        return (fetched, extractor if status == "ready" else "",
                1 if status == "ready" else 0)

    with ThreadPoolExecutor(max_workers=max(1, int(concurrency))) as pool:
        results = list(pool.map(one, target))
    replacements = {}
    extractors: Dict[int, str] = {}
    for original, (fetched, extractor, ready) in zip(target, results):
        replacements[id(original)] = fetched
        if ready and extractor:
            extractors[id(fetched)] = extractor
    enriched = [replacements.get(id(record), record) for record in records]
    return _store_all(enriched, config, extractors)


def _allowed_adapters(session: ResearchSession) -> Optional[set]:
    """The adapter ids this run may use, or None when no filter was set.

    ``None`` does not mean "every adapter": the dispatcher withholds the medical
    family when no selection was recorded (see :func:`_dispatchable`). A bare
    loop call, a resumed old session or a caller that forgot the field therefore
    cannot query PubMed merely because the product was built for research.
    Medicine, clinical trials and regulatory labels are selected only by the
    question's wording or by the operator; there is no first-party default. A
    selection that resolves to no adapter is refused before a request: the run
    halts with `source_types_empty`, which names the field to change.
    """
    types = session.state.get("source_types")
    if not types:
        return None
    allowed = set(adapters_for(types))
    # R11: an auto-routed run may narrow the adapter subset selected by the
    # coverage controller. Explicit source_types do not get this restriction.
    route = session.state.get("adapter_route")
    if route:
        narrowed = allowed & {str(item) for item in route}
        if narrowed:
            allowed = narrowed
    return allowed


def _auto_kill_seconds(config: Dict) -> float:
    budget = (config.get("retrieval") or {}).get("budget") or {}
    try:
        return max(1.0, float(budget.get("auto_kill_seconds", 600)))
    except (TypeError, ValueError):
        return 600.0


def _mode_switch(session: ResearchSession) -> None:
    """Apply a run-mode file written while the run is live (PART 373).

    The route writes `research_run_mode.json`; the loop reads it at the same
    checkpoint it reads steering and stop. A switch is a recorded state
    transition, never a restart, and an unknown value is ignored rather than
    guessed.
    """
    path = session.task_dir / "research_run_mode.json"
    if not path.exists():
        return
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return
    mode = str((data or {}).get("run_mode") or "")
    if mode not in ("live", "background", "auto_kill"):
        return
    if mode == session.state.get("run_mode"):
        return
    previous = session.state.get("run_mode")
    session.state["run_mode"] = mode
    session.state.setdefault("interventions", []).append({
        "kind": "run_mode", "from": previous, "to": mode,
        "changed_at": time.time(), "reason": str((data or {}).get("reason") or "")})
    session.save()


def _breadth(session: ResearchSession) -> int:
    """The round query cap this session runs with.

    A session that never set the field (an older task, a direct loop call) uses
    the planner's own ceiling, so the cap is the identity for today's fan-out.
    A malformed stored value falls back rather than halting a run over a knob.
    """
    try:
        return normalise_breadth(session.state.get("breadth"))
    except ValueError:
        return DEFAULT_BREADTH


def _cap_queries(queries: List[str], breadth: int) -> List[str]:
    """Cap one round's planned query list. Never raises the existing ceiling.

    GAP-STEER-10: the cap applies to the queries the planner produced for the
    round (clause queries, gap queries, citation snowball, refutation variants).
    Explicit operator steering is added afterwards and is not dropped by this
    knob: a person's injection is not planner fan-out. The existing maximum of
    `BREADTH_MAX` is also the default, so `_cap_queries(queries, DEFAULT_BREADTH)`
    is the identity for every list this build can produce.
    """
    try:
        number = max(1, min(int(breadth), BREADTH_MAX))
    except (TypeError, ValueError):
        number = DEFAULT_BREADTH
    return list(queries)[:number]


def _apply_steering(session: ResearchSession, trace: TraceEmitter,
                    round_num: int, queries: List[str]) -> List[str]:
    """Consume queued instructions and add them to this round's queries.

    An instruction is not a new question and does not replace the plan. It is
    one more query in the next round, recorded in the session and the trace so
    a reader can see that the direction changed and when.
    """
    rows = steering.take(session.task_dir)
    if not rows:
        return queries
    steering.record_interventions(session.state, rows, round_num)
    steering.mark_applied(session.task_dir, [str(r.get("id")) for r in rows],
                          round_num)
    session.save()
    extra = []
    for row in rows:
        text = normalise_question(str(row.get("instruction") or ""))[:200]
        if text:
            extra.append(text)
    for row in rows:
        trace.emit(session.task_id, round_num, "steer",
                   str(row.get("instruction") or "")[:200], "injected",
                   0, False, 0)
    return list(dict.fromkeys(list(queries) + extra))[:6]


def _enabled(value: Any, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def stage_plan(session: ResearchSession, config: Dict) -> Dict[str, str]:
    """Resolve the two model-call stages once, from the same registry the UI uses.

    The session carries the global mode and the per-stage overrides. The
    utility master switch decides whether the judge honours its own override;
    off keeps the historical one-judge, normal-route behaviour.
    """
    state = getattr(session, "state", {}) or {}
    global_mode = str(state.get("mode") or "swarm_solo")
    utility = bool((state.get("ac_scope") or {}).get("utility"))
    synthesis = stage_modes.effective_mode(
        "synthesis", global_mode,
        state.get("stage_modes") or {}, state.get("utility_modes") or {},
        utility_enabled=utility)
    judge = stage_modes.effective_mode(
        "entailment_judge", global_mode,
        state.get("stage_modes") or {}, state.get("utility_modes") or {},
        utility_enabled=utility)
    return {
        "synthesis_mode": synthesis["mode"],
        "synthesis_source": synthesis["source"],
        "judge_mode": judge["mode"],
        "judge_source": judge["source"],
        "utility": utility,
    }


def _entailment_enabled(config: Dict) -> bool:
    block = ((config.get("retrieval") or {}).get("synthesis") or {}).get(
        "entailment") or {}
    return _enabled(block.get("enabled"), True)


def _second_opinion_enabled(config: Dict) -> bool:
    block = ((config.get("retrieval") or {}).get("synthesis") or {}).get(
        "entailment") or {}
    return _enabled(block.get("second_opinion"), True)


def _reserve_synthesis(session: ResearchSession,
                       config: Dict) -> Dict[str, float]:
    """Set aside one request for the synthesis pass (PART 393).

    Without a reserve the accountant refuses the next retrieval request and the
    budget halt has no answer unless the operator opted into an overspend. With
    a reserve the loop halts one request earlier, and the synthesis call that
    follows is already inside the ceiling. The dollar estimate is arithmetic
    over the declared rates only; with no both-sided rate the reserve is one
    request and zero dollars, which is the honest price the accountant knows.
    """
    if session.state.get("synthesis"):
        # A resumed run that already published an answer does not reserve again.
        return {"requests": 0, "usd": 0.0}
    synthesis = (config.get("retrieval") or {}).get("synthesis") or {}
    if not _enabled(synthesis.get("enabled"), True):
        return {"requests": 0, "usd": 0.0}
    partial = synthesis.get("partial_on_halt") or {}
    if not _enabled(partial.get("enabled"), True):
        return {"requests": 0, "usd": 0.0}
    if _enabled(partial.get("budget"), False):
        # An explicit opt-in spends without a reserve; the operator owns it.
        return {"requests": 0, "usd": 0.0}
    pricing = synthesis.get("pricing") or {}
    cost_in = pricing.get("cost_per_mtok_in")
    cost_out = pricing.get("cost_per_mtok_out")
    usd = 0.0
    if (isinstance(cost_in, (int, float)) and not isinstance(cost_in, bool)
            and isinstance(cost_out, (int, float)) and not isinstance(cost_out, bool)):
        # Worst case, not a mean: the full declared input bound and the output
        # cap. The call is allowed to use less, never more than `max_tokens`.
        input_est = float(synthesis.get("max_input_tokens", 6000) or 6000)
        output_est = float(synthesis.get("max_tokens", 3000) or 3000)
        usd = (input_est * float(cost_in) + output_est * float(cost_out)) / 1e6
    cap = pricing.get("max_cost_usd_per_call")
    if isinstance(cap, (int, float)) and not isinstance(cap, bool) and cap > 0:
        usd = max(usd, float(cap))
    # A panel is N synthesis calls plus the judge stage for every candidate.
    # Reserve the registry's worst case so a convergence/verifier run cannot
    # quietly overrun the ceiling on the calls after the prose.
    plan = stage_plan(session, config)
    calls = stage_modes.pipeline_worst_calls(
        plan["synthesis_mode"], plan["judge_mode"],
        judge_enabled=_entailment_enabled(config),
        second_opinion=_second_opinion_enabled(config))
    reserve = session.accountant.reserve(
        max(1, calls), usd * max(1, calls), strict=True)
    if not reserve.get("requests"):
        # The ceiling cannot fit the worst case; the synthesis is suppressed
        # rather than allowed to overrun it.
        session.state["synthesis_suppressed"] = "budget"
    return reserve


def _actual_synthesis_usd(config: Dict, block: Optional[Mapping[str, Any]]) -> Optional[float]:
    """The measured call price from usage and both declared rates, or None."""
    usage = (block or {}).get("usage") or {}
    try:
        tokens_in = int(usage.get("input_tokens") or 0)
        tokens_out = int(usage.get("output_tokens") or 0)
    except (TypeError, ValueError):
        return None
    if not (tokens_in or tokens_out):
        return None
    pricing = ((config.get("retrieval") or {}).get("synthesis") or {}).get(
        "pricing") or {}
    cost_in = pricing.get("cost_per_mtok_in")
    cost_out = pricing.get("cost_per_mtok_out")
    if not (isinstance(cost_in, (int, float)) and not isinstance(cost_in, bool)
            and isinstance(cost_out, (int, float)) and not isinstance(cost_out, bool)):
        return None
    return (tokens_in * float(cost_in) + tokens_out * float(cost_out)) / 1e6


def _answer_budget_insufficient(config: Dict,
                               reserve: Optional[Dict[str, float]]) -> bool:
    """True when the run cannot afford an answer and must refuse to start.

    A ceiling that cannot fit one synthesis call would run the retrieval and
    halt without a synthesis; the product contract is to say that up front.
    """
    synthesis = (config.get("retrieval") or {}).get("synthesis") or {}
    if not _enabled(synthesis.get("enabled"), True):
        return False
    partial = synthesis.get("partial_on_halt") or {}
    if not _enabled(partial.get("enabled"), True):
        return False
    if _enabled(partial.get("budget"), False):
        return False
    if not bool(synthesis.get("require_answer_budget", True)):
        return False
    return not (reserve or {}).get("requests")


def _settle_reserve(session: ResearchSession, reserve: Optional[Dict[str, float]],
                    block: Optional[Mapping[str, Any]],
                    config: Optional[Dict] = None) -> None:
    """Consume the reserved slot when the synthesis call ran, else release it.

    The measured price is reconciled against the worst-case reserve; an overage
    is charged and published on the block, never rounded away.
    """
    if not reserve:
        return
    if not (reserve.get("requests") or reserve.get("usd")):
        return
    usage = (block or {}).get("usage") or {}
    called = (int(usage.get("input_tokens") or 0)
              + int(usage.get("output_tokens") or 0)) > 0
    if not called and (block or {}).get("status") == "ok":
        called = True
    if called:
        actual = _actual_synthesis_usd(config or {}, block)
        reserved_requests = max(0, int(float(reserve.get("requests") or 0)))
        reserved_usd = max(0.0, float(reserve.get("usd") or 0.0))
        actual_calls = int((block or {}).get("calls_made") or 0)
        if actual_calls <= 0:
            actual_calls = 1
        take_requests = min(reserved_requests, max(0, actual_calls))
        take_usd = (reserved_usd * take_requests / reserved_requests
                    if reserved_requests else 0.0)
        consumed = {"requests": take_requests, "usd": take_usd}
        overage = session.accountant.consume_reserve(consumed, actual)
        remaining = {
            "requests": reserved_requests - take_requests,
            "usd": max(0.0, reserved_usd - take_usd),
        }
        if remaining["requests"] or remaining["usd"]:
            session.accountant.release_reserve(remaining)
        reserve["actual_calls"] = actual_calls
        reserve["released_requests"] = remaining["requests"]
        reserve["actual_usd"] = round(actual, 9) if actual is not None else None
        reserve["overage_usd"] = overage
    else:
        session.accountant.release_reserve(reserve)
        reserve["actual_calls"] = 0
        reserve["released_requests"] = int(float(reserve.get("requests") or 0))
        reserve["actual_usd"] = 0.0
        reserve["overage_usd"] = 0.0
    if isinstance(block, dict):
        block["reserve"] = dict(reserve)


def _partial_synthesis(session: ResearchSession, question: str,
                       config: Dict, records: List[SourceRecord],
                       profile_weights: Dict[str, float],
                       adapter_weights: Dict[str, float], reason: str,
                       reserve: Optional[Dict[str, float]] = None) -> None:
    """Write an answer from the records collected before a halt.

    A halt after some records exist is not the same as a run with no evidence.
    The pass is the same bounded synthesis the completed path runs, over the
    records ranked so far, and it records ``partial: true`` and the halt
    reason. A budget halt spends the reserved synthesis slot when one exists
    (PART 393); otherwise ``partial_on_halt.budget`` decides, and its default is
    false because the accountant has already refused the next request. Every
    other halt may spend one synthesis call; it never fails the halted run.
    """
    def stop() -> None:
        _settle_reserve(session, reserve, None, config)

    if session.state.get("synthesis"):
        stop()
        return
    policy = (((config.get("retrieval") or {}).get("synthesis") or {})
              .get("partial_on_halt") or {})
    if not _enabled(policy.get("enabled"), True):
        stop()
        return
    reserved = bool(reserve and reserve.get("requests"))
    if reason == "budget" and not (_enabled(policy.get("budget"), False) or reserved):
        stop()
        return
    usable = [record for record in records if record.verdict == "ok"]
    if not usable:
        stop()
        return
    ranked = rank(usable, profile_weights, adapter_weights, question=question)
    try:
        from . import ac as ac_mod

        if session.state.get("synthesis_suppressed") in ("budget", "ac_engine"):
            block = {"status": "fallback", "method": "extractive",
                     "reason": ("budget"
                                if session.state.get("synthesis_suppressed") == "budget"
                                else "ac_engine"),
                     "sections": [],
                     "validation": {"accepted": 0, "dropped": 0, "reasons": {}},
                     "claims": 0, "provider_id": "", "model": "",
                     "usage": {"input_tokens": 0, "output_tokens": 0},
                     "duration_ms": 0}
        else:
            plan = stage_plan(session, config)
            block = ac_mod.run_panel(
                question, ranked, config,
                mode=plan["synthesis_mode"],
                judge_mode=plan["judge_mode"],
                utility=plan["utility"],
                mode_source=plan["synthesis_source"],
                judge_source=plan["judge_source"],
                task_id=getattr(session, "task_id", ""),
                task_dir=session.task_dir)
    except Exception as exc:  # noqa: BLE001 - a halt already happened
        block = {"status": "fallback", "method": "extractive",
                 "reason": "partial_internal_error:%s" % type(exc).__name__,
                 "detail": str(exc)[:300], "sections": [],
                 "validation": {"accepted": 0, "dropped": 0, "reasons": {}},
                 "claims": 0, "provider_id": "", "model": "",
                 "usage": {"input_tokens": 0, "output_tokens": 0},
                 "duration_ms": 0}
    block["partial"] = True
    block["halted_reason"] = reason
    block["records_considered"] = len(usable)
    block["reserved"] = reserved
    _settle_reserve(session, reserve, block, config)
    session.state["synthesis"] = block
    session.save()


def run(session: ResearchSession, config: Dict, question: str,
        category: str, registry: Optional[RetrievalRegistry] = None) -> Dict:
    """Run the three rounds. Returns the summary the caller stores."""
    retrieval = config.get("retrieval", {}) or {}
    budget = retrieval.get("budget", {}) or {}
    # PART 393: one request is set aside for the synthesis pass before retrieval
    # begins. A budget halt therefore fires with a slot that can still answer.
    synthesis_reserve = _reserve_synthesis(session, config)
    round_cap = float(budget.get("round_wall_clock_seconds", 120))
    session_cap = float(budget.get("session_cap_seconds", 900))
    fanout = min(4, max(1, int(retrieval.get("fanout", 4))))
    fetch_concurrency = min(2, max(1, int(retrieval.get("fetch_concurrency", 2))))
    if registry is None:
        # The profile is a weighting policy, not a statement about the field.
        # The shipped default is the general discovery profile; a biomedical
        # question selects the medical profile when the deployment ships one,
        # and a non-biomedical question selects the general profile. An explicit
        # caller-supplied registry still wins, and `auto_profile: false` pins the
        # configured profile. The chosen profile is recorded on the session so the
        # console prints the profile the run actually used, not the config value.
        chosen_profile = str(retrieval.get("profile") or "general")
        profiles = retrieval.get("profiles") or {}
        if retrieval.get("auto_profile", True) and profiles:
            if is_biomedical(question, category) and "medical" in profiles:
                chosen_profile = "medical"
            elif "general" in profiles:
                chosen_profile = "general"
        session.state["profile"] = chosen_profile
        if chosen_profile != retrieval.get("profile"):
            import copy
            tuned = copy.deepcopy(config)
            tuned.setdefault("retrieval", {})["profile"] = chosen_profile
            registry = RetrievalRegistry(tuned)
        else:
            registry = RetrievalRegistry(config)
    config = config
    session.state.setdefault("profile", str(retrieval.get("profile") or "general"))
    allowed = _allowed_adapters(session)
    trace = TraceEmitter(session.task_dir)
    cache = PromptCache()
    observatory = ResearchPatternObservatory(config)
    magero = MageroCycle(config)
    adapter_weights = round1_weights(category,
                                     session.state.get("magero_phase", "blind"),
                                     observatory)
    profile_weights = registry.weights
    queries = plan_queries(question)
    # Prompt understanding runs before the session exists, so its optimised
    # search brief is already on the session. The brief's query leads when it
    # names the subject more directly than the planned clauses ("summary of the
    # Garou versus Saitama fight" becomes "Garou versus Saitama fight"); the
    # planned clauses still follow, so a rewrite can narrow a query but never
    # remove one. The planned list is kept for the framing arm, which compares
    # two runs that must search the same thing.
    route = session.state.get("query_understanding")
    if isinstance(route, dict):
        brief = route.get("prompt_brief")
        lead = str((brief or {}).get("search_query") or "").strip()
        queries = merge_lead_query(queries, lead)
    session.state["question"] = question
    session.state["category"] = category
    if not session.state.get("sub_questions"):
        session.state["sub_questions"] = [
            {"id": "q0", "question": question, "rounds": [], "claims": []}]
    # A question with no decompositionable clause still runs; the plan records
    # that no PICO decomposition exists rather than inventing one (INV-5746).
    if session.state.get("pico") in (None, ""):
        session.state["pico"] = "absent" if queries == [question] else "present"

    # RES-07: the arm this run is. The queries are planned from the question only,
    # so the two arms search identically by construction (INV-RES-18); the hash is
    # recorded anyway because "by construction" is a claim a comparison should check.
    # A question that already asserts its answer cannot be run against it (E2): the
    # refusal is recorded and the run proceeds neutral rather than failing.
    try:
        from .framing import normalise as _normalise_framing
        from .framing import query_sha as _query_sha, refusal as _framing_refusal
        session.state["queries"] = list(queries)
        session.state["query_sha"] = _query_sha(queries)
        declared = _normalise_framing(
            (config.get("retrieval") or {}).get("framing"))
        refused = _framing_refusal(question, declared)
        if refused:
            session.state["framing"] = "neutral"
            session.state["framing_refused"] = refused
        else:
            session.state["framing"] = declared
            session.state.pop("framing_refused", None)
    except Exception:
        session.state.setdefault("framing", "neutral")

    # RES-11 / INV-RES-25: the bounded ledger of steps an earlier round confirmed,
    # so this round reads them instead of re-deriving them. A ledger fault leaves
    # an empty context rather than stopping the run.
    try:
        from ..knowledge.verified_steps import bind_round_context
        bind_round_context(session)
    except Exception:
        session.state.setdefault("verified_steps", [])
        session.state.setdefault("verified_steps_omitted", 0)

    disabled: List[SourceRecord] = []
    for entry in registry.disabled():
        reason = str(entry.get("reason", "disabled"))
        if reason.startswith("key_unset"):
            verdict = "key_unset"
        elif reason == "endpoint_unset":
            verdict = "endpoint_unset"
        else:
            verdict = "disabled"
        disabled.append(SourceRecord(
            id="%s:%s" % (entry.get("adapter"), verdict),
            retrieved_by=str(entry.get("adapter")),
            retrieved_at=time.time(), verdict=verdict,
            verdict_reason=reason))

    tripped: set = set()
    prior = []
    for raw in session.state.get("records", []):
        if isinstance(raw, dict):
            try:
                prior.append(SourceRecord(**raw))
            except (TypeError, ValueError):
                continue
    all_records: List[SourceRecord] = prior + list(disabled)
    seen = {v for r in all_records for v in r.all_identifiers().values()}
    completed = {rd.get("round") for sub in session.state.get("sub_questions", [])
                 for rd in sub.get("rounds", []) if rd.get("status") == "complete"}
    saturated = session.state.get("saturated_round")
    refutation = session.state.get("refutation", "not_run")
    stored = 0
    started = time.monotonic()

    try:
        if _answer_budget_insufficient(config, synthesis_reserve):
            session.state["failure"] = "insufficient_budget_for_answer"
            raise _InsufficientBudget
        session.set_stage("literature_review")
        if allowed is not None:
            usable = set(registry.active()) & allowed
            if not usable:
                # The selection is valid but no adapter it names can run in this
                # install (key unset, endpoint unset, or absent). The field and
                # the adapter list are both named.
                session.state["failure"] = "source_types_unavailable"
                session.state["source_types_unavailable"] = sorted(allowed)
                raise _NoPath
        for round_num in (1, 2, 3):
            if round_num in completed:
                # Resume: a completed round is not reissued and not re-billed.
                continue
            if round_num == 2 and saturated == 1:
                # Saturation skips round 2; it never skips round 3.
                continue
            if session.stop_requested():
                raise _Stop
            if time.monotonic() - started > session_cap:
                raise _Timeout
            _mode_switch(session)
            session.set_stage("refutation" if round_num == 3
                              else "literature_review")
            if session.state.get("run_mode") == "auto_kill":
                kill_after = _auto_kill_seconds(config)
                last = float(session.state.get("last_progress_at")
                             or session.state.get("started_at") or time.time())
                if (time.monotonic() - started > kill_after
                        or time.time() - last > kill_after):
                    session.state["failure"] = "auto_kill"
                    raise _AutoKill
            session.set_phase("searching")
            if round_num == 1:
                round_queries = list(queries)
            elif round_num == 2:
                round_queries = _gap_queries(all_records, queries)
            else:
                round_queries = round3_queries(
                    queries, session.state.get("blind_spot_warning"))
            round_queries = _cap_queries(round_queries, _breadth(session))
            round_queries = _apply_steering(session, trace, round_num,
                                            round_queries)
            deadline = min(started + session_cap,
                           time.monotonic() + round_cap)
            records = _fan_out(registry, session, trace, cache,
                               round_queries, round_num, adapter_weights,
                               deadline, fanout=fanout, tripped=tripped,
                               allowed=allowed)
            _trip(records, registry, trace, session, round_num, tripped)
            merged, conflicts = merge(all_records + records)
            all_records = merged
            if conflicts:
                session.state.setdefault("conflicts", []).extend(conflicts)
            session.state["records"] = [asdict(r) for r in all_records]
            session.state["last_progress_at"] = time.time()
            session.save()
            contrary = round_num == 3 and (
                is_contrary(records) or bool(session.state.get("conflicts")))
            session.record_round(0, round_num, round_queries, records,
                                 contradicts=contrary)
            identifiers = {v for r in merged for v in r.all_identifiers().values()}
            if identifiers == seen and round_num < 3:
                saturated = round_num
                session.state["saturated_round"] = saturated
                session.save()
            seen = identifiers
            if round_num == 3:
                refutation = "done" if contrary else "done_no_contrary"

        if not any(r.verdict == "ok" for r in all_records):
            raise _NoPath
        session.set_phase("acquiring")
        if not session.state.get("fetch_done"):
            # A retention promise is kept by the running system: expired
            # discovered items are purged once per run, before new ones land.
            try:
                purge_expired(config)
            except Exception:
                pass
            all_records, stored = _acquire(
                all_records, registry, session, config, 3, trace,
                fetch_concurrency, min(started + session_cap,
                                       time.monotonic() + round_cap))
            session.state["fetch_done"] = True
        ok_records = [r for r in all_records if r.verdict == "ok"]
        if ok_records and all(not (r.text or r.sections) for r in ok_records):
            session.state["failure"] = "no_full_text"
        session.state["records"] = [asdict(r) for r in all_records]
        session.save()
        session.set_phase("assessing")
        session.set_stage("evidence_assessment")
        session.state["budget_measured"] = registry.priced()
        # GAP-MEM-02: deterministic passage scoring runs once, after acquisition
        # and before the ranking/context assembly. Default off: `apply` returns
        # the records unchanged and no session key is written, so an unconfigured
        # run is unchanged. A scorer defect never fails the run.
        try:
            from . import passage_scorer

            all_records, passage_report = passage_scorer.apply(
                question, all_records, config)
            if passage_report.get("enabled"):
                session.state["passage_scoring"] = passage_report
                session.save()
        except Exception:  # noqa: BLE001 - a scorer never fails a run
            pass
        # PART 385: the citation-context read is optional and bounded. It is a
        # literature fact, never a gate: a provider refusal leaves the report
        # saying "unavailable" and the run completing.
        try:
            session.state["citation_contexts"] = enrich_literature(
                session.task_dir, all_records, config)
        except Exception as exc:  # noqa: BLE001 - one provider never fails a run
            session.state["citation_contexts"] = {
                "status": "unavailable",
                "reason": "client_error:%s" % type(exc).__name__,
                "papers": 0, "checked": 0, "citing_papers": 0,
                "citing_contexts": 0, "generated_at": None}
        session.set_stage("prompt_optimization")
        try:
            review = prompt_optimizer.optimize(
                question, session.state.get("plan"),
                session.state.get("records") or [], session.state.get("depth", "standard"))
            prompt_optimizer.write(session.task_dir, review)
            session.state["prompt_optimization"] = review
        except Exception as exc:  # noqa: BLE001 - the review is a surface
            session.state["prompt_optimization"] = {
                "status": "error",
                "reason": "%s:%s" % (type(exc).__name__, exc),
                "generated_at": None,
                "focus_terms": [], "source_counts": {},
                "recommended_depth": session.state.get("depth", "standard")}
        session.save()
        ranked = rank(all_records, profile_weights, adapter_weights,
                      question=question)
        session.state["ranked_ids"] = [r.id for r in ranked]
        # PESTO-inspired additive path: derive focused research-decision tasks
        # and rubric-scored candidate directions from the papers already in
        # this run. It never changes retrieval, synthesis, or claim support.
        try:
            from adverge.research import paper_guidance as _paper_guidance
            _route = session.state.get("query_understanding") or {}
            if _paper_guidance.applies(
                    domain=str(_route.get("domain") or ""),
                    source_types=session.state.get("source_types") or []):
                guidance = _paper_guidance.explore(
                    question, ranked, config, task_dir=session.task_dir)
                if guidance.get("status") == "ok":
                    session.state["paper_guidance"] = guidance
        except Exception:  # noqa: BLE001 - an additive path never blocks a run
            pass
        session.state["refutation"] = refutation
        session.state["convergence_blocked"] = refutation == "not_run"
        # Reconcile the original understanding with what the iteration actually
        # found before synthesis. Agent/model updates stay inside this check;
        # drift is recorded for the owning stage rather than silently erased.
        try:
            from adverge.phases import workflow_mapping as _workflow_mapping
            _plan_record = session.state.get("task_plan") or {}
            _mapping = ((_plan_record.get("workflow_mapping")
                         if isinstance(_plan_record, Mapping) else None)
                        or session.state.get("workflow_mapping"))
            if not isinstance(_mapping, Mapping):
                _mode = str(session.state.get("mode") or "swarm_solo")
                _mapping = _workflow_mapping.build(
                    question, session.state.get("query_understanding") or {},
                    "", mode=_mode, config=config, session=session.state)
            _reconciliation = _workflow_mapping.reconcile(
                session.state.get("query_understanding") or {},
                _mapping, phase="iteration",
                findings=(list(session.state.get("conflicts") or [])
                          + list(session.state.get("blind_spot_warning") or [])
                          + list((session.state.get("query_understanding") or {})
                                 .get("applied") or [])),
                repair=False,
                mode=str(session.state.get("mode") or ""))
            session.state["understanding_reconciliation"] = _reconciliation
            try:
                (session.task_dir / "understanding_reconciliation.json").write_text(
                    json.dumps(_reconciliation, indent=2, sort_keys=True),
                    encoding="utf-8")
            except OSError:
                pass
        except Exception:  # noqa: BLE001 - reconciliation is evidence, not a gate
            pass
        session.set_stage("synthesis")
        # PART 373: the stage existed as a marker and ran nothing, so every
        # report was extractive by construction. The pass is bounded, grounded
        # in the ranked records, and never fails the run: a model failure is a
        # fallback with a named reason that the report publishes.
        try:
            from . import ac as ac_mod

            if session.state.get("synthesis_suppressed") in ("budget", "ac_engine"):
                session.state["synthesis"] = {
                    "status": "fallback", "method": "extractive",
                    "reason": ("budget"
                               if session.state.get("synthesis_suppressed") == "budget"
                               else "ac_engine"),
                    "sections": [],
                    "validation": {"accepted": 0, "dropped": 0, "reasons": {}},
                    "claims": 0, "provider_id": "", "model": "",
                    "usage": {"input_tokens": 0, "output_tokens": 0},
                    "duration_ms": 0}
            else:
                plan = stage_plan(session, config)
                session.state["synthesis"] = ac_mod.run_panel(
                    question, ranked, config,
                    mode=plan["synthesis_mode"],
                    judge_mode=plan["judge_mode"],
                    utility=plan["utility"],
                    mode_source=plan["synthesis_source"],
                    judge_source=plan["judge_source"],
                    task_id=getattr(session, "task_id", ""),
                    task_dir=session.task_dir)
        except Exception as exc:  # noqa: BLE001 - evidence outlives the writer
            session.state["synthesis"] = {
                "status": "fallback", "method": "extractive",
                "reason": "internal_error:%s" % type(exc).__name__,
                "detail": str(exc)[:300], "sections": [],
                "validation": {"accepted": 0, "dropped": 0, "reasons": {}},
                "claims": 0, "provider_id": "", "model": "",
                "usage": {"input_tokens": 0, "output_tokens": 0},
                "duration_ms": 0}
        _settle_reserve(session, synthesis_reserve,
                        session.state.get("synthesis"), config)
        session.save()
        session.set_phase("binding")
        session.set_stage("verification")
        session.set_phase("reporting")
        session.set_phase("completed")
        session.save()
    except _InsufficientBudget:
        session.state["refutation"] = "not_run"
        session.state["convergence_blocked"] = True
        session.set_phase("halted", "budget")
    except _Budget:
        session.state["refutation"] = "not_run"
        session.state["convergence_blocked"] = True
        session.set_phase("halted", "budget")
        _partial_synthesis(session, question, config, all_records,
                           profile_weights, adapter_weights, "budget",
                           reserve=synthesis_reserve)
    except _Timeout:
        session.state["refutation"] = "not_run"
        session.state["convergence_blocked"] = True
        session.set_phase("halted", "timeout")
        _partial_synthesis(session, question, config, all_records,
                           profile_weights, adapter_weights, "timeout",
                           reserve=synthesis_reserve)
    except _AutoKill:
        # Auto-kill is a policy the operator selected, not a source verdict.
        # `failure` names the policy; `halted_reason` names the halt.
        session.state["refutation"] = "not_run"
        session.state["convergence_blocked"] = True
        session.state.setdefault("failure", "auto_kill")
        session.set_phase("halted", "auto_kill")
        _partial_synthesis(session, question, config, all_records,
                           profile_weights, adapter_weights, "auto_kill",
                           reserve=synthesis_reserve)
    except _Stop:
        session.state["refutation"] = "not_run"
        session.state["convergence_blocked"] = True
        session.set_phase("halted", "operator_stop")
        _partial_synthesis(session, question, config, all_records,
                           profile_weights, adapter_weights, "operator_stop",
                           reserve=synthesis_reserve)
    except _NoPath:
        session.state["refutation"] = "not_run"
        session.state["convergence_blocked"] = True
        if not str(session.state.get("failure") or "").startswith("source_types_"):
            if all_records and all(r.verdict == "empty" for r in all_records):
                session.state["failure"] = "no_results"
            elif all_records and all(r.verdict == "blocked" for r in all_records):
                session.state["failure"] = "blocked"
            else:
                session.state["failure"] = "all_sources_failed"
        session.set_phase("halted", "no_viable_path")
        _partial_synthesis(session, question, config, all_records,
                           profile_weights, adapter_weights, "no_viable_path",
                           reserve=synthesis_reserve)
    except Exception as exc:                                  # noqa: BLE001
        # A programming error is not a verdict about the sources. The earlier
        # draft mapped every unexpected exception onto `no_viable_path` with
        # `failure: all_sources_failed`, so a missing helper was reported as
        # "the literature has nothing" — and the traceback went in the bin. A
        # live run collected 231 sources, hit an `AttributeError`, and told the
        # operator no path existed.
        session.state["refutation"] = "not_run"
        session.state["convergence_blocked"] = True
        session.state["error"] = "%s: %s" % (type(exc).__name__, exc)
        session.state["failure"] = "internal_error"
        _settle_reserve(session, synthesis_reserve, None, config)
        try:
            trace.emit(session.task_id, 0, "loop", "halt", "internal_error",
                       0, False, 0)
        except Exception:                                     # noqa: BLE001
            pass                    # the error above matters more than the trace
        session.set_phase("halted", "internal_error")

    summary = {
        "phase": session.state.get("phase"),
        "session": session.task_id,
        "round": 3 if refutation != "not_run" else None,
        "records": len([r for r in all_records if r.verdict == "ok"]),
        "stored": stored,
        "budget_used_usd": session.accountant.usd,
        "budget_measured": registry.priced(),
        "refutation": refutation,
        "convergence_blocked": session.state.get("convergence_blocked", True),
        "magero_phase": session.state.get("magero_phase", "blind"),
        "blind_spot_warning": session.state.get("blind_spot_warning"),
        "blind_spot_message": session.state.get("blind_spot_message"),
        "halted_reason": session.state.get("halted_reason"),
        "failure": session.state.get("failure"),
        "conflicts": len(session.state.get("conflicts", [])),
        "saturated_round": session.state.get("saturated_round"),
        "pico": session.state.get("pico", "absent"),
        "observatory": "pending",
    }
    if isinstance(session.state.get("paper_guidance"), Mapping):
        try:
            from adverge.research import paper_guidance as _paper_guidance
            summary["paper_guidance"] = _paper_guidance.summary(
                session.state.get("paper_guidance"))
        except Exception:  # noqa: BLE001 - summary is additive
            pass

    # RES-03: a failure that is a refusal is a decision, and a decision is
    # recorded with a code so it can later be reviewed. `_refusal_recorded`
    # guards against a resumed run writing the same refusal twice.
    try:
        failure = str(session.state.get("failure") or "")
        from . import refusals as _refusals
        if failure and failure in _refusals.CODES:
            if session.state.get("_refusal_recorded") != failure:
                _refusals.record(session.task_dir, failure,
                                 reason=str(summary.get("halted_reason") or ""),
                                 stage=str(session.state.get("stage") or ""),
                                 input_hash=str(session.state.get("input_hash") or ""))
                session.state["_refusal_recorded"] = failure
    except Exception:
        # A refusal register must never be the reason a run fails.
        pass

    if session.state.get("phase") == "completed":
        try:
            path = observatory.collect(session.state)
            summary["observatory"] = "ok" if path else "failed"
        except Exception:
            summary["observatory"] = "failed"
        session.state["observatory"] = summary["observatory"]
        session.save()
    try:
        magero.record_session({**session.state, "status": session.state.get("phase")})
    except Exception:
        summary["magero"] = "failed"
    return summary
