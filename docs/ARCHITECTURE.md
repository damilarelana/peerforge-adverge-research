<!-- /peerforge-adverge-research/docs/ARCHITECTURE.md -->
# Architecture
## Swarm communication topologies (control plane)

`adverge/swarm/topology.py` (shared byte-identical module) defines the
communication-graph axis beside the AC mode id: `complete`, `mesh` (full or
degree-bound), `federated` (mesh inside sub-groups + complete across
sub-groups), `parallel_paths` (the full roster duplicated into independent
complete and mesh branches, then reconciled per member with both branches'
objections and revised outputs), `ring`, `star`, and `debate`.
Orchestration (the AC mode's
`PhasePlan`) is the super-system and calls topology per phase; the interaction
protocol (typed objections, debate suffix, deterministic gate) is the per-edge
contract.  Challenge pairs and visibility are deterministic;
`concurrency=auto` parallelizes remote providers and serializes local GPU
leases; a per-phase `schedule` allows topology switching; `debate` adds
crux/rebuttal/blind-gate protocol text.  `swarm_convergence` keeps its full
pipeline and stays selectable in the UI/UX mode selector; its default topology
is `mesh`.  The research engine runs generate/critique/revise phases in
parallel when allowed, publishes ordered events to the bounded `SwarmStream`
(`tasks/<id>/swarm_stream.json`), and records the resolved topology graph and
stream summary in the result. Shared coordination also includes a bounded
`Blackboard` primitive and `scaling.py` estimates; PhasePlan engines do not
poll the blackboard by default. Full reference: `docs/SWARM_TOPOLOGIES.md`;
diagram (Mermaid `flowchart`):
`docs/diagrams/swarm-topology-protocol-orchestration.mmd`.

## Task tree, layered monitoring and activity projection

The multi-agent team-scaling study adds three non-visual coordination/safety layers
this tree now carries (full mapping:
[`research/fable-5-2-learnings.md`](research/fable-5-2-learnings.md)):

* **Task tree** (`adverge/swarm/task_tree.py`): `TaskBoard` over the bounded
  `Blackboard`. One lead writes `announce`/`assign`; lead and helpers write
  `notes`/`subtasks`/`landed`; only lead writes `control`. A leaf is claimed with
  an expiring lease (first live claim wins), may be split into bounded children
  (default depth 10, 4096 nodes), and is landed with evidence; a split parent
  auto-lands with `rollup: true` when every child lands. Assignments, time
  reminders and the tree persist as one atomic JSON snapshot. The existing orchestration runners use this board by default through
  `adverge/orchestration/task_coordination.py:TaskTreeRun` (engine `run_plan`
  wraps every spawn attempt as a claimed leaf under a phase node and records
  `coordination` in the result; `swarm_phased`/pattern calls do the same; opt
  out with `coordination: false`). The selectable `swarm_tasktree` AC mode is
  the asynchronous lead/helper execution adapter over the board: 1 lead +
  helpers, lead planning/review/synthesis, helper claim/split/land, reminders,
  monitor and resume from the saved board. Operator detail is
  [`swarm_tasktree.md`](swarm_tasktree.md).
* **Layered action monitor** (`adverge/integrity/action_monitor.py`):
  `PreSpawnMonitor` runs deterministic rules plus an optional injected
  classifier over the exact prompt/argv before every engine spawn (`observe`
  default, `enforce` blocks; classifier errors fail closed; `containment_for`
  returns team for lead/monitor-tamper blocks and member for helper blocks). A
  team block writes `.blocked.json` with `requires_review: true` and parks the
  run. `OfflineMonitor` reviews durable records across agents (stream,
  task board, invocation handoffs/effects, violations), correlates a rule seen
  from two or more agents and writes `tasks/<id>/monitor/offline_report.json`.
  Boundary: external CLI harness tool calls inside the harness are not
  intercepted here; the existing bwrap/process/workspace layers cover the
  process and filesystem side.
* **Budget reminders** (`adverge/budget/limits.py`, `engine.run_once`):
  `RunBudget.take_reminder()` emits each crossed fraction (0.25/0.5/0.75/0.9)
  once; the engine appends `TIME REMAINING` to the prompt, publishes a stream
  stage event and records `budget`/`reminders` in the result. Unarmed budgets
  stay `unarmed` and never invent a clock.
* **Swarm Activity** (`adverge/observability/swarm_activity.py`,
  `gui/frontend/swarm-activity.js`, `GET /api/v3/runs/swarm-activity`): bounded
  read-only projection over result/activation/handoff/invocation/membership/
  session/runtime/graph artifacts, rendered in Runs → Agents with a System arcs
  view and a Per-agent lanes view; unreadable artifacts are named. The
  projection is mode-neutral: it reads `agent_attempts` (engine, task tree),
  sequential `steps`, phased `phase_calls`/`phases/report.json`, pattern
  `calls`/`pattern/*/report.json`, and invocations found under top-level or
  nested (`seq/`, `phases/`, `pattern/`) folders; the stage axis label comes
  from the record (`phases` or `steps`). Phased runs also write `result.json`.
  **Live Swarm Map** reads `swarm_graph.json`/runtime units first and falls back
  to the bounded activity projection when a mode records no graph or units.
  Unreadable artifacts are named. Diagram (Mermaid `flowchart`):
  `docs/diagrams/swarm-coordination-safety.mmd`; the TUI mode lanes use the
  same record shapes (task tree, chain, phased, rounds), render the rounds
  lane's phase sequence from the mode's recorded `critique`/`revise`/`verify`
  flags instead of a fixed convergence string, and fall back to a recorded
  `coordination` summary when `task_tree` is absent. Research status also
  exposes generic AC-engine result records, so switching the saved mode does
  not leave the rounds lane without status. Diagram (Mermaid `flowchart`):
  `docs/diagrams/swarm-tasktree-role-routing.mmd`.


The current architecture of PeerForge Adverge Research (v9.10.118). This file
describes what the tree actually is; the build contract is
the project specification, and where the two
disagree the spec is the document that must be changed first.

**Specification authority.** The v9.10 file is the single, fully self-contained
v9.10 build specification (Parts 1–492). It **supersedes v9.9** and is not an
addendum to it. No live v9.9 specification is shipped here; the v9.9 copy under
archived specifications is provenance only. The highest-numbered Part wins on a
surface.

## Literature provenance (citation audit and dataset curation)

`adverge/literature/` carries two additional local, provenance-first pipelines:

- **Citation audit** (`peerforge literature check`, `/api/v3/literature/citations/*`):
  parses references and in-text citation contexts from Markdown/text, DOCX or
  PDF (pages and embedded links), checks reference metadata against Crossref and
  OpenAlex with field-level ratings (`title`, `authors`, `year`, `journal`,
  `pages`, `doi`) and explicit verdicts (`CORRECT`, `MINOR_INCONSISTENCY`,
  `MAJOR_INCONSISTENCY`, `SKIPPED`, `UNVERIFIED`), retrieves local or
  open-access cited full text, indexes it as 1-based
  `[section, paragraph, sentence]` coordinates (omitting references), and
  evaluates checkable attributed claims. The deterministic baseline is a strict
  lexical/number check; `--use-model` optionally routes a provider-backed judge
  that returns only a verdict and coordinates, then the quote is resolved from
  the local index (`quote_verified: true`). Offline/network failure is
  `UNVERIFIED`, never falsely `MAJOR_INCONSISTENCY`. Stages write
  schema-validated `extraction.json`, `verification.json` and `fact_check.json`.
- **Dataset curation** (`peerforge literature curate`, `/api/v3/literature/datasets/*`):
  requires an explicit schema (field names, types, units, aliases and required
  flags), reads CSV/TSV/XLSX/PDF/DOCX/text/JSON sources, optionally forward-fills
  grouped table rows (provenance keeps the origin cell), extracts normalized
  values with verbatim quotes and cell/page locations, and deterministically
  checks each quote against its source. Unverified provenance, missing required
  fields and type mismatches are named warnings; `write_dataset_artifacts`
  writes schema/records/verification JSON, `records.csv` and per-source files.

Both surfaces run without a model by default; the optional judge uses the
configured synthesis/judge route and never supplies the evidence quote. Runs
persist under `$ADVERGE_STATE_DIR/literature/` (bounded to 100 per kind); API
uploads arrive as base64 JSON and pages never supply filesystem paths. The
console mounts a **Literature provenance** workspace inside Library → Docs
(`gui/frontend/literature-workspace.js`) over the same artifacts. Full usage and
boundaries are in `docs/literature_provenance.md`.

**Stage-scoped repair (option-1 re-entry).** `adverge/literature/repair.py`
routes citation-audit, dataset-curation and adversarial findings to the stage
that owns them (`dataset`, `references`, `integrity_screen`, `claims`), builds
a stage packet carrying the task/contract, canonical upstream evidence, the
stage's original output and structured problems + suggested fixes, and re-enters
only that stage. Untouched stages stay byte-identical; each revision records
one lineage (lineage id, parent/child hashes, changed stages,
resolved/new/persistent tickets, limits/spec gaps) and the loop stops on PASS,
no progress, or a repeated artifact hash (oscillation), restoring the best
revision. Deterministic renderers supply canonical references from the
audit/matched record (unverified entries end with
`UNVERIFIED (metadata unconfirmed).` and withhold DOI URLs), row-slice dataset
quotes, and integrity indicators (GRIM with printed scale, duplicates,
p-value clustering, conflicts, itemized unsupported attributions and
row-citation support, raw-data absence). Research synthesis re-entry uses
`adverge.retrieval.ac.run_panel(prior_synthesis=..., repair_tickets=...)` and
`synthesize.build_revision_prompt(..., findings=...)`, which pass the previous
grounded draft plus each ticket's problem, clause, evidence and suggested
solution. `adverge/pipeline/gate_repair.py` wires this into `run_pipeline`
automatically: after a blocking `workflow.apply_workflow_gate` receipt whose
reviewed artifact is the research report, findings route to the synthesis
stage, only that stage is re-entered, the report is rebuilt and re-gated in
bounded rounds (default 2), and the best revision/lineage is restored or the
result stays blocked. Security/process/escalated findings and other artifacts
without an owning-stage handler remain fail-closed (`gate_repair.status` names
`unavailable`/`escalated`). Diagram (Mermaid `flowchart`):
`docs/diagrams/literature-provenance.mmd`.

**Formal strictness + final verification + two-lead approval.**
`workflow.apply_workflow_gate` stacks the math-scoped layers inside the same
receipt: non-math work passes through untouched. `formal_strictness.py` adds
Lean escape-hatch, Python zero-float AST and LaTeX hygiene findings;
`final_verification.py` adds executable exact-verifier replay (`python3 -I -B`
and `-O`, `RLIMIT_AS`, byte-identical stdout, JSON float guard), Lean build +
`#print axioms` allowlist, and validation of Hostile Striker (different model
family, k/k mutation controls) and Blind Referee (isolated `paper.tex`/raw
certificates, clean-room checker SHA-256) receipts. Findings veto a critic
PASS. The content evidence gate also runs inside the workflow gate for
file-backed artifacts; deterministic `content_evidence`, `formal_*` and
`final_verification` findings route to the owning content stage (synthesis in
research; revise in siblings), so they follow the same bounded option-1 repair
return as critic findings. Security/process deterministic findings still
escalate. `run_pipeline` opens the Strategy/Publication Co-Lead charter before
dispatch (`strategy_charter.json`), keeps a two-way file mailbox
(`strategy_mailbox.jsonl`) through gate and repair, and after gate/repair
verifies the reviewed artifact SHA-256 against the gate receipt before
approving or holding promotion (`strategy_lead.json`); discovery and repair
cannot promote themselves. Diagram (Mermaid `flowchart LR`):
`docs/diagrams/adversarial-code-review.mmd`.

## Design intent

The console is a meta-harness, not a single-model chat wrapper. Provider records
and harness bindings are separate routing inputs; selectable adversarial modes
shape how many attempts, critiques and reviews a stage receives; and
evidence/verification gates decide what is accepted. Bounds are explicit
(round, session wall-clock, context and handoff budgets), so a loop cannot
silently grow without limit. Cost and acceptance are separate facts: an
efficiency receipt reports cost per delivered or accepted artifact only when
both are measured, and missing values stay `null`. The console labels
declared-but-unbuilt surfaces and declared diagnostics distinctly instead of
inventing healthy values; formal-artifact assurance and Rocq4All kernel checks
apply to exported formal artifacts, not to arbitrary prose.

## One process, four surfaces

```
                    ┌─────────────────────────────────┐
  browser ─────────►│  gui/backend/main.py            │
                    │  ThreadingHTTPServer            │
 native window ───►│  ROUTES: 151 method+path pairs  │───► adverge/ (engine)
  (WebKit, same URL)│  static console from disk       │
                    └─────────────────────────────────┘
                       ▲   ▲            ▲
  TUI ── adverge_tui ──┘   │            └── CLI ── peerforge … ──┘
  (HTTP + SSE, loopback)   │                 (imports the engine directly, no HTTP)
```

* **The server** is stdlib only: `ThreadingHTTPServer` with a `Handler` whose
  `ROUTES` table maps `(method, path)` to a handler that takes a parsed JSON body
  and returns `(status, payload)`. There is no web framework in the tree, so the
  router's contract is the table's.
* **The console** is served as static files from `gui/frontend/`, with a client
  route fallback so `/research` and friends answer with the page rather than a
  404. Panels mount lazily and read their data from `/api/v3/…`; a panel's
  `/api/v3/<name>/stream` is answered before the router, from the same read
  route, so a panel that asks for a stream and one that asks for a read never
  disagree.
* **The native window** is a Tauri v2 WebKit shell pointed at
  `http://127.0.0.1:8593` (`native-gui/window/tauri.conf.json`, 1440×900). It is
  a window over the same console, not a second implementation: `custom-protocol`
  is a default feature so a release build loads the page instead of a dev URL,
  and the launcher falls back to opening the console in a browser when the
  binary is absent. `PEERFORGE_URL` navigates the mapped window at runtime, which
  is how it hosts a checkout on another port without editing the config. The host
  also owns printing: `pf_print` runs `WebKitPrintOperation` on the live view —
  Tauri's own print command is macOS-only — and a load-time shim routes the
  page's existing `window.print()` to it, so the shared canvas is unchanged.
  Saving final-output files also belongs to the window, because the console
  service runs as `peerforge` and cannot write the desktop user's directories:
  `pf_choose_save_dir` opens the system folder chooser and `pf_save_file`
  writes the prepared bytes atomically into the chosen folder (plain file
  name only, absolute existing directory only). The capability grants that
  pair through `permissions/save.toml`.
* **The stdlib window** (`native-gui/native_shell.py`) is the dependency-free
  fallback: it reads `native-gui/nav_contract.tsv` (generated from `nav.js`) and
  renders the same information architecture, vitals row, inspector column and
  integration graph in Tk.
* **The CLI** (`peerforge/cli.py`) imports the engine directly and never talks to
  the server. Its commands render for a reader on a tty and emit the payload when
  stdout is not a terminal.
* **The TUI** (`adverge_tui/`, entry `python3 -m adverge_tui` or `peerforge tui`)
  is an additive fourth client of the same local API. It is stdlib-only
  (`curses` + `urllib`), imports no engine module, never writes task files and
  never sends process signals. It calls only the reviewed route allowlist in
  `adverge_tui/policy.py`, validates loopback service URLs, sends no `Origin`
  header, and requires explicit confirmation for every write. The native
  prompt-first shell renders a transcript with a persistent bottom composer,
  compact header/footer and on-demand slash/overlay focused views (Research,
  Runs, Library, Observatory, Settings, Guide), canonical `run-contract` status
  words, mode-aware round/chain/phased/task-tree lanes (rounds phase sequence
  from the mode plan; honest missing-data states), SSE `/api/v3/events` with bounded
  reconnect/backfill plus polling fallback, session auto-resume and
  deterministic `--once --fixture` snapshots. The earlier
  "no TUI" scope note was superseded by the reviewed additive TUI design plan;
  the web console, native window and CLI remain unchanged.

## Launcher, desktop entries and service lifecycle (PART 495)

The canonical terminal entry is `research` (prefixed alias `pf-research`, installed
as a symlink to the same wrapper); both execute `peerforge.launcher`
(`peerforge/launcher.py`). Legacy
`/usr/bin/peerforge` and `/usr/bin/peerforge-adverge` remain installed and
unchanged. `peerforge tui` remains a delegated compatibility command.

* `research` with no args on an interactive TTY checks
  `GET /api/v3/deployment/status` on the loopback URL, reuses a healthy service
  or starts the existing user-owned `peerforge serve --headless` entry point
  detached (no sudo, no shell, loopback bind, cwd at the user state root), waits
  bounded for readiness, then launches `adverge_tui` with `--service URL`.
  Startup is serialised by an advisory `flock` plus `service.pid` and
  `service.log` under `<state_root>/launcher` (overridable with
  `PEERFORGE_LAUNCHER_DIR`); concurrent launchers wait and reuse the service.
  The launcher never kills a service or active run on exit.
* `--tui` passes TUI arguments through; `--once` renders a deterministic plain
  snapshot with no curses and never auto-starts a service; `--web` opens the web
  console with `xdg-open` (named `browser_unavailable` error if absent); `--gui`
  opens the native window when installed, else the browser; `--serve` delegates
  to `peerforge serve` with its arguments preserved; `--service URL` attaches
  only and never autostarts; `--no-start` fails clearly with a
  `research --doctor` hint; `--doctor` prints health/identity, version/build,
  state/config/launcher paths, loopback/auth notes and compatibility without
  printing secrets. Non-TTY no-args prints a usage error (exit 2) and never
  enters curses.
* Desktop entries: `peerforge-adverge.desktop` (updated existing file) is
  `Name=Research (GUI)`, `Exec=research --gui`, `Terminal=false`,
  `Icon=peerforge-adverge`; `peerforge-adverge-tui.desktop` is
  `Name=Research (TUI)`, `Exec=research --tui`, `Terminal=true`,
  `Icon=utilities-terminal`, `TryExec=research`. The user-guide entry stays
  separate as `peerforge-adverge-guide.desktop`; packaging installs both entries
  and commands and `postinst` refreshes the desktop and icon caches. The product
  icon is a flat geometric mark (SVG source `docs/user-guide/images/readme-icon.svg`;
  window PNGs 32/128/256; packaged as 128x128 `peerforge-adverge.png`).
* Data locations: tasks, reports, exports and `tasks/<id>/context/orbital_memory.jsonl`
  stay under the service-resolved user state/task root; the launcher writes only
  its `service.lock`, `service.pid` and `service.log` under the user state/cache
  `launcher/` directory. Provider keys are never read or printed by the launcher.

The launcher flow is Mermaid `flowchart LR` in
`docs/diagrams/launcher-flow.mmd` and Mermaid `sequenceDiagram` in
`docs/diagrams/launcher-sequence.mmd` (mirrored under `design/architecture/`):

```mermaid
flowchart LR
  U["Operator / desktop icon"] --> L["research / pf-research (peerforge.launcher)"]
  L -->|"--service / --no-start"| H["GET /api/v3/deployment/status"]
  L -->|"TTY default / --web / --gui"| E["ensure_service: reuse or user-owned autostart"]
  E --> H
  E -->|"lock / pid / log in user state launcher dir"| S["peerforge serve --headless (loopback, no sudo)"]
  E -->|"healthy URL"| T["adverge_tui"]
  E -->|"--gui"| G["native window or xdg-open"]
  E -->|"--web"| W["xdg-open web console"]
  L -->|"--serve"| V["peerforge serve (legacy args)"]
  L -->|"--once"| O["TUI snapshot (no curses, no autostart)"]
  L -->|"--doctor"| D["health / paths / auth / build (no secrets)"]
```

```mermaid
sequenceDiagram
  participant U as Operator
  participant L as research launcher
  participant H as Loopback service
  participant F as Launcher state dir
  participant C as TUI / GUI / web
  U->>L: research [--tui|--gui|--web|--once|--doctor|--serve]
  L->>H: GET /api/v3/deployment/status
  alt reachable
    H-->>L: healthy payload
    L->>C: launch with --service URL
  else unavailable and autostart allowed
    L->>F: flock service.lock
    L->>H: re-check health under lock
    L->>H: spawn serve --headless (detached)
    L->>F: write service.pid, append service.log
    loop bounded readiness
      L->>H: health probe
    end
    H-->>L: healthy
    L->>C: launch with --service URL
  else attach-only / --no-start / failed
    L-->>U: named failure + research --doctor hint
  end
```

## Package layers

`adverge/` is organised so that dependencies point one way. The authoritative
list is `adverge/architecture/layers.yaml`; `doctor --layers` fails on drift, and
`docs/architecture_layers.md` carries the stack and the cycle inventory.

| Layer | Packages |
| --- | --- |
| L0 | `adverge.lib` |
| L1 | `config`, `bus`, `invariants` |
| L2 | `memory`, `knowledge`, `subsystems`, `integrity`, `trace`, `observability`, `pattern_observatory.sources`, `blind_spots` |
| L3 | `phases`, `contracts` |
| L4 | `modes` |
| L5 | `orchestrator`, `orchestration` |
| L6 | `pipeline` |
| L7 | `gui.backend`, `cli` |

A lower layer may not import a higher one. One transitional allowlist entry
remains (`orchestrator → pipeline`, the PART 281 compat shim).

## The research path

```
prompt ──► INGESTION ──► evidence gate ──► dispatch ──► adversarial rounds
                                                            │
                    references/ ◄── retrieval adapters ◄─────┤
                                                            ▼
                                              verification ──► publish / refuse
```

* **Retrieval** (`adverge/retrieval/`) speaks to fifteen adapters: eleven active
  network adapters (clinical_trials, openfda, crossref, europe_pmc, openalex,
  pubmed, wikipedia, arxiv, huggingface_papers, biorxiv, medrxiv), the optional `semantic_scholar` adapter (GAP-CITE-03; the `academic`
  type loads it only when its block is enabled, and the read-only citation
  graph client beside it is `adverge/references/s2_client.py`), the
  `library` adapter (PART 373) that searches the curated shelf with no network
  request and no key, and two disabled gateways (`deepseek_search`,
  `deepseek_fetch`)
  that are configured with `enabled: false` and a `null` endpoint until an
  operator supplies one. Every adapter records a verdict —
  `ok`, `empty`, `blocked`, `rate_limited`, `error`, `budget_exhausted`,
  `key_unset`, `endpoint_unset` — and the run keeps going with what answered.
* **Fetched page text is cleaned before it is stored.** A reader that renders a
  JS-heavy publisher page returns the page framework's own metadata too. The
  search-result and fetch paths run `clean_page_text()`
  (`adverge/retrieval/adapters.py`), which drops a marker only when it carries a
  machine-shaped value — a render-host component id, an integer loading time, an
  ISO render date, a `Has…` boolean — and collapses the blank runs they leave.
  Prose survives; an evidence pane shows the article, not the renderer. Excerpts
  stored before this rule keep their text: a run records what it read.
* **Claim selection is question-gated.** The extractive selector scores a
  sentence on how result-like it reads, which says nothing about whether it
  answers the question; before 2026-12-13 a run about a damped travelling wave
  quoted a collared-flycatcher migration study. `_pick_findings` now drops a
  source whose text and title share no five-character stem with the question,
  and orders sentences inside a surviving source by that overlap before the
  quality score. The gate is lexical and blunt by design, so it never empties a
  run that has material: if it would remove every claim, the ungated selection
  runs and `counts.relevance_gate` says `fallback_no_overlap`. The diagnostics
  (`relevance_gate`, `off_topic_dropped`) travel in the report counts, and
  synthesis calls the same selector with the same question so prose cannot cite
  a claim the report dropped.
* **Rounds** are wall-clock bounded (`round_wall_clock_seconds`) and the session
  is bounded too (`session_cap_seconds`, `max_cost_usd`). Spend is reported as
  measured or as `not measured`; a rate that was never declared is not invented.
* **Evidence** lands in `references/` (curated files, images, links) and in the
  task directory; the doctor reports how much of it is grounded.

**Refusal accounting** (`adverge/retrieval/refusals.py`, PART 412). A refusal is the
pipeline deciding not to answer, and it is written down with a code from a closed
enum. The code decides whether the refusal is reviewable: an `input` refusal
(an empty question, a source selection that names nothing) cannot be overturned,
a `content` refusal (no results, no full text) can be. `scripts/refusal_audit.py`
joins refusals to their reviews and reports `wrong / reviewed`; with no review the
rate is `null` and `unreviewed` is counted, because "nobody looked" and "none were
wrong" are different facts. A refusal recorded at the `report` stage is
`post_terminal`: the run had already produced its artifact, so it is not evidence
that the run could not answer.

**Failure triage** (`adverge/retrieval/fingerprints.py`, PART 412). A fingerprint
says *where* a failure is, so identical failures group into one class: a retrieval
failure is `round<n>:<adapter>:<verdict>`, a claim failure is
`<verdict>:<span_basis>:<source family>`. The source **family** rather than the
source id is deliberate — grouping by the full id gives every claim its own class
and the triage becomes a list of one. A fingerprint is derived only from fields the
record carries; an absent field makes the row `unfingerprintable` with a reason and
is counted, never merged into a wildcard. `scripts/failure_triage.py` prints one
line per class, ordered by count. Measured on the recorded corpus: **451 retrieval
failures in 16 classes**, the largest being `round2:openfda:empty` at 181.

**Verdict revision** (`adverge/retrieval/adjudication.py`, PART 412). A verification
verdict is a claim, and a claim can be wrong — TheoPhysEval's experts found subtle
errors in their own reference solutions. A reversal names a basis from a closed set
(`source_retracted`, `source_corrected`, `extraction_error`, `entailment_error`),
two distinct checker identities, and an evidence SHA the task actually holds. The
original verdict is never overwritten: `report.json` keeps what the gate wrote and
gains `adjudicated_verdict` beside it, so the counts still describe the gate and a
reader sees both. `report.md` carries a *Verdicts a review changed* block; a
reversal that changes nothing is recorded but not counted as a reversal.

**The research workbench** (`gui/frontend/research-workbench.js`, PART 373) is a
renderer over that same task directory: tree, report and evidence are three views
of one session, not three stores. It opens no stream and owns no state; the
writers are `adverge/retrieval/loop.py` (session, trace), `report.py` (report,
claims, verification), `plan.py` (the approved plan) and `steering.py` (queue and
ledger). A report exists only once the run is terminal — `report.ensure_report`
refuses a live phase, so a reader cannot cause one to be authored mid-run — and
every finding is an exact span of a retrieved record, measured in the text a
reader sees and carrying `span_basis` plus the source SHA-256 when tags were
stripped. Operator and maintainer detail: [`research_workbench.md`](research_workbench.md).

**The pipeline spine** (`adverge/retrieval/progress.py`, PART 385) is the status
frame's second reading of the same task directory. It names eight stages —
`prompt`, `literature_review`, `refutation`, `evidence_assessment`,
`prompt_optimization`, `synthesis`, `verification`, `report` — and derives each
status from the stage pointer `ResearchSession.set_stage` writes plus the
artifact that stage owns. Its event list is assembled from
`retrieval_trace.jsonl`, the approved plan, the round records,
`citation_graph.json`, `prompt_optimization.json`, `verification_result.json`
and `report.json`; a missing measurement is `null` and a missing artifact is
`unrecorded`, never a synthetic zero or a claimed completion. The browser
renderer is `gui/frontend/pipeline.js`, which listens to the same
`pf:research-state` event the workbench reads and opens no stream.

**Paper-guided exploration** (`adverge/research/paper_guidance.py`) is an
additive path inside the research loop: after the ranked records are known and
before synthesis, it deterministically builds a research dependency graph from
those records, selects PESTO-style decision tasks (`literature_to_gap`,
`gap_to_method`, `method_to_experiments`, `results_to_analysis`, and mixed-context
rules), derives rubric criteria from the selected reference evidence, and scores
candidate next-step proposals. Its record is written to `paper_guidance.json`,
carried in `research_session.json`/`report.json`, and rendered as
**Paper-guided exploration** in `report.md`; candidates are explicitly labeled
unverified research proposals, never evidence claims or citations. The path
runs only when the selected source route has scholarly material (`academic`,
`library`, `biomedical`, `clinical_trials` or `regulatory`) — a web-only
culture, sports, business, legal or creative run omits the section — and is
controlled by the additive `paper_guidance` config block. The existing
retrieval, claim binding, synthesis and adversarial paths are unchanged.

**Long-context field stack** (`adverge/runner/context_field.py`). The shared
context plan composes an optional SGF-inspired layer without replacing any
existing bound: exact anchors/system/instruction cells are never merged, the
recent window remains exact, older entries are represented in a fixed number of
mass-weighted gist wells (similar entries merge first), and every exact retired
record is appended to the task's JSONL orbital memory
(`tasks/<id>/context/orbital_memory.jsonl`, 0600/atomic-style append with
fsync). A query-time rare-term recall brings exact records back into a bounded
recalled pool; `context_plan.bound_text`, `prepare_prompt`, and chain `plan`
keep accepting `use_field` (off by default for direct callers, enabled in the
shipped `context_field` block). Existing ladder/provenance/window-fitting and
all current compaction guards remain in force; `context_field` is enabled in
`config.json` for research and coding and wired into their harness/chain prompt
paths, with the shared module and chain path carried by the three sibling
products. The flow is a Mermaid `flowchart TD` in
`docs/diagrams/sequential-context-ladder.mmd`, Mermaid `flowchart LR` in
`sequential-context-triggers.mmd` and `cross-mode-context-rule.mmd`, and the
data-location boundary is Mermaid `flowchart LR` in `diagrams/data-locations.mmd`;
task-local orbital memory stays under the user state/task root at
`tasks/<id>/context/orbital_memory.jsonl`, never in the package or workspace roots.

**The post-literature scope review** (`adverge/retrieval/prompt_optimizer.py`)
writes `prompt_optimization.json` after assessment and before binding. It counts
what the run actually acquired and recommends a depth and focus terms for a next
run; it never rewrites the run that produced it. **The citation-context pass**
(`adverge/retrieval/literature.py`) is the opt-in, bounded Semantic Scholar read
that writes `citation_graph.json`; this repository enables it for two sources,
the module default is off, and any provider failure is an `unavailable` record
rather than a failed run. The two artifacts are additive: the report already
read `citation_graph.json` from PART 380.

**Local engines and per-model context** (PART 386). `adverge/routing/local_discovery.py`
probes Ollama, llama.cpp, vLLM, Magnitude and Strata. Strata is read from `/api/serving`
(is it listening), `/api/models` (library state; only `state: loaded` is
runnable) and `/v1/models` (the runtime row and its `context_length` /
`meta.n_ctx`). A listening Strata with no model is reported with an empty model
list and that reason, never as an available model. The shared selector
(`scripts/local_engine_selection.py`) stores `context_window` beside the active
engine/model, and `adverge/runner/context_budget.py` fits each adversarial phase
prompt to the mapped model's window before the spawn. The local fallback roster
is `minicpm5-2b:q4` then `lfm2.5-thinking:1.2b`, both at 4096; a local model
with no published window is assumed to be 4096 and marked `context_assumed`.
The tuned Strata engine (`qwen4-35b-a3b-compact`, port 8080) publishes a 32,768
window and is manual and exclusive, never a fallback; the tuned Magnitude engine
(Qwen4 35B-A3B IQ2_S, port 10100) likewise. Both are driven through the
`~/.local/share/local-llm/local-llm` arbiter (see *Local inference engines and
the local-llm arbiter* below). A cloud record keeps its own window. The fit keeps the phase head,
the output tail and a structure-aware middle (headings, citations,
measured/contrary claims), exposes `PEERFORGE_CONTEXT_WINDOW` to the harness,
and leaves an unknown cloud window untouched. The same probe and context
contract are carried by the four sibling repositories, and the shared selection
is left on Ollama · MiniCPM5-2B at 4096.

**The phased structure** (`adverge/orchestration/phases.py`, PART 488) is an
integral orchestration layer and an opt-in AC mode (`swarm_phased`): three
isolated exploration passes, a four-member team whose first round is blind and
whose later rounds see only the preceding round's notes, one fresh judge that
receives the task and the result under review and nothing else, and a bounded
retry that samples an archived attempt and carries the ruled-out directions into
a new exploration. The attempt records literal agreement metrics (distinct
fingerprints, identical pairs, token overlap) as telemetry, never as an
acceptance gate; only one explicit `ACCEPT` accepts and an exhausted run writes a
gap report. The mode composes `swarm_solo` research passes, so it adds no second
pipeline. Operator detail is [`swarm_phased.md`](swarm_phased.md).

**The task-tree swarm** (`adverge/modes/swarm_tasktree.py`) is the selectable
lead/helper AC mode built on the shared five-table `TaskBoard`: members are
roster harnesses with saved `lead` + `helper-1..helper-N-1` roles; one lead
plans statements, assigns and periodically reviews/reassigns; helpers claim
ready leaves with leases, split a too-large leaf into bounded children, and
land results with artifacts that roll up to the root; wall/call budgets and
time-remaining reminders are explicit, the action monitor wraps each call, and
the board persists for resume (`coordination/board.json`). Each role resolves
its harness's provider/model route before work starts; the CLI/console
`research run --mode swarm_tasktree` branch dispatches through `run_pipeline`,
saves `result.json`, and the Research status route reports the tree state.
Existing orchestration runners improve through the same tree by default via
`adverge/orchestration/task_coordination.py` (`coordination` block in results,
opt-out `coordination: false`). Operator detail:
[`swarm_tasktree.md`](swarm_tasktree.md); role/route diagram (Mermaid
`flowchart`): `docs/diagrams/swarm-tasktree-role-routing.mmd`.

**The chained handoff** (`adverge/runner/chain.py`, PART 374) is the one AC mode
that is not `run_plan`: a `swarm_sequential` run resolves the workflow's active
pool, validates a no-repeat ordered sequence, then runs one agent per step in a
detached worktree of *this* repository, committing on `seq/<task_id>` after the
runner's own verification. Records live under `tasks/<id>/seq/`; the operator's
branch and tree never leave their branch, and `peerforge research apply` is the
only path that moves the promoted step into it. Supporting modules: `chain_lock.py`
(cross-process 4-slot file lock), `handoff.py` (the pinned, hashed prompt
contract `adverge/contracts/sequential_handoff.md`), `adverge/pipeline/apply.py`
(the five apply preconditions). The Part is normative for the status/stop-reason
enums and the 24 `E_SEQ_*` refusals; operator detail is
[`swarm_sequential.md`](swarm_sequential.md).

**The OpenAI-compatible shim (P2/P3).** `gui/backend/connections_routes.py`
exposes `POST /api/v3/chat/completions` and `GET /api/v3/models` over the same
provider records `adverge.inference.chat` uses. It is a direct model call, not
an AC run: it writes no chain and does not claim a gate ran. `GET
/api/v3/connections` feeds the standalone `/connections.html` page (one model
dropdown, the configured harness command, and the three config
paths). The router's origin check and loopback-bind policy apply; neither read
returns a key.

Since PART 479 the step prompt also carries **what the earlier steps wrote**: the
accepted steps' own `message.txt` reports, chronological with the newest last,
each line quoted (a report is untrusted data and must not be able to form a
heading or table row), each message redacted with the log-tail patterns, the whole
block bounded by `prior_outputs_max_chars` (6000 default) with the oldest dropped
first. `prior_outputs` selects `accepted` (default), `latest` or `off`; every step
record states `{steps, chars, truncated, mode, tiers}`.

Since PART 480 the reduction is a ladder rather than a single lever: `verbatim`
→ `distill` → `fold` → `ref` → `drop`, descending only as far as the budget
requires, newest-first with the residual spent nearest-first so the oldest falls
off first, and never with an older report carried in more detail than a newer
one. Inline media — a `data:` URI or an embedded base64 body — is never carried:
it is replaced by `[media: alt -> path]` and counted, because a prompt is the one
place a binary cannot be used for anything. This is state under a budget, not
an append-only transcript: PART 140 measures the transcript's `O(T²)` cost, and the
chain is designed not to pay it.

Mode ids, their labels, the three accepted spellings and every normalisation
call site are in [`MODE_NAMING.md`](MODE_NAMING.md). The per-repo porting facts
(`PORTED_MODES`, `NOT_PORTED_MODES`) live in `adverge/modes/registry.py`; the
shared alias table is `adverge/modes/aliases.py`.

## AC modes and capabilities (Part 403)

`adverge/modes/registry.py` declares `AC_MODES` (six here) and
`SELECTABLE_MODES` (`PORTED_MODES ∩ AC_MODES`); `adverge/orchestration/
capabilities.py` is the single honesty point for Batch, RSI and System.
`available` is measured from the runner import, `integral` from the declared
integral module, and `entry` is the resolved module:symbol. The three ids keep
their legacy `--mode` route (recorded as a capability use) while the selector
offers only the six AC modes. All three now
report `integral: true` for Batch, RSI and System. See
[`../assets/diagrams/mode_capability_split.mmd`](../assets/diagrams/mode_capability_split.mmd).

## Agent plan and last-run evidence (AG1–AG8)

`adverge/membership/agent_plan.py` resolves one plan per AC mode from the
roster, matrix state and saved `modes.<mode>` block; the engine freezes that
plan and every generation attempt in `result.json`. `gui/backend/
agent_plan_routes.py` answers `GET /api/v3/agent-plan` with every plan, the
harness route snapshot (`routes`, provider/model/bound state only, no keys) and
the newest run's planned-vs-actual evidence; `POST /api/v3/agent-plan`
validates one mode before `adverge/config/write.py` writes it through a
temporary file, fsync and `os.replace`. Neither handler calls a model or
resolves a credential.

`swarm_tasktree` uses the same plan editor: its `roles` are a bijection over
the selected harnesses (`lead` + `helper-1..helper-(N-1)`), the editor swaps two
slots when a harness is reassigned, and each role shows the provider/model from
its harness route. `providers_routes.route_rows`/`routes_payload` include
`task_tree`/`task_tree_roles` so the Providers & routing table shows which
harnesses serve Task Tree roles; the Task Tree runner resolves each harness
route (mapping first, then matrix/config) and refuses an unrouted harness before
creating the board. The Last run card is a read of the newest
`tasks/<id>/result.json`; a run with no frozen plan says so and shows only its
actual attempts.

```mermaid
sequenceDiagram
  participant Eng as AC engine / Task Tree runner
  participant Plan as Plan resolver
  participant Cfg as modes config
  participant Route as harness route resolver
  participant API as /api/v3/agent-plan
  participant Routes as /api/v3/providers/routes
  participant UI as Settings / Agents + Providers
  participant Rec as newest result.json
  Eng->>Plan: resolve_plan(mode, config, roster)
  Plan->>Cfg: read modes.<mode> (roles lead/helper-N)
  Plan-->>Eng: selected / roles / preferred / fallback
  Eng->>Route: resolve each role harness -> provider record + model
  Route-->>Eng: route (or named refusal)
  Eng->>Rec: write agent_plan + agent_attempts + task_tree
  UI->>API: GET /api/v3/agent-plan
  API->>Plan: plans_for_modes(config, roster)
  API->>Routes: route_rows(config)
  Plan-->>API: one plan per AC mode
  Routes-->>API: provider/model/bound + task_tree_roles
  API->>Rec: latest_run + newest result.json
  Rec-->>API: frozen plan + actual attempts
  API-->>UI: plans + routes + last_run (planned vs actual)
  UI->>Routes: GET /api/v3/providers/routes (Task Tree role column)
  UI->>API: POST /api/v3/agent-plan (Save)
  API->>Plan: validate_plan_payload(mode, body)
  Plan-->>API: normalized mode block (Task Tree roles bijection)
  API->>Cfg: write_mode_plan (temp, fsync, os.replace)
  Cfg-->>API: receipt + config_path
  API->>Plan: resolve_plan after reload
  Plan-->>API: saved plan
  API-->>UI: saved plan + receipt
```

## The verifier and the invocation lifecycle (Part 403)

`swarm_verifier` is a selecting plan (`select="best_of"`): each eligible cell
produces one independent candidate, the research claims gate screens each one,
and a verifier chooses only among survivors. A stalled or stopped verifier gets
one fresh attempt with the compact handoffs; the winner is recorded with
`winner_accepted` true only when the gate passed. The retrieval judge keeps its
own multi-judge topology.

`adverge/runner/invocation.py` records one `InvocationScope` per spawn:
preflight/start checkpoint, context reading (70% refresh, 85% compact, 92% stop
where accumulation is visible), effect ledger, stall tick and a bounded,
redacted handoff. `run_plan` opens a scope for every spawn outside the selecting
plan; the verifier's candidate and selection scopes are created in the selection
block. An invocation with no effect is not complete, and a scope never creates a
missing task directory.

**The stage registry** (`adverge/retrieval/stage_modes.py`, PART 401) is the one
classification of research's steps. `synthesis` and `entailment_judge` are `M`
and carry a mode; `prompt`, `refutation`, `assessment`, `prompt_optimization`,
`verification` and `report` are `D`; `literature_review` is `X`. Only the two
`M` rows render a control. The request carries `stage_modes` and
`utility_modes`; the session resolves both into `stage_plan` before round 1.
The judge stage runs one judge for Solo/Sequential, two for Relay/Sidekick and
three for Convergence/Verifier, and merges conservatively: available judges
must agree, a true/false split abstains, all false rejects, and an unavailable
judge is named and casts no vote. `synthesis.json` records `calls_made` and a
`stage_ledger`; the budget reserve is
`synthesis_calls × (1 + judge_worst_calls)` and settlement releases unused
slots. The composer reads the same registry through `GET
/api/v3/research/modes`; no second stage list exists.

## Harness trust (Part 413)

`adverge/integrity/harness_trust.py` is the one module that decides what an
adversarial run may claim. Four predicates, each deterministic and free of model
calls:

| predicate | answers | consumed by |
| --- | --- | --- |
| `prohibited_name` / `prohibited_command` / `validate_records` | is this harness, command, model, provider or host excluded? | registry load, `run_plan` (entries and resolved routes), `build_record`, the pool gate, the config validator, the lesson sink, the workspace invariant, the spec linter, the repo audit |
| `assess_pool` | how many model families are behind these members? | `run_plan` (the `run_class` decision) and `/api/v3/integrity/status` |
| `critique_coverage`, `assess_drafts` | did every critic answer, and are the drafts distinct? | the round loop and `accept_converged_verdict` |
| `ArtifactChain` | were these artifacts edited after the run read them? | `_write_draft`, `_save_result`, the integrity route |

`neutralise` and `fence` sit beside them and are what keeps a peer's draft data
rather than structure. A withheld claim never discards the work: the run
completes, the deterministic gate decides the winner, `run_class` becomes
`unaudited`, and `result.json` carries `integrity` with every reason.
[`harness_trust.md`](harness_trust.md) is the operator contract, including the
four things the layer does not promise.

## The all-mode handoff (Part 405)

`adverge/runner/mode_handoff.py` is the generic record every AC mode writes under
`tasks/<task_id>/mode_handoff.json`: goal, constraints, refs, last phase,
accepted artifact refs, pending work and the last error. `run_pipeline` prepares
it before dispatch and finishes it before returning; `run_plan` adds plan-start
and result checkpoints. A run with `resume_from_handoff` receives the bounded
record instead of the prior transcript. The sequential chain keeps its pinned
`runner/handoff.py` contract and `seq/handoff.json`; this record is additive.
See [`MODE_HANDOFF.md`](MODE_HANDOFF.md) and
[`diagrams/mode-handoff.mmd`](diagrams/mode-handoff.mmd).

## Application data architecture (2026-12-15)

The application is self-contained in this repository root. Shipped code, configuration defaults, assets and documentation are read-only inputs; user data and runtime state live outside the application package.

| Layer | Where it lives | Notes |
|---|---|---|
| Shipped defaults | `config/`, `assets/`, `docs/` in the application package | read-only; never overwritten by normal use |
| User data and state | shelf: `$ADVERGE_LIBRARY`, `references.dir`, or the per-user state root `~/.local/state/peerforge/adverge-research/references`; state: `$ADVERGE_STATE_DIR` or `~/.local/state/peerforge/adverge-research`; installed service: `/var/lib/peerforge/` | uploads, shelf, tasks, ledgers, logs, provider records and caches stay on the user's machine |
| Optional user workspace | an absolute writable folder chosen in Settings -> Data workspace, or `--workspace PATH` for one run | curated writes go to that folder; runtime state stays in the user state root; an invalid path is an explicit error with no silent fallback |

The GUI and local API write only through the runtime data resolver. Shipped defaults remain read-only and are merged with the active private layer at load time. Every save returns and displays the exact saved path. Nothing the user adds is uploaded to GitHub, and the application package contains no personal data.

Diagram sources:
- flowchart LR: [`docs/diagrams/data-locations.mmd`](diagrams/data-locations.mmd)
- sequenceDiagram: [`docs/diagrams/data-location-write-path.mmd`](diagrams/data-location-write-path.mmd)
- stateDiagram-v2: [`docs/diagrams/data-location-decision.mmd`](diagrams/data-location-decision.mmd)
- classDiagram: [`docs/diagrams/data-location-workspace-binding.mmd`](diagrams/data-location-workspace-binding.mmd)
- user-guide visual: [`docs/user-guide/images/data-locations.svg`](user-guide/images/data-locations.svg)

## Identity, vitals and the trace routes (PART 358)

Four reads are additive to the surface the console had before:

| route | reader | answer |
| --- | --- | --- |
| `GET /api/v3/identity` | `main.identity()` | pid, port, `started_at`, `uptime_s`, the tree it serves, the commit, whether the tree is dirty |
| `GET /api/v3/vitals` | `vitals.cells(destination, payloads)` | one cell per fact for each of the five destinations, reduced from the readers below; `as_of` names when it read |
| `GET /api/v3/trace/timeline` | `vitals.summary()` + `vitals.ladder()` | the newest `tasks/*/retrieval_trace.jsonl` bucketed by six minutes, one row per adapter, and the five-rung authority histogram |
| `GET /api/v3/vitals` (refusals) | `dispatch()` | 405 + `allow` for a wrong verb; 404 JSON for an unknown path |

`vitals.py` is deliberately two pure reducers plus one root-picker: `cells()`
never invents a zero (an absent field is `None` and the words "not measured"), and
`adapters()` rejects a negative duration or size and counts the row as
unreadable rather than printing it. Each reader is fetched once per request even
when two destinations name it, so one payload cannot carry two snapshots of the
same file.

### Library reports and the live run word

`POST /api/v3/research/reports` is the read behind Library's Reports list. With
no body it returns the newest 25 `tasks/<task_id>/report.md` files (title from
the first `# ` heading, path, bytes, mtime); with `{"task_id": ...}` it returns
that report's markdown, capped at 256 KiB. The task id is validated as one path
segment (`[A-Za-z0-9][A-Za-z0-9._-]{0,200}`) and resolved under the tasks root,
so a client path is a 400 and never a read. `panels.js` mounts the list outside
the streamed docs facts, so a status frame repaint cannot close a report the
operator opened. The list has a filter and a Refresh control: a run that
finishes while Library is open appears on Refresh (the panel has no report
stream), and a long history is filtered by title or task id client-side.

```mermaid
sequenceDiagram
    autonumber
    actor Operator
    participant Library as Library panel (panels.js)
    participant Router as stdlib router (main.py)
    participant Reports as h_research_reports
    participant Tasks as tasks/<task_id>/report.md
    Operator->>Library: open Library
    Library->>Router: POST /api/v3/research/reports {}
    Router->>Reports: body = {}
    Reports->>Tasks: glob("*/report.md"), newest 25
    Reports-->>Library: reports[] (task_id, title, path, bytes, written_at)
    Operator->>Library: click a report row
    Library->>Router: POST /api/v3/research/reports {task_id}
    Reports->>Reports: validate one path segment
    alt not a task id
        Reports-->>Library: 400 validation_failed
    else resolved under the tasks root
        Reports->>Tasks: read_bytes()[:262144]
        Reports-->>Library: markdown
        Library-->>Operator: structured Markdown reader with Close
    end
```

The carried diagram is [`diagrams/library-reports.mmd`](diagrams/library-reports.mmd)
(Mermaid `sequenceDiagram`).

The header's run word (`#pf-run-indicator`), the footer's `run:` cell and the
vitals strip's `phase` cell are painted from the same `pf:run-state` event the
workbench already publishes. Before this, the header was written once at mount
and the strip only on load, so a run that finished at 09:04 still read `idle`
and `acquiring` at 09:08 until a full reload.

`main.py` also carries the response policy every route shares:
`X-Content-Type-Options: nosniff`, `Cross-Origin-Resource-Policy: same-origin`,
`Referrer-Policy: no-referrer`, and the CSP as a header on HTML. A request whose
`Origin` is not loopback is refused for reads as well as writes (`origin_allowed`,
loopback-only by policy). `HEAD` runs the GET path and drops the body.

## The console's integration graph

`gui/frontend/nav.js` owns two declarations beyond the rail: `FEEDS` (what each
surface reads and what reads it) and `PLACEMENT` (`standalone` / `nested` /
`grouped`, with the parent for a nested surface). Both are exported into
`native-gui/nav_contract.tsv` as `feed` and `place` records, so the web shell, the
Tk window and the Rust parity core (`native-gui/src-tauri`) read one graph. The
graph is validated for acyclicity and for reverse edges on both sides.

## Observability

`gui/backend/metrics.py` records one sample per API response — path, status,
duration from the request line — in a bounded, lock-protected ring. The status
route reduces the window to p50, p99, an error rate and a throughput, and returns
them twice: as sentences for a reader and as `numbers` for the six tiles the
panel draws. Two rules make the numbers usable: an empty window is `None`
(rendered `no samples yet`), never `0`, and percentiles are nearest-rank.

Health is a separate route (`/api/v3/integrity/status`, five checks, three
states). The shell maps it once and the hub, the tier-1 card and the inspector
all read the same totals — so the Observatory can say `1 check(s) could not be
measured` instead of the permanent `Cannot read the health checks` it printed
when it asked the latency route for a health field. `docs/observability.md` has
the details and the edge cases.

## Localisation

The three panes have three jobs, and the split is the reason the page has one
subject at a time:

* **Scope** — `.pf-rail`, this destination's surfaces only, with a filter over
  them (`applyFilter` in `rail-tiers.js`), a count, three tiers and the register
  of declared-but-unbuilt surfaces. It never lists another destination's panels,
  and a filter term is never carried across destinations.
* **Focus** — `.pf-main`, the selected surface at full width. When nothing is
  selected the same container renders the destination's landing page, so the hub
  is the empty state rather than a banner: with a surface open it collapses to a
  29px strip (`renderStrip`) carrying the destination, the next action, the step
  chips and `n surfaces · m built`.
* **Context** — `.pf-inspector`, selection-scoped: Status (mount state), Health
  (the five checks and a verdict) and Links (the two routes that answer for the
  panel). It never repeats the rail's navigation. It is closable: the ✕ returns
  the column to `.pf-main` (`html[data-inspector="closed"]` two-column grid),
  and a new selection reopens it with that surface's facts — a refresh that
  re-selects the same panel leaves the closed pane closed.

The main pane is the document scroll container: `.pf-main` grows with the
document rather than scrolling inside it. The rail is a sticky viewport-height
scope column (`height: calc(100vh - header - vitals - status - gaps)`,
`overflow-y: auto`) so its links scroll inside the pane while the lower-left
progress dock remains pinned at the bottom edge; at ≤760px the rail returns to a
static scrolling row above main. The inspector takes its own `overflow-y` only
below 1100px (40vh).

`gui/frontend/i18n.js` holds two tables (606 keys each). Modules that compose
text in JavaScript — the hub, the rail, the status strip, the progress dock —
read a key with their own English literal as the fallback and re-render on
`pf:locale`, so a locale change never needs a page reload. `rail-tiers.js`
re-mounts the progress dock after its locale re-render so the dock survives a
wiped rail. `docs/i18n_sync.md` records the boundary: what is translated, what
is not, and why.

## Console theme, typography, buttons and the page-aware progress dock (2026-12-15)

The dark tokens follow MagnitudeDev's slate palette and the typography pairs
self-hosted Inter Variable (body/controls) with Martian Mono Variable (brand,
hub and panel titles). `fonts.css` loads local woff2 subsets from
`gui/frontend/fonts/`; the CSP `default-src 'self'` covers them and the page
makes no remote font request. `density.css` maps the local type roles onto the
shared `pf-tokens.css` ramp at 10/12/13/14/16/21 px without changing the
cross-app canonical file.

Actions use the `.pf-btn` grammar in `theme.css`: primary (blue fill), secondary
(raised slate), outline, ghost, danger/warn; 32px min-height, 6px radius, 1px
press (`translateY(1px)`), disabled opacity 0.5, visible focus rings and a
spinning `::before` ring on `[aria-busy="true"]`. The composer separates settings
(`.pf-ask-controls`) from verbs (`.pf-ask-actions`) with a soft divider and the
primary Ask button is the only filled blue control in that row.

The lower-left progress dock (`gui/frontend/progress-dock.js`) is the
Magnitude-style sidebar progress pill adapted to the page the reader is on:

```mermaid
flowchart LR
  P["research-panel / pipeline.js<br/>pf:research-state"] --> D["progress-dock.js"]
  A["ask-composer.js<br/>pf:run-activity"] --> D
  S["sources-workspace.js<br/>report('panel:sources')"] --> D
  H["shell.js open/select<br/>pf:view-change"] --> D
  D --> X["rail lower-left pill<br/>segmented pipeline track or upload fill"]
```

- Ask and run and Runs · Pipeline status show the eight pipeline stages as one
  bottom-edge segmented track (complete/running/failed/stopped/inactive) with
  `done/total`, the current stage sentence, and a `role="progressbar"` with
  `aria-valuemin/max/now/valuetext`.
- Curated sources shows the upload/link batch progress reported by the workspace
  and then settles back to the quiet idle state.
- Other destinations/panels show the page-aware destination · panel label and
  "No active task" without inventing a percentage.
- `shell.js` dispatches `pf:view-change` after opening or selecting a surface;
  `rail-tiers.js` re-mounts the dock after any rail rebuild (including locale
  changes). The spinner/running segment stop under `prefers-reduced-motion`.

## Experience runtime and WebGPU (Parts 465–469)

```mermaid
flowchart LR
  P[ExperienceProject] --> C[compile_scene]
  C --> S[bounded scene graph]
  S --> W[WebGL player]
  S --> G[WebGPU player]
  W --> R[first frame / WebM]
  G --> R
  C --> M[parts / BOM / teardown]
  C --> K[two-bone IK]
  C --> X[fixed-step simulation]
  C --> A[procedural audio]
```

The runtime is deterministic and self-contained: the Three.js builds are
vendored and inlined, the player has a strict CSP, and render/record run in an
offline, request-aborting browser context. WebGPU is selected only with a
capable Chrome; otherwise the WebGL path is used.

## Semantic shelf identity (Parts 462/468)

`CuratedStore.duplicates()` reports title, extracted-text and local-embedding
candidates for different hosts. The embedding route uses `nomic-embed-text` via
loopback and is advisory; no retention policy may drop a candidate. A missing
model returns `unavailable` with no candidates.

## Gates that keep this document true

`scripts/qa/console_sweep.py` drives a running console (every destination, every
rail entry, the vitals band, the inspector groups, the 405/404 split, the origin
rule) and exits non-zero only on a real failure; a closed `EventSource` reports
`net::ERR_ABORTED` on `*/stream` and is classified as expected by
`classify_failure()`. `tests/test_part358_vitals.py` pins the design system: one
type ramp, one control grammar, headings that never take the browser's size, the
graph and placement rules, the identity route, and the native contract.

| Gate | What it refuses |
| --- | --- |
| `pytest -q tests` | the whole suite: engine, API, console harnesses, packaging |
| `scripts/spec/audit_complete_copies.py` | a file carried in the spec that has drifted from the tree |
| the conformance check | a Part whose registry, invariants or banner disagree with the document |
| the specification lint check | placeholders, dangling section references, broken fences |
| `adverge/doctor.py` | a workspace whose invariants, layers or probes fail |

A claim in this file that the tree does not support is a defect in this file.


## The native tier (Part 364)

Python drives, Rust computes only where a measurement says so, Python verifies.
The product ships two Rust crates — the dependency-free parity core
(`native-gui/src-tauri`) and the optional Tauri window (`native-gui/window`) — and
no in-process native extension: a native component is a subprocess with a
deadline, never an `abi3` load. `custom-protocol` stays a default feature of the
window, and the window stays optional at package time so a server-only host can
still build the package.

`adverge/security/rust_auditor.py::audit_all()` audits exactly those two crates
and reports a missing one as `absent`; it replaced a seam that pointed at
`adverge-rs/Cargo.toml`, a path that does not exist. The four fixes Part 364 lands
(linter stall window, linter `fence_body`, swarm edge index, launcher
`serve --wait`) are internal and change no surface. The full account, including
the numerical gates under which a language may return, is `docs/native_tier.md`.

## Provider credentials and model discovery (Part 359)

The active roster is seven harnesses: `opencode`, `pi`, `omp`, `hermes`, `dsh`,
`prime-agent`, `ante`. A provider record still lives in `routing_overrides.providers[]`
and a matrix cell still names its `llm`; the key does not live in either. It is
stored write-only in `workspace/provider_state/credentials.json` (0600) and
resolved ahead of the record's `api_key_env`. `POST /api/v3/providers/records/key`
stores or clears it; `POST /api/v3/providers/discover` asks the record endpoint
for `/models` with an 8-second/2 MiB bound. `gui/frontend/settings-page.js` adds
the password field, Save key, Fetch models, and candidate model buttons without
changing the record writer, the matrix, or the undo receipt.


## Skeleton structure layer (Part 360)

`adverge/skeleton/` is optional and additive. An operator skeleton is a strict
YAML-subset block naming modules, function signatures, and `requires`/`ensures`;
the parser needs no YAML library. Signatures must name their own function, and
contracts must be non-empty Python expressions with no banned call. `parse`
hashes it deterministically; `validate` checks schema and AST signatures;
`score` returns four advisory axes; `check_draft` checks function presence,
argument names, banned calls, and syntax; `Lifecycle` permits only
DRAFT→REVIEWED→ACTIVE→SUPERSEDED, with only ACTIVE consumable. It calls no model
and does not generate code. With no skeleton, behaviour is unchanged.

## Provider records: one store, three surfaces (2026-11-10)

The provider records are the seam between the console, the terminal and the
routing layer. The implementation constraints, in the order they bite:

1. **One store, one vocabulary.** The record's `base_url` is what the client
   concatenates or, when `models_endpoint` is absolute, what it ignores. The
   model-list URL is derived in one function that is idempotent on a base already
   ending in `/models` — a doubled suffix is the failure mode that made "Fetch
   models" answer `base URL must start with http:// or https://` on every
   provider.
2. **A declared endpoint cannot be dead.** PART 361 §361.4 governs this seam, and §361.5 records that the POC is the working tree (`adverge/`, `peerforge/`, `gui/`, `tests/`, `scripts/`, `deploy/`) rather than a `poc/` subdirectory.
3. **Removal is a tombstone, not an edit.** `config/default.yaml` is read-only by
   contract, so a removal is recorded in the overlay and applied when the config
   is loaded. Restoration re-reads the shipped record.
4. **Keys are write-only.** The store exposes `key_state` (present / missing /
   none) and a setter; there is no getter on any request path.
5. **A read failure is JSON, never silence.** A provider read that cannot reach
   its state answers `503` with the reason, because an empty body on
   `GET /api/providers` is indistinguishable from "no providers".
6. **The packaged policy seeds the matrix (2026-12-13).** `policy_records()`
   turns `config/local_model_policy.json` into the same record shape, and
   `effective_records()` merges those rows under the saved ones: a saved record
   wins by id, so an operator edit is never shadowed by a packaged default, and
   a cloud row appears only when its key variable is set. Read paths take the
   effective rows; write paths keep `records()`/`record()` so a packaged default
   is never overwritten or deleted. Without this a fresh state reported
   `providers: 0 configured` even though the policy already named endpoints.

```mermaid
flowchart LR
  P["config/local_model_policy.json<br/>(packaged, read-only)"] --> PR["policy_records()"]
  S["$ADVERGE_STATE_DIR/<br/>provider_records.json<br/>(operator, writable)"] --> R["records()"]
  PR --> E["effective_records()<br/>saved wins by id"]
  R --> E
  E --> C["console / routing / status"]
  R --> W["write paths<br/>promote, save, delete"]
```

Terminal surface: `peerforge provider` — `list`, `add`, `edit`, `key`, `delete`, `discover`. `key` reads from stdin or a no-echo prompt and never echoes the value.

Covered by `tests/test_part361_provider_cli.py`.

## Generated user-guide reference

`scripts/user_guide_contract.py` reads the shipped CLI parsers, API route tables, UI navigation model and the narrative guide, then writes `docs/user-guide/features.json`, `REFERENCE.md` and `reference.html`. `scripts/user_guide_pdf.py` derives `USER-GUIDE.md` and `user-guide.pdf` (cover + narrative + reference) from the same HTML. Every row names its source file; no model writes a row. The service serves the directory at `/docs/user-guide/` and the header links it as **Guide**, so the editions are reachable without searching the install prefix. `tests/test_user_guide_contract.py` runs both generators in `--check` mode and fails on drift, a missing source, a broken guide image/anchor, a missing edition link, or a missing app route/navigation declaration. See `docs/diagrams/user-guide-pipeline.mmd` and `docs/user-guide/README.md`.


## Sanitation check (whole shelf)

The shelf's identity keys (`sha256`, `canonical_url`, `text_key`, `relation`) feed
an on-demand report over every stored item. `CuratedStore.duplicates()` returns
exact, canonical and text groups, version pairs and `similar` candidate pairs;
`recommend(policy)` prices one policy. A scan is read-only. `--apply` / Apply
moves only the previewed drops to the 30-day trash (`remove`); purge is a
separate act. The notification ledger records what was recommended, and the
console renders it under `/research/sources` → Shelf health.

```mermaid
flowchart LR
  U[upload / link] --> S[CuratedStore]
  S --> K[sha256 · canonical_url · text_key · relation]
  K --> D[duplicates + recommend]
  D --> R[report: read-only]
  D --> T[trash: reversible 30d]
  R --> N[notification ledger]
  T --> P[purge: explicit]
```

## Construction-labelled visual and motion measurement

A visual benchmark normally needs a human labeller. `adverge/animation_benchmark`
takes the label from the construction instead: `geometry_check()` reads the
rendered SVG's wheels, crank, pedal contact, gear durations, labels and external
references; `frame_motion()` reads a rendered frame sequence's loop seam and
subject-palette stability. `scripts/benchmark_visual_construction.py` composes
those with the optional Playwright renderer and the advisory vision bake-off.
The deterministic half is the gate; the vision block is a measurement of a
fallback backend and cannot authorise an artifact. Human aesthetic/identity
judgement is not measured and is not claimed (PART 474).

**Shared blobs and refcounted purge (PART 472).** Two rows can name one blob:
`add_discovered` reuses `blobs/<sha256>` by design, and a link's `sha256` is the
fetched body, so a mirrored page under two URLs is two items with one body hash.
```mermaid
flowchart TD
  A[add_file / add_link / add_discovered] --> B[blobs/&lt;sha256&gt; when the row owns bytes]
  A --> C[extracted/&lt;ref_id&gt;.txt · snapshots/&lt;ref_id&gt;.json|.txt]
  R[remove] --> T[trash: reversible 30 days]
  T --> P[purge / purge_expired]
  P --> Q{another row still needs this digest?}
  Q -- yes --> K[keep the blob · retained_for names the row]
  Q -- no --> F[delete the blob and the legacy snapshot]
  P --> O[always delete this row's own text and snapshot paths]
```

See `docs/diagrams/reference-store-lifetime.mmd`.

`_blob_sharers` decides what a purge may delete: a digest-keyed file goes only
when no other row still needs it (a `purged` tombstone does not; a `removed` row
does), a row's own `text_path` and per-item `snapshot_path` always go, and the
result reports `retained_for`. Link snapshots are keyed by the item, not the body
digest, so provenance cannot be overwritten by a second URL. Re-encoded copies
keep their own bytes; the price is measured by
`scripts/benchmark_reencode_storage.py` rather than removed.

## Everyday and advanced partitions, as gates

Two partitions ship as data and are executed by the suite, because a partition
nothing runs drifts:

* **Settings** — `gui/frontend/settings-map.js` classifies every leaf key in
  `adverge/config.json` into one of six sections and one of two tiers.
  `scripts/gui/audit_settings_map.py` fails on an unclassified key, a section
  with more than six everyday rows, or a group without a title/hint. The
  provider matrix's `agent_matrix.cells.*` leaves are Advanced (the matrix editor
  authors them); `agent_matrix.enabled` is the Providers section's one everyday
  row.
* **Rail** — `gui/frontend/rail-tiers.js` classifies every rail id into tier 1,
  a named group, one Advanced disclosure or a strip consumer, and
  `AdvergeRail.validate(nav)` refuses an unclassified id, a double
  classification or more than six tier-1 links per destination.

`tests/test_part471_partition.py` runs both gates and proves each can fail. The
four sibling consoles have no `settings-map.js`; their everyday/advanced split is
by tab or disclosure and is measured in `docs/OPEN_GAPS.md` §23.


## Sequential context and the finished-chain gate

`swarm_sequential` does not append an unbounded transcript. Each step is shown
the **accepted lineage** under a byte budget (`prior_outputs_max_chars`, default
6000): the newest report is rendered first and may use three quarters of the
budget, the residual is spent nearest-first, and a report descends the ladder
`verbatim → distill → fold → ref → drop` only when the budget cannot absorb it.
Inline media is stripped before any rung — the carry contract is format-agnostic
(PART 485): a `data:` URI, an HTML media element with an embedded payload, a
markdown reference image and a bare base64 block all become bounded pointers,
and a binary/non-text artifact becomes a pointer rather than replacement-char
text. Every carried line is quoted and redacted over every credential family the
provider stores publish; a 40-hex commit and a 64-hex sha256 survive redaction so
the provenance guard can still name them. The step record carries
`prior_outputs: {steps, chars, truncated, mode, tiers, provenance, binary}`. The
trigger is the budget, not the chain length.

The ladder is not the whole plan. `adverge/runner/context_plan.py` (PART 484)
composes it with the product's per-model window fitter
(`adverge/runner/context_budget.py`, otherwise used only by the non-chain
engine) and the shared invocation ledger (`adverge/runner/invocation.py`, with
its 0.70/0.85/0.92 thresholds), at six named trigger points:

| trigger | when | effect |
|---|---|---|
| `pre_render` | before any rung | inline media becomes a reference; secret shapes are redacted |
| `ladder` | rung selection | newest-first, three-quarters cap, nearest-first residual |
| `guard` | after the ladder | a dropped step's commit/ref/path/digest is named in a bounded `Provenance` footer; ladder + footer never exceed the cap |
| `fit` | after assembly | the whole prompt is fitted to the model window with `max(1024, window // 6)` reserve; unknown window passes the exact prompt |
| `budget` | after the fit | utilisation maps to `continue`/`refresh`/`compact`/`stop` and is recorded |
| `post_spawn` | around the step | an `InvocationScope` ledger records the prompt and the action |

The step record carries `context: {window, window_known, fitted,
prompt_tokens_est, kept_tokens_est, util, action, reserve_tokens, reason,
triggers, prior}`; the ledger is under `seq/invocations/step-<n>-<harness>/`.
A non-UTF-8 message, artifact or committed file is decoded with replacement: a
bad byte is a bounded record, not a dead chain.

A chain writes `final/stage_output.md` only for `completed`, `no_lift` or
`no_improvement`. `aborted`, `failed`, `interrupted` and `skipped` return
`final_output: null`, because an aborted chain that published an earlier step
looked like a completed answer. A `no_improvement` chain publishes the last
harness's *report* when there is one, never a rejected step's committed files.
See [`diagrams/sequential-context-ladder.mmd`](diagrams/sequential-context-ladder.mmd),
[`diagrams/sequential-context-triggers.mmd`](diagrams/sequential-context-triggers.mmd),
[`diagrams/sequential-step-sequence.mmd`](diagrams/sequential-step-sequence.mmd)
and [`diagrams/sequential-context-state.mmd`](diagrams/sequential-context-state.mmd).

## One pre-send context rule for every model call (PART 486)

The sequential chain was the first path to be bounded; the sweep in §38 found the
same growing-context problem in every other AC path. `adverge/runner/context_plan.py`
now owns the one pre-send rule: `bound_text` (payload strip → credential redaction
→ head + salient middle + tail with an elision marker) and `prepare_prompt`
(fit a published window; otherwise the 200 000-character runaway guard with
`window_not_published`). It is applied at one choke per product — research
`engine.spawn_member`, coding `spawn_agent`/`spawn_cli_agent`, job
`AgentHandle`/`HarnessHandle.invoke`, supervisor `generate_with_failover`, study
`ProviderRegistry.call_llm_json` — and every `run_pipeline` scrubs the task text
once at ingress. Named accumulators carry caps (steering 4000, ROM 4000,
regenerated MCQs/objections 4000, stage handoff 12000, research evidence 32000,
research objections 40, coding critique 8000, coding revise 20×400, verifier ≤6).
See [`diagrams/cross-mode-context-rule.mmd`](diagrams/cross-mode-context-rule.mmd).

## Live runtime surface

Every agent/step/item call made by a phased run, a task-specific pattern, or a
batch is registered as one **activity unit** (`subagent`, `phase`, or `job`) in
`adverge/orchestration/runtime.py`:

- units are owner-fenced; settlement is **first-wins**; a throwing producer
  force-fails only its record (`orphaned`); teardown is safe after an exception;
- each unit owns a bounded output ring with absolute offsets, and reads below the
  retained window are **lossy** (a gap marker), never errors;
- every transition is appended to `tasks/<id>/runtime/events.jsonl`, which the
  server replays through `snapshot_from_events()` — that is how a GUI sees a run
  executed by another process. The replay is incremental: the first poll reads
  the log, later polls read only appended bytes, and a replaced or truncated log
  resets to the new file;
- `InvocationScope` records `runtime_id`/`parent_id`, so a recorded call can be
  traced to the live unit and owner run;
- the console reads `GET /api/v3/runtime/status` and draws the quiet chip; the model result also
  carries the `runtime` snapshot. Diagram:
  `docs/diagrams/runtime-surface.mmd`.

## Key store and audit

Provider keys are never packaged, never read from a checkout and never printed:

- the single store is `~/.config/peerforge/secrets.env` (mode `0600`, outside every
  checkout); the `/etc/peerforge/secrets.env` copy exists only for the system unit
  and is created empty, never overwritten;
- `scripts/audit_keys.py` reports store path/mode/in-checkout posture, every
  provider slot by name, and each record's resolved state; `--probe` makes one
  small completion per route (advisory), with `max_tokens=2048` because reasoning
  models spend budget before answering;
- the release audit runs that check for every product before
  replacing packages; the debs' post-install scripts send a desktop notification
  and print the same guidance, and write a non-secret first-run hint file. They
  only test whether the store exists — they never read, copy or write a key;
- rotation: edit the store (mode `0600`), then run `scripts/audit_keys.py --probe`.
  Diagram: `docs/diagrams/key-store-flow.mmd`.

## AI use and limitations

The product orchestrates third-party models and produces AI-generated output that
can be wrong or incomplete. Intended use, non-goals, provider channels and data
flow are in `docs/AI_USE_AND_LIMITATIONS.md` and
`docs/PROVIDER_DISCLOSURE.md`; the verification structures named above are not a
safety evaluation.

## Hardware envelope (2026-12-08)

The six measured P4 rows are one projection, not a second catalogue:
`adverge/hardware_envelope.present()` validates `adverge/hardware_recipe_table.json`
and returns a table with the unit, source and observation date. The Connections
surface renders that table; a missing or invalid row is carried as
`status: "unavailable"` with its reason, never as a zero price. The source
diagram is `docs/diagrams/hardware_envelope.mmd` (Mermaid `flowchart LR`).

```mermaid
flowchart LR
    A[hardware_recipe_table.json] --> B[hardware_envelope.validate_row]
    B --> C[present]
    C --> D[/api/v3/connections]
    D --> E[Connections surface]
    B --> F[tests/test_hardware_envelope.py]
```

## Interaction and run lifecycle (2026-12-08)

Destructive actions use one in-DOM dialog primitive, not `window.confirm`,
`alert` or `prompt`: the dialog is styled, focus-managed, testable and cannot be
suppressed by the browser. The plain-JS consoles expose `PF.dialog`; the study
client mounts `DialogHost`.

`adverge/run_contract.py` is the single run-state vocabulary. A status read
carries `terminal`, `cancellable` and `lifecycle`, and
`GET /api/v3/run-contract` publishes the same document. A terminal state never
moves back to a live one; a retry is a new run with a new id.

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running
    running --> completed
    running --> failed
    running --> cancelled
    running --> timeout
    running --> interrupted
    completed --> [*]
    failed --> [*]
    cancelled --> [*]
    timeout --> [*]
    interrupted --> [*]
```

## Prompt understanding, the task route and the final-output canvas (2026-12-08)

**Every run reads the prompt before a mode dispatches.** `run_pipeline` calls
`query_understanding.understand()` once. The understanding chain has four
layers:

1. the **configured workflow model** when `query_understanding.use_workflow_model`
   is true (the same provider/model the synthesis stage uses): it judges the
   whole phrase, names the domain/intent/entities and rejects single-word or
   surname routing (a named-character matchup is `culture`, not astrophysics);
2. a **ranked local model chain** (`decider-2B` → `minicpm5-2b:q4`) used when
   no workflow route is available or it fails schema/timeout;
3. a **deterministic keyword floor** over the product's subject vocabulary and
   the medical-evidence gate (the floor can never be removed by a model);
4. a **binary probe** (`d1-2B --ask`) that may confirm a strong or two-term
   medical signal but cannot create one from a single weak word.

The result records `domain_signals` (keyword vs model + agreement + medical
floor), entities, brief, sources, applied policy notes, decision attempts and
probe; it is written to `tasks/<id>/query_understanding.json` and returned in
the run result. A classifier outage never refuses the run. A `culture` or
`sports` question with no scholarly wording withholds academic indexes from the
automatic adapter route and narrows a model-refined route to web discovery;
`_ACADEMIC_ADAPTERS` is also recorded as `academic_withheld` so the route drawer
can explain it. Explicit operator `source_types` remain authoritative.

`route_plan.plan()` turns the understood intent/subject into the product's
declared sources and its work-pattern stages. The route is an applicability
record, not a network route. `task_kind.preflight` remains the refusal decision:
`run_pipeline` calls it once per run, before any mode dispatches, and records
`tasks/<id>/task_kind.json` plus `task_route` in the result. A mismatch refuses
only when the config sets `task_kind.preflight: "refuse"`; the default is
advisory.

**Convergence is pruning, not aggregation.** `report.select_claims` requires a
multi-term question to match at least two content stems and a third of them; a
single shared adjective or author surname no longer admits a source. When no
on-topic claim survives it says `no_on_topic_evidence` (with the dropped count)
instead of republishing the closest sentences; the labelled direct-model floor
then answers when a route exists. `ac.run_panel` passes the question to
`_claims(records, question)`, so every synthesis/repair prompt sees the same
on-topic claim set as the evidence list. Chair/revision prompts converge on the
question's subject, prune unrelated or superseded material and record
unresolved tensions in uncertainties instead of unioning branches. The report
carries a `convergence` block (`policy`, `relevance_gate`,
`off_topic_dropped`, `on_topic_sources`, `synthesis_status`, `warnings`) as the
machine-readable smell test. DeepSeek Search and Fetch use the same saved
DeepSeek provider key (`secrets_store.retrieval_secret`), requiring no second
key. The external-harness comparison is recorded in the workspace audit
decision log for this session.

**Workflow mapping across AC modes, swarm axes and task kinds.**
`adverge/phases/workflow_mapping.py` records the path a prompt will take
without assuming one workflow shape:

- **Prompt understanding** carries domain, intent, entities, focus terms,
  executor and detected work kind; the workflow model reads the prompt first
  when configured, with the local chain and deterministic keyword/medical floor
  below it.
- **Task-to-workflow mapping** maps the work kind to the named pattern
  (`create_an_image`, `prepare_meeting_minutes`, the prover/general structure,
  `write_a_story`, `review_a_draft` for draft review/finalization) and records
  the mode's `pattern`/`auto_pattern` choice. An explicit operator pattern wins;
  `pattern: auto` delegates to the deterministic work classifier; the general
  pattern remains the advisory default. The AC mode and agent swarm never
  silently replace the operator's mode or pattern.
- **Swarm axes** are recorded separately: topology (`complete`, `mesh`,
  `federated`, `parallel_paths`, `ring`, `star`, `debate`, resolved through
  `swarm_topology.from_config` with session > mode > global precedence),
  interaction protocol (explicit or the mode's declared phase protocol, with
  debate topology protocol when no phase list exists) and orchestration
  (explicit or the mode runner with its mode-config keys).
- **Abstraction layers are separate records.** `layers` names `subagent`,
  `agent`, `ac_mode_configuration`, `swarm_topology`,
  `agent_interaction_protocol` and `orchestration`. A sidekick pair and a
  convergence mesh use the same topology name but not the same profile:
  sidekick's execution and stage-panel roles are `main`/`sidekick` (2 panel
  calls, 2 critique pairs, `REVIEW`/`RESPOND_REVISE` protocol); convergence's
  stage panel is `draft-1`/`draft-2`/`chair` (3 panel calls, 6 critique pairs
  for three roles on mesh, `GENERATE`/`CRITIQUE`/`REVISE`/`VERIFY`/
  `CONVERGENCE` protocol) while its execution-plan member role is `generator`.
  `mode_profile` records the execution `PhasePlan` flags, stage/judge panel
  roles, mode configuration and dedicated runner; a phased `research_pass`
  round records its nested `agent_mode`. Harness-internal sub-agent/tool work
  is labelled opaque, never inferred.
- **Repetition across layers is explicit.** `repetition.repeated_concepts`
  names phase concepts that appear both in the agent/pattern layer (generate,
  verify, combine, ...) and at the swarm level between agents (protocol and
  execution-plan phases). A repeated swarm concept stays required even when an
  agent used a similar concept internally; every task row carries its layer.
- **Task breakdown is sized after understanding.** `task_breakdown.stages`
  names each stage's inputs, dependencies, members/rounds, assignment, workflow
  role, expected output and declared call estimate; `tasks` expands the
  pattern into call units with pattern role, assigned layer/role, lenses and
  output; `mode_tasks` lists the stage-panel/judge calls separately so the two
  surfaces are not conflated. `size` records workflow stages, dependency depth,
  abstraction levels, retry cycles, mode rounds, parallel breadth, distinct
  roles, stage-panel roles, protocol phases and explicit min/expected/max call
  estimates (declared tables, not measured calls). `task_plan.json` carries
  `workflow_mapping`, `assignment` and `understanding_reconciliation`;
  `pipeline.entry` also writes `workflow_mapping.json`.
- **Iteration and output-repair reconciliation:** the research loop calls
  `workflow_mapping.reconcile` before synthesis and records
  `understanding_reconciliation.json`; automatic gate repair calls the same
  check with the repair tickets and writes it beside the repaired report. A
  finding that says `no_on_topic_evidence` or `off_topic` records
  `evidence_or_subject_drift` and names `revisit_prompt_understanding_and_route`
  rather than silently widening or rewriting the mapping. The check is
  evidence, not a second gate.
- **Which brain maps what:** the workflow model/semantic classifier handles
  prompt understanding; deterministic rules + operator configuration handle
  workflow selection, task breakdown and assignment; the selected AC mode and
  swarm topology/protocol/orchestration execute; agent/model updates during
  iterations are checked deterministically against the original understanding
  and mapping; independent workflow/assurance gates decide acceptance. The
  `brain` block records this split for every mapping.
- **Seeded config and auto-route provenance:** a packaged launcher cannot write
  `/usr/lib/peerforge`, so it upgrades the writable `config.json` in place with
  `adverge.config.bootstrap`: missing packaged keys are filled, legacy automatic
  retrieval defaults (old disabled/null DeepSeek breadth blocks, repaired even
  when `query_understanding` already exists, old medical
  profile when `general` was absent, old eval path) are repaired, and operator
  edits are preserved with a one-time `config.json.bak`. The CLI request records
  `source_types_defaulted`, so an omitted `--source-types` stays eligible for
  automatic understanding/adapter narrowing while an explicit `--source-types`
  list remains authoritative. Package upgrades restart an active service.
- **CLI/console task store and output honesty:** the packaged launcher sets
  `ADVERGE_TASKS_DIR` (persistent fallback task root) and `PEERFORGE_CONSOLE_URL`
  (loopback console). `research run` submits to the active console when that URL
  is present, waits for terminal status and returns the shared task record; when
  the console is unreachable it runs locally under the persistent task root. The
  UI no longer shows a separate stale task store for an installed CLI run.
  Reports label source venues (`community forum`, `encyclopedia`, `scholarly`,
  `web page`), use domain-appropriate `no_high_evidence` wording, list grouped
  research-gap claim ids instead of only a count, and mark non-scientific
  culture/sports/business/legal/creative reports `paper_grounding.status =
  not_applicable` (`ran: false`) instead of a failed manuscript gate.
- **Key reuse:** `secrets_store.retrieval_secret` resolves a retrieval key from
  the process environment, then the stored credential's env name, then the
  provider record (including the catalog provider alias/id) whose
  `api_key_env` names it. A DeepSeek key saved in Providers & routing is
  therefore the same key for the workflow model, DeepSeek Search and DeepSeek
  Fetch even when an older credential row has `env: null`; the provider and
  connections key-presence rows use the same resolver.

**Final-output canvas.** The answer reader is `pf-final-canvas.js`/`.css` in the
sibling consoles (research keeps its own reference modal). It renders structured
content with media in the reading flow, opens a coupled viewer with per-item
save, saves `.md`/`.html`/`.json`, prints to PDF, shows the five-state pipeline,
the terminal event log and the findings/activity/gaps panes. It is one design
copied into each tree, not a runtime dependency. The reader leads with the
answer: a text answer wins over a self-contained HTML deliverable when both
exist, provenance is small print, and the source route, task-plan coverage and
artifact suggestions sit behind **Run details and diagnostics**. A report with
no accepted synthesis is rendered through the same Markdown block converter as
the print/export path, never as a raw `<pre>` dump. The style engine `pf-doc-style.js`/`.css` is additive: Save, Print and PDF
  become menus and Preview opens a docked pane inside the same reader. A long
  poster is measured and fitted to one A2 sheet (`--poster-fit`, 1.0 down to
  0.55); the status names the measured scale. Save destination is scoped to
  one opening of the final-output window: the first save asks for a folder
  (`pf_choose_save_dir` in the native window; the browser directory picker on
  Chromium loopback; the browser's own download flow when neither exists),
  every save control in that window reuses it, a right-click on any save
  button offers Save / Save as…, and closing the window forgets it so the
  next opening asks again. The modal no longer posts to the service-account
  `/final-output-save` route, whose user-invisible fallback was
  `/dev/shm/peerforge-downloads/`.

**Hardware envelope is a reference.** The six-row table on Connections/Settings
answers "which model fits this GPU tier and what does a million output tokens
cost?"; it does not change routing. It is collapsed behind a reference
disclosure; the module and CLI (`--validate`, `--probe`, `--run-cost`) remain.

**Diagrams.** `assets/diagrams/query_understanding.mmd` (Mermaid `flowchart`) and
`query_understanding.txt` (ASCII twin); `final_output_canvas.mmd`/`.txt`;
`prompt_routing.mmd`/`.txt` for the research source router with its medical gate.

## Task plan, skills/tools/services, ArtCraft (2026-12-10)

`adverge/task_plan.py` turns the pre-run task route into a reviewable plan:
ordered steps (understand, route, each work-pattern stage, verify, deliver),
per-step skills/tools/services, a measured pool from `adverge/task_catalog.json`,
coverage, and evidence-bound tracking. The orchestrator writes
`tasks/<id>/task_plan.json` before dispatch and attaches `result["task_plan"]`
after; a stage is complete only up to the run's recorded `stages_completed`, and
`verify` is complete only when a verifier actually ran. The reader shows a
**Plan** tab in the shared canvas (research: a route-details block).

`adverge/artcraft.py` discovers the locally installed ArtCraft suite (17 apps),
allowlists PdfCraft's deterministic PDF verbs with read/write roots, and exposes
every app through its stdio MCP bridge. A run's final Markdown is converted to PDF by
WordCraft and checked with `pdfcraft info` + `pdfcraft check` at run end; `scripts/artcraft.py` is the
agent-facing CLI. The catalog is declared data; availability is measured, never
assumed. Decision record: the decision record;
diagram: `assets/diagrams/task_plan.mmd` + `.txt`.

## Verification spine (2026-12-09)

Three gates run as ordinary tests, and one script produces a receipt. They are
additive: no product code path, route or surface changed except the Connections
refusal described below.

| gate | command | what it decides |
|---|---|---|
| engine import graph | `python3 -m pytest -q tests/test_architecture_engine.py` | every module-scope import edge in `adverge/` is acyclic, and the scan read the tree |
| contract properties | `python3 -m pytest -q tests/property/test_contract_properties.py` | 250 seeded trials over the run lifecycle and the hardware envelope |
| mutation probe | `python3 -m pytest -q tests/test_gate_mutation.py` | three registered defects in a temporary copy are each caught |
| mutation receipt | `python3 scripts/gate_mutation.py --text` | the same, with one line per mutation and a control |

The detector counts **module-scope** imports only. A function-local import is the
standard cycle-breaker and runs after the module has initialised; counting it
made every deliberate break a violation. `if TYPE_CHECKING:` imports are excluded
for the same reason. `from package import submodule` resolves to the submodule,
not to the package's `__init__`.

One user-visible fix came out of the property work: `hardware_envelope.present()`
is now total. A recipe table named by `PEERFORGE_HARDWARE_RECIPE_TABLE` that is
missing, unreadable or not JSON renders a refusal sentence on Connections instead
of raising through the route; no row invents a `$0`. The presentation keeps the
six-row geometry and every unavailable row carries its reason.

The decision record — including what was deliberately **not** adopted (Lean 4
proofs, TLA+/Z3, full mutation testing, whole-tree mypy, a new runtime) — is
the decision record. Its gate pipeline is a Mermaid
`flowchart LR`; no second copy is kept here.

The deterministic task-kind preflight runs once per run in `run_pipeline`, before
the mode dispatcher, so every mode records `tasks/<id>/task_kind.json` and
`task_route` in the result. It is advisory by default; only
`task_kind.preflight: "refuse"` blocks. The applicability record is carried as
`task_route`, because `route` is already the provider receipt in some consoles.

**What the property tests found.** `run_contract.transition_allowed` already
refused a terminal-to-terminal move (`completed -> failed`), but its docstring
said only that a terminal state never moves back to a live one. The code is right
— a retry is a new run with a new id — and the sentence now says so. Behaviour is
unchanged; the five copies remain byte-identical.

## Efficiency receipt (2026-12-09)

`adverge/efficiency_receipt.py` and `scripts/efficiency_receipt.py` read the existing call ledger,
result, final output and quality verdict; they produce `efficiency.json` only
on request and a quality-first baseline comparison. The module is not imported
by any runtime path and never estimates a missing token, cost or verdict.
`first_read_chars` is a character count, not attention minutes; `leverage` is
`not_measured` because there is no capability registry. Contract:
`docs/EFFICIENCY_GATE.md`; decision record:
the decision record.

## Program artifact readiness (2026-12-09)

`adverge/program_artifact.py` and `scripts/program_artifact.py` validate a readable program or
simulation artifact: source hash and entrypoint, equation-to-line ranges,
unit-labelled parameters, assumptions, a held-out split, a persistence baseline,
validation/test metrics, lineage, and declared execution evidence. The validator
parses the source with `ast` and **never executes or imports it**; an
`execution_state` of `declared`/`not_run` is not a reproduction. The existing
final-output reader already renders code, tables, text and media, so the receipt
is a sidecar rather than a new modal. Contract: `docs/PROGRAM_ARTIFACT.md`;
decision record: the decision record.

## AutoSim program discovery (2026-12-09)

AutoSim is an external program-synthesis engine (`@sakana-ai/autosim`): an agent
writes a candidate program for a dataset, AutoSim scores and admits it, and the
admitted versions live in a knowledge base with a viewer. The package ships its
provisioner and units, not the runtime, and never imports AutoSim or executes a
candidate in the console process.

One **system broker** owns the runtime, the token and the viewer:

* the pinned runtime lives in `/opt/peerforge-autosim` (Node, AutoSim, Pi, the
  data-plane venv, a sealed `MANIFEST.json`); `scripts/autosim_provision.py
  --install --auto` downloads/verifies the pinned Node/npm/Python closure, and
  `--check` verifies every tree, version, import and credential; the offline
  `--source` path remains supported;
* state is `/var/lib/peerforge-autosim` (token `0600`, one directory per run);
  `peerforge-autosim-provision.service` is enabled and runs before the
  default-enabled `peerforge-autosim.service`, which requires it and is
  `ConditionPathExists`-gated on the manifest;
* the broker (`adverge/autosim_service.py`) binds loopback `:8795`, requires the
  token for every mutation, persists a bounded run list, warms the viewer when a
  run's KB appears, and stops it when the run completes (the headless viewer
  snapshots a run at start).

The console carries the seam, not the engine:

* `adverge/autosim_client.py` separates *available* (token + a broker that
  answers) from *ready* (the runtime answers), resolves the token with the
  system path first, and resolves an application **name** under a configured
  root — a separator, `..` or a symlinked escape is refused;
* `gui/backend/autosim_routes.py` serves `GET /api/v3/autosim/status`,
  `POST /api/v3/autosim/discover`, `POST /api/v3/autosim/viewer` and
  `POST /api/v3/autosim/handoff`; a read never starts a search and no payload
  carries the token;
* the Program discovery card (`gui/frontend/connections.html`) hides its form
  until the broker is ready, opens the viewer in a separate window and writes a
  completed run to the Library;
* `adverge/autosim_task.py` writes `result.json`, `final/stage_output.md` and a
  `report.json` marked `external_handoff`, so the final-output reader renders it
  and the read route never spends a model call on it.

Rocq4All follows the same lifecycle: `config/rocq4all_runtime.json` and
`config/rocq4all-build.patch` pin the build, `peerforge-rocq4all-provision.service`
builds and seals the checker into read-only `/opt/rocq4all`, and the
default-enabled `peerforge-rocq4all.service` requires the provisioner and is
conditioned on the checker. All three service runtimes (SpecDeck, AutoSim,
Rocq4All) are downloaded/built by root oneshots enabled in `postinst`; failed
or offline provisioning leaves the manifest absent and retries later.

The flow and its trust boundary are the Mermaid `sequenceDiagram` in
`docs/diagrams/autosim-discovery.mmd`. Contract: `docs/AUTOSIM_SERVICE.md`;
decision record: `docs/plans/2026-12-09-autosim-integration.md`.

## Experimental evidence (SpecDeck, default-enabled warm service) (2026-12-26)

SpecDeck (`oxpig/SpecDeck`) is a default-enabled analytical-chemistry workspace and
stdio MCP server. The package does **not** bundle its ~700 MB Node/Python
scientific runtime. Instead it ships `scripts/specdeck_provision.py`, a pinned
configuration (`config/specdeck_runtime.json`) and two units:
`peerforge-specdeck-provision.service` downloads and verifies the pinned
archive, official Node archive and locked scientific Python environment into
read-only `/opt/specdeck`; `peerforge-specdeck.service` runs a warm loopback
broker on `127.0.0.1:8797` as `peerforge` with state under
`/var/lib/peerforge-specdeck`. `postinst` enables and starts the provision path
asynchronously; an offline install remains successful and retries on a later
boot. A direct `/usr/bin/specdeck-mcp` stdio command remains available for any
MCP harness.

`adverge/specdeck.py` is the stdlib discovery/client seam: it reports install
facts, talks to the warm service when available, and falls back to a one-shot
stdio child when the service is disabled or absent. `adverge/specdeck_service.py`
owns the long-lived MCP child, token boundary, `/health`, `/tools`, `/call` and
`/refresh` endpoints. Service and console reads never start analysis or call a
model; only an explicit tool call reaches SpecDeck. The console route
`GET /api/v3/specdeck/status` and Connections **Experimental evidence
(SpecDeck)** card show install/service readiness, MCP configuration and the
operator/provision path; a failed download names the missing runtime instead of
showing a dead action. `peerforge specdeck` / `research specdeck` expose the
same seam.

The design is deliberately harness-agnostic: any MCP host can point at
`/usr/bin/specdeck-mcp` (generic stdio, no third-party plugin manager). The
data-model lesson from the NMR/SpecDeck papers is recorded in
`docs/SPEC_DECK_SERVICE.md`: keep evidence linked to measurements with stable
IDs and exact/collective/ambiguous support; use a deterministic local verifier
before adversarial critique; keep curation conditions/confidence/references
explicit; and never let a model call replace a local check. Those principles
are already reflected in this repository's citation audit, dataset provenance
validators, adversarial gate and formal-artifact assurance gate; the chemistry
runtime itself is provisioned outside the package.

Diagram (Mermaid `flowchart LR`):
[`docs/diagrams/specdeck-experimental-evidence.mmd`](diagrams/specdeck-experimental-evidence.mmd).
Contract: [`docs/SPEC_DECK_SERVICE.md`](SPEC_DECK_SERVICE.md).

## Final-output content pipeline (2026-12-12)

```mermaid
flowchart LR
  M["model / recorded answer"] --> F["fenced block<br/>mermaid · chart · stats · timeline"]
  M --> Q["> [!tone] callout"]
  F --> P["pf-doc-style.js parser"]
  Q --> P
  P --> B["block: type + validated spec"]
  B --> R["reader<br/>inline SVG / Mermaid / cards / rail"]
  B --> E["document engine<br/>HTML · PDF · poster · slide"]
  V["synthesize.validate<br/>claim id + number check"] --> B
  A["vendor/mermaid.min.js<br/>lazy, first diagram"] --> R
```

One parser feeds both surfaces, so the reader and the exported document cannot
disagree about what a block is. The validator sits on the synthesis path only:
it admits a block when it cites a known claim and every number in it appears in
that claim. `report._synthesis_block` carries the validated blocks beside the
paragraphs (with claim ids mapped to source numbers), so `report.json`,
`report.md`, the final-output reader and the LaTeX export read the same
blocks. A section may carry paragraphs and blocks together; neither path
suppresses the other. Mermaid is rendered in the console and carried as source
in a printed edition; a chart type the renderer does not draw is a table with a
caption naming it. Mermaid/block JSON is escaped for the LaTeX verbatim
environment rather than executed. The renderer emits portable ASCII for
pdfLaTeX: accented Latin becomes accent commands, typographic punctuation is
mapped, and remaining code points (for example CJK text) become explicit
`[U+XXXX]` markers so a report in any language still compiles; verbatim blocks
are folded the same way. `adverge/paper/readiness.py` feeds the report's exact
claim sentences, `[n]` bibliography, session record store and refutation state
into the PART 266 `evaluate_bound` gate (`M1`–`M6`), persists the result as
`paper_grounding` in `report.json`/`verification_result.json` and surfaces it
in the final-output diagnostics and LaTeX manuscript. Export routes and the CLI
backfill the gate on read for older reports that predate the persisted field,
so their LaTeX also carries the grounding section and title fact. The LaTeX
source can be compiled locally by `adverge/paper/compiler.py` (`pdflatex
-no-shell-escape`, bounded timeout, honest `unavailable` when absent). When a
task carries `paper_artifacts.json`, `adverge/paper/manuscript.py` compiles the
structured method/benchmark/systems/theory/review bundle instead: it validates
the claim-evidence graph, numeric provenance, verified citations, deterministic
tables, colour PGFPlots/TikZ graphs (grouped bars, line/scatter, heatmaps, 3D
surfaces, multi-panel), recorded PNG/JPG/PDF image assets, ingested real
photo/screenshot/robot-capture/video assets with SHA-256 and provenance
(`adverge/paper/assets.py`, video poster frame extraction) and
reproducibility/statistics/overclaim/reviewer checks, and writes
`references.bib` plus `manuscript_manifest.json` (including the last local
compile status and declared release links); missing or malformed evidence is a
named blocker, never fabricated text. `docs/paper_variants.md` records the
bundle contract, all six paper types and the stress-test gaps. The
`final-output-html` frame is self-contained with `connect-src 'none'` and no
`https:` sources, so a deliverable has no network egress. Catalogue:
the decision record.

## Documentation packaging: what ships (2026-12-13)

`scripts/check_docs.py` runs on the staged payload immediately before `dpkg-deb`,
beside `check_secrets.py`, and refuses the build when:

1. an internal document reached the payload — `OPEN_GAPS.md` (the register of
   unfixed defects), `HANDOFF.md`, `ARCHITECTURE.md`;
2. a shipped document names the build machine — an absolute developer home or
   media path, or the build user's account or host name;
3. a shipped documentation page reaches off the machine — a remote `src`, a
   remote stylesheet import, or an embedded foreign document.

What may ship is the build script's allowlist: `docs/user-guide/**` plus the
transparency documents it names (`AI_USE_AND_LIMITATIONS`, `PROVIDER_DISCLOSURE`,
`KEY_SECURITY`, `UPLOAD_GUIDE`, …). Vendored third-party trees are out of scope.
An interactive guide page may load local scripts; only a remote fetch is a
finding. Permissions stay `0644` root-owned. Covered by
`tests/test_doc_packaging.py`.

```mermaid
flowchart LR
  S["stage the payload"] --> K{"check_secrets.py<br/>credentials"}
  K -->|clean| D{"check_docs.py<br/>internal docs, build paths,<br/>remote content"}
  K -->|finding| X["refuse the build"]
  D -->|clean| B["dpkg-deb"]
  D -->|finding| X
```

## Local crash-consistent task storage (2026-12-19)

Task state stays file-first (`tasks/<task_id>/`) because every surface and the
browser download paths read those names, but final bundles are committed as
immutable generations.  A generation's files are written and fsynced inside a
temporary directory, the directory is renamed into
`.generations/<kind>/<generation>/` with a manifest, and only then is one
`current.json` pointer atomically replaced.  A crash before that pointer leaves
an ignored temporary/orphan generation; a crash after it leaves the new
generation authoritative and the compatibility mirror is healed on the next
read or by recovery.

```mermaid
flowchart LR
  W["report / manuscript / artifact writer"] --> C["CAS blob store (sha256)"]
  W --> G["immutable generation + manifest"]
  G --> P["single atomic current.json pointer"]
  P --> R["TaskCache / report loader"]
  P --> S["TaskSnapshot (pinned reads)"]
  R --> M["compatibility task files"]
  G --> I["SQLite WAL metadata index"]
  A["artifacts.build"] --> C
  A --> I
  L["RunLease + heartbeat"] --> S["session run_state"]
  T["typed metrics"] --- C
  T --- G
  T --- I
  T --- L
```

- `adverge/storage/generations.py`: commit, read precedence, healing, recovery
  (dead temporary generations, corrupt-pointer quarantine), pruning and
  referenced-digest collection.
- `adverge/storage/cas.py`: SHA-256 dedup, corruption verification, grace-period
  GC.
- `adverge/storage/index.py`: SQLite WAL projection of tasks, generations and
  artifact hashes.
- `adverge/storage/snapshots.py` + `cache.py`: pinned reader views (strictly
  generation-scoped) and cross-process invalidation keyed by pointer +
  direct-file stat.
- `adverge/storage/leases.py`: exclusive lock, heartbeat file, run states
  (`queued/running/committing/failed/halted/completed/recovering`) and stale
  recovery.
- `adverge/observability/typed_metrics.py`: gauges, cumulative counters,
  interval counters, distributions and latency samples with explicit
  `collect(reset=True)` semantics.
- Maintenance CLI: `python3 -m adverge.storage.maintenance gc|recover|index`.
  Tests: `tests/test_storage_durability.py` (crash points, subprocess readers
  and writers, GC, leases, metrics).  Contract: `docs/storage_durability.md`.

## Local inference engines and the local-llm arbiter (2026-12-14)

Two tuned engines share this machine's 8 GiB card and only one can be loaded at
a time: **Magnitude** on `http://127.0.0.1:10100/inference/v1` (Qwen4 35B-A3B
IQ2_S, `262,144` context) and **Strata** on `http://127.0.0.1:8080/v1`
(`qwen4-35b-a3b-compact`, `32,768`). The briefs are
`~/.local/share/local-llm/README.md`, `HARNESS-MAGNITUDE.md` and
`HARNESS-STRATA.md`; the single supported state changer is the arbiter
`~/.local/share/local-llm/local-llm` (`use`, `ensure`; exit 0 ready, 1 failed,
2 lock held).

At boot, `local-llm.service` (enabled) runs `local-llm boot`, which loads the
engine on record in `~/.local/share/local-llm/engine` (default `magnitude`) and
verifies its plan; `magnitude-qwen4.service` and `strata-qwen4.service` are
installed disabled, so only the arbiter starts either engine. `local-llm use`
holds a `flock` on `~/.local/share/local-llm/lock` (15-minute ceiling): a
concurrent caller waits and then proceeds; exit 2 means a switch is in flight
and the caller retries after a minute. Measured: Strata loads in ~18 s, Magnitude
cold in ~4 min, `local-llm boot` is a 1.9 s no-op when healthy; `local-llm open`
opens the active GUI (`:10100` Magnitude, `:8080` Strata).

`scripts/local_engine.py` is the application-side contract, shared by all five
repositories:

- `engine_for_url(base)` recognizes only the two loopback engine ports (8080,
  10100); llama.cpp's default moved to 8081 so it cannot shadow Strata.
- `ensure_ready(engine)` calls `use ENGINE` when the requested engine is not the
  one on record (serialised through the arbiter's lock), then `ensure` before a
  session's first request. Success is cached 30 minutes so the 1 h idle unload
  is primed rather than triggered by a request. The app never starts a model
  directly.
- `recovery_delay(engine, status, body)` applies the brief's actions: 422
  `model_does_not_fit` re-claims the engine; 404/409/503 or a refused connection
  call `ensure`, then retry after the backoff (30 s default).

The completion path (`adverge/inference/chat.py` in research and coding,
`scripts/llm_provider.py` in supervisor and study, `src/llm_manager.py` in
job-search) runs that preflight for endpoints on the two engine ports; cloud
records are untouched. `scripts/gpu_lease.py` classifies both 8080 and 10100 as
`heavy` (exclusive card holders) beside the legacy 47831.

```mermaid
flowchart LR
  C["provider call (base URL on 8080 or 10100)"] --> P["local_engine.engine_for_url"]
  P -->|not an engine| H["HTTP request"]
  P -->|strata or magnitude| U{"arbiter engine matches?"}
  U -->|no| USE["local-llm use ENGINE"]
  U -->|yes| ENS["local-llm ensure"]
  USE --> ENS
  ENS -->|0 ready| H
  ENS -->|1 failed| E["LocalEngineError: name brief, refuse"]
  ENS -->|2 lock held| W["wait, retry"] --> ENS
  H --> R{"422/404/409/503 or refused?"}
  R -->|yes| REC["recovery_delay: re-ensure, backoff"] --> H
  R -->|no| OK["completion or ChatError"]
```

## Adversarial code review

`adverge/adversarial/` adds a spec/diff review gate alongside existing `swarm_verifier`, `orchestration/patterns.py::review_a_draft`, `critique/saturation.py` and integrity/fidelity checks. `contract.py` derives deterministic negation/path/test/size checks from specs and repository contract docs; `review.py` runs parallel read-only critic lanes (`spec_compliance`, `architecture_security`, `correctness_edges`) with fresh provenance identities, then a moderator deduplicates violations. Deterministic and provenance failures veto critic PASS; missing spec/critics/valid JSON returns `NEEDS_REVIEW`. `scripts/adversarial_review.py` accepts any harness executable via `--critic lane=COMMAND` and optionally installs the portable skill to `~/.agents/skills/critic/SKILL.md` (not required by the package). Diagram type: Mermaid `flowchart LR`.

```mermaid
flowchart LR
  M["Existing meta-harness loop / run_pipeline"] <-->|file mailbox| L["Strategy/Publication Co-Lead"]
  M --> S["Owning AC stage"]
  S --> G["Existing workflow gate"]
  G --> C["Existing critic lanes"]
  G --> P["Literature provenance"]
  G --> CE["Content evidence"]
  G --> FV["Stacked final verification (math-scoped; non-math pass-through)"]
  FV --> HS["Hostile Striker"]
  FV --> BR["Blind Referee"]
  FV --> RG["Release gates"]
  C --> V["PASS / PASS_WITH_NOTES / FAIL / NEEDS_REVIEW"]
  P --> V
  CE --> V
  FV --> V
  V -->|blocked findings| R["Option-1 repair to owning stage"]
  R --> G
  V -->|PASS / PASS_WITH_NOTES| PG["Publication gate"]
  L --> PG
  PG --> A["Published"]
  PG --> K["Killed / withheld"]
```

Nominal-user path: the `.deb` installs `research-adversarial` (`pf-research-adversarial`) and `research adversarial`, ships `docs/adversarial_contract.md`, auto-configures critic lanes from the product provider seam (`providers.py`), and runs `workflow.apply_workflow_gate` after completed pipeline results. Review receipts are written under the task directory; no manual `/usr/local`, skill-symlink or external harness setup is required. Optional `--critic lane=COMMAND` overrides remain. Critic lanes resolve configured provider mappings (explicit `adversarial`/`workflow`, harness bindings, saved records, active policy) with stored id/env-name credentials, `$PEERFORGE_SECRETS`/`~/.config/peerforge/secrets.env`/`/etc/peerforge/secrets.env`/process-env fallback and multi-route fallback; the product state slug is stable across checkout and installed prefixes.

Diagram source: [`docs/diagrams/adversarial-code-review.mmd`](diagrams/adversarial-code-review.mmd) (Mermaid `flowchart LR`).

The public architecture and workflow SVGs use a slide grammar: white canvas, ink/muted/one-accent palette, shape legend (lead, existing stage, independent check/gate, output), and numbered rules below the figure. Existing components remain listed; the figures add the two-lead separation, stage-owned repair return, math-scoped pass-through and published/withheld outputs without renaming the existing AC modes.

Read-only two-lead visibility is exposed without a new write path: `research strategy --task-dir DIR|--task-id ID [--json]` (also `peerforge strategy`) renders `strategy_lead.json`, `strategy_charter.json`, `strategy_mailbox.jsonl` and `repair_lineage.json`; the TUI opens the same panel with `research --once --strategy-task-dir DIR` or interactively with `research --tui --strategy-task-dir DIR` (also `peerforge tui`). Missing records are reported unavailable; no model call or publication write occurs.

## Auto-provisioned workflow toolchain (2026-12-26)

`peerforge-research-tools-provision.service` is a default-enabled root oneshot
invoked asynchronously by `postinst` and at later boots. It calls the installed
`scripts/toolchain_provision.py` with `--tools playwright,manim,lean,z3,cvc5`
and fills root-owned `/opt/peerforge-tools`: Playwright 1.65.2 + Chromium
159/revision 1255, Manim 0.22.1, Lean 4.36.0 + Lake, Z3 4.15.4 and cvc5 1.1.2.
Each download is pinned by URL + SHA-256 where upstream publishes one; the
script is serialized with `flock`, idempotent, and records the verified manifest.
All adopted workflow tools are default-enabled: the package exposes no user
opt-in and performs no manual setup step. The SpecDeck provisioner is also
re-evaluated on boot and auto-replaces its tree when the packaged pin changes.
It creates `/usr/local/bin` wrappers and a system-Python `.pth` hook; the
research unit enables `PEERFORGE_TOOLS_DIR` and `PLAYWRIGHT_BROWSERS_PATH`.
`adverge/toolchain.py` adds the same path at runtime so the service and user
commands agree. Offline/failed downloads never fail `dpkg`; the workflow reports
typed `unavailable` and retries on next boot or explicit unit start. Manual
pinned fallback is documented in `docs/installation.md#manual-fallback-optional`.

Diagram source: [`docs/diagrams/toolchain-autoprovision.mmd`](diagrams/toolchain-autoprovision.mmd) (Mermaid `flowchart LR`).
