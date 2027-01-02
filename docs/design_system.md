# The console's design system

The rules a new surface has to keep. Everything here is enforced by a check in
`tests/test_part358_vitals.py`; if a rule and the code disagree, the check fails
before a screenshot does.

## 1. Five reading roles plus a control step, and no others

| token | size | used for |
| --- | --- | --- |
| `--pf-fs-micro` | 10 px | micro-labels (uppercase, tracked), badges, table headers, control-in-heading buttons |
| `--pf-fs-small` | 12 px | metadata rows, table cells, compact button labels |
| `--pf-fs-control` | 13 px | controls (button/select/input) and button labels |
| `--pf-fs-body` | 14 px | body text, rail links, inspector values, row names |
| `--pf-fs-title` | 16 px | the panel title and page titles |
| `--pf-fs-h1` | 21 px | the destination title on a landing page |

The values come from `gui/frontend/pf-tokens.css`, the canonical shared ramp
(`--pf-c-*`) carried byte-identically by all five applications. `density.css`
maps these role tokens onto that ramp; it does not re-declare a size. The ramp
is closed at 9, 10, 11, 12, 13, 14, 16, 18, 20, 21 and 22 px. The roles above
are the ones this console uses; a surface that needs another role has to take
it up in the shared token file, not invent it locally.

A stylesheet may not declare a raw size, and a role token may not carry a
fallback size. `font-size` is either a `var(--pf-fs-*)` or the deliberate
`inherit` that neutralises a browser default. `var(--pf-fs-small, 10.5px)` is a
second size that ships when the token misses; 116 such fallbacks put 9.5, 10.5
and 15 px beside tokens of 9, 10 and 14. Measured before the raw-size rule
existed: 36 raw declarations across 19 distinct values, plus an unstyled `h2`
at the browser's `1.5em` — 18.75 px, a size nothing else used.

Headings take their size from a rule, never from the browser:

```css
h1, h2, h3, h4, h5, h6 { margin: 0; font-size: inherit; font-weight: 600; }
.pf-panel > h2        { font-size: var(--pf-fs-title); }
.pf-panel h3          { font-size: var(--pf-fs-micro); text-transform: uppercase; }
```

## 2. One control grammar

Every `button`, `input`, `select` and `textarea` takes the same type size,
padding, height and radius:

```css
input, select, textarea, option, optgroup, button {
  font-size: var(--pf-fs-control);
  padding: 4px 8px;          /* the UA's 1px 6px put the label on the border */
  min-height: 26px;
  border-radius: var(--pf-radius);
}
select { padding-right: 24px; }   /* room for the platform's arrow */
input[type="checkbox"], input[type="radio"] { min-height: 0; padding: 0; }
```

No component restates the grammar. A region select (`.pf-select`) sets only its
surface and border; if it re-declares `font-size` or `padding` it silently
escapes the 4px/8px/26px contract (measured: the depth selector fell back to
`1.6px 4px`, putting the value against its border).

Two consequences worth stating:

* **A header control is the grammar at header density.** `.pf-command`,
  `.pf-theme-toggle`, `.pf-locale` and `.pf-run-indicator` set `min-height: 26px`
  and `padding: 3px 8px`; they had no rule at all before, which is why they
  rendered at the browser's 13.3 px while everything around them used 12–14.
* **Action rows use the button grammar.** `.pf-btn` adds 32 px primary,
  secondary, outline and ghost variants, a 1 px press (`translateY(1px)`), a
  focus ring, a disabled 0.5 opacity and a spinner on `[aria-busy="true"]`.
  `.pf-ask-controls` and `.pf-ask-actions` separate settings from verbs in the
  composer; the primary submit is the only filled blue control in that row.
* **A control inside a heading is compact, not a second title.** `[data-role="toggle"]`
  and `[data-role="refresh"]` are micro-size, 20 px tall, uppercase. A default
  button beside a 15 px title reads as a mistake.

## 3. Tone is never the only label

Four status tones — ok, warn, fail, info — plus `muted` (a number with no health
meaning) and `unknown` (no measurement). A tone paints the cell's left edge and
the value; the word is always printed. Field rings (`.pf-field-ok|warn|fail|info`)
add a 1 px spread to the border rather than replacing it.

An absent measurement is never a zero. `_format()` prints `not measured`, the
band forces the `unknown` tone, and a table cell says the words.

## 4. Three panes, and what each is for

* **Rail** — this destination's scope: a filter, three tiers, an Advanced
  disclosure, and a `Declared, not in this build` group. A surface declared
  `nested` is drawn one level in under its parent.
* **Main** — the subject. The hub is the empty state of this pane, and becomes a
  29 px strip once a subject is open.
* **Inspector** — facts *about* the subject: Status, Health, Placement, Feeds in,
  Feeds out, Links.

Above the panes, the **vitals band** carries the destination's vital signs. In the
footer, the **build stamp** names the process serving the page.

## 5. The integration graph (FEEDS)

`gui/frontend/nav.js` declares, per surface, what it reads and what reads it:

```js
sources:        { "in": [],                          out: ["research", "trace-view", "docs"] },
research:       { "in": ["sources", "matrix-config"], out: ["pipeline-status", "trace-view"] },
"matrix-config":{ "in": ["settings"],                 out: ["research", "agents-view", "budget-view"] }
```

Three rules, each checked: every edge names a mapped panel, the graph is acyclic,
and every `out` edge appears in its target's `in`. The native contract
(`native-gui/nav_contract.tsv`) carries the same graph as `feed` records, so the
window prints it too.

## 6. Placement (where a surface belongs)

| mode | meaning | rule |
| --- | --- | --- |
| `standalone` | its own page, all three panes | at least four own facts; no parent |
| `nested` | a section inside its parent's main pane | must name a `standalone` parent |
| `grouped` | behind one Advanced disclosure | declared surfaces with no mount |

The promotion rule is the whole taxonomy: **four own facts and a feeder earns a
page; below that it is a section of the page that owns the fact.**

## 7. Measurement is named

A number carries where it came from (the cell's tooltip names the route), when it
was read (the band's title), and what it could not read (`skipped` trace lines,
`unreadable_fields` per adapter). Two surfaces that read one live counter will
differ by whatever arrived between them; saying so is cheaper than pretending
otherwise.

## 8. The native window

The Tk window uses four named steps (`FONT_MICRO`, `FONT_BODY`, `FONT_LABEL`,
`FONT_TITLE`, `FONT_VALUE`) rather than font tuples at call sites, the same
`THEME` dict as the web tokens, and the same `tone_for` vocabulary. The Tauri
window is the same console in a WebKit frame; `PEERFORGE_URL` points it at a
checkout, and the packaged URL in `tauri.conf.json` stays the default.

## 9. Stage modes

The composer's stage matrix is generated from `/api/v3/research/modes` and
renders only model-call stages:

- **Synthesis** — `Inherit · <run mode>` or a ported mode; the cost is the
  mode's synthesis call count.
- **Entailment judge** — disabled and labelled `Off · AC for utilities` while
  the master switch is off; when on, inherit or a ported judge mode; the cost
  is calls per candidate.
- **Gates** — citation, number, support and schema are stated as gates. They
  have no dropdown because they have no AC mode.

The row uses the control grammar: `--pf-fs-small` labels, a 26 px select with
`4px 24px 4px 8px` padding, and a 6 px gap. A control that does not change the
ledger is not a control, so the matrix hides when `/modes` returns no stages.

## 10. Pipeline and terminal

The research pipeline (`gui/frontend/pipeline.js`, PART 385) is a status surface,
not a second chart:

- The stage word is printed beside every dot: `inactive`/`complete`/`unrecorded`
  grey, `running` accent blue, `stopped` amber, `failed` coral. `running` is
  the only animated state, and the animation is removed under
  `prefers-reduced-motion: reduce`.
- The spine wraps at narrow widths instead of forcing horizontal overflow. It
  uses the same 4px/8px/26px control grammar as every other button, but at
  compact height (42px) because it is a row, not a primary action.
- The terminal is one bounded scroller (220px) of rows with a four-column grid:
  timestamp, short stage, level word, message. The timestamp includes the date
  because a rebuilt report can be newer than the session that produced it.
- No new type size, colour literal, or raw padding belongs in either surface.
  The pipeline block in `style.css` is checked for raw `font-size` values and
  for the five ramp tokens by `tests/test_part385_spec.py`.
- Selecting a stage is a filter over the same payload, never a new stream; the
  selected stage shows the facts the run recorded for it and the log narrows to
  that stage. `Show all` restores the unfiltered log.

## Dark palette (PART 384, neutral graphite, revised 2026-12-28)

The dark theme uses neutral graphite surfaces with one architectural blue
accent: `--pf-bg #0f1115`, `--pf-surface #15181e`,
`--pf-surface-2 #1b2027`, `--pf-surface-3 #222831`, `--pf-border #2b333f`,
`--pf-border-strong #3a4553`, `--pf-border-soft #20262e`, `--pf-text #e7eaef`,
`--pf-text-soft #c5ccd6`, `--pf-muted #8f9aaa`, `--pf-accent #6b9df6`
with `--pf-accent-strong #4f83e6`, `--pf-accent-hover #8bb4ff`,
`--pf-accent-solid-hover #6b9df6`, `--pf-accent-ink #0b0f15`,
`--pf-accent-tint rgba(107,157,246,.14)`, plus `--pf-focus #8bb4ff`,
`--pf-info #6b9df6`, `--pf-ok #63c58f`, `--pf-warn #d8a55f`,
`--pf-alert #e57e7a` and `--pf-code-bg #0f1115`. The light theme is unchanged.

Rules:
- Blue (`--pf-accent`/`--pf-accent-strong`) is the active/highlight/progress
  accent; green is success/complete, amber is warn/stopped, coral is failed.
  Do not add a second decorative accent.
- Typography is self-hosted Inter Variable for body, controls, brand, hub and
  panel titles; Martian Mono Variable remains available for code and data via
  `--pf-font-mono`, not for ordinary headings. No remote font request;
  `fonts.css` loads local woff2 files under `gui/frontend/fonts/` (SIL OFL 1.1).
- One surface level: the rail, main content and inspector are cards with a
  single hairline border; panels inside the main column use the same border
  rather than a second frame, accent stripe or shadow. Keep semantic status
  tones for state, not decoration.
- Spacing follows the 4/8/12/16/24 rhythm; section labels are sentence case,
  and the report/document bullet rhythm uses a 1.5rem marker inset.
- `theme.css` owns the tokens; `style.css` repeats the same dark values so load
  order cannot resurrect an older palette. A raw dark literal in a component is
  a bug — use the token.
- The light theme is unchanged. Theme cycles dark → light → auto and persists
  in `localStorage.pf-theme`.
- Sizes stay on the ramp through the role aliases (10 / 12 / 13 / 14 / 16 / 21
  px); controls keep their padding, and a text element without breathing room
  around it is a layout bug, not a density choice.
- Responsive: at <=1100 px the inspector is a second row and the workbench is
  one column; at <=760 px the rail is a scrolling row. No horizontal overflow
  from 900 to 1920 px is the acceptance bar.

Measured QA: `docs/qa/THEME_QA_2026-11-22.md` (Strata-era baseline) and
`docs/qa/MAGNITUDE_THEME_QA_2026-12-15.md` (this palette, buttons, fonts and
dock); the structural gate is `tests/test_part384_spec.py` and
`tests/test_progress_dock.py`; the formal-verification gap record for
everystate is `docs/qa/EVERYSTATE_GAP_2026-11-22.md`.

## 11. Lower-left progress dock

`gui/frontend/progress-dock.js` mounts one `section.pf-progress-dock` at the
bottom of the rail and keeps it page/view aware:

- **Research · Ask and run** and **Runs · Pipeline status** show the eight
  pipeline stages as one bottom-edge progress track (one segment per stage:
  complete blue, running pulsing blue, failed coral, stopped amber, pending
  slate), with the count (`done/total`) and the current stage sentence.
  `pf:research-state` carries the pipeline; `pf:run-activity` paints the
  immediate Starting/Queued state before the first status frame arrives.
- **Research · Curated sources** shows upload and link-batch progress reported
  by `sources-workspace.js`, then settles to the quiet idle state after 8 s.
- Every other destination/panel shows a compact page-aware label and "No
  active task" without inventing a value.
- The dock is a `role="status"` live region and its track carries
  `role="progressbar"` with `aria-valuemin/max/now/valuetext`. Colour is never
  the only carrier: stage count and current stage text are always printed. The
  spinner and running segment are disabled under `prefers-reduced-motion`.
- It follows Magnitude's sidebar update pill: compact card, title + detail,
  value at the right, 3 px bottom-edge track, spinner only while live.


## Copy and tooltip discipline (2026-12-28)

The console is an operating surface, not a user guide. Visible copy is a label,
a measured value or an error sentence. Explanations move to a short native
`title` tooltip (the shortest phrase that identifies the control); long mode,
sequence, hub and options prose stays out of the default surface. Controls keep
their IDs, labels and form payloads; empty-state hints remain only when they
explain why an action is disabled.
