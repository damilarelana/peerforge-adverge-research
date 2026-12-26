<!-- Absolute path: /opt/peerforge -->

# Spec Consolidation

`tools/spec/consolidator.py` assembles the master spec from a frozen base
plus a self-contained delta.

## Inputs

- Base: `design/spec/adverge_research_creation_plan_v8.29-spec.md`,
  falling back to `workspace/adverge_research_creation_plan_v8.29-purged.md`.
  Expected line count: 125733. Any deviation fails the run.
- Delta: `workspace/v9_0_delta.md` (must be non-empty UTF-8).
- Target: `design/spec/adverge_research_creation_plan_v9.0-spec.md`.

## Idempotency

If the target already contains the separator banner
(`--- APPENDED v9.0 DELTA ---`) with the end marker and PART 241..252
content, the run changes zero target bytes and only refreshes
`workspace/collision_log.md`. Re-running is always safe.

## Collision record

- Latency SLO: RETAINED at PART 128 (recommended; no shift).
- Maintainability index: SHIFTED to PART 129 (normative; next free after 128).
- PART 233/234/235 confirmed present in base; integrated, not renumbered.
- Next free after v9.0: PART 253, INV 4311, INV-SPEC-66.

## Usage

```sh
python tools/spec/consolidator.py --root .
python tools/spec/consolidator.py --check --root .
```
