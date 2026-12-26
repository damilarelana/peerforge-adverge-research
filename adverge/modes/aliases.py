"""Mode alias map: legacy identifier -> canonical identifier.

The adversarial-convergence family is renamed to the swarm_* family in the
workflow, CLI args, config keys, steering receipts, task data and docs.
Legacy identifiers remain readable forever on read; they are never written.

Three accepted spellings, one persisted form:
  * machine id      ``swarm_solo``   — the only form written to config,
                                       receipts, task data and APIs.
  * compact token   ``swarm-solo``   — prose/CLI convenience, accepted on read.
  * display label   ``Swarm · Solo`` — GUI text, never a value.

Every separator (``-``, ``_``, ``.``, ``/``, whitespace) folds to ``_`` and
case is ignored, so ``SWARM-SOLO``, ``swarm solo`` and ``swarm.solo`` all
normalise. The historical spellings (``no_ac``, ``full_ac``, …) and their bare
forms (``solo``, ``reviewer``, ``batch``, …) are accepted too. Unknown names
pass through unchanged so a caller can report them instead of guessing.

Three tiers:
  * MODE_ALIAS       — legacy id -> canonical id for every ported legacy name.
  * RESERVED_ALIAS   — legacy id -> canonical name for modes defined by the
                       upstream spec but NOT ported by every harness
                       (swarm_rsi, swarm_system). They normalise for display and
                       produce an explicit "not ported" refusal, never a bare
                       "unknown mode". Which of them a repo implements is
                       declared in that repo's ``adverge/modes/registry.py``.
  * MODE_LABELS      — canonical id -> (long label, short label, contract).
                       Machine ids stay short and stable; only these labels are
                       rendered to a user.
"""

MODE_ALIAS = {
    "no_ac":              "swarm_solo",
    "partial_ac":         "swarm_relay",
    "full_ac":            "swarm_convergence",
    "main_sidekick_ac":   "swarm_sidekick",
    "sidekick_ac":        "swarm_sidekick",
    "llm_verifier_ac":    "swarm_verifier",
    "reviewer_ac":        "swarm_reviewer",
    "batch_ac":           "swarm_batch",
}

RESERVED_ALIAS = {
    "rsi_ac":             "swarm_rsi",
    "system_ac":          "swarm_system",
}

# Bare historical spellings that are neither a canonical id nor an `_ac` id.
# (`solo`, `reviewer`, `batch`, … are derived from the canonical ids below.)
BARE_ALIAS = {
    "noac":               "swarm_solo",
    "main_sidekick":      "swarm_sidekick",
    "llm_verifier":       "swarm_verifier",
    "task_tree":          "swarm_tasktree",
}

# canonical id -> (long label, short label, one-line contract)
MODE_LABELS = {
    "swarm_solo":        ("Swarm · Solo",         "Solo",
                          "One agent, one pass. Cheapest, fastest, no cross-checking."),
    "swarm_relay":       ("Swarm · Relay",        "Relay",
                          "Fixed roles hand work down a chain: generator, tester, fixer."),
    "swarm_convergence": ("Swarm · Convergence",  "Convergence",
                          "Agents critique each other in parallel until they agree. Default."),
    "swarm_sidekick":    ("Swarm · Sidekick",     "Sidekick",
                          "Main agent plans and reviews; a sidekick does the implementation."),
    "swarm_verifier":    ("Swarm · Verifier",     "Verifier",
                          "Several attempts generated, one scored verdict picks the winner."),
    "swarm_reviewer":    ("Swarm · Reviewer",     "Reviewer",
                          "One generation, then a deterministic review gates acceptance."),
    "swarm_batch":       ("Swarm · Batch",        "Batch",
                          "Task split into ordered sub-tasks, executed one after another."),
    "swarm_rsi":         ("Swarm · RSI",          "RSI",
                          "Recursive self-improvement. Ported by the coding harness only."),
    "swarm_system":      ("Swarm · System",       "System",
                          "Full system-mode orchestration. Ported by the coding harness only."),
    "swarm_phased":      ("Swarm · Phased",       "Phased",
                          "Explore apart, prove together, judge independently; "
                          "a rejection returns to the archived search state."),
    "swarm_sequential":  ("Swarm · Sequential",   "Sequential",
                          "One task, one tree, one harness per pass, committed between passes. "
                          "No harness repeats; the chain is bounded by the active pool."),
    "swarm_tasktree":    ("Swarm · Task Tree",    "Task Tree",
                          "A lead/helper team coordinates through shared tables: "
                          "helpers claim ready leaves, split work, land results and roll up."),
}

#: The seven canonical ids the four non-coding harnesses port. This is the
#: dispatch set, so it deliberately excludes the reserved pair; use
#: ``ALL_MODE_IDS`` when you need every defined id and the per-repo
#: ``registry.PORTED_MODES`` when you need that repo's reachable set.
CANONICAL_MODES = sorted(set(MODE_ALIAS.values()))

#: Every canonical id with a label, including the reserved pair (9) and the
#: phased structure (AMS, 2026-12-04).
ALL_MODE_IDS = tuple(sorted(MODE_LABELS))

#: Separators that fold to ``_``. Order is irrelevant; the fold is per char.
_SEPARATORS = " \t-./"


def _fold(name):
    """Lower-case and fold every separator to ``_``; collapse runs."""
    value = str(name).strip().lower()
    value = "".join("_" if ch in _SEPARATORS else ch for ch in value)
    while "__" in value:
        value = value.replace("__", "_")
    return value.strip("_")


def _build_lookup():
    lookup = {}
    for canonical in ALL_MODE_IDS:
        lookup[canonical] = canonical
        # Bare form: "solo", "convergence", "rsi", …
        lookup[canonical[len("swarm_"):]] = canonical
    for legacy, canonical in MODE_ALIAS.items():
        lookup[legacy] = canonical
    for legacy, canonical in RESERVED_ALIAS.items():
        lookup[legacy] = canonical
    for legacy, canonical in BARE_ALIAS.items():
        lookup[legacy] = canonical
    return lookup


_LOOKUP = _build_lookup()


def normalize_mode(name):
    """Map any accepted spelling to its canonical id. Unknown names pass through.

    Accepted: canonical ids and all their spellings (``swarm_solo``,
    ``swarm-solo``, ``swarm solo``, ``SWARM_SOLO``, ``solo``), historical ids
    (``no_ac``, ``full_ac``, ``main_sidekick_ac``, …), their bare forms
    (``no ac``, ``noac``, ``main sidekick``, ``llm_verifier``, ``reviewer``,
    ``batch``) and the reserved pair (``rsi_ac``, ``system_ac``).
    """
    if not isinstance(name, str):
        return name
    return _LOOKUP.get(_fold(name), name.strip().lower())


def is_reserved(name):
    """True when the normalised name is a reserved, unported-by-default mode."""
    return normalize_mode(name) in RESERVED_ALIAS.values()


def label_for(name):
    """Long display label (``Swarm · Solo``) or the normalised name if unknown."""
    canonical = normalize_mode(name)
    entry = MODE_LABELS.get(canonical)
    return entry[0] if entry else canonical


def short_label_for(name):
    """Compact display label (``Solo``) or the normalised name if unknown."""
    canonical = normalize_mode(name)
    entry = MODE_LABELS.get(canonical)
    return entry[1] if entry else canonical


def contract_for(name):
    """One-line contract for a mode, or ``""`` for an unknown name."""
    entry = MODE_LABELS.get(normalize_mode(name))
    return entry[2] if entry else ""


def mode_payload(name):
    """One mode as the wire shape every API returns and every client renders.

    ``ported``/``opt_in`` are repo facts and are added by
    ``adverge.modes.registry``; this function returns the shared facts only.
    """
    canonical = normalize_mode(name)
    return {
        "id": canonical,
        "label": label_for(canonical),
        "short": short_label_for(canonical),
        "contract": contract_for(canonical),
        "reserved": is_reserved(canonical),
    }
