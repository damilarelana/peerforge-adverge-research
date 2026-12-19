# adverge/retrieval/microarch_probe.py
"""CPU microarchitectural probe for the retrieval hot path.

Store-forwarding failures — a narrow store followed by an overlapping wide load —
cost 14–19 cycles on x86, and they are invisible in wall-clock benchmarks of a
network-bound pipeline: the request waits on a socket for milliseconds and the
stalls disappear into the noise. This module measures them directly, with
`perf stat`, on the pure-compute modules of the retrieval package and nowhere
else.

Three rules make the number trustworthy:

* **Scoped.** Only a module under `adverge/retrieval/` is measured (INV-5891).
  A network adapter's failures belong to the socket, not to the code.
* **Honest about absence.** No `perf`, no event for the architecture, too few
  calls, or a parse failure all return `skipped` with a reason. Never `0`: a zero
  is a measurement, and none of those cases is one.
* **Platform-relative.** `ld_blocks.store_forward` is an x86 event and
  `ld_blocks_partial` is an ARM event with a different definition. Both are
  reported with `platform_relative: True`, so nothing compares an ARM count to an
  x86 budget (INV-5893).
"""
import platform
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List

# The retrieval package. A resolved path must sit under it; a string prefix would
# accept `/tmp/adverge/retrieval/x.py` and measure a stranger's code.
SCOPE = Path(__file__).resolve().parent

X86_EVENTS = ["ld_blocks.store_forward"]
ARM_EVENTS = ["ld_blocks_partial"]

# Below this the sampling error is larger than the budget being checked.
MIN_CALLS = 100_000


def _perf_available() -> bool:
    """Whether `perf` is installed and runnable. Its absence is normal on CI."""
    try:
        subprocess.run(["perf", "--version"], capture_output=True, check=True)
        return True
    except Exception:
        return False


def _events_for_platform(machine: "str | None" = None) -> List[str]:
    """The event names for this architecture, or an empty list for an unknown one."""
    name = (machine if machine is not None else platform.machine() or "").lower()
    if name in ("x86_64", "amd64", "i686", "i386"):
        return list(X86_EVENTS)
    if name in ("aarch64", "arm64"):
        return list(ARM_EVENTS)
    return []


def in_scope(module_path: Path) -> bool:
    """True when the module resolves under `adverge/retrieval/`.

    Resolved on both sides: `is_relative_to` on an unresolved path compares
    strings, and a relative path from another directory would either pass wrongly
    or fail for the right module.
    """
    try:
        return Path(module_path).resolve().is_relative_to(SCOPE)
    except (OSError, ValueError):
        return False


def measure_hot_path(module_path: Path, n_calls: int = 1_000_000) -> Dict:
    """Measure store-forwarding failures per million calls for one module.

    The module must expose `--bench --calls N` (the convention every module in
    the retrieval package that has a hot path follows); a module that does not is
    a `skipped: no_benchmark` rather than a crash.

    Returns one of:

    * `{"failures_per_million_calls": float, "events": [...], "platform": ...,
        "platform_relative": True}` — a measurement
    * `{"skipped": "<reason>", "platform": ...}` — not measured, with the reason
    """
    if not in_scope(module_path):
        return {"skipped": "outside_scope", "platform": platform.machine()}
    if n_calls < MIN_CALLS:
        return {"skipped": "too_few_calls", "platform": platform.machine()}
    if not _perf_available():
        return {"skipped": "perf_not_available", "platform": platform.machine()}
    events = _events_for_platform()
    if not events:
        return {"skipped": "no_platform_event", "platform": platform.machine()}

    path = Path(module_path)
    cmd = ["perf", "stat", "-e", ",".join(events),
           sys.executable, str(path), "--bench", "--calls", str(n_calls)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        return {"skipped": "timeout", "platform": platform.machine()}
    except Exception:
        return {"skipped": "perf_not_available", "platform": platform.machine()}

    failures = 0
    found = False
    for event in events:
        match = re.search(r"([\d,]+)\s+%s" % re.escape(event), proc.stderr or "")
        if match:
            failures += int(match.group(1).replace(",", ""))
            found = True
    if not found:
        # perf ran and printed no counter: either the event is not supported by
        # this kernel or the benchmark never started. Both are "not measured".
        return {"skipped": "no_counter", "platform": platform.machine()}
    return {
        "failures_per_million_calls": failures / (n_calls / 1_000_000),
        "events": events,
        "platform": platform.machine(),
        "platform_relative": True,
    }


def within_budget(result: Dict, failures_per_million_calls: int) -> Dict:
    """Compare a measurement to the configured budget, without inventing one.

    A skipped measurement is `met: None` — the budget was not checked, which is
    neither passing nor failing. That distinction is what stops a CI machine
    without `perf` from reporting a clean bill of health.
    """
    if "skipped" in result:
        return {"met": None, "skipped": result["skipped"]}
    measured = result["failures_per_million_calls"]
    return {"met": measured <= failures_per_million_calls,
            "measured": measured,
            "budget": failures_per_million_calls,
            "platform_relative": True}
