"""Contract tests for adverge.modes.aliases — the ingress normalisation layer.

Legacy identifiers remain readable forever on read; they are never written."""
from adverge.modes import aliases


def test_canonical_modes_unique_and_complete():
    assert len(aliases.CANONICAL_MODES) == len(set(aliases.CANONICAL_MODES))
    assert set(aliases.CANONICAL_MODES) == set(aliases.MODE_ALIAS.values())
    assert "swarm_sidekick" in aliases.CANONICAL_MODES


def test_normalize_folds_case_and_strips():
    assert aliases.normalize_mode(" FULL_AC ") == "swarm_convergence"
    assert aliases.normalize_mode("No_Ac") == "swarm_solo"


def test_normalize_passes_unknown_through():
    assert aliases.normalize_mode("future_mode_x") == "future_mode_x"


def test_is_reserved_normalises_legacy_spellings():
    assert aliases.is_reserved("rsi_ac") is True
    assert aliases.is_reserved("system_ac") is True
    assert aliases.is_reserved("swarm_rsi") is True
    assert aliases.is_reserved("no_ac") is False


def test_reserved_roundtrip_reads():
    for legacy, reserved in aliases.RESERVED_ALIAS.items():
        assert aliases.normalize_mode(legacy) == reserved
        assert aliases.is_reserved(legacy)


def test_plans_are_canonical_and_accept_every_spelling():
    from adverge.runner.engine import PLANS, plan_for

    assert set(PLANS) == {"swarm_convergence", "swarm_relay", "swarm_sidekick",
                          "swarm_solo", "swarm_verifier", "explore_ac"}
    assert plan_for("full_ac").name == "swarm_convergence"
    assert plan_for("swarm-solo").name == "swarm_solo"
    assert plan_for("solo").name == "swarm_solo"
    assert plan_for("swarm_verifier").name == "swarm_verifier"


def test_plan_for_refuses_instead_of_substituting():
    import pytest

    from adverge.runner.engine import UnknownMode, plan_for

    with pytest.raises(UnknownMode) as not_ported:
        plan_for("swarm_batch")
    assert not_ported.value.code == "MODE_NOT_PORTED"
    assert "swarm_verifier" in not_ported.value.supported

    with pytest.raises(UnknownMode) as unknown:
        plan_for("bogus")
    assert unknown.value.code == "UNKNOWN_MODE"
    assert "swarm_convergence" in str(unknown.value)
