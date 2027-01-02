# Exhaustive computer-use QA — 2026-12-30 — peerforge-adverge-research

Status: **PASS with boundary register** (deep interaction pass).
Method: Playwright Chromium against the installed loopback console
(`http://127.0.0.1:8593`) plus source/static handler inventory.

## Coverage

| Surface | Checks executed | Result |
|---|---|---|
| `/research` | load, search filter, Collapse panel, Ctrl+K command palette open/Escape close, theme cycle, 8 Ask pipeline stage buttons, selector options | PASS |
| `/runs` | load, agent filter selects, pause/toggle controls, route links | PASS |
| `/library` | Citation audit / Dataset curation tabs switch panels (visible form changes), upload/file controls | PASS |
| `/observatory` | load, 36 feed links, observatory/integrity panels | PASS |
| `/settings` | all 7 section tabs switch content; Providers/Routing accordion groups; Agents; Interface; Data clean | PASS |
| Internal links | all same-origin route links resolve (`start`, `/docs` excluded from crawl) | PASS |
| Console/network | 0 console errors, 0 page errors, 0 HTTP >=400 on normal loads and safe interactions | PASS |

## Findings

No new product defects reproduced in this pass. Existing boundaries remain:
destructive run submissions, live model calls, external downloads and native/TUI
internal widgets.

## Evidence

- Playwright control inventory: 5 routes, 7 settings tabs, 2 literature tabs,
  26 safe controls, 0 errors.
- Command palette opens on `Control+K` and closes with `Escape`.
- Theme button cycles `dark -> light`; search/collapse change rendered state.


## Pill and label clipping follow-up (2026-12-30)

Method: Playwright Chromium against all routes/states at 375, 768, 1440, 1920 and 2560px, including role-tab switches and opened `<details>` panels; scanned pills/badges/chips, buttons, labels and controls for `scrollWidth > clientWidth` / `scrollHeight > clientHeight` clipping and missing tooltips.

- **DEF-RESEARCH-001** — `.pf-inspector-name` collapsed to 16px (ellipsis) when a long value was present at 1440px; inspector grid now shares tracks and values wrap.
- Result after fix: verified separately across 375–2560px; remaining ellipsis is intentional truncation with `title` (e.g. supervisor file tree).

## Heading de-duplication (2026-12-30, live follow-up)

- **DEF-RESEARCH-002** — the hub heading repeated the selected top-level destination label (`Research`, `Runs`, `Library`, `Observatory`, `Settings`) immediately below the active nav row. Visible hub headings now carry the destination descriptor (`Run a question against trusted sources.`, `Live work and verification.`, `Reports and sources.`, `Health and assurance.`, `Configuration and providers.`), with the original destination title kept as a visually-hidden h1 text for the Part 348 fixture contract. i18n EN/FR ledes shortened to match. Installed asset verified; Playwright confirmed headings across all five destinations; Part 348 harness and navigation tests 21 passed.
