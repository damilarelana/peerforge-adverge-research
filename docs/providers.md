# Providers: endpoints, keys and removal

peerforge-adverge-research ships eight provider records. This page is what an operator needs to know
when a provider will not list its models, and what the console and the terminal
do to each record.

## The endpoints

| provider | base URL | what it answers |
|---|---|---|
| deepseek | `https://api.deepseek.com/v1` | `/v1/models`: 2 models |
| nvidia-nim | `https://integrate.api.nvidia.com/v1` | `/v1/models`: 84 models, no key needed for the list |
| amd-radeon | `https://developer.amd.com.cn/radeon/api/v1` | `/v1/models`: 14 models with a key, `401` without |
| zai | `https://api.z.ai/api/paas/v4` | `/models`: 12 models with a key, `401` without |
| google | `https://generativelanguage.googleapis.com/v1beta/openai` | `/models` with a key |
| ollama | `http://localhost:11434` | `/api/tags`, no key |

A provider whose default is wrong, or whose models live under a different path,
can be fixed without editing `config/default.yaml`: set a per-provider **models
endpoint**. A value beginning with `http://` or `https://` is used verbatim; a
value beginning with `/` is resolved against that provider's base URL; an empty
value clears the override.

## Local engine discovery (Ollama, llama.cpp, vLLM, Magnitude)

The catalog is **data**: it names an endpoint the operator could use. Whether a
local engine is actually running, and what it serves, is a separate read — it
opens a bounded probe of the well-known loopback ports and reports what answered.
The console calls `GET /api/v3/providers/discover`; the terminal calls:

```bash
peerforge provider discover          # one line per local engine
peerforge provider discover --json   # the same report, machine-readable
```

`peerforge provider discover <id>` is unchanged: with a record id it fetches that
record's `/models` list. With no id it scans the machine instead, so the two forms
share one verb but not one code path.

The console's Settings → Providers section carries the same read as a small
read-only panel: a **Discover local engines** button fetches the route on demand
(nothing is probed at mount and nothing is polled), paints one row per engine
with its state, model count and telemetry — or the reason it is unavailable —
and shows an honest empty state when nothing answered. It starts nothing and
writes no record.

The catalog also carries five local presets an operator can add through the usual
form (`peerforge provider add llamacpp`, or the console's add form). All are
OpenAI-compatible and need no key:

| preset | default base URL | probe paths | base override |
|---|---|---|---|
| `ollama` | `http://127.0.0.1:11434/v1` | `/api/tags`, `/v1/models` | `OLLAMA_BASE_URL` |
| `llamacpp` | `http://127.0.0.1:8080/v1` | `/v1/models` | `LLAMACPP_BASE_URL` |
| `vllm` | `http://127.0.0.1:8000/v1` | `/v1/models` | `VLLM_BASE_URL` |

The probe speaks the engines' own base URLs (the origins, without `/v1`); the
catalog presets add `/v1` because that is the path a client sends completions to.
A base override may carry a trailing `/v1` and is folded back to the origin. When
`OPENAI_BASE_URL` is exported, one extra `openai-compatible` row probes that
endpoint too, because that is the variable an operator who already pointed a
local server at their apps has set.

### The report

```json
{
  "engines": [
    {
      "engine": "llamacpp",
      "base_url": "http://127.0.0.1:8080",
      "available": true,
      "reason": null,
      "models": ["local"],
      "model_count": 1,
      "telemetry": {
        "available": true,
        "reason": null,
        "source": "/metrics",
        "speed": 41.5,
        "vram": 8589934592,
        "ram": 17179869184,
        "active_requests": 2
      }
    }
  ],
  "scanned_at": "2026-11-21T18:00:00Z"
}
```

- **Unavailable is a fact, not a zero.** An engine that refuses the connection,
  times out or answers malformed JSON is `available: false` with the probe that
  failed in `reason`, `models: []` and `model_count: 0`. No model, engine state
  or measurement is invented for it.
- **One failing path does not hide a valid list.** Ollama is asked at
  `/api/tags` *and* `/v1/models`; the ids are unioned and deduped, and an engine
  that answers one of the two is available with that list.
- **Telemetry is best-effort and optional.** No shipped local engine publishes a machine
  `/metrics` document that this build reads. Its known fields are reduced to
  `speed` (`live_tok_s`, or the answer/rate keys), `vram` and `ram` (the byte
  counters, or a sum over the per-device rows when the server publishes no
  aggregate) and `active_requests` (falling back to `/v1/status`). A field the
  engine does not publish stays `null`; an engine whose `/metrics` is unreadable
  is still reported available through its model list, with
  `telemetry.available: false` and the reason. The values are reported as the
  engine publishes them — units are the engine's, not converted.
- **Bounded.** The whole scan runs concurrently under one short timeout (1.0 s
  by default) rather than one per engine, every response body is capped at
  256 KiB, model lists are capped at 100 deduped ids, and the report is capped at
  8 engine rows. A hung or hostile local port cannot stall the console.
- **Loopback-only and read-only.** The route sits behind the same server bind
  and `Origin` policy as every other provider route: the console is a loopback
  instrument. Discovery starts no engine, installs nothing, writes no file and
  returns no key, header or probe body. It is a status read, not a management
  API: this build has **no** start/stop/restart action for a local engine, and
  the scan does not change a provider record.
- **llama.cpp defaults to port 8080.** If another engine is bound there, the discovery report names what answered; set `LLAMACPP_BASE_URL` to disambiguate.
## What each surface offers

- **Web and native console** — one panel served by `gui/backend/providers_routes.py`. The native window (Tauri) hosts the console URL, so it shows the same page: the roster table, the provider records, and the **Harness routes** panel.
- **Terminal** — `peerforge provider` — `list`, `add`, `edit`, `key`, `delete`, `discover` (a record's model list, or the local-engine scan with no id), `select`, `routes`, `bind`, `unbind`. `key` reads from stdin or a no-echo prompt and never echoes the value.
- **TUI** — this build has none; the terminal surface is the CLI.

## Harness routes

A route says which provider record and model answers a harness. It lives in
`harness_mappings.json` in the state directory (PART 362), and the runner reads it
before it spawns a cell, so a route changes the endpoint of the next run without
touching `agents.yaml`:

The seven harnesses are `opencode · pi · omp · hermes · dsh · prime-agent · ante`
(`adverge/matrix/cells.py → ROSTER`). Both surfaces list that roster first, then
any harness an `agents.yaml` adds, so the rows are the real harnesses on the
machine even before the agents file is copied. `adverge/agents.yaml.example`
declares exactly those six: copy it to `agents.yaml` and every row gains a
command. A harness with no command in `agents.yaml` still lists, and its row says
`no agent command (agents.yaml)` — the route is stored, the spawn needs the file.

```bash
peerforge provider routes                      # harness · provider · model · state
peerforge provider bind opencode relay-1 --model acme-small
peerforge provider unbind opencode
```

On the console it is the **Harness routes** panel: a provider select, a model
picker over that record's saved list, **Save** and **Unbind** per harness. A
route may name a record from the provider store (the CLI's records) or one from
`routing_overrides.providers[]` (the console's records); the resolver tries the
store first and falls back, and relays the same fallback when a route names a
record that no longer exists.

Four states are reported, in one vocabulary on both surfaces:

```
config                            no route; the configured agent answers
bound                             a record resolved; the route is in force
disabled                          the operator turned the route off
blocked: record <id> does not exist
blocked: no model is selected
```

A model outside the record's saved list is refused by `bind` and by
`routes/save` rather than stored, so a route always names a model the endpoint
publishes. `discover <id> --save` stores the fetched list on the record (the
console's *Save* does the same), which is what fills the picker.

## Reasoning model and per-phase routing

A route answers "which provider and model" for a harness. Two optional
`agents.yaml` fields answer "which model for *this phase*", on the same
provider — never a second endpoint and never a different key:

```yaml
agents:
  - id: opencode-agent
    harness: opencode
    command_env: PF_OPENCODE_CMD
    reasoning_model: acme-reasoner-1   # CRITIQUE and VERIFY only
    phase_models:                      # optional per-phase override
      generate: acme-fast-1
      critique: acme-reasoner-1
      revise: acme-fast-1
      verify: acme-reasoner-1
```

Resolution order for one spawn is:

1. `phase_models[<phase>]` when the map names the phase;
2. `reasoning_model` when the phase is `critique` or `verify`;
3. the cell's normal route — the harness route above, else `routing_overrides`,
   else the entry's `api_backend`.

Both fields are optional and an absent block changes nothing: every spawn is
the one the entry produced before these keys existed. The registry refuses an
unknown phase name, a non-string model, and an empty `phase_models` value at
load with the entry named, because a typo would otherwise be a setting no spawn
ever reads. VERIFY in this engine runs the configured `agent_membership.
verify_command`, not an agent spawn; the resolved verify model is exported to
that command as `PEERFORGE_MODEL` and adds nothing to its environment when no
value is declared.

## The local GPU lease on a CLI harness

A harness that calls a cloud API needs no GPU lock. A harness that reaches a
local model (`ollama`, `llama.cpp`, `vLLM`) or drives Strata declares which
shared lock it must take:

```yaml
agents:
  - id: local-runner
    harness: local-runner
    command: local-runner --stdin
    gpu_lease: local        # or: heavy
```

The value is one of `local` and `heavy`; absent or empty means no lease, and any
other value is refused when the registry loads. A declared lease spawns the
harness through `scripts/gpu_lease.py run --mode <mode> -- <argv>`, which
acquires the lock before the child starts and holds it for the child's whole
lifetime. A lease that is not granted is exit `124`; the harness never runs
outside the lock. The same declaration is available to coding's agent rows,
where it is validated by `adverge/config.schema.json`.

## Curated and free models

A provider record carries **one saved model list** and two subsets marked inside
it: `curated` and `free`. Neither subset is a list of its own.

- A fetch **replaces** the saved list in place — deduped, never appended. A
  provider's `/models` is the whole answer, so a union of two fetches would keep
  ids the endpoint has withdrawn. `provider discover <id> --save`, the console's
  **Save list**, and `POST /api/v3/providers/records/models` are three names for
  that one write.
- Every subset member is a member of the saved list. An explicit selection that
  names an id outside it is **refused** (`not_listed`, with the field named) by
  the store, the console and the terminal. A refetch **prunes** what it drops and
  says which ids went, because that is the endpoint's answer, not a typo.
- **Free candidates** are the saved list's free-labelled models (an id or name
  carrying `free`) *plus* the operator's picks. The pick matters: several
  providers serve free models without saying so in the id.
- A default the saved list no longer carries is reported as `not-in-list` — in
  the record view, in the records table (a `not in list` chip) and in the
  terminal — and a route naming it is `blocked: model … is not in the saved
  list` rather than a dispatch the endpoint answers with a 404.

On the console the records area has a **Curated** and a **Free** column: the
marked ids as chips, and a select per subset whose options are exactly that
subset's candidates. Choosing one makes it the record's default and highlights
the choice. The model editor under **Fetch available models** has a filter that
states `shown / total`, a tick box per model, and four actions over the ticked
set: **Curated**, **Free**, **Unmark**, and **All** (which ticks every model the
filter matches).

Every action answers in the editor's own notice (`Marked 2 model(s) curated on
relay-1.`) and repaints the records table from the reply's recomputed status, so
the Curated and Free columns show what was stored as soon as the save lands —
without that repaint the table kept the pre-save subsets until the page was
reloaded.

From the terminal:

```bash
peerforge provider select relay-1                       # read: both subsets, and the default's state
peerforge provider select relay-1 --curated a,b --free c,d
peerforge provider select relay-1 --default a            # the record's default model
peerforge provider select relay-1 --curated ""           # clear a subset
```

With no flags the verb writes nothing. Model lists and their subsets live in the
provider store (`$ADVERGE_STATE_DIR/provider_records.json`); a record that exists
only in `routing_overrides.providers[]` is refused by both model writes with
`409 record_not_in_store` — `peerforge provider add <id>` copies it into the
store, and one record id keeps one owner.

## Keys

A key is write-only. It is stored under the state directory with mode `0600`,
the console shows only whether one is present (`key present ✓` / `missing`), and
no command, route or page returns the value. `Clear key` (console) and
`provider key <id> --clear` (CLI) remove it.

## Removal

`provider delete <id>` removes the record from the provider store; the console's
remove writes the same change through `adverge/config/write.py` for a record in
`routing_overrides.providers[]`, keeping a receipt so `records/revert` can put the
previous bytes back. A record that a route still names is not deleted silently by
the console — the reply carries the error, and the CLI refuses a store record with
routes until `--force`, which unbinds them first.

Never supply a key for a provider whose default base URL is wrong: a `404` on
`/models` is a path problem and no key fixes it. That is what the endpoint field
is for.

## Route precedence

A saved route outranks the config file: `cell_invocation` resolves the route for a cell
first and only falls back to `llm.models` / the provider default when no route matches.
Routes are set from the CLI (`peerforge/cli.py routes | bind | unbind`) and read by
`providers_routes.py::routes_payload()` for the console, so the terminal and the UI write
the same file rather than two.

It mirrors the sibling repos' ladder, with one difference worth knowing when you read a
log: here the matrix pin does not exist, so the order is shipped default, `llm.models`,
saved route.

## One local engine/model choice for every app

`scripts/local_engine_selection.py` is the shared switch: it probes the
running Ollama, llama.cpp and vLLM endpoints and saves the chosen engine/model
to `~/.config/peerforge/local-engines.json`. The study native Settings panel,
the research console's **Local engines** panel and the job-search provider
overlay read that one file; a missing file leaves each app's own config in
charge.

```bash
python3 scripts/local_engine_selection.py list      # engines + models
python3 scripts/local_engine_selection.py current   # what the workflows ask for
python3 scripts/local_engine_selection.py use ollama qwen2.5:1.5b-instruct
python3 scripts/local_engine_selection.py gui       # small desktop picker
```

Switching engine/model here does not edit any provider chain by hand: the
selected local engine is moved to the front of the workflow chain on the next
run.
