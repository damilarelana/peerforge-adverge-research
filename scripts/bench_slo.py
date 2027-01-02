"""Local SLO load generator: exercise core surfaces and record measurements.

Absolute path:
    /opt/peerforge

Runs ``N`` seeded iterations against process-local instances of the
metrics registry, tracer, blackboard, consensus and the inference
shard-pool dispatcher (the local backend-dispatch path), records one
span per iteration, evaluates :mod:`adverge.observability.slo` with
:func:`measure`, and writes the outcome to
``workspace/slo_local_measurements.json``.

Every number in the output file is labeled
``environment: local-envelope (NOT production)`` and must never be read
as a production guarantee. Exit code is 0 on success; any unexpected
exception propagates with a traceback and a non-zero exit.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from adverge.collaboration.blackboard import Blackboard  # noqa: E402
from adverge.collaboration.consensus import Consensus  # noqa: E402
from adverge.inference_scaling.distributed import ShardPool  # noqa: E402
from adverge.observability.metrics import MetricsRegistry  # noqa: E402
from adverge.observability.slo import (  # noqa: E402
    DEFAULT_SLOS,
    STATUS_BREACHED,
    STATUS_OK,
    measure,
)
from adverge.observability.tracing import Tracer  # noqa: E402

AGENT_IDS = ("bench-agent-0", "bench-agent-1", "bench-agent-2", "bench-agent-3")
BACKEND_IDS = ("bench-backend-a", "bench-backend-b")
ENVIRONMENT_LABEL = "local-envelope (NOT production)"


def run_bench(iterations: int, seed: int) -> dict:
    """Execute the seeded workload and return the serialisable report."""
    if not isinstance(iterations, int) or isinstance(iterations, bool):
        raise TypeError("iterations must be an integer")
    if iterations < 1:
        raise ValueError("iterations must be at least 1")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise TypeError("seed must be an integer")
    rng = random.Random(seed)
    registry = MetricsRegistry()
    tracer = Tracer(service_name="bench_slo", enabled=True)
    board = Blackboard()
    consensus = Consensus(max_voters=4)
    pool = ShardPool(num_workers=2)
    assignment = pool.assign_shards(4)
    started = time.time()
    accepted_votes = 0
    injected_errors = 0
    for index in range(iterations):
        with tracer.start_span("bench.iteration", attributes={"iteration": str(index)}):
            registry.inc_counter("bench.requests", 1.0)
            key = "key-%d" % (index % 8)
            board.write("bench", key, {"iteration": index, "seed": seed}, actor="bench_slo")
            board.read("bench", key, default=None)
            proposal_id = "bench-prop-%d" % (index % 4)
            consensus.propose(
                proposal_id,
                title="bench proposal %d" % (index % 4),
                description="seeded local load proposal",
                options=["accept", "reject"],
                author="bench_slo",
            )
            agent = AGENT_IDS[index % len(AGENT_IDS)]
            choice = "accept" if rng.random() < 0.7 else "reject"
            ballot = consensus.vote(proposal_id, agent, choice)
            if ballot.get("accepted"):
                accepted_votes += 1
            shard_id = index % 4
            worker = assignment[shard_id]
            pool.submit(shard_id, {"iteration": index})
            pool.complete(shard_id, worker, {"ok": True})
            backend = BACKEND_IDS[index % len(BACKEND_IDS)]
            registry.inc_counter("bench.dispatch", 1.0, labels={"backend": backend})
            if rng.random() < 0.05:
                injected_errors += 1
                registry.inc_counter("bench.errors", 1.0)
                active = tracer.active_span()
                if active is not None:
                    active.set_attribute("error", "injected-fault")
    elapsed_s = time.time() - started
    dispatch_total = sum(
        registry.get_counter("bench.dispatch", labels={"backend": backend}) for backend in BACKEND_IDS
    )
    exported = tracer.export()
    records = exported.get("records", [])
    snapshot = registry.snapshot()
    results = measure(snapshot, records, slos=DEFAULT_SLOS)
    measurements = {name: item.to_dict() for name, item in results.items()}
    breached = sorted(name for name, item in results.items() if item.status == STATUS_BREACHED)
    healthy = sorted(name for name, item in results.items() if item.status == STATUS_OK)
    return {
        "environment": ENVIRONMENT_LABEL,
        "seed": seed,
        "iterations": iterations,
        "elapsed_seconds": elapsed_s,
        "span_count": len(records),
        "accepted_votes": accepted_votes,
        "injected_errors": injected_errors,
        "counter_summary": {
            "bench.requests": registry.get_counter("bench.requests"),
            "bench.errors": registry.get_counter("bench.errors"),
            "bench.dispatch": dispatch_total,
            "bench.dispatch_by_backend": {
                backend: registry.get_counter("bench.dispatch", labels={"backend": backend})
                for backend in BACKEND_IDS
            },
        },
        "measurements": measurements,
        "status_summary": {"ok": healthy, "breached": breached},
        "note": "Local-envelope numbers only; not production SLO evidence.",
    }


def main(argv: list[str] | None = None) -> int:
    """CLI entry point; writes the JSON report and prints a summary."""
    parser = argparse.ArgumentParser(description="Seeded local SLO load generator.")
    parser.add_argument("--iterations", type=int, default=200, help="Workload iterations (default 200).")
    parser.add_argument("--seed", type=int, default=7, help="Deterministic seed (default 7).")
    parser.add_argument(
        "--output",
        type=str,
        default=os.path.join(REPO_ROOT, "workspace", "slo_local_measurements.json"),
        help="Destination JSON path.",
    )
    args = parser.parse_args(argv)
    report = run_bench(iterations=args.iterations, seed=args.seed)
    parent = os.path.dirname(os.path.abspath(args.output))
    os.makedirs(parent, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    summary = report["status_summary"]
    print("bench_slo: iterations=%d seed=%d spans=%d elapsed=%.3fs" % (
        report["iterations"], report["seed"], report["span_count"], report["elapsed_seconds"]))
    print("bench_slo: counters requests=%s errors=%s dispatch=%s" % (
        report["counter_summary"]["bench.requests"],
        report["counter_summary"]["bench.errors"],
        report["counter_summary"]["bench.dispatch"]))
    print("bench_slo: ok=[%s] breached=[%s]" % (", ".join(summary["ok"]), ", ".join(summary["breached"])))
    for name in sorted(report["measurements"].keys()):
        item = report["measurements"][name]
        print("bench_slo: %s status=%s p50=%.2fms p95=%.2fms err=%.4f burn=%.3f" % (
            name, item["status"], item["observed_p50_ms"],
            item["observed_p95_ms"], item["observed_error_rate"], item["burn_rate"]))
    print("bench_slo: wrote %s" % args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
