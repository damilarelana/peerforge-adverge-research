# PeerForge Adverge Research

<img src="docs/user-guide/images/readme-icon.svg" alt="PeerForge Adverge Research icon" width="72">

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
| Adversarial gate | Critics, content, math | CLI; auto gate |
| Runs & modes | Phased plans + auto-restart | Ask and run |
| Swarm control | Topologies, streams, tree | Work composer |
| Task tree | Lead/helper board + reminders | Task Tree |
| Action monitor | Pre-spawn + offline safety | Run options |
| Evidence/cites | Retrieval, checks, guards | Ask result |
| Lit. provenance | Citation audit + datasets | Library → Docs |
| Quality bench | Baseline vs gate metrics | Lit. provenance docs |
| Stage repair | All findings re-enter stage | Lit. provenance docs |
| Evidence gate | Content + executable math checks | Automatic gate |
| Strategy status | Read-only lead panel | CLI; TUI |
| SpecDeck | Warm MCP evidence service | Connections |
| Paper guidance | PESTO-style next steps | Research report |
| Context field | Anchors, gists, recall | Task context |
| Curated shelf | Sources, uploads, dedupe | Library; Sources |
| Reader & exports | Answer, evidence, PDF/LaTeX | Result card |
| Save location | Folder chooser per modal session | Final output |
| Prompt understanding | Subject route, layers, sizing | Ask; route |
| Paper variants | Compiled LaTeX + figures | Final output |
| Durable storage | Atomic, dedupe, WAL, GC | Run history |
| Task planning | Brief, plan, coverage, tools | Run plan |
| Providers | Records, models, routing, API | Settings → Providers |
| Agents/AutoSim | Plans, matrix, local broker | Settings; AutoSim |
| Formal assurance | Proof checks + commit gate | Run options |
| Rocq4All | Warm proof-check service | Local service |
| Integrity/keys | Secrets, policy, invariants | Settings; Doctor |
| Data clean | 30-day trash + delete | Settings → Data clean |
| Observability | Runs, traces, metrics, map | Observatory |
| Calibration | Lessons, coverage, revalidate | Lessons |
| Animation/media | Scene checks + 3D viewer | Result card |
| Media capture | Provenance screenshots/video | Research assets |
| TUI client | Curses console over local API | Terminal |
| TUI launcher | TUI/GUI entry + desktop icons | App menu |
| Packaging/UIs | Web, native, TUI, CLI, .deb | Releases |

## User guide

- [Interactive guide (HTML)](docs/user-guide/index.html)
- [Guide (PDF)](docs/user-guide/user-guide.pdf)
- [Markdown guide](docs/user-guide/USER-GUIDE.md) · [Generated reference](docs/user-guide/reference.html)
- [Literature provenance](docs/literature_provenance.md) — citation audit and schema-first dataset curation
- [Experimental evidence (SpecDeck)](docs/SPEC_DECK_SERVICE.md) — default-enabled auto-provisioned local workspace/service for spectra, molecules and evidence-linked reports

<img src="docs/user-guide/images/readme-user-guide.png" alt="PeerForge Adverge Research user guide sample page" width="760">

## Architecture

<img src="docs/user-guide/images/readme-architecture.svg" alt="Verification and publication architecture: existing meta-harness loop and AC modes preserved, Strategy/Publication Co-Lead, existing gate, math-scoped final verification, stage-owned repair, published vs withheld" width="900">

## Workflow — from question to cited report

<img src="docs/user-guide/images/readme-workflow.svg" alt="Research workflow from question entry through planning, retrieval, adversarial verification, stage-owned repair and cited output" width="900">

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
  **Z3 4.15.4**, and **cvc5 1.1.2**. Every adopted workflow tool is default-enabled:
  the package seeds no user opt-in and no manual setup step. No developer machine
  or secret is needed.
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
