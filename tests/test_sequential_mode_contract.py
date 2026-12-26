"""T-SEQ-01, T-SEQ-02, T-SEQ-16 (registry layer), T-SEQ-38 (research edition).

The five-repo mode contract: the new id is a label, not an alias; it joins
`ALL_MODE_IDS`; every id is exactly one of ported or not ported; the legacy
`CANONICAL_MODES` set cannot move. These assertions are the research edition of
the slice-0 gate and are deliberately independent of the chain runner, so a
runner change can never make the identity contract pass by accident.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from adverge.modes import aliases
from adverge.modes.registry import NOT_PORTED_MODES, PORTED_MODES, modes_payload

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
SPEC = ROOT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"


def test_t_seq_01_spellings_normalise_without_an_alias_row():
    """T-SEQ-01: every accepted spelling folds to the canonical id."""
    assert aliases.normalize_mode("swarm_sequential") == "swarm_sequential"
    assert aliases.normalize_mode("swarm-sequential") == "swarm_sequential"
    assert aliases.normalize_mode("SWARM.SEQUENTIAL") == "swarm_sequential"
    assert aliases.normalize_mode("swarm sequential") == "swarm_sequential"
    assert aliases.normalize_mode("sequential") == "swarm_sequential"
    assert aliases.normalize_mode("Sequential") == "swarm_sequential"
    # The label exists, with the plan's exact label and contract text.
    assert aliases.label_for("swarm_sequential") == "Swarm \u00b7 Sequential"
    assert aliases.short_label_for("swarm_sequential") == "Sequential"
    assert aliases.contract_for("swarm_sequential") == (
        "One task, one tree, one harness per pass, committed between passes. "
        "No harness repeats; the chain is bounded by the active pool.")


def test_t_seq_01_no_legacy_alias_row_for_sequential():
    """T-SEQ-01: the id is a label, not a legacy alias.

    A `MODE_ALIAS`/`RESERVED_ALIAS`/`BARE_ALIAS` row for it would move
    `CANONICAL_MODES` and break the supervisor's served-mode contract.
    """
    for table in (aliases.MODE_ALIAS, aliases.RESERVED_ALIAS, aliases.BARE_ALIAS):
        assert "swarm_sequential" not in table.values()
        assert "sequential_ac" not in table
        assert "swarm_sequence" not in table


def test_t_seq_02_ported_and_not_ported_partition_every_id():
    """T-SEQ-02: PORTED ∪ NOT_PORTED == ALL_MODE_IDS, disjointly."""
    assert "swarm_sequential" in aliases.ALL_MODE_IDS
    assert set(PORTED_MODES) | set(NOT_PORTED_MODES) == set(aliases.ALL_MODE_IDS)
    assert set(PORTED_MODES) & set(NOT_PORTED_MODES) == set()
    # PART 488 adds the AMS phased structure (the ten prior ids plus one);
    # swarm_tasktree adds the Fable 5.2 lead/helper task-tree swarm (12).
    assert len(aliases.ALL_MODE_IDS) == len(set(aliases.ALL_MODE_IDS)) == 12
    # The canonical legacy set is derived from MODE_ALIAS and must not grow.
    assert tuple(sorted(aliases.CANONICAL_MODES)) == (
        "swarm_batch", "swarm_convergence", "swarm_relay", "swarm_reviewer",
        "swarm_sidekick", "swarm_solo", "swarm_verifier")
    assert "swarm_sequential" not in aliases.CANONICAL_MODES


def test_t_seq_02_payload_row_carries_the_chain_facts():
    """T-SEQ-02: the HTTP payload row is the single source the composer reads."""
    rows = {row["id"]: row for row in modes_payload()}
    row = rows["swarm_sequential"]
    assert row["label"] == "Swarm \u00b7 Sequential"
    assert row["short"] == "Sequential"
    assert row["ported"] is True
    assert row["reserved"] is False
    assert row["contract"].startswith("One task, one tree, one harness per pass")


def test_t_seq_16_registry_layer_refuses_the_unported_siblings():
    """T-SEQ-16: an unported mode is refused, never substituted."""
    from adverge.modes.registry import refusal_for

    refusal = refusal_for("swarm_sequential")
    assert refusal is None, "this repo ports the mode"
    sibling = refusal_for("swarm_system")
    assert sibling is not None and sibling["code"] == "MODE_NOT_PORTED"
    unknown = refusal_for("sequential_typo")
    assert unknown is not None and unknown["code"] == "UNKNOWN_MODE"


def test_t_seq_38_research_spec_enumerates_the_tenth_mode():
    """T-SEQ-38 (research edition): the Part that ships the runner must name it.

    This test is intentionally skipped until PART 374 lands; it then becomes the
    spec-enumeration gate for the surfaces the plan lists (§2.9). Nothing else
    in the identity contract depends on it.
    """
    text = SPEC.read_text(encoding="utf-8")
    if "# PART 374" not in text:
        pytest.skip("PART 374 not appended yet")
    part = text.split("# PART 374", 1)[1]
    for anchor in ("MODE-1", "UI-6", "GUI-1", "T-GUI-01", "T-MSK-01",
                   "§147.11.1", "CORE_MODES", "CHK-834"):
        assert anchor in part, "PART 374 does not audit %s" % anchor
    assert "swarm_sequential" in part
    assert "INV-6156" in part and "INV-6174" in part


def test_t_seq_38_the_part_banner_is_the_terminal_part():
    """The highest Part heading and the terminal banner agree (T-SPEC-18 shape)."""
    text = SPEC.read_text(encoding="utf-8")
    highest = max(int(n) for n in re.findall(r"^# PART (\d+)", text, re.M))
    if highest < 374:
        pytest.skip("PART 374 not appended yet")
    first_line = text.splitlines()[0]
    assert "PART %d TERMINAL" % highest in first_line
    assert "# END-SPEC ADDENDUM — PART %d" % highest in text


def test_describe_and_floor_know_the_dedicated_runner():
    """The mode API answers for a runner that has no phase plan (PART 374)."""
    from adverge.modes import available, describe
    from adverge.matrix.floor import floor_for_mode

    assert "swarm_sequential" in available()
    facts = describe("swarm_sequential")
    assert facts["mode"] == "swarm_sequential"
    assert facts["dedicated_runner"] is True
    assert facts["runner"] == "adverge.runner.chain"
    assert facts["plan"] is None
    assert facts["min_agents"] == 2
    assert floor_for_mode("swarm_sequential") == 2
    # A phase-plan mode is unchanged and still reports its plan.
    solo = describe("swarm_solo")
    assert solo["dedicated_runner"] is False and solo["plan"] == "swarm_solo"


def test_plan_for_answers_honestly_for_the_dedicated_runner():
    """O16: `plan_for` never reports a *ported* id as UNKNOWN_MODE.

    `swarm_sequential` is ported (registry), dispatchable (its mode module is in
    the production dispatcher) and has no `PhasePlan` — it is the chain runner
    (PART 374). The refusal therefore carries its own code and names the real
    dispatcher, while the two genuine refusals keep their codes.
    """
    from adverge.runner.engine import MODE_DEDICATED_RUNNER, UnknownMode, plan_for

    with pytest.raises(UnknownMode) as dedicated:
        plan_for("swarm_sequential")
    refusal = dedicated.value
    assert refusal.code == MODE_DEDICATED_RUNNER
    assert refusal.code != "UNKNOWN_MODE"
    assert refusal.mode == "swarm_sequential"
    assert set(refusal.supported) == set(PORTED_MODES), (
        "the supported set is every dispatchable id, not only the phase plans")
    message = str(refusal)
    assert "ported" in message
    assert "dedicated chain runner" in message
    assert "adverge.runner.chain" in message
    assert "peerforge research run --mode swarm_sequential" in message

    # Every accepted spelling normalises before the lookup, so no spelling of a
    # ported mode can slip into the UNKNOWN branch.
    for spelling in ("Swarm.Sequential", " swarm-sequential ", "sequential"):
        with pytest.raises(UnknownMode) as normalised:
            plan_for(spelling)
        assert normalised.value.code == MODE_DEDICATED_RUNNER, spelling

    # The other two refusals are unchanged: an unported mode and a genuine typo.
    with pytest.raises(UnknownMode) as not_ported:
        plan_for("swarm_batch")
    assert not_ported.value.code == "MODE_NOT_PORTED"
    with pytest.raises(UnknownMode) as unknown:
        plan_for("bogus")
    assert unknown.value.code == "UNKNOWN_MODE"
    assert "Unknown mode 'bogus'" in str(unknown.value)


def test_the_dispatcher_and_the_porting_registry_agree():
    """O16: every ported id has exactly one engine: a plan or a dedicated runner.

    The two tables cannot drift apart silently: `PORTED_MODES` is the registry's
    answer and `PLANS ∪ DEDICATED_RUNNERS` is the dispatcher's. `explore_ac` is the
    documented exception — a phase plan for the exploration dispatcher, not a mode.
    """
    from adverge.modes import DEDICATED_RUNNERS
    from adverge.orchestrator import _MODES_REGISTRY
    from adverge.runner.engine import PLANS

    assert set(PORTED_MODES) == (set(PLANS) - {"explore_ac"}) | set(DEDICATED_RUNNERS)
    assert set(DEDICATED_RUNNERS) <= set(PORTED_MODES)
    for mode in PORTED_MODES:
        assert mode in _MODES_REGISTRY, (
            "the registry ports %s but the dispatcher has no runner for it" % mode)
