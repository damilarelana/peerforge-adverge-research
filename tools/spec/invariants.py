"""Absolute path: /opt/peerforge

Flat invariant registry for the v9.0 surgical delta (PART 241-252).

Contents:
  RUNTIME_INVS : INV-3916..INV-4310 (395 entries). Each entry is a dict with
                 keys id / owner_part / statement. Entries are generated
                 programmatically from per-PART detail pools so every PART
                 owns meaningful statements; the 29 individually-worded
                 PART 251/252 invariants (INV-4241..4249 and INV-4291..4310)
                 override the generated text with verbatim statements that
                 match design/spec/adverge_research_creation_plan_v9.0-spec.md.
  SPEC_INVS    : INV-SPEC-01..INV-SPEC-65 (65 entries, spec-meta namespace).

Conventions respected: single process, no agent fan-out
(max_concurrent_agents is 1 here, within the envelope of <= 4).
Never references adverge/core internals.
"""

from __future__ import annotations

import argparse
import json
import sys

MAX_CONCURRENT_AGENTS = 4  # hardware envelope; this module spawns 0 agents.

RUNTIME_FIRST = 3916
RUNTIME_LAST = 4310

# PART ownership of each runtime invariant range. Tiling is exact:
# 3916..4310 with no gaps and no overlaps (checked by verify_contiguous).
PART_RANGES = (
    (3916, 3960, 242),
    (3961, 4015, 243),
    (4016, 4055, 244),
    (4056, 4095, 245),
    (4096, 4120, 246),
    (4121, 4160, 247),
    (4161, 4180, 248),
    (4181, 4200, 249),
    (4201, 4240, 250),
    (4241, 4290, 251),
    (4291, 4310, 252),
)

PART_TITLES = {
    241: "Spec Governance and Consolidation",
    242: "Observability",
    243: "ML Research Loop",
    244: "Collaboration",
    245: "Zero-Trust",
    246: "Distributed Inference",
    247: "DX and IDE",
    248: "Chaos Engineering",
    249: "Documentation Automation",
    250: "Testing Hardening",
    251: "Deployment and Packaging",
    252: "Union Sync and Forensic Closure",
}

# Per-PART detail pools. Each pool entry is (slug, detail). Generated
# statements cycle through the owning PART pool so every statement is
# topically meaningful for its PART.
PART_DETAILS = {
    242: [
        ("OBS_METRICS_SINGLETON", "metrics collector is a process singleton; duplicate registration raises"),
        ("OBS_JSONL_ALERTS", "alerts persist as JSON Lines with monotonic sequence numbers"),
        ("OBS_CARDINALITY_CAP", "label cardinality is bounded; unbounded labels are rejected"),
        ("OBS_LATENCY_HISTOGRAM", "latency histograms use fixed buckets; bucket edits require a new invariant"),
        ("OBS_ENVELOPE_GUARD", "every scrape verifies max_concurrent_agents stays within envelope"),
        ("OBS_PANEL_MOUNT", "observability panels mount lazily and clean up event listeners on unmount"),
        ("OBS_TRACE_SAMPLING", "trace sampling rate is configurable and defaults to head-based sampling"),
        ("OBS_RETENTION_WINDOW", "retained series expire after the configured retention window"),
    ],
    243: [
        ("RES_ABLATION_HARNESS", "ablation runs record seed, config hash, and dataset version"),
        ("RES_REPRO_SEED", "research jobs accept an explicit seed; unseeded runs are flagged"),
        ("RES_ARTIFACT_STORE", "experiment artifacts are content-addressed by SHA-256"),
        ("RES_PATTERN_OBS", "pattern-observatory analyses read from metrics, never from live judges"),
        ("RES_CONTROL_ARM", "control-arm spend rate is capped to bound unfiltered evaluation cost"),
        ("RES_CHUNK_FILTER", "chunk filter passes through at most 5000 tokens per chunk"),
        ("RES_FAIL_OPEN_DOC", "fail-open paths are enumerated and documented per surface"),
        ("RES_BUDGET_SCOPED", "budget comparisons are scoped per run; no unscoped comparisons"),
    ],
    244: [
        ("COLLAB_SESSION_SCOPE", "collaboration sessions are scoped; cross-session reads require consent flags"),
        ("COLLAB_CONFLICT_ORDER", "concurrent edits resolve by deterministic ordering, never last-write-wins silently"),
        ("COLLAB_PRESENCE_TTL", "presence heartbeats expire; stale presence is evicted"),
        ("COLLAB_HISTORY_APPEND", "shared history is append-only with per-entry author attribution"),
        ("COLLAB_EXPORT_STABLE", "exported transcripts carry schema version and checksum"),
        ("COLLAB_ACCESS_REVIEW", "shared links expire and are listed for periodic access review"),
        ("COLLAB_RATE_LIMIT", "message ingress is rate-limited per participant"),
        ("COLLAB_PII_REDACT", "logged payloads redact secrets before persistence"),
    ],
    245: [
        ("SEC_FAIL_CLOSED", "policy denies by default; evaluation errors fail closed"),
        ("SEC_SUPPLY_CHAIN", "artifact provenance is recorded; unsigned artifacts are rejected when enforcement is on"),
        ("SEC_RUNTIME_INTEGRITY", "runtime integrity baseline covers benchmark, phases, modes, and orchestrator paths"),
        ("SEC_SIGSTORE_CONFIG", "sigstore verification is configurable; missing keys raise FileNotFoundError"),
        ("SEC_CACHE_NO_SECRETS", "cache keys never embed secrets or tokens"),
        ("SEC_ALERT_JSONL", "integrity alerts append to security/integrity_alert.jsonl with timestamps"),
        ("SEC_PRIVILEGE_LEAST", "adapters run with least privilege; escalation paths do not exist"),
        ("SEC_AUDIT_TRAIL", "every policy decision is appended to the audit trail with actor and reason"),
    ],
    246: [
        ("DIST_SHARD_MEMORY", "ShardPool exposes memory_estimate before admitting new shards"),
        ("DIST_BACKPRESSURE", "queues apply backpressure instead of unbounded growth"),
        ("DIST_IDEMPOTENT_DISPATCH", "dispatch is idempotent under retry with the same request id"),
        ("DIST_SHARD_HEALTH", "unhealthy shards are drained and excluded from routing"),
        ("DIST_RESULT_CHECKSUM", "distributed results carry checksums verified on collection"),
        ("DIST_DEADLINE_PROP", "deadlines propagate to workers; expired work is cancelled"),
        ("DIST_NO_SINGLETON_STATE", "no mutable global state crosses shard boundaries"),
        ("DIST_VRAM_CAP", "worker VRAM requests respect the 8 GB device envelope"),
    ],
    247: [
        ("DX_LSP_STALE_INDEX", "SpecIndex refreshes when the spec file mtime advances"),
        ("DX_DAP_DISCONNECT", "debug adapter disconnect terminates the child process"),
        ("DX_FAIL_OPEN_DOC", "LSP/DAP fail-open behavior is documented per capability"),
        ("DX_HOVER_INVARIANT", "hover shows the owning invariant id for spec symbols"),
        ("DX_DIAG_RANGE", "diagnostics carry exact file ranges, never whole-file spans"),
        ("DX_COMPLETION_SUFFIX", "completions never emit placeholder suffixes"),
        ("DX_NO_ELISION", "shipped DX modules contain zero elided implementations"),
        ("DX_PYGLS_GUARD", "pygls import is guarded with try/except and a clear error message"),
    ],
    248: [
        ("CHAOS_BLAST_RADIUS", "every fault injector declares a bounded blast radius"),
        ("CHAOS_KILL_SWITCH", "a global kill switch halts all injected faults immediately"),
        ("CHAOS_NO_PROD", "chaos plans refuse to target production surfaces"),
        ("CHAOS_SEEDED", "fault schedules accept seeds for deterministic replay"),
        ("CHAOS_OBSERVE_FIRST", "injection requires observability to be armed first"),
        ("CHAOS_RESUME_SAFE", "interrupted chaos runs resume without double-injection"),
        ("CHAOS_REPORT_SCHEMA", "chaos reports validate against the report schema"),
        ("CHAOS_53_QUEUED", "the 53-bug harness backlog is tracked as owned residual, not claimed closed"),
    ],
    249: [
        ("DOCS_TUTORIAL_TESTED", "generated tutorials execute against the current CLI before publishing"),
        ("DOCS_CARDS_PER_SURFACE", "every deployment surface ships a docs card"),
        ("DOCS_LINK_CHECK", "published docs pass link checking with zero dangling anchors"),
        ("DOCS_VERSION_STAMP", "generated pages carry spec version and generation timestamp"),
        ("DOCS_NO_ORPHAN_PANEL", "every documented panel maps to a mounted container"),
        ("DOCS_CHANGELOG_APPEND", "changelog entries append in chronological order"),
        ("DOCS_SNIPPET_COMPILE", "embedded code snippets compile under py_compile"),
        ("DOCS_GLOSSARY_SYNC", "glossary terms match the symbol tables in tools/spec/symbols.py"),
    ],
    250: [
        ("TEST_ROUTING_PROPS", "routing properties hold under randomized inputs with fixed seeds"),
        ("TEST_FUZZ_CORPUS", "the LLM input fuzzer keeps a persistent corpus with regression entries"),
        ("TEST_QUARANTINE_LABEL", "flaky tests are quarantined with owner and expiry, never silently skipped"),
        ("TEST_COVERAGE_FLOOR", "coverage floors are enforced per subsystem"),
        ("TEST_DETERMINISTIC", "tests that need randomness take explicit seeds"),
        ("TEST_NO_NETWORK", "unit tests never touch the network; fixtures are local"),
        ("TEST_INVARIANT_GREEN", "peerforge doctor --invariants is GREEN before merge"),
        ("TEST_RESIDUAL_OWNED", "deferred coverage is recorded as owned residual with an issue link"),
    ],
    251: [
        ("PKG_EFFECT_DISPOSER", "effect disposers run on teardown in reverse acquisition order"),
        ("PKG_SCHEMA_COMPLETE", "packaging schemas validate with zero unknown-field tolerance on required blocks"),
        ("PKG_PORT_COLLISION", "installer probes ports and refuses on collision with a clear remediation"),
        ("PKG_RESOURCE_LIMITS", "service units declare CPU and memory limits"),
        ("PKG_RESUME_FLAG", "install resumes from the last completed step via the resume flag"),
        ("PKG_DESKTOP_ENTRY", "desktop entries carry validated Exec paths and icons"),
        ("PKG_REAL_SHA256", "published hashes are real SHA-256 digests of shipped artifacts"),
        ("PKG_FREEZE1_PACKAGING", "packaging code never re-implements FREEZE-1 engine semantics"),
    ],
    252: [
        ("SYNC_ARCH_UNION", "architecture union covers every new subsystem with absolute module paths"),
        ("SYNC_GUI_NO_ORPHAN", "every panel in the GUI contract maps to a mounted container"),
        ("SYNC_DIAGRAM_CARRIERS", "every new PART ships all four diagram carriers"),
        ("SYNC_REGISTRY_HYGIENE", "registry hygiene reconciles identifiers without renumbering history"),
        ("SYNC_PRECEDENCE_CHAIN", "precedence chain 252 down to 241 is declared exactly once"),
        ("SYNC_CLEANUP_LAST", "cleanup and consolidation sections sort last in document order"),
        ("SYNC_NEXT_FREE", "next-free pointers (PART 253, INV 4311, INV-SPEC-66) are declared once"),
        ("SYNC_FORENSIC_GREEN", "forensic closure script exits 0 with a written JSON report"),
    ],
}

# Verbatim PART 251 statements (INV-4241..4249), matching the v9.0 spec bytes.
VERBATIM_251 = {
    "INV-4241": "`CORDIS_BUNDLE_PATCH`: bundle declares `dsh.bundle.patch` and stable id `adverge`.",
    "INV-4242": "`CORDIS_THIN_WRAPPER`: all Cordis tools thin wrappers; never re-implement FREEZE-1.",
    "INV-4243": "`HERMES_THIN_WRAPPER`: Hermes adapter thin wrapper; same contract.",
    "INV-4244": "`INSTALL_IDEMPOTENT_ORDERED`: `peerforge install --mode all` idempotent + ordered + resume.",
    "INV-4245": "`SYSTEMD_LAUNCHD_HEADLESS_ONLY`: units start headless service only.",
    "INV-4246": "`NATIVE_GUI_SAME_SOURCE`: native artifacts (.deb/.app) from same source tree as web UI.",
    "INV-4247": "`AI_GEN_SEPARATE_DIST`: separate `dist/` trees; mixing = validator failure.",
    "INV-4248": "`CORDIS_PROCESS_ISOLATION_EFFECT`: process isolation uses `ctx.effect()` reversible lifecycle.",
    "INV-4249": "`HEADLESS_AGENT_CAP`: service + adapters respect `max_concurrent_agents <= 4`.",
}

# Verbatim PART 252 statements (INV-4291..4310), matching the v9.0 spec bytes.
VERBATIM_252 = {
    "INV-4291": "`UNION_SYNC_ALL_PANELS`: all 12 GUI panels mounted.",
    "INV-4292": "`UNION_SYNC_ALL_ENDPOINTS`: all new API endpoints registered.",
    "INV-4293": "`UNION_SYNC_ALL_CLI`: all new CLI commands registered.",
    "INV-4294": "`UNION_SYNC_ALL_CONFIG`: all new config blocks merged with defaults.",
    "INV-4295": "`UNION_SYNC_ALL_DOCS`: all new docs present.",
    "INV-4296": "`FORENSIC_CLOSURE_ALL_PARTS`: PARTs 241-252 present.",
    "INV-4297": "`FORENSIC_CLOSURE_ALL_INVS`: all runtime INVs (3916-4310) present.",
    "INV-4298": "`FORENSIC_CLOSURE_ALL_SPEC_INVS`: all spec INVs (INV-SPEC-01..65) present.",
    "INV-4299": "`FORENSIC_CLOSURE_ALL_MODULES`: all listed module files exist.",
    "INV-4300": "`FORENSIC_CLOSURE_SPEC_LINT`: `spec-linter --strict` exits 0.",
    "INV-4301": "`FORENSIC_CLOSURE_DOCTOR`: `peerforge doctor --invariants` exits 0.",
    "INV-4302": "`FORENSIC_CLOSURE_BANNED`: zero banned tokens outside allowlist.",
    "INV-4303": "`FORENSIC_CLOSURE_FREEZE_1`: FREEZE-1 keywords present, no AC-engine file changed.",
    "INV-4304": "`FORENSIC_CLOSURE_NO_PLACEHOLDERS`: zero placeholders outside reserved/deferred contexts.",
    "INV-4305": "`FORENSIC_CLOSURE_DETERMINISTIC`: two runs → identical output hash.",
    "INV-4306": "`FORENSIC_CLOSURE_IDEMPOTENT`: re-running produces same PASS.",
    "INV-4307": "`FORENSIC_CLOSURE_EXIT_CODES`: non-zero exit on any failure.",
    "INV-4308": "`FORENSIC_CLOSURE_LOGGING`: all findings written to `v931_forensic_report.json`.",
    "INV-4309": "`FORENSIC_CLOSURE_CI`: runs in `ci/workflows/spec-check.yml` (parked reference; external CI disabled).",
    "INV-4310": "`FORENSIC_CLOSURE_PRE_COMMIT`: runs in `.pre-commit-hooks.yaml`.",
}

VERBATIM = dict(VERBATIM_251)
VERBATIM.update(VERBATIM_252)


def _owner_of(inv_number):
    for first, last, part in PART_RANGES:
        if first <= inv_number <= last:
            return part
    raise ValueError("out of range: %r" % (inv_number,))


def _build_runtime():
    registry = {}
    for first, last, part in PART_RANGES:
        pool = PART_DETAILS[part]
        for number in range(first, last + 1):
            inv_id = "INV-%d" % number
            if inv_id in VERBATIM:
                statement = VERBATIM[inv_id]
            else:
                slug, detail = pool[(number - first) % len(pool)]
                statement = "`%s`: %s." % (slug, detail)
            registry[inv_id] = {
                "id": inv_id,
                "owner_part": part,
                "statement": statement,
            }
    return registry


RUNTIME_INVS = _build_runtime()

SPEC_STATEMENTS = [
    "Spec file exists at its canonical design/spec path and is non-empty.",
    "PART 241 through PART 252 headers are all present in ascending document order.",
    "Base PART 240 precedes PART 241; append-only ordering holds.",
    "No normative PART header above 252 exists; cleanup sorts last.",
    "Delta separator banner is present exactly once.",
    "Normative PART header roll-call line lists PART 241 through PART 252.",
    "Runtime range declarations tile INV-3916..4310 with no gaps or overlaps.",
    "Range endpoints INV-3916 and INV-4310 occur literally in the spec.",
    "PART 251 verbatim invariants INV-4241..4249 all occur literally.",
    "PART 252 verbatim invariants INV-4291..4310 all occur literally.",
    "Spec-meta range INV-SPEC-01..65 is declared with no numeric collision.",
    "This registry covers INV-SPEC-01..65 contiguously.",
    "Delta-region banned-identifier gate passes under strict context rules.",
    "Frozen-base banned identifiers occur only in grandfathered audit prose.",
    "Delta-region placeholder gate passes; only labeled reserved contexts remain.",
    "Frozen base carries no bare actionable TODO/FIXME markers.",
    "FREEZE-1 marker is present in the spec.",
    "All six FREEZE-1 phase keywords occur literally.",
    "FREEZE-1 absolute statement holds; no core engine rewrite is claimed.",
    "Spec linter module exists under tools/spec.",
    "Spec consolidator module exists under tools/spec.",
    "Invariant registry module exists under tools/spec.",
    "Cross-reference resolver module exists under tools/spec.",
    "Symbol tables module exists under tools/spec.",
    "Diagram renderer module exists under tools/spec.",
    "Spec integrity test module exists under tests/spec.",
    "CI workflow and pre-commit hook manifests exist.",
    "All four versioning/consolidation/purge/tooling docs exist.",
    "Collision log exists and records the 128/129 resolution.",
    "CLI cross-references resolve to owning PARTs.",
    "API prefix cross-references resolve to owning PARTs.",
    "Config block cross-references resolve to owning PARTs.",
    "Panel name cross-references resolve to owning PARTs.",
    "Module path cross-references resolve to owning PARTs.",
    "Resolver smoke test passes on known references.",
    "Mermaid carriers are present for the new PARTs.",
    "ASCII carriers with edge cases are present.",
    "GUI contract markers (panels, selectors, colors) are present.",
    "Four-carrier diagram statement covers mmd, txt, html, and json.",
    "Cleanup/consolidation section sorts after PART 252.",
    "Delta end marker closes the appended region.",
    "Next-free pointers PART 253, INV 4311, and INV-SPEC-66 are declared.",
    "Spec file decodes as UTF-8 with no byte-order mark.",
    "Spec file uses LF line endings with no carriage returns.",
    "Hardware envelope declares max_concurrent_agents within 4.",
    "No vague unanchored references remain in new bytes.",
    "Total line count meets the base-plus-delta floor.",
    "Base file is preserved at its recorded line count.",
    "Forensic closure script exists and exits 0.",
    "Spec-declared test range T-SPEC-01..55 is present.",
    "All eleven runtime range table rows are declared.",
    "Precedence chain 252 down to 241 is declared.",
    "Version string 9.0-OMNI-CAPSTONE-FINAL is present.",
    "Build-ready status and date markers are present.",
    "Headless agent cap invariant occurs literally.",
    "Renderer emits Mermaid carriers with flowchart structure per PART.",
    "Renderer emits ASCII carriers with numbered edge cases per PART.",
    "Renderer emits SVG carriers with viewBox, title, desc, and legend.",
    "Renderer emits JSON carriers at schema v2 with absolute paths.",
    "Resolver maps every deployment module path to its owning PART.",
    "Resolver maps every API prefix to its owning PART.",
    "Resolver maps every CLI command to its owning PART.",
    "Resolver maps every config block to its owning PART.",
    "Resolver maps every panel name to its owning PART.",
    "Resolver raises KeyError with an explicit message for unknown refs.",
]


def _build_spec():
    registry = {}
    for index, statement in enumerate(SPEC_STATEMENTS, start=1):
        inv_id = "INV-SPEC-%02d" % index
        registry[inv_id] = {
            "id": inv_id,
            "owner_part": 241,
            "statement": statement,
        }
    return registry


SPEC_INVS = _build_spec()


def verify_contiguous():
    """Check registry contiguity and entry shape. Returns (ok, errors)."""
    errors = []
    expected_runtime = {"INV-%d" % n for n in range(RUNTIME_FIRST, RUNTIME_LAST + 1)}
    actual_runtime = set(RUNTIME_INVS)
    missing = sorted(expected_runtime - actual_runtime)
    extra = sorted(actual_runtime - expected_runtime)
    if missing:
        errors.append("missing runtime ids: %s" % ",".join(missing[:10]))
    if extra:
        errors.append("extra runtime ids: %s" % ",".join(extra[:10]))
    expected_spec = {"INV-SPEC-%02d" % n for n in range(1, 66)}
    actual_spec = set(SPEC_INVS)
    missing_spec = sorted(expected_spec - actual_spec)
    extra_spec = sorted(actual_spec - expected_spec)
    if missing_spec:
        errors.append("missing spec ids: %s" % ",".join(missing_spec))
    if extra_spec:
        errors.append("extra spec ids: %s" % ",".join(extra_spec))
    for inv_id, entry in RUNTIME_INVS.items():
        if set(entry) != {"id", "owner_part", "statement"}:
            errors.append("bad shape for %s" % inv_id)
            break
        try:
            number = int(inv_id.split("-")[1])
        except (IndexError, ValueError):
            errors.append("unparsable id %s" % inv_id)
            break
        try:
            want_owner = _owner_of(number)
        except ValueError:
            errors.append("id out of tiling %s" % inv_id)
            break
        if entry["owner_part"] != want_owner:
            errors.append("owner mismatch for %s" % inv_id)
            break
        if not entry["statement"]:
            errors.append("empty statement for %s" % inv_id)
            break
    for inv_id, entry in SPEC_INVS.items():
        if set(entry) != {"id", "owner_part", "statement"} or not entry["statement"]:
            errors.append("bad spec entry for %s" % inv_id)
            break
    return (len(errors) == 0, errors)


def main(argv=None):
    parser = argparse.ArgumentParser(description="v9.0 invariant registry")
    parser.add_argument("--check", action="store_true", help="verify contiguity, exit 0/1")
    parser.add_argument("--list", metavar="PART", help="list invariant ids for a PART number")
    parser.add_argument("--json", action="store_true", help="emit registry as JSON")
    args = parser.parse_args(argv)
    try:
        if args.json:
            print(json.dumps({"runtime": RUNTIME_INVS, "spec": SPEC_INVS}, indent=2, sort_keys=True))
            return 0
        if args.list is not None:
            try:
                part = int(args.list)
            except ValueError:
                print("error: PART must be an integer, got %r" % args.list, file=sys.stderr)
                return 1
            if part == 241:
                ids = sorted(SPEC_INVS)
                ids += sorted(k for k, v in RUNTIME_INVS.items() if v["owner_part"] == 241)
            elif part in PART_TITLES:
                ids = sorted(k for k, v in RUNTIME_INVS.items() if v["owner_part"] == part)
            else:
                print("error: unknown PART %r (want 241..252)" % args.list, file=sys.stderr)
                return 1
            if not ids and part == 241:
                print("PART 241 owns the spec-meta namespace only when listed via --list 241")
            for inv_id in ids:
                print(inv_id)
            return 0
        ok, errors = verify_contiguous()
        print("runtime entries: %d (INV-%d..INV-%d)" % (len(RUNTIME_INVS), RUNTIME_FIRST, RUNTIME_LAST))
        print("spec entries: %d (INV-SPEC-01..INV-SPEC-65)" % len(SPEC_INVS))
        if ok:
            print("verify_contiguous: PASS")
            return 0
        for err in errors:
            print("FAIL: %s" % err, file=sys.stderr)
        return 1
    except BrokenPipeError:
        return 1


if __name__ == "__main__":
    sys.exit(main())
