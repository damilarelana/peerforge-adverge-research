#!/usr/bin/env python3
"""Probe every configured decision model and print the measured ranking.

    python3 scripts/decision_models.py                 # this host's config
    python3 scripts/decision_models.py --question "…"  # a different prompt
    python3 scripts/decision_models.py --json          # machine-readable

The probe is a diagnostic, not a gate: it makes one call per model with a
bounded timeout and reports what each returned. A model that is absent, paid,
rate-limited, unsupported at an endpoint or returns invalid JSON is recorded
with that reason. The deterministic floor is always measured last.

This is the evidence the register asks for: "test all decision model options to
ensure you properly pre-configure and pre-rank as failover to each other".
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.retrieval import decision_models, plan, query_understanding  # noqa: E402

DEFAULT_QUESTION = "summary of the Garou versus Saitama fight"


def _block() -> dict:
    try:
        config = json.loads((ROOT / "adverge" / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return ((config.get("retrieval") or {}).get("query_understanding") or {})


def _quality(answer: dict, question: str) -> dict:
    """A deterministic rubric, not a model opinion."""
    score = 0
    checks = {}
    domain = str(answer.get("domain") or "")
    checks["domain"] = domain in decision_models.DOMAINS
    checks["sources"] = isinstance(answer.get("source_types"), list)
    senses = answer.get("senses") or []
    labels = {str(row.get("label") or "").lower() for row in senses}
    checks["senses_distinct"] = (not senses or
                                 (len(labels) == len(senses)
                                  and question.lower() not in labels))
    checks["coverage"] = answer.get("coverage") in decision_models.COVERAGES
    checks["confidence"] = isinstance(answer.get("confidence"), (int, float))
    score = sum(1 for value in checks.values() if value)
    return {"score": score, "max": len(checks), "checks": checks}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--question", default=DEFAULT_QUESTION)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    block = _block()
    rows = []
    for row in decision_models._models(block):
        single = dict(block)
        single["models"] = [dict(row)]
        started = time.time()
        if str(row.get("kind") or "").lower() == "ask":
            result = decision_models.probe_medical(args.question, single)
            rows.append({
                "model": row.get("id"), "provider": row.get("provider", "ollama"),
                "kind": "ask", "status": result.get("status"),
                "answer": result.get("answer"), "confidence": result.get("confidence"),
                "ms": round((time.time() - started) * 1000),
                "quality": None,
            })
            continue
        result = decision_models.classify(args.question, single)
        answer = result.get("answer")
        rows.append({
            "model": row.get("id"), "provider": row.get("provider", "ollama"),
            "kind": "classifier", "status": (result.get("attempts") or [{}])[-1].get("status"),
            "answer": answer, "ms": round((time.time() - started) * 1000),
            "quality": _quality(answer, args.question) if answer else None,
        })
    fallback = query_understanding.understand(
        args.question, "general",
        {"retrieval": {"query_understanding": {"enabled": False}}})
    rows.append({
        "model": "deterministic-floor", "provider": "keyword", "kind": "floor",
        "status": "ok", "answer": {
            "domain": fallback["domain"], "coverage": fallback["coverage"],
            "source_types": fallback["source_types"],
            "confidence": fallback["confidence"],
        }, "ms": 0, "quality": _quality(fallback, args.question),
    })
    if args.json:
        print(json.dumps(rows, indent=2, sort_keys=True))
        return 0
    print("question: %s" % args.question)
    print("%-40s %-10s %-14s %-8s %-6s %s" %
          ("model", "kind", "status", "domain", "score", "coverage / sources"))
    for row in rows:
        answer = row.get("answer") or {}
        quality = row.get("quality") or {}
        if isinstance(answer, str):
            print("%-40s %-10s %-14s %-8s %-6s %s" % (
                str(row.get("model"))[:40], row.get("kind"), row.get("status"),
                answer, "—", "%s%%" % (round(float(row.get("confidence") or 0) * 100),)))
            continue
        sources = ",".join(answer.get("source_types") or [])
        print("%-40s %-10s %-14s %-8s %-6s %s" % (
            str(row.get("model"))[:40], row.get("kind"), row.get("status"),
            str(answer.get("domain") or "—"),
            "%s/%s" % (quality.get("score", "—"), quality.get("max", "—")),
            "%s / %s" % (answer.get("coverage") or "—", sources or "—")))
    print("\nThe ranking is the order in adverge/config.json "
          "retrieval.query_understanding.models; the first valid answer wins.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
