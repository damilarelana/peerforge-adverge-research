"""Adversarial code-review gate: contracts, provenance, lanes, moderation, CLI."""
from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from adverge.adversarial import cli, contract, providers, review, workflow

DIFF = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1,2 +1,3 @@
 def run():
-    old = 1
+    import dangerous_module
+    return 2
"""

CONTRACT = {
    "title": "demo",
    "must_not": [{"clause": "MUST NOT use dangerous_module", "pattern": "dangerous_module"}],
    "require_tests": True,
}


def _lane_json(lane: str, verdict: str = "PASS", violations: list | None = None,
               notes: list | None = None, gaps: list | None = None) -> str:
    return json.dumps({"lane": lane, "verdict": verdict,
                       "violations": violations or [], "notes": notes or [],
                       "gaps": gaps or []})


def _identities():
    return {
        "spec_compliance": {"harness": "any", "model": "m1", "session": "s1"},
        "architecture_security": {"harness": "any", "model": "m2", "session": "s2"},
        "correctness_edges": {"harness": "any", "model": "m3", "session": "s3"},
    }


def test_contract_extracts_markdown_negation_and_ignores_removed_lines():
    parsed = contract.load_contract(
        spec_text="- MUST NOT import `forbidden_pkg`.\n- NEVER touch `secrets/`.\n")
    assert len(parsed["negated_constraints"]) == 2
    assert any(row["pattern"] == "secrets/" for row in parsed["forbidden_paths"])
    added_only = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-forbidden_pkg\n+ok\n"
    assert contract.check_diff(added_only, parsed) == []
    bad = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n+forbidden_pkg\n"
    found = contract.check_diff(bad, parsed)
    assert any(row["category"] == "spec_negation" for row in found)
    assert found[0]["deterministic"] is True


def test_contract_reports_unbacked_negation_as_gap_and_requires_tests():
    parsed = contract.load_contract(spec_text="- MUST NEVER use shell injection.")
    assert parsed["gaps"] and "backticked literal token" in parsed["gaps"][0]
    missing_tests = contract.check_diff(
        "diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n@@ -1 +1 @@\n+x = 1\n",
        {"require_tests": True, "negated_constraints": [], "forbidden_paths": []},
    )
    assert any(row["category"] == "test_requirement" for row in missing_tests)


def test_provenance_requires_distinct_fresh_sessions():
    violations, notes = contract.identity_violations(
        {"harness": "h", "model": "m", "session": "same"},
        {"spec": {"harness": "h", "model": "m", "session": "same"},
         "qa": {"harness": "h", "model": "m", "session": "other"}},
    )
    titles = {row["title"] for row in violations}
    assert any("reuses the builder session" in title for title in titles)
    only_same_model = contract.identity_violations(
        {"harness": "h", "model": "m", "session": "builder"},
        {"spec": {"harness": "h", "model": "m", "session": "fresh"}},
    )
    assert only_same_model[0] == []
    assert only_same_model[1]  # notes that the model is shared in a fresh session
    duplicate = contract.identity_violations(
        {"harness": "h", "model": "m", "session": "builder"},
        {"spec": {"harness": "h", "model": "a", "session": "dup"},
         "qa": {"harness": "h", "model": "b", "session": "dup"}},
    )
    assert any("share a session" in row["title"] for row in duplicate[0])


def test_parallel_critic_lanes_pass_and_moderator_keeps_structured_report():
    barrier = threading.Barrier(3)
    calls = []

    def invoke(lane, prompt, context):
        calls.append((lane, prompt, context))
        barrier.wait(timeout=5)
        assert "READ-ONLY" in prompt
        assert prompt.index("Loaded contracts") < prompt.index("Code diff")
        return _lane_json(lane)

    report = review.run_adversarial_review(
        spec_text="Spec requires `run` to return 2.",
        diff_text=DIFF,
        contract={"title": "demo", "require_tests": False},
        constitution_texts={"AGENTS.md": "Use explicit error handling and deterministic gates."},
        builder_identity={"harness": "any", "model": "builder-m", "session": "builder"},
        critic_identities=_identities(),
        invoke=invoke,
        workers=3,
    )
    assert report["schema"] == "adverge.adversarial_review/1"
    assert report["verdict"] == "PASS"
    assert len(calls) == 3
    assert report["topology"]["name"] == "parallel_critic_fan_in"
    assert report["topology"]["read_only_critics"] is True
    assert report["provenance"]["identity_separated"] is True
    assert report["violations"] == []


def test_review_retries_lane_once_on_invalid_json():
    attempts = {}

    def invoke(lane, prompt, context):
        attempts[lane] = attempts.get(lane, 0) + 1
        if lane == "correctness_edges" and attempts[lane] == 1:
            return "prose only, no JSON object"
        return _lane_json(lane)

    report = review.run_adversarial_review(
        spec_text="Spec requires `run` to return 2.",
        diff_text=DIFF,
        contract={"title": "demo", "require_tests": False},
        builder_identity={"harness": "any", "model": "builder-m", "session": "builder"},
        critic_identities=_identities(),
        invoke=invoke,
        lanes=["spec_compliance", "correctness_edges"],
        workers=2,
    )
    assert all(lane["status"] == "completed" for lane in report["lanes"])
    assert attempts["correctness_edges"] == 2
    assert report["verdict"] == "PASS"


def test_deterministic_negation_violation_vetoes_unanimous_critic_pass():
    report = review.run_adversarial_review(
        spec_text="MUST NOT import `dangerous_module`.",
        diff_text=DIFF,
        contract=CONTRACT,
        builder_identity={"session": "builder"},
        critic_identities=_identities(),
        invoke=lambda lane, prompt, context: _lane_json(lane),
    )
    assert report["verdict"] == "FAIL"
    assert any(not row["deterministic"] for row in report["violations"]) is False
    det = [row for row in report["violations"] if row["deterministic"]]
    assert any(row["category"] == "spec_negation" for row in det)
    assert any(row["category"] == "test_requirement" for row in det)


def test_moderator_deduplicates_same_violation_from_two_lanes_and_sorts_severity():
    shared = {
        "severity": "high", "category": "security", "title": "SQL injection",
        "file": "app.py", "line": 2, "contract": "no unsanitized SQL",
        "impact": "records leak", "remediation": "parameterize",
        "test_requirement": "add injection regression",
    }

    def invoke(lane, prompt, context):
        if lane == "spec_compliance":
            return _lane_json(lane, "FAIL", [shared])
        if lane == "architecture_security":
            return _lane_json(lane, "FAIL", [shared])
        return _lane_json(lane)

    report = review.run_adversarial_review(
        spec_text="Spec requires safe SQL.",
        diff_text=DIFF,
        builder_identity={"session": "builder"},
        critic_identities=_identities(),
        invoke=invoke,
    )
    assert report["verdict"] == "FAIL"
    assert report["blocking_count"] == 1
    assert report["violations"][0]["sources"] == ["architecture_security", "spec_compliance"]


def test_critic_fail_without_violations_remains_fail():
    report = review.run_adversarial_review(
        spec_text="Spec requires return 2.",
        diff_text=DIFF,
        builder_identity={"session": "builder"},
        critic_identities=_identities(),
        invoke=lambda lane, prompt, context: _lane_json(
            lane, "FAIL" if lane == "correctness_edges" else "PASS"),
    )
    assert report["verdict"] == "FAIL"
    assert any(row["category"] == "lane_verdict" for row in report["violations"])


def test_missing_critic_or_invalid_output_returns_needs_review_not_pass():
    no_invoke = review.run_adversarial_review(
        spec_text="Spec requires return 2.",
        diff_text=DIFF,
        builder_identity={"session": "builder"},
    )
    assert no_invoke["verdict"] == "NEEDS_REVIEW"
    bad = review.run_adversarial_review(
        spec_text="Spec requires return 2.",
        diff_text=DIFF,
        builder_identity={"session": "builder"},
        critic_identities=_identities(),
        invoke=lambda lane, prompt, context: _lane_json(lane) if lane != "correctness_edges" else "not json",
    )
    assert bad["verdict"] == "NEEDS_REVIEW"
    assert any("did not complete" in gap for gap in bad["gaps"])


def test_identity_reuse_fails_closed_even_when_all_lanes_pass():
    critic_ids = _identities()
    critic_ids["spec_compliance"]["session"] = "builder"
    report = review.run_adversarial_review(
        spec_text="Spec requires return 2.",
        diff_text=DIFF,
        builder_identity={"session": "builder"},
        critic_identities=critic_ids,
        invoke=lambda lane, prompt, context: _lane_json(lane),
    )
    assert report["verdict"] == "FAIL"
    assert any(row["category"] == "provenance" for row in report["violations"])


def test_no_contract_is_not_a_fabricated_pass_and_notes_are_pass_with_notes():
    no_spec = review.run_adversarial_review(
        diff_text=DIFF,
        builder_identity={"session": "builder"},
        critic_identities=_identities(),
        invoke=lambda lane, prompt, context: _lane_json(lane),
    )
    assert no_spec["verdict"] == "NEEDS_REVIEW"
    noted = review.run_adversarial_review(
        spec_text="Spec requires return 2.",
        diff_text=DIFF,
        builder_identity={"session": "builder"},
        critic_identities=_identities(),
        invoke=lambda lane, prompt, context: _lane_json(lane, notes=["consider a docstring"]),
    )
    assert noted["verdict"] == "PASS_WITH_NOTES"


def test_cli_requires_all_three_critic_lanes(tmp_path):
    spec = tmp_path / "spec.md"
    spec.write_text("Spec requires return 2.\n", encoding="utf-8")
    diff = tmp_path / "change.diff"
    diff.write_text(DIFF, encoding="utf-8")
    cmd = ('python3 -c "import json; print(json.dumps('
           '{\\"verdict\\":\\"PASS\\",\\"violations\\":[],\\"notes\\":[],\\"gaps\\":[]}))"')
    code = cli.main(["--spec", str(spec), "--diff-file", str(diff),
                     "--no-default-constitution",
                     "--critic", "spec_compliance=%s" % cmd,
                     "--format", "json"])
    assert code == 2


def test_cli_installs_skill_and_reports_deterministic_failure(tmp_path):
    skill = tmp_path / "skills"
    assert cli.main(["--install-skill", "--skill-target", str(skill)]) == 0
    assert (skill / "critic" / "SKILL.md").is_file()

    spec = tmp_path / "spec.md"
    spec.write_text("MUST NOT import `dangerous_module`.\n", encoding="utf-8")
    diff = tmp_path / "change.diff"
    diff.write_text(DIFF, encoding="utf-8")
    out = tmp_path / "out"
    code = cli.main(["--spec", str(spec), "--diff-file", str(diff),
                     "--no-default-constitution", "--format", "markdown",
                     "--out-dir", str(out)])
    assert code == 1
    assert (out / "adversarial_review.json").is_file()
    report = json.loads((out / "adversarial_review.json").read_text(encoding="utf-8"))
    assert report["verdict"] == "FAIL"
    assert "Adversarial Review" in (out / "adversarial_review.md").read_text(encoding="utf-8")


def test_cli_auto_loads_packaged_contract_and_artifact_file(tmp_path, capsys):
    artifact = tmp_path / "delivered.md"
    artifact.write_text("The run emitted raw_secret=abc.\n", encoding="utf-8")
    out = tmp_path / "out"
    code = cli.main(["--provider", "off", "--artifact-file", str(artifact),
                     "--format", "markdown", "--out-dir", str(out)])
    assert code == 1
    report = json.loads((out / "adversarial_review.json").read_text(encoding="utf-8"))
    assert report["verdict"] == "FAIL"
    assert any("spec" in (row.get("sources") or []) for row in
               report["deterministic"]["violations"] if row.get("deterministic"))
    assert report["contracts"]["has_contract"] is True


def test_cli_auto_configures_provider_critics_without_external_commands(tmp_path, monkeypatch):
    monkeypatch.setenv("ADVERGE_ADVERSARIAL_AUTO", "1")
    monkeypatch.setattr(providers, "_rows", lambda effective=True: [{
        "id": "test-provider", "base_url": "http://127.0.0.1:9/v1",
        "api_protocol": "openai-chat", "model": "test-model",
        "key_required": False, "source": "test",
    }])
    monkeypatch.setattr(providers, "_mappings", lambda: {})
    monkeypatch.setattr(providers, "_complete", lambda record, prompt, timeout: json.dumps({
        "verdict": "PASS", "violations": [], "notes": [], "gaps": []}))
    spec = tmp_path / "spec.md"
    spec.write_text("Spec requires `run` to return 2.\n", encoding="utf-8")
    diff = tmp_path / "change.diff"
    diff.write_text(DIFF, encoding="utf-8")
    out = tmp_path / "out"
    code = cli.main(["--spec", str(spec), "--diff-file", str(diff),
                     "--no-default-constitution", "--out-dir", str(out)])
    assert code == 0
    report = json.loads((out / "adversarial_review.json").read_text(encoding="utf-8"))
    assert report["provider"]["available"] is True
    assert report["verdict"] in ("PASS", "PASS_WITH_NOTES")
    assert len(report["lanes"]) == 3
    assert all(row["status"] == "completed" for row in report["lanes"])


def test_workflow_gate_auto_reviews_and_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setenv("ADVERGE_ADVERSARIAL_AUTO", "1")
    def pass_invoke(lane, prompt, context):
        return _lane_json(lane)
    result = {"status": "completed",
              "report": "This delivered report is long enough to review."}
    out = workflow.apply_workflow_gate(
        "task-1", "Deliver a concise verified report.", result,
        config={}, session_config={}, task_dir=tmp_path, invoke=pass_invoke)
    assert out["status"] == "completed"
    assert out["adversarial_review"]["verdict"] in ("PASS", "PASS_WITH_NOTES")
    assert (tmp_path / "adversarial_review.json").is_file()
    assert (tmp_path / "adversarial_review.md").is_file()

    blocked = workflow.apply_workflow_gate(
        "task-2", "Deliver a concise verified report.",
        {"status": "completed", "report": "This delivered report is long enough to review."},
        config={}, session_config={}, invoke=lambda lane, prompt, context: "not json")
    assert blocked["status"] == "blocked"
    assert blocked["blockers"][-1]["code"] == "ADVERSARIAL_REVIEW_NEEDS_REVIEW"


def test_product_slug_is_stable_for_any_install_prefix(monkeypatch, tmp_path):
    from adverge.security import secrets_store

    monkeypatch.delenv("PEERFORGE_PRODUCT", raising=False)
    monkeypatch.delenv("ADVERGE_STATE_DIR", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    for name in ("checkout_root", "repo_root", "_checkout_root"):
        if hasattr(secrets_store, name):
            monkeypatch.setattr(
                secrets_store, name,
                lambda *args, **kwargs: tmp_path / "unrelated-install-prefix")
    assert secrets_store.product() == "peerforge-adverge-research"
    assert secrets_store.state_dir() == (
        tmp_path / "config" / "peerforge" / "state" / "peerforge-adverge-research")


def test_configured_mapping_beats_alphabetical_provider_order(monkeypatch):
    records = [
        {"id": "aaa-first", "base_url": "http://127.0.0.1:1/v1",
         "api_protocol": "openai-chat", "model": "m1",
         "key_required": False, "source": "test"},
        {"id": "zzz-configured", "base_url": "http://127.0.0.1:2/v1",
         "api_protocol": "openai-chat", "model": "m2",
         "key_required": False, "source": "test"},
    ]
    monkeypatch.setattr(providers, "_rows", lambda effective=True: records)
    monkeypatch.setattr(providers, "_mappings", lambda: {
        "dsh": {"provider_id": "zzz-configured", "model_id": "m2", "enabled": True}})
    route = providers.select_route()
    assert route is not None and route["id"] == "zzz-configured"


def test_stored_credential_resolves_by_env_for_policy_record(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("PEERFORGE_PRODUCT", raising=False)
    monkeypatch.delenv("ADVERGE_STATE_DIR", raising=False)
    monkeypatch.delenv("ADVERSARIAL_STORED_KEY", raising=False)
    state = tmp_path / "config" / "peerforge" / "state" / "peerforge-adverge-research"
    state.mkdir(parents=True)
    (state / "credentials.json").write_text(json.dumps({
        "version": 1,
        "credentials": {"amd-radeon": {"env": "ADVERSARIAL_STORED_KEY",
                                        "value": "stored-secret"}},
    }), encoding="utf-8")
    record = {"id": "amd", "base_url": "http://127.0.0.1:1/v1",
              "api_protocol": "openai-chat", "model": "m",
              "api_key_env": "ADVERSARIAL_STORED_KEY",
              "key_required": True, "source": "policy"}
    monkeypatch.setattr(providers, "_rows", lambda effective=True: [record])
    monkeypatch.setattr(providers, "_mappings", lambda: {})
    route = providers.select_route()
    assert route is not None
    assert providers._key(route) == "stored-secret"


def test_provider_route_uses_nominal_user_secrets_file_and_sends_bearer(
        monkeypatch, tmp_path):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    secret = "test-secret-value"
    key_env = "ADVERSARIAL_TEST_SECRET_KEY"
    monkeypatch.delenv(key_env, raising=False)
    monkeypatch.delenv("PEERFORGE_SECRETS", raising=False)
    monkeypatch.delenv("PEERFORGE_PRODUCT", raising=False)
    monkeypatch.delenv("ADVERGE_STATE_DIR", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    secret_dir = tmp_path / "config" / "peerforge"
    secret_dir.mkdir(parents=True)
    (secret_dir / "secrets.env").write_text("%s=%s\n" % (key_env, secret),
                                            encoding="utf-8")
    captured = {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            self.rfile.read(length)
            captured["path"] = self.path
            captured["auth"] = self.headers.get("Authorization")
            body = json.dumps({"choices": [{"message": {
                "content": json.dumps({"verdict": "PASS"})}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        record = {"id": "local-test",
                  "base_url": "http://127.0.0.1:%d/v1" % port,
                  "api_protocol": "openai-chat", "model": "test-model",
                  "api_key_env": key_env, "key_required": True,
                  "source": "test"}
        monkeypatch.setattr(providers, "_rows", lambda effective=True: [dict(record)])
        monkeypatch.setattr(providers, "_mappings", lambda: {})
        route = providers.select_route()
        assert route is not None and route["id"] == "local-test"
        assert providers._key(route) == secret
        text = providers._direct_completion(
            route, "review", timeout=5, max_tokens=16, temperature=0.0)
        assert "PASS" in text
        assert captured["path"].endswith("/v1/chat/completions")
        assert captured["auth"] == "Bearer " + secret
    finally:
        server.shutdown()
        server.server_close()


def test_provider_invoke_falls_back_to_next_configured_route(monkeypatch):
    records = [
        {"id": "down", "base_url": "http://127.0.0.1:1/v1",
         "api_protocol": "openai-chat", "model": "m1",
         "key_required": False, "source": "test"},
        {"id": "up", "base_url": "http://127.0.0.1:2/v1",
         "api_protocol": "openai-chat", "model": "m2",
         "key_required": False, "source": "test"},
    ]
    monkeypatch.setattr(providers, "_rows", lambda effective=True: records)
    monkeypatch.setattr(providers, "_mappings", lambda: {})
    calls = []

    def fake_complete(record, prompt, timeout):
        calls.append(record["id"])
        if record["id"] == "down":
            raise RuntimeError("offline")
        return json.dumps({"verdict": "PASS"})

    monkeypatch.setattr(providers, "_complete", fake_complete)
    invoke, identities, info = providers.build_provider_invoke()
    assert invoke is not None and info["available"] is True
    assert "PASS" in invoke("spec_compliance", "prompt", {"timeout": 5})
    assert calls == ["down", "up"]


def test_provider_complete_retries_when_lane_json_is_invalid(monkeypatch):
    from adverge.inference import chat as chat_module

    budgets = []
    answers = [
        {"text": "I think the artifact is fine, no JSON here.",
         "finish_reason": "stop"},
        {"text": json.dumps({"lane": "spec_compliance", "verdict": "PASS",
                             "violations": [], "notes": [], "gaps": []}),
         "finish_reason": "stop"},
    ]

    def fake_complete(record, prompt, **kwargs):
        budgets.append(kwargs.get("max_tokens"))
        return answers.pop(0)

    monkeypatch.setattr(chat_module, "complete", fake_complete)
    record = {"id": "invalid-json-provider", "base_url": "https://api.example.com/v1",
              "api_protocol": "openai-chat", "model": "test-model",
              "key_required": False, "source": "test"}
    text = providers._complete(record, "review this artifact", 30.0)
    assert len(budgets) == 2
    assert budgets[1] > budgets[0]
    assert json.loads(text)["verdict"] == "PASS"


def test_provider_complete_retries_when_lane_json_is_truncated(monkeypatch):
    from adverge.inference import chat as chat_module

    budgets = []
    answers = [
        {"text": '{"lane": "spec_compliance", "verdict": "FAIL", "violations": [',
         "finish_reason": "length"},
        {"text": json.dumps({"lane": "spec_compliance", "verdict": "PASS",
                             "violations": [], "notes": [], "gaps": []}),
         "finish_reason": "stop"},
    ]

    def fake_complete(record, prompt, **kwargs):
        budgets.append(kwargs.get("max_tokens"))
        return answers.pop(0)

    monkeypatch.setattr(chat_module, "complete", fake_complete)
    record = {"id": "truncating-provider", "base_url": "https://api.example.com/v1",
              "api_protocol": "openai-chat", "model": "test-model",
              "key_required": False, "source": "test"}
    text = providers._complete(record, "review this artifact", 30.0)
    assert budgets == [providers.LANE_MAX_TOKENS, providers.LANE_MAX_TOKENS * 2]
    assert json.loads(text)["verdict"] == "PASS"
