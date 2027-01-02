"""Per-repo porting matrix for the swarm mode family.

``adverge/modes/aliases.py`` is the byte-identical cross-repo contract: which
spellings normalise to which canonical id, and what each mode is called to a
user. It deliberately does not say which modes *this* harness implements,
because that differs per repo (coding dispatches all ten ids: seven AC
modes plus three integral capabilities; the others port a subset).
This module is the single place that answers it.

Consumers:
  * validators refuse an unported canonical id with ``MODE_NOT_PORTED`` and
    name the supported set, instead of reporting a bare "unknown mode";
  * mode APIs return ``modes_payload()`` so a client never re-implements the
    label table;
  * tests assert ``PORTED ∪ NOT_PORTED == ALL_MODE_IDS``.
"""

from typing import Any, Dict, List, Optional, Tuple

from .aliases import ALL_MODE_IDS, contract_for, is_reserved, label_for, normalize_mode, short_label_for
from adverge.orchestration import capabilities as _capabilities

#: Canonical ids this harness can actually dispatch.
PORTED_MODES: Tuple[str, ...] = (
    "swarm_convergence",
    "swarm_phased",
    "swarm_relay",
    "swarm_sequential",
    "swarm_sidekick",
    "swarm_solo",
    "swarm_tasktree",
    "swarm_verifier",
)

#: Ported, but disabled until the operator opts in via config.
OPT_IN_MODES: Tuple[str, ...] = ()

#: Defined by the v9.10 spec, not implemented here.
NOT_PORTED_MODES: Tuple[str, ...] = tuple(
    mode for mode in ALL_MODE_IDS if mode not in PORTED_MODES
)


def is_supported(name: Any) -> bool:
    """True when the canonical form of ``name`` is dispatchable here."""
    return normalize_mode(name) in PORTED_MODES


def is_opt_in(name: Any) -> bool:
    """True when the mode is ported but requires an explicit opt-in."""
    return normalize_mode(name) in OPT_IN_MODES


def refusal_for(name: Any) -> Optional[Dict[str, Any]]:
    """Why ``name`` cannot be dispatched, or ``None`` when it can.

    Two codes, never a silent substitution:
      * ``MODE_NOT_PORTED`` — a real v9.10 mode this harness does not implement;
      * ``UNKNOWN_MODE``    — not a mode at all (typo, stale config).
    """
    canonical = normalize_mode(name)
    if canonical in PORTED_MODES:
        return None
    if canonical in NOT_PORTED_MODES:
        return {
            "code": "MODE_NOT_PORTED",
            "mode": canonical,
            "label": label_for(canonical),
            "error": "%s is defined by the v9.10 spec but is not ported to this harness." % canonical,
            "supported": list(PORTED_MODES),
        }
    return {
        "code": "UNKNOWN_MODE",
        "mode": canonical,
        "error": "Unknown mode '%s'. Supported modes: %s" % (canonical, ", ".join(PORTED_MODES)),
        "supported": list(PORTED_MODES),
    }


def modes_payload() -> List[Dict[str, Any]]:
    """Every mode with its display labels and this repo's porting facts."""
    payload: List[Dict[str, Any]] = []
    for canonical in ALL_MODE_IDS:
        payload.append({
            "id": canonical,
            "label": label_for(canonical),
            "short": short_label_for(canonical),
            "contract": contract_for(canonical),
            "reserved": is_reserved(canonical),
            "ported": canonical in PORTED_MODES,
            "opt_in": canonical in OPT_IN_MODES,
            # Taxonomy, not repo truth: Batch/RSI/System are orchestration
            # capabilities whether or not this harness ports them; ``ported``
            # says whether a caller exists here.
            "class": ("ac" if canonical in AC_MODES else
                      ("orchestration" if _capabilities.normalize(canonical)
                       else "unported")),
            "ac": canonical in AC_MODES,
            "selectable": canonical in SELECTABLE_MODES,
        })
    return payload


#: The user-selectable AC modes. Batch/RSI/System are integral orchestration
#: capabilities, never members of this tuple (see ORCHESTRATION_CAPABILITIES).
AC_MODES: Tuple[str, ...] = ('swarm_solo', 'swarm_relay', 'swarm_convergence', 'swarm_sidekick', 'swarm_verifier', 'swarm_sequential', 'swarm_phased', 'swarm_tasktree')

#: What a mode selector may offer. ``PORTED_MODES`` stays the dispatch table (a
#: legacy capability id keeps running for one compatibility window); a selector
#: is AC modes only.
SELECTABLE_MODES: Tuple[str, ...] = tuple(
    mode for mode in PORTED_MODES if mode in AC_MODES)

#: Integral layers and the current product truth. ``available`` is measured
#: from the runner import, ``integral`` is False until the orchestration layer
#: replaces the mode body (W5-W7). Resolved on read: see
#: ``adverge.orchestration.capabilities``.
ORCHESTRATION_CAPABILITIES = _capabilities.as_mapping()


def capabilities_payload() -> List[Dict[str, Any]]:
    """Batch/RSI/System as capabilities, separate from the AC selector."""
    return [dict(ORCHESTRATION_CAPABILITIES[name])
            for name in _capabilities.CAPABILITY_IDS]
