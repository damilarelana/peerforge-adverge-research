"""Deterministic LaTeX manuscript rendering of a grounded research report.

This module is an exporter, not a writer: it renders only fields the run
already recorded (`question`, `method_note`, synthesis sections/blocks, the
claim map, conflicts, gaps and sources). It never calls a model, invents an
author, adds a citation or turns an unmeasured value into prose. The output is
a complete `article` document whose bibliography keys `src<N>` are the report's
own source numbers, so `\\cite{src3}` cannot point outside the source list.

Charts, diagrams, stat cards and timelines are carried as their recorded JSON
or Mermaid source in a safe verbatim block with their claim citations; no
Unicode math or figure is fabricated for them.
"""
from __future__ import annotations

import json
import re
import unicodedata
from typing import Any, Dict, Iterable, List, Mapping, Sequence

_LATEX_SPECIAL = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "$": r"\$",
    "&": r"\&",
    "#": r"\#",
    "%": r"\%",
    "_": r"\_",
    "^": r"\textasciicircum{}",
    "~": r"\textasciitilde{}",
}
_CLAIM_MARK = re.compile(r"\[(c\d{4})\]")
_BLOCK_TYPES = ("chart", "mermaid", "stats", "timeline")

# pdfLaTeX with T1 fonts cannot typeset arbitrary Unicode (CJK, full-width
# punctuation, math symbols). Keep the source an ASCII LaTeX document: fold
# accented Latin to accent commands, map common punctuation, and render any
# remaining code point as an explicit `[U+XXXX]` marker. That preserves the
# content's identity and guarantees `pdflatex` compiles a report written in any
# language; no glyph is silently dropped.
_LATEX_UNICODE = {
    "\u00a0": " ", "\u2009": " ", "\u202f": " ", "\u200b": "",
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-",
    "\u2014": "---", "\u2212": "-",
    "\u2018": "'", "\u2019": "'", "\u201a": ",",
    "\u201c": '"', "\u201d": '"', "\u201e": '"',
    "\u2026": "...", "\u00d7": r"$\times$", "\u00f7": r"$\div$",
    "\u00b1": r"$\pm$", "\u00b0": r"$^\circ$", "\u00b5": r"$\mu$",
    "\u2192": r"$\rightarrow$", "\u2190": r"$\leftarrow$",
    "\u2264": r"$\leq$", "\u2265": r"$\geq$", "\u2260": r"$\neq$",
    "\u2248": r"$\approx$", "\u221e": r"$\infty$",
}
_PLAIN_UNICODE = {
    "\u00a0": " ", "\u2009": " ", "\u202f": " ", "\u200b": "",
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-",
    "\u2014": "---", "\u2212": "-",
    "\u2018": "'", "\u2019": "'", "\u201a": ",",
    "\u201c": '"', "\u201d": '"', "\u201e": '"',
    "\u2026": "...", "\u00d7": "x", "\u00f7": "/", "\u00b1": "+-",
    "\u00b0": "deg", "\u00b5": "u", "\u2192": "->", "\u2190": "<-",
    "\u2264": "<=", "\u2265": ">=", "\u2260": "!=", "\u2248": "~=",
    "\u221e": "inf",
}
_ACCENTS = {
    "\u0300": "`", "\u0301": "'", "\u0302": "^", "\u0303": "~",
    "\u0304": "=", "\u0306": "u", "\u0307": ".", "\u0308": '"',
    "\u030a": "r", "\u030c": "v", "\u0327": "c",
}


def _fold_char(ch: str, latex: bool) -> str:
    if ord(ch) < 128:
        return ch
    mapping = _LATEX_UNICODE if latex else _PLAIN_UNICODE
    if ch in mapping:
        return mapping[ch]
    if ch.isspace():
        return " "
    compat = unicodedata.normalize("NFKC", ch)
    if compat != ch:
        return "".join(_fold_char(part, latex) for part in compat)
    decomposed = unicodedata.normalize("NFKD", ch)
    base = "".join(part for part in decomposed if not unicodedata.combining(part))
    marks = [part for part in decomposed if unicodedata.combining(part)]
    if base and all(ord(part) < 128 for part in base):
        if not latex:
            return base
        if marks and all(mark in _ACCENTS for mark in marks):
            accented = base[0]
            for mark in marks:
                accented = _ACCENTS[mark] + "{" + accented + "}"
            return accented + base[1:]
        return base
    return "[U+%04X]" % ord(ch)


def escape_latex(text: Any) -> str:
    """Escape one text value for pdfLaTeX as portable ASCII; newlines -> space."""
    value = str("" if text is None else text)
    out: List[str] = []
    for ch in value.replace("\r\n", "\n").replace("\r", "\n"):
        if ch in _LATEX_SPECIAL:
            out.append(_LATEX_SPECIAL[ch])
        elif ch in "\n\t":
            out.append(" ")
        else:
            out.append(_fold_char(ch, True))
    return "".join(out).strip()


def _source_numbers(by_claim: Mapping[str, int], citations: Iterable[Any],
                    explicit: Iterable[Any] = ()) -> List[int]:
    numbers: List[int] = []
    for item in list(explicit or []) + [
            by_claim.get(str(cid)) for cid in (citations or [])]:
        if isinstance(item, bool):
            continue
        try:
            value = int(item)
        except (TypeError, ValueError):
            continue
        if value > 0 and value not in numbers:
            numbers.append(value)
    return numbers


def _cite(numbers: Sequence[int]) -> str:
    keys = ["src%d" % number for number in numbers if number > 0]
    return (" \\cite{" + ",".join(keys) + "}") if keys else ""


def _synthesis_sections(report: Mapping[str, Any]) -> List[Mapping[str, Any]]:
    synthesis = report.get("synthesis")
    if not isinstance(synthesis, Mapping) or synthesis.get("status") != "ok":
        return []
    return [section for section in (synthesis.get("sections") or [])
            if isinstance(section, Mapping)]


def _paragraph_line(paragraph: Mapping[str, Any],
                    by_claim: Mapping[str, int]) -> str:
    raw = str(paragraph.get("text") or "")
    marker_ids = _CLAIM_MARK.findall(raw)
    citations = list(paragraph.get("citations") or []) + marker_ids
    numbers = _source_numbers(by_claim, citations,
                              paragraph.get("source_numbers") or [])
    cleaned = _CLAIM_MARK.sub("", raw)
    cleaned = re.sub(r"\s+([.,;:!?])", r"\1", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return escape_latex(cleaned) + _cite(numbers)


def _verbatim(text: str) -> List[str]:
    """A safe, ASCII-only verbatim block; `\\end{verbatim}` cannot close it."""
    safe = str(text or "").replace("\\end{verbatim}", "/end{verbatim}")
    safe = "".join(ch if ord(ch) < 128 else _fold_char(ch, False) for ch in safe)
    return ["\\begin{verbatim}", safe.rstrip("\n"), "\\end{verbatim}"]


def _block_lines(block: Mapping[str, Any],
                 by_claim: Mapping[str, int]) -> List[str]:
    kind = str(block.get("type") or "").strip().lower()
    if kind not in _BLOCK_TYPES:
        return []
    citations = [str(item) for item in (block.get("citations") or [])]
    numbers = _source_numbers(by_claim, citations,
                              block.get("source_numbers") or [])
    if not numbers:
        return []
    if kind == "mermaid":
        body = str(block.get("text") or "")
    elif kind == "chart":
        body = json.dumps(block.get("spec") or {}, ensure_ascii=False, indent=2)
    else:
        body = json.dumps(block.get("items") or [], ensure_ascii=False, indent=2)
    lines = _verbatim(body)
    if numbers:
        lines[-1] = lines[-1] + _cite(numbers)
    return lines + [""]


def _findings_lines(report: Mapping[str, Any],
                    by_claim: Mapping[str, int]) -> List[str]:
    claims = [row for row in (report.get("claim_source_map") or [])
              if isinstance(row, Mapping)]
    lines = ["\\section{Extracted findings}", ""]
    if not claims:
        lines.extend(["No extractable finding was recorded for this run.", ""])
        return lines
    lines.append("\\begin{itemize}")
    for claim in claims:
        text = escape_latex(claim.get("text") or "")
        number = claim.get("source_number")
        numbers = _source_numbers(by_claim, [claim.get("claim_id")], [number])
        status = escape_latex(claim.get("verification_status") or "unverified")
        scope = escape_latex(claim.get("scope") or "full_text")
        lines.append("\\item %s%s \\emph{(%s; %s).}" % (
            text, _cite(numbers), status, scope))
    lines.extend(["\\end{itemize}", ""])
    return lines


def _list_lines(title: str, entries: Sequence[str]) -> List[str]:
    lines = ["\\section{%s}" % title, ""]
    if not entries:
        lines.extend(["None was recorded for this run.", ""])
        return lines
    lines.append("\\begin{itemize}")
    for entry in entries:
        lines.append("\\item " + escape_latex(entry))
    lines.extend(["\\end{itemize}", ""])
    return lines


def _sources_lines(report: Mapping[str, Any]) -> List[str]:
    sources = [row for row in (report.get("sources") or [])
               if isinstance(row, Mapping)]
    if not sources:
        return ["\\section{Sources}", "", "No source was cited for this report.", ""]
    lines = ["\\begin{thebibliography}{99}", ""]
    for source in sources:
        try:
            number = int(source.get("number"))
        except (TypeError, ValueError):
            continue
        if number <= 0:
            continue
        parts = [escape_latex(source.get("title") or source.get("source_id") or "")]
        authors = [str(name) for name in (source.get("authors") or [])
                   if str(name).strip()]
        if authors:
            parts.append(escape_latex("; ".join(authors)))
        details: List[str] = []
        if source.get("retrieved_by"):
            details.append("retrieved by %s" % escape_latex(source.get("retrieved_by")))
        if source.get("evidence_level_name"):
            details.append("evidence: %s" % escape_latex(source.get("evidence_level_name")))
        if details:
            parts.append(", ".join(details))
        url = str(source.get("url") or "").strip()
        if re.match(r"^https?://[^\s]+$", url):
            parts.append(escape_latex(url))
        lines.append("\\bibitem{src%d} %s" % (number, ". ".join(parts) + "."))
        lines.append("")
    lines.extend(["\\end{thebibliography}", ""])
    return lines


def render_latex(report: Mapping[str, Any]) -> str:
    """Return a complete LaTeX article for one grounded report.

    Only recorded fields are used. A report without an accepted synthesis is
    rendered as its extractive findings, never filled with prose.
    """
    report = report if isinstance(report, Mapping) else {}
    by_claim: Dict[str, int] = {}
    for claim in report.get("claim_source_map") or []:
        if not isinstance(claim, Mapping):
            continue
        try:
            number = int(claim.get("source_number"))
        except (TypeError, ValueError):
            continue
        if number > 0 and claim.get("claim_id"):
            by_claim[str(claim.get("claim_id"))] = number

    title = escape_latex(report.get("question") or "Untitled report")
    lines: List[str] = [
        "\\documentclass[11pt]{article}",
        "\\usepackage[utf8]{inputenc}",
        "\\usepackage[T1]{fontenc}",
        "\\title{%s}" % title,
        "\\author{}",
        "\\date{}",
        "\\begin{document}",
        "\\maketitle",
        "",
    ]
    method_note = escape_latex(report.get("method_note") or "")
    lines.extend(["\\begin{abstract}", ""])
    if method_note:
        lines.append(method_note)
    counts = report.get("counts") if isinstance(report.get("counts"), Mapping) else {}
    fact_bits: List[str] = []
    for label, key in (("sources cited", "sources_cited"),
                       ("claims", "claims"),
                       ("grounded", "grounded"),
                       ("contradicted", "contradicted")):
        value = counts.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            fact_bits.append("%s: %d" % (label, value))
    block_count = counts.get("synthesis_blocks")
    paragraph_count = counts.get("synthesis_paragraphs")
    if isinstance(paragraph_count, int) and not isinstance(paragraph_count, bool):
        fact_bits.append("synthesis paragraphs: %d" % paragraph_count)
    if isinstance(block_count, int) and not isinstance(block_count, bool):
        fact_bits.append("validated blocks: %d" % block_count)
    gate = report.get("paper_grounding")
    if isinstance(gate, Mapping) and gate.get("ran"):
        fact_bits.append("paper grounding gate: %s" % (gate.get("status") or "failed"))
    if fact_bits:
        if method_note:
            lines.append("")
        lines.append(escape_latex("Run facts — " + "; ".join(fact_bits) + "."))
    lines.extend(["", "\\end{abstract}", ""])

    sections = _synthesis_sections(report)
    if sections:
        lines.extend(["\\section{Answer}", ""])
        for section in sections:
            heading = str(section.get("heading") or "").strip()
            if heading and heading.lower() != "answer":
                lines.extend(["\\subsection*{%s}" % escape_latex(heading), ""])
            for paragraph in section.get("paragraphs") or []:
                if isinstance(paragraph, Mapping):
                    text = _paragraph_line(paragraph, by_claim)
                    if text:
                        lines.extend([text, ""])
            for block in section.get("blocks") or []:
                if isinstance(block, Mapping):
                    lines.extend(_block_lines(block, by_claim))
    else:
        lines.extend(["\\section{Answer}", "",
                      escape_latex(report.get("method_note")
                                   or "No synthesis answer was accepted for this run."),
                      ""])

    synthesis = report.get("synthesis")
    if isinstance(synthesis, Mapping):
        uncertainties = [str(item) for item in (synthesis.get("uncertainties") or [])
                         if str(item).strip()]
        if uncertainties:
            lines.extend(_list_lines("Uncertainties", uncertainties))

    lines.extend(_findings_lines(report, by_claim))

    if isinstance(gate, Mapping) and gate.get("ran"):
        measures = gate.get("measures") if isinstance(gate.get("measures"), Mapping) else {}
        bits = []
        for key in ("M1", "M2", "M3", "M4", "M5", "M6"):
            value = measures.get(key)
            bits.append("%s=%s" % (key, "not_computed" if value is None else value))
        lines.extend(["\\section*{Grounding gate}", ""])
        lines.append(escape_latex("Status: %s. Measures: %s." % (
            gate.get("status") or "failed", ", ".join(bits))))
        reasons = [str(item) for item in (gate.get("reasons") or []) if str(item).strip()]
        if reasons:
            lines.append("")
            lines.append(escape_latex("Reasons: " + "; ".join(reasons)))
        lines.append("")

    conflicts = [row for row in (report.get("conflicts") or [])
                 if isinstance(row, Mapping) and row.get("kind") != "identity"]
    conflict_entries = [
        "%s: %s (%s)" % (row.get("kind") or "conflict",
                         row.get("reason") or "recorded conflict",
                         ", ".join(str(item) for item in (row.get("records") or [])))
        for row in conflicts
    ]
    if conflict_entries:
        lines.extend(_list_lines("Contradictions and limits", conflict_entries))

    gap_entries = [str(row.get("text") or "") for row in (report.get("gaps") or [])
                   if isinstance(row, Mapping) and str(row.get("text") or "").strip()]
    lines.extend(_list_lines("Gaps", gap_entries))

    research_entries = [
        str(row.get("text") or "") for row in (report.get("research_gaps") or [])
        if isinstance(row, Mapping) and str(row.get("text") or "").strip()]
    if research_entries:
        lines.extend(_list_lines("Research gaps", research_entries))

    lines.extend(_sources_lines(report))
    lines.extend(["\\end{document}", ""])
    return "\n".join(lines)


__all__ = ["escape_latex", "render_latex"]
