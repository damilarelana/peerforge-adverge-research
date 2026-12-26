<!-- Absolute path: /opt/peerforge -->

# Spec Versioning

The master spec grows by additive surgical deltas only. Base bytes are
never edited, reordered, or renumbered.

## Rules

1. Each release prepends a banner stating the base file, base line count,
   and the appended PART range.
2. New PARTs take the next free number (after v9.0: PART 253).
3. New runtime invariants take the next free id (after v9.0: INV-4311).
4. New spec-meta invariants take the next free id (after v9.0: INV-SPEC-66).
5. Precedence is declared once per release: newest PART wins on touched
   surfaces only.
6. Cleanup and consolidation sections sort last in document order.
7. Collisions resolve by first-claimed retention plus next-free shift;
   every collision is recorded in `workspace/collision_log.md`.

## Cutting v9.1

1. Write the delta as `workspace/v9_1_delta.md` (self-contained).
2. Extend `tools/spec/consolidator.py` candidate list and expected counts.
3. Extend `tools/spec/invariants.py` ranges and `tools/spec/symbols.py`.
4. Run the linter in strict mode and the full integrity suite before commit.
