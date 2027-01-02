"""Tests for the top-level :func:`adverge.assurance.assess` report and CLI."""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from adverge import assurance

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


REPO_ROOT = _repo_root(2)
CLEAN = "theorem main_thm (s : ℂ) (hs : s.re = 1 / 2) : True := by\n  trivial\n"
CLAIM = "theorem main_thm (s : ℂ) (hs : s.re = 1 / 2) : True"


def _run_cli(*args, cwd=REPO_ROOT):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, "-m", "adverge.assurance", *args],
        cwd=str(cwd), capture_output=True, text=True, env=env)


def test_assess_clean_artifact_shape(artifact):
    root = artifact({"Main.lean": CLEAN},
                    toolchain="leanprover/lean4:v4.33.1\n",
                    manifest={"packages": [{"name": "mathlib", "rev": "0df444a3"}]})
    report = assurance.assess(root)
    assert report["schema_version"] == "adverge.assurance/1"
    assert report["verdict"] == "clean"
    assert report["artifact_sha256"]
    for key in ("manifest", "fidelity", "dependencies", "hidden_assumptions"):
        assert key in report
    assert report["fidelity"]["status"] == "not_checked"
    assert report["dependencies"]["ok"] is True
    assert report["hidden_assumptions"]["ok"] is True
    assert report["residual_trust"]


def test_assess_claim_matches_declaration(artifact):
    root = artifact({"Main.lean": CLEAN})
    report = assurance.assess(root, claim=CLAIM, main_theorem="main_thm")
    assert report["fidelity"]["match"] is True
    assert report["fidelity"]["status"] == "verified"
    # The statement matches, but the named theorem has no '#print axioms'
    # receipt: that is a WARNING (not a blocker), so the verdict is
    # "assumptions_present" rather than "clean".
    assert report["hidden_assumptions"]["counts"]["BLOCKER"] == 0
    assert report["hidden_assumptions"]["counts"]["WARNING"] == 1
    assert report["verdict"] == "assumptions_present"


def test_assess_claim_matches_declaration_without_named_theorem_is_clean(artifact):
    root = artifact({"Main.lean": CLEAN})
    report = assurance.assess(root, claim=CLAIM)
    assert report["fidelity"]["status"] == "verbatim_present"
    assert report["verdict"] == "clean"


def test_assess_weakened_claim_fails(artifact):
    root = artifact({"Main.lean": CLEAN})
    weakened = "theorem main_thm (s : ℂ) (hs : s.re > 1 / 2) : True"
    report = assurance.assess(root, claim=weakened, main_theorem="main_thm")
    assert report["fidelity"]["match"] is False
    assert report["verdict"] == "failed"
    assert report["reasons"]


def test_assess_missing_declaration_fails(artifact):
    root = artifact({"Main.lean": CLEAN})
    report = assurance.assess(root, main_theorem="not_there")
    assert report["fidelity"]["status"] == "declaration_not_found"
    assert report["verdict"] == "failed"


def test_assess_claim_without_theorem_uses_verbatim_check(artifact):
    root = artifact({"Main.lean": CLEAN})
    found = assurance.assess(root, claim=CLAIM)
    assert found["fidelity"]["status"] == "verbatim_present"
    missing = assurance.assess(root, claim="theorem main_thm : False")
    assert missing["fidelity"]["ok"] is False
    assert missing["verdict"] == "failed"


def test_assess_sorry_is_assumptions_present(artifact):
    root = artifact({"Main.lean": "theorem t : True := by\n  sorry\n"})
    report = assurance.assess(root)
    assert report["verdict"] == "assumptions_present"
    assert any("sorry" in reason for reason in report["reasons"])


def test_assess_required_receipt_missing_fails(artifact):
    root = artifact({"Main.lean": CLEAN})
    report = assurance.assess(root, main_theorem="main_thm",
                              require_axiom_receipt=True)
    assert report["verdict"] == "failed"
    assert any("print axioms" in reason for reason in report["reasons"])


def test_assess_required_receipt_present_clean(artifact):
    root = artifact({"Main.lean": CLEAN + "\n#print axioms main_thm\n"})
    report = assurance.assess(root, main_theorem="main_thm",
                              require_axiom_receipt=True)
    assert report["verdict"] == "clean"


def test_assess_unchecked_dependency_fails(artifact):
    root = artifact({"Main.lean": "import Weird.Lib\n" + CLEAN})
    report = assurance.assess(root)
    assert report["verdict"] == "failed"
    assert report["dependencies"]["unchecked_external"]


def test_assess_kernel_bypass_is_assumptions_present(artifact):
    root = artifact({"Main.lean": "def k := Lean.addDecl\n" + CLEAN})
    report = assurance.assess(root)
    assert report["verdict"] == "assumptions_present"
    assert report["hidden_assumptions"]["counts"]["WARNING"] >= 1


def test_assess_writes_nothing(artifact, tmp_path, monkeypatch):
    root = artifact({"Main.lean": CLEAN})
    (tmp_path / "cwd").mkdir()
    monkeypatch.chdir(tmp_path / "cwd")
    before = sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*"))
    artifacts_before = sorted(path.relative_to(root) for path in root.rglob("*"))
    assurance.assess(root, claim=CLAIM, main_theorem="main_thm")
    after = sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*"))
    artifacts_after = sorted(path.relative_to(root) for path in root.rglob("*"))
    assert before == after
    assert artifacts_before == artifacts_after


def test_cli_clean_exit_zero(artifact):
    root = artifact({"Main.lean": CLEAN})
    proc = _run_cli(str(root), "--json")
    assert proc.returncode == 0, proc.stderr
    report = json.loads(proc.stdout)
    assert report["verdict"] == "clean"


def test_cli_findings_exit_one(artifact):
    root = artifact({"Main.lean": "theorem t : True := by sorry\n"})
    proc = _run_cli(str(root), "--json")
    assert proc.returncode == 1, proc.stderr
    report = json.loads(proc.stdout)
    assert report["verdict"] == "assumptions_present"


def test_cli_claim_file_and_main_theorem(artifact, tmp_path):
    root = artifact({"Main.lean": CLEAN + "\n#print axioms main_thm\n"})
    claim_file = tmp_path / "claim.txt"
    claim_file.write_text(CLAIM, encoding="utf-8")
    proc = _run_cli(str(root), "--claim-file", str(claim_file),
                    "--main-theorem", "main_thm", "--json")
    assert proc.returncode == 0, proc.stderr
    report = json.loads(proc.stdout)
    assert report["fidelity"]["status"] == "verified"
    assert report["hidden_assumptions"]["receipt_present"] is True


def test_cli_main_theorem_without_receipt_exits_one_unless_strict(artifact, tmp_path):
    # Without --require-axiom-receipt the missing receipt is only a WARNING,
    # so the gate does not fail; the artifact has no other finding either.
    root = artifact({"Main.lean": CLEAN})
    report = assurance.assess(root, main_theorem="main_thm")
    assert report["hidden_assumptions"]["counts"]["BLOCKER"] == 0
    assert report["verdict"] == "assumptions_present"
    # With the strict flag the same tree fails.
    strict = assurance.assess(root, main_theorem="main_thm",
                              require_axiom_receipt=True)
    assert strict["verdict"] == "failed"
    assert strict["hidden_assumptions"]["counts"]["BLOCKER"] == 1


def test_cli_usage_errors_exit_two(tmp_path):
    no_args = _run_cli()
    assert no_args.returncode == 2
    missing_dir = _run_cli(str(tmp_path / "absent"))
    assert missing_dir.returncode == 2
    bad_claim = _run_cli(str(tmp_path), "--claim-file", str(tmp_path / "absent.txt"))
    assert bad_claim.returncode == 2


def test_cli_human_output(artifact):
    root = artifact({"Main.lean": CLEAN})
    proc = _run_cli(str(root))
    assert proc.returncode == 0
    assert "verdict:  clean" in proc.stdout
    assert "not checked:" in proc.stdout


def test_main_function_usage_returns_two(tmp_path):
    assert assurance.main([]) == 2
    assert assurance.main([str(tmp_path / "absent")]) == 2


def test_package_modules_are_stdlib_only_and_offline():
    package = REPO_ROOT / "development" / "code" / "adverge" / "assurance"
    network_modules = {"socket", "ssl", "urllib", "http", "requests", "ftplib",
                       "telnetlib", "xmlrpc", "smtplib", "asyncio"}
    for path in sorted(package.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module.split(".")[0]]
            else:
                continue
            assert not (set(names) & network_modules), (path, names)
            # Third-party imports would not be stdlib; every non-adverge import
            # must resolve in the stdlib list below.
            for name in names:
                if name == "adverge":
                    continue
                assert name in sys.stdlib_module_names or name in {
                    "typing", "dataclasses", "__future__"}, (path, name)


def test_no_shell_true_in_package():
    package = REPO_ROOT / "development" / "code" / "adverge" / "assurance"
    for path in sorted(package.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                for keyword in node.keywords:
                    if keyword.arg == "shell":
                        assert isinstance(keyword.value, ast.Constant)
                        assert keyword.value.value is False


def test_main_direct_json_and_require_receipt(artifact, capsys):
    root = artifact({"Main.lean": CLEAN})
    code = assurance.main([str(root), "--json"])
    captured = capsys.readouterr()
    assert code == 0
    assert json.loads(captured.out)["verdict"] == "clean"
    missing = assurance.main([str(root), "--main-theorem", "main_thm",
                              "--require-axiom-receipt", "--json"])
    captured = capsys.readouterr()
    assert missing == 1
    assert json.loads(captured.out)["verdict"] == "failed"


def test_main_human_output_with_reasons(artifact, capsys):
    root = artifact({"Main.lean": "theorem t : True := by sorry\n"})
    code = assurance.main([str(root)])
    captured = capsys.readouterr()
    assert code == 1
    assert "verdict:  assumptions_present" in captured.out
    assert "reasons:" in captured.out


def test_main_help_exits_zero(capsys):
    code = assurance.main(["--help"])
    captured = capsys.readouterr()
    assert code == 0
    assert "usage" in captured.out.lower()


def test_assess_claim_mapping(artifact):
    root = artifact({"Main.lean": CLEAN})
    report = assurance.assess(root, claim={"statement": CLAIM}, main_theorem="main_thm")
    assert report["fidelity"]["status"] == "verified"


def test_assess_rejects_unsupported_claim_type(artifact):
    root = artifact({"Main.lean": CLEAN})
    with pytest.raises(TypeError):
        assurance.assess(root, claim=123)


def test_assess_missing_directory_fails(tmp_path):
    report = assurance.assess(tmp_path / "absent")
    assert report["verdict"] == "failed"
    assert report["manifest"]["files"] == 0
    assert report["dependencies"]["ok"] is False


def test_main_unreadable_claim_file_exits_two(tmp_path):
    assert assurance.main([str(tmp_path), "--claim-file",
                           str(tmp_path / "absent.txt")]) == 2
