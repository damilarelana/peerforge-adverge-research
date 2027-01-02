# adverge/retrieval/query_understanding.py
"""What is the operator actually asking about? (small local classifier)

The research loop used to route every question through the medical profile and
the five-type default. A local, bounded classifier now answers two questions
before retrieval: which domain the wording belongs to, and which of the closed
source types should fan out. It is deliberately small:

* deterministic keyword inference is always the fallback and the floor;
* a local Ollama model (no API key, no network beyond loopback) may refine the
  answer when it is available, with a short timeout and a strict JSON contract;
* a model answer is accepted only when every source type is in the closed
  vocabulary and at least ``web`` or ``academic`` is present — otherwise the
  deterministic answer stands;
* a model answer can never add the medical literature without positive medical
  evidence in the question. Ambiguity widens *discovery*; it does not turn an
  anime, sport or place question into a PubMed search.

Before retrieval the classifier also writes a bounded **search brief**: the
intent (factoid, comparison, definition, how-to, explanation, review, …), the
named entities, the focus terms and one optimised query. The brief is a plan,
not a claim: the loop reads it for its first query and the console prints it in
the source-route drawer, so the operator can see what the system understood
before it spent a token.

The classifier never writes a claim and never sees a source. It is routing, not
research. A deployment can disable it with
``retrieval.query_understanding.enabled=false``.
"""
from __future__ import annotations

import json
import re
import urllib.request
from typing import Any, Dict, List, Mapping, Optional, Sequence

from .plan import infer_source_types, is_biomedical
from .source_router import medical_evidence, route as route_sources
from .tool_router import plan as plan_tools
from .tool_controller import decide as decide_probes
from .source_types import adapters_for

DOMAINS = ("general", "biomedical", "computer_science", "engineering",
           "social_science", "humanities", "culture", "sports", "business",
           "legal")
_SOURCE_TYPES = ("web", "academic", "biomedical", "clinical_trials",
                 "regulatory", "library", "user_documents")

#: The kinds of question the brief can name. A closed vocabulary so the route
#: is reviewable and a new intent is a deliberate edit, not a model mood.
INTENTS = ("factoid", "comparison", "definition", "howto", "explanation",
           "list", "opinion", "creative", "calculation", "code", "medical",
           "review", "navigation")

_INTENT_SIGNALS = (
    ("comparison", r"\b(vs\.?|versus|compare|difference between|better than)\b"),
    ("definition", r"^(what is|what are|define|meaning of|definition of)\b"),
    ("howto", r"^(how (do|does|to|can)|steps to|guide to)\b"),
    ("calculation", r"\b(calculate|compute|how many|how much|convert)\b"),
    ("code", r"\b(code|function|implement|debug|stack trace|refactor|api)\b"),
    ("review", r"\b(literature review|systematic review|meta-?analysis|state of the art|survey)\b"),
    ("list", r"^(list|name|give me \d+|top \d+|examples of)\b"),
    ("opinion", r"\b(should i|is it better|do you think|recommend)\b"),
    ("creative", r"\b(write a|story|poem|screenplay|imagine|premise)\b"),
    ("navigation", r"\b(open|download|install|where is|how do i find)\b"),
    ("factoid", r"^(who|when|where|which|whose|whom)\b"),
)

#: Words that frame a question but carry no search signal. The brief removes
#: them so the first query is about the subject, not about the request.
_FRAME = re.compile(
    r"^(please\s+)?(can you\s+)?(give me\s+)?(a\s+|an\s+|the\s+)?"
    r"(brief\s+|short\s+|detailed\s+)?(summary|overview|explanation|"
    r"description|account|analysis|answer)\s+(of|about|on|for)?\s*(the\s+)?", re.I)
_STOP = frozenset("""
a an and are as at be but by can could did do does for from has have how i if in
into is it its me my no not of on or our please should so than that the their
them then there these they this those to too us was we were what when where
which who whom why will with would you your
""".split())

#: Wording that asks for scholarly/technical literature. A culture or sports
#: question with none of these words is answered from the web discovery pair;
#: querying academic indexes for "Cosmic Garou versus Kaido" returns papers that
#: merely contain the adjective "cosmic" or an author surname. The source types
#: stay in the route for an explicit operator selection, but the automatic
#: adapter route withholds the academic indexes and says why.
_ACADEMIC_HINT = re.compile(
    r"\b(paper|papers|study|studies|research|literature|benchmark|dataset|"
    r"algorithm|theorem|proof|lemma|review|systematic|meta-?analysis|journal|"
    r"arxiv|scholar|citation|citations|neural|transformer|experiment|"
    r"methodology|technical|engineering|science|scientific|mathematical|"
    r"mathematics|physics|chemistry|biology|clinical|trial|disease|drug|gene|"
    r"protein|model|models|ai|ml|llm)\b", re.I)
_ACADEMIC_ADAPTERS = frozenset({
    "openalex", "crossref", "arxiv", "huggingface_papers", "semantic_scholar",
})


def _domain_by_keywords(question: str, category: str = "general") -> str:
    text = (question or "").lower()
    if is_biomedical(question, category):
        return "biomedical"
    if re.search(r"\b(code|software|algorithm|neural|transformer|model|"
                 r"python|rust|golang|compiler|database|kubernetes)\b", text):
        return "computer_science"
    if re.search(r"\b(engineer|bridge|material|robot|mechanical|electrical|"
                 r"physics|chemistry)\b", text):
        return "engineering"
    if re.search(r"\b(law|legal|statute|court|patent|gdpr|policy|ai act)\b", text):
        return "legal"
    if re.search(r"\b(company|market|finance|business|startup|revenue)\b", text):
        return "business"
    if re.search(r"\b(anime|manga|comic|film|movie|tv series|video game|"
                 r"franchise|superhero|character|episode|chapter|season)\b", text):
        return "culture"
    if re.search(r"\b(match|league|tournament|championship|season|goal|"
                 r"football|soccer|tennis|basketball|olympic|athlete)\b", text):
        return "sports"
    if re.search(r"\b(history|philosophy|literature|art|music|novel|poem|"
                 r"painting)\b", text):
        return "humanities"
    return "general"


def _intent(question: str, domain: str) -> str:
    """What kind of answer is being asked for, in one bounded word."""
    text = (question or "").strip().lower()
    if domain == "biomedical" and re.search(r"\b(trial|dose|drug|patient|"
                                            r"treatment|diagnos)\b", text):
        return "medical"
    for name, pattern in _INTENT_SIGNALS:
        if re.search(pattern, text):
            return name
    return "explanation"


#: Wording that names the executor without needing a model. It is a *floor*, the
#: same pattern the domain and intent use: a model that answered coherently wins,
#: a model that fell back to the default does not hide an unambiguous request.
_EXECUTOR_SIGNALS = (
    ("simulation", re.compile(
        r"\b(simulate|simulation|numerical(ly)? (solve|integrat)|"
        r"solve the (ode|pde|equation)|trajectory|"
        r"reproduce (the|these) (measurement|data|observ)|"
        r"fit (a|the) model (to|on) (the|this) data|"
        r"infer the (law|equations?|dynamics))\b", re.I)),
    ("code", re.compile(
        r"\b(write|implement|refactor|debug|add)\b[\w\s]{0,30}?"
        r"\b(function|script|program|parser|class|module|test|endpoint|cli)\b|"
        r"\bunit tests?\b|\bstack trace\b", re.I)),
    ("writing", re.compile(
        r"\b(write|draft|edit|rewrite) (an? )?(essay|post|blog|article|"
        r"letter|proposal|paragraph|chapter)\b|\bfrom my notes\b", re.I)),
)


def _executor_by_keywords(question: str) -> str:
    """The executor the wording names, or ``research`` (the default)."""
    text = str(question or "")
    for name, pattern in _EXECUTOR_SIGNALS:
        if pattern.search(text):
            return name
    return "research"


def _entities(question: str) -> List[str]:
    """Named things the question is about. Capitalised runs and quoted text.

    This is a cue, not a named-entity recogniser: it never claims to know what
    kind of entity a word is, only that the operator capitalised it or quoted
    it, which is the one signal the wording itself carries.
    """
    text = str(question or "")
    found: List[str] = []
    for quoted in re.findall(r"[\"“']([^\"”']{2,80})[\"”']", text):
        if quoted and quoted.lower() not in {x.lower() for x in found}:
            found.append(quoted.strip())
    for match in re.finditer(r"\b([A-Z][A-Za-z0-9'’-]+(?:\s+[A-Z][A-Za-z0-9'’-]+)*)", text):
        value = match.group(1).strip()
        if value.lower() in _STOP or len(value) < 2:
            continue
        if value.lower() not in {x.lower() for x in found}:
            found.append(value)
    return found[:8]


def _focus_terms(question: str) -> List[str]:
    text = str(question or "").lower()
    terms: List[str] = []
    for word in re.findall(r"[a-z][a-z0-9'-]{2,}", text):
        if word in _STOP or word in terms:
            continue
        terms.append(word)
    return terms[:12]


def _search_query(question: str, entities: Sequence[str]) -> str:
    """One query about the subject, without the request's frame.

    "summary of the Garou versus Saitama fight" keeps its names and its
    comparison; "please give me a short overview of …" loses the frame. When the
    result is too short to search, the original wording is returned verbatim —
    a rewrite that loses the subject is worse than no rewrite.
    """
    raw = str(question or "").strip()
    numbered = re.findall(r"(?m)^\s*(?:\d+[.)]|[-*])\s+(.+)$", raw)
    text = numbered[0].strip() if numbered else raw
    if not numbered:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if len(lines) > 1:
            text = lines[0]
    stripped = _FRAME.sub("", text).strip(" ?.")
    if len(stripped) >= 4:
        text = stripped
    return re.sub(r"\s+", " ", text)[:240] or raw


def _brief(question: str, domain: str, intent: str,
           source_types: Sequence[str],
           executor: str = "research",
           coverage: str = "focused",
           ambiguous: bool = False) -> Dict[str, Any]:
    entities = _entities(question)
    return {
        "question": str(question or "")[:400],
        "intent": intent,
        "domain": domain,
        "executor": executor,
        "coverage": coverage,
        "ambiguous": bool(ambiguous),
        "entities": entities,
        "focus_terms": _focus_terms(question),
        "search_query": _search_query(question, entities),
        "source_types": sorted(str(t) for t in source_types),
        "note": ("The brief is what the classifier understood; it is a plan, "
                 "not evidence."),
    }


def _ask_local(question: str, block: Mapping[str, Any],
               config: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Ask the ranked decision-model chain. Never raises.

    The chain (``decision_models``) owns the ranking, the live free check and the
    two Ollama endpoints. ``config`` is passed through so the workflow's own
    model — the AC mode's model — can answer first; the local chain stays the
    fallback. This function only adapts its result to the shape the router
    consumes; an empty ``answer`` is the deterministic floor's cue, and the
    attempts are kept so the console can say which model answered.
    """
    from .decision_models import classify as decide
    result = decide(question, block or {}, config=config)
    answer = result.get("answer")
    attempts = result.get("attempts") or []
    decision = {
        "model": result.get("model") or "",
        "provider": result.get("provider") or "",
        "attempts": attempts,
        # Which class of model read the prompt. The console shows this so a
        # run can explain why its route differs from an earlier one.
        "harness": "workflow" if any(
            row.get("harness") == "workflow" and row.get("status") == "ok"
            for row in attempts) else "local",
        "fallback_used": sum(1 for row in attempts
                             if row.get("status") != "ok") > 0,
    }
    if not answer:
        return {"answer": None, "decision": decision}
    answer = dict(answer)
    answer["decision"] = decision
    return {"answer": answer, "decision": decision}


def _with_tools(routed: Dict[str, Any], question: str,
                config: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """Attach the tool portfolio, the probe controller and the brief.

    The brief is written here, once, so both the autoresolved route and the
    explicit-selection route carry the same understanding record.
    """
    domain = str(routed.get("domain") or "general")
    intent = _intent(question, domain)
    routed["intent"] = intent
    # The executor floor. Wording that plainly names a simulation, a program or
    # prose decides the executor; a small model that called a "simulate the
    # damped wave" request `code` must not. The model is the tie-break only when
    # the wording is silent — the same precedence the domain floor uses.
    floor_executor = _executor_by_keywords(question)
    model_executor = str(routed.get("executor") or "research")
    if model_executor == "writing" and intent not in (
            "creative", "outreach", "application", "study"):
        model_executor = "research"
    if floor_executor != "research":
        routed["executor"] = floor_executor
        routed["executor_source"] = "keyword"
    elif model_executor != "research":
        routed["executor"] = model_executor
        routed["executor_source"] = "model"
    else:
        routed["executor"] = "research"
        routed["executor_source"] = "floor"
    model_entities = [str(item) for item in (routed.get("entities") or [])]
    heuristic_entities = _entities(question)
    merged_entities: List[str] = []
    for value in list(model_entities) + list(heuristic_entities):
        if value and value.lower() not in {row.lower() for row in merged_entities}:
            merged_entities.append(value)
    routed["entities"] = merged_entities[:8]
    routed["prompt_brief"] = _brief(question, domain, intent,
                                    routed.get("source_types") or [],
                                    str(routed.get("executor") or "research"),
                                    str(routed.get("coverage") or "focused"),
                                    bool(routed.get("ambiguous")))
    try:
        from adverge.orchestration import patterns as _patterns
        work = _patterns.classify_work(
            question, hints={"task_kind": routed.get("task_kind", ""),
                             "work_kind": routed.get("work_kind", "")})
        routed["work_kind"] = str(work.get("kind") or "general")
        routed["workflow_pattern"] = str(work.get("pattern") or "general")
        routed["work_kind_confidence"] = work.get("confidence")
        routed["work_kind_evidence"] = list(work.get("evidence") or [])
        routed["prompt_brief"]["work_kind"] = routed["work_kind"]
        routed["prompt_brief"]["workflow_pattern"] = routed["workflow_pattern"]
    except Exception:  # noqa: BLE001 - work-kind evidence must not block routing
        pass
    tool_plan = plan_tools(routed, question, config)
    routed["tool_plan"] = tool_plan
    # R11: the actual adapter subset the loop may use for an auto-routed run.
    # Explicit user source_types remain authoritative; this is only used when
    # the request named none. Scope the controller to that subset before the
    # probe budget is spent: an out-of-route medical tool must not consume a
    # slot and starve the configured web-search adapter.
    allowed = set(adapters_for(routed["source_types"]))
    scoped_plan = dict(tool_plan)
    scoped_plan["tools"] = [
        row for row in (tool_plan.get("tools") or [])
        if isinstance(row, Mapping) and str(row.get("id") or "") in allowed
    ]
    routed["controller_plan"] = decide_probes(
        routed, scoped_plan,
        max_probes=int(((config or {}).get("retrieval") or {})
                       .get("budget", {}).get("max_probes_per_round", 6)))
    probes = [str(row.get("tool")) for row in
              (routed["controller_plan"].get("probes") or [])]
    route = [tool for tool in probes if tool in allowed]
    # A culture/sports matchup is a web question unless the wording asks for a
    # scholarly source. The strong workflow classifier can name the domain, but
    # the default discovery pair used to keep academic indexes in the fan-out;
    # "Cosmic Garou versus Kaido" then pulled cosmic-ray and author-surname
    # papers into the final claims. Withhold them here, keep the explicit
    # source_types contract intact, and record the policy so the drawer can
    # explain why.
    if (str(routed.get("domain") or "") in ("culture", "sports")
            and not _ACADEMIC_HINT.search(str(question or ""))):
        withheld = [tool for tool in route if tool in _ACADEMIC_ADAPTERS]
        if withheld:
            route = [tool for tool in route if tool not in _ACADEMIC_ADAPTERS]
            for tool in ("wikipedia", "deepseek_search"):
                if tool in allowed and tool not in route:
                    route.append(tool)
            routed.setdefault("applied", []).append(
                "academic indexes withheld: %s question without academic wording"
                % str(routed.get("domain") or "culture"))
            routed["academic_withheld"] = sorted(withheld)
            routed["adapter_route"] = route
            routed["adapters"] = list(route)
            # The model-refined route may drop the academic type itself; a
            # keyword-floor sports/culture route keeps its legacy source_types
            # list for the routing gold set and only narrows the adapter route.
            if routed.get("method") == "local_model":
                narrowed_types = [t for t in (routed.get("source_types") or [])
                                  if t != "academic"]
                if narrowed_types:
                    routed["source_types"] = narrowed_types
                    if isinstance(routed.get("prompt_brief"), dict):
                        routed["prompt_brief"]["source_types"] = sorted(
                            narrowed_types)
            if isinstance(routed.get("prompt_brief"), dict):
                routed["prompt_brief"]["academic_withheld"] = sorted(withheld)
            return routed
    routed["adapter_route"] = route
    return routed


def understand(question: str, category: str = "general",
               config: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Return ``{domain, intent, source_types, brief, method}``; never raises."""
    evidence = medical_evidence(question, category)
    deterministic = {
        "domain": _domain_by_keywords(question, category),
        "source_types": infer_source_types(question, category),
        "method": "keyword",
        "category": category,
    }
    # The deterministic medical floor decides whether the medical family is
    # applicable at all. It is computed once and passed to the router, so a
    # model cannot add PubMed to a non-medical route.
    medical_floor = bool(evidence["floor"] or deterministic["domain"] == "biomedical")
    retrieval = (config or {}).get("retrieval") if isinstance(config, Mapping) else None
    block = (retrieval or {}).get("query_understanding") if isinstance(retrieval, Mapping) else None
    # The binary decision model (d1-2B, LFM3's "decision" capability) is asked a
    # different question from the JSON classifier: is this medicine? It can
    # confirm a medical floor, never create one from a bare "yes". The probe and
    # the JSON chain are independent, so they run together: the probe is ~2.4 s
    # cold and the chain is ~4 s, and a run should not pay both serially.
    probe: Dict[str, Any] = {}
    decision: Dict[str, Any] = {}
    enabled = isinstance(block, Mapping) and block.get("enabled", True)
    if enabled:
        try:
            from concurrent.futures import ThreadPoolExecutor
            from .decision_models import probe_medical
            with ThreadPoolExecutor(max_workers=2) as pool:
                probe_future = pool.submit(probe_medical, question, block)
                decision_future = pool.submit(
                    _ask_local, question, block, config=config)
                try:
                    probe = probe_future.result()
                except Exception:  # noqa: BLE001 - a probe is evidence, not a gate
                    probe = {}
                try:
                    decision = decision_future.result() or {}
                except Exception:  # noqa: BLE001 - the deterministic floor remains
                    decision = {}
        except Exception:  # noqa: BLE001 - no thread pool is not a failed route
            try:
                from .decision_models import probe_medical
                probe = probe_medical(question, block)
            except Exception:  # noqa: BLE001
                probe = {}
            decision = _ask_local(question, block, config=config) or {}
    # A binary probe may confirm an already-reasonable medical signal, but one
    # weak word ("safety", "model", "protein" in a non-medical sentence) is not
    # enough to turn an anime or engineering question into a PubMed search.
    # Require a strong signal or two independent medical terms; otherwise the
    # probe is recorded and ignored.
    if (probe.get("answer") == "yes" and (probe.get("confidence") or 0) >= 0.8
            and not medical_floor
            and (evidence.get("strong") or len(evidence.get("hits") or []) >= 2)):
        medical_floor = True
        evidence["model_yes"] = True
    if not enabled:
        routed = route_sources(deterministic, None, question,
                               medical_floor=medical_floor)
        routed["adapters"] = adapters_for(routed["source_types"])
        routed["medical_probe"] = probe
        routed["domain_signals"] = {
            "keyword": deterministic["domain"], "model": "",
            "agreed": False, "medical_floor": bool(medical_floor),
        }
        return _with_tools(routed, question, config)
    answered = (decision or {}).get("answer")
    if not answered:
        routed = route_sources(deterministic, None, question,
                               medical_floor=medical_floor)
        routed["adapters"] = adapters_for(routed["source_types"])
        routed["decision"] = (decision or {}).get("decision") or {}
        routed["medical_probe"] = probe
        routed["domain_signals"] = {
            "keyword": deterministic["domain"], "model": "",
            "agreed": False, "medical_floor": bool(medical_floor),
        }
        return _with_tools(routed, question, config)
    # The local model may refine the domain, but the deterministic biomedical
    # signal is a floor: a model that forgets the clinical type on a clinical
    # question must not send it to Wikipedia alone.
    if deterministic["domain"] == "biomedical":
        answered["domain"] = "biomedical"
    # The reverse is the defect this rule exists for: a model that names a
    # biomedical domain without a single medical term in the question must not
    # pull the medical literature in. Demote the domain, keep the evidence.
    if (str(answered.get("domain") or "") == "biomedical"
            and not medical_floor):
        answered = dict(answered)
        answered["domain"] = deterministic["domain"]
        answered["domain_demoted"] = "no medical evidence in the question"
    # The model may widen the route; the router keeps the deterministic floor
    # and decides focused/broad/all from the validated senses it returned.
    routed = route_sources(deterministic, answered, question,
                           medical_floor=medical_floor)
    routed["method"] = "local_model"
    routed["adapters"] = adapters_for(routed["source_types"])
    routed["decision"] = answered.get("decision") or {}
    routed["medical_probe"] = probe
    if isinstance(answered.get("entities"), list):
        routed["entities"] = [str(item) for item in answered["entities"]
                              if isinstance(item, str) and item.strip()]
    routed["domain_signals"] = {
        "keyword": deterministic["domain"],
        "model": answered.get("domain") or routed.get("domain"),
        "agreed": str(deterministic["domain"]) == str(answered.get("domain") or ""),
        "medical_floor": bool(medical_floor),
    }
    if answered.get("domain_demoted"):
        routed["applied"] = list(routed.get("applied") or []) + [answered["domain_demoted"]]
    return _with_tools(routed, question, config)
