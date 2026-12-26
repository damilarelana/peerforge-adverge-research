"""Tests for :mod:`adverge.assurance.dependency_audit`."""

from __future__ import annotations

from adverge.assurance import dependency_audit


def test_closed_artifact(artifact):
    root = artifact({
        "Main.lean": "import Helper\nimport Helper\n",
        "Helper.lean": "def h := 1\n",
    })
    report = dependency_audit.audit(root, strict=True)
    assert report["ok"] is True
    assert report["closed"] is True
    assert report["counts"] == {"in_artifact": 2, "pinned_external": 0,
                                 "unchecked_external": 0}
    assert report["pinned_external"] == []
    assert report["verdict"] == "closed"


def test_pinned_external_dependency(artifact):
    root = artifact({"Main.lean": "import Mathlib.Algebra\nimport Batteries\n"},
                    manifest={"packages": [
                        {"name": "mathlib", "rev": "abc"},
                        {"name": "batteries", "rev": "def"},
                    ]})
    report = dependency_audit.audit(root, strict=True)
    assert report["ok"] is True
    assert report["closed"] is True
    classes = {entry["dependency"]: entry["classification"]
               for entry in report["dependencies"]}
    assert classes == {"Mathlib.Algebra": "pinned_external",
                       "Batteries": "pinned_external"}
    assert report["pinned_sources"]["mathlib"] == "lake-manifest.json"


def test_declared_pinned_file(artifact):
    root = artifact({"Main.lean": "import FancyLib\n"},
                    pinned=["FancyLib"])
    report = dependency_audit.audit(root, strict=True)
    assert report["closed"] is True
    assert report["counts"]["pinned_external"] == 1
    assert report["pinned_sources"]["FancyLib"] == "pinned_dependencies.txt"


def test_unchecked_external_fails_closed_under_strict(artifact):
    root = artifact({"Main.lean": "import Weird.Thing\n"})
    strict = dependency_audit.audit(root, strict=True)
    assert strict["ok"] is False
    assert strict["closed"] is False
    assert strict["verdict"] == "open"
    assert strict["unchecked_external"][0]["dependency"] == "Weird.Thing"
    assert any("unchecked external" in reason for reason in strict["reasons"])
    lenient = dependency_audit.audit(root, strict=False)
    assert lenient["ok"] is True
    assert lenient["closed"] is False


def test_commented_out_import_is_not_a_dependency(artifact):
    root = artifact({"Main.lean": (
        "-- import Wraith\n"
        "/- import Phantom -/\n"
        "def a := 1\n")})
    report = dependency_audit.audit(root, strict=True)
    assert report["dependencies"] == []
    assert report["closed"] is True


def test_coq_require_lines(artifact):
    root = artifact({
        "Main.v": "Require Import Local.\nRequire Import External.Lib.\n",
        "Local.v": "Theorem t : True. Proof. trivial. Qed.\n",
    })
    report = dependency_audit.audit(root, strict=True)
    classes = {entry["dependency"]: entry["classification"]
               for entry in report["dependencies"]}
    assert classes == {"Local": "in_artifact", "External.Lib": "unchecked_external"}


def test_isabelle_and_generic_imports(artifact):
    root = artifact({
        "Main.thy": "imports Main Aux\n",
        "Aux.thy": "theory Aux\nbegin\nend\n",
        "Script.smt2": "import SMTLib\n",
    })
    report = dependency_audit.audit(root, strict=True)
    classes = {entry["dependency"]: entry["classification"]
               for entry in report["dependencies"]}
    assert classes["Main"] == "in_artifact"
    assert classes["Aux"] == "in_artifact"
    assert classes["SMTLib"] == "unchecked_external"


def test_no_formal_sources_cannot_determine(artifact):
    root = artifact({"README.md": "nothing here\n"})
    report = dependency_audit.audit(root, strict=True)
    assert report["ok"] is False
    assert report["verdict"] == "cannot_determine"
    assert report["dependencies"] == []


def test_self_import_of_imported_module(artifact):
    # A module importing itself is in_artifact (the closure is not open); a
    # cycle detector is out of scope for this audit and must be named as a gap.
    root = artifact({"Main.lean": "import Main\n"})
    report = dependency_audit.audit(root, strict=True)
    assert report["closed"] is True
    assert report["counts"]["in_artifact"] == 1


def test_lakefile_require_pins_dependency(artifact):
    root = artifact({
        "Main.lean": "import Fancy\n",
        "lakefile.lean": "require Fancy from git \"https://example.invalid/fancy\"\n",
    })
    report = dependency_audit.audit(root, strict=True)
    assert report["closed"] is True
    assert report["counts"]["pinned_external"] >= 1
    assert report["pinned_sources"]["Fancy"] == "lakefile.lean"


def test_pinned_dependencies_json(artifact):
    root = artifact({"Main.lean": "import ExtLib\n"},
                    manifest=None)
    (root / "pinned_dependencies.json").write_text('{"ExtLib": {"rev": "abc"}}')
    report = dependency_audit.audit(root, strict=True)
    assert report["closed"] is True
    assert report["pinned_sources"]["ExtLib"] == "pinned_dependencies.json"


def test_agda_tla_and_generic_imports(artifact):
    root = artifact({
        "A.agda": "open import Data.Nat\n",
        "T.tla": "EXTENDS Naturals, Sequences\n",
        "S.smt2": "from solver import thing\n",
    })
    report = dependency_audit.audit(root, strict=True)
    classes = {entry["dependency"]: entry["classification"]
               for entry in report["dependencies"]}
    assert classes["Data.Nat"] == "unchecked_external"
    assert classes["Naturals"] == "unchecked_external"
    assert classes["Sequences"] == "unchecked_external"
    assert classes["solver"] == "unchecked_external"


def test_nested_lean_module_resolves(artifact):
    root = artifact({"Main.lean": "import Foo.Bar\n", "Foo/Bar.lean": "def bar := 1\n"})
    report = dependency_audit.audit(root, strict=True)
    assert report["closed"] is True
    assert report["dependencies"][0]["reason"] == "resolves to Foo/Bar.lean"


TOOLCHAIN_PIN = "leanprover/lean4:v4.33.1\n"


def test_toolchain_modules_are_pinned_when_toolchain_is_pinned(artifact):
    # ``Lean``/``Lean.*``, ``Init``/``Init.*`` and ``Std``/``Std.*`` ship with
    # the pinned Lean toolchain: they are not an unpinned external library.
    root = artifact(
        {"Main.lean": (
            "import Lean\n"
            "import Lean.LibrarySuggestions.Basic\n"
            "import Lean.Elab.Command\n"
            "import Init\n"
            "import Init.Data.List\n"
            "import Std\n"
            "import Std.Tactic\n")},
        toolchain=TOOLCHAIN_PIN)
    report = dependency_audit.audit(root, strict=True)
    assert report["ok"] is True
    assert report["closed"] is True
    assert report["counts"] == {"in_artifact": 0, "pinned_external": 7,
                                 "unchecked_external": 0}
    assert report["unchecked_external"] == []
    assert report["lean_toolchain"] == "leanprover/lean4:v4.33.1"
    assert report["toolchain_imports"] == [
        "Init", "Init.Data.List", "Lean", "Lean.Elab.Command",
        "Lean.LibrarySuggestions.Basic", "Std", "Std.Tactic"]
    for entry in report["pinned_external"]:
        assert entry["reason"] == "toolchain"


def test_toolchain_modules_are_unchecked_without_a_pin(artifact):
    root = artifact({"Main.lean": "import Lean.Elab.Command\n"})
    report = dependency_audit.audit(root, strict=True)
    assert report["ok"] is False
    assert report["closed"] is False
    assert report["counts"]["unchecked_external"] == 1
    assert report["toolchain_imports"] == []
    assert report["lean_toolchain"] is None
    assert report["unchecked_external"][0]["reason"] == \
        "not in the artifact and not declared pinned"


def test_toolchain_namespace_matches_on_boundaries_only(artifact):
    # ``Leaner``/``Initial``/``Standard`` are ordinary external modules, not
    # toolchain libraries.
    root = artifact(
        {"Main.lean": (
            "import Leaner\n"
            "import Initial\n"
            "import Standard\n"
            "import LeanX.Foo\n")},
        toolchain=TOOLCHAIN_PIN)
    report = dependency_audit.audit(root, strict=True)
    assert report["toolchain_imports"] == []
    assert report["counts"]["unchecked_external"] == 4
    assert report["ok"] is False


def test_toolchain_namespace_is_lean_only(artifact):
    # A Coq ``Require Import Lean.`` is not a Lean toolchain module.
    root = artifact({"Main.v": "Require Import Lean.\n"},
                    toolchain=TOOLCHAIN_PIN)
    report = dependency_audit.audit(root, strict=True)
    assert report["toolchain_imports"] == []
    assert report["counts"]["unchecked_external"] == 1


def test_lake_manifest_pin_still_wins_over_toolchain(artifact):
    # A package that is explicitly pinned in the manifest keeps its manifest
    # reason; the toolchain classification is a fallback for modules no
    # manifest names.
    root = artifact({"Main.lean": "import Mathlib.Algebra\nimport Lean\n"},
                    toolchain=TOOLCHAIN_PIN,
                    manifest={"packages": [{"name": "mathlib", "rev": "abc"}]})
    report = dependency_audit.audit(root, strict=True)
    reasons = {entry["dependency"]: entry["reason"] for entry in report["dependencies"]}
    assert reasons["Mathlib.Algebra"] == "named in lake-manifest.json"
    assert reasons["Lean"] == "toolchain"
