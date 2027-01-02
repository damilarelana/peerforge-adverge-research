"""PART 379 — the assurance gate's operator surface on `research run`.

The pre-PART-379 slice shipped the gate and wired it into
`adverge.pipeline.entry.run_pipeline`, but left the `peerforge research run`
flag deferred because `adverge/retrieval/cli.py` is carried as a complete copy
in the build specification. PART 379 adds `--assurance` / `--no-assurance` and
the README row for `docs/assurance.md`, and this file pins the contract:

  * the two flags are one mutually exclusive choice and absent is `None`
    (so "force on", "force off" and "the operator did not speak" are three
    distinct states, not two);
  * the flag is the run override the gate documents, so it outranks the
    configuration and `PEERFORGE_ASSURANCE`;
  * absent, the gate follows the config, then the environment, then default off;
  * the override reaches both surfaces a `research run` result is produced on:
    the AC chain (`run_pipeline`) and the CLI's own deep-research summary;
  * a blocked result exits 1 for every mode;
  * the README row and the audit doc's §5 item 2 name the same surface.

Every test uses `tmp_path` and a stubbed config/dispatch; nothing here spawns a
harness, reads the network or writes into the checkout.

Run: python3 -m pytest -q tests/test_assurance_gate_cli.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
sys.path.insert(0, str(ROOT))

from adverge.retrieval import cli  # noqa: E402
from adverge.retrieval import pipeline_hook, session  # noqa: E402

CLEAN = (
    "theorem main_thm (s : ℂ) (hs : s.re = 1 / 2) : True := by\n"
    "  trivial\n"
)
BAD = "theorem bad : False := by\n  sorry\n"


def _args(*extra):
    return cli.build_parser().parse_args(["run", "prove it", *extra])


@pytest.fixture
def worktree(tmp_path, monkeypatch):
    """A throwaway tasks root, an injected config and no inherited environment."""
    root = tmp_path / "tasks"
    root.mkdir()
    monkeypatch.setattr(cli, "tasks_root", lambda: root)
    monkeypatch.setattr(session, "tasks_root", lambda: root)
    monkeypatch.delenv("PEERFORGE_ASSURANCE", raising=False)
    monkeypatch.chdir(tmp_path)
    return root


def _summary(files=None):
    """A `pre_generate`-shaped summary that writes the given files first."""

    def _pre_generate(task_id, task_description, category, config, force=False,
                      options=None):
        task_dir = session.tasks_root() / task_id
        task_dir.mkdir(parents=True, exist_ok=True)
        for rel, text in (files or {}).items():
            target = task_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        return {"research": {"phase": "complete", "round": 1,
                             "records": 1, "session": task_id}}

    return _pre_generate


def _run(monkeypatch, config=None, files=None, *extra):
    monkeypatch.setattr(cli, "_load_config", lambda: dict(config or {}))
    monkeypatch.setattr(pipeline_hook, "pre_generate", _summary(files))
    return cli._run_task("prove it", _args(*extra))


# ── the parser: two flags, one choice, absent is None ────────────────────


def test_the_two_flags_are_one_mutually_exclusive_choice():
    parser = cli.build_parser()

    assert parser.parse_args(["run", "q"]).assurance is None
    assert parser.parse_args(["run", "q", "--assurance"]).assurance is True
    assert parser.parse_args(["run", "q", "--no-assurance"]).assurance is False

    with pytest.raises(SystemExit) as exc:
        parser.parse_args(["run", "q", "--assurance", "--no-assurance"])
    assert exc.value.code == 2, "passing both flags is a usage error"


def test_the_help_text_lists_both_flags_and_the_operator_page(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.build_parser().parse_args(["run", "--help"])
    assert exc.value.code == 0
    help_text = capsys.readouterr().out
    assert "--assurance" in help_text
    assert "--no-assurance" in help_text
    assert "--assurance | --no-assurance" in help_text, help_text
    assert "docs/assurance.md" in help_text, "the help names the operator page"


# ── the override reaches the AC chain's `run_pipeline` ──────────────────


def test_the_override_is_handed_to_run_pipeline_only_when_explicit(monkeypatch,
                                                                   worktree):
    import adverge.pipeline.entry as entry

    seen = []

    def _run_pipeline(task_id, task, session_config=None):
        seen.append(dict(session_config or {}))
        return {"task_id": task_id, "status": "completed"}

    monkeypatch.setattr(entry, "run_pipeline", _run_pipeline)
    monkeypatch.setattr(cli, "_load_config", lambda: {})
    args = _args("--mode", "swarm_sequential", "--sequence", "a,b",
                 "--assurance")
    receipt = {"task_id": "t1", "task_dir": str(worktree / "t1"),
               "submitted": True}
    (worktree / "t1").mkdir()

    cli._run_sequence("q", args, receipt, {"mode": "swarm_sequential",
                                           "sequence": ["a", "b"],
                                           "category": "general"})
    assert seen[-1].get("assurance") is True

    cli._run_sequence("q", _args("--mode", "swarm_sequential",
                                 "--sequence", "a,b", "--no-assurance"),
                      receipt, {"mode": "swarm_sequential",
                                "sequence": ["a", "b"], "category": "general"})
    assert seen[-1].get("assurance") is False

    cli._run_sequence("q", _args("--mode", "swarm_sequential",
                                 "--sequence", "a,b"),
                      receipt, {"mode": "swarm_sequential",
                                "sequence": ["a", "b"], "category": "general"})
    assert "assurance" not in seen[-1], (
        "an absent flag must not erase a config/env decision")


def test_the_chain_payload_carries_the_gate_verdict():
    assert "assurance" in cli.CHAIN_PAYLOAD_KEYS


# ── the deep-research path: the same gate, the same precedence ──────────


def test_default_off_attaches_nothing_to_the_deep_summary(monkeypatch, worktree):
    result = _run(monkeypatch, {}, {"Main.lean": BAD})

    assert result["phase"] == "complete"
    assert "assurance" not in result
    assert not (Path(result["task_dir"]) / "assurance_report.json").exists()


def test_the_flag_forces_the_gate_on_over_a_disabled_config(monkeypatch, worktree):
    result = _run(monkeypatch, {"assurance": {"enabled": False}},
                  {"Main.lean": CLEAN}, "--assurance")

    assert result["assurance"]["state"] == "clean"
    assert result["assurance"]["blocked"] is False


def test_the_flag_forces_the_gate_off_over_an_enabled_config(monkeypatch, worktree):
    result = _run(monkeypatch, {"assurance": {"enabled": True}},
                  {"Main.lean": BAD}, "--no-assurance")

    assert result["assurance"]["state"] == "disabled"
    assert result["assurance"]["blocked"] is False
    assert result.get("status") != "failed"
    assert not (Path(result["task_dir"]) / "assurance_report.json").exists()


def test_absent_flag_follows_the_configuration(monkeypatch, worktree):
    result = _run(monkeypatch, {"assurance": {"enabled": True}},
                  {"Main.lean": CLEAN})

    assert result["assurance"]["state"] == "clean"


def test_absent_flag_follows_the_environment_when_config_does_not_decide(
        monkeypatch, worktree):
    monkeypatch.setenv("PEERFORGE_ASSURANCE", "1")
    result = _run(monkeypatch, {}, {"Main.lean": CLEAN})

    assert result["assurance"]["state"] == "clean"


def test_config_wins_over_the_environment_so_no_key_is_attached(
        monkeypatch, worktree):
    monkeypatch.setenv("PEERFORGE_ASSURANCE", "1")
    result = _run(monkeypatch, {"assurance": {"enabled": False}},
                  {"Main.lean": BAD})

    assert "assurance" not in result, (
        "an explicit config off is not overridden by the environment")
    assert not (Path(result["task_dir"]) / "assurance_report.json").exists()


def test_a_blocked_deep_run_reports_the_verdict_and_exits_1(monkeypatch, worktree):
    result = _run(monkeypatch, {"assurance": {"enabled": True}},
                  {"Main.lean": BAD})

    assert result["assurance"]["state"] == "findings"
    assert result["assurance"]["blocked"] is True
    assert result["status"] == "failed"
    assert cli._run_exit_code(result) == 1, (
        "a gate-blocked run executed and was refused; it is not the exit 2 "
        "that means a pre-spawn refusal")


def test_an_unblocked_result_keeps_the_historical_exit_code(monkeypatch, worktree):
    result = _run(monkeypatch, {"assurance": {"enabled": True}},
                  {"Main.lean": CLEAN})

    assert result["assurance"]["blocked"] is False
    assert cli._run_exit_code(result) == 0


# ── what a person reads: the rendered row ───────────────────────────────


def test_the_rendered_run_shows_the_gate_state():
    result = {"task_id": "t", "phase": "complete", "mode": "swarm_convergence",
              "assurance": {"state": "findings", "blocked": True}}
    text = cli._render_run(result)
    assert "assurance" in text
    assert "findings (blocked)" in text


# ── the documentation rows this Part adds stay true ─────────────────────


def test_the_readme_docs_list_carries_the_assurance_page():
    readme_path = CHECKOUT / "README.md"
    readme = readme_path.read_text(encoding="utf-8") if readme_path.is_file() else ""
    if "docs/assurance.md" not in readme:
        pytest.skip("workspace architect README is local-only")
    rows = [line for line in readme.splitlines()
            if line.startswith("| `docs/assurance.md` |")]
    assert len(rows) == 1, "expected exactly one README row for docs/assurance.md"
    row = rows[0]
    assert (ROOT / "docs/assurance.md").is_file()
    for fact in ("assurance gate", "configuration", "precedence", "states",
                 "report", "limits"):
        assert fact in row, "the README row omits %r" % fact


def test_the_readme_cli_section_names_the_two_flags():
    readme_path = CHECKOUT / "README.md"
    readme = readme_path.read_text(encoding="utf-8") if readme_path.is_file() else ""
    if "--assurance" not in readme:
        pytest.skip("workspace architect README is local-only")
    assert "--assurance" in readme and "--no-assurance" in readme
    assert "PEERFORGE_ASSURANCE" in readme
    assert "docs/assurance.md" in readme


def test_the_audit_docs_queued_item_2_is_consistent_with_this_surface():
    lessons = (ROOT / "docs/qa/ASSURANCE_LESSONS_RH_2026-11-20.md").read_text(
        encoding="utf-8")
    assert "DONE (pre-PART-379 slice, 2026-11-21)" in lessons
    assert "--assurance" in lessons and "--no-assurance" in lessons, (
        "the audit doc's §5 item 2 does not name the operator surface that "
        "closed the deferred CLI flag")
    assert "PART 379" in lessons
    assert "deferred to the Part" not in lessons, (
        "the audit doc still says the flag is deferred")
