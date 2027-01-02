# Research console QA — Magnitude-derived theme, typography, buttons and page-aware progress dock (2026-12-15)

## Inputs audited

MagnitudeDev source checkout, `magnitudedev/magnitude` commit `1d03f4e`, shallow
clone read at `/tmp/magnitude-audit`:

- `packages/client-common/src/utils/palette.ts` — slate scale
  (`slate-925 #0b1421`, `slate-900 #0f1826`, `slate-850 #172131`,
  `slate-800 #1e293b`, `slate-750 #293548`, `slate-700 #334155`,
  `slate-400 #94a3b8`, `slate-200 #e2e8f0`) plus blue/green/rose/violet/orange/red.
- `web/src/styles/tailwind.css` — `--font-sans: Inter Variable`, `--font-heading:
  Martian Mono Variable`; body is 14 px / 1.55, dark body uses
  `--magnitude-slate-925` (#0b1421) with slate-200 (#e2e8f0) text, controls use
  13.3333 px; headings use Martian Mono and `.chat-prose` switches headings back
  to Inter.
- `web/src/components/ui/button.tsx` — 13 px, medium weight, 6px radius (`rounded-md`),
  h-8 primary blue (`dark:bg-blue-500 dark:text-slate-925 dark:hover:bg-blue-400`),
  outline/secondary/ghost variants, `active:translate-y-px`,
  `disabled:opacity-50`, focus ring blue.
- `web/src/components/application-update.tsx` — sidebar update pill: rounded-lg
  bordered row, spinner (`CircleNotchIcon` with `motion-safe:animate-spin`), value
  at the right, and a 2 px bottom-edge progress track (`absolute inset-x-0
  bottom-0 h-0.5`, blue fill on slate track).
- `web/src/components/chat/activity.tsx` — title + subdetail + elapsed timer and
  a live spinner ring on the current activity.

Sibling PeerForge patterns reviewed and kept in mind: coding's `pf-stage-strip.js`
(three-step visible state model with a current/done/next grammar), coding/job
status strips, and the existing research pipeline spine (`pipeline.js`) — the
dock reads the same status payload rather than duplicating it.

## What landed in research

- `gui/frontend/fonts.css` + `gui/frontend/fonts/` — self-hosted Inter Variable
  and Martian Mono Variable woff2 subsets (SIL OFL 1.1, `fonts/OFL.txt`). No
  remote font request; served same-origin with MIME `font/woff2`.
- `gui/frontend/theme.css` — Magnitude slate dark palette and blue accent
  (`#0b1421` bg, `#0f1826` surface, `#172131` raised, `#1e293b` raised-hover,
  `#293548` rules, `#38bdf8` accent, `#0ea5e9` primary fill); light theme
  tokens unchanged; `.pf-btn` variant grammar (primary/secondary/outline/ghost/
  danger), 1 px press, disabled opacity, focus ring, busy spinner on
  `[aria-busy="true"]`.
- `gui/frontend/style.css` — composer card (12px radius on raised slate), body
  textarea at 14px/Inter, controls/buttons at 13px, fixed/relative action
  grouping; research panel left accent now blue; pipeline running stage blue.
- `gui/frontend/density.css` — local type roles 10/12/13/14/16/21 px on the
  unchanged shared `pf-tokens.css` ramp; sticky viewport-height rail; rail
  active row uses raised slate with a 2 px blue inset edge; `.pf-progress-dock`.
- `gui/frontend/index.html` — `fonts.css`, `.pf-ask-controls` / `.pf-ask-actions`
  with `pf-btn` variants on Plan agents/Ask/Stop/Inject, and `progress-dock.js`
  before boot.
- `gui/frontend/progress-dock.js` — page-aware lower-left rail pill:
  - **Research · Ask and run** and **Runs · Pipeline status**: eight segmented
    stages from `pf:research-state` / `/api/v3/research/status`; `pf:run-activity`
    paints Starting/Queued before the first status frame; `role="progressbar"`
    with `aria-valuemin/max/now/valuetext`.
  - **Research · Curated sources**: upload and link-batch progress reported by
    `sources-workspace.js`, settling back to idle after 8 s.
  - Other destinations/panels: destination · panel label and "No active task";
    no invented percentage.
  - Re-mounted after any rail rebuild (including `pf:locale`) via `rail-tiers.js`;
    shell dispatches `pf:view-change` on open/select.
- `gui/frontend/shell.js` — emits `pf:view-change`, mounts dock after rail render,
  and checks for rail navigation rather than raw child count so the pre-mounted
  dock cannot suppress the first rail render.
- `gui/frontend/ask-composer.js` — emits `pf:run-activity` on every activity
  change; Starting is now painted (not suppressed while task id is empty).
- `gui/frontend/sources-workspace.js` — reports sequential upload batch and
  link-fetch progress to the dock.
- `gui/frontend/rail-tiers.js` — re-mounts the dock after every rail render.
- `gui/frontend/sw.js` — cache version `peerforge-v2`, precaches `fonts.css`,
  `theme.css`, `density.css`, `progress-dock.js`. `gui/backend/main.py` maps
  `.woff2` -> `font/woff2`.
- `native-gui/native_shell.py` — `THEME` values aligned with the new dark tokens.

## Measured browser QA

Server from the checkout: `python3 -c "from gui.backend.main import serve; serve(port=8645)"`,
Chromium via the browser tool. Pipeline/activity states in the live-dock checks
were driven through the documented `pf:research-state` / `pf:run-activity`
CustomEvents; the initial 8/8 pipeline came from the real
`GET /api/v3/research/status` record. No model run was started.

| check | measured result |
|---|---|
| dark tokens / computed style | `data-theme=dark`, body bg `rgb(11, 20, 33)`, body font `"Inter Variable", Inter, system-ui, sans-serif`, 14 px; brand/title font `"Martian Mono Variable", "Martian Mono", ...`, panel title 16 px |
| fonts | `document.fonts.check('14px "Inter Variable"') === true`, `document.fonts.check('16px "Martian Mono Variable"') === true`, loaded font faces = 3; 64 resources, external origins = **[]** (no remote font/CDN) |
| primary/secondary buttons | Ask enabled: bg `rgb(14, 165, 233)`, ink `rgb(11, 20, 33)`, radius 6 px, height 32 px, font-size 13 px; Plan agents ghost, Stop outline warn, Inject secondary; controls/actions grouped with a divider |
| busy button | enabled submit with `aria-busy="true"`: `::before` 11x11 px, `animation-name: pf-spin`, cursor progress; removed attribute restores idle |
| progress dock default | `Research pipeline / 8/8 / 8 of 8 stages complete`, 8 segments complete, `role=progressbar` `aria-valuenow=8 aria-valuemax=8`; lower-left rect at y 654–711 in a 610 px sticky rail at 1365×768 |
| live pipeline event | `state=live`, text `Research pipeline / 1/8 / Literature review · running`, segments `[complete, running, inactive ×6]`, `aria-valuenow=1 aria-valuemax=8 aria-valuetext="1 of 8 stages complete"`, spinner present |
| activity starting | over an idle pipeline shows `state=live`, `Research pipeline / Starting run`; once a live pipeline event arrives it shows the stage again |
| rail click | Ask and run → Curated sources changes URL to `/research/sources`, dock `Research · Curated sources / No active task`, panel `sources`; clicking Ask and run returns to `/research`, panel `research`, dock `Research pipeline 8/8` |
| sources progress | injected `report('panel:sources', {Uploading 1 of 2, 50%, live})` → `state=live`, text `Curated sources / 1/2 / Uploading 1 of 2`, `aria-valuenow=50`, fill 50%; `clear` restores baseline |
| page-aware labels at 1365 | Runs · Agents, Library · Documents, Observatory · Observability, Settings · Configuration — each "No active task" |
| theme cycle | dark `rgb(11,20,33)` → light `rgb(244,244,247)` text `rgb(23,23,31)` → auto → dark; persisted choice works |
| French locale | `lang=fr`, nav `Recherche|Exécutions|Bibliothèque|Observatoire|Paramètres|Guide`, dock `Pipeline de recherche / 8/8 / 8 sur 8 étapes terminées`; dock survives the rail re-render and returns to English |
| responsive matrix | 30/30 destination×width cells (1440/1280/1100/900/768/375 × Research/Runs/Library/Observatory/Settings): `documentElement.scrollWidth == innerWidth`; dock visible in every cell. At 375 rail becomes static, dock 325×57 below links |
| console errors | none on reload (`pageerror` + `console.error` arrays empty) |

Screenshots:

![Research dark main](images/2026-12-15/research-dark-main-1365.png)

![Research pipeline live](images/2026-12-15/research-pipeline-live.png)

![Research dark French](images/2026-12-15/research-dark-fr.png)

![Research light theme](images/2026-12-15/research-light.png)

![Runs dark destination](images/2026-12-15/runs-dark.png)

![Research 375px](images/2026-12-15/research-dark-375.png)

## Automated gates run after the final code edits

- `python3 -m pytest -q tests/test_progress_dock.py
  tests/test_part341_console_density.py tests/test_part357_design.py
  tests/test_part358_vitals.py tests/test_part384_spec.py
  tests/test_part398_console_closure.py tests/test_part373_research_workbench.py
  tests/test_part374_sequence_strip.py tests/test_part385_spec.py
  tests/test_part345_locale.py tests/spec/test_spec_integrity.py
  tests/test_qa_rc_fixes.py` — 335 passed, 1 skipped after the final edits.
- `python3 -m pytest -q` — **3,737 passed, 5 skipped** (5:12).
- `python3 scripts/spec/resync_complete.py` — 78 carried files identical/synced;
  archive byte-identical; `tests/spec/test_complete_copies.py` 3 passed.
