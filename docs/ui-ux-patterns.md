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
