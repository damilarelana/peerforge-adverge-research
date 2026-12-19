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

## Interfaces — what to expect

| Interface | What you get |
|---|---|
| **Web GUI** | The research workspace: Ask and run, Runs, Library, Observatory, Settings and Guide, with curated sources in Research, live activity and explicit labels for surfaces that are declared but not mounted in this build. |
| **Native GUI** | A desktop window hosting the same research workspace and local API. |
| **TUI** | Not shipped in this release; use the web console, native window or CLI. |
| **CLI** | Research runs, provider checks, calibration, lessons, agents, branches, matrix, doctor and animation commands. |

## Feature Overview (Birds-Eye View)

| Feature | What it does | Where to find it |
|---|---|---|
| Research runs and modes | Runs grounded research through selectable adversarial modes, including phased and sequential plans, with visible stages and reusable handoffs. | Ask and run; Runs |
| Evidence and citations | Collects passages through multiple retrieval adapters, checks entailment, binds claims to sources, checks identifiers/citations and flags off-topic or ungrounded answers. | Ask result; Research report |
| Curated library and shelf | Organizes papers, notes and uploaded sources into a small curated shelf with local shelf identity, de-duplication and sanitation reporting. | Library; Sources |
| Final-output reader and exports | Shows an answer-first report, validated rich blocks, evidence, provenance, activity tabs and paper-grounding checks, then exports Markdown, HTML, JSON, deterministic LaTeX paper source (`.tex`), locally compiled paper PDF, print/PDF and slide-style views. | Result card → final output |
| Evidence-backed paper variants | Compiles recorded method, benchmark/dataset, systems, theory, review and prose bundles into verified LaTeX/BibTeX, deterministic tables, colour PGFPlots/TikZ graphs (grouped bars, line/scatter, heatmaps, 3D surfaces, multi-panel), deterministic synthetic renders (3D scenes, panoramas, rollout sheets), recorded image assets and a release manifest, with claim/number/citation/reproducibility checks, compile status and named blockers for missing or malformed artifacts. Records real photos, screenshots, robot captures and videos through `research ingest-asset` or the research assets API with SHA-256, dimensions/duration, poster frames and supplied provenance in `assets/manifest.json`; the compiler embeds ingested images or video posters via `asset_id`. | `paper_artifacts.json`; `adverge/paper/assets.py`; `docs/paper_variants.md` |
| Durable run storage | Commits reports and manuscript sidecars as immutable generations behind one atomic pointer, deduplicates built artifacts by SHA-256, indexes tasks/artifacts in SQLite WAL for cross-task queries, provides pinned snapshot reads with cache invalidation, and keeps heartbeat run leases plus typed storage metrics. | Run history; `docs/storage_durability.md` |
| Prompt understanding and task planning | Builds a research brief and bounded task plan, records tool coverage and offers local document/PDF helpers with deterministic checks. | Run plan; final output |
| Providers and local inference | Manages provider records, model lists, local engines and harness bindings, with budget-aware routing, a compatible local API and connection settings. | Settings → Providers; Connections |
| Agents, matrix and AutoSim | Shows agent/mode pools, runs agent plans and checks, and connects to a local AutoSim broker for program-discovery tasks when configured. | Settings; AutoSim; Matrix |
| Formal-artifact assurance | Provides an assurance gate for formal-artifact checks, with explicit flags, configuration precedence, report states and honest limits. | Run options; `docs/assurance.md` |
| Rocq4All kernel service | Provides the default local warm checker broker and fail-closed client for exported Lean/Rocq proof artifacts, with caching and AC-mode-independent verdicts. | Local service; `docs/ROCQ4ALL_SERVICE.md` |
| Integrity and key safety | Checks configuration integrity, agent harness safety, key names/state and architecture invariants without reading private key values into pages. | Settings; Doctor; CLI |
| Observability | Shows run history, receipts, traces, metrics and health on panes and a local status surface, with copyable evidence for inspection. | Observatory; Runs |
| Learning and calibration | Records lessons and coverage, revalidates changes and produces calibration reports for the research workflow. | Lessons; Calibration |
| Animation checks and media | Checks an animation scene and its rendered outputs through ordered checkpoints; the final-output reader renders recorded image/video/animation blocks and opens the self-contained Three.js player when a task carries a recorded `experience.json`. AutoSim's external broker viewer remains optional. | CLI `peerforge animation check`; `docs/ANIMATION.md` |
| Interfaces and packaging | Ships the web console, native window, CLI and Linux `.deb` package with release checksums. | App menu, browser, terminal, Releases |

## User guide

- [Interactive guide (HTML)](docs/user-guide/index.html)
- [Guide (PDF)](docs/user-guide/user-guide.pdf)
- [Markdown guide](docs/user-guide/USER-GUIDE.md) · [Generated reference](docs/user-guide/reference.html)

<img src="docs/user-guide/images/readme-user-guide.png" alt="PeerForge Adverge Research user guide sample page" width="760">

## Architecture

<img src="docs/user-guide/images/readme-architecture.svg" alt="Top-down system architecture: surfaces, local API, research pipeline branch, model and safety branch, and private data" width="900">

## Workflow — from question to cited report

<img src="docs/user-guide/images/readme-workflow.svg" alt="Research workflow from question entry through planning, retrieval, verification and cited output" width="900">

## Install from a release

Linux `.deb` packages and checksums are published on the [Releases](https://github.com/damilarelana/peerforge-adverge-research/releases) page.

1. Download the latest `.deb` and checksum file.
2. Optionally verify with `sha256sum -c`.
3. Install:

   ```bash
   sudo dpkg -i peerforge-adverge_<version>_amd64.deb
   sudo apt-get install -f
   ```

4. Open **PeerForge Adverge Research** from your applications menu or open the local console. The **Guide** in the app covers setup, providers and troubleshooting.

## Run from source

From the application root:

```bash
python3 -m peerforge.cli serve --headless
```

Open <http://127.0.0.1:8593>. To build and install the Debian package from a source checkout, run `./install.sh`.

## Your data and privacy

- Your documents, uploads, sources, generated results and settings stay on this computer.
- API keys are stored locally and are never included in the app package.
- Nothing you add is uploaded to this repository.
- Upgrading or reinstalling does not remove your data.
- AI-generated content may be wrong and is not professional advice. Review sources and outputs before relying on them.

## Documentation

- Open **Guide** in the app for setup, exact data locations, feature help and troubleshooting.
- Release notes, packages and checksums are on the [Releases](https://github.com/damilarelana/peerforge-adverge-research/releases) page.
