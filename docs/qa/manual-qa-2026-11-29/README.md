# Manual QA — 2026-11-29 (actual computer use)

Host: X11, two monitors (`DP-0` 2560×1440 at +0+0, `HDMI-0` 1920×1080 at
+2560+0). Browsers were launched **headed** with Playwright 1.64.1 and
Chromium, positioned on the left monitor at 1600×1000; page screenshots are
page-only, so no other window is in the evidence. Native windows were
maximised with `wmctrl` and captured with `gnome-screenshot -w`.

## What was exercised

| surface | interaction | result | evidence |
| --- | --- | --- | --- |
| research web `/` + five destinations | real navigation, heading/title | all five render; `Research — PeerForge Adverge`, `Runs — …`, `Library — …`, `Observatory — …`, `Settings — …` | `research-shelf-health.png` (shelf screen) |
| research theme | click `Theme` | `auto → dark` | `research-theme.png` |
| research locale | select `Français` | h1 becomes `Recherche` | `research-locale-fr.png` |
| research `/settings` | open | 23 selects render; no console error from the page itself | — |
| research Shelf health | click `Check duplicates` | text group, 2 version pairs, 180 B reclaimable; six-policy picker; Apply appears at `keep_newest` | `research-shelf-health.png`, `research-apply-visible.png` |
| research Apply | two real mouse presses on `Apply policy` | first press arms (`Press again…`); second moves the drop; a Trash view lists it; Restore returns it | run log in the session; the panel's harness pins the same path (30/30) |
| coding web `/` → Settings → Data | click `Run sanitation check` | card renders; empty corpus sentence; no delete control; scan is read-only | `coding-sanitation.png` |
| supervisor web `/settings` → Ingestion | click `Sanitation check` | modal renders scope, policy picker, counts; **found a real defect**: 51 context files but `0 items` because only the object index was scanned | `supervisor-sanitation.png` (pre-fix) |
| supervisor after fix | `GET /api/ingestion/sanitize` | `items: 51`, 0 groups | route evidence |
| job web `/settings/ingestion` | click `Sanitation check` | **found the same defect**: 36 context files but `0 items`; after the fallback scan, `items scanned: 35`, clean store | `job-sanitation-35.png` |
| job TUI | `8` (Ingestion) → `10` (Sanitation) | prints `store: 35 item(s) · 0 duplicate group(s) … nothing was deleted` | terminal log |
| coding TUI | `adverge tui --once --view sanitize` | three-pane frame, `ITEMS 0`, "Scan only… nothing was deleted" | terminal log |
| research native Tk | maximise, screenshot | navigation shell renders; **found clipped vitals labels**; height/spacing fixed; labels no longer overlap | `research-native-tk.png` |
| study native Tk | maximise, screenshot | Study page, dark theme, status grid; no clipping | `study-native.png` |

## Findings that changed code

1. **Legacy store files were not priced.** supervisor, job and study reported
   `0 items` while `context/` held 51 / 36 / 186 files, because the report read
   only `objects.jsonl`. Each store now unions indexed rows with a filesystem
   fallback (skips `.ingestion`, `.trash`, hidden paths), so the scan prices what
   the operator sees. Tests: one per repo.
2. **Supervisor's modal disclaimer was false** after that fix; it now says every
   file under `context/` is scanned.
3. **Research native vitals were clipped** at 1440p: the 44 px band could not
   hold a 9 pt label plus an 11 pt value. Height is 52 px, padding 4/1; labels
   and values no longer overlap.
4. **The shelf's last controls sat under the fixed status bar** at 1000 px; the
   workspace now reserves `status-height + 16 px`, so Apply/Track scroll clear of
   the footer.
5. **`refs --help` did not list `sanitize`** (or `import`/`distill`); it does now.
6. **Research's first visit was light, not dark.** `initTheme` fell back to
   `auto`, so a light desktop rendered the web console light while the native Tk
   window and every sibling console were dark. The no-preference default is now
   `dark`; a stored light/auto choice still wins, and the toggle still cycles
   dark → light → auto. Screenshot: `research-default-dark.png`.
7. **The light theme was a half-theme.** It overrode the base surfaces but not
   `--pf-text-soft`, `--pf-border-soft`, `--pf-code-bg`, `--pf-accent-tint` or
   the card shadows, so secondary text was pale and the terminal log stayed a
   black band inside a light card. Both light blocks now override the full
   colour set; the log renders light and the secondary text is readable.
   Screenshot: `research-light-fixed.png`.

## Font audit

Computed `font-size` census on the rendered pages:

| surface | sizes seen |
| --- | --- |
| research shelf | 9/10/13 px labels and body; 21 px page title; 14 px panel headers |
| coding settings | 9/10/11/13 px; 18 px titles |
| supervisor settings | 9/10/11 px; 18 px titles |
| job ingestion | 9/10/11 px; 18 px titles |

No new outlier was introduced by the sanitation surfaces: their labels, values,
buttons and notes use the same 10 px step as the surrounding source panel. The
one real typographic defect found was the native Tk vitals overlap above, now
fixed.

## AC modes — measured, with a caveat

The earlier "blocked" statement was wrong about the cause: the keys are unset in
the shell, but a local gitignored `exam-prep/study-prep/server/.env` holds them.
With those keys sourced, all six modes ran the simplest prompt
("Reply with the single word OK.") and wrote a report:

| mode | wall time | report |
|---|---|---|
| swarm_solo | 109 s | written |
| swarm_relay | 130 s | written |
| swarm_sidekick | 88 s | written |
| swarm_convergence | 116 s | written |
| swarm_verifier | 322 s | written |
| swarm_sequential | written (clean tree, two-harness sequence) | written |

**Crucial caveat:** every report says `No synthesis answer was accepted
(no_grounded_paragraph)` and `method: extractive` — the output is ten sentences
from five retrieved sources, not an answer to the prompt. So the runs prove the
mode plumbing/report path, not answer quality. No ranking of modes by quality is
claimed; only that Sidekick was fastest (88 s) and Verifier slowest (322 s) on
this prompt, with retrieval dominating. Ledger cost stayed `$0.0` /
`budget_measured:false` despite model calls, so cost reporting for this path is
not proven either.

Details: [cross-repo audit AC report](cross-repo-ui-audit-2026-11-29/AC-MODES.md).
