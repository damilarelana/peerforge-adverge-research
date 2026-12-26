#!/usr/bin/env python3
# adverge/integrity/harness_pair_telemetry.py — v9.2 PART 280 telemetry
# Telemetry-only. Never affects control flow.
# Invariants: INV-4849 (telemetry written on each Swarm Convergence / RSI run), INV-4850 (telemetry never gates)

import itertools
import json
import time
from pathlib import Path
from typing import Any, Dict, List


def record_pair_validity(
    task_dir: Path,
    harnesses: List[str],
    per_pair_pass: Dict[str, bool],
) -> None:
    """
    Append one record per unordered harness pair.
    per_pair_pass: {"<h1>|<h2>": bool} — pass = both agents in the pair produced
    verifications that passed the base gates AND were not runnable_invalid.
    """
    path = task_dir / "ledger" / "harness_pair_validity.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        for h1, h2 in itertools.combinations(sorted(harnesses), 2):
            key = f"{h1}|{h2}"
            fh.write(json.dumps({
                "timestamp": time.time(),
                "harness_a": h1,
                "harness_b": h2,
                "pair_pass": bool(per_pair_pass.get(key, False)),
            }, sort_keys=True) + "\n")
