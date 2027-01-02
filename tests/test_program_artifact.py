"""Program-artifact readiness (contract ``adverge-program-artifact/1``)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from adverge import program_artifact


SOURCE = "def rollout(state, steps):\n    return state\n"


def _artifact(tmp_path: Path, *, claim="simulation", overrides=None) -> Path:
    root = tmp_path / "artifact"
    root.mkdir(parents=True)
    (root / "program.py").write_text(SOURCE, encoding="utf-8")
    digest = hashlib.sha256(SOURCE.encode()).hexdigest()
    data = {
        "schema": program_artifact.SCHEMA,
        "claim": claim,
        "language": "python",
        "source": "program.py",
        "source_sha256": digest,
        "entrypoints": {"rollout": "rollout", "fit": None},
        "equations": [
            {"term": "state", "equation": "x_{t+1} = x_t",
             "description": "the state is carried forward",
             "lines": [[1, 2]], "parameters": ["rate"]}
        ],
        "parameters": [
            {"name": "rate", "value": 1.0, "unit": "1", "fitted": False}
        ],
        "assumptions": ["the state is measured at a fixed interval"],
        "dataset": {
            "name": "synthetic",
            "train": ["train-1"], "validation": ["val-1"], "test": ["test-1"],
            "fields": ["x"], "units": {"x": "m"}, "dt": 0.1,
        },
        "metrics": {
            "baseline": {"name": "persistence", "value": 1.0},
            "validation": {"rmse": 0.1}, "test": {"rmse": 0.2},
            "horizon": 10,
        },
        "lineage": {"version": 1, "parent": None},
        "execution": {"sandbox": "external", "finite": True,
                      "source_sha256": digest},
    }
    if overrides:
        data.update(overrides)
    (root / "artifact.json").write_text(json.dumps(data), encoding="utf-8")
    return root


def test_valid_simulation_is_ready_but_not_executed(tmp_path):
    receipt = program_artifact.validate(_artifact(tmp_path))
    assert receipt["state"] == "ready"
    assert receipt["claim"] == "simulation"
    assert receipt["execution_state"] == "declared"
    assert receipt["source_sha256"] == hashlib.sha256(SOURCE.encode()).hexdigest()


def test_source_hash_mismatch_is_refused(tmp_path):
    root = _artifact(tmp_path)
    data = json.loads((root / "artifact.json").read_text())
    data["source_sha256"] = "0" * 64
    (root / "artifact.json").write_text(json.dumps(data))
    receipt = program_artifact.validate(root)
    assert receipt["state"] == "refused"
    assert any(row["id"] == "source_sha256" and not row["ok"] for row in receipt["checks"])


def test_equation_line_outside_source_is_refused(tmp_path):
    root = _artifact(tmp_path)
    data = json.loads((root / "artifact.json").read_text())
    data["equations"][0]["lines"] = [[1, 99]]
    (root / "artifact.json").write_text(json.dumps(data))
    assert program_artifact.validate(root)["state"] == "refused"


def test_parameter_without_unit_is_refused(tmp_path):
    root = _artifact(tmp_path)
    data = json.loads((root / "artifact.json").read_text())
    data["parameters"][0]["unit"] = ""
    (root / "artifact.json").write_text(json.dumps(data))
    assert program_artifact.validate(root)["state"] == "refused"


def test_test_split_overlapping_train_is_refused(tmp_path):
    root = _artifact(tmp_path)
    data = json.loads((root / "artifact.json").read_text())
    data["dataset"]["test"] = ["train-1"]
    (root / "artifact.json").write_text(json.dumps(data))
    assert program_artifact.validate(root)["state"] == "refused"


def test_missing_baseline_is_refused(tmp_path):
    root = _artifact(tmp_path)
    data = json.loads((root / "artifact.json").read_text())
    del data["metrics"]["baseline"]
    (root / "artifact.json").write_text(json.dumps(data))
    assert program_artifact.validate(root)["state"] == "refused"


def test_missing_execution_is_refused_for_a_simulation(tmp_path):
    root = _artifact(tmp_path)
    data = json.loads((root / "artifact.json").read_text())
    del data["execution"]
    (root / "artifact.json").write_text(json.dumps(data))
    assert program_artifact.validate(root)["state"] == "refused"


def test_a_minimal_program_is_ready(tmp_path):
    receipt = program_artifact.validate(_artifact(tmp_path, claim="program",
                                                 overrides={
                                                     "equations": None,
                                                     "parameters": None,
                                                     "assumptions": None,
                                                     "dataset": None,
                                                     "metrics": None,
                                                     "lineage": None,
                                                     "execution": None,
                                                 }))
    assert receipt["state"] == "ready"
    assert receipt["execution_state"] == "not_run"


def test_malformed_artifact_is_refused(tmp_path):
    root = tmp_path / "bad"
    root.mkdir()
    (root / "artifact.json").write_text("not json", encoding="utf-8")
    assert program_artifact.validate(root)["state"] == "refused"


def test_cli_writes_and_fails_closed(tmp_path, capsys):
    root = _artifact(tmp_path)
    assert program_artifact.main(["validate", str(root)]) == 0
    assert program_artifact.main(["validate", str(root), "--require-ready"]) == 0
    path = program_artifact.write(root)
    assert json.loads(path.read_text())["state"] == "ready"
    broken = _artifact(tmp_path / "broken", overrides={"parameters": []})
    assert program_artifact.main(["validate", str(broken), "--require-ready"]) == 2
    capsys.readouterr()
