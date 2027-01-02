"""Structured final-output content: media inside the answer, not only beside it.

The operator's list: the modal must carry different content types (image, text,
video, animation, markdown), print and save the document, and open a coupled
viewer for any image/video/animation — with a per-item save that does not save
the whole document. The planner/artifact path already owned the gallery; these
tests pin the reading-flow half.
"""
from pathlib import Path


def _repo_root(fallback_depth: int):
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


FRONTEND = _repo_root(1) / "development" / "code" / "gui" / "frontend"
WORKBENCH = (FRONTEND / "research-workbench.js").read_text(encoding="utf-8")
CSS = (FRONTEND / "density.css").read_text(encoding="utf-8")


def test_a_section_may_carry_blocks_beside_paragraphs():
    assert "section.blocks" in WORKBENCH
    assert "renderFinalBlock(block, row, by)" in WORKBENCH
    # A section can carry paragraphs and validated blocks together; neither
    # path may suppress the other. The paragraph path stays the default for an
    # older report and still understands legacy fenced rich blocks.
    assert "if ((section.blocks || []).length) { return; }" not in WORKBENCH
    assert "renderFinalParagraphWithFences(block, para, by)" in WORKBENCH


def test_media_can_sit_between_sentences_of_a_paragraph():
    assert "FINAL_TOKEN" in WORKBENCH
    assert "inlineFinalMedia" in WORKBENCH
    # The inline wrapper opens the coupled viewer rather than a new page.
    assert "openMediaViewer([item], 0, button)" in WORKBENCH


def test_the_viewer_prefers_an_inline_items_own_url():
    assert 'String(row.src || "").trim()' in WORKBENCH


def test_an_inline_item_saves_without_saving_the_document():
    assert "row.src && !row.id" in WORKBENCH
    assert "saveMediaRow(row, target)" in WORKBENCH
    assert "savedMessage(saved)" in WORKBENCH
    # A host that refuses the read says so instead of claiming a save.
    assert "will not let the page read the file" in WORKBENCH


def test_the_new_content_types_are_styled_and_printable():
    for token in (".pf-final-inline-media", ".pf-final-inline-wrap",
                  ".pf-final-table", ".pf-final-code", ".pf-final-callout",
                  ".pf-final-code[data-lang-label]"):
        assert token in CSS, token


def test_a_formal_code_block_carries_its_language():
    assert 'data-lang-label' in WORKBENCH
    assert "languageLabel(block.lang)" in WORKBENCH
    assert "pf-final-gloss" in WORKBENCH
    assert "pf-final-source" in WORKBENCH
    assert "data-reading-style" in WORKBENCH
    assert "pf-reading-style" in WORKBENCH


def test_formal_artifacts_are_shown_beside_the_answer():
    assert "renderFormalArtifacts(body, payload.formal)" in WORKBENCH
    assert "Formal source is rendered as recorded" in WORKBENCH
    for token in (".pf-final-formal", ".pf-final-formal-path", ".pf-final-note"):
        assert token in CSS, token


def test_cards_and_math_are_real_blocks():
    assert "doc-card" in (FRONTEND / "pf-doc-style.js").read_text(encoding="utf-8")
    assert "doc-math" in (FRONTEND / "pf-doc-style.js").read_text(encoding="utf-8")
    assert "pf-final-card" in WORKBENCH
    assert "pf-final-math" in WORKBENCH
    assert "temml.min.js" in (FRONTEND / "index.html").read_text(encoding="utf-8")
