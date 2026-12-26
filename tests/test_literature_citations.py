"""Citation audit: parsing, metadata verdicts, provenance-backed entailment."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from adverge.literature import citations, cli as literature_cli
from adverge.literature.parsers import parse_claims, parse_references, text_document
from adverge.literature.schemas import (
    CITATION_FACT_CHECK_SCHEMA,
    SchemaError,
    validate_citation_audit,
)

SAMPLE = """# Test manuscript

AlphaFold predicts 3D protein coordinates from MSAs (Jumper et al., 2021). ESMFold removes the MSA requirement and is faster (Lin et al., 2022). CryoEM diffusion resolves ensembles (Evans et al., 2024). Protein language models are useful (Smith et al., 2020).

## References
[1] Jumper, J., Evans, R., Pritzel, A. (2021). Highly accurate protein structure prediction with AlphaFold. Nature, 596, 583–589. https://doi.org/10.1038/s41586-021-03819-2
[2] Lin, Z., Akin, H., Rao, R. (2022). Evolutionary-scale prediction of atomic-level protein structure with a language model. Science, 379, 1123–1130. https://doi.org/10.1126/science.ade2574
[3] Evans, R., Doe, J. (2024). Equivariant cryo-EM ensemble refinement with score-based folding networks. Nature Methods, 21, 412–425. https://doi.org/10.1038/s41592-024-09999-x
[4] Smith, A. (2020). A review of protein folding. Annual Review, 10, 1-10. https://doi.org/10.1000/smith2020
"""


def _candidate(doi, title, authors, year, venue, pages):
    return {"source": "crossref", "source_id": "doi:" + doi, "doi": doi,
            "title": title, "authors": authors, "year": year, "venue": venue,
            "volume": "", "pages": pages, "url": "https://doi.org/" + doi,
            "oa_url": "", "type": "journal-article"}


def _lookup_map():
    return {
        "ref-1": {"candidates": [_candidate(
            "10.1038/s41586-021-03819-2",
            "Highly accurate protein structure prediction with AlphaFold",
            ["Jumper, J", "Evans, R", "Pritzel, A"], 2021, "Nature", "583-589")],
            "errors": [], "offline": False},
        "ref-2": {"candidates": [_candidate(
            "10.1126/science.ade2574",
            "Evolutionary-scale prediction of atomic-level protein structure with a language model",
            ["Lin, Z", "Akin, H", "Rao, R"], 2023, "Science", "1123-1130")],
            "errors": [], "offline": False},
        "ref-3": {"candidates": [], "errors": [], "offline": False},
        "ref-4": {"candidates": [_candidate(
            "10.1000/smith2020", "A review of protein folding",
            ["Smith, A"], 2020, "Annual Review", "1-10")],
            "errors": [], "offline": False},
    }


def _fulltext_dir(tmp_path: Path) -> dict:
    (tmp_path / "jumper_2021.txt").write_text(
        "Abstract\n\nAlphaFold predicts 3D protein coordinates from multiple "
        "sequence alignments (MSAs) with near-experimental atomic accuracy.\n\n"
        "Methods\n\nWe used MSA inputs.", encoding="utf-8")
    (tmp_path / "lin_2022.txt").write_text(
        "Abstract\n\nESMFold removes the MSA requirement and is faster than "
        "AlphaFold2 on protein sequences.", encoding="utf-8")
    return {"ref-1": tmp_path / "jumper_2021.txt",
            "ref-2": tmp_path / "lin_2022.txt"}


def _fake_lookup(reference):
    return _lookup_map()[reference["id"]]


def test_parse_references_and_claims_from_markdown():
    document = text_document(SAMPLE)
    refs, start, _ = parse_references(document)
    assert [ref["id"] for ref in refs] == ["ref-1", "ref-2", "ref-3", "ref-4"]
    assert refs[0]["title"] == "Highly accurate protein structure prediction with AlphaFold"
    assert refs[0]["authors"][0] == "Jumper, J"
    assert refs[0]["year"] == 2021
    assert refs[0]["venue"] == "Nature"
    assert refs[0]["volume"] == "596"
    assert refs[0]["pages"] == "583–589"
    assert refs[0]["doi"] == "10.1038/s41586-021-03819-2"
    claims = parse_claims(document, refs, start)
    assert [claim["ref_id"] for claim in claims] == ["ref-1", "ref-2", "ref-3", "ref-4"]
    assert claims[0]["claim_text"] == "AlphaFold predicts 3D protein coordinates from MSAs"
    assert claims[0]["unambiguously_attributed"] is True
    assert claims[0]["directly_verifiable"] is True


def test_audit_classifies_verdicts_and_resolves_quotes(tmp_path):
    audit = citations.run_citation_audit(
        text=SAMPLE, cited_pdfs=_fulltext_dir(tmp_path), lookup=_fake_lookup)
    verdicts = {row["id"]: row["verdict"] for row in audit["verification"]["references"]}
    assert verdicts == {
        "ref-1": "CORRECT",
        "ref-2": "MINOR_INCONSISTENCY",
        "ref-3": "MAJOR_INCONSISTENCY",
        "ref-4": "CORRECT",
    }
    facts = {row["claim_id"]: row for row in audit["fact_check"]["claims"]}
    assert facts["claim-1"]["verdict"] == "SUPPORTED"
    assert facts["claim-1"]["quote_verified"] is True
    assert facts["claim-1"]["coords"] == [1, 1, 1]
    assert facts["claim-1"]["quote"] == (
        "AlphaFold predicts 3D protein coordinates from multiple sequence "
        "alignments (MSAs) with near-experimental atomic accuracy.")
    assert facts["claim-2"]["verdict"] == "SUPPORTED"
    assert facts["claim-3"]["verdict"] == "SKIPPED"  # major reference inconsistency
    assert facts["claim-4"]["verdict"] == "NO_FULLTEXT"
    assert not validate_citation_audit(audit["extraction"], audit["verification"],
                                       audit["fact_check"])


def test_offline_audit_is_unverified_not_major(tmp_path):
    audit = citations.run_citation_audit(text=SAMPLE, offline=True)
    verdicts = {row["id"]: row["verdict"] for row in audit["verification"]["references"]}
    assert set(verdicts.values()) == {"UNVERIFIED"}
    assert all("offline" in " ".join(row["notes"]) for row in audit["verification"]["references"])
    assert all(row["verdict"] == "SKIPPED" for row in audit["fact_check"]["claims"])


def test_model_judge_coordinates_are_resolved_locally(tmp_path):
    source = tmp_path / "jumper_2021.txt"
    source.write_text("Abstract\n\nA source sentence that supports the claim.", encoding="utf-8")

    def fake_judge(row):
        return {"verdict": "SUPPORTED", "coords": [1, 1, 1],
                "rationale": "model says supported",
                "quote": "A made-up quote the model must not control"}

    audit = citations.run_citation_audit(
        text=SAMPLE, cited_pdfs={"ref-1": source}, lookup=_fake_lookup, judge=fake_judge)
    row = next(item for item in audit["fact_check"]["claims"] if item["claim_id"] == "claim-1")
    assert row["verdict"] == "SUPPORTED"
    assert row["checked_by"] == "model"
    assert row["quote"] == "A source sentence that supports the claim."
    assert "made-up" not in row["quote"]

    def invalid_judge(_row):
        return {"verdict": "SUPPORTED", "coords": [9, 9, 9],
                "rationale": "coordinates do not exist", "quote": "fabricated"}

    audit = citations.run_citation_audit(
        text=SAMPLE, cited_pdfs={"ref-1": source}, lookup=_fake_lookup, judge=invalid_judge)
    row = next(item for item in audit["fact_check"]["claims"] if item["claim_id"] == "claim-1")
    assert row["verdict"] == "INCONCLUSIVE"
    assert row["quote"] == ""
    assert row["quote_verified"] is False


def test_schema_rejects_unverified_supported_quote(tmp_path):
    audit = citations.run_citation_audit(
        text=SAMPLE, cited_pdfs=_fulltext_dir(tmp_path), lookup=_fake_lookup)
    bad = json.loads(json.dumps(audit["fact_check"]))
    row = next(item for item in bad["claims"] if item["verdict"] == "SUPPORTED")
    row["quote_verified"] = False
    assert bad["schema"] == CITATION_FACT_CHECK_SCHEMA
    errors = validate_citation_audit(audit["extraction"], audit["verification"], bad)
    assert any("quote_verified" in error for error in errors)
    with pytest.raises(SchemaError):
        from adverge.literature.schemas import assert_valid_citation_audit
        assert_valid_citation_audit(audit["extraction"], audit["verification"], bad)


def test_write_artifacts_and_cli_validate(tmp_path, monkeypatch):
    audit = citations.run_citation_audit(
        text=SAMPLE, cited_pdfs=_fulltext_dir(tmp_path), lookup=_fake_lookup)
    paths = citations.write_citation_artifacts(tmp_path / "out", audit)
    for key in ("extraction", "verification", "fact_check", "audit"):
        assert Path(paths[key]).is_file()
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path / "state"))
    assert literature_cli.main(["validate", str(tmp_path / "out")]) == 0


def test_cli_check_offline_writes_artifacts(tmp_path):
    source = tmp_path / "paper.md"
    source.write_text(SAMPLE, encoding="utf-8")
    out = tmp_path / "out"
    rc = literature_cli.main(["check", str(source), "--offline", "--no-save",
                              "--out", str(out), "--json"])
    assert rc == 0
    assert (out / "extraction.json").is_file()
    assert (out / "verification.json").is_file()
    assert (out / "fact_check.json").is_file()
    from adverge.literature.schemas import validate_citation_audit
    loaded = {key: json.loads((out / (key + ".json")).read_text(encoding="utf-8"))
              for key in ("extraction", "verification", "fact_check")}
    assert validate_citation_audit(loaded["extraction"], loaded["verification"],
                                   loaded["fact_check"]) == []
    assert all(row["verdict"] == "UNVERIFIED"
               for row in loaded["verification"]["references"])


def test_pdf_manuscript_is_parsed(tmp_path):
    fitz = pytest.importorskip("fitz")
    path = tmp_path / "paper.pdf"
    document = fitz.open()
    page = document.new_page()
    lines = [
        "AlphaFold predicts 3D protein coordinates (Jumper et al., 2021).",
        "",
        "References",
        "[1] Jumper, J., Evans, R. (2021). Highly accurate protein structure",
        "prediction with AlphaFold. Nature, 596, 583-589.",
        "https://doi.org/10.1038/s41586-021-03819-2",
    ]
    y = 72
    for line in lines:
        if line:
            page.insert_text((72, y), line, fontsize=9)
        y += 16
    document.save(str(path))
    document.close()
    loaded = citations.load_document(path)
    assert loaded["kind"] == "pdf" and loaded["pages"]
    refs, start, _ = parse_references(loaded)
    assert len(refs) == 1 and refs[0]["doi"].startswith("10.1038/")
    claims = parse_claims(loaded, refs, start)
    assert len(claims) == 1 and claims[0]["ref_id"] == "ref-1"
