"""PART 381 — the specification gate for the assurance-closure wave.

PART 381 appends the build record of the wave that closed the remaining
assurance queue: the generator axiom-receipt contract (marker, parser grammar,
the blocker set, the statement hook, the prompt injection and the gate
folding), the portable receipt format and its canonical payload, the standalone
second-host verifier, the isolation-hardened re-check with bubblewrap and its
honest fresh-copy fallback, and the measured Lean replay and Comparator status
recorded as an input.

Two kinds of assertion sit on moving constants and are therefore derived from
the bytes rather than pinned to a literal (INV-5625: a gate that tests a
superseded constant is repointed at the current artifact, not deleted). The
*terminal Part* is whichever `# PART` heading is highest and has a matching
END-SPEC marker; the *tail cursor* is the next-free triple named by that
terminal Part's own banner. Appending a later Part moves both without editing
this Part's content assertions, because `_part()` scopes the slice to PART 381's
own section.

The evidence assertions read the shipped tree and the shipped modules, so the
Part cannot quote a constant, a blocker kind, a parser form, a receipt field, an
isolation fact or a replay measurement that does not exist: the parser and the
blocker set are exercised against the module, the prompt injection against the
real builder, the gate folding against the real gate, the receipt schema and
tamper detection against the real builder/verifier, the standalone verifier by
executing it under `python3 -I` from a non-repository cwd, and the replay facts
against the committed receipt document.

Run: python3 -m pytest -q tests/test_part381_spec.py
"""

from __future__ import annotations

import ast
import copy
import functools
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
LIVE = CHECKOUT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
ARCHIVE = CHECKOUT / "design/specs/archive/adverge_research_creation_plan_v9.10-spec.md"

MARKER = "\n# END-SPEC ADDENDUM — PART 381\n"
HEADING = ("# PART 381 — THE ASSURANCE CLOSURE: THE GENERATOR AXIOM-RECEIPT "
           "CONTRACT, PORTABLE RECEIPTS, THE ISOLATED RE-CHECK, THE STANDALONE "
           "SECOND-HOST VERIFIER AND THE MEASURED LEAN REPLAY RECEIPT")

FIRST_INV, LAST_INV = 6260, 6277

LEAN_DECL = "theorem main_thm : True := by trivial\n"
CLEAN_OUTPUT = "'Main.main_thm' does not depend on any axioms\n"


@functools.lru_cache(maxsize=1)
def _text() -> str:
    return LIVE.read_text(encoding="utf-8")


@functools.lru_cache(maxsize=1)
def _terminal_part() -> int:
    """The document's current terminal Part, read from the bytes (INV-5625)."""
    text = _text()
    headings = [int(n) for n in re.findall(r"^# PART (\d+)", text, re.M)]
    markers = [int(n) for n in re.findall(
        r"^# END-SPEC ADDENDUM — PART (\d+)", text, re.M)]
    assert headings, "no # PART heading in the document"
    assert markers, "no END-SPEC ADDENDUM marker in the document"
    assert max(headings) == max(markers), (
        "the highest PART heading (%d) and the highest END-SPEC marker (%d) "
        "disagree" % (max(headings), max(markers)))
    return max(headings)


@functools.lru_cache(maxsize=1)
def _part() -> str:
    """The PART 381 section only, from its marker to a later Part's marker."""
    text = _text()
    assert MARKER in text, "the END-SPEC ADDENDUM marker for PART 381 is absent"
    part = text.split(MARKER, 1)[1].lstrip("\n")
    assert part.startswith(HEADING), "the PART 381 heading does not follow its marker"
    later = re.split(r"\n# END-SPEC ADDENDUM — PART \d+\n", part)
    if len(later) > 1:
        part = later[0] + "\n"
    return part


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# ── the terminal Part and its banner ──────────────────────────────────────


def test_the_terminal_part_is_at_least_381():
    text = _text()
    assert _terminal_part() >= 381, _terminal_part()
    assert text.count(HEADING) == 1, "PART 381's heading is not unique"
    assert text.index(HEADING) > text.rindex("**End of PART 380.**"), (
        "PART 381 does not follow PART 380")


def test_the_first_line_names_the_terminal_part():
    first = _text().splitlines()[0]
    assert first.startswith("# PEERFORGE ADVERGE v9.10"), first
    assert "PART %d TERMINAL" % _terminal_part() in first, first


def test_the_end_marker_precedes_the_heading():
    text = _text()
    assert text.count(MARKER) == 1, (
        "PART 381's marker appears %d times" % text.count(MARKER))
    assert text.index(MARKER) < text.index(HEADING)


def test_the_tail_declares_the_next_free_triple():
    """The tail cursor is read from the terminal Part's own banner (INV-5625)."""
    text = _text()
    # The document ends with the terminal cursor block, whose last line is its
    # END marker; the next-free statement is the block's own line.
    tail = [line for line in text.splitlines()
            if line.startswith("**Next free:**")][-1]
    terminal = _terminal_part()
    banner = re.search(
        r"^> \*\*Next free after PART %d:\*\* PART (\d+); INV-(\d+); CHK-(\d+)\.$"
        % terminal, text, re.M)
    assert banner, (
        "the terminal Part %d has no 'Next free after PART' banner" % terminal)
    expected = "**Next free:** PART %s · INV-%s · CHK-%s." % banner.groups()
    assert tail == expected, tail


def test_the_allocation_line_states_the_range_and_the_chk_cursor():
    part = _part()
    banner = next(line for line in part.splitlines()
                  if "Identifier allocation:" in line)
    assert "PART 381; INV-6260..6277 (18)" in banner, banner
    assert "mints no CHK" in banner, banner
    assert "CHK-1615..1642" in banner, "the carried CHK range is not stated"
    assert "CHK-1643" in banner, "the free CHK cursor is not stated"


# ── identifiers: eighteen invariants, no minted CHK ───────────────────────


def test_every_invariant_6260_to_6277_is_defined_exactly_once():
    part = _part()
    rows = [int(n) for n in re.findall(r"^\| INV-(\d+) \|", part, re.M)]
    defined = [n for n in rows if FIRST_INV <= n <= LAST_INV]
    assert sorted(defined) == list(range(FIRST_INV, LAST_INV + 1)), sorted(defined)
    assert len(defined) == len(set(defined)) == 18, "an invariant row is duplicated"
    assert max(rows) == LAST_INV, "PART 381 defines an id above its allocation"
    assert not re.search(r"^\| INV-%d \|" % (LAST_INV + 1), part, re.M)


def test_no_chk_is_minted_and_the_next_free_check_stays_1643():
    part = _part()
    minted = [int(n) for n in re.findall(r"\|\s*CHK-(\d+)\s*\|", part)]
    assert minted == [], "PART 381 mints a CHK row: %s" % sorted(set(minted))
    assert "CHK-1643" in part, "the free cursor is not named"


def test_the_archive_copy_is_the_same_build_record():
    assert LIVE.is_file() and ARCHIVE.is_file()
    assert LIVE.read_bytes() == ARCHIVE.read_bytes(), (
        "the archive copy of the specification is not byte-identical to the live "
        "one; re-copy it after the resync")


# ── the required sections ────────────────────────────────────────────────


REQUIRED_HEADINGS = (
    "## 381.0 Identity, the wave, and what this Part does not claim",
    "## 381.1 (a) The generator axiom-receipt contract",
    "## 381.2 (b) Portable receipts and the isolated re-check",
    "## 381.3 (c) The Lean replay and Comparator status",
    "## 381.4 (d) The queue disposition: four entries shipped, one genuinely "
    "hardware-bound step",
    "## 381.5 Invariants — INV-6260..6277",
    "## 381.6 The wave's checks and regression tests; no CHK minted",
    "## 381.7 Files landed by the wave",
    "## 381.8 Residual limits (named, not hidden)",
    "## 381.9 Reproduction and measured gates",
    "## 381.10 Banner provenance",
)


def test_the_required_sections_are_present():
    part = _part()
    missing = [heading for heading in REQUIRED_HEADINGS if heading not in part]
    assert missing == [], "PART 381 omits section(s): %s" % missing


# ── the file anchors: the wave's shipped files and records ───────────────


ANCHOR_FILES = (
    "adverge/assurance/generator_contract.py",
    "adverge/assurance/receipt.py",
    "scripts/verify_assurance_receipt.py",
    "adverge/assurance/recheck.py",
    "adverge/assurance/pipeline_gate.py",
    "adverge/assurance/__init__.py",
    "adverge/runner/prompts.py",
    "adverge/runner/engine.py",
    "docs/assurance.md",
    "docs/qa/ASSURANCE_LESSONS_RH_2026-11-20.md",
    "docs/qa/LEAN_REPLAY_2026-11-21.md",
    "tests/assurance/test_generator_contract.py",
    "tests/assurance/test_receipt.py",
    "tests/assurance/test_isolated_recheck.py",
    "tests/assurance/test_pipeline_gate.py",
    "tests/test_part381_spec.py",
)


def test_every_anchor_file_exists_and_is_named_by_the_part():
    part = _part()
    for rel in ANCHOR_FILES:
        assert (ROOT / rel).is_file(), "the anchor file is missing: %s" % rel
        assert rel in part, "PART 381 omits the anchor %s" % rel


# ── (a) the generator contract ──────────────────────────────────────────


def test_the_generator_contract_constants_and_parser_grammar():
    from adverge.assurance import generator_contract as contract

    assert contract.PROOF_RECEIPT_MARKER == "#print axioms"
    assert contract.DEFAULT_DISALLOWED_AXIOMS == (
        "sorryAx", "Lean.ofReduceBool", "Lean.trustCompiler")
    assert contract.RECEIPT_TEXT_EXTENSIONS == (".txt", ".log", ".out", ".stdout")

    parsed = contract.parse_axiom_receipts(
        "'Main.main_thm' depends on axioms: [propext, Quot.sound]\n"
        "'Main.main_thm' does not depend on any axioms\n"
        "'broken' depends on axioms without a bracketed list\n"
        "some unrelated build prose\n")
    assert [r["theorem"] for r in parsed["receipts"]] == [
        "Main.main_thm", "Main.main_thm"]
    assert parsed["receipts"][0]["axioms"] == ["propext", "Quot.sound"]
    assert parsed["receipts"][1]["axioms"] == []
    assert [u["line"] for u in parsed["unparsed"]] == [3]
    assert parsed["unparsed"][0]["reason"]
    assert parsed["commands"] == []

    wrapped = contract.parse_axiom_receipts(
        "'Main.main_thm' depends on axioms: [propext,\n Classical.choice]")
    assert wrapped["unparsed"] == []
    assert wrapped["receipts"][0]["axioms"] == ["propext", "Classical.choice"]

    command_only = contract.parse_axiom_receipts("#print axioms main_thm\n")
    assert command_only["receipts"] == []
    assert command_only["commands"] == [
        {"theorem": "main_thm", "line": 1, "verbatim": "#print axioms main_thm"}]

    placeholder = contract.parse_axiom_receipts(
        "'Main.main_thm' depends on axioms: [<comma-separated axiom names>]")
    assert placeholder["receipts"] == []
    assert "placeholder" in placeholder["unparsed"][0]["reason"]


def test_the_receipt_blockers_are_the_shipped_blockers():
    from adverge.assurance import generator_contract as contract

    def kinds(report):
        return {blocker["kind"] for blocker in report["blockers"]}

    missing = contract.require_receipt("main_thm", {"Main.lean": LEAN_DECL})
    assert missing["ok"] is False
    assert kinds(missing) == {"axiom_receipt_missing"}

    command_only = contract.require_receipt(
        "main_thm", {"Main.lean": LEAN_DECL + "#print axioms main_thm\n"})
    assert "command line alone is not a receipt" in command_only["reasons"][0]

    foreign = contract.require_receipt(
        "main_thm",
        {"Main.lean": LEAN_DECL + "'other_thm' does not depend on any axioms\n"})
    assert "another theorem" in foreign["reasons"][0]

    disallowed = contract.require_receipt(
        "main_thm",
        {"Main.lean": LEAN_DECL
         + "'Main.main_thm' depends on axioms: [sorryAx]\n"})
    assert kinds(disallowed) == {"disallowed_axiom"}

    clean = contract.require_receipt(
        "main_thm", {"Main.lean": LEAN_DECL + CLEAN_OUTPUT})
    assert clean["ok"] is True

    ambiguous = contract.require_receipt(
        "main_thm", {"A.lean": LEAN_DECL, "B.lean": LEAN_DECL},
        expected_statement="theorem main_thm : True")
    assert "statement_ambiguous" in kinds(ambiguous)

    mismatch = contract.require_receipt(
        "main_thm", {"Main.lean": LEAN_DECL + CLEAN_OUTPUT},
        expected_statement="theorem main_thm : False")
    assert "statement_mismatch" in kinds(mismatch)

    not_proof_shaped = contract.require_receipt("main_thm", {})
    assert not_proof_shaped["ok"] is True
    assert not_proof_shaped["proof_shaped"] is False


def test_the_contract_text_is_deterministic_and_prompt_injection_is_conditional():
    from adverge.assurance import generator_contract as contract
    from adverge.runner import prompts

    text = contract.contract_text("main_thm")
    assert text == contract.contract_text("main_thm")
    assert "#print axioms main_thm" in text
    assert "does not depend on any axioms" in text
    assert "depends on axioms" in text
    assert "weaker claim" in text

    baseline = prompts.generate_prompt(
        "Prove it", role="generator", round_num=2,
        prior_objections=["name the axiom"])
    assert baseline == prompts.generate_prompt(
        "Prove it", role="generator", round_num=2,
        prior_objections=["name the axiom"], main_theorem="")
    assert baseline == prompts.generate_prompt(
        "Prove it", role="generator", round_num=2,
        prior_objections=["name the axiom"], main_theorem="   ")
    assert "AXIOM RECEIPT CONTRACT" not in baseline

    injected = prompts.generate_prompt("Prove it", main_theorem="main_thm")
    assert text in injected
    quoted = injected.split(prompts.TASK_OPEN, 1)[1].split(
        prompts.TASK_CLOSE, 1)[0]
    assert "AXIOM RECEIPT CONTRACT" not in quoted
    assert injected.index("AXIOM RECEIPT CONTRACT") < injected.index("OUTPUT")

    assert prompts.declared_main_theorem(
        {"assurance": {"main_theorem": "cfg_thm"}},
        {"main_theorem": "session_thm"}) == "session_thm"
    assert prompts.declared_main_theorem(
        {"assurance": {"main_theorem": "cfg_thm"}}, {}) == "cfg_thm"
    assert prompts.declared_main_theorem({"assurance": {"main_theorem": 3}}, {}) == ""


def _gate(tmp: Path, files, block):
    from adverge.assurance.pipeline_gate import apply_assurance_gate

    root = tmp / "artifact"
    root.mkdir(parents=True, exist_ok=True)
    for rel, body in files.items():
        target = root / rel
        target.write_text(body, encoding="utf-8")
    result = {"task_id": "t", "status": "completed"}
    apply_assurance_gate(root, result, {"assurance": block})
    return result, root


def test_the_gate_folds_a_contract_failure_only_when_required(tmp_path):
    base = {"enabled": True, "strict": True, "main_theorem": "main_thm"}
    required = dict(base, require_axiom_receipt=True)
    receipt_and_output = {"Main.lean": LEAN_DECL + "#print axioms main_thm\n"
                          + CLEAN_OUTPUT}

    clean, _ = _gate(tmp_path / "clean", receipt_and_output, required)
    attachment = clean["assurance"]
    assert attachment["state"] == "clean", attachment
    assert attachment["blocked"] is False
    assert attachment["generator_contract"]["ok"] is True

    command_only, _ = _gate(
        tmp_path / "command", {"Main.lean": LEAN_DECL + "#print axioms main_thm\n"},
        required)
    failed = command_only["assurance"]
    assert failed["state"] == "failed"
    assert failed["blocked"] is True
    assert failed["verdict"] == "clean", (
        "the lexical assess() verdict is preserved; the contract is the failure")
    assert any("command line alone is not a receipt" in reason
               for reason in failed["reasons"])

    off, _ = _gate(tmp_path / "off",
                   {"Main.lean": LEAN_DECL + "#print axioms main_thm\n"}, base)
    assert "generator_contract" not in off["assurance"]

    default_off, root = _gate(tmp_path / "default", {"Main.lean": LEAN_DECL}, {})
    assert "assurance" not in default_off
    assert not (root / "assurance_report.json").exists()


# ── (b) portable receipts, the verifier and the isolated re-check ───────


def test_the_receipt_schema_and_canonical_payload_are_the_shipped_ones():
    from adverge.assurance import receipt as receipt_mod

    assert receipt_mod.RECEIPT_SCHEMA == "adverge.assurance.receipt/1"
    for field in ("schema", "artifact", "checker", "verdict", "toolchain",
                  "statement_fidelity", "axiom_receipts", "environment",
                  "host_fingerprint", "limits", "warnings"):
        assert field in receipt_mod.HASHED_FIELDS, field
    assert receipt_mod.REQUIRED_FIELDS == receipt_mod.HASHED_FIELDS + (
        "created_at", "receipt_sha256")
    assert receipt_mod.DEFAULT_RECEIPT_NAME == "assurance_receipt.json"
    assert receipt_mod.LIMITS

    part = _part()
    for token in ("receipt_sha256", "canonical payload", "host_fingerprint",
                  "tree_sha256", "created_at"):
        assert token in part, "PART 381 omits the receipt fact %r" % token


def test_the_receipt_verifies_an_artifact_and_detects_a_tamper(tmp_path):
    from adverge.assurance import receipt as receipt_mod

    root = tmp_path / "artifact"
    root.mkdir()
    (root / "Main.lean").write_text(LEAN_DECL, encoding="utf-8")
    (root / "check.sh").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    checker = {"identity": "tiny-checker", "command": ["/bin/sh", "check.sh"],
               "exit": 0, "verdict": "pass"}
    record = receipt_mod.build_receipt(
        root, checker, "pass", main_theorem="main_thm")

    assert record["schema"] == receipt_mod.RECEIPT_SCHEMA
    assert [entry["path"] for entry in record["artifact"]["files"]] == [
        "Main.lean", "check.sh"]
    assert record["artifact"]["tree_sha256"]
    assert receipt_mod._is_sha256(record["receipt_sha256"])
    assert receipt_mod._is_sha256(
        record["host_fingerprint"]["hostname_sha256"])
    assert os.uname().nodename not in json.dumps(record)

    again = receipt_mod.build_receipt(
        root, checker, "pass", main_theorem="main_thm")
    assert again["receipt_sha256"] == record["receipt_sha256"], (
        "the timestamp must not enter the canonical payload")
    payload = receipt_mod.canonical_payload(record)
    assert "created_at" not in payload and "receipt_sha256" not in payload

    ok = receipt_mod.verify_receipt(record, root)
    assert ok["ok"] is True, ok["mismatches"]
    assert ok["self_hash_ok"] is True and ok["artifact_checked"] is True

    tampered = copy.deepcopy(record)
    tampered["checker"]["exit"] = 1
    bad_record = receipt_mod.verify_receipt(tampered)
    assert bad_record["ok"] is False
    assert bad_record["self_hash_ok"] is False

    (root / "Main.lean").write_text(LEAN_DECL + "-- tampered\n",
                                    encoding="utf-8")
    bad_artifact = receipt_mod.verify_receipt(record, root)
    assert bad_artifact["ok"] is False
    kinds = [entry["kind"] for entry in bad_artifact["mismatches"]]
    assert "modified" in kinds and "tree-digest-mismatch" in kinds


def test_the_standalone_verifier_is_stdlib_only_and_exits_zero_one_two(tmp_path):
    source = _read("scripts/verify_assurance_receipt.py")
    tree = ast.parse(source)
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module.split(".")[0])
    assert imports <= {"__future__", "argparse", "datetime", "hashlib",
                       "json", "os", "re", "shlex", "sys", "typing"}, imports
    assert "adverge" not in imports
    assert "add_subparsers" not in source, (
        "the standalone verifier must take the receipt positionally; its doc "
        "procedure is the positional form")

    from adverge.assurance import receipt as receipt_mod

    root = tmp_path / "artifact"
    root.mkdir()
    (root / "Main.lean").write_text(LEAN_DECL, encoding="utf-8")
    record = receipt_mod.build_receipt(
        root, {"identity": "c", "command": ["/bin/sh", "x"], "exit": 0,
               "verdict": "pass"}, "pass")
    receipt_path = receipt_mod.export_receipt(
        record, tmp_path / "assurance_receipt.json")

    script = CHECKOUT / "development" / "code" / "scripts" / "verify_assurance_receipt.py"
    cwd = tmp_path / "second-host"
    cwd.mkdir()

    def run(*argv):
        return subprocess.run(
            [sys.executable, "-I", str(script), *argv],
            capture_output=True, text=True, cwd=str(cwd))

    verified = run(str(receipt_path), "--artifact-dir", str(root))
    assert verified.returncode == 0, verified.stderr
    assert "result:        OK" in verified.stdout

    (root / "Main.lean").write_text(LEAN_DECL + "-- tampered\n",
                                    encoding="utf-8")
    tampered = run(str(receipt_path), "--artifact-dir", str(root))
    assert tampered.returncode == 1
    assert "MISMATCH" in tampered.stdout

    missing = run(str(tmp_path / "absent.json"))
    assert missing.returncode == 2

    part = _part()
    assert "exit 0/1/2" in part or ("exit `0`" in part and "`1` mismatch" in part)
    assert "no repository import" in part


def test_the_isolated_recheck_records_the_fresh_copy_fallback(tmp_path):
    from adverge.assurance import recheck

    status = recheck.bwrap_status()
    assert set(status) >= {"available", "path", "version", "reason"}
    assert isinstance(status["available"], bool)

    root = tmp_path / "artifact"
    root.mkdir()
    (root / "artifact.txt").write_text("ok\n", encoding="utf-8")

    report = recheck.isolated_recheck(
        root, ["/bin/sh", "-c", 'test "$(cat artifact.txt)" = ok'],
        use_bwrap=False)
    assert report["verdict"] == "pass"
    assert report["isolation"]["used"] is False
    assert report["isolation"]["kind"] == "fresh_copy"
    assert report["isolation"]["network"] == "host"

    mutating = recheck.isolated_recheck(
        root, ["/bin/sh", "-c", "echo tampered > artifact.txt; exit 0"],
        use_bwrap=False)
    assert mutating["verdict"] == "inconsistent"
    assert mutating["changed_paths"]


def test_the_isolated_recheck_uses_bwrap_when_usable_or_skips_honestly(tmp_path):
    from adverge.assurance import recheck

    status = recheck.bwrap_status()
    if not status["available"]:
        pytest.skip("bwrap unavailable: %s" % status["reason"])

    root = tmp_path / "artifact"
    root.mkdir()
    (root / "artifact.txt").write_text("ok\n", encoding="utf-8")
    report = recheck.isolated_recheck(
        root, ["/bin/sh", "-c", 'test "$(cat artifact.txt)" = ok'],
        use_bwrap=True)
    assert report["verdict"] == "pass", report
    assert report["isolation"]["used"] is True
    assert report["isolation"]["kind"] == "bwrap"
    assert report["isolation"]["network"] == "unshared"

    part = _part()
    for token in ("isolation.used", "fresh_copy", "unshared", "writable"):
        assert token in part, "PART 381 omits the isolation fact %r" % token


# ── (c) the replay record ───────────────────────────────────────────────


def test_the_replay_record_anchors_the_measured_facts():
    doc = _read("docs/qa/LEAN_REPLAY_2026-11-21.md")
    for fact in ("239,275,554", "9631b4f0", "175,187", "17,374,215",
                 "2 min 54 s", "1 min 35.9 s", "8,690", "2,583", "1.48",
                 "0.712", "68 h", "81 h", "4.33.1", "v4.35.0", "Comparator",
                 "Your solution is okay", "not verified"):
        assert fact in doc, "the replay record omits %r" % fact

    part = _part()
    for fact in ("239,275,554", "9631b4f0", "175,187", "2 min 54 s",
                 "1 min 35.9 s", "2,583", "1.48", "0.712", "68 h", "81 h",
                 "4.33.1", "v4.35.0", "Comparator", "riemannHypothesis",
                 "not completed", "no correctness claim"):
        assert fact in part, "PART 381 omits the replay fact %r" % fact
    lowered = part.lower()
    assert "not run" in lowered
    assert "operator step" in lowered
    assert "different hardware" in lowered


# ── (d) the queue disposition ───────────────────────────────────────────


def test_the_queue_disposition_names_four_shipped_entries_and_one_hardware_step():
    part = _part()
    for entry in ("generator contract", "portable receipt",
                  "standalone second-host verifier", "isolation-hardened re-check"):
        assert entry in part.lower(), (
            "PART 381 omits the shipped queue entry %r" % entry)
    assert "genuinely hardware-bound" in part
    assert "NOT SHIPPED" in part
    assert "not claimed" in part
    assert "coding PROOF surfaces" in part
    assert "operator steps" in part
    for rel in ("tests/assurance/test_generator_contract.py",
                "tests/assurance/test_receipt.py",
                "tests/assurance/test_isolated_recheck.py"):
        assert rel in part

    counts = tuple(
        len(re.findall(r"^def test_", _read(rel), re.M))
        for rel in ("tests/assurance/test_generator_contract.py",
                    "tests/assurance/test_receipt.py",
                    "tests/assurance/test_isolated_recheck.py"))
    assert counts == (41, 37, 7), counts
    assert "89 collected cases from 85 test functions" in part
    assert "121 passing tests" in part


# ── hygiene: placeholders, retired spellings, the append discipline ─────


def test_the_part_has_no_placeholders():
    part = _part()
    for token in ("TODO", "FIXME", "TBD", "STUB"):
        assert token not in part, "placeholder token %s in PART 381" % token
    assert "..." not in part, "an ellipsis placeholder remains in PART 381"
    assert "INV\u2011" not in part and "CHK\u2011" not in part, (
        "a U+2011 non-breaking hyphen appears in an identifier")
    assert "%%" not in part, "an unfilled documentation placeholder remains"


def test_the_part_names_no_retired_design_spec_path():
    part = _part()
    assert "design/spec/" not in part, (
        "PART 381 names the retired design/spec/ tree")


def test_the_append_left_every_earlier_part_body_intact():
    text = _text()
    assert "**End of PART 380.**" in text, "PART 380's end marker was removed"
    assert "**Next free:** PART 381 · INV-6260 · CHK-1643." in text, (
        "PART 380's own tail was rewritten instead of left as its record")
    assert "PART 380 TERMINAL" not in text.splitlines()[0], (
        "the first line still names the superseded terminal Part")
    assert "# END-SPEC ADDENDUM — PART 380" in text
    assert "# PART 380 — THE UX-AUDIT REMAINDER" in text


def test_the_part_cites_the_version_and_the_base_commit():
    part = _part()
    assert "version 9.10.23" in part
    assert "64f31ac" in part
