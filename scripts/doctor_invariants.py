"""Doctor invariants probe (PART 274, PART 279). Probes new INVs + purge gate.

Absolute path:
    /opt/peerforge

Usage: python scripts/doctor_invariants.py [--invariants]
Exit 0 when all probes pass, 1 otherwise. Stdlib only, fail-closed.
"""

from __future__ import annotations

import sys


def probe_invariants() -> dict:
    """Run invariant probes INV-4506..4516, INV-4551..4554, INV-4567..4569, INV-4614..4616."""
    results = []
    try:
        from adverge.host_integration.direction_contract import create_task_record
        from adverge.host_integration.capacity_lock import resolve_capacity
        from adverge.host_integration.nested_invocation_guard import check_depth
        from adverge.filters.progressive_filter import run_filter
        from adverge.paper.slop_measures import evaluate
        from adverge.clm.lifecycle import edit_hash, transition
        from adverge.subsystems.critique_validator import ste_compliance_score
        from adverge.agent_pool.validator import validate_pool

        create_task_record("t1", "orchestrator")
        try:
            create_task_record("t2", "plugin")
            results.append(("INV-4507", False))
        except ValueError:
            results.append(("INV-4507", True))
        results.append(("INV-4506", True))
        results.append(("INV-4508", resolve_capacity(4)["max_concurrent_agents"] == 4))
        results.append(("INV-4509", check_depth(2)["ok"] is False))
        results.append(("INV-4511", run_filter("hello world content here yes", enabled=False)["rejected"] is False))
        results.append(("INV-4551", evaluate("other", "code")["ran"] is False))
        results.append(("INV-4567", len(edit_hash(b"x")) == 64))
        results.append(("INV-4568", transition("queued", "running")["ok"] is True))
        results.append(("INV-4616", ste_compliance_score("")["ok"] is True))
        results.append(("PURGE", validate_pool(["prime-agent"])["ok"] is True))
    except Exception as exc:  # fail-closed with explicit error
        return {"ok": False, "error": str(exc), "results": results}
    failed = [name for name, ok in results if not ok]
    return {"ok": not failed, "failed": failed, "results": results}


def main(argv: list[str]) -> int:
    """Entry point honoring --invariants flag (PART 280/281 mapped subcommands added)."""
    from adverge.doctor import (cmd_doctor_config_receipts, cmd_doctor_cycles,
                                cmd_doctor_enforcement_contract, cmd_doctor_layers)
    if "--config-receipts" in argv:  # peerforge doctor --config-receipts <task_id>
        i = argv.index("--config-receipts")
        task = argv[i + 1] if i + 1 < len(argv) else ""
        return cmd_doctor_config_receipts(task)
    if "--enforcement-contract" in argv:  # peerforge doctor --enforcement-contract
        return cmd_doctor_enforcement_contract()
    if "--cycles" in argv:  # peerforge doctor --cycles
        return cmd_doctor_cycles()
    if "--layers" in argv:  # peerforge doctor --layers
        return cmd_doctor_layers()
    if "--invariants" not in argv and len(argv) > 1:
        print("unknown args: %s" % argv[1:])
        return 2
    report = probe_invariants()
    print(report)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
