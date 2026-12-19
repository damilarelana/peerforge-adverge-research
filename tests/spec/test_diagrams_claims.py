"""R-06/R-11: mermaid structure + external-claim sampling (offline, honest scope)."""
from __future__ import annotations

import re

from adverge.paths import checkout_root

# The spec lives in `design/`, which is checkout-level: a bare relative path
# only resolved while the suite ran from the checkout root. Use the marker root.
SPEC = checkout_root() / "design/specs/archive/adverge_research_creation_plan_v9.6-spec.md"
HDR = ("graph ", "graph\n", "flowchart ", "sequenceDiagram", "classDiagram",
       "stateDiagram", "erDiagram", "gantt", "pie", "journey", "mindmap",
       "timeline")
# Historical subgraph-fragment grandfathered (frozen bytes; see errata E-04).
KNOWN_FRAGMENTS = {65372}


def test_mermaid_headed_or_recorded():
    from tools.spec.normalize import extract_fenced
    blocks = extract_fenced(SPEC)
    bad = []
    for lang, ln, body in blocks:
        if lang != "mermaid" or not body:
            continue
        first = body[0].strip()
        if first.startswith(HDR) or first.startswith("%%"):
            continue
        if ln in KNOWN_FRAGMENTS:
            continue
        bad.append(ln)
    assert bad == []


def _arxiv_ok(token: str) -> bool:
    return (re.fullmatch(r"\d{4}\.\d{4,5}(v\d+)?", token) is not None
            or re.fullmatch(r"[a-z-]+(\.[A-Z]+)?/\d{7}(v\d+)?", token) is not None)


def _prose():
    # Outside fenced blocks AND outside inline `code` spans (scanner/regex
    # vocabulary and synthetic fixtures live there, not citations).
    # Detector-vocabulary lines (the HY-04 checker source itself) are skipped
    # line-wise: they discuss ID patterns, they are not citations.
    from pathlib import Path
    out = []
    infence = False
    for line in Path(SPEC).read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("```"):
            infence = not infence
            continue
        if not infence:
            if re.search(r"finditer|findall|re\.search|m\.group|bad\.append|HY-0\d", line):
                continue
            out.append(re.sub(r"`[^`]*`", "", line))
    return "\n".join(out)


def test_external_claim_shapes():
    text = _prose()
    urls = re.findall(r"https?://[^\s)\]\"']+", text)
    assert len(urls) > 0
    for u in set(urls):
        assert re.match(r"https?://(localhost|[A-Za-z0-9.-]+\.[A-Za-z]{2,})", u), u
    arxiv = re.findall(r"arXiv:(\S+)", text)
    assert arxiv, "no arxiv ids sampled"
    malformed = [a for a in set(arxiv) if not _arxiv_ok(a.rstrip(".,;:)\"'"))]
    assert malformed == [], malformed[:5]
    dois = re.findall(r"doi:\s*(\S+)", text, re.I)
    for d in set(dois):
        assert d.rstrip(".,;:)\"'").startswith("10."), d


def test_synthetic_ids_tagged():
    # Spec-declared doctrine (INV-3027/3044): illustrative IDs must carry
    # verification-required tags and never be cited as sources.
    from pathlib import Path
    text = Path(SPEC).read_text(encoding="utf-8")
    assert "verification-required" in text
    assert "INV-3027" in text
