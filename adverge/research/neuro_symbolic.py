"""Small-scope hybrid: symbolic feasibility filter plus acquisition-guided suggest.

Absolute path:
    /opt/peerforge

Constraint rules are plain predicates over trial parameter dicts with a
human-readable name each: range rules bound a numeric parameter,
enum rules restrict a parameter to an allowed set, and
mutual-exclusion rules forbid a pair of parameter values co-occurring.
``is_feasible`` checks a candidate and reports every violated rule;
``explain_rejection`` names the violated rules for one candidate.
``suggest`` draws uniform samples inside ``bounds`` (deterministic for
a fixed seed), scores them with the existing
``bayesian_optimization.acquisition_score``, rejects infeasible
candidates explicitly, and returns the best feasible candidate (or an
explicit all-rejected report).

This module has no framework dependencies and never imports from
``adverge/core``; only the Python standard library is used.
"""

from __future__ import annotations

import math
import random

from adverge.research.bayesian_optimization import _check_bounds, acquisition_score


def range_rule(param: str, low: float, high: float) -> dict:
    """Build a rule requiring ``low <= params[param] <= high`` numerically."""
    if not isinstance(param, str) or not param:
        raise ValueError("param must be a non-empty string")
    try:
        lo = float(low)
        hi = float(high)
    except (TypeError, ValueError) as exc:
        raise ValueError("low and high must be numeric") from exc
    if lo != lo or hi != hi or lo in (float("inf"), float("-inf")) or hi in (float("inf"), float("-inf")):
        raise ValueError("low and high must be finite")
    if lo > hi:
        raise ValueError("low must not exceed high")
    name = "range(%s in [%s, %s])" % (param, lo, hi)

    def check(params: dict) -> bool:
        value = params.get(param)
        try:
            number = float(value)
        except (TypeError, ValueError):
            return False
        if number != number:
            return False
        return lo <= number <= hi

    return {"name": name, "check": check, "kind": "range", "param": param, "low": lo, "high": hi}


def enum_rule(param: str, allowed) -> dict:
    """Build a rule requiring ``params[param]`` to be a member of ``allowed``."""
    if not isinstance(param, str) or not param:
        raise ValueError("param must be a non-empty string")
    try:
        options = list(allowed)
    except TypeError as exc:
        raise ValueError("allowed must be a non-empty sequence") from exc
    if len(options) == 0:
        raise ValueError("allowed must be a non-empty sequence")
    name = "enum(%s in %s)" % (param, sorted([repr(item) for item in options]))

    def check(params: dict) -> bool:
        return params.get(param) in options

    return {"name": name, "check": check, "kind": "enum", "param": param, "allowed": list(options)}


def mutual_exclusion_rule(param_a: str, value_a, param_b: str, value_b) -> dict:
    """Build a rule forbidding ``param_a == value_a`` together with ``param_b == value_b``."""
    for label, item in (("param_a", param_a), ("param_b", param_b)):
        if not isinstance(item, str) or not item:
            raise ValueError("%s must be a non-empty string" % label)
    name = "mutex(not (%s=%r and %s=%r))" % (param_a, value_a, param_b, value_b)

    def check(params: dict) -> bool:
        return not (params.get(param_a) == value_a and params.get(param_b) == value_b)

    return {
        "name": name,
        "check": check,
        "kind": "mutex",
        "param_a": param_a,
        "value_a": value_a,
        "param_b": param_b,
        "value_b": value_b,
    }


def _check_rules(rules) -> list[dict]:
    if rules is None:
        raise ValueError("rules must be a sequence, not None")
    try:
        items = list(rules)
    except TypeError as exc:
        raise ValueError("rules must be a sequence") from exc
    for rule in items:
        if not isinstance(rule, dict) or not isinstance(rule.get("name"), str) or not rule["name"]:
            raise ValueError("each rule must be a dict with a non-empty 'name'")
        if not callable(rule.get("check")):
            raise ValueError("rule '%s' must carry a callable 'check'" % rule.get("name"))
    return items


def is_feasible(candidate: dict, rules) -> dict:
    """Check one candidate; returns feasibility plus violated rule names."""
    if not isinstance(candidate, dict):
        raise ValueError("candidate must be a dict")
    checked = _check_rules(rules)
    violated: list[str] = []
    for rule in checked:
        try:
            ok = bool(rule["check"](dict(candidate)))
        except Exception:
            ok = False
        if not ok:
            violated.append(rule["name"])
    return {"feasible": len(violated) == 0, "violated": violated, "candidate": dict(candidate)}


def explain_rejection(candidate: dict, rules) -> dict:
    """Name the violated rules for one candidate with a readable reason."""
    report = is_feasible(candidate, rules)
    if report["feasible"]:
        return {"rejected": False, "reason": "candidate satisfies all rules", "violated": []}
    names = report["violated"]
    return {
        "rejected": True,
        "reason": "candidate violates %d rule(s): %s" % (len(names), "; ".join(names)),
        "violated": names,
    }


def suggest(
    trials: list[dict],
    bounds: dict,
    rules,
    n_candidates: int = 64,
    seed: int = 0,
    kappa: float = 1.0,
) -> dict:
    """Sample candidates, drop infeasible ones explicitly, score the rest.

    Returns the best feasible candidate by ``acquisition_score`` plus
    the explicit rejection list. When every candidate is infeasible the
    result carries ``candidate: None`` with reason ``all-rejected``.
    Deterministic for a fixed ``seed``.
    """
    cleaned_bounds = _check_bounds(bounds)
    checked_rules = _check_rules(rules)
    try:
        count = int(n_candidates)
    except (TypeError, ValueError) as exc:
        raise ValueError("n_candidates must be a positive int") from exc
    if count < 1:
        raise ValueError("n_candidates must be a positive int")
    try:
        seed_int = int(seed)
    except (TypeError, ValueError) as exc:
        raise ValueError("seed must be an int") from exc
    if not isinstance(trials, list):
        raise ValueError("trials must be a list")
    history: list[dict] = []
    for entry in trials:
        if not isinstance(entry, dict) or not isinstance(entry.get("params"), dict):
            raise ValueError("each trial must be a dict with a 'params' dict")
        try:
            value = float(entry.get("value"))
        except (TypeError, ValueError) as exc:
            raise ValueError("each trial value must be numeric") from exc
        if math.isnan(value) or math.isinf(value):
            raise ValueError("each trial value must be finite")
        history.append({"params": dict(entry["params"]), "value": value})
    rng = random.Random(seed_int)
    feasible: list[tuple[float, dict]] = []
    rejected: list[dict] = []
    for _ in range(count):
        candidate = {name: rng.uniform(low, high) for name, (low, high) in cleaned_bounds.items()}
        report = is_feasible(candidate, checked_rules)
        if not report["feasible"]:
            rejected.append({"candidate": dict(candidate), "violated": report["violated"]})
            continue
        score = acquisition_score(candidate, history, cleaned_bounds, kappa)
        feasible.append((float(score), candidate))
    if not feasible:
        return {
            "candidate": None,
            "score": None,
            "reason": "all-rejected",
            "n_considered": count,
            "n_feasible": 0,
            "rejected": rejected,
            "seed": seed_int,
        }
    feasible.sort(key=lambda item: (-item[0], str(sorted(item[1].items()))))
    best_score, best = feasible[0]
    return {
        "candidate": dict(best),
        "score": best_score,
        "reason": "best-feasible",
        "n_considered": count,
        "n_feasible": len(feasible),
        "rejected": rejected,
        "seed": seed_int,
    }
