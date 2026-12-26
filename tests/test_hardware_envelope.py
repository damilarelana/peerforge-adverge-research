"""P4 — the hardware envelope derives $/M from measured inputs, or refuses.

The reference names the tiers; the per-tier strongest model, quantization, $/h
and the measured throughput live outside this workspace. These tests pin the
contract: an absent table is a refusal with a reason, a supplied row is checked
and its ``$/M`` is **derived**, and no row may claim to be free unless it says
which zero it means.
"""
from __future__ import annotations

import json

import pytest

from adverge import hardware_envelope as envelope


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


TABLE = {"schema_version": 1, "tiers": {"t4-16gb": _row()}}


@pytest.fixture()
def table_file(tmp_path):
    path = tmp_path / "recipe_table.json"
    path.write_text(json.dumps(TABLE), encoding="utf-8")
    return str(path)


def _table(tmp_path, row, name="table.json"):
    path = tmp_path / name
    path.write_text(json.dumps({"schema_version": 1, "tiers": {"t4-16gb": row}}),
                    encoding="utf-8")
    return str(path)


def test_the_reference_tiers_are_named_and_nothing_else():
    assert envelope.tier_ids() == [
        "t4-16gb", "l4-24gb", "rtx-pro-6000-quarter",
        "rtx-pro-6000-half", "rtx-pro-6000-full", "a100-40gb",
    ]
    for row in envelope.TIERS:
        assert "usd_per_hour" not in row
        assert "usd_per_million_tokens" not in row


def test_the_rtx_pro_rows_are_fractions_of_one_card_not_a_count():
    """The reference's 24/48/96 GB rows are ×¼/×½/×1, not ×1/×2/×4 cards."""
    names = {row["id"]: row["name"] for row in envelope.TIERS}
    assert names["rtx-pro-6000-quarter"] == "RTX PRO 6000 ×¼"
    assert names["rtx-pro-6000-half"] == "RTX PRO 6000 ×½"
    assert names["rtx-pro-6000-full"] == "RTX PRO 6000 ×1"
    assert not any(row["count"] > 1 for row in envelope.TIERS)


def test_an_unknown_tier_is_refused_by_name():
    with pytest.raises(envelope.UnknownTier) as excinfo:
        envelope.resolve("h200-141gb")
    assert "h200-141gb" in str(excinfo.value)


def test_no_table_is_a_refusal_not_an_invented_row(monkeypatch, tmp_path):
    """An explicit empty path still means "no table"; the refusal is real."""
    monkeypatch.delenv(envelope.TABLE_ENV, raising=False)
    with pytest.raises(envelope.NoRecipeTable) as excinfo:
        envelope.resolve("t4-16gb", path="")
    message = str(excinfo.value)
    assert "no hardware recipe table" in message
    assert envelope.TABLE_ENV in message
    assert "t4-16gb" in message


def test_the_shipped_table_is_the_default_and_validates_every_tier(monkeypatch):
    monkeypatch.delenv(envelope.TABLE_ENV, raising=False)
    payload = envelope.envelope()
    assert payload["available"] is True
    assert payload["refusal"] == ""
    assert set(payload["rows"]) == set(envelope.tier_ids())
    assert payload["unit"] == "output-token"
    assert envelope.main(["--validate"]) == 0


def test_the_shipped_t4_row_matches_the_reference_arithmetic():
    resolved = envelope.resolve("t4-16gb")
    row = resolved["envelope"]
    assert row["strongest_model"] == "Qwen4-35B-A3B"
    assert row["tokens_per_second"] == pytest.approx(56.8)
    # 0.54 / (56.8 * 0.0036) = 2.640845...
    assert row["usd_per_million_tokens"] == pytest.approx(2.640845, abs=1e-6)
    assert row["unit"] == "output-token"
    assert "low-budget-high-performance" in row["usd_per_hour_source"]


def test_the_environment_table_overrides_the_shipped_one(monkeypatch, tmp_path):
    path = _table(tmp_path, _row(usd_per_hour=0.9, tokens_per_second=90.0))
    monkeypatch.setenv(envelope.TABLE_ENV, path)
    resolved = envelope.resolve("t4-16gb")
    assert resolved["envelope"]["usd_per_hour"] == 0.9
    assert resolved["source"] == path


def test_a_tier_the_table_omits_is_refused(table_file):
    with pytest.raises(envelope.NoRecipeTable) as excinfo:
        envelope.resolve("a100-40gb", path=table_file)
    assert "a100-40gb" in str(excinfo.value)
    assert "t4-16gb" in str(excinfo.value), "the refusal names what the table does have"


def test_a_row_missing_an_input_is_refused_by_field(tmp_path):
    row = _row()
    row.pop("tokens_per_second")
    with pytest.raises(envelope.TableInvalid) as excinfo:
        envelope.resolve("t4-16gb", path=_table(tmp_path, row))
    assert excinfo.value.field == "tokens_per_second"


def test_a_row_that_supplies_its_own_dollars_per_million_is_refused(tmp_path):
    """The result must come from the inputs, or the two can disagree."""
    row = _row(usd_per_million_tokens=0.0)
    with pytest.raises(envelope.TableInvalid) as excinfo:
        envelope.resolve("t4-16gb", path=_table(tmp_path, row))
    assert excinfo.value.field == "usd_per_million_tokens"
    assert "derived" in str(excinfo.value)


def test_dollars_per_million_is_derived_from_hour_rate_and_throughput(table_file):
    resolved = envelope.resolve("t4-16gb", path=table_file)
    env = resolved["envelope"]
    # 1.5 / (6 * 0.0036) = 69.444444...
    assert env["usd_per_million_tokens"] == pytest.approx(69.444444, abs=1e-6)
    assert env["tokens_per_second"] == 6.0
    assert "1.500000 USD/h" in env["derivation"]


def test_one_hour_rate_at_two_speeds_is_two_prices(tmp_path):
    """The point of the derivation: throughput is the other half of the price."""
    slow = envelope.resolve("t4-16gb", path=_table(tmp_path, _row(tokens_per_second=5)))
    fast = envelope.resolve("t4-16gb", path=_table(tmp_path, _row(tokens_per_second=50), "fast.json"))
    assert slow["envelope"]["usd_per_million_tokens"] == pytest.approx(83.3333, abs=1e-3)
    assert fast["envelope"]["usd_per_million_tokens"] == pytest.approx(8.3333, abs=1e-3)


def test_a_zero_hour_rate_needs_the_marginal_energy_basis(tmp_path):
    with pytest.raises(envelope.TableInvalid) as excinfo:
        envelope.resolve("t4-16gb", path=_table(tmp_path, _row(usd_per_hour=0)))
    assert excinfo.value.field == "usd_per_hour"
    assert "marginal-energy" in str(excinfo.value)


def test_a_zero_hour_rate_is_accepted_when_it_names_its_basis(tmp_path):
    row = _row(usd_per_hour=0, usd_per_hour_basis="marginal-energy",
               usd_per_hour_source="0.6 kW x 0.20 USD/kWh, measured draw")
    resolved = envelope.resolve("t4-16gb", path=_table(tmp_path, row))
    env = resolved["envelope"]
    assert env["usd_per_hour"] == 0.0
    assert env["usd_per_hour_basis"] == "marginal-energy"
    assert env["usd_per_million_tokens"] == 0.0, "the basis says which zero this is"


def test_an_unknown_basis_is_refused(tmp_path):
    with pytest.raises(envelope.TableInvalid) as excinfo:
        envelope.resolve("t4-16gb", path=_table(tmp_path, _row(usd_per_hour_basis="free")))
    assert excinfo.value.field == "usd_per_hour_basis"
    assert "marginal-energy" in str(excinfo.value)


def test_provenance_is_required(tmp_path):
    for field in ("usd_per_hour_source", "observed_at"):
        row = _row(**{field: ""})
        with pytest.raises(envelope.TableInvalid) as excinfo:
            envelope.resolve("t4-16gb", path=_table(tmp_path, row, field + ".json"))
        assert excinfo.value.field == field


def test_throughput_must_be_positive(tmp_path):
    with pytest.raises(envelope.TableInvalid) as excinfo:
        envelope.resolve("t4-16gb", path=_table(tmp_path, _row(tokens_per_second=0)))
    assert excinfo.value.field == "tokens_per_second"


def test_a_broken_table_says_so_instead_of_meaning_no_table(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(envelope.NoRecipeTable) as excinfo:
        envelope.recipe_table(str(path))
    assert "not JSON" in str(excinfo.value)


def test_the_page_read_reports_a_missing_explicit_table():
    payload = envelope.envelope(path="")
    assert payload["available"] is False
    assert payload["refusal"]
    assert len(payload["tiers"]) == 6
    assert set(payload["fields"]) == set(envelope.ROW_FIELDS)
    assert payload["derived"] == "usd_per_million_tokens"
    assert payload["unit"] == "output-token"


def test_the_page_read_reports_a_supplied_table(table_file):
    payload = envelope.envelope(path=table_file)
    assert payload["available"] is True
    assert payload["refusal"] == ""
    assert payload["table"] == table_file
    assert payload["rows"]["t4-16gb"]["usd_per_million_tokens"] == pytest.approx(69.444444)


def test_the_page_read_surfaces_an_invalid_row_instead_of_raising(tmp_path):
    path = _table(tmp_path, _row(usd_per_hour=0))
    payload = envelope.envelope(path=path)
    assert payload["available"] is False
    assert "usd_per_hour" in payload["errors"]["t4-16gb"]


def test_the_validate_command_names_each_tier(table_file, capsys):
    assert envelope.main(["--validate", "--table", table_file]) == 2
    out = capsys.readouterr().out
    assert "ok   t4-16gb" in out
    assert "FAIL a100-40gb" in out


def test_the_validate_command_is_green_when_every_tier_validates(tmp_path, capsys):
    path = tmp_path / "full.json"
    path.write_text(json.dumps({"schema_version": 1,
                                "tiers": {tid: _row() for tid in envelope.tier_ids()}}),
                    encoding="utf-8")
    assert envelope.main(["--validate", "--table", str(path)]) == 0
    assert "FAIL" not in capsys.readouterr().out


def test_the_probe_measures_tokens_per_second_without_a_network():
    ticks = iter([100.0, 102.0])

    def fake_post(url, payload, headers):
        assert url.endswith("/chat/completions")
        assert payload["model"] == "example"
        return {"usage": {"completion_tokens": 12}, "choices": []}

    result = envelope.probe_throughput("http://127.0.0.1:1/v1", "example",
                                       post=fake_post, clock=lambda: next(ticks))
    assert result["tokens"] == 12
    assert result["seconds"] == 2.0
    assert result["tokens_per_second"] == 6.0
    assert result["tokens_source"] == "usage.completion_tokens"


def test_the_probe_says_how_it_counted_when_usage_is_absent():
    ticks = iter([0.0, 1.0])

    def fake_post(url, payload, headers):
        return {"choices": [{"message": {"content": "one two three"}}]}

    result = envelope.probe_throughput("http://127.0.0.1:1/v1", "example",
                                       post=fake_post, clock=lambda: next(ticks))
    assert result["tokens"] == 3
    assert "whitespace" in result["tokens_source"]


def test_the_probe_feeds_the_derivation_directly(table_file):
    """A measured throughput is a number a row can carry."""
    resolved = envelope.resolve("t4-16gb", path=table_file)
    assert resolved["envelope"]["tokens_per_second"] > 0


def test_a_run_cost_prices_output_tokens_by_stage_and_never_invents_a_count():
    rows = [
        {"stage": "generate", "tokens": {"input": 900, "output": 1000}},
        {"stage": "generate", "usage": {"output_tokens": 500}},
        {"stage": "critique", "tokens": {"output": 250}},
        {"stage": "critique"},
    ]
    priced = envelope.run_cost(rows, 2.0)
    assert priced["unit"] == "output-token"
    assert priced["output_tokens"] == 1750
    assert priced["priced_rows"] == 3
    assert priced["unpriced_rows"] == 1
    assert priced["input_tokens_observed"] == 900
    assert priced["usd"] == pytest.approx(0.0035, abs=1e-9)
    by_stage = {row["stage"]: row for row in priced["stages"]}
    assert by_stage["generate"]["output_tokens"] == 1500
    assert by_stage["critique"]["output_tokens"] == 250


def test_the_run_cost_command_prices_a_ledger(tmp_path, capsys):
    ledger = tmp_path / "calls.jsonl"
    ledger.write_text(json.dumps({"stage": "generate",
                                  "tokens": {"output": 1_000_000}}) + "\n",
                      encoding="utf-8")
    assert envelope.main(["--run-cost", str(ledger), "--tier", "t4-16gb"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["tier"] == "t4-16gb"
    assert payload["usd_per_million_output_tokens"] == pytest.approx(2.640845, abs=1e-6)
    assert payload["usd"] == pytest.approx(2.640845, abs=1e-6)


def test_the_presentation_carries_the_six_rows_and_the_unit():
    payload = envelope.present()
    assert payload["available"] is True
    assert payload["unit"] == "output-token"
    assert len(payload["rows"]) == 6
    assert all(row["status"] == "ok" for row in payload["rows"])
    assert payload["rows"][0]["unit"] == "output-token"
    assert "low-budget-high-performance" in payload["rows"][0]["source"]


def test_the_presentation_refuses_without_a_table_and_never_prices_zero():
    payload = envelope.present(path="")
    assert payload["available"] is False
    assert payload["refusal"]
    assert len(payload["rows"]) == 6
    assert all(row["status"] == "unavailable" for row in payload["rows"])
    assert all("usd_per_million_tokens" not in row for row in payload["rows"])
    assert all(row["reason"] for row in payload["rows"])


def test_the_presentation_names_a_bad_row_without_hiding_it(tmp_path):
    path = _table(tmp_path, _row(usd_per_hour=0))
    payload = envelope.present(path=path)
    assert payload["available"] is False
    assert "usd_per_hour" in payload["errors"]["t4-16gb"]
    t4 = next(row for row in payload["rows"] if row["id"] == "t4-16gb")
    assert t4["status"] == "unavailable"
    assert "usd_per_hour" in t4["reason"]


def test_the_presentation_refuses_a_table_that_is_not_json(tmp_path):
    """A mistyped path is a sentence on the page, not a 500 from the route."""
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    payload = envelope.present(str(broken))
    assert payload["available"] is False
    assert "is not JSON" in payload["refusal"]
    assert len(payload["rows"]) == 6
    assert all(row["status"] == "unavailable" for row in payload["rows"])
    assert all("usd_per_million_tokens" not in row for row in payload["rows"])


def test_the_presentation_refuses_a_table_that_is_missing(tmp_path):
    payload = envelope.present(str(tmp_path / "absent.json"))
    assert payload["available"] is False
    assert "cannot be read" in payload["refusal"]
    assert all(row["status"] == "unavailable" for row in payload["rows"])


def test_the_presentation_reads_a_broken_environment_table_without_raising(monkeypatch, tmp_path):
    broken = tmp_path / "broken.json"
    broken.write_text("{}", encoding="utf-8")
    monkeypatch.setenv(envelope.TABLE_ENV, str(broken))
    payload = envelope.present()
    assert payload["available"] is False
    assert "no 'tiers' object" in payload["refusal"]



def test_the_template_names_every_input_and_no_result():
    shape = envelope.template()
    assert set(shape["tiers"]) == set(envelope.tier_ids())
    for row in shape["tiers"].values():
        assert set(row) == set(envelope.ROW_FIELDS)
        assert "usd_per_million_tokens" not in row
