# adverge/retrieval/diagrams.py
"""Self-contained diagrams for a research run's final output.

The specification documents are diagram-heavy, but mostly flowcharts. The final
output should choose a small set of diagram *types* that fit the data it has,
not decorate every answer with the same chart. This module owns that choice and
the SVG generation; it is pure (no network, no browser, no model) and every
label a reader needs is inside the SVG, including the title, subtitle, legend
and source footnote, so a saved image is self-contained.

Types selected by :func:`select`:

* ``pipeline``  — the eight-stage spine and its statuses (always)
* ``timeline``  — rounds and record counts (when more than one round exists)
* ``evidence``  — retrieved records by adapter (when at least two adapters)
* ``claim_graph`` — claim-to-source bipartite map (when the report has claims)

The caller may lower the cap; the order is stable so a re-render cannot reorder
the same run's figures.
"""
from __future__ import annotations

import html
import json
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Sequence

FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
# The console's micro/label steps are 9/10 px; the diagram labels use the same
# floor so a saved figure belongs to the same type ramp as the surrounding UI.
FONT_LABEL = 9
FONT_SMALL = 10
FONT_TITLE = 14
FONT_VALUE = 11

BG = "#101419"
SURFACE = "#161b21"
SURFACE_2 = "#1c232b"
BORDER = "#2c3540"
TEXT = "#eef1f3"
MUTED = "#98a2ad"
ACCENT = "#34d399"
WARN = "#f5b53d"
FAIL = "#ff5a6e"
INFO = "#3aa9ff"


def _esc(value: Any) -> str:
    return html.escape(str(value or ""), quote=True)


def _short(value: Any, limit: int) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


@dataclass
class Diagram:
    id: str
    kind: str
    title: str
    subtitle: str
    svg: str
    width: int
    height: int
    labels: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {"id": self.id, "type": self.kind, "title": self.title,
                "subtitle": self.subtitle, "svg": self.svg,
                "width": self.width, "height": self.height,
                "labels": list(self.labels)}


def _svg(width: int, height: int, title: str, subtitle: str,
         body: Sequence[str], footnote: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
        'viewBox="0 0 %d %d" role="img" aria-labelledby="title desc">\n'
        '<title id="title">%s</title>\n<desc id="desc">%s</desc>\n'
        '<rect width="100%%" height="100%%" rx="8" fill="%s"/>\n'
        '<rect x="0.5" y="0.5" width="%d" height="%d" rx="8" fill="none" stroke="%s"/>\n'
        '<text x="16" y="24" fill="%s" font-family="%s" font-size="%d" font-weight="600">%s</text>\n'
        '<text x="16" y="40" fill="%s" font-family="%s" font-size="%d">%s</text>\n'
        '%s\n'
        '<text x="16" y="%d" fill="%s" font-family="%s" font-size="%d">%s</text>\n'
        '</svg>\n'
        % (width, height, width, height, _esc(title), _esc(subtitle), BG,
           width - 1, height - 1, BORDER,
           TEXT, FONT, FONT_TITLE, _esc(title),
           MUTED, FONT, FONT_LABEL, _esc(subtitle),
           "\n".join(body),
           height - 12, MUTED, FONT, FONT_LABEL, _esc(footnote)))


def _status_color(status: str) -> str:
    return {"complete": ACCENT, "running": WARN, "failed": FAIL,
            "stopped": WARN, "inactive": MUTED}.get(str(status or ""), MUTED)


def pipeline_diagram(pipeline: Mapping[str, Any], task_id: str = "") -> Diagram:
    stages = list(pipeline.get("stages") or [])[:8]
    width, height = 960, 250
    labels: List[str] = []
    body: List[str] = []
    left, top, box_w, gap = 18, 62, 108, 10
    for index, stage in enumerate(stages):
        x = left + index * (box_w + gap)
        status = str(stage.get("status") or "inactive")
        colour = _status_color(status)
        body.append('<rect x="%d" y="%d" width="%d" height="%d" rx="6" fill="%s" stroke="%s"/>'
                    % (x, top, box_w, 62, SURFACE_2, colour))
        body.append('<circle cx="%d" cy="%d" r="4" fill="%s"/>'
                    % (x + 12, top + 14, colour))
        body.append('<text x="%d" y="%d" fill="%s" font-family="%s" font-size="%d" font-weight="600">%s</text>'
                    % (x + 22, top + 18, TEXT, FONT, FONT_SMALL,
                       _esc(_short(stage.get("label") or stage.get("id"), 22))))
        body.append('<text x="%d" y="%d" fill="%s" font-family="%s" font-size="%d">%s</text>'
                    % (x + 10, top + 40, colour, FONT, FONT_LABEL,
                       _esc(status.upper())))
        detail = _short(stage.get("detail") or "", 20)
        if detail:
            body.append('<text x="%d" y="%d" fill="%s" font-family="%s" font-size="%d">%s</text>'
                        % (x + 10, top + 54, MUTED, FONT, FONT_LABEL, _esc(detail)))
        labels.append("Stage %d: %s (%s)" % (index + 1, stage.get("label") or stage.get("id"), status))
        if index < len(stages) - 1:
            body.append('<path d="M%d %d h%d" stroke="%s" stroke-width="1" marker-end="url(#arrow)"/>'
                        % (x + box_w + 1, top + 31, gap - 2, BORDER))
    done = sum(1 for row in stages if row.get("status") == "complete")
    elapsed = pipeline.get("elapsed_seconds")
    subtitle = "%d/%d complete · elapsed %s · phase %s" % (
        done, len(stages), _elapsed(elapsed), pipeline.get("phase") or "unknown")
    body.append('<defs><marker id="arrow" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">'
                '<path d="M0,0 L6,3 L0,6 z" fill="%s"/></marker></defs>' % BORDER)
    return Diagram("pipeline", "pipeline", "Research pipeline", subtitle,
                   _svg(width, height, "Research pipeline", subtitle, body,
                        "Run %s · stages colour-coded: green complete, amber running, red failed" % _short(task_id or "—", 48)),
                   width, height, labels)


def _elapsed(seconds: Any) -> str:
    try:
        total = max(0, int(float(seconds or 0)))
    except (TypeError, ValueError):
        return "—"
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return ("%d:%02d:%02d" % (hours, minutes, secs)) if hours else ("%02d:%02d" % (minutes, secs))


def evidence_diagram(sources: Sequence[Mapping[str, Any]], task_id: str = "") -> Diagram:
    counts: Dict[str, int] = {}
    for row in sources or []:
        key = str(row.get("retrieved_by") or row.get("source") or "unknown")
        counts[key] = counts.get(key, 0) + 1
    rows = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:8]
    width = 760
    height = 116 + 30 * len(rows)
    max_count = max([n for _k, n in rows] or [1])
    body: List[str] = []
    labels: List[str] = []
    for index, (name, count) in enumerate(rows):
        y = 74 + index * 30
        bar = int((width - 250) * count / max_count)
        body.append('<text x="18" y="%d" fill="%s" font-family="%s" font-size="%d">%s</text>'
                    % (y + 4, TEXT, FONT, FONT_SMALL, _esc(_short(name, 18))))
        body.append('<rect x="150" y="%d" width="%d" height="14" rx="3" fill="%s"/>'
                    % (y - 8, max(4, bar), ACCENT))
        body.append('<text x="%d" y="%d" fill="%s" font-family="%s" font-size="%d">%d (%d%%)</text>'
                    % (156 + max(4, bar), y + 4, MUTED, FONT, FONT_LABEL, count,
                       round(100 * count / max(1, len(sources)))))
        labels.append("%s: %d source(s)" % (name, count))
    subtitle = "%d source(s) across %d adapter(s)" % (len(sources or []), len(rows))
    return Diagram("evidence", "bar", "Evidence by source", subtitle,
                   _svg(width, height, "Evidence by source", subtitle, body,
                        "Run %s · count of retrieved records per adapter" % _short(task_id or "—", 48)),
                   width, height, labels)


def timeline_diagram(state: Mapping[str, Any], task_id: str = "") -> Diagram:
    rounds: List[Dict[str, Any]] = []
    for sub in state.get("sub_questions") or []:
        for row in sub.get("rounds") or []:
            rounds.append(row)
    rounds = rounds[:8]
    width, height = 900, 200
    body: List[str] = []
    labels: List[str] = []
    if rounds:
        step = (width - 60) / max(1, len(rounds) - 1)
        body.append('<line x1="24" y1="92" x2="%d" y2="92" stroke="%s" stroke-width="2"/>'
                    % (width - 24, BORDER))
        for index, row in enumerate(rounds):
            x = int(24 + index * step)
            records = len(row.get("records") or [])
            body.append('<circle cx="%d" cy="92" r="7" fill="%s"/>' % (x, ACCENT))
            body.append('<text x="%d" y="76" fill="%s" font-family="%s" font-size="%d">R%s</text>'
                        % (x, TEXT, FONT, FONT_SMALL, _esc(row.get("round") or index + 1)))
            body.append('<text x="%d" y="118" fill="%s" font-family="%s" font-size="%d">%d rec</text>'
                        % (x, MUTED, FONT, FONT_LABEL, records))
            labels.append("Round %s: %d records, status %s" % (
                row.get("round") or index + 1, records, row.get("status") or "unknown"))
    subtitle = "%d round(s)" % len(rounds)
    return Diagram("timeline", "timeline", "Research timeline", subtitle,
                   _svg(width, height, "Research timeline", subtitle, body,
                        "Run %s · rounds and retrieved-record counts" % _short(task_id or "—", 48)),
                   width, height, labels)


def claim_graph(report: Mapping[str, Any], task_id: str = "") -> Diagram:
    claims = list(report.get("claim_source_map") or [])[:8]
    sources = list(report.get("sources") or [])[:6]
    width, height = 900, 120 + 36 * max(len(claims), len(sources))
    body: List[str] = []
    labels: List[str] = []
    src_y = {str(row.get("number")): 74 + i * 36 for i, row in enumerate(sources)}
    for index, claim in enumerate(claims):
        y = 74 + index * 36
        body.append('<rect x="16" y="%d" width="260" height="24" rx="4" fill="%s" stroke="%s"/>'
                    % (y - 14, SURFACE_2, BORDER))
        body.append('<text x="24" y="%d" fill="%s" font-family="%s" font-size="%d">%s</text>'
                    % (y + 2, TEXT, FONT, FONT_LABEL,
                       _esc(_short(claim.get("text") or claim.get("claim_id"), 44))))
        number = str(claim.get("source_number") or "")
        if number in src_y:
            body.append('<path d="M276 %d C360 %d, 470 %d, %d %d" fill="none" stroke="%s" stroke-width="1"/>'
                        % (y - 2, y - 2, src_y[number], 520, src_y[number], BORDER))
        labels.append("Claim %s from source %s" % (claim.get("claim_id"), number))
    for number, y in src_y.items():
        row = next((r for r in sources if str(r.get("number")) == number), {})
        body.append('<rect x="520" y="%d" width="360" height="24" rx="4" fill="%s" stroke="%s"/>'
                    % (y - 14, SURFACE_2, BORDER))
        body.append('<text x="528" y="%d" fill="%s" font-family="%s" font-size="%d">[%s] %s</text>'
                    % (y + 2, TEXT, FONT, FONT_LABEL, _esc(number),
                       _esc(_short(row.get("title") or "source", 58))))
    subtitle = "%d claim(s) → %d source(s)" % (len(claims), len(sources))
    return Diagram("claim_graph", "graph", "Claim → source map", subtitle,
                   _svg(width, height, "Claim → source map", subtitle, body,
                        "Run %s · each edge is a claim's cited source" % _short(task_id or "—", 48)),
                   width, height, labels)


def select(report: Mapping[str, Any], state: Mapping[str, Any] | None = None,
           pipeline: Mapping[str, Any] | None = None, cap: int = 4) -> List[Dict[str, Any]]:
    """Choose diagram types from the data, not from a fixed template."""
    report = report if isinstance(report, Mapping) else {}
    state = state if isinstance(state, Mapping) else {}
    pipeline = pipeline if isinstance(pipeline, Mapping) else {}
    task_id = str(report.get("task_id") or state.get("task_id") or "")
    chosen: List[Diagram] = []
    if pipeline:
        chosen.append(pipeline_diagram(pipeline, task_id))
    rounds = sum(len((sub or {}).get("rounds") or [])
                 for sub in (state.get("sub_questions") or []))
    if rounds >= 2:
        chosen.append(timeline_diagram(state, task_id))
    sources = list(report.get("sources") or [])
    adapters = {str(row.get("retrieved_by") or "") for row in sources if row.get("retrieved_by")}
    if len(sources) >= 2 and len(adapters) >= 2:
        chosen.append(evidence_diagram(sources, task_id))
    if report.get("claim_source_map"):
        chosen.append(claim_graph(report, task_id))
    # Stable, data-first order: pipeline, timeline, evidence, graph.
    return [row.as_dict() for row in chosen[: max(0, int(cap))]]


def markdown_figures(diagrams: Iterable[Mapping[str, Any]]) -> str:
    """Inline SVG figures for a saved Markdown document.

    The SVG carries its own title/subtitle/labels, so the figure remains
    self-contained without a caption in another file.
    """
    lines: List[str] = []
    for row in diagrams or []:
        title = str(row.get("title") or "Diagram")
        svg = str(row.get("svg") or "")
        if not svg:
            continue
        lines.append("### Figure: " + title)
        lines.append("")
        lines.append(svg)
        lines.append("")
    return "\n".join(lines)
