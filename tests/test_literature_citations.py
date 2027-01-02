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


def test_reference_parsing_tolerates_doi_label_and_trailing_year():
    from adverge.literature.parsers import parse_reference_entry

    entry = parse_reference_entry(
        "[5] Boiko, D. A. (2023). Autonomous chemical research with large language "
        "models. Nature, 624, 570-578. DOI: 10.1038/s41586-023-06792-0", 5)
    assert entry["title"] == "Autonomous chemical research with large language models"
    assert entry["venue"] == "Nature"
    assert entry["volume"] == "624"
    assert entry["pages"] == "570-578"
    assert entry["doi"] == "10.1038/s41586-023-06792-0"

    trailing = parse_reference_entry(
        "[2] Boiko D.A. et al. Autonomous chemical research with large language models. "
        "Nature 624, 570-578 (2023). https://doi.org/10.1038/s41586-023-06792-0", 2)
    assert trailing["title"] == "Autonomous chemical research with large language models"
    assert any("Boiko" in author for author in trailing["authors"])
    assert trailing["year"] == 2023
    assert trailing["venue"] == "Nature"
    assert trailing["volume"] == "624"
    assert trailing["pages"] == "570-578"

    unverified_trailing = parse_reference_entry(
        "[5] Navarro-Vázquez A., Gil R.R., Blinov K. Computer-Assisted 3D Structure "
        "Elucidation (CASE-3D) of Natural Products Combining Isotropic and Anisotropic "
        "NMR Parameters. Journal of Natural Products 81, 203-210 (2018). "
        "DOI UNVERIFIED.", 5)
    assert unverified_trailing["title"].startswith("Computer-Assisted 3D Structure Elucidation")
    assert unverified_trailing["venue"] == "Journal of Natural Products"
    assert unverified_trailing["volume"] == "81"
    assert unverified_trailing["pages"] == "203-210"
    assert unverified_trailing["doi"] == ""

    mid_year = parse_reference_entry(
        "[2] Boiko D.A. et al. Autonomous chemical research with large language "
        "models. Nature (2023) 624:570-578. https://doi.org/10.1038/s41586-023-06792-0", 2)
    assert mid_year["title"] == "Autonomous chemical research with large language models"
    assert mid_year["venue"] == "Nature"
    assert mid_year["volume"] == "624"
    assert mid_year["pages"] == "570-578"
    assert mid_year["year"] == 2023
    assert mid_year["doi"] == "10.1038/s41586-023-06792-0"


def test_reference_resource_type_ignores_title_keywords_but_keeps_repo_evidence():
    from adverge.literature.parsers import parse_reference_entry

    paper = parse_reference_entry(
        "[1] Wang, Q. et al. (2025). NMRExtractor: leveraging large language models to "
        "construct an experimental NMR database from open-source scientific literature. "
        "Chemical Science, 16, 11548-11558.", 1)
    assert paper["resource_type"] == "paper"
    software = parse_reference_entry(
        "[2] Project maintainers. (2024). nmr-toolkit: an open-source package. GitHub. "
        "https://github.com/example/nmr-toolkit", 2)
    assert software["resource_type"] == "software"
    dataset = parse_reference_entry(
        "[3] Data authors. (2023). NMR shift collection. Zenodo. "
        "https://zenodo.org/record/12345", 3)
    assert dataset["resource_type"] == "dataset"


def test_reference_section_stops_at_next_markdown_heading():
    text = (
        "# Dossier\n\n## References\n"
        "[1] Smith, A. (2020). Title one. Journal, 1, 1-2.\n"
        "[2] Jones, B. (2021). Title two. Journal, 2, 3-4.\n\n"
        "## Dataset\n```json\n[{\"x\": 1}]\n```\n"
    )
    refs, _, _ = parse_references(text_document(text, name="dossier.md"))
    assert [row["id"] for row in refs] == ["ref-1", "ref-2"]
    assert "Dataset" not in refs[-1]["raw"]


def test_lookup_reference_searches_title_when_doi_resolves_to_other_work():
    from adverge.literature import metadata

    class FakeClient(metadata.MetadataClient):
        def __init__(self, doi_candidate):
            super().__init__(crossref=False, openalex=False)
            self.calls = []
            self.doi_candidate = doi_candidate

        def lookup_doi(self, doi):
            self.calls.append(("doi", doi))
            return ([self.doi_candidate], [])

        def search_title(self, title, *, rows=5):
            self.calls.append(("title", title))
            return ([_candidate(
                "10.1021/acs.jnatprod.7b00926",
                "Computer-Assisted 3D Structure Elucidation (CASE-3D) of Natural Products "
                "Combining Isotropic and Anisotropic NMR Parameters",
                ["Navarro-Vazquez, A", "Gil, R. R", "Blinov, K"], 2018,
                "Journal of Natural Products", "203-210")], [])

    reference = {
        "id": "ref-5", "number": 5, "resource_type": "paper",
        "doi": "10.1021/acs.jnatprod.7b00426",
        "title": "Computer-Assisted 3D Structure Elucidation (CASE-3D) of Natural Products "
                 "Combining Isotropic and Anisotropic NMR Parameters",
        "authors": ["Navarro-Vazquez, A"], "year": 2018,
        "venue": "Journal of Natural Products", "volume": "81", "pages": "203-210",
        "urls": [], "raw": "ref",
    }
    wrong_doi = _candidate(
        "10.1021/acs.jnatprod.7b00426",
        "Deinococcucins A-D, cyclic lipopeptides", ["Other, A"], 2017,
        "Journal of Natural Products", "1-9")
    client = FakeClient(wrong_doi)
    lookup = client.lookup_reference(reference)
    assert ("title", reference["title"]) in client.calls
    row = metadata.classify_reference(reference, lookup)
    assert row["matched_record"]["doi"] == "10.1021/acs.jnatprod.7b00926"
    assert row["verdict"] == "MAJOR_INCONSISTENCY"
    assert any("DOI differs" in note for note in row["notes"])

    same = _candidate(
        "10.1021/acs.jnatprod.7b00926",
        reference["title"], ["Navarro-Vazquez, A", "Gil, R. R", "Blinov, K"], 2018,
        "Journal of Natural Products", "203-210")
    client_ok = FakeClient(same)
    reference_ok = dict(reference, doi="10.1021/acs.jnatprod.7b00926")
    row_ok = metadata.classify_reference(reference_ok,
                                         client_ok.lookup_reference(reference_ok))
    assert ("title", reference["title"]) not in client_ok.calls
    assert row_ok["verdict"] == "CORRECT"


def test_surname_matching_accepts_trailing_initials_without_comma():
    from adverge.literature import metadata

    assert metadata._surname("Boiko DA") == "boiko"
    assert metadata._surname("Wang Q.") == "wang"
    assert metadata._surname("Navarro-Vázquez A.") == "navarro-vázquez"
    assert metadata._surname("Qinggong Wang") == "wang"
    reference = {
        "id": "ref-2", "resource_type": "paper",
        "doi": "10.1038/s41586-023-06792-0",
        "title": "Autonomous chemical research with large language models",
        "authors": ["Boiko DA"], "year": 2023, "venue": "Nature",
        "volume": "624", "pages": "570-578", "urls": [], "raw": "ref",
    }
    candidate = _candidate(
        "10.1038/s41586-023-06792-0",
        "Autonomous chemical research with large language models",
        ["Boiko, Daniil A.", "MacKnight, Robert"], 2023, "Nature", "570-578")
    row = metadata.classify_reference(reference, {"candidates": [candidate], "errors": []})
    assert row["verdict"] == "CORRECT"
    assert row["match"]["authors"] == "yes"
    hyphenated = dict(reference, authors=["Navarro-Vázquez A."],
                      title="Computer-Assisted 3D Structure Elucidation (CASE-3D)",
                      doi="10.1021/acs.jnatprod.7b00926")
    candidate2 = _candidate(
        "10.1021/acs.jnatprod.7b00926",
        "Computer-Assisted 3D Structure Elucidation (CASE-3D)",
        ["Navarro-Vázquez, Armando"], 2023, "Nature", "203-210")
    row2 = metadata.classify_reference(hyphenated, {"candidates": [candidate2], "errors": []})
    assert row2["match"]["authors"] == "yes"


def test_crossref_article_number_is_used_when_page_is_absent():
    from adverge.literature import metadata

    candidate = metadata._crossref_candidate({
        "DOI": "10.1126/science.aax1566",
        "page": None,
        "article-number": "eaax1566",
        "volume": "365",
        "title": ["A robotic platform for flow synthesis of organic compounds"],
        "container-title": ["Science"],
        "author": [{"family": "Coley", "given": "Connor W."}],
        "issued": {"date-parts": [[2019]]},
    })
    assert candidate["pages"] == "eaax1566"
    assert candidate["volume"] == "365"


def test_title_search_discards_peer_review_records():
    from adverge.literature import metadata

    review = {
        "source": "crossref", "source_id": "doi:10.1039/d4sc08802f/v2/review2",
        "doi": "10.1039/d4sc08802f/v2/review2",
        "title": 'Review for "NMRExtractor: leveraging large language models"',
        "authors": [], "year": 2025, "venue": "", "volume": "", "pages": "",
        "url": "", "oa_url": "", "type": "peer-review",
    }
    article = _candidate(
        "10.1039/d4sc08802f",
        "NMRExtractor: leveraging large language models",
        ["Wang, Qinggong"], 2025, "Chemical Science", "11548-11558")
    kept = metadata._dedupe_candidates([review, article])
    assert [row["doi"] for row in kept] == ["10.1039/d4sc08802f"]


def test_metadata_client_retries_transient_network_error(monkeypatch):
    import urllib.error
    from adverge.literature import metadata as metadata_mod

    calls = {"n": 0}
    payload = json.dumps({"message": {"DOI": "10.1039/d4sc08802f",
                                      "title": ["Title"], "container-title": ["Chemical Science"],
                                      "author": [{"family": "Wang", "given": "Q"}],
                                      "issued": {"date-parts": [[2025]]}}}).encode("utf-8")

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, _limit=-1):
            return payload

    def fake_urlopen(request, timeout=0):
        calls["n"] += 1
        if calls["n"] < 3:
            raise urllib.error.URLError("temporary network error")
        return FakeResponse()

    monkeypatch.setattr(metadata_mod.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(metadata_mod.time, "sleep", lambda *_: None)
    client = metadata_mod.MetadataClient(crossref=True, openalex=False)
    data = client._get_json(metadata_mod.CROSSREF_BASE + "/works/10.1039/d4sc08802f")
    assert calls["n"] == 3
    assert data["message"]["DOI"] == "10.1039/d4sc08802f"


def test_reference_parser_preserves_space_initials_and_unicode_surname():
    from adverge.literature.parsers import parse_reference_entry

    entry = parse_reference_entry(
        "[6] Kowalski M., Reinholt S. (2022). Quantum-assisted NMR dereplication "
        "of natural products. Journal of Cheminformatics. DOI UNVERIFIED; metadata unconfirmed.", 6)
    assert entry["authors"] == ["Kowalski, M", "Reinholt, S"]
    assert entry["venue"] == "Journal of Cheminformatics"
    assert entry["year"] == 2022
    accented = parse_reference_entry(
        "[5] Navarro-Vázquez A., Gil R.R., Blinov K. (2018). Computer-Assisted 3D "
        "Structure Elucidation of Natural Products. Journal of Natural Products, 81, 203-210.", 5)
    assert accented["authors"] == ["Navarro-Vázquez, A", "Gil, R.R", "Blinov, K"]
