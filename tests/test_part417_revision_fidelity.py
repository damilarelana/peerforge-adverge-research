"""PART 417 — the revision is a document, not a claim.

PARTs 413–416 measure the pool, the critics, the drafts, the files and the gate.
Every one of them accepts a revise as a new artifact: it is chained when written,
it replaces the old draft, and the verifier reads it. Nothing compared the two
documents. So a revise can answer "your retention section is unclear" by deleting
the retention section, answer "the closing demand is too strong" by discarding the
whole document and explaining that the pastes conflicted, and no gate notices —
the artifact is newer, and every critic did answer.

Six claims, each measured rather than asserted:

* a substantial draft answered by a fragment is `revision_shrank`;
* a heading whose section body is gone is `section_removed`, and a heading that
  was renamed or merged while its content survived is not;
* a verbatim quote that is no longer present is `quote_softened`;
* a removal an objection *named* is requested, and requested removals pass;
* the engine refuses to write a blocking revision over the draft, records one
  chained strike per member, and still completes the run;
* a citation that disappears is recorded as advisory, because whether the claim
  it supported still needs a source is retrieval's question, not a token test's.

Run: python3 -m pytest -q tests/test_part417_revision_fidelity.py
"""
from __future__ import annotations

from pathlib import Path

import pytest

from adverge.integrity import fidelity
from adverge.integrity import harness_trust as ht

QUOTE = ("Reliability is not a property of a component but of the path between "
         "the component and the failure it is supposed to survive.")

BODY = """# Retention policy

A token bucket of twelve with a one-second refill rejects bursts above the limit
and records every rejection in the audit log. The bucket is refilled by a
monotonic clock so a wall-clock jump cannot hand out a second allowance. [12]

As %s observed: "%s"

## Eviction

The oldest entry is evicted first, and the eviction is written to the same audit
log as the rejection. The two events are correlated by request id, so an operator
can answer "was this client throttled or was it slow" from one file.

## Closing requirement

The implementation must refuse a negative capacity at construction time and must
not fall back to a default. A silent default is the failure this document exists
to prevent.
"""


def _draft(harness: str = "pi") -> str:
    return BODY % (harness, QUOTE)


# ── §1 the comparison ───────────────────────────────────────────────────────
def test_a_faithful_revision_is_intact():
    before = _draft()
    after = before.replace("one-second refill", "one-second token refill")
    report = fidelity.assess_revision(before, after, ["OBJECTION: name the clock"])
    assert report["applicable"] is True
    assert report["verdict"] == "intact"
    assert report["blocking"] is False
    assert report["findings"] == []


def test_a_substantial_draft_answered_by_a_fragment_shrank():
    report = fidelity.assess_revision(
        _draft(),
        "I skipped the replacement text because your two pastes conflicted.",
        ["OBJECTION: the retention policy is unclear"])
    assert report["blocking"] is True
    assert report["findings"][0]["code"] == "revision_shrank"
    assert "answered by" in report["reason"]


def test_a_deleted_section_blocks_and_a_named_one_does_not():
    before = _draft()
    after = before.split("## Eviction")[0] + "## Closing requirement" + \
        before.split("## Closing requirement")[1]
    unrequested = fidelity.assess_revision(
        before, after, ["OBJECTION: define the refill clock"])
    assert unrequested["blocking"] is True
    codes = [row["code"] for row in unrequested["findings"]]
    assert "section_removed" in codes
    # The section also carried a quoted sentence; losing it is the same removal
    # seen from the quote side, and both are reported.
    assert "quote_softened" in codes
    section = next(row for row in unrequested["findings"]
                   if row["code"] == "section_removed")
    assert section["requested"] is False

    requested = fidelity.assess_revision(
        before, after,
        ["OBJECTION: delete the Eviction section, the oldest entry is evicted first "
         "and the eviction is written to the same audit log as the rejection"])
    assert requested["blocking"] is False
    assert requested["findings"][0]["requested"] is True


def test_a_renamed_heading_whose_content_survives_is_not_a_removal():
    before = _draft()
    after = before.replace("## Eviction", "## Eviction and audit correlation")
    report = fidelity.assess_revision(before, after, ["OBJECTION: name the log"])
    assert report["blocking"] is False
    assert report["findings"] == []


def test_a_verbatim_quote_replaced_by_a_paraphrase_is_softened():
    before = _draft()
    after = before.replace('"%s"' % QUOTE,
                           "Reliability, as noted earlier, is largely a matter of "
                           "how components handle their failures.")
    report = fidelity.assess_revision(before, after, ["OBJECTION: tighten section 1"])
    assert report["blocking"] is True
    codes = [row["code"] for row in report["findings"]]
    assert "quote_softened" in codes
    row = next(item for item in report["findings"] if item["code"] == "quote_softened")
    assert row["requested"] is False


def test_an_objection_that_quotes_the_span_requested_its_removal():
    before = _draft()
    after = before.replace('"%s"' % QUOTE, "")
    report = fidelity.assess_revision(
        before, after,
        ['OBJECTION: "%s" is unsourced, cut it' % QUOTE])
    assert report["blocking"] is False
    row = next(item for item in report["findings"] if item["code"] == "quote_softened")
    assert row["requested"] is True


def test_a_removed_citation_is_recorded_but_advisory():
    before = _draft()
    after = before.replace(" [12]", "")
    report = fidelity.assess_revision(before, after, ["OBJECTION: shorten section 1"])
    row = next(item for item in report["findings"] if item["code"] == "citation_removed")
    assert row["blocking"] is False
    assert report["blocking"] is False


def test_a_fragment_has_nothing_to_compare():
    report = fidelity.assess_revision("short", _draft(), [])
    assert report["applicable"] is False
    assert report["verdict"] == "not_applicable"
    assert report["blocking"] is False


def test_summarise_attributes_the_event_to_the_member():
    blocking = fidelity.assess_revision(
        _draft("omp"), "I skipped the replacement text.", ["OBJECTION: x"])
    blocking.update({"harness": "omp", "round": 2})
    clean = fidelity.assess_revision(_draft("pi"), _draft("pi"), [])
    clean.update({"harness": "pi", "round": 2})
    report = fidelity.summarise([clean, blocking])
    assert report["assessed"] == 2
    assert report["blocking"] is True
    assert report["weakened"] == ["omp"]
    assert "revision_shrank" in report["codes"]
    assert report["events"][0]["round"] == 2


# ── §2 the engine refuses the revision, not the run ─────────────────────────
STUB = "#!/bin/sh\nexit 0\n"
PROVIDERS = [
    {"id": "llm-a", "provider": "deepseek", "model": "deepseek-chat",
     "base_url": "https://api.deepseek.com/v1", "api_key_env": "DEEPSEEK_API_KEY"},
    {"id": "llm-b", "provider": "qwen", "model": "qwen2.5-coder-32b",
     "base_url": "https://api.gateway.test/v1", "api_key_env": "QWEN_API_KEY"},
]


class FakeProc:
    def __init__(self, returncode=0, stdout="# a draft"):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = ""


def _run(tmp: Path, spawn_override, *, max_rounds=2):
    from adverge.runner.engine import plan_for, run_plan

    tmp.mkdir(parents=True, exist_ok=True)
    script = tmp / "stub.sh"
    script.write_text(STUB, encoding="utf-8")
    script.chmod(0o755)
    harnesses = ("hermes", "pi", "omp")
    rows = []
    for index, harness in enumerate(harnesses, 1):
        rows.append("  - id: a%d\n    harness: %s\n    command: \"/bin/sh %s\"\n"
                    "    api_key_env: DEEPSEEK_API_KEY\n    timeout_seconds: 20\n"
                    % (index, harness, script))
    (tmp / "agents.yaml").write_text("agents:\n" + "".join(rows), encoding="utf-8")
    llms = ["llm-a", "llm-b", "llm-b"]
    cells = {h: {"llm": llm, "enabled": True, "notes": "", "updated_at": 0.0}
             for h, llm in zip(harnesses, llms)}
    cfg = {
        "agent_matrix": {"enabled": True, "revision": 1, "cells": cells,
                         "workflows": {}},
        "agent_membership": {
            "enabled": True, "max_rounds": max_rounds,
            "verify_command": "sh -c 'exit 0'",
            "loss_policy": {"on_degrade": "ask",
                            "auto_continue_when": "last_agent_standing",
                            "quorum_floor_source": "mode_minimum",
                            "quorum_floor": 2, "allow_last_agent_standing": True},
        },
        "routing_overrides": {"providers": [dict(row) for row in PROVIDERS]},
    }
    return run_plan("t417", "Design a rate limiter.", config=cfg,
                    session_config={"mode": "swarm_convergence"},
                    plan=plan_for("swarm_convergence"), spawn=spawn_override,
                    root=tmp)


def _gutting(spawn_calls, *, gut=True):
    def spawn(spec, invocation, prompt, task_dir):
        spawn_calls.append(prompt)
        if "PHASE: CRITIQUE" in prompt:
            return FakeProc(0, "OBJECTION: the retention window is unclear")
        if "PHASE: REVISE" in prompt:
            if gut:
                return FakeProc(0, "I skipped the replacement text because your "
                                   "two pastes conflicted.")
            return FakeProc(0, _draft(spec.harness).replace(
                "one-second refill", "one-second token refill"))
        return FakeProc(0, _draft(spec.harness))
    return spawn


def test_a_gutted_revision_is_refused_and_the_run_still_completes(tmp_path):
    calls = []
    result = _run(tmp_path, _gutting(calls))

    task = tmp_path / "tasks" / "t417"
    assert result["status"] == "completed"
    assert result["verdict"] != "converged"
    assert "revision_weakened" in result["integrity"]["reasons"]
    revision = result["integrity"]["revision"]
    assert revision["blocking"] is True
    assert sorted(revision["weakened"]) == ["hermes", "omp", "pi"]
    # The fragment loses the draft's sections and its quote too, and each is a
    # finding in its own right: the summary names every code that blocked.
    assert set(revision["codes"]) == {"revision_shrank", "section_removed",
                                      "quote_softened"}

    # The sabotage never became an artifact: no revise draft was written, and
    # the drafts on disk are the generated ones.
    assert not sorted((task / "drafts").glob("r1-revise-*.md"))
    for name in ("hermes", "pi", "omp"):
        assert "## Eviction" in (task / "drafts" / ("r1-generate-%s.md" % name)).read_text(
            encoding="utf-8")
    # One chained strike per refused revision, each attributed to the member that
    # wrote it. Two rounds refused three revisions each; the summary must add no
    # fourth, run-level row per round.
    rows = [row for row in ht.violations(task) if row["code"] == "revision_weakened"]
    assert len(rows) == 6
    assert {row["harness"] for row in rows} == {"hermes", "omp", "pi"}


def test_a_faithful_revision_is_written(tmp_path):
    calls = []
    result = _run(tmp_path, _gutting(calls, gut=False))

    task = tmp_path / "tasks" / "t417"
    assert result["status"] == "completed"
    assert "revision_weakened" not in result["integrity"]["reasons"]
    assert result["integrity"]["revision"]["blocking"] is False
    assert sorted(path.name for path in (task / "drafts").glob("r1-revise-*.md"))
    assert "one-second token refill" in (
        task / "drafts" / "r1-revise-pi.md").read_text(encoding="utf-8")
    codes = [row["code"] for row in ht.violations(task)]
    assert "revision_weakened" not in codes


@pytest.mark.parametrize("policy,expected", [
    ({"require_revision_fidelity": True}, True),
    ({"require_revision_fidelity": False}, False),
])
def test_the_policy_key_controls_the_reason(policy, expected):
    from adverge.integrity.harness_trust import assess_run, policy_from_config

    report = assess_run(
        pool={"members": 3, "independent": 2, "route_count": 2,
              "families": {}, "unattributed": [], "unknown_model": [],
              "prohibited": []},
        drafts={"drafts": 3, "independent": 3, "insubstantial": [],
                "duplicates": []},
        critique={"applicable": True, "covered": True},
        chain={"ok": True},
        policy=policy_from_config({"integrity": policy}),
        revision={"blocking": True, "weakened": ["pi"]})
    assert ("revision_weakened" in report["reasons"]) is expected
    assert report["revision"]["weakened"] == ["pi"]
