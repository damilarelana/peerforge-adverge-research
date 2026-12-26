"""Absolute path: /opt/peerforge

Per-PART symbol tables for PART 241-252 of the v9.0 surgical delta.

Each PART maps to a dict with six symbol classes: modules, endpoints,
commands, config_keys, events, and css_classes. All names are concrete
identifiers used by the owning subsystem; no invented namespaces.

Single process, no agent fan-out (0 spawned, envelope allows <= 4).
"""

from __future__ import annotations

import argparse
import json
import sys

MAX_CONCURRENT_AGENTS = 4  # envelope constant; this module spawns no agents.

SYMBOLS = {
    241: {
        "modules": [
            "tools/spec/linter.py",
            "tools/spec/consolidator.py",
            "tools/spec/invariants.py",
            "tools/spec/references.py",
            "tools/spec/symbols.py",
            "tools/spec/renderer.py",
        ],
        "endpoints": ["/api/spec/lint", "/api/spec/consolidate", "/api/doctor"],
        "commands": [
            "peerforge doctor --invariants",
            "peerforge lint-spec",
            "peerforge consolidate-spec",
            "peerforge render-diagram",
        ],
        "config_keys": ["spec.linter", "spec.consolidator", "spec.next_free", "spec.version"],
        "events": ["spec.lint.completed", "spec.consolidated", "spec.version.bumped"],
        "css_classes": [".pf-spec-status", ".pf-spec-errors", ".pf-governance-panel"],
    },
    242: {
        "modules": [
            "adverge/observability/metrics.py",
            "adverge/observability/alerts.py",
            "adverge/observability/tracing.py",
        ],
        "endpoints": ["/api/observability/scrape", "/api/observability/alerts", "/metrics"],
        "commands": ["peerforge metrics --serve", "peerforge metrics --check"],
        "config_keys": ["observability.retention", "observability.sampling", "observability.cardinality_cap"],
        "events": ["metrics.scraped", "alert.fired", "trace.sampled"],
        "css_classes": [".pf-observability-panel", ".pf-observability-chart", ".pf-observability-alert"],
    },
    243: {
        "modules": [
            "adverge/research/ablation.py",
            "adverge/research/artifacts.py",
            "adverge/blackboard.py",
        ],
        "endpoints": ["/api/research/ablate", "/api/research/artifacts"],
        "commands": ["peerforge ablate --config", "peerforge ablate --resume"],
        "config_keys": ["research.seed", "research.control_arm_rate", "research.chunk_filter"],
        "events": ["ablation.started", "ablation.completed", "artifact.stored"],
        "css_classes": [".pf-research-panel", ".pf-research-run", ".pf-research-artifact"],
    },
    244: {
        "modules": ["adverge/collab/session.py", "adverge/collab/history.py"],
        "endpoints": ["/api/collab/sessions", "/api/collab/history"],
        "commands": ["peerforge share --create", "peerforge share --revoke"],
        "config_keys": ["collab.session_ttl", "collab.rate_limit", "collab.redact_pii"],
        "events": ["session.created", "session.expired", "history.appended"],
        "css_classes": [".pf-collab-panel", ".pf-collab-presence", ".pf-collab-transcript"],
    },
    245: {
        "modules": [
            "adverge/security/policy.py",
            "adverge/security/supply_chain.py",
            "adverge/security/runtime_integrity.py",
        ],
        "endpoints": ["/api/policy/check", "/api/policy/decisions"],
        "commands": ["peerforge policy check", "peerforge policy audit"],
        "config_keys": ["security.policy", "security.sigstore_enabled", "security.enforce"],
        "events": ["policy.decided", "integrity.mismatch", "artifact.rejected"],
        "css_classes": [".pf-policy-panel", ".pf-policy-deny", ".pf-policy-allow"],
    },
    246: {
        "modules": [
            "adverge/distributed/shard_pool.py",
            "adverge/distributed/dispatch.py",
            "adverge/consensus.py",
            "adverge/distributed.py",
        ],
        "endpoints": ["/api/shards/dispatch", "/api/shards/health"],
        "commands": ["peerforge shard --dispatch", "peerforge shard --drain"],
        "config_keys": ["distributed.shard_pool", "distributed.deadline", "distributed.vram_cap"],
        "events": ["shard.admitted", "shard.drained", "dispatch.completed"],
        "css_classes": [".pf-shard-panel", ".pf-shard-health", ".pf-shard-queue"],
    },
    247: {
        "modules": [
            "adverge/dx/lsp_server.py",
            "adverge/dx/debug_adapter.py",
            "adverge/dx/spec_index.py",
        ],
        "endpoints": ["/api/dx/hover", "/api/dx/diagnostics", "/api/dx/completion"],
        "commands": ["peerforge lsp --start", "peerforge dap --listen"],
        "config_keys": ["dx.lsp", "dx.dap", "dx.index_ttl"],
        "events": ["lsp.index.refreshed", "dap.session.started", "dap.session.ended"],
        "css_classes": [".pf-dx-panel", ".pf-dx-hover", ".pf-dx-diagnostic"],
    },
    248: {
        "modules": ["adverge/chaos/fault_injector.py", "adverge/chaos/kill_switch.py"],
        "endpoints": ["/api/chaos/arm", "/api/chaos/halt", "/api/chaos/report"],
        "commands": ["peerforge chaos --arm", "peerforge chaos --halt"],
        "config_keys": ["chaos.blast_radius", "chaos.kill_switch", "chaos.seed"],
        "events": ["chaos.armed", "chaos.halted", "chaos.reported"],
        "css_classes": [".pf-chaos-panel", ".pf-chaos-armed", ".pf-chaos-report"],
    },
    249: {
        "modules": ["adverge/docs/tutorial_generator.py", "adverge/docs/link_check.py"],
        "endpoints": ["/api/docs/generate", "/api/docs/check"],
        "commands": ["peerforge docs --generate", "peerforge docs --check"],
        "config_keys": ["docs.publish", "docs.version_stamp", "docs.snippet_check"],
        "events": ["docs.generated", "docs.link_failed", "docs.published"],
        "css_classes": [".pf-docs-panel", ".pf-docs-card", ".pf-docs-snippet"],
    },
    250: {
        "modules": [
            "adverge/testing/test_routing_properties.py",
            "adverge/testing/fuzz/llm_input_fuzzer.py",
        ],
        "endpoints": ["/api/testing/quarantine", "/api/testing/coverage"],
        "commands": ["peerforge test --suite hardening", "peerforge test --fuzz"],
        "config_keys": ["testing.quarantine", "testing.coverage_floor", "testing.seed"],
        "events": ["test.quarantined", "fuzz.regression_added", "coverage.reported"],
        "css_classes": [".pf-testing-panel", ".pf-testing-quarantine", ".pf-testing-coverage"],
    },
    251: {
        "modules": [
            "adverge/packaging/install.py",
            "adverge/packaging/cordis_adapter.py",
            "adverge/packaging/hermes_adapter.py",
        ],
        "endpoints": ["/api/install/plan", "/api/install/status"],
        "commands": ["peerforge install --mode all", "peerforge install --resume"],
        "config_keys": ["install.mode", "install.resume", "max_concurrent_agents"],
        "events": ["install.step.completed", "install.resumed", "install.completed"],
        "css_classes": [".pf-install-panel", ".pf-admission-status", ".pf-cordis-tools"],
    },
    252: {
        "modules": [
            "adverge/sync/union_status.py",
            "adverge/sync/registry_hygiene.py",
            "scripts/continuity/v931_forensic_closure.py",
        ],
        "endpoints": ["/api/sync/status", "/api/sync/verify"],
        "commands": ["peerforge sync --verify", "peerforge sync --report"],
        "config_keys": ["sync.precedence", "sync.next_free", "sync.carriers"],
        "events": ["sync.verified", "registry.reconciled", "forensic.passed"],
        "css_classes": [".pf-sync-panel", ".pf-sync-status", ".pf-sync-legend"],
    },
}

SYMBOL_CLASSES = ("modules", "endpoints", "commands", "config_keys", "events", "css_classes")


def get_symbols(part):
    """Return the symbol table dict for PART, or raise KeyError."""
    try:
        number = int(part)
    except (TypeError, ValueError):
        raise KeyError("PART must be an integer 241..252, got %r" % (part,))
    if number not in SYMBOLS:
        raise KeyError("unknown PART %r (want 241..252)" % (part,))
    return SYMBOLS[number]


def all_parts():
    return sorted(SYMBOLS)


def find_owner(symbol):
    """Return the PART owning an exact symbol string, or raise KeyError."""
    if not isinstance(symbol, str) or not symbol.strip():
        raise KeyError("symbol must be a non-empty string")
    wanted = symbol.strip()
    for part in sorted(SYMBOLS):
        for cls in SYMBOL_CLASSES:
            if wanted in SYMBOLS[part][cls]:
                return part
    raise KeyError("unknown symbol %r: not present in PART 241..252 tables" % (symbol,))


def main(argv=None):
    parser = argparse.ArgumentParser(description="v9.0 per-PART symbol tables")
    parser.add_argument("--part", help="PART number 241..252 to display")
    parser.add_argument("--find", metavar="SYMBOL", help="find owning PART of a symbol")
    parser.add_argument("--json", action="store_true", help="emit as JSON")
    args = parser.parse_args(argv)
    try:
        if args.find is not None:
            try:
                print("PART %d" % find_owner(args.find))
                return 0
            except KeyError as exc:
                print("error: %s" % exc, file=sys.stderr)
                return 1
        if args.part is not None:
            try:
                table = get_symbols(args.part)
            except KeyError as exc:
                print("error: %s" % exc, file=sys.stderr)
                return 1
            if args.json:
                print(json.dumps({str(args.part): table}, indent=2, sort_keys=True))
            else:
                print("PART %s symbols:" % args.part)
                for cls in SYMBOL_CLASSES:
                    print("  [%s]" % cls)
                    for name in table[cls]:
                        print("    %s" % name)
            return 0
        if args.json:
            print(json.dumps({str(k): v for k, v in SYMBOLS.items()}, indent=2, sort_keys=True))
            return 0
        parser.print_help()
        return 1
    except BrokenPipeError:
        return 1


if __name__ == "__main__":
    sys.exit(main())
