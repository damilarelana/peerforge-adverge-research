"""Which findings are load-bearing? Reported, never acted on.

A report is capped at ten findings, and a cap is not a measure. A ten-claim report
can carry three claims that nothing cites and no declared sub-question needs, and
nothing in the artifact said so. This module says so — and then leaves every claim
in place.

Two questions, and they are different:

* **cited** — does an *accepted* synthesis paragraph cite this finding? A paragraph
  the entailment gate rejected cites nothing, so its citations are not counted; the
  report already drops those paragraphs, and reading `synthesis` rather than the raw
  sections keeps this honest.
* **needed** — does the finding touch a sub-question the request declared? A finding
  that answers nothing asked is not wrong; it is unaccounted for, and that is a count
  a reader can act on.

`orphan` is the number of findings that no accepted paragraph cites. It is **not** a
judgement that they are wrong (INV-RES-23), and nothing here removes a finding
(INV-RES-22): the number sits beside the grounded count and a reader decides.

With no accepted synthesis there is no citation graph, so `cited` and `orphan` are
`null` with `reason: no_synthesis` — a missing measurement, never a zero. The same
rule applies to sub-question coverage when the report carries none.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set

#: A finding "touches" a sub-question when it carries at least this share of the
#: question's content tokens. Declared, so the number can be argued with.
SUB_QUESTION_OVERLAP = 0.5

#: Words that carry no subject matter. A short list on purpose: an aggressive
#: stoplist hides a real match, and the threshold already tolerates noise.
STOPWORDS = frozenset(
    "a an and are as at be by for from has have how in is it its of on or that the "
    "their there these this to was were what when where which who why with does do "
    "did not no".split())


def _tokens(text: Any) -> Set[str]:
    return {word for word in re.findall(r"[a-z0-9]+", str(text or "").lower())
            if word not in STOPWORDS and len(word) > 1}


def cited_claim_ids(report: Mapping[str, Any]) -> Optional[Set[str]]:
    """The claims an accepted synthesis paragraph cites, or None when there is none.

    `None` is the absence of a citation graph, not an empty graph: a refused
    synthesis cannot tell us that nothing is cited.
    """
    synthesis = report.get("synthesis") if isinstance(report, Mapping) else None
    if not isinstance(synthesis, Mapping) or str(synthesis.get("status") or "") != "ok":
        return None
    cited: Set[str] = set()
    for section in synthesis.get("sections") or []:
        if not isinstance(section, Mapping):
            continue
        for paragraph in section.get("paragraphs") or []:
            if not isinstance(paragraph, Mapping):
                continue
            for claim_id in paragraph.get("citations") or []:
                if str(claim_id):
                    cited.add(str(claim_id))
    return cited


def sub_question_coverage(report: Mapping[str, Any],
                          findings: Sequence[Mapping[str, Any]]
                          ) -> Optional[Dict[str, Any]]:
    """Which declared sub-questions any finding touches."""
    questions = [row for row in (report.get("sub_questions") or [])
                 if isinstance(row, Mapping) and str(row.get("question") or "").strip()]
    if not questions:
        return None
    answered: List[Dict[str, Any]] = []
    unaddressed: List[Dict[str, Any]] = []
    for row in questions:
        wanted = _tokens(row.get("question"))
        if not wanted:
            continue
        touched = []
        for finding in findings:
            have = _tokens(finding.get("text"))
            if wanted and len(wanted & have) / len(wanted) >= SUB_QUESTION_OVERLAP:
                touched.append(str(finding.get("claim_id")))
        entry = {"id": str(row.get("id") or ""), "question": str(row.get("question")),
                 "findings": touched}
        (answered if touched else unaddressed).append(entry)
    return {"questions": len(answered) + len(unaddressed),
            "answered": len(answered),
            "unaddressed": unaddressed,
            "answered_rows": answered,
            "threshold": SUB_QUESTION_OVERLAP}


def measure(report: Mapping[str, Any]) -> Dict[str, Any]:
    """The necessity block a report carries. Nothing is removed, ever."""
    findings = [row for row in (report.get("claim_source_map") or [])
                if isinstance(row, Mapping)]
    total = len(findings)
    cited = cited_claim_ids(report)
    block: Dict[str, Any] = {
        "findings": total,
        "cited": (len({str(row.get("claim_id")) for row in findings}
                      & cited) if cited is not None else None),
        "orphan": (sum(1 for row in findings
                       if str(row.get("claim_id")) not in cited)
                   if cited is not None else None),
        "orphan_claims": ([str(row.get("claim_id")) for row in findings
                           if str(row.get("claim_id")) not in cited]
                          if cited is not None else []),
        "reason": "" if cited is not None else "no_synthesis",
        "coverage": sub_question_coverage(report, findings),
    }
    return block


def summary_line(block: Mapping[str, Any]) -> str:
    """One sentence for a reader, or the reason the number is absent."""
    if block.get("orphan") is None:
        return ("Necessity: not measured (%s)." % (block.get("reason") or "unknown"))
    coverage = block.get("coverage")
    tail = ""
    if coverage:
        tail = "; %d of %d declared sub-question(s) answered" % (
            coverage["answered"], coverage["questions"])
    return ("Necessity: %d finding(s), %d cited by the answer, %d not cited%s."
            % (block.get("findings", 0), block.get("cited", 0),
               block.get("orphan", 0), tail))


__all__ = ["STOPWORDS", "SUB_QUESTION_OVERLAP", "cited_claim_ids", "measure",
           "sub_question_coverage", "summary_line"]
