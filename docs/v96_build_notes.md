# v9.6 build notes (implementation record, complements spec PART 295–297)
- Layout: root-level paths per repo convention (`adverge/`, `tests/`, `gui/`, `peerforge/`, `docs/`).
  PART 175's `application/` topology was never adopted by this repo (HEAD has no `application/`);
  creating it would fork the tree, so the build follows the real layout. No spec bytes changed.
- Restored 273 tracked files deleted from the working tree (HEAD 331aeec) before building.
- Restorative fix: created missing `adverge/config/loader.py` per its fully-determined contract
  (test_config_loader CHK-137/138 + entry/orchestrator/doctor call sites). Baseline now 183/183.
- Deltas vs spec-embedded code (all documented, behavior-preserving or hardening):
  (a) `gui/frontend/calibration-badge.js`: fixed `| |` typo to `||` (spec §290.1 snippet);
  (b) `adverge/v96_wiring.py` + 6-line `adverge/pipeline/entry.py` hook block: the spec's
  orchestrator deltas attach at the real entry point (repo `orchestrator.py` is a shim file);
  prompt-injection/VERIFY/background hooks have no live host (modes/VERIFY lanes not materialized)
  and are exposed via CLI/service instead;
  (c) shipped `invariants.yaml` uses the workspace-safe subset (no_pattern/no_write/append_only/
  sqlite_pragma) because file-anchored checks fail closed on fresh task dirs;
  (d) `post_task_observe` records only when the result carries a `verification` payload (never fabricates).
- `peerforge/` is new (no collisions). `gui/backend` routes follow the stdlib ROUTES convention
  (PART 13's FastAPI text is aspirational; the real backend is `http.server`-based).
- pyyaml is required at runtime only by `invariant_gate` manifest loading (stdlib + pyyaml otherwise).
- Test amendment (1 file): `tests/spec/test_spec_integrity.py::test_t_spec_13_freeze1_present`
  asserted `adverge/core` must not exist; v9.6 PART 291/295 normatively create it as
  stdlib-only leaves, so the stale existence proxy was replaced with the actual freeze
  property (exact allowlisted filenames + no AC-engine imports). Rationale inline.
- Final: full suite 221 passed / 0 failed (183 baseline incl. loader restoration + 38 new v9.6).
- Incident 2026-10-14 (recovered, no data loss): a regex block-sync
  (```python ... ``` with re.S spanning a 155k-line file) matched from an early
  fence across ~150k lines, truncating the v9.6 spec to 1,840 lines. Detected
  immediately by the spec-conformance tests (missing append markers). Recovered
  deterministically: v9.5 source intact + fragment files intact + exact op log,
  rebuilt via line-based splicing only (no whole-file regex), then re-verified
  (v9.5 bytes identical, INV 135/135, purge/fences/markers green, suite 226/226).
  Rule adopted: whole-file regex over the spec is forbidden; line-based ops with
  exact-count asserts only. Untracked backup kept adjacent to the repo during
  spec surgery.
- Incident prevention (follow-up): `tools/spec/guard.py` + `tests/spec/test_spec_guard.py`
  (5 tests). All spec edits must use `read_spec`/`replace_once`/`splice_block`/
  `write_guarded` (line-based only; whole-file regex forbidden). `write_guarded`
  backs up first, then enforces G0 (v9.5 bytes hash-identical), G1 (line floor),
  G2 (9 append markers), G3 (fence parity), restoring the backup on violation.
  Incident replay verified refused (G0+G1+G2 fire, hash unchanged). Guard reports
  CLEAN on the rebuilt spec.
