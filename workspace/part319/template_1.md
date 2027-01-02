# PART 319 — CLOSURE: THE PANEL MOUNT, DECLARED-UNAVAILABLE HARNESSES, THE PROMPT RUBRIC, AND THE NATIVE WINDOW

**Status:** ADDITIVE. Closes the four items PART 318 §318.13 left open. FREEZE-1 preserved: no predicate, threshold, or weight inside GENERATE, CRITIQUE, REVISE, VERIFY, convergence or the tiebreaker is modified.

**Purpose:** four items were honestly open, and three of them were closable with code. This Part mounts the two agent panels through a registry the shell already owns, gives a harness with no documented invocation a first-class *declared but unavailable* state instead of a guessed binary, turns prompt quality from a caveat into a deterministic rubric plus an optional live probe, and replaces "native parity stated" with a built, tested native path — a real Tk window driven by the same contract, and a Tauri window crate that is source-complete and one build command away from compiling where WebKit exists.

**Identifier allocation:** PART 319; INV-5536..5552 (17); CHK-790..811 (22).

**What remains, stated at the top rather than the bottom:** the Tauri crate cannot be *compiled* on a host without `libwebkit2gtk-4.1-dev` and `libgtk-3-dev`, and this host has neither. That is now a toolchain fact with a one-command fix (`scripts/native_deps.sh`), not an unfinished design. §319.10 states it in the same terms.

---

## 319.0 The four items, and what closes each

| PART 318 §318.13 item | Status before | Closure | Evidence |
|---|---|---|---|
| `panels.js` did not mount the regions | open | a panel-module registry the shell calls on select, two registered modules, two containers, and a render | T-PNL-01..08, screenshot §319.5 |
| `muse` / `devin` invocations undocumented | open | `devin` gains its documented command; `muse` gains `command_env` + `h_no_command` — declared, not guessed | T-REG-01..06 |
| Prompt quality unmeasured | open | a ten-criterion deterministic rubric, a live probe, and a refusal path when no harness is configured | T-PQ-01..12 |
| Tauri binding not compiled | narrowed | a native Tk window that builds and runs from the same contract; a separate Tauri crate with no cross-dependency on the parity core; a check-and-build script that names the two packages | T-NAT-09..16 |

---

## 319.1 The panel-module registry

The shell owns one container per panel and the layout that reveals it. A panel *module* owns what renders inside. Before this Part the second half had no contract: `panels.js` mounted twelve stream panels by id, and the two agent panels had no path at all.

**File:** `gui/frontend/panel-modules.js`

<<<FILE:panel-modules.js>>>

**Rules.**

1. **One module per panel.** A second `register()` for the same id is refused and reported. Two renderers in one container is the defect the registry exists to prevent.
2. **Mount is idempotent per node.** The shell may select a panel fifty times; the module runs once, and the disposer runs once.
3. **A module that throws cannot blank the page.** The failure is printed inside its own container and the shell keeps working.
4. **Every mount returns a disposer**, and `disposeAll()` drains them in reverse order.

## 319.2 The two agent panels

**File:** `gui/frontend/agents-panels.js`

<<<FILE:agents-panels.js>>>

`agents-view` renders the AGENTS region and the MATRIX editor; `matrix-config` renders the editor alone. Both read routes, not configuration, and both state a failed route instead of drawing an empty table:

* **AGENTS is run-scoped.** It lists the cells the workflow expects (`expected: true`). A harness the operator never configured is not a member and does not appear as a broken row — it is visible in the editor, where it can be fixed.
* **MATRIX is the roster.** The editor keeps every approved harness, because an unconfigured cell is exactly what an operator opens the editor to configure.
* **A missing route is named.** With no API server, both panels print the route and keep the page alive; they never render a zero they invented.
* **Health is pushed, not only polled.** `health.updated` and `membership.quarantined` re-run the load; the listener is closed by the disposer.

The two display defects the first render exposed are fixed in the models this Part supersedes: a non-member cell reads `not in run` rather than the false `withdrawn`, and the region header carries a real separator between its noun and its count.

## 319.3 The mount, in the shell and on the page

Three deltas, each pinned by a test that asserts the exact text is present once in the file on disk. The copies embedded in earlier Parts plus these deltas are the files on disk.

**Delta 1 — `gui/frontend/shell.js`, inside `Shell.prototype.select`, after `node.hidden = false`:**

```javascript
      // PART 319 §319.2: the shell owns the container, the module owns its
      // contents. Mount is idempotent per node, so re-selecting is free.
      var modules = global.AdvergePanelModules;
      if (modules && typeof modules.mount === "function") {
        modules.mount(panelId, node, { getJSON: this.getJSON, postJSON: this.postJSON });
      }
```

**Delta 2 — `gui/frontend/panels.js`, at the end of `init()`:**

```javascript
    // PART 319 §319.2: modules registered with AdvergePanelModules mount into
    // their own container. This page keeps its twelve stream panels above; the
    // agents and matrix panels arrive through the registry.
    if (window.AdvergePanelModules && typeof window.AdvergePanelModules.mountAll === "function") {
      window.AdvergePanelModules.mountAll(document, {});
    }
```

**Delta 3 — `gui/frontend/index.html`, three additions:**

```html
  <script src="panel-modules.js"></script>
  <script src="agents-panels.js"></script>
  <script src="panels.js"></script>
```

```html
          <section id="panel-agents-view" data-panel="agents-view" class="pf-panel pf-agents-panel" aria-label="Agents panel">
        <h2 class="pf-agents-header">Agents</h2>
        <p class="pf-state" data-role="state" aria-live="polite">loading</p>
        <div data-role="pf-agents-body" class="pf-agents-body"></div>
      </section>
```

```html
          <section id="panel-matrix-config" data-panel="matrix-config" class="pf-panel pf-matrix-panel" aria-label="Matrix configuration panel">
        <h2 class="pf-matrix-header">Matrix</h2>
        <p class="pf-state" data-role="state" aria-live="polite">loading</p>
        <div data-role="pf-agents-body" class="pf-matrix-body"></div>
      </section>
```

**Delta 4 — `gui/frontend/density.css`, appended:**

```css
.pf-region {
  border: 1px solid var(--pf-border);
  border-radius: var(--pf-radius);
  background: var(--pf-surface);
  padding: .75rem 1rem;
  margin-bottom: 1rem;
}
.pf-region-head { display: flex; align-items: baseline; gap: .35rem; flex-wrap: wrap; }
.pf-region-noun { font-weight: 600; letter-spacing: .08em; font-size: .78rem; color: var(--pf-muted); }
.pf-region-dot { color: var(--pf-muted); opacity: .85; margin: 0 .15rem; }
.pf-region-count { font-size: .78rem; color: var(--pf-text); }
.pf-region-purpose { margin: .35rem 0 .5rem; color: var(--pf-text); font-size: .82rem; }
.pf-region-foot { margin-top: .5rem; color: var(--pf-muted); font-size: .72rem; }
.pf-agents-table, .pf-matrix-table { width: 100%; border-collapse: collapse; font-size: .8rem; }
.pf-agents-table th, .pf-matrix-table th {
  text-align: left; font-weight: 600; color: var(--pf-muted);
  font-size: .7rem; letter-spacing: .06em;
  padding: .25rem .5rem .25rem 0; border-bottom: 1px solid var(--pf-border);
}
.pf-agents-table td, .pf-matrix-table td {
  padding: .28rem .5rem .28rem 0;
  border-bottom: 1px solid var(--pf-surface-2);
  color: var(--pf-text); white-space: nowrap;
}
.pf-region .pf-action { margin-left: .35rem; }
.pf-select {
  background: var(--pf-surface-2); color: var(--pf-text);
  border: 1px solid var(--pf-border); border-radius: var(--pf-radius);
  font-size: .78rem; padding: .1rem .25rem;
}
```

Every value above is a theme token; no new colour literal is introduced (INV-5544).

### 319.3.1 The panel-cardinality change, closed out

`index.html` now carries **16** panel containers rather than 14. Two artefacts move with that number and both are named here rather than absorbed:

* `design/spec/audits/part316_refimpl/test_shell.py` — `T-316-48` asserts 16 and `T-316-48b` asserts the two new ids are present.
* §316.3.2's partition still lists 60 rail ids; the two new containers are *mounts* of two ids that were already in the partition (`agents-view`, `matrix-config`). No rail id is added, so the partition is unchanged.

## 319.4 The models this Part supersedes

**File:** `gui/frontend/agents-region.js`

<<<FILE:agents-region.js>>>

**File:** `gui/frontend/matrix-editor.js`

<<<FILE:matrix-editor.js>>>

**File:** `gui/backend/membership_routes.py`

<<<FILE:membership_routes.py>>>

`/api/v3/agents/matrix` gains a `providers` array — `id`, `provider`, `model` only — because the editor cannot offer a binding without the list of LLM records, and a key value must never travel in a payload (INV-5516).

## 319.5 What the mount looks like, measured

Rendered headlessly against a fixture payload (`hermes` active, `kimi` quarantined, `muse` unassigned, `pi` disabled) with the real stylesheets:

```
AGENTS · 1 of 3 present                          [Pause]
Some members are unavailable; the run continues with the rest.
MEMBER  HARNESS  LLM    STATE          AXIS  SINCE
hermes  hermes   llm-a  ● active       —     12s
kimi    kimi     llm-a  ◍ quarantined  llm   —
Source: membership.json and LLM circuits; nothing here is recomputed.

MATRIX · 3 configured · 1 ready
Matrix is authoritative — 2 cell(s) are deliberately off.
HARNESS  LLM     SWITCH  WORKFLOW  LAYER    REASON
hermes   llm-a   on      active    ready    Ready
kimi     llm-a   on      active    runtime  LLM circuit open
muse     — none— off     active    matrix   No LLM assigned — not used
pi       llm-b   off     active    matrix   Switched off
dsh      — none— off     active    matrix   Not in the matrix
Source: config.json agent_matrix; a matrix edit never edits another section.
```

Both regions draw with theme tokens only; the status strip gains `agents 1/3 · critical` from the badge the region already published. The shell page itself still renders its five destinations, rail, hub, inspector and status strip with no change (`T-316-45..53` unchanged and green).

---

## 319.6 Declared-but-unavailable harnesses

`muse` has no invocation anywhere in this specification, and inventing one was the wrong fix. The right fix is a state that says so.

**File:** `adverge/agents/registry.py`

<<<FILE:registry.py>>>

**File:** `adverge/health/failure_codes.py`

<<<FILE:failure_codes.py>>>

**Rules.**

1. **`command` or `command_env`, never neither.** An entry with neither is refused at load, naming the entry. Guessing a binary name is how a pool looks complete and dies at `127`.
2. **`command_env` unset is a state, not an error.** The entry loads, reports `available: false` and `command_env_unset:<NAME>`; the run classifies it as `h_no_command` on the harness axis, so the loss policy can substitute or degrade instead of retrying a nonexistent binary.
3. **Setting the variable makes the cell runnable without editing YAML.** That is the whole point of the indirection: the operator supplies the command where the command lives.
4. **`devin` needs no indirection.** Part 139 documents its headless flags, so the example registry ships the real command and the spawner still injects the flags it owns.

The engine turns that state into one classification, before any spawn is attempted:

**File:** `adverge/runner/engine.py`

<<<FILE:engine.py>>>

`unavailable_outcome()` is called once per eligible member per round. It returns
`None` for a runnable harness and a frozen `FailureCode("h_no_command", …)` for a
declared-but-unavailable one, so the boundary sees a harness-axis failure with a
precise cause and a substitution candidate — never a `127` that reads as a missing
binary.

**File:** `adverge/agents.yaml.example`

<<<FILE:agents_example>>>

All ten roster harnesses are now declared; nine are runnable on a machine with the CLIs installed, and `muse` is runnable the moment `MUSE_CMD` is set.

---

## 319.7 Prompt quality, measured

**File:** `adverge/runner/prompt_quality.py`

<<<FILE:prompt_quality.py>>>

**The rubric.** Ten criteria, one point each, all-or-nothing per criterion: `header`, `phase`, `role`, `round`, `task`, `output`, `objections`, `bounds`, `quoting`, `unicode`. Structural counts run on the prompt with the quoted task removed, so a task containing `PHASE: CRITIQUE` cannot masquerade as a second phase line.

**The quoting rule it found.** The first rubric run failed the injection case, and the fix was in the prompts rather than the rubric: the task is now quoted between `<<<TASK` and `TASK>>>`, and `strip_task_block()` removes that span before any structural count.

**File:** `adverge/runner/prompts.py`

<<<FILE:prompts.py>>>

**What is still empirical.** Whether a given harness writes *useful* objections with these prompts is not measurable without a model. `scripts/eval_prompts.py --agents … --harness …` runs that experiment and reports per-phase shape: a draft must be non-empty, a critique must be `NO_OBJECTIONS` or `OBJECTION:` lines, a revision must be non-empty. Without a configured harness it refuses with `harness_unavailable`, which is a result, not a failure.

**File:** `scripts/eval_prompts.py`

<<<FILE:eval_prompts.py>>>

---

## 319.8 The native path

Two native surfaces, one contract, and no shared build unit.

**File:** `native-gui/native_shell.py`

<<<FILE:native_shell.py>>>

**File:** `native-gui/window/Cargo.toml`

<<<FILE:window_cargo>>>

**File:** `native-gui/window/src/main.rs`

<<<FILE:window_main>>>

**File:** `native-gui/window/tauri.conf.json`

<<<FILE:window_conf>>>

**File:** `scripts/native_deps.sh`

<<<FILE:native_deps>>>

**Rules.**

1. **One contract, two renderers.** Both read `native-gui/nav_contract.tsv`, which is generated from `nav.js`. Neither re-declares the five destinations.
2. **The plan is testable without a display.** `layout_plan()` is pure; the window is built from it. A headless host gets `{"ok": false, "reason": "no_display"}`, not a traceback.
3. **Two crates, two needs.** `native-gui/src-tauri` is the parity core: zero dependencies, offline build, five tests. `native-gui/window` is the Tauri window: it needs crates.io and, on Linux, WebKit. Keeping them apart is what lets the core stay verifiable on a bare host.
4. **The build script never installs anything.** It checks `pkg-config`, prints the exact `apt-get` line for the operator, and exits `2` when the packages are absent.

---

## 319.9 Invariants

| ID | Sev | Statement |
|---|---|---|
| INV-5536 | H | A panel id has at most one module; a second registration is refused and reported, and no code path renders two modules into one container. |
| INV-5537 | H | Mounting a panel module is idempotent per container: re-selecting a panel never re-fetches, duplicates nodes, or re-registers listeners. |
| INV-5538 | H | Every module mount returns a disposer; `disposeAll()` runs them in reverse registration order and clears the mounted marker so a later mount is possible. |
| INV-5539 | H | A module that raises renders one error line inside its own container; the shell, the rail and every other panel continue to work. |
| INV-5540 | M | The AGENTS region lists workflow members (`expected: true`); the MATRIX editor lists the whole roster. An unconfigured cell is absent from AGENTS and present in MATRIX. |
| INV-5541 | M | A panel whose route fails states the route and renders no invented zero; with no API server both agent panels say so and the page stays alive. |
| INV-5542 | M | A non-member cell displays `not in run` (or `unconfigured`), never `withdrawn`; `withdrawn` is reserved for an operator decision. |
| INV-5543 | M | The region header carries a text separator between its noun and its count, and `pf-select` and the region tables are styled from theme tokens only. |
| INV-5544 | M | No new colour literal is introduced; the four density delta rules use `--pf-*` tokens exclusively. |
| INV-5545 | H | `index.html` carries 16 panel containers — the 14 of PART 316 plus `agents-view` and `matrix-config` — and §319.3.1 names both artefacts that move with the count. |
| INV-5546 | H | A registry entry must declare `command` or `command_env`; one that declares neither is refused at load with the entry named. |
| INV-5547 | H | An entry whose `command_env` is unset loads as declared-but-unavailable, reports `command_env_unset:<NAME>`, and is classified `h_no_command` on the harness axis rather than `h_127_binary_missing`. |
| INV-5548 | H | The prompt rubric is deterministic and total over the ten criteria, counts structure with the quoted task removed, and reports an oversized task through `bounds` rather than truncating it. |
| INV-5549 | M | A task is quoted between `<<<TASK` and `TASK>>>` in every phase prompt, so instruction-shaped task text cannot add a phase or output line to the structure. |
| INV-5550 | M | A prompt with no task text states `(no task text was supplied)`; a blank prompt is never sent. |
| INV-5551 | H | The native layout plan is derived from `nav_contract.tsv` only, refuses a contract without five destinations or with an unowned rail panel, and a host without a display receives a typed refusal. |
| INV-5552 | H | The parity core declares zero dependencies and builds offline; the Tauri window is a separate crate, and the build script names its two system packages and installs nothing itself. |

---

## 319.10 Checks

| Check | Asserts |
|---|---|
| CHK-790 | A second registration for one panel id is refused with `already_registered` |
| CHK-791 | A container mounts once; a second mount returns `already_mounted` and does not re-run the module |
| CHK-792 | An unregistered panel or missing container is refused, not silently rendered |
| CHK-793 | A throwing module leaves one error line and `disposeAll()` still drains what mounted |
| CHK-794 | `mountAll` mounts only containers present in the root and reports one result per module |
| CHK-795 | `agents-view` and `matrix-config` are registered and the matrix route carries `providers` |
| CHK-796 | A failing transport produces an `error` state in both panels |
| CHK-797 | A ready render calls the pure models (`regionModel`, `mount`) rather than building a second table |
| CHK-798 | `index.html` carries 16 panel containers and both new ids; `T-316-48/48b` pin them |
| CHK-799 | The four density delta rules are present and use only `--pf-*` tokens |
| CHK-800 | A registry entry with neither `command` nor `command_env` is refused and named |
| CHK-801 | `command_env` unset → `available: false`, reason `command_env_unset:<NAME>`, empty argv |
| CHK-802 | `command_env` set → the entry is runnable and the argv carries the command |
| CHK-803 | The shipped example declares all ten roster harnesses; only `muse` is unavailable without an environment variable |
| CHK-804 | The rubric passes all three phase prompts at 1.00 and reports per-criterion failures otherwise |
| CHK-805 | An empty task yields the explicit marker and still passes the rubric |
| CHK-806 | An instruction-shaped task adds no structural phase or output line; an oversized task fails `bounds` with its text intact |
| CHK-807 | Critique shapes are classified: `no_objections`, `objections`, `empty`, `malformed` |
| CHK-808 | The offline evaluator exits 0 over five tasks; the live probe refuses an unavailable harness with a typed error |
| CHK-809 | The native layout plan has five destinations, sixty panels and a rail per destination; a broken contract raises |
| CHK-810 | The native shell refuses a headless host with `no_display` and its CLI prints the plan with exit 0 |
| CHK-811 | The window crate depends only on tauri, reads the shared contract, and its config declares one window at the current version |

---

## 319.11 Tests

| Test | Asserts | Check |
|---|---|---|
| T-PNL-01 | Registration, duplicate refusal, empty id, non-function | CHK-790 |
| T-PNL-02 | Mount, idempotency, unregistered panel, missing container | CHK-791, CHK-792 |
| T-PNL-03 | A throwing module renders an error line and is marked mounted | CHK-793 |
| T-PNL-04 | `mountAll` count, disposers run, second dispose drains | CHK-794 |
| T-PNL-05 | Both panels register; their routes and ids are stable | CHK-795 |
| T-PNL-06 | A rejected transport produces an `error` state | CHK-796 |
| T-PNL-07 | A ready render reaches `regionModel`/`mount`/the editor and reports `ready` | CHK-797 |
| T-PNL-08 | `matrix-config` renders from exactly one route | CHK-797 |
| T-REG-01..03 | `command_env` unset/set, and refusal when neither is declared | CHK-800..802 |
| T-REG-04 | `h_no_command` is a harness-axis code; runnable/unknown harnesses produce no outcome | CHK-801 |
| T-REG-05 | The example declares ten harnesses and only `muse` is unavailable | CHK-803 |
| T-REG-06 | A JSON registry loads | CHK-800 |
| T-PQ-01..03 | The rubric passes every builder; the phase marker appears once; empty task states itself | CHK-804, CHK-805 |
| T-PQ-04..06 | Instruction-shaped task stays data; unicode survives; oversized fails `bounds` | CHK-806 |
| T-PQ-07..08 | The objection marker appears only in critique; a critic never reviews its own draft as a peer | CHK-804 |
| T-PQ-09..10 | Critique shapes and the live-run aggregator | CHK-807 |
| T-PQ-11..12 | The offline evaluator runs; the live probe refuses an unavailable harness | CHK-808 |
| T-NAT-09..10 | The layout plan: five destinations, sixty panels, rails, window facts | CHK-809 |
| T-NAT-11 | A broken contract raises with a message naming the defect | CHK-809 |
| T-NAT-12..13 | Headless refusal and the `--plan` CLI | CHK-810 |
| T-NAT-14..16 | The window crate, the build script, and the offline parity core | CHK-810 |

`test_panel_modules.js`

<<<FILE:test_panel_modules.js>>>

`test_registry.py`

<<<FILE:test_registry.py>>>

`test_prompt_quality.py`

<<<FILE:test_prompt_quality.py>>>

`test_native_shell.py`

<<<FILE:test_native_shell.py>>>

---

## 319.12 Files checklist

CREATE:

- `gui/frontend/panel-modules.js` — §319.1
- `gui/frontend/agents-panels.js` — §319.2
- `adverge/runner/prompt_quality.py` — §319.7
- `scripts/eval_prompts.py` — §319.7
- `native-gui/native_shell.py` — §319.8
- `native-gui/window/{Cargo.toml,src/main.rs,tauri.conf.json}` — §319.8
- `scripts/native_deps.sh` — §319.8
- `design/spec/audits/part319_refimpl/{test_panel_modules.js,test_registry.py,test_prompt_quality.py,test_native_shell.py}` — §319.11

EXTEND (additive, each pinned by a delta test):

- `gui/frontend/index.html` — two panel containers, two script tags
- `gui/frontend/shell.js` — the mount call inside `select()`
- `gui/frontend/panels.js` — `mountAll` at the end of `init()`
- `gui/frontend/density.css` — the region rules
- `adverge/agents/registry.py` — `command_env`, `available`, `unavailable_reason`
- `adverge/health/failure_codes.py` — `h_no_command`
- `adverge/runner/prompts.py` — task quoting, `strip_task_block`, critic/reviser roles
- `adverge/runner/engine.py` — `unavailable_outcome`
- `adverge/agents.yaml.example` — `devin` and `muse`
- `gui/backend/membership_routes.py` — `providers` in the matrix payload
- `design/spec/audits/part316_refimpl/test_shell.py` — the 16-container count
- `design/spec/audits/spec_lint_v992.py`, `conformance_v99.py` — the next-free cursor

SUPERSEDES (the authoritative copy moves to this Part):

- `adverge/health/failure_codes.py` (§317.3 copy), `gui/backend/membership_routes.py` (§317.9 copy), `gui/frontend/agents-region.js` and `matrix-editor.js` (§317.10 copies)
- `adverge/agents/registry.py`, `adverge/runner/prompts.py`, `adverge/runner/engine.py`, `adverge/agents.yaml.example` (§318 copies)

---

## 319.13 Reconciliation

1. **§318.13 item 1 (panel mount).** Closed: the registry, the two modules, the containers, the shell call and a rendered fixture. `panels.js` keeps its twelve stream panels unchanged.
2. **§318.13 item 2 (`muse`, `devin`).** Closed for `devin` with its documented command, and closed for `muse` by *not guessing*: `command_env` + `h_no_command` make the absence explicit, addressable and visible.
3. **§318.13 item 3 (prompt quality).** Closed for the structural half with a ten-criterion rubric and a five-task battery; the empirical half is one command away and refuses cleanly when no harness is configured. The claim is precise: structure is measured, usefulness is not.
4. **§318.13 item 4 (native binding).** Closed for the native path (Tk window + tested plan) and *narrowed* for Tauri: the crate is source-complete, depends only on tauri, reads the shared contract, and compiles where `libwebkit2gtk-4.1-dev` and `libgtk-3-dev` exist. This host has neither, and `scripts/native_deps.sh` says so with the exact command.
5. **Panel cardinality.** 14 → 16 containers; §319.3.1 names the test rows that move. The rail partition of §316.3.2 is unchanged: both ids already existed in it.
6. **FREEZE-1.** No predicate, threshold, weight, role binding or verification rule changes. The prompt edits are prompt text; `h_no_command` is a classification code on the harness axis; the engine's only change is to prefer that code over a fake `127`.

---

## 319.14 What is still open, stated exactly

1. **The Tauri window is not compiled here.** Two system development packages are missing. `scripts/native_deps.sh` checks for them, prints the install line, and builds when they appear; the crate itself is complete and points at the shared contract.
2. **Prompt usefulness is not measured on a live model.** The rubric measures structure; `eval_prompts.py --agents …` measures output shape on a real harness, and no harness is configured in this tree by default.
3. **`muse` remains operator-supplied.** That is a property of the specification, not a gap in the code: no invocation is defined for it anywhere.
4. **The Tk window is drawn, not styled to the web shell's fidelity.** It renders the same destinations, rail and status facts; pixel parity is a design decision for the native surface, not an unmet requirement of this Part.

---

## 319.15 Next free

After PART 319:

* **Next free PART:** 320
* **Next free invariant:** INV-5553
* **Next free check:** CHK-812

---

# END-SPEC ADDENDUM — PART 319

> **Next free after PART 319:** PART 320; INV-5553; CHK-812.
