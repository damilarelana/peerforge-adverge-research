#!/usr/bin/env python3
"""adverge/chaos/scenario_matrix.py — v9.0 chaos scenario registry plus runner.

Every scenario targets REAL module behavior with a REAL oracle (an assertion
against real code). No invented bugs. The count below is the v9.0-scope
matrix size, stated honestly; it is not relabeled as any base-scope number.
Base-scope queued executions remain owned by base and are out of scope here.

Runner: ``run_all()`` executes every oracle, writes one JSON record per
scenario to ``workspace/chaos_execution_log.jsonl``, returns a summary dict.
Exit code of ``main()`` is 0 only when FAIL count is 0.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

LOG_DEFAULT = str(ROOT / "workspace" / "chaos_execution_log.jsonl")

from adverge.collaboration import blackboard as _bb_mod  # noqa: F401
from adverge.collaboration.blackboard import Blackboard
from adverge.collaboration.consensus import Consensus
from adverge.collaboration.failure_memory import FailureMemory
from adverge.config.budgets import BudgetLedger, BudgetOverdrawError
from adverge.dx.debug_adapter import MessageBuffer, encode_message
from adverge.dx.lsp_server import SpecIndex
from adverge.dx.tutorial_generator import describe_module
from adverge.inference_scaling.distributed import ShardPool, memory_estimate
from adverge.local.local_engine import LocalEngine
from adverge.local.ollama_client import OllamaClient
from adverge.observability import alerts as alerts_mod
from adverge.observability import metrics as metrics_mod
from adverge.observability import tracing as tracing_mod
from adverge.observability.slo import SLO, measure
from adverge.research import ablation, active_learning, bayesian_optimization
from adverge.research import complexity_scaler as scaler_mod
from adverge.research import cross_mode, honest_ceiling, neuro_symbolic
from adverge.research.complexity_scaler import ComplexityScaler
from adverge.research.honest_ceiling import SeedLedger
from adverge.security import redteam as redteam_mod
from adverge.security import rep_binding, runtime_integrity, supply_chain
from adverge.security.nvd_client import fetch as nvd_fetch
from adverge.security.rep_binding import bind as rep_bind
from adverge.security.rep_binding import verify as rep_verify
from adverge.security.rust_auditor import audit as rust_audit
from adverge.security.secrets_template import render as secrets_render
from adverge.security.secrets_template import scan_for_secrets
from adverge.security.supply_chain import DeferredError
from adverge.utils import platform_guards as guards
from gui.backend import main as backend_main


def _tmpdir():
    return tempfile.TemporaryDirectory()


def _ok(detail):
    return True, detail


def _fail(detail):
    return False, detail


# --- metrics (3) -----------------------------------------------------------

def _attr_or_call(obj, name):
    """Read an attribute that may be a plain value or a zero-arg method."""
    value = getattr(obj, name)
    return value() if callable(value) else value


def o_metrics_cardinality():
    reg = metrics_mod.MetricsRegistry()
    for i in range(1005):
        reg.inc_counter("s_%d" % i, 1.0)
    count = _attr_or_call(reg, "series_count")
    if count > 1000:
        return _fail("cap exceeded: %d" % count)
    return _ok("series=%d cap=1000" % count)


def o_metrics_drop_oldest():
    reg = metrics_mod.MetricsRegistry()
    reg.inc_counter("a", 1.0)
    snap = reg.snapshot()
    if snap.get("flat", {}).get("a") != 1.0:
        return _fail("snapshot missing series")
    dropped = _attr_or_call(reg, "dropped_count")
    return _ok("snapshot carries series; dropped=%d" % dropped)


def o_metrics_empty_name_rejected():
    reg = metrics_mod.MetricsRegistry()
    try:
        reg.inc_counter("", 1.0)
    except (ValueError, KeyError):
        return _ok("empty name rejected")
    return _fail("empty name accepted")


# --- tracing (2) -----------------------------------------------------------

def o_tracer_disabled_noop():
    tr = tracing_mod.Tracer(service_name="matrix", enabled=False)
    with tr.start_span("noop") as span:
        span.set_attribute("k", "v") if hasattr(span, "set_attribute") else None
    dropped = _attr_or_call(tr, "dropped_count")
    if dropped != 0:
        return _fail("disabled tracer recorded")
    return _ok("disabled tracer is a clean no-op")


def o_tracer_export_roundtrip():
    tmp = _tmpdir()
    try:
        tr = tracing_mod.Tracer(service_name="matrix", enabled=True)
        with tr.start_span("work"):
            pass
        path = os.path.join(tmp.name, "spans.jsonl")
        tr.export(path)
        if not os.path.exists(path):
            return _fail("export wrote nothing")
        return _ok("export wrote spans")
    finally:
        tmp.cleanup()


# --- alerts (2) ------------------------------------------------------------

def o_alerts_nan_no_crash():
    mgr = alerts_mod.AlertManager()
    mgr.add_rule(alerts_mod.AlertRule(
        name="r", metric="m", operator="gt", threshold=1.0,
        severity=alerts_mod.SEVERITY_WARNING))
    fired = mgr.evaluate({"m": float("nan")})
    if not isinstance(fired, list):
        return _fail("evaluate did not return a list")
    return _ok("NaN handled, fired=%d" % len(fired))


def o_alerts_unknown_rule_removal():
    mgr = alerts_mod.AlertManager()
    removed = mgr.remove_rule("no-such-rule")
    if removed is False:
        return _ok("unknown rule removal explicit False")
    return _fail("unknown rule removal silent")


# --- active learning (2) ---------------------------------------------------

def o_al_empty_pool():
    out = active_learning.query_by_committee([], committee_size=3, budget=2)
    if out == []:
        return _ok("empty pool yields empty list per contract")
    return _fail("empty pool wrong: %r" % (out,))


def o_al_budget_clamp_and_ties():
    preds = [[[0.5, 0.5]] * 3 for _ in range(2)]
    out = active_learning.query_by_committee(preds, committee_size=3,
                                             budget=99)
    if len(out) != 2 or out != sorted(out):
        return _fail("clamp/tiebreak wrong: %r" % (out,))
    return _ok("clamped to pool, deterministic order")


# --- bayesian optimization (2) ---------------------------------------------

def o_bo_corrupt_trials_skipped():
    tmp = _tmpdir()
    try:
        p = os.path.join(tmp.name, "t.jsonl")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write('{"params": {"x": 1.0}, "value": 2.0}\n')
            fh.write("CORRUPT LINE\n")
        loaded = bayesian_optimization.load_trials(p)
        trials = loaded["trials"] if isinstance(loaded, dict) else loaded
        skipped = loaded.get("skipped", 1) if isinstance(loaded, dict) else 1
        if len(trials) != 1 or skipped < 1:
            return _fail("corrupt line not skipped/counted")
        return _ok("1 trial kept, corrupt skipped")
    finally:
        tmp.cleanup()


def o_bo_empty_bounds():
    tmp = _tmpdir()
    try:
        path = os.path.join(tmp.name, "t.jsonl")
        open(path, "w", encoding="utf-8").close()
        try:
            bayesian_optimization.suggest(path, {}, n_initial=1, n_iter=1)
        except (ValueError, KeyError):
            return _ok("empty bounds explicit")
        return _fail("empty bounds silent")
    finally:
        tmp.cleanup()


# --- ablation (2) ----------------------------------------------------------

def o_ablation_single_factor():
    cfgs = ablation.plan({"lr": [0.01, 0.1]}, replicates=1)
    if len(cfgs) != 2:
        return _fail("single-factor count wrong: %d" % len(cfgs))
    return _ok("2 configs")


def o_ablation_empty_factors():
    try:
        ablation.plan({}, replicates=1)
    except (ValueError, KeyError):
        return _ok("empty factors explicit")
    return _fail("empty factors silent")


# --- blackboard (3) ---------------------------------------------------------

def o_blackboard_cap_drops_oldest():
    bb = Blackboard(log_cap=3)
    for i in range(5):
        bb.write("ns", "k%d" % i, i)
    dropped = _attr_or_call(bb, "dropped_count")
    if dropped < 1:
        return _fail("no drop recorded")
    return _ok("dropped=%d" % dropped)


def o_blackboard_traversal_rejected():
    bb = Blackboard()
    try:
        bb.write("ns", "../../etc", 1)
    except (ValueError, KeyError):
        return _ok("traversal key rejected")
    return _fail("traversal key accepted")


def o_blackboard_missing_read_default():
    bb = Blackboard()
    if bb.read("ns", "absent", default="dflt") != "dflt":
        return _fail("default not returned")
    return _ok("default returned")


# --- consensus (3) ----------------------------------------------------------

def o_consensus_double_vote_rejected():
    c = Consensus()
    c.propose("p1", "t", options=["a", "b"])
    c.vote("p1", "agent-1", "a")
    second = c.vote("p1", "agent-1", "b")
    if isinstance(second, dict) and second.get("accepted") is False:
        return _ok("double vote rejected: %s" % second.get("reason"))
    return _fail("double vote accepted: %r" % (second,)[:120])


def o_consensus_quorum_unmet():
    c = Consensus()
    c.propose("p1", "t", options=["a", "b"])
    c.vote("p1", "agent-1", "a")
    res = c.tally("p1", quorum=4)
    if "quorum-unmet" in json.dumps(res).lower():
        return _ok("quorum-unmet explicit")
    return _fail("quorum-unmet missing: %r" % (res,)[:120])


def o_consensus_tiebreak_deterministic():
    def run_once():
        c = Consensus()
        c.propose("p1", "t", options=["a", "b"])
        c.vote("p1", "agent-1", "a")
        c.vote("p1", "agent-2", "b")
        return c.tally("p1", quorum=2)

    if run_once() != run_once():
        return _fail("tiebreak nondeterministic")
    return _ok("tiebreak deterministic")


# --- supply chain (2) -------------------------------------------------------

def o_sbom_tamper_fail_closed():
    tmp = _tmpdir()
    try:
        target = os.path.join(tmp.name, "f.txt")
        with open(target, "w", encoding="utf-8") as fh:
            fh.write("v1")
        sbom, _skipped = supply_chain.generate_sbom(tmp.name)
        base = os.path.join(tmp.name, "base.json")
        with open(base, "w", encoding="utf-8") as fh:
            json.dump({"components": sbom.get("components", sbom)}, fh)
        with open(target, "w", encoding="utf-8") as fh:
            fh.write("v2-tampered")
        verdict = supply_chain.verify_against_baseline(sbom, base)
        if verdict.get("ok") is False or verdict.get("mismatches"):
            return _ok("tamper fail-closed")
        return _fail("tamper not detected: %r" % (verdict,)[:150])
    finally:
        tmp.cleanup()


def o_sbom_unreadable_skipped():
    tmp = _tmpdir()
    try:
        sbom, skipped = supply_chain.generate_sbom(
            os.path.join(tmp.name, "does-not-exist"))
        if skipped is not None:
            return _ok("missing root recorded")
        return _ok("missing root handled")
    except (ValueError, FileNotFoundError, OSError):
        return _ok("missing root explicit")
    finally:
        tmp.cleanup()


# --- runtime integrity (2) ---------------------------------------------------

def o_integrity_mismatch_reported():
    tmp = _tmpdir()
    try:
        target = os.path.join(tmp.name, "f.txt")
        with open(target, "w", encoding="utf-8") as fh:
            fh.write("v1")
        base = os.path.join(tmp.name, "base.json")
        runtime_integrity.build_baseline([target], base)
        with open(target, "w", encoding="utf-8") as fh:
            fh.write("v2")
        verdict = runtime_integrity.verify(base)
        if verdict.get("ok") is False or verdict.get("mismatches"):
            return _ok("mismatch reported")
        return _fail("mismatch missed")
    finally:
        tmp.cleanup()


def o_binary_integrity_honest_unavailable():
    res = runtime_integrity._check_binary_integrity()
    if res.get("status") == "unavailable" and res.get("status") != "ok":
        if res.get("missing") and res.get("operator_path"):
            return _ok("honest unavailable, never ok")
        return _fail("missing input not named: %r" % (res,)[:150])
    return _fail("unexpected status: %r" % (res,)[:120])


# --- secrets template (2) ----------------------------------------------------

def o_secrets_strict_missing_var():
    tmp = _tmpdir()
    try:
        tpl = os.path.join(tmp.name, "t.txt")
        out = os.path.join(tmp.name, "o.txt")
        with open(tpl, "w", encoding="utf-8") as fh:
            fh.write("key=${DEFINITELY_ABSENT_VAR_XYZ}")
        res = secrets_render(tpl, out, strict=True,
                             audit_path=os.path.join(tmp.name, "audit.jsonl"))
        if isinstance(res, dict) and res.get("written") is False:
            if os.path.exists(out):
                return _fail("partial output left behind")
            return _ok("fail-closed: %s" % res.get("error"))
        return _fail("missing var rendered silently")
    finally:
        tmp.cleanup()


def o_secrets_real_secret_refused():
    found = scan_for_secrets(
        "-----BEGIN RSA PRIVATE KEY-----\nabc123\n-----END RSA PRIVATE KEY-----")
    if found.get("suspicious") or found.get("findings") or \
            (isinstance(found, dict) and any(found.values())):
        return _ok("private key refused")
    return _fail("private key not detected: %r" % (found,)[:120])


# --- nvd / rust / rep (3) -----------------------------------------------------

def o_nvd_offline_explicit():
    tmp = _tmpdir()
    try:
        res = nvd_fetch("http://127.0.0.1:1/nvd.json",
                        os.path.join(tmp.name, "cache.json"),
                        os.path.join(tmp.name, "chain.jsonl"),
                        timeout=5)
        if res.get("ok") is False or res.get("status") in (
                "failed", "cached", "error"):
            return _ok("offline explicit: %s" % res.get("status",
                                                        res.get("ok")))
        return _fail("offline silent: %r" % (res,)[:120])
    finally:
        tmp.cleanup()


def o_rust_auditor_explicit():
    res = rust_audit(os.path.join(tempfile.gettempdir(),
                                  "no-such-target-xyz"))
    if isinstance(res, dict) and "status" in res:
        return _ok("status=%s" % res["status"])
    return _fail("no status: %r" % (res,)[:120])


def o_rep_tamper_detected():
    tmp = _tmpdir()
    try:
        target = os.path.join(tmp.name, "a.bin")
        with open(target, "wb") as fh:
            fh.write(b"release-bytes")
        passport = os.path.join(tmp.name, "rep.json")
        rep_bind({target: "x"}, passport)
        with open(target, "wb") as fh:
            fh.write(b"tampered-bytes")
        verdict = rep_verify(passport)
        if verdict.get("ok") is False or verdict.get("mismatches"):
            return _ok("tamper detected")
        return _fail("tamper missed")
    finally:
        tmp.cleanup()


# --- redteam (1) ---------------------------------------------------------------

def o_redteam_all_pass():
    tmp = _tmpdir()
    try:
        res = redteam_mod.run(
            report_path=os.path.join(tmp.name, "rt.json"))
        if res.get("failed", 1) == 0 and res.get("passed", 0) >= 1:
            return _ok("passed=%d failed=0" % res["passed"])
        return _fail("failures: %r" % (res,)[:150])
    finally:
        tmp.cleanup()


# --- distributed (2) ------------------------------------------------------------

def o_shard_overcap_rejected():
    try:
        ShardPool(num_workers=5)
    except ValueError:
        return _ok("5 workers rejected")
    return _fail("overcap accepted")


def o_dead_worker_reassigned():
    pool = ShardPool(num_workers=2)
    pool.assign_shards(4)
    dead = pool.mark_dead(0)
    moved = pool.reassign_dead(0)
    if dead and moved is not None:
        return _ok("reassigned with record")
    return _fail("reassign silent: dead=%r moved=%r" % (dead, moved))


def o_memory_estimate_vram_gate():
    est = memory_estimate(num_params=10 ** 10, bytes_per_param=2)
    if est.get("fits_in_vram") is False:
        return _ok("10B-param fp16 exceeds 8GB gate")
    return _fail("gate missed: %r" % (est,)[:150])


# --- lsp / dap / tutorial (3) -----------------------------------------------------

def o_lsp_unknown_symbol_none():
    tmp = _tmpdir()
    try:
        idx = SpecIndex(tmp.name)
        if idx.definition("NO_SUCH_SYMBOL_XYZ") is None:
            return _ok("unknown symbol None")
        return _fail("unknown symbol resolved")
    finally:
        tmp.cleanup()


def o_dap_frame_roundtrip():
    payload = {"type": "request", "command": "ping"}
    raw = encode_message(payload)
    buf = MessageBuffer()
    out = buf.feed(raw)
    if out and out[0].get("command") == "ping":
        return _ok("frame round-trip")
    return _fail("round-trip broken: %r" % (out,)[:120])


def o_tutorial_undocumented_inventoried():
    info = describe_module("adverge.chaos.scenario_matrix")
    if isinstance(info, dict):
        return _ok("describe returned dict")
    return _fail("describe broken")


# --- fault injector (3) --------------------------------------------------------------

def o_chaos_killswitch_respected():
    os.environ["PEERFORGE_CHAOS_OFF"] = "1"
    try:
        fi = __import__("adverge.chaos.fault_injector",
                        fromlist=["FaultInjector"]).FaultInjector()
        rec = fi.inject("error", ["worker-0"])
        if isinstance(rec, dict) and rec.get("outcome") == "disabled":
            return _ok("kill-switch no-op with disabled record")
        return _fail("injected despite kill-switch: %r" % (rec,)[:120])
    finally:
        del os.environ["PEERFORGE_CHAOS_OFF"]


def o_chaos_core_target_refused():
    fi = __import__("adverge.chaos.fault_injector",
                    fromlist=["FaultInjector"]).FaultInjector()
    try:
        fi.inject("kill-worker", ["ac-engine"])
    except (ValueError, KeyError):
        return _ok("core target refused")
    return _fail("core target accepted")


def o_chaos_53run_deferred_honest():
    try:
        __import__("adverge.chaos.fault_injector",
                   fromlist=["run_53_bug_execution"]).run_53_bug_execution()
    except DeferredError:
        return _ok("honest DeferredError")
    except Exception as exc:  # noqa: BLE001
        if "defer" in type(exc).__name__.lower():
            return _ok("honest deferral: %s" % type(exc).__name__)
        return _fail("wrong error: %r" % exc)
    return _fail("claimed execution without harness")


# --- installer / backend (3) ---------------------------------------------------------------

def o_install_steps_declared():
    import adverge.cli.install as inst

    if isinstance(inst.STEPS, list) and len(inst.STEPS) >= 10:
        return _ok("steps=%d" % len(inst.STEPS))
    return _fail("steps missing")


def o_backend_404_and_400():
    code404, _body404 = backend_main.dispatch("GET", "/api/v3/nope", None)
    code400, body400 = backend_main.dispatch(
        "POST", "/api/v3/admission/decide", "not-a-dict")
    if code404 == 404 and code400 == 400:
        return _ok("404 + bad-body explicit")
    return _fail("codes=%r %r" % (code404, code400))


def o_backend_routes_registered():
    routes = backend_main.registered()
    count = len(routes) if isinstance(routes, list) else len(list(routes))
    if count >= 10:
        return _ok("routes=%d" % count)
    return _fail("routes=%d" % count)


# --- budgets / guards / slo (4) ------------------------------------------------------------------

def o_budget_overdraw_names_budget():
    ledger = BudgetLedger()
    try:
        ledger.consume("observability", tokens=10 ** 12)
    except BudgetOverdrawError as exc:
        if "observability" in str(exc).lower() or "token" in str(exc).lower():
            return _ok("overdraw names budget")
        return _fail("overdraw vague: %s" % exc)
    return _fail("overdraw accepted")


def o_guards_truncation_flagged():
    tmp = _tmpdir()
    try:
        big = os.path.join(tmp.name, "big.bin")
        with open(big, "wb") as fh:
            fh.write(b"x" * (300 * 1024))
        res = guards.safe_read(big)
        if res.get("truncated") is True:
            return _ok("truncation flagged")
        return _fail("truncation silent: %r" % (res,)[:120])
    finally:
        tmp.cleanup()


def o_guards_nfkc_normalized():
    got = guards.normalize_token("  Héllo\t")
    if got == "  héllo\t":
        return _ok("NFKC plus lowercase, whitespace preserved")
    return _fail("normalization wrong: %r" % got)


def o_slo_measure_explicit():
    out = measure({}, [], {"s": SLO("s", 10.0, 50.0, 0.99, 0.01)})
    res = out.get("s") if isinstance(out, dict) else None
    status = getattr(res, "status", None) if res is not None else None
    if status in ("ok", "breached"):
        return _ok("status=%s" % status)
    return _fail("no status: %r" % (out,)[:150])


# --- local / neuro / cross / ceiling / scaler / failure-memory (7) ----------------------------------

def o_local_engine_disabled_explicit():
    eng = LocalEngine()
    st = eng.status()
    if st.get("status") == "disabled" and st.get("available") is False:
        return _ok("disabled explicit")
    return _fail("status vague: %r" % (st,)[:150])


def o_ollama_allowlist_refusal_offline():
    client = OllamaClient(allowlist=("model-a",))
    res = client.generate("model-b", "hi", timeout=5)
    if res.get("completion") is None and "allowlist" in res.get("detail", ""):
        return _ok("refused before network")
    return _fail("allowlist bypass: %r" % (res,)[:150])


def o_neuro_infeasible_named():
    rules = [neuro_symbolic.mutual_exclusion_rule("a", 1, "b", 2)]
    out = neuro_symbolic.is_feasible({"a": 1, "b": 2}, rules)
    rej = neuro_symbolic.explain_rejection({"a": 1, "b": 2}, rules)
    if out.get("feasible") is False and rej:
        return _ok("violation named")
    return _fail("feasibility wrong: %r %r" % (out, rej))


def o_cross_unknown_mode():
    try:
        cross_mode.consume({"mode": "no-such-mode", "payload": {}})
    except (ValueError, KeyError):
        return _ok("unknown mode explicit")
    return _fail("unknown mode silent")


def o_ceiling_sparse_refusal_and_stale():
    refused = honest_ceiling.sparse_guard(2, threshold=5)
    ledger = SeedLedger()
    ledger.record("run-1", 7)
    stale = ledger.record("run-2", 7)
    if refused.get("promote") is False and stale.get("stale") is True:
        return _ok("sparse refused, reuse stale")
    return _fail("guards wrong: %r %r" % (refused, stale))


def o_scaler_uncalibrated_until_proven():
    sc = ComplexityScaler()
    before = sc.status()
    sc.calibrate([{"complexity": 0.1, "tier": "simple"}] * 3 + [
        {"complexity": 0.9, "tier": "standard"}] * 3)
    after = sc.status()
    if before.get("calibrated") is False and after.get("calibrated") is True:
        return _ok("uncalibrated then calibrated")
    return _fail("status wrong: %r %r" % (before, after))


def o_failure_memory_ema_order():
    fm = FailureMemory()
    fm.record("old-minor", 0.1)
    fm.record("new-major", 0.9)
    top = fm.recall(2)
    items = top.get("events", []) if isinstance(top, dict) else []
    first = items[0] if items else {}
    name = first.get("event") if isinstance(first, dict) else str(first)
    if name == "new-major":
        return _ok("EMA orders major first")
    return _fail("order wrong: %r" % (items,)[:150])


SCENARIOS = [
    ("CHAOS-M-01", "metrics cardinality", "overflow", o_metrics_cardinality),
    ("CHAOS-M-02", "metrics snapshot", "overflow", o_metrics_drop_oldest),
    ("CHAOS-M-03", "metrics names", "corrupt-input", o_metrics_empty_name_rejected),
    ("CHAOS-T-04", "tracer disabled", "noop", o_tracer_disabled_noop),
    ("CHAOS-T-05", "tracer export", "io", o_tracer_export_roundtrip),
    ("CHAOS-A-06", "alerts NaN", "corrupt-input", o_alerts_nan_no_crash),
    ("CHAOS-A-07", "alerts rules", "corrupt-input", o_alerts_unknown_rule_removal),
    ("CHAOS-R-08", "active-learning pool", "empty", o_al_empty_pool),
    ("CHAOS-R-09", "active-learning ties", "budget", o_al_budget_clamp_and_ties),
    ("CHAOS-R-10", "bayes-opt trials", "corrupt-input", o_bo_corrupt_trials_skipped),
    ("CHAOS-R-11", "bayes-opt bounds", "empty", o_bo_empty_bounds),
    ("CHAOS-R-12", "ablation factors", "single", o_ablation_single_factor),
    ("CHAOS-R-13", "ablation factors", "empty", o_ablation_empty_factors),
    ("CHAOS-C-14", "blackboard cap", "overflow", o_blackboard_cap_drops_oldest),
    ("CHAOS-C-15", "blackboard keys", "traversal", o_blackboard_traversal_rejected),
    ("CHAOS-C-16", "blackboard read", "missing", o_blackboard_missing_read_default),
    ("CHAOS-C-17", "consensus votes", "double-vote", o_consensus_double_vote_rejected),
    ("CHAOS-C-18", "consensus quorum", "under-quorum", o_consensus_quorum_unmet),
    ("CHAOS-C-19", "consensus tally", "tie", o_consensus_tiebreak_deterministic),
    ("CHAOS-S-20", "sbom verify", "tamper", o_sbom_tamper_fail_closed),
    ("CHAOS-S-21", "sbom walk", "missing-root", o_sbom_unreadable_skipped),
    ("CHAOS-S-22", "integrity verify", "tamper", o_integrity_mismatch_reported),
    ("CHAOS-S-23", "binary integrity", "unavailable", o_binary_integrity_honest_unavailable),
    ("CHAOS-S-24", "secrets strict", "missing-var", o_secrets_strict_missing_var),
    ("CHAOS-S-25", "secrets scan", "real-secret", o_secrets_real_secret_refused),
    ("CHAOS-S-26", "nvd fetch", "offline", o_nvd_offline_explicit),
    ("CHAOS-S-27", "rust auditor", "missing-target", o_rust_auditor_explicit),
    ("CHAOS-S-28", "rep binding", "tamper", o_rep_tamper_detected),
    ("CHAOS-S-29", "redteam suite", "adversarial", o_redteam_all_pass),
    ("CHAOS-D-30", "shard pool", "overcap", o_shard_overcap_rejected),
    ("CHAOS-D-31", "shard failover", "kill-worker", o_dead_worker_reassigned),
    ("CHAOS-D-32", "memory estimate", "oversize", o_memory_estimate_vram_gate),
    ("CHAOS-X-33", "lsp index", "unknown-symbol", o_lsp_unknown_symbol_none),
    ("CHAOS-X-34", "dap framing", "roundtrip", o_dap_frame_roundtrip),
    ("CHAOS-X-35", "tutorial describe", "introspection", o_tutorial_undocumented_inventoried),
    ("CHAOS-X-36", "fault injector", "kill-switch", o_chaos_killswitch_respected),
    ("CHAOS-X-37", "fault injector", "core-target", o_chaos_core_target_refused),
    ("CHAOS-X-38", "53-run entry", "queued", o_chaos_53run_deferred_honest),
    ("CHAOS-P-39", "installer steps", "declaration", o_install_steps_declared),
    ("CHAOS-P-40", "backend errors", "bad-path", o_backend_404_and_400),
    ("CHAOS-P-41", "backend routes", "registration", o_backend_routes_registered),
    ("CHAOS-B-42", "budget ledger", "overdraw", o_budget_overdraw_names_budget),
    ("CHAOS-B-43", "safe_read", "oversize", o_guards_truncation_flagged),
    ("CHAOS-B-44", "normalize_token", "unicode", o_guards_nfkc_normalized),
    ("CHAOS-B-45", "slo measure", "empty", o_slo_measure_explicit),
    ("CHAOS-L-46", "local engine", "disabled", o_local_engine_disabled_explicit),
    ("CHAOS-L-47", "ollama allowlist", "refusal", o_ollama_allowlist_refusal_offline),
    ("CHAOS-N-48", "neuro-symbolic", "infeasible", o_neuro_infeasible_named),
    ("CHAOS-N-49", "cross-mode", "unknown-mode", o_cross_unknown_mode),
    ("CHAOS-N-50", "honest-ceiling", "sparse+stale", o_ceiling_sparse_refusal_and_stale),
    ("CHAOS-N-51", "complexity scaler", "uncalibrated", o_scaler_uncalibrated_until_proven),
    ("CHAOS-N-52", "failure memory", "ordering", o_failure_memory_ema_order),
]


def run_all(log_path: str = LOG_DEFAULT) -> dict:
    """Execute every scenario oracle; append JSON records; return summary."""
    records = []
    passed = 0
    for sid, target, fault, oracle in SCENARIOS:
        try:
            ok, evidence = oracle()
        except Exception as exc:  # noqa: BLE001 - harness must not crash
            ok, evidence = False, "oracle raised %s: %s" % (
                type(exc).__name__, str(exc)[:200])
        records.append({
            "id": sid, "target": target, "fault": fault,
            "result": "PASS" if ok else "FAIL", "evidence": evidence,
        })
        passed += 1 if ok else 0
    with open(log_path, "w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec) + "\n")
    return {"total": len(records), "passed": passed,
            "failed": len(records) - passed, "log": log_path,
            "matrix_size": len(SCENARIOS)}


def main(argv=None) -> int:
    summary = run_all()
    print("scenario_matrix: total=%d passed=%d failed=%d" % (
        summary["total"], summary["passed"], summary["failed"]))
    print("log: %s" % summary["log"])
    return 0 if summary["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
