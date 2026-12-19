# Accessibility contract — what this console actually implements

Status: this file describes the accessibility that exists in the shipped tree
today, with a file pointer for each claim and — where one exists — the test that
keeps it from regressing. It is a contract, not an aspiration: nothing here is
"planned". The
console is mouse-first in places (it is a dense instrument), and this document
says so where that is true.

Verified against: version 9.10.15 (`adverge/retrieval/version.py`).

## 1. Keyboard

| Behaviour | Where | Kept by |
| --- | --- | --- |
| Skip link is the first focusable element and jumps past the header and rail to `#main` | `gui/frontend/index.html:18`, `gui/frontend/theme.css:440-451` | no behavioural test — manual pass (see How to verify) |
| The command palette opens with **Ctrl/Cmd+K**, arrows move the highlight, **Enter** opens, **Escape** closes | `gui/frontend/palette.js:213-232`, `gui/frontend/palette.js:279-291` | no behavioural test; the file is carried byte-identical by `tests/test_part341_console_density.py` |
| Navigation shortcuts (`g r`, `g n`, `g l`, `g o`, `g s`), `?` for help, `Escape` to close | `gui/frontend/nav.js:681-711` | no behavioural test; carried byte-identical by `tests/test_part341_console_density.py` |
| The research-workbench tree is a **roving tabindex**: one row is Tab-reachable, arrows/Home/End move within it | `gui/frontend/research-workbench.js:150-204` | `tests/test_part373_research_workbench.py:658` |
| Panel collapse toggles take focus when they change state | `gui/frontend/panels.js:68-76` | no behavioural test — manual pass |
| Escape closes a panel/report overlay | `gui/frontend/panels.js:49-58` | no behavioural test — manual pass |
| The harness-sequence chips are reordered by real buttons ("Move down" is keyboard operable), not drag-only | `gui/frontend/ask-composer.js:600-700` | `tests/test_part374_sequence_strip.py:645` (the button is dispatched in the harness) |
| No keyboard trap: every overlay adds its handler and removes it on close | `gui/frontend/panels.js:49-58`, `gui/frontend/palette.js:287-293` | no behavioural test — manual pass |

Limit stated honestly: the native window (`native-gui/native_shell.py`) is a Tk
shell with no custom tab order beyond Tk's platform default; the contract above
is the web console served at `http://127.0.0.1:8593`.

## 2. Focus

- Focus is always visible. `:focus-visible` paints a 2 px accent outline with an
  offset on buttons, links, selects, inputs and `[tabindex]` nodes:
  `gui/frontend/style.css:71-76`, `gui/frontend/theme.css:431-436`,
  `gui/frontend/style.css:327-331` (palette), `gui/frontend/style.css:529-531`
  (ask form), `gui/frontend/density.css:124` (`:focus-within` reveals row actions).
- The route container receives programmatic focus when the reader navigates, so a
  screen reader announces the new view: `gui/frontend/nav.js:676`. It is not an
  interactive control, so it deliberately paints no ring:
  `gui/frontend/density.css:645-657`.
- Focus moves only on an actual destination change, not on the boot render
  (`gui/frontend/nav.js:660-677`).
- Hover-only affordances are also focus-reachable: `.pf-row:focus-within
  .pf-row-actions { opacity: 1 }` (`gui/frontend/density.css:123-124`).
- `title`-only tooltips are replaced by a real bubble on this dense surface
  because `title` does not fire on keyboard focus or touch
  (`gui/frontend/density.css:776-780`).

## 3. ARIA and live regions

| Claim | Where |
| --- | --- |
| `html lang="en"`; the locale switcher is labelled "Language" | `gui/frontend/index.html:3`, `gui/frontend/index.html:41` |
| Landmarks: header with `aria-label`, primary `nav`, contextual rail, `<main tabindex="-1" aria-label="Active surface">` | `gui/frontend/index.html:20-58`, `gui/frontend/nav.js:561,607,614` |
| The active destination carries `aria-current="page"` | `gui/frontend/nav.js:654` |
| The current run state is an `aria-live="polite"` region | `gui/frontend/index.html:34`, `gui/frontend/nav.js:574` |
| Every panel's state line is `aria-live="polite"`; changing a panel announces its state | `gui/frontend/index.html:65,170-215` |
| Toasts are `role="status"`/`aria-live="polite"`, escalating to `role="alert"`/`aria-live="assertive"` for alerts | `gui/frontend/toast.js:8-12,42,69` |
| The sequence composer's status, error and run lines are announced: `aria-live="polite"` on status/run, `role="alert"` on the error | `gui/frontend/index.html:104-123`, `gui/frontend/ask-composer.js:587,713,779` |
| The selected-harness list is a `role="list"` with an `aria-label`; each chip carries a label that includes step, agent, health and state | `gui/frontend/index.html:105-107`, `gui/frontend/ask-composer.js:624-654` |
| Disabled/refused chips say so in ARIA (`aria-disabled`) as well as in words | `gui/frontend/ask-composer.js:654-660` |
| The workbench tree list has an `aria-label`; tabs use `aria-selected` | `gui/frontend/research-workbench.js:122,149,464` |
| Palette search and match list are labelled; the active match is `aria-selected` | `gui/frontend/palette.js:93,100,107,178` |

How these are held: most are pinned only by byte-identity — the shipped file must
equal the specification's complete copy (`tests/test_part341_console_density.py`)
— not by a behavioural assertion. The exceptions with a real assertion in the
suite are the sequence composer's list/live-region contract
(`tests/test_part374_sequence_strip.py:106-115,493-512`), the workbench tree's
arrow-key handler (`tests/test_part373_research_workbench.py:658`), and the
vitals/panel labels kept by `tests/test_part358_vitals.py`. Treat the rest as
implemented and manually verifiable, not as regression-guarded.

## 4. Colour is never the only carrier

- Vitals cells: the rule is stated at `gui/frontend/vitals.js:15-18` — "Tone is
  never the only label. The word is printed in the cell; the tone paints the
  cell's left edge and the value's colour." The tone tokens are
  `.pf-vital-ok/warn/fail/...` in `gui/frontend/theme.css:296-330`.
- Badges: "colour carried by a token, text always present: a status the user must
  decode from colour alone is not a status" (`gui/frontend/density.css:126-128`).
- Table and chain tone is an edge/border, never the only mark: every row also
  carries its text (`gui/frontend/density.css:1469-1497`).
- Harness chips state health in words, not colour
  (`gui/frontend/ask-composer.js:654-660`; asserted at
  `tests/test_part374_sequence_strip.py:639`).
- Health checks carry a `data-tone` dot **and** a readable label
  (`gui/frontend/density.css:1586-1589`).

## 5. Type-ramp floor

The type ramp is a fixed five-step scale; the floor is 9.5 px, used only for
uppercase, tracked micro-labels. No stylesheet may invent a size.

| Token | Size | Role |
| --- | --- | --- |
| `--pf-fs-micro` | 9.5 px | micro-labels (uppercase, tracked), badges, table headers |
| `--pf-fs-small` | 10.5 px | controls, metadata rows, table cells |
| `--pf-fs-body` | 12.5 px | body text, rail links, inspector values, row names |
| `--pf-fs-title` | 15 px | panel titles and KPI values |
| `--pf-fs-h1` | 21 px | page title / route heading |

- Tokens: `gui/frontend/density.css:14-21`; documented in
  `docs/design_system.md:9-15`.
- Enforced: `test_t358_45_every_font_size_comes_from_the_ramp`
  (`tests/test_part358_vitals.py:723`) rejects any literal `font-size` that is
  not a `var(--pf-fs-*)` token or `inherit`; `test_t358_46` stops an unstyled
  heading from inventing the browser's 1.5 em.
- The 9.5 px step stays above an explicit contrast floor for the theme's muted
  colours: `gui/frontend/density.css:1142-1145` records why the light-theme
  alert fallback is a literal (`--pf-alert`) rather than a guessed colour.

## 6. Motion, density and zoom

- `prefers-reduced-motion: reduce` disables transitions and shortens animations:
  `gui/frontend/style.css:263-269`, `gui/frontend/density.css:637-643`.
- The console is a fixed-density instrument: it does not reflow like a document,
  and text resizing is served by the browser's zoom, not by a second layout. This
  is a stated product decision (`docs/design_system.md`), not a claim of WCAG
  conformance.

## What this document does not claim

- No WCAG 2.x conformance audit has been run against the built console; there is
  no axe/Lighthouse evidence in this tree. This document records implemented
  behaviour and the tests that hold it, not a certification.
- The native Tk shell has no custom keyboard or ARIA contract beyond Tk defaults.
- Screen-reader testing (VoiceOver/NVDA/Orca) has not been recorded here. The
  live regions and labels above are the implementation a screen-reader session
  can exercise; a recording would be new evidence, not a restatement of these
  pointers.

## How to verify

```bash
python3 -m pytest -q tests/test_part358_vitals.py     # type ramp + panel states
python3 -m pytest -q tests/test_part337_navigation.py # palette, focus, routes
python3 -m pytest -q tests/test_part373_research_workbench.py  # roving tabindex
python3 -m pytest -q tests/test_part374_sequence_strip.py      # chip text, aria-live
```

Manual pass in the running console: Tab from a fresh load (skip link first),
Ctrl/Cmd+K then arrows/Enter/Escape, `g r`/`g n` destination shortcuts, Tab into
the workbench tree and arrow within it, then zoom to 200 % and confirm the type
ramp scales without clipped controls.
