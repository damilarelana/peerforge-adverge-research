"""AC modes and integral capabilities are separate namespaces (W1)."""
import pytest

from adverge.modes import registry as r
from adverge.orchestration import capabilities as c

CAPABILITY_MODES = ("swarm_batch", "swarm_rsi", "swarm_system")


def test_batch_rsi_system_are_not_ac_modes():
    for mode in CAPABILITY_MODES:
        assert mode not in r.AC_MODES
    assert set(r.AC_MODES) <= set(r.PORTED_MODES)
    assert {row["id"] for row in r.capabilities_payload()} == {"batch", "rsi", "system"}


def test_the_payload_marks_integral_modes_apart_from_ac_modes():
    rows = {row["id"]: row for row in r.modes_payload()}
    for mode in r.AC_MODES:
        assert rows[mode]["ac"] is True
        assert rows[mode]["class"] == "ac"
    for mode in CAPABILITY_MODES:
        assert rows[mode]["ac"] is False
        assert rows[mode]["class"] == "orchestration"


def test_the_selector_is_ac_modes_only():
    assert set(r.SELECTABLE_MODES) == set(r.AC_MODES)
    rows = {row["id"]: row for row in r.modes_payload()}
    for mode, row in rows.items():
        assert row["selectable"] is (row["ac"] and row["ported"])


def test_every_ported_mode_is_either_selectable_or_a_capability():
    """No mode may fall out of both namespaces when the selector narrows."""
    from adverge.orchestration.capabilities import capability_for_mode

    for mode in r.PORTED_MODES:
        assert (mode in r.SELECTABLE_MODES) or capability_for_mode(mode), mode


def test_availability_is_measured_from_the_runner():
    for capability in c.CAPABILITY_IDS:
        row = c.row(capability)
        try:
            entry = c.runner(capability)
        except c.CapabilityUnavailable:
            assert row["available"] is False     # no runner in this harness
        else:
            assert row["available"] is callable(entry)
        assert row["available"] is c.is_available(capability)
        assert row["integral"] is c.is_integral(capability)
        assert row["legacy_mode"] in CAPABILITY_MODES


def test_a_missing_runner_is_unavailable_not_declared(monkeypatch):
    monkeypatch.setitem(c._ENTRIES["batch"], "runner",
                        "adverge.modes.this_runner_does_not_exist")
    assert c.is_available("batch") is False
    assert c.row("batch")["available"] is False
    with pytest.raises(c.CapabilityUnavailable):
        c.dispatch("batch")


def test_a_runner_without_run_is_unavailable(monkeypatch):
    monkeypatch.setitem(c._ENTRIES["system"], "runner", "adverge.modes.aliases")
    assert c.is_available("system") is False
    with pytest.raises(c.CapabilityUnavailable):
        c.runner("system")


def test_capability_spellings_and_legacy_ids_resolve():
    for name in ("batch", "swarm_batch", "Batch"):
        assert c.normalize(name) == "batch"
    assert c.normalize("swarm_convergence") is None
    assert c.capability_for_mode("swarm_rsi") == "rsi"
    assert c.legacy_mode_for("system") == "swarm_system"
    assert c.deprecation("swarm_batch")["code"] == "CAPABILITY_NOT_AC_MODE"
    assert c.deprecation("swarm_solo") is None


def test_the_registry_capability_table_reads_the_same_rows():
    assert list(r.ORCHESTRATION_CAPABILITIES) == list(c.CAPABILITY_IDS)
    for capability in c.CAPABILITY_IDS:
        assert r.ORCHESTRATION_CAPABILITIES[capability] == c.row(capability)
