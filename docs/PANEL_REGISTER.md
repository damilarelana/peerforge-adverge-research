# Panel reconciliation register — v9.10 POC

**Status:** audit register, not a feature claim. The console labels every id
below **“Declared, not in this build”** and groups it in one collapsed
disclosure. No id is offered as a link to a blank page.

**Machine register:** `docs/PANEL_REGISTER.json` is generated from
`gui/frontend/nav.js` and checked by `tests/test_panel_register.py`. It currently
records 17 mounted rail ids and 43 `declared-not-built` ids.

**Authority:** PART 343 (absent-file register) defines `declared-not-built` as a
recorded state, not a defect hidden from the reader. PART 326 §326.2 is the rail
placement contract; `gui/frontend/rail-tiers.js` derives the unbuilt set from the
modules that actually mounted, so this list is checked against the build rather
than typed into the UI.

| Destination | Declared panel | State | Owner |
|---|---|---|---|
| Research | External feeds | declared-not-built | `adverge/ingest` absent |
| Research | Idea ranking | declared-not-built | no module |
| Research | Decision routing | declared-not-built | no module |
| Research | Improvement loop | declared-not-built | no module |
| Research | Autonomous search | declared-not-built | no module |
| Runs | Pipeline status | declared-not-built | no module |
| Runs | Approvals | declared-not-built | no module |
| Runs | Trace | declared-not-built | no module |
| Runs | Agent tree | declared-not-built | no module |
| Runs | Fast runs | declared-not-built | no module |
| Runs | Agent messages | declared-not-built | no module |
| Runs | Session continuity | declared-not-built | no module |
| Runs | Activity | declared-not-built | no module |
| Runs | Workflow | declared-not-built | no module |
| Library | Reports | declared-not-built | no module |
| Library | Search | declared-not-built | no module |
| Library | Reusable findings | declared-not-built | no module |
| Library | Importance | declared-not-built | no module |
| Library | Architecture diagrams | declared-not-built | no module |
| Library | Environment builder | declared-not-built | no module |
| Library | Proof checks | declared-not-built | no module |
| Library | Sessions | declared-not-built | no module |
| Library | Skill distillation | declared-not-built | no module |
| Observatory | Budget | declared-not-built | no module |
| Observatory | Recurring patterns | declared-not-built | no module |
| Observatory | Blind spots | declared-not-built | no module |
| Observatory | Coverage map | declared-not-built | no module |
| Observatory | Admission scoring | declared-not-built | no module |
| Observatory | Decision sources | declared-not-built | no module |
| Observatory | Prompt cache | declared-not-built | no module |
| Observatory | Quality gates | declared-not-built | no module |
| Observatory | Output fidelity | declared-not-built | no module |
| Observatory | Compute limits | declared-not-built | no module |
| Observatory | Edge-case exploration | declared-not-built | no module |
| Observatory | Maintainability | declared-not-built | no module |
| Observatory | Optimization | declared-not-built | no module |
| Observatory | Security | declared-not-built | no module |
| Observatory | Run rules | declared-not-built | no module |
| Observatory | Shared state | declared-not-built | no module |

## What "closed" means

A row closes only when a module registers a real mount and the panel reads a
real route. Removing a row from this file without that is the silent shadow the
register exists to prevent. The count in the rail is computed from mounted
modules; it is never hand-maintained.
