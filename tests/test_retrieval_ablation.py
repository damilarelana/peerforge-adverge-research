"""RES-01: the retrieval-off arm — is the grounding from the evidence?

A report here is *extractive*: every finding quotes a retrieved record. So the
question "how much of this came from the evidence rather than from the model's
prior?" has a factual answer — run the same request twice, once with every source
disabled, and compare the claim sets.

Four properties are pinned:

* `off_config` disables **every** source and leaves everything else alone — and
  the registry really loads nothing from it, with a named reason per adapter
  rather than a silent empty list;
* `attribute` compares claim *texts* (case, whitespace and punctuation are not a
  difference) and refuses to call a comparison ready when an arm is empty;
* `write_pair` writes the pair, the attribution and the human table, and a missing
  arm report is a reason, never a zero;
* the CLI declares the flag and the report renders the block.

No provider call happens in this file: the live pair is the operator's run, and
what is testable here is the instrument.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from adverge.research import ablation as research_ablation
from adverge.retrieval import ablation
from adverge.retrieval.cli import build_parser


CONFIG = {
    "retrieval": {
        "enabled": True,
        "library": {"enabled": True, "max_results": 10},
        "precision": {"pubmed": {"enabled": True, "max_results": 25},
                      "crossref": {"enabled": True}},
        "breadth": {"deepseek_search": {"enabled": False}},
        "profile": "medical",
        "profiles": {"medical": {"weights": {}}},
    }
}


def _arm(root: Path, name: str, findings) -> Path:
    task = root / name
    task.mkdir(parents=True)
    (task / "report.json").write_text(
        json.dumps({"findings": [{"text": text} for text in findings]}),
        encoding="utf-8")
    return task


# --- the configuration ------------------------------------------------------

def test_off_config_disables_every_source_and_nothing_else():
    off = ablation.off_config(CONFIG)
    retrieval = off["retrieval"]
    assert retrieval["enabled"] is True, "the loop must still run"
    assert retrieval["library"]["enabled"] is False
    assert retrieval["library"]["max_results"] == 10, "caps are untouched"
    assert retrieval["precision"]["pubmed"] == {"enabled": False, "max_results": 25}
    assert retrieval["precision"]["crossref"]["enabled"] is False
    assert retrieval["breadth"]["deepseek_search"]["enabled"] is False
    assert retrieval["profile"] == "medical"
    # the caller's configuration is not mutated
    assert CONFIG["retrieval"]["library"]["enabled"] is True


def test_the_registry_loads_no_adapter_from_the_off_config():
    from adverge.retrieval.registry import RetrievalRegistry

    on = RetrievalRegistry(CONFIG)
    off = RetrievalRegistry(ablation.off_config(CONFIG))
    assert off.active() == [], off.active()
    reasons = {row["adapter"]: row["reason"] for row in off._disabled}
    assert reasons, "a disabled adapter must be recorded, not omitted"
    assert set(reasons.values()) == {"disabled"}
    # and the on arm of the same config is not empty by construction
    assert isinstance(on.active(), list)


def test_off_config_survives_a_config_without_a_retrieval_block():
    off = ablation.off_config({})
    assert off["retrieval"]["enabled"] is True
    assert off["retrieval"]["library"]["enabled"] is False
    assert ablation.off_config(None)["retrieval"]["library"]["enabled"] is False


# --- the attribution --------------------------------------------------------

def test_the_plan_is_one_pair():
    plan = research_ablation.retrieval_ablation_plan()
    assert [row["config"]["retrieval"] for row in plan] == ["on", "off"]
    assert research_ablation.RETRIEVAL_LEVELS == ("on", "off")


def test_attribution_compares_claim_text_not_formatting():
    result = research_ablation.attribute(
        ["Semaglutide reduced HbA1c by 1.5%."],
        ["semaglutide  reduced HbA1c by 1 5"])   # same words, mangled
    assert result["attribution_ready"] is True
    assert result["shared"] == 1
    assert result["only_on"] == 0


def test_an_empty_arm_is_not_ready_and_never_a_zero():
    empty_off = research_ablation.attribute(["a claim"], [])
    assert empty_off["attribution_ready"] is False
    assert empty_off["reason"] == "off_arm_empty"
    assert empty_off["without_retrieval"] == 0

    empty_on = research_ablation.attribute([], ["a claim"])
    assert empty_on["attribution_ready"] is False
    assert empty_on["reason"] == "on_arm_empty"
    assert empty_on["only_off"] == 1


def test_a_mapping_claim_is_read_from_its_text_field():
    result = research_ablation.attribute([{"text": "one"}],
                                         [{"statement": "two"}])
    assert result["n_on"] == 1 and result["n_off"] == 1
    assert result["only_on"] == 1 and result["only_off"] == 1


# --- the pair on disk -------------------------------------------------------

def test_a_missing_arm_report_is_a_reason_not_a_number(tmp_path):
    on = _arm(tmp_path, "on", ["shared claim"])
    off = tmp_path / "off"          # no report.json
    off.mkdir()
    result = ablation.measure(on, off)
    assert result["attribution_ready"] is False
    assert result["reason"] == "arm_report_absent:off"
    assert result["n_on"] is None and result["without_retrieval"] is None


def test_write_pair_records_four_artefacts(tmp_path):
    on = _arm(tmp_path, "on", ["shared claim", "evidence only"])
    off = _arm(tmp_path, "off", ["shared claim"])
    target = tmp_path / "task"
    target.mkdir()
    result = ablation.write_pair(target, on, off)
    assert result["attribution_ready"] is True
    assert result["only_on"] == 1 and result["shared"] == 1
    directory = target / ablation.ARTEFACT_DIR
    for name in ("retrieval_on.json", "retrieval_off.json",
                 "retrieval_summary.json", "summary.md"):
        assert (directory / name).is_file(), name
    summary = json.loads((directory / "retrieval_summary.json").read_text())
    assert summary["schema"] == ablation.SCHEMA
    assert "grounded findings without retrieval" in (directory / "summary.md").read_text()


def test_the_attribution_is_read_back_and_rendered_into_the_report(tmp_path):
    on = _arm(tmp_path, "on", ["shared claim", "evidence only"])
    off = _arm(tmp_path, "off", ["shared claim"])
    target = tmp_path / "task"
    target.mkdir()
    ablation.write_pair(target, on, off)
    recorded = ablation.attribution_for(target)
    assert recorded["only_on"] == 1
    assert ablation.attribution_for(tmp_path / "nowhere") is None


def test_a_non_ready_pair_is_written_as_a_reason(tmp_path):
    on = _arm(tmp_path, "on", ["shared claim"])
    off = tmp_path / "off"
    off.mkdir()
    target = tmp_path / "task"
    target.mkdir()
    result = ablation.write_pair(target, on, off)
    assert result["attribution_ready"] is False
    text = (target / ablation.ARTEFACT_DIR / "summary.md").read_text()
    assert "Not measured" in text
    assert "grounded findings without retrieval" not in text


# --- the surfaces -----------------------------------------------------------

def test_the_cli_declares_the_flag_and_the_default_is_off():
    parser = build_parser()
    args = parser.parse_args(["run", "a question"])
    assert args.ablate is None
    args = parser.parse_args(["run", "a question", "--ablate", "retrieval"])
    assert args.ablate == "retrieval"
    with pytest.raises(SystemExit):
        parser.parse_args(["run", "a question", "--ablate", "everything"])


def test_write_report_carries_the_attribution_into_both_surfaces(tmp_path, monkeypatch):
    """The seam in `report.py`, without needing a whole research session.

    `build_report` is replaced with a minimal payload so the test measures *this*
    wiring: the artifact on disk must reach the report JSON, the verification
    record and the reading surface.
    """
    from adverge.retrieval import report as report_mod

    on = _arm(tmp_path, "on", ["shared claim", "evidence only"])
    off = _arm(tmp_path, "off", ["shared claim"])
    target = tmp_path / "task"
    target.mkdir()
    ablation.write_pair(target, on, off)

    minimal = {"task_id": "t", "question": "q", "markdown": "# Report\n",
               "claim_source_map": [], "counts": {}, "generated_at": "now",
               "sources": [], "gaps": [], "research_gaps": [], "conflicts": [],
               "method": "extractive", "method_note": "",
               "findings": [], "verification_status": {}}
    monkeypatch.setattr(report_mod, "build_report",
                        lambda state, fmt, graph=None: dict(minimal))
    out = report_mod.write_report(target, {"task_id": "t"})

    assert out["retrieval_attribution"]["only_on"] == 1
    assert "Where the evidence came from" in out["markdown"]
    assert "the evidence is" in out["markdown"]
    verification = json.loads((target / "verification_result.json").read_text())
    assert verification["retrieval_attribution"]["shared"] == 1
    assert "Where the evidence came from" in (target / "report.md").read_text()


def test_a_report_without_a_pair_gets_no_attribution_block(tmp_path, monkeypatch):
    from adverge.retrieval import report as report_mod

    target = tmp_path / "task"
    target.mkdir()
    minimal = {"task_id": "t", "question": "q", "markdown": "# Report\n",
               "claim_source_map": [], "counts": {}, "generated_at": "now",
               "sources": [], "gaps": [], "research_gaps": [], "conflicts": [],
               "method": "extractive", "method_note": "",
               "findings": [], "verification_status": {}}
    monkeypatch.setattr(report_mod, "build_report",
                        lambda state, fmt, graph=None: dict(minimal))
    out = report_mod.write_report(target, {"task_id": "t"})
    assert "retrieval_attribution" not in out
    assert "Where the evidence came from" not in (target / "report.md").read_text()
