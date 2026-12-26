# PART 349 — execution plan for the eval-rigour and microarchitectural slice

Plan for applying `design/spec/archive/improvement-plans/micro-hardening-solve-quantum-mechanics-improvement-plans.md`
to `design/spec/adverge_research_creation_plan_v9.10-spec.md`, surgically.

---

## 1. Status determination (measured, not assumed)

The improvement plan has two halves. Half A (PART 338) and the consolidated PART 339
are **already in the document**; the last slice of the consolidated Part — eval
rigour and the microarchitectural budget — is **not**.

| Plan element | In the spec? | Evidence |
|---|---|---|
| PART 338 — retrieval, acquisition, grounding, mandatory refutation | **Yes** | `# PART 338` at 232,186; §338.0–338.26; edge cases E1..E66; INV-5694..5734; CHK-1128..1176 |
| Consolidated PART 339 — contract, registry, adapters, cascade, session, observatory, atlas, magero, augment, acquisition, merge, grounding filter, binding, pipeline hook, loop, consume, verify hook, trace, cache, slop measures, GUI, routes, CLI, docs | **Yes** | `# PART 339` at 232,727; §339.0–§339.36; 21-gap register; INV-5735..5789; CHK-1177..1241 |
| Eval set — 30 rows | **Yes** | `design/spec/audits/research_eval_set.jsonl`, 30 rows, 10 keys |
| Eval harness — runs the rows, writes one summary, exits non-zero | **Yes** | `design/spec/audits/research_eval_harness.py`; §339.26.1; results file `research_eval_results_2026-11-05.json` |
| **§IV.9 `eval_rigor.py` — per-slice recall, binomial SE, `target_metric`** | **No** | `grep -c "eval_rigor"` = 0, `"system_slice"` = 0, `"per_slice"` = 0, `"target_metric"` = 0 |
| **§IV.10 `microarch_probe.py` — `perf stat`, platform-relative budget** | **No** | `"microarch_probe"` = 0, `"ld_blocks"` = 0, `"store_forward"` = 0 |
| **Config: `retrieval.eval`, `retrieval.performance.cpu_microarch`, `retrieval.target_metric`** | **No** | §339.15 block carries `acquisition` and `breadth` only |
| **`system_slice` on every eval row (INV-5800/5814)** | **No** | 0 of 30 rows carry the key |
| **Diagrams 4 and 5 (`research_eval_rigor`, `research_microarch`) with `.txt` twins** | **No** | `assets/diagrams/` has five research diagram pairs; neither of these two |
| **E29–E33 (point-only slice, missing target, perf absent, no identifiers, saturation ≠ done)** | **No** | No such rows in PART 338's E1..E66 or PART 339 |
| **UI: target metric display `name=measured/target`, "not met", never `0`** | **No** | no producer, so no surface — correct until §IV.9 exists |
| §IV.8 `verifier.py` — Proposer/Falsifier/Judge as three model roles | **Refused, deliberately** | §339.34 line 239,270: support is decided deterministically from a stored span (INV-5754); the active search for disconfirming evidence survives as mandatory round 3 (INV-5749) |

**Decision:** implement the missing slice only. Do **not** re-introduce the three
model roles — that refusal is recorded, reasoned, and backed by INV-5754 and
INV-5749. Re-adding it would break two invariants to satisfy a draft the document
already answered.

## 2. The identifier collision, and its resolution

The plan allocated to PART 339-B: `INV-5790..5814` (25) and `CHK-1242..1266` (25).
PART 340 — written later — owns `INV-5790..5832` and `CHK-1242..1301`. Using the
plan's numbers verbatim would collide with 43 live invariants and 60 live checks.

Per the maintainability-index/latency precedent (shift the late plan, keep the
earlier part in place), this slice takes the document's live cursor:

    PART 349
    INV-5877..5901   (25)
    CHK-1361..1385   (25)
    Edge cases E67..E71   (the PART 338 register ends at E66)

No existing identifier moves. The plan's own numbers appear once, in the new
Part's supersession row, as the draft's numbers — with the mapping stated, so a
reader holding the draft can follow it.

## 3. Where the edits land (surgical, six sites + one new Part)

| # | Site | Change |
|---|---|---|
| 1 | `design/spec/audits/research_eval_set.jsonl` | add `system_slice` to all 30 rows; **no other key changes**, no row added or removed |
| 2 | `adverge/retrieval/eval_rigor.py` | **new** — `load_eval_set`, `recall_by_slice`, `target_met`; the plan's code, corrected where it is wrong (see §4) |
| 3 | `adverge/retrieval/microarch_probe.py` | **new** — `_perf_available`, `_events_for_platform`, `measure_hot_path`; `skipped`, never `0` |
| 4 | `design/spec/audits/research_eval_harness.py` | emit a `per_slice` block in the summary by calling `eval_rigor.recall_by_slice`; keep every existing key and the exit-code contract |
| 5 | `adverge/config.json` | add `retrieval.eval`, `retrieval.performance.cpu_microarch`, `retrieval.target_metric` with the plan's defaults; validate on load |
| 6 | `assets/diagrams/research_eval_rigor.{mmd,txt}`, `research_microarch.{mmd,txt}` | **new** — the plan's diagrams 4 and 5, ASCII twins, through the existing inventory gate |
| 7 | spec | **new `# PART 349`** — §349.0–349.12, INV-5877..5901, CHK-1361..1385, E67..E71, complete copies of both modules and the diff to the harness and the eval set |
| 8 | `tests/test_part349_eval_rigor.py` | **new** — the 25 checks, each one runnable |

## 4. Corrections the plan's own code needs (found by reading it)

1. `measure_hot_path` uses `module_path.resolve().is_relative_to(...)` in the draft
   (339-B.3) and `"adverge/retrieval/" in str(module_path)` in the consolidated
   version. The first is a **string-prefix test on a path**, so `/tmp/adverge/retrieval/x.py`
   passes; the second is relative-path dependent. Implemented as: resolve both
   sides and require the resolved module to sit under the resolved
   `adverge/retrieval` directory — the property both drafts were reaching for.
2. `load_eval_set` in the draft (339-B.3) raises on a missing `system_slice`, but the
   consolidated version does not — and `recall_by_slice` does. Keep the check in
   **one** place (`recall_by_slice`) and let `load_eval_set` stay a parser; the Part
   states which function enforces what, so a builder cannot put the check in both.
3. `recall_with_ci` in the draft formats `f"{p:.3f} ± {se:.3f}"` in the same
   expression that may have `se = None` — unreachable in the draft's own branch
   structure, but a trap for an editor. Kept as a guarded expression with the
   reason in the comment.
4. `target_met` walks `session["sub_questions"][i]["rounds"][j]["records"][k]`. The
   spec's session shape (§339.9) names these `sub_questions`, `rounds`, `records`
   — verified present in the session writer in the POC before the module is
   carried, so the walk matches the writer rather than the draft.

## 5. The 25 invariants (INV-5877..5901), grouped

- **Slice discipline (5):** every row has `system_slice`; `per_slice` keys equal the
  slice set; a row without identifiers is skipped and counted, not failed;
  `system_slice` is not `category`; a slice name is stable across runs.
- **Statistics (5):** point estimate always; SE only when `n >= min_n_for_ci` and
  `0 < p < 1`; `point_only` true whenever SE is absent; no CI is printed for a
  point-only slice; the report never rounds a recall to 0 or 1.
- **Target metric (4):** disabled → `null`; enabled with a missing field → load
  fails and names it; met is measured against the declared tolerance; unmet prints
  `not met`, never `0`.
- **Microarch (6):** probe is scoped to `adverge/retrieval/`; `perf` absent →
  `skipped`, never `0`; platform event per architecture; ARM results marked
  `platform_relative`; budget is per million calls; the probe never runs in the
  request path.
- **Surfaces and honesty (5):** the eval report is a file with one summary, not a
  database; the GUI prints the target line only when a target exists; a slice with
  `n = 0` is printed as `n=0`, not omitted; the harness exit code is non-zero on a
  failed row; no number is printed that the run did not measure.

## 6. Order of work, with a gate after each step

1. Eval set annotation → 30 rows carry `system_slice`; no row added or removed and
   every pre-existing key compared equal before and after (the line diff is 30
   changed lines, because JSONL rewrites whole lines — verified key by key, not by
   the diff stat).
2. `eval_rigor.py` + `tests/test_part349_eval_rigor.py` (unit) → pytest.
3. `microarch_probe.py` + tests, including the `perf`-absent path by monkeypatching
   `_perf_available` → pytest.
4. Harness `per_slice` emission → run the harness on `--limit 2` twice: before and
   after, the summary differs only by the new key.
5. `config.json` + validation → `peerforge doctor` on the POC.
6. Diagrams → `design/spec/audits/mermaid_inventory.py`.
7. PART 349 into the spec → `scripts/spec/resync_complete.py --check` (0 drifted),
   `conformance_v99.py` (0 FAIL), `spec_lint_v992.py` (0 FAIL), fence count delta.
8. Docs: `docs/ARCHITECTURE.md` (the eval layer), `README.md` (the eval commands),
   `docs/observability.md` (the probe's `skipped` vocabulary) — all carried.
9. Archive copy byte-identical; deb rebuilt; one commit.

## 7. Progress (this session)

| Step | State | Evidence |
|---|---|---|
| 1. Eval set annotation | **Done** | 30/30 rows carry `system_slice`; 4 slices: clinical_outcomes 18, synthesis_integrity 6, regulatory_signal 5, cross_field_evidence 1; every other key compared equal |
| 2. `eval_rigor.py` + tests | **Done** | 12 tests pass (`tests/test_part349_eval_rigor.py`) |
| 3. `microarch_probe.py` + tests | **Done** | 8 tests pass (`tests/test_part349_microarch.py`); `perf`-absent path monkeypatched |
| 4. Harness `per_slice` emission | **Not started** | |
| 5. `config.json` block | **Not started** | |
| 6. Two diagram pairs | **Not started** | |
| 7. PART 349 in the spec | **Not started** | the Part is the remaining large piece |
| 8. Docs | **Not started** | |
| 9. Archive, deb, commit | **Not started** | working tree is deliberately uncommitted until the Part carries these files |

One correction came out of the tests rather than the plan: the first slice map gave
`E026` the slice name `cross_discipline`, which is also its `category`. INV-5881
forbids exactly that, so the slice is `cross_field_evidence`. The check caught it
before the document ever claimed otherwise.

## 8. What this plan will not do

- It will not re-open the Proposer/Falsifier/Judge refusal (§339.34).
- It will not rename or renumber any existing Part, invariant, check or edge case.
- It will not add a destination, a rail link, a route, an agent or an event bus.
- It will not touch `design/spec/archive/improvement-plans/` — the plans stay as
  they were written.
- It will not claim a recall number: the eval harness's own measurements stand as
  they are, and the new slice reports `point_only` wherever `n < min_n_for_ci`.
