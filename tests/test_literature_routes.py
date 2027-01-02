"""Literature API routes: uploads, persistence, validation refusals."""
from __future__ import annotations

import base64
import json

from gui.backend import literature_routes as routes
from gui.backend import main as backend


def _unwrap(response):
    status, body = response
    assert status == 200, body
    assert body["status"] == 200
    return body["payload"]


def test_literature_routes_are_mounted():
    paths = {entry["path"] for entry in backend.ROUTES.values()}
    for expected in (
        "/api/v3/literature/status",
        "/api/v3/literature/citations/check",
        "/api/v3/literature/citations/list",
        "/api/v3/literature/citations/get",
        "/api/v3/literature/datasets/curate",
        "/api/v3/literature/datasets/list",
        "/api/v3/literature/datasets/get",
    ):
        assert expected in paths
    assert backend.body_limit_for("/api/v3/literature/citations/check") == 48 * 1024 * 1024


def test_citation_check_persists_and_lists(tmp_path, monkeypatch):
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path / "state"))
    text = (
        "AlphaFold predicts 3D protein coordinates from MSAs (Jumper et al., 2021).\n\n"
        "## References\n[1] Jumper, J., Evans, R. (2021). Highly accurate protein "
        "structure prediction with AlphaFold. Nature, 596, 583-589. "
        "https://doi.org/10.1038/s41586-021-03819-2\n")
    payload = _unwrap(routes.h_citations_check({
        "name": "paper.md", "text": text, "offline": True}))
    assert payload["id"].startswith("cit-")
    assert payload["summary"]["references"] == 1
    assert payload["verification"]["references"][0]["verdict"] == "UNVERIFIED"

    listed = _unwrap(routes.h_citations_list(None))
    assert [row["id"] for row in listed["runs"]] == [payload["id"]]
    got = _unwrap(routes.h_citations_get({"id": payload["id"]}))
    assert got["extraction"]["source"]["name"] == "paper.md"
    status = _unwrap(routes.h_literature_status(None))
    assert status["citations"] == 1

    missing = routes.h_citations_get({"id": "nope"})
    assert missing[0] == 404


def test_citation_check_accepts_base64_pdf_manuscript(tmp_path, monkeypatch):
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path / "state"))
    import fitz
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "AlphaFold predicts 3D coordinates (Jumper et al., 2021).", fontsize=9)
    page.insert_text((72, 92), "References", fontsize=9)
    page.insert_text((72, 112), "[1] Jumper, J. (2021). Highly accurate protein structure prediction with AlphaFold. Nature, 596, 583-589.", fontsize=7)
    raw = document.tobytes()
    document.close()
    payload = _unwrap(routes.h_citations_check({
        "files": [{"name": "paper.pdf", "content_b64": base64.b64encode(raw).decode("ascii")}],
        "offline": True,
    }))
    assert payload["extraction"]["source"]["kind"] == "pdf"
    assert payload["summary"]["references"] == 1


def test_dataset_curate_persists_and_handles_text_upload(tmp_path, monkeypatch):
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path / "state"))
    schema = {"title": "Test", "fields": [
        {"name": "site_name", "type": "string", "required": True},
        {"name": "stand_age", "type": "number"}]}
    payload = _unwrap(routes.h_datasets_curate({
        "schema": schema, "name": "notes.txt",
        "text": "site_name: Luikuei\nstand_age: 12\n"}))
    assert payload["id"].startswith("ds-")
    assert payload["summary"]["records"] == 1
    assert payload["summary"]["verified"] == 1
    listed = _unwrap(routes.h_datasets_list(None))
    assert listed["runs"][0]["id"] == payload["id"]
    assert _unwrap(routes.h_datasets_get({"id": payload["id"]}))["schema_definition"]["title"] == "Test"


def test_literature_workspace_is_mounted_in_library(tmp_path):
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    index = (root / "gui/frontend/index.html").read_text(encoding="utf-8")
    assert 'id="pf-literature-workspace"' in index
    assert '<script src="literature-workspace.js"></script>' in index
    script = (root / "gui/frontend/literature-workspace.js").read_text(encoding="utf-8")
    for marker in ("Citation audit", "Dataset curation", "/api/v3/literature/citations/check",
                   "/api/v3/literature/datasets/curate"):
        assert marker in script
    from peerforge.cli import build_parser
    help_text = build_parser().format_help()
    assert "literature" in help_text


def test_literature_routes_refuse_bad_input(tmp_path, monkeypatch):
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path / "state"))
    assert routes.h_citations_check({})[0] == 400
    assert routes.h_datasets_curate({"schema": {"fields": []}, "text": "x"})[0] == 400
    assert routes.h_datasets_curate({"files": []})[0] == 400
    assert routes.h_citations_get({"id": ""})[0] == 400
    bad_b64 = routes.h_citations_check({"files": [{"name": "a.pdf", "content_b64": "!!!"}]})
    assert bad_b64[0] == 400
