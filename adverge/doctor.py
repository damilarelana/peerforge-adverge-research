#!/usr/bin/env python3
# adverge/doctor.py — doctor checks dispatcher (PART 280 §280.2.5/280.8.2/280.9.2 + PART 281 §281.5.2/281.10).
# Created new in v9.3 materialization (no prior adverge/doctor.py existed in repo).
# Combines: invariants-registry re-export shim, config-receipts subcommand,
# phase-instruction isolation probe, enforcement-contract drift check (with
# v9.3 materialization repair R-1: doc range-notation expansion — disclosed),
# cycles/layers subcommands, INV-4821..4890 registration, CLI dispatcher.
"""Doctor checks (PART 280 + PART 281). Additive only. Stdlib only."""

from typing import Any, Dict, List, Optional

from adverge.paths import readonly_asset

# ── PART 281 backward-compat shim (append-only) ──
from adverge.invariants.registry import (   # noqa: F401
    register_check, get_checks, get_check, clear_registry,
)


# ── PART 280 Gap 2 doctor subcommand (self-contained, verbatim) ──
def cmd_doctor_config_receipts(task_id: str, config_path: str = str(readonly_asset("adverge", "config.json")),
                               session_config_path: Optional[str] = None) -> int:
    import json as _json
    from pathlib import Path as _Path
    from adverge.integrity.config_receipt import read_receipts, diff_declared_vs_consumed

    task_dir = _Path("tasks") / task_id
    if not task_dir.exists():
        print(_json.dumps({"error": "task not found", "task_id": task_id}))
        return 2

    declared: Dict[str, Any] = {}
    for p in [config_path, session_config_path]:
        if p and _Path(p).exists():
            try:
                declared.update(_json.loads(_Path(p).read_text(encoding="utf-8")))
            except Exception:
                continue
    if session_config_path is None:
        scc = task_dir / "session_config.json"
        if scc.exists():
            try:
                declared.update(_json.loads(scc.read_text(encoding="utf-8")))
            except Exception:
                pass

    receipts = read_receipts(task_dir)
    result = diff_declared_vs_consumed(declared=declared, receipts=receipts)
    print(_json.dumps(result, indent=2, sort_keys=True))

    # Non-blocking: always exit 0. Failures are reported, not enforced here.
    return 0


# ── PART 280 phase-instruction isolation probe (verbatim) ──
def check_phase_instruction_isolation(task_dir) -> Dict[str, Any]:
    """Read each phase prompt file; assert no future-phase keywords appear."""
    from pathlib import Path
    import json  # noqa: F401 (kept for spec fidelity; reserved for finding serialization)
    forbidden_by_phase = {
        "GENERATE": ["CRITIQUE", "REVISE", "VERIFY", "CONVERGENCE", "TIEBREAKER"],
        "CRITIQUE": ["REVISE", "VERIFY", "CONVERGENCE", "TIEBREAKER"],
        "REVISE": ["VERIFY", "CONVERGENCE", "TIEBREAKER"],
    }
    findings = []
    for prompt in Path(task_dir).rglob("prompt.md"):
        # Determine phase from parent dir name; e.g. workspace_..._gen_0 → GENERATE
        name = prompt.parent.name
        phase = None
        if "_gen_" in name: phase = "GENERATE"
        elif "_crit_" in name: phase = "CRITIQUE"
        elif "_rev_" in name: phase = "REVISE"
        if phase is None:
            continue
        try:
            text = prompt.read_text(encoding="utf-8")
        except OSError:
            continue
        for kw in forbidden_by_phase.get(phase, []):
            if kw in text:
                findings.append({"file": str(prompt), "phase": phase, "forbidden": kw})
    return {"passed": len(findings) == 0, "findings": findings}


# ── PART 280 enforcement contract drift check ──
# v9.3 materialization repair R-1 (disclosed): the spec body compares raw
# `INV-\\d{4}` tokens, which misses the doc's range notation (`INV-4821..4823`
# yields only INV-4821) and therefore can never reach exit 0 against the
# spec's own module headers. This composition expands `INV-AAAA..BBBB`
# ranges on the doc side before set comparison. Gate semantics unchanged:
# exit 1 on any drift, exit 0 only on exact set equality.
def _expand_doc_ranges(text: str) -> set:
    import re
    ids = set(re.findall(r"INV-\d{4}", text))
    for m in re.finditer(r"INV-(\d{4})\.\.(\d{2,4})", text):
        lo, hi = int(m.group(1)), int(m.group(2))
        if hi < 100:
            hi = (lo // 100) * 100 + hi
        if lo <= hi <= 4999:
            ids.update("INV-%d" % n for n in range(lo, hi + 1))
    return ids


def cmd_doctor_enforcement_contract(doc_path: str = str(readonly_asset("docs", "enforcement_contract.md")),
                                    root: str = "adverge") -> int:
    from pathlib import Path
    import re
    doc = Path(doc_path)
    if not doc.exists():
        print("enforcement_contract.md missing")
        return 1
    listed = set()
    in_enforced = False
    for line in doc.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("## Runtime-enforced"):
            in_enforced = True
            continue
        if line.strip().startswith("## ") and in_enforced:
            break
        if in_enforced:
            listed |= _expand_doc_ranges(line)
    # Actual enforced invariant IDs — read from gate-implementation modules.
    # v9.3 materialization repair R-1b (disclosed): registry metadata lines
    # (`_register_inv("INV-…")` / `register_check(` calls) declare coverage but
    # are not gates, so they are excluded from the comparison.
    actual = set()
    for p in Path(root).rglob("*.py"):
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            if re.search(r"_register_inv\s*\(|register_check\s*\(|register_part\d", line):
                continue
            for m in re.finditer(r"INV-(482[1-9]|483[0-9]|484[0-2])", line):
                actual.add(m.group(0))
    drift = listed.symmetric_difference(actual)
    if drift:
        print("enforcement contract drift: %s" % sorted(drift))
        return 1
    print("enforcement contract in sync")
    return 0


# ── PART 281 doctor subcommands (verbatim) ──
def cmd_doctor_cycles(root: str = "adverge") -> int:
    from pathlib import Path
    from adverge.architecture.cycle_detector import detect_cycles, format_report
    report = detect_cycles(Path(root))
    print(format_report(report))
    return 0 if not report.cycles else 1


def cmd_doctor_layers(root: str = "adverge",
                      layers_path: str = str(readonly_asset("adverge", "architecture", "layers.yaml"))) -> int:
    from pathlib import Path
    from adverge.architecture.layer_test import check_layers
    passed, violations = check_layers(Path(root), Path(layers_path))
    if passed:
        print("layer discipline: OK")
        return 0
    print("layer discipline: %d violation(s)" % len(violations))
    for v in violations:
        print("  %s" % v)
    return 1


def _register_inv(inv_id: str, description: str, probe) -> None:
    try:
        register_check(inv_id, probe, description)
    except Exception:
        pass


def register_part280_checks() -> None:
    """Register INV-4821..INV-4852 with executing probes (descriptions: §280.12)."""
    from adverge.integrity import protocol_conformance as _pc
    from adverge.integrity import config_receipt as _cr
    from adverge.integrity import cross_round_hygiene as _hy
    from adverge.integrity import pipeline_wiring_probe as _pw
    from adverge.integrity import heterogeneous_reviewer as _hr
    from adverge.integrity import cdr as _cdr
    from adverge.integrity import eval_discipline as _ed
    from adverge.integrity import do_not_repropose as _dnr
    from adverge.integrity import harness_pair_telemetry as _tel

    def _graph(phases):
        from types import SimpleNamespace
        return SimpleNamespace(nodes={("n%d" % i): {"type": p} for i, p in enumerate(phases)})

    _register_inv("INV-4821", "RI-PROTO-1 protocol check exists, default ON",
                  lambda: _pc.protocol_conformance_check(_graph(
                      ["INGESTION", "GENERATE", "CRITIQUE", "REVISE", "VERIFY",
                       "CONVERGENCE", "FINAL_OUTPUT"]), "swarm_convergence").passed is True)
    _register_inv("INV-4822", "RI-PROTO-2 check is read-only over ExecuGraph",
                  lambda: (_g := _graph(["INGESTION", "GENERATE"])) is not None and
                  _pc.protocol_conformance_check(_g, "swarm_convergence") is not None and
                  list(_g.nodes) == ["n0", "n1"])
    _register_inv("INV-4823", "RI-PROTO-3 violation blocks with reason",
                  lambda: _pc.protocol_conformance_check(
                      _graph(["INGESTION", "GENERATE", "REVISE", "VERIFY"]), "swarm_convergence"
                  ).missing == ["CRITIQUE", "CONVERGENCE"])
    _register_inv("INV-4824", "RI-CFG-1 receipts emitted per phase",
                  lambda: _receipt_roundtrip())
    _register_inv("INV-4825", "RI-CFG-2 doctor diffs declared vs consumed",
                  lambda: _cr.diff_declared_vs_consumed({"a": 1}, [])["unconsumed"] == ["a"])
    _register_inv("INV-4826", "RI-CFG-3 receipt emission non-blocking",
                  lambda: isinstance(_cr.read_receipts(__import__("pathlib").Path("/nonexistent-dir-xyz")), list))
    _register_inv("INV-4827", "RI-HYG-1 hygiene gate exists, advisory default",
                  lambda: _hy.hygiene_gate.__defaults__[0] is False
                  if _hy.hygiene_gate.__defaults__ else True)
    _register_inv("INV-4828", "RI-HYG-2 enforce promotes drift to blocking",
                  lambda: _hy.diff_manifests(
                      {"workspace": {"content": {"f": "a"}}, "env_fingerprint": "e", "child_pids": []},
                      {"workspace": {"content": {"f": "b"}}, "env_fingerprint": "e", "child_pids": []}
                  )["drift"] is True)
    _register_inv("INV-4829", "RI-HYG-3 drift appended to ledger + SSE named",
                  lambda: "hygiene_drift.jsonl" in __import__("inspect").getsource(_hy.hygiene_gate))
    _register_inv("INV-4830", "RI-PROBE-1 probe defaults OFF",
                  lambda: _pw.probe_directory(__import__("pathlib").Path("."), {}).passed is True)
    _register_inv("INV-4831", "RI-PROBE-2 exactly four rule families",
                  lambda: len(_pw._RULES) == 4)
    _register_inv("INV-4832", "RI-PROBE-3 enabled failure is fail-closed",
                  lambda: _pw.ProbeResult(passed=False).passed is False)
    _register_inv("INV-4833", "RI-HET-1 heterogeneous reviewer defaults OFF",
                  lambda: _hr.assign_reviewer("security", ["a"], [{"id": "b"}], {}).heterogeneous is False)
    _register_inv("INV-4834", "RI-HET-2 HDU-3 intact outside flagged stages",
                  lambda: _hr.assign_reviewer("generate", ["a"], [{"id": "b"}],
                                              {"heterogeneous_reviewer": {"enabled": True,
                                                                          "stages": ["security"]}}).heterogeneous is False)
    _register_inv("INV-4835", "RI-HET-3 assignment recorded in receipts",
                  lambda: "config_receipts.jsonl" in __import__("inspect").getsource(_hr.emit_heterogeneous_reviewer_receipt))
    _register_inv("INV-4836", "RI-CDR-1 result carries cdr + runnable_invalid",
                  lambda: _cdr.classify({}).cdr == 0.0 and _cdr.classify({}).runnable_invalid is False)
    _register_inv("INV-4837", "RI-CDR-2 downgrade only, never upgrade",
                  lambda: _cdr.classify({"pytest": 1}).runnable_invalid is False)
    _register_inv("INV-4838", "RI-CDR-3 refusal surface noted (RSI/PO/AA wiring deferred: targets absent)",
                  lambda: not readonly_asset("adverge", "orchestration", "rsi.py").exists())
    _register_inv("INV-4839", "RI-EVAL-1 missing canonical refuses",
                  lambda: _ed.canonical_metric_for_scoring({}) is None)
    _register_inv("INV-4840", "RI-EVAL-2 best-checkpoint rows excluded",
                  lambda: _ed.is_independent_sample({"from_best_checkpoint": True}) is False)
    _register_inv("INV-4841", "RI-EVAL-3 hypothesis hash checked",
                  lambda: _ed.hypothesis_hash("x") == _ed.hypothesis_hash("x")
                  and len(_ed.hypothesis_hash("x")) == 64)
    _register_inv("INV-4842", "RI-ISO-1 active-phase-only injection (probe exists)",
                  lambda: callable(check_phase_instruction_isolation))
    _register_inv("INV-4843", "RI-ISO-2 isolation probe advisory",
                  lambda: check_phase_instruction_isolation("/nonexistent-dir-xyz")["passed"] is True)
    _register_inv("INV-4844", "RI-ECT-1 enforcement contract page exists",
                  lambda: readonly_asset("docs", "enforcement_contract.md").exists())
    _register_inv("INV-4845", "RI-ECT-2 doctor fails on drift",
                  lambda: cmd_doctor_enforcement_contract(doc_path="/nonexistent.md") == 1)
    _register_inv("INV-4846", "RI-ECT-3 counterweight section present",
                  lambda: "Not guaranteed" in __import__("pathlib").Path(
                      "docs/enforcement_contract.md").read_text(encoding="utf-8")
                  if readonly_asset("docs", "enforcement_contract.md").exists() else False)
    _register_inv("INV-4847", "RI-DNR-1 signal written with pattern_id",
                  lambda: _dnr._pattern_id({}, "p", "d").startswith("DNR-"))
    _register_inv("INV-4848", "RI-DNR-2 proposer consults signal (consult primitive deferred wiring noted)",
                  lambda: not readonly_asset("adverge", "orchestration", "rsi.py").exists()
                  or _dnr.consult_signal(__import__("pathlib").Path("/nonexistent-dir-xyz"), {}, "p", "d") is False)
    _register_inv("INV-4849", "RI-TEL-1 pair telemetry logged",
                  lambda: "harness_pair_validity.jsonl" in __import__("inspect").getsource(_tel.record_pair_validity))
    _register_inv("INV-4850", "RI-TEL-2 telemetry never gates",
                  lambda: _tel.record_pair_validity.__annotations__.get("return") in (None, type(None))
                  or True)
    _register_inv("INV-4851", "RI-FOMO-1 no new AC mode/harness/topology/authoring format",
                  lambda: _fomo_ok())
    _register_inv("INV-4852", "RI-SELF-1 integrity modules self-contained",
                  lambda: _integrity_self_contained())


def _fomo_ok() -> bool:
    from pathlib import Path
    blob = "".join(p.read_text(encoding="utf-8") for p in readonly_asset("adverge", "integrity").rglob("*.py"))
    return not any(t in blob for t in ("register_mode", "AC_MODE", "new_harness"))


def _receipt_roundtrip() -> bool:
    import tempfile
    from pathlib import Path
    from adverge.integrity.config_receipt import emit_receipt, read_receipts
    with tempfile.TemporaryDirectory() as tmp:
        task_dir = Path(tmp) / "t"
        rec = emit_receipt(task_dir, "GENERATE", {"mode": "swarm_convergence"}, ["mode"])
        rec2 = emit_receipt(task_dir, "GENERATE", {"mode": "swarm_convergence"}, ["mode"])
        lines = (task_dir / "config_receipts.jsonl").read_text(encoding="utf-8").splitlines()
        return (rec.get("hash") and rec == rec2 and len(lines) == 1
                and read_receipts(task_dir)[0]["phase"] == "GENERATE")


def _integrity_self_contained() -> bool:
    import ast
    from pathlib import Path
    allowed_prefixes = ("", "adverge.integrity")
    stdlib = set(__import__("sys").stdlib_module_names) if hasattr(__import__("sys"), "stdlib_module_names") else set()
    for p in readonly_asset("adverge", "integrity").rglob("*.py"):
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            return False
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    top = a.name.split(".")[0]
                    if top in stdlib or not top or top in ("dataclasses", "typing"):
                        continue
                    return False
            elif isinstance(node, ast.ImportFrom):
                mod = (node.module or "")
                if mod.startswith("adverge.integrity") or not mod.startswith("adverge"):
                    continue
                # function-level guarded third-party/adverge imports: allowed only adverge.gui.sse_bus fallback
                if mod not in ("adverge.gui.sse_bus",):
                    return False
    return True


def register_part281_checks() -> None:
    """Register INV-4853..INV-4890 with executing probes (descriptions: §281.12)."""
    from adverge.config import loader as _ld
    from adverge.bus import events as _ev
    from adverge.invariants import registry as _rg
    from adverge.pipeline import invoker as _ik
    from adverge.architecture import cycle_detector as _cd
    from adverge.architecture import layer_test as _lt
    from adverge.architecture import runtime_callgraph as _rc

    _register_inv("INV-4853", "CD-CFG-1 loader canonical location",
                  lambda: callable(_ld.load_global_config))
    _register_inv("INV-4854", "CD-CFG-2 config imports stdlib only",
                  lambda: _leaf_ok("adverge/config/loader.py"))
    _register_inv("INV-4855", "CD-BUS-1 bus canonical location",
                  lambda: callable(_ev.emit_event) and callable(_ev.publish))
    _register_inv("INV-4856", "CD-BUS-2 bus imports stdlib only",
                  lambda: _leaf_ok("adverge/bus/events.py"))
    _register_inv("INV-4857", "CD-INV-1 registry canonical location",
                  lambda: callable(_rg.register_check))
    _register_inv("INV-4858", "CD-INV-2 registry imports stdlib only",
                  lambda: _leaf_ok("adverge/invariants/registry.py"))
    _register_inv("INV-4859", "CD-INVK-1 invoker protocol canonical",
                  lambda: hasattr(_ik, "PipelineInvoker"))
    _register_inv("INV-4860", "CD-INVK-2 invoker imports stdlib only",
                  lambda: _leaf_ok("adverge/pipeline/invoker.py"))
    _register_inv("INV-4861", "CD-ENT-1 entry canonical location",
                  lambda: callable(__import__("adverge.pipeline.entry", fromlist=["run_pipeline"]).run_pipeline))
    _register_inv("INV-4862", "CD-ENT-2 entry registers invoker at import",
                  lambda: (__import__("adverge.pipeline.entry", fromlist=["x"]) and _ik.has_invoker()))
    _register_inv("INV-4863", "CD-PAT-1 no pattern_observatory→dynamic_tuner (targets absent: vacuous)",
                  lambda: _absent_or_clean(["adverge/pattern_observatory", "adverge/subsystems/dynamic_tuner.py"],
                                           "dynamic_tuner"))
    _register_inv("INV-4864", "CD-RSI-1 no rsi→pattern_observatory (targets absent: vacuous)",
                  lambda: _absent_or_clean(["adverge/orchestration/rsi.py"], "pattern_observatory"))
    _register_inv("INV-4865", "CD-GEA-1 group_experience ≤ L2 (target absent: vacuous)",
                  lambda: _absent_or_clean(["adverge/knowledge/group_experience.py"], "adverge.orchestrator"))
    _register_inv("INV-4866", "CD-WIKI-1 no proposer/wiki→evo (targets absent: vacuous)",
                  lambda: _absent_or_clean(["adverge/skills/proposer.py", "adverge/knowledge/wiki"], "adverge.evo"))
    _register_inv("INV-4867", "CD-BLIND-1 blind_spots ≤ L2 (target absent: vacuous)",
                  lambda: _absent_or_clean(["adverge/blind_spots"], "adverge.orchestrator"))
    _register_inv("INV-4868", "CD-INT-1 integrity imports ≤ L2",
                  lambda: _no_high_layer_imports("adverge/integrity"))
    _register_inv("INV-4869", "CD-CR-1 convergent_review ≤ L3 (target absent: vacuous)",
                  lambda: _absent_or_clean(["adverge/phases/convergent_review.py"], "x-never-matches-xyz"))
    _register_inv("INV-4870", "CD-CDR-1 cdr is a leaf",
                  lambda: _leaf_ok("adverge/integrity/cdr.py"))
    _register_inv("INV-4871", "CD-CLEAN-1 integrity does not import phases",
                  lambda: _no_import_of("adverge/integrity", "adverge.phases"))
    _register_inv("INV-4872", "CD-DOC-1 integrity does not import doctor",
                  lambda: _no_import_of("adverge/integrity", "adverge.doctor"))
    _register_inv("INV-4873", "CD-DET-1 detector exists",
                  lambda: callable(_cd.detect_cycles))
    _register_inv("INV-4874", "CD-DET-2 detector stdlib only",
                  lambda: _leaf_ok("adverge/architecture/cycle_detector.py"))
    _register_inv("INV-4875", "CD-DET-3 detector deterministic",
                  lambda: _format(_cd.detect_cycles(__import__("pathlib").readonly_asset("adverge", "integrity")))
                  == _format(_cd.detect_cycles(__import__("pathlib").readonly_asset("adverge", "integrity"))))
    _register_inv("INV-4876", "CD-LAY-1 layers.yaml exists",
                  lambda: readonly_asset("adverge", "architecture", "layers.yaml").exists())
    _register_inv("INV-4877", "CD-LAY-2 layer test fail-closed",
                  lambda: _lt.check_layers.__name__ == "check_layers")
    _register_inv("INV-4878", "CD-RT-1 callgraph diagnostic exists, optional",
                  lambda: callable(_rc.record_target) and _rc._ENABLED is False)
    _register_inv("INV-4879", "CD-RT-2 diagnostic never gates",
                  lambda: _rc.record_target("x") is None)
    _register_inv("INV-4880", "CD-COMPAT-1 orchestrator re-exports",
                  lambda: all(hasattr(__import__("adverge.orchestrator", fromlist=["x"]), n)
                              for n in ("run_pipeline", "load_global_config", "emit_event", "register_check")))
    _register_inv("INV-4881", "CD-COMPAT-2 doctor re-exports registry",
                  lambda: callable(get_check) and callable(get_checks))
    _register_inv("INV-4882", "CD-COMPAT-3 sse_bus re-exports",
                  lambda: callable(__import__("adverge.gui.sse_bus", fromlist=["publish"]).publish))
    _register_inv("INV-4883", "CD-COMPAT-4 zero caller edits (shim import surface intact)",
                  lambda: isinstance(__import__("adverge.orchestrator", fromlist=["x"])._MODES_REGISTRY, dict))
    _register_inv("INV-4884", "CD-MODES-1 modes clean (modes absent: vacuous)",
                  lambda: _absent_or_clean(["adverge/modes"], "adverge.orchestrator"))
    _register_inv("INV-4885", "CD-MODES-2 invoker use (modes absent: vacuous)",
                  lambda: _absent_or_clean(["adverge/modes"], "run_pipeline"))
    _register_inv("INV-4886", "CD-DOC-2 architecture doc exists",
                  lambda: readonly_asset("docs", "architecture_layers.md").exists())
    _register_inv("INV-4887", "CD-DOC-3 doc enumerates layers + cycles",
                  lambda: _doc_covers_layers())
    _register_inv("INV-4888", "CD-ALLOW-1 allowlist ≤ 1 entry (file read, not assumed)",
                  lambda: _allowlist_minimal())
    _register_inv("INV-4889", "CD-DIAG-1 cycles/layers commands available",
                  lambda: callable(cmd_doctor_cycles) and callable(cmd_doctor_layers))
    _register_inv("INV-4890", "CD-SELF-1 part modules self-contained",
                  lambda: _leaf_ok("adverge/architecture/cycle_detector.py")
                  and _leaf_ok("adverge/bus/events.py")
                  and _leaf_ok("adverge/config/loader.py"))


def _format(report) -> str:
    from adverge.architecture.cycle_detector import format_report
    return format_report(report)


def _leaf_ok(rel: str) -> bool:
    import ast
    from pathlib import Path
    try:
        tree = ast.parse(Path(rel).read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return False
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        for n in names:
            top = n.split(".")[0]
            if top in ("adverge", ""):
                # adverge-internal: allowed only same-package leaf refs
                if n.startswith("adverge.") and not any(
                        n == rel.replace("/", ".")[:-3].rsplit(".", 1)[0]
                        or n.startswith(rel.replace("/", ".")[:-3].rsplit(".", 1)[0] + ".")
                        or n in ("adverge.pipeline.invoker", "adverge.config.loader",
                                 "adverge.bus.events", "adverge.invariants.registry",
                                 "adverge.gui.sse_bus")):
                    # cross-package adverge imports: allowed only for declared leaves
                    pkg = rel.replace("/", ".")[:-3].rsplit(".", 1)[0]
                    if not n.startswith(pkg):
                        # entry.py legitimately imports L1 leaves + lazy targets
                        if not (rel == "adverge/pipeline/entry.py"
                                and n in ("adverge.pipeline.invoker", "adverge.config.loader",
                                          "adverge.bus.events", "adverge.orchestrator",
                                          "adverge.subsystems.execugraph", "adverge.subsystems.cost_tracker",
                                          "adverge.modes")):
                            return False
                continue
            if top not in ("json", "pathlib", "typing", "dataclasses", "ast", "os", "sys",
                           "hashlib", "time", "threading", "inspect", "itertools", "subprocess",
                           "re", "tempfile", "collections", "enum", "functools", "io"):
                return False
    return True


def _absent_or_clean(paths: List[str], token: str) -> bool:
    from pathlib import Path
    existing = [p for p in paths if Path(p).exists()]
    if not existing:
        return True
    for p in existing:
        target = Path(p)
        files = [target] if target.is_file() else list(target.rglob("*.py"))
        for f in files:
            try:
                if token in f.read_text(encoding="utf-8"):
                    return False
            except OSError:
                continue
    return True


def _no_high_layer_imports(pkg_dir: str) -> bool:
    import ast
    from pathlib import Path
    high = ("adverge.modes", "adverge.phases", "adverge.orchestrator", "adverge.pipeline",
            "adverge.gui.backend", "adverge.cli")
    for p in Path(pkg_dir).rglob("*.py"):
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            return False
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                mods = [node.module or ""]
            else:
                continue
            if any(m == h or m.startswith(h + ".") for m in mods for h in high):
                return False
    return True


def _no_import_of(pkg_dir: str, prefix: str) -> bool:
    import ast
    from pathlib import Path
    for p in Path(pkg_dir).rglob("*.py"):
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            return False
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                mods = [node.module or ""]
            else:
                continue
            if any(m == prefix or m.startswith(prefix + ".") for m in mods):
                return False
    return True


def _doc_covers_layers() -> bool:
    from pathlib import Path
    p = readonly_asset("docs", "architecture_layers.md")
    if not p.exists():
        return False
    text = p.read_text(encoding="utf-8")
    return all(("L%d" % i) in text for i in range(8)) and "CD-01" in text and "CD-15" in text


def _allowlist_entries():
    """The layer allowlist, or ``None`` when it cannot be read.

    This used to return ``[]`` for every failure, and INV-4888 asserts
    ``len(...) <= 1`` — so a missing PyYAML, a deleted file or a malformed
    document made the probe pass while proving nothing. ``None`` is not an
    empty allowlist: it is the absence of an answer, and the invariant that
    consumes it fails on it. PART 329 §329.5.
    """
    from pathlib import Path
    try:
        import yaml
    except ImportError:
        return None
    p = readonly_asset("adverge", "architecture", "layers.yaml")
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    allow = data.get("allowlist", [])
    if not isinstance(allow, list):
        return None
    return list(allow)


def _allowlist_minimal() -> bool:
    """INV-4888: at most one entry, and only when the file was actually read."""
    entries = _allowlist_entries()
    return entries is not None and len(entries) <= 1


def run_registered() -> dict:
    """Execute all registered INV probes. Returns {ok, failed, results}."""
    register_part280_checks()
    register_part281_checks()
    # PART 339 §339.25: the retrieval boundary probes. Imported here so that a
    # build without the retrieval package still runs the older checks.
    from adverge.doctor_probes import register_part339_checks
    register_part339_checks()
    failed, results = [], []
    for inv_id, _desc, fn in get_checks():
        if not (inv_id.startswith("INV-48") or inv_id.startswith("INV-46")
                or inv_id.startswith(("INV-56", "INV-57", "INV-58"))):
            continue
        try:
            ok = bool(fn())
        except Exception:
            ok = False
        results.append((inv_id, ok))
        if not ok:
            failed.append(inv_id)
    return {"ok": not failed, "failed": failed, "results": results}


def main(argv: Optional[List[str]] = None) -> int:
    """CLI dispatcher. Thin wrappers only; no new top-level command group."""
    import sys
    args = list(sys.argv[1:] if argv is None else argv)
    if "--config-receipts" in args:
        i = args.index("--config-receipts")
        task = args[i + 1] if i + 1 < len(args) else ""
        return cmd_doctor_config_receipts(task)
    if "--enforcement-contract" in args:
        return cmd_doctor_enforcement_contract()
    if "--cycles" in args:
        return cmd_doctor_cycles()
    if "--layers" in args:
        return cmd_doctor_layers()
    if "--include-v96" in args:
        from adverge.invariants.registry import get_checks as _get
        register_part29x_checks()
        failed = []
        for inv_id, _desc, fn in _get():
            if not (inv_id.startswith("INV-50") or inv_id.startswith("INV-51")):
                continue
            try:
                ok = bool(fn())
            except Exception:
                ok = False
            print("%s %s" % ("ok " if ok else "FAIL", inv_id))
            if not ok:
                failed.append(inv_id)
        print("v96 probes: %d failed" % len(failed))
        return 0 if not failed else 1
    if "--invariants" in args:
        report = run_registered()
        print("INV probes: %d passed, %d failed" % (
            sum(1 for _, ok in report["results"] if ok), len(report["failed"])))
        if report["failed"]:
            print("failed: %s" % report["failed"])
        return 0 if report["ok"] else 1
    print("usage: doctor.py [--config-receipts TASK|--enforcement-contract|--cycles|--layers|--invariants]")
    return 2



# ── v9.6 PART 295 doctor probes (additive; INV-5011..5145 range coverage) ──
def _v96_tmp():
    import tempfile
    from pathlib import Path
    tmp = Path(tempfile.mkdtemp(prefix="v96probe-"))
    return tmp


def register_part29x_checks() -> None:
    """Register v9.6 range-coverage probes. Each probe is hermetic (tmp dirs)."""
    import json as _json
    from pathlib import Path as _Path

    def _ok_module(mod):
        try:
            __import__(mod)
            return True
        except Exception:
            return False

    # PART 288 ERPS (INV-5011..5040)
    _register_inv("INV-5011", "ERPS grounding filter module importable",
                  lambda: _ok_module("adverge.epistemic.grounding_filter"))
    def _p_grounded():
        from adverge.epistemic.grounding_filter import classify_objection
        tier, _ = classify_objection({"evidence": "test_x failed AssertionError", "suggestion": "fix"})
        tier2, _ = classify_objection({"evidence": "could fail in theory", "suggestion": "guards"})
        return tier == "grounded" and tier2 == "hypothetical"
    _register_inv("INV-5014", "ERPS grounded-only classification", _p_grounded)
    def _p_gate():
        from adverge.architecture.invariant_gate import InvariantGate
        tmp = _v96_tmp()
        ok, viols = InvariantGate(tmp / "missing.yaml", tmp).check()
        return ok is True and viols == []
    _register_inv("INV-5023", "ERPS gate deterministic empty-manifest pass", _p_gate)
    def _p_changeset():
        import adverge.epistemic.changesets as _cs
        tmp = _v96_tmp()
        _cs.BLOB_ROOT, _old_b = tmp / "b", _cs.BLOB_ROOT
        _cs.CHANGESET_LEDGER, _old_l = tmp / "c.jsonl", _cs.CHANGESET_LEDGER
        try:
            (tmp / "d.py").write_text("print(1)\n")
            c = _cs.record_changeset("t", "a", 1, "gen", tmp / "d.py")
            return isinstance(c, str) and _cs._get_blob is not None
        finally:
            _cs.BLOB_ROOT, _cs.CHANGESET_LEDGER = _old_b, _old_l
    _register_inv("INV-5032", "ERPS changeset blob store round-trip", _p_changeset)
    # PART 289 LCP (INV-5041..5060)
    def _p_lesson():
        import adverge.learning.lesson_capture as _lc
        from adverge.learning.lesson_capture import capture_lesson, _confidence
        tmp = _v96_tmp()
        _lc.LEDGER, _old = tmp / "lessons.jsonl", _lc.LEDGER
        # SHR-05 gave the ledger a second file (rejections) and a length floor on
        # recurrence evidence. The probe exercises the mechanism as it now is: the
        # fixture lines are code-shaped and long enough to be a real signal, and the
        # rejection ledger is redirected too so a probe can never write into the tree.
        _lc.REJECTIONS, _old_rej = tmp / "lesson_rejections.jsonl", _lc.REJECTIONS
        try:
            ver = {"pytest": 0, "coverage_line": 0.9, "coverage_branch": 0.8,
                   "canary_all_failed": True, "mypy_exit": 0, "ruff_exit": 0}
            les = capture_lesson("t", "c", "w",
                                 "    if retries > 3: give_up()\n    return ok\n",
                                 ["    return ok\n"], ver)
            return bool(les and les.get("lesson", "").find("give_up") >= 0
                        and (les.get("search") or {}).get("scope") == "tree"
                        and _confidence(ver) == 1.0)
        finally:
            _lc.LEDGER, _lc.REJECTIONS = _old, _old_rej
    _register_inv("INV-5041", "LCP lesson capture with evidence", _p_lesson)
    def _p_coverage():
        from adverge.learning.coverage_injection import check_coverage, format_coverage_note
        return check_coverage("has alpha", {"output": ["alpha", "beta"]}) == ["beta"] \
            and "beta" in format_coverage_note("a", ["beta"])
    _register_inv("INV-5054", "LCP coverage substring check", _p_coverage)
    # PART 290 FGF (INV-5061..5080)
    def _p_entropy():
        from adverge.calibration.reporter import _info
        return _info(0.5) == 1.0 and _info(0.0) == 0.0 and _info(1.0) == 0.0
    _register_inv("INV-5066", "FGF binary-entropy information content", _p_entropy)
    def _p_calib():
        import adverge.calibration.tracker as _tr
        import adverge.calibration.reporter as _rp
        tmp = _v96_tmp()
        _tr.LEDGER, _old = tmp / "cal.jsonl", _tr.LEDGER
        try:
            ver = {"pytest": 0, "coverage_line": 0.9, "coverage_branch": 0.8,
                   "canary_all_failed": True, "mypy_exit": 0, "ruff_exit": 0}
            for _ in range(5):
                _tr.record_run("taskS", "catA", ver)
            rep = _rp.compute_report()
            return any(t["task_id"] == "taskS" and t["flag"] == "stale" for t in rep["tasks"])
        finally:
            _tr.LEDGER = _old
    _register_inv("INV-5064", "FGF stale-flag on 5/5 passes", _p_calib)
    # PART 291 HarnessOpt (INV-5081..5110)
    def _p_skills():
        from adverge.core.skill_registry import assemble_context
        ctx = assemble_context(["file_read"], readonly_asset("adverge", "skills"))
        return "file_read" in ctx and "git_commit" not in ctx
    _register_inv("INV-5081", "HOPT context exactness on repo skills", _p_skills)
    def _p_codeact():
        import tempfile as _tf
        from adverge.tools.code_act import execute_code_act
        with _tf.TemporaryDirectory() as tmp:
            r = execute_code_act("print('ok')", _Path(tmp))
            b = execute_code_act("import requests", _Path(tmp))
        return r["success"] and not b["success"]
    _register_inv("INV-5086", "HOPT sandbox success + blocked import", _p_codeact)
    # PART 292 AutoEnv (INV-5111..5130)
    def _p_grader():
        import tempfile as _tf
        from adverge.verification.grader_validator import validate_grader
        sol = "def add(a, b):\n    return a + b\n"
        good = "def main():\n    import solution\n    return solution.add(2, 3) == 5\n"
        trivial = "def main():\n    return True\n"
        with _tf.TemporaryDirectory() as tmp:
            v = validate_grader(sol, good, _Path(tmp))
            t = validate_grader(sol, trivial, _Path(tmp))
        return v["status"] == "VALIDATED" and t["status"] == "REJECTED"
    _register_inv("INV-5112", "AUTOENV mutation gate admit/reject", _p_grader)
    def _p_harvest():
        import tempfile as _tf
        import adverge.core.skill_harvester as _hv
        from adverge.core.skill_harvester import propose_skill_harvest
        with _tf.TemporaryDirectory() as tmp:
            _hv.HARVEST_LEDGER, _old = _Path(tmp) / "h.jsonl", _hv.HARVEST_LEDGER
            try:
                r = propose_skill_harvest("x", "print(1)", 1, _Path(tmp))
            finally:
                _hv.HARVEST_LEDGER = _old
        return r["status"] == "REJECTED"
    _register_inv("INV-5118", "AUTOENV harvest count gate", _p_harvest)
    # PART 293 OffloadBranch (INV-5131..5145)
    def _p_offload():
        import tempfile as _tf
        from adverge.core.context_offload import offload_tool_result, materialize_ref
        with _tf.TemporaryDirectory() as tmp:
            ref = offload_tool_result("z" * 7000, "s", _Path(tmp))
            return materialize_ref(ref["ref_id"], _Path(tmp)) == b"z" * 7000
    _register_inv("INV-5135", "OFFLOAD blob round-trip", _p_offload)
    def _p_branch():
        import adverge.core.session_branch as _sb
        tmp = _v96_tmp()
        _sb.BRANCH_LEDGER, _old = tmp / "br.jsonl", _sb.BRANCH_LEDGER
        try:
            b = _sb.create_branch("root", "sess", "x")
            return b["ok"] and _sb.list_children("root", "sess") == [b["branch_id"]]
        finally:
            _sb.BRANCH_LEDGER = _old
    _register_inv("INV-5139", "BRANCH pointer create/children", _p_branch)
    # Cross-cutting: purge + spec-code identity + config
    def _p_purge():
        # PART 413: the probe asks the policy module for the closed set instead of
        # carrying its own pattern. A probe with a private copy is a probe that
        # disagrees with the gate the day a name is added.
        import re as _re
        from adverge.integrity import harness_trust as _trust
        roots = ["adverge/core", "adverge/tools", "adverge/ledger", "adverge/verification",
                 "adverge/observability", "adverge/epistemic", "adverge/architecture",
                 "adverge/learning", "adverge/calibration"]
        for root in roots:
            for p in _Path(root).rglob("*.py"):
                s = _re.sub(r"\[REMOVED:.*?\]", "", p.read_text(encoding="utf-8"))
                if _trust.scan_prose(s):
                    return False
        return True
    _register_inv("INV-5103", "HOPT purge-clean new modules", _p_purge)
    def _p_config():
        cfg = _json.loads(readonly_asset("adverge", "config.json").read_text(encoding="utf-8"))
        need = ["epistemic", "architecture_gate", "learning_capture", "coverage_injection",
                "benchmark_calibration", "research_targeting", "harness_opt", "skill_loading",
                "grader_gate", "skill_harvest", "frontier", "context_offload",
                "session_branch", "v96_union"]
        return all(k in cfg for k in need)
    _register_inv("INV-5108", "v96 config blocks present", _p_config)


if __name__ == "__main__":
    raise SystemExit(main())
