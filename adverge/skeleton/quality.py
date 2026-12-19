"""Four deterministic quality axes; no model judgment (SKEL-2)."""
from __future__ import annotations

from typing import Any, Dict

from .parser import Skeleton


def score(skeleton: Skeleton) -> Dict[str, Any]:
    functions = list(skeleton.functions())
    total = len(functions)
    if total == 0:
        return {"score": 0.0, "granularity": 0.0, "observability": 0.0,
                "contract_completeness": 0.0, "redundancy": 0.0}
    described = sum(1 for _, f in functions if f.get("description"))
    with_contracts = sum(1 for _, f in functions
                         if f.get("requires") or f.get("ensures"))
    # Granularity: a module with 1-8 functions is the useful band; far fewer is
    # coarse, far more is a monolith. The score falls symmetrically.
    per_module = [len(m.get("functions") or []) for m in skeleton.modules]
    granularity = sum(1.0 if 1 <= n <= 8 else max(0.0, 1.0 - abs(n - 4) / 12.0)
                      for n in per_module) / len(per_module)
    observability = described / total
    completeness = with_contracts / total
    names = [f["name"] for _, f in functions]
    redundancy = 1.0 - (len(names) - len(set(names))) / max(1, len(names))
    value = (0.3 * granularity + 0.25 * observability +
             0.35 * completeness + 0.1 * redundancy)
    return {"score": round(max(0.0, min(1.0, value)), 4),
            "granularity": round(granularity, 4),
            "observability": round(observability, 4),
            "contract_completeness": round(completeness, 4),
            "redundancy": round(redundancy, 4)}
