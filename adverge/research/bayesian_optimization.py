"""Lightweight GP-free optimiser with an EI-flavoured acquisition score.

Absolute path:
    /opt/peerforge

Keeps a running best observation and scores candidates with an
Expected-Improvement-style term plus a distance-based exploration
bonus. Deterministic given ``seed``. Reads prior trials from a JSONL
trial log (corrupt lines skipped and counted) and appends newly
evaluated trials when an objective is supplied.

This module is self-contained and imports only the Python standard library.
"""

from __future__ import annotations

import json
import math
import os
import random

MAX_CONCURRENT_AGENTS = 4


def _check_bounds(bounds: dict) -> dict[str, tuple[float, float]]:
    if not isinstance(bounds, dict) or len(bounds) == 0:
        raise ValueError("bounds must be a non-empty dict of name -> (low, high)")
    cleaned: dict[str, tuple[float, float]] = {}
    for name in sorted(bounds.keys(), key=str):
        if not isinstance(name, str) or not name:
            raise ValueError("bound names must be non-empty strings")
        interval = bounds[name]
        if interval is None:
            raise ValueError("bound for '%s' must be a (low, high) pair" % name)
        try:
            low_raw, high_raw = interval
        except (TypeError, ValueError) as exc:
            raise ValueError("bound for '%s' must be a (low, high) pair" % name) from exc
        try:
            low = float(low_raw)
            high = float(high_raw)
        except (TypeError, ValueError) as exc:
            raise ValueError("bound for '%s' must be numeric" % name) from exc
        if math.isnan(low) or math.isnan(high) or math.isinf(low) or math.isinf(high):
            raise ValueError("bound for '%s' must be finite" % name)
        if low >= high:
            raise ValueError("bound for '%s' requires low < high" % name)
        cleaned[name] = (low, high)
    return cleaned


def load_trials(trials_jsonl_path: str) -> dict:
    """Load trials from JSONL; returns trials list plus skip counts.

    Missing files yield zero trials with ``missing: True``. Corrupt or
    schema-invalid lines are skipped and counted, never raised.
    """
    trials: list[dict] = []
    skipped = 0
    if not isinstance(trials_jsonl_path, str) or not trials_jsonl_path:
        raise ValueError("trials_jsonl_path must be a non-empty string")
    if not os.path.exists(trials_jsonl_path):
        return {"trials": trials, "loaded": 0, "skipped": 0, "missing": True}
    try:
        with open(trials_jsonl_path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except OSError as exc:
        return {"trials": trials, "loaded": 0, "skipped": 0, "missing": False, "error": str(exc)}
    for line in lines:
        text = line.strip()
        if not text:
            continue
        try:
            record = json.loads(text)
        except (json.JSONDecodeError, ValueError):
            skipped += 1
            continue
        if not isinstance(record, dict):
            skipped += 1
            continue
        params = record.get("params")
        value = record.get("value")
        if not isinstance(params, dict) or len(params) == 0:
            skipped += 1
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            skipped += 1
            continue
        if math.isnan(number) or math.isinf(number):
            skipped += 1
            continue
        trials.append({"params": dict(params), "value": number})
    return {"trials": trials, "loaded": len(trials), "skipped": skipped, "missing": False}


def _sample_uniform(rng: random.Random, bounds: dict[str, tuple[float, float]]) -> dict:
    return {name: rng.uniform(low, high) for name, (low, high) in bounds.items()}


def _normalise_distance(params: dict, other: dict, bounds: dict[str, tuple[float, float]]) -> float:
    total = 0.0
    for name, (low, high) in bounds.items():
        width = high - low
        if width <= 0:
            continue
        try:
            diff = (float(params.get(name, low)) - float(other.get(name, low))) / width
        except (TypeError, ValueError):
            diff = 1.0
        total += diff * diff
    if total <= 0:
        return 0.0
    return math.sqrt(total / max(1, len(bounds)))


def _idw_predict(candidate: dict, trials: list[dict], bounds: dict[str, tuple[float, float]]) -> float:
    """Inverse-distance-weighted prediction over observed trials."""
    if not trials:
        return 0.0
    numerator = 0.0
    denominator = 0.0
    for trial in trials:
        distance = _normalise_distance(candidate, trial.get("params", {}), bounds)
        if distance <= 1e-12:
            return float(trial.get("value", 0.0))
        weight = 1.0 / (distance + 1e-6)
        numerator += weight * float(trial.get("value", 0.0))
        denominator += weight
    if denominator <= 0:
        return 0.0
    return numerator / denominator


def _novelty(candidate: dict, trials: list[dict], bounds: dict[str, tuple[float, float]]) -> float:
    """Minimum normalised distance to any observed trial in [0, ~1.5]."""
    if not trials:
        return 1.0
    best = None
    for trial in trials:
        distance = _normalise_distance(candidate, trial.get("params", {}), bounds)
        if best is None or distance < best:
            best = distance
    return float(best) if best is not None else 1.0


def acquisition_score(candidate: dict, trials: list[dict], bounds: dict[str, tuple[float, float]], kappa: float = 1.0) -> float:
    """EI-flavoured score: improvement over running best plus novelty bonus."""
    try:
        explore = float(kappa)
    except (TypeError, ValueError) as exc:
        raise ValueError("kappa must be numeric") from exc
    if math.isnan(explore) or explore < 0:
        raise ValueError("kappa must be a non-negative finite number")
    if not trials:
        return explore * _novelty(candidate, trials, bounds)
    best = max(float(trial.get("value", 0.0)) for trial in trials)
    predicted = _idw_predict(candidate, trials, bounds)
    improvement = predicted - best
    if improvement < 0:
        improvement = 0.0
    novelty = _novelty(candidate, trials, bounds)
    return improvement + explore * novelty


def _append_trial(path: str, params: dict, value: float) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    record = {"params": dict(params), "value": float(value)}
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")


def suggest(
    trials_jsonl_path: str,
    bounds: dict,
    n_initial: int = 4,
    n_iter: int = 8,
    seed: int = 0,
    patience: int | None = None,
    kappa: float = 1.0,
    candidates_per_iter: int = 64,
    objective=None,
    maximise: bool = True,
) -> dict:
    """Suggest and optionally evaluate hyperparameter trials.

    Reads prior trials from ``trials_jsonl_path`` (missing file treated
    as empty history; corrupt lines skipped and counted), draws
    ``n_initial`` uniform samples, then runs up to ``n_iter``
    acquisition-guided iterations. Stops early when the best value has
    not improved for ``patience`` consecutive iterations. Deterministic
    for a fixed ``seed``. When ``objective`` (a callable mapping params
    to a finite float) is supplied, new trials are appended to the JSONL
    log as they are evaluated.
    """
    cleaned_bounds = _check_bounds(bounds)
    try:
        initial = int(n_initial)
        iterations = int(n_iter)
        per_iter = int(candidates_per_iter)
    except (TypeError, ValueError) as exc:
        raise ValueError("n_initial, n_iter and candidates_per_iter must be ints") from exc
    if initial < 0 or iterations < 0:
        raise ValueError("n_initial and n_iter must be non-negative")
    if per_iter < 1:
        raise ValueError("candidates_per_iter must be a positive int")
    try:
        seed_int = int(seed)
    except (TypeError, ValueError) as exc:
        raise ValueError("seed must be an int") from exc
    if patience is not None:
        try:
            patience_int = int(patience)
        except (TypeError, ValueError) as exc:
            raise ValueError("patience must be an int or None") from exc
        if patience_int < 1:
            raise ValueError("patience must be a positive int or None")
    else:
        patience_int = None
    if objective is not None and not callable(objective):
        raise ValueError("objective must be callable or None")

    rng = random.Random(seed_int)
    loaded = load_trials(trials_jsonl_path)
    trials: list[dict] = list(loaded.get("trials", []))
    skipped_corrupt = int(loaded.get("skipped", 0))

    def current_best():
        if not trials:
            return None
        values = [float(trial.get("value", 0.0)) for trial in trials]
        return max(values) if maximise else min(values)

    def improved(before, after) -> bool:
        if before is None:
            return True
        if maximise:
            return after > before
        return after < before

    suggestions: list[dict] = []
    evaluated = 0
    best_value = current_best()
    stalled = 0
    early_stopped = False

    def evaluate(params: dict):
        nonlocal best_value, stalled, evaluated
        record = {"params": dict(params), "value": None}
        if objective is None:
            suggestions.append(dict(params))
            return record
        raw = objective(dict(params))
        try:
            number = float(raw)
        except (TypeError, ValueError) as exc:
            raise ValueError("objective must return a finite float") from exc
        if math.isnan(number) or math.isinf(number):
            raise ValueError("objective must return a finite float")
        previous = best_value
        trials.append({"params": dict(params), "value": number})
        suggestions.append(dict(params))
        evaluated += 1
        _append_trial(trials_jsonl_path, params, number)
        best_value = current_best()
        if improved(previous, number if maximise else number):
            if previous is None:
                stalled = 0
            elif (maximise and number > previous) or ((not maximise) and number < previous):
                stalled = 0
            else:
                stalled += 1
        else:
            stalled += 1
        return {"params": dict(params), "value": number}

    for _ in range(initial):
        params = _sample_uniform(rng, cleaned_bounds)
        evaluate(params)
        if patience_int is not None and stalled >= patience_int and objective is not None:
            early_stopped = True
            break

    if not early_stopped:
        for _ in range(iterations):
            pool = [_sample_uniform(rng, cleaned_bounds) for _ in range(per_iter)]
            if maximise:
                ranked = sorted(
                    pool,
                    key=lambda candidate: (-acquisition_score(candidate, trials, cleaned_bounds, kappa), str(sorted(candidate.items()))),
                )
            else:
                mirrored = [{"params": trial["params"], "value": -float(trial["value"])} for trial in trials]
                ranked = sorted(
                    pool,
                    key=lambda candidate: (-acquisition_score(candidate, mirrored, cleaned_bounds, kappa), str(sorted(candidate.items()))),
                )
            evaluate(ranked[0])
            if patience_int is not None and stalled >= patience_int and objective is not None:
                early_stopped = True
                break

    return {
        "suggestions": suggestions,
        "best_params": dict(trials[-1]["params"]) if trials and objective is None else _best_params(trials, maximise),
        "best_value": best_value,
        "n_prior": int(loaded.get("loaded", 0)),
        "n_evaluated": evaluated,
        "n_skipped_corrupt": skipped_corrupt,
        "early_stopped": early_stopped,
        "seed": seed_int,
    }


def _best_params(trials: list[dict], maximise: bool):
    if not trials:
        return None
    key = max if maximise else min
    best = key(trials, key=lambda trial: float(trial.get("value", 0.0)))
    return dict(best.get("params", {}))
