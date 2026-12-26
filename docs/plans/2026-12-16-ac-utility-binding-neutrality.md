# AC utility & binding-neutral model-call plan (2026-12-16)

**Status:** complete (2026-12-16/17); core retrieval routing, utility controls, matrix seeding, config defaults, installed package and GUI verification closed.
**Repo:** peerforge-adverge-research.
**Scope:** all model-call sites, synthesis/panel routing, and the `AC for utilities` path.

## Goal

Make every model call resolve through the operator binding seam:

`AC mode -> mode pool/roles -> harness -> harness_mappings.json -> provider record + model`

DeepSeek must remain one valid binding, not a workflow assumption. The current
all-harnesses-to-`deepseek/deepseek-flash` mapping is valid and must not be
rewritten here. The workflow behaves like a bank customer: it does not inspect
which provider supplied the result. When no route exists it reports
`route_unavailable`/`harness_unavailable`; it does not silently choose a vendor.

## Non-goals

- Do not change the operator's current mappings, provider records, or keys.
- Do not remove DeepSeek from the provider catalog, docs, or examples.
- Keep retrieval search/fetch adapters (`deepseek_search`/`deepseek_fetch`)
  separate from LLM model routing; a vendor-neutral search/fetch layer is a
  separate future decision.
- Do not add workspace-only paths to public docs or change publication rules.

## Target semantics

- **Main workflow stages:** effective mode = stage override else selected global
  AC mode.
- **Utility stages, toggle OFF:** `swarm_solo` = one harness-mapped call through
  the mode's preferred/pool harness, not a raw provider fallback.
- **Utility stages, toggle ON:** effective mode = `utility_modes` override, else
  stage override, else selected global AC mode; the selected mode's
  pool/roles and harness mappings determine executors.
- **Diversity/judging:** compare resolved provider/model/harness identities, not
  literal model strings; record `temperature_only` or unavailable explicitly.
- Every model-call site is registered; an unregistered call is a test failure.

## Current audit (research)

- `gui/frontend/ask-composer.js` and `gui/backend/ask_routes.py` already carry
  `ac_scope.utility` + `utility_modes`; `adverge/retrieval/request.py` validates
  them; `adverge/retrieval/loop.py::stage_plan` resolves `synthesis` and
  `entailment_judge`; `adverge/retrieval/ac.py` resolves panels and utility
  roles.
- However `ac.UTILITY_CALLS` registers only `entailment_judge`. Other model
  calls (e.g. `formalise`/`autosim` and any future retrieval synthesis helper)
  are outside the utility registry and can bypass the selected mode/utility
  scope.
- `adverge/retrieval/synthesize.py::_route` selects the first enabled harness
  mapping (or `retrieval.synthesis.provider_id`) rather than resolving the
  selected mode's role/harness; `ac.py` panels resolve provider records from
  the store, not directly from the mode's harness mapping. Both must share one
  binding-neutral resolver.
- `adverge/config.json` `agent_matrix` sets every harness to `"llm":
  "deepseek"`; `adverge/autosim_client.py`/`autosim_service.py` have DeepSeek
  defaults; `adverge/formalise.py` has `DeepSeekComposer` as a default. These
  are workflow/default assumptions to make configurable, not catalog changes.
- `adverge/routing/provider_store.py` already owns `harness_mappings.json`,
  `load_mappings`, provider records, `effective_records`, and
  `resolve_agent_key`; reuse it as the only provider/model seam.
- `adverge/retrieval/decision_models.py` uses local decision models for query
  understanding; keep this deterministic gate layer separate from AC routing.

## Surgical implementation steps

1. **Unify mode/harness resolution:** add one resolver shared by
   `retrieval/stage_modes.py`, `retrieval/ac.py`, `synthesize.py`, and any
   panel caller: effective mode + role -> harness list/role -> provider_store
   mapping -> `{harness, provider_id, model}`. Return named reasons for
   disabled/unmapped/missing-key routes.
2. **Expand utility registry:** register every LLM model-call site that is
   outside the main workflow (retrieval judge, formalise, autosim where it is a
   model call, any helper/synthesis utility) with `UTILITY_CALLS` and
   `utility_modes` validation; update UI tooltip and validation.
3. **Route through mappings:** make synthesis/panel/judge routes use the
   selected mode's harness plan and mappings rather than provider-record order
   or `provider_id` config alone. Preserve operator explicit route overrides if
   configured, but resolve them through the same resolver.
4. **Clean vendor defaults:** replace `agent_matrix.llm = deepseek`,
   `formalise` default composer, and `autosim` defaults with
   configuration/provider-store-driven values; keep DeepSeek as a catalog
   provider and documented example. Do not touch operator state.
5. **Tests:** extend existing `request`/`ac`/`stage_modes`/UI tests with
   binding-neutral fixtures; ensure utility toggle has real routing effects for
   every registered utility.

## Acceptance matrix

- Bind harnesses to fake/alternate providers/models; with no
  `DEEPSEEK_API_KEY`, synthesis panel, entailment judge, and utility calls
  complete and record fake routes; zero DeepSeek calls.
- Mixed-provider harness mappings: panel/judge roles resolve correctly and
  diversity is recorded from resolved identities (`model`/`provider`/
  `temperature_only`).
- Utility OFF: registered utilities run `swarm_solo` through mapped harness.
  Utility ON: each uses selected mode or `utility_modes` through mapped pool.
- Unmapped/disabled harness: explicit reason recorded, no vendor fallback.
- Static scan: no vendor/model literals in workflow logic outside provider
  catalog/records/docs/tests.
- Existing full suite and research spec/doc gates green.

## Verification

From `development/code`:

```bash
python3 -m pytest -q
git diff --check
```

Before edits record the current full-suite result; after edits the full suite
and research spec/doc gates must be green. Keep `git status --porcelain` clean
after commit.

## Constraints

- Operator bindings/keys stay in private state directories; never commit them.
- Public docs stay code-root-relative; internal plans/handoffs remain under
  `development/code/docs/`.
- Search/fetch vendor adapters are not changed in this slice.

## Resume

Implementation is complete. Read `docs/handoffs/HANDOFF.md` and `docs/OPEN_GAPS.md` for current state; only follow-up defects would reopen this plan.

## Implementation (2026-12-16)

- Core resolver: `adverge/retrieval/routing.py`; wired into `synthesize.py`, `entailment.py`, and `ac.py` (panels, judge routes, explicit provider override, named failures).
- Utility registry: `formalise` and `autosim` added to `ac.UTILITY_CALLS` and `retrieval/stage_modes.py`; validation and console utility tooltip updated.
- Binding-neutral defaults: `formalise.BoundComposer`; `autosim_client.resolve_agent`/`autosim_service.default_agent`; `adverge/config.json` matrix cells no longer name a vendor llm.
- Tests: `tests/test_retrieval_binding_routing.py` plus updated AutoSim/formalise tests; generated user-guide/man/PDF refreshed.

Residual follow-up (closed 2026-12-16/17):
- AutoSim system unit and `config/autosim_runtime.json` vendor pin removed; unit resolves service-user state plus optional override env.
- Live utility controls added for all registered utility calls in the Ask composer; overrides travel in `utility_modes`.
- Matrix seeding added at `POST /api/v3/agents/matrix/seed` as an explicit operator action.
- Final verification: full suite **3,772 passed, 5 skipped**; spec complete copy and archive synced; installed `peerforge-adverge 9.10.118` matches checkout and GUI verified.
- **Post-plan follow-on (2026-12-20):** SGF-inspired long-context field stack (`adverge/runner/context_field.py`, optional `context_plan` hooks, `context_field` config) added across the product family; see `docs/OPEN_GAPS.md` and `docs/handoffs/HANDOFF.md`. This plan remains complete.
