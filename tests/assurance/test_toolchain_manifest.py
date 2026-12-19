"""Tests for :mod:`adverge.assurance.toolchain_manifest`."""

from __future__ import annotations

import sys

from adverge.assurance import proof_manifest, toolchain_manifest


def test_fully_pinned_lean_artifact(artifact):
    root = artifact({"Main.lean": "theorem t : True := by trivial\n"},
                    toolchain="leanprover/lean4:v4.33.1\n",
                    manifest={"packages": [
                        {"name": "mathlib", "rev": "0df444a3"},
                        {"name": "batteries", "rev": "abc123"},
                    ]})
    report = toolchain_manifest.record(root)
    assert report["reproducible"] is True
    assert report["unavailable_reason"] is None
    assert report["unpinned"] == []
    assert report["pinned"]["lean_toolchain"] == "leanprover/lean4:v4.33.1"
    assert report["pinned"]["lake_manifest_revs"] == {
        "batteries": "abc123", "mathlib": "0df444a3"}
    assert report["artifact_sha256"] == proof_manifest.scan(root)["artifact_sha256"]


def test_unpinned_artifact_is_honest(artifact):
    root = artifact({"Main.lean": "theorem t : True := by trivial\n"})
    report = toolchain_manifest.record(root)
    assert report["reproducible"] is False
    assert report["artifact_sha256"]
    assert report["unpinned"]
    assert report["unavailable_reason"]
    assert any("lean-toolchain" in reason for reason in report["unpinned"])
    assert report["checker"]["available"] is False


def test_empty_artifact_has_no_invented_hash(artifact):
    root = artifact({"README.md": "no formal sources\n"})
    report = toolchain_manifest.record(root)
    assert report["artifact_sha256"] is None
    assert report["reproducible"] is False
    assert "no formal source" in report["unavailable_reason"]


def test_missing_artifact_directory_is_unavailable(artifact, tmp_path):
    report = toolchain_manifest.record(tmp_path / "absent")
    assert report["reproducible"] is False
    assert report["artifact_sha256"] is None
    assert "does not exist" in report["unavailable_reason"]
    assert report["unpinned"]


def test_unparsable_manifest_is_reported_not_guessed(artifact):
    root = artifact({"Main.lean": "def a := 1\n"},
                    toolchain="leanprover/lean4:v4.33.1\n",
                    manifest="{not json")
    report = toolchain_manifest.record(root)
    assert any("unparsable" in reason for reason in report["unpinned"])
    assert "lake_manifest_revs" not in report["pinned"]
    assert report["reproducible"] is True  # lean-toolchain still pins the build


def test_package_without_revision_is_unpinned(artifact):
    root = artifact({"Main.lean": "def a := 1\n"},
                    manifest={"packages": [{"name": "mathlib"}]})
    report = toolchain_manifest.record(root)
    assert report["pinned"]["lake_manifest_revs"] == {"mathlib": None}
    assert any("mathlib" in reason for reason in report["unpinned"])


def test_checker_version_recorded(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    report = toolchain_manifest.record(root, checker=[sys.executable])
    assert report["checker"]["available"] is True
    assert report["checker"]["version"].startswith("Python")
    assert report["pinned"]["checker"]["version"].startswith("Python")
    assert report["reproducible"] is True


def test_missing_checker_is_unavailable_not_invented(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    report = toolchain_manifest.record(
        root, checker=["definitely-not-a-real-checker-xyz"])
    assert report["checker"]["available"] is False
    assert report["checker"]["version"] is None
    assert any("checker version unavailable" in reason for reason in report["unpinned"])


def test_extra_pins_are_recorded_verbatim(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    report = toolchain_manifest.record(
        root, extra={"judge_version": "nanoda 0.4.2", "exporter": "lean4export 3.1.0"})
    assert report["pinned"]["judge_version"] == "nanoda 0.4.2"
    assert report["pinned"]["exporter"] == "lean4export 3.1.0"
    assert report["reproducible"] is True


def test_read_pinned_dependency_names(artifact):
    root = artifact({"Main.lean": "import Mathlib\n"},
                    manifest={"packages": [{"name": "mathlib", "rev": "abc"}]},
                    pinned=["ExtLib", "Other.Lib"])
    names = toolchain_manifest.read_pinned_dependency_names(root)
    assert names["mathlib"] == "lake-manifest.json"
    assert names["ExtLib"] == "pinned_dependencies.txt"
    assert names["Other.Lib"] == "pinned_dependencies.txt"


def test_record_is_deterministic(artifact):
    root = artifact({"Main.lean": "def a := 1\n"},
                    toolchain="leanprover/lean4:v4.33.1\n")
    assert toolchain_manifest.record(root) == toolchain_manifest.record(root)


def test_invalid_checker_command_is_unavailable(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    report = toolchain_manifest.record(root, checker=[])
    assert report["checker"]["available"] is False
    assert "invalid checker command" in report["checker"]["reason"]
    assert any("checker version unavailable" in reason for reason in report["unpinned"])


def test_failing_checker_output_is_not_pinned_as_version(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    script = "import sys; print('pretend-version 1.2.3'); sys.exit(1)"
    report = toolchain_manifest.record(root, checker=[sys.executable, "-c", script])
    assert report["checker"]["exit"] == 1
    assert report["checker"]["version"] == "pretend-version 1.2.3"
    assert "checker" not in report["pinned"]
    assert any("non-zero exit" in reason for reason in report["unpinned"])


def test_checker_without_output_is_not_pinned(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    report = toolchain_manifest.record(root, checker=[sys.executable, "-c", "pass"])
    assert report["checker"]["available"] is True
    assert report["checker"]["version"] is None
    assert any("no version output" in reason for reason in report["unpinned"])


def test_lakefile_and_json_pins(artifact):
    root = artifact({
        "Main.lean": "import Fancy\nimport ExtLib\n",
        "lakefile.lean": "require Fancy from git \"https://example.invalid/fancy\"\n",
        "lakefile.toml": 'name = "TomlPinned"\n',
    })
    (root / "pinned_dependencies.json").write_text('["ExtLib"]')
    names = toolchain_manifest.read_pinned_dependency_names(root)
    assert names["Fancy"] == "lakefile.lean"
    assert names["TomlPinned"] == "lakefile.toml"
    assert names["ExtLib"] == "pinned_dependencies.json"


def test_oversized_toolchain_file_is_reported(artifact):
    root = artifact({"Main.lean": "def a := 1\n"})
    (root / "lean-toolchain").write_text("x" * (70 * 1024))
    report = toolchain_manifest.record(root)
    assert report["pinned"].get("lean_toolchain") is None
    assert any("lean-toolchain" in reason for reason in report["unpinned"])


def test_lake_manifest_packages_not_a_list(artifact):
    root = artifact({"Main.lean": "def a := 1\n"},
                    manifest={"packages": {"mathlib": "abc"}})
    report = toolchain_manifest.record(root)
    assert any("no packages list" in reason for reason in report["unpinned"])
    assert "lake_manifest_revs" not in report["pinned"]
