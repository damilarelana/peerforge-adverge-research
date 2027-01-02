"""Properties for the two contracts every console renders.

The example tests pin the rows we know. These pin the rule for inputs we do not
know: a random string never becomes a live state, a random valid hardware row's
``$/M`` is the arithmetic, and a broken recipe table is a refusal rather than an
exception. The seed is fixed, so a failure replays exactly; no new dependency is
introduced (the repository's existing property suite uses the same approach).

The two modules are shared byte-for-byte by all five repositories. These tests
therefore describe the contract, not one console's rendering of it.
"""

from __future__ import annotations

import json
import math
import random

import pytest

from adverge import hardware_envelope as hw
from adverge import run_contract as rc

SEED = 20261209
TRIALS = 250


def _rng(offset: int = 0) -> random.Random:
    return random.Random(SEED + offset)


def _row(**overrides):
    row = {
        "strongest_model": "example-7b",
        "quantization": "q4",
        "usd_per_hour": 1.5,
        "usd_per_hour_basis": "amortized",
        "usd_per_hour_source": "capex 9000 USD / 6000 h",
        "observed_at": "2026-12-07",
        "tokens_per_second": 6.0,
    }
    row.update(overrides)
    return row


# --------------------------------------------------------------------- run


def test_canonical_is_total_over_arbitrary_values():
    values = [None, "", " ", 0, 1, -1, 3.5, True, False, b"x", [], {}, (), object()]
    for value in values:
        state = rc.canonical(value)
        assert state in rc.STATES, value
        row = rc.classify(value)
        assert row["state"] == state
        assert row["observed"] == str(value or "")
        json.dumps(row)  # every surface field is serialisable


def test_aliases_target_states_and_never_shadow_one():
    for alias, target in rc.ALIASES.items():
        assert target in rc.STATES, alias
        assert alias not in rc.STATES, alias
        assert rc.canonical(alias) == target, alias


def test_random_strings_never_escape_the_vocabulary():
    rng = _rng(1)
    alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_- :/\\0123456789"
    for _ in range(TRIALS):
        text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 24)))
        assert rc.canonical(text) in rc.STATES, text
        assert rc.classify(text)["observed"] == text


def test_the_facts_are_internally_consistent():
    for name, row in rc.STATES.items():
        assert isinstance(row["terminal"], bool), name
        assert isinstance(row["active"], bool), name
        assert isinstance(row["cancellable"], bool), name
        assert isinstance(row["retryable"], bool), name
        assert isinstance(row["successful"], bool), name
        if row["terminal"]:
            assert not row["active"], name
            assert not row["cancellable"], name
        if row["cancellable"]:
            assert row["active"], name
        if row["retryable"]:
            assert row["terminal"], name
        if row["successful"]:
            assert row["terminal"] and not row["retryable"], name


def test_the_transition_matrix_is_fail_closed():
    states = list(rc.STATES)
    for source in states:
        for target in states:
            allowed = rc.transition_allowed(source, target)
            if "unknown" in (source, target):
                assert allowed is False, (source, target)
            elif source == target:
                assert allowed is True, (source, target)
            elif source in rc.TERMINAL:
                # A terminal state is final in both directions: it does not
                # move back to a live state, and it does not become a different
                # terminal state. A retry is a new run with a new id.
                assert allowed is False, (source, target)
            else:
                assert allowed is (target in rc.TERMINAL), (source, target)


def test_garbage_on_either_side_is_refused():
    good = next(iter(rc.STATES))
    for garbage in (None, "", "nope", 7, object()):
        assert rc.transition_allowed(garbage, good) is False
        assert rc.transition_allowed(good, garbage) is False


# ---------------------------------------------------------------- hardware


def test_derivation_is_the_decimal_arithmetic():
    rng = _rng(2)
    for _ in range(TRIALS):
        usd = round(rng.uniform(0.0, 500.0), 6)
        tps = round(rng.uniform(0.001, 5000.0), 6)
        basis = "marginal-energy" if usd == 0 else rng.choice(hw.PRICE_BASES)
        row = _row(usd_per_hour=usd, tokens_per_second=tps,
                   usd_per_hour_basis=basis)
        envelope = hw.validate_row("t4-16gb", row)
        expected = usd * 1_000_000.0 / (tps * 3600.0)
        assert envelope["usd_per_million_tokens"] == pytest.approx(expected, abs=1e-6)
        assert envelope["unit"] == hw.UNIT
        assert hw.DERIVED_FIELD not in row
        assert envelope["usd_per_hour"] == pytest.approx(usd)
        assert envelope["tokens_per_second"] == pytest.approx(tps)


def test_supplying_the_result_is_always_refused():
    rng = _rng(3)
    for _ in range(50):
        row = _row(usd_per_hour=round(rng.uniform(0, 100), 6),
                   tokens_per_second=round(rng.uniform(0.1, 100), 6))
        row[hw.DERIVED_FIELD] = round(rng.uniform(0, 100), 6)
        with pytest.raises(hw.TableInvalid) as excinfo:
            hw.validate_row("t4-16gb", row)
        assert excinfo.value.field == hw.DERIVED_FIELD


def test_zero_hour_rate_is_only_legal_with_the_marginal_energy_basis():
    for basis in hw.PRICE_BASES:
        row = _row(usd_per_hour=0, usd_per_hour_basis=basis)
        if basis == "marginal-energy":
            assert hw.validate_row("t4-16gb", row)["usd_per_million_tokens"] == 0.0
        else:
            with pytest.raises(hw.TableInvalid) as excinfo:
                hw.validate_row("t4-16gb", row)
            assert excinfo.value.field == "usd_per_hour"


def test_unusable_hour_rates_are_refused():
    for bad in (float("nan"), float("inf"), float("-inf"), -0.01, "abc", None,
                True, [], {}):
        with pytest.raises(hw.TableInvalid):
            hw.validate_row("t4-16gb", _row(usd_per_hour=bad))


def test_unusable_throughputs_are_refused():
    for bad in (0, -1.0, float("nan"), float("inf"), "abc", None, True, [], {}):
        with pytest.raises(hw.TableInvalid):
            hw.validate_row("t4-16gb", _row(tokens_per_second=bad))


def test_a_broken_table_is_a_refusal_not_a_raise(tmp_path):
    payloads = ["", "{", "[]", '{"tiers": []}', '{"tiers": {}}']
    for index, payload in enumerate(payloads):
        path = tmp_path / ("broken-%d.json" % index)
        path.write_text(payload, encoding="utf-8")
        view = hw.present(str(path))
        assert view["available"] is False, payload
        assert view["refusal"], payload
        assert len(view["rows"]) == len(hw.TIERS)
        assert all(row["status"] == "unavailable" for row in view["rows"])
        assert all("usd_per_million_tokens" not in row for row in view["rows"])
    missing = hw.present(str(tmp_path / "absent.json"))
    assert missing["available"] is False
    assert "cannot be read" in missing["refusal"]


def test_the_shipped_presentation_is_json_and_total():
    view = hw.present()
    json.dumps(view)
    assert view["available"] is True
    assert len(view["rows"]) == len(hw.TIERS)
    for row in view["rows"]:
        assert row["status"] == "ok"
        assert row["unit"] == hw.UNIT
        assert math.isfinite(row["usd_per_million_tokens"])
        assert row["usd_per_million_tokens"] >= 0.0


def test_run_cost_never_invents_a_count_or_a_total():
    rng = _rng(4)
    rows = []
    for _ in range(TRIALS):
        kind = rng.choice(("tokens", "usage", "unpriced", "output"))
        if kind == "tokens":
            rows.append({"stage": rng.choice(("draft", "critique")),
                         "tokens": {"output": rng.randint(0, 5000)}})
        elif kind == "usage":
            rows.append({"stage": rng.choice(("draft", "critique")),
                         "usage": {"completion_tokens": rng.randint(0, 5000)}})
        elif kind == "output":
            rows.append({"stage": "revise", "output_tokens": rng.randint(0, 5000)})
        else:
            rows.append({"stage": "revise"})
    price = round(rng.uniform(0, 100), 6)
    priced = hw.run_cost(rows, price)
    assert priced["unit"] == hw.UNIT
    assert priced["rows"] == len(rows)
    assert priced["priced_rows"] + priced["unpriced_rows"] == len(rows)
    assert priced["output_tokens"] == sum(s["output_tokens"] for s in priced["stages"])
    assert priced["usd"] == pytest.approx(sum(s["usd"] for s in priced["stages"]), abs=1e-6)
    assert priced["usd"] >= 0.0
    assert priced["usd_per_million_output_tokens"] == pytest.approx(price)


def test_run_cost_refuses_an_unusable_price():
    for bad in (-0.01, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            hw.run_cost([], bad)
