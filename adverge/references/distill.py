#!/usr/bin/env python3
"""Pattern distillation over curated sources (PART 323 §323.5).

The shelf (§316.6) answers "these are my references". It does not answer "what
do these references *demonstrate*" — the structure, the evaluation protocol,
the definitions, the numbers a reader would copy into their own work. This
module answers the second question, deterministically, from text the shelf has
already extracted.

Why deterministic and not a model call:

  * **It has to be checkable.** Every pattern is a verbatim quote with a
    `ref_id` and a character offset, so a reader can open the item and find the
    sentence. A model summary of a source cannot be checked against that
    source by the person reading the report.
  * **It has to be free.** Distillation runs on every shelf change and before
    every run. A model call per source per run is a cost the user did not ask
    for.
  * **It has to be honest.** A heuristic that finds nothing says `no_patterns`.
    It never invents a pattern to look useful, and it never scores its own
    output: a "confidence" this module cannot compute would be a fabricated
    number (the same rule as §316.2.2 for the hub's zeros).

The five families, and what each is for:

  section      the document's own outline — how the source organises the work
  protocol     cues for how a result was produced (dataset, baseline, metric,
               ablation, seeds) — the part a reader copies when they design
               their own evaluation
  definition   "X is a Y that …" — the sentence a reader needs to use the term
  numeric      a number with a unit — a claim that can be checked
  figure       a caption — what the source chose to show

What this module deliberately does not do:

  * It does not read images. An `attachment_only` item contributes nothing and
    is reported as `no_text`, never as an empty success.
  * It does not judge quality, rank patterns, or merge two sources' patterns
    into one statement. Two sources that disagree stay two rows.
  * It does not feed VERIFY. A pattern is quoted context for GENERATE
    (`patterns_context` in `adverge/orchestrator.py`), marked as unverified in
    the block it produces.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Iterable, Optional

SCHEMA_VERSION = 1

MAX_PER_SOURCE = 12
MAX_TOTAL = 200
MAX_STATEMENT = 280
MIN_STATEMENT = 25
MIN_SOURCE_CHARS = 400

HEADING_MD = re.compile(r"^#{1,6}\s+(\S.{1,120})$")
HEADING_NUM = re.compile(r"^(\d+(?:\.\d+)*)[.)]?\s+([A-Z].{2,110})$")
FIGURE = re.compile(r"^(?:Figure|Fig\.|Table|Algorithm)\s+\d+\s*[.:—-]?\s*(.+)$",
                    re.IGNORECASE)
PROTOCOL_CUES = (
    "dataset", "benchmark", "corpus", "baseline", "ablation", "metric",
    "seed", "evaluated on", "trained on", "hyperparameter", "held-out",
    "train/test", "cross-validation", "statistical significance",
)
DEFINITION = re.compile(
    r"\b([A-Z][\w\-]{1,30}(?:\s+[\w\-]{1,30}){0,4})\s+(?:is|are)\s+"
    r"(?:a|an|the)\s+([^.;]{10,200})")
NUMERIC = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:%|percent\b|×|x\b|B\b|M\b|K\b|GB\b|MB\b|ms\b|s\b)")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
WHITESPACE = re.compile(r"\s+")


class DistillError(RuntimeError):
    """Raised when the shelf cannot be read at all."""


def _norm(value: str) -> str:
    return WHITESPACE.sub(" ", (value or "").strip())


def normalise(text: str) -> str:
    """Whitespace-collapsed form of a text, which is the form a quote is
    compared in. A stored statement is verbatim apart from line wrapping; the
    alternative is a quote that cannot be found because the source has a line
    break in the middle of it."""
    return WHITESPACE.sub(" ", (text or "").strip())


def _clip(text: str) -> str:
    text = _norm(text)
    if len(text) <= MAX_STATEMENT:
        return text
    return text[:MAX_STATEMENT - 1].rstrip() + "…"


def _pattern_id(ref_id: str, kind: str, statement: str) -> str:
    digest = hashlib.sha256(("%s\x00%s\x00%s" % (ref_id, kind,
                                                 statement.lower())).encode("utf-8"))
    return "pat-%s" % digest.hexdigest()[:16]


def _sentences(text: str) -> Iterable[tuple[int, str]]:
    """Yield (offset, sentence) pairs. Offsets index the original text, so a
    stored pattern can be located in the file the user can open."""
    start = 0
    for chunk in SENTENCE_END.split(text):
        found = text.find(chunk, start)
        if found == -1:
            found = start
        yield found, chunk
        start = found + len(chunk)


def extract(text: str, ref_id: str, ref_title: str,
            max_per_source: int = MAX_PER_SOURCE) -> list[dict]:
    """Extract pattern rows from one item's text. Pure: no I/O, no globals.

    The order is the document's own order, because a reader comparing two
    sources compares their outlines first.
    """
    rows: list[dict] = []
    seen: set[str] = set()

    def add(kind: str, statement: str, offset: int) -> None:
        statement = _clip(statement)
        if len(statement) < MIN_STATEMENT:
            return
        key = statement.lower()
        if key in seen:
            return
        seen.add(key)
        rows.append({
            "id": _pattern_id(ref_id, kind, statement),
            "kind": kind,
            "statement": statement,
            "ref_id": ref_id,
            "ref_title": ref_title,
            "offset": int(offset),
            "verified": False,
        })

    # Headings and captions are emitted as patterns of their own, and they are
    # blanked out of the sentence stream by overwriting them with spaces of the
    # same length. Two properties come from doing it this way rather than by
    # filtering lines: offsets stay valid against the original file, and a
    # sentence cannot start inside a heading and end in the body — which is what
    # produced a "quote" that appears nowhere in the source.
    blank = []
    offset = 0
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        markdown = HEADING_MD.match(stripped)
        numbered = HEADING_NUM.match(stripped)
        figure = FIGURE.match(stripped)
        if markdown:
            add("section", markdown.group(1), offset)
            blank.append(" " * (len(line) - 1) + ("\n" if line.endswith("\n") else ""))
        elif numbered and len(numbered.group(2)) >= 4:
            add("section", "%s %s" % (numbered.group(1), numbered.group(2)), offset)
            blank.append(" " * (len(line) - 1) + ("\n" if line.endswith("\n") else ""))
        elif figure:
            add("figure", figure.group(0), offset)
            blank.append(" " * (len(line) - 1) + ("\n" if line.endswith("\n") else ""))
        else:
            blank.append(line)
        offset += len(line)

    body = "".join(blank)
    for position, sentence in _sentences(body):
        lowered = sentence.lower()
        # One pattern per sentence, most specific first. A number with a unit is
        # the checkable claim and outranks the protocol cue that usually shares
        # the sentence ("lifts nDCG@10 by 4.2% over the baseline" is a number,
        # and "baseline" alone would file it as vocabulary).
        if NUMERIC.search(sentence):
            add("numeric", sentence, position)
            continue
        if any(cue in lowered for cue in PROTOCOL_CUES):
            add("protocol", sentence, position)
            continue
        if DEFINITION.search(sentence):
            add("definition", sentence, position)

    return rows[:max_per_source]


def _shelf_dir(store) -> Path:
    root = getattr(store, "root", None)
    if root is None:
        raise DistillError("store has no root")
    return Path(root)


def patterns_path(store) -> Path:
    return _shelf_dir(store) / "patterns.json"


def distill_store(store, max_per_source: int = MAX_PER_SOURCE,
                  max_total: int = MAX_TOTAL,
                  write: bool = True) -> dict:
    """Distil every readable item on the shelf into one document.

    Per-source verdicts are part of the document, not a log line: a source that
    contributed nothing must be visible in the output, because "0 patterns" and
    "this file could not be read" are different facts.
    """
    root = _shelf_dir(store)
    per_source: dict[str, dict] = {}
    patterns: list[dict] = []

    for record in store.list():
        if record.status != "ready":
            # `attachment_only` (an image with no OCR) is the interesting case:
            # it is stored and useful to a human, and it has no text for this
            # module to read. Saying so beats an empty success.
            per_source[record.id] = {"verdict": "no_text" if not record.text_path
                                     else "not_ready", "count": 0, "chars": 0}
            continue
        if not record.text_path:
            per_source[record.id] = {"verdict": "no_text", "count": 0, "chars": 0}
            continue
        path = root / record.text_path
        if not path.exists():
            per_source[record.id] = {"verdict": "missing_text", "count": 0, "chars": 0}
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if len(text) < MIN_SOURCE_CHARS:
            per_source[record.id] = {"verdict": "too_short", "count": 0,
                                     "chars": len(text)}
            continue
        rows = extract(text, record.id, record.title, max_per_source=max_per_source)
        per_source[record.id] = {"verdict": "ok" if rows else "no_patterns",
                                 "count": len(rows), "chars": len(text)}
        for row in rows:
            if len(patterns) >= max_total:
                break
            patterns.append(row)

    document = {
        "schema_version": SCHEMA_VERSION,
        "produced_at": time.time(),
        "shelf_items": len(per_source),
        "patterns": patterns,
        "per_source": per_source,
        "limits": {"max_per_source": max_per_source, "max_total": max_total},
        "truncated": sum(entry["count"] for entry in per_source.values()) > len(patterns),
    }
    if write:
        target = patterns_path(store)
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(document, indent=1), encoding="utf-8")
        tmp.replace(target)
    return document


def load_patterns(store) -> Optional[dict]:
    """Read the last distilled document, or None when none was produced."""
    target = patterns_path(store)
    if not target.exists():
        return None
    try:
        return json.loads(target.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        # A corrupt cache is not an error worth raising: it is a cache.
        return None


def render_pattern_block(document: Optional[dict], max_chars: int = 4000) -> str:
    """Format patterns for the generator prompt.

    Two properties matter and both are in the text the model reads: the quotes
    are attributed to an id the report can cite, and the block states that it is
    not a finding of this run. A block that read like verified evidence would be
    the most expensive kind of lie.
    """
    rows = [row for row in (document or {}).get("patterns", []) if row.get("statement")]
    if not rows:
        return ""
    header = ("## PATTERNS OBSERVED IN THE USER'S CURATED SOURCES "
              "(verbatim quotes; NOT findings of this run)\n"
              "These are shapes the user's own references use — how they organise "
              "sections, how they describe evaluation, how they define terms. Quote them "
              "only with the id shown; never present one as a result of this run.")
    lines = [header, ""]
    used = len(header)
    for row in rows:
        line = '- [%s] "%s" — %s, %s (char %d)' % (
            row.get("kind", "?"), row.get("statement", ""), row.get("ref_id", "?"),
            row.get("ref_title", "?"), int(row.get("offset", 0)))
        if used + len(line) + 1 > max_chars:
            lines.append("- [%d more pattern(s) not included in this context]"
                         % (len(rows) - (len(lines) - 2)))
            break
        lines.append(line)
        used += len(line) + 1
    return "\n".join(lines)
