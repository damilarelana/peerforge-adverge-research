# Manual QA — research final-output modal (2026-11-25)

Actual browser use with Playwright/Chromium, not a rendered fixture: every click,
key, select and navigation below was performed against the running consoles.
Installed console: `http://127.0.0.1:8593` (package service, PID recorded at
14:30). Source console: `http://127.0.0.1:8601`. Viewports 1600×1000 and
390×844. Captures are page-level (no desktop clutter, no monitor ambiguity):
`docs/qa/final-output-modal/` and `.../pages/`.

## Destinations and safe controls (installed console)

| page | HTTP | page errors | visible heading |
|---|---:|---|---|
| `/research` | 200 | 0 | Research |
| `/runs` | 200 | 0 | Runs |
| `/library` | 200 | 0 | Library |
| `/observatory` | 200 | 0 | Observatory |
| `/settings` | 200 | 0 | Settings |

- Header navigation Settings → Runs changed the URL and the visible page.
- `Ctrl K` opened the command palette; typing `runs`, ArrowDown, Enter navigated
  to `/runs`; Escape closes. The hidden previous-destination heading is not a
  failure (the visible `<h1>` is Runs).
- Rail filter `set` narrowed the rail; the Settings link disappeared as
  expected.
- Workbench **Collapse** stayed clickable and did not remove the host.
- Theme cycle measured `auto → dark → light → auto` with body backgrounds
  `rgb(244,244,247)` / `rgb(14,17,19)`; the modal uses the same `--pf-surface`
  and `--pf-text` tokens in both themes (`rgb(255,255,255)` / `rgb(22,26,29)`).
- Locale switch `fr` translated the header and `Final output` → `Résultat
  final`; all five workbench tabs and the modal footer translated; switching
  back to `en` restored the labels.
- AC-mode select offers all six modes; each was selected and the value persisted.
  The stage select offered `Inherit · <run mode>` plus the six modes; selecting
  Convergence persisted. The utility checkbox is present and toggles.

## Final-output modal checklist

| check | expected | actual |
|---|---|---|
| old completed run on page load | no modal | 0 modals |
| live `running` frame | no modal | 0 modals |
| following `completed` frame | one modal | 1 modal |
| text shape | synthesis, not Findings list | 6 synthesis paragraphs; title is the question |
| citation pills | close and select claim | closed; Findings active; evidence 764 chars |
| Escape | closes and returns focus | closed; focus on `[data-role=final-open]` |
| Tab / Shift+Tab | stays inside dialog | close → last cite → close; focus remains inside |
| backdrop click | closes | closed |
| header **Final output** | reopens | reopened |
| close control | labelled | `aria-label="Close final output"` |
| ARIA | modal dialog + title | `aria-modal="true"`, `aria-labelledby="pf-final-title"` |
| text size | content-sized | 960×664 desktop; body client 576 = scroll 576 |
| long text | scroll inside cap, footer visible | 30 sections: body scroll 4199 / client 820; dialog 900 tall; no page overflow |
| mobile 390×844 | fits, scrolls | dialog 374×793; body scroll 881 / client 695 |
| resize | user-resizable | computed `resize: both`; desktop dialog max-height 900 (90vh) |
| HTML deliverable | sandboxed, auto-height | `sandbox="allow-scripts"`; frame 536 px; canvas ran |
| HTML isolation | no parent document | evaluated `window.parent.document` → `SecurityError` |
| artifact precedence | first name wins | `final_output.html` shown over `output.html` |
| HTML CSP | own policy, inline scripts run | no CSP errors; no page errors |
| missing final answer | honest notice, no modal | strip: "The run has no final synthesised output; open Findings for the evidence." |
| French modal | translated labels | title/meta/footer translated; `6 acceptés` |
| light theme | readable | white surface / dark ink; system sans |

## Defects found during QA, and fixes

1. **Body class collision changed the whole page font to Times New Roman when
   the modal opened.** The modal added `pf-final-open` to `<body>`, which also
   matched the header button's `.pf-final-open { font-family: inherit; }` rule;
   inheriting from `<html>` gave Times. Fixed by using
   `body.pf-final-locked` for the scroll lock and leaving the button class
   alone. Regression assertion added to
   `tests/test_part373_research_workbench.py`. Before: dialog `Times New Roman`;
   after: `system-ui, ...` on body and dialog.
2. **A halted run's "no final answer" notice was prefixed "Evidence could not be
   refreshed",** because it reused the evidence-fetch error channel. Split into
   `finalNotice`; installed halted run now reads only
   `The run has no final synthesised output; open Findings for the evidence.`

## Font and spacing audit

- No raw `font-size: Npx` remains in the non-vendor CSS.
- Computed modal sizes: title 14 px, meta 9 px, body 13 px, citation 10 px,
  footer 9 px, header button 10 px, workbench tab 10 px. These are the
  existing `--pf-fs-title/micro/body/small` tokens, not a new ramp.
- Controls keep the 4/8 padding and 26 px minimum; the citation pill is 22×26,
  the close control 28×26, the header button 26 px high. The modal title and
  paragraph widths are capped (`78ch`) so long lines do not become a second
  layout.
- Theme and locale do not change type sizes.

## AC modes — one real prompt, one fixed context

Prompt: “Does caffeine reduce sleep quality?”; the same 8 recorded shelf
records; utility off; real provider calls through `ac.run_panel`. All six
returned an answer.

| mode | status | calls | wall s | accepted | chars |
|---|---|---:|---:|---:|---:|
| swarm_solo | ok | 2 | 14.6 | 5 | 2838 |
| swarm_relay | ok | 6 | 91.7 | 8 | 3551 |
| swarm_sidekick | ok | 4 | 127.4 | 3 | 1790 |
| swarm_convergence | ok | 8 | 335.7 | 5 | 2612 |
| swarm_verifier | ok | 7 | 196.9 | 6 | 2403 |
| swarm_sequential | ok | 2 | 17.8 | 5 | 2055 |

This is a single prompt, so the accepted counts are observations, not a quality
ranking. Every non-Solo mode was slower; Relay produced more accepted content
on this sample, Sidekick less, and Convergence matched Solo’s count at 23× the
wall time. No mode may be advertised as a quality upgrade from this table.

## Environment boundary found

The installed service runs as `peerforge` with
`ADVERGE_STATE_DIR=/var/lib/peerforge`; it reports **0 providers configured** in
the footer. A live run started from the installed UI reached a terminal phase
with no synthesis, so the modal correctly stayed closed and the strip said why.
The source console (workspace config, 6/6 providers) completed the same modal
checks. This is a deployment configuration boundary, not a modal defect;
provider records must be configured for the installed service before it can
synthesize a final answer.

## Residual risks

- ~~The HTML frame allows `https:` scripts/styles so a self-contained animation
  can load its own library. The sandbox has no same-origin and no top
  navigation; a hostile local artifact still has network egress.~~
  **Closed 2026-12-18.** `gui/backend/main.py::FINAL_OUTPUT_CSP` now uses
  `default-src 'none'`, inline script/style only, `connect-src 'none'` and no
  `https:` sources; a deliverable must embed the assets it needs.
- The modal caps a very tall animation at 72% of the viewport and scrolls inside
  the frame; it does not scale the animation.
- Installed service providers remain unconfigured (above), so installed modal
  verification used the source console’s completed run and the installed
  console’s honest halted state.
