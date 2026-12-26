# MASTER HANDOFF — AC mode / competency ladder (2026-11-24)

## 1. What this is

Five sibling apps must make the **AC mode chosen at the original input** a real
quality/speed contract for every **model-call-dependent** stage:

- `swarm_solo` — one call;
- `swarm_relay` — generator → tester → fixer;
- `swarm_sidekick` — main → sidekick;
- `swarm_convergence` — multiple drafts → cross-critique → revise → chair;
- `swarm_verifier` — multiple candidates → independent judge;
- `swarm_sequential` — ordered harness chain.

A stage mode is an AC mode id applied to that stage, not a separate cheap/deep
vocabulary. The user deliberately pays more latency/tokens for more quality.
No model-call stage may be permanently pinned to Solo, a fixed role or a fixed
route. Deterministic gates (citations, numbers, schema, tests, receipts) remain
final; a higher mode cannot buy past them. No UI control may exist unless it
changes the ledger.

**User promise:** mode selector changes the run; utility toggle changes
auxiliary calls/cost; cost is visible; gates remain; no cosmetic controls.

**Why:** earlier modes were cosmetic in research/study; coding critique/revise
were deterministic; supervisor RLM tools, job deep matcher/keeper/ATS, study
maintenance were outside the mode. The work is to remove those fixed junior
paths, not to add more labels.

## 2. Workspace and checkpoints

```text
root: /opt/peerforge
research: peerforge-adverge-research (9.10.35)
coding:   peerforge-adverge-coding (9.10.35)
job:      job-search (0.2.29)
supervisor: supervisor-prep (0.1.25)
study:    exam-prep/study-prep (1.5.33)
```

All five have tag `checkpoint-pre-stage-mode` and a merge checkpoint on `main`.
Do not reset/force-push. All trees are clean at handoff.

Installed packages / SHA-256:

```text
research    9.10.35  117c852cfcc8d3f6d30581bd9a521b5dacfa60eb92018ff46d276f6b034f763c
coding      9.10.35  18a84affa0ad3af3f3ed5fa28c32913aabc551601785784e582b33afe3315322
job         0.2.29   99cbca47b5c07304f74d88c241b830d0ff41f18d6b9d626ae1270b94f1c6228a
supervisor  0.1.25   9da8df8d8d257cb7ed88ecd24086561c5c00289aae271450679a610a434dadf1
study       1.5.33   4c05799afbd676484ea14e9ffb518a58e7b17db773440a04b5915aae5666491e
```

Tests: research 2266/3 skipped; coding 1435/1 skipped; job 2871/8 skipped;
supervisor 6191/38 xfailed; study 800 Python + 98 client + 97 server.

## 3. Completed

### Phase 0 — operator surface
- Console/type-scale/route/404/raw-API closures in five repos; annotated user
  guides in `docs/user-guide/index.html`; shared `pf-tokens.css`.
- Installed task-root fix: research child runs from state root, so simple prompts
  no longer die as `unknown_task`.

### Research
- PART 399 synthesis panel: Solo 1, Relay 3, Sidekick 2, Convergence drafts+chair,
  Verifier candidates; grounded selection, provenance, budget reserve.
- PART 400 utility scope; PART 401 conservative judge panel, stage registry,
  stage matrix for Synthesis + Entailment judge, budget/ledger, three-question
  fixed-set probe. Package installed.

### Coding
- PART 393 stage registry (`adverge/stage_modes.py`), model critique/revise
  layers (`phases/model_critique.py`, `model_revise.py`), composer matrix for
  critique/revise, call-shape preview; deterministic AST/test/canary gate.
- Package installed; 1435 tests.

### Job
- `src/stage_modes.py` registry; batch utility scope; AC critique stage; keeper
  stage; ATS/cover stage modes; deep-match ensemble; runbar matrix for live Deep
  match and Keeper; `--stage-mode` argv/config route; RLM tool calls classified
  backend-only. Package installed 0.2.29.

### Supervisor
- `scripts/stage_modes.py`; RLM review/fact-check/adversarial/content-audit
  stage modes; launcher matrix RANK/GLOBAL + RLM rows; env plumbing; package
  installed 0.1.25.

### Study
- Phase-agent binding; ingestion utility scope; `legacy_no_agent`; 1.5.33 stage
  matrix Generate/Critique/Revise/Maintenance; per-global-mode branching; batch/
  sequential delegation reason; maintenance route. Package installed.

### Audit/kernel/eval artifacts
- `mode-audit/MODE-INTEGRATION-AUDIT.md` — stage audit, gaps, engine invariant.
- `mode-audit/index.html`, `flows/`, `svg/`, `png/` — flowcharts.
- `mode-audit/adverge_audit/` — scanner/ledger/graph/gap/report kernel.
- `mode-audit/stage_eval.py` — recorded-artifact evaluation.
- `mode-audit/reports/2026-11-24-final/` — latest kernel report.
- Current kernel: exit **0**, unclassified **0**, hardcoded **0**, P0 **0**;
  P1=9, P3=19, all five ledgers partial. This is not a clean kernel and is not
  claimed complete.

## 4. In progress / still open

1. **Kernel P1/P3 (highest open).** Ledgers in coding/job/research/study/
   supervisor are partial: missing stage/mode/route/provider/model/tokens/usage/
   latency/cost. Per-mode call-count tables are missing on several stages.
   Close by enriching the five ledger writers and registries, then rerun:
   `PYTHONPATH=mode-audit python3 -m adverge_audit --workspace . --out <dir>`
   until P1=0/P3=0. Do not fake fields.
2. **Shared implementation.** Local registries share an M/D/X shape but are not
   one shared `adverge_audit` plan. Decide either a shared wheel/kernel or a
   byte-identical contract; currently duplicated.
3. **Stage-level quality evidence.** 22 recorded runs; research paired deltas
   -1, 0, +7; latency 4–12×; entailment unavailable in those runs. No repeatable
   quality lift; default remains Solo. Build a fixed set with accepted/entailed,
   citation, test, objection, revision, cost, latency metrics.
4. **Native Tk matrices.** Absent where the native form has no stage state/CLI.
   Do not add fake controls; add state/CLI first.
5. **Job ATS/Cover/Resume live caller.** Backend stage modes exist; the pipeline
   never reaches their model callers. Either wire a live caller or keep them
   backend-only and labelled.
6. **UI completeness.** Coding/research/study/job/supervisor matrices exist in
   their current surfaces; verify browser/keyboard/accessibility and cost
   estimates. No no-op controls.

## 5. Stage taxonomy and required proof

| class | meaning | control |
|---|---|---|
| M | model-call dependent | per-stage AC mode required |
| M* | intended model layer | control appears when layer lands |
| D | deterministic | no AC control; mandatory gate |
| X | external service | no AC control |

Acceptance for every M stage:
- effective mode resolves from request/session;
- two-mode run changes the ledger call count/route;
- final gate still rejects bad output;
- UI control, if present, changes the ledger and shows cost;
- no hardcoded `swarm_solo`/fixed role/route.

## 6. Expected vs actual now

Expected: every model-call stage responds to the selected AC mode; utility
toggles follow the stage policy; gates remain deterministic; kernel enforces it.
Actual: local stage matrices and modes are implemented; research judge panel,
study matrix/maintenance, job live Deep/Keeper, coding critique/revise,
supervisor RLM/content-audit are wired. Ledgers/call tables are still partial;
kernel P1/P3 open; quality eval shows no repeatable lift. No overclaim.

## 7. Commands and traps

```bash
# tests
cd peerforge-adverge-research && /usr/bin/python3 -m pytest -q
cd peerforge-adverge-coding && .venv/bin/python -m pytest -q
cd job-search && /usr/bin/python3 -m pytest -q
cd supervisor-prep && /usr/bin/python3 -m pytest -q
cd exam-prep/study-prep && PYTHONPATH=. /usr/bin/python3 -m pytest -q
# client/server
cd exam-prep/study-prep/client && npx --no-install vitest run
cd exam-prep/study-prep/server && npx --no-install jest --silent

# sudo
export DISPLAY=:0 XAUTHORITY=/home/user/.Xauthority SUDO_ASKPASS=/tmp/pfqa/askpass.sh
sudo -A dpkg -i <package>
```

Traps:
- Research spec complete-copy fences: re-carry changed modules into live spec and
  archive, or `tests/spec/test_complete_copies.py` fails.
- Research frozen test counts in `tests/test_part378_spec.py`; do not add tests
  to `tests/test_part373_research_workbench.py` without updating the Part.
- Job version in `pyproject.toml`; supervisor in
  `scripts/opportunity_ops/__init__.py`.
- Supervisor launcher keys: `mode_rank`, `mode_global`, `rlm_review`,
  `rlm_fact_check`, `rlm_adversarial`, `rlm_content_audit`; RLM keys are env
  vars, not shell flags.
- `sudo -n` fails; askpass with user present.

## 8. Do not break / do not fake

- Do not replace deterministic gates with models.
- Do not hardcode Solo/fixed role/route at an M stage.
- Do not render a stage control that does not change the ledger.
- Do not claim quality lift from call count; the probe is one loss, one tie, one
  win.
- Do not count internal model calls of an opaque third-party harness as known;
  record it as a boundary.
- Do not mark kernel/P1/P3 complete without a clean run and installed package.
- Do not delete working console/guides/Parts to simplify.

## 9. Start-here checklist for a new session

1. `git status` all five; confirm clean and checkpoint tag.
2. Run the five suites; compare counts above. Stop on regression.
3. Read `mode-audit/MODE-INTEGRATION-AUDIT.md` §13–14, `mode-audit/index.html`.
4. Run kernel; inspect `reports/2026-11-24-final/kernel-report.md`.
5. Pick one open workstream from §4; implement with a two-mode ledger test.
6. Update this document, build/install package, report hash/tests.
