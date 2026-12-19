"""Research package: active learning, optimisation and ablations.

Absolute path:
    /opt/peerforge
"""

from adverge.research.ablation import main_effects, plan, summarise
from adverge.research.active_learning import (
    committee_disagreement,
    query_by_committee,
    query_by_uncertainty,
    rank_indices,
    uncertainty_scores,
)
from adverge.research.bayesian_optimization import (
    acquisition_score,
    load_trials,
    suggest,
)

__all__ = [
    "acquisition_score",
    "committee_disagreement",
    "load_trials",
    "main_effects",
    "plan",
    "query_by_committee",
    "query_by_uncertainty",
    "rank_indices",
    "suggest",
    "summarise",
    "uncertainty_scores",
]
