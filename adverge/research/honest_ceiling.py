"""Honest ceiling primitives: seeds, sparse-data guard, conflicts, abstraction pick.

Absolute path:
    /opt/peerforge

``SeedLedger`` records the seed used per run id and flags staleness
when a seed is reused or a run re-registers. ``sparse_guard`` refuses
promotion below a sample threshold with an explicit reason.
``detect_conflicts`` flags contradictory outcomes recorded for the
same configuration. ``select_abstraction`` picks a candidate
heuristically and records the rationale alongside the scores so the
choice stays auditable.

This module never imports from ``adverge/core`` and uses only the
Python standard library.
"""

from __future__ import annotations

import math


def _number(value, label: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("%s must be numeric" % label) from exc
    if math.isnan(number) or math.isinf(number):
        raise ValueError("%s must be finite" % label)
    return number


class SeedLedger:
    """Records one seed per run id; reuse or re-registration is flagged stale."""

    def __init__(self) -> None:
        self._seeds: dict[str, int] = {}
        self._order: list[str] = []

    def record(self, run_id: str, seed: int) -> dict:
        """Record ``seed`` for ``run_id``; reports staleness explicitly."""
        if not isinstance(run_id, str) or not run_id:
            raise ValueError("run_id must be a non-empty string")
        try:
            seed_int = int(seed)
        except (TypeError, ValueError) as exc:
            raise ValueError("seed must be an int") from exc
        if isinstance(seed, bool):
            raise ValueError("seed must be an int")
        stale = False
        reason = "fresh registration"
        if run_id in self._seeds:
            stale = True
            reason = "run_id '%s' already registered with seed %d" % (run_id, self._seeds[run_id])
        elif seed_int in self._seeds.values():
            stale = True
            first = next(key for key in self._order if self._seeds[key] == seed_int)
            reason = "seed %d already used by run '%s'" % (seed_int, first)
        if run_id not in self._seeds:
            self._order.append(run_id)
        self._seeds[run_id] = seed_int
        return {"run_id": run_id, "seed": seed_int, "stale": stale, "reason": reason}

    def lookup(self, run_id: str) -> dict:
        """Return the recorded seed or an explicit missing report."""
        if not isinstance(run_id, str) or not run_id:
            raise ValueError("run_id must be a non-empty string")
        if run_id not in self._seeds:
            return {"run_id": run_id, "seed": None, "found": False, "reason": "run_id not recorded"}
        return {"run_id": run_id, "seed": self._seeds[run_id], "found": True, "reason": "recorded"}

    def runs(self) -> list[str]:
        """Run ids in registration order."""
        return list(self._order)


def sparse_guard(n: int, threshold: int = 5) -> dict:
    """Refuse promotion below ``threshold`` samples with an explicit reason."""
    try:
        count = int(n)
    except (TypeError, ValueError) as exc:
        raise ValueError("n must be an int") from exc
    try:
        limit = int(threshold)
    except (TypeError, ValueError) as exc:
        raise ValueError("threshold must be an int") from exc
    if isinstance(n, bool) or isinstance(threshold, bool):
        raise ValueError("n and threshold must be ints")
    if limit < 1:
        raise ValueError("threshold must be a positive int")
    if count < 0:
        raise ValueError("n must be non-negative")
    if count < limit:
        return {
            "promote": False,
            "n": count,
            "threshold": limit,
            "reason": "sparse data: %d samples below threshold %d; promotion refused" % (count, limit),
        }
    return {
        "promote": True,
        "n": count,
        "threshold": limit,
        "reason": "sufficient data: %d samples meet threshold %d" % (count, limit),
    }


def _config_key(config: dict) -> str:
    return repr(sorted(config.items()))


def detect_conflicts(results) -> dict:
    """Flag configs with contradictory outcomes beyond ``tolerance``.

    ``results`` is a sequence of ``{'config', 'value'}`` dicts. Two
    records for the same config conflict when their values differ by
    more than ``tolerance`` (default 0.0, exact inequality). Returns
    the conflict list plus per-config value ranges.
    """
    if results is None:
        raise ValueError("results must be a sequence, not None")
    try:
        items = list(results)
    except TypeError as exc:
        raise ValueError("results must be a sequence") from exc
    if len(items) == 0:
        raise ValueError("results must not be empty")
    tolerance = 0.0
    buckets: dict[str, dict] = {}
    for entry in items:
        if not isinstance(entry, dict) or not isinstance(entry.get("config"), dict):
            raise ValueError("each result must be a dict with a 'config' dict")
        value = _number(entry.get("value"), "result value")
        key = _config_key(entry["config"])
        slot = buckets.setdefault(key, {"config": dict(entry["config"]), "values": []})
        slot["values"].append(value)
    conflicts: list[dict] = []
    for key in sorted(buckets.keys()):
        slot = buckets[key]
        values = slot["values"]
        spread = max(values) - min(values) if len(values) > 1 else 0.0
        if len(values) > 1 and spread > tolerance:
            conflicts.append(
                {
                    "config": dict(slot["config"]),
                    "values": list(values),
                    "spread": spread,
                    "reason": "contradictory outcomes for same config (spread %.6g)" % spread,
                }
            )
    return {"conflicts": conflicts, "n_configs": len(buckets), "n_results": len(items)}


def select_abstraction(candidates) -> dict:
    """Pick the best candidate heuristically with a recorded rationale.

    Each candidate is ``{'name', 'score', 'cost'}``; the pick maximises
    ``score - 0.1 * cost``. Ties break by lower cost then name. Empty
    input raises ``ValueError``. The rationale names the winning
    criterion values and the runner-up margin.
    """
    if candidates is None:
        raise ValueError("candidates must be a non-empty sequence, not None")
    try:
        items = list(candidates)
    except TypeError as exc:
        raise ValueError("candidates must be a sequence") from exc
    if len(items) == 0:
        raise ValueError("candidates must not be empty")
    scored: list[tuple[float, float, str, dict]] = []
    for entry in items:
        if not isinstance(entry, dict):
            raise ValueError("each candidate must be a dict with 'name', 'score' and 'cost'")
        name = entry.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError("each candidate must carry a non-empty string 'name'")
        score = _number(entry.get("score"), "candidate score")
        cost = _number(entry.get("cost"), "candidate cost")
        if cost < 0:
            raise ValueError("candidate cost must be non-negative")
        utility = score - 0.1 * cost
        scored.append((utility, cost, name, {"name": name, "score": score, "cost": cost, "utility": utility}))
    scored.sort(key=lambda row: (-row[0], row[1], row[2]))
    winner = scored[0][3]
    margin = scored[0][0] - scored[1][0] if len(scored) > 1 else 0.0
    return {
        "pick": dict(winner),
        "rationale": "picked '%s' with utility %.6g (score %.6g minus 0.1 * cost %.6g); margin over runner-up %.6g"
        % (winner["name"], winner["utility"], winner["score"], winner["cost"], margin),
        "margin": margin,
        "ranked": [row[3] for row in scored],
    }
