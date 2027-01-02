"""Full-factorial ablation planner and main-effect analysis.

Absolute path:
    /opt/peerforge

``plan`` expands a factor-to-levels mapping into every configuration
(full factorial, deterministic ordering) with optional replicates.
``main_effects`` aggregates observed results into per-factor,
per-level means plus the delta between the best and worst level.

This module is self-contained and imports only the Python standard library.
"""

from __future__ import annotations

import itertools
import math


def _check_factors(factors: dict) -> dict[str, list]:
    if not isinstance(factors, dict) or len(factors) == 0:
        raise ValueError("factors must be a non-empty dict of name -> levels")
    cleaned: dict[str, list] = {}
    for name in sorted(factors.keys(), key=str):
        if not isinstance(name, str) or not name:
            raise ValueError("factor names must be non-empty strings")
        levels = factors[name]
        if levels is None:
            raise ValueError("factor '%s' levels must be a non-empty sequence" % name)
        try:
            level_list = list(levels)
        except TypeError as exc:
            raise ValueError("factor '%s' levels must be a sequence" % name) from exc
        if len(level_list) == 0:
            raise ValueError("factor '%s' must declare at least one level" % name)
        seen = set()
        unique = []
        for level in level_list:
            try:
                marker = ("hash", level)
                hash(level)
            except TypeError:
                marker = ("repr", repr(level))
            if marker in seen:
                continue
            seen.add(marker)
            unique.append(level)
        if len(unique) == 0:
            raise ValueError("factor '%s' must declare at least one level" % name)
        cleaned[name] = unique
    return cleaned


def plan(factors: dict, replicates: int = 1) -> list[dict]:
    """Expand factors into full-factorial configs (deterministic order).

    Each config is ``{"config": {factor: level}, "replicate": int}``.
    ``replicates`` must be >= 1. Single-factor inputs yield one config
    per level; empty factors raise ``ValueError``.
    """
    try:
        reps = int(replicates)
    except (TypeError, ValueError) as exc:
        raise ValueError("replicates must be an int >= 1") from exc
    if reps < 1:
        raise ValueError("replicates must be >= 1")
    cleaned = _check_factors(factors)
    names = sorted(cleaned.keys())
    levels = [cleaned[name] for name in names]
    configs: list[dict] = []
    for combo in itertools.product(*levels):
        mapping = {name: combo[position] for position, name in enumerate(names)}
        for rep in range(reps):
            configs.append({"config": dict(mapping), "replicate": rep})
    return configs


def _result_value(result) -> float:
    if not isinstance(result, dict):
        raise ValueError("each result must be a dict with 'config' and 'value'")
    if "config" not in result or "value" not in result:
        raise ValueError("each result must contain 'config' and 'value' keys")
    try:
        number = float(result["value"])
    except (TypeError, ValueError) as exc:
        raise ValueError("result value must be numeric") from exc
    if math.isnan(number) or math.isinf(number):
        raise ValueError("result value must be finite")
    return number


def main_effects(results) -> dict:
    """Compute per-factor level means and best-minus-worst deltas.

    ``results`` is a sequence of mappings with ``config`` and ``value`` keys.
    Returns a mapping of factor name to level means, best-minus-worst
    delta, best level and worst level, with deterministic key order. Empty results raise ``ValueError``.
    """
    if results is None:
        raise TypeError("results must be a sequence, not None")
    try:
        items = list(results)
    except TypeError as exc:
        raise TypeError("results must be a sequence") from exc
    if len(items) == 0:
        raise ValueError("results must not be empty")
    factor_names: set[str] = set()
    for result in items:
        if not isinstance(result, dict) or "config" not in result:
            raise ValueError("each result must contain a 'config' dict")
        config = result["config"]
        if not isinstance(config, dict):
            raise ValueError("result 'config' must be a dict")
        for name in config.keys():
            factor_names.add(name)
    if len(factor_names) == 0:
        raise ValueError("results contain no factor assignments")
    buckets: dict[str, dict[str, list[float]]] = {name: {} for name in factor_names}
    representatives: dict[str, dict[str, object]] = {name: {} for name in factor_names}
    for result in items:
        number = _result_value(result)
        config = result["config"]
        for name in factor_names:
            if name not in config:
                continue
            level = config[name]
            try:
                hash(level)
                key = "v:%s" % (level,)
            except TypeError:
                key = "r:%s" % (repr(level),)
            buckets[name].setdefault(key, []).append(number)
            if key not in representatives[name]:
                representatives[name][key] = level
    outcome: dict = {}
    for name in sorted(factor_names):
        level_keys = sorted(buckets[name].keys())
        if len(level_keys) == 0:
            raise ValueError("factor '%s' has no observations" % name)
        means: dict[str, float] = {}
        for key in level_keys:
            values = buckets[name][key]
            means[key] = sum(values) / len(values)
        ordered = sorted(means.items(), key=lambda kv: (kv[1], kv[0]))
        worst_key, worst_mean = ordered[0]
        best_key, best_mean = ordered[-1]
        outcome[name] = {
            "levels": {key: means[key] for key in level_keys},
            "level_values": {key: representatives[name][key] for key in level_keys},
            "delta": best_mean - worst_mean,
            "best_level": representatives[name][best_key],
            "worst_level": representatives[name][worst_key],
            "n_levels": len(level_keys),
            "n_observations": sum(len(buckets[name][key]) for key in level_keys),
        }
    return outcome


def summarise(results) -> dict:
    """Overall summary: count, mean, min, max over result values."""
    if results is None:
        raise TypeError("results must be a sequence, not None")
    try:
        items = list(results)
    except TypeError as exc:
        raise TypeError("results must be a sequence") from exc
    if len(items) == 0:
        raise ValueError("results must not be empty")
    values = [_result_value(result) for result in items]
    return {
        "count": len(values),
        "mean": sum(values) / len(values),
        "min": min(values),
        "max": max(values),
    }


# --- RES-01: the retrieval arm ---------------------------------------------
#
# `plan()` above expands a factor mapping into configurations. The retrieval arm
# is the one factor this product can actually run, and its measurement is a
# comparison of two claim sets rather than a mean: a report is an *extractive*
# list, so the question "would this finding exist without the evidence?" has a
# factual answer only when both arms produced a claim list.

#: The factor the deep-research loop can vary. One name, two levels.
RETRIEVAL_FACTOR = {"retrieval": ["on", "off"]}

#: The declared levels, in the order a pair is run. A pair is the unit: one arm
#: alone carries no attribution and is reported as such.
RETRIEVAL_LEVELS = ("on", "off")


def retrieval_ablation_plan(replicates: int = 1) -> list:
    """The pair to run: `[{"config": {"retrieval": "on"}, ...}, … "off"]`."""
    return plan(RETRIEVAL_FACTOR, replicates=replicates)


def _normalise_claim(text) -> str:
    """Identity for a finding across arms: its words, case-folded.

    The two arms quote the same sentence from the same source, so a whitespace or
    case difference is not a different finding. Punctuation is stripped and runs
    of whitespace collapse, nothing else: a stemmer would merge two claims the
    reader can tell apart.
    """
    words = [chunk for chunk in
             ''.join(ch if ch.isalnum() or ch.isspace() else ' '
                     for ch in str(text or '')).lower().split() if chunk]
    return ' '.join(words)


def attribute(on_claims, off_claims) -> dict:
    """How much of the grounded output survived without retrieval.

    ``on_claims`` and ``off_claims`` are sequences of claim texts (or mappings
    whose ``text``/``statement`` field carries the text). Returns:

    * ``n_on`` / ``n_off`` — accepted findings in each arm;
    * ``without_retrieval`` — findings the off arm produced. In this product the
      claims gate requires a source span, so a non-zero value here is either a
      real prior the gate accepted or a defect worth looking at; it is reported,
      never interpreted;
    * ``only_on`` — findings present with retrieval and absent without, i.e. the
      ones the evidence is responsible for;
    * ``attribution_ready`` — false when either arm produced nothing, because a
      comparison against an empty set is not evidence (INV-RES-03).
    """
    def texts(values):
        out = []
        for value in values or ():
            if isinstance(value, dict):
                out.append(value.get("text") or value.get("statement") or "")
            else:
                out.append(value)
        return [ _normalise_claim(t) for t in out if _normalise_claim(t) ]

    on = texts(on_claims)
    off = texts(off_claims)
    on_set, off_set = set(on), set(off)
    overlap = on_set & off_set
    only_on = on_set - off_set
    only_off = off_set - on_set
    ready = bool(on) and bool(off)
    # Distinct claims, because every other number here is a set operation: a
    # repeated finding must not inflate the count it is compared by.
    return {
        "n_on": len(on_set),
        "n_off": len(off_set),
        "without_retrieval": len(off_set),
        "only_on": len(only_on),
        "only_off": len(only_off),
        "shared": len(overlap),
        "attribution_ready": ready,
        "reason": "" if ready else (
            "on_arm_empty" if not on else "off_arm_empty"),
        "only_on_claims": sorted(only_on),
        "only_off_claims": sorted(only_off),
    }
