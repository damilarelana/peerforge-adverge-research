"""The final reader: the answer first, diagnostics one click away.

These checks read the shipped renderer. They pin the contract that a run's own
console capture never substitutes for the text answer and that the answer is
rendered before the diagnostics disclosure. They live beside PART 373's wave
tests rather than inside that historical file, whose own count is a build record.
"""
from __future__ import annotations

from adverge.paths import app_root, checkout_root

ROOT = app_root()
CHECKOUT = checkout_root()


def test_the_final_reader_leads_with_the_answer_and_hides_diagnostics():
    """The reader is an answer, not the console's own log.

    A run's own diagnostics (route, task plan, artifact suggestions) stay one
    disclosure away, and an HTML deliverable never replaces a text answer that
    exists: a generator that captured the console must not become the output.
    """
    source = (CHECKOUT / "development" / "code" / "gui" / "frontend" /
              "research-workbench.js").read_text(encoding="utf-8")
    assert '"Run details and diagnostics"' in source
    assert 'var diagnostics = el("details", "pf-final-diagnostics")' in source
    assert "payload.htmlDeliverable" in source
    assert "Interactive deliverable" in source
    open_block = source.split("function openFinal", 1)[1].split("\n  }", 1)[0]
    assert "htmlDeliverable && hasText" in open_block
    assert "isHtml = false" in open_block


def test_the_library_report_reader_renders_structured_markdown():
    """A report read from Library is a document, not a monospace dump."""
    source = (CHECKOUT / "development" / "code" / "gui" / "frontend" /
              "panels.js").read_text(encoding="utf-8")
    assert "PFDocStyle.renderBlocks" in source
    assert "article.insertAdjacentHTML" in source
    assert "pf-report-article" in source
    # The `<pre>` remains only as the no-renderer fallback.
    assert 'el("pre", "pf-report-text", bodyMarkdown)' in source


def test_the_final_reader_renders_the_answer_before_diagnostics():
    source = (CHECKOUT / "development" / "code" / "gui" / "frontend" /
              "research-workbench.js").read_text(encoding="utf-8")
    body = source.split("renderDiagrams(body, payload, dialog);", 1)[1]
    assert body.index("pf-final-deliverable") < body.index("pf-final-diagnostics")
    # Diagnostics are appended only when they carry a row beyond the summary.
    assert "diagnostics.childNodes.length > 1" in body
