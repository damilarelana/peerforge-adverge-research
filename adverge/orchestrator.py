#!/usr/bin/env python3
# ── PART 281 backward-compat shims (append-only) ──
# The canonical definitions live in:
#   adverge.config.loader     (load_global_config)
#   adverge.bus.events        (emit_event, publish)
#   adverge.pipeline.entry    (run_pipeline)
#   adverge.invariants.registry (register_check)
# These re-exports preserve every pre-PART-281 import path.
# Invariants: INV-4880 (re-exports), INV-4883 (zero caller edits).
"""Orchestrator backward-compat shims (PART 281 §281.5.1)."""

from adverge.config.loader import load_global_config           # noqa: F401
from adverge.bus.events import emit_event, publish             # noqa: F401
from adverge.invariants.registry import register_check         # noqa: F401


def _compat_run_pipeline(task_id, task_description, session_config=None):
    """Re-export of run_pipeline from adverge.pipeline.entry. Lazy to avoid boot cycles."""
    from adverge.pipeline.entry import run_pipeline as _rp
    return _rp(task_id, task_description, session_config)


# Historical name: `run_pipeline` continues to work from this module.
run_pipeline = _compat_run_pipeline


# ── Dispatcher registry (was previously defined inline; unchanged semantics) ──
# v9.3 materialization repair R-3: core mode imports are guarded exactly like
# the optional ones below, because adverge/modes/* is not yet materialized in
# this repo. Behaviour is identical once modes exist (registry populated);
# until then the registry is empty and entry reports invalid-mode explicitly.
#
# Only canonical ids from `adverge.modes.registry.PORTED_MODES` are registered.
# Bare historical names (`batch`, `rsi`) and the reserved pair are not modes in
# this harness; `refusal_for_mode` answers them with MODE_NOT_PORTED / UNKNOWN
# instead of a silent fallback to convergence.
def _build_modes_registry():
    registry = {}
    for name, attr in [
        ("swarm_solo", "adverge.modes.swarm_solo"),
        ("swarm_relay", "adverge.modes.swarm_relay"),
        ("swarm_sequential", "adverge.modes.swarm_sequential"),
        ("swarm_convergence", "adverge.modes.swarm_convergence"),
        ("swarm_sidekick", "adverge.modes.swarm_sidekick"),
        ("swarm_verifier", "adverge.modes.swarm_verifier"),
        ("swarm_phased", "adverge.modes.swarm_phased"),
        ("swarm_tasktree", "adverge.modes.swarm_tasktree"),
    ]:
        try:
            mod = __import__(attr, fromlist=["run"])
            fn = getattr(mod, "run", None)
            if fn is not None:
                registry[name] = fn
        except ImportError:
            continue
    return registry


_MODES_REGISTRY = _build_modes_registry()


def refusal_for_mode(mode):
    """Why the dispatcher cannot run ``mode``, or ``None`` when it can."""
    from adverge.modes.registry import refusal_for

    return refusal_for(mode)


# ── PART 316 §316.8: curated-source context ──────────────────────────────────
# One function, called once per run from the pipeline entry. It returns the text
# block to append to the task description, the ids that were used, and a report
# that says which of three things happened: the shelf had nothing (empty), it
# contributed material (used), or it could not be read (unavailable). An empty
# shelf adds no section at all; an unreadable one is named, because a run that
# silently drops the references a user vouched for is indistinguishable from a
# run that had none. PART 329 §329.4.
def references_context(task_id, config=None, max_chars=None):
    """Build the curated-source block for one run.

    Never raises: a shelf that cannot be read is reported as
    ``{"state": "unavailable", "reason": ...}`` and the run continues.

    Returns ``(text, ids, report)`` where ``report`` is
    ``{"state": "empty"|"used"|"unavailable", "reason": str, "ids": [...],
    "skipped": [...]}``. ``skipped`` names `ready` items whose text could not be
    read from disk; their absence from the prompt is a fact, not a silence.
    """
    report = {"state": "empty", "reason": "", "ids": [], "skipped": []}
    try:
        from adverge.references.curated import shelf_from_config, render_context_block

        cfg = config if isinstance(config, dict) else load_global_config()
        shelf = shelf_from_config(cfg)
        limit = max_chars or int((cfg.get("references") or {}).get("context_reference_chars", 12000))
        shelf_report: dict = {}
        text, ids = render_context_block(shelf.context_for(max_chars=limit, report=shelf_report))
        skipped = list(shelf_report.get("skipped") or [])
        if ids:
            shelf.record_use(str(task_id), ids)
            report = {"state": "used", "reason": "", "ids": list(ids), "skipped": skipped}
        elif skipped:
            report = {"state": "unavailable", "ids": [], "skipped": skipped,
                      "reason": "%d ready item(s) have no readable text on disk"
                                % len(skipped)}
        return text, ids, report
    except Exception as exc:  # optional context must never break a run
        import logging

        logging.getLogger(__name__).warning("curated sources unavailable: %s", exc)
        return "", [], {"state": "unavailable", "reason": str(exc), "ids": [], "skipped": []}


# ── PART 323 §323.5: distilled patterns from curated sources ─────────────────
# The shelf block above says what the references *are*. This block says what
# they *demonstrate* — quoted outline, protocol cues, definitions, numbers and
# captions. It is generated deterministically from text already on the shelf
# (`adverge/references/distill.py`), carries no confidence score, and is marked
# in the prompt as unverified. Nothing here reaches VERIFY.
def patterns_context(config=None, max_chars=None):
    """Build the distilled-pattern block for one run.

    Empty when no distillation has been produced or the shelf has no readable
    text: an empty block adds no heading, because a heading with nothing under
    it reads as a claim that patterns were found.
    """
    try:
        from adverge.references.curated import shelf_from_config
        from adverge.references.distill import load_patterns, render_pattern_block

        cfg = config if isinstance(config, dict) else load_global_config()
        block = (cfg.get("references") or {})
        if block.get("patterns_in_context", True) is False:
            return ""
        limit = max_chars or int(block.get("context_pattern_chars", 4000))
        return render_pattern_block(load_patterns(shelf_from_config(cfg)), max_chars=limit)
    except Exception as exc:  # optional context must never break a run
        import logging

        logging.getLogger(__name__).warning("distilled patterns unavailable: %s", exc)
        return ""
