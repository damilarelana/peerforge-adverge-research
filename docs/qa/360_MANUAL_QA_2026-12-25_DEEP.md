# 360-degree manual QA and computer-use — research (2026-12-25, deep pass)

**Status:** COMPLETED locally. Staged `production/code` from `b7dd67b`, isolated
`HOME=/tmp/opencode/qa-2026-12-25-deep/home-research2`, loopback service on
`:18594`; no live model/provider call, no push, no rebuild/release.

## Observed evidence

| Area | Checks and observations | Result |
|---|---|---|
| Web destinations | `/research`, `/runs`, `/library`, `/observatory`, `/settings`, `/docs/user-guide/`, `/nonexistent-route` at 375/768/1440; no horizontal overflow; only expected aborted EventSource stream; theme dark→light; locale en→fr labels `Recherche`/`Exécutions`/`Mode AC`/`Demander et lancer` | PASS |
| Ask composer | Advanced closed by default; stage-mode matrix now inside Advanced and not visible when closed; mode select 8 AC modes; Task Tree updates plan summary and stage matrix; `Synthesis/Entailment judge/autosim/formalise` rows are unique (no duplicate `stage_entailment_judge`); `Plan agents` link opens `/settings?mode=swarm_tasktree#agents` with Task Tree active | PASS after fix |
| Providers & routing | `/api/v3/providers/routes` now lists all 7 effective provider records (policy + seam); route provider picker offers them; clean install starts with 0 declared agents and offers `Create agents.yaml from the template`; creating it yields 7 declared / 7 available, provider route rows `declared: true`, `/api/v3/agent-plan` roster `schedulable: true` | PASS after fix |
| Inspector / rail / palette | Inspector closes (column reclaimed, body cleared), reopens on a new surface selection; closed re-select stays closed; Ctrl-K palette opens with focus; rail labels plain language; declared-not-in-built group expands | PASS |
| Runs swarm views | `Runs → Agents`: Live Swarm Map and Swarm Activity honest empty states on a clean task root; with a synthetic task (`swarm_graph.json`, `runtime/events.jsonl`, task-tree `result.json`) both panels render components/agents/phases/counts and recent runs lists the task | PASS |
| Native GUI | Tauri binary `native-gui/window/target/release/peerforge-window` launched with `PEERFORGE_URL=http://127.0.0.1:18593`; `wmctrl` window **PeerForge Adverge**; log `hosting`/`navigated` to the staged service | PASS |
| TUI | `--once` fixtures `tasktree`, `unknown_mode`, live service, and `<80x24` clip warning; PTY interactive `/help`, `/context`, unknown slash command; Ctrl-C exits cleanly | PASS |
| CLI / launcher | `research --version` 9.10.118, `--help`, `--doctor` (loopback/health/state/config, no secrets), `--once`, no-TTY rc 2; `peerforge.cli doctor --include-v96` probes ok; mode contract gate exits 0 | PASS after fix |
| Staging isolation | `checkout_root()` in a staged copy resolves to `production/code` (not the outer checkout); `/api/v3/agents/status` root/path are staged; template resolves to `adverge/agents.yaml.example` | PASS after fix |

## Findings fixed

1. Duplicate `Entailment judge` row (two controls named `stage_entailment_judge`)
   and advanced stage controls visible on the default surface. `ask-composer.js`
   now skips utility calls already declared as stages; `index.html` places the
   stage matrix inside the closed-by-default Advanced disclosure.
2. `Plan agents` dropped the selected mode (`/settings#agents` opened
   Convergence). Composer link now carries `?mode=<mode>`, settings reads it
   for the Agent Plan panel, and `shell.js` preserves the query string on
   in-page destination navigation.
3. Provider route picker was empty while the records table named 7 providers:
   `providers_routes.py` read only saved seam records. It now returns
   `view_effective_records()` and resolves a policy row via `effective_record`.
4. Staged copy leaked the checkout root (`agents.yaml`, build info) and
   `load_registry()` resolved from cwd, so Providers & routing / Agent Plan
   reported "no agent command in agents.yaml" while Agents listed 7 available.
   Fixed `checkout_root()` staging detection, registry base resolution
   (`ADVERGE_CONFIG` parent → checkout/app root), and packaged template lookup.
5. `scripts/check_mode_contract.py` expected 11 mode ids (missing
   `swarm_tasktree`); updated to 12.

## Tests and gates

- Targeted: `tests/test_ui_minimal_default.py`,
  `test_provider_harness_routes.py`, `test_repo_paths.py`, `test_agent_plan.py`,
  `test_part401_stage_modes.py`, `test_part336_packaging.py`,
  `test_part337_navigation.py`, `test_part341_console_density.py`,
  `test_part386_spec.py`, `spec/test_registry_cursor.py` → **185 passed**;
  `scripts/check_mode_contract.py` → rc 0.
- Guide editions regenerated (`user_guide_contract.py`, `user_guide_man.py`,
  `build_guide_fr.py`, `user_guide_pdf.py`); complete-copy resync 78/78 and
  live/archive spec byte-identical.
- Staged copy `stage_production.py --check` → 700 files, `problems: []`.

## Residual boundaries

- Installed `.deb` rebuilt/reinstalled 2026-12-25 and manual QA completed on
  the installed payload: isolated fresh onboarding (`Create agents.yaml` -> 7
  declared/7 available -> Task Tree lead/helper roles), installed service UI,
  installed TUI/CLI/doctor, native Tauri window, and `RELEASE.json` full-commit
  metadata. No live external paid provider/model call was made.
