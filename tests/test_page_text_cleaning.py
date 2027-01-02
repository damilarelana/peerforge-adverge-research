"""The fetched-page cleaner: framework markers leave, prose stays.

A reader that renders a JS-heavy publisher page returns the page framework's
own metadata alongside the article. Those lines reached the evidence pane of a
real run, so this suite pins both directions of the rule: the observed markers
are removed, and an article sentence that merely resembles one is kept.
"""
from __future__ import annotations

from adverge.retrieval.adapters import clean_page_text

# Reproduced from a stored source excerpt of a Cambridge Core article.
READER_OUTPUT = """\
Electromagnetic Wave Propagation in Isotropic Media (Chapter 1)

Hostname: page-component-7b7567c8-c-98xm
Total loading time: 0
Render date: 2026-12-13T09:44:09.207Z
Has data issue: false
hasContentIssue false
HasCopyrightInformation false

A measure of the absorption of elastic waves is the specific absorption
coefficient 1/Q. In dispersive media, whether the dispersion is due to
geometry or attenuation, measurements made outside the body are subject to
a distribution of values.

Loading time: 12
PDF size: 402kb
"""


def test_the_observed_markers_are_removed() -> None:
    cleaned = clean_page_text(READER_OUTPUT)
    for marker in (
        "page-component-",
        "Total loading time",
        "Render date",
        "Has data issue",
        "hasContentIssue",
        "HasCopyrightInformation",
        "Loading time: 12",
        "PDF size:",
    ):
        assert marker not in cleaned, marker


def test_the_article_text_survives_intact() -> None:
    cleaned = clean_page_text(READER_OUTPUT)
    assert "Electromagnetic Wave Propagation in Isotropic Media" in cleaned
    assert "specific absorption\ncoefficient 1/Q" in cleaned
    assert "subject to\na distribution of values." in cleaned


# An extractor that flattens the page puts the whole marker run on one line.
# This is the shape found in a stored reference extract, so it is pinned.
FLATTENED = (
    " Hostname: page-component-7b7567c8c-c4qbs Total loading time: 0 "
    "Render date: 2026-12-06T21:22:31.178Z Has data issue: false "
    "hasContentIssue false\n"
    "A measure of absorption is 1/Q.\n"
)


def test_a_flattened_marker_run_is_removed() -> None:
    cleaned = clean_page_text(FLATTENED)
    assert "page-component" not in cleaned
    assert "loading time" not in cleaned
    assert "Render date" not in cleaned
    assert "Has data issue" not in cleaned
    assert cleaned == "A measure of absorption is 1/Q."


def test_prose_that_resembles_a_marker_is_kept() -> None:
    text = (
        "The hostname: resolution step maps a name to an address.\n"
        "Has been shown that a damped wave loses amplitude.\n"
        "Article views: the editor read it twice.\n"
    )
    cleaned = clean_page_text(text)
    assert "The hostname: resolution step" in cleaned
    assert "Has been shown that a damped wave" in cleaned
    assert "Article views: the editor read it twice." in cleaned


def test_blank_runs_collapse_and_edges_are_trimmed() -> None:
    cleaned = clean_page_text("\n\nAlpha.\n\n\n\nBeta.\n\n\n")
    assert cleaned == "Alpha.\n\nBeta."


def test_empty_input_is_empty_output() -> None:
    assert clean_page_text("") == ""
    assert clean_page_text(None) == ""
