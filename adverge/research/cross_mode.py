"""Cross-mode utilities: explanations, preference ranking, mode dispatch.

Absolute path:
    /opt/peerforge

``explain_trial`` builds a structured, numbers-only explanation for one
trial from ``ablation.main_effects`` plus best-vs-baseline deltas (no
language-model involvement). ``distill_preferences`` runs a
deterministic contrastive perceptron update over winner/loser parameter
vectors and returns a weight vector with a ``rank`` callable.
``consume`` dispatches a mode output dict to an explicit per-mode
handler and raises ``ValueError`` for unknown modes.

This module never imports from ``adverge/core`` and uses only the
Python standard library.
"""

from __future__ import annotations

import math

from adverge.research.ablation import main_effects

BASELINE_MODES = ("explain", "rank", "route")


def _number(value, label: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("%s must be numeric" % label) from exc
    if math.isnan(number) or math.isinf(number):
        raise ValueError("%s must be finite" % label)
    return number


def explain_trial(trials, trial_id) -> dict:
    """Explain one trial with main effects and best-vs-baseline deltas.

    ``trials`` is a sequence of ``{'id', 'config', 'value'}`` dicts.
    The baseline is the mean of all other trials; the best is the
    maximum value. Factor contributions come from
    ``ablation.main_effects`` level means for the explained trial's
    levels. Unknown ``trial_id`` raises ``ValueError``.
    """
    if trials is None:
        raise ValueError("trials must be a sequence, not None")
    try:
        items = list(trials)
    except TypeError as exc:
        raise ValueError("trials must be a sequence") from exc
    if len(items) == 0:
        raise ValueError("trials must not be empty")
    target = None
    for entry in items:
        if not isinstance(entry, dict):
            raise ValueError("each trial must be a dict with 'id', 'config' and 'value'")
        if entry.get("id") == trial_id:
            target = entry
    if target is None:
        raise ValueError("unknown trial_id: %r" % (trial_id,))
    if not isinstance(target.get("config"), dict):
        raise ValueError("target trial must carry a 'config' dict")
    values: list[float] = []
    results: list[dict] = []
    for entry in items:
        if not isinstance(entry.get("config"), dict):
            raise ValueError("each trial must carry a 'config' dict")
        number = _number(entry.get("value"), "trial value")
        values.append(number)
        results.append({"config": dict(entry["config"]), "value": number})
    target_value = _number(target.get("value"), "target trial value")
    others = [number for entry, number in zip(items, values) if entry.get("id") != trial_id]
    baseline = sum(others) / len(others) if others else target_value
    best = max(values)
    effects = main_effects(results)
    contributions: dict[str, dict] = {}
    for factor in sorted(effects.keys()):
        info = effects[factor]
        level = target["config"].get(factor)
        mean_for_level = None
        mean_overall = sum(info["levels"].values()) / len(info["levels"]) if info["levels"] else 0.0
        for key, representative in info.get("level_values", {}).items():
            if representative == level:
                mean_for_level = info["levels"][key]
                break
        contributions[factor] = {
            "level": level,
            "level_mean": mean_for_level,
            "overall_mean": mean_overall,
            "contribution": (mean_for_level - mean_overall) if mean_for_level is not None else None,
            "delta_best_worst": info["delta"],
        }
    return {
        "trial_id": trial_id,
        "value": target_value,
        "baseline_mean": baseline,
        "best_value": best,
        "delta_vs_baseline": target_value - baseline,
        "delta_vs_best": target_value - best,
        "is_best": target_value == best,
        "factor_contributions": contributions,
    }


def _vectorise(params: dict, names: list[str]) -> list[float]:
    vector: list[float] = []
    for name in names:
        value = params.get(name, 0.0)
        if isinstance(value, bool):
            vector.append(1.0 if value else 0.0)
        elif isinstance(value, (int, float)):
            number = float(value)
            if math.isnan(number) or math.isinf(number):
                raise ValueError("param '%s' must be finite" % name)
            vector.append(number)
        elif isinstance(value, str):
            vector.append(float(len(value)))
        else:
            raise ValueError("param '%s' has unsupported type %s" % (name, type(value).__name__))
    return vector


def distill_preferences(pairs, learning_rate: float = 1.0, epochs: int = 10) -> dict:
    """Contrastive perceptron ranking over winner/loser param vectors.

    ``pairs`` is a non-empty sequence of ``(winner_params, loser_params)``
    mappings sharing one numeric feature space. Returns
    ``{'weights', 'feature_names', 'rank'}`` where ``rank(candidates)``
    orders candidate param dicts by descending score. Deterministic:
    pairs are visited in order, ties broken by sorted repr. Empty
    ``pairs`` raises ``ValueError``.
    """
    if pairs is None:
        raise ValueError("pairs must be a non-empty sequence, not None")
    try:
        items = list(pairs)
    except TypeError as exc:
        raise ValueError("pairs must be a sequence") from exc
    if len(items) == 0:
        raise ValueError("pairs must not be empty")
    try:
        rate = float(learning_rate)
    except (TypeError, ValueError) as exc:
        raise ValueError("learning_rate must be numeric") from exc
    if rate <= 0 or math.isnan(rate) or math.isinf(rate):
        raise ValueError("learning_rate must be a positive finite number")
    try:
        rounds = int(epochs)
    except (TypeError, ValueError) as exc:
        raise ValueError("epochs must be a positive int") from exc
    if rounds < 1:
        raise ValueError("epochs must be a positive int")
    names: list[str] = []
    seen: set[str] = set()
    cleaned: list[tuple[dict, dict]] = []
    for entry in items:
        if not isinstance(entry, (list, tuple)) or len(entry) != 2:
            raise ValueError("each pair must be a (winner, loser) 2-tuple of dicts")
        winner, loser = entry
        if not isinstance(winner, dict) or not isinstance(loser, dict):
            raise ValueError("winner and loser must both be dicts")
        if len(winner) == 0 or len(loser) == 0:
            raise ValueError("winner and loser must be non-empty dicts")
        cleaned.append((dict(winner), dict(loser)))
        for params in (winner, loser):
            for key in params.keys():
                if key not in seen:
                    seen.add(key)
                    names.append(str(key))
    names = sorted(names)
    weights = [0.0 for _ in names]
    for _ in range(rounds):
        for winner, loser in cleaned:
            diff = [a - b for a, b in zip(_vectorise(winner, names), _vectorise(loser, names))]
            score = sum(w * d for w, d in zip(weights, diff))
            if score <= 0:
                weights = [w + rate * d for w, d in zip(weights, diff)]

    def rank(candidates) -> list[dict]:
        if candidates is None:
            raise ValueError("candidates must be a sequence, not None")
        try:
            rows = list(candidates)
        except TypeError as exc:
            raise ValueError("candidates must be a sequence") from exc
        scored: list[tuple[float, str, dict]] = []
        for entry in rows:
            if not isinstance(entry, dict):
                raise ValueError("each candidate must be a dict")
            vector = _vectorise(entry, names)
            total = sum(w * v for w, v in zip(weights, vector))
            scored.append((total, repr(sorted(entry.items())), dict(entry)))
        scored.sort(key=lambda row: (-row[0], row[1]))
        return [{"params": row[2], "score": row[0]} for row in scored]

    return {"weights": {name: weights[i] for i, name in enumerate(names)}, "feature_names": list(names), "rank": rank}


def _handle_explain(payload: dict) -> dict:
    trials = payload.get("trials")
    trial_id = payload.get("trial_id")
    if trial_id is None:
        raise ValueError("explain mode requires 'trial_id'")
    return {"mode": "explain", "result": explain_trial(trials, trial_id)}


def _handle_rank(payload: dict) -> dict:
    pairs = payload.get("pairs")
    candidates = payload.get("candidates", [])
    model = distill_preferences(pairs)
    return {"mode": "rank", "result": model["rank"](candidates), "weights": model["weights"]}


def _handle_route(payload: dict) -> dict:
    score = _number(payload.get("complexity_score"), "complexity_score")
    tier = "simple" if score < 0.33 else ("standard" if score < 0.66 else "deep")
    return {"mode": "route", "result": {"tier": tier, "score": score}}


_HANDLERS = {"explain": _handle_explain, "rank": _handle_rank, "route": _handle_route}


def consume(mode_output: dict) -> dict:
    """Dispatch a mode output dict to its explicit handler."""
    if not isinstance(mode_output, dict):
        raise ValueError("mode_output must be a dict")
    mode = mode_output.get("mode")
    if not isinstance(mode, str) or not mode:
        raise ValueError("mode_output must carry a non-empty string 'mode'")
    handler = _HANDLERS.get(mode)
    if handler is None:
        raise ValueError("unknown mode '%s'; known modes: %s" % (mode, sorted(_HANDLERS.keys())))
    return handler(dict(mode_output))
