# UI/UX pattern canon — web, native, TUI, CLI

Converged constraints from design systems refined over decades. They exist to be audited
against, not admired: each rule is a prohibition someone learned by shipping the mistake.
Cite the rule, name the file, state the consequence.

Sources read for this note: Atomic Design ch. 2 (atomicdesign.bradfrost.com) — the five
stages, and that organisms are "composed of groups of molecules and/or atoms and/or other
organisms", i.e. composition, not unbounded recursion; GNOME HIG menus — primary menu
(app-wide) vs secondary menu (this view), with the depth limits below; the IA patterns
playbook (never nest accordions; one overlay) and the product anti-pattern catalogue
(output mistaken for value; no identifiable user/problem; untestable success). Rules
marked (summarised) come from canonical sources named but not re-fetched this pass: verify
before quoting them in a review.

## The nesting rules, by surface

### Web GUI

    navigation     depth <= 2. Sidebar navigation stops being scannable at three levels;
                   prefer breadth (scanning) over depth (clicks).
    accordions     never nested. Three or more levels means list -> detail page.
    overlays       one overlay maximum. Modal-on-modal is forbidden, and so is a modal that
                   contains its own sub-flow. Detail with steps is a page.
    components     atoms contain no atoms; molecules compose atoms; organisms compose
                   molecules/atoms; templates place organisms; pages pour real data in. An
                   organism inside an organism is a template or a mislabelled molecule.
    containers     never everything in a card, and never a group box around one control.
                   Proximity first, then similarity, then a container.
    spacing        space between groups >= 2x the space within a group; equal spacing
                   everywhere destroys hierarchy.
    actions        one primary action per screen. Three equally weighted primaries means
                   none reads as primary; secondary actions are quieter, tertiary actions
                   move into an overflow.

### Native GUI

    menus          3-12 items at the top level; 3-6 per submenu; no submenu with fewer than
                   three items; no submenu inside a submenu.
    tabs           no nested tabs; no mixing horizontal with vertical tabs.
    dialog layout  no widget stacks where avoidable; no group box around a single widget;
                   never place antagonistic actions adjacent (Save next to Delete).
    scroll         a scrolling form has one sticky action row; the action must not scroll
                   out of reach.

### TUI

    depth          the same nav rule as web: any screen within two keystrokes of home.
    keys           one keystroke, one meaning, everywhere. A key that means "back" in one
                   pane and "delete" in another is a defect, not a shortcut.
    density        a table shows the columns you act on; the rest move to a detail pane.
                   Never truncate a value without a way to see it whole.
    feedback       every long action has a visible in-progress state and a completion state
                   in the same region of the screen.

### CLI

    command shape  verb first (`profiles list`), never a flag that changes the noun.
    output         one record per line, aligned columns, no decorative borders, nothing a
                   pipe must strip before use.
    refusals       exit non-zero, one line, naming reason and remedy. A refusal printed to
                   stdout is a bug in a pipeline.
    confirmation   destructive verbs require an explicit token; everything else is either
                   reversible or it is not a CLI action.

## Audit checklist

    1. Nav depth > 2 anywhere?                        -> flatten, or move to a page
    2. Nested accordion, modal-on-modal, modal with a sub-flow?
                                                     -> page or drawer
    3. More than one primary action on a screen?      -> one primary, the rest quieter
    4. Everything in cards / single-widget group?     -> proximity instead of containers
    5. Group spacing < 2x inner spacing?              -> raise the group gap
    6. Native: nested submenu, nested tabs, widget stack, lone group box? -> flatten
    7. TUI: one key, two meanings?                    -> rename one
    8. CLI: prose before data, refusal on stdout, flag-for-noun?
                                                     -> verb-first, one line, exit non-zero

## Product rules that decide whether any of the above matters

    one metric per feature      shipping without naming the metric is the build trap;
                                "it works" is not a metric.
    no vanity scoreboard        a number that can only go up measures nothing.
    roadmap is not a promise    "later" is a decision, not a date.
    problem before solution     a feature without a named user and problem is an
                                untested hypothesis.
    outcome over output         a delivered page is not a delivered change in behaviour.

## How peerforge-adverge-research stands (measured, not assumed)

    surfaces       web console with a rail, `/api/v3/*` routes, `peerforge agent` CLI. The
                   rail groups by task, not by data model — new panels go inside an existing
                   group rather than adding a rail section per feature.
    menus          the matrix is a grid with two axes; a cell editor is a drawer over the
                   grid, never a modal over a modal.

## Evidence-first screen scope (2026-12-21)

This repository already carries the low-risk accessibility baseline: `index.html`
has a skip link to `#main`, global `:focus-visible` rings and multiple
`prefers-reduced-motion` guards, the swarm map renders shape + colour + text +
an always-present component list, and API readers provide Copy JSON. The table
records the scope decision per screen; no UI code was changed in this pass.

| Screen / surface | Existing evidence/state | Decision |
|---|---|---|
| Research destination | Ask form is labelled, run state is `aria-live`, mode/effort controls carry explanations, and the run panel states empty/loading/error | Already meets the evidence-first pattern; no change |
| Runs destination | Collaboration/admission/agents panels; swarm map has SVG `role="img"` + `aria-label` plus DOM text list fallback; status uses shape + text; reduced motion honoured | Already meets keyboard/screen-reader graph fallback; no change |
| Library destination | Docs and scheduled-compaction panels; generated documents use the shared final canvas with explicit status and empty copy | Keep document copy/download behavior; no change |
| Observatory destination | Observability/security/distributed/chaos/testing/integrity/architecture panels; health and counts come from named routes; reload actions are explicit | No fake metrics; no change |
| Settings destination | Matrix + settings groups; provider availability and health are text badges; model/provider writes are explicit | No credential or route change |
| Connections / guide | Connections copy recipe/curl; guide is the shipped user-guide route | No change |
| Native shell / TUI | Existing surfaces carry labels and explicit state; no graph canvas is claimed | Web patterns are not forced onto GTK/TUI |

## Workbench tab semantics (2026-12-21)

The research workbench's Findings/Activity/Gaps selector now exposes a real
WAI-ARIA tablist: the container has `role="tablist"`, each button has
`role="tab"`, stable `id`, `aria-controls`, roving `tabindex` and
`aria-selected`; the reading pane is the linked `role="tabpanel"` with an
updated `aria-labelledby`. Arrow keys, `Home` and `End` move the active tab and
keep focus on it. The complete copy in the live/archive v9.10 specification was
resynced with `scripts/spec/resync_complete.py`; archive is byte-identical.
`tests/test_ui_skip_links.py` and the workbench/console suites → 173 passed.
The Settings section tablist now also uses roving `tabindex` and
Arrow/Home/End keyboard navigation with focus retained on the active tab
(`settings-page.js`, resynced in the live/archive spec; `test_ui_skip_links.py`).
The shared `pf-doc-style.js` style/format tabs also expose roving `tabindex`
and Arrow/Home/End navigation, and no longer set `aria-pressed` on `role="tab"`
buttons. Glyph-only reorder/remove buttons in the agent-plan panel now carry
descriptive `aria-label`s in addition to their titles.

## Model tick checkbox accessible names (2026-12-21)

Dynamically rendered provider-model tick checkboxes in the settings page now
carry model-aware `aria-label`s in addition to their explanatory title;
`tests/test_ui_skip_links.py` asserts the contract.

## Dynamic settings and research control names (2026-12-22)

- Settings discovery picker and Use action now include the engine context.
- Provider record Bind buttons name their record.
- Settings filter, provider-model filter, and research depth select now expose
  explicit accessible names.
- Agent-plan ordered add select and Add button name the target list (sequence or
  fallback).
- Live/archive spec complete copies resynced via `scripts/spec/resync_complete.py`.
- `tests/test_ui_skip_links.py`, `test_agent_plan.py`,
  `test_part341_console_density.py`, `test_part386_spec.py` → **113 passed**.

## Research matrix/workbench/connections names (2026-12-22)

Matrix cell toggles expose `aria-pressed` and name their harness; final-media
open buttons, claim/source buttons and AutoSim run actions carry context-aware
accessible names. Live/archive specification complete copies were resynced;
`tests/test_ui_skip_links.py`, `test_part341_console_density.py`,
`test_part386_spec.py`, `test_part373_research_workbench.py` → **178 passed**.

## Harness route action names (2026-12-21)

Settings harness `Save` and `Unbind` rows now include the harness id in their
accessible names; `tests/test_ui_skip_links.py` asserts the contract.

Deferred (not done in this low-risk pass): a persistent sample/demo banner
(no sample dataset in the console), clean-VM install-matrix CI, and bundling
default-enabled auto-provisioned tools (Playwright/Chromium, Manim, Lean/Z3/cvc5)
that are installed by the package provisioner rather than user setup.
