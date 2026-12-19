# Strata lessons — what PeerForge should adopt without breaking what works

**Date:** 2026-11-21 · **Status:** analysis + one additive implementation wave (see §9)
**Subject:** the Strata repo at `/tmp/strata` (shallow public clone, `HEAD` `6e38f58`,
commit message "hy4flash: Tree-8 CUDA graphs, k2_vnni 1.5x speedup, 8-thread hybrid prefill &
full vcache"). No clone was needed; the checkout was already present.
**Scope:** what Strata's documentation says about its engine, server, terminal and desktop,
and which parts of that architecture PeerForge should copy, adapt or leave alone. **This is not
a code review of Strata and not a port plan for its C++/CUDA engine.**

Citation convention: Strata citations use its own tree (`docs/...`, `app/...`, `terminal/...`,
`tools/...`) and are relative to `/tmp/strata`; `file:line` is the line in that checkout.
`adverge/...`, `gui/...`, `peerforge/...`, `tests/...`, `docs/providers.md` and `docs/qa/...` mean
this repository. The sibling-repo table (§10) names paths relative to the repo in that row.
Where a claim comes from code rather than prose the file is named without a line when it is a
single TSX module. **Unverified** marks something a doc does not pin down; it is not silently
upgraded to fact.

## 1. What Strata is (and is not)

Strata is a local **inference engine and serving stack** for one large mixture-of-experts model
on consumer hardware: a C++/CUDA/HIP engine, a Python HTTP server that speaks OpenAI-compatible
and Messages-protocol APIs (protocol names, not vendors), a terminal CLI/TUI and a Tauri desktop app. It is not an orchestration system:
there is no multi-agent scheduler, no research loop and no harness routing. That matters because
the interesting lessons for PeerForge are about **operational truth** (what is running, what is
it doing, what did you actually measure) — not about how to run a model.

The docs read for this analysis:

| File | What it establishes |
|---|---|
| `docs/README.md`, `docs/HOW_IT_WORKS.md` | the memory-tier story and the "guess then check" story in operator language |
| `docs/DETAILS.md` (1,745 lines) | the technical reference: memory modes, API surface, metrics, load/unload, web page, chat previews |
| `docs/BATCHING.md` (783 lines) | slots, groups, admission, queue and cancellation semantics |
| `docs/TERMINAL.md`, `docs/TERMINAL_TELEMETRY_FIELDS.md` | CLI verbs, the TUI, the versioned `/v1/telemetry` contract, read-only credentials |
| `docs/MANAGEMENT_PROTOCOL.md` | the owner-local management bridge, plan/execute semantics |
| `docs/CLOSING.md` | who owns the engine process and how every exit path ends it |
| `docs/DEVELOPER_INTEGRATION_HANDOFF.md` | the historical design intent, including the six-view TUI and the single lifecycle authority |
| `docs/SAFETY.md`, `docs/VRAM_ELASTIC.md`, `docs/DISJOINT_EXPERT_CACHE.md` | key handling, VRAM contracts and the expert-cache ownership guard |
| `app/host/src/components/ArtifactCard.tsx`, `ArtifactPanel.tsx`, `ChatModelPicker.tsx` | desktop chat model picker and artifact preview |
| `docs/media/how-it-works.svg`, `docs/paper/tiers.svg` | the diagrams the prose describes |

## 2. VRAM/RAM/SSD split and expert caching

**What Strata does.** The model's 24,576 experts are treated as a tiered cache, not a blob:
the GPU holds attention/mixers, routers, the KV working set and an adaptive **expert cache**; RAM
holds every expert, pinned, computed in place by the CPU on a miss; the SSD holds a large n-gram
lookup table read a few rows at a time (`docs/HOW_IT_WORKS.md:10-31`; the same split in technical
terms at `docs/DETAILS.md:1473-1496`; the diagram is `docs/media/how-it-works.svg` and
`docs/paper/tiers.svg`). The number that makes it legible is explicit: "every extra GB holds
about 700 more experts, and every expert on the GPU is one the CPU does not have to compute"
(`docs/HOW_IT_WORKS.md:25-26`, repeated at `docs/DETAILS.md:84-87`).

The variants are named and chosen by setup, not hidden in code: KV in int8/q4_0/k8v4, KV
streaming from RAM, mapped/resident/low-RAM-budget modes (`docs/DETAILS.md:244-301`). The tier
costs are measurable: `/metrics` lists per-tier blob counts, file reads and hit rate
(`docs/DETAILS.md:353-362`), and the expert cache is deliberately a **budget** checked against
free VRAM rather than a claim (`docs/DETAILS.md:439-449`). The two-GPU duplicate-slot guard is
opt-in and validated with a named experiment (`docs/DISJOINT_EXPERT_CACHE.md:3-19`), and VRAM
elasticity is an explicit resize contract with a JSON status (`docs/VRAM_ELASTIC.md:1-14`,
`docs/DETAILS.md:425-430`).

**What PeerForge should adopt.** The *representation*, not the engine. When PeerForge shows a
local engine's health, it must show what the engine reports per tier and never derive tier facts
it cannot observe. PeerForge should never estimate VRAM from a model file size, never claim an
expert is "cached", and never label CPU work as GPU utilization. This is the same honesty rule
already used by the provider discovery report shipped in this wave: an unread field is `None`,
not `0` (`docs/providers.md`, "Local engine discovery").

**Not applicable:** implementing expert caching, KV quantization, a file tier or measured
throughput is Strata's engine work. PeerForge's job is to route work and record evidence; a
second engine would be a second product.

**Safe additive now:** keep discovery's telemetry object as the only place engine facts enter
the console, and keep the fields optional. **Needs design:** if a later Part wants a per-run
memory budget, it must define which facts are measured (bytes from the engine) vs. configured
(model file size) before any number is shown.

## 3. OpenAI-compatible serving, `/metrics` and `/v1/telemetry`

**What Strata does.** The server exposes OpenAI Chat Completions, the Messages protocol and OpenAI
Responses, plus model/health/props/slots endpoints, with the full API table in
`docs/DETAILS.md:462-479`. The metrics surface is deliberately dual: a JSON `/metrics` for the
Monitor ("Everything the Monitor tab shows", `docs/DETAILS.md:475`), Prometheus with vLLM's
metric names on `Accept: text/plain` (`docs/DETAILS.md:476`, `488-494`), and llama-server's
names on `/metrics/prometheus` (`docs/DETAILS.md:477`). `/v1/status` and `/health` answer
load state; `/v1/models` answers only the loaded model (`docs/DETAILS.md:415-423`,
`docs/DETAILS.md:495-498`).

The TUI's read contract is a **versioned, bounded, honest** schema: `GET /v1/telemetry`
(schema v1) is built by the server from metrics/status/scheduler/engine samples, the client
validates and bounds it, `--` or JSON `null` means unavailable, zero is used only when a source
reports zero, and the client accepts at most 2 MiB/16 devices/64 slots/50+50 requests/32 events/
16 stages (`docs/TERMINAL_TELEMETRY_FIELDS.md:3-5`). `quality.telemetry = unavailable` means
only `/v1/status` was reachable and live work stays null — never manufactured
(`docs/TERMINAL_TELEMETRY_FIELDS.md:41`). The fallback ladder is explicit: `/v1/telemetry` 404 →
legacy `/metrics` + `/v1/status` adapter → status-only, and it "never manufactures active
request correlation, batch rows, stage spans, admission counters or four per-card readings"
(`docs/TERMINAL_TELEMETRY_FIELDS.md:43`).

**What PeerForge should adopt.**

1. **A read route that is a snapshot, not a promise.** Bounded reads with a hard byte cap and a
   `null`-means-unavailable convention. The new discovery report follows this: 256 KiB per
   response, 100 model ids, `reason` on every unavailable object (`docs/providers.md`).
2. **A second, richer telemetry adapter later**, not now: a Strata `/v1/telemetry` consumer
   would need a spec Part because the schema is versioned and the values carry units/quality
   flags. The discovery route deliberately reads the smaller, stable `/metrics` JSON plus
   `/v1/status`, and keeps `/v1/telemetry` out of scope until the contract is written down.
3. **Do not re-implement the engine's metrics reader.** `TERMINAL_TELEMETRY_FIELDS.md:41-43`
   documents that a bounded client must discard unknown/oversized fields; a PeerForge copy that
   re-derived rates would create two answers to one question.

**Risk:** `/metrics` JSON key names are shown in the docs as examples (`live_tok_s`,
`ram_used_bytes`, `gpu_util`; `docs/DETAILS.md:488-494`) but the full JSON schema is not
published as a versioned contract. The discovery module therefore treats the four telemetry
fields as best-effort and leaves them `None` when the keys are absent. That is honest but it
means a telemetry panel must not be built on field names alone — it needs the schema Part.

## 4. Single lifecycle authority and the owner-local management API

**What Strata does.** There is exactly one process that owns an engine instance and every
surface is a client of it. The management contract is a one-shot owner-local JSON IPC, not an
HTTP management API: one JSON object on stdin, one on stdout, a 64 KiB input cap, no inference
or monitor key accepted (`docs/MANAGEMENT_PROTOCOL.md:1-5`). Every mutating operation has a
plan/execute pair, a schema version, exact `params` keys, preconditions
(`if_profile_revision`, `if_source_sha256`, `if_owner_id`, `if_instance_id`), a journal record,
progress events and an uncertain-outcome rule (`docs/MANAGEMENT_PROTOCOL.md:7` and the action
table). The stated invariant is one sentence: "There is one lifecycle authority per runtime
instance. Every operation has an instance/profile ID, owner, plan, progress events, result,
cancellation policy and audit record. The UI and CLI are clients of that authority; neither
builds a second installer or calls arbitrary shell strings from a browser request"
(`docs/DEVELOPER_INTEGRATION_HANDOFF.md:62`).

Ownership is also the *exit* story: a background service is a deliberate choice with a recorded
owner host whose child is stopped by drain/kill/reap, and the doc enumerates each crash path
(`docs/CLOSING.md:13-19`, `docs/CLOSING.md:37-53`). A browser route may only ask for a reviewed
plan; Python rechecks the preconditions before the owner drains
(`docs/DEVELOPER_INTEGRATION_HANDOFF.md:62`).

**What PeerForge should adopt.** The principle: **one owner per engine, and read routes never
become control routes by accident.** This wave implements exactly the read half — discovery is a
snapshot, starts nothing, writes nothing, and the CLI and the console call the same module, so
they cannot disagree (`local_discovery.py`; `gui/backend/providers_routes.py`). That mirrors
Strata's "UI and CLI are clients of one contract" without importing its lifecycle machinery.

**What PeerForge already has, and should keep.** A local-engine adapter that is disabled by
default, never downloads an installer, and reports unavailable instead of pretending
(`adverge/local/local_engine.py:6-15`, `:40-44`: "no installer is bundled and none is fetched
over the network"). This is the same posture as Strata's "no auto-install" but without the
engine.

**Needs a spec Part/design before adopting further:** any PeerForge action that starts, stops or
restarts a local engine. The design would need ownership (which process owns the child), a plan/
execute split with pinned instance IDs, a journal, a drain contract, and a rule for two
PeerForge surfaces (console + CLI) acting at once. Target files would be
`adverge/local/local_engine.py` (lifecycle owner), a new `adverge/local/runtime_host.py`, a
config validator block, and `gui/backend/providers_routes.py` returning a 409 unless a reviewed
plan matches. Tests: a fake-engine lifecycle matrix like Strata's
`terminal/tests/terminal/lifecycle_matrix.py` (`docs/CLOSING.md:73-75`), plus refusal tests for
stale instance IDs.

**Explicitly not safe yet:** adding a `POST /providers/{id}/start` next to the read route.
Reasons: (a) it would make the console a process launcher, which the loopback-only Origin policy
is not an authentication boundary for; (b) two sibling apps on one machine can both own a GPU;
(c) without the plan/journal the operator cannot tell who started what. The read route is safe
because a probe cannot leave state behind.

## 5. Queue, batching and cancellation

**What Strata does.** Slots and groups are first-class, with requested vs effective concurrency
reported (`docs/BATCHING.md:15-99`; `GET /v1/status` reports `concurrency.serving` at
`docs/BATCHING.md:97`). Admission is bounded by an optional cap: at most effective slots +
`max_queue` calls are reserved; excess calls get HTTP 429 `admission_full` with `Retry-After`
before SSE headers; a queue deadline returns 429 `queue_wait_timeout`; the deadline stops when
the engine accepts the first prompt and does not interrupt generation
(`docs/TERMINAL.md:243`). Telemetry carries the cap, rejections, deadlines, timeouts, oldest
wait and observed client-disconnect cancellations (`docs/TERMINAL_TELEMETRY_FIELDS.md:5`). A disconnected client stops its slot while the others
continue (`docs/BATCHING.md:196`). Cancellation has its own explicit test suites for active,
queued and partial-prefill cases, checking companion completion, settled resources and recovery
(`docs/TERMINAL.md:163`). Load/unload is refused with 409 while a request is active
(`docs/DETAILS.md:415-423`).

**What PeerForge should adopt.** The *vocabulary* and the refusal style, not the batch engine:
a run admission contract with a cap, a bounded wait, an explicit refusal code, and a cancel that
says what it did and did not stop. PeerForge's research loop already has a queue/stop surface in
the CLI and console; a Part could add `max_queue`/`queue_timeout`-style bounds to the agent
runner and a 429-like refusal in the ask route. That is design work: which process owns the
queue, what a cancelled run leaves in `tasks/<id>`, and how a cancelled cell is recorded.

**Not applicable:** batched prompt decoding, slot/group pipeline batching and MTP speculation
are engine mechanics.

## 6. The monitor TUI: six views, one screen, honest gaps

**What Strata does.** The historical design is a six-view TUI (`docs/DEVELOPER_INTEGRATION_HANDOFF.md:15`:
"Versioned `/v1/telemetry` and optional six-view TUI"; `:17` "six-panel Monitor") built around
one YASD-inspired Overview that fits Serving, Performance, Batching/Parallel, four GPU histories,
Requests and Activity at 80+ columns (`docs/DEVELOPER_INTEGRATION_HANDOFF.md:167`). The shipped
terminal doc is more precise and slightly newer: "The interactive monitor has seven views:
Overview, Serving, Requests, Engine, Hardware, Logs and Connect" (`docs/TERMINAL.md:249`) — the
extra view is the connection/setup page, not a seventh dashboard. So the honest reading is
**six operational panels plus a Connect view**; a report that says "six views" without saying
which six is quoting the historical handoff.

The interaction contract is short and concrete: `1`–`7` or Left/Right to switch, Tab in Serving
to cycle Devices/Requests/Groups at wide and compact widths, `/` to filter, Up/Down/PageUp/
PageDown/Home/End to move, Enter for read-only detail, Space to freeze, `r` refresh, `t` theme,
`?`/F1 help, `q` detach; the filter is capped at 80 chars and stripped of terminal controls and
bidi formatters; selected rows stay attached to their reported ID across polls; restart clears
selection (`docs/TERMINAL.md:249`). It never starts or stops the server. The connection state is
its own vocabulary: `CONNECTING`, `STALE`, `DISCONNECTED`, `AUTH REQUIRED`, `INCOMPATIBLE`,
`NO TELEMETRY`, with cached values replacing by `--` and automatic retry only for transport
failures (`docs/TERMINAL.md:253`). Stale is stated in words, not painted as fresh.

**What PeerForge should adopt.** The honesty rules, and the keyboard-first density. The research
console has a command palette and a status strip but no TUI (`docs/providers.md`: "TUI — this
build has none"). Adopting the TUI itself would add a Textual dependency and a second renderer;
that is a design decision, not an additive now.

**Safe additive now (not done in this wave, small):** the console could add a keyboard shortcut
and a status chip for local-engine discovery:
`gui/frontend/palette.js` (shortcut entry), `gui/frontend/shell.js` (status chip
`#pf-status-providers`, already the node the QA fixture `tests/fixtures/qa_rc/providers_plural_test.js`
checks), `gui/frontend/settings-page.js` (a discovery panel beside the providers table), with
i18n keys in `gui/frontend/i18n.js`. Tests: `tests/test_part373_research_workbench.py` and
`tests/test_part341_console_density.py`. Risk: a chip must count engines, not provider records
(two different facts); the `provider_status()` payload in
`gui/backend/providers_routes.py` already distinguishes them.

**Needs a spec Part/design:** a research TUI. It would have to decide the renderer (stdlib
curses vs Textual), the compact layout at 40/60/80 columns, and how a read-only monitor stays
read-only when the console can also refresh a run.

## 7. Desktop chat and artifact preview: small surface, hard boundary

**What Strata does.** The browser page is one self-contained web app served by the engine
("no CDN, no outside address", `docs/DETAILS.md:875-878`). Chat additions are all opt-in and
off by default (`docs/DETAILS.md:880-881`). An answer's ` ```svg ` or ` ```html ` block gets a
**Preview** button; the code is drawn in a frame cut off from the page — an empty sandbox with
no scripts/forms/popups/downloads and no network, a frame policy that allows no address, and
`Content-Security-Policy: frame-src 'none'`; SVG is shown as a picture; HTML can only run
scripts after an explicit **Run scripts** confirmation (`docs/DETAILS.md:905-910`). The desktop
has a small artifact card/panel pair (`app/host/src/components/ArtifactCard.tsx:7`,
`ArtifactPanel.tsx:15`) and a model picker that shares one loaded model across chats and routes
switches through the same lifecycle gates (`app/host/src/components/ChatModelPicker.tsx:14`).

**What PeerForge should adopt.** The preview *boundary*, if the research workbench ever renders
model-written HTML/SVG evidence: sandbox, no scripts by default, no network, explicit
confirmation, size caps. The desktop's artifact-card simplicity (icon, title, open in
sidebar/show in explorer/open in default app) is a good small model for the research evidence
pane. There is no chat in the research product, so the chat surface does not port.

**Safe additive now:** none in this wave; the research workbench already opens evidence through
its own readers (`gui/backend/research_ux_routes.py`) and changing the renderer is a UI task
with its own contract tests. **Needs design:** an artifact-preview contract (allowed MIME types,
sandbox attributes, size caps, where a downloaded artifact is stored). **Not applicable:** the
chat composer, edit/rewind/branch semantics and the browser IndexedDB chat store.

## 8. Model selector and read-only credentials

**Model selector.** Strata's desktop picker shows the loaded model once for all chats, switches
through the lifecycle gates, and lists remote connection models separately
(`app/host/src/components/ChatModelPicker.tsx:14`). The lesson is not the widget: it is that a
model menu is **one list with provenance** — local library vs. remote connection — and a
selection writes to one owner. PeerForge already has this shape for providers: one saved model
list per record, subsets curated/free inside it, one default, and a harness route that resolves
provider + model (`docs/providers.md`, "Curated and free models"; `provider_store.py`). The
discovery route now supplies the *candidate* list for a local preset without a second store.

**Read-only credentials.** Strata keeps two credentials distinct: an inference key
(`STRATA_API_KEY`) and a read-only telemetry key (`STRATA_TELEMETRY_KEY`); the saved connection
stores the *name* of the environment variable, never the secret; the telemetry key authorizes
`/v1/telemetry` only and cannot call inference or management; keys are never put in URLs or
arguments (`docs/TERMINAL.md:41-55`, `:247`; `docs/TERMINAL_TELEMETRY_FIELDS.md:41`). The host
process keeps the telemetry credential and the browser never receives it
(`docs/DEVELOPER_INTEGRATION_HANDOFF.md:62`). The safety page repeats the boundary: keys are
owner-readable files, and a shared/remote bind must carry a key (`docs/SAFETY.md:14`, `:86-93`).

**What PeerForge should adopt.** PeerForge already writes keys write-only with presence-only
reads (`provider_store.py`, `docs/providers.md`, "Keys"). The additive lesson for a later Part: if
a monitor credential is ever introduced, it must be a *separate scope* that can read status but
not dispatch, and the browser/console must never receive it. **Not applicable now:** PeerForge
has no engine-side telemetry key; the discovery route sends no key at all and needs none.

## 9. What this wave actually shipped (safe additive now)

Part A of the 2026-11-21 task, cross-referenced here because it is the concrete adoption of
lessons §3, §4 and §8:

| Item | File | Test |
|---|---|---|
| Local engine discovery probe (Ollama, Strata, LM Studio, llama.cpp, vLLM; `OPENAI_BASE_URL`/`OLLAMA_BASE_URL` overrides; bounded, no import-time I/O) | `adverge/routing/local_discovery.py` (new) | `tests/test_local_provider_discovery.py` (23 tests) |
| Read route `GET /api/v3/providers/discover` beside the existing POST | `gui/backend/providers_routes.py` | same file: route shape, no-secret, GET+POST coexistence |
| Terminal scan `peerforge provider discover [--json]` (no id; `<id>` keeps the old fetch) | `peerforge/cli.py` | same file: JSON/human/read-only, old contract |
| Console Settings panel: read-only "Discover local engines" button, on-demand GET, Engine/URL/Models/State/Telemetry rows, honest empty and unavailable states | `gui/frontend/settings-page.js`, `gui/frontend/theme.css` | `tests/test_provider_discovery_ui.py` (2 tests) |
| Five local OpenAI-compatible catalog presets, appended so cloud order is unchanged | `adverge/routing/provider_catalog.py` | same file: preset shape, cloud order |
| Operator doc section | `docs/providers.md` | docs only |

The full research suite result is reported in the delivery message for this wave. Nothing in this
wave starts, stops, installs or writes an engine; it is a read route, a read-only panel and a
preset list.

## 10. Mapping to the sibling repos

Paths are relative to `../` from this repo. Where a sibling repo is not present in this
workspace, that is stated rather than guessed.

| Repo | What to adopt | Concrete target files | Safety |
|---|---|---|---|
| **research** (this repo) | provider discovery/status (§3, §4), console status chip + shortcut (§6), streaming/metrics honesty (§3), read-only key rule (§8) | shipped: `adverge/routing/local_discovery.py`, `gui/backend/providers_routes.py`, `peerforge/cli.py`, `adverge/routing/provider_catalog.py`, `gui/frontend/settings-page.js` (panel), `gui/frontend/theme.css`, `docs/providers.md`; follow-ups: `gui/frontend/shell.js` (chip at `#pf-status-providers`), `gui/frontend/palette.js` (shortcut), `gui/frontend/i18n.js`; tests: `tests/test_local_provider_discovery.py`, `tests/test_provider_discovery_ui.py`, `tests/test_part373_research_workbench.py`, `tests/test_part341_console_density.py` | shipped read-only pieces are safe (new route/presets/command form); UI chip/shortcut are additive but touch the i18n contract, so add both language strings |
| **coding** | model selector + run monitor (§8, §6), local discovery back-port (§3) | `gui/frontend/components/pf-providers.js` (Providers/Routing/Checks tabs; per-record discover POST at :740), `gui/backend/main.py:2621` (`/api/v3/settings/providers/discover`), `gui/frontend/surfaces/surface-work.js` (run status + SSE), `gui/backend/main.py:37` (`provider_catalog` import), `adverge/routing/provider_catalog.py` (same preset block) | presets and one GET route are additive; **not run in this workspace** — coding has its own suite and its own frontend contract, so its wave must run it |
| **supervisor-prep** | local engine discovery + one-screen status (§3, §6) | `adverge/routing/provider_catalog.py` (same presets), `gui/frontend/home-console.js` (dense live console, already reads providers/observability), `gui/frontend/live-map.js` (recorded-state honesty: "never a liveness claim") | additive catalog + a read-only discovery route; its home console already distinguishes payload facts from placeholders |
| **job-search** | local engine discovery + one-screen status (§3, §6) | `adverge/routing/provider_catalog.py` (same presets), `gui/assets/providers.js` (provider matrix; discover call at :1494), `gui/assets/observability.js`, `gui/assets/home.js` (one-screen status) | additive; job-search's provider overlay/pin split must stay separate from discovery (discovery is not a pin) |
| **study-prep** | local engine discovery + one-screen status (§3, §6) | repo not present in this workspace. Per lines 20, 34 and 56 of `docs/qa/DEB_SELF_CONTAINMENT_AUDIT_2026-11-21.md`, it ships `native_gui/` and `peerforge/` under `/opt/study-prep`; the exact router file is **unverified** | additive only after its own suite; do not copy paths from this doc as if verified |

Cross-repo rule: **discovery is a fact, routing is a decision.** The report never binds a
harness, never sets a default model and never writes a record. Each sibling can take the route
and the presets without changing its routing semantics.

## 11. The three buckets

### Safe additive now (small, tested, reversible)

1. `local_discovery.py` + GET route + Settings panel + `provider discover [--json]` + five presets +
   docs + tests — **shipped in this wave**, see §9.
2. Console status chip and a palette shortcut for a fresh scan — small frontend change; add both
   i18n strings; target `gui/frontend/shell.js`, `settings-page.js`, `palette.js`; tests
   `tests/test_part373_research_workbench.py`, `tests/test_part341_console_density.py`.
3. A provider-form prefill from discovery (base URL must be loopback http or https; a discovered
   local base is always loopback) — additive; the form still validates through
   `provider_store.normalize_base_url`.
4. Sibling back-ports of the same module/route/presets.

### Needs a spec Part or a design decision (do not sneak in)

1. **Local engine lifecycle** (start/stop/restart, owner, plan, journal) — §4; target files
   `adverge/local/local_engine.py`, new `adverge/local/runtime_host.py`, route refuses without a
   reviewed plan; tests mirror Strata's lifecycle matrix.
2. **Strata `/v1/telemetry` adapter** with schema version, quality flags and unit rules — §3;
   target `adverge/routing/engine_telemetry.py` (new) plus a route; tests with fixtures from the
   documented field matrix.
3. **Run admission/cancellation contract** (`max_queue`, `queue_timeout`, 429-style refusal,
   cancel semantics) — §5; target the ask/run routes and the runner, plus `tasks/<id>` cancel
   evidence tests.
4. **Research TUI** — §6; renderer choice, compact layouts, read-only guarantee.
5. **Artifact preview contract** — §7; sandbox/CSP/size caps; target the research workbench's
   evidence pane.
6. **Credential scopes** (monitor vs dispatch) — §8; target `provider_store.py` key_state plus a
   scope field and a refusal test.

### Not applicable to PeerForge

1. Expert cache, KV quantization/streaming, CUDA/HIP/SYCL kernels, MTP speculation, n-gram
   tables and the VRAM-elastic resize API — engine internals (§2).
2. Batched decode, slot/group pipelining and the engine's admission queue — engine mechanics (§5).
3. The Tauri/Textual dependency and the desktop chat composer/IndexedDB chat store (§6, §7).
4. Automatic model download/install; PeerForge's local adapter already refuses to install
   (`adverge/local/local_engine.py:40-44`) and Strata itself is explicit that its setup downloads
   only when the operator runs setup — copying a downloader would break PeerForge's no-network
   promise for a read route.
5. Strata's `exec` escape hatch (`docs/DEVELOPER_INTEGRATION_HANDOFF.md:199`): local-owner-only,
   never constructed from model output. PeerForge must not add one to a browser route.

## 12. What could break, and why each change is or is not safe

| Change | Could break | Why it is (or is not) safe |
|---|---|---|
| Append 3 catalog rows | tests or menus that assume a count; UI order | **Safe:** ids are appended after the existing 21 cloud rows and the two existing local rows; no existing id, label or order changed. Pinned by `test_cloud_catalog_order_and_ids_are_unchanged`. |
| GET on `/api/v3/providers/discover` beside POST | clients that assumed one verb; 405 `Allow` content | **Safe:** the router keys by `(method, path)` (`gui/backend/main.py:658`), so both verbs dispatch; `allowed_methods` now returns `["GET","POST"]`. A wrong verb now gets 405 listing both, which is more correct, not less. POST behaviour is unchanged (covered by the new route test). |
| Import `local_discovery` in `providers_routes` | import-time latency or a socket | **Safe:** the module only imports stdlib; a subprocess test proves import opens no socket. |
| CLI `provider discover` with no id | scripts that relied on the old usage error (exit 2) | **Mostly safe:** every previously valid invocation (`provider discover <id>`, `--save`, `--default-model`) is unchanged; only the no-id case gained a meaning. `--json` without an id is new; `--json` with an id is refused with exit 2 rather than silently ignored. Documented in `docs/providers.md`. |
| Read route latency | a console that calls it in a tight loop could add up to ~1 s per call | **Bounded, not free:** the scan runs concurrently under one default 1.0 s timeout with 256 KiB/response, 100 models/engine, 8 rows. The route is a status read; it should be called on demand, not per animation frame. |
| Port probing from a browser-driven route | alarms about scanning; reaching an unintended host | **Loopback-only by default.** The route inherits the loopback bind + local-Origin policy; default targets are `127.0.0.1`; only an operator-set `*_BASE_URL`/`OPENAI_BASE_URL` can move a target. No key or header is sent, and no state is written. |
| `/metrics` JSON field names | a telemetry field silently becomes `None` if Strata renames a key | **Safe by construction, weak by information:** values are best-effort and `null` means unread; a panel must not claim a measurement it does not have. Resolving this needs the schema Part (§3). |
| Strata and llama.cpp both on 8080 | a row attributes models to the wrong engine | **Honest but ambiguous:** the report says what answered, not which binary. `STRATA_BASE_URL`/`LLAMACPP_BASE_URL` disambiguate. Documented in `docs/providers.md`. |
| A lifecycle or telemetry adapter before its Part | double-start, GPU contention, two owners, leaked credentials | **Not safe yet.** These are the §11 "needs a Part" items; adding them now would violate the one-owner rule that is the core Strata lesson. |

## 13. What remains unverified

- The exact JSON schema of Strata's `/metrics` document: the docs name example keys
  (`docs/DETAILS.md:488-494`) but the versioned contract is `/v1/telemetry`
  (`docs/TERMINAL_TELEMETRY_FIELDS.md:3`). The discovery module does not claim the schema.
- The version of Strata the docs describe: `docs/DEVELOPER_INTEGRATION_HANDOFF.md:3` says the
  handoff is a historical record from 11 October 2026, before 0.2.0, and `docs/TERMINAL.md` is
  the current terminal reference. The six-vs-seven view count is explained by that difference
  (§6); do not treat the handoff as current behaviour.
- Windows/macOS parity of Strata's runtime ownership and the portable monitor bundle is stated as
  open in `docs/TERMINAL.md` and `docs/DEVELOPER_INTEGRATION_HANDOFF.md`; PeerForge must not
  assume cross-platform lifecycle semantics from these docs.
- Sibling repo behaviour was inspected from source, not executed: no sibling suite was run in this
  workspace (except this repo's full research suite). The study-prep tree is absent; its file
  paths are unverified beyond the deb audit.
