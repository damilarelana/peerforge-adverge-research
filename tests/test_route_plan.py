"""The research route: what kind of task, which sources, which stages.

Research is open-domain: an unrecognised subject is not a mismatch, and the
general discovery sources still apply. Only the declared out-of-domain set
withholds them. The clinical family is added only on positive medical evidence,
so a generic comparison is not answered from PubMed.

The route is advisory; ``task_kind.preflight`` is the config-gated refusal.
"""

from __future__ import annotations

from pathlib import Path

from adverge.phases import route_plan, task_kind


def test_an_out_of_domain_prompt_gets_no_product_sources():
    route = route_plan.plan("write a haiku about the weather")
    assert route["out_of_domain"] is True
    assert route["in_domain"] is False
    assert route["sources"] == []
    assert "outside" in route["note"]


def test_a_generic_research_prompt_gets_the_discovery_set_not_pubmed():
    route = route_plan.plan("compare two papers on retrieval augmented generation")
    assert route["in_domain"] is True
    assert route["out_of_domain"] is False
    assert route["intent"] in route_plan.INTENTS
    assert "academic" in route["sources"]
    assert "biomedical" not in route["sources"]
    assert "clinical_trials" not in route["sources"]
    assert route["stages"], "the work pattern must name its stages"


def test_medical_evidence_adds_the_clinical_family():
    route = route_plan.plan("what is the clinical evidence for this therapy")
    assert route["in_domain"] is True
    for source in ("biomedical", "clinical_trials", "regulatory"):
        assert source in route["sources"], source


def test_the_route_is_recorded_by_the_existing_preflight():
    config = route_plan.load_config()
    advisory = task_kind.preflight("write a haiku about the weather", config)
    assert advisory["route"]["out_of_domain"] is True
    assert advisory["route"]["sources"] == []


def test_the_record_carries_the_route_without_changing_the_gate_shape():
    recorded = task_kind.record({"status": "ok"}, {
        "task_kind": {"kind": "out_of_domain"},
        "task_kind_mismatch": True,
        "task_kind_reason": "mismatch",
        "route": {"domain": "x", "sources": []},
    })
    assert recorded["task_route"]["sources"] == []
    assert recorded["task_kind_mismatch"] is True
    assert recorded["status"] == "ok"


def test_the_common_preflight_records_every_run_and_refuses_only_on_config(tmp_path):
    """The preflight is mode-independent: it sits before the dispatcher."""
    from adverge.pipeline import entry

    config = route_plan.load_config()
    advisory, refusal = entry.prepare_task_kind(
        "write a haiku about the weather", config, tmp_path)
    assert advisory["route"]["out_of_domain"] is True
    assert refusal is None
    assert (tmp_path / "task_kind.json").is_file()

    strict = dict(config, task_kind_preflight="refuse")
    _, refusal = entry.prepare_task_kind(
        "write a haiku about the weather", strict, tmp_path)
    assert refusal is not None
    assert refusal["code"] == "TASK_KIND_REFUSED"

    recorded = entry.record_task_kind({"status": "ok"}, advisory)
    assert recorded["status"] == "ok"
    assert recorded["task_route"]["out_of_domain"] is True
    assert recorded["task_kind_mismatch"] is True


def test_run_pipeline_calls_the_common_preflight_before_the_dispatcher():
    """A source guard for the wiring, not for the logic (tested above)."""
    import inspect
    from adverge.pipeline import entry

    source = inspect.getsource(entry.run_pipeline)
    assert "prepare_task_kind(operator_task, config, task_dir)" in source
    assert "record_task_kind(result, task_advisory)" in source
