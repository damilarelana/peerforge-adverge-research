"""ArtCraft deterministic tools: installed, allowlisted, path-confined."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from adverge import artcraft

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "docs" / "user-guide" / "user-guide.pdf"


def test_the_catalog_lists_the_installed_suite_and_measures_availability():
    report = artcraft.probe()
    assert report["total"] == len(artcraft.APPS) == 17
    assert len(report["applications"]) == 17
    for row in report["applications"]:
        assert row["id"] and row["label"] and row["binary"]
        assert isinstance(row["available"], bool)
    assert report["available_count"] == len(report["available"])


def test_an_unknown_application_is_refused():
    with pytest.raises(artcraft.ArtCraftError):
        artcraft.binary("not-a-craft")


@pytest.mark.skipif(not shutil.which("pdfcraft-cli"), reason="PdfCraft is not installed")
def test_pdf_info_and_text_read_a_real_document():
    info = artcraft.pdf_info(PDF, read_roots=[ROOT])
    assert info["ok"] is True, info
    assert info["data"]["pages"] >= 1
    assert info["data"]["encrypted"] is False

    text = artcraft.pdf_text(PDF, read_roots=[ROOT])
    assert text["ok"] is True
    assert "PeerForge" in text["stdout"] or "User guide" in text["stdout"]


@pytest.mark.skipif(not shutil.which("pdfcraft-cli"), reason="PdfCraft is not installed")
def test_a_path_outside_the_read_roots_is_refused(tmp_path):
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(PDF.read_bytes()[:100])
    result = artcraft.pdf_info(outside, read_roots=[ROOT])
    assert result["ok"] is False
    assert "outside" in result["error"]


@pytest.mark.skipif(not shutil.which("pdfcraft-cli"), reason="PdfCraft is not installed")
def test_pdf_check_and_combine_use_the_mcp_grade_commands(tmp_path):
    check = artcraft.pdf_check([PDF], read_roots=[ROOT])
    assert check["ok"] is True, check

    first = tmp_path / "a.pdf"
    second = tmp_path / "b.pdf"
    first.write_bytes(PDF.read_bytes())
    second.write_bytes(PDF.read_bytes())
    out = tmp_path / "combined.pdf"
    combined = artcraft.pdf_combine([first, second], out,
                                    read_roots=[tmp_path], write_roots=[tmp_path])
    assert combined["ok"] is True, combined
    assert out.is_file() and out.stat().st_size > 1000


@pytest.mark.skipif(not shutil.which("pdfcraft-cli"), reason="PdfCraft is not installed")
def test_the_mcp_bridge_lists_tools_and_opens_a_document():
    tools = artcraft.mcp_tools("pdfcraft", read_roots=[ROOT])
    assert tools["ok"] is True, tools
    names = {row["name"] for row in tools["tools"]}
    assert "doc_open" in names and "doc_info" in names

    opened = artcraft.mcp_call("pdfcraft", "doc_open",
                               {"path": "docs/user-guide/user-guide.pdf"},
                               read_roots=[ROOT])
    assert opened["ok"] is True, opened
    data = opened["result"]["structuredContent"]
    assert data["pages"] >= 1 and data["encrypted"] is False


def test_the_mcp_command_never_starts_a_process():
    if not shutil.which("pdfcraft-cli"):
        pytest.skip("PdfCraft is not installed")
    argv = artcraft.mcp_command("pdfcraft")
    assert argv[0].endswith("pdfcraft-cli")
    assert "mcp" in argv
