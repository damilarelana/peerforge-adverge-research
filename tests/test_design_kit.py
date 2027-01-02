"""Design-intent routing carries the local design kit into the run prompt."""
import hashlib
from pathlib import Path

import pytest

from adverge.design_kit import (BLOCK_MARKER, MAX_BLOCK_CHARS, apply_to_task,
                                detect_intent, rules, skill_block)

KIT = Path(__file__).resolve().parents[1] / "adverge" / "design_kit"

#: Byte pins shared with the sibling repositories: the same four files ship in
#: each product, so a one-sided edit fails here instead of drifting silently.
PINS = {
    "rules.json": "8869f4490e42f51341f7230c390264e52885189367e8c3a075ecdd7f5b58efef",
    "carousel-template.html": "b72a9b2059d8177f4af79ec49be0b0f982ee1ddc8b783c2dc1e7fce5122d95b6",
}


def test_the_kit_files_are_the_pinned_copies():
    for name, want in PINS.items():
        digest = hashlib.sha256((KIT / name).read_bytes()).hexdigest()
        assert digest == want, name


@pytest.mark.parametrize("task,intent", [
    ("An 8-slide carousel for my bakery: why our sourdough takes 36 hours.", "carousel"),
    ("Five funny slides for my hot-sauce brand. Make the first one impossible to scroll past.", "carousel"),
    ("Build a landing page for my bakery in Ibadan.", "website"),
    ("Redesign my portfolio. I am a wedding photographer in Abuja.", "website"),
    ("Audit this page and fix what looks AI-made.", "website"),
    ("Build a React carousel component with keyboard support.", "website"),
])
def test_design_tasks_are_detected(task, intent):
    assert detect_intent(task) == intent


@pytest.mark.parametrize("task", [
    "Summarise the literature on spaced repetition.",
    "Redesign my resume for a research role.",
    "Explain the difference between MAP and MLE.",
])
def test_non_design_tasks_are_untouched(task):
    assert detect_intent(task) is None
    assert apply_to_task(task) == task


def test_the_block_is_bounded_and_carries_the_rules():
    for intent in ("carousel", "website"):
        block = skill_block(intent)
        assert block.startswith(BLOCK_MARKER)
        assert len(block) <= MAX_BLOCK_CHARS
    website = skill_block("website")
    assert "4.5:1" in website and "prefers-reduced-motion" in website
    carousel = skill_block("carousel")
    assert "1080x1350" in carousel and "purple cow" in carousel


def test_application_is_idempotent():
    once = apply_to_task("Build a landing page for my bakery.")
    assert once != "Build a landing page for my bakery."
    assert apply_to_task(once) == once


def test_the_rules_file_names_the_credit():
    packed = rules()
    assert packed["source"]["author"].startswith("Koladele Olaitan")
    assert "credit" in packed["source"]["license"].lower()
