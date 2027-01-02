"""Property tests for routing-adjacent behaviour (hypothesis-free).

Absolute path:
    /opt/peerforge

Thirteen property tests over the real collaboration, observability and
research modules, using only :mod:`random` with fixed seeds for
reproducibility:

* blackboard cap (log-cap bound, subscriber cap, write/read round-trip),
* consensus determinism (order-independence, lowest-id tiebreak,
  quorum and voter-cap enforcement),
* metrics cardinality (cap bound, deterministic snapshot order),
* ablation factorial count (product-of-levels count, config uniqueness,
  main-effect delta sanity),
* AL budget clamp (pool-size clamp, empty/non-positive budgets,
  unit-interval scores, tie determinism).

Run with ``python -m pytest tests/property/test_routing_properties.py``.
"""

from __future__ import annotations

import math
import random
import unittest

from adverge.collaboration.blackboard import MAX_CONCURRENT_AGENTS, Blackboard
from adverge.collaboration.consensus import MAX_CONCURRENT_AGENTS as CONSENSUS_CAP
from adverge.collaboration.consensus import Consensus
from adverge.observability.metrics import MetricsRegistry
from adverge.research.ablation import main_effects, plan
from adverge.research.active_learning import (
    committee_disagreement,
    query_by_committee,
    query_by_uncertainty,
    rank_indices,
    uncertainty_scores,
)

SEED = 20260928
TRIALS = 200


def make_rng(offset: int = 0) -> random.Random:
    """Return a deterministically seeded generator for one test."""
    return random.Random(SEED + offset)


class BlackboardCapTests(unittest.TestCase):
    def test_log_cap_never_exceeded_under_random_writes(self) -> None:
        rng = make_rng(1)
        for trial in range(50):
            cap = rng.randint(1, 32)
            board = Blackboard(log_cap=cap)
            writes = rng.randint(0, 3 * cap + 5)
            for i in range(writes):
                board.write("ns%d" % rng.randint(0, 4), "k%d" % i, {"v": i})
            self.assertLessEqual(len(board.log()), cap)
            self.assertEqual(board.dropped_count, max(0, writes - cap))

    def test_subscriber_cap_enforced_at_four(self) -> None:
        self.assertEqual(MAX_CONCURRENT_AGENTS, 4)
        board = Blackboard()
        callbacks = [lambda record: None for _ in range(MAX_CONCURRENT_AGENTS)]
        for callback in callbacks:
            board.subscribe(callback)
        self.assertEqual(board.subscriber_count, MAX_CONCURRENT_AGENTS)
        with self.assertRaises(ValueError):
            board.subscribe(lambda record: None)

    def test_write_then_read_roundtrip_random_payloads(self) -> None:
        rng = make_rng(2)
        board = Blackboard()
        expected: dict[tuple[str, str], object] = {}
        for _ in range(TRIALS):
            namespace = "ns%d" % rng.randint(0, 7)
            key = "key%d" % rng.randint(0, 19)
            value = {
                "int": rng.randint(-1000, 1000),
                "float": rng.uniform(-1e3, 1e3),
                "flag": bool(rng.randint(0, 1)),
                "items": [rng.randint(0, 9) for _ in range(rng.randint(0, 5))],
            }
            board.write(namespace, key, value)
            expected[(namespace, key)] = value
        for (namespace, key), value in expected.items():
            self.assertEqual(board.read(namespace, key), value)


class ConsensusDeterminismTests(unittest.TestCase):
    def _voted_consensus(self, rng: random.Random, proposal_id: str) -> Consensus:
        table = Consensus()
        options = ["alpha", "beta", "gamma"]
        table.propose(proposal_id, "title-%s" % proposal_id, options=options)
        agents = ["agent%d" % i for i in range(rng.randint(1, CONSENSUS_CAP))]
        for agent in agents:
            table.vote(proposal_id, agent, rng.choice(options))
        return table

    def test_tally_deterministic_across_instances_and_orders(self) -> None:
        rng = make_rng(3)
        for _ in range(100):
            votes = [rng.choice(["alpha", "beta", "gamma"]) for _ in range(rng.randint(1, CONSENSUS_CAP))]
            first = Consensus()
            first.propose("p", "t", options=["alpha", "beta", "gamma"])
            second = Consensus()
            second.propose("p", "t", options=["alpha", "beta", "gamma"])
            for position, choice in enumerate(votes):
                first.vote("p", "agent%d" % position, choice)
            for position, choice in reversed(list(enumerate(votes))):
                second.vote("p", "agent%d" % position, choice)
            self.assertEqual(first.tally("p"), second.tally("p"))

    def test_tiebreak_favours_lowest_option_id(self) -> None:
        table = Consensus()
        table.propose("tie", "t", options=["beta", "alpha"])
        table.vote("tie", "agent0", "beta")
        table.vote("tie", "alpha-voter", "alpha")
        result = table.tally("tie", quorum=2)
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["winner"], "alpha")

    def test_quorum_and_voter_cap_enforced(self) -> None:
        rng = make_rng(4)
        self.assertEqual(CONSENSUS_CAP, 4)
        for _ in range(50):
            table = Consensus()
            table.propose("q", "t", options=["yes", "no"])
            voters = rng.randint(0, CONSENSUS_CAP)
            for i in range(voters):
                accepted = table.vote("q", "agent%d" % i, rng.choice(["yes", "no"]))
                self.assertTrue(accepted["accepted"])
            result = table.tally("q", quorum=min(2, CONSENSUS_CAP))
            if voters == 0:
                self.assertEqual(result["status"], "no-votes")
            elif voters < 2:
                self.assertEqual(result["status"], "quorum-unmet")
            else:
                self.assertEqual(result["status"], "passed")
        full = Consensus()
        full.propose("full", "t", options=["yes", "no"])
        for i in range(CONSENSUS_CAP):
            self.assertTrue(full.vote("full", "agent%d" % i, "yes")["accepted"])
        overflow = full.vote("full", "extra-agent", "yes")
        self.assertFalse(overflow["accepted"])
        self.assertEqual(overflow["reason"], "voter-cap-reached")


class MetricsCardinalityTests(unittest.TestCase):
    def test_cardinality_cap_holds_under_random_registrations(self) -> None:
        rng = make_rng(5)
        for _ in range(30):
            cap = rng.randint(1, 24)
            registry = MetricsRegistry(cardinality_cap=cap)
            for i in range(rng.randint(0, 4 * cap + 10)):
                kind = rng.choice(["counter", "gauge", "histogram"])
                name = "metric_%d" % rng.randint(0, 3 * cap + 5)
                labels = {"slot": str(i % (cap + 3))}
                if kind == "counter":
                    registry.inc_counter(name, 1.0, labels=labels)
                elif kind == "gauge":
                    registry.set_gauge(name, float(i), labels=labels)
                else:
                    registry.observe_histogram(name, float(i), labels=labels)
            self.assertLessEqual(registry.series_count, cap)

    def test_snapshot_order_deterministic_across_runs(self) -> None:
        rng = make_rng(6)
        names = ["m%d" % rng.randint(0, 50) for _ in range(60)]
        first = MetricsRegistry()
        second = MetricsRegistry()
        for name in names:
            first.inc_counter(name, 1.0)
        for name in reversed(names):
            second.inc_counter(name, 1.0)
        self.assertEqual(first.snapshot()["flat"], second.snapshot()["flat"])


class AblationFactorialTests(unittest.TestCase):
    def test_plan_count_equals_product_of_levels_times_replicates(self) -> None:
        rng = make_rng(7)
        for _ in range(100):
            factor_count = rng.randint(1, 4)
            factors: dict[str, list[int]] = {}
            product = 1
            for index in range(factor_count):
                levels = rng.randint(1, 4)
                factors["f%d" % index] = list(range(levels))
                product *= levels
            replicates = rng.randint(1, 3)
            configs = plan(factors, replicates=replicates)
            self.assertEqual(len(configs), product * replicates)

    def test_plan_configs_unique_per_replicate(self) -> None:
        rng = make_rng(8)
        for _ in range(60):
            factors = {"a": [0, 1], "b": ["x", "y", "z"][: rng.randint(1, 3)], "c": [True, False]}
            configs = plan(factors, replicates=2)
            seen: set[tuple] = set()
            for entry in configs:
                key = (tuple(sorted(entry["config"].items())), entry["replicate"])
                self.assertNotIn(key, seen)
                seen.add(key)

    def test_main_effects_delta_matches_best_minus_worst(self) -> None:
        rng = make_rng(9)
        factors = {"lr": [0.01, 0.1], "depth": [2, 4, 8]}
        configs = plan(factors)
        results = [
            {"config": entry["config"], "value": rng.uniform(0.0, 1.0) + (0.2 if entry["config"]["depth"] == 8 else 0.0)}
            for entry in configs
        ]
        effects = main_effects(results)
        for factor, summary in effects.items():
            means = list(summary["levels"].values())
            self.assertAlmostEqual(summary["delta"], max(means) - min(means))
            self.assertGreaterEqual(summary["delta"], 0.0)


class ActiveLearningBudgetTests(unittest.TestCase):
    def test_budget_clamped_to_pool_size(self) -> None:
        rng = make_rng(10)
        for _ in range(100):
            pool = rng.randint(1, 12)
            committee = 3
            predictions = [[rng.choice(["a", "b"]) for _ in range(committee)] for _ in range(pool)]
            oversized = pool + rng.randint(1, 10)
            picked = query_by_committee(predictions, committee_size=committee, budget=oversized)
            self.assertEqual(len(picked), pool)
            self.assertEqual(sorted(picked), list(range(pool)))

    def test_empty_pool_and_non_positive_budget_yield_empty(self) -> None:
        self.assertEqual(query_by_committee([], committee_size=3, budget=5), [])
        self.assertEqual(query_by_uncertainty([], budget=5), [])
        rng = make_rng(11)
        predictions = [[rng.choice(["a", "b"]) for _ in range(3)] for _ in range(4)]
        self.assertEqual(query_by_committee(predictions, committee_size=3, budget=0), [])
        self.assertEqual(query_by_committee(predictions, committee_size=3, budget=-2), [])
        self.assertEqual(query_by_uncertainty([0.1, 0.9], budget=0), [])

    def test_scores_bounded_and_ties_break_by_lower_index(self) -> None:
        rng = make_rng(12)
        for _ in range(100):
            size = rng.randint(1, 10)
            committee = 3
            predictions = [[rng.choice(["a", "b"]) for _ in range(committee)] for _ in range(size)]
            for score in committee_disagreement(predictions, committee):
                self.assertGreaterEqual(score, 0.0)
                self.assertLessEqual(score, 1.0)
            probs = [rng.uniform(0.0, 1.0) for _ in range(size)]
            for score in uncertainty_scores(probs):
                self.assertGreaterEqual(score, 0.0)
                self.assertLessEqual(score, 1.0)
        tied = [0.5, 0.5, 0.5]
        self.assertEqual(rank_indices(tied), [0, 1, 2])
        first = query_by_uncertainty([0.2, 0.8, 0.2], budget=2)
        second = query_by_uncertainty([0.2, 0.8, 0.2], budget=2)
        self.assertEqual(first, second)
        self.assertTrue(math.isfinite(sum(committee_disagreement([["a", "a", "b"]], 3))))


if __name__ == "__main__":
    unittest.main()
