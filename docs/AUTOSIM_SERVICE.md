# AutoSim program discovery — broker, runtime and the console seam

AutoSim is a local program-synthesis loop: an agent writes a candidate program
that reproduces a dataset, AutoSim scores and admits it, and the admitted
versions live in a knowledge base with a viewer. This repository **does not
vendor, install or download AutoSim**. It ships

* a **broker** that owns the runtime, the token and the viewer
  (`scripts/autosim_service.py`);
* a **console seam** that asks the broker whether it is reachable and ready and
  then carries four explicit calls (`adverge/autosim_client.py`,
  `gui/backend/autosim_routes.py`, the Program discovery card on Connections);
* a **task handoff** that writes a completed run as an ordinary Library task
  (`adverge/autosim_task.py`);
* a **provisioner** that assembles and verifies the system runtime from pinned
  local artifacts, downloading nothing (`scripts/autosim_provision.py`).

## Model: AutoSim follows the workflow, it has no choice of its own

AutoSim's agent runs *inside* the synthesis loop: it writes a candidate program,
runs it, reads the failure and revises. Its model is therefore a quality input,
not a housekeeping detail, and there is deliberately **no separate model picker**
for it. The unit pins the same model tier the workflow binds to its harnesses
(`agent_matrix.<harness>.llm`), and `tests/test_autosim_follows_workflow_model.py`
fails if the two drift.

One limit is structural, not a gap: the agent loop is a *tool-using* process
(Pi calls tools and edits files), so AutoSim cannot be pointed at the AC swarm's
chat completion — a swarm returns prose, and a parser that drops tool calls makes
the agent write no files (see `the AutoSim documentation`). The AC mode
governs the repository workflow's orchestration; the model tier beneath it is
what AutoSim shares.

## Why a broker at all

AutoSim is a one-shot CLI plus a per-run viewer server. Something long-lived has
to hold the runtime warm, keep the token out of the page, and start the viewer
when a run has a KB. That is the broker. It never starts a search on its own and
never calls a model at startup: a run begins only on an authenticated loopback
`POST /runs`.

## The system broker (option A — the installed console)

The installed console runs as the `peerforge` system user and cannot traverse
the desktop user's home (0750). The broker therefore runs as `peerforge` with
its own runtime under `/opt` and its own state under `/var/lib`:

```text
/opt/peerforge-autosim/        the pinned runtime (root-owned, read-only to the unit)
  node/                        Node ≥ 22
  autosim/                     @sakana-ai/autosim@<pin>
  pi/                          Pi @<pin>
  python/                      the AutoSim data-plane venv
  bin/autosim                 absolute wrapper over the packaged node
  MANIFEST.json                versions + per-tree sha256, sealed by --install
/var/lib/peerforge-autosim/    token (0600 peerforge), run KBs and bundles, logs
/etc/peerforge/autosim.env     optional operator overrides
/etc/peerforge/secrets.env     DEEPSEEK_API_KEY (created empty by postinst)
```

Pins live in `config/autosim_runtime.json` and are enforced by
`scripts/autosim_provision.py --check`. The deb ships both units enabled;
`peerforge-autosim-provision.service` downloads and seals the runtime on install
and on later boots, while `peerforge-autosim.service` requires the provisioner
and is conditioned on `MANIFEST.json` so a failed/offline download does not
restart the broker in a loop.

### Provisioning (automatic by default, operator path preserved)

```bash
# automatic: download pinned Node/npm/Python, verify, install and seal
sudo systemctl start peerforge-autosim-provision.service
# or directly:
sudo python3 scripts/autosim_provision.py --install --auto
# offline path: assemble the four trees once, then seal them
python3 scripts/autosim_provision.py --plan
sudo python3 scripts/autosim_provision.py --install --source <dir>
# verify:
sudo python3 scripts/autosim_provision.py --check
# Pi credential: provide DEEPSEEK_API_KEY in /etc/peerforge/secrets.env or run
# `sudo -u peerforge HOME=/var/lib/peerforge pi` once (the key is not copied).
```

`--check` fails on every missing piece, not the first: a tree, a version that
does not match the pin, a data-plane import, the Pi credential, the wrapper.
The unit needs the bubblewrap sandbox; `doctor` refuses it rather than falling
back, and the unit deliberately does **not** set `RestrictNamespaces=true`.
The package installs the provisioner and pins, not Node/AutoSim/Pi/Python; the
runtime is checksum-verified on download and sealed in `MANIFEST.json`.

### The user broker (option B — user-run and native only)

A user-run console or the native window can run the same broker as the desktop
user:

```bash
python3 scripts/autosim_service.py --port 8795     # writes ~/.local/state/peerforge-autosim/token
```

That is the whole of B. It is not the installed service: a token under
the operator's own home directory is unreadable to `peerforge`, and the
console's card says so.

## Token resolution (the console side)

`adverge/autosim_client.py` resolves, first readable wins:

| item | order |
|---|---|
| broker URL | `PEERFORGE_AUTOSIM_URL`, else `http://127.0.0.1:8795` |
| token | `PEERFORGE_AUTOSIM_TOKEN`, else `PEERFORGE_AUTOSIM_TOKEN_FILE`, else `/var/lib/peerforge-autosim/token` (system), else `$XDG_STATE_HOME/peerforge-autosim/token` (user) |
| applications | `PEERFORGE_AUTOSIM_APPS` (`:`-separated), else `<adverge state>/autosim/apps` |

*available* means this process has a token and the broker answers; *ready* means
the broker's AutoSim runtime answers. They are separate facts, and the card
shows which one is missing. The token never crosses a payload; `token_source` is
a path or the word `environment`.

## HTTP contracts

### Broker (loopback, `adverge-autosim-service/1`)

| method | path | meaning |
|---|---|---|
| GET | `/health` | version, readiness, agent, current viewer, run count |
| GET | `/runs` | newest-first bounded run list (`MAX_RUNS = 50`) |
| GET | `/viewer` | current viewer URL/run, if any |
| POST | `/viewer` | `{"run_dir":...}` → start AutoSim's headless viewer |
| DELETE | `/viewer` | stop the viewer |
| POST | `/runs` | `{"app":..., "dataset":..., "iterations":2, "kb":...}` → start one search |
| GET | `/runs/<id>` | status and bounded log tail |

Mutations require `X-AutoSim-Token: <contents of the token file>`. The run list
is persisted to `runs.json` (0600) beside the token, so a broker restart does not
erase the console's history; it carries no credential.

### Console (`/api/v3/autosim/*`)

| method | path | meaning |
|---|---|---|
| GET | `/api/v3/autosim/status` | availability, readiness, token source, apps, run list, limits |
| POST | `/api/v3/autosim/discover` | `{app, dataset, iterations}` → one search |
| POST | `/api/v3/autosim/viewer` | `{run_id, action}` → start/stop the viewer |
| POST | `/api/v3/autosim/handoff` | `{run_id}` → write a completed run as a Library task |

Four rules the code and the tests pin:

1. **No auto-run.** `GET` never starts a search; the card starts nothing on load.
2. **No path from the browser.** The form sends an application *name*; the
   backend lists the children of the apps root, matches the name, and re-checks
   the resolved path against its root (a separator, `..` or a symlinked escape is
   refused). Each child is an application **repository**: the value passed to
   AutoSim is `<repo>/autosim` when that directory exists (the layout
   `autosim example copy` produces), else the child itself.
3. **No token in any payload**, including refusals.
4. **Fail closed and name the gap**: `503 autosim_unavailable` with `missing`,
   `broker`, `token_source` and `operator_path`.

## The card

`gui/frontend/connections.html` → **Program discovery**. The form is `hidden`
until the broker is ready, so a page with no broker has no dead button. It takes
an application, a dataset id and 1–20 iterations; the run list shows each run's
state, opens the viewer in a **separate window** (never an iframe under this
console's CSP/`frame-ancestors`), and offers **Write to Library** for a completed
run.

The viewer is warmed as soon as the run's `kb.sqlite` exists. It cannot be
started earlier: AutoSim refuses `viz ui` on an empty directory.

## Task handoff

`scripts/autosim_task.py` (CLI) and `POST /api/v3/autosim/handoff` (console)
write the same shape: `result.json`, `final/stage_output.md`, `autosim.json`.
The report is plain Markdown with a link to the viewer; research auto-links safe
`http(s)` URLs and coding's canvas renders Markdown links. The handoff refuses a
run that is not complete and never replaces an existing task.

```bash
python3 scripts/autosim_task.py --app <dir> --dataset <name> --iterations 2
```

## Built-in local deterministic backend

When no external `autosim` binary is available, the broker can use the bundled
bounded backend in `adverge/autosim_local.py`. `AUTOSIM_BACKEND` (or
`scripts/autosim_service.py --backend`) selects `auto` (default: external if
present, else local), `external` (fail when missing), or `local` (always use the
bundled backend). The health response reports `backend` and
`external_available`; a local run is labelled `local-deterministic/1` and writes
the same run bundle shape (`run.json`, `metrics.json`, `summary.md`, `kb.sqlite`)
plus a self-contained `local_viewer.html` served by the broker at
`/local-viewer/<run_id>`. It is a bounded deterministic fit, not the external
program-synthesis loop; the external runtime remains the full AutoSim engine
when provisioned.

## Safety invariants

* Pi only: `pi:deepseek/deepseek-flash`; no auto-detected harness and no
  second-agent fallback.
* No AutoSim import or candidate execution inside our processes; AutoSim owns
  its evaluator and sandbox.
* No auto-update and no download at runtime or at install: the runtime is
  pinned, copied and hashed.
* No search/model call at service startup; explicit request only.
* Token and state private (0600/0700); loopback only; viewer in a separate
  window.
* Bubblewrap is required for the candidate sandbox; refuse rather than fall back.

## Tests

```bash
python3 -m pytest -q tests/test_autosim_service.py tests/test_autosim_task.py \
    tests/test_autosim_client.py tests/test_autosim_routes.py \
    tests/test_autosim_provision.py
```

The tests use a fake `autosim` executable and a fake pinned runtime; they do not
start a model, a real search or a real viewer.

## Verification

```bash
python3 scripts/autosim_provision.py --check      # the system runtime
curl -s http://127.0.0.1:8795/health              # the broker
curl -s http://127.0.0.1:8593/api/v3/autosim/status | python3 -m json.tool
```
