<!-- Absolute path: /opt/peerforge -->

# Spec Tooling

Six modules under `tools/spec/` maintain the spec as a build artifact.
All run as a single process, spawn no agents (envelope: 0 of 4 allowed),
and never touch `adverge/core/`.

| Module | Purpose | Key CLI |
|--------|---------|---------|
| `linter.py` | 55 checks T-SPEC-01..55 (+S1..S3 strict) | `python tools/spec/linter.py <spec.md> --strict` |
| `consolidator.py` | Idempotent base+delta assembly | `python tools/spec/consolidator.py --root .` |
| `invariants.py` | Registry: 395 runtime + 65 spec-meta | `python tools/spec/invariants.py --check` |
| `references.py` | Cross-ref resolver, KeyError on unknown | `python tools/spec/references.py --resolve <ref>` |
| `symbols.py` | Per-PART symbol tables 241..252 | `python tools/spec/symbols.py --part 241` |
| `renderer.py` | 4-carrier diagrams per PART | `python tools/spec/renderer.py --part 241 --out assets/diagrams/` |

## Verification order

1. `python -m py_compile` every module (syntax gate).
2. `python tools/spec/consolidator.py --root .` (exit 0, idempotent).
3. `pytest tests/spec/test_spec_integrity.py -q`, then record the real
   pass count into `workspace/spec_test_results.json` (feeds forensic D4).
4. `python tools/spec/linter.py <spec> --strict` (exit 0).
5. `python scripts/continuity/v931_forensic_closure.py` (exit 0).
6. `pytest tests/spec/test_spec_integrity.py -q` again (all green).

The workflow definitions are parked under `ci/workflows/` (external CI is
intentionally disabled); run the verification order locally. `.pre-commit-hooks.yaml`
offers the linter and forensic hooks.
