"""Detect a design task and carry the local design kit into the run prompt.

The kit is a local, credited copy of Koladele Olaitan's free Unvibe and Flyer
Carousel prompts (``design/data/design-kit`` in the research tree). The rule
pack here is bounded on purpose: a run prompt is shared with the whole swarm,
so it carries the rules and the checklist, and names the full files for an
agent that can read them.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

KIT_DIR = Path(__file__).resolve().parent
BLOCK_MARKER = "## Design skill (local kit)"
MAX_BLOCK_CHARS = 2600

#: A carousel task names the format or a social surface; a bare "carousel"
#: that also names a component is a web UI task, not a social carousel.
_CAROUSEL_FORMAT = re.compile(r"\b(carousel|flyer|slideshow)\b")
_SOCIAL = re.compile(
    r"\b(instagram|linkedin|whatsapp|social|storyboard|slides?|post|brand|"
    r"bakery|restaurant|shop|business|launch)\b")
_COMPONENT = re.compile(r"\b(component|react|vue|svelte|css|widget|library)\b")


@lru_cache(maxsize=1)
def rules() -> dict:
    return json.loads((KIT_DIR / "rules.json").read_text(encoding="utf-8"))


def detect_intent(task: str) -> Optional[str]:
    """Return ``"carousel"``, ``"website"``, or ``None`` for a non-design task."""
    text = str(task or "").lower()
    if not text.strip():
        return None
    specs = rules().get("intents", {})
    website = specs.get("website", {})
    # A portfolio, resume or paper can be "redesigned" without being a site.
    document = re.search(r"\b(resume|cv|curriculum vitae|paper|thesis|essay)\b", text)
    web_word = re.search(r"\b(website|site|page|web)\b", text)
    if any(signal in text for signal in website.get("signals", ())):
        if document and not web_word:
            return None
        return "website"
    if _CAROUSEL_FORMAT.search(text):
        if _SOCIAL.search(text) and not _COMPONENT.search(text):
            return "carousel"
        return "website"
    carousel = specs.get("carousel", {})
    if (any(signal in text for signal in carousel.get("signals", ()))
            and any(word in text for word in carousel.get("context", ()))):
        return "carousel"
    return None


def _bullets(items, limit: int) -> list:
    out = [f"- {item}" for item in list(items)[:limit]]
    return out


def _render(intent: str) -> str:
    pack = rules()
    spec = pack.get(intent, {})
    label = pack.get("intents", {}).get(intent, {}).get("label", intent)
    lines = [
        BLOCK_MARKER,
        f"This task produces a {label}. Follow the local design kit before writing "
        "any copy or markup, and run the check before you call it done.",
    ]
    if intent == "carousel":
        lines.append(f"Format: {spec.get('size', '1080x1350')}. Gates:")
        lines.extend(_bullets(spec.get("gates", ()), 2))
        lines.append("Shape:")
        lines.extend(_bullets(spec.get("shape", ()), 5))
        lines.append("Rules:")
        lines.extend(_bullets(spec.get("rules", ()), 10))
        lines.append("Check before showing:")
        lines.extend(_bullets(spec.get("check", ()), 3))
        source = "Flyer Carousel"
    else:
        lines.append("Before you design: " + " ".join(spec.get("before", ())))
        lines.append("House rules:")
        lines.extend(_bullets(spec.get("rules", ()), 11))
        lines.append("Remove these tells: " + "; ".join(spec.get("tells", ())[:3]) + ".")
        lines.append("Finish checklist:")
        lines.extend(_bullets(spec.get("finish", ()), 10))
        source = "Unvibe"
    lines.append(
        f"Full kit: {source}, archived under design/data/design-kit. Credit: "
        "Koladele Olaitan (@publikphigor), free to use with the credit kept.")
    text = "\n".join(lines)
    if len(text) > MAX_BLOCK_CHARS:
        text = text[:MAX_BLOCK_CHARS].rsplit("\n", 1)[0] + "\n- (checklist truncated)"
    return text


def skill_block(intent: str) -> str:
    if intent not in ("carousel", "website"):
        raise ValueError(f"unknown design intent: {intent!r}")
    return _render(intent)


def apply_to_task(task: str) -> str:
    """Append the skill block when the task is a design task; idempotent."""
    text = str(task or "")
    if BLOCK_MARKER in text:
        return text
    intent = detect_intent(text)
    if intent is None:
        return text
    return text.rstrip() + "\n\n" + skill_block(intent)
