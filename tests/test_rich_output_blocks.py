"""Rich final-output blocks: charts, stat cards, timelines and diagrams.

The live specification names formatting, diagram and chart patterns. These
blocks are parsed from the fences a model emits and rendered by the document
engine and the console reader. The assertions run the shipped
`pf-doc-style.js` through Node, so they test the bytes the product loads.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest


def _repo_root() -> Path:
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "pytest.ini").is_file() and (_candidate / "tests").is_dir():
            return _candidate
    return _file.parents[1]


ROOT = _repo_root()
MODULE = ROOT / "gui" / "frontend" / "pf-doc-style.js"
READER = ROOT / "gui" / "frontend" / "research-workbench.js"
MERMAID = ROOT / "gui" / "frontend" / "vendor" / "mermaid.min.js"
INDEX = ROOT / "gui" / "frontend" / "index.html"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(not NODE or not MODULE.is_file(),
                                reason="Node or pf-doc-style.js is unavailable")


SCRIPT = r"""
const fs = require("fs");
const vm = require("vm");
const sandbox = { console, JSON, Math, Date, String, Number, Boolean, Array,
  Object, RegExp, isFinite, encodeURIComponent, decodeURIComponent };
sandbox.globalThis = sandbox; sandbox.global = sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), sandbox);
const M = sandbox.PFDocStyle;
const fence = (lang, body) => "```" + lang + "\n" + body + "\n```\n";
const md = [
  "# Results",
  "> [!note] Read the units first",
  fence("chart", JSON.stringify({type: "bar", title: "Hit rate",
    labels: ["base", "tuned"],
    series: [{name: "hit@5", values: [62, 81]},
             {name: "found@50", values: [74, 90]}]})),
  fence("stats", JSON.stringify([{label: "Recall", value: "81%", note: "hit@5"}])),
  fence("timeline", JSON.stringify([{when: "Week 1", title: "Gather"}])),
  fence("mermaid", "flowchart LR\nA[Prompt] --> B[Synthesis]"),
  fence("chart", "{not json"),
  fence("math", "\\frac{1}{2}"),
].join("\n");
const blocks = M.markdownBlocks(md);
const doc = M.buildDocument({title: "t", blocks, format: "pdf", style: "generic"});
const chart = M.normalizeChart({type: "area", labels: ["a", "b"],
  series: [{name: "s", values: [1, 3]}]});
console.log(JSON.stringify({
  types: blocks.map(b => b.type),
  hasSvg: /doc-chart-svg/.test(doc.html),
  hasStats: /doc-stats/.test(doc.html),
  hasTimeline: /doc-timeline/.test(doc.html),
  hasMermaidSource: /doc-mermaid/.test(doc.html),
  malformedKeptAsCode: blocks.filter(b => b.type === "code").length,
  mathStillTyped: blocks.some(b => b.type === "math"),
  svg: M.chartSvg(chart)
}));
"""


def _run() -> dict:
    proc = subprocess.run([NODE, "-e", SCRIPT, str(MODULE)],
                          capture_output=True, text=True, timeout=120, check=False)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@pytest.fixture(scope="module")
def result():
    return _run()


def test_each_fence_becomes_its_block(result):
    assert result["types"][:6] == ["heading", "callout", "chart", "stats",
                                   "timeline", "mermaid"]
    assert result["mathStillTyped"] is True


def test_a_malformed_fence_keeps_its_source(result):
    assert result["malformedKeptAsCode"] == 1


def test_the_document_renders_every_block(result):
    assert result["hasSvg"] and result["hasStats"]
    assert result["hasTimeline"] and result["hasMermaidSource"]


def test_chart_svg_is_self_contained_and_safe(result):
    svg = result["svg"]
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    for forbidden in ("<script", "javascript:", "onload", "<foreignObject"):
        assert forbidden not in svg


def test_the_reader_ships_the_renderers_and_the_vendored_diagram_engine():
    reader = READER.read_text(encoding="utf-8")
    for token in ("renderFinalMermaid", "renderFinalChart", "pf-final-stats",
                  "pf-final-timeline", "mermaid.run", "vendor/mermaid.min.js"):
        assert token in reader, token
    assert MERMAID.is_file() and MERMAID.stat().st_size > 1_000_000
    assert (ROOT / "gui" / "frontend" / "vendor" / "mermaid.NOTICE").is_file()


def test_the_console_policy_allows_the_svg_style_but_not_inline_script():
    page = INDEX.read_text(encoding="utf-8")
    assert "style-src 'self' 'unsafe-inline'" in page
    assert "script-src 'self'" in page
    server = (ROOT / "gui" / "backend" / "main.py").read_text(encoding="utf-8")
    assert "is_console" in server
