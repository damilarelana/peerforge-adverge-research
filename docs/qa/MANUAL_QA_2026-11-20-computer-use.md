# Manual computer-use QA — all five consoles (2026-11-20)

Executed against the **installed** builds with a real browser (Playwright
1.64.1 / Chromium headless, real clicks and keystrokes, viewport 1440×900),
two independent QA passes plus fix-verification passes. This is a test record,
not a plan: every result below was observed, and every defect named was fixed
and re-tested in a browser unless it is listed as still open.

## Installed builds under test

| App | Port | Build |
|---|---|---|
| research | 8593 | v9.10.18, commit `41a3636` |
| coding | 8765 | v9.10.20, commit `8aa60fa` |
| supervisor-prep | 9184 | v0.1.13, commit `02ffedb` |
| job-search | 9182 | v0.2.14 |
| study-prep | 5000 / 5173 | v1.5.20 |

## Coverage

| App | Destinations / routes | Controls exercised | Verdict before fixes |
|---|---|---|---|
| research | 5 destinations, **57/57 rail entries** (18 mounted, 39 honest "declared, not built"), 90 declared routes | nav, rail filter, command palette, theme, locale, composer/plan, all selects, sequence strip (typed, reorder, remove, duplicate refusal, gate), workbench tabs, tables, confirm dialogs | **4 P1** |
| coding | 8 surfaces, **39/39 routes**, 10 modes | nav/sub-nav, inspector, help modal, theme/density/contrast/motion, runs filters/search/paging/selection, settings tabs, composer validation, sequential empty state, confirm-cancel | 0 P0/P1 (P2 a11y) |
| supervisor-prep | 20 routes | nav (config-driven, identical header), 3 disclosures, draw, tabs, refresh, filters, selects, start-run confirm-cancel | 1 P2, 2 P2 |
| job-search | 24 URLs, two shells | nav, tabs ×3 sets, 13/7/6/5-option selects, filters, refresh, dialogs cancelled | 1 P2 |
| study-prep | 20 SPA routes | full stack started per the service contract; all pages, data panels, settings, exams | **1 P1** (CSP broke all API calls) |

Screenshots: 174 in the QA bundles; a curated subset is committed under
`docs/qa/images/2026-11-20-*`. Full reports: `docs/qa/2026-11-20/`.

## Defects found and fixed

| ID | App | Defect | Fix | Verified |
|---|---|---|---|---|
| R-01 | research | English locale rendered French vitals labels | English dictionary corrected; en/fr parity + identical-value guard test | browser: `phase/round/records/spend/...` |
| R-02 | research | command palette opened once then never again | `open()` builds only when absent; built palette is reusable | harness: open/close ×3, one overlay |
| R-03 | research | saved theme not applied after reload | theme applied at boot script evaluation and at boot start | browser: reload keeps `data-theme=light` |
| R-04 | research | unknown URL returned raw JSON | extensionless non-API miss serves the app shell with HTTP 404; `/api/*` stays JSON | socket + browser: 404 + header/main |
| R-05 | research | submit enabled with an empty task | gate requires non-blank task text + ≥2 sequence, visual and ARIA | browser: disabled→enabled→disabled |
| R-06 | research | workbench toggle label never flipped | Collapse/Expand text, aria-label, aria-expanded, title | browser + 9-check harness |
| R-07 | research | rail "declared" disclosure collapsed after choosing an item | in-page drill-down keeps the disclosure open | browser marker survives |
| R-08 | research | sequential strip claimed "no schedulable harness" when `agents.yaml` was absent although the matrix listed 2 | shows "N schedulable in the matrix · 0 declared", every entry disabled with the missing-command reason, add/refresh visible | browser + 8-check harness |
| R-09 | research | Rotate cycle / Refuse wrote with no confirmation | native confirm; cancel writes nothing and reverts the checkbox | browser: 0 writes on dismiss |
| R-10/11 | research | unnamed tables and inputs | aria-labels on 4 tables and 8 controls | static gate + browser |
| R-12 | research | light-theme "Ask and run" 4.48:1 | accent to `#0a63bd` → 5.05:1 | contrast test |
| R-13 | research | fr "1 configurés" | plural forms: 1 configuré / 2 configurés | harness |
| R-14 | research | mode title promised a URL update it never did | promise corrected (smaller honest fix) | static test |
| C-01…06 | coding | tab ARIA, unlabelled search/select/file inputs, light contrast (4.48 / 2.37 / 3.17), "Open run" label mismatch, unexplained disabled sequential submit, clipped provider meta | tablist/tab/aria-selected; labels; tokens raised to 5.03/5.49/5.72; "Open run"; aria-describedby; `title` | DOM tests + 68/68 contract, 30/30 smoke, 0 dead controls |
| A-01 | coding | `swarm_sequential` produced no output on the shipped config: pool accepted only `exec`, but agents declare interactive `command` strings | second spawn path: `exec` preferred, else `/bin/sh -lc command` with prompt on stdin in the worktree, persistent workspace, deadline, `spawn_mode` recorded; shipped config now yields a 6-member pool; interactive CLIs that ignore stdin are bounded by the step timeout (stated) | chain test with a command harness + shipped-config pool regression |
| S-1 | supervisor | "Use free-pool failover" checkbox inert | reads/writes `free_llm_pool.enabled` through the real API with revert+alert on failure | browser: checked, request body, persisted, blocked-write path reverts |
| S-2 | supervisor | wiki pages light on a dark console header | wiki CSS moved to the console token set; one dark shell | browser: 5 pages dark, 0 errors |
| S-3 | supervisor | wiki index said 0 pages while tiers said 140; runtime wiki dir empty | copy-once seed of the bundled wiki at start; read-only fallback; one tracker source | browser: "134 pages across 3 categories", 134 links |
| J-1 | job-search | `/profiles` and `/settings/profiles` had no h1 | page h1 + scroll fix so the last card is reachable | browser: exactly 1 h1 on both; suite pins all pages |
| D-1 | study | CSP blocked the client's hard-coded `http://localhost:5000` fetches → "Backend offline", empty panels, 232 CSP errors | same-origin `/api` client base + reused Vite proxy (CSP stays `'self'`); origin-drift guard test | browser: backend online, data populated, **0 CSP errors**, 54 same-origin calls |
| D-2 | study | `/results` had no h1 | "Exam Results" h1; wiki heading kept | browser + heading tests |

## AC-mode output and timing (simplest prompt)

Live checks first: the DeepSeek endpoint answered a single minimal call
(HTTP 200, ~1 s), but the installed research service is keyless and the coding
service requires a root-owned key, so 16 live LLM runs were not a valid or fair
basis. All modes were exercised on a deterministic fake-harness path at the engine
level instead (real subprocess spawns, no monkey-patching).

| Suite | Result |
|---|---|
| research AC modes | 6/6 produce output: solo/relay/convergence/sidekick/verifier complete with drafts + verification; sequential produces step records (honest `no_improvement` when the stub changes nothing). 0.08–0.26 s = local spawn overhead only. |
| coding AC modes | 10/10 have a runnable path after A-01; before it, sequential was the only no-output mode. 2–8 s = orchestration overhead. |
| Meaning of the comparison | These numbers measure orchestration overhead and output existence, **not model quality or cost**; a "which mode is better/slower" claim requires live provider runs with comparable prompts. Not claimed here. |

## Typography and layout

Measured computed `font-size` on every visible leaf, both themes, all pages:
research uses exactly `9.5/10.5/12.5/15/21 px`, coding `9/10/11/13/18 px`
(compact override 10/9) — **0 off-ramp leaves** on the audited pages, no button
text larger than its control, no genuine label collisions, no horizontal
overflow at 1440/1280/1024, one `h1` per view. Light-theme contrast tokens were
raised where the audit found sub-AA text (see C-03, R-12).

## Corroborating UX audit (PDF)

The archived external `Auto-Research_UX_Audit_PeerForge_v9.10.pdf` was triaged
against the current build: **39 gaps — 10 closed, 5 partial, 17 open, 7
not-applicable**; all four BLOCKERs (claim pills, pre-run questions, mid-run
injection, live/background/auto-kill modes) and the MCP surface were already
closed by PART 373 before this QA. The triage, evidence and the next-wave
shortlist (SSE/STDIO MCP, DOI resolver, saved searches, per-phase routing, …)
are in [`UX_AUDIT_TRIAGE_2026-11-20.md`](../UX_AUDIT_TRIAGE_2026-11-20.md).

## Still open (honest list)

1. **P3 visual nits** from the QA passes: supervisor brand/Home duplication and
   two page-title scales; job `/results-raw` viewer h1 and two nav shells; study
   three off-ramp font sizes; a few unnamed clip cases.
2. **research 39 declared-not-built rail entries** remain a ratified decision
   (PART 375), not mounts.
3. **AC-mode model-quality comparison** requires live provider keys and a
   controlled prompt set; only output-existence/overhead was proven here.
4. Live-service QA depended on installed payloads; the packages are uninstalled
   and rebuilt at the end of this pass, so re-verify after any future install.
