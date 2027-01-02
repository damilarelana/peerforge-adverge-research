#!/usr/bin/env python3
"""PART 479: what the next step is shown of the earlier steps' own reports.

The mode's whole claim is that a later harness improves on an earlier one. It
cannot do that from a commit SHA alone: the earlier harness's *reasoning* — the
edge cases it found, the approach it rejected, the part it could not finish —
lived only in `message.txt` under `tasks/`, which is gitignored and therefore
invisible to a step that is told to inspect the worktree.

The fix is not an append-only transcript. PART 140 records why that fails at
length (prompt `O(T)`, cumulative tokens `O(T²)`, context corruption), and the
chain's contract caps its own render at 8 KiB for the same reason. What is
carried is *state*: the accepted steps' own reports, redacted, chronological,
bounded to `prior_outputs_max_chars` with the oldest dropped first, and every
carried step named in the step record so a reader can tell what the model saw.

These tests prove the four properties that make that true rather than claimed:

* the second step's prompt really contains the first step's message;
* `off` really removes it (the pre-479 behaviour is still reachable);
* the budget really bites, and the record says so;
* a secret in an earlier message is not re-broadcast into the next prompt.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


REPO_ROOT = _repo_root(1)
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from adverge.runner import handoff  # noqa: E402

from test_swarm_sequential_chain import make_repo  # noqa: E402

HEADING = "What earlier steps wrote"


def _handoff(repo) -> dict:
    return json.loads((repo.path() / "seq" / "handoff.json").read_text(encoding="utf-8"))


def _record(repo, n: int, harness: str) -> dict:
    path = repo.path() / "seq" / ("step-%d-%s" % (n, harness)) / "record.json"
    return json.loads(path.read_text(encoding="utf-8"))


# ── the renderer in isolation ────────────────────────────────────────────
def test_the_block_is_chronological_and_names_each_step() -> None:
    text, truncated, used = handoff.render_prior_outputs([
        {"n": 1, "harness": "hermes", "decision": "accepted",
         "commit": "a" * 40, "message": "first finding"},
        {"n": 2, "harness": "omp", "decision": "accepted",
         "commit": "b" * 40, "message": "second finding"},
    ])
    assert not truncated
    assert used == len(text)
    assert text.index("first finding") < text.index("second finding")
    assert "### Step 1 — hermes (accepted, aaaaaaaaaaaa)" in text
    assert "### Step 2 — omp (accepted, bbbbbbbbbbbb)" in text


def test_the_budget_drops_the_oldest_output_not_the_newest() -> None:
    entries = [{"n": n, "harness": "h", "decision": "accepted", "commit": "",
                "message": "message-%d %s" % (n, "x" * 200)}
               for n in (1, 2, 3)]
    text, truncated, used = handoff.render_prior_outputs(entries, cap=320)
    assert truncated, "three 200-char messages cannot fit in 320 chars"
    assert used <= 320
    assert "message-3" in text, "the newest output is the one kept"
    assert "message-1" not in text, "the oldest output is the one dropped"
    # Since PART 480 the oldest is not "omitted": it is carried as one state
    # line, so the property is that it is represented without its body.
    assert "- step 1" in text, "the oldest step is represented by its state line"


def test_one_output_larger_than_the_whole_budget_is_cut_not_dropped() -> None:
    text, truncated, used = handoff.render_prior_outputs(
        [{"n": 1, "harness": "hermes", "decision": "accepted", "commit": "",
          "message": "y" * 5000}], cap=400)
    assert truncated
    assert used <= 400
    # The head is kept and marked; since PART 480 the mark carries the record
    # path, so the ellipsis is no longer the last character.
    assert "yyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyy" in text, "the head of the message is kept"
    assert "\u2026" in text
    assert "the whole report is at" in text
    assert "### Step 1 — hermes" in text


def test_an_empty_chain_says_so_instead_of_rendering_nothing() -> None:
    text, truncated, used = handoff.render_prior_outputs([])
    assert text == handoff.PRIOR_OUTPUTS_NONE
    assert not truncated and used == 0


def test_a_secret_in_an_earlier_message_is_redacted_before_it_is_rebroadcast() -> None:
    text, _truncated, _used = handoff.render_prior_outputs([
        {"n": 1, "harness": "hermes", "decision": "accepted", "commit": "",
         "message": "I set the key to sk-abcdefghijklmnopqrstuvwx and it worked"},
    ])
    assert "sk-abcdefghijklmnopqrstuvwx" not in text
    assert "[REDACTED]" in text


# ── the chain end to end ─────────────────────────────────────────────────
def test_the_second_step_is_shown_the_first_steps_own_report(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, scenarios={"hermes": {"append": ["DONE"]},
                                          "omp": {"append": ["DONE"]}})
    result = repo.run(sequence=["hermes", "omp"])
    assert result["status"] in {"completed", "no_lift", "no_improvement"}, result
    second = repo.prompt("omp")
    assert HEADING in second, second[-2000:]
    assert "changed work.txt for hermes" in second
    # The first step is the chain's start: it has no earlier report to carry.
    assert "changed work.txt for omp" not in repo.prompt("hermes")


def test_the_step_record_names_what_it_was_shown(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, scenarios={"hermes": {"append": ["DONE"]},
                                          "omp": {"append": ["DONE"]}})
    repo.run(sequence=["hermes", "omp"])
    assert _record(repo, 1, "hermes")["prior_outputs"] == {
        "steps": [], "chars": 0, "truncated": False, "mode": "accepted",
        "tiers": {}}
    carried = _record(repo, 2, "omp")["prior_outputs"]
    assert carried["steps"] == [1]
    assert carried["mode"] == "accepted"
    assert carried["truncated"] is False
    assert carried["chars"] > 0
    # PART 480: the record states which rung each carried report was reduced to.
    assert carried["tiers"] == {"1": "verbatim"}, carried["tiers"]


def test_off_restores_the_metadata_only_handoff(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, scenarios={"hermes": {"append": ["DONE"]},
                                          "omp": {"append": ["DONE"]}})
    repo.run(sequence=["hermes", "omp"],
             modes={"prior_outputs": "off"})
    second = repo.prompt("omp")
    assert HEADING in second
    assert "No earlier step wrote an output" in second
    assert "changed work.txt for hermes" not in second
    assert _record(repo, 2, "omp")["prior_outputs"]["mode"] == "off"


def test_the_budget_is_honoured_and_recorded(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, scenarios={"hermes": {"append": ["DONE"]},
                                          "omp": {"append": ["DONE"]}})
    repo.run(sequence=["hermes", "omp"],
             modes={"prior_outputs_max_chars": 40})
    carried = _record(repo, 2, "omp")["prior_outputs"]
    assert carried["truncated"] is True
    assert carried["chars"] <= 40


def test_an_unknown_prior_outputs_mode_is_refused_by_name(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    result = repo.run(sequence=["hermes", "omp"],
                      modes={"prior_outputs": "transcript"})
    assert result["status"] == "failed"
    assert result["code"] == "E_SEQ_BAD_CONFIG"
    assert "prior_outputs" in result["error"]["message"]


def test_a_non_positive_budget_is_refused_by_name(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    result = repo.run(sequence=["hermes", "omp"],
                      modes={"prior_outputs_max_chars": 0})
    assert result["status"] == "failed"
    assert result["code"] == "E_SEQ_BAD_CONFIG"
    assert "prior_outputs_max_chars" in result["error"]["message"]


def test_latest_carries_one_output_even_when_the_earlier_step_was_rejected(
        tmp_path: Path) -> None:
    """`latest` is for a chain that wants the immediately preceding attempt."""
    repo = make_repo(tmp_path, scenarios={
        "hermes": {"message": "hermes broke the build", "append": ["BREAK"]},
        "omp": {"message": "omp fixed it"},
    })
    repo.run(sequence=["hermes", "omp"], modes={"prior_outputs": "latest"})
    second = repo.prompt("omp")
    assert "hermes broke the build" in second
    assert _handoff(repo)["steps"][1]["prior_outputs"]["steps"] == [1]


@pytest.mark.parametrize("cap", [1, 10, 60])
def test_the_rendered_block_never_exceeds_its_budget(tmp_path: Path, cap: int) -> None:
    text, _truncated, used = handoff.render_prior_outputs(
        [{"n": 1, "harness": "h", "decision": "accepted", "commit": "",
          "message": "z" * 1000}], cap=cap)
    assert used <= cap
    assert len(text) <= cap + 200, "only the omission note may exceed the budget"
