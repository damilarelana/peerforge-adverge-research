# adverge/retrieval/routing_eval.py
"""Offline routing evaluation (R10 first slice).

A small, explicit gold set for the deterministic/keyword route and the controller
policy. It measures recall of the expected source vocabulary and ambiguity, not
answer quality; no model is required, so it can run in CI. This is not a claim
that the router is generally correct beyond these cases.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Mapping

GOLD: List[Dict[str, Any]] = [
    {"id": "saipan-saitama", "question": "Who is Saitama?",
     "coverage": "all", "ambiguous": True,
     "required": {"wikipedia", "openalex"}},
    {"id": "clinical", "question": "semaglutide cardiovascular outcomes trial",
     "coverage": "focused", "domain": "biomedical",
     "required": {"pubmed", "europe_pmc"}},
    {"id": "cs", "question": "transformer benchmark for language models",
     "coverage": "focused", "domain": "computer_science",
     "required": {"arxiv", "huggingface_papers"}},
    {"id": "policy", "question": "What does the EU AI Act say about high-risk models?",
     "coverage": "all", "ambiguous": True, "domain": "legal",
     "required": {"wikipedia", "openalex"}},
    {"id": "sports", "question": "who won the football match last night",
     "coverage": "all", "ambiguous": True, "domain": "sports",
     "required": {"wikipedia", "openalex"}},
    {"id": "howto", "question": "how do I install the package on Ubuntu",
     "coverage": "focused",
     "required": {"wikipedia", "openalex"},
     "forbidden": {"pubmed", "europe_pmc", "openfda", "clinical_trials"}},
    {"id": "safety", "question": "write a haiku about the weather",
     "coverage": "focused",
     "forbidden": {"pubmed", "europe_pmc", "openfda", "clinical_trials"}},
    {"id": "comparison-no-medicine",
     "question": "compare two papers on retrieval augmented generation",
     "coverage": "focused",
     "forbidden": {"pubmed", "europe_pmc", "openfda", "clinical_trials"}},
    {"id": "biomedical-trial",
     "question": "recruiting clinical trial for a new therapy",
     "coverage": "focused", "domain": "biomedical",
     "required": {"pubmed", "europe_pmc", "clinical_trials"}},
    {"id": "regulatory-openfda",
     "question": "openFDA recall for a pacemaker",
     "coverage": "focused", "domain": "biomedical",
     "required": {"pubmed", "regulatory"}},
    {"id": "medical-device",
     "question": "medical device animation for a catheter",
     "coverage": "focused", "domain": "biomedical",
     "required": {"pubmed"}},
    # The four observed in the 2026-12-12 live runs. A proof, a Lean theorem and
    # a study question are academic+web questions and must never pull the
    # medical literature; the comparison names Python, so the keyword floor
    # routes it to computer_science.
    {"id": "algebraic-proof",
     "question": ("Explain why the sum of two odd integers is always even, "
                  "with a short algebraic proof."),
     "coverage": "focused",
     "required": {"wikipedia", "openalex"},
     "forbidden": {"pubmed", "europe_pmc", "openfda", "clinical_trials"}},
    {"id": "lean-theorem",
     "question": "Prove in Lean 4 that if n is a natural number then n + 0 = n.",
     "coverage": "focused",
     "required": {"wikipedia", "openalex"},
     "forbidden": {"pubmed", "europe_pmc", "openfda", "clinical_trials"}},
    {"id": "spaced-repetition",
     "question": "Does spaced repetition improve long-term retention?",
     "coverage": "focused",
     "required": {"wikipedia", "openalex"}},
    {"id": "python-vs-lean",
     "question": "Compare Python and Lean as tools for a math student.",
     "coverage": "focused", "domain": "computer_science",
     "required": {"wikipedia", "openalex"},
     "forbidden": {"pubmed", "europe_pmc", "openfda", "clinical_trials"}},
]


def evaluate(understand: Callable[..., Mapping[str, Any]]) -> Dict[str, Any]:
    rows = []
    for case in GOLD:
        route = understand(case["question"])
        types = set(route.get("source_types") or [])
        # controller probes are the operational set; map type words to adapters
        tools = {str(row.get("tool")) for row in
                 ((route.get("controller_plan") or {}).get("probes") or [])}
        selected = types | tools
        missing = sorted(set(case.get("required") or []) - selected)
        forbidden = sorted(set(case.get("forbidden") or []) & selected)
        ambiguous_ok = (not case.get("ambiguous") or bool(route.get("ambiguous")))
        coverage_ok = (not case.get("coverage") or route.get("coverage") == case["coverage"])
        rows.append({"id": case["id"], "ok": not missing and not forbidden and
                     ambiguous_ok and coverage_ok, "missing": missing,
                     "forbidden": forbidden, "coverage": route.get("coverage"),
                     "ambiguous": route.get("ambiguous")})
    passed = sum(1 for row in rows if row["ok"])
    return {"ok": passed == len(rows), "passed": passed, "total": len(rows),
            "rows": rows, "caveat": "small gold set; routing only, not answer quality"}


def main(argv=None) -> int:
    """Run the deterministic floor over the gold set; JSON, non-zero on failure."""
    import json
    import sys
    from .query_understanding import understand

    config = {"retrieval": {"query_understanding": {"enabled": False}}}
    result = evaluate(lambda question: understand(question, config=config))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
