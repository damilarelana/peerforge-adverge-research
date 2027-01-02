# Next session plan — P2/P3 in the trio, the Magnitude lessons, P4/P6

**Status: steps 1–8 executed (2026-12-07, three passes).** P2/P3 is in **all
five** repositories, every loopback audit is recorded, P6 is closed with a
measured long-context run (threshold 0.70, first spill at 70.7% vs 85.0%, 14.3
points of headroom kept), and P4 is now a **derivation**: `$/M` is computed from
`$/h ÷ (tokens/s × 0.0036)` with a required basis and provenance, so a supplied
`$/M` is refused and a `$0/h` row must declare `marginal-energy`. `--validate`,
`--probe URL MODEL` and `--template` ship in all five. The non-P gaps are closed
too: the bind gate, both staged seeds, study's Jest cases and timed modes,
coding's engine-readiness message and register conflict, and the three trio GUI
matrices — every page, the Connections surface, a driven upload and a run
started from the UI, each gated by a route-coverage test.

What remained after step 8 — P4's per-tier `$/h`, coding's surface dialogs and a
UI-started run — closed on 2026-12-08. P4's six rows are transcribed from
`hanxiao/low-budget-high-performance` `catalog.json` @ `1a9add0` into
`adverge/hardware_recipe_table.json` in all five; `--validate` is green, the
derived value carries `"unit": "output-token"`, and `--run-cost` prices a ledger.
Coding drove its dialogs and a live `swarm_solo` run from the UI (`b93ed12b…`,
718/914 tokens, real final, 1/2 checks). `docs/OPEN_GAPS.md` §142.8 explains
what the P4 number is and is not; §142.9 is the six-row table. P5 alone remains
deferred by its own condition.
Date: 2026-12-07. This is the canonical cross-repo brief; each repository has a
short slice under its own `docs/plans/2026-12-07-p2-p6-and-trio-port.md`.

### Final state (2026-12-08)

Every step above is closed except **P5**, which stays deferred by its own
condition (research has not trained a model). After the last pass the five
consoles gained the light theme (supervisor, job-search, study), every console
has a final-output reader, and the packages are research `v9.10.79`, coding
`v9.10.63`, supervisor `v0.1.53`, job-search `v0.2.55`, study `v1.5.63` — built,
not installed. Final suites: research 3388/4, coding 2166/20, supervisor
6752/7/28 xfail, job-search 3514/7, study 1363/1 + 109 Vitest. The native Tk/GTK
frames keep their own palette; job-search's reading vs control layout is a
deliberate two-surface design.

## 1. Goal

Finish the Magnitude-derived improvements across **all five** repositories, not
just the two where the first implementation was cheapest. The earlier shared
work (the `promoted`/self-healing chain, the tasks root, `--task`, and the
Magnitude engine row) is already in all five and must not be reopened.

The remaining work is:

| item | research | coding | job-search | supervisor | study |
|---|---|---|---|---|---|
| **P1** Magnitude engine | done | done | done | done | done |
| **P2** OpenAI-compatible shim | done | done | **done** | **done** | **done** |
| **P3** Connections surface | done | done | **done** | **done** | **done** |
| loopback key UX | **audited** | **audited** | **audited** | **audited** | **audited** |
| **P4** hardware envelope | **closed** (contract + six rows) | **closed** (contract + six rows) | **closed** (contract + six rows) | **closed** (contract + six rows) | **closed** (contract + six rows) |
| **P5** trainer contract | deferred | n/a | n/a | n/a | n/a |
| **P6** KV/context measurement | **done** (measured; see §142.3) | n/a | n/a | n/a | n/a |

The trio ports landed as job-search `b7b5eb2` (v0.2.50), supervisor `601a54b`
(v0.1.46) and study `e3758f9c` (v1.5.54). Each repository's slice records its
own evidence; the loopback row is in each `docs/OPEN_GAPS.md` under
*Loopback key UX*.

### What each port had to decide, and why the answers differ

| repository | the seam | the one divergence |
|---|---|---|
| job-search | `gui/connections.py` + four handlers in `scripts/wiki_server.py`; the catalogue is saved records **plus** the providers `config/default.yaml` declares, because a fresh install has no records at all | the harness row shows a **binding**, not a command: there is no `agents.yaml` here, so the page must not guess a flag |
| supervisor | `scripts/connections.py` + `RecordProvider`; `_auth_ok` now accepts the same `PF_AUTH_TOKEN` as **Bearer**, because an OpenAI client cannot send Basic | none on the envelope; the auth scheme is shared, not doubled |
| study | Express stays **transport only**: the bridge (`scripts/adverge_gui_api.py`) owns the catalogue and the envelope | `model` names a **provider**, not a model — `LLMProvider.generate` takes no model argument. Recorded as `DIVERGENT` on the page and in the register |

P5 stays deferred by the source note’s own condition: it starts only when
research actually trains a model. P4's **data** is no longer blocked: the
external `low-budget-high-performance` table is public, and its six language
rows (T4, L4, RTX PRO 6000 ×¼/×½/×1, A100) were transcribed with the catalog
commit and measured dates. The table ships at
`adverge/hardware_recipe_table.json`; `--validate` is green in all five.

## 2. The P2/P3 contract (same in every repo)

These are the routes and behaviours research and coding already ship. A trio
port is correct only when it matches this contract.

### Routes

| route | method | behaviour |
|---|---|---|
| `/api/v3/models` | GET | OpenAI `{"object":"list","data":[{id,object:"model",owned_by,…}]}` from the repo’s provider records |
| `/api/v3/chat/completions` | POST | OpenAI `chat.completion`; `model` resolves exact id, default, or `provider/model`; upstream errors become an `error` envelope |
| `/api/v3/connections` | GET | the page read: shim paths, harness rows, models, config paths; **no key value** |

A shim call is a **direct model call**, not an AC run. It must not write a chain
or claim a gate ran. Usage keys must be normalised to
`prompt_tokens`/`completion_tokens`/`total_tokens`; providers that publish
`input_tokens`/`output_tokens` must not leak that shape to an OpenAI client.

### Auth and the loopback lesson

- The shim must not be reachable unauthenticated from a non-loopback bind.
- A loopback browser session should work without a hand-copied key, as the
  coding console’s session cookie does.
- “Any API key works” is a loopback convenience, not a remote rule. Record what
  each console actually enforces; do not weaken a remote case to match it.
- Neither `/api/v3/models` nor `/api/v3/connections` may return a key value.

### Connections surface

One screen per repo, or a recorded `DIVERGENT` decision naming that console’s
boundary API. It shows:

1. the shim base URL and the two routes;
2. one model dropdown from `/api/v3/models`;
3. each harness’s **declared** command from `agents.yaml` (never a guessed flag),
   with a copy control;
4. the provider/config/agents paths, disclosed behind a details control;
5. a plain sentence that this is a direct model call, not an AC run.

### Tests every port needs

- model list shape and no key value;
- completion envelope and usage normalisation;
- unknown model → 404/`model_not_found`;
- empty/bad messages → 400;
- upstream failure → the mapped error envelope;
- auth: missing key/non-loopback refused;
- the Connections read has no key value;
- the route is registered and the surface renders (or the DIVERGENT record is
  present).

## 3. Work order

### Step 0 — resume

    cd development/code
    python3 -m pytest -q
    python3 scripts/control_plane_manifest.py --check
    git -C .. status --porcelain

Read `AGENTS.md`, this file, `docs/OPEN_GAPS.md`, `docs/handoffs/HANDOFF.md`.
Do not run pytest from the checkout root.

### Step 1 — job-search (start here)

Seams: `scripts/wiki_server.py` (the console/serve path), `src/llm_manager.py`
(the direct completion path), `adverge/routing/provider_store.py` (records), and
`gui/assets` / the native shell for the surface.

- add the three routes to the server that actually serves the console;
- use the existing provider records and the LLM manager, not a second client;
- add a Connections page/panel in the job-search console (or record a DIVERGENT
  reason naming its boundary API);
- tests: a new `tests/test_connections_shim.py` in the same style as research’s
  `tests/test_connections_routes.py`;
- docs: README, `docs/OPEN_GAPS.md`, `docs/handoffs/HANDOFF.md`;
- package after QA.

### Step 2 — supervisor-prep

Seams: the GUI server (the process that serves `gui/frontend` and
`scripts/wiki_server.py`), `scripts/llm_provider.py`, and
`adverge/routing/provider_store.py`.

- same three routes and the same envelope;
- the Connections surface goes on the existing Settings/Providers route, not a
  new top-level page, if the shell’s surface cap is in force;
- keep the existing `test_execute_prompt_extended.py` sequential-header test
  green; the shim is a separate path;
- tests, docs, package.

### Step 3 — study-prep (hardest; do last)

Seams: the Node/Express server under `server/src` (it already owns `/api/v3`)
and the Python provider/LLM path (`scripts/llm_provider.py`, `adverge/`).

- decide one seam: an Express route that proxies to the Python provider path, or
  a Python route served beside the Node server. Do not duplicate provider
  records in two places;
- the React client gets a Connections surface, or a DIVERGENT record naming the
  Node API boundary;
- tests: the Express route and the completion envelope, including auth;
- docs, package.

### Step 4 — loopback key UX audit (all five)

For each console, record:

- what a loopback browser gets (session cookie, no key, or key required);
- what a non-loopback bind gets (refused, or explicitly opted in);
- whether a wrong/absent key on loopback blocks a read or a write;
- the exact file/route that enforces it.

Apply the Magnitude lesson only where it does not weaken the remote case:
loopback same-origin session or an explicit local key; non-loopback stays
refused or authenticated.

### Step 5 — P4 hardware envelope (executed: contract + derivation)

The reference names the tiers (T4 16 GB, L4 24 GB, RTX PRO 6000 ×1/×2/×4 24/48/96
GB, A100 40 GB) but the per-tier strongest-model, quantization, $/h and $/M rows
live outside this workspace. Do **not** invent them.

- if the recipe table is available: add a resolver module plus a fixture test per
  tier and the wasteful-provision refusal;
- if it is not: implement the contract with an explicit “no recipe table” refusal
  and a fixture test, and record the data dependency;
- do not claim a measured $/M without a measured row.

### Step 6 — P6 KV/context measurement (research)

Design first: spill threshold, block size, per-tier counters, and the run that
reports what spilled and where. The gate is a long-context run that reports the
three counters; without that run, P6 stays design.

### Step 7 — the non-P open items

These are already in the registers and must not be lost behind the P* work:

- full per-page GUI matrix in job-search, supervisor-prep and study-prep
  (research and coding have upload + composer evidence);
- study’s `swarm_sidekick` and `swarm_convergence` exceed the 420 s bound under
  local-first routing;
- supervisor’s `test_cache_prevents_repeat_calls` order-dependent flake;
- coding’s console `Engine offline` state while the CLI has live providers.

### Step 8 — P4 derivation (executed 2026-12-07)

`$/M` was a supplied field; it is now computed from the inputs, so a price and
its arithmetic cannot disagree. A row carries `strongest_model`, `quantization`,
`usd_per_hour` with a **basis** (`rental` / `amortized` / `marginal-energy`) and a
**source**, `observed_at`, and a measured `tokens_per_second`. Refused: a
self-supplied `$/M`; a `$0/h` row without `marginal-energy`; any row without
throughput. Shipped: `--validate` (names the tier and field), `--probe URL MODEL`
(measures tokens/s; no estimate), `--template`, `--run-cost`. 29 tests per repo (was 23). The six reference rows ship in `adverge/hardware_recipe_table.json`.
Cloud model prices are read from the model list where published (research
`parse_models`; job-search `_usd_per_million`, which also fixed a 10^6 unit
error). See `docs/OPEN_GAPS.md` §142.8 before quoting a `$/M`.

## 4. Order and gates

1. job-search shim + Connections + tests + docs + package.
2. supervisor shim + Connections + tests + docs + package.
3. study shim + Connections + tests + docs + package.
4. loopback audit, one row per repo.
5. P4 resolver **and the six-row table**; executed 2026-12-08 (see §142.9).
6. P6 measurement design + run.
7. non-P gaps, full suites, packages.

A repo is done only when: suite green, trust `--check` PASS, tree clean, docs +
OPEN_GAPS + HANDOFF updated, package rebuilt and checksum-verified.

## 5. Do not

- reopen P1 or the promoted/self-healing chain;
- edit a specification-fenced fixture; run it from a scratch root;
- add a fifth root or an unlisted root-level file;
- add a coding frontend file beyond its 33-file closed inventory;
- invent P4 rows or a P6 measurement;
- let the shim bypass auth, the provider seam, or the AC gates.
