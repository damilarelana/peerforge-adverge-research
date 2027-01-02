"""Batch, RSI and System as capabilities, not AC modes (W1).

The AC selector lists ``modes.registry.AC_MODES`` and nothing else. These three
compose *runs* — independent work items, improvement trials, fixed roles — and
composing runs is not a way to run one task through the AC ladder. They are
kept reachable through this explicit surface so reclassifying them cannot take
away working access while the integral layers are built.

Two facts are deliberately separate:

``available``
    There is a real caller. Measured by importing the runner module and finding
    one of the module's declared entry symbols (``run`` or ``run_swarm_batch``);
    never declared by hand. A capability cannot be listed as available because
    someone wrote ``True`` next to it.

``integral``
    The orchestration layer exists: per-item/per-trial/per-role handoff, an
    effect ledger, retry/quarantine, aggregation from accepted artifacts. Batch
    and RSI are true where their declared layers exist; System remains false
    until W7 lands.

``legacy_mode`` is the AC mode id the product used before the split. It stays
dispatchable for one compatibility window: a run that names it is executed and
recorded as a capability use with a deprecation record, never silently treated
as an AC choice.
"""
from __future__ import annotations

import importlib
from collections.abc import Iterator, Mapping
from typing import Any, Dict, List, Optional, Tuple

CAPABILITY_IDS: Tuple[str, ...] = ("batch", "rsi", "system")

#: The declared facts. ``reason`` says what is still missing from the integral
#: layer; it is shown to the operator, so it must stay true.
_ENTRIES: Dict[str, Dict[str, Any]] = {
    "batch": {
        "label": "Batch",
        "legacy_mode": "swarm_batch",
        "runner": "adverge.modes.swarm_batch",
        "symbols": ("run", "run_swarm_batch"),
        "integral_module": "adverge.orchestration.batch",
        "integral_reason": ("integral BatchRunner: per-item scope and handoff, "
                            "retry then quarantine, accepted-artifact aggregation"),
        "reason": ("runs the swarm_batch mode body; no per-item handoff, "
                   "worktree/lease or accepted-artifact aggregation yet"),
    },
    "rsi": {
        "label": "RSI",
        "legacy_mode": "swarm_rsi",
        "runner": "adverge.modes.swarm_rsi",
        "symbols": ("run", "run_swarm_rsi"),
        "integral_module": "adverge.orchestration.rsi",
        "integral_reason": "integral RSI loop: per-trial handoff and measurement",
        "reason": ("runs the swarm_rsi mode body over roster candidates; no "
                   "per-trial handoff, deterministic measurement or bounded "
                   "knowledge update yet"),
    },
    "system": {
        "label": "System",
        "legacy_mode": "swarm_system",
        "runner": "adverge.modes.swarm_system",
        "symbols": ("run", "run_swarm_system"),
        "integral_module": "adverge.orchestration.system",
        "integral_reason": "integral System layer: role-scoped handoffs and fresh context",
        "reason": ("runs the five-role swarm_system mode body in one "
                   "transcript; no role-scoped handoff or fresh context per "
                   "role yet"),
    },
}

_BY_MODE: Dict[str, str] = {row["legacy_mode"]: name
                            for name, row in _ENTRIES.items()}


class CapabilityUnavailable(RuntimeError):
    """The capability is declared but has no callable runner in this tree."""

    code = "CAPABILITY_UNAVAILABLE"


def normalize(name: Any) -> Optional[str]:
    """Capability id for any accepted spelling, or ``None``.

    ``"batch"``, ``"Batch"`` and the legacy ``swarm_batch`` id all resolve
    because the alias map already folds them; an AC mode that is not a
    capability resolves to ``None``.
    """
    from adverge.modes.aliases import normalize_mode

    canonical = normalize_mode(name)
    return _BY_MODE.get(canonical) if isinstance(canonical, str) else None


def legacy_mode_for(capability: str) -> str:
    """The mode id that implemented this capability before the split."""
    return _ENTRIES[_key(capability)]["legacy_mode"]


def capability_for_mode(mode: Any) -> Optional[str]:
    """The capability a legacy mode id stands for, or ``None`` for a real AC mode."""
    from adverge.modes.aliases import normalize_mode

    canonical = normalize_mode(mode)
    return _BY_MODE.get(canonical) if isinstance(canonical, str) else None


def deprecation(name: Any) -> Optional[Dict[str, Any]]:
    """The record to log when a caller reaches a capability through ``--mode``."""
    capability = normalize(name)
    if capability is None:
        return None
    entry = _ENTRIES[capability]
    return {
        "code": "CAPABILITY_NOT_AC_MODE",
        "mode": entry["legacy_mode"],
        "capability": capability,
        "since": "2026-11-25",
        "message": ("%s is an integral capability, not an AC mode; use "
                    "--capability %s. The mode id still runs for one "
                    "compatibility window." % (entry["legacy_mode"], capability)),
    }


def runner(capability: str):
    """The callable that implements ``capability``.

    Raises :class:`CapabilityUnavailable` instead of returning ``None`` so a
    caller cannot turn a missing runner into a silent no-op.
    """
    key = _key(capability)
    path = _ENTRIES[key]["runner"]
    try:
        module = importlib.import_module(path)
    except Exception as exc:  # a broken import is an unavailable capability
        raise CapabilityUnavailable(
            "capability %r cannot import %s: %s: %s"
            % (key, path, type(exc).__name__, exc)) from exc
    symbols = _ENTRIES[key]["symbols"]
    for symbol in symbols:
        entry = getattr(module, symbol, None)
        if callable(entry):
            return entry
    raise CapabilityUnavailable(
        "capability %r: %s defines none of %s"
        % (key, path, ", ".join("%s()" % symbol for symbol in symbols)))


def entry_point(capability: str) -> str:
    """``module:symbol`` of the callable that implements the capability, or ``""``.

    The row is shown to an operator, so it names the thing that would actually
    run here: a capability with no runner has no entry point to advertise.
    """
    key = _key(capability)
    path = _ENTRIES[key]["runner"]
    try:
        module = importlib.import_module(path)
    except Exception:
        return ""
    for symbol in _ENTRIES[key]["symbols"]:
        if callable(getattr(module, symbol, None)):
            return "%s:%s" % (path, symbol)
    return ""


def is_available(capability: str) -> bool:
    """True when :func:`runner` would return a callable."""
    try:
        runner(capability)
    except CapabilityUnavailable:
        return False
    return True


def is_integral(capability: str) -> bool:
    """True when the orchestration layer exists, not just the mode body.

    Measured from the declared ``integral_module``: the module must import and
    set ``INTEGRAL = True``. A script wrapper does not get to set it, and a repo
    that has not materialised the layer reports false.
    """
    key = _key(capability)
    path = _ENTRIES[key].get("integral_module")
    if not path:
        return False
    try:
        module = importlib.import_module(path)
    except Exception:
        return False
    return bool(getattr(module, "INTEGRAL", False))


def row(capability: str) -> Dict[str, Any]:
    """One capability as the wire shape the API and the CLI both render.

    ``reason`` never claims a gap that this tree cannot have: a capability
    whose runner is absent says so instead of describing a missing
    orchestration layer over code that does not exist.
    """
    key = _key(capability)
    entry = _ENTRIES[key]
    available = is_available(key)
    integral = is_integral(key)
    if not available:
        reason = "not ported in this harness; no runner at %s" % entry["runner"]
    elif integral:
        reason = entry["integral_reason"]
    else:
        reason = entry["reason"]
    return {
        "id": key,
        "label": entry["label"],
        "available": available,
        "integral": integral,
        "legacy_mode": entry["legacy_mode"],
        "entry": entry_point(key),
        "reason": reason,
    }


def rows() -> List[Dict[str, Any]]:
    """Every capability, in declaration order."""
    return [row(name) for name in CAPABILITY_IDS]


def available_ids() -> Tuple[str, ...]:
    """Capabilities with a callable runner in this tree, in declaration order.

    A CLI or selector uses this, not ``CAPABILITY_IDS``: offering a capability
    that this harness does not port would be a fake control, and the runner
    check is the same one ``available`` reports.
    """
    return tuple(name for name in CAPABILITY_IDS if is_available(name))


class CapabilityMap(Mapping):
    """A read-only mapping that measures each row when it is read.

    The registry imports this module, and ``adverge.lib`` imports the registry
    while the batch runner imports ``adverge.lib``. Building every row at import
    time would therefore import the runners through a half-initialised registry.
    Resolving on access keeps the registry import cheap and the ``available``
    flag measured rather than declared.
    """

    def __getitem__(self, capability: str) -> Dict[str, Any]:
        return row(capability)

    def __iter__(self) -> Iterator[str]:
        return iter(CAPABILITY_IDS)

    def __len__(self) -> int:
        return len(CAPABILITY_IDS)


def as_mapping() -> Mapping:
    """The capability table as a read-only mapping (measured on read)."""
    return CapabilityMap()


def dispatch(capability: str, *args: Any, **kwargs: Any) -> Any:
    """Run the capability through the real runner with the caller's arguments."""
    return runner(capability)(*args, **kwargs)


def _key(capability: str) -> str:
    key = normalize(capability)
    if key is None:
        raise KeyError("unknown capability %r; known: %s"
                       % (capability, ", ".join(CAPABILITY_IDS)))
    return key
