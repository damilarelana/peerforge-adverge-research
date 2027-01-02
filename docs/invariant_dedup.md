# Invariant Dedup (`tools/spec/dedup.py`, `workspace/dedup_report.md`)

- `tools/spec/dedup.py` scans the full spec for `INV-<n>`, `INV-SPEC-<n>`,
  and `T-<X>-<n>` identifiers and reports numeric collisions between base
  ranges and v9.0 ranges, duplicate definitions with differing text, and
  orphan registry references.
- Ownership rule: base IDs keep base meaning; v9.0 IDs that reuse a base
  number in a new namespace (e.g. new `T-SEC-41..60` vs base `T-SEC-41`)
  are explicitly disambiguated in `workspace/dedup_report.md`, which lists
  every collision, the winning owner, and why.
- Range rows for the twelve PARTs are verified against individual coverage
  in `tools/spec/invariants.py` (`verify_contiguous()` PASS).
- CLI exits 0 with the report; exit 1 only on NEW ambiguity introduced by
  v9.0 bytes. Pre-existing base quirks are listed as observed and owned by
  base, not rewritten.
