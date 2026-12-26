# PeerForge Adverge Research

[![Release v9.10.118](https://img.shields.io/badge/release-v9.10.118-2563eb)](https://github.com/damilarelana/peerforge-adverge-research/releases/latest)
[![Python 3](https://img.shields.io/badge/python-3-3776AB?logo=python&logoColor=white)](#run-from-source)
[![Platform](https://img.shields.io/badge/platform-Linux%20(Debian%20%2F%20Ubuntu)-f59e0b)](#install-from-a-release)
[![Docs](https://img.shields.io/badge/docs-HTML%20%2B%20PDF-0f766e)](#user-guide)
[![Tests](https://img.shields.io/badge/tests-passing-16a34a)](#run-from-source)
[![Local-first](https://img.shields.io/badge/local--first-private%20data-111827)](#your-data-and-privacy)

A local-first research assistant for evidence-backed answers, reports and formal artifacts.

It is designed as a **meta-harness**: it routes work across multiple agent harnesses and provider models, runs selectable adversarial modes to critique and refine a result, and accepts output through deterministic evidence and verification gates. The aim is dependable work per unit of spend. Cost per delivered or accepted artifact is computed only when both the cost and the acceptance verdict are measured; anything unmeasured is shown as `not measured`, never as zero.

<img src="docs/user-guide/images/readme-console.png" alt="PeerForge Adverge Research console" width="900">

## Design intent

- **Harness diversity and model diversity are separate levers.** Provider records, harness bindings and mode plans choose which harness and which model attempt each stage instead of assuming one route is always best.
- **Adversarial modes are bounded.** The selectable AC modes (solo, relay, convergence, sidekick, verifier, sequential, phased) have role and round plans; round, session-wall-clock and handoff budgets stop a loop from oscillating or burning unbounded compute.
- **Evidence is checked before claims are accepted.** Findings stay bound to retrieved spans and citations; paper bundles must pass claim, number, citation, reproducibility and reviewer checks; missing or malformed evidence is a named blocker.
- **Formal checks are scoped honestly.** The optional assurance gate inspects exported formal artifacts, and Rocq4All is the fail-closed kernel checker for exported Lean/Rocq proofs. Prose claims are not passed off as formally proved.
- **Observability builds trust.** The console separates measured values from declared or unbuilt surfaces and shows blockers, activity and provenance instead of filling gaps with invented numbers.

## Verification direction

Agent swarms hit three reliability limits: human review does not scale, LLM-as-judge is not a deterministic correctness check, and different swarm topologies make acceptance hard to compare. Unverified diversity can produce confident disagreement rather than trust, so the design needs a trust model rather than a bigger judge. The target reuses state-of-the-art formal verification — specification, consistency, soundness and completeness evidence — as the control plane instead of trying to invent one from scratch.

The target design is a **kernel-gated commit boundary**: humans own the specification; agents may explore in any topology; exported formal results are checked by a machine-checked kernel (Rocq4All for Lean/Rocq) before updating trusted state. This build implements the evidence/citation gates, the formal-artifact assurance gate, and the fail-closed Rocq4All client/service for exported proofs. It does not claim that every prose claim is formally proved, or that the full agent swarm is kernel-gated today.

The evaluation path is **specify → prove the bridge → kernel-check the result → benchmark**: zero-bypass safety (ill-typed outputs blocked at the commit gate), cost per solved/accepted task against a baseline, and end-to-end speed with fail-fast checks and verified caches. These are proposed measures until their benchmarks run and record results.

The current commit path adds claim-level formal obligations: a claim that carries an exported proof artifact is checked by Rocq4All, while a claim without one is reported `unformalized` and can block under strict claim policy. A commit gate records the topology-independent decision before the mode handoff publishes trusted state. Real screenshots, camera frames and URL captures can be recorded through `research capture-asset` or the assets API with tool/device/time provenance; AutoSim has a bounded built-in local deterministic backend when no external runtime is available; and the self-contained 3D player applies recorded gravity/floor-restitution/damping simulation frames during playback.

## Interfaces — what to expect

| Interface | What you get |
|---|---|
| **Web GUI** | The research workspace: Ask and run, Runs, Library, Observatory, Settings and Guide, with curated sources in Research, live activity and explicit labels for surfaces that are declared but not mounted in this build. |
| **Native GUI** | A desktop window hosting the same research workspace and local API. |
| **TUI** | TUI-first launcher `research` (alias `pf-research`): `research` opens the native prompt-first terminal console (transcript + persistent bottom composer, compact header/footer, slash/overlay views; auto-starting/reusing the loopback service on a TTY); `research --tui`, `--gui`, `--web`, `--serve`, `--service URL`, `--no-start`, `--doctor`, `--once`; legacy `peerforge` / `peerforge-adverge` remain. The terminal dashboard covers Research, Runs, Library, Observatory, Settings and Guide with mode-aware run lanes, composer/plan preview/confirmed writes, SSE + polling, hidden provider-key input and `--once --fixture` snapshots. Desktop icons: **Research (GUI)** and **Research (TUI)**. Startup auto-restores the last session journal and SSE reconnects with bounded backoff. |
| **CLI** | Research runs, provider checks, calibration, lessons, agents, branches, matrix, doctor, animation and literature audit/curation commands (`peerforge literature check|curate|validate|list|show|status`). |

## Feature Overview (Birds-Eye View)

| Feature | What it does | Where to find it |
|---|---|---|
| Adversarial code review | Reviews delivered artifacts and spec diffs through auto-configured provider critic lanes, deterministic negation/contract checks and moderator synthesis, both on demand (`research adversarial` / `research-adversarial`) and automatically after completed runs; never fabricates PASS. | `research adversarial`; `docs/adversarial_code_review.md`; `docs/adversarial_contract.md` |
| Research runs and modes | Runs grounded research through selectable adversarial modes, including phased and sequential plans, with visible stages and reusable handoffs; interrupted console runs auto-restart from persisted launch/session state (bounded). | Ask and run; Runs |
| Swarm topologies and shared stream | Shared AC-engine path picks who reads whom (complete, mesh, federated, parallel-path dual-branch reconciliation, ring, star, debate) with parallel remote-provider phases, local-model serialization, per-run topology metadata, an ordered shared stream (`tasks/<id>/swarm_stream.json`), bounded cursors and scaling guidance. Selectable `swarm_tasktree` mode runs a lead/helper five-table task-tree swarm over roster harnesses: Settings → Agents assigns harnesses to `lead` + `helper-N` role slots (swap/reassign), Settings → Providers & routing defines each harness's provider record/model route (with Task Tree role column and per-role route preview), and routing refusals happen before the board exists. Existing engine and phased/pattern runs use the same task tree by default (`coordination: false` opts out). Runs → Agents includes mode-neutral Live Swarm Map and Swarm Activity for every swarm mode (result/attempts, sequential steps, phased/pattern reports, nested invocations; stage axis labelled phases or steps, map falls back to recorded agent activity when no graph/units exist); the fixed deep-research synthesis panel carries no topology control. | `adverge.runner.engine` / `adverge/modes/swarm_tasktree.py` / `adverge/orchestration/task_coordination.py` / `gui/frontend/agent-plan-panel.js` / `gui/frontend/settings-page.js` / `docs/SWARM_TOPOLOGIES.md` / `docs/swarm_tasktree.md` |
| Task-tree coordination and time reminders | Role-aware five-table board over the bounded blackboard: lead writes announce/assign, lead+helpers write notes/subtasks/landed; tasks can be split into children up to bounded depth/nodes, leaves claimed with expiring leases, landed with evidence and rolled up when all children land; assignments and time-remaining reminders are persisted with the tree. Budgeted runs also append one-shot time-remaining reminders to agent prompts and results. | `adverge/swarm/task_tree.py` / `adverge/orchestration/task_coordination.py` / `adverge/budget/limits.py` / `docs/swarm_tasktree.md` |
| Layered action monitoring | Pre-spawn monitor scans argv/prompt with deterministic rules and an optional injectable classifier (observe default; enforce blocks; classifier error fail-closed), records findings, and parks a team-scoped block behind a human-review hold; an offline monitor reviews durable records across agents, correlates repeated findings and writes a bounded report. | `adverge/integrity/action_monitor.py` / `adverge/runner/engine.py` |
| Evidence and citations | Collects passages through multiple retrieval adapters, checks entailment, binds claims to sources, checks identifiers/citations and flags off-topic or ungrounded answers. | Ask result; Research report |
| Literature provenance | Audits manuscripts' references against Crossref/OpenAlex, attributes in-text claims and checks supported passages against cited full text; curates schema-first datasets from CSV/TSV/XLSX/PDF/DOCX/text with verbatim cell/page provenance and warnings. | Library → Docs; CLI `peerforge literature`; `docs/literature_provenance.md` |
| Experimental evidence (SpecDeck) | Optional analytical-data workspace and stdio MCP/warm loopback service for spectra, molecules and evidence-linked reports. The package's provision service downloads the pinned runtime after install, the warm service keeps an MCP child ready for the workflow, and the console shows readiness and the generic MCP snippet on Connections; no chemistry analysis or model call starts on a page read. | `adverge/specdeck.py`; `adverge/specdeck_service.py`; `scripts/specdeck_provision.py`; `GET /api/v3/specdeck/status`; `docs/SPEC_DECK_SERVICE.md`; `/usr/bin/specdeck-mcp` |
| Paper-guided exploration | Additive PESTO-inspired path (`paper_guidance.py`): builds a research dependency graph from retrieved papers, derives focused gap/method/experiment/analysis tasks with evidence-backed rubrics, scores candidate next steps, and records them as unverified proposals alongside the existing pipeline — never as evidence claims. | Research report; `tasks/<id>/paper_guidance.json` |
| Long-context field | SGF-inspired context stack (`context_field.py`): exact anchors + recent window, bounded merged gist wells, exact orbital memory on disk (`tasks/<id>/context/orbital_memory.jsonl`) and rare-term query recall, composed with the existing ladder/window fitter. | Run prompts; `context_field`; task context memory |
| Curated library and shelf | Organizes papers, notes and uploaded sources into a small curated shelf with local shelf identity, de-duplication and sanitation reporting. | Library; Sources |
| Final-output reader and exports | Shows an answer-first report, validated rich blocks, evidence, provenance, activity tabs and paper-grounding checks, then exports Markdown, HTML, JSON, deterministic LaTeX paper source (`.tex`), locally compiled paper PDF, print/PDF and slide-style views. | Result card → final output |
| Evidence-backed paper variants | Compiles recorded method, benchmark/dataset, systems, theory, review and prose bundles into verified LaTeX/BibTeX, deterministic tables, colour PGFPlots/TikZ graphs (grouped bars, line/scatter, heatmaps, 3D surfaces, multi-panel), deterministic synthetic renders (3D scenes, panoramas, rollout sheets), recorded image assets and a release manifest, with claim/number/citation/reproducibility checks, compile status and named blockers for missing or malformed artifacts. Records real photos, screenshots, robot captures and videos through `research ingest-asset` or the research assets API with SHA-256, dimensions/duration, poster frames and supplied provenance in `assets/manifest.json`; the compiler embeds ingested images or video posters via `asset_id`. | `paper_artifacts.json`; `adverge/paper/assets.py`; `docs/paper_variants.md` |
| Durable run storage | Commits reports and manuscript sidecars as immutable generations behind one atomic pointer, deduplicates built artifacts by SHA-256, indexes tasks/artifacts in SQLite WAL for cross-task queries, provides pinned snapshot reads with cache invalidation, and keeps heartbeat run leases plus typed storage metrics. | Run history; `docs/storage_durability.md` |
| Prompt understanding and task planning | Builds a research brief and bounded task plan, records tool coverage and offers local document/PDF helpers with deterministic checks. | Run plan; final output |
| Providers and local inference | Manages provider records, model lists, local engines and harness bindings, with budget-aware routing, a compatible local API and connection settings. | Settings → Providers; Connections |
| Agents, matrix and AutoSim | Shows agent/mode pools, runs agent plans and checks, assigns Task Tree lead/helper harness roles with route previews, and uses a local AutoSim broker for program-discovery tasks; the broker prefers an external runtime and falls back to a built-in local deterministic fit/viewer when unavailable. | Settings; AutoSim; Matrix; Providers & routing |
| Formal-artifact assurance | Provides the assurance gate with explicit flags, configuration precedence, report states and honest limits; claim-level obligations check exported proof artifacts through Rocq4All and the commit gate blocks the handoff before trusted state. | Run options; `docs/assurance.md` |
| Rocq4All kernel service | Provides the default local warm checker broker and fail-closed client for exported Lean/Rocq proof artifacts, with caching and AC-mode-independent verdicts. | Local service; `docs/ROCQ4ALL_SERVICE.md` |
| Integrity and key safety | Checks configuration integrity, agent harness safety, key names/state and architecture invariants without reading private key values into pages. | Settings; Doctor; CLI |
| Observability | Shows run history, receipts, traces, metrics and health on panes and a local status surface, with copyable evidence for inspection; Runs → Agents renders bounded, mode-neutral Live Swarm Map and Swarm Activity (system arcs + per-agent lanes/events, phases or steps) from task records for every swarm mode. | Observatory; Runs |
| Learning and calibration | Records lessons and coverage, revalidates changes and produces calibration reports for the research workflow. | Lessons; Calibration |
| Animation checks and media | Checks an animation scene and its rendered outputs through ordered checkpoints; the final-output reader renders recorded image/video/animation blocks and opens the self-contained Three.js player when a task carries a recorded `experience.json`. AutoSim's external broker viewer remains optional. | CLI `peerforge animation check`; `docs/ANIMATION.md` |
| Real-media capture and simulation playback | Records real screenshots, camera frames and URL screenshots with provenance via `research capture-asset` / the assets API, embeds recorded media in papers, and plays deterministic gravity/floor-restitution/damping simulation frames in the self-contained 3D viewer. | CLI; Research assets; `docs/ANIMATION.md`; `docs/AUTOSIM_SERVICE.md` |
| TUI terminal client | Additive stdlib `adverge_tui` client over the existing local service: native prompt-first transcript shell with persistent bottom composer, compact header/footer, slash/overlay focused views, canonical round/chain/phased/task-tree run views, composer/plan preview/confirmed writes, report/evidence/final-output metadata views, SSE reconnection with polling fallback, loopback/route-allowlist enforcement, secure hidden key entry, resize/Unicode/non-TTY handling, startup session restore, engine auto-restart and fixed-fixture `--once` snapshots. No engine imports, direct task writes or process signals. | Terminal: `python3 -m adverge_tui` / `peerforge tui` |
| Launcher and desktop icons | TUI-first `research` / `pf-research` canonical entry; service reuse/user-owned loopback autostart with lock/pid/log; `--tui`, `--gui`, `--web`, `--serve`, `--service`, `--no-start`, `--doctor`, `--once`; `Research (GUI)` / `Research (TUI)` desktop entries; legacy `/usr/bin/peerforge` and `/usr/bin/peerforge-adverge` preserved. | `peerforge/launcher.py`, `packaging/deb/research`, desktop entries, `scripts/build_deb.sh` |
| Interfaces and packaging | Ships the web console, native window, terminal dashboard, CLI and Linux `.deb` package with release checksums. | App menu, browser, terminal, Releases |

## User guide

- [Interactive guide (HTML)](docs/user-guide/index.html)
- [Guide (PDF)](docs/user-guide/user-guide.pdf)
- [Markdown guide](docs/user-guide/USER-GUIDE.md) · [Generated reference](docs/user-guide/reference.html)
- [Literature provenance](docs/literature_provenance.md) — citation audit and schema-first dataset curation
- [Experimental evidence (SpecDeck)](docs/SPEC_DECK_SERVICE.md) — optional auto-provisioned local workspace/service for spectra, molecules and evidence-linked reports

<img src="docs/user-guide/images/readme-user-guide.png" alt="PeerForge Adverge Research user guide sample page" width="760">

## Architecture

<img src="docs/user-guide/images/readme-architecture.svg" alt="Top-down system architecture: surfaces, local API, literature provenance, adversarial review, optional SpecDeck evidence service, research pipeline branch, model and safety branch, and private data" width="900">

## Workflow — from question to cited report

<img src="docs/user-guide/images/readme-workflow.svg" alt="Research workflow from question entry through planning, retrieval, verification and cited output" width="900">

### Swarm Task Tree role and harness routing

<img src="docs/user-guide/images/readme-tasktree-role-routing.svg" alt="Swarm Task Tree roles in Settings Agents, harness provider/model routes in Settings Providers, dispatch through run_pipeline, and TaskBoard records" width="900">

## Requirements and installation

### System requirements

- **Platform:** Debian/Ubuntu **amd64**, systemd, Python 3.10+; a clean
  end-user machine does not need access to a developer checkout, developer
  virtualenv, `/home` data, or preinstalled service state. Other architectures
  and non-systemd hosts are not supported by the packaged units.
- **OS dependencies:** no manual `pip`, `npm` or `apt` package installation is
  required. `apt` resolves the declared packages in one transaction; the
  installed application tree is read-only.
- **Default-enabled auto-provisioned services and tools:** the `.deb` ships the
  provisioners and sets up systemd oneshot/service units. On install and later
  boots they download or build pinned runtimes into root-owned read-only paths:
  **SpecDeck** (`/opt/specdeck`), **AutoSim** (`/opt/peerforge-autosim`),
  **Rocq4All** (`/opt/rocq4all`), and the shared workflow toolchain
  (`/opt/peerforge-tools`): **Playwright 1.65.2 + Chromium 159.0.8154.6**
  (browser revision 1255), **Manim Community 0.22.1**, **Lean 4.36.0 + Lake**,
  **Z3 4.15.4**, and **cvc5 1.1.2**. No developer machine or secret is needed.
- **Network and offline behaviour:** first provisioning needs network access.
  An offline or failed download never fails `dpkg`; the affected feature reports
  a typed `unavailable` state and retries on the next boot or with
  `sudo systemctl start peerforge-research-tools-provision.service` (or the
  matching service provisioner).
- **Credentials and optional limits:** the end user supplies their own provider
  API keys/Ollama endpoint; no key or developer credential is packaged. Manim
  text/LaTeX rendering is optional and needs a LaTeX installation. Lean IR is
  project-scoped and is not a global always-on service. Playwright/Chromium,
  Manim, Lean, Z3 and cvc5 can also be installed manually at the same pinned
  versions; exact links and commands are in
  `docs/installation.md#system-requirements`.
- **Data locations:** installed code is read-only under `/usr/lib/peerforge`;
  service state is `/var/lib/peerforge`; user run state is
  `$XDG_STATE_HOME/peerforge/adverge-research` (default
  `~/.local/state/peerforge/adverge-research`); tool runtimes are read-only
  under `/opt/`; provider secrets are `~/.config/peerforge/secrets.env` (mode
  0600) or the system copy `/etc/peerforge/secrets.env`. Reports and user
  uploads stay in the user state/data directories. See
  `docs/SPEC_DECK_SERVICE.md`, `docs/AUTOSIM_SERVICE.md` and
  `docs/ROCQ4ALL_SERVICE.md`.
- **Verification boundary:** the packages are validated on an installed
  Debian/Ubuntu host; pristine clean-VM install is the reference deployment
  target and should be run before a fleet rollout.

- **Install from release:**

1. Download the latest `.deb` and checksum file.
2. Optionally verify with `sha256sum -c`.
3. Install (one transaction; dependencies are resolved automatically):

   ```bash
   sudo apt install ./peerforge-adverge_<version>_amd64.deb
   ```

4. Open **PeerForge Adverge Research** from your applications menu or open the local console. The **Guide** in the app covers setup, providers and troubleshooting.

## Run from source

From the application root:

```bash
python3 -m peerforge.cli serve --headless
```

Open <http://127.0.0.1:8593>. To build and install the Debian package from a source checkout, run `./install.sh`.

## Adversarial code review

- The `.deb` installs `research-adversarial` (`pf-research-adversarial`) and exposes `research adversarial`; the packaged contract `docs/adversarial_contract.md` loads by default and `--artifact-file` reviews a delivered file without a git checkout.
- Critic lanes follow configured provider mappings (`adversarial`/`workflow`, harness bindings, saved records, active policy), resolve stored id/env-name credentials and `$PEERFORGE_SECRETS`/`~/.config/peerforge/secrets.env`/`/etc/peerforge/secrets.env`/process env, and fall back across usable routes; no external harness command or `/usr/local` install is required. Without a usable provider the result is `NEEDS_REVIEW`, never a fabricated PASS.
- Completed runs automatically receive an adversarial review receipt under the task directory; `FAIL`/`NEEDS_REVIEW` block acceptance with a structured blocker. `--provider off`, `--critic lane=COMMAND` and `ADVERGE_ADVERSARIAL_AUTO=0` remain available; see [docs/adversarial_code_review.md](docs/adversarial_code_review.md).


## Your data and privacy

- Your documents, uploads, sources, generated results and settings stay on this computer.
- API keys are stored locally and are never included in the app package.
- Nothing you add is uploaded to this repository.
- Upgrading or reinstalling does not remove your data.
- AI-generated content may be wrong and is not professional advice. Review sources and outputs before relying on them.

## Documentation

- Open **Guide** in the app for setup, exact data locations, feature help and troubleshooting.
- Release notes, packages and checksums are on the [Releases](https://github.com/damilarelana/peerforge-adverge-research/releases) page.
