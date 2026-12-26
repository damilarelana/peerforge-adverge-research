"""Absolute path: /opt/peerforge

Cross-reference resolver for the v9.0 surgical delta (PART 241-252).

Every module path, API prefix, CLI command, config block, and panel name
introduced or governed by PART 241-252 maps to exactly one owning PART.
resolve(ref) returns the owning PART number or raises KeyError with an
explicit message for unknown references. Longest-prefix wins so nested
paths resolve to their most specific owner.

Single process, no agent fan-out (0 spawned, envelope allows <= 4).
"""

from __future__ import annotations

import argparse
import sys

MAX_CONCURRENT_AGENTS = 4  # envelope constant; this module spawns no agents.

MODULE_OWNERS = {
    "tools/spec/linter.py": 241,
    "tools/spec/consolidator.py": 241,
    "tools/spec/invariants.py": 241,
    "tools/spec/references.py": 241,
    "tools/spec/symbols.py": 241,
    "tools/spec/renderer.py": 241,
    "tools/spec/": 241,
    "tests/spec/test_spec_integrity.py": 241,
    "tests/spec/": 241,
    "ci/workflows/spec-check.yml": 241,
    ".pre-commit-hooks.yaml": 241,
    "docs/SPEC_VERSIONING.md": 241,
    "docs/SPEC_CONSOLIDATION.md": 241,
    "docs/BANNED_AGENTS.md": 241,
    "docs/SPEC_TOOLING.md": 241,
    "workspace/collision_log.md": 241,
    "workspace/v9_0_delta.md": 241,
    "adverge/observability/metrics.py": 242,
    "adverge/observability/alerts.py": 242,
    "adverge/observability/tracing.py": 242,
    "adverge/observability/": 242,
    "adverge/research/ablation.py": 243,
    "adverge/research/artifacts.py": 243,
    "adverge/research/": 243,
    "adverge/collab/session.py": 244,
    "adverge/collab/history.py": 244,
    "adverge/collab/": 244,
    "adverge/security/policy.py": 245,
    "adverge/security/supply_chain.py": 245,
    "adverge/security/runtime_integrity.py": 245,
    "adverge/security/": 245,
    "security/integrity_alert.jsonl": 245,
    "adverge/distributed/shard_pool.py": 246,
    "adverge/distributed/dispatch.py": 246,
    "adverge/distributed/": 246,
    "adverge/dx/lsp_server.py": 247,
    "adverge/dx/debug_adapter.py": 247,
    "adverge/dx/spec_index.py": 247,
    "adverge/dx/": 247,
    "adverge/chaos/fault_injector.py": 248,
    "adverge/chaos/kill_switch.py": 248,
    "adverge/chaos/": 248,
    "adverge/docs/tutorial_generator.py": 249,
    "adverge/docs/link_check.py": 249,
    "adverge/docs/": 249,
    "docs/security-supply-chain.md": 249,
    "adverge/testing/test_routing_properties.py": 250,
    "adverge/testing/fuzz/llm_input_fuzzer.py": 250,
    "adverge/testing/": 250,
    "adverge/packaging/install.py": 251,
    "adverge/packaging/cordis_adapter.py": 251,
    "adverge/packaging/hermes_adapter.py": 251,
    "adverge/packaging/": 251,
    "packaging/systemd/peerforge.service": 251,
    "packaging/launchd/peerforge.plist": 251,
    "packaging/tauri.conf.json": 251,
    "tauri.conf.json": 251,
    "gui/frontend/cordis-panel.js": 251,
    "gui/frontend/hermes-panel.js": 251,
    "adverge/blackboard.py": 243,
    "adverge/consensus.py": 246,
    "adverge/metrics.py": 242,
    "adverge/distributed.py": 246,
    "adverge/sync/union_status.py": 252,
    "adverge/sync/registry_hygiene.py": 252,
    "adverge/sync/": 252,
    "scripts/continuity/v931_forensic_closure.py": 252,
}

API_PREFIX_OWNERS = {
    "/api/spec/": 241,
    "/api/observability/": 242,
    "/api/metrics": 242,
    "/metrics": 242,
    "/api/research/": 243,
    "/api/collab/": 244,
    "/api/policy/": 245,
    "/api/shards/": 246,
    "/api/dx/": 247,
    "/api/chaos/": 248,
    "/api/docs/": 249,
    "/api/testing/": 250,
    "/api/install/": 251,
    "/api/sync/": 252,
    "/api/doctor": 241,
}

CLI_OWNERS = {
    "peerforge doctor": 241,
    "peerforge lint-spec": 241,
    "peerforge consolidate-spec": 241,
    "peerforge render-diagram": 241,
    "peerforge metrics": 242,
    "peerforge ablate": 243,
    "peerforge share": 244,
    "peerforge policy check": 245,
    "peerforge shard": 246,
    "peerforge lsp": 247,
    "peerforge dap": 247,
    "peerforge chaos": 248,
    "peerforge docs": 249,
    "peerforge test": 250,
    "peerforge install": 251,
    "peerforge sync": 252,
}

CONFIG_OWNERS = {
    "spec.linter": 241,
    "spec.consolidator": 241,
    "spec.next_free": 241,
    "spec.version": 241,
    "observability.retention": 242,
    "observability.sampling": 242,
    "research.seed": 243,
    "research.control_arm_rate": 243,
    "research.chunk_filter": 243,
    "collab.session_ttl": 244,
    "security.policy": 245,
    "security.sigstore_enabled": 245,
    "distributed.shard_pool": 246,
    "distributed.deadline": 246,
    "dx.lsp": 247,
    "dx.dap": 247,
    "chaos.blast_radius": 248,
    "chaos.kill_switch": 248,
    "docs.publish": 249,
    "testing.quarantine": 250,
    "install.mode": 251,
    "install.resume": 251,
    "max_concurrent_agents": 251,
    "sync.precedence": 252,
}

PANEL_OWNERS = {
    "spec-governance-panel": 241,
    "observability-panel": 242,
    "pf-observability-": 242,
    "research-panel": 243,
    "collab-panel": 244,
    "policy-panel": 245,
    "shard-panel": 246,
    "dx-panel": 247,
    "chaos-panel": 248,
    "docs-panel": 249,
    "testing-panel": 250,
    "cordis-panel": 251,
    "hermes-panel": 251,
    "pf-admission-": 251,
    "install-panel": 251,
    "sync-panel": 252,
    "pf-sync-": 252,
}

TABLES = (
    ("module", MODULE_OWNERS),
    ("api", API_PREFIX_OWNERS),
    ("cli", CLI_OWNERS),
    ("config", CONFIG_OWNERS),
    ("panel", PANEL_OWNERS),
)


def _normalize(ref):
    if not isinstance(ref, str):
        raise KeyError("reference must be a string, got %r" % type(ref).__name__)
    cleaned = ref.strip().strip("`\"'").strip()
    if not cleaned:
        raise KeyError("empty reference cannot be resolved")
    return cleaned


def resolve(ref):
    """Return the owning PART number for ref, or raise KeyError."""
    cleaned = _normalize(ref)
    lowered = cleaned.lower()
    best_part = None
    best_len = -1
    best_kind = ""
    for kind, table in TABLES:
        for key, part in table.items():
            k = key.lower()
            if lowered == k or lowered.startswith(k):
                if len(k) > best_len:
                    best_len = len(k)
                    best_part = part
                    best_kind = kind
            elif kind in ("cli", "config") and lowered.startswith(k + " "):
                if len(k) > best_len:
                    best_len = len(k)
                    best_part = part
                    best_kind = kind
    if best_part is None:
        namespaces = ", ".join(kind for kind, _ in TABLES)
        raise KeyError(
            "unknown reference %r: no module/api/cli/config/panel owner found "
            "(namespaces: %s)" % (ref, namespaces)
        )
    return best_part


def owner_kind(ref):
    """Return (kind, part) for ref, or raise KeyError."""
    cleaned = _normalize(ref)
    lowered = cleaned.lower()
    best = None
    best_len = -1
    for kind, table in TABLES:
        for key, part in table.items():
            k = key.lower()
            if lowered == k or lowered.startswith(k):
                if len(k) > best_len:
                    best_len = len(k)
                    best = (kind, part)
    if best is None:
        raise KeyError("unknown reference %r" % (ref,))
    return best


def known_references():
    out = []
    for kind, table in TABLES:
        for key in sorted(table):
            out.append((kind, key, table[key]))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description="v9.0 cross-reference resolver")
    parser.add_argument("--resolve", metavar="REF", help="resolve one reference to its PART")
    parser.add_argument("--list", action="store_true", help="list every known reference")
    args = parser.parse_args(argv)
    try:
        if args.list:
            for kind, key, part in known_references():
                print("%-8s %-45s PART %d" % (kind, key, part))
            return 0
        if args.resolve is not None:
            try:
                part = resolve(args.resolve)
            except KeyError as exc:
                print("error: %s" % exc, file=sys.stderr)
                return 1
            print("PART %d" % part)
            return 0
        parser.print_help()
        return 1
    except BrokenPipeError:
        return 1


if __name__ == "__main__":
    sys.exit(main())
