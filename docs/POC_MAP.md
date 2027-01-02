# POC and reference-implementation map

Status: verified against the tree at version 9.10.118 (terminal PART 496). This document answers one
question for every "POC/refimpl" path in the repository: **is this the product,
a harness over the product, or a historical fixture?** It names the owner module
and the test for each, so a reader can tell what runs and what is only evidence.

## 1. The POC is the working tree

PART 361 §361.5 records the decision: this build has **no `poc/` subdirectory**.
The product trees are the POC — `adverge/`, `peerforge/`, `gui/`, `native-gui/`,
`tests/`, `scripts/`, `packaging/` (`docs/ARCHITECTURE.md:289`). A "POC map"
therefore maps *evidence* trees (under `design/specs/audits/*_refimpl/`) to the
product surfaces they prove, and says plainly which evidence is fixture material
that the build never imports.

The advisory artifact review (PART 459), cross-host title candidates (PART 460)
and the experience project contract (PART 461) are product code plus
`tests/test_advisory_review.py`, `tests/test_cross_host_candidates.py` and
`tests/test_experience_project.py`; they have no separate evidence trees.

The composed sequential context plan (PART 484), the format-agnostic carry
contract (PART 485), the one pre-send rule for every model call (PART 486) and the
record-retention/per-artifact carry rule (PART 487) are the same shape: `adverge/runner/context_plan.py`,
`adverge/runner/context_budget.py` and `adverge/runner/handoff.py`, gated by
`tests/test_part484_context_plan.py` and the chain's ledger/context tests in
`tests/test_swarm_sequential_chain.py` (and, for PART 486, the product
spawn chokes and the per-mode suites). **The product tree is the POC**, so there
is no `part484_refimpl/` or `part485_refimpl/` tree to add; adding an empty one
would be the drift this map exists to prevent.

The correctness/partition pass (PARTs 470–472) and the animation checkpoints
(PART 473) are the same shape: product code plus
`tests/test_part470_internal_error.py`, `tests/test_part471_partition.py`,
`tests/test_part472_shared_blobs.py` and `tests/test_animation_checkpoints.py`,
and the measurements in `scripts/benchmark_reencode_storage.py` and
`scripts/gui/audit_settings_map.py`. No `design/specs/audits/part47*_refimpl/`
tree exists because the gate is the shipped module and its test, not a fixture;
adding an empty tree to satisfy a count would be the drift this map prevents.

The Agent Management Science phased structure (PART 488) is the same shape:
`adverge/orchestration/phases.py` (the integral `PhaseRunner`) and
`adverge/modes/swarm_phased.py` (the adapter that composes research passes),
gated by `tests/test_ams_phased.py`, `tests/test_ams_phased_mode.py` and
`tests/test_ams_rsi_revalidation.py`; the winner's-curse gate is
`adverge/orchestration/rsi.py`'s optional `revalidate`. **The product tree is
the POC**: no `part488_refimpl/` tree is added.

The work-kind and pattern layer (PART 489) is the same shape:
`adverge/orchestration/patterns.py` (classifier, catalogue, `PatternRunner`) and
the `pattern` setting on `swarm_phased`, gated by
`tests/test_work_kinds_patterns.py` and the adapter/batch checks. **The product
tree is the POC**; no `part489_refimpl/` tree is added.

The live runtime surface (PART 490) is
`adverge/orchestration/runtime.py` plus the runner wiring; its evidence is
`tests/test_runtime_surface.py`, the adapter/batch runtime tests, the shared
`scripts/runtime_status.py` CLI and the `/api/runtime` GUI payload. **The
product tree is the POC**; no `part490_refimpl/` tree is added.

The live build specification is
`design/specs/adverge_research_creation_plan_v9.10-spec.md` (byte-identical copy
in `design/specs/archive/`). It is the **single, fully self-contained v9.10
contract (Parts 1–475), and it supersedes v9.9**; it is not an addendum and no
live v9.9 file is shipped here. It is the contract; the refimpl trees are the
measurements that produced or re-check it.

## 2. The three kinds of tree here

| Kind | What it is | Imported by the build? |
| --- | --- | --- |
| **Product** | `adverge/`, `peerforge/`, `gui/`, `native-gui/`, `scripts/`, `packaging/`, `tests/` | yes — this is what ships |
| **Harness over product** | a `*_refimpl` test/harness that imports or loads the product module and asserts its contract | no (executed as evidence, never imported by the build) |
| **Historical fixture** | a snapshot, prototype, patch or design-era candidate set kept so a measurement can be re-run | no — and it is explicitly not adopted |

## 3. Evidence trees, owner modules and tests

Legend for **Kind**: H = harness over product, F = historical fixture, M = mixed
(both in the same tree). The **Product owner** column names the shipped module(s)
the evidence is about; the **Test** column names the harness that runs it and, in
parentheses, the product-suite test that guards the same surface today (— when no
product-suite test names it).

| Evidence tree | Kind | Contents | Product owner | Test |
| --- | --- | --- | --- | --- |
| `design/specs/audits/mlr_v6_refimpl/` | F | `spec_lint_dead_loop.patch`, `swarm_edge_index.patch` (fixes later landed), `bench_hotpaths.py`, `bench_scale.py`, `pyspec.py`, `parity_check.py`, `pf-spec/` (std-only Rust prototype) | `adverge/swarm/swarm_graph.py`, `design/specs/audits/spec_lint_v992.py`, `adverge/retrieval/` (benchmarks) | `parity_check.py`; (`tests/test_part364_native_tier.py`). **The `pf-spec/` prototype is not adopted.** |
| `design/specs/audits/part311_refimpl/` | F→product | 10 reference implementations; 9 were promoted to leaf modules, `critique_saturation.py` stayed a fixture | `adverge/budget/{aggregate_caps,decision_invariance,global_resource_ledger,improvement_economics}.py`, `adverge/governance/bounded_retrieval.py`, `adverge/tools/doctor/anti_fomo_index.py`, `adverge/knowledge/evidence_dependency.py`, `adverge/subsystems/process_guard.py`, `adverge/rsf/stall_gate.py` | `test_refimpl.py`; (`tests/test_part311_*.py`) |
| `design/specs/audits/part313_refimpl/` | F | research-loop models (`fitness.py`, `focus_redirect.py`, …) plus dated `nav.js` / `theme.css` snapshots (not byte-identical to the shipped files) | `gui/frontend/nav.js`, `gui/frontend/theme.css` | `test_nav.js`, `test_nav_sync.py`, `test_refimpl.py`; (`tests/test_part337_navigation.py`) |
| `design/specs/audits/part314_refimpl/` | F | 192-file design-era candidate set: `wave1/`–`wave7/`, `contract_fixes/`, `residual_closure/`, assembled `assembled_cli.py` / `assembled_gui_main.py` / `assembled_peerforge_cli.py`, open-partial JSON ledgers | `peerforge/cli.py`, `gui/backend/main.py` (a few wave files share product names; most are superseded snapshots) | `test_cli_gui_wiring.py`, `test_integration_contracts.py`, `test_wave1.py`; (`tests/test_part342_cli_surfaces.py`) |
| `design/specs/audits/part316_refimpl/` | H | `test_hub.js`, `test_rail_tiers.js`, `test_shell.py`, `test_render_titles.js`, `test_shelf.py`, `test_api.py` for the destination hub/rail/shell | `gui/frontend/{hub,rail-tiers,shell,panels}.js`, `gui/backend/main.py`, `adverge/references/curated.py` | JS/Python harnesses; (`tests/test_part341_console_density.py`, `tests/test_part337_navigation.py`) |
| `design/specs/audits/part317_refimpl/` | H | `test_agents_region.js`, `test_matrix.py`, `test_health.py`, `test_membership.py`, `test_routes.py` | `gui/frontend/{agents-region,matrix-editor}.js`, `gui/backend/vitals.py` | harnesses; (`tests/test_part337_navigation.py`, `tests/test_part358_vitals.py`) |
| `design/specs/audits/part318_refimpl/` | H | `test_engine.py` (real `/bin/sh` spawn path), `test_cli.py` (`peerforge agent` family), `test_native.py` (nav contract + Rust parity) | `adverge/runner/engine.py`, `adverge/agents/registry.py`, `adverge/matrix/cells.py`, `peerforge/cli.py`, `native-gui/src-tauri`, `native-gui/nav_contract.tsv` | harnesses; (`tests/test_part330_budget.py`, `tests/test_part342_cli_surfaces.py`) |
| `design/specs/audits/part319_refimpl/` | H | `test_native_shell.py`, `test_panel_modules.js`, `test_prompt_quality.py`, `test_registry.py` | `native-gui/native_shell.py`, `gui/frontend/panels.js`, `adverge/retrieval/registry.py` | harnesses; (`tests/test_part357_design.py`, `tests/test_part373_research_workbench.py`) |
| `design/specs/audits/part320_refimpl/` | H | `test_live_prompts.py` (adapter contract + recorded measurement; `--run` spends model calls), `test_window_ready.py` (crate resolves offline; missing system libs reported) | `scripts/eval_prompts.py`, `native-gui/window/`, and the optional local roster `adverge/agents.local.yaml` (absent in this checkout; the harness reports that) | harnesses; no product-suite equivalent |
| `design/specs/audits/part322_refimpl/` | H | `test_spec_defects.py` — asserts the 14 PART 322 corrections are still in the live files | `design/specs/adverge_research_creation_plan_v9.10-spec.md` | harness; (`tests/spec/test_spec_integrity.py`) |
| `design/specs/audits/part323_refimpl/` | H | `compose_part.py`, `dom_stub.js`, `test_distill.py`, `test_hub_context.js`, `test_intake.js`, `test_links_import.py`, `test_settings_and_tips.js` | `gui/frontend/{hub,settings-page,sources-workspace,tip}.js` | harnesses; (`tests/test_part341_console_density.py`, `tests/test_part357_design.py`) |
| `design/specs/audits/part324_refimpl/` | H | `test_providers.py`, `test_providers_ui.js` | `gui/backend/providers_routes.py`, `gui/frontend/settings-page.js` | harnesses; (`tests/test_provider_harness_routes.py`) |
| `design/specs/audits/part325_refimpl/` | H | `test_providers_write.py`, `test_providers_write_ui.js` | `gui/backend/providers_routes.py`, `gui/frontend/settings-page.js` | harnesses; (`tests/test_part371_provider_promote.py`) |
| `design/specs/audits/part326_refimpl/` | H | `test_rail_build_state.js` — the rail separates mounted panels from declared-only panels | `gui/frontend/rail-tiers.js` | harness; (`tests/test_part356_closure.py`) |
| `design/specs/audits/part327_refimpl/` | H | `test_agents_and_ledger.py`, `test_open_items_ui.js` | `gui/frontend/{agents-region,panels}.js`, `gui/backend/references_routes.py` | harnesses; (`tests/test_part337_navigation.py`) |
| `design/specs/audits/part328_refimpl/` | H | `test_density_shell.js` — tabs, one-line rows, state badges | `gui/frontend/density.css`, `gui/frontend/shell.js` | harness; (`tests/test_part358_vitals.py`) |
| `design/specs/audits/part330_refimpl/` | H | `test_e2e_halt.py` — real `/bin/sh` stub through `run_pipeline`; wall clock halts and `run.halted` | `adverge/runner/engine.py` | harness; (`tests/test_part330_budget.py`) |
| `design/specs/audits/part333_refimpl/` | H | `test_hub_cost.js` — priced / tokens-no-rate / not measured stay three outcomes | `gui/frontend/hub.js`, `gui/backend/metrics.py` | harness; (`tests/test_part333_cost_surface.py`) |
| `design/specs/audits/part334_refimpl/` | H | `test_toast.js` — `run.halted` becomes one alert toast, text only, four visible | `gui/frontend/toast.js` | harness; (`tests/test_part334_halt_alert.py`) |
| `design/specs/audits/part339_refimpl/` | H | `test_loop_contracts.py` (breaker, `field:` override, `internal_error`), `test_reference_gateway.py` (402/429, endpoint_unset, policy_blocked), `probe_concurrency.py`, `probe_price_live.py` | `adverge/retrieval/{adapters,contract,loop,session}.py` | harnesses; (`tests/test_part339_research_hook.py`) |
| `design/specs/audits/part340_refimpl/` | H | `panel_dom_test.js` — research panel's five states against real payloads | `gui/frontend/research-panel.js` | harness; (`tests/test_part341_console_density.py`) |
| `design/specs/audits/part341_refimpl/` | H | `console_density_test.js` + README — density behaviours under a DOM shim | `gui/frontend/{panels,hub}.js` | harness; (`tests/test_part341_console_density.py`) |
| `design/specs/audits/part347_refimpl/` | H | `inspector_test.js` — inspector facts and honesty | `gui/frontend/panels.js` | harness; (`tests/test_part347_inspector.py`) |
| `design/specs/audits/part348_refimpl/` | H | `workbench_test.js` — workbench state model | `gui/frontend/research-workbench.js` | harness; (`tests/test_part348_workbench.py`) |
| `design/specs/audits/part350_refimpl/` | H | `panel_honesty_test.js` — an absent count is not a measured zero | `gui/frontend/panels.js` | harness; (`tests/test_part350_panel_honesty.py`) |
| `design/specs/audits/part356_refimpl/` | H | `closure_test.js`, `registry_test.js` | `gui/frontend/{shell,hub,rail-tiers}.js` | harnesses; (`tests/test_part356_closure.py`) |
| `design/specs/audits/part358_refimpl/` | H | `render_test.js` — vitals cell rendering and tone-not-only-label rule | `gui/frontend/{vitals,panels}.js`, `gui/frontend/theme.css` | harness; (`tests/test_part358_vitals.py`) |
| `design/specs/audits/part360_refimpl/` | H | `test_skeleton.py` — skeleton validator lifecycle | `adverge/skeleton/` | harness; (`tests/test_skeleton_structure.py`) |
| `design/specs/audits/part363_refimpl/` | H | `selection_test.js` — records subset cells and model editor | `gui/frontend/{panels,matrix-editor}.js` | harness; (`tests/test_provider_harness_routes.py`) |
| `design/specs/audits/part365_refimpl/` | H | `ask_composer_test.js` — empty refusal, Ctrl+Enter, idempotency key, server field names | `gui/frontend/ask-composer.js` | harness; (`tests/test_part365_composer.py`) |
| `design/specs/audits/part413_refimpl/` | H | `panel_dom_test.js` — the Execution Integrity panel's nine checks: four rows keep their order, a clean tree reads `none`, pool independence prints its number, pool size and verdict word, a monoculture is a *warning*, the reason is printed, the chain prints its count, violations print theirs, a prohibited pool is a *failure*, a broken chain prints why | `gui/frontend/integrity-panel.js`, `adverge/integrity/harness_trust.py` | harness; (`tests/test_part413_harness_trust.py`) |
| `design/specs/audits/part414_refimpl/` | H | `test_hardening.py` — 23 checks for the fence terminator, the unattributed member, the checked audit, one endpoint as one route, the read receipt, the wrapped binary and the new policy keys | `adverge/integrity/harness_trust.py` | harness; (`tests/test_part414_harness_trust.py`) |
| `design/specs/audits/part422_refimpl/` | H | `test_identity.py` — 32 checks for the link key, the text key, the version relation, the five retention policies and the shelf's trash lifecycle; builds a temporary shelf, never the operator's | `adverge/references/identity.py`, `adverge/references/curated.py`, `gui/backend/references_routes.py` | harness; (`tests/test_part422_reference_identity.py`) |
| `design/specs/audits/part424_refimpl/` | H | `sources_identity_test.js` — 30 checks for the shelf-health section: two titled verbs, duplicate counts, six policy options, notification line, possible-duplicate line, version pair, no delete from a preview, apply twice, track/mark-read, restore, purge twice, empty twice | `gui/frontend/sources-workspace.js`, `gui/backend/references_routes.py` | harness; (`tests/test_part424_shelf_health.py`) |
| `design/specs/audits/part427_refimpl/` | H | `test_retention.py` — 12 checks for possible duplicates, `keep_superset`, the one-item storage guarantee and the notification ledger | `adverge/references/curated.py`, `adverge/references/identity.py` | harness; (`tests/test_part427_retention.py`) |
| `design/specs/audits/part428_refimpl/` | H | `test_query_understanding.py` — deterministic domain/source inference, local-model floor union, general plan default and pipeline elapsed fields | `adverge/retrieval/{query_understanding,plan,progress}.py` | harness; (`tests/test_query_understanding.py`) |
| `design/specs/audits/part429_refimpl/` | H | `test_diagrams.py` — data-driven diagram types, embedded labels/title/footnote, no external URLs, Markdown figure embed | `adverge/retrieval/diagrams.py` | harness; (`tests/test_final_output_diagrams.py`) |
| `design/specs/audits/part430_refimpl/` | H | `test_artifacts.py` — workbook/animations/figure-bundle planning and real bytes | `adverge/retrieval/artifacts.py` | harness; (`tests/test_final_output_artifacts.py`) |
| `design/specs/audits/part431_refimpl/` | H | `test_source_router.py` — focused/ambiguous source routing, no private shelf, model-widen floor | `adverge/retrieval/source_router.py` | harness; (`tests/test_query_understanding.py`) |
| `design/specs/audits/part432_refimpl/` | H | `test_contracts.py` — artifact manifest, tool availability, conjecture status | `adverge/retrieval/artifacts.py`, `tool_router.py`, `adverge/conjecture.py` | harness; targeted tests |
| `design/specs/audits/part433_refimpl/` | H | `test_viewer.py` — one focus viewer, media actions, id-only preview route | `gui/frontend/research-workbench.js`, `gui/backend/main.py` | harness; targeted UI/route tests |
| `design/specs/audits/part434_refimpl/` | H | `test_arxiv.py` — no-key arXiv Atom parse, preprint flags, academic type | `adverge/retrieval/adapters.py` | harness; (`tests/test_arxiv_adapter.py`) |
| `design/specs/audits/part435_refimpl/` | H | `test_conjecture_runner.py` — bounded falsification, verified witness, bounded-check status | `adverge/conjecture_runner.py` | harness; (`tests/test_conjecture_runner.py`) |
| `design/specs/audits/part436_refimpl/` | H | `test_media_qa.py` — SVG labels/external URLs, raster decode, missing file | `adverge/retrieval/media_qa.py` | harness; (`tests/test_media_qa.py`) |
| `design/specs/audits/part437_refimpl/` | H | `test_media_providers.py` — free-only admission, approval/key, async lifecycle | `adverge/retrieval/media_providers.py` | harness; (`tests/test_media_providers.py`) |
| `design/specs/audits/part438_refimpl/` | H | `test_proof_adapters.py` — absent proof tools, conjecture SVG/manifest | `adverge/proof_adapters.py`, `conjecture_artifacts.py` | harness; (`tests/test_proof_adapters.py`) |
| `design/specs/audits/part439_refimpl/` | H | `test_animation_svg.py` — scene validation, static SVG, animated SMIL SVG | `adverge/animation.py` | harness; (`tests/test_animation_svg.py`) |
| `design/specs/audits/part440_refimpl/` | H | `test_animation_render.py` — optional SVG renderer, frames/GIF/MP4 | `adverge/animation_render.py` | harness; (`tests/test_animation_render.py`) |
| `design/specs/audits/part441_refimpl/` | H | `test_animation_project.py` — project/version save/load/reopen | `adverge/animation_project.py` | harness; (`tests/test_animation_project.py`) |
| `design/specs/audits/part442_refimpl/` | H | `test_svg_safety.py` — script/foreignObject/handlers/external refs removed; SMIL kept | `adverge/svg_safety.py` | harness; (`tests/test_svg_safety.py`) |
| `design/specs/audits/part443_refimpl/` | H | `test_animation_benchmark.py` — structural penguin/bicycle suite, named failures | `adverge/animation_benchmark.py` | harness; (`tests/test_animation_benchmark.py`) |
| `design/specs/audits/part444_refimpl/` | H | `test_tool_controller.py` — cheap-first coverage, budget, unavailable/shelf exclusion | `adverge/retrieval/tool_controller.py` | harness; (`tests/test_tool_controller.py`) |
| `design/specs/audits/part445_refimpl/` | H | `test_media_quota.py` — bounded quotas, local unlimited, exhausted refusal | `adverge/retrieval/media_providers.py` | harness; (`tests/test_media_quota.py`) |
| `design/specs/audits/part446_refimpl/` | H | `test_media_prompts.py` — deterministic prompt spec, validation, critique/revise | `adverge/media_prompts.py` | harness; (`tests/test_media_prompts.py`) |
| `design/specs/audits/part447_refimpl/` | H | `test_source_route.py` — recorded route projection + explanation markers | `gui/backend/research_ux_routes.py`, frontend | harness; targeted tests |
| `design/specs/audits/part448_refimpl/` | H | `test_entity_probe.py` — bounded candidate probe, ambiguity, typed failures | `adverge/retrieval/entity_probe.py` | harness; (`tests/test_entity_probe.py`) |
| `design/specs/audits/part449_refimpl/` | H | `test_conjecture_artifact.py` — plan/build conjecture report artifact | `adverge/retrieval/artifacts.py`, `conjecture_artifacts.py` | harness; targeted tests |
| `design/specs/audits/part450_refimpl/` | H | `test_hf_adapter.py` — HF discovery parse, CS/ML selection, adapter route | `adverge/retrieval/adapters.py`, `tool_router.py` | harness; targeted tests |
| `design/specs/audits/part451_refimpl/` | H | `test_routing_eval.py` — eleven-case gold set, named failures | `adverge/retrieval/routing_eval.py` | harness; (`tests/test_routing_eval.py`) |
| `design/specs/audits/part452_refimpl/` | H | `test_decision_policy.py` — abstain/advisory/cache/no-authority/fake backend | `adverge/decision/` | harness; (`tests/test_decision_policy.py`) |
| `design/specs/audits/part453_refimpl/` | H | `test_mini_jev_backend.py` — mini-Jev mapping, refusal, typed unavailable | `adverge/decision/backends.py` | harness; (`tests/test_mini_jev_backend.py`) |
| `design/specs/audits/part454_refimpl/` | H | `test_ollama_typed_backend.py` — shared-engine logprob mapping, availability | `adverge/decision/backends.py` | harness; (`tests/test_ollama_typed_backend.py`) |
| `design/specs/audits/part455_refimpl/` | H | `test_animation_visual_qa.py` — frame review advisory/abstain/unavailable | `adverge/animation_visual_qa.py` | harness; (`tests/test_animation_visual_qa.py`) |
| `design/specs/audits/part456_refimpl/` | H | `test_inference_broker.py` — file lock, queue telemetry, no authority | `adverge/decision/broker.py` | harness; (`tests/test_inference_broker.py`) |
| `design/specs/audits/part457_refimpl/` | H | `test_decision_bakeoff.py` — explicit-label accuracy/Brier/ECE, no guessed labels | `adverge/decision/bakeoff.py` | harness; (`tests/test_decision_bakeoff.py`) |
| `design/specs/audits/part458_refimpl/` | H | `test_formalise.py` — NL→Lean proposal, forbidden-token rejection, human confirmation | `adverge/formalise.py` | harness; (`tests/test_formalise.py`) |
| `docs/qa/FINAL_OUTPUT_MODAL_QA_2026-11-25.md` + `docs/qa/final-output-modal/` | H | Browser/manual QA captures and the measured final-output checks | `gui/frontend/research-workbench.js`, `gui/frontend/style.css`, `gui/backend/main.py` | `tests/test_part373_research_workbench.py`; `docs/qa/FINAL_OUTPUT_MODAL_QA_2026-11-25.md` |

Also under `design/specs/audits/` but **product gates, not POC fixtures**:

- `conformance_v99.py` — the specification conformance gate (run by
  `tests/spec/test_spec_integrity.py`).
- `spec_lint_v992.py` — the materialisation/envelope lint (same test).
- `research_eval_harness.py`, `microarch_report.py` — measurement harnesses from
  PARTs 348/349, carried complete in the spec; their outputs are evidence.
- `declared_not_built.json`, `baseline_v9.9.2-lint.json`, `corrigenda_v992.json`,
  `line_by_line_*.json*`, `materialization_allowlist_v992.json` — registers and
  ledgers that the gates read; data, not code.
- `line_audit/` — `neutralize_versions.py`, `reanchor.py`, `unresolved.json`,
  `verification.md`: the line-by-line audit tooling and its unresolved list.
- `part314_refimpl/` also carries the open-partial decision ledgers that PART 314
  closed; they are read by that tree's harness, not by the build.


### 3.0a Append-only Parts without a new evidence tree

PARTs 415–421 added code and checks but no `part*_refimpl/` tree. That is a
decision, not an omission: each Part names its product-suite file in its own
`Checks this Part mints` table (`tests/test_part414_harness_trust.py` for
PART 415, `tests/test_part416_harness_trust.py` for 416, and the
`test_part41*.py` / `test_part42*.py` files after that), and the product suite
is the POC for a behaviour that is a policy module rather than a rendered
surface. Adding a second copy of those assertions outside pytest would be a
second declaration of the same contract, which §6 says the fixture trees must
not become. A Part that adds a *rendered* surface does get a harness — PART 413's
panel and PART 422's shelf are the two most recent examples.

## 3.1 W1–W4 product gates (no new POC scripts)

PART 403 records the mode/capability split, the verifier selection and the
invocation lifecycle. The evidence is product-suite tests against the shipped
modules; per §1, the product tree is the POC, so no new `*_refimpl/` tree was
added. Added or repointed in this pass:

| Product module | What it owns | Test |
| --- | --- | --- |
| `adverge/modes/registry.py`, `adverge/orchestration/capabilities.py` | `AC_MODES` / `SELECTABLE_MODES`, measured `available`/`integral`, capability rows | `tests/test_mode_taxonomy.py` |
| `adverge/runner/engine.py` | `swarm_verifier` selecting plan: candidates, per-candidate gate, verifier selection, fresh verifier, winner acceptance | `tests/test_swarm_verifier_mode.py` |
| `adverge/runner/invocation.py` | one `InvocationScope` per spawn; thresholds, effect-required completion, stall, bounded redacted handoff | `tests/test_invocation_scope.py` |
| `agents.yaml` | the six-harness roster | `tests/test_harness_roster_conformance.py` |

PART 404 adds W5 Batch: the shared `BatchRunner` and the research question
adapter. The capability row is measured from the layer, not declared; the
selector stays the six AC modes.

| Product module | What it owns | Test |
| --- | --- | --- |
| `adverge/orchestration/batch.py` | the shared per-item scope, retry/quarantine and accepted-artifact aggregate (`INTEGRAL = True`) | `tests/test_batch_runner.py` |
| `adverge/orchestration/rsi.py` | `RSIRunner`: per-trial scope/handoff, deterministic measurement, accepted improvements, bounded knowledge (`INTEGRAL = True`) | `tests/test_rsi_runner.py` |
| `adverge/modes/swarm_rsi.py` | research RSI adapter over `pre_generate` report trials | `tests/test_rsi_mode.py` |
| `adverge/orchestration/system.py` | `SystemRunner`: five fixed roles, fresh scope/handoff, artifact-required (`INTEGRAL = True`) | `tests/test_system_runner.py` |
| `adverge/orchestration/phases.py` | the AMS phased layer: independent exploration, blind-first-round team, independent judge, bounded archive-backed retry, literal agreement metrics (`INTEGRAL = True`) | `tests/test_ams_phased.py` |
| `adverge/modes/swarm_tasktree.py`, `adverge/swarm/task_tree.py`, `adverge/orchestration/task_coordination.py` | the selectable Task Tree lead/helper mode over roster harnesses and roles, the five-table task tree, and default task-tree coordination inside existing engine/phased/pattern runs | `tests/test_swarm_tasktree_mode.py`, `tests/test_task_coordination.py`, `tests/test_swarm_task_tree.py`, `tests/test_tasktree_roles_routing_ui.py` |
| `adverge/orchestration/rsi.py` | the optional winner's-curse re-evaluation gate: repeated measurement, pooled standard-error margin, fail-closed verdicts | `tests/test_ams_rsi_revalidation.py` |
| `adverge/modes/swarm_system.py` | research System adapter over `pre_generate` role reports | `tests/test_system_mode.py` |
| `adverge/modes/swarm_batch.py` | the research adapter: question document/list → one deep-research run per question, accepted only with a completed loop and a report | `tests/test_research_batch.py` |
| `adverge/runner/mode_handoff.py` | the generic all-mode handoff: start, plan/result checkpoints, finish, bounded resume; `runner/handoff.py` stays the sequential chain contract | `tests/test_mode_handoff.py` |
| `adverge/runner/engine.py` | plan ceilings (`max_agents`/`max_rounds`), session agent selection, final `stage_output.md` incl. recovery drafts | `tests/test_research_mode_contract.py` |
| `adverge/runner/chain.py`, `adverge/runner/handoff.py` | sequential commit chain; carries the accepted lineage under the carry ladder and writes a final answer only for a finished chain | `tests/test_swarm_sequential_chain.py`, `tests/test_part480_carry_ladder.py` |
| `scripts/user_guide_contract.py` | generated user-guide reference: CLI/API/UI/mode/capability inventory with source line and test evidence; drift gate | `tests/test_user_guide_contract.py` |
| `scripts/user_guide_pdf.py` | Markdown and A4 PDF editions; served with the HTML guide at `/docs/user-guide/` and linked from the header; `PART 409` | `tests/test_user_guide_contract.py`, `tests/test_part409_spec.py` |

Part 403 (`design/specs/adverge_research_creation_plan_v9.10-spec.md`) names
the W1–W4 gates; `tests/test_part403_spec.py` reads the Part's bytes and the
modules. Part 404 names the Batch gate; `tests/test_part404_spec.py` reads its
bytes and the measured capability row. Part 405 names the all-mode handoff;
`tests/test_part405_spec.py` reads its bytes and the generic lifecycle module.
Part 406 names the user-guide contract; `tests/test_part406_spec.py` reads its
bytes, the generator and the generated reference. Part 407 names the mode
ceiling, the final artifact and the operator trigger;
`tests/test_part407_spec.py` reads its bytes and the mode/trigger tests. Part
408 names the sequential answer artifact; `tests/test_part408_spec.py` reads its
bytes and the chain test.

## 3.2 AC agent-plan product gates (AG1–AG8)

The plan contract and its last-run evidence are product-suite tests, not a
`*_refimpl/` tree; §1's rule applies. One resolver is shared by the engine and
the route, so the default previewed in Settings is the dispatch the run uses.

| Product module | What it owns | Test |
| --- | --- | --- |
| `adverge/membership/agent_plan.py` | the plan resolver: exact `selected`, bounds, preferred/fallback/roles/sequence, Task Tree `lead`+`helper-N` bijection, per-run override and per-field refusal | `tests/test_agent_plan.py`, `tests/test_tasktree_roles_routing_ui.py` |
| `gui/backend/agent_plan_routes.py` | `GET` reads every mode plan, harness routes and `last_run`; `POST` validates one mode and writes it atomically; `_last_run` reads the newest `result.json` into planned vs actual | `tests/test_agent_plan.py`, `tests/test_tasktree_roles_routing_ui.py` |
| `gui/frontend/agent-plan-panel.js` | Settings → Agents editor, Task Tree lead/helper role slots with swap/reassign, per-role provider/model route preview, and the read-only Last run card | `tests/test_agent_plan.py`, `tests/test_tasktree_roles_routing_ui.py` |
| `gui/backend/providers_routes.py`, `gui/frontend/settings-page.js` | harness route rows plus Task Tree team/role column and link to Settings → Agents | `tests/test_provider_harness_routes.py`, `tests/test_tasktree_roles_routing_ui.py` |
| `adverge/config/write.py`, `adverge/runner/engine.py` | temp-file/fsync/`os.replace` mode write; frozen `agent_plan` + `agent_attempts` in `result.json` | `tests/test_agent_plan.py` |

The live surface is recorded in `docs/AGENT_PLAN.md`; the narrative editions
name the same editor, the read-only card and the missing-plan state.

## 4. What is a fixture and what is product — plainly

- **Product** (ships, imported, tested): `adverge/**` package modules,
  `peerforge/**` CLI, `gui/backend/**` + `gui/frontend/**` console,
  `native-gui/**` window/native shell, `scripts/**` operators' tools,
  `packaging/**`, `tests/**`.
- **Harness** (executed as evidence, never imported): every `test_*.py`,
  `*.js`, `*.css` fixture beside the harnesses in the `part*_refimpl/` trees.
  Several of these load the *real* product files (`gui/frontend/*.js`) from the
  checkout; where a local copy exists it wins, which is why a local copy is
  marked a snapshot when it differs.
- **Not adopted**: `design/specs/audits/mlr_v6_refimpl/pf-spec/` (the std-only
  Rust prototype) and the `*.patch` files beside it. The patches record fixes
  that landed by hand; the prototype is kept only so its benchmark claim can be
  re-run.
- **Superseded**: most of `part314_refimpl/`'s wave1–wave7 modules. They share
  names with product modules in 12 cases but are design-era snapshots; treat the
  product module as the source of truth and the wave file as dated evidence.

## 5. How to run the evidence

Each tree documents its own command in its file header or README. The two needed
for this repository's gates:

```bash
node design/specs/audits/part341_refimpl/console_density_test.js
node design/specs/audits/part340_refimpl/panel_dom_test.js
node design/specs/audits/part347_refimpl/inspector_test.js
node design/specs/audits/part348_refimpl/workbench_test.js
node design/specs/audits/part413_refimpl/panel_dom_test.js .
python3 design/specs/audits/part414_refimpl/test_hardening.py .
python3 design/specs/audits/part422_refimpl/test_identity.py .
node design/specs/audits/part424_refimpl/sources_identity_test.js .
python3 design/specs/audits/part427_refimpl/test_retention.py .
python3 scripts/poc_map_audit.py
python3 design/specs/audits/conformance_v99.py design/specs/adverge_research_creation_plan_v9.10-spec.md
python3 design/specs/audits/spec_lint_v992.py design/specs/adverge_research_creation_plan_v9.10-spec.md
```

The fixture harnesses are deliberately outside pytest's `testpaths` (see
`pytest.ini`): several call `sys.exit` at import time. The product-suite tests
listed in the last column are the ones `python3 -m pytest -q` runs.

## 6. Honest limits

- A harness passing does not prove the browser renders correctly: most JS
  harnesses use a hand-written DOM stub. The browser is checked by the QA
  evidence under `docs/qa/`, not by these files.
- `part320_refimpl/test_live_prompts.py --run` spends real model calls; the
  default run asserts only the adapter contract and a recorded measurement.
- A tree marked **F** (historical fixture) is evidence of a decision or a
  measurement at a point in time. It is not a second declaration of the product
  and must not be edited to change behaviour.

## Runtime surface and key security (2026-12)

The live runtime surface (`adverge/orchestration/runtime.py`, event replay, GUI chip) and the secured key store + audit are product code, documented in `docs/ARCHITECTURE.md` and `docs/KEY_SECURITY.md`; diagrams in `docs/diagrams/`. The product tree is the POC; no new `*_refimpl/` tree is added.
