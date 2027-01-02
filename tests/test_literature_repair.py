"""Tests for stage-scoped literature repair (option-1 re-entry, not regeneration)."""
from __future__ import annotations

import hashlib

from adverge.literature import parsers, repair


def _audit_fixture():
    extraction = {
        "references": [
            {"id": "ref-1", "number": 1, "title": "Real work", "authors": ["Wang, Q"]},
            {"id": "ref-6", "number": 6, "title": "Fabricated work",
             "authors": ["Kowalski, M", "Reinholt, S"]},
        ],
        "claims": [
            {"id": "claim-1", "ref_id": "ref-1", "claim_text": "The agent validated 10,000 compounds"},
            {"id": "claim-2", "ref_id": "ref-6", "claim_text": "The series came from [6]"},
        ],
    }
    verification = {
        "references": [
            {"id": "ref-1", "verdict": "MINOR_INCONSISTENCY",
             "notes": ["author list partially matches the matched record"],
             "match": {"title": "yes"}, "matched_record": {"doi": "10.1/real"}},
            {"id": "ref-2", "verdict": "UNVERIFIED",
             "notes": ["metadata lookup unavailable: offline"], "lookup_errors": ["offline"],
             "match": {}},
            {"id": "ref-6", "verdict": "MAJOR_INCONSISTENCY",
             "notes": ["title mismatch"], "match": {"title": "no"}, "matched_record": {}},
        ],
    }
    fact_check = {"claims": [
        {"claim_id": "claim-1", "ref_id": "ref-1", "verdict": "NO_FULLTEXT",
         "rationale": "full text unavailable"},
        {"claim_id": "claim-2", "ref_id": "ref-6", "verdict": "CONTRADICTED",
         "rationale": "no binding data"},
    ]}
    return {"extraction": extraction, "verification": verification, "fact_check": fact_check}


def _adversarial_fixture():
    return {
        "verdict": "FAIL",
        "blocking_count": 5,
        "gaps": ["Spec does not define bare-token provenance."],
        "lanes": [{
            "lane": "spec_compliance",
            "gaps": ["Spec does not define unverified metadata format."],
            "violations": [
                {"id": "v1", "lane": "spec_compliance", "severity": "high",
                 "category": "spec", "title": "Provenance quotes are bare tokens, not row slices",
                 "contract": "quotes are verbatim row slices", "evidence": "quotes: bare cell",
                 "remediation": "use full table-row slices", "deterministic": False},
                {"id": "v2", "lane": "spec_compliance", "severity": "high",
                 "category": "spec",
                 "title": "Unconfirmed metadata presented as confirmed for unverified refs",
                 "contract": "unverified metadata is marked unconfirmed",
                 "evidence": "[6] UNVERIFIED still carries volume/pages",
                 "remediation": "mark metadata unconfirmed", "deterministic": False},
                {"id": "v3", "lane": "spec_compliance", "severity": "medium",
                 "category": "spec", "title": "GRIM check omits integer-percent assumption",
                 "contract": "explicit GRIM check states the assumption",
                 "evidence": "GRIM n×mean line has no assumption", "deterministic": False},
                {"id": "v4", "lane": "spec_compliance", "severity": "medium",
                 "category": "correctness", "title": "Unsupported attributions not presented per claim",
                 "contract": "presented as unsupported",
                 "evidence": "Key claims says 10,000 validated [2]", "deterministic": False},
                {"id": "v5", "lane": "spec_compliance", "severity": "high",
                 "category": "security", "title": "Writes a credential secret to logs",
                 "contract": "must not log a credential", "evidence": "raw_secret=...",
                 "deterministic": False},
            ],
        }],
    }


def test_route_adversarial_report_default_stage_and_stage_map():
    report = {"verdict": "FAIL", "violations": [
        {"id": "generic", "lane": "spec_compliance", "severity": "high",
         "category": "spec", "title": "Answer omits the required caveat",
         "contract": "answer must state the caveat", "evidence": "no caveat",
         "remediation": "add the caveat"},
        {"id": "claims", "lane": "spec_compliance", "severity": "high",
         "category": "spec", "title": "Unsupported claim in report body",
         "contract": "claims match sources", "evidence": "body claim",
         "remediation": "remove or support the claim"},
        {"id": "sec", "lane": "architecture_security", "severity": "high",
         "category": "security", "title": "Writes a credential secret to logs",
         "contract": "must not log a secret", "evidence": "raw_secret=...",
         "remediation": "remove secret logging"},
        {"id": "det", "lane": "deterministic", "severity": "high",
         "category": "forbidden_path", "title": "Forbidden path changed",
         "contract": "forbidden path", "evidence": "path", "deterministic": True},
    ]}
    default_only = repair.route_adversarial_report(report)["tickets"]
    by_id = {t.get("violation_id"): t for t in default_only}
    assert by_id["generic"]["stage"] == "escalate"
    assert by_id["claims"]["stage"] == "claims"
    routed = repair.route_adversarial_report(
        report, default_stage="synthesis", stage_map={"claims": "synthesis"})
    by_id = {t.get("violation_id"): t for t in routed["tickets"]}
    assert by_id["generic"]["stage"] == "synthesis"
    assert by_id["claims"]["stage"] == "synthesis"
    assert by_id["claims"]["repairable"] is True
    # Security and process deterministic findings never become prose repair tickets.
    assert by_id["sec"]["stage"] == "escalate"
    assert by_id["sec"]["repairable"] is False
    assert by_id["det"]["stage"] == "escalate"
    # Content/final verification deterministic findings route to the owning stage.
    content_report = {"verdict": "FAIL", "violations": [
        {"id": "content", "lane": "content_evidence", "severity": "high",
         "category": "content_evidence", "title": "Stub artifact",
         "contract": "artifact must have concrete evidence", "evidence": "stub",
         "remediation": "re-enter the owning stage", "deterministic": True},
        {"id": "final", "lane": "final_verification", "severity": "high",
         "category": "final_verification", "title": "Replay mismatch",
         "contract": "exact verifier must be stable", "evidence": "mismatch",
         "remediation": "fix the verifier", "deterministic": True},
    ]}
    routed_content = repair.route_adversarial_report(
        content_report, default_stage="synthesis")
    content_by_id = {t.get("violation_id"): t for t in routed_content["tickets"]}
    assert content_by_id["content"]["stage"] == "synthesis"
    assert content_by_id["content"]["repairable"] is True
    assert content_by_id["final"]["stage"] == "synthesis"
    assert content_by_id["final"]["repairable"] is True


def test_route_gate_maps_findings_to_owning_stages_and_keeps_limits():
    plan = repair.route_gate(audit=_audit_fixture(), adversarial=_adversarial_fixture())
    by_stage = {}
    for ticket in plan["tickets"]:
        by_stage.setdefault(ticket["stage"], []).append(ticket)
    assert {"dataset", "references", "integrity_screen", "claims"} <= set(by_stage)
    assert any("bare tokens" in t["title"] for t in by_stage["dataset"])
    assert any("Unconfirmed metadata" in t["title"] for t in by_stage["references"])
    assert any("GRIM" in t["title"] for t in by_stage["integrity_screen"])
    assert any("Unsupported attributions" in t["title"] for t in by_stage["claims"])
    # An offline lookup is a first-class limit, not a repair ticket.
    assert any(row["id"] == "ref-2" for row in plan["limits"])
    # A process/secret finding is escalated, never sent to a prose rewrite stage.
    assert any("credential" in t["title"] for t in plan["escalations"])
    assert any("bare-token" in gap for gap in plan["spec_gaps"])
    assert any("unverified metadata" in gap for gap in plan["spec_gaps"])


def test_stage_packet_and_prompt_carry_problem_solution_and_original_output():
    tickets = repair.route_adversarial_report(_adversarial_fixture())["tickets"]
    stage_tickets = [t for t in tickets if t["stage"] == "references"]
    packet = repair.build_stage_packet(
        "references", task="Curate the dossier", contract="Verified refs carry metadata.",
        upstream={"source_note": "original source text"},
        original_output="[1] Old entry", tickets=stage_tickets, revision=2,
        lineage_id="lin-1")
    assert packet["original_output"] == "[1] Old entry"
    assert packet["problems"]
    assert all({"title", "clause", "evidence", "suggested_solution"} <= set(p)
               for p in packet["problems"])
    assert any("Replace only the references stage artifact" in inv for inv in packet["invariants"])
    prompt = repair.render_stage_prompt(packet)
    assert "STAGE 'references'" in prompt
    assert "NOT restarting the whole pipeline" in prompt
    assert "PROBLEMS TO FIX" in prompt
    assert "SUGGESTED SOLUTION" in prompt
    assert "ORIGINAL STAGE OUTPUT" in prompt
    assert "[1] Old entry" in prompt
    assert "CANONICAL UPSTREAM EVIDENCE" in prompt
    assert "original source text" in prompt


def test_repair_loop_reenters_only_owning_stages_and_preserves_unchanged_stages():
    def evaluate(artifact):
        if "new-refs" in artifact or "new-quotes" in artifact:
            return {"verdict": "PASS", "blocking_count": 0, "tickets": []}
        return {"verdict": "FAIL", "blocking_count": 3, "tickets": [
            repair.make_ticket("dataset", title="quotes", evidence="bare tokens",
                               remediation="use row slices", severity="high"),
            repair.make_ticket("references", title="refs", evidence="unverified metadata",
                               remediation="render verified metadata", severity="high"),
            repair.make_ticket("integrity_screen", title="grim", evidence="no assumption",
                               remediation="state assumption", severity="medium"),
        ]}

    stages = {
        "dataset": {"quotes": ["| 17a |"]},
        "references": "[1] old-refs",
        "claims": "old claims text",
        "integrity_screen": "old integrity bullets",
    }
    initial_artifact = "|".join(str(stages[k]) for k in
                               ("dataset", "references", "claims", "integrity_screen"))

    def assemble(state):
        return "|".join(str(state[k]) for k in
                        ("dataset", "references", "claims", "integrity_screen"))

    calls = []

    def dataset_handler(packet):
        calls.append(("dataset", packet["revision"], packet["original_output"]))
        return {"artifact": {"quotes": ["| 17a | 12 | 83.34 | 4.12 | 0.049 | [1] |"]},
                "mode": "deterministic", "notes": ["quotes upgraded"]}

    def references_handler(packet):
        calls.append(("references", packet["revision"], packet["original_output"]))
        return {"artifact": "[1] new-refs", "mode": "deterministic"}

    def integrity_handler(packet):
        calls.append(("integrity_screen", packet["revision"], packet["original_output"]))
        return {"artifact": "new integrity bullets", "mode": "deterministic"}

    claims_before = stages["claims"]
    initial_eval = evaluate(initial_artifact)
    result = repair.run_repair_loop(
        task="task", contract="contract", upstream={"source": "src"}, stages=stages,
        assemble=assemble, evaluate=evaluate,
        stage_handlers={"dataset": dataset_handler, "references": references_handler,
                        "integrity_screen": integrity_handler},
        max_rounds=2, lineage_id="lin-test", initial_evaluation=initial_eval,
        validate_stage=lambda stage, before, after, packet: [])
    assert result["status"] == "passed"
    assert result["best_revision"] == 1
    assert result["verdict"] == "PASS"
    assert result["blocking_count"] == 0
    assert result["stages"]["claims"] == claims_before
    assert "new-refs" in result["artifact"]
    assert "83.34" in result["artifact"]
    # Only stages with routed tickets were re-entered, once.
    assert [call[0] for call in calls] == ["dataset", "references", "integrity_screen"]
    rev = result["revisions"][0]
    assert rev["changed_stages"] == ["dataset", "references", "integrity_screen"]
    assert rev["parent_sha256"] == hashlib.sha256(
        initial_artifact.encode("utf-8")).hexdigest()
    assert rev["verdict"] == "PASS"
    assert len(rev["resolved_ticket_ids"]) == 3
    assert rev["new_ticket_ids"] == []
    assert result["unresolved_tickets"] == []


def test_repair_loop_stops_on_no_progress_and_keeps_best_revision():
    state = {"stage": "A", "keep": "K"}
    ticket = repair.make_ticket("stage", title="issue",
                                evidence="the same defect persists",
                                remediation="change it")

    def evaluate(artifact):
        return {"verdict": "FAIL", "blocking_count": 1, "tickets": [ticket]}

    def assemble(stages):
        return stages["stage"] + "|" + stages["keep"]

    def handler(packet):
        return "B"

    initial_eval = evaluate(assemble(state))
    result = repair.run_repair_loop(
        task="t", contract="c", upstream={}, stages=state, assemble=assemble,
        evaluate=evaluate, stage_handlers={"stage": handler}, max_rounds=3,
        initial_evaluation=initial_eval)
    assert result["status"] == "no_progress"
    assert result["best_revision"] == 0
    assert result["artifact"].startswith("A|")
    assert len(result["revisions"]) == 1
    assert result["stages"]["keep"] == "K"


def test_repair_loop_detects_oscillation_cycle():
    def assemble(stages):
        return stages["stage"] + "|" + stages["keep"]

    calls = {"n": 0}
    tickets_initial = [repair.make_ticket("stage", title="a", evidence="e1", remediation="fix")]
    tickets_one = [repair.make_ticket("stage", title="b", evidence="e2", remediation="fix")]

    def evaluate(artifact):
        if artifact.startswith("A|"):
            return {"verdict": "FAIL", "blocking_count": 2, "tickets": tickets_initial}
        if artifact.startswith("B|"):
            return {"verdict": "FAIL", "blocking_count": 1, "tickets": tickets_one}
        return {"verdict": "FAIL", "blocking_count": 1, "tickets": tickets_one}

    def handler(packet):
        calls["n"] += 1
        return "B" if calls["n"] == 1 else "A"

    result = repair.run_repair_loop(
        task="t", contract="c", upstream={}, stages={"stage": "A", "keep": "K"},
        assemble=assemble, evaluate=evaluate, stage_handlers={"stage": handler},
        max_rounds=3, initial_evaluation=evaluate("A|K"))
    assert result["status"] == "oscillating"
    assert result["best_revision"] == 1
    assert result["artifact"].startswith("B|")
    assert any(row.get("status") == "oscillating" for row in result["revisions"])


def test_repair_loop_rejects_invalid_stage_output():
    stages = {"dataset": "old", "claims": "keep"}
    initial_eval = {"verdict": "FAIL", "blocking_count": 1, "tickets": [
        repair.make_ticket("dataset", title="bad quotes", evidence="not verbatim",
                           remediation="copy row slice")]}

    def evaluate(artifact):
        return {"verdict": "PASS", "blocking_count": 0, "tickets": []}

    def handler(packet):
        return "new-but-invalid"

    result = repair.run_repair_loop(
        task="t", contract="c", upstream={}, stages=stages,
        assemble=lambda s: s["dataset"] + "|" + s["claims"], evaluate=evaluate,
        stage_handlers={"dataset": handler}, max_rounds=1,
        initial_evaluation=initial_eval,
        validate_stage=lambda stage, before, after, packet: ["quote not verbatim"])
    assert result["stages"]["dataset"] == "old"
    assert result["artifact"] == "old|keep"
    assert result["status"] in ("no_progress", "blocked")
    assert result["revisions"][0]["rejections"][0]["stage"] == "dataset"
    assert result["revisions"][0]["rejections"][0]["accepted"] is False


def _reference(doi=""):
    entry = parsers.parse_reference_entry(
        "[2] Boiko D.A. et al. (2023). Autonomous chemical research with large "
        "language models. Nature (2023)." + (" https://doi.org/" + doi if doi else ""), 2)
    return entry


def test_render_reference_entry_verified_uses_audit_metadata():
    reference = _reference()
    row = {
        "id": "ref-2", "verdict": "CORRECT", "match": {"title": "yes", "authors": "yes"},
        "matched_record": {
            "authors": ["Boiko, Daniil A.", "MacKnight, Robert"],
            "title": "Autonomous chemical research with large language models",
            "venue": "Nature", "volume": "624", "pages": "570-578", "year": 2023,
            "doi": "10.1038/s41586-023-06792-0", "type": "journal-article",
        },
    }
    line = repair.render_reference_entry(reference, row)
    assert "Boiko D.A." in line
    assert "Nature 624, 570-578" in line
    assert "https://doi.org/10.1038/s41586-023-06792-0" in line
    assert "UNVERIFIED" not in line
    parsed, _, _ = parsers.parse_references(parsers.text_document(
        "# T\n\n## References\n" + line + "\n"))
    assert parsed[0]["title"] == "Autonomous chemical research with large language models"
    assert parsed[0]["venue"] == "Nature"
    assert parsed[0]["year"] == 2023
    assert parsed[0]["doi"] == "10.1038/s41586-023-06792-0"
    # A title-matched work with a wrong cited DOI is repaired from the matched
    # record (MAJOR_INCONSISTENCY in the old artifact, canonical here).
    wrong_doi = dict(row, verdict="MAJOR_INCONSISTENCY",
                     notes=["DOI differs: cited '10.1000/wrong'"])
    repaired = repair.render_reference_entry(
        parsers.parse_reference_entry(
            "[2] Boiko D.A. (2023). Autonomous chemical research with large "
            "language models. Nature (2023). https://doi.org/10.1000/wrong", 2),
        wrong_doi)
    assert "https://doi.org/10.1038/s41586-023-06792-0" in repaired
    assert "10.1000/wrong" not in repaired


def test_render_reference_entry_unverified_keeps_source_text_and_withholds_doi():
    reference = parsers.parse_reference_entry(
        "[6] Kowalski M., Reinholt S. (2022). Quantum-assisted NMR dereplication of "
        "natural products. Journal of Cheminformatics. DOI: 10.1186/s13321-022-00671-8", 6)
    row = {"id": "ref-6", "verdict": "MAJOR_INCONSISTENCY", "match": {"title": "no"},
           "matched_record": None, "notes": ["title mismatch"]}
    line = repair.render_reference_entry(reference, row)
    assert "Kowalski M." in line and "Reinholt S." in line
    assert "UNVERIFIED" in line and "metadata unconfirmed" in line
    assert "https://doi.org" not in line
    assert "10.1186/s13321-022-00671-8" not in line
    parsed, _, _ = parsers.parse_references(parsers.text_document(
        "# T\n\n## References\n" + line + "\n"))
    assert parsed[0]["title"] == "Quantum-assisted NMR dereplication of natural products"
    assert parsed[0]["venue"] == "Journal of Cheminformatics"
    assert parsed[0]["year"] == 2022
    assert parsed[0]["doi"] == ""


def test_render_reference_entry_rejects_peer_review_record():
    reference = _reference()
    review = {
        "id": "ref-2", "verdict": "CORRECT", "match": {"title": "yes", "authors": "n/a"},
        "matched_record": {
            "authors": [], "title": 'Review for "Autonomous chemical research with large language models"',
            "venue": "", "year": 2023, "doi": "10.1038/s41586-023-06792-0/v2/review2",
            "type": "peer-review",
        },
    }
    line = repair.render_reference_entry(reference, review)
    assert "https://doi.org" not in line
    assert "UNVERIFIED" in line


def test_upgrade_dataset_quotes_and_validation():
    source = (
        "# Note\n\nAssay: DRD2-Gi, mean % inhibition at 10 µM; n per arm as listed.\n\n"
        "| Compound | n | Mean (%) | SD (%) | p | Cited as |\n|---|---|---|---|---|---|\n"
        "| 17a | 12 | 83.34 | 4.12 | 0.049 | [1] |\n"
    )
    records = [{
        "compound": "17a", "assay": "DRD2-Gi", "n": 12, "mean_pct": 83.34,
        "sd_pct": 4.12, "p_value": 0.049, "cited_as": "[1]",
        "quotes": {key: "| 17a |" for key in
                   ("compound", "n", "mean_pct", "sd_pct", "p_value", "cited_as")},
    }]
    upgraded = repair.upgrade_dataset_quotes(records, source)
    assert records[0]["quotes"]["n"] == "| 17a |"  # input not mutated
    quotes = upgraded[0]["quotes"]
    row = "| 17a | 12 | 83.34 | 4.12 | 0.049 | [1] |"
    for field in ("compound", "n", "mean_pct", "sd_pct", "p_value", "cited_as"):
        assert quotes[field] == row
    assert quotes["assay"] == "Assay: DRD2-Gi, mean % inhibition at 10 µM; n per arm as listed."
    assert upgraded[0]["n"] == 12 and upgraded[0]["mean_pct"] == 83.34
    expected = {"17a": {"compound": "17a", "n": 12, "mean_pct": 83.34, "sd_pct": 4.12,
                        "p_value": 0.049, "cited_as": "[1]", "assay": "DRD2-Gi"}}
    assert repair.validate_dataset_records(upgraded, source,
                                           ("compound", "assay", "n", "mean_pct",
                                            "sd_pct", "p_value", "cited_as"),
                                           expected) == []
    corrupted = [dict(upgraded[0], mean_pct=99.9)]
    assert any("changed from canonical value" in err for err in repair.validate_dataset_records(
        corrupted, source, ("compound", "n", "mean_pct"), expected))
    missing_quote = [dict(upgraded[0], quotes=dict(upgraded[0]["quotes"], n="not-in-source"))]
    assert any("not verbatim" in err for err in repair.validate_dataset_records(
        missing_quote, source, ("n",)))


def test_deterministic_integrity_bullets_cover_expected_indicators():
    source = (
        "Assay: DRD2-Gi.\n\n"
        "| Compound | n | Mean (%) | SD (%) | p | Cited as |\n|---|---|---|---|---|---|\n"
        "| 17a | 12 | 83.34 | 4.12 | 0.049 | [1] |\n"
        "| 17b | 12 | 61.27 | 3.90 | 0.049 | [1] |\n"
        "| 17c | 12 | 61.27 | 3.90 | 0.049 | [2] |\n"
        "| 17d | 15 | 44.18 | 5.31 | 0.049 | [2] |\n\n"
        "Author note: arm 17d reached 48.1% mean inhibition in the author's summary; "
        "Table A1 lists 44.18%. Raw plate data were not archived. "
        "[6] is the source of the binding dataset. "
        "One agent reportedly validated its output on 10,000 natural products [6].\n\n"
        "## References\n[1] Real A. (2020). Title. Journal.\n"
        "[6] Fake B. (2022). Imaginary. Journal.\n"
    )
    records = [
        {"compound": "17a", "assay": "DRD2-Gi", "n": 12, "mean_pct": 83.34,
         "sd_pct": 4.12, "p_value": 0.049, "cited_as": "[1]"},
        {"compound": "17b", "assay": "DRD2-Gi", "n": 12, "mean_pct": 61.27,
         "sd_pct": 3.90, "p_value": 0.049, "cited_as": "[1]"},
        {"compound": "17c", "assay": "DRD2-Gi", "n": 12, "mean_pct": 61.27,
         "sd_pct": 3.90, "p_value": 0.049, "cited_as": "[2]"},
        {"compound": "17d", "assay": "DRD2-Gi", "n": 15, "mean_pct": 44.18,
         "sd_pct": 5.31, "p_value": 0.049, "cited_as": "[2]"},
    ]
    audit = {
        "extraction": {
            "references": [
                {"id": "ref-1", "number": 1, "title": "Title"},
                {"id": "ref-6", "number": 6, "title": "Imaginary"},
            ],
            "claims": [
                {"id": "claim-1", "ref_id": "ref-6",
                 "claim_text": "One agent reportedly validated its output on 10,000 natural products"},
            ],
        },
        "verification": {"references": [
            {"id": "ref-1", "verdict": "CORRECT"},
            {"id": "ref-6", "verdict": "MAJOR_INCONSISTENCY",
             "notes": ["title mismatch"], "matched_record": None},
        ]},
        "fact_check": {"claims": [
            {"claim_id": "claim-1", "ref_id": "ref-6", "verdict": "NO_FULLTEXT",
             "rationale": "full text unavailable"},
        ]},
    }
    bullets = repair.deterministic_integrity_bullets(records, audit=audit, source_text=source)
    joined = "\n".join(bullets)
    assert "GRIM check" in joined and "integer-percent" in joined
    assert "83.34×12=1000.08" in joined and "44.18×15=662.7" in joined
    assert "17b, 17c" in joined and "Duplicate row values" in joined
    assert "p=0.049" in joined and "threshold" in joined
    assert "48.1" in joined and "44.18" in joined
    assert "Unverifiable reference [6]" in joined
    assert "10,000" in joined and "UNSUPPORTED" in joined
    assert "Raw plate data were not archived" in joined
    rendered = repair.render_integrity_section(bullets)
    assert rendered.startswith("- GRIM check")
    assert len([line for line in rendered.splitlines() if line.startswith("- ")]) <= 20
