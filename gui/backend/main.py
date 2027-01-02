#!/usr/bin/env python3
# /peerforge-adverge-research/gui/backend/main.py
"""Stdlib-only router registry for the PeerForge Adverge GUI backend.

No web framework is used. ROUTES maps every /api/v3/* prefix to a
method, path, and handler. Each handler is real: it validates its input
and returns an explicit (status, payload) pair whose payload follows a
fixed schema. Unknown paths yield 404; bad input yields 400 with the
offending fields named. registered() lists the table for introspection.

PART 336 §336.2 completes the other half of that sentence: a GET that is
not an API route is answered from ``gui/frontend`` on disk, so the console
serves itself (SYS-72) instead of 404ing at ``/``.
"""

import json
import logging
import os
import sys
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote
from urllib.parse import urlparse as _urlparse
from urllib.parse import urlparse

# --- PART 344: the request recorder ----------------------------------------
# Same dual import as every other module here: this file is executed as a script
# by the launcher and imported as a package by the tests.
try:  # script invocation: gui/backend is on sys.path
    import metrics
except ImportError:  # package invocation
    from gui.backend import metrics

EVENTS_PATH = "/api/v3/events"
FINAL_OUTPUT_HTML_PATH = "/api/v3/research/final-output-html"
FINAL_ARTIFACT_PATH = "/api/v3/research/final-output-artifact"

#: The final-output frame is a self-contained deliverable: inline scripts and
#: styles are allowed, but no network egress (no https:) is permitted. A
#: generator that needs a library embeds it instead of fetching a CDN.
FINAL_OUTPUT_CSP = (
    "default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval'; "
    "style-src 'unsafe-inline'; img-src data: blob:; media-src data: blob:; "
    "font-src data:; connect-src 'none'; frame-src 'none'; base-uri 'none'; "
    "form-action 'none'")
SCHEMA_OK = {"status": "int", "payload": "object"}
SCHEMA_ERROR = {"status": "int", "error": "string", "fields?": "list[string]"}

# The server-side log is the only place a failure may name a filesystem path.
# A client gets a stable code, a generic sentence and the request id that finds
# the full record in this log, so an operator can debug without the process
# telling an unauthenticated caller where its files live.
LOGGER = logging.getLogger("peerforge.gui")
REQUEST_ID_HEADER = "X-Request-ID"


def _ok(payload):
    return 200, {"status": 200, "payload": payload}


def _created(payload):
    return 201, {"status": 201, "payload": payload}


def _not_found(path):
    return 404, {"status": 404, "error": "not_found", "path": path}


def _bad_request(fields):
    return 400, {"status": 400, "error": "validation_failed", "fields": list(fields)}


def h_observability(_body):
    """PART 344: the numbers the console's own API measured, not metric names.

    `metrics` stays for readers that look for the list; the facts are the four
    reduced values from `metrics.facts()`. An empty window says "no samples
    yet" — a panel that prints 0 ms for a service nobody has called is
    reporting a measurement it did not take.
    """
    try:  # script invocation: gui/backend is on sys.path
        from metrics import facts
    except ImportError:  # package invocation
        from gui.backend.metrics import facts
    return _ok({"service": "observability",
                "metrics": ["latency_p50_ms", "latency_p99_ms", "error_rate",
                            "throughput_per_s"],
                **facts()})


def h_research(body):
    """PART 339 §339.22: the real research status, not a fabricated phase.

    The PART 337 stub answered `phase: "verify"` for every call, which is a
    literal that was never read. It now delegates to the retrieval status
    handler, so this route and the panel stream carry the session file's truth
    (or `absent`)."""
    try:  # script invocation: gui/backend is on sys.path
        from research_routes import h_research_status
    except ImportError:  # package invocation
        from gui.backend.research_routes import h_research_status
    return h_research_status(body)


def _declared(payload: dict) -> tuple:
    """A fixed diagnostic is declared, not measured; say so in the payload."""
    payload.update({"declared": True, "measured": False, "source": "declared"})
    return _ok(payload)


def _component_marker(component):
    """Read the installer's component marker if it exists; never invent one."""
    path = Path.home() / ".peerforge" / "components" / component / "installed.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _measured(payload):
    payload.update({"declared": False, "measured": True, "built": True,
                    "source": "measured"})
    return _ok(payload)


def h_collab(_body):
    """Measured collaboration-board state from the persisted board and marker.

    The board is local to one machine. No persisted board means zero members
    and revision zero; the envelope comes from the installer marker when
    present and otherwise from the shipped module cap.
    """
    try:
        from adverge.collaboration import Blackboard, MAX_CONCURRENT_AGENTS
    except Exception as exc:  # noqa: BLE001 - an import failure is a state
        return _ok({"service": "collab", "envelope": None, "members": None,
                    "built": True, "measured": False, "declared": False,
                    "source": "unavailable",
                    "reason": "collaboration module unavailable: %s" % type(exc).__name__})
    marker = _component_marker("collab") or {}
    try:
        envelope = int(marker.get("max_envelope_agents") or MAX_CONCURRENT_AGENTS)
    except (TypeError, ValueError):
        envelope = MAX_CONCURRENT_AGENTS
    board_dir = Path(str(marker.get("blackboard") or (Path.home() / ".peerforge" / "blackboard")))
    board_file = None
    for name in ("blackboard.json", "board.json"):
        candidate = board_dir / name
        if candidate.is_file():
            board_file = candidate
            break
    members, revision, present = [], 0, board_file is not None
    reason = "no persisted blackboard file; 0 active members"
    if board_file is not None:
        board = Blackboard()
        loaded = board.load(str(board_file))
        if loaded.get("loaded"):
            log = board.log()
            members = sorted({str(row.get("actor")) for row in log
                              if isinstance(row, dict)
                              and row.get("actor") not in (None, "", "system")})
            revision = int(board.to_dict().get("seq") or 0)
            reason = "measured from the persisted blackboard"
        else:
            reason = "persisted blackboard is unreadable: %s" % loaded.get("error", "unknown")
    return _measured({"service": "collab", "envelope": envelope,
                      "max_envelope_agents": envelope, "members": members,
                      "board_present": present, "revision": revision,
                      "reason": reason})


def h_security_sbom(_body):
    """Read the recorded SBOM artifact and report its real component names.

    No signature is fabricated: absent a verifier, `signed` is false and
    `signature_verified` is false. When no SBOM file exists the response names
    that absence instead of claiming a clean supply chain.
    """
    try:
        from adverge.paths import app_root, state_root
        candidates = [
            ("home", Path.home() / ".peerforge" / "sbom.json"),
            ("state", state_root() / "security" / "sbom.json"),
            ("package", app_root() / "sbom.json"),
        ]
    except Exception as exc:  # noqa: BLE001
        return _ok({"service": "security/sbom", "artifacts": None, "signed": None,
                    "built": True, "measured": False, "declared": False,
                    "source": "unavailable",
                    "reason": "path resolution failed: %s" % type(exc).__name__})
    found = next(((name, path) for name, path in candidates if path.is_file()), None)
    if found is None:
        return _measured({"service": "security/sbom", "artifacts": [],
                          "total_components": 0, "signed": False,
                          "signature_verified": False, "sbom_present": False,
                          "status": "no_artifact",
                          "reason": "no SBOM file found; generate one with "
                                    "adverge.security.supply_chain before relying on this status"})
    source_name, path = found
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        components = data.get("components") if isinstance(data, dict) else None
        if not isinstance(components, list):
            raise ValueError("components is not a list")
    except (OSError, ValueError) as exc:
        return _measured({"service": "security/sbom", "artifacts": [],
                          "total_components": None, "signed": False,
                          "signature_verified": False, "sbom_present": True,
                          "status": "unreadable",
                          "reason": "SBOM file is unreadable: %s" % exc})
    names = [str(row.get("name")) for row in components
             if isinstance(row, dict) and row.get("name") is not None]
    sig_present = (path.with_name(path.name + ".sig")).is_file()
    return _measured({"service": "security/sbom", "artifacts": names[:25],
                      "total_components": len(names), "signed": False,
                      "signature_present": sig_present,
                      "signature_verified": False, "sbom_present": True,
                      "sbom_source": source_name, "status": "present",
                      "reason": "component names read from the recorded SBOM; "
                                "no signature verifier is configured, so signed is false"})


def h_security_integrity(_body):
    """Measured integrity facts: trust-plane, pool, chain and violations."""
    try:
        code, envelope = h_integrity_status({})
        if code != 200 or not isinstance(envelope, dict):
            raise RuntimeError("integrity status returned %s" % code)
        payload = envelope.get("payload") or {}
        violations = payload.get("violations") or {}
        total = violations.get("total") if isinstance(violations, dict) else None
        control = payload.get("control") or {}
        pool = payload.get("pool") or {}
        return _measured({"service": "security/integrity",
                          "checks": ["hash", "control_plane", "pool"],
                          "violations": int(total) if isinstance(total, (int, float)) else None,
                          "prohibited_count": payload.get("prohibited_count"),
                          "control": control.get("verdict") if isinstance(control, dict) else None,
                          "pool": pool.get("verdict") if isinstance(pool, dict) else None,
                          "chain": (payload.get("chain") or {}).get("reason")
                                   if isinstance(payload.get("chain"), dict) else None,
                          "signature": {"verified": False,
                                        "reason": "no signature verifier configured; no result fabricated"},
                          "reason": "control-plane, pool, chain and violation facts measured now"})
    except Exception as exc:  # noqa: BLE001 - an unreadable audit is reported
        return _ok({"service": "security/integrity",
                    "checks": ["hash", "control_plane", "pool"], "violations": None,
                    "built": True, "measured": False, "declared": False,
                    "source": "unavailable",
                    "reason": "integrity status failed: %s: %s" % (type(exc).__name__, exc)})


def h_distributed(_body):
    """Shipped local shard scheduler facts; no network worker pool is claimed."""
    try:
        from adverge.inference_scaling.distributed import MAX_WORKERS, ShardPool
        ShardPool(1).status()  # import/scheduler probe; no process or network started
    except Exception as exc:  # noqa: BLE001
        return _ok({"service": "distributed", "topology": None,
                    "max_envelope_agents": None, "built": True, "measured": False,
                    "declared": False, "source": "unavailable",
                    "reason": "distributed scheduler unavailable: %s" % type(exc).__name__})
    marker = _component_marker("distributed") or {}
    try:
        capacity = int(marker.get("max_envelope_agents") or MAX_WORKERS)
    except (TypeError, ValueError):
        capacity = MAX_WORKERS
    topology = str(marker.get("topology") or "star")
    return _measured({"service": "distributed", "topology": topology,
                      "max_envelope_agents": capacity, "worker_capacity": MAX_WORKERS,
                      "workers": [], "active_workers": 0,
                      "mode": "local-simulation", "pool_running": False,
                      "reason": "local in-process star shard scheduler is available; "
                                "no persistent network worker pool is running"})


def h_dx(_body):
    import shutil
    names = ("ruff", "mypy", "pyright", "pylsp", "node")
    tools = {name: shutil.which(name) is not None for name in names}
    return _ok({"service": "dx", "tools": tools,
                "lsp": bool(tools.get("pyright") or tools.get("pylsp")),
                "format_on_save": None, "built": True, "measured": True,
                "declared": False, "source": "measured",
                "reason": "tool presence is measured; no editor save hook is installed by this build"})


def h_chaos(_body):
    """Chaos module and kill-switch facts. Armed faults are not persisted."""
    try:
        from adverge.chaos import FAULT_TYPES, KILL_SWITCH_ENV
        from adverge.chaos.fault_injector import kill_switch_engaged, DEFAULT_RATE_LIMIT_PER_MINUTE
    except Exception as exc:  # noqa: BLE001
        return _ok({"service": "chaos", "enabled": False, "active_faults": None,
                    "built": True, "measured": False, "declared": False,
                    "source": "unavailable",
                    "reason": "chaos module unavailable: %s" % type(exc).__name__})
    marker = _component_marker("chaos") or {}
    enabled = bool(marker.get("enabled", False))
    kill = bool(kill_switch_engaged())
    policy = str(marker.get("policy") or "opt-in-only")
    return _measured({"service": "chaos", "enabled": enabled and not kill,
                      "kill_switch": kill, "kill_switch_env": KILL_SWITCH_ENV,
                      "active_faults": [], "fault_types": list(FAULT_TYPES),
                      "rate_limit_per_minute": DEFAULT_RATE_LIMIT_PER_MINUTE,
                      "policy": policy,
                      "reason": "faults are per-call only and never persisted; "
                                "the armed-fault list is empty"})


def h_docs(_body):
    try:
        from adverge.paths import app_root
        from adverge.retrieval.session import tasks_root
        root = tasks_root()
        reports = [path for path in root.glob("*/report.md") if path.is_file()]
        tutorials_ready = (app_root() / "docs/user-guide/index.html").is_file()
    except Exception as exc:  # noqa: BLE001 - unreadable state is reported, not zero
        return 500, {"status": 500, "error": "docs_index_unavailable",
                     "fields": [type(exc).__name__]}
    return _ok({"service": "docs", "indexed": len(reports),
                "tutorials_ready": tutorials_ready, "built": True,
                "measured": True, "declared": False, "source": "measured",
                "index": "tasks/*/report.md",
                "reason": "report documents are counted from the task store; no wiki index exists"})


def h_tests(_body):
    """Read the documented spec-test markers if present; never invent counts."""
    marker_testing = _component_marker("testing") or {}
    try:
        minimum = int(marker_testing.get("min_spec_tests") or 20)
    except (TypeError, ValueError):
        minimum = 20
    base = Path(ROOT)
    candidates = [
        ("workspace/spec_test_results.json", base / "workspace" / "spec_test_results.json"),
        ("reports/spec_tests.json", base / "reports" / "spec_tests.json"),
        (".spec_tests_passed", base / ".spec_tests_passed"),
    ]
    found = next(((label, path) for label, path in candidates if path.is_file()), None)
    if found is None:
        return _measured({"service": "tests", "status": "no_marker",
                          "passed": None, "failed": None, "min_required": minimum,
                          "marker": None,
                          "reason": "no spec-test marker found at the documented paths"})
    label, path = found
    try:
        if path.suffix == ".json":
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or "passed" not in data:
                raise ValueError("marker JSON has no passed count")
            passed = int(data.get("passed"))
            failed = int(data["failed"]) if data.get("failed") is not None else None
        else:
            passed = int(path.read_text(encoding="utf-8").strip().split()[0])
            failed = None
    except (OSError, ValueError, IndexError) as exc:
        return _measured({"service": "tests", "status": "unreadable",
                          "passed": None, "failed": None, "min_required": minimum,
                          "marker": label,
                          "reason": "marker unreadable: %s" % type(exc).__name__})
    if failed:
        status = "failed"
    elif passed < minimum:
        status = "below_minimum"
    else:
        status = "passed"
    return _measured({"service": "tests", "status": status,
                      "passed": passed, "failed": failed,
                      "min_required": minimum, "marker": label,
                      "reason": "counts read from the recorded test marker"})


def h_deployment(_body):
    """Liveness/build facts for the deployed process and its health route."""
    try:
        stamp = build_stamp(Path(ROOT))
        version, commit, dirty = stamp.get("version"), stamp.get("commit"), stamp.get("dirty")
    except Exception:  # noqa: BLE001 - identity details are optional
        version, commit, dirty = None, None, None
    return _measured({"service": "deployment", "target": "headless",
                      "healthy": True, "version": version, "commit": commit,
                      "dirty": dirty, "pid": PID, "port": PORT,
                      "reason": "health route answered by the serving process"})


def _declared_not_built(service, reason, requested=None):
    """A write route the build declares but does not implement: no fake success."""
    payload = {"service": service, "declared": True, "measured": False,
               "source": "declared", "built": False, "reason": reason}
    if requested is not None:
        payload["requested"] = requested
    return 501, {"status": 501, "error": "declared_not_built", "payload": payload}


def h_admission(body):
    if not isinstance(body, dict):
        return _bad_request(["body"])
    missing = [k for k in ("subject", "decision") if k not in body]
    if missing:
        return _bad_request(missing)
    if body["decision"] not in ("admit", "reject", "defer"):
        return _bad_request(["decision"])
    return _declared_not_built(
        "admission",
        "admission decisions are not persisted in this build; nothing was recorded",
        {"subject": body.get("subject"), "decision": body.get("decision")})


def h_compaction_schedule(body):
    if not isinstance(body, dict):
        return _bad_request(["body"])
    missing = [k for k in ("window", "policy") if k not in body]
    if missing:
        return _bad_request(missing)
    return _declared_not_built(
        "compaction/schedule",
        "scheduled compaction has no persisted scheduler in this build; nothing was scheduled",
        {"window": body.get("window"), "policy": body.get("policy")})


# PART 337 §337.2: the two panels that had a stream path but no read route.
# No decision or schedule is stored in this build, so the empty list is paired
# with the same declared-not-built disclosure instead of a measured zero.
def h_admission_status(_body):
    return _ok({"service": "admission", "decisions": [], "pending": None,
                "declared": True, "measured": False, "built": False,
                "reason": "admission decisions are not persisted in this build"})


def h_compaction_status(_body):
    return _ok({"service": "compaction", "scheduled": [], "window": None,
                "declared": True, "measured": False, "built": False,
                "reason": "scheduled compaction is not built in this build"})


# --- PART 280 integrity endpoint (adapted to stdlib router; same semantics) ---
def h_integrity_status(body):
    """The measured integrity state, not a constant (PART 280, PART 413).

    Five facts, each read from something that exists:

    * `prohibited` — registry and provider records scanned by the policy module.
      A non-zero count is the one finding that makes the pool unusable;
    * `pool` — independence per model family, computed from the same records the
      spawn will use;
    * `chain` — the task's artifact hash chain, verified now. No task means
      `no_task`, never `ok`;
    * `violations` — the run's violation ledger, summarised by code and harness;
    * the PART 280 numbers (`cdr`, `drifts`, `probe_findings`) read from the
      artifacts that already carry them.

    Every absent input is a named state (`unknown`, `no_task`, `unreadable`), so a
    panel cannot render a clean system out of a failed read.
    """
    import os

    from adverge.integrity import harness_trust

    task_id = body.get("task_id") if isinstance(body, dict) else None
    cdr, runnable_invalid, drifts, probe_findings = 0.0, False, 0, 0
    protocol_conformance = "unknown"
    task_dir = os.path.join("tasks", str(task_id)) if task_id else ""
    if task_id:
        try:
            with open(os.path.join(task_dir, "final", "verification_result.json"),
                      encoding="utf-8") as fh:
                d = json.load(fh)
            cdr = float(d.get("cdr", 0.0))
            runnable_invalid = bool(d.get("runnable_invalid", False))
            probe_findings = len(d.get("pipeline_probe_findings", []) or [])
            protocol_conformance = str(d.get("protocol_conformance") or "unknown")
        except (OSError, ValueError):
            pass
        try:
            with open(os.path.join("ledger", "hygiene_drift.jsonl"), encoding="utf-8") as fh:
                drifts = sum(1 for line in fh if line.strip() and str(task_id) in line)
        except OSError:
            pass

    # ── the pool ──────────────────────────────────────────────────────────
    prohibited = []
    pool = {"members": 0, "independent": 0, "verdict": "unread", "reason": ""}
    try:
        from adverge.agents.registry import load_registry, provider_for_harness
        from adverge.config.loader import load_global_config
        from adverge.matrix.cells import MatrixState

        config = load_global_config() or {}
        registry = load_registry(config)
        for spec in registry.specs():
            for hit in harness_trust.prohibited_record({
                    "id": spec.id, "harness": spec.harness, "command": spec.command,
                    "api_backend": spec.api_backend, "api_base": spec.api_base}):
                prohibited.append(dict(hit, harness=spec.harness))
        rows = []
        for cell in MatrixState.from_config(config).cells():
            if not cell.enabled or registry.get(cell.harness) is None:
                continue
            record = provider_for_harness(config, cell.harness, cell.llm or "") or {}
            rows.append({"harness": cell.harness,
                         "provider": str(record.get("provider") or ""),
                         "model": str(record.get("model") or ""),
                         "base_url": str(record.get("base_url") or "")})
        pool = harness_trust.assess_pool(rows)
    except Exception as exc:  # noqa: BLE001 - an unreadable pool is reported, not hidden
        pool = {"members": 0, "independent": 0, "verdict": "unreadable",
                "reason": "%s: %s" % (type(exc).__name__, exc)}

    # ── PART 416: the gate itself, measured now ────────────────────────────
    # Every other row above is computed by the trust plane. If the trust plane
    # is not the one that was sealed, those rows describe a system that has been
    # edited, so this row is read first by an operator and reported even when
    # the pool and the chain are clean.
    try:
        control = harness_trust.verify_control_plane()
    except Exception as exc:  # noqa: BLE001 - an unreadable manifest is a state
        control = {"ok": False, "verdict": "unreadable", "anchor": "none",
                   "checked": 0, "changed": [], "missing": [],
                   "reason": "%s: %s" % (type(exc).__name__, exc)}

    # ── the chain and the violations ──────────────────────────────────────
    if task_id:
        try:
            chain = harness_trust.ArtifactChain(Path(task_dir)).verify()
        except Exception as exc:  # noqa: BLE001
            chain = {"ok": False, "entries": 0, "reason": "unreadable: %s" % exc}
        violations = harness_trust.violation_summary(
            harness_trust.violations(task_dir))
    else:
        chain = {"ok": True, "entries": 0, "reason": "no_task", "head": ""}
        violations = {"total": 0, "by_code": {}, "by_harness": {}, "latest_at": 0.0}

    return _ok({"task_id": task_id,
                "cdr": cdr, "runnable_invalid": runnable_invalid, "drifts": drifts,
                "probe_findings": probe_findings,
                "protocol_conformance": protocol_conformance,
                "prohibited": prohibited,
                "prohibited_count": len(prohibited),
                "control": control,
                "pool": pool,
                "chain": chain,
                "violations": violations})


# --- PART 281 architecture endpoint (adapted to stdlib router; same semantics) ---
def h_architecture_status(_body):
    import os
    from pathlib import Path
    cycles, violations, layers = 0, [], 0
    root = Path(os.getcwd()) / "adverge"
    layers_path = root / "architecture" / "layers.yaml"
    try:
        from adverge.architecture.cycle_detector import detect_cycles
        report = detect_cycles(root)
        cycles = len(report.cycles)
    except Exception:
        pass
    try:
        from adverge.architecture.layer_test import check_layers, _load_layers
        layer_map = _load_layers(layers_path)
        _, violations = check_layers(root, layers_path)
        layers = len(set(layer_map.values())) if layer_map else 0
    except Exception:
        pass
    return _ok({"cycles": cycles, "violations": len(violations) if isinstance(violations, list) else 0,
                "layers": layers})


# --- v9.6 union-sync routes (PART 294; stdlib handlers over v9.6 leaf modules) ---
def h_calibration_report(_body):
    try:
        from adverge.calibration.reporter import compute_report
        return _ok(compute_report())
    except Exception as exc:
        return 500, {"status": 500, "error": "calibration_unavailable", "fields": [str(exc)]}


def h_lessons_stats(_body):
    import os
    from pathlib import Path
    ledger = Path("adverge/ledger/lessons.jsonl")
    size = 0
    if ledger.exists():
        try:
            size = sum(1 for line in ledger.open(encoding="utf-8") if line.strip())
        except OSError:
            pass
    _ = os.getcwd()
    return _ok({"ledger_size": size})


def h_grader_validate(body):
    if not isinstance(body, dict):
        return _bad_request(["body"])
    missing = [k for k in ("solution", "grader") if k not in body]
    if missing:
        return _bad_request(missing)
    solution, grader = str(body["solution"]), str(body["grader"])
    if len(solution) + len(grader) > 262144:
        return 413, {"status": 413, "error": "payload_too_large", "fields": ["solution", "grader"]}
    import tempfile
    from adverge.verification.grader_validator import validate_grader
    with tempfile.TemporaryDirectory(prefix="grader-api-") as tmp:
        verdict = validate_grader(solution, grader, __import__("pathlib").Path(tmp))
    return _ok(verdict)


def h_branches(body):
    action = body.get("action", "list") if isinstance(body, dict) else "list"
    if action == "list":
        session = body.get("session", "") if isinstance(body, dict) else ""
        from adverge.core.session_branch import list_session_branches
        return _ok({"branches": list_session_branches(session)})
    if action == "switch":
        missing = [k for k in ("branch_id", "view") if not (isinstance(body, dict) and body.get(k))]
        if missing:
            return _bad_request(missing)
        from pathlib import Path
        from adverge.core.session_branch import switch_to
        return _ok(switch_to(body["branch_id"], Path(body["view"])))
    return _bad_request(["action"])

def h_part311_status(_body):
    from adverge.integration.part311_runtime import module_status
    return _ok(module_status())


def h_part311_budget(_body):
    from adverge.budget.global_resource_ledger import load_from_config
    ledger = load_from_config({})
    return _ok({"budget": ledger.snapshot(), "over_budget": ledger.over_budget()})


def _depth_fact():
    """PART 354: the depth the next run will use, with the ceiling it implies."""
    try:
        from adverge.retrieval.pipeline_hook import fetch_ceiling
    except Exception:
        return None
    try:
        import json as _json
        cfg = _json.loads((Path(__file__).resolve().parents[2] / "adverge/config.json")
                          .read_text(encoding="utf-8"))
        return {"mode": str(((cfg.get("retrieval") or {}).get("depth") or {}).get("mode", "standard")),
                "fetch_ceiling": fetch_ceiling(cfg)}
    except Exception:
        return None


def _source_spend():
    """PART 355: requests and dollars per adapter, from the stored session."""
    try:
        from research_routes import _latest_session_path
    except ImportError:
        from gui.backend.research_routes import _latest_session_path
    path = _latest_session_path()
    if path is None or not path.exists():
        return {"status": "not_measured", "sources": {}}
    try:
        state = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {"status": "unreadable", "error": "%s: %s" % (type(exc).__name__, exc)}
    sources = ((state.get("budget") or {}).get("sources")) or {}
    if not sources:
        return {"status": "not_measured", "sources": {}}
    return {"status": "measured", "sources": sources}


def _authority_counts():
    """PART 352: how many retrieved records sit at each authority level (0..4).

    Read from the stored session, because that is where `authority` lives on a record
    (`adapters.authority_for` produced it at retrieval time). A session with no
    records reports `not_measured`, never five zeroes: five zeroes is a claim about a
    corpus nobody has looked at.
    """
    try:  # script invocation: gui/backend on sys.path
        from research_routes import _latest_session_path
    except ImportError:
        from gui.backend.research_routes import _latest_session_path
    path = _latest_session_path()
    if path is None or not path.exists():
        return {"status": "not_measured", "counts": {}, "n": 0}
    try:
        import json as _json
        state = _json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {"status": "unreadable", "error": "%s: %s" % (type(exc).__name__, exc)}
    # PART 487: a round stores record identities; resolve them against the
    # canonical record set before counting (legacy full rows pass through).
    canonical = {str(record.get("id")): record
                 for record in state.get("records") or []
                 if isinstance(record, dict) and record.get("id")}
    counts = {str(level): 0 for level in range(5)}
    for sub_question in state.get("sub_questions") or []:
        for round_record in sub_question.get("rounds") or []:
            for entry in round_record.get("records") or []:
                record = entry if isinstance(entry, dict) else canonical.get(str(entry))
                if not isinstance(record, dict):
                    continue
                level = record.get("authority")
                if isinstance(level, int) and 0 <= level <= 4:
                    counts[str(level)] += 1
    total = sum(counts.values())
    if not total:
        return {"status": "not_measured", "counts": counts, "n": 0}
    return {"status": "measured", "counts": counts, "n": total}


def h_research_facts(_body):
    """PART 349: the three facts the slice added, each in a state that cannot lie.

    The target line comes from the retrieval CLI's own reader, so the panel and
    `peerforge research status` cannot print different sentences. The eval and
    microarch blocks are read from the reports the two audit tools write; when a
    report is absent the fact is `not_measured` with the command that produces it,
    never a zero and never an empty table.
    """
    import json as _json
    from pathlib import Path as _Path

    root = _Path(__file__).resolve().parents[2]
    out = {"target": None, "eval": None, "microarch": None}

    try:  # the same reader the CLI block uses
        import sys as _sys
        if str(root) not in _sys.path:
            _sys.path.insert(0, str(root))
        from adverge.retrieval import cli as _cli
        out["target"] = _cli._status_from_files("").get("target")
    except Exception as exc:
        out["target"] = "target: unavailable (%s)" % type(exc).__name__

    reports = {
        "eval": (root / "assets/eval/research_eval_report.json",
                 "python3 assets/eval/research_eval_harness.py --out "
                 "assets/eval/research_eval_report.json"),
        "microarch": (root / "assets/eval/microarch_report.json",
                      "python3 assets/eval/microarch_report.py --out "
                      "assets/eval/microarch_report.json"),
    }
    for name, (path, how) in reports.items():
        if not path.exists():
            out[name] = {"status": "not_measured", "how": how}
            continue
        try:
            payload = _json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            out[name] = {"status": "unreadable", "error": "%s: %s" % (type(exc).__name__, exc)}
            continue
        out[name] = dict(payload, status="measured")
    out["authority"] = _authority_counts()
    out["depth"] = _depth_fact()
    out["sources"] = _source_spend()
    return _ok({"service": "research_facts", "facts": out})


#: When this process started. An identity answer that cannot say how old it is
#: is not an identity: a reader cannot tell a live console from one left running
#: since the last build.
STARTED_AT = time.time()
PID = os.getpid()

#: The tree this process serves, and the port it was told to bind. Both are part
#: of the identity answer: two consoles can run at once (a packaged service on
#: :8593 and a checkout elsewhere), and a page that cannot name its build cannot
#: be told from the one before it. `set_port` is called by `serve()`.
ROOT = Path(__file__).resolve().parents[2]
PORT = 8593


def set_port(port: int) -> int:
    """Record the port this process serves, for the identity answer."""
    global PORT
    try:
        PORT = int(port)
    except (TypeError, ValueError):
        pass
    return PORT

#: The build this process serves. `git rev-parse --short HEAD` when the tree is a
#: checkout; "unknown" when it is an installed copy with no repository. A page
#: that cannot name its build is a page that cannot be told apart from the one
#: before it — measured with two consoles running at once, one of them a
#: package from the previous day.
def build_stamp(root: Path | None = None) -> dict:
    base = Path(root) if root is not None else ROOT
    # The frontend path is computed here rather than read from the module
    # global: this block sits above `FRONTEND_DIR`'s definition so the handler
    # exists when the route table is built, and a name that is defined later in
    # the module is a NameError at call time, not an import error.
    frontend = base / "gui" / "frontend"
    version = "unknown"
    version_file = base / "adverge" / "retrieval" / "version.py"
    try:
        import re

        match = re.search(r'^VERSION\s*=\s*"([^"]+)"',
                          version_file.read_text(encoding="utf-8"), re.MULTILINE)
        if match:
            version = "v" + match.group(1)
    except Exception:
        try:
            from adverge.retrieval.version import VERSION

            version = "v" + str(VERSION)
        except Exception:
            pass
    stamp = {"root": str(base), "frontend": str(frontend),
             "version": version, "commit": "unknown", "dirty": None}
    # A packaged tree is not a git checkout. The build writes BUILD_INFO.json
    # beside the payload; read it first so an installed build can name its own
    # commit instead of reporting "unknown" forever.
    try:
        import json as _json
        info = _json.loads((base / "BUILD_INFO.json").read_text(encoding="utf-8"))
        if info.get("version"):
            stamp["version"] = "v" + str(info["version"]).lstrip("v")
        if info.get("commit"):
            stamp["commit"] = str(info["commit"])
        if info.get("dirty") is not None:
            stamp["dirty"] = bool(info["dirty"])
        return stamp
    except Exception:
        pass
    try:
        import subprocess
        out = subprocess.run(["git", "-C", str(base), "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, timeout=5)
        if out.returncode == 0 and out.stdout.strip():
            stamp["commit"] = out.stdout.strip()
        status = subprocess.run(["git", "-C", str(base), "status", "--porcelain"],
                                capture_output=True, text=True, timeout=5)
        if status.returncode == 0:
            stamp["dirty"] = bool(status.stdout.strip())
    except Exception:
        pass
    return stamp


def identity() -> dict:
    """What this server is, in the terms a confused reader needs. Pure-ish."""
    return {"service": "identity", "pid": PID, "port": PORT,
            "started_at": STARTED_AT,
            "uptime_s": round(time.time() - STARTED_AT, 1),
            "build": build_stamp(),
            "routes": len(ROUTES)}


def h_runtime_status(_body):
    """The live runtime surface for the most recent run (PART 490 §490.7).

    The same payload supervisor/job-search serve over ``/api/runtime``: the
    snapshot replayed from ``tasks/<id>/runtime/events.jsonl`` plus the quiet
    one-line status the console may draw.
    """
    from adverge.orchestration.runtime import (snapshot_from_events,
                                              status_line_from_events)

    root = Path("tasks")
    chosen = ""
    if root.is_dir():
        logs = sorted(root.glob("*/runtime/events.jsonl"),
                      key=lambda path: path.stat().st_mtime, reverse=True)
        if logs:
            chosen = logs[0].parent.parent.name
    events = (root / chosen / "runtime" / "events.jsonl") if chosen else None
    return _ok({"task": chosen,
                "runtime": snapshot_from_events(events),
                "status_line": status_line_from_events(events)})


def h_identity(_body):
    return _ok(identity())


def h_run_contract(_body):
    """The one read-only lifecycle vocabulary; status reads cite it."""
    from adverge import run_contract
    return _ok(run_contract.contract())




ROUTES = {
    "observability": {"method": "GET", "path": "/api/v3/observability/status", "handler": h_observability},
    "runtime": {"method": "GET", "path": "/api/v3/runtime/status", "handler": h_runtime_status},
    "run_contract": {"method": "GET", "path": "/api/v3/run-contract", "handler": h_run_contract},
    "research": {"method": "GET", "path": "/api/v3/research/status", "handler": h_research},
    "research_facts": {"method": "GET", "path": "/api/v3/research/facts", "handler": h_research_facts},
    "collab": {"method": "GET", "path": "/api/v3/collab/status", "handler": h_collab},
    "security/sbom": {"method": "GET", "path": "/api/v3/security/sbom/status", "handler": h_security_sbom},
    "security/integrity": {"method": "GET", "path": "/api/v3/security/integrity/status",
                           "handler": h_security_integrity},
    "distributed": {"method": "GET", "path": "/api/v3/distributed/status", "handler": h_distributed},
    "dx": {"method": "GET", "path": "/api/v3/dx/status", "handler": h_dx},
    "chaos": {"method": "GET", "path": "/api/v3/chaos/status", "handler": h_chaos},
    "docs": {"method": "GET", "path": "/api/v3/docs/status", "handler": h_docs},
    "tests": {"method": "GET", "path": "/api/v3/tests/status", "handler": h_tests},
    "deployment": {"method": "GET", "path": "/api/v3/deployment/status", "handler": h_deployment},
    "admission": {"method": "POST", "path": "/api/v3/admission/decide", "handler": h_admission},
    "admission/status": {"method": "GET", "path": "/api/v3/admission/status",
                         "handler": h_admission_status},
    "compaction/schedule": {"method": "POST", "path": "/api/v3/compaction/schedule",
                            "handler": h_compaction_schedule},
    "compaction/status": {"method": "GET", "path": "/api/v3/compaction/status",
                          "handler": h_compaction_status},
    "integrity/status": {"method": "GET", "path": "/api/v3/integrity/status",
                         "handler": h_integrity_status},
    "architecture/status": {"method": "GET", "path": "/api/v3/architecture/status",
                            "handler": h_architecture_status},
    "calibration/report": {"method": "GET", "path": "/api/v3/calibration/report",
                           "handler": h_calibration_report},
    "lessons/stats": {"method": "GET", "path": "/api/v3/lessons/stats",
                      "handler": h_lessons_stats},
    "grader/validate": {"method": "POST", "path": "/api/v3/grader/validate",
                        "handler": h_grader_validate},
    "branches": {"method": "POST", "path": "/api/v3/branches",
                 "handler": h_branches},
    "part311/status": {"method": "GET", "path": "/api/v3/part311/status",
                       "handler": h_part311_status},
    "part311/budget": {"method": "GET", "path": "/api/v3/part311/budget",
                       "handler": h_part311_budget},
}

# --- PART 316 §316.7.3: curated-source routes -------------------------------
# The handlers live in references_routes.py and follow this router's contract:
# (status, payload), JSON body in, JSON out. Both import forms are tried because
# this module is executed as a script by the launcher and imported as a package
# by the tests.
try:  # script invocation: gui/backend is on sys.path
    from references_routes import ROUTES_EXTENSION
except ImportError:  # package invocation
    from gui.backend.references_routes import ROUTES_EXTENSION

ROUTES.update(ROUTES_EXTENSION)

# --- PART 323 §323.8: settings read route -----------------------------------
try:  # script invocation
    from settings_routes import ROUTES_EXTENSION as SETTINGS_ROUTES
except ImportError:  # package invocation
    from gui.backend.settings_routes import ROUTES_EXTENSION as SETTINGS_ROUTES

ROUTES.update(SETTINGS_ROUTES)

# --- PART 324 §324.2: provider and routing status ---------------------------
try:  # script invocation
    from providers_routes import ROUTES_EXTENSION as PROVIDER_ROUTES
except ImportError:  # package invocation
    from gui.backend.providers_routes import ROUTES_EXTENSION as PROVIDER_ROUTES

ROUTES.update(PROVIDER_ROUTES)

# --- P2/P3: the OpenAI-compatible shim and the Connections read --------------
# A direct completion seam, not an AC run. The page and the completion route read
# the same provider records the runner uses; the routes inherit the router's
# origin check and loopback-bind policy rather than inventing a second one.
try:  # script invocation
    from connections_routes import ROUTES_EXTENSION as CONNECTION_ROUTES
except ImportError:  # package invocation
    from gui.backend.connections_routes import ROUTES_EXTENSION as CONNECTION_ROUTES

ROUTES.update(CONNECTION_ROUTES)

# --- AutoSim: Program discovery, through a loopback broker --------------------
# The broker (scripts/autosim_service.py) owns the runtime, the token and the
# viewer. This router only asks whether a broker is reachable and ready, and
# carries an explicit start. No route here starts a search on a read, and no
# payload carries the token.
try:  # script invocation
    from autosim_routes import ROUTES_EXTENSION as AUTOSIM_ROUTES
except ImportError:  # package invocation
    from gui.backend.autosim_routes import ROUTES_EXTENSION as AUTOSIM_ROUTES

ROUTES.update(AUTOSIM_ROUTES)

# --- PART 365 §365.2: ask and run (the research run started from the console) --
# The handlers live in ask_routes.py and follow this router's contract:
# (status, payload), JSON body in, JSON out.
try:  # script invocation
    from ask_routes import ROUTES_EXTENSION as ASK_ROUTES
except ImportError:  # package invocation
    from gui.backend.ask_routes import ROUTES_EXTENSION as ASK_ROUTES

ROUTES.update(ASK_ROUTES)

# --- PART 373: the research workbench (plan, steer, tree, evidence, export) --
# Thin readers over the artifacts the loop wrote. None of them starts a run:
# `research/ask` remains the one launch path.
try:  # script invocation
    from research_ux_routes import ROUTES_EXTENSION as RESEARCH_UX_ROUTES
except ImportError:  # package invocation
    from gui.backend.research_ux_routes import ROUTES_EXTENSION as RESEARCH_UX_ROUTES

ROUTES.update(RESEARCH_UX_ROUTES)

# --- PART 373: MCP, the same verbs with a smaller surface -------------------
# GAP-UI-10 adds the SSE transport beside the JSON POST: the same handler set,
# two wire formats. `SSE_PATH` is answered before the route table on GET (a
# long-lived stream is not a request/response pair) and by `do_POST` with an
# event-stream body instead of JSON.
try:  # script invocation
    from mcp_routes import ROUTES_EXTENSION as MCP_ROUTES
    from mcp_routes import SSE_PATH as MCP_SSE_PATH
    from mcp_routes import mcp_sse_stream as MCP_SSE_STREAM
except ImportError:  # package invocation
    from gui.backend.mcp_routes import ROUTES_EXTENSION as MCP_ROUTES
    from gui.backend.mcp_routes import SSE_PATH as MCP_SSE_PATH
    from gui.backend.mcp_routes import mcp_sse_stream as MCP_SSE_STREAM

ROUTES.update(MCP_ROUTES)

# --- PART 327 §327.2: the agents registry surface ---------------------------
# Read-only status plus one exclusive create from the template; the existing
# /api/v3/agents/matrix* routes are untouched and still own the binding.
try:  # script invocation
    from agents_routes import ROUTES_EXTENSION as AGENT_FILE_ROUTES
except ImportError:  # package invocation
    from gui.backend.agents_routes import ROUTES_EXTENSION as AGENT_FILE_ROUTES

ROUTES.update(AGENT_FILE_ROUTES)

# --- PART 317 §317.9: activation-matrix and membership routes ---------------
# Same contract and same import shape as the block above: handlers return
# (status, payload), take one JSON body, and never parse a path parameter.
try:  # script invocation: gui/backend is on sys.path
    from membership_routes import ROUTES_EXTENSION as MEMBERSHIP_ROUTES
except ImportError:  # package invocation
    from gui.backend.membership_routes import ROUTES_EXTENSION as MEMBERSHIP_ROUTES

ROUTES.update(MEMBERSHIP_ROUTES)

# --- PART 333 §333.2: the run record the Runs destination asks for ----------
# Read-only: the latest tasks/<id>/result.json, compacted. A task whose result
# cannot be parsed is listed under `unreadable`, not counted as "no runs".
try:  # script invocation: gui/backend is on sys.path
    from runs_routes import ROUTES_EXTENSION as RUN_ROUTES
except ImportError:  # package invocation
    from gui.backend.runs_routes import ROUTES_EXTENSION as RUN_ROUTES

ROUTES.update(RUN_ROUTES)

# --- PART 339 §339.22: the deep-research status and control routes -----------
# Same contract and same import shape as the blocks above: handlers return
# (status, payload), take one JSON body, and never parse a path parameter. The
# base table already owns GET /api/v3/research/status; this adds the POST body
# form and the two control routes, and the later `_BY_PATH` build means the
# real handler wins over any earlier entry for the same (method, path).
try:  # script invocation: gui/backend is on sys.path
    from research_routes import ROUTES_EXTENSION as RESEARCH_ROUTES
except ImportError:  # package invocation
    from gui.backend.research_routes import ROUTES_EXTENSION as RESEARCH_ROUTES

ROUTES.update(RESEARCH_ROUTES)

# --- PART 358 §358.2/§358.6: the header vitals and the trace timeline --------
# Two read-only routes. `vitals` reduces the readers the page already trusts to
# the six facts a destination's header shows; `trace/timeline` reads the newest
# `tasks/*/retrieval_trace.jsonl` and buckets it. Neither invents a zero: a
# payload without the field renders "not measured".
try:  # script invocation
    from vitals import ROUTES_EXTENSION as VITALS_ROUTES
except ImportError:  # package invocation
    from gui.backend.vitals import ROUTES_EXTENSION as VITALS_ROUTES

ROUTES.update(VITALS_ROUTES)

# --- OPEN_GAPS §21.1 / AG1, AG5: the AC agent plan -------------------------
# One read returns the roster and every mode's exact plan; one write saves a
# single mode's plan through the validated configuration writer. The handlers
# are identical in shape to the blocks above, so origin/auth/body limits are the
# router's existing ones rather than a second policy.
try:  # script invocation: gui/backend is on sys.path
    from agent_plan_routes import ROUTES_EXTENSION as AGENT_PLAN_ROUTES
except ImportError:  # package invocation
    from gui.backend.agent_plan_routes import ROUTES_EXTENSION as AGENT_PLAN_ROUTES

ROUTES.update(AGENT_PLAN_ROUTES)

# --- Literature: citation auditing and dataset curation -------------------
# Same router contract as the routes above; uploads arrive as base64 JSON and
# runs persist under the user state root, never an arbitrary page-supplied path.
try:  # script invocation: gui/backend is on sys.path
    from literature_routes import ROUTES_EXTENSION as LITERATURE_ROUTES
except ImportError:  # package invocation
    from gui.backend.literature_routes import ROUTES_EXTENSION as LITERATURE_ROUTES

ROUTES.update(LITERATURE_ROUTES)

# --- SpecDeck: optional system-wide analytical-data MCP service ------------
# Discovery only: the harness owns the stdio MCP process. This read returns
# installed/runtime paths, readiness and the generic MCP snippet; it never
# spawns the server, an analysis or a model call.
try:  # script invocation: gui/backend is on sys.path
    from specdeck_routes import ROUTES_EXTENSION as SPECDECK_ROUTES
except ImportError:  # package invocation
    from gui.backend.specdeck_routes import ROUTES_EXTENSION as SPECDECK_ROUTES

ROUTES.update(SPECDECK_ROUTES)

# PART 358 §358.21: what this process is. Two consoles can run at once (a
# packaged service on :8593 and a checkout on another port), and a page that
# cannot name its build cannot be told from the one before it.
ROUTES["identity"] = {"method": "GET", "path": "/api/v3/identity", "handler": h_identity}

_BY_PATH = {(entry["method"], entry["path"]): entry["handler"] for entry in ROUTES.values()}

# PART 337 §337.2: the twelve per-panel streams the console opens.
# `panels.js` has named these paths since v9.0 and the router never answered
# one, so every built panel opened on "stream interrupted". Each path has a real
# read handler behind it; the stream sends that answer as its first frame and
# then heartbeats, which is what makes a panel show its facts instead of an
# error. A status route that does not exist still yields the router's JSON 404.
PANEL_STREAMS = {
    "/api/v3/observability/stream": "/api/v3/observability/status",
    "/api/v3/research/stream": "/api/v3/research/status",
    "/api/v3/collab/stream": "/api/v3/collab/status",
    "/api/v3/security/sbom/stream": "/api/v3/security/sbom/status",
    "/api/v3/distributed/stream": "/api/v3/distributed/status",
    "/api/v3/dx/stream": "/api/v3/dx/status",
    "/api/v3/chaos/stream": "/api/v3/chaos/status",
    "/api/v3/docs/stream": "/api/v3/docs/status",
    "/api/v3/tests/stream": "/api/v3/tests/status",
    "/api/v3/deployment/stream": "/api/v3/deployment/status",
    "/api/v3/admission/stream": "/api/v3/admission/status",
    "/api/v3/compaction/schedule/stream": "/api/v3/compaction/status",
}


def panel_items(payload):
    """Turn one status payload into the list `panels.js` renders. Pure.

    The panels are a compact view of a service, not its schema: `items` is the
    contract, and a status answer that already carries one is passed through.
    Every other field is printed as ``name: value`` so a key that appears in a
    later Part shows up without a second renderer. Lists of scalars are joined;
    nested objects are named rather than stringified into ``[object Object]``.
    """
    body = payload
    if isinstance(payload, dict) and isinstance(payload.get("payload"), dict):
        body = payload["payload"]
    if not isinstance(body, dict):
        return []
    if isinstance(body.get("items"), list):
        return list(body["items"])
    items = []
    for key, value in body.items():
        if isinstance(value, list):
            if not value:
                items.append(key + ": none")
            elif all(isinstance(v, (str, int, float, bool)) for v in value):
                items.append(key + ": " + ", ".join(str(v) for v in value))
            else:
                items.append(key + ": " + str(len(value)) + " record(s)")
        elif isinstance(value, dict):
            # `numbers` is the payload's one structured field: the panel draws it
            # as tiles, and "numbers: 6 field(s)" would be a line about a shape
            # rather than a measurement.
            if key == "numbers":
                continue
            items.append(key + ": " + str(len(value)) + " field(s)")
        elif value is None:
            items.append(key + ": —")
        else:
            items.append(key + ": " + str(value))
    return items


def registered():
    """Return the route table as a sorted list of method/path mappings."""
    return [{"method": entry["method"], "path": entry["path"]} for entry in sorted(
        ROUTES.values(), key=lambda e: e["path"])]


# --- PART 336 §336.2: the console serves itself (SYS-72) --------------------
# SYS-72 said "static assets are served from /gui/frontend/" for seven Parts
# while do_GET answered 404 to every path the router did not own. The frontend
# already sits next to this file, so serving it needs no dependency, no second
# process and no build step: one branch before the router and two pure
# functions the tests can call without opening a socket.
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
# The packaged operator guide. It is a static tree beside the frontend, not a
# second application: `/docs/user-guide/` answers the guide and its PDF/Markdown
# editions from the same installed prefix.
GUIDE_DIR = Path(__file__).resolve().parents[2] / "docs" / "user-guide"
GUIDE_URL_PREFIX = "/docs/user-guide"

# Five suffixes are enough for what the console ships today (index.html, the
# js modules and the css), plus json/svg for assets added without touching this
# table. Anything else is bytes, which is the honest answer for a file the
# server has no opinion about.
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".woff2": "font/woff2",
    ".pdf": "application/pdf",
    ".md": "text/markdown; charset=utf-8",
}
DEFAULT_CONTENT_TYPE = "application/octet-stream"


def content_type_for(path):
    """Map a file suffix to a content type. Pure.

    Unknown suffixes are ``application/octet-stream``: a browser downloads a
    file it cannot type, which is better than a wrong type it will try to
    execute.
    """
    return CONTENT_TYPES.get(Path(str(path)).suffix.lower(), DEFAULT_CONTENT_TYPE)


def is_api_path(url_path):
    """True when a request belongs to the router rather than to the frontend."""
    clean = urlparse(str(url_path)).path
    return clean == "/api" or clean.startswith("/api/")


# PART 337 §337.1: deep links are pages, not assets. `/research` is a route the
# client owns; `/shell.js` is a file. The distinction is a whitelist rather than
# "anything without a suffix", because INV-5681 is right that a typo should not
# become a blank page — `/nope` is still a 404 while `/research/sources` is the
# shell that renders the sources workspace.
CLIENT_ROUTES = {"research", "runs", "library", "observatory", "settings"}


def is_client_route(url_path):
    """True for an extensionless path under one of the five destinations."""
    clean = urlparse(str(url_path)).path
    try:
        clean = unquote(clean)
    except (UnicodeDecodeError, ValueError):
        return False
    if "\x00" in clean or Path(clean).suffix:
        return False
    segments = [segment for segment in clean.strip("/").split("/") if segment]
    if not segments or any(segment in (".", "..") for segment in segments):
        return False
    return segments[0] in CLIENT_ROUTES


def is_browser_path(url_path):
    """True for a page-shaped request: extensionless and not under /api/.

    A browser navigation to a path this build has no destination for
    (`/does-not-exist`) must still receive the console's own shell, with the
    404 status, so the operator gets navigation instead of a raw JSON document
    in the browser's JSON viewer. A request that names a file (`/nope.js`) is
    an asset miss and stays the router's JSON 404: answering HTML there would
    hide a broken script reference behind a page that cannot run it.
    """
    clean = urlparse(str(url_path)).path
    try:
        clean = unquote(clean)
    except (UnicodeDecodeError, ValueError):
        return False
    if "\x00" in clean or is_api_path(clean):
        return False
    return not Path(clean).suffix


def static_target(url_path, root=None):
    """Resolve one request path to a file under ``root``, or ``None``.

    ``None`` means "not a static asset", and the caller answers 404 — never the
    index. A fallback would turn a typo in a script name into a blank page that
    looks like a backend bug, which is how a missing file hides for weeks.

    Traversal is decided on the string, before the filesystem is consulted: a
    ``..`` segment refuses the request outright (INV-5682). The resolved path is
    then checked against the root a second time, which is what catches a symlink
    inside the tree that points outside it.
    """
    root = Path(root) if root is not None else FRONTEND_DIR
    clean = urlparse(str(url_path)).path
    try:
        clean = unquote(clean)
    except (UnicodeDecodeError, ValueError):
        return None
    if "\x00" in clean:
        return None
    segments = []
    for segment in clean.strip("/").split("/"):
        if segment in ("", "."):
            continue
        if segment == "..":
            return None  # refused before the filesystem is read
        segments.append(segment)
    root_resolved = root.resolve()
    candidate = root_resolved.joinpath(*segments) if segments else root_resolved
    try:
        resolved = candidate.resolve()
    except OSError:
        return None
    if resolved != root_resolved and root_resolved not in resolved.parents:
        return None  # a symlink that leaves the tree is refused after resolving
    if resolved.is_dir():
        resolved = resolved / "index.html"  # a directory is served as its index
    if not resolved.is_file():
        return None
    return resolved


LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def origin_allowed(host_header, origin_header=None):
    """Same-origin/loopback policy for state-changing routes.

    Allows: missing headers (non-browser clients, incl. existing callers),
    loopback hosts, and origins whose host is loopback. Anything else is
    rejected so a random website cannot drive POST routes via the operator's
    browser. Pure function; safe to unit-test.
    """
    from urllib.parse import urlparse as _up
    host = (host_header or "").split(":")[0].strip().lower()
    if origin_header:
        try:
            ohost = (_up(origin_header).hostname or "").lower()
        except Exception:
            return False
        # Loopback only — the policy this function has always had, and the one
        # `tests/test_part296_feedback_hardening.py::test_origin_policy` pins:
        # even an origin equal to a non-loopback Host is refused, because the
        # console is a loopback instrument and widening the rule to keep LAN
        # hosting alive would be a product decision made inside a security check.
        # PART 358 applies the same rule to reads, which previously skipped it.
        return ohost in LOOPBACK_HOSTS
    if not host:
        return True
    return host in LOOPBACK_HOSTS


class BodyTooLarge(Exception):
    """A request body exceeded the limit for its route (PART 323 §323.2)."""

    def __init__(self, limit: int):
        super().__init__("request body exceeds %d bytes" % limit)
        self.limit = limit


# One request, one bounded allocation. The router used to read `Content-Length`
# bytes whatever the value was, so a single POST could ask this process for a
# gigabyte before any handler ran; a JSON parser cannot refuse what it has
# already been handed. The upload route gets its own ceiling because a 64 MiB
# curated file is 85 MiB once base64-encoded, and every other route is a form
# that no honest client fills past a few hundred kilobytes.
MAX_BODY_BYTES = 4 * 1024 * 1024
BODY_LIMITS = {
    "/api/v3/references/upload": 96 * 1024 * 1024,
    "/api/v3/research/assets/ingest": 96 * 1024 * 1024,
    "/api/v3/literature/citations/check": 48 * 1024 * 1024,
    "/api/v3/literature/datasets/curate": 48 * 1024 * 1024,
}

# How much of a refused body is read and discarded so the client can receive the
# 413 instead of a reset connection, and how long that drain may take.
DRAIN_BYTES = 8 * 1024 * 1024
DRAIN_TIMEOUT = 10.0


def body_limit_for(path: str) -> int:
    return BODY_LIMITS.get(urlparse(path).path, MAX_BODY_BYTES)


def allowed_methods(path: str) -> list:
    """The methods the router serves at one path, sorted. Pure."""
    clean = urlparse(path).path
    return sorted({method for (method, route) in _BY_PATH if route == clean})


def dispatch(method, path, body=None):
    """Route one request. Returns (status, payload) with a fixed schema.

    A path that exists under another verb answers **405 with `Allow`**, not 404
    (PART 358 QA). "There is no such route" and "this route does not take that
    verb" are different facts, and a client that cannot tell them apart retries a
    typo forever or gives up on a route that is there. A path that no verb serves
    is still a 404.
    """
    clean = urlparse(path).path
    handler = _BY_PATH.get((method.upper(), clean))
    if handler is None:
        others = allowed_methods(clean)
        if others:
            return 405, {"status": 405, "error": "method_not_allowed",
                         "path": clean, "allow": others,
                         "fields": ["this route answers " + ", ".join(others)]}
        return _not_found(clean)
    return handler(body)


class Handler(BaseHTTPRequestHandler):
    def _security_headers(self, content_type, allow_inline_style=False):
        """Headers every response carries (PART 358 QA).

        The page states its policy in a `<meta>` tag, which a browser honours for
        most directives but which cannot carry `frame-ancestors` and is read only
        after the document parses. Sending the same policy as a header puts the
        rule in force *before* the first byte is parsed, and `nosniff` stops a
        JSON body being interpreted as something a browser would execute. The
        policy here is deliberately identical to the meta tag's, so adding it
        changes no behaviour — it only removes the window in which there is no
        policy at all.
        """
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        if "text/html" in (content_type or ""):
            style_policy = ("style-src 'self' 'unsafe-inline'"
                            if allow_inline_style else "style-src 'self'")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; %s; "
                "img-src 'self' data: blob:; "
                "connect-src 'self'; frame-ancestors 'none'" % style_policy)

    def _request_id(self):
        """One short id per request, shared by the response and the server log.

        The client never sees the failure detail, so it must be able to quote a
        value that finds the full record in the service log. Generated lazily so
        a streamed response that never sends a JSON body costs no id.
        """
        rid = getattr(self, "_rid", None)
        if rid is None:
            rid = uuid.uuid4().hex[:12]
            self._rid = rid
        return rid

    def _send_error(self, status, code, message):
        """A failure answer a client may keep: code, message, request id.

        No path, no exception text and no nested detail cross this boundary; the
        caller of this method logs them server-side first.
        """
        self._send(status, {"status": status, "error": code,
                            "message": message, "request_id": self._request_id()})

    def _send(self, status, payload):
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        # An API answer is a measurement, not a document. A browser that caches
        # `/research/status` serves the previous run after a new one completes.
        self.send_header("Cache-Control", "no-store")
        self.send_header(REQUEST_ID_HEADER, self._request_id())
        self._security_headers("application/json")
        self.end_headers()
        if not getattr(self, "_head_only", False):
            self.wfile.write(raw)
        self._record_sample(status)

    def _send_final_output_html(self):
        """Serve one sandboxed final-output document with its own CSP.

        The console's header policy forbids inline scripts, and a ``srcdoc``
        frame inherits it. This route is deliberately separate: it is the only
        response that carries an inline-script policy, and the iframe's sandbox
        (no allow-same-origin, no top navigation) is what bounds it. The task id
        arrives as a query parameter because the frame is a GET.
        """
        from urllib.parse import parse_qs
        try:
            from research_ux_routes import final_output_html_response
        except ImportError:
            from gui.backend.research_ux_routes import final_output_html_response
        query = parse_qs(_urlparse(self.path).query or "")
        task_id = (query.get("task_id") or [""])[0]
        status, payload = final_output_html_response(task_id)
        if status != 200:
            self._send(status, payload)
            return
        raw = payload.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", FINAL_OUTPUT_CSP)
        self.send_header(REQUEST_ID_HEADER, self._request_id())
        self.end_headers()
        if not getattr(self, "_head_only", False):
            self.wfile.write(raw)
        self._record_sample(status)

    def _send_final_artifact(self):
        """Serve one built final artifact (video/GIF/figure) inline on GET.

        This is a read response, but it may build the artifact on demand; the
        client sends only task and artifact ids, never a path.
        """
        from urllib.parse import parse_qs
        try:
            from research_ux_routes import final_output_artifact_response
        except ImportError:
            from gui.backend.research_ux_routes import final_output_artifact_response
        query = parse_qs(_urlparse(self.path).query or "")
        task_id = (query.get("task_id") or [""])[0]
        artifact_id = (query.get("artifact") or [""])[0]
        status, body, mime, filename = final_output_artifact_response(
            task_id, artifact_id)
        if status != 200:
            self._send(status, body)
            return
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if str(mime or "").lower().startswith("text/html"):
            self.send_header("Content-Security-Policy", FINAL_OUTPUT_CSP)
        else:
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; img-src 'self' data: blob:; "
                             "media-src 'self' blob:; style-src 'unsafe-inline'")
        if filename:
            safe = str(filename).replace('"', "").replace("\n", "")
            self.send_header("Content-Disposition", 'inline; filename="%s"' % safe)
        self.send_header(REQUEST_ID_HEADER, self._request_id())
        self.end_headers()
        if not getattr(self, "_head_only", False):
            self.wfile.write(body)
        self._record_sample(status)

    def _record_sample(self, status):
        """PART 344: one sample per API response, measured from the request line.

        Static assets are not recorded: a page load fetches forty of them and a
        p99 that is 90 % stylesheet reads as a slow API. A streamed response
        returns before this point, so the numbers describe request/response
        traffic only. Recording never fails a request.
        """
        started = getattr(self, "_t0", None)
        try:
            path = _urlparse(self.path).path
        except (AttributeError, ValueError):
            return
        if started is None or not path.startswith("/api/"):
            return
        try:
            metrics.record(path, status, (time.perf_counter() - started) * 1000.0)
        except Exception:
            pass

    def _read_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return None
        limit = body_limit_for(self.path)
        if length > limit:
            # Answer with a 413 the client can actually read. Closing the socket
            # first makes the client see a broken pipe instead of the refusal,
            # which turns "your body exceeds 4 MiB" into "network error" in every
            # log that matters. So a bounded amount of the body is drained and
            # discarded first — bounded, because the point of the limit is not to
            # allocate what the client asked for.
            remaining = min(length, DRAIN_BYTES)
            try:
                self.connection.settimeout(DRAIN_TIMEOUT)
                while remaining > 0:
                    chunk = self.rfile.read(min(65536, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
            except OSError:
                pass
            self.close_connection = True
            raise BodyTooLarge(limit)
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {"__unparseable__": True}

    def do_GET(self):
        self._t0 = time.perf_counter()
        # A cross-origin `Origin` is refused for reads too (PART 358 §358.21).
        # Reads do not change state, but a page that can *make* them can probe
        # which ports exist and which answer, and the console's whole surface is
        # one origin's business. A same-origin `fetch` sends no Origin; a
        # navigation or a curl sends none either, so nothing legitimate changes.
        if not origin_allowed(self.headers.get("Host"), self.headers.get("Origin")):
            self._send(403, {"status": 403, "error": "origin_rejected", "fields": ["Origin"]})
            return
        # PART 334 §334.2: the event stream is a long-lived response, so it is
        # answered before the request/response table and the server is threaded
        # — one open console tab must not block every other request.
        path = _urlparse(self.path).path
        if path == FINAL_OUTPUT_HTML_PATH:
            self._send_final_output_html()
            return
        if path == FINAL_ARTIFACT_PATH:
            self._send_final_artifact()
            return
        if path == EVENTS_PATH:
            self._stream_events()
            return
        # GAP-UI-10: the MCP SSE transport's discovery stream. A long-lived
        # response, so it is answered before the request/response table like
        # the console's event stream; the first frame names the endpoint a
        # host POSTs to, then heartbeats keep the connection open.
        if path == MCP_SSE_PATH:
            self._stream_mcp_sse()
            return
        # PART 337 §337.2: a panel's stream is answered before the router, from
        # the status handler that already owns that service's facts.
        if path in PANEL_STREAMS:
            handler = _BY_PATH.get(("GET", PANEL_STREAMS[path]))
            if handler is None:
                self._send(*_not_found(path))
            else:
                self._stream_snapshot(handler)
            return
        # PART 336 §336.2: everything that is not an API route is a file the
        # console ships. The router keeps owning /api/*, so an unknown API path
        # is still its JSON 404 and never an HTML page.
        if not is_api_path(self.path):
            self._send_static(self.path)
            return
        status, payload = dispatch("GET", self.path)
        self._send(status, payload)

    def do_HEAD(self):
        """HEAD is GET without the body (PART 358 QA).

        A health probe, `curl -I` and every reverse proxy in front of a console
        ask for HEAD first. Answering 501 made the console look down to all three
        while it was serving fine, so HEAD runs the same answer path and drops
        the bytes. `_send` and `_send_static` write to `wfile`; a HEAD request
        replaces that stream with a sink so the same code path is exercised and
        nothing is written.
        """
        self._head_only = True
        try:
            self.do_GET()
        finally:
            self._head_only = False

    def _send_static(self, url_path):
        """Answer one GET from the frontend tree, or 404/500 with a reason."""
        target = static_target(url_path)
        if target is None and (url_path == GUIDE_URL_PREFIX
                               or url_path.startswith(GUIDE_URL_PREFIX + "/")):
            guide_path = url_path[len(GUIDE_URL_PREFIX):] or "/"
            target = static_target(guide_path, root=GUIDE_DIR)
        status = 200
        if target is None and is_client_route(url_path):
            # A deep link is the same console at a different route. Serving the
            # index is what lets a reload, a bookmark or the window's own URL
            # survive `/research`; it is not an asset fallback (INV-5681).
            target = FRONTEND_DIR / "index.html"
        elif target is None and is_browser_path(url_path):
            # PART 341 QA (R-04): an unknown browser path used to dump
            # `{"status": 404, "error": "not_found", ...}` into the browser's
            # JSON viewer, leaving the operator stranded with no navigation.
            # Answer the same app shell with the 404 status the route earned:
            # the URL stays, the client renders its own not-found view with the
            # header and rail, and a script/bookmark of a missing file is still
            # a machine-readable JSON 404 because it carries a suffix.
            target = FRONTEND_DIR / "index.html"
            status = 404
        if target is None:
            status, payload = _not_found(urlparse(url_path).path)
            self._send(status, payload)
            return
        try:
            raw = target.read_bytes()
        except OSError as exc:
            # A file that exists but cannot be read is not a missing file. The
            # operator needs the path and the reason — but a client that asked
            # for a page must not learn where this process keeps its files, so
            # the detail goes to the log and the response carries only a code,
            # a generic sentence and the id that joins the two.
            LOGGER.error("static asset unreadable: request_id=%s path=%s error=%s",
                         self._request_id(), target, exc)
            self._send_error(500, "internal_error",
                             "the requested resource could not be served")
            return
        content_type = content_type_for(target)
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        # An upgraded package must not be served from a stale cache: the HTML
        # and the js that names the next asset are one unit.
        self.send_header("Cache-Control", "no-cache")
        is_guide = (url_path == GUIDE_URL_PREFIX
                    or url_path.startswith(GUIDE_URL_PREFIX + "/"))
        # The console reader renders Mermaid, whose SVG carries an inline
        # <style>. style-src 'unsafe-inline' is the sibling products' policy and
        # applies only to presentation: script-src stays 'self'.
        is_console = url_path in ("/", "/index.html")
        self._security_headers(content_type, allow_inline_style=is_guide or is_console)
        self.end_headers()
        if not getattr(self, "_head_only", False):
            self.wfile.write(raw)

    def _stream_snapshot(self, handler):
        """One status answer as an SSE snapshot, then heartbeats.

        A panel's data is a read, not a subscription to a feed that does not
        exist yet. Sending the current answer once keeps the EventSource
        contract (`panels.js` already speaks it) without inventing an event
        type; the heartbeat keeps the connection from being closed by a proxy.
        The loop ends when the client does.
        """
        try:  # script invocation: gui/backend is on sys.path
            from events_stream import HEARTBEAT_SECONDS, heartbeat_comment
        except ImportError:  # package import
            from gui.backend.events_stream import HEARTBEAT_SECONDS, heartbeat_comment
        status, payload = handler(None)
        if status != 200:
            self._send(status, payload)
            return
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            self.wfile.write(b": connected\n\n")
            # PART 347 §347.4: a panel may carry one structured field beside its
            # sentences. The Observatory draws six tiles from `numbers`; without
            # the pass-through the stream flattened it to "6 field(s)" and the
            # tiles could never appear, however correct the read route was.
            body = payload
            if isinstance(payload, dict) and isinstance(payload.get("payload"), dict):
                body = payload["payload"]
            frame = {"items": panel_items(payload)}
            if isinstance(body, dict) and isinstance(body.get("numbers"), dict):
                frame["numbers"] = body["numbers"]
            self.wfile.write(("data: " + json.dumps(frame, ensure_ascii=False) + "\n\n").encode("utf-8"))
            self.wfile.flush()
            while True:
                time.sleep(HEARTBEAT_SECONDS)
                self.wfile.write(heartbeat_comment().encode("utf-8"))
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    def _stream_events(self):
        try:  # script invocation: gui/backend is on sys.path
            from events_stream import (HEARTBEAT_SECONDS, Subscriber as _Sub,
                                       heartbeat_comment, sse_frame)
        except ImportError:  # package import
            from gui.backend.events_stream import (HEARTBEAT_SECONDS,
                                                   Subscriber as _Sub,
                                                   heartbeat_comment, sse_frame)
        sub = _Sub()
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            self.wfile.write(b": connected\n\n")
            self.wfile.flush()
            while True:
                frame = sub.get(timeout=HEARTBEAT_SECONDS)
                if frame is None:
                    self.wfile.write(heartbeat_comment().encode("utf-8"))
                else:
                    self.wfile.write(sse_frame(frame[0], frame[1]).encode("utf-8"))
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            sub.close()

    def _send_sse(self, text):
        """A finite `text/event-stream` answer: the whole frame list, then close.

        The streamable-HTTP MCP exchange is one request and one answer, so its
        body has a length and the connection can close; a discovery stream
        (below) stays open and heartbeats instead.
        """
        raw = (text or "").encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header(REQUEST_ID_HEADER, self._request_id())
        self._security_headers("text/event-stream")
        self.end_headers()
        if not getattr(self, "_head_only", False):
            self.wfile.write(raw)
        self._record_sample(200)

    def _stream_mcp_sse(self):
        """`GET /mcp/sse` — the SSE transport's discovery frame, then heartbeats.

        The frame names the URL a host POSTs JSON-RPC messages to, which is the
        one thing the SSE handshake has to carry. The response is the same
        bounded read surface as `POST /mcp`: this loop adds an endpoint frame,
        never a tool.
        """
        if getattr(self, "_head_only", False):
            # HEAD must never open a long-lived loop: a health probe would hang
            # on a discovery stream it asked only for the headers of.
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self._security_headers("text/event-stream")
            self.end_headers()
            return
        try:  # script invocation: gui/backend is on sys.path
            from events_stream import HEARTBEAT_SECONDS, heartbeat_comment
        except ImportError:  # package import
            from gui.backend.events_stream import HEARTBEAT_SECONDS, heartbeat_comment
        endpoint = {"endpoint": MCP_SSE_PATH, "protocolVersion": "2024-11-05",
                    "transport": "sse",
                    "note": ("POST one JSON-RPC message to this URL; the answer "
                             "arrives as one 'message' event and the stream closes.")}
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "keep-alive")
            self.send_header(REQUEST_ID_HEADER, self._request_id())
            self._security_headers("text/event-stream")
            self.end_headers()
            self.wfile.write(("event: endpoint\ndata: "
                              + json.dumps(endpoint, ensure_ascii=False)
                              + "\n\n").encode("utf-8"))
            self.wfile.flush()
            while True:
                time.sleep(HEARTBEAT_SECONDS)
                self.wfile.write(heartbeat_comment().encode("utf-8"))
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    def do_POST(self):
        self._t0 = time.perf_counter()
        if not origin_allowed(self.headers.get("Host"), self.headers.get("Origin")):
            self._send(403, {"status": 403, "error": "origin_rejected", "fields": ["Origin"]})
            return
        try:
            body = self._read_body()
        except BodyTooLarge as exc:
            self._send(413, {"status": 413, "error": "body_too_large",
                             "fields": ["Content-Length"], "limit": exc.limit,
                             "reason": str(exc)})
            return
        if _urlparse(self.path).path == MCP_SSE_PATH:
            # GAP-UI-10: one JSON-RPC exchange, answered as an event-stream
            # frame. Same handler set as `POST /mcp`; only the envelope differs.
            self._send_sse(MCP_SSE_STREAM(body))
            return
        status, payload = dispatch("POST", self.path, body)
        self._send(status, payload)

    def log_message(self, fmt, *args):  # keep stdlib server output quiet
        pass


ALLOW_REMOTE_BIND_ENV = "ADVERGE_ALLOW_REMOTE_BIND"
_TRUTHY = {"1", "true", "yes", "on"}


def remote_bind_allowed(host, allow_remote_bind=False):
    """True when a bind host is loopback or the caller explicitly opted out.

    The console authenticates browser sessions with the local API key and has no
    per-user accounts, so a non-loopback bind publishes the whole product — API
    writes, research state, provider settings — to the network. Opting in must be
    deliberate: an argument or the environment variable, never a default.
    """
    clean = (host or "").strip().lower()
    if clean in LOOPBACK_HOSTS:
        return True
    if allow_remote_bind:
        return True
    return os.environ.get(ALLOW_REMOTE_BIND_ENV, "").strip().lower() in _TRUTHY


def bind_refusal(host):
    """The refusal a non-loopback bind gets: it must name the risk and the opt-in."""
    return (
        "peerforge serve: refusing to bind %s — this console has no network "
        "authentication in front of it and would expose the local API, research "
        "state and provider settings to anyone who can reach the port. That is "
        "the risk of a non-loopback bind. Pass --allow-remote-bind (or set "
        "%s=1) only behind a trusted reverse proxy or firewall; the default "
        "stays 127.0.0.1." % (host, ALLOW_REMOTE_BIND_ENV))


def serve(host="127.0.0.1", port=8593, allow_remote_bind=False):
    if not remote_bind_allowed(host, allow_remote_bind):
        print(bind_refusal(host), file=sys.stderr)
        raise SystemExit(2)
    set_port(port)
    try:
        try:
            from ask_routes import recover_interrupted
        except ImportError:
            from gui.backend.ask_routes import recover_interrupted
        recovered = recover_interrupted()
        if recovered.get("requeued"):
            print("peerforge: recovered %d interrupted research run(s)"
                  % len(recovered["requeued"]), flush=True)
    except Exception as exc:  # noqa: BLE001 - never block the console booting
        print("peerforge: interrupted-run recovery failed: %s" % exc,
              file=sys.stderr, flush=True)
    # Settings data clean boot purge
    try:
        import settings_routes as _settings_routes
        _settings_routes._data_clean_manager().purge_expired()
    except Exception:
        pass
    server = ThreadingHTTPServer((host, port), Handler)
    print("peerforge gui backend on http://" + host + ":" + str(port))
    server.serve_forever()


if __name__ == "__main__":
    serve()
