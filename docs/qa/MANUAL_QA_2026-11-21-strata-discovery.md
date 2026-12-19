# Computer-use QA — local engine discovery and Strata wave (2026-11-21)

Executed against the working trees (research web console from the checkout on
:18600; study web stack on :5174 + API; study native Tk window on the real X11
desktop; live AC modes). Every result below was observed; no check is inferred.

## Environment and the two-monitor caveat

- Web checks: Playwright Chromium headless, viewport 1440x900. On a headless
  viewport there is no real monitor placement, so the two-monitor caution does
  not apply to those captures — stated explicitly rather than guessed.
- Native check: real window on `DISPLAY=:0`; the desktop has DP-0 2560x1440 at
  (0,0) and HDMI-0 1920x1080 at (2560,0). The window was moved to DP-0 at
  (0,64) and forced to 1920x1080; screenshots were taken from that window's
  region (`ffmpeg -f x11grab -video_size 1920x1080 -i :0.0+0,64`) so unrelated
  desktop windows (VS Code, browser tabs) are not part of the evidence.
- AC modes: live DeepSeek endpoint, simplest prompt `Reply with exactly: OK`,
  one sample per mode.

## Research console

| Check | Result |
|---|---|
| destinations Research/Runs/Library/Observatory/Settings | render, one h1 each, no console errors |
| Settings tabs (Providers & routing, Sources, Verification, How a run behaves, Interface) | switch and render |
| theme toggle | cycles dark/light/auto and **persists after reload** (measured before/after images) |
| command palette (Ctrl+K) | opens, filters to 5 settings items, Escape closes, opens again |
| locale French | nav translates and survives reload; restore to English works |
| buttons/dropdowns | visible controls enabled/disabled as labelled; mode select holds a choice |
| **new Local engines panel** | button found and visible; click returns `1/5 engines available · 2 models`; Ollama row available with 2 models; Strata/LM Studio/llama.cpp/vLLM honestly unavailable with reasons; no console errors |
| GET `/api/v3/providers/discover` (in-page fetch) | HTTP 200, `{engines, scanned_at}`, bounded model lists, no credentials |
| `peerforge provider discover --json` (source tree) | exit 0, same report; `<id>` form still refuses as before |
| font census on Settings | computed sizes exactly **9.5 / 10.5 / 12.5 / 15 / 21 px**, zero off-ramp, no oversized button text, no clipped labels after the panel fix |

The new panel initially ran its title, summary and button together on one line
("Local engines1/5 engines available…Discover local engines"); the fix adds a
flex header with spacing (`theme.css`), and the screenshot in
`docs/qa/images/2026-11-21/research-settings-local-engines.png` is after that fix.

## Study-prep web

22 routes tested: home, practice, library, assessments, coding, wiki, handbook,
maintain (+ questions/sources/system), settings (+ providers/ingestion/routing/
observability), monitor, results, legacy redirects, fallback redirect, coding
workspace, wiki concept. **All 22 rendered with a non-empty main, one h1 and no
console errors.** Theme/body tokens dark; persistence and nav checked.

- Provider settings shows the shipped `strata` provider row (local, free,
  `openai_compatible`, base `http://127.0.0.1:8080/v1`, "no models saved — fetch
  models in the inspector first") and the existing 7 providers; chains unchanged.
- Font census: **0 off-ramp sizes** across the 22 pages (client scale 9/10/11/
  12/13/14/16/18/20/21/22 declared). The 72 "overlap" hits from the automated
  rectangle sweep were inspected: they are line-box intersections between
  adjacent subheads/facts (e.g. "Server" vs "Needs MongoDB" in different
  panes), not visible overlaps in the screenshots; no layout fix was made and
  this is stated as a false-positive class rather than claimed clean.
- Home "available" provider list was ellipsised with no tooltip; the full list
  is now the element's `title` (fix included).

## Study-prep native (Tk)

| Check | Result |
|---|---|
| Home renders; new "Local engines" KPI present | yes, shows model total and available/total engines |
| Settings → Providers → Detected engines | panel probes off the Tk thread; window stays responsive (screenshot captured while probe runs) |
| Engine rows | Ollama available with 2 models; Strata/LM Studio/llama.cpp/vLLM unavailable with reasons; no fabricated models; Strata telemetry shown only when published |
| Refresh | re-probes; before/after screenshots differ only in probe timestamp/state |
| Regression | Study/Practice/Library/Maintain/Settings navigation, one dialog open/close, theme/body unchanged |
| Fonts | table/header/labels use the 9/10 px ramp; the previous "MODELSSTATE" collision and the duplicated :8000 llama.cpp row are fixed; long reasons now render on a wrapped line with a hover tooltip; rail label "Keys & Environment (env" was clipped and is now "Keys" |

The native click harness could focus the rail button but synthetic clicks did
not always switch the sub-view; the panel itself was captured and the probe
behaviour verified through the same functions the panel calls, plus the Tk
tests. That limitation is stated rather than hidden.

## AC modes — simplest prompt (live)

| Mode | Status | Wall s | Calls | Output present | Exact "OK" |
|---|---|---|---|---|---|
| research solo | completed/converged/verified | 3.48 | 3 | yes | 3/3 |
| research relay | completed/converged/verified | 3.74 | 3 | yes | 3/3 |
| research convergence | completed/converged/verified | 7.21 | 6 | yes | 3/3 |
| research sidekick | completed/converged/verified | 7.44 | 6 | yes | 3/3 |
| research verifier | completed/converged/verified | 7.04 | 6 | yes | 3/3 |
| coding solo | failed (verification gate at trivial prompt) | 1.05 | 1 | yes | yes |
| coding relay | failed (verification gate) | 2.88 | 3 | yes | yes |
| coding convergence | winner_selected | 5.64 | 4 | yes | yes |
| coding sidekick | winner_selected | 2.46 | 2 | yes | yes |
| coding verifier | winner_selected | 5.13 | 5 | yes | yes |
| coding reviewer | winner_selected | 2.35 | 2 | yes | yes |
| coding batch | failed (verification gate) | 1.40 | 1 | yes | yes |
| coding rsi | winner_selected | 4.15 | 4 | yes | yes |
| coding system | winner_selected | 5.82 | 5 | yes | yes |
| coding sequential | no_improvement | 0.44 | 0 | **no code artifact** | n/a |

Every non-sequential mode produced output; the "failed" coding statuses are the
repo's verification gate rejecting the trivial answer (no annotations), not a
mode crash. `swarm_sequential` with the one-call adapter has nothing to edit and
honestly reports `no_improvement`. On this prompt solo is the fastest (research
relay ≈1.07×, convergence ≈2.07×, sidekick ≈2.14×, verifier ≈2.02×; coding
orchestrated modes 2–6×) with no correctness gain. One sample only — not a
quality ranking.

## Strata lessons and the seed-pool decision

- The Strata analysis and per-sibling adoption buckets are in
  `docs/qa/STRATA_LESSONS_2026-11-21.md` (VRAM/RAM/SSD expert split, OpenAI
  API on :8080, `/metrics` and `/v1/telemetry`, lifecycle authority, monitor
  views/keys, chat+artifact UI). Discovery now treats Strata as one local
  OpenAI-compatible engine, plus optional telemetry; no install/start authority.
- The study seed audit (`exam-prep/study-prep/docs/qa/SEED_POOL_AUDIT_2026-11-21.md`)
  found the pool broadly structurally sound (206/17,909 hard-gate failures,
  42 duplicate extras, 0 missing coding solutions) and recommends **no broad
  paid regeneration**: deterministic/local repair covers every item-level
  candidate, with optional paid coverage expansion only if wanted.

## Artifacts

- Research panel screenshot: `docs/qa/images/2026-11-21/research-settings-local-engines.png`
- Study native engines screenshot: `docs/qa/images/2026-11-21/study-native-detected-engines.png`
- Raw evidence from the QA runs is in `/tmp/qa2` and `/tmp/qa3` on this machine.

## Addendum — installed-payload verification and two install-only defects

After the source QA, the rebuilt packages were installed (research 9.10.27,
study 1.5.27) and re-checked:

- **Research installed (:8593)**: Settings → **Discover local engines** returns
  `1/5 engines available · 2 models`, rows render, console clean, and the font
  census on the installed page is exactly **9.5 / 10.5 / 12.5 / 15 / 21 px**.
- **Study installed native**: Home shows the **Local engines** KPI
  (`1/4 engines · Ollama`) with Ollama live and other engines honestly
  unavailable; `python3 -m native_gui.model_discovery` from `/opt/study-prep`
  works and the shipped config contains the `strata` record.
- Two install-only defects were found by launching the installed payload and
  fixed:
  1. `scripts/llm_routing.py` was missing from the study package (the payload
     copied only `uninstall.sh`), so opening Settings raised
     `ModuleNotFoundError: llm_routing`; the build now ships the runtime scripts
     tree and a packaging test pins it.
  2. `/settings` and `/monitor` were registered native routes with **no
     on-screen entry point** in the native shell; Settings gained a header
     button, a Monitor button and both menu entries, so the Detected engines
     panel is reachable by a real user (tests pin the affordances).

Limitation: the installed native window is subject to window-manager stacking
on this cluttered two-monitor desktop; Home and the CLI were captured cleanly,
while the installed Settings/Detected-engines view was verified through the
same functions, tests and the source-GUI capture rather than a reliable
installed screenshot.
