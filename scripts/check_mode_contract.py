#!/usr/bin/env python3
"""Cross-repo mode contract gate (v1.5 §9.0).

`adverge/modes/aliases.py` is the one file that must be byte-identical in all
five harnesses. This gate refuses four drifts, in the order they can happen:

  1. an accidental addition to, or removal from, ``ALL_MODE_IDS`` — the tuple is
     written out literally here so a mode cannot appear by editing the label
     table alone;
  2. a ``PORTED_MODES`` entry this repo does not define;
  3. a sibling whose ``aliases.py`` differs byte-for-byte from this repo's;
  4. a change to ``CANONICAL_MODES`` — it is derived from ``MODE_ALIAS``, and
     widening it would silently widen every consumer that validates a mode
     against it (the supervisor's served-mode contract in particular).

Exit 0 when green. Exit 1 with one line per failure otherwise. The sibling check
is opt-in: without ``PEERFORGE_SIBLINGS`` the gate prints
``sibling contract: not_checked`` rather than implying it verified them.

Usage:
    python3 scripts/check_mode_contract.py
    PEERFORGE_SIBLINGS=/repo/a:/repo/b python3 scripts/check_mode_contract.py
"""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_APP_ROOT = next((parent for parent in Path(__file__).resolve().parents
                   if (parent / "adverge").is_dir()), Path(__file__).resolve().parent.parent)
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

#: The exact ids this repo set defines. Adding a mode edits this tuple in the
#: same commit as the label row; that is the point of the literal.
EXPECTED_ALL_MODE_IDS = (
    "swarm_batch",
    "swarm_convergence",
    "swarm_phased",
    "swarm_relay",
    "swarm_reviewer",
    "swarm_rsi",
    "swarm_sequential",
    "swarm_sidekick",
    "swarm_solo",
    "swarm_system",
    "swarm_tasktree",
    "swarm_verifier",
)

#: `CANONICAL_MODES` is derived from `MODE_ALIAS`, not from every label. It must
#: stay the seven legacy contract ids; the new mode is label-only.
EXPECTED_CANONICAL_MODES = (
    "swarm_batch",
    "swarm_convergence",
    "swarm_relay",
    "swarm_reviewer",
    "swarm_sidekick",
    "swarm_solo",
    "swarm_verifier",
)


def _fail(message: str) -> None:
    print("FAIL: " + message)


def main() -> int:
    from adverge.modes import aliases
    from adverge.modes.registry import PORTED_MODES

    failures = 0

    actual_all = tuple(sorted(aliases.ALL_MODE_IDS))
    if actual_all != EXPECTED_ALL_MODE_IDS:
        added = sorted(set(actual_all) - set(EXPECTED_ALL_MODE_IDS))
        removed = sorted(set(EXPECTED_ALL_MODE_IDS) - set(actual_all))
        _fail("ALL_MODE_IDS drifted (added=%s removed=%s)" % (added, removed))
        failures += 1
    else:
        print("ok: ALL_MODE_IDS = %d ids" % len(actual_all))

    unknown_ported = [mode for mode in PORTED_MODES if mode not in aliases.ALL_MODE_IDS]
    if unknown_ported:
        _fail("PORTED_MODES names ids that are not defined: %s" % unknown_ported)
        failures += 1
    else:
        print("ok: PORTED_MODES ⊆ ALL_MODE_IDS (%d ported)" % len(PORTED_MODES))

    actual_canonical = tuple(sorted(aliases.CANONICAL_MODES))
    if actual_canonical != EXPECTED_CANONICAL_MODES:
        _fail("CANONICAL_MODES drifted (it must stay derived from MODE_ALIAS): %s"
              % (sorted(set(actual_canonical) ^ set(EXPECTED_CANONICAL_MODES)),))
        failures += 1
    else:
        print("ok: CANONICAL_MODES unchanged (%d)" % len(actual_canonical))

    siblings = [part for part in os.environ.get("PEERFORGE_SIBLINGS", "").split(os.pathsep)
                if part.strip()]
    if not siblings:
        print("sibling contract: not_checked")
        return 1 if failures else 0

    digest = hashlib.md5((ROOT / "development" / "code" / "adverge" / "modes" / "aliases.py").read_bytes()).hexdigest()
    for sibling in siblings:
        path = Path(sibling).expanduser().resolve() / "adverge" / "modes" / "aliases.py"
        if not path.is_file():
            _fail("sibling contract: %s has no %s" % (sibling, path))
            failures += 1
            continue
        other = hashlib.md5(path.read_bytes()).hexdigest()
        if other != digest:
            _fail("sibling contract: %s md5 %s != %s" % (sibling, other, digest))
            failures += 1
        else:
            print("ok: sibling %s md5 %s" % (sibling, other))

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
