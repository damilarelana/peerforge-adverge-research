"""Q7/Q14: the artifact review is advisory, recorded and never authoritative."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.decision.backends import FakeBackend
from adverge.retrieval import artifacts
from gui.backend import research_ux_routes as routes


def _task(tmp_path, question="show the process steps"):
    task = tmp_path / "task-review"
    task.mkdir()
    (task / "report.json").write_text(json.dumps({
        "task_id": task.name, "question": question, "phase": "completed",
        "markdown": "# Q",
        "sources": [{"number": 1, "title": "S", "retrieved_by": "web"}],
        "claim_source_map": [{"claim_id": "c0001", "source_number": 1,
                              "text": "Claim 1",
                              "verification_status": "grounded"}],
    }), encoding="utf-8")
    rows = artifacts.build(task, question, {
        "task_id": task.name, "question": question, "phase": "completed",
        "sources": [{"number": 1, "title": "S", "retrieved_by": "web"}],
        "claim_source_map": [{"claim_id": "c0001", "source_number": 1,
                              "text": "Claim 1",
                              "verification_status": "grounded"}],
    }, {}, {"phase": "completed", "elapsed_seconds": 1, "stages": []})
    image = next((row for row in rows
                  if str(row.get("mime") or "").startswith("image/")), None)
    assert image is not None, [row.get("mime") for row in rows]
    return task, image


def _answers():
    return [
        {"answer": "yes", "probs": {"yes": 0.91, "no": 0.09}, "confidence": 0.91},
        {"answer": "yes", "probs": {"yes": 0.82, "no": 0.18}, "confidence": 0.82},
        {"answer": "yes", "probs": {"yes": 0.88, "no": 0.12}, "confidence": 0.88},
        {"answer": "accept", "probs": {"accept": 0.77, "regenerate": 0.2,
                                        "human_review": 0.03}, "confidence": 0.77},
    ]


def test_the_review_is_advisory_recorded_and_has_no_authority(tmp_path, monkeypatch):
    task, image = _task(tmp_path)
    monkeypatch.setattr(routes, "_resolve", lambda body: (task, None))
    monkeypatch.setattr(routes, "_advisory_backend", lambda: FakeBackend(_answers()))
    status, payload = routes.h_research_final_output_review({
        "task_id": task.name, "artifact_id": image["id"]})
    assert status == 200
    body = payload["payload"]
    assert body["advisory"] is True and body["authorized_action"] is False
    assert body["recorded"] is True and body["ok"] is True
    assert len(body["review"]["results"]) == 4
    ledger = [json.loads(line) for line in
              (task / "advisory_reviews.jsonl").read_text().splitlines()]
    assert ledger[0]["kind"] == "review" and ledger[0]["artifact"] == image["id"]


def test_a_decision_is_audited_and_changes_nothing(tmp_path, monkeypatch):
    task, image = _task(tmp_path)
    monkeypatch.setattr(routes, "_resolve", lambda body: (task, None))
    status, payload = routes.h_research_final_output_review_decision({
        "task_id": task.name, "artifact_id": image["id"],
        "decision": "acknowledge", "note": "looks right"})
    assert status == 200
    assert payload["payload"]["recorded"] is True
    assert payload["payload"]["authorized_action"] is False
    ledger = [json.loads(line) for line in
              (task / "advisory_reviews.jsonl").read_text().splitlines()]
    assert ledger[-1]["decision"] == "acknowledge"
    assert ledger[-1]["note"] == "looks right"


def test_an_unavailable_backend_is_typed_not_invented(tmp_path, monkeypatch):
    task, image = _task(tmp_path)
    monkeypatch.setattr(routes, "_resolve", lambda body: (task, None))
    monkeypatch.setattr(routes, "_advisory_backend",
                        lambda: FakeBackend([], available=False))
    status, payload = routes.h_research_final_output_review({
        "task_id": task.name, "artifact_id": image["id"]})
    assert status == 200
    body = payload["payload"]
    assert body["ok"] is False and body["unavailable"] is True
    assert body["reason"] == "fake_unavailable"
    assert "results" not in body


def test_a_non_image_artifact_is_refused_as_unsupported(tmp_path, monkeypatch):
    task = tmp_path / "task-html"
    task.mkdir()
    (task / "report.json").write_text(json.dumps({
        "task_id": task.name, "question": "compare the evidence",
        "phase": "completed", "markdown": "# Q",
        "sources": [{"number": 1, "title": "S", "retrieved_by": "web"}],
        "claim_source_map": [{"claim_id": "c0001", "source_number": 1,
                              "text": "Claim 1",
                              "verification_status": "grounded"}],
    }), encoding="utf-8")
    monkeypatch.setattr(routes, "_resolve", lambda body: (task, None))
    status, payload = routes.h_research_final_output_review({
        "task_id": task.name, "artifact_id": "figure_bundle"})
    assert status == 200
    body = payload["payload"]
    assert body["unavailable"] is True and body["reason"] == "unsupported_kind"


def test_an_unknown_artifact_is_a_404_not_a_path(tmp_path, monkeypatch):
    task, _image = _task(tmp_path)
    monkeypatch.setattr(routes, "_resolve", lambda body: (task, None))
    status, payload = routes.h_research_final_output_review({
        "task_id": task.name, "artifact_id": "../../etc/passwd"})
    assert status == 404
    assert payload["error"] == "no_such_artifact"


def test_the_console_control_uses_the_routes_and_never_injects_markup():
    js = (ROOT / "gui/frontend/research-workbench.js").read_text(encoding="utf-8")
    assert "final-output-review" in js
    assert "final-output-review-decision" in js
    assert "Review (advisory)" in js
    assert "Advisory only" in js
    assert "authorized_action" not in js or "nothing is accepted" in js
    for unsafe in ("innerHTML", "insertAdjacentHTML", "document.write"):
        assert unsafe not in js[js.index("function runAdvisoryReview"):
                                js.index("function closeMediaViewer")]


def test_the_advisory_css_classes_are_carried_by_the_shipped_stylesheet():
    css = (ROOT / "gui/frontend/density.css").read_text(encoding="utf-8")
    for cls in (".pf-advisory {", ".pf-advisory-badge", ".pf-advisory-row"):
        assert cls in css
