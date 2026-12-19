# Modes Materialization — Scoping Document (R-12 follow-through)

*Status: scope only. No code in this change. Creating `adverge/modes/` flips
CHK-145 from absence-assertion to live direction checks — that transition is
gated below and must not happen incidentally.*

## 1. As-built reality (locked, tested)

* `adverge/modes/` does not exist. `entry._dispatch` resolves modes from
  `_MODES_REGISTRY`, which is empty, so every live dispatch returns
  `{"status": "error", "error": "invalid mode: ..."}` (locked by CHK-130).
* `tests/test_no_orchestrator_in_modes.py::test_chk145` asserts absence
  (vacuous pass recorded); CHK-146..150 enforce import direction with AST greps
  that become live the moment the directory exists.
* Canonical call path for modes (L4): `get_invoker().run(task_id,
  task_description, session_config)` via `adverge/pipeline/invoker.py`
  (Protocol + `set_invoker`/`get_invoker`/`has_invoker`).
* Entry-side dispatch contract: `adverge.modes.<name>.run(task_id,
  task_description, config, session_config, graph, cost_tracker)`.

## 2. Hard constraints (non-negotiable)

* FORBID-5 + CHK-145/146: modes must never import `adverge.orchestrator`,
  `adverge.pipeline.entry` (use the invoker), or above-L4 layers.
* layers.yaml: modes live at L4; add `adverge.modes` to the L4 package list in
  the same change that creates the directory (atomic with CHK-145 update).
* FREEZE-1: `entry.py` dispatch semantics unchanged; modes plug into the
  existing registry shape (`__import__(path, fromlist=["run"])`).
* v9.6 hooks attach through `v96_wiring` + config flags only; no mode may
  bypass the pre-dispatch gate or skip calibration observe.

## 3. Phase plan (separate project, in order)

* P0 — Contract tests first: flip CHK-145 to "directory exists AND direction
  greps clean", add registry test (all five mode paths importable with `run`
  callables), keep CHK-130 green throughout.
* P1 — `swarm_solo`: single-pass generator, no critique. Proves registry +
  receipt + event wiring end to end.
* P2 — `swarm_relay` (fixed roles) then `swarm_convergence` (GENERATE→CRITIQUE→REVISE→
  VERIFY→CONVERGENCE→TIEBREAKER per spec PART 2/3).
* P3 — `swarm_sidekick`, `swarm_verifier`; exploration/batch/rsi lanes last.
* P4 — v9.6 feature parity per mode: skill assembly (291), CodeAct routing
  (291), grader gate where VERIFY exists (292), lesson/coverage prompt
  injection where prompts exist (289).

## 4. Acceptance gates per phase

* Full suite green (no CHK-145 absence assertion left behind).
* `doctor --layers` / `--cycles` clean with `adverge.modes` declared.
* Each mode: happy-path run + invalid-input error dict + timeout behavior +
  calibration record appears in ledger.
* R-15 measurement protocol applies before any "mode X improves Y" claim.

## 5. Risks

* Scope creep into VERIFY lanes (no VERIFY-suite module exists yet — sequence
  after P2, not during). Concurrency (`≤4 agents`) untested without P2 load
  rig. Hardware-envelope claims stay unverified until P4 load runs.

## 6. Estimate

P0 behind us (contracts already exist). P1: S. P2: M–L (the real build).
P3–P4: M. Total before P4 load evidence: days, not hours — hence a project,
not a drive-by commit.
