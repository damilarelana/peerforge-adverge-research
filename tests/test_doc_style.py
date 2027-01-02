"""The document style engine: twelve combinations, safe output, a real .pptx.

The engine is one classic script copied into each product. This test loads the
copy this repository ships through ``tests/doc_style_harness.mjs`` (Node), so the
assertions run against the shipped bytes rather than a second implementation.
The browser's print pipeline is exercised separately by
``scripts/qa_doc_styles.py``; this test proves the document it receives.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest


def _repo_root(fallback_depth: int = 1) -> Path:
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "pytest.ini").is_file() and (_candidate / "tests").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root()
CANDIDATES = (
    "gui/shared/pf-doc-style.js",
    "gui/frontend/pf-doc-style.js",
    "gui/assets/pf-doc-style.js",
    "client/src/lib/pf-doc-style.js",
)
MODULE = next((ROOT / row for row in CANDIDATES if (ROOT / row).is_file()), None)
STYLE = MODULE.with_suffix(".css") if MODULE else None
HARNESS = ROOT / "tests" / "doc_style_harness.mjs"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(
    not NODE or MODULE is None or not HARNESS.is_file(),
    reason="Node or the shipped pf-doc-style.js is unavailable",
)


@pytest.fixture(scope="session")
def report(tmp_path_factory):
    out = tmp_path_factory.mktemp("doc-style")
    proc = subprocess.run(
        [NODE, str(HARNESS), str(MODULE), str(out)],
        capture_output=True, text=True, timeout=120, check=False,
    )
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout)
    data["_out"] = out
    return data


def test_all_twelve_combinations_render(report):
    assert report["styles"] == ["generic", "claude", "glm", "kimi"]  # design presets; allowlisted
    assert report["formats"] == ["pdf", "poster", "slide"]
    assert len(report["combos"]) == 12
    for combo in report["combos"]:
        label = combo["style"] + "/" + combo["format"]
        assert combo["hasDoctype"], label
        assert combo["hasPageRule"], label
        assert combo["hasStyleMeta"], label
        assert combo["hasGroundingMeta"], label
        assert combo["htmlLength"] > 4000, label
        assert not combo["hasRawScript"], label
        assert not combo["hasJavascriptUrl"], label
        assert not combo["hasOnload"], label


def test_each_format_has_its_own_page_geometry(report):
    expected = {
        "pdf": ("210mm 297mm", 1),
        "poster": ("420mm 594mm", 1),
        "slide": ("338.67mm 190.5mm", 2),
    }
    out = report["_out"]
    for combo in report["combos"]:
        size, minimum = expected[combo["format"]]
        html = (out / (combo["style"] + "-" + combo["format"] + ".html")).read_text(encoding="utf-8")
        assert "@page{size:" + size in html, combo["style"] + "/" + combo["format"]
        assert combo["pageCount"] >= minimum, combo["style"] + "/" + combo["format"]
    poster = next(row for row in report["combos"] if row["format"] == "poster")
    assert poster["hasPosterFit"] is True, "long poster content must carry a measured fit"
    assert 0 < poster["fit"] < 1, poster["fit"]
    assert any("fitted to one A2 sheet" in message for message in poster["warnings"]), \
        "long poster content must say it was fitted rather than spilling"
    short = report["shortPoster"]
    assert short["fit"] == 1 and short["hasPosterFit"] is False and short["warnings"] == []


def test_the_poster_fit_has_a_legible_floor(report):
    huge = report["hugePoster"]
    assert huge["fit"] == 0.55, huge["fit"]
    assert huge["hasPosterFit"] is True
    assert any("very dense" in message for message in huge["warnings"])


def test_text_pairs_clear_the_wcag_floor(report):
    for style, pairs in report["contrast"].items():
        for name, ratio in pairs.items():
            assert ratio >= 4.5, (style, name, ratio)


def test_a_lean_block_is_named_in_the_rendered_document(report):
    for combo in report["combos"]:
        html = (report["_out"] / (combo["style"] + "-" + combo["format"] + ".html")).read_text(
            encoding="utf-8")
        assert 'data-lang="lean"' in html, combo["style"]
        assert 'data-lang-label="Lean 4"' in html, combo["style"]
        assert 'class="doc-gloss"' in html, combo["style"]
        assert 'class="doc-source"' in html, combo["style"]


def test_a_card_and_a_latex_block_are_real_document_blocks(report):
    for combo in report["combos"]:
        html = (report["_out"] / (combo["style"] + "-" + combo["format"] + ".html")).read_text(
            encoding="utf-8")
        assert 'class="doc-card"' in html, combo["style"]
        assert 'data-lang-label="LaTeX"' in html, combo["style"]
        assert "\\frac{1}{2}" in html, combo["style"]


def test_escaping_and_url_safety(report):
    assert report["safeUrl"]["javascript"] == ""
    assert report["safeUrl"]["dataHtml"] == ""
    assert report["safeUrl"]["https"].startswith("https://")
    assert report["safeUrl"]["relative"] == "/media/a.png"
    for combo in report["combos"]:
        html = (report["_out"] / (combo["style"] + "-" + combo["format"] + ".html")).read_text(
            encoding="utf-8")
        assert "&lt;script&gt;" in html, combo["style"] + "/" + combo["format"]
        assert "<script>" not in html, combo["style"] + "/" + combo["format"]
        assert "javascript:" not in html, combo["style"] + "/" + combo["format"]
        assert "onload=" not in html, combo["style"] + "/" + combo["format"]


def test_long_sections_continue_on_a_new_slide(report):
    assert report["slides"]["count"] >= 4
    assert report["slides"]["continued"] is True
    assert any("(continued)" in title for title in report["slides"]["titles"])


def test_empty_content_still_renders_a_cover(report):
    assert report["empty"]["hasDoctype"] is True
    assert report["empty"]["pageCount"] == 1
    assert report["empty"]["warnings"]


def test_token_export_names_the_grounding(report):
    assert report["tokens"] == {"id": "claude", "grounding": "observed", "formatCount": 3}  # design preset; allowlisted


def test_the_pptx_is_a_well_formed_ooxml_package(report):
    path = Path(report["pptx"]["path"])
    assert path.is_file()
    assert report["pptx"]["magic"] == "PK"
    assert report["pptx"]["bytes"] > 1000
    assert report["pptx"]["warnings"]
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        names = set(archive.namelist())
        for required in (
            "[Content_Types].xml",
            "_rels/.rels",
            "ppt/presentation.xml",
            "ppt/slideMasters/slideMaster1.xml",
            "ppt/slideLayouts/slideLayout1.xml",
            "ppt/theme/theme1.xml",
        ):
            assert required in names, required
        slides = sorted(name for name in names if name.startswith("ppt/slides/slide"))
        assert len(slides) == report["slides"]["count"]
        for name in names:
            if name.endswith(".xml") or name.endswith(".rels"):
                ET.fromstring(archive.read(name))
        first = archive.read("ppt/slides/slide1.xml").decode("utf-8")
        assert "FINAL OUTPUT" in first
        assert "Building Local" in first


def test_the_pptx_embeds_a_data_url_image(report):
    assert report["pptxEmbedded"]["embedded"] == 1
    assert report["pptxEmbedded"]["warnings"] == []
    path = Path(report["pptxEmbedded"]["path"])
    assert path.is_file()
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        assert "ppt/media/image1.png" in names
        assert "ppt/slides/slide2.xml" in names
        content_types = archive.read("[Content_Types].xml").decode("utf-8")
        assert 'Extension="png"' in content_types and 'ContentType="image/png"' in content_types
        rels = archive.read("ppt/slides/_rels/slide2.xml.rels").decode("utf-8")
        assert "/relationships/image" in rels
        assert "../media/image1.png" in rels
        slide = archive.read("ppt/slides/slide2.xml").decode("utf-8")
        assert "<p:pic>" in slide and 'r:embed="rId2"' in slide
        for name in names:
            if name.endswith(".xml") or name.endswith(".rels"):
                ET.fromstring(archive.read(name))


def test_the_pptx_embeds_bytes_supplied_for_a_remote_source(report):
    """The pane fetches the image, then hands the bytes to the writer."""
    assert report["pptxSupplied"]["embedded"] == 1
    assert report["pptxSupplied"]["warnings"] == []
    with zipfile.ZipFile(Path(report["pptxSupplied"]["path"])) as archive:
        assert "ppt/media/image1.png" in archive.namelist()
        slide = archive.read("ppt/slides/slide2.xml").decode("utf-8")
        assert "<p:pic>" in slide and 'r:embed="rId2"' in slide


def test_the_pptx_opens_in_python_pptx_when_it_is_installed(report):
    pptx = pytest.importorskip("pptx")
    presentation = pptx.Presentation(report["pptx"]["path"])
    assert len(presentation.slides) == report["slides"]["count"]

    from pptx.enum.shapes import MSO_SHAPE_TYPE

    embedded = pptx.Presentation(report["pptxEmbedded"]["path"])
    pictures = [shape for slide in embedded.slides for shape in slide.shapes
                if shape.shape_type == MSO_SHAPE_TYPE.PICTURE]
    assert pictures, "the embedded deck has no picture shape"


def test_the_shell_loads_the_engine_and_its_css(report):
    assert MODULE is not None and MODULE.is_file()
    assert STYLE is not None and STYLE.is_file()
    assert ".pf-doc-pane" in STYLE.read_text(encoding="utf-8")
    shells = [
        ROOT / "index.html",
        ROOT / "gui/assets/control.html",
        ROOT / "gui/assets/home.html",
        ROOT / "docs/gui/landing.html",
        ROOT / "docs/gui/progressive-disclosure.html",
        ROOT / "gui/frontend/index.html",
        ROOT / "client/src/components/AcRunsPanel.tsx",
    ]
    loaded = [path for path in shells if path.is_file() and "pf-doc-style" in path.read_text(
        encoding="utf-8", errors="ignore")]
    assert loaded, "no shipped shell loads pf-doc-style"


def test_the_canvas_or_research_modal_uses_the_engine(report):
    canvas = ROOT / "gui/shared/pf-final-canvas.js"
    if not canvas.is_file():
        canvas = ROOT / "gui/frontend/pf-final-canvas.js"
    if not canvas.is_file():
        canvas = ROOT / "gui/assets/pf-final-canvas.js"
    if not canvas.is_file():
        canvas = ROOT / "client/src/lib/pf-final-canvas.js"
    if canvas.is_file():
        text = canvas.read_text(encoding="utf-8")
        for token in ("PFDocStyle", "buildDocMenu", "createPane", "saveHtml", "savePptx"):
            assert token in text, token
        return
    research = ROOT / "gui/frontend/research-workbench.js"
    assert research.is_file()
    text = research.read_text(encoding="utf-8")
    for token in ("PFDocStyle.createPane", "researchBlocks", '"Styles"'):
        assert token in text, token


def test_style_and_format_tabs_support_keyboard_navigation():
    assert MODULE is not None
    text = MODULE.read_text(encoding="utf-8")
    assert 'styleTabs.addEventListener("keydown"' in text
    assert 'formatTabs.addEventListener("keydown"' in text
    for key in ("ArrowRight", "ArrowLeft", "ArrowUp", "ArrowDown", "Home", "End"):
        assert key in text, key
    assert 'styleButtons[id].setAttribute("aria-pressed"' not in text
    assert 'formatButtons[id].setAttribute("aria-pressed"' not in text
