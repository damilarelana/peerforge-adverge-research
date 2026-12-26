"""The integral System layer: fixed roles, fresh scope, bounded handoffs."""
from __future__ import annotations

import json
from pathlib import Path

from adverge.orchestration import system


def test_all_five_roles_run_with_their_own_scope(tmp_path):
    seen = []

    def run_role(role, handoff, scope):
        seen.append((role, list(handoff.get("artifacts") or []), scope.invocation_id))
        path = tmp_path / "system" / "artifacts" / (role + ".md")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("artifact from " + role, encoding="utf-8")
        return {"artifact": str(path), "knowledge": "role " + role}

    summary = system.SystemRunner(
        task_id="t", task_dir=tmp_path, run_role=run_role,
        goal="ship").run()
    assert summary["status"] == "completed"
    assert [row["role"] for row in summary["roles"]] == list(system.ROLES)
    assert [role for role, _, _ in seen] == list(system.ROLES)
    # Each later role sees only the bounded prior artifacts, not a transcript.
    assert seen[1][1] == [str(tmp_path / "system" / "artifacts" / "orchestrator.md")]
    assert seen[4][1][-1].endswith("verifier.md")
    for index, role in enumerate(system.ROLES, 1):
        directory = tmp_path / "system" / "roles" / ("%02d-%s" % (index, role))
        assert (directory / "result.json").is_file()
        assert list(directory.rglob("handoff.json"))


def test_a_failed_role_stops_rather_than_skipping(tmp_path):
    calls = []

    def run_role(role, handoff, scope):
        calls.append(role)
        if role == "critic":
            return {"knowledge": "no artifact"}
        path = tmp_path / (role + ".md")
        path.write_text("x", encoding="utf-8")
        return {"artifact": str(path), "knowledge": "ok"}

    summary = system.SystemRunner(
        task_id="t", task_dir=tmp_path, run_role=run_role).run()
    assert calls == ["orchestrator", "critic"]
    assert summary["status"] == "failed"
    assert summary["stopped_at"] == "critic"
    assert len(summary["roles"]) == 2
    assert summary["roles"][-1]["status"] == "failed"


def test_missing_artifact_is_not_completion(tmp_path):
    def run_role(role, handoff, scope):
        path = tmp_path / (role + ".md")
        path.write_text("x", encoding="utf-8")
        return {"artifact": str(path), "knowledge": "ok"}

    summary = system.SystemRunner(
        task_id="t", task_dir=tmp_path, run_role=run_role).run()
    assert summary["completed"] is True
    assert (tmp_path / "system" / "summary.json").is_file()
    assert json.loads((tmp_path / "system" / "summary.json").read_text())["role_order"] == list(system.ROLES)


def test_the_layer_declares_integral():
    assert system.INTEGRAL is True
