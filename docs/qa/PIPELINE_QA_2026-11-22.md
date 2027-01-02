# Pipeline and terminal — browser computer-use QA (2026-11-22)

**Surface:** PeerForge Adverge Research, build `b7560f1+…`, served from the checkout on
`http://127.0.0.1:8593`.
**Method:** a real Chromium tab driven through Playwright/CDP (this session's browser relay), not a
DOM mock. Every click, selection and keystroke below was performed on the page; the values are read
back from the live DOM, `getComputedStyle`, `localStorage`, the server route and the task directory.
No product file was edited by the QA script.

## What was exercised

| check | observed |
|---|---|
| Research destination opens | `/research` returns the shell; title `Research — PeerForge Adverge` |
| Pipeline stage count | 8 (`prompt`, `literature_review`, `refutation`, `evidence_assessment`, `prompt_optimization`, `synthesis`, `verification`, `report`) |
| Pipeline status | completed session: 7 complete, 1 `not recorded` (the pre-PART-385 session has no `prompt_optimization.json`), `7/8 complete` |
| Terminal event logs | 56 rows for the selected run: retrieval calls, plan/round summaries, report and verification |
| stage filter | clicking a stage narrows the terminal to that stage; `Show all` restores it |
| Stage filter | click `Literature review` → `aria-pressed="true"`, detail panel visible, 40 rows, `Show all` present |
| `Show all` | restores 56 rows and removes the clear control |
| AC mode select | 6 options: `swarm_convergence`, `swarm_relay`, `swarm_sequential`, `swarm_sidekick`, `swarm_solo`, `swarm_verifier`; selecting `swarm_solo` persists in the control |
| Effort select | `standard` → `deep` selection persists; the control is in the main composer row |
| Breadth select | `8` → `4` selection persists; label visible |
| Model line | link `Settings · Providers & routing`, `href="/settings#providers"` |
| Ask button | disabled with an empty question; enabled after typing `Does vitamin D reduce mortality?` |
| Theme button | dark → light → auto → dark; `data-theme`, `localStorage.pf-theme` and the body background changed together (`rgb(14, 17, 19)` / `rgb(244, 244, 247)` / `rgb(14, 17, 19)`) |
| Locale | `fr` sets `documentElement.lang="fr"` and the mode label `Mode AC`; `en` restores `lang="en"` |
| Command palette | `Ctrl+K` opens it; `Escape` closes it |
| Navigation | Research / Runs / Library / Observatory / Settings each routed to its path; the active destination stayed marked |
| Settings tabs | all five tabs click; exactly one `[role="tabpanel"]` visible after each click |
| Horizontal overflow | `documentElement.scrollWidth - innerWidth` = 0 at 900, 1024, 1180, 1280, 1440 and 1920 px |
| font census | visible text sizes are exactly `[9.5, 10.5, 12.5, 15, 21]` px; no off-ramp size |
| Console errors | no console errors during the research sweep, navigation sweep or settings-tab sweep |
| Live citation pass | an academic `swarm_solo` run (`Does semaglutide reduce major adverse cardiovascular events?`) wrote `citation_graph.json`; 2 papers read, 1 fully checked (50 citing papers, 21 contexts), 1 rate-limited as `unavailable`; the run completed. The 97 s run was dominated by academic acquisition (the citation read itself took ~12 s). |

The relay's first tab opened at 1365x768; the captured acceptance viewports were 900, 1024, 1180,
1280, 1440 and 1920 px.

`scripts/qa/console_sweep.py --port 8593` (the repository's own sweep, browser and HTTP
layers) reports **pass 30 · fail 0 · skipped 0**, including every destination's vitals band,
inspector groups, rail reachability, the trace route, the evidence ladder, the 405/404/403
contracts, a clean console and no real request failures.

`scripts/build_deb.sh` then built `build/peerforge-adverge_9.10.28_amd64.deb` (95 MB) after its
secret gate reported `clean — 1485 worktree file(s) scanned`; the package payload contains the
three new modules, `pipeline.js` and this QA record.

## Screenshots

- `docs/qa/images/2026-11-22-pipeline-research.png` — 1440×900, spine, terminal, metrics
- `docs/qa/images/2026-11-22-pipeline-stage-filter.png` — Literature review selected, log narrowed
- `docs/qa/images/2026-11-22-pipeline-light.png` — light theme on the same surface
- `docs/qa/images/2026-11-22-pipeline-900.png` — 900 px, wrapped spine and narrow terminal grid
- `docs/qa/images/2026-11-22-pipeline-1920.png` — 1920 px, full-width spine

## AC modes — output existence and timing

The request was the simplest prompt, `Reply with exactly: OK`, with `--source-types library`,
`--depth standard`, against this checkout. Each run was a real `peerforge research run` process; the
artifacts were read from its task directory.

| mode | phase | wall time (session `updated_at - started_at`) | report | claims |
|---|---|---:|---|---:|
| `swarm_convergence` | completed | 1.36 s | `report.md` | 10 |
| `swarm_relay` | completed | 1.37 s | `report.md` | 10 |
| `swarm_sidekick` | completed | 1.43 s | `report.md` | 10 |
| `swarm_solo` | completed | 2.10 s | `report.md` | 10 |
| `swarm_verifier` | completed | 1.36 s | `report.md` | 10 |
| `swarm_sequential` | refused | — | none | — |

`swarm_sequential` exited 2 with `E_SEQ_POOL_TOO_SMALL` because this checkout's
`agent_matrix.cells` is empty; it cannot chain a pool that has no active member. That is a
configuration fact about this checkout, not a regression in the five modes that ran. The five
completed runs are extractive on the library shelf (no agent model was configured), so their
reports are identical in substance and their 1.36–1.43 s timings measure retrieval and report
generation, not agent quality. This matches the earlier QA record's warning that local spawn
overhead is not a model-cost measurement.

## What the QA could not establish

- The native Tk/Tauri window and the two-monitor desktop placement were not exercised in this
  pass; the separate native QA record covers that window.
- The library-shelf runs have no DOI, so they exercise the `skipped/no_citable_source` branch. The
  live academic run above exercised the measured and rate-limited branches; the
  configured/disabled/write-failure branches are covered by `tests/test_part385_pipeline.py` and
  the earlier `tests/research/test_s2_client.py`.
- The screenshots were captured on the dark theme after the persisted choice was restored; the
  light capture is a separate acceptance image.
