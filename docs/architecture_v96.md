# v9.6 architecture deltas (PART 288–294)

A dated note, kept because the leaf packages it introduced are still the shape of
the tree. The current architecture is `docs/ARCHITECTURE.md`; the dependency
direction is `docs/architecture_layers.md`.

New leaf packages (all additive, FREEZE-1 safe): `adverge/epistemic` (grounding
filter, changesets), `adverge/architecture/invariants.yaml` + `invariant_gate.py`
(pre-dispatch), `adverge/learning`, `adverge/calibration`, `adverge/core`
(registry, harvester, micro-correct, offload, branches), `adverge/tools/code_act.py`,
`adverge/ledger/state_manager.py`, `adverge/verification/grader_validator.py`,
`adverge/observability/frontier_generator.py`, `adverge/v96_wiring.py` (entry
hooks), `peerforge/cli.py`, `gui/backend` +4 routes, `gui/frontend` status bar +
branch explorer.

Data flow: INGESTION + gate → dispatch → post-task observe; the background lane →
frontier tasks; exploration lanes → branches + offload + harvest. See the spec's
PART 294.5 diagram.

Two of these have moved on since, and this note says so rather than reading as
current:

* `peerforge/cli.py` grew the `research`, `refs` and `agent` command trees
  (PARTS 318, 339, 342), and now renders for a reader on a tty while emitting
  JSON when its output is piped.
* `gui/backend` is the router this build ships (`gui/backend/main.py`, 64 routes,
  813 lines), with the observability recorder beside it (PART 344).
