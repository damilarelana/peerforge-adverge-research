# adverge/conjecture_artifacts.py
"""Conjecture report as a self-contained artifact (C5)."""
from __future__ import annotations

import hashlib
import html
from pathlib import Path
from typing import Any, Dict, Mapping

from .retrieval.artifacts import Artifact, validate_manifest

WIDTH, HEIGHT = 900, 320


def _esc(value: Any) -> str:
    return html.escape(str(value or ""), quote=True)


def conjecture_svg(report: Mapping[str, Any]) -> str:
    report = report if isinstance(report, Mapping) else {}
    statement = str(report.get("statement") or "")
    status = str(report.get("status") or "open_or_inconclusive")
    domain = str(report.get("searched_domain") or report.get("domain") or "")
    evidence = report.get("evidence") if isinstance(report.get("evidence"), Mapping) else {}
    witness = evidence.get("witness", "")
    proof = evidence.get("proof", "")
    verified_by = evidence.get("verified_by", "")
    colour = {"formally_verified": "#34d399",
              "counterexample_verified": "#34d399",
              "bounded_check": "#f5b53d",
              "numerical_evidence": "#3aa9ff",
              "open_or_inconclusive": "#ff5a6e",
              "refuted_assumptions": "#ff5a6e"}.get(status, "#98a2ad")
    rows = [("Status", status), ("Domain", domain),
            ("Witness", witness), ("Proof", proof), ("Verified by", verified_by)]
    body = []
    for index, (label, value) in enumerate(rows):
        y = 100 + index * 26
        body.append('<text x="24" y="%d" fill="#98a2ad" font-family="system-ui" font-size="10">%s</text>'
                    % (y, _esc(label)))
        body.append('<text x="150" y="%d" fill="#eef1f3" font-family="system-ui" font-size="11">%s</text>'
                    % (y, _esc(str(value or "—")[:110])))
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" role="img" aria-labelledby="t d">'
        '<title id="t">Conjecture report</title><desc id="d">Conjecture status and evidence</desc>'
        '<rect width="100%%" height="100%%" rx="8" fill="#101419"/>'
        '<rect x="0.5" y="0.5" width="%d" height="%d" rx="8" fill="none" stroke="#2c3540"/>'
        '<text x="24" y="30" fill="#eef1f3" font-family="system-ui" font-size="14" font-weight="600">Conjecture report</text>'
        '<rect x="24" y="48" width="12" height="12" rx="2" fill="%s"/>'
        '<text x="44" y="59" fill="%s" font-family="system-ui" font-size="11">%s</text>'
        '<text x="24" y="82" fill="#eef1f3" font-family="system-ui" font-size="11">%s</text>'
        '%s'
        '<text x="24" y="%d" fill="#98a2ad" font-family="system-ui" font-size="9">Generated from the validated conjecture record; a bounded check is not a proof.</text>'
        '</svg>'
        % (WIDTH, HEIGHT, WIDTH, HEIGHT, WIDTH - 1, HEIGHT - 1, colour, colour,
           _esc(status), _esc(statement[:150]), "".join(body), HEIGHT - 12))


def build(report: Mapping[str, Any], task_id: str = "") -> Dict[str, Any]:
    svg = conjecture_svg(report)
    row = Artifact(
        id="conjecture-report", kind="figure", mime="image/svg+xml",
        title="Conjecture report", filename="peerforge-conjecture.svg",
        reason="status and evidence figure",
        caption="Status, domain and evidence for the conjecture.",
        alt="Conjecture status and evidence figure.",
        source={"task_id": task_id}, provenance={"generator": "product"},
        status="built", sha256=hashlib.sha256(svg.encode("utf-8")).hexdigest(),
        bytes=len(svg.encode("utf-8")), licence="generated").as_dict()
    row["svg"] = svg
    row["valid"] = validate_manifest(row)["ok"]
    return row
