"""The Runs hub card reads the record `/api/v3/runs/status` actually returns.

A compact run record carries `status`, `rounds`, `mode`, `agent_count` and the
task id. It does not carry `phase` or `round` (live-run fields). Reading those
unconditionally printed "Phase cannot read run.phase, round cannot read
run.round" on a readable last run. The card now names the facts that exist.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
HUB = ROOT / "gui/frontend/hub.js"

SCRIPT = """
const hub = require(process.argv[1]);
const cases = [
  {task_id: "t-compact", status: "no_improvement", mode: "swarm_sequential",
   rounds: 0, agent_count: 2, cost_usd: 0.01},
  {task_id: "t-failed", status: "failed", stop_reason: "budget",
   mode: "swarm_solo", rounds: 1, agent_count: 1}
];
const out = cases.map(function (run) {
  return hub.nextAction("runs", {last_run: run}) || {};
});
process.stdout.write(JSON.stringify(out));
"""


def _cards() -> list[dict]:
    proc = subprocess.run(["node", "-e", SCRIPT, str(HUB)],
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr[-800:]
    return json.loads(proc.stdout)


def test_a_compact_run_card_names_the_fields_it_has() -> None:
    card = _cards()[0]
    text = card["headline"] + " " + card["detail"]
    assert "cannot read" not in text
    assert "no improvement" in card["headline"]
    assert "swarm_sequential" in card["detail"]
    assert "t-compact" in card["detail"]
    assert "2 agents" in card["detail"]


def test_a_failed_run_without_a_phase_still_reads() -> None:
    card = _cards()[1]
    text = card["headline"] + " " + card["detail"]
    assert "cannot read" not in text
    assert "stopped" in card["headline"].lower()
    assert "budget" in card["detail"].lower()
