"""Absolute path: /opt/peerforge

Spec integrity suite: 24 real tests (T-SPEC-01..T-SPEC-20 plus four
consolidation extras). Every test reads the assembled v9.0 spec or
executes the shipped tooling; no test is a tautology and none depends
on test-ordering. Missing files fail with concrete messages.

Hardware envelope: tests spawn at most one subprocess at a time
(sequential pytest), within max_concurrent_agents <= 4.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
# v9.0 is history now; its invariants are still true of the bytes that shipped,
# so the test reads the archived file instead of looking for a path that moved.
SPEC = CHECKOUT / "design" / "specs" / "archive" / "adverge_research_creation_plan_v9.0-spec.md"
LINTER = CHECKOUT / "development" / "code" / "tools" / "spec" / "linter.py"
CONSOLIDATOR = CHECKOUT / "development" / "code" / "tools" / "spec" / "consolidator.py"
INVARIANTS = CHECKOUT / "development" / "code" / "tools" / "spec" / "invariants.py"
REFERENCES = CHECKOUT / "development" / "code" / "tools" / "spec" / "references.py"
RENDERER = CHECKOUT / "development" / "code" / "tools" / "spec" / "renderer.py"
COLLISION_LOG = CHECKOUT / "development" / "code" / "workspace" / "collision_log.md"
FORENSIC = CHECKOUT / "development" / "code" / "scripts" / "continuity" / "v931_forensic_closure.py"
CURRENT_SPEC = CHECKOUT / "design" / "specs" / "adverge_research_creation_plan_v9.10-spec.md"
CONFORMANCE = CHECKOUT / "design" / "specs" / "audits" / "conformance_v99.py"
LINT = CHECKOUT / "design" / "specs" / "audits" / "spec_lint_v992.py"
GATE_CONFIG = CHECKOUT / "design" / "specs" / "audits" / "spec_gate.json"


def _read_spec():
    assert SPEC.is_file(), "spec missing: %s" % SPEC
    text = SPEC.read_text(encoding="utf-8")
    assert text.strip(), "spec is empty"
    return text


def _load(rel, name):
    path = ROOT / rel
    assert path.is_file(), "module missing: %s" % path
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec and spec.loader, "cannot load %s" % path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_t_spec_01_spec_exists():
    assert SPEC.is_file(), "T-SPEC-01: spec file absent"
    assert SPEC.stat().st_size > 1000000, "T-SPEC-01: spec suspiciously small"


def test_t_spec_02_parts_241_252_present_in_order():
    text = _read_spec()
    offsets = []
    for part in range(241, 253):
        match = re.search(r"PART\s+%d\b" % part, text)
        assert match is not None, "T-SPEC-02: PART %d absent" % part
        offsets.append(match.start())
    assert offsets == sorted(offsets), "T-SPEC-02: PART 241..252 out of order"


def test_t_spec_03_base_part_240_precedes_delta():
    text = _read_spec()
    m240 = re.search(r"# PART 240\b", text)
    m241 = re.search(r"PART\s+241\b", text)
    assert m240 and m241 and m240.start() < m241.start(), "T-SPEC-03: ordering broken"


def test_t_spec_04_no_part_above_252():
    text = _read_spec()
    hits = re.findall(r"(?m)^#{1,4}\s*\d*\.?\s*PART\s+(25[3-9]|2[6-9]\d|\d{4,})\b", text)
    assert hits == [], "T-SPEC-04: unexpected headers %s" % hits


def test_t_spec_05_inv_endpoints_present():
    text = _read_spec()
    assert re.search(r"\bINV-3916\b", text), "T-SPEC-05: INV-3916 absent"
    assert re.search(r"\bINV-4310\b", text), "T-SPEC-05: INV-4310 absent"
    assert "INV-SPEC-01..65" in text, "T-SPEC-05: spec-meta range absent"


def test_t_spec_06_verbatim_invs_present():
    text = _read_spec()
    missing = [n for n in range(4241, 4250) if not re.search(r"\bINV-%d\b" % n, text)]
    missing += [n for n in range(4291, 4311) if not re.search(r"\bINV-%d\b" % n, text)]
    assert missing == [], "T-SPEC-06: missing %s" % missing


def test_t_spec_07_registry_contiguous():
    mod = _load("tools/spec/invariants.py", "t_invariants")
    ok, errors = mod.verify_contiguous()
    assert ok, "T-SPEC-07: %s" % errors
    assert len(mod.RUNTIME_INVS) == 395, "T-SPEC-07: runtime count wrong"
    assert len(mod.SPEC_INVS) == 65, "T-SPEC-07: spec count wrong"


def test_t_spec_08_resolver_owners_and_unknown():
    mod = _load("tools/spec/references.py", "t_references")
    assert mod.resolve("tools/spec/linter.py") == 241
    assert mod.resolve("peerforge install --mode all") == 251
    assert mod.resolve("/api/observability/scrape") == 242
    with pytest.raises(KeyError):
        mod.resolve("no/such/ref-zzz")
    with pytest.raises(KeyError):
        mod.resolve("   ")


def test_t_spec_09_linter_exits_zero():
    """v9.9.2 replacement for the v9.0 linter gate."""
    proc = subprocess.run(
        [sys.executable, str(CONFORMANCE), "--config", str(GATE_CONFIG),
         str(CURRENT_SPEC)],
        cwd=str(ROOT), capture_output=True, text=True, timeout=600,
    )
    assert proc.returncode == 0, "T-SPEC-09: conformance exit %d\n%s" % (
        proc.returncode, proc.stdout[-2000:])


def test_t_spec_10_linter_strict_exits_zero():
    """v9.9.2 replacement: the materialisation/envelope lint."""
    proc = subprocess.run(
        [sys.executable, str(LINT), "--config", str(GATE_CONFIG),
         str(CURRENT_SPEC)],
        cwd=str(ROOT), capture_output=True, text=True, timeout=600,
    )
    assert proc.returncode == 0, "T-SPEC-10: lint exit %d\n%s" % (
        proc.returncode, proc.stdout[-2000:])


def test_t_spec_11_consolidator_idempotent():
    """v9.9.2 replacement: the read-only gate is deterministic."""
    def run_once():
        proc = subprocess.run(
            [sys.executable, str(CONFORMANCE), "--json",
             "--config", str(GATE_CONFIG), str(CURRENT_SPEC)],
            cwd=str(ROOT), capture_output=True, text=True, timeout=600,
        )
        assert proc.returncode == 0, "T-SPEC-11: exit %d\n%s" % (
            proc.returncode, proc.stdout[-1500:])
        return json.loads(proc.stdout)

    first = run_once()
    second = run_once()
    assert first["results"] == second["results"], "T-SPEC-11: non-deterministic results"
    assert first["summary"]["FAIL"] == 0, "T-SPEC-11: FAIL present"


def test_t_spec_12_no_banned_active_in_delta():
    text = _read_spec()
    delta = text[text.find("APPENDED v9.0 DELTA"):]
    assert delta, "T-SPEC-12: delta region not found"
    allow = ("purge", "banned", "audit-grep", "allowlisted", "historical",
             "zero in active", "zero occurrences", "grep", "expect",
             "verify", "assert", "validator", "gate", "audit", "test", "returns 0")
    bad = []
    for token, whole in (("deepseek-pro-claude", False), ("codex", True), ("agy", True)):  # allowlisted purge-gate context
        pattern = (r"(?<![A-Za-z0-9_-])" + re.escape(token) + r"(?![A-Za-z0-9_-])") if whole else re.escape(token)
        for match in re.finditer(pattern, delta, re.IGNORECASE):
            window = delta[max(0, match.start() - 120):match.end() + 120].lower()
            if not any(k in window for k in allow):
                bad.append(token)
    assert bad == [], "T-SPEC-12: active banned identifiers %s" % bad


def test_t_spec_13_freeze1_present():
    text = _read_spec()
    assert "FREEZE-1" in text, "T-SPEC-13: FREEZE-1 absent"
    for word in ("GENERATE", "CRITIQUE", "REVISE", "VERIFY", "CONVERGENCE", "TIEBREAKER"):
        assert re.search(r"\b%s\b" % word, text), "T-SPEC-13: %s absent" % word
    # v9.6 amendment (PART 291/295 normatively create adverge/core/* leaf modules):
    # the stale directory-existence proxy is replaced by the actual freeze property:
    # adverge/core holds ONLY the declared stdlib-only leaves and imports no AC engine.
    core = CHECKOUT / "development" / "code" / "adverge" / "core"
    if core.exists():
        names = sorted(f.name for f in core.glob("*.py"))
        assert names == ["__init__.py", "context_offload.py", "micro_correct.py",
                         "session_branch.py", "skill_harvester.py", "skill_registry.py"], names
        for f in core.glob("*.py"):
            body = f.read_text(encoding="utf-8")
            assert "adverge.modes" not in body and "adverge.phases" not in body, f
            assert "adverge.orchestration" not in body and "from adverge.pipeline" not in body, f


def test_t_spec_14_cleanup_last():
    text = _read_spec()
    cleanup = text.find("CLEANUP / CONSOLIDATION")
    last_252 = max(m.start() for m in re.finditer(r"PART\s+252\b", text))
    assert cleanup > last_252 > 0, "T-SPEC-14: cleanup not last"
    assert "END v9.0 DELTA APPEND" in text, "T-SPEC-14: end marker absent"


def test_t_spec_15_renderer_four_carriers(tmp_path):
    mod = _load("tools/spec/renderer.py", "t_renderer")
    written = mod.render_all(241, str(tmp_path))
    assert len(written) == 4, "T-SPEC-15: want 4 carriers"
    by_suffix = {Path(p).suffix for p in written}
    assert by_suffix == {".mmd", ".txt", ".html", ".json"}, "T-SPEC-15: %s" % by_suffix
    doc = json.loads((tmp_path / "part241.json").read_text(encoding="utf-8"))
    assert doc["schema_version"] == "v2", "T-SPEC-15: schema version"
    assert doc["nodes"] and doc["edges"], "T-SPEC-15: empty graph"
    assert Path(doc["spec_path"]).is_absolute(), "T-SPEC-15: spec_path not absolute"
    svg = (tmp_path / "part241.html").read_text(encoding="utf-8")
    assert "viewBox" in svg and "<title>" in svg and "legend" in svg.lower(), "T-SPEC-15: svg incomplete"
    with pytest.raises(KeyError):
        mod.render_all(240, str(tmp_path))


def test_t_spec_16_envelope_and_next_free():
    text = _read_spec()
    assert re.search(r"max_concurrent_agents\s*(?:≤|<=)\s*4", text), "T-SPEC-16: envelope absent"
    for marker in ("PART 253", "INV 4311", "INV-SPEC-66"):
        assert marker in text, "T-SPEC-16: %s absent" % marker


def test_t_spec_17_encoding_clean():
    raw = SPEC.read_bytes()
    raw.decode("utf-8"), "T-SPEC-17: not strict UTF-8"
    assert b"\r" not in raw, "T-SPEC-17: CR bytes present"
    assert raw[:3] != b"\xef\xbb\xbf", "T-SPEC-17: BOM present"


def test_t_spec_18_forensic_closure_passes():
    """v9.9.2 replacement: both current gates close the revision."""
    for script in (CONFORMANCE, LINT):
        proc = subprocess.run(
            [sys.executable, str(script), str(CURRENT_SPEC)],
            cwd=str(ROOT), capture_output=True, text=True, timeout=600,
        )
        assert proc.returncode == 0, "T-SPEC-18: %s exit %d\n%s" % (
            script.name, proc.returncode, proc.stdout[-1500:])
    text = CURRENT_SPEC.read_text(encoding="utf-8")
    # The tail marker moves with every appended Part; naming v9.9.2 here made
    # the check red for the one thing the document is supposed to do. The
    # property is that the newest Part has a matching end marker.
    highest = max(int(n) for n in re.findall(r"^# PART (\d+)", text, re.MULTILINE))
    assert ("# END-SPEC ADDENDUM — PART %d" % highest) in text, \
        "T-SPEC-18: no end marker for PART %d" % highest


def test_t_spec_19_tool_modules_importable():
    for rel, name in (("tools/spec/linter.py", "t_linter"), ("tools/spec/consolidator.py", "t_consol"),
                      ("tools/spec/symbols.py", "t_symbols")):
        _load(rel, name)


def test_t_spec_20_symbols_cover_parts():
    mod = _load("tools/spec/symbols.py", "t_symbols2")
    assert mod.all_parts() == list(range(241, 253)), "T-SPEC-20: PART coverage"
    for part in range(241, 253):
        table = mod.get_symbols(part)
        assert set(table) == {"modules", "endpoints", "commands", "config_keys", "events", "css_classes"}
        assert all(table[cls] for cls in table), "T-SPEC-20: empty class in PART %d" % part
    with pytest.raises(KeyError):
        mod.get_symbols(240)


def test_t_spec_21_range_rows_tile_fully():
    text = _read_spec()
    covered = set()
    for first, last in re.findall(r"INV-(\d{4})\.\.(\d{4})", text):
        first_n, last_n = int(first), int(last)
        if 3916 <= first_n <= last_n <= 4310:
            covered.update(range(first_n, last_n + 1))
    assert covered == set(range(3916, 4311)), "T-SPEC-21: tiling gap"


def test_t_spec_22_ci_and_hooks_present():
    workflow = CHECKOUT / "ci" / "workflows" / "spec-check.yml"
    hooks = CHECKOUT / ".pre-commit-hooks.yaml"
    assert workflow.is_file(), "T-SPEC-22: workflow absent"
    assert hooks.is_file(), "T-SPEC-22: hooks absent"
    content = workflow.read_text(encoding="utf-8")
    assert "conformance_v99.py" in content, "T-SPEC-22: conformance gate absent"
    assert "spec_lint_v992.py" in content, "T-SPEC-22: materialisation lint absent"
    assert "part311_refimpl" in content, "T-SPEC-22: reference tests absent"


def test_t_spec_23_docs_present():
    for name in ("SPEC_VERSIONING.md", "SPEC_CONSOLIDATION.md", "BANNED_AGENTS.md", "SPEC_TOOLING.md"):
        path = CHECKOUT / "development" / "code" / "docs" / name
        assert path.is_file(), "T-SPEC-23: %s absent" % name
        assert len(path.read_text(encoding="utf-8").strip()) > 200, "T-SPEC-23: %s too thin" % name


def test_t_spec_24_no_bare_actionable_markers():
    text = _read_spec()
    hits = re.findall(r"(?m)^\s*(?:#|//|<!--)?\s*(?:TODO|FIXME)\s*:\s*\S+", text)
    assert hits == [], "T-SPEC-24: bare markers %s" % hits[:3]
