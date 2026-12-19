"""Active-learning query strategies (framework-free, stdlib only).

Absolute path:
    /opt/peerforge

Implements query-by-committee disagreement scoring (vote entropy) and
least-confidence uncertainty sampling using only the Python standard
library plus ``math``. Ranking is deterministic: items are ordered by
descending score with the pool index as tiebreaker.

This module is self-contained and imports only the Python standard library.
"""

from __future__ import annotations

import math

MIN_COMMITTEE_SIZE = 3


def _vote_entropy(votes) -> float:
    """Normalised vote entropy in [0, 1] for one item's committee votes."""
    counts: dict = {}
    total = 0
    for vote in votes:
        key = vote
        try:
            hash(key)
        except TypeError:
            key = str(key)
        counts[key] = counts.get(key, 0) + 1
        total += 1
    if total == 0:
        return 0.0
    members = len(counts)
    if members <= 1:
        return 0.0
    entropy = 0.0
    for count in counts.values():
        prob = count / total
        if prob > 0:
            entropy -= prob * math.log(prob)
    ceiling = math.log(members)
    if ceiling <= 0:
        return 0.0
    score = entropy / ceiling
    if score < 0.0:
        return 0.0
    if score > 1.0:
        return 1.0
    return score


def _as_float(value, default: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(number) or math.isinf(number):
        return default
    return number


def committee_disagreement(predictions_per_item, committee_size: int) -> list[float]:
    """Score every pool item by committee disagreement in [0, 1].

    ``predictions_per_item`` is a sequence with one entry per pool item;
    each entry holds the committee predictions for that item. Entries that
    are not sized ``committee_size`` raise ``ValueError``.
    """
    if not isinstance(committee_size, int) or committee_size < MIN_COMMITTEE_SIZE:
        raise ValueError("committee_size must be an int >= %d" % MIN_COMMITTEE_SIZE)
    if predictions_per_item is None:
        raise TypeError("predictions_per_item must be a sequence, not None")
    try:
        items = list(predictions_per_item)
    except TypeError as exc:
        raise TypeError("predictions_per_item must be a sequence") from exc
    scores: list[float] = []
    for position, votes in enumerate(items):
        if votes is None:
            raise ValueError("item %d predictions must not be None" % position)
        try:
            vote_list = list(votes)
        except TypeError as exc:
            raise ValueError("item %d predictions must be a sequence" % position) from exc
        if len(vote_list) != committee_size:
            raise ValueError(
                "item %d has %d predictions, expected committee_size=%d"
                % (position, len(vote_list), committee_size)
            )
        scores.append(_vote_entropy(vote_list))
    return scores


def uncertainty_scores(probabilities) -> list[float]:
    """Least-confidence uncertainty in [0, 1] for top-class probabilities.

    Accepts values in [0, 1]; out-of-range or non-numeric entries are
    clamped/neutralised instead of raising, so corrupt inputs degrade
    gracefully. Empty input yields an empty list.
    """
    if probabilities is None:
        raise TypeError("probabilities must be a sequence, not None")
    try:
        values = list(probabilities)
    except TypeError as exc:
        raise TypeError("probabilities must be a sequence") from exc
    scores: list[float] = []
    for value in values:
        try:
            prob = float(value)
        except (TypeError, ValueError):
            scores.append(0.0)
            continue
        if math.isnan(prob) or math.isinf(prob):
            scores.append(0.0)
            continue
        if prob < 0.0:
            prob = 0.0
        if prob > 1.0:
            prob = 1.0
        scores.append(1.0 - prob)
    return scores


def rank_indices(scores) -> list[int]:
    """Rank pool indices by descending score; ties break by lower index."""
    if scores is None:
        raise TypeError("scores must be a sequence, not None")
    try:
        values = list(scores)
    except TypeError as exc:
        raise TypeError("scores must be a sequence") from exc
    cleaned: list[float] = []
    for position, value in enumerate(values):
        number = _as_float(value, default=0.0)
        cleaned.append(number)
    return sorted(range(len(cleaned)), key=lambda i: (-cleaned[i], i))


def query_by_committee(predictions_per_item, committee_size: int = MIN_COMMITTEE_SIZE, budget: int = 1) -> list[int]:
    """Return up to ``budget`` pool indices ranked by disagreement.

    Deterministic under ties (lower pool index first). An empty pool
    yields an empty list; ``budget`` larger than the pool is clamped to
    the pool size; non-positive budgets yield an empty list.
    """
    if not isinstance(committee_size, int) or committee_size < MIN_COMMITTEE_SIZE:
        raise ValueError("committee_size must be an int >= %d" % MIN_COMMITTEE_SIZE)
    try:
        allowance = int(budget)
    except (TypeError, ValueError) as exc:
        raise ValueError("budget must be an int") from exc
    if predictions_per_item is None:
        raise TypeError("predictions_per_item must be a sequence, not None")
    try:
        items = list(predictions_per_item)
    except TypeError as exc:
        raise TypeError("predictions_per_item must be a sequence") from exc
    if len(items) == 0:
        return []
    if allowance <= 0:
        return []
    scores = committee_disagreement(items, committee_size)
    ranked = rank_indices(scores)
    return ranked[: min(allowance, len(ranked))]


def query_by_uncertainty(probabilities, budget: int = 1) -> list[int]:
    """Return up to ``budget`` indices ranked by least-confidence score."""
    try:
        allowance = int(budget)
    except (TypeError, ValueError) as exc:
        raise ValueError("budget must be an int") from exc
    scores = uncertainty_scores(probabilities)
    if not scores or allowance <= 0:
        return []
    ranked = rank_indices(scores)
    return ranked[: min(allowance, len(ranked))]
