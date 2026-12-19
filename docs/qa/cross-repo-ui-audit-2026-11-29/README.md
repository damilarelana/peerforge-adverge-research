# Cross-repo UI/UX theme audit — 2026-11-29 (actual computer use)

Host: X11, two monitors (`DP-0` 2560×1440 at +0+0, `HDMI-0` 1920×1080 at
+2560+0). Web pages were opened in **headed** Chromium (Playwright 1.64.1) at a
1440×900 viewport; page screenshots are page-only, so windows on the other
monitor cannot appear in them. Native windows were raised with `wmctrl -i -R`,
maximised, and captured with `gnome-screenshot -w` so the evidence is the window,
not the cluttered desktop. The Tk pages were navigated by invoking the running
app's own Tk widgets (`send study-prep {…!button invoke}`), which exercises the
same commands the mouse would.

## What was exercised

| surface | pages / controls | result |
|---|---|---|
| research web | `/`, `/research`, `/runs`, `/library`, `/observatory`, `/settings`; theme cycle; locale select; shelf policy select; Apply/Track; duplicate report | all render; theme persisted; locale h1 becomes `Recherche`; policy select changes; apply/restore tested earlier |
| coding web | all eight rail surfaces, theme select (Dark/Light/Auto), Settings → Data scan | every route resolves; theme select switches and survives reload; scan runs read-only |
| supervisor web | Home, Settings sections via `#ingestion/#observability/#providers/#connections`, More menu, sanitation modal | sections render; More menu opens; modal opens and reports 51 items |
| job web | Home, Review, Providers, Research, Control, Options menu, Files → sanitation | pages render; Options reveals the advanced form; sanitation reports 35 items and a clean store |
| study web | Study, Practice, Library, Maintain, Settings; 8 selects | all four destinations navigate; Practice renders the two-card "Test yourself" hub |
| study native | Study, Practice (via the rail buttons), Settings retained | renders dark, same palette, no clipping; Practice reaches the mock/coding hub |
| coding / job TUI | sanitation pane / Ingestion→Sanitation | both frames render and state the read-only boundary |
| research native Tk | maximise, screenshot, vitals | no clipping after the previous QA fix |

Screenshots: `research-dark.png`, `research-light.png`, `coding-dark.png`,
`coding-light.png`, `supervisor-home.png`, `supervisor-settings.png`,
`job-home.png`, `job-ingestion.png`, `study-web-home.png`,
`study-web-practice.png`, `study-native-home.png`, `study-native-practice.png`,
`job-options-menu.png`, `supervisor-more-menu.png`.

## Measured surfaces

Computed style census at 1440×900 (visible controls and text):

| surface | body bg / text | font sizes seen | smallest control height |
|---|---|---|---|
| research dark | `#0e1113` / `#eef1f3` | 9, 10, 13, 14, 21 px | 24 px |
| coding dark | `#0f0f1a` / `#f8f8f2` | 9, 10, 11, 13, 18 px | 24 px |
| coding light | `#f6f6fa` / light text tokens | same ramp | 24 px |
| supervisor | `#07070a` / `#f5f5f8` | 9, 10, 11, 18 px | 24 px |
| job | `#070709` / `#f4f4f5` | 9, 10, 11, 13, 21 px | 21 px |
| study web | `#07070a` / `#f5f5f8` | 9, 10, 11, 12, 16 px | 24 px |
| study native | `#07070a` / `#f5f5f8` (Tk) | 9, 10, 11 pt | ~24 px |

Button padding is 3–4 px vertical and 6–8 px horizontal across all five; no
button has text touching an edge, and no control font exceeds its surrounding
type step. Contrast sampling found no visible body/label text below the WCAG AA
4.5:1 threshold on the rendered pages; muted 9 px footer text in research is
5.41:1, coding rail copy 4.85:1.

## Findings

1. **Research defaulted to the light theme on a light desktop.** `initTheme`
   fell back to `auto`, so the web console rendered light while the Tk window and
   every sibling console were dark. The first-visit default is now `dark`; a
   stored `light`/`auto` choice still wins and the toggle still cycles
   dark → light → auto. Regression test plus screenshots.
2. **Research's light theme was a half-theme.** It did not override
   `--pf-text-soft`, `--pf-border-soft`, `--pf-code-bg`, `--pf-accent-tint` or
   the card shadows, so secondary text was pale and the terminal log stayed a
   black band inside a light card. Both light blocks now override the full
   colour set; the log renders light, and the contrast audit passes.
3. **Coding's light theme is complete.** The theme select writes `light`, the
   reload keeps it, table headers and status chips keep light surfaces; the
   apparent dark band in one screenshot was the browser's focus ring, confirmed
   by an element screenshot (`coding-light-table.png`).
4. **Study native vs study web.** Both use the same palette (`#07070a`,
   `#f5f5f8`, cyan/green status tones) and the same page structure. The native
   Practice and Library hubs previously stacked narrow 560 px cards; they now
   render the same two side-by-side cards as the web build, with paragraphs that
   reflow to the card width (`ui.paragraph`). The remaining difference is the
   desktop type ramp and the web's extra breadcrumb/eyebrow chrome. This was a
   density parity fix, not a regression repair: `git log` shows the native shell
   last changed before the sanitation work.
5. **Supervisor/job/study web are dark-only.** No theme toggle exists, so there
   is no second palette to break; their dark surfaces are coherent and their
   dropdowns (supervisor retention policy, job Options/advanced form, study
   provider selects) reveal their lists and persist the choice where the control
   owns a preference.

## What remains uncovered

- This is a sampled audit of every primary destination and the new sanitation
  controls, not a click-through of every one of the 100+ buttons. Buttons whose
  action mutates real user stores were exercised against the QA temp/real
  read-only data and are named above.
- The study native shell has no automated screenshot parity test; the gap in
  finding 4 is documented, not encoded as a test.
- The AC-mode output matrix is recorded separately in the QA report; a
  model-backed run needs the local provider key and is not part of the theme
  audit.

## System install and packaged-native test

`pkexec` was available on this host, so all five debs were installed system-wide
with `dpkg -i` and **not** just extracted. The install exposed two real
deployment defects, both fixed and re-tested:

1. **The installed research service could not start.** Its `ExecStartPre`
   trust-plane gate returned `UNMEASURED` because `verify_control_plane` exposed
   `writable` but not `blocked`, so a correctly read-only plane looked
   unmeasured. The verifier now returns both lists; the unit starts and listens
   on `127.0.0.1:8593`.
2. **The deb builder invalidated its own trust manifest.** The portability
   rewrite (`sed` of build-host paths) changed the bytes of the 25 sealed trust
   files *after* the manifest was sealed. The builder now includes every
   manifest-named file in the payload and recomputes the manifest hashes inside
   the payload after the rewrite, so the package stays free of build-host paths
   and the installed verifier reports `intact`, `writable 0`, `blocked 25`. The
   service starts with `READ_ONLY` from its `ExecStartPre` gate.

Installed services and native windows were then exercised:

| package | installed surface | result |
|---|---|---|
| research | `peerforge-adverge-research.service` + `peerforge-adverge` (Tauri) | active on 8593; window rendered five destinations |
| coding | `peerforge-adverge-coding.service` | active on 8765 (the installer's temporary 8766 fallback was corrected once the port was free) |
| supervisor | `supervisor-prep-gui` (pywebview) on 9189 | native window rendered Home from the packaged server |
| study | `/usr/bin/study-prep` native Tk | window opened from `/opt/study-prep` |
| job | `peerforge-adverge-job-search.service` | active on 9182 |

A third packaging bug was fixed at the same time: `supervisor-prep --version`
printed **0.1.0** while the package is 0.1.25 (a duplicate `__version__` in
`opportunity_ops/cli.py`). It now prints 0.1.25.

All five packages are `ii` (installed) and remain installed for the user to
test.

## Final-output export and “reasoning effort” (2026-11-29, second pass)

- Research's Final output dialog now has **Download .md**, **Download .html** and
  **Print / PDF**; the Markdown is generated from the accepted sections and
  uncertainties. Coding's Runs → Final output has Download .md + Print / PDF,
  supervisor's Result card and job's Run activity have Download .md, and study's
  AC runs Final output has Download .md. Actual Playwright download of the
  research NMES final output produced
  `20261129T132802Z-...md` with the same headings and citations shown in the
  dialog; a stubbed print call confirmed the print button fires.
- **Effort is research depth, not model thinking effort.** The research
  Workbench's `Effort` (Standard/Deep) is kept and is now labelled in its
  tooltip as research depth. An audit of provider surfaces found **no
  reasoning-effort control in any of the five**: research provider records have
  provider/base_url/key variable/model; coding provider page has model/endpoint;
  study provider settings expose `max_tokens`; supervisor's free-pool selects a
  reasoning *role/model*; job exposes provider/model. A thinking-capable model
  uses its provider default. This is documented in each README rather than
  implied.

## Third pass — collapse, entitlement hint, export (2026-11-29)

- **Collapse was a real bug.** The control flipped its label and `aria-expanded`,
  and `hidden` was set on the body, but the workbench repaints on its poll; the
  repaint re-showed the body while the panel still said `data-collapsed="true"`.
  Fixed with an attribute rule (`.pf-panel[data-collapsed="true"]
  [data-role="body"] { display:none !important; }`); after a 2 s poll the body
  is still 0 px high. Screenshot: `collapse-fixed.png`.
- **Entailment judge is deliberately disabled until AC for utilities.** Measured
  in Chromium: before the checkbox it is a single disabled option and its title
  now says "Enable AC for utilities to choose an entailment-judge mode"; after
  checking, it offers Inherit/Convergence/Relay/Sequential/Sidekick/Solo/Verifier
  and the selection is sent. The sibling consoles implement the same master
  switch (supervisor `run-panel.js`, job `runbar.js`); coding and study do not
  expose a utility-stage control at all. The earlier label "Off · AC for
  utilities" was ambiguous and is now "Off — enable AC for utilities".
- **Final-output export** was exercised with a real synthesis run: Download .md
  produced a Markdown file with the same headings/citations as the dialog;
  Print/PDF calls the print path. Screenshot: `final-export.png`.

## Final-output diagnosis (installed build, 2026-11-29)

The modal did not crash. The first version refused a run whose payload had no
accepted synthesis sections and only showed the "no final synthesised output"
notice; the caféine run on the installed service was exactly that case. The
Final output now falls back to the report's **extractive Markdown** when there
is no synthesised answer: the dialog renders that document, and Download .md
writes it. A run with neither synthesis nor a report still shows the notice.

A real synthesis run was copied into the installed state and tested through the
installed console: the dialog opened, **Download .md** produced
`20261129T153707Z-who-is-saitama.md` beginning `# Who is Saitama?`, and no page
error was logged. The native Tauri window hosts the same assets; the packaged
window was opened against the installed service. The real fix for the user's
case is the prompt-understanding change: "Who is Saitama?" now reaches synthesis
instead of the extractive fallback, so the Final output button has a modal to
open.
