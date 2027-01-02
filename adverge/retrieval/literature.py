# adverge/retrieval/literature.py
"""The citation-context pass of the literature review (PART 385).

The retrieval loop already performs keyword search, citation snowball, full-text
acquisition, passage scoring and deterministic extraction. The one efficient-
student capability it did not run during a session was the citation *context*
read: the Semantic Scholar graph can say whether later papers support or
challenge a source, which is the fact a citation count alone cannot supply.

This module runs that read as one bounded, optional stage of the loop. It is
deliberately conservative:

* **Off unless configured.** `retrieval.literature.citation_graph` defaults to
  `false`; `adverge/config.json` enables it with a two-paper ceiling. A test or
  a sibling app that does not opt in performs no network read.
* **Bounded.** At most `max_papers` (1..5) sources, each through the client's
  own citation/recommendation ceilings. The client's timeout and cache apply.
* **Non-fatal.** A network failure, a missing key and an unindexed paper are
  each recorded as `unavailable` with a reason. The run continues; the report
  already prints "unavailable" rather than claiming a check it did not perform.
* **Artifact-first.** The answer is written as `citation_graph.json` beside the
  task, the same artifact the report and the manual route read.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULTS = {"citation_graph": False, "citation_graph_max_papers": 2}
MAX_PAPERS = 5


def settings(config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    block = (((config or {}).get("retrieval") or {}).get("literature") or {})
    enabled = block.get("citation_graph", DEFAULTS["citation_graph"])
    try:
        max_papers = int(block.get("citation_graph_max_papers",
                                   DEFAULTS["citation_graph_max_papers"]))
    except (TypeError, ValueError):
        max_papers = DEFAULTS["citation_graph_max_papers"]
    return {"citation_graph": bool(enabled),
            "max_papers": max(1, min(max_papers, MAX_PAPERS))}


def _rows(records: Any) -> List[Dict[str, Any]]:
    """Session dicts and `SourceRecord` objects, as one row shape.

    The loop calls this with `SourceRecord` instances before it stores them;
    a reader that accepted only dicts skipped every citable source and reported
    `no_ok_source` on a run with twenty of them (measured 2026-11-22).
    """
    from dataclasses import asdict, is_dataclass

    rows: List[Dict[str, Any]] = []
    for raw in records or []:
        if isinstance(raw, dict):
            rows.append(raw)
        elif is_dataclass(raw):
            rows.append(asdict(raw))
    return rows


def _summarize(document: Dict[str, Any]) -> Dict[str, Any]:
    papers = document.get("papers") if isinstance(document.get("papers"), dict) else {}
    checked = 0
    unavailable: List[str] = []
    citing = 0
    contexts = 0
    for entry in papers.values():
        if not isinstance(entry, dict):
            continue
        if entry.get("status") == "ok" and entry.get("citing_status") == "ok":
            checked += 1
            for row in entry.get("citing_contexts") or []:
                if isinstance(row, dict):
                    citing += 1
                    contexts += len(row.get("contexts") or [])
        else:
            reason = str(entry.get("reason") or entry.get("citing_reason") or
                         "unavailable")
            unavailable.append(reason[:80])
    if not papers:
        status = "skipped"
        reason = "no_citable_source"
    elif checked:
        status = "measured"
        reason = ""
    else:
        status = "unavailable"
        reason = ", ".join(sorted(set(unavailable)))[:200] or "provider_unavailable"
    return {
        "status": status,
        "reason": reason,
        "papers": len(papers),
        "checked": checked,
        "citing_papers": citing,
        "citing_contexts": contexts,
        "generated_at": document.get("generated_at"),
    }


def enrich(task_dir: Path | str, records: Any,
           config: Optional[Dict[str, Any]],
           opener: Any = None) -> Dict[str, Any]:
    """Read citation contexts for the run's citable sources, or explain why not.

    The return value is the stage's fact block; the document itself is written
    to `citation_graph.json` for the report and the manual route.
    """
    options = settings(config)
    if not options["citation_graph"]:
        return {"status": "disabled", "reason": "configuration",
                "papers": 0, "checked": 0, "citing_papers": 0,
                "citing_contexts": 0, "generated_at": None}
    rows = [row for row in _rows(records) if str(row.get("verdict") or "") == "ok"]
    if not rows:
        return {"status": "skipped", "reason": "no_ok_source",
                "papers": 0, "checked": 0, "citing_papers": 0,
                "citing_contexts": 0, "generated_at": None}
    try:
        from adverge.references import s2_client
    except ImportError:  # pragma: no cover - package layout drift
        return {"status": "unavailable", "reason": "s2_client_absent",
                "papers": 0, "checked": 0, "citing_papers": 0,
                "citing_contexts": 0, "generated_at": None}
    document = s2_client.citation_graph_for_records(
        rows, config, max_papers=options["max_papers"], opener=opener)
    try:
        s2_client.write_citation_graph(task_dir, document)
    except OSError as exc:
        summary = _summarize(document)
        summary["status"] = "unavailable"
        summary["reason"] = "write_failed:%s" % type(exc).__name__
        return summary
    return _summarize(document)
