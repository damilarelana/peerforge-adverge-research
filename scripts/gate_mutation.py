#!/usr/bin/env python3
"""A bounded mutation probe for the two shared contract gates.

Full mutation testing (mutmut, cosmic-ray) over this suite would take hours and
would need a separate environment. This is the small, deterministic part that
buys most of the signal: three known defects are injected into a **temporary
copy** of the engine package, and the named, fixture-free test must fail for
each. A mutation that survives means the gate is vacuous, and the exit code is
1.

It never edits the working tree. The copy is removed in a `finally`, the probe
asserts that the imported `adverge` is the copy (not the checkout), and
`PYTHONDONTWRITEBYTECODE` is set so a mutated `.pyc` cannot leak back.

Usage:
    python3 scripts/gate_mutation.py            # JSON receipt, exit 0 when caught
    python3 scripts/gate_mutation.py --text     # one line per mutation
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA = "peerforge-gate-mutation/1"

APP_ROOT = Path(__file__).resolve().parent.parent

#: Each entry names one deliberate defect, the exact text it replaces (exactly
#: one occurrence, or the probe reports drift), and the fixture-free test that
#: must notice it. Add a row only with a test that fails without the fix.
MUTATIONS: List[Dict[str, str]] = [
    {
        "name": "run_contract.alias.stopped",
        "file": "adverge/run_contract.py",
        "find": '"stopped": "cancelled",',
        "replace": '"stopped": "completed",',
        "test": "tests/test_run_contract.py",
        "case": "test_the_legacy_spellings_map_without_losing_the_observed_word",
        "why": "a legacy spelling must keep its canonical target",
    },
    {
        "name": "run_contract.terminal_is_final",
        "file": "adverge/run_contract.py",
        "find": "    if source in TERMINAL:\n        return False",
        "replace": "    if source in TERMINAL:\n        return True",
        "test": "tests/test_run_contract.py",
        "case": "test_terminal_states_never_move_back_to_a_live_state",
        "why": "a terminal state must not move back to a live one",
    },
    {
        "name": "hardware.derivation.constant",
        "file": "adverge/hardware_envelope.py",
        "find": "_TOKENS_PER_HOUR_PER_TPS = Decimal(3600)",
        "replace": "_TOKENS_PER_HOUR_PER_TPS = Decimal(1800)",
        "test": "tests/test_hardware_envelope.py",
        "case": "test_the_shipped_t4_row_matches_the_reference_arithmetic",
        "why": "$/M must be the arithmetic the table's row implies",
    },
]

#: Loaded with the copy first on `sys.path`; the assertion is the guard that a
#: stale path or a cached bytecode file cannot make the probe read the checkout.
PROBE = r"""
import importlib.util
import sys
from pathlib import Path

tmp, test_path, case = sys.argv[1], sys.argv[2], sys.argv[3]
import adverge  # noqa: E402
source = Path(adverge.__file__).resolve()
assert source.is_relative_to(Path(tmp).resolve()), "imported %s, not the copy" % source
spec = importlib.util.spec_from_file_location("gate_test", test_path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
getattr(module, case)()
"""


def _commit(app: Path) -> str:
    try:
        done = subprocess.run(["git", "-C", str(app), "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, timeout=10)
        return done.stdout.strip() if done.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _environment() -> Dict[str, str]:
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)          # the copy, not an ambient app root, wins
    env["PYTHONDONTWRITEBYTECODE"] = "1"  # a mutated .pyc must not survive the run
    return env


def _run_case(tmp: Path, test_path: Path, case: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", PROBE, str(tmp), str(test_path), case],
        cwd=str(tmp), env=_environment(), capture_output=True, text=True, timeout=180)


def run(app_root: Optional[str] = None) -> Dict[str, Any]:
    """Run every registered mutation against a temporary copy of the engine."""
    app = Path(app_root) if app_root else APP_ROOT
    receipt: Dict[str, Any] = {
        "schema": SCHEMA,
        "commit": _commit(app),
        "control": {"passed": False, "cases": []},
        "mutations": [],
        "passed": False,
    }
    tmp = Path(tempfile.mkdtemp(prefix="pf-gate-mutation-"))
    try:
        shutil.copytree(app / "adverge", tmp / "adverge",
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        control_ok = True
        for mutation in MUTATIONS:
            done = _run_case(tmp, app / mutation["test"], mutation["case"])
            caught = done.returncode != 0
            receipt["control"]["cases"].append({
                "case": mutation["case"], "passed": not caught,
                "exit": done.returncode,
            })
            control_ok = control_ok and not caught
        receipt["control"]["passed"] = control_ok

        for mutation in MUTATIONS:
            target = tmp / mutation["file"]
            original = target.read_text(encoding="utf-8")
            occurrences = original.count(mutation["find"])
            entry: Dict[str, Any] = {
                "name": mutation["name"],
                "why": mutation["why"],
                "applied": occurrences == 1,
                "caught": False,
                "exit": None,
            }
            if occurrences == 1:
                target.write_text(original.replace(mutation["find"], mutation["replace"], 1),
                                  encoding="utf-8")
                try:
                    done = _run_case(tmp, app / mutation["test"], mutation["case"])
                finally:
                    target.write_text(original, encoding="utf-8")
                entry["exit"] = done.returncode
                entry["caught"] = done.returncode != 0
            else:
                entry["reason"] = ("the mutation targets %d occurrence(s) of its token; "
                                   "the source drifted" % occurrences)
            receipt["mutations"].append(entry)

        receipt["passed"] = control_ok and all(
            entry["applied"] and entry["caught"] for entry in receipt["mutations"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return receipt


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Inject known defects into a copy; "
                                                 "require the named gate to catch each.")
    parser.add_argument("--text", action="store_true", help="one line per mutation")
    args = parser.parse_args(argv)
    receipt = run()
    if args.text:
        for entry in receipt["mutations"]:
            print("%-40s %s" % (entry["name"], "caught" if entry["caught"] else "SURVIVED"))
        print("control %s" % ("passed" if receipt["control"]["passed"] else "FAILED"))
    else:
        print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
