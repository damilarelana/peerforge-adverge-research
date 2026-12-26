"""Paper export, rich-block preservation and final-output modal readiness.

These tests read the shipped report builder, LaTeX renderer and route handlers:
the rich blocks accepted by synthesis must survive into `report.json` and the
final-output reader; the LaTeX export must use only recorded report fields;
and the sandboxed HTML frame must forward Escape to its parent modal.
"""
from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()
CHECKOUT = checkout_root()
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(CHECKOUT / "development" / "code" / "gui" / "backend") not in sys.path:
    sys.path.insert(0, str(CHECKOUT / "development" / "code" / "gui" / "backend"))

from adverge.paper import latex
from adverge.retrieval import report as report_mod


def _state():
    return {
        "task_id": "t1",
        "question": "Does semaglutide reduce MACE in adults with diabetes?",
        "phase": "completed",
        "output_format": "prose",
        "refutation": "done_no_contrary",
        "records": [
            {
                "id": "europe_pmc:1",
                "title": "Trial: 26% reduction in MACE & safety",
                "url": "https://example.org/a_b?x=1&y=2#frag",
                "retrieved_by": "europe_pmc",
                "authors": ["Ada Lovelace", "Grace Hopper"],
                "evidence_level": 2,
                "verdict": "ok",
                "text": ("Semaglutide reduced major adverse cardiovascular events by "
                         "26% in adults with diabetes. The trial enrolled 1000 adults "
                         "over two years."),
            },
            {
                "id": "openalex:2",
                "title": "Observational cohort on adiposity",
                "url": "https://example.org/cohort",
                "retrieved_by": "openalex",
                "authors": ["Caroline Herschel"],
                "evidence_level": 3,
                "verdict": "ok",
                "text": ("A separate cohort associated semaglutide use with weight "
                         "loss over twelve months."),
            },
        ],
        "ranked_ids": ["europe_pmc:1", "openalex:2"],
        "synthesis": {
            "status": "ok",
            "provider_id": "local",
            "model": "test-model",
            "claims": 2,
            "sections": [{
                "heading": "Answer",
                "paragraphs": [{
                    "text": "Semaglutide reduced MACE by 26% [c0001].",
                    "citations": ["c0001"],
                }],
                "blocks": [
                    {"type": "chart", "citations": ["c0001"],
                     "spec": {"type": "bar", "title": "Effect",
                              "labels": ["MACE"],
                              "series": [{"name": "reduction", "values": [26]}]}},
                    {"type": "mermaid", "citations": ["c0001"],
                     "text": "flowchart LR\nA --> B"},
                    {"type": "stats", "citations": ["c0001"],
                     "items": [{"label": "Reduction", "value": "26%"}]},
                    {"type": "timeline", "citations": ["c0001"],
                     "items": [{"when": "Year 1", "title": "Enrolment"}]},
                    # A stale/foreign block whose citation does not resolve must
                    # not leak an ungrounded figure into the report.
                    {"type": "chart", "citations": ["c9999"],
                     "spec": {"type": "bar"}},
                ],
            }],
            "uncertainties": ["Long-term safety was not established by these claims."],
            "validation": {"dropped": 0},
            "entailment": {},
            "usage": {},
            "cost": {},
            "duration_ms": 5,
            "generated_at": 1,
        },
    }


def _built(state=None):
    return report_mod.build_report(copy.deepcopy(state or _state()), "prose")


def test_rich_blocks_from_synthesis_survive_into_the_report():
    built = _built()
    section = built["synthesis"]["sections"][0]
    kinds = [block["type"] for block in section["blocks"]]
    assert kinds == ["chart", "mermaid", "stats", "timeline"]
    assert all(block["source_numbers"] == [1] for block in section["blocks"])
    assert built["synthesis"]["blocks"] == 4
    assert built["counts"]["synthesis_blocks"] == 4
    assert built["synthesis"]["paragraphs"] == 1
    markdown = built["markdown"]
    assert "```chart" in markdown
    assert "```mermaid" in markdown
    assert "```stats" in markdown
    assert "```timeline" in markdown
    # Every block carries the numbered claim citation the reader can resolve.
    assert markdown.count("[1]") >= 4


def test_a_section_with_only_blocks_is_not_dropped():
    state = _state()
    state["synthesis"]["sections"][0]["paragraphs"] = []
    built = _built(state)
    sections = built["synthesis"]["sections"]
    assert len(sections) == 1
    assert sections[0]["paragraphs"] == []
    assert [row["type"] for row in sections[0]["blocks"]] == [
        "chart", "mermaid", "stats", "timeline"]


def test_latex_export_uses_only_recorded_report_fields():
    built = _built()
    tex = latex.render_latex(built)
    assert tex.startswith("\\documentclass[11pt]{article}")
    assert "\\begin{document}" in tex and "\\end{document}" in tex
    assert "\\title{Does semaglutide reduce MACE in adults with diabetes?}" in tex
    assert "\\author{}" in tex
    assert "\\cite{src1}" in tex
    assert "[c0001]" not in tex
    assert "\\bibitem{src1}" in tex
    assert "Ada Lovelace" in tex and "Grace Hopper" in tex
    assert "https://example.org/a\\_b?x=1\\&y=2\\#frag" in tex
    assert "\\begin{verbatim}" in tex
    assert "flowchart LR" in tex
    for token in ("c9999", "TODO", "FIXME", "lorem ipsum"):
        assert token not in tex


def test_latex_export_of_an_extractive_report_uses_findings_not_filler():
    state = _state()
    state["synthesis"] = {"status": "fallback", "reason": "no_provider_key"}
    built = _built(state)
    tex = latex.render_latex(built)
    assert "\\section{Answer}" in tex
    assert "no\\_provider\\_key" in tex
    assert "Semaglutide reduced major adverse cardiovascular events by 26\\%" in tex
    assert "\\cite{src1}" in tex
    assert "\\bibitem{src1}" in tex


def test_generated_latex_compiles_when_pdflatex_is_installed(tmp_path):
    pdflatex = shutil.which("pdflatex")
    if not pdflatex:
        import pytest

        pytest.skip("pdflatex is not installed on this host")
    built = _built()
    source = tmp_path / "paper.tex"
    source.write_text(latex.render_latex(built), encoding="utf-8")
    proc = subprocess.run(
        [pdflatex, "-interaction=nonstopmode", "-halt-on-error",
         "-output-directory", str(tmp_path), str(source)],
        capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stdout[-1200:] + proc.stderr[-400:]
    assert (tmp_path / "paper.pdf").stat().st_size > 1000


def test_latex_export_is_ascii_and_compiles_with_cjk_and_unicode(tmp_path):
    built = _built()
    built["question"] = "为什么阻尼行波会衰减？"
    built["synthesis"]["sections"][0]["paragraphs"][0]["text"] = (
        "Semaglutide reduced MACE by 26% [c0001] — 二级参考文献（0）.")
    built["synthesis"]["sections"][0]["blocks"][1]["text"] = (
        "flowchart LR\nA[\"中文节点\"] --> B")
    built["sources"][0]["title"] = "NSTL国家科技图书文献中心 — café"
    tex = latex.render_latex(built)
    assert tex.isascii(), [ch for ch in tex if ord(ch) > 127][:20]
    assert "[U+4E3A]" in tex and "[U+FF08]" not in tex
    assert "\\v{c}" in tex or "caf" in tex
    pdflatex = shutil.which("pdflatex")
    if not pdflatex:
        import pytest

        pytest.skip("pdflatex is not installed on this host")
    source = tmp_path / "paper.tex"
    source.write_text(tex, encoding="utf-8")
    proc = subprocess.run(
        [pdflatex, "-interaction=nonstopmode", "-halt-on-error",
         "-output-directory", str(tmp_path), str(source)],
        capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stdout[-1600:] + proc.stderr[-400:]
    assert (tmp_path / "paper.pdf").stat().st_size > 1000


def test_latex_escape_handles_every_control_character():
    assert latex.escape_latex("a & b % c $ d # e _ f {g} ~h ^i \\j") == (
        "a \\& b \\% c \\$ d \\# e \\_ f \\{g\\} \\textasciitilde{}h "
        "\\textasciicircum{}i \\textbackslash{}j")


def test_tex_export_save_and_download_routes(tmp_path, monkeypatch):
    import research_routes
    import research_ux_routes as ux

    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)
    monkeypatch.setattr(ux, "_tasks_dir", lambda: tmp_path)
    task = tmp_path / "t"
    task.mkdir()
    (task / "research_session.json").write_text(json.dumps(_state()),
                                               encoding="utf-8")

    code, body = ux.h_research_export({"task_id": "t", "format": "tex"})
    assert code == 200, body
    exported = task / "report.tex"
    assert exported.is_file()
    assert exported.read_text(encoding="utf-8").startswith("\\documentclass")

    code, body = ux.h_research_final_output_tex({"task_id": "t"})
    assert code == 200, body
    assert body["payload"]["tex"] == exported.read_text(encoding="utf-8")
    code, body = ux.h_research_final_output_tex({"task_id": "missing"})
    assert code == 404

    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    monkeypatch.setattr(ux, "_downloads_dir", lambda: downloads)
    code, body = ux.h_research_final_save({"task_id": "t", "format": "tex"})
    assert code == 200, body
    target = downloads / "peerforge-t.tex"
    assert target.is_file()
    assert target.read_text(encoding="utf-8") == exported.read_text(encoding="utf-8")


def test_paper_grounding_gate_is_computed_and_persisted(tmp_path):
    built = report_mod.write_report(tmp_path, _state(), "prose")
    gate = built["paper_grounding"]
    assert gate["ran"] is True
    assert gate["artifact_type"] == "scientific_paper"
    assert set(gate["measures"]) == {"M1", "M2", "M3", "M4", "M5", "M6"}
    assert gate["measures"]["M3"] == 1.0
    # The fixture's sources have no acquired methods section: the gate reports
    # that honestly instead of fabricating a pass.
    assert gate["measures"]["M5"] == 0.0
    assert gate["status"] == "failed"
    assert any("M5" in reason for reason in gate["reasons"])
    assert "## Paper grounding" in built["markdown"]
    saved = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert saved["paper_grounding"]["ran"] is True
    verification = json.loads(
        (tmp_path / "verification_result.json").read_text(encoding="utf-8"))
    assert verification["paper_grounding"]["status"] == "failed"


def test_paper_grounding_gate_passes_with_methods_and_refutation(tmp_path):
    state = _state()
    state["records"][0]["sections"] = {
        "methods": "Randomised trial methods with adjudicated events."}
    built = report_mod.write_report(tmp_path, state, "prose")
    gate = built["paper_grounding"]
    assert all(value == 1.0 for value in gate["measures"].values())
    assert gate["status"] == "passed"
    assert gate["paper_ready"] is True


def test_final_output_payload_and_modal_surface_the_grounding_gate(tmp_path, monkeypatch):
    import research_routes
    import research_ux_routes as ux

    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)
    monkeypatch.setattr(ux, "_tasks_dir", lambda: tmp_path)
    task = tmp_path / "t"
    task.mkdir()
    (task / "research_session.json").write_text(json.dumps(_state()),
                                               encoding="utf-8")
    built = report_mod.write_report(task, _state(), "prose")
    # An older report without the persisted record is backfilled on read.
    old = dict(built)
    old.pop("paper_grounding", None)
    (task / "report.json").write_text(json.dumps(old), encoding="utf-8")
    code, body = ux.h_research_final_output({"task_id": "t"})
    assert code == 200, body
    gate = body["payload"]["paper_grounding"]
    assert gate["ran"] is True
    assert gate["artifact_type"] == "scientific_paper"
    code, body = ux.h_research_final_output_tex({"task_id": "t"})
    assert code == 200
    assert body["payload"]["paper_grounding"]["ran"] is True
    # Old reports without a persisted gate still render the gate section and
    # title fact in the manuscript (not only in the JSON response).
    tex = body["payload"]["tex"]
    assert "\\section*{Grounding gate}" in tex
    assert "Status: failed." in tex
    assert "paper grounding gate: failed" in tex
    code, body = ux.h_research_export({"task_id": "t", "format": "tex"})
    assert code == 200, body
    exported = (task / "report.tex").read_text(encoding="utf-8")
    assert "\\section*{Grounding gate}" in exported
    assert body["payload"]["paper_grounding"]["ran"] is True
    workbench = (ROOT / "gui/frontend/research-workbench.js").read_text(encoding="utf-8")
    for token in ("renderPaperGrounding", "payload.paper_grounding",
                  't("research.workbench.paper_grounding", "Paper grounding")'):
        assert token in workbench, token


def test_final_output_csp_has_no_network_egress():
    from gui.backend import main as main_mod

    csp = main_mod.FINAL_OUTPUT_CSP
    assert "connect-src 'none'" in csp
    assert "https:" not in csp
    assert "default-src 'none'" in csp
    source = (ROOT / "gui/backend/main.py").read_text(encoding="utf-8")
    assert 'self.send_header("Content-Security-Policy", FINAL_OUTPUT_CSP)' in source


def test_compiler_reports_unavailable_without_pdflatex(tmp_path, monkeypatch):
    from adverge.paper import compiler

    monkeypatch.setattr(compiler.shutil, "which", lambda name: None)
    assert compiler.status()["reason"] == "pdflatex_not_installed"
    result = compiler.compile_tex("\\documentclass{article}", tmp_path / "paper.pdf")
    assert result["status"] == "unavailable"
    assert result["reason"] == "pdflatex_not_installed"
    assert not (tmp_path / "paper.pdf").exists()


def test_compiler_compiles_rendered_latex_when_pdflatex_exists(tmp_path):
    from adverge.paper import compiler

    if not compiler.status()["available"]:
        import pytest

        pytest.skip("pdflatex is not installed on this host")
    result = compiler.compile_tex(
        latex.render_latex(_built()), tmp_path / "paper.pdf")
    assert result["status"] == "built", result
    assert (tmp_path / "paper.pdf").stat().st_size > 1000


def test_export_route_compiles_tex_pdf_and_reports_unavailable(tmp_path, monkeypatch):
    import research_routes
    import research_ux_routes as ux
    from adverge.paper import compiler

    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)
    monkeypatch.setattr(ux, "_tasks_dir", lambda: tmp_path)
    task = tmp_path / "t"
    task.mkdir()
    (task / "research_session.json").write_text(json.dumps(_state()),
                                               encoding="utf-8")

    def fake_compile(tex, path, **_kwargs):
        Path(path).write_bytes(b"%PDF-1.4 fake")
        return {"status": "built", "path": str(path), "bytes": 13,
                "compiler": "fake"}

    monkeypatch.setattr(compiler, "compile_tex", fake_compile)
    code, body = ux.h_research_export({"task_id": "t", "format": "tex_pdf"})
    assert code == 200, body
    assert (task / "report-paper.pdf").read_bytes() == b"%PDF-1.4 fake"
    assert body["payload"]["paper_grounding"]["ran"] is True

    monkeypatch.setattr(compiler, "compile_tex", lambda *a, **k: {
        "status": "unavailable", "reason": "pdflatex_not_installed",
        "compiler": "", "path": "", "bytes": 0})
    code, body = ux.h_research_export({"task_id": "t", "format": "tex_pdf"})
    assert code == 503
    assert body["error"] == "paper_compiler_unavailable"
    assert body["detail"] == "pdflatex_not_installed"


def test_cli_export_backfills_grounding_gate(tmp_path, monkeypatch):
    from adverge.retrieval import cli as cli_mod

    task = tmp_path / "t"
    task.mkdir()
    state = _state()
    (task / "research_session.json").write_text(json.dumps(state),
                                               encoding="utf-8")
    built = _built()
    built.pop("paper_grounding", None)
    (task / "report.json").write_text(json.dumps(built), encoding="utf-8")
    monkeypatch.setattr(cli_mod, "_task_dir_or_none", lambda task_id: task)
    rc = cli_mod.main(["export", "t", "--format", "tex"])
    assert rc == 0
    exported = (task / "report.tex").read_text(encoding="utf-8")
    assert "\\section*{Grounding gate}" in exported
    assert "paper grounding gate: failed" in exported


def test_cli_export_accepts_tex_and_tex_pdf():
    from adverge.retrieval import cli as cli_mod

    parser = cli_mod.build_parser()
    assert parser.parse_args(["export", "t1", "--format", "tex"]).export_format == "tex"
    assert parser.parse_args(
        ["export", "t1", "--format", "tex_pdf"]).export_format == "tex_pdf"


def test_html_frame_forwards_escape_to_the_parent_modal(tmp_path, monkeypatch):
    import research_routes
    import research_ux_routes as ux

    monkeypatch.setattr(research_routes, "_tasks_dir", lambda: tmp_path)
    monkeypatch.setattr(ux, "_tasks_dir", lambda: tmp_path)
    task = tmp_path / "t"
    task.mkdir()
    (task / "final_output.html").write_text(
        "<!doctype html><html><body><canvas></canvas></body></html>",
        encoding="utf-8")
    status, served = ux.final_output_html_response("t")
    assert status == 200
    assert "pf-final-height" in served
    assert "pf-final-key" in served
    assert "addEventListener('keydown'" in served


def test_modal_source_wires_tex_download_localized_labels_and_escape_bridge():
    workbench = (ROOT / "gui/frontend/research-workbench.js").read_text(encoding="utf-8")
    for token in (
        "/final-output-tex",
        "pf-final-key",
        "```mermaid",
        "```chart",
        "pf-final-block-cites",
        "renderPaperGrounding",
        't("research.workbench.paper_grounding", "Paper grounding")',
        't("research.workbench.download_tex", "Download .tex")',
        't("research.workbench.print_pdf", "Print / PDF")',
        't("research.workbench.styles", "Styles")',
        't("research.workbench.diagnostics", "Run details and diagnostics")',
    ):
        assert token in workbench, token
    # The print/PDF block builder must keep paragraphs beside blocks too.
    assert "} else {\n        (section.paragraphs || []).forEach" not in workbench
    assert "(section.blocks || []).forEach(function (row) { blocks.push(row); });" in workbench
