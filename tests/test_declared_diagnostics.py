"""Advanced diagnostics measure real state and never invent health or counts."""
import json

from gui.backend.main import (
    h_chaos, h_collab, h_deployment, h_distributed, h_docs, h_dx,
    h_security_integrity, h_security_sbom, h_tests,
)

HANDLERS = (h_collab, h_security_sbom, h_security_integrity, h_distributed,
            h_chaos, h_tests, h_deployment)


def test_every_diagnostic_is_built_and_reports_measured_state():
    for handler in HANDLERS:
        status, envelope = handler({})
        payload = envelope["payload"]
        assert status == 200
        assert payload["built"] is True
        assert payload["declared"] is False
        assert payload["source"] in ("measured", "unavailable")
        assert payload["measured"] is (payload["source"] == "measured")


def test_diagnostics_report_real_shapes_not_invented_health():
    payloads = {handler.__name__: handler({})[1]["payload"]
                for handler in HANDLERS}
    assert isinstance(payloads["h_security_sbom"]["artifacts"], list)
    assert payloads["h_security_sbom"]["signed"] is False
    assert isinstance(payloads["h_security_integrity"]["violations"], (int, type(None)))
    assert payloads["h_deployment"]["healthy"] is True
    assert payloads["h_deployment"]["target"] == "headless"
    assert isinstance(payloads["h_collab"]["members"], list)
    assert isinstance(payloads["h_collab"]["envelope"], int)
    assert payloads["h_distributed"]["topology"] == "star"
    assert isinstance(payloads["h_chaos"]["active_faults"], list)
    assert isinstance(payloads["h_tests"]["min_required"], int)


def test_tests_marker_is_read_from_the_documented_path(tmp_path, monkeypatch):
    import gui.backend.main as main

    marker = tmp_path / "workspace" / "spec_test_results.json"
    marker.parent.mkdir(parents=True)
    marker.write_text(json.dumps({"passed": 25, "failed": 0}), encoding="utf-8")
    monkeypatch.setattr(main, "ROOT", tmp_path)
    status, envelope = h_tests({})
    payload = envelope["payload"]
    assert status == 200
    assert payload["measured"] is True
    assert payload["status"] == "passed"
    assert payload["passed"] == 25
    assert payload["failed"] == 0
    assert payload["marker"] == "workspace/spec_test_results.json"


def test_security_sbom_reads_recorded_artifact_without_claiming_signature(tmp_path, monkeypatch):
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path))
    sbom_dir = tmp_path / "security"
    sbom_dir.mkdir(parents=True)
    (sbom_dir / "sbom.json").write_text(
        json.dumps({"components": [{"name": "adverge/a.py"}, {"name": "adverge/b.py"}]}),
        encoding="utf-8")
    status, envelope = h_security_sbom({})
    payload = envelope["payload"]
    assert status == 200
    assert payload["artifacts"] == ["adverge/a.py", "adverge/b.py"]
    assert payload["total_components"] == 2
    assert payload["signed"] is False
    assert payload["signature_verified"] is False
    assert payload["sbom_present"] is True


def test_collab_reads_persisted_board_members(tmp_path, monkeypatch):
    """A saved blackboard is measured; absence reports zero, never fabricated members."""
    monkeypatch.setenv("HOME", str(tmp_path))
    from adverge.collaboration import Blackboard
    board = Blackboard()
    board.write("ns", "k", "v", actor="alice")
    board_dir = tmp_path / ".peerforge" / "blackboard"
    board.save(str(board_dir / "blackboard.json"))
    status, envelope = h_collab({})
    payload = envelope["payload"]
    assert status == 200
    assert payload["members"] == ["alice"]
    assert payload["board_present"] is True
    assert payload["revision"] >= 1


def test_docs_and_dx_are_measured_not_declared():
    from gui.backend.main import h_docs, h_dx
    status, envelope = h_docs({})
    assert status == 200
    docs = envelope["payload"]
    assert docs["measured"] is True and docs["declared"] is False
    assert docs["built"] is True and isinstance(docs["indexed"], int)
    assert isinstance(docs["tutorials_ready"], bool)
    status, envelope = h_dx({})
    assert status == 200
    dx = envelope["payload"]
    assert dx["measured"] is True and dx["declared"] is False
    assert dx["built"] is True and isinstance(dx["tools"], dict)
    assert isinstance(dx["lsp"], bool)
