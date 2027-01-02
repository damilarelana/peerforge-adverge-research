"""PESTO-inspired paper-guided research exploration (additive).

Inspired by *Training LLMs to Guide Research by Studying AI Research Papers*
(Qu et al., arXiv:2612.15445v1, PESTO).  This is an inference-time, additive
path: it turns the papers already retrieved for a run into a small research
dependency graph, derives focused research-decision tasks with evidence-backed
rubrics, and scores candidate next steps.  It never replaces the existing
retrieval, synthesis, or adversarial pipeline and it never turns a candidate
proposal into an evidence claim.

The paper trains a model with SFT + rubric-guided RL.  Training is out of scope
for the local harness; this module implements the paper's task construction and
rubric-scoring pieces as a deterministic exploration path alongside the current
run.  A caller may supply a model-backed ``generate_fn``; the default is
deterministic paper-graph recombination so tests and offline runs are stable.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

SCHEMA_VERSION = 1
FILENAME = "paper_guidance.json"
SOURCE = "Qu et al., Training LLMs to Guide Research by Studying AI Research Papers (PESTO), arXiv:2612.15445v1"

DEFAULTS: Dict[str, Any] = {
    "enabled": True,
    "max_papers": 6,
    "max_tasks": 6,
    "max_candidates": 3,
    "max_node_chars": 900,
    "max_nodes_per_paper": 12,
}

_ROLE_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("gap", re.compile(r"\b(gap|open problem|unresolved|understudied|missing|limitation|limitations|challenge|challenges|bottleneck|lack|over-?squash)\b", re.I)),
    ("critique", re.compile(r"\b(critique|weakness|weaknesses|concern|concerns|failure mode|drawback|shortcoming)\b", re.I)),
    ("future", re.compile(r"\b(future work|future direction|future research|next step|further work|roadmap|opportunit)\b", re.I)),
    ("experiment", re.compile(r"\b(experiment|experiments|experimental|evaluation|evaluations|benchmark|benchmarks|dataset|datasets|ablation|ablations|protocol|setup|baseline|baselines|metric|metrics)\b", re.I)),
    ("result", re.compile(r"\b(result|results|finding|findings|outperform|outperforms|achiev|improv|accuracy|loss|score|performance|we observe|we find|reported)\b", re.I)),
    ("analysis", re.compile(r"\b(analysis|discussion|interpret|interpretation|explain|explanation|because|suggest|suggests|indicates|implies)\b", re.I)),
    ("method", re.compile(r"\b(method|methods|approach|approaches|algorithm|architecture|framework|model|models|design|propose|proposes|introduce|we present|we develop|technique|pipeline|objective|loss function)\b", re.I)),
    ("problem", re.compile(r"\b(problem|motivation|motivate|objective|goal|we study|we address|we investigate)\b", re.I)),
    ("prior_work", re.compile(r"\b(prior work|related work|background|previous|existing|literature|state of the art)\b", re.I)),
    ("hypothesis", re.compile(r"\b(hypothesis|we hypothesi[sz]e|we expect|we predict|conjecture)\b", re.I)),
    ("contribution", re.compile(r"\b(contribution|contributes|we contribute|main result|key insight)\b", re.I)),
    ("literature", re.compile(r"\b(paper|study|survey|review|literature|research)\b", re.I)),
)

_HEADING_ROLES = (
    ("prior_work", re.compile(r"related work|background|prior work|literature", re.I)),
    ("gap", re.compile(r"gap|limitation|challenge|open problem", re.I)),
    ("problem", re.compile(r"problem|motivation|introduction", re.I)),
    ("method", re.compile(r"method|approach|architecture|model|design|algorithm", re.I)),
    ("experiment", re.compile(r"experiment|evaluation|setup|benchmark|dataset|ablation", re.I)),
    ("result", re.compile(r"result|finding|performance", re.I)),
    ("analysis", re.compile(r"analysis|discussion|interpretation", re.I)),
    ("future", re.compile(r"future|direction|outlook", re.I)),
    ("critique", re.compile(r"critique|weakness|limitation", re.I)),
)

_STOPWORDS = frozenset("""
a an and are as at be been being but by can could did do does for from had has
have how if in into is it its may might more most not of on or our over such
than that the their them then there these they this those to was we were what
when where which while who why will with would your also using used use shown
show shows paper study studies approach method methods results result
""".split())

_DECISION_VERBS: Dict[str, Tuple[str, ...]] = {
    "gap": ("gap", "limitation", "missing", "unresolved", "understudied", "lack", "challenge"),
    "method": ("propose", "design", "method", "approach", "algorithm", "architecture", "model"),
    "experiment": ("test", "evaluate", "compare", "ablation", "benchmark", "baseline", "measure"),
    "analysis": ("interpret", "explain", "analyze", "suggest", "indicates", "because", "discuss"),
    "idea": ("idea", "propose", "extension", "hypothesis", "direction", "next"),
    "critique": ("critique", "weakness", "assumption", "risk", "limitation", "concern"),
    "fix": ("fix", "address", "mitigate", "improve", "contribution", "refine"),
}

#: Rule name -> (context roles, answer roles, decision family, question template).
#: The first seven are the standard PESTO operations; the last four are the
#: paper's mixed-context operations.  The rule names are kept in the artifact so
#: a reader can see which construction produced a task.
_RULES: Tuple[Tuple[str, Tuple[str, ...], Tuple[str, ...], str, str], ...] = (
    ("literature_to_gap", ("prior_work", "literature", "background", "motivation"),
     ("gap", "limitation"), "gap",
     "Given this prior-work context, what literature gap or limitation remains to be addressed?"),
    ("gap_to_method", ("gap", "limitation", "problem", "motivation"),
     ("method", "method_detail", "contribution"), "method",
     "Given this gap or problem, what method or approach would address it?"),
    ("method_to_experiments", ("method", "method_detail"),
     ("experiment", "experiment_setup", "ablation"), "experiment",
     "Given this method, which experiments, baselines, and ablations would test its performance and contributions?"),
    ("results_to_analysis", ("result", "finding"),
     ("analysis", "discussion"), "analysis",
     "Given these results, what analysis or interpretation follows?"),
    ("direction_to_idea", ("future", "direction", "gap"),
     ("method", "contribution", "idea"), "idea",
     "Given this future direction or gap, what research idea or contribution should be pursued next?"),
    ("method_to_critique", ("method", "method_detail"),
     ("critique", "limitation"), "critique",
     "Given this method, what critique, weakness, or assumption should be examined?"),
    ("critique_to_fix", ("critique", "limitation"),
     ("contribution", "fix", "method_detail"), "fix",
     "Given this critique or limitation, what concrete fix or refinement would address it?"),
    ("background_to_method", ("prior_work", "background", "literature"),
     ("method", "method_detail"), "method",
     "Given this background, what method detail or design choice follows?"),
    ("hypothesis_to_result", ("hypothesis",),
     ("result", "finding"), "analysis",
     "Given this hypothesis, which result or test would decide whether it holds?"),
    ("results_to_limitations", ("result", "finding"),
     ("limitation", "future", "direction"), "critique",
     "Given these results, what limitation or future direction follows?"),
    ("direction_to_contribution", ("problem", "motivation", "gap", "direction"),
     ("contribution",), "idea",
     "Given this problem and motivation, what contribution should be claimed and tested?"),
)

_RULE_ALIASES = {
    "literature": "prior_work",
    "prior work": "prior_work",
    "related work": "prior_work",
    "method detail": "method",
    "method_detail": "method",
    "method idea": "method",
    "experiment setup": "experiment",
    "experiment_setup": "experiment",
    "limitation": "gap",
    "limitations": "gap",
    "future direction": "future",
    "future_direction": "future",
    "finding": "result",
}


def _clean(value: Any, cap: int = 900) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text[:max(1, int(cap))]


def _words(text: str) -> List[str]:
    out: List[str] = []
    for word in re.findall(r"[A-Za-z][A-Za-z0-9_-]{2,}", str(text or "").lower()):
        word = word.strip("_-")
        if len(word) >= 4 and word not in _STOPWORDS and word not in out:
            out.append(word)
    return out


def _terms(text: str, limit: int = 12) -> List[str]:
    """Deterministic salient terms; frequency then first appearance."""
    counts: Dict[str, int] = {}
    order: Dict[str, int] = {}
    for index, word in enumerate(_words(text)):
        if word not in counts:
            order[word] = index
        counts[word] = counts.get(word, 0) + 1
    return [word for word, _ in sorted(counts.items(),
                                       key=lambda item: (-item[1], order[item[0]]))[:limit]]


def _contains_term(text: str, term: str) -> bool:
    term = str(term or "").lower()
    if not term:
        return False
    return bool(re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])",
                          str(text or "").lower()))


def _record_dict(record: Any) -> Dict[str, Any]:
    if is_dataclass(record):
        try:
            return asdict(record)
        except Exception:  # pragma: no cover - defensive for unusual dataclasses
            pass
    if isinstance(record, Mapping):
        return dict(record)
    return {}


def _role_for(heading: str, text: str, order: int, total: int) -> str:
    head = str(heading or "").lower().strip()
    for role, pattern in _HEADING_ROLES:
        if head and pattern.search(head):
            return role
    sample = str(text or "")
    for role, pattern in _ROLE_PATTERNS:
        if pattern.search(sample):
            return role
    # A node with no explicit signal still gets a structural role so the graph
    # is usable, but it is not presented as a detected gap/method.
    if total <= 1:
        return "literature"
    if order == 0:
        return "literature"
    if order == total - 1:
        return "analysis"
    return "method"


def _split_text(text: str, max_nodes: int) -> List[str]:
    text = str(text or "").strip()
    if not text:
        return []
    parts = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    if len(parts) < 2:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
        if len(sentences) > 1:
            parts = []
            for index in range(0, len(sentences), 2):
                parts.append(" ".join(sentences[index:index + 2]))
        else:
            parts = [text]
    return parts[:max_nodes]


def build_graph(records: Sequence[Any], *, max_papers: int = 6,
                max_node_chars: int = 900, max_nodes_per_paper: int = 12) -> Dict[str, Any]:
    """Build a deterministic research dependency graph from retrieved records.

    Nodes are passages/sections with a semantic role and source provenance.
    Edges record order and the standard research-decision dependencies.  Pure:
    no model and no network.
    """
    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, Any]] = []
    papers: List[Dict[str, Any]] = []
    seen_papers = set()
    for record in records or []:
        row = _record_dict(record)
        record_id = str(row.get("id") or row.get("doi") or row.get("url") or "").strip()
        if not record_id or record_id in seen_papers:
            continue
        if str(row.get("verdict") or "ok") != "ok":
            continue
        seen_papers.add(record_id)
        if len(papers) >= max(1, int(max_papers)):
            break
        title = _clean(row.get("title") or row.get("name") or record_id, 240)
        sections = row.get("sections") if isinstance(row.get("sections"), Mapping) else {}
        passages: List[Tuple[str, str]] = []
        if sections:
            for heading, text in list(sections.items())[:max_nodes_per_paper]:
                value = _clean(text, max_node_chars)
                if value:
                    passages.append((str(heading or ""), value))
        if not passages:
            text = row.get("text") or row.get("abstract") or row.get("summary") or ""
            if text:
                passages = [("", _clean(part, max_node_chars))
                            for part in _split_text(str(text), max_nodes_per_paper)]
        if not passages:
            passages = [("", title)] if title else []
        if not passages:
            continue
        paper_nodes: List[Dict[str, Any]] = []
        for index, (heading, passage) in enumerate(passages):
            role = _role_for(heading, passage, index, len(passages))
            node_id = "%s:n%d" % (record_id, index + 1)
            paper_nodes.append({
                "id": node_id,
                "paper_id": record_id,
                "paper_title": title,
                "heading": _clean(heading, 120),
                "role": role,
                "text": passage,
                "order": index,
                "url": str(row.get("url") or row.get("source_url") or ""),
            })
        # First node is the paper's literature/context anchor when its detected
        # role is a method/result but no framing node exists.
        roles = {node["role"] for node in paper_nodes}
        if not (roles & {"prior_work", "literature", "background", "problem", "motivation"}):
            paper_nodes.insert(0, {
                "id": "%s:n0" % record_id,
                "paper_id": record_id,
                "paper_title": title,
                "heading": "title",
                "role": "literature",
                "text": title,
                "order": -1,
                "url": str(row.get("url") or row.get("source_url") or ""),
            })
        for node in paper_nodes:
            nodes.append(node)
        papers.append({"id": record_id, "title": title,
                       "nodes": len(paper_nodes),
                       "roles": sorted({node["role"] for node in paper_nodes})})
        # Sequential order edges.
        for before, after in zip(paper_nodes, paper_nodes[1:]):
            edges.append({"from": before["id"], "to": after["id"], "kind": "order",
                          "paper_id": record_id})
        # Semantic dependency edges: a role depends on a compatible earlier role.
        for target in paper_nodes:
            for source in paper_nodes:
                if source["order"] >= target["order"]:
                    continue
                if _compatible_parent(source["role"], target["role"]):
                    edges.append({"from": source["id"], "to": target["id"],
                                  "kind": "dependency", "paper_id": record_id})
    return {
        "schema_version": SCHEMA_VERSION,
        "papers": papers,
        "nodes": nodes,
        "edges": edges,
        "roles": _role_counts(nodes),
    }


def _compatible_parent(source_role: str, target_role: str) -> bool:
    pairs = {
        ("prior_work", "gap"), ("literature", "gap"), ("background", "gap"),
        ("problem", "gap"), ("motivation", "gap"), ("gap", "method"),
        ("problem", "method"), ("motivation", "method"), ("prior_work", "method"),
        ("literature", "method"), ("background", "method"),
        ("method", "experiment"), ("method", "critique"), ("method", "analysis"),
        ("experiment", "result"), ("result", "analysis"), ("result", "gap"),
        ("result", "future"), ("gap", "future"), ("future", "method"),
        ("critique", "contribution"), ("critique", "method"),
        ("hypothesis", "result"), ("hypothesis", "experiment"),
    }
    return (source_role, target_role) in pairs


def _role_counts(nodes: Sequence[Mapping[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for node in nodes:
        role = str(node.get("role") or "unknown")
        counts[role] = counts.get(role, 0) + 1
    return dict(sorted(counts.items()))


def _node_map(graph: Mapping[str, Any]) -> Dict[str, Mapping[str, Any]]:
    return {str(node.get("id")): node for node in graph.get("nodes") or []}


def _nodes_for_roles(graph: Mapping[str, Any], roles: Sequence[str]) -> List[Mapping[str, Any]]:
    wanted = set(roles)
    return [node for node in graph.get("nodes") or []
            if str(node.get("role") or "") in wanted and str(node.get("text") or "").strip()]


def _local_parents(graph: Mapping[str, Any], target: Mapping[str, Any],
                   context_roles: Sequence[str]) -> List[Mapping[str, Any]]:
    by_id = _node_map(graph)
    wanted = set(context_roles)
    parents: List[Mapping[str, Any]] = []
    for edge in graph.get("edges") or []:
        if str(edge.get("to")) != str(target.get("id")):
            continue
        source = by_id.get(str(edge.get("from")))
        if source is not None and str(source.get("role") or "") in wanted:
            if source not in parents:
                parents.append(source)
    # Same-paper context is a deterministic fallback before a paper-level cut.
    if not parents:
        for node in graph.get("nodes") or []:
            if (str(node.get("paper_id")) == str(target.get("paper_id"))
                    and str(node.get("role") or "") in wanted
                    and str(node.get("id")) != str(target.get("id"))):
                if node not in parents:
                    parents.append(node)
    return parents[:3]


def select_tasks(graph: Mapping[str, Any], *, max_tasks: int = 6,
                 max_node_chars: int = 900) -> List[Dict[str, Any]]:
    """Apply PESTO-style selection rules to the graph deterministically."""
    tasks: List[Dict[str, Any]] = []
    seen = set()
    max_tasks = max(1, int(max_tasks))
    for rule, context_roles, answer_roles, family, question in _RULES:
        answers = _nodes_for_roles(graph, answer_roles)
        if not answers:
            continue
        for answer in answers:
            contexts = _local_parents(graph, answer, context_roles)
            if not contexts:
                contexts = [node for node in _nodes_for_roles(graph, context_roles)
                            if str(node.get("id")) != str(answer.get("id"))][:3]
            if not contexts:
                continue
            context_ids = [str(node.get("id")) for node in contexts]
            reference_ids = [str(answer.get("id"))]
            key = (rule, tuple(context_ids), tuple(reference_ids))
            if key in seen:
                continue
            seen.add(key)
            task = _make_task(rule, family, question, contexts, [answer],
                              max_node_chars=max_node_chars)
            tasks.append(task)
            if len(tasks) >= max_tasks:
                return tasks
    if tasks:
        return tasks
    # A graph with only one structural role still gets a bounded paper-level
    # task using its own nodes; no role is invented.
    nodes = list(graph.get("nodes") or [])
    if len(nodes) >= 2:
        return [_make_task("paper_context_to_decision", "idea",
                           "Given this paper context, what concrete next research decision should be tested?",
                           nodes[:2], nodes[2:3], max_node_chars=max_node_chars)]
    return tasks


def _join_node_text(nodes: Sequence[Mapping[str, Any]], cap: int) -> str:
    parts = []
    for node in nodes:
        text = _clean(node.get("text"), cap)
        title = _clean(node.get("paper_title"), 120)
        heading = _clean(node.get("heading"), 80)
        prefix = "%s%s" % (title, (" / " + heading) if heading else "")
        if prefix:
            parts.append("%s: %s" % (prefix, text))
        else:
            parts.append(text)
    joined = " | ".join(parts)
    return joined[:max(1, int(cap))]


def _make_task(rule: str, family: str, question: str,
               contexts: Sequence[Mapping[str, Any]],
               references: Sequence[Mapping[str, Any]], *,
               max_node_chars: int = 900) -> Dict[str, Any]:
    context_text = _join_node_text(contexts, max_node_chars)
    reference_answer = _join_node_text(references, max_node_chars)
    context_ids = [str(node.get("id")) for node in contexts]
    reference_ids = [str(node.get("id")) for node in references]
    paper_ids = sorted({str(node.get("paper_id")) for node in list(contexts) + list(references)})
    digest = hashlib.sha1((rule + "|" + ",".join(context_ids) + "|" + ",".join(reference_ids)).encode("utf-8")).hexdigest()[:10]
    task = {
        "id": "pg-" + digest,
        "rule": rule,
        "decision_family": family,
        "question": question,
        "context": context_text,
        "context_node_ids": context_ids,
        "reference_answer": reference_answer,
        "reference_node_ids": reference_ids,
        "paper_ids": paper_ids,
        "rubric": [],
        "candidates": [],
    }
    task["rubric"] = build_rubric(task)
    return task


def _reference_segments(text: str, limit: int = 4) -> List[str]:
    segments = [s.strip() for s in re.split(r"(?<=[.!?;])\s+", str(text or "")) if s.strip()]
    if len(segments) < 2:
        segments = [str(text or "").strip()] if str(text or "").strip() else []
    return segments[:limit]


def build_rubric(task: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """Deterministic, judgeable criteria derived from the task's evidence."""
    family = str(task.get("decision_family") or "idea")
    context_terms = _terms(str(task.get("context") or ""), 10)
    reference_terms = _terms(str(task.get("reference_answer") or ""), 10)
    verbs = list(_DECISION_VERBS.get(family, _DECISION_VERBS["idea"]))
    criteria: List[Dict[str, Any]] = []
    if reference_terms:
        criteria.append({
            "id": "reference_coverage",
            "criterion": "Uses the reference evidence's core terms",
            "kind": "reference_coverage",
            "keywords": reference_terms[:8],
            "min_matches": 1,
            "weight": 0.30,
        })
    if context_terms:
        criteria.append({
            "id": "context_link",
            "criterion": "Connects the decision to the supplied context",
            "kind": "context_link",
            "keywords": context_terms[:8],
            "min_matches": 1,
            "weight": 0.20,
        })
    criteria.append({
        "id": "decision_action",
        "criterion": "States a concrete %s decision or action" % family,
        "kind": "decision_action",
        "keywords": verbs,
        "min_matches": 1,
        "weight": 0.20,
    })
    criteria.append({
        "id": "testable_step",
        "criterion": "Names a testable validation, metric, baseline, or experiment step",
        "kind": "testable_step",
        "keywords": ["test", "evaluate", "compare", "measure", "baseline",
                     "metric", "ablation", "experiment", "benchmark", "protocol",
                     "precision", "recall", "accuracy", "loss"],
        "min_matches": 1,
        "weight": 0.20,
    })
    for index, segment in enumerate(_reference_segments(str(task.get("reference_answer") or "")), 1):
        terms = _terms(segment, 5)
        if not terms:
            continue
        criteria.append({
            "id": "reference_segment_%d" % index,
            "criterion": "Covers reference evidence: %s" % _clean(segment, 140),
            "kind": "reference_segment",
            "keywords": terms,
            "min_matches": 1,
            "weight": 0.10,
        })
    return criteria


def score_candidate(candidate: str, task: Mapping[str, Any]) -> Dict[str, Any]:
    """Score one proposal as the satisfied fraction of the task's rubric."""
    text = str(candidate or "")
    rows: List[Dict[str, Any]] = []
    total_weight = 0.0
    earned = 0.0
    for criterion in task.get("rubric") or []:
        keywords = [str(word) for word in (criterion.get("keywords") or [])]
        matched = [word for word in keywords if _contains_term(text, word)]
        required = int(criterion.get("min_matches") or 1)
        satisfied = len(matched) >= required
        weight = float(criterion.get("weight") or 1.0)
        total_weight += weight
        if satisfied:
            earned += weight
        rows.append({
            "id": str(criterion.get("id") or ""),
            "criterion": str(criterion.get("criterion") or ""),
            "satisfied": satisfied,
            "matched": matched,
            "required": required,
            "weight": weight,
        })
    score = round(earned / total_weight, 4) if total_weight else 0.0
    return {
        "score": score,
        "score_percent": round(score * 100, 1),
        "satisfied": sum(1 for row in rows if row["satisfied"]),
        "total": len(rows),
        "criteria": rows,
    }


def _parse_generated(value: Any, limit: int) -> List[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [_clean(item, 800) for item in value if _clean(item, 800)][:limit]
    if isinstance(value, Mapping):
        for key in ("candidates", "proposals", "ideas"):
            if isinstance(value.get(key), (list, tuple)):
                return _parse_generated(value[key], limit)
        for key in ("text", "candidate", "proposal"):
            if value.get(key):
                return _parse_generated([value[key]], limit)
        return []
    text = str(value).strip()
    if not text:
        return []
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    if isinstance(parsed, (list, tuple, Mapping)):
        return _parse_generated(parsed, limit)
    lines = [line.strip(" -*\t") for line in text.splitlines() if line.strip(" -*\t")]
    if len(lines) > 1:
        return lines[:limit]
    return [text[:800]]


def _deterministic_candidates(task: Mapping[str, Any], graph: Mapping[str, Any],
                              limit: int) -> List[Dict[str, Any]]:
    family = str(task.get("decision_family") or "idea")
    contexts = [node for node in graph.get("nodes") or []
                if str(node.get("id")) in set(task.get("context_node_ids") or [])]
    references = [node for node in graph.get("nodes") or []
                  if str(node.get("id")) in set(task.get("reference_node_ids") or [])]
    reference_ids = set(task.get("reference_node_ids") or [])
    context_text = str(task.get("context") or "")[:360]
    reference_text = str(task.get("reference_answer") or "")[:420]
    candidates: List[Dict[str, Any]] = []
    # Alternative target-role evidence from other graph nodes; this is grounded
    # recombination, not a new factual claim.
    target_roles = {
        "gap": ("gap", "limitation"),
        "method": ("method", "method_detail", "contribution"),
        "experiment": ("experiment", "experiment_setup", "ablation"),
        "analysis": ("analysis", "discussion"),
        "idea": ("method", "contribution", "future"),
        "critique": ("critique", "limitation"),
        "fix": ("contribution", "method_detail"),
    }.get(family, ("method", "result", "analysis"))
    alternatives = [node for node in graph.get("nodes") or []
                    if str(node.get("role")) in set(target_roles)
                    and str(node.get("id")) not in reference_ids
                    and str(node.get("text") or "").strip()]
    for node in alternatives:
        if len(candidates) >= max(1, limit - 1):
            break
        text = (
            "Explore the alternative evidence from %s (%s): %s. "
            "Relate it to the recorded context (%s) and specify a testable "
            "comparison, baseline, and metric."
            % (_clean(node.get("paper_title"), 100), node.get("id"),
               _clean(node.get("text"), 360), _clean(context_text, 260))
        )
        candidates.append({
            "id": "cand-%d" % (len(candidates) + 1),
            "text": text,
            "origin": "paper_graph_recombination",
            "evidence_node_ids": [str(node.get("id"))] + list(task.get("context_node_ids") or []),
        })
    base = (
        "Propose a concrete %s decision grounded in the recorded evidence: %s. "
        "Connect it to the context (%s) and specify a testable validation "
        "(baseline, metric, and ablation or control)."
        % (family, _clean(reference_text, 340), _clean(context_text, 260))
    )
    candidates.insert(0, {
        "id": "cand-0",
        "text": base,
        "origin": "paper_graph_reference_scaffold",
        "evidence_node_ids": list(task.get("reference_node_ids") or []) + list(task.get("context_node_ids") or []),
    })
    # If no alternative evidence exists, add a distinct second framing using
    # the same recorded evidence rather than inventing a source.
    if len(candidates) < max(1, limit):
        candidates.append({
            "id": "cand-%d" % len(candidates),
            "text": (
                "Design a follow-up study that contrasts the context (%s) with "
                "the recorded result (%s); include a control, a pre-registered "
                "metric, and a falsification condition."
                % (_clean(context_text, 240), _clean(reference_text, 300))
            ),
            "origin": "paper_graph_contrast",
            "evidence_node_ids": list(task.get("context_node_ids") or []) + list(task.get("reference_node_ids") or []),
        })
    return candidates[:max(1, int(limit))]


_SCHOLARLY_SOURCES = frozenset({
    "academic", "library", "biomedical", "clinical_trials", "regulatory",
})


def applies(*, domain: str = "", source_types: Optional[Sequence[str]] = None) -> bool:
    """Whether paper-guided exploration is meaningful for this run.

    PESTO-style paper-graph tasks only make sense when the run has scholarly
    material. A culture, sports, business, legal or creative web run must not
    publish a "Paper-guided exploration" section full of unrelated papers.
    """
    types = {str(item).strip().lower() for item in (source_types or []) if str(item).strip()}
    if types:
        return bool(types & _SCHOLARLY_SOURCES)
    return str(domain or "").strip().lower() in {
        "biomedical", "computer_science", "engineering", "social_science",
        "humanities",
    }


def explore(question: str, records: Sequence[Any], config: Optional[Mapping[str, Any]] = None,
            *, task_dir: Optional[Path | str] = None, write: bool = True,
            generate_fn: Optional[Callable[[str, Mapping[str, Any]], Any]] = None) -> Dict[str, Any]:
    """Run the additive paper-guided exploration path over retrieved records.

    Returns a JSON-serialisable record.  It never raises for malformed records;
    a caller may still wrap it because exploration must never block a run.
    """
    cfg = dict(DEFAULTS)
    source = config if isinstance(config, Mapping) else {}
    raw = source.get("paper_guidance")
    if not isinstance(raw, Mapping):
        raw = ((source.get("retrieval") or {}).get("paper_guidance")
               if isinstance(source.get("retrieval"), Mapping) else None)
    if isinstance(raw, Mapping):
        cfg.update(raw)
    if not bool(cfg.get("enabled", True)):
        return {"schema_version": SCHEMA_VERSION, "enabled": False,
                "status": "disabled", "source": SOURCE, "tasks": [],
                "graph": {"papers": [], "nodes": [], "edges": [], "roles": {}},
                "counts": {"papers": 0, "nodes": 0, "edges": 0, "tasks": 0, "candidates": 0},
                "note": "paper_guidance disabled by configuration"}
    graph = build_graph(
        records,
        max_papers=int(cfg.get("max_papers") or 6),
        max_node_chars=int(cfg.get("max_node_chars") or 900),
        max_nodes_per_paper=int(cfg.get("max_nodes_per_paper") or 12),
    )
    tasks = select_tasks(graph,
                         max_tasks=int(cfg.get("max_tasks") or 6),
                         max_node_chars=int(cfg.get("max_node_chars") or 900))
    max_candidates = max(1, int(cfg.get("max_candidates") or 3))
    for task in tasks:
        candidates: List[Dict[str, Any]] = []
        if callable(generate_fn):
            try:
                generated = _parse_generated(generate_fn(str(task.get("question") or ""), task),
                                             max_candidates)
            except Exception:  # noqa: BLE001 - model generation is optional
                generated = []
            for index, text in enumerate(generated):
                candidates.append({
                    "id": "cand-%d" % index,
                    "text": text,
                    "origin": "model",
                    "evidence_node_ids": list(task.get("context_node_ids") or []) + list(task.get("reference_node_ids") or []),
                })
        if not candidates:
            candidates = _deterministic_candidates(task, graph, max_candidates)
        for candidate in candidates:
            candidate["rubric"] = score_candidate(candidate.get("text") or "", task)
        candidates.sort(key=lambda row: (-float(row["rubric"]["score"]),
                                         str(row.get("id") or "")))
        task["candidates"] = candidates
        task["best_candidate_id"] = candidates[0]["id"] if candidates else ""
        task["best_score"] = candidates[0]["rubric"]["score"] if candidates else 0.0
    status = "ok" if tasks else "empty"
    block = {
        "schema_version": SCHEMA_VERSION,
        "enabled": True,
        "status": status,
        "source": SOURCE,
        "method": "paper_graph_decision_tasks",
        "unverified_exploration": True,
        "question": _clean(question, 400),
        "graph": graph,
        "tasks": tasks,
        "counts": {
            "papers": len(graph.get("papers") or []),
            "nodes": len(graph.get("nodes") or []),
            "edges": len(graph.get("edges") or []),
            "tasks": len(tasks),
            "candidates": sum(len(task.get("candidates") or []) for task in tasks),
        },
        "note": (
            "PESTO-inspired inference-time exploration path. Candidates are "
            "unverified research proposals derived from retrieved paper context; "
            "they are never evidence claims or citations. The paper's model "
            "training and RL are not reproduced locally."
        ),
    }
    if task_dir is not None and write and status == "ok":
        try:
            from adverge.storage import atomic as _atomic
            _atomic.atomic_write_json(Path(task_dir) / FILENAME, block)
        except Exception:  # noqa: BLE001 - an artifact write is not a gate
            pass
    return block


def summary(block: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """Compact summary for a research result/UI without the full graph."""
    if not isinstance(block, Mapping):
        return {"status": "absent", "tasks": 0, "candidates": 0}
    tasks = list(block.get("tasks") or [])
    candidates = sum(len(task.get("candidates") or []) for task in tasks if isinstance(task, Mapping))
    return {
        "status": str(block.get("status") or "absent"),
        "enabled": bool(block.get("enabled", False)),
        "tasks": len(tasks),
        "candidates": candidates,
        "best_score": (max((float(task.get("best_score") or 0.0) for task in tasks
                            if isinstance(task, Mapping)), default=0.0)),
        "source": str(block.get("source") or SOURCE),
    }


def render_markdown(block: Optional[Mapping[str, Any]]) -> str:
    """A compact, explicit report section; empty when there is nothing to say."""
    if not isinstance(block, Mapping) or not block.get("tasks") or block.get("status") != "ok":
        return ""
    tasks = [task for task in block.get("tasks") or [] if isinstance(task, Mapping)]
    if not tasks:
        return ""
    lines = ["## Paper-guided exploration", "",
             "_Inference-time path inspired by PESTO (arXiv:2612.15445v1); "
             "candidates are unverified research proposals, not evidence claims._", ""]
    for index, task in enumerate(tasks[:6], 1):
        best_id = str(task.get("best_candidate_id") or "")
        best = next((row for row in task.get("candidates") or []
                     if str(row.get("id")) == best_id), None)
        score = (best or {}).get("rubric", {}).get("score")
        lines.append("- **Task %d** (`%s`, %s) — %s" % (
            index, task.get("rule"), task.get("decision_family"),
            _clean(task.get("question"), 180)))
        if best:
            lines.append("  - best proposal: %s (rubric %s)" % (
                _clean(best.get("text"), 240),
                ("%.2f" % float(score)) if isinstance(score, (int, float)) else "n/a"))
        lines.append("  - sources: %s" % (", ".join(str(x) for x in (task.get("paper_ids") or [])[:4]) or "recorded context"))
    lines.append("")
    return "\n".join(lines)


__all__ = [
    "SCHEMA_VERSION", "FILENAME", "SOURCE", "DEFAULTS", "applies",
    "build_graph", "select_tasks", "build_rubric", "score_candidate",
    "explore", "summary", "render_markdown",
]
