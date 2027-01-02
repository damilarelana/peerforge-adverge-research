"""Program-discovery task handoff for the AutoSim broker.

The broker owns the search and viewer. This module turns a completed broker
run into an ordinary task directory the existing final-output reader can open:
``result.json`` plus ``final/stage_output.md``. The report carries a normal
Markdown link to the AutoSim viewer; the app opens that link in a separate
window rather than framing the cross-origin viewer.

It deliberately does not read AutoSim internals or execute candidates. It only
uses the broker's public status/viewer API and, when available, the run's
``summary.md`` beside its KB.
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

SCHEMA = "adverge-autosim-task/1"


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _task_id() -> str:
    return "autosim-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())


def _summary(kb: Path) -> str:
    """The run summary beside the KB, if AutoSim wrote one."""
    for name in ("summary.md", "summary.txt"):
        path = kb.parent / name
        if path.is_file():
            try:
                return path.read_text(encoding="utf-8", errors="replace").strip()
            except OSError:
                return ""
    return ""


def build_report(*, dataset: str, status: str, kb: Path | str,
                 viewer_url: str = "", summary: str = "",
                 log_tail: str = "") -> str:
    """A plain Markdown report safe for the existing final-output renderer."""
    lines = ["# Program discovery", ""]
    lines.append("Dataset: `%s`" % dataset)
    lines.append("Status: **%s**" % status)
    if viewer_url:
        lines += ["", "[Open the full AutoSim viewer](%s)" % viewer_url,
                  "", "The viewer opens in a separate window; it is not embedded in this report."]
    if summary:
        lines += ["", "## AutoSim summary", "", summary]
    if log_tail:
        lines += ["", "## Last run output", "", "```text", log_tail[-3000:], "```"]
    lines += ["", "This report is a hand-off. The AutoSim viewer owns the version tree, rollouts, residuals and math-to-code detail."]
    return "\n".join(lines).rstrip() + "\n"


def build_report_record(*, dataset: str, status: str, viewer_url: str = "",
                        summary: str = "") -> Dict[str, Any]:
    """The `report.json` the console's final-output reader renders.

    The reader shows `synthesis.sections[].paragraphs[].text` and auto-links a
    safe http(s) URL in it, so the viewer link is clickable in the console (a
    separate window, not the sandboxed frame). `external_handoff` tells the read
    route that this document is an external engine's hand-off, not a grounded
    research answer: the direct-answer floor must not spend a model call on it.
    """
    paragraphs: List[Dict[str, str]] = [
        {"text": "Dataset: `%s` · status: **%s**." % (dataset, status)},
    ]
    if viewer_url:
        paragraphs.append({
            "text": "Open the full AutoSim viewer: %s — it opens in a separate "
                    "window and is not embedded in this report." % viewer_url,
        })
    sections: List[Dict[str, Any]] = [
        {"heading": "Program discovery", "paragraphs": paragraphs},
    ]
    if summary:
        sections.append({"heading": "AutoSim summary",
                         "paragraphs": [{"text": summary}]})
    sections.append({
        "heading": "Where the detail lives",
        "paragraphs": [{"text": "This task is a hand-off. The AutoSim viewer "
                                "owns the version tree, rollouts, residuals and "
                                "math-to-code detail."}],
    })
    return {
        "question": "Program discovery — %s" % dataset,
        "phase": "done",
        "synthesis": {"sections": sections, "uncertainties": []},
        "markdown": build_report(dataset=dataset, status=status, kb="",
                                 viewer_url=viewer_url, summary=summary),
        "counts": {"claims": 0, "sources": 0},
        "external_handoff": True,
        "engine": "autosim",
        "viewer_url": viewer_url or None,
    }


def write_task(tasks_root: Path | str, task_id: str, report: str, *,
               dataset: str, kb: Path | str, viewer_url: str = "",
               status: str = "completed", summary: str = "") -> Path:
    """Write a new task directory; never replace an existing task.

    Two readers, one task:

    * `final/stage_output.md` + `result.json` is the mode shape the CLI handoff
      and the efficiency receipt already read;
    * `report.json` is what the console's final-output modal renders, so a
      completed AutoSim run is readable in the Library rather than only on disk.
    """
    root = Path(tasks_root).expanduser()
    task = root / task_id
    if task.exists():
        raise FileExistsError(str(task))
    (task / "final").mkdir(parents=True)
    (task / "final" / "stage_output.md").write_text(report, encoding="utf-8")
    (task / "report.json").write_text(json.dumps(
        build_report_record(dataset=dataset, status=status,
                            viewer_url=viewer_url, summary=summary),
        indent=2, sort_keys=True) + "\n", encoding="utf-8")
    now = _utc()
    result = {
        "task_id": task_id,
        "mode": "autosim",
        "status": status,
        "exit_code": 0 if status == "completed" else 1,
        "final_output": "final/stage_output.md",
        "task_dir": str(task),
        "started_at": now,
        "finished_at": now,
        "error": None,
        "schema_version": 1,
    }
    (task / "result.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                                      encoding="utf-8")
    (task / "autosim.json").write_text(json.dumps({
        "schema": SCHEMA, "task_id": task_id, "dataset": dataset,
        "kb": str(kb), "viewer_url": viewer_url or None, "status": status,
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return task


def run_discovery(client: Any, tasks_root: Path | str, *,
                  app: Path | str, dataset: str, iterations: int = 2,
                  task_id: Optional[str] = None, timeout: float = 1800.0,
                  with_viewer: bool = True) -> Dict[str, Any]:
    """Start one broker run, wait, warm the viewer, and write the task."""
    status, health = client.health()
    if status != 200 or not health.get("ready"):
        raise RuntimeError("AutoSim broker is not ready")
    status, started = client.run(app, dataset, iterations=iterations)
    if status not in (200, 201):
        raise RuntimeError("broker refused the run: %s" % (started.get("error") or status))
    run_id = started["id"]
    deadline = time.monotonic() + max(1.0, float(timeout))
    row: Mapping[str, Any] = started
    while time.monotonic() < deadline:
        status, row = client.status(run_id)
        if status == 200 and row.get("status") in ("completed", "failed"):
            break
        time.sleep(1.0)
    else:
        raise TimeoutError("AutoSim run %s did not finish" % run_id)
    kb = Path(row.get("kb") or "")
    viewer_url = ""
    if with_viewer and row.get("status") == "completed" and kb.exists():
        status, viewed = client.viewer(kb)
        if status == 200:
            viewer_url = viewed.get("url") or ""
    report = build_report(dataset=dataset, status=row.get("status", "unknown"),
                          kb=kb, viewer_url=viewer_url,
                          summary=_summary(kb) if kb.exists() else "",
                          log_tail=row.get("log_tail", ""))
    ident = task_id or _task_id()
    task = write_task(tasks_root, ident, report, dataset=dataset, kb=kb,
                      viewer_url=viewer_url, status=row.get("status", "unknown"),
                      summary=_summary(kb) if kb.exists() else "")
    return {"task_id": ident, "task_dir": str(task), "run_id": run_id,
            "viewer_url": viewer_url or None, "status": row.get("status")}
