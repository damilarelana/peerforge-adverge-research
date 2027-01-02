# Cross-repo implementation matrix — the 2026-12-08 programme

Purpose: answer one question honestly — **was every change from today's plans
applied to all five repositories, and if not, why not?** This is the audit, not
the plan. Evidence commands are reproducible.

Each row says what the change *is*, then the five trees. "N/A — reason" is a
decision, not an omission: a research-specific synthesis pass has no equivalent
in a job board. The alternative (copying a module with no caller) is the bloat
the operator asked us to avoid.

## A. Final-output surface

| item | research | coding | supervisor-prep | job-search | study-prep |
|---|---|---|---|---|---|
| rich content (text/Markdown/heading/table/code/figure/image/video/animation) | own modal (`renderFinalBlock`, `FINAL_TOKEN`) | canvas blocks | canvas blocks | canvas blocks | canvas blocks |
| media **inside** the answer | `FINAL_TOKEN` + `inlineFinalMedia` | canvas paragraph media | same | same | same |
| coupled media viewer + per-item save | `openMediaViewer` + save-by-URL | canvas `openMedia`/`saveMedia` | same | same | same |
| save whole answer `.md/.html/.json` | `saveFinalOutput` | canvas toolbar | same | same | same |
| Print / PDF | `pf-final-print` | `pf-canvas-printing` | same | same | same |
| pipeline strip | existing `pipeline.js` | canvas stages | canvas stages (RunSteps) | canvas stages (trace) | canvas stages (ledger) |
| terminal event log + LIVE | existing `pipeline.js` | canvas log | canvas log (tail) | canvas log (trace) | canvas log (rounds) |
| findings / activity / gaps tabs | existing workbench | canvas panes | canvas panes | canvas panes | canvas panes |
| source file | `gui/frontend/research-workbench.js` | `gui/shared/pf-final-canvas.js` | `gui/frontend/pf-final-canvas.js` | `gui/assets/pf-final-canvas.js` | `client/src/lib/pf-final-canvas.js` |
| gate | `test_final_output_inline_content.py` | `test_final_output_canvas.py` | same | same | same |
| live print evidence | `/tmp/print-research.pdf` | `/tmp/print-coding.pdf` | `/tmp/print-supervisor-prep.pdf` | `/tmp/print-job-search.pdf` | `/tmp/print-study-prep.pdf` |

The canvas is **one design copied**, not a runtime dependency: four identical
files, research keeps its own modal.

## B. Prompt understanding / task route

| item | research | coding | supervisor-prep | job-search | study-prep |
|---|---|---|---|---|---|
| local prompt classifier | `adverge/retrieval/query_understanding.py` | `adverge/phases/query_understanding.py` | same | same | same |
| ranked local models | `decision_models` (research) | `adverge/phases/decision_models.py` | same | same | same |
| binary subject probe | `d1-2B --ask` | same | same | same | same |
| subject vocabulary | medical/general/etc. | software/media/biomedical/design/… | control/ML/robotics/biomedical/… | software/ML/biomedical/finance/… | maths/physics/medicine/… |
| what kind of task | `_intent` + model | model + `route_plan.classify_intent` floor | same | same | same |
| which sources apply | `source_router` + `medical_evidence` | `route_plan.SOURCES` filtered by intent | same | same | same |
| which stages run | existing phase/pattern plan | `route_plan.stages` (work pattern) | same | same | same |
| out-of-domain → no source | medical/source gate | `route_plan` returns `[]` | same | same | same |
| where the run records it | session + prompt stage | `query_understanding.json` + result | same | same | same |
| gate | `test_query_understanding.py` | `test_query_understanding.py` | same | same | same |

Why the shapes differ: research retrieves from public literatures, so its route
is a **source router** with a medical-evidence gate. The other four retrieve
from their own catalogues (repos, universities, job boards, course material),
so their route is an **applicability plan** over declared sources plus the
work-pattern stage list. Both now read the prompt with the same local chain and
the same binary subject probe; the vocabulary and the source table are the
product-specific part.

## C. Decision models and the naked-model floor

| item | research | coding | supervisor-prep | job-search | study-prep |
|---|---|---|---|---|---|
| model-based classifier | `decision_models` (local chain) | `adverge/phases/decision_models.py` | same | same | same |
| binary subject probe | `d1-2B --ask` | same (subject, not source gate) | same | same | same |
| ranked failover | `d1-2B → decider-2B → minicpm → floor` | same | same | same | same |
| naked-model floor | `direct_answer.py` (grounded:false, bannered) | **N/A** — output is a code change; a naked answer cannot satisfy the deliverable, and the fail-closed placeholder is the honest floor | **N/A** — output is a supervisor/opportunity artifact, not free prose | **N/A** — output is an opportunity set | **N/A** — output is study material |
| gate | `test_decision_models.py`, `test_direct_answer.py` | — | — | — | — |

The **removal** of the two hosted models is not N/A: it is applied in all five
(configs, defaults, scripts, client, docs) with a per-repo gate. What is
research-only is the model-based classifier and the direct-answer floor, because
those products have no free-prose answer to floor.

If the operator wants a model-based **ambiguity probe** in the four (e.g. to
disambiguate "PhD supervisor in control theory" vs a lab in a different field),
that is a new feature, not a port of an existing one; it is recorded as an open
decision, not silently skipped.

## D. Medicine as a first-party source

| item | research | coding | supervisor-prep | job-search | study-prep |
|---|---|---|---|---|---|
| medical sources withheld by default | `loop._dispatchable` | `augment._medical_context` | **N/A** — no medical retrieval | N/A | N/A |
| profile default general | `config.retrieval.profile=general`, per-question choice | **N/A** — no retrieval profile | N/A | N/A | N/A |
| console prints the run's profile | `research_routes` | N/A | N/A | N/A | N/A |
| gate | `test_source_scope.py` | `test_research_capability.py::test_the_medical_family...` | `test_route_plan.py` | same | same |

Coding is the only sibling with a copied research-retrieval path
(`adverge/retrieval/`), so it is the only one where the medical-first defect
could exist. The other three have no medical connectors; their route plan is the
applicable check.

## E. Specification, package, documentation

| item | research | coding | supervisor-prep | job-search | study-prep |
|---|---|---|---|---|---|
| live spec Part | PART 491 (canvas/route), PART 492 (model removal/medical) | PART 427 (canvas/route), PART 428 (model removal/medical) | no valid spec (AGENTS) | no valid spec | no valid spec |
| archive byte-identical | yes | yes | — | — | — |
| README / guide / man / PDF | updated + regenerated | same | same | same | same |
| OPEN_GAPS / HANDOFF | §145/§146, §22/§23 | own sections | own sections | own sections | own sections |
| package rebuilt, not installed | v9.10.84 | v9.10.66 | v0.1.56 | v0.2.58 | v1.5.66 |
| suite | 3423/4 | 2175/20 | 6760/7/28 | 3519/10 | 1371/1 + 109 Vitest |

## F. What is still open in *all applicable* trees

1. Every mode records the task route: `run_pipeline` calls the advisory
   `task_kind.preflight` once, before the dispatcher, and carries `task_route`.
   **Closed 2026-12-09** in all five; the refusal is config-gated and the
   default is advisory.
2. The native-shell print path is **fixed** (2026-12-09): `pf_print` runs
   `WebKitPrintOperation`; the button produced a 4-page PDF. The browser Chrome
   PDF remains the independent control.
3. Research is the reference modal; the four siblings carry a byte-identical
   copy (CHK-1843). There is no cross-repo test and no shared package; each copy
   is independent, and research's reference is not changed.
4. The shared manifest is rebuilt from research; a policy edit must run
   `scripts/shared_artefact.py build`, not hand-edit the manifest.
5. ~~Magnitude's local API contract is not documented.~~ **Documented 2026-12-09**:
   `docs/MAGNITUDE_LOCAL_API.md` (LFM3 1.7B / LFM3 VL 2B ids, endpoints, the
   live `prices_pending` refusal). The models remain candidates, not wired.
6. The classifier's subject floor is keyword-based; a product-specific keyword
   table is editable in `query_understanding.subject_keywords`, and the model
   fills only an otherwise-general subject.

## G. How to re-run this audit

```
# canvas + route + model removal, per tree
cd <repo>/development/code
python3 -m pytest -q tests/test_final_output_canvas.py tests/test_route_plan.py \
                      tests/test_no_removed_models.py tests/test_query_understanding.py
# research additionally
python3 -m pytest -q tests/test_final_output_inline_content.py \
                      tests/test_decision_models.py tests/test_direct_answer.py \
                      tests/test_source_scope.py
# coding additionally
python3 -m pytest -q tests/test_research_capability.py::test_the_medical_family_needs_evidence_or_an_explicit_selection
# shared bytes
sha256sum config/local_model_policy.json   # five identical digests
python3 scripts/shared_artefact.py check --manifest config/shared_manifest.json
```

## H. Hardware envelope — what it is, and why it is collapsed

The screenshot is the **Hardware envelope** on the Connections surface
(research; the same card exists in coding Settings, supervisor and job
Connections/Settings, and study Connections). It is a **read-only reference
table** for six GPU tiers (T4 16 GB, L4 24 GB, RTX PRO 6000 ×¼/×½/×1, A100
40 GB):

- **Strongest model** that fits the tier, with its quantization;
- **$/h** rental (or amortized/marginal-energy) with its basis and source;
- **Tok/s** measured decode throughput;
- **$/M** *derived* as `$/h ÷ (tok/s × 0.0036)` — per million **output** tokens,
  never a prompt price;
- provenance (source repository, commit, observed date).

**What it is for.** One decision: *if I rent this GPU tier, which model can I
run and what does a million generated tokens cost?* It does not change routing,
model selection, budgets or any run. `python3 -m adverge.hardware_envelope
--run-cost <call_ledger.jsonl> --tier <tier>` prices an existing run's output at
a tier's derived rate; `--probe URL MODEL` measures a host.

**Why it was built.** It closes the "unknown hardware price" gap in the local
model programme (P4): the six rows are transcribed from a measured catalogue,
and a row without a measured throughput or with a self-supplied $/M is refused,
so the table cannot become a promise.

**Is it needed?** Only if the operator is choosing a GPU tier to rent or sizing a
local model. For everyday research it is advanced reference, not a daily control.
It is therefore **collapsed by default** behind a `<details>` summary on all five
surfaces, with one sentence saying it does not affect routing. If the operator
never rents hardware, the module can stay (it validates and prices) and the
card can be ignored; removing the module would delete a measured data source
other docs reference, which is why this slice demoted rather than deleted it.

Evidence: `adverge/hardware_envelope.py`; `tests/test_hardware_envelope.py`
(research 32), `tests/test_connections_shim.py` (four), study
`ConnectionsPanel.tsx`; CLI `--validate`, `--probe`, `--run-cost`, `--template`.

## AutoSim integration status (2026-12-09)

Source broker/task handoff complete in research and coding (10 tests); local
AutoSim 0.1.1 user installation is ready. Installed debs do not contain it, no
GUI trigger exists, and the service-identity fork (system `peerforge` vs the
operator account) is unresolved. See `2026-12-09-autosim-integration.md` for the resume
plan and exact next actions.

