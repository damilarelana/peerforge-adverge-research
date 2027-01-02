"""PART 476 — the final answer is read, and the run cell is measured.

Two defects found by driving the shipped console on 2026-12-02:

* the final-output dialog printed the raw `.md` file whenever the payload
  carried `markdown`, which is every run that wrote a report. The structured
  renderer — one paragraph per section, each `[n]` a claim chip that opens the
  evidence — was therefore unreachable, and the answer arrived as `# ` headings
  and `_…_` emphasis inside a monospace block;
* the persistent `run:` cell in the status strip was a static `run: idle` in
  `index.html`. It kept saying idle while the pipeline ran, while the strip's own
  tooltip promised it was read from a record.

The dialog now leads with the structured answer and keeps the file behind a
closed "Markdown source" disclosure; the strip is painted from the research
status route and from the workbench's live frames, with no second stream.

These are source-level assertions plus one node harness invocation where the
module is loadable; the live behaviour is verified in the browser (PART 476 §3).
"""
from pathlib import Path

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


FRONTEND = _repo_root(1) / "development" / "code" / "gui" / "frontend"


def _read(name):
    return (FRONTEND / name).read_text(encoding="utf-8")


def test_the_structured_answer_is_rendered_before_the_markdown_file():
    workbench = _read("research-workbench.js")
    sections_at = workbench.index("} else if ((synth.sections || []).length) {")
    markdown_at = workbench.index("} else if (markdown) {", sections_at)
    assert sections_at < markdown_at, "the markdown branch must stay the fallback"
    branch = workbench[sections_at:markdown_at]
    assert "renderFinalText(body, synth);" in branch
    assert "pf-final-source" in branch and "pf-final-markdown" in branch


def test_the_file_is_kept_one_click_away_not_dropped():
    workbench = _read("research-workbench.js")
    assert "markdown_source" in workbench
    css = _read("density.css")
    assert ".pf-final-source" in css and ".pf-final-source-summary" in css
    # Closed by default: the disclosure is a <details>, never an [open] element.
    assert "[open] .pf-final-source-summary" in css


def test_a_run_still_saves_and_prints_its_markdown():
    workbench = _read("research-workbench.js")
    for token in ("Download .md", "Print / PDF", "finalMarkdown", "printFinal"):
        assert token in workbench, token


def test_the_run_cell_is_painted_from_the_status_route():
    shell = _read("shell.js")
    assert "Shell.prototype.paintRunState" in shell
    assert 'self.paintRunState(unwrap(status));' in shell
    assert '"pf:run-state"' in shell
    # The value is not left as the literal the markup ships with.
    assert 'node.textContent = tr("status.run", "run")' in shell


def test_the_run_cell_is_painted_on_every_destination():
    """A cell that is only painted on `research` keeps the previous word.

    Navigating to Settings after a run finished left `run: running` beside a
    record that said `completed`. The status route is asked for on every
    destination, and its failure paints `unknown` instead of the old value.
    """
    shell = _read("shell.js")
    start = shell.index("Shell.prototype.loadContext")
    end = shell.index("Shell.prototype.refresh", start)
    body = shell[start:end]
    assert 'self.getJSON("/api/v3/research/status")' in body
    assert "self.paintRunState({ unreadable: true })" in body
    # The status call is pushed at the top of the destination-agnostic part of
    # loadContext; if it sat inside a `destination === "research"` branch it
    # would be gated by it, which is the defect this guards.
    assert (body.index('self.getJSON("/api/v3/research/status")')
            < body.index('if (destination === "research")')), (
        "the run cell must not be painted only after a research-only branch")


def test_an_unreadable_status_record_is_not_a_stale_word():
    shell = _read("shell.js")
    start = shell.index("Shell.prototype.paintRunState")
    body = shell[start:start + 1600]
    assert 'body.unreadable ? "unknown"' in body
    assert 'if (!word) { word = "unknown"; }' in body
    assert "the status route did not answer" in body


def test_every_phase_the_engine_reports_maps_to_a_word():
    shell = _read("shell.js")
    for phase in ("planning", "searching", "acquiring", "assessing", "binding",
                  "reporting", "queued", "completed", "aborted", "stopped",
                  "halted", "error", "failed"):
        assert "%s:" % phase in shell, phase


def test_the_markup_no_longer_claims_a_launcher_record():
    index = _read("index.html")
    assert "launcher record" not in index
    assert "read from the research status route" in index


def test_the_workbench_publishes_the_phase_it_receives():
    workbench = _read("research-workbench.js")
    assert "function announceRunState" in workbench
    assert "announceRunState(state);" in workbench


def test_the_new_copy_exists_in_both_locales():
    i18n = _read("i18n.js")
    assert i18n.count('"status.running"') == 2
    assert i18n.count('"status.unknown"') == 2
    assert i18n.count('"research.workbench.markdown_source"') == 2
