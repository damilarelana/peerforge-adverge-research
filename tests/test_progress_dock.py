"""The lower-left page-aware progress dock and the self-hosted UI assets.

Pure behaviour is exercised through Node against progress-dock.js itself; the
asset tests pin the local font loading, the index wiring and the CSS tokens so
the dock and the Magnitude-derived theme cannot silently fall back to a remote
resource or a missing class.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from adverge.paths import app_root

ROOT = app_root()
FRONTEND = ROOT / "gui/frontend"
DOCK = FRONTEND / "progress-dock.js"

NODE_PROGRAM = r"""
const dock = require(process.argv[1]);
const pipeline = {
  running: true,
  phase: "running",
  stages: [
    { id: "prompt", label: "Prompt", status: "complete" },
    { id: "literature_review", label: "Literature review", status: "running" },
    { id: "report", label: "Report", status: "inactive" }
  ]
};
const live = dock.summarizePipeline(pipeline, "research");
const done = dock.summarizePipeline({
  running: false,
  phase: "completed",
  stages: [
    { id: "prompt", label: "Prompt", status: "complete" },
    { id: "report", label: "Report", status: "complete" }
  ]
}, "research");
const failed = dock.summarizePipeline({
  running: false,
  phase: "failed",
  stages: [
    { id: "prompt", label: "Prompt", status: "complete" },
    { id: "refutation", label: "Refutation", status: "failed" }
  ]
}, "research");
const idle = dock.summarizePipeline({ phase: "absent", stages: [] }, "research");
const reports = {
  "panel:research": live,
  "panel:runs": dock.summarizePipeline(pipeline, "runs"),
  "panel:sources": { title: "Curated sources", detail: "Uploading 1 of 2",
                     value: "1/2", percent: 50, state: "live", stages: null }
};
const starting = dock.chooseReport(
  { destination: "research", panel: "research", drilldown: "" },
  { "panel:research": done },
  { phase: "starting", running: true, done: 0, total: 0 }
);
const chose = {
  research: dock.chooseReport({ destination: "research", panel: "research" }, reports, null),
  sources: dock.chooseReport({ destination: "research", panel: "sources" }, reports, null),
  runs: dock.chooseReport({ destination: "runs", panel: "pipeline-status" }, reports, null),
  library: dock.chooseReport({ destination: "library", panel: "docs" }, reports, null)
};
const baseline = dock.baselineFor({ destination: "library", panel: "docs" });
const fromItems = dock.pipelineFromEvent({
  state: { payload: { items: [{ pipeline: { running: true, stages: pipeline.stages } }] } }
});
const fromDirect = dock.pipelineFromEvent({ state: { pipeline: pipeline } });
process.stdout.write(JSON.stringify({
  live, done, failed, idle,
  research: chose.research,
  sources: chose.sources,
  runs: chose.runs,
  library: chose.library,
  starting,
  baseline,
  fromItemsRunning: fromItems && fromItems.running === true,
  fromDirectRunning: fromDirect && fromDirect.running === true
}));
"""


def _dock_summary() -> dict:
    proc = subprocess.run(
        ["node", "-e", NODE_PROGRAM, str(DOCK)],
        cwd=ROOT, capture_output=True, text=True, timeout=30,
    )
    assert proc.returncode == 0, proc.stderr[-1200:]
    return json.loads(proc.stdout)


def test_pipeline_summary_reports_live_stages_and_status():
    out = _dock_summary()
    live = out["live"]
    assert live["state"] == "live"
    assert live["done"] == 1 and live["total"] == 3
    assert live["value"] == "1/3"
    assert "Literature review" in live["detail"]
    assert "running" in live["detail"]
    assert [row["status"] for row in live["stages"]] == ["complete", "running", "inactive"]
    assert live["valueText"] == "1 of 3 stages complete"


def test_pipeline_summary_handles_complete_failed_and_empty():
    out = _dock_summary()
    assert out["done"]["state"] == "ok"
    assert out["done"]["detail"] == "2 of 2 stages complete"
    assert out["failed"]["state"] == "bad"
    assert "Refutation" in out["failed"]["detail"]
    assert out["idle"]["state"] == "idle"
    assert out["idle"]["detail"] == "No active run"


def test_the_dock_is_page_and_view_aware():
    out = _dock_summary()
    assert out["research"]["title"] == "Research pipeline"
    assert out["sources"]["title"] == "Curated sources"
    assert out["runs"]["title"] == "Run pipeline"
    assert out["library"] is None
    assert out["baseline"]["title"] == "Library · docs"
    assert out["baseline"]["detail"] == "No active task"


def test_starting_activity_wins_until_the_pipeline_is_live():
    out = _dock_summary()
    assert out["starting"]["state"] == "live"
    assert out["starting"]["detail"] == "Starting run"
    # A live pipeline report wins over the transient starting activity.
    assert out["research"]["state"] == "live"
    assert "Literature review" in out["research"]["detail"]


def test_pipeline_events_accept_both_status_shapes():
    out = _dock_summary()
    assert out["fromItemsRunning"] is True
    assert out["fromDirectRunning"] is True


def test_index_loads_fonts_and_progress_dock_before_boot():
    html = (FRONTEND / "index.html").read_text(encoding="utf-8")
    assert html.index('href="fonts.css"') < html.index('href="theme.css"')
    assert '<script src="progress-dock.js"></script>' in html
    assert html.index("progress-dock.js") < html.index("boot.js")
    assert "pf-ask-controls" in html and "pf-ask-actions" in html
    assert 'class="pf-ask-submit pf-btn pf-btn-primary"' in html
    assert 'class="pf-ask-stop pf-btn pf-btn-outline"' in html
    assert 'class="pf-ask-inject pf-btn pf-btn-secondary"' in html


def test_fonts_are_self_hosted_local_files_with_a_license():
    css = (FRONTEND / "fonts.css").read_text(encoding="utf-8")
    assert "url(http" not in css and "https://" not in css
    assert "Inter Variable" in css and "Martian Mono Variable" in css
    assert 'format("woff2-variations")' in css
    for name in ("inter-latin-wght-normal.woff2",
                 "inter-latin-wght-italic.woff2",
                 "martian-mono-latin-wght-normal.woff2",
                 "OFL.txt"):
        assert (FRONTEND / "fonts" / name).is_file(), name
    assert (FRONTEND / "fonts" / "OFL.txt").read_text(encoding="utf-8").count("SIL Open Font License") >= 2


def test_theme_uses_magnitude_tokens_and_button_activity_states():
    theme = (FRONTEND / "theme.css").read_text(encoding="utf-8")
    style = (FRONTEND / "style.css").read_text(encoding="utf-8")
    for token in ("--pf-font-sans", "--pf-font-display", "--pf-radius-control"):
        assert token in theme, token
    for value in ("#0b1421", "#0f1826", "#172131", "#293548", "#38bdf8", "#0ea5e9"):
        assert value in theme and value in style, value
    assert "button:active:not(:disabled)" in theme
    assert 'button[aria-busy="true"]::before' in theme
    assert ".pf-btn-primary" in theme and ".pf-btn-outline" in theme
    assert ".pf-progress-dock" in (FRONTEND / "density.css").read_text(encoding="utf-8")


def test_user_guide_documents_theme_buttons_and_dock():
    guide = (ROOT / "docs" / "user-guide" / "index.html").read_text(encoding="utf-8")
    for needle in ("MagnitudeDev", "Inter Variable", "Martian Mono Variable",
                   "pf-btn-primary", "Progress dock", "AUTOSIM_UNAVAILABLE"):
        assert needle in guide, needle


def test_woff2_is_served_as_a_font_and_the_sw_cache_is_versioned():
    from gui.backend.main import content_type_for
    assert content_type_for("fonts/inter-latin-wght-normal.woff2") == "font/woff2"
    sw = (FRONTEND / "sw.js").read_text(encoding="utf-8")
    assert 'CACHE_VERSION = "peerforge-v2"' in sw
    assert "./progress-dock.js" in sw and "./fonts.css" in sw
