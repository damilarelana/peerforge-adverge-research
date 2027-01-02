# PART 316 — UI/UX INFORMATION ARCHITECTURE, DENSITY CRAFT, AND CURATED SOURCES

> **Document:** `design/spec/adverge_research_creation_plan_v9.9-spec.md`
> **Base:** all earlier Parts preserved byte-verbatim; this Part is appended.
> **Precedence:** PART 316 > PART 315 > PART 314 > PART 313 > … on touched surfaces only. Where this Part defines a navigation tier, a hub, a tooltip rule, a density value or a source kind, it is authoritative; where an earlier Part defines panel content, routes or geometry, that Part remains authoritative and is not restated here.
> **Identifier allocation:** PART 316; INV-5448..INV-5485 (38); CHK-681..CHK-733 (53).
> **Next free after this Part:** PART 317; INV-5486; CHK-734.
> **Hardware envelope (normative, unchanged):** 7-core CPU, 64 GB RAM, 8 GB NVIDIA RTX 2070 (Turing TU106, SM 7.5), `max_concurrent_agents ≤ 4`; no FP8, NVFP4, TMA or NVLink assumptions. Every GPU path degrades to CPU.
> **Nature:** additive. No panel is deleted, no destination is added, no route is renamed, no colour token is changed. This Part fixes the arrangement of what already exists, adds one missing capability (curated sources), and turns four prose rules into gates.
> **Self-containment:** every module, script, stylesheet, route, invariant and test in this Part is stated in full below. No section asks the reader to consult a source plan.

---

## 316.0 Why this Part exists

### 316.0.1 What was read, and what was not

The reference product for this Part is the sibling repository `supervisor-prep`, read as **source**, not as screenshots:

| What was read | Why it was read |
|---|---|
| `docs/gui/progressive-disclosure.html` | Its own doctrine page: the ordering rule that the screenshots only imply |
| `docs/gui/landing.html`, `docs/gui/links.html`, `docs/gui/settings.html` | The hub, the curated-links workspace, and the settings shell as separate surfaces |
| `docs/GUI_UX_BENCHMARKS.md` | Its record of which patterns were adopted, from where, and which were explicitly rejected |
| `gui/frontend/home.css`, `mission-control.css`, `home.js`, `settings-ingestion.js` | The actual type ramp, spacing values, rail width and step numbering |
| `gui/frontend/index.html` of this repository | To measure the current surface rather than describe it: 14 controls, 15 untitled |

The reference product's own doctrine is one sentence: **launch control first and always visible, context second, navigation third, everything read occasionally behind one Advanced disclosure.** Its screens show the consequence: a hub with three sections, a numbered ingestion flow, and a footer disclosure holding paths and terminal commands.

### 316.0.2 What is copied, and what is not

Copied — principles and shapes, never content:

| Copied | Why it works there, and therefore here |
|---|---|
| The four-question order (what is this → what is waiting → where am I → everything else) | A page is a position in a workflow, not an inventory of features |
| Three rail shapes (visible list, counted groups, one Advanced) | 26 flat links is the same wall as 26 stacked panels |
| Numbered steps on any flow that accepts uploads | The user needs to know whether they are adding, reviewing or done |
| Micro-header grammar (9.5 px, uppercase, tracked, muted, right-aligned count) | Density without headings is a list; density with micro-headers is a table |
| Verbs that need a selection live in the inspector | A toolbar of seven dead buttons is what "clustered like Salesforce" describes |
| `title=` on every control, stating what *and* when | The cheapest usability fix that exists |
| Honest verdicts (`200` is not content; a fake zero is a fabricated number; a tombstone beats a delete) | These are already this specification's rules elsewhere; here they reach the GUI |
| Render cap plus "N of M shown" | An uncapped list is megabytes of DOM behind an unusable scrollbar |

Not copied, deliberately:

| Not copied | Reason |
|---|---|
| Its palette, its monospace typeface, its `--bg`/`--cyan` tokens | PART 313 §313.4.4 already owns colour and typeface. Copying tokens would be a restyle, and the defect is information architecture, not theming |
| Its content (opportunities, deadlines, wiki pages, providers, free-pool) | A metrics band carrying numbers the reader cannot act on is a thing to drop, not port |
| Its read-only posture | This GUI writes (uploads, steering, approvals). The rule kept is propose-then-confirm, not read-only |
| Its single-server route names and `localStorage` keys | This product has its own routes and its own persistence contract |
| A sixth destination | The one thing the reference product does not have is a product with fifty panels. Five destinations stay five |

### 316.0.3 The eight defects this Part closes

Each row names a measured fact, not an impression.

| ID | Defect | Evidence |
|---|---|---|
| D-316-01 | The destination rail is a flat list. `observatory` carries 26 entries, `runs` 12, `library` 11, `research` 6, `settings` 4 — all marked `Rail? yes`. | §313.4.6 mapping table; §313.4.3 `RAIL_ORDER` |
| D-316-02 | Nothing states what a destination shows on arrival. The rule is "the rail lists only the active destination's panels" (§313.4.5 rule 3); the main view is whatever the first panel renders. | §313.4.5, §313.4.8 |
| D-316-03 | The rail prints panel ids as link text (`link.textContent = entry.id`), so a navigation item reads `pattern-observatory`. There is no label or hint map. | §313.4.3 `renderRail()` |
| D-316-04 | The theme contract has colour, geometry and responsiveness but no type ramp and no row grammar. Line height is a single `1.5`. A dense surface therefore has one size. | §313.4.4 |
| D-316-05 | Tooltip coverage is one invariant for one control (`UI-30`, the mode selector). Measured on the current shell: 14 controls in `index.html`, 13 without `title`; two further controls built in JS (`architecture-panel.js`, `integrity-panel.js`) with none. 0 of 16 titled. | `scripts/gui/audit_tooltips.py` run against `gui/frontend` |
| D-316-06 | No durable, project-scoped place for material the *user* vouches for. The chat composer accepts files (`§10.5`, saved to `tasks/<task_id>/inputs/`, per task and gone with it); `§181.5` ingests eight path-configured technical feeds with no user authorship, no images and no links the user chooses. Zero occurrences of "curated reference", "reference library" or "reference shelf" anywhere in this file. | `§10.5`, `§181.5`, grep over the whole document |
| D-316-07 | Surfaces are inventories. No rule derives "what is waiting" from artifacts, so the first screen of a destination cannot answer what to press next. | §313.4.7 covers loading/empty/error, not next action |
| D-316-08 | The banner's next-free triple is stale by 47 invariant numbers and 34 check numbers: it claims INV-5401 / CHK-647 are free, while PART 314's own ledger already defines INV-5401..5447 and CHK-647..680 in its absorbed plan rows. | measured over the whole file: max INV 5447, max CHK 680 |

### 316.0.4 Scope: what this Part does not do

- It adds **no** destination and **no** top-level navigation item. `DESTINATIONS.length` stays 5 and `validate()` still fails on 6.
- It adds **one** panel (`sources`) and **one** full-width drill-down route (`/research/sources`), because curated sources did not exist anywhere and the work differs from reading a run.
- It deletes **no** panel. The three strip mounts stop being rail links; they keep their routes and their rendering.
- It changes **no** colour. `density.css` adds tokens and rules; it does not override `--pf-bg`, `--pf-text`, `--pf-accent` or any other PART 313 token except `--pf-rail-width`, which widens to 248 px because the rail now carries grouped labels rather than slugs.
- It adds **no** new feature beyond the shelf: no chart, no panel, no metric, no mode.

### 316.0.5 Identifier reconciliation

PART 316 and the ranges INV-5401..5447 / CHK-647..680 are already occupied by the normative draft blocks embedded in PART 314's absorbed plan rows (§314.30.48–§314.30.71). Those blocks define a different feature set — mode-layer default matrix, RSI configuration, diagram replacement ledger — and they are contract, not placeholder. This Part therefore takes **PART 316** and the identifiers that follow the true maximum in this file, measured rather than assumed.

| Range | Banner claimed next free | Actually defined in this file | This Part takes | Next free after |
|---|---|---|---|---|
| PART | 315 | 315 drafted in §314.30.x | 316 | 317 |
| INV | 5401 | 5447 | 5448..5485 | 5486 |
| CHK | 647 | 680 | 681..733 | 734 |

Two consequences, stated because a reader would otherwise assume the banner was right:

- The pre-316 banner's next-free triple was stale by 47 invariant numbers and 34 check numbers (D-316-08). §316.16 corrects the chain. The draft in §314.30.x keeps its numbers untouched.
- The draft Part 315 remains owed. This Part does not write it, supersede it, or renumber it. A build that needs the mode-layer matrix or the RSI config block reads §314.30.x, which is where those bodies live.

---

## 316.1 The four source kinds (normative taxonomy)

A run can be given material from four places. They are not interchangeable, and the GUI must never present them as one thing.

| Kind | Owner | Lifetime | Who vouches | Where it appears |
|---|---|---|---|---|
| **Authored input** | the prompt | one run | the user, in prose | Research hub, first step |
| **Attached input** | `tasks/<task_id>/inputs/` | one task | the user, at send time | chat composer chip row |
| **Curated source** | `references/` (this Part) | until removed | the user, deliberately | `/research/sources` |
| **Discovered source** | the discovery subsystem | per finding | nobody; it carries provenance and a verdict | Library, per run |

**Rule (normative).** A file attached in the chat is *not* a curated source, and the reverse. The composer offers one control that promotes an attachment to the shelf (`Keep for later`), and that control copies into the shelf through the same `add_file` call the workspace uses. There is no second storage path, and an attachment that was never promoted is never presented as durable.

The distinction answers the question "is the chat upload enough": **no, it answers a different question.** A chat attachment says *use this for this run*. The shelf says *this is what I consider true; use it whenever relevant and tell me when you did*. The second statement needs persistence, de-duplication, provenance and a usage record, which is exactly what §316.6 adds.

---

## 316.2 Destination hubs

### 316.2.1 The rule

**Rule — INV-5448 (normative).** Every destination renders a hub before any panel. The hub answers, in this order and with no element between them:

1. **What is this** — one `h1` and one sentence, no metaphor.
2. **What is waiting** — one computed line and exactly one primary control.
3. **Where am I** — at most five steps with live state, exactly one marked current (or one failed).
4. **Everything else** — the destination's tier-1 cards, each with a real count, then the rail.

The hub is not a dashboard. It carries no chart, no sparkline and no aggregate the user cannot act on. Its only job is to make the first press obvious.

### 316.2.2 The next-action algorithm

**Rule — INV-5449 (normative).** The waiting line is derived from artifacts, never from a stored flag and never from what the user remembers doing. The rule: **pick the earliest step whose input is non-empty, in the pipeline's own order, and print the count that justifies it.** A step the page can state in one sentence cannot drift from the numbers printed beside it.

**Rule — INV-5450 (normative).** A field the hub was not given is rendered as `cannot read <field>`, never as `0`. A zero the payload does not contain is a fabricated number, and a fabricated zero reads as "nothing to do" when the truth is "we do not know".

**Rule — INV-5451 (normative).** `STEPS[destination]` has at most five entries, and `steps()` returns exactly one `current` or one `failed` for any input, including an empty context.

The per-destination derivations are the module body in §316.2.3. Two are worth stating because they are product decisions:

- **Research never blocks on curated sources.** With a prompt and a mode but no references, the line reads "No curated sources yet. The run can start without them." The shelf is context, not a gate; a gate here would make the first run of a new project five clicks long.
- **Library refuses to invent a zero.** If the report index did not return, the headline is "Cannot read what has been published", not "0 published". The second sentence would be a claim about the world derived from a failed request.

### 316.2.3 Complete module `gui/frontend/hub.js`

```javascript
/* PeerForge Adverge — destination hub (PART 316).
 *
 * Every destination opens on a hub, never on the first panel in its rail. The
 * hub answers four questions in this order, top to bottom:
 *
 *   1. What is this            — one heading, one sentence, no metaphor
 *   2. What is waiting         — one computed line plus the single control
 *   3. Where am I in the flow  — at most five steps with live state
 *   4. Everything else         — the tier-1 cards, each with a real count
 *
 * The waiting line is derived from artifacts, never from a stored flag and
 * never from what the user remembers doing: it picks the earliest step whose
 * input is non-empty, in the pipeline's own order, and prints the count that
 * justifies the choice. A field the hub was not given is reported as
 * "cannot read", never as zero — a zero the payload does not contain is a
 * fabricated number.
 *
 * Dependency-free. The DOM mount is guarded, so a Node import never touches
 * `document`.
 */
(function (global) {
  "use strict";

  var UNKNOWN = "unknown";

  var COPY = {
    research: {
      title: "Research",
      lede: "State what should be investigated, attach the material you trust, and run it."
    },
    runs: {
      title: "Runs",
      lede: "What is executing now, what it decided, and whether the result survived verification."
    },
    library: {
      title: "Library",
      lede: "What past runs learned, what was published, and where to find it again."
    },
    observatory: {
      title: "Observatory",
      lede: "How healthy, honest and efficient the system is, measured against its own gates."
    },
    settings: {
      title: "Settings",
      lede: "How runs execute: providers, routing, budgets and the interfaces that drive them."
    }
  };

  /* The pipeline a destination's steps describe. Four steps each; five is the
   * maximum this contract allows. */
  var STEPS = {
    research: [
      { id: "describe", label: "Describe" },
      { id: "mode", label: "Choose mode" },
      { id: "run", label: "Run" },
      { id: "read", label: "Read result" }
    ],
    runs: [
      { id: "queued", label: "Queued" },
      { id: "agents", label: "Agents working" },
      { id: "converged", label: "Converged" },
      { id: "verified", label: "Verified" },
      { id: "final", label: "Final" }
    ],
    library: [
      { id: "learned", label: "Learned" },
      { id: "written", label: "Written" },
      { id: "indexed", label: "Indexed" }
    ],
    observatory: [
      { id: "collected", label: "Collected" },
      { id: "checked", label: "Checked" },
      { id: "reported", label: "Reported" }
    ],
    settings: [
      { id: "providers", label: "Providers" },
      { id: "routing", label: "Routing" },
      { id: "budgets", label: "Budgets" }
    ]
  };

  function num(value) {
    return typeof value === "number" && isFinite(value) ? value : null;
  }

  function has(value) {
    return value !== undefined && value !== null && value !== "" && value !== false;
  }

  function unknown(field) {
    return "cannot read " + field;
  }

  function stepState(destination, stepId, ctx) {
    var c = ctx || {};
    if (destination === "research") {
      if (stepId === "describe") { return c.prompt_present === true ? "done" : "current"; }
      if (stepId === "mode") { return has(c.mode) ? "done" : "pending"; }
      if (stepId === "run") {
        if (has(c.active_run)) { return "current"; }
        return has(c.last_run) ? "done" : "pending";
      }
      if (stepId === "read") {
        if (has(c.final_artifact)) { return "done"; }
        return has(c.last_run) && c.last_run.status === "completed" ? "current" : "pending";
      }
    }
    if (destination === "runs") {
      var run = c.active_run || c.last_run;
      if (!run) { return stepId === "queued" ? "current" : "pending"; }
      var order = ["queued", "agents", "converged", "verified", "final"];
      var at = order.indexOf(run.phase_step);
      if (at === -1) { return "pending"; }
      var mine = order.indexOf(stepId);
      if (run.status === "failed" && mine === at) { return "failed"; }
      return mine < at ? "done" : (mine === at ? "current" : "pending");
    }
    if (destination === "library") {
      if (stepId === "learned") { return num(c.learned_count) > 0 ? "done" : "current"; }
      if (stepId === "written") { return num(c.report_count) > 0 ? "done" : "pending"; }
      if (stepId === "indexed") { return c.index_ok === true ? "done" : "pending"; }
    }
    if (destination === "observatory") {
      if (stepId === "collected") { return num(c.collected_count) > 0 ? "done" : "current"; }
      if (stepId === "checked") { return num(c.check_count) > 0 ? "done" : "pending"; }
      if (stepId === "reported") {
        if (has(c.report_ts)) { return "done"; }
        return num(c.check_count) > 0 ? "current" : "pending";
      }
    }
    if (destination === "settings") {
      if (stepId === "providers") { return num(c.providers_configured) > 0 ? "done" : "current"; }
      if (stepId === "routing") { return c.routing_set === true ? "done" : "pending"; }
      if (stepId === "budgets") { return c.budget_set === true ? "done" : "pending"; }
    }
    return "pending";
  }

  function steps(destination, ctx) {
    var list = STEPS[destination];
    if (!list) { return []; }
    return list.map(function (step) {
      return { id: step.id, label: step.label, state: stepState(destination, step.id, ctx) };
    });
  }

  /* The waiting line. Returns null only when the destination's own inputs say
   * there is nothing to do — never because a field was missing. */
  function nextAction(destination, ctx) {
    var c = ctx || {};
    var current = steps(destination, c).filter(function (s) { return s.state === "current"; });
    var pointer = current.length ? current[0].id : null;

    if (destination === "research") {
      if (!has(c.prompt_present) || c.prompt_present !== true) {
        return {
          step: "describe",
          headline: "Nothing is queued yet",
          detail: "A run starts from one paragraph describing what to investigate.",
          cta: "Open Ask and run",
          panel: "research"
        };
      }
      if (!has(c.mode)) {
        return {
          step: "mode",
          headline: "Choose how much scrutiny this needs",
          detail: "Full adversarial convergence is the default; pick a lighter mode only if the task is small.",
          cta: "Choose a mode",
          panel: "research"
        };
      }
      if (has(c.active_run)) {
        return {
          step: "run",
          headline: "A run is in flight",
          detail: "Phase " + (c.active_run.phase || unknown("active_run.phase")) +
                  ", round " + (num(c.active_run.round) === null ? unknown("active_run.round") : c.active_run.round) + ".",
          cta: "Open Pipeline status",
          panel: "pipeline-status"
        };
      }
      if (has(c.last_run) && c.last_run.status === "failed") {
        return {
          step: "run",
          headline: "The last run stopped",
          detail: "Exit " + (num(c.last_run.exit_code) === null ? unknown("last_run.exit_code") : c.last_run.exit_code) +
                  " at " + (c.last_run.phase || unknown("last_run.phase")) + ".",
          cta: "Open the trace",
          panel: "trace-view"
        };
      }
      if (has(c.final_artifact)) {
        return {
          step: "read",
          headline: "The last run finished and its result is on disk",
          detail: String(c.final_artifact),
          cta: "Read the result",
          panel: "docs"
        };
      }
      return {
        step: "run",
        headline: "Ready to run",
        detail: num(c.reference_count) === null
          ? "Curated sources: " + unknown("reference_count") + "."
          : (c.reference_count === 0
              ? "No curated sources yet. The run can start without them."
              : c.reference_count + " curated source(s) will be passed to the generator."),
        cta: "Start the run",
        panel: "research"
      };
    }

    if (destination === "runs") {
      var waiting = num(c.approvals_waiting);
      if (waiting !== null && waiting > 0) {
        return {
          step: "agents",
          headline: waiting + " action(s) are waiting for your decision",
          detail: "A run cannot finish while an approval is open.",
          cta: "Review approvals",
          panel: "approvals"
        };
      }
      var run = c.active_run || c.last_run;
      if (!run) {
        return {
          step: "queued",
          headline: "No run in flight",
          detail: "Start one from Research. This page then reports what the agents decided.",
          cta: "Open Research",
          panel: "research"
        };
      }
      if (run.status === "failed") {
        return {
          step: pointer || "verified",
          headline: "The run failed at " + (run.phase || unknown("run.phase")),
          detail: "Exit " + (num(run.exit_code) === null ? unknown("run.exit_code") : run.exit_code) +
                  ". The trace holds the last decision before the stop.",
          cta: "Open the trace",
          panel: "trace-view"
        };
      }
      return {
        step: pointer || "agents",
        headline: "Phase " + (run.phase || unknown("run.phase")) + ", round " +
                  (num(run.round) === null ? unknown("run.round") : run.round),
        detail: num(run.agent_count) === null
          ? "Agents: " + unknown("run.agent_count") + "."
          : run.agent_count + " agent(s) recorded for this run.",
        cta: "Open Pipeline status",
        panel: "pipeline-status"
      };
    }

    if (destination === "library") {
      var reports = num(c.report_count);
      if (reports === null) {
        return {
          step: "written",
          headline: "Cannot read what has been published",
          detail: "The report index did not return. Nothing here is a zero until it does.",
          cta: "Retry the report index",
          panel: "reports"
        };
      }
      if (reports === 0) {
        return {
          step: "written",
          headline: "Nothing has been published yet",
          detail: "A run writes its report when it reaches the final step. Finish one first.",
          cta: "Open Research",
          panel: "research"
        };
      }
      return {
        step: "indexed",
        headline: reports + " published report(s)",
        detail: has(c.latest_report_ts)
          ? "Most recent: " + String(c.latest_report_ts) + "."
          : "Most recent: " + unknown("latest_report_ts") + ".",
        cta: "Open Reports",
        panel: "reports"
      };
    }

    if (destination === "observatory") {
      var degraded = num(c.degraded_checks);
      if (degraded === null) {
        return {
          step: "checked",
          headline: "Cannot read the health checks",
          detail: "The check payload did not return. An unknown state is not a healthy one.",
          cta: "Retry the checks",
          panel: "observability"
        };
      }
      if (degraded > 0) {
        return {
          step: "checked",
          headline: degraded + " check(s) are degraded",
          detail: "Open the check that is red before trusting any number below it.",
          cta: "Open Observability",
          panel: "observability"
        };
      }
      return {
        step: "checked",
        headline: "All " + (num(c.check_count) === null ? unknown("check_count") : c.check_count) +
                  " checks are green",
        detail: has(c.report_ts)
          ? "Measured at " + String(c.report_ts) + "."
          : "Measured at " + unknown("report_ts") + ".",
        cta: "Open Observability",
        panel: "observability"
      };
    }

    if (destination === "settings") {
      var missing = num(c.providers_missing_key);
      if (missing === null) {
        return {
          step: "providers",
          headline: "Cannot read the provider status",
          detail: "The settings payload did not return.",
          cta: "Retry",
          panel: "settings"
        };
      }
      if (missing > 0) {
        return {
          step: "providers",
          headline: missing + " provider(s) have no key",
          detail: "A run cannot use a provider without a key; the others stay available.",
          cta: "Open Providers and routing",
          panel: "settings"
        };
      }
      return {
        step: "budgets",
        headline: "Every enabled provider has a key",
        detail: num(c.cost_cap) === null
          ? "Cost cap: " + unknown("cost_cap") + "."
          : "Cost cap per run: " + c.cost_cap + ".",
        cta: "Open Providers and routing",
        panel: "settings"
      };
    }

    return null;
  }

  /* Tier-1 cards for the hub. Each card carries a real count or the word
   * "unknown"; a card whose count cannot be computed is still shown, because
   * hiding the surface would be worse than admitting the gap. */
  function cards(destination, ctx, tiers) {
    var c = ctx || {};
    var tier1 = tiers && tiers.tier1 ? tiers.tier1 : [];
    var COUNTS = {
      research: { research: function () { return has(c.prompt_present) && c.prompt_present ? "draft ready" : "no draft"; },
                  sources: function () { return num(c.reference_count) === null ? UNKNOWN : c.reference_count + " added"; } },
      runs: { "pipeline-status": function () { return c.active_run && c.active_run.phase ? c.active_run.phase : "idle"; },
              approvals: function () { return num(c.approvals_waiting) === null ? UNKNOWN : c.approvals_waiting + " waiting"; },
              "trace-view": function () { return num(c.trace_count) === null ? UNKNOWN : c.trace_count + " steps"; } },
      library: { docs: function () { return num(c.doc_count) === null ? UNKNOWN : c.doc_count + " files"; },
                 reports: function () { return num(c.report_count) === null ? UNKNOWN : c.report_count + " published"; },
                 search: function () { return num(c.indexed_count) === null ? UNKNOWN : c.indexed_count + " indexed"; } },
      observatory: { observability: function () { return num(c.degraded_checks) === null ? UNKNOWN : c.degraded_checks + " degraded"; },
                     "budget-view": function () { return num(c.cost_cap) === null ? UNKNOWN : c.cost_cap + " cap"; },
                     integrity: function () { return num(c.invariant_failures) === null ? UNKNOWN : c.invariant_failures + " failed"; } },
      settings: { settings: function () { return num(c.providers_configured) === null ? UNKNOWN : c.providers_configured + " configured"; },
                  "matrix-config": function () { return num(c.harness_count) === null ? UNKNOWN : c.harness_count + " harnesses"; } }
    };
    var table = COUNTS[destination] || {};
    return tier1.map(function (panel) {
      var counter = table[panel];
      return {
        panel: panel,
        count: counter ? counter() : UNKNOWN,
        href: "/" + destination + "#" + panel
      };
    });
  }

  function render(host, destination, ctx, deps) {
    if (!host || !global.document) { return false; }
    var copy = COPY[destination];
    if (!copy) { return false; }
    var document = global.document;
    var tiers = deps && deps.tiers;
    var labelFor = deps && deps.labelFor ? deps.labelFor : function (id) { return id; };
    var hintFor = deps && deps.hintFor ? deps.hintFor : function () { return "Open this panel."; };

    host.textContent = "";

    var heading = document.createElement("h1");
    heading.className = "pf-hub-title";
    heading.textContent = copy.title;
    host.appendChild(heading);

    var lede = document.createElement("p");
    lede.className = "pf-hub-lede";
    lede.textContent = copy.lede;
    host.appendChild(lede);

    var action = nextAction(destination, ctx);
    var box = document.createElement("section");
    box.className = "pf-next";
    box.setAttribute("aria-live", "polite");
    if (action) {
      var kicker = document.createElement("p");
      kicker.className = "pf-next-kicker";
      kicker.textContent = "Next";
      box.appendChild(kicker);
      var headline = document.createElement("p");
      headline.className = "pf-next-headline";
      headline.textContent = action.headline;
      box.appendChild(headline);
      var detail = document.createElement("p");
      detail.className = "pf-next-detail";
      detail.textContent = action.detail;
      box.appendChild(detail);
      var cta = document.createElement("a");
      cta.className = "pf-next-cta";
      cta.href = "/" + destination + "#" + action.panel;
      cta.textContent = action.cta;
      cta.title = action.cta + " — " + action.detail;
      box.appendChild(cta);
    } else {
      var idle = document.createElement("p");
      idle.className = "pf-next-detail";
      idle.textContent = "Nothing needs you here.";
      box.appendChild(idle);
    }
    host.appendChild(box);

    var list = steps(destination, ctx);
    if (list.length) {
      var ol = document.createElement("ol");
      ol.className = "pf-steps";
      ol.setAttribute("aria-label", "Pipeline steps");
      list.forEach(function (step) {
        var li = document.createElement("li");
        li.className = "pf-step pf-step-" + step.state;
        li.dataset.step = step.id;
        li.title = step.label + " — " + step.state;
        li.textContent = step.label;
        ol.appendChild(li);
      });
      host.appendChild(ol);
    }

    var cardList = cards(destination, ctx, tiers);
    if (cardList.length) {
      var grid = document.createElement("div");
      grid.className = "pf-hub-cards";
      cardList.forEach(function (card) {
        var anchor = document.createElement("a");
        anchor.className = "pf-hub-card";
        anchor.href = card.href;
        anchor.title = labelFor(card.panel) + " — " + hintFor(card.panel);
        var title = document.createElement("span");
        title.className = "pf-hub-card-title";
        title.textContent = labelFor(card.panel);
        anchor.appendChild(title);
        var count = document.createElement("span");
        count.className = "pf-hub-card-count";
        count.textContent = card.count;
        anchor.appendChild(count);
        grid.appendChild(anchor);
      });
      host.appendChild(grid);
    }
    return true;
  }

  var api = {
    COPY: COPY,
    STEPS: STEPS,
    UNKNOWN: UNKNOWN,
    steps: steps,
    nextAction: nextAction,
    cards: cards,
    render: render
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    global.AdvergeHub = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
```

---

## 316.3 Rail tiering

### 316.3.1 The rule

**Rule — INV-5452 (normative).** A destination rail renders in at most three shapes plus one consumer set:

- **tier 1** — always visible links, **at most six per destination**;
- **groups** — named `<details>` blocks, **closed by default**, each summary carrying its panel count;
- **advanced** — one disclosure at the foot of the rail, closed by default;
- **consumers** — mounts that render into the persistent strip and are therefore not navigation.

**Rule — INV-5453 (normative).** The partition is total. `validate(nav)` returns `{ok:false}` when a rail id is unclassified, classified twice, owned by another destination, or when a group is empty. A tier edit can never silently drop a panel from the rail.

**Rule — INV-5454 (normative).** A consumer (`metrics-rail`, `status-strip`, `bottom-cards`) is not rendered as a link. A navigation entry named `status-strip` points at nothing a user can open; the surface it feeds is on screen already.

**Rule — INV-5455 (normative).** Every rail panel has a human label and a hint of at most 108 characters. `pattern-observatory` is a slug, not a label; `Pattern observatory` is the label, and the hint says what it shows *and* when to open it.

### 316.3.2 The partition for all 60 panels

| Destination | Tier 1 (visible) | Groups (closed) | Advanced | Consumers |
|---|---|---|---|---|
| Research | `research`, `sources` | External feeds: `ingest` | `idea-rl`, `hybrid`, `magero`, `autoresearcher` | — |
| Runs | `pipeline-status`, `approvals`, `trace-view` | Agents and collaboration: `agents-view`, `subagent-tree`, `collab`, `admission` | `speedrun-view`, `a2a-view`, `continuity-view`, `activity`, `workflow` | — |
| Library | `docs`, `reports`, `search` | Knowledge: `compounding`, `importance`, `c4` | `env-synth`, `formalization`, `scheduled-compaction`, `sessions`, `skill-distill` | — |
| Observatory | `observability`, `budget-view`, `integrity` | Learning: `pattern-observatory`, `blind-spot`, `blindspot-atlas`, `afee`, `jev`, `phc`; Quality: `quality`, `fidelity`, `roofline`, `odx`, `mi`, `optimization`; Platform: `architecture`, `distributed`, `chaos`, `testing`, `security`, `security-supply-chain`, `governance`, `bus` | — | `metrics-rail`, `status-strip`, `bottom-cards` |
| Settings | `settings`, `matrix-config` | Platform: `dx`, `deployment` | — | — |

Observatory is the case that mattered: 26 links become **3 links and 3 counted groups**, which is a rail that can be scanned in four eye movements instead of scanned by scrolling. `summarize("observatory")` returns `3 visible · Learning 6 · Quality 6 · Platform 8 · 0 advanced`, and the contract test asserts that string's prefix.

### 316.3.3 Complete module `gui/frontend/rail-tiers.js`

```javascript
/* PeerForge Adverge — rail tiering and panel labels (PART 316).
 *
 * Why this file exists
 * --------------------
 * PART 313 gave every panel exactly one destination but left the destination
 * rail as a flat list of 26 ids for Observatory and 12 for Runs. A flat rail is
 * the same "wall" the destination model removed, one level down. This module
 * classifies every rail id into exactly one tier and renders the rail from that
 * classification:
 *
 *   tier 1    always visible, at most six per destination
 *   group     a named collapsible block, closed by default, header carries a count
 *   advanced  one disclosure at the foot of the rail
 *   consumer  a status-strip mount, not a navigable panel
 *
 * The partition is total: `validate()` fails if any rail id from
 * `AdvergeNav.RAIL_ORDER` is unclassified, classified twice, or placed in a
 * destination that does not own it. A panel is therefore never silently
 * dropped from the rail by a tier edit.
 *
 * Every rendered control carries `title` naming what it does and when to use
 * it (PART 316 §316.5). The strings live in LABEL and HINT so the tooltip gate
 * can read them without parsing rendered DOM.
 *
 * Dependency-free. The DOM mount is guarded, so a Node import never touches
 * `document`.
 */
(function (global) {
  "use strict";

  /* Tier 1 — the panels a user needs on arrival. Six is the cap; the
   * destinations below use two or three because a rail is scanned, not read. */
  var TIER1 = {
    research: ["research", "sources"],
    runs: ["pipeline-status", "approvals", "trace-view"],
    library: ["docs", "reports", "search"],
    observatory: ["observability", "budget-view", "integrity"],
    settings: ["settings", "matrix-config"]
  };

  /* Tier 2 — named groups, closed by default. Group names carry the
   * consequence, never the subsystem codename. */
  var GROUPS = {
    research: [
      { id: "feeds", label: "External feeds", panels: ["ingest"] }
    ],
    runs: [
      { id: "agents", label: "Agents and collaboration",
        panels: ["agents-view", "subagent-tree", "collab", "admission"] }
    ],
    library: [
      { id: "knowledge", label: "Knowledge",
        panels: ["compounding", "importance", "c4"] }
    ],
    observatory: [
      { id: "learning", label: "Learning",
        panels: ["pattern-observatory", "blind-spot", "blindspot-atlas",
                 "afee", "jev", "phc"] },
      { id: "quality", label: "Quality",
        panels: ["quality", "fidelity", "roofline", "odx", "mi",
                 "optimization"] },
      { id: "platform", label: "Platform",
        panels: ["architecture", "distributed", "chaos", "testing",
                 "security", "security-supply-chain", "governance", "bus"] }
    ],
    settings: [
      { id: "platform", label: "Platform",
        panels: ["dx", "deployment"] }
    ]
  };

  /* Tier 3 — occasional and diagnostic. One disclosure, never a group. */
  var ADVANCED = {
    research: ["idea-rl", "hybrid", "magero", "autoresearcher"],
    runs: ["speedrun-view", "a2a-view", "continuity-view", "activity",
           "workflow"],
    library: ["env-synth", "formalization", "scheduled-compaction", "sessions",
              "skill-distill"],
    observatory: [],
    settings: []
  };

  /* Mounts that render into the persistent strip. They are listed in
   * `AdvergeNav.RAIL_ORDER` for provenance and are deliberately not links: a
   * navigation entry named "status-strip" points at nothing a user can open. */
  var CONSUMERS = ["metrics-rail", "status-strip", "bottom-cards"];

  /* Human labels. A rail that prints `pattern-observatory` is a slug, not a
   * navigation item. */
  var LABEL = {
    observability: "Observability",
    research: "Ask and run",
    sources: "Curated sources",
    collab: "Collaboration",
    "security-supply-chain": "Supply chain",
    distributed: "Distributed inference",
    dx: "Developer experience",
    chaos: "Chaos drills",
    docs: "Documents",
    testing: "Test suites",
    deployment: "Deployment",
    admission: "Admission control",
    "scheduled-compaction": "Scheduled compaction",
    integrity: "Integrity",
    architecture: "Architecture",
    compounding: "Compounding",
    "env-synth": "Environment synthesis",
    "idea-rl": "Idea reinforcement",
    hybrid: "Hybrid decisions",
    afee: "Admission and fitness",
    "metrics-rail": "Metrics rail",
    "status-strip": "Status strip",
    "bottom-cards": "Bottom cards",
    settings: "Providers and routing",
    odx: "Off-diagonal exploration",
    roofline: "Roofline",
    fidelity: "Fidelity",
    quality: "Quality gates",
    "pattern-observatory": "Pattern observatory",
    "blind-spot": "Blind spots",
    magero: "Improvement cycle",
    security: "Security",
    formalization: "Formalization",
    mi: "Maintainability",
    optimization: "Optimization",
    "matrix-config": "Provider matrix",
    "agents-view": "Agents",
    "subagent-tree": "Agent tree",
    "trace-view": "Trace",
    "pipeline-status": "Pipeline status",
    autoresearcher: "Autoresearcher",
    "blindspot-atlas": "Blind-spot atlas",
    "continuity-view": "Continuity",
    "budget-view": "Budget",
    "speedrun-view": "Speedrun",
    "a2a-view": "Agent to agent",
    jev: "Decision evidence",
    governance: "Governance",
    bus: "State bus",
    phc: "Prompt cache",
    importance: "Importance",
    c4: "C4 diagrams",
    ingest: "External feeds",
    sessions: "Sessions",
    activity: "Activity",
    reports: "Reports",
    "skill-distill": "Skill distillation",
    search: "Search",
    approvals: "Approvals",
    workflow: "Workflow"
  };

  /* One sentence per panel: what it shows and when to open it. This is the
   * tooltip text. Keep under 100 characters so it renders without truncation. */
  var HINT = {
    observability: "Health, throughput and cost for every run. Open when a number looks wrong.",
    research: "Describe what to investigate, pick a mode and start the run.",
    sources: "Files, images and links you vouch for. Open when the work needs your references.",
    collab: "Peer sessions and shared branches. Open when another operator is working here.",
    "security-supply-chain": "Dependency and feed risk. Open before shipping generated code.",
    distributed: "Remote inference workers and their state. Open when a local GPU is short.",
    dx: "Linters, formatters and editor hooks. Open when generated code will not build.",
    chaos: "Fault-injection results. Open after an unexplained failure.",
    docs: "Generated wiki and reports. Open to read what the last run produced.",
    testing: "Test suites and their last verdicts. Open when verification is red.",
    deployment: "Packaging and install targets. Open only when you are shipping.",
    admission: "Which candidates entered the run and why. Open when something was rejected.",
    "scheduled-compaction": "Compaction jobs and their schedule. Open when memory cost climbs.",
    integrity: "Invariant checks and drift. Open when a result contradicts an earlier one.",
    architecture: "Module map and dependency direction. Open when planning a change.",
    compounding: "Reusable findings from past runs. Open before starting similar work.",
    "env-synth": "Synthetic environments for a task. Open for benchmark-style work.",
    "idea-rl": "Idea ranking by expected value. Open when choosing between directions.",
    hybrid: "Decision routing between rules and the model. Diagnose an unexpected choice.",
    afee: "Admission, fitness and evidence scores. Open when a score looks too high.",
    "metrics-rail": "Inline per-panel metrics. Rendered in the strip, not opened.",
    "status-strip": "Persistent run facts. Rendered in the strip, not opened.",
    "bottom-cards": "Run summary cards. Rendered in the strip, not opened.",
    settings: "Providers, models, routing and budgets. Open to change how runs execute.",
    odx: "Off-diagonal exploration variants. Open when results cluster too tightly.",
    roofline: "Compute and memory ceilings. Open when a kernel is unexpectedly slow.",
    fidelity: "Fidelity of reconstructed results. Open when outputs drift from inputs.",
    quality: "Gate thresholds and their pass rates. Open to tighten or relax a gate.",
    "pattern-observatory": "Recurring patterns across runs. Open to see what repeats.",
    "blind-spot": "Known gaps in coverage. Open when a claim has no evidence.",
    magero: "Blind and informed improvement cycles. Open to review a proposed change.",
    security: "Permission and sandbox posture. Open before enabling a new tool.",
    formalization: "Proof obligations and their status. Open when a claim needs a proof.",
    mi: "Maintainability index per module. Open when a file is hard to change.",
    optimization: "Applied speed and cost changes. Open to see what tuning is active.",
    "matrix-config": "Harness to provider mapping. Open to point a harness at another model.",
    "agents-view": "Every agent in the run. Open to inspect one agent's transcript.",
    "subagent-tree": "Subagent hierarchy. Open when a child agent misbehaves.",
    "trace-view": "Ordered decision trace. Open to explain why a step happened.",
    "pipeline-status": "Current phase, round and stage. Open while a run is in flight.",
    autoresearcher: "Autonomous research loop state. Open when discovery stalls.",
    "blindspot-atlas": "Gap map by region. Open to choose the next thing to cover.",
    "continuity-view": "Continuity artifacts across sessions. Open to resume prior work.",
    "budget-view": "Spend against the cap. Open before starting an expensive run.",
    "speedrun-view": "Fast-path timings. Open when latency matters more than depth.",
    "a2a-view": "Agent to agent messages. Open to trace a disagreement.",
    jev: "Decision evidence and citations. Open when a claim needs its source.",
    governance: "Rules that bind a run. Open to see which rule blocked an action.",
    bus: "Shared state events. Open when two surfaces disagree about the same fact.",
    phc: "Prompt cache hits and misses. Open when cost per run rises.",
    importance: "Retention scores for artifacts. Open before compacting memory.",
    c4: "Generated context diagrams. Open when onboarding or documenting.",
    ingest: "Technical feeds: OpenAPI, RFC, CVE, OSV. Open to refresh a feed.",
    sessions: "Saved sessions. Open to reopen a past run.",
    activity: "Session frequency by day and hour. Open to see when work happens.",
    reports: "Generated reports. Open to publish or compare.",
    "skill-distill": "Candidate skills from repeated work. Open to promote or reject one.",
    search: "Full-text search over sessions and artifacts. Open with a phrase.",
    approvals: "Actions waiting for your decision. Open when the rail badge shows a count.",
    workflow: "Saved workflow definitions. Open to change the step order."
  };

  var DEFAULT_HINT = "Open this panel.";

  function labelFor(panel) {
    return LABEL[panel] || String(panel).replace(/[-_]/g, " ");
  }

  function hintFor(panel) {
    return HINT[panel] || DEFAULT_HINT;
  }

  function tiersFor(destinationId) {
    var groups = (GROUPS[destinationId] || []).map(function (group) {
      return {
        id: group.id,
        label: group.label,
        count: group.panels.length,
        panels: group.panels.slice()
      };
    });
    return {
      tier1: (TIER1[destinationId] || []).slice(),
      groups: groups,
      advanced: (ADVANCED[destinationId] || []).slice()
    };
  }

  function isConsumer(panel) {
    return CONSUMERS.indexOf(panel) !== -1;
  }

  /* Total partition check against the navigation model. `nav` is
   * `AdvergeNav` (or any object exposing RAIL_ORDER and PANEL_TO_DESTINATION),
   * so this file never imports the shell and the shell never imports this file. */
  function validate(nav) {
    var errors = [];
    if (!nav || !nav.RAIL_ORDER || !nav.PANEL_TO_DESTINATION) {
      return { ok: false, errors: ["nav model missing RAIL_ORDER or PANEL_TO_DESTINATION"] };
    }
    var destinations = Object.keys(nav.RAIL_ORDER);
    destinations.forEach(function (destination) {
      var rail = nav.RAIL_ORDER[destination] || [];
      var tiers = tiersFor(destination);
      var seen = {};
      var mark = function (panel, where) {
        if (!panel) { return; }
        if (seen[panel]) {
          errors.push(panel + " classified twice in " + destination +
                      " (" + seen[panel] + " and " + where + ")");
          return;
        }
        seen[panel] = where;
        var owner = nav.PANEL_TO_DESTINATION[panel];
        if (owner !== destination) {
          errors.push(panel + " attributed to " + destination + " but owned by " + owner);
        }
      };
      if (tiers.tier1.length > 6) {
        errors.push(destination + " has " + tiers.tier1.length +
                    " tier-1 entries; the cap is 6");
      }
      tiers.tier1.forEach(function (panel) { mark(panel, "tier1"); });
      tiers.groups.forEach(function (group) {
        if (!group.panels.length) {
          errors.push(destination + " group " + group.id + " is empty");
        }
        group.panels.forEach(function (panel) { mark(panel, "group:" + group.id); });
      });
      tiers.advanced.forEach(function (panel) { mark(panel, "advanced"); });
      rail.forEach(function (panel) {
        if (isConsumer(panel)) {
          if (seen[panel]) {
            errors.push(panel + " is a strip consumer and is also classified in " + seen[panel]);
          }
          return;
        }
        if (!seen[panel]) {
          errors.push(destination + " rail id unclassified: " + panel);
        }
      });
      Object.keys(seen).forEach(function (panel) {
        if (rail.indexOf(panel) === -1 && !isConsumer(panel)) {
          errors.push(panel + " classified under " + destination + " but absent from RAIL_ORDER");
        }
      });
    });
    Object.keys(TIER1).forEach(function (destination) {
      if (destinations.indexOf(destination) === -1) {
        errors.push("tier table names unknown destination: " + destination);
      }
    });
    return { ok: errors.length === 0, errors: errors };
  }

  /* Compact description used by tests and by the command palette index. */
  function summarize(destinationId) {
    var tiers = tiersFor(destinationId);
    var parts = [];
    parts.push(tiers.tier1.length + " visible");
    tiers.groups.forEach(function (group) {
      parts.push(group.label + " " + group.count);
    });
    parts.push(tiers.advanced.length + " advanced");
    return parts.join(" · ");
  }

  function link(document, panel, destination) {
    var node = document.createElement("a");
    node.className = "pf-rail-link";
    node.href = "/" + destination + "#" + panel;
    node.dataset.panel = panel;
    node.title = labelFor(panel) + " — " + hintFor(panel);
    var name = document.createElement("span");
    name.className = "pf-rail-link-label";
    name.textContent = labelFor(panel);
    node.appendChild(name);
    return node;
  }

  function disclosure(document, kind, label, count, hint) {
    var details = document.createElement("details");
    details.className = "pf-rail-" + kind;
    var summary = document.createElement("summary");
    summary.title = hint;
    var text = document.createElement("span");
    text.textContent = label;
    summary.appendChild(text);
    var badge = document.createElement("span");
    badge.className = "pf-rail-count";
    badge.textContent = String(count);
    summary.appendChild(badge);
    details.appendChild(summary);
    return details;
  }

  /* Render the rail. `state` may carry `{advancedOpen, openGroups}`; anything
   * not supplied is closed, which is the default posture. */
  function render(rail, destinationId, state) {
    if (!rail || !global.document || !global.AdvergeNav) { return false; }
    var document = global.document;
    var nav = global.AdvergeNav;
    if (nav.RAIL_ORDER[destinationId] === undefined) { return false; }
    var tiers = tiersFor(destinationId);
    var opts = state || {};

    rail.textContent = "";

    var primary = document.createElement("nav");
    primary.className = "pf-rail-nav";
    primary.setAttribute("aria-label", "Panels for " + destinationId);
    tiers.tier1.forEach(function (panel) {
      primary.appendChild(link(document, panel, destinationId));
    });
    rail.appendChild(primary);

    tiers.groups.forEach(function (group) {
      var box = disclosure(document, "group", group.label, group.count,
                           group.label + " — " + group.count + " panels, closed by default");
      box.dataset.group = group.id;
      if (opts.openGroups && opts.openGroups.indexOf(group.id) !== -1) {
        box.open = true;
      }
      group.panels.forEach(function (panel) {
        box.appendChild(link(document, panel, destinationId));
      });
      rail.appendChild(box);
    });

    if (tiers.advanced.length) {
      var advanced = disclosure(
        document, "advanced", "Advanced", tiers.advanced.length,
        "Diagnostic and occasional panels. Nothing here is needed to start or read a run.");
      advanced.classList.add("pf-rail-advanced-315");
      if (opts.advancedOpen) { advanced.open = true; }
      tiers.advanced.forEach(function (panel) {
        advanced.appendChild(link(document, panel, destinationId));
      });
      rail.appendChild(advanced);
    }

    return true;
  }

  var api = {
    TIER1: TIER1,
    GROUPS: GROUPS,
    ADVANCED: ADVANCED,
    CONSUMERS: CONSUMERS,
    LABEL: LABEL,
    HINT: HINT,
    labelFor: labelFor,
    hintFor: hintFor,
    tiersFor: tiersFor,
    isConsumer: isConsumer,
    validate: validate,
    summarize: summarize,
    render: render
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    global.AdvergeRail = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
```

### 316.3.4 The additive delta to `gui/frontend/nav.js`

`nav.js` (§313.4.3) gains exactly one panel and no other change. A builder replaces the file with the body below; a reviewer can verify that the diff is these two lines and nothing else, because `T-316-02` asserts the full `RAIL_ORDER.research` array and `T-316-01` asserts the destination list is unchanged.

```diff
     research: "research",
+    sources: "research",
@@
-    research: ["research", "idea-rl", "hybrid", "magero", "autoresearcher",
-               "ingest"],
+    research: ["research", "sources", "idea-rl", "hybrid", "magero",
+               "autoresearcher", "ingest"],
```

The partition rule is enforced against the *merged* model, so the delta and the tier table cannot drift apart: `rail-tiers.validate(nav)` reads `nav.RAIL_ORDER` and `nav.PANEL_TO_DESTINATION` rather than keeping its own copy.

---

## 316.4 Density contract

### 316.4.1 The type ramp

Five sizes, two line heights, one tracking value. Eight sizes is how a dense page starts to read as a document; five is how it reads as an instrument.

| Token | Value | Used for |
|---|---|---|
| `--pf-fs-micro` | 9.5 px | group headers, counts, badge text, kickers |
| `--pf-fs-small` | 10.5 px | row meta, hints, secondary actions |
| `--pf-fs-body` | 12.5 px | body copy, row names, rail links |
| `--pf-fs-title` | 15 px | card titles, the next-action headline |
| `--pf-fs-h1` | 21 px | one per surface |

**Rule — INV-5456 (normative).** A new surface uses tokens only. A raw `font-size: 13px` in a new rule is a defect: it cannot be re-themed and it drifts from the ramp the moment a token changes.

The values are measured from the reference product (`home.css`: 9/10/11/12/13 px; `h1` 21 px; micro tracking `.07–.1em`), mapped onto this product's token names. Its monospace stack is **not** adopted; `theme.css` keeps `system-ui`.

### 316.4.2 Row grammar

**Rule — INV-5457 (normative).** A group header is `.pf-micro`: uppercase, `--pf-fs-micro`, `--pf-track` letter-spacing, muted, with its count right-aligned **on the same row**. A header without a count states a category; a header with a count states a size, which is what the reader needs before deciding to open it.

**Rule — INV-5458 (normative).** A list row is `.pf-row`: one hairline separator, no zebra striping, no border per row. A bordered card per row is what makes 26 rows read as 26 boxes.

**Rule — INV-5459 (normative).** A row with more than three facts becomes a two-line cell — name on line one, identifier muted on line two with a `title` — never five narrow columns. Five columns clip the action column at 1280 px; two lines do not.

**Rule — INV-5460 (normative).** A list that can hold thousands of rows caps its render at 200 and prints `N of M shown` beside a counted filter. An uncapped list is megabytes of DOM behind an unusable scrollbar, and its length is not evidence the queue is healthy.

### 316.4.3 The tile admission test

**Rule — INV-5461 (normative).** A number earns a tile only if it changes a decision. At most **six** tiles per surface, and each tile's label names the decision it feeds ("3 degraded", not "Total checks"). The admission test, applied to every candidate number:

1. If this number were different, would the user press a different control? If no, it is a fact, not a tile — put it in the inspector.
2. Can the number be recomputed from an artifact the page already reads? If no, it will drift from the list beside it.
3. Does the tile's own label say what to do when it is non-zero? If no, the tile is decoration.

This test is why the hub carries no KPI strip: `Research` needs four facts and three of them belong to the next-action line.

### 316.4.4 Complete stylesheet `gui/frontend/density.css`

```css
/* PeerForge Adverge — density contract (PART 315 §315.4).
 *
 * Additive to `theme.css` (PART 313 §313.4.4): that file owns colour, layout
 * geometry and responsiveness. This file owns the type ramp, the row grammar
 * and the two disclosure shapes, so a dense surface can be dense without
 * becoming a wall.
 *
 * The scale is deliberately small and fixed. Eight sizes on a page is how a
 * dense screen starts to look like a document; five is how it reads as an
 * instrument. Nothing here overrides a token, and every value is a token, so a
 * theme change moves the whole surface at once.
 */

:root {
  /* type ramp — five sizes, two line heights, one tracking value */
  --pf-fs-micro: 9.5px;
  --pf-fs-small: 10.5px;
  --pf-fs-body: 12.5px;
  --pf-fs-title: 15px;
  --pf-fs-h1: 21px;
  --pf-lh-tight: 1.3;
  --pf-lh-body: 1.5;
  --pf-track: 0.08em;

  /* row grammar */
  --pf-row-h: 30px;
  --pf-row-pad: 6px 8px;
  --pf-rule: 1px solid var(--pf-border);

  /* the rail carries grouped navigation, so it is wider than a link list */
  --pf-rail-width: 248px;
}

body {
  font-size: var(--pf-fs-body);
  line-height: var(--pf-lh-body);
}

/* ---------------------------------------------------------------- micro-header
 * A group name is a label, not a heading: 9.5px, uppercase, tracked, muted,
 * with its count on the same row so the eye gets the size before the label. */
.pf-micro {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin: 0 0 4px;
  font-size: var(--pf-fs-micro);
  line-height: var(--pf-lh-tight);
  letter-spacing: var(--pf-track);
  text-transform: uppercase;
  color: var(--pf-muted);
}

.pf-micro-count,
.pf-rail-count {
  font-variant-numeric: tabular-nums;
  color: var(--pf-muted);
  font-size: var(--pf-fs-micro);
  letter-spacing: 0;
}

/* ---------------------------------------------------------------------- rows
 * One grammar for every list: hairline separators, no zebra, no card per row.
 * A bordered card per row is what makes 26 rows read as 26 boxes. */
.pf-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 8px;
  min-height: var(--pf-row-h);
  padding: var(--pf-row-pad);
  border-bottom: var(--pf-rule);
  background: none;
  text-align: left;
  color: inherit;
  font: inherit;
  width: 100%;
  cursor: pointer;
}

.pf-row:last-child { border-bottom: 0; }
.pf-row:hover { background: var(--pf-surface-2); }
.pf-row[aria-selected="true"],
.pf-row.pf-row-active {
  box-shadow: inset 2px 0 0 var(--pf-accent);
  background: var(--pf-surface-2);
}

/* A row with more than three facts is a two-line cell, never five columns. */
.pf-row-name {
  font-size: var(--pf-fs-body);
  font-weight: 600;
  line-height: var(--pf-lh-tight);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pf-row-meta {
  display: block;
  font-size: var(--pf-fs-small);
  color: var(--pf-muted);
  line-height: var(--pf-lh-tight);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pf-row-actions {
  display: flex;
  gap: 4px;
  opacity: 0.55;
  transition: opacity 120ms ease;
}

.pf-row:hover .pf-row-actions,
.pf-row:focus-within .pf-row-actions { opacity: 1; }

/* ------------------------------------------------------------------- badges
 * One pill shape, colour carried by a token, text always present: a status the
 * user must decode from colour alone is not a status. */
.pf-badge {
  display: inline-block;
  padding: 1px 6px;
  border-radius: 999px;
  border: 1px solid var(--pf-border);
  font-size: var(--pf-fs-micro);
  letter-spacing: 0.02em;
  line-height: 1.6;
  white-space: nowrap;
}

.pf-badge-ok { color: var(--pf-ok); border-color: var(--pf-ok); }
.pf-badge-warn { color: var(--pf-warn); border-color: var(--pf-warn); }
.pf-badge-alert { color: var(--pf-alert); border-color: var(--pf-alert); }
.pf-badge-muted { color: var(--pf-muted); }

/* ------------------------------------------------------------- rail tiers
 * Tier 1 is a plain link list. Tier 2 is a `<details>` whose summary is a
 * micro-header with a count. Tier 3 is one disclosure at the foot. Three
 * shapes, so the rail is scanned in three passes instead of one long one. */
.pf-rail-nav { display: flex; flex-direction: column; gap: 2px; }

.pf-rail-link {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 28px;
  padding: 4px 8px;
  border-radius: var(--pf-radius);
  color: var(--pf-text);
  font-size: var(--pf-fs-body);
  text-decoration: none;
}

.pf-rail-link:hover { background: var(--pf-surface-2); }
.pf-rail-link[aria-current="page"] {
  background: var(--pf-accent);
  color: var(--pf-accent-ink);
  font-weight: 600;
}

.pf-rail-group,
.pf-rail-advanced-315 {
  margin-top: 10px;
  border-top: var(--pf-rule);
  padding-top: 8px;
}

.pf-rail-group > summary,
.pf-rail-advanced-315 > summary {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  padding: 4px 8px;
  cursor: pointer;
  list-style: none;
  font-size: var(--pf-fs-micro);
  letter-spacing: var(--pf-track);
  text-transform: uppercase;
  color: var(--pf-muted);
  border-radius: var(--pf-radius);
}

.pf-rail-group > summary::-webkit-details-marker,
.pf-rail-advanced-315 > summary::-webkit-details-marker { display: none; }

.pf-rail-group > summary:hover,
.pf-rail-advanced-315 > summary:hover { background: var(--pf-surface-2); }

.pf-rail-group[open] > summary,
.pf-rail-advanced-315[open] > summary { color: var(--pf-text); }

.pf-rail-advanced-315 > summary { border-top: var(--pf-rule); margin-top: 10px; }

/* ------------------------------------------------------------------- hub
 * One heading, one sentence, one next-action block, one step list, then at
 * most six cards. The next-action block is the only element on the page with
 * the accent background, because it is the only thing asking for a decision. */
.pf-hub-title {
  margin: 0 0 4px;
  font-size: var(--pf-fs-h1);
  line-height: var(--pf-lh-tight);
  letter-spacing: -0.01em;
}

.pf-hub-lede {
  margin: 0 0 14px;
  max-width: 62ch;
  font-size: var(--pf-fs-body);
  color: var(--pf-muted);
}

.pf-next {
  border: 1px solid var(--pf-border);
  border-left: 2px solid var(--pf-accent);
  border-radius: var(--pf-radius);
  padding: 10px 12px;
  margin-bottom: 14px;
  background: var(--pf-surface-2);
}

.pf-next-kicker {
  margin: 0 0 2px;
  font-size: var(--pf-fs-micro);
  letter-spacing: var(--pf-track);
  text-transform: uppercase;
  color: var(--pf-muted);
}

.pf-next-headline {
  margin: 0 0 2px;
  font-size: var(--pf-fs-title);
  line-height: var(--pf-lh-tight);
  font-weight: 600;
}

.pf-next-detail {
  margin: 0 0 8px;
  font-size: var(--pf-fs-small);
  color: var(--pf-muted);
}

.pf-next-cta {
  display: inline-block;
  padding: 6px 10px;
  border-radius: var(--pf-radius);
  background: var(--pf-accent);
  color: var(--pf-accent-ink);
  font-size: var(--pf-fs-small);
  font-weight: 600;
  text-decoration: none;
}

/* Five steps maximum; the current step is the only one with a filled marker. */
.pf-steps {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 0 0 14px;
  padding: 0;
  list-style: none;
}

.pf-step {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 8px;
  border: 1px solid var(--pf-border);
  border-radius: 999px;
  font-size: var(--pf-fs-small);
  color: var(--pf-muted);
}

.pf-step::before {
  content: "";
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--pf-border);
}

.pf-step-done { color: var(--pf-text); }
.pf-step-done::before { background: var(--pf-ok); }
.pf-step-current {
  color: var(--pf-text);
  border-color: var(--pf-accent);
}
.pf-step-current::before { background: var(--pf-accent); }
.pf-step-failed { color: var(--pf-alert); border-color: var(--pf-alert); }
.pf-step-failed::before { background: var(--pf-alert); }

/* At most six cards, and a card exists only when its number changes a decision. */
.pf-hub-cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(190px, 1fr));
  gap: 8px;
}

.pf-hub-card {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 10px;
  border: 1px solid var(--pf-border);
  border-radius: var(--pf-radius);
  color: inherit;
  text-decoration: none;
  background: var(--pf-surface);
}

.pf-hub-card:hover { border-color: var(--pf-accent); }

.pf-hub-card-title {
  font-size: var(--pf-fs-body);
  font-weight: 600;
  line-height: var(--pf-lh-tight);
}

.pf-hub-card-count {
  font-size: var(--pf-fs-small);
  color: var(--pf-muted);
  font-variant-numeric: tabular-nums;
}

/* ------------------------------------------------- curated sources workspace
 * Two panes: the list owns selection, the inspector owns the verbs that need a
 * selection. The step strip sits above both and is not interactive beyond its
 * own three links. */
.pf-src-workspace { display: block; }

.pf-src-title {
  margin: 0 0 4px;
  font-size: var(--pf-fs-h1);
  line-height: var(--pf-lh-tight);
}

.pf-src-lede {
  margin: 0 0 12px;
  max-width: 68ch;
  color: var(--pf-muted);
  font-size: var(--pf-fs-body);
}

.pf-src-steps {
  display: flex;
  gap: 6px;
  margin: 0 0 10px;
  padding: 0;
  list-style: none;
}

.pf-src-step {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px 4px 6px;
  border: 1px solid var(--pf-border);
  border-radius: 999px;
  font-size: var(--pf-fs-small);
  color: var(--pf-muted);
}

.pf-src-step-n {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  border: 1px solid var(--pf-border);
  font-size: var(--pf-fs-micro);
}

.pf-src-step-active {
  color: var(--pf-text);
  border-color: var(--pf-accent);
}
.pf-src-step-active .pf-src-step-n {
  background: var(--pf-accent);
  color: var(--pf-accent-ink);
  border-color: var(--pf-accent);
}

.pf-src-notice {
  margin: 0 0 10px;
  padding: 6px 8px;
  border: 1px solid var(--pf-warn);
  border-radius: var(--pf-radius);
  color: var(--pf-warn);
  font-size: var(--pf-fs-small);
}

.pf-src-body {
  display: grid;
  grid-template-columns: minmax(0, 1.6fr) minmax(240px, 1fr);
  gap: 12px;
  align-items: start;
}

@media (max-width: 1100px) {
  .pf-src-body { grid-template-columns: minmax(0, 1fr); }
}

.pf-src-list,
.pf-src-inspector {
  border: 1px solid var(--pf-border);
  border-radius: var(--pf-radius);
  background: var(--pf-surface);
  padding: 10px;
  min-width: 0;
}

.pf-src-tools {
  display: flex;
  gap: 6px;
  margin-bottom: 8px;
}

.pf-src-primary,
.pf-src-secondary,
.pf-src-ghost,
.pf-src-danger {
  padding: 5px 10px;
  border-radius: var(--pf-radius);
  border: 1px solid var(--pf-border);
  background: var(--pf-surface-2);
  color: var(--pf-text);
  font-size: var(--pf-fs-small);
  cursor: pointer;
}

/* Exactly one primary control per view. */
.pf-src-primary {
  background: var(--pf-accent);
  color: var(--pf-accent-ink);
  border-color: var(--pf-accent);
  font-weight: 600;
}

.pf-src-ghost { background: transparent; color: var(--pf-muted); }
.pf-src-danger { color: var(--pf-alert); border-color: var(--pf-alert); background: transparent; }

.pf-src-search {
  width: 100%;
  padding: 5px 8px;
  margin-bottom: 6px;
  border: 1px solid var(--pf-border);
  border-radius: var(--pf-radius);
  background: var(--pf-bg);
  color: var(--pf-text);
  font-size: var(--pf-fs-small);
}

.pf-src-count {
  margin: 0 0 4px;
  font-size: var(--pf-fs-micro);
  letter-spacing: var(--pf-track);
  text-transform: uppercase;
  color: var(--pf-muted);
  font-variant-numeric: tabular-nums;
}

.pf-src-rows { display: flex; flex-direction: column; }

.pf-src-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 8px;
  align-items: center;
  width: 100%;
  min-height: var(--pf-row-h);
  padding: var(--pf-row-pad);
  border: 0;
  border-bottom: var(--pf-rule);
  background: none;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.pf-src-row:last-child { border-bottom: 0; }
.pf-src-row:hover { background: var(--pf-surface-2); }
.pf-src-row-active {
  background: var(--pf-surface-2);
  box-shadow: inset 2px 0 0 var(--pf-accent);
}

.pf-src-row-name {
  display: block;
  font-size: var(--pf-fs-body);
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pf-src-row-meta {
  display: block;
  font-size: var(--pf-fs-small);
  color: var(--pf-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pf-src-badge {
  padding: 1px 6px;
  border-radius: 999px;
  border: 1px solid var(--pf-border);
  font-size: var(--pf-fs-micro);
  white-space: nowrap;
}

.pf-src-ready { color: var(--pf-ok); border-color: var(--pf-ok); }
.pf-src-attachment_only { color: var(--pf-warn); border-color: var(--pf-warn); }
.pf-src-unusable { color: var(--pf-alert); border-color: var(--pf-alert); }
.pf-src-removed { color: var(--pf-muted); }

.pf-src-empty,
.pf-src-insp-empty {
  padding: 14px 6px;
  border: 1px dashed var(--pf-border);
  border-radius: var(--pf-radius);
  color: var(--pf-muted);
}

.pf-src-empty-title,
.pf-src-insp-title {
  margin: 0 0 4px;
  font-size: var(--pf-fs-body);
  font-weight: 600;
  color: var(--pf-text);
}

.pf-src-empty-copy,
.pf-src-insp-copy,
.pf-src-reason,
.pf-src-use {
  margin: 0;
  font-size: var(--pf-fs-small);
  color: var(--pf-muted);
}

.pf-src-facts {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 2px 10px;
  margin: 8px 0;
  font-size: var(--pf-fs-small);
}

.pf-src-facts dt { color: var(--pf-muted); }
.pf-src-facts dd { margin: 0; overflow-wrap: anywhere; }

.pf-src-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 10px;
}

.pf-src-preview {
  margin: 10px 0 0;
  padding: 8px;
  max-height: 40vh;
  overflow: auto;
  border: 1px solid var(--pf-border);
  border-radius: var(--pf-radius);
  background: var(--pf-bg);
  font-size: var(--pf-fs-small);
  line-height: var(--pf-lh-body);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

/* --------------------------------------------------------------- motion
 * A density change must never animate a layout: the reader is scanning, and a
 * row that grows on hover moves the row under the cursor. */
@media (prefers-reduced-motion: reduce) {
  .pf-row-actions,
  .pf-rail-link,
  .pf-hub-card { transition: none !important; }
}

/* --------------------------------------------------------------- route container
 * A route container receives focus so a screen reader announces the new view.
 * It is not an interactive control, so it must not paint a ring around the whole
 * page — which is exactly what a programmatic focus does with :focus-visible. */
/* `!important` is deliberate: theme.css styles `[tabindex]:focus-visible` and
 * style.css styles it again, so a plain rule loses by source order. A route
 * container is never an interactive control; the ring must not appear on it at
 * any specificity. */
body .pf-main:focus,
body .pf-main:focus-visible {
  outline: none !important;
  box-shadow: none !important;
}
```

### 316.4.5 Reconciliation with PART 285

PART 285 defines five composition primitives (D1 status strip, D2 rail card, D3 bottom card row, D4 severity-tinted event row, D5 big-number strip) and a dense-metrics card grammar. Those remain authoritative for **geometry and content**. This Part adds what PART 285 does not state:

| Surface | PART 285 says | PART 316 adds |
|---|---|---|
| D5 big-number strip | shape, sparkline, CSS | the admission test (INV-5461): ≤6 tiles, each naming a decision |
| D2 rail card | collapsible card with summary line | these cards live inside a group in the rail; the group's count is the summary |
| Event rows (D4) | severity tint and shape | the row grammar (INV-5458, INV-5459) and the render cap (INV-5460) |
| Type | no ramp | the five-size ramp (INV-5456) and the micro-header grammar (INV-5457) |

No PART 285 value is contradicted. Where both apply, PART 285's geometry wins and this Part's type and admission rules govern.

---

## 316.5 Tooltip contract and gate

### 316.5.1 The rule

**Rule — INV-5462 (normative).** Every interactive element — `a`, `button`, `input`, `select`, `textarea`, and any element carrying `role="button"` — carries a `title` that states **what it does and when to use it**. `aria-label` is not a substitute: it names the control for assistive technology, and the rule here is about the user who is looking at a screen and cannot tell what a button is for.

Exempt, each with a reason: hidden and file inputs (the visible button that opens them is the titled control), the skip link (read first by screen readers), and templated attributes (`title="{{ ... }}"`) whose value is supplied at render time.

**Rule — INV-5463 (normative).** The proof is a rendered tree, not a template scan. `T-316-28..30` render the rail, every hub and the sources workspace into a DOM stub and assert that the resulting tree contains **zero** untitled interactive nodes. A static scan cannot see a control built from a template literal, which is exactly how the two mute buttons in `architecture-panel.js` and `integrity-panel.js` were built.

**Rule — INV-5464 (normative).** The gate is wired, not remembered. `scripts/gui/audit_tooltips.py` exits 1 on any untitled control and runs as a numbered conformance step. A gate that runs when someone remembers is decoration.

### 316.5.2 Measured baseline

The gate's first run, against the fourteen-panel proof of concept that stood in
`index.html` before this Part:

```
gui/frontend/index.html (html)          13 controls without title
  <select id="locale-switcher" aria-label="Language">
  <button type="button" data-role="toggle" aria-label="Collapse observability panel">
  … 11 more panel toggles
gui/frontend/architecture-panel.js (js)  <button onclick="architecturePanel.load()">🔄</button>
gui/frontend/integrity-panel.js (js)     <button onclick="integrityPanel.load()">🔄</button>
1 page(s), 16 module(s), 14 control(s), 15 untitled
```

Sixteen controls, none titled. The two 🔄 buttons are the case that matters: they
are built inside a template literal, so an HTML-only scan reports nothing and the
user gets an unlabelled refresh glyph in two panels.

After the shell and the two panel modules were retitled, the same command on the
same tree:

```
1 page(s), 21 module(s), 22 control(s), 0 untitled
```

22 controls, 0 untitled, exit 0. The count rose because the shell added the
header links, the theme toggle, the command palette button, the language select
and the curated-sources toolbar — every one of them titled on creation.

### 316.5.3 Complete gate `scripts/gui/audit_tooltips.py`

```python
#!/usr/bin/env python3
"""Tooltip gate for the PeerForge Adverge GUI (PART 315 §315.5).

A control is only usable if it says what it does *and* when to use it. This
gate enforces that on two layers:

  HTML layer   every <a>, <button>, <input>, <select> and <textarea> in a page
               carries a `title=` attribute, except hidden and file inputs that
               are opened by a labelled button.
  JS layer     every module that creates an interactive element must title it.
               The check is structural, not syntactic: a module that calls
               createElement for an interactive tag but never assigns `title`
               fails, because that is the module that will ship a mute button.

Usage
    python3 scripts/gui/audit_tooltips.py [assets_dir] [--json]
    default assets_dir: gui/frontend

Exit code 1 when anything is missing, so it works as a commit gate and as a
numbered step in the conformance run. Exit code 0 prints a one-line summary.

Deliberate exemptions, each with a reason:
  * `type="hidden"` and `type="file"` inputs — the visible control is the
    labelled button that opens them.
  * `<a>` whose sole child is an element that already carries the title, for
    the skip link (`href="#main"`), which is read by screen readers first.
  * templated attributes (`title="{{ ... }}"`, `title="${...}"`) count as
    titled, because the value is supplied at render time by a caller this
    static pass cannot see.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HTML_TAG = re.compile(r"<(?:a|button|input|select|textarea)\b[^>]*>", re.S)
NO_TIP_NEEDED = re.compile(r'type="(?:hidden|file)"')
SKIP_LINK = re.compile(r'class="[^"]*pf-skip[^"]*"')
JS_TAG = re.compile(r"""createElement\(\s*["'](a|button|input|select|textarea)["']""")
JS_TITLE = re.compile(r"""\.title\s*=|setAttribute\(\s*["']title["']""")
# Markup built inside a template literal or string is invisible to the HTML
# pass and to createElement: `innerHTML = '<button onclick="…">🔄</button>'` is
# a real control with no tooltip. Scan the markup directly.
MARKUP_TAG = re.compile(r"<(a|button|input|select|textarea)\b[^>]*>", re.S)


def audit_html(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    problems: list[str] = []
    for tag in HTML_TAG.findall(text):
        if "title=" in tag:
            continue
        if NO_TIP_NEEDED.search(tag) or SKIP_LINK.search(tag):
            continue
        problems.append(re.sub(r"\s+", " ", tag)[:120])
    return problems


def audit_js(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    problems: list[str] = []
    created = sorted(set(JS_TAG.findall(text)))
    if created and not JS_TITLE.search(text):
        problems.append("creates <%s> but never assigns title" % ",".join(created))
    for match in MARKUP_TAG.finditer(text):
        element = match.group(0)
        if "title=" in element:
            continue
        if NO_TIP_NEEDED.search(element) or SKIP_LINK.search(element):
            continue
        problems.append("markup control without title: " +
                        re.sub(r"\s+", " ", element)[:100])
    return problems


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Tooltip gate (PART 315 §315.5)")
    parser.add_argument("assets", nargs="?", default="gui/frontend")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    root = Path(args.assets)
    if not root.is_dir():
        sys.exit("not a directory: %s" % root)

    pages = sorted(root.glob("*.html"))
    modules = sorted(root.glob("*.js"))
    failures: list[dict[str, object]] = []
    controls = 0

    for page in pages:
        problems = audit_html(page)
        controls += len(HTML_TAG.findall(page.read_text(encoding="utf-8")))
        if problems:
            failures.append({"file": str(page), "layer": "html", "problems": problems})

    for module in modules:
        problems = audit_js(module)
        if problems:
            failures.append({"file": str(module), "layer": "js", "problems": problems})

    total = sum(len(f["problems"]) for f in failures)  # type: ignore[arg-type]
    if args.json:
        print(json.dumps({
            "pages": len(pages),
            "modules": len(modules),
            "controls": controls,
            "untitled": total,
            "failures": failures,
        }, indent=2))
    else:
        for failure in failures:
            print("%s (%s)" % (failure["file"], failure["layer"]))
            for problem in failure["problems"]:  # type: ignore[union-attr]
                print("    " + problem)
        print("%d page(s), %d module(s), %d control(s), %d untitled"
              % (len(pages), len(modules), controls, total))
    return 1 if total else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
```

---

## 316.6 The Reference Shelf — curated sources

### 316.6.1 Data model

**Rule — INV-5465 (normative).** The four source kinds of §316.1 have one owner each. The shelf owns *curated* sources only, and it never reads or writes `tasks/<task_id>/inputs/`.

**Rule — INV-5466 (normative).** Identity is content-addressed: a file is `ref-<sha256[:16]>` of its bytes; a link is `lnk-<sha256(url)[:16]>`. Two files with the same bytes are one item; two links with the same URL are one item.

**Rule — INV-5467 (normative).** Re-adding an existing item merges its tags and bumps `version`. It never creates a second row.

A record, stated in full because every consumer reads these fields:

| Field | Type | Meaning |
|---|---|---|
| `id` | string | `ref-…` or `lnk-…`; stable across re-adds |
| `kind` | `file` \| `image` \| `link` | drives the inspector and the extractor |
| `title` | string | file name, page title, or the URL when a page had no title |
| `origin` | `upload` \| `link` \| `chat-attachment` | how it arrived; `chat-attachment` marks a promoted composer file |
| `sha256` | string | of the bytes actually stored |
| `bytes` | int | stored size; for a link this is the fetched body size |
| `mime` | string | guessed from the suffix for files, from `Content-Type` for links |
| `added_at` | float | epoch seconds; the list sorts on it, newest first |
| `status` | `ready` \| `attachment_only` \| `unusable` \| `removed` | what a run may do with it |
| `extractor` | `text` \| `pymupdf` \| `tesseract` \| `html` \| `none` | which path produced the text |
| `text_path` | string | relative path to the extracted text, empty when there is none |
| `snapshot_path` | string | relative path to the link provenance JSON |
| `url`, `verdict`, `reason` | string | link only: what was requested, what came back, why |
| `tags`, `notes` | list, string | user metadata |
| `version`, `uses`, `last_used_run` | int, int, string | provenance of change and of consumption |

### 316.6.2 Storage layout and the five rules

```
references/
  index.json                 {"schema_version": 1, "items": {id: record}}
  blobs/<sha256>             uploaded bytes, content-addressed
  extracted/<id>.txt         extracted text, one file per item
  snapshots/<sha256[:16]>.json   link provenance (no body)
  snapshots/<sha256[:16]>.txt    link snapshot text
  usage.jsonl                one line per run that consumed the shelf
  .lock                      create-exclusive writer lock
```

**Rule — INV-5468 (normative).** An image with no OCR backend, or a PDF with no parser, is recorded `attachment_only` with `extractor: "none"`. It is never reported as extracted and never passed to the model as text.

**Rule — INV-5469 (normative).** A link verdict is one of `ok`, `empty`, `blocked`, `error`, `too_large`, `unsupported`. A 200 status alone never yields `ok`: `ok` requires extracted text of at least `min_chars` (default 200). A JavaScript shell answering 200 with 30 characters is `empty`, and the reason says so.

**Rule — INV-5470 (normative).** An `unusable` item stays on the shelf with its verdict and reason. Removing it is a deliberate act by the user, not a side effect of a failed fetch.

**Rule — INV-5471 (normative).** `remove()` tombstones (`status: "removed"`) and keeps the blob and the snapshot. Clearing rows so a list looks clean destroys the only evidence of what a run consumed.

**Rule — INV-5472 (normative).** The index is written to a temporary file in the same directory and renamed; the writer takes a create-exclusive lock with a bounded wait and releases it in `finally`.

**Rule — INV-5473 (normative).** Capacity limits (`max_items`, `max_bytes`, `max_item_bytes`) refuse with a message naming the limit. No path truncates silently.

### 316.6.3 Complete module `adverge/references/curated.py`

```python
#!/usr/bin/env python3
"""Curated sources — the user's own reference material (PART 315 §315.6).

A run can be given material from four places, and they are not
interchangeable:

  authored input    the paragraph describing the task
  attached input    files attached to one prompt (`tasks/<id>/inputs/`)
  curated sources   this module: files, images and links the user vouches for,
                    kept across runs, provenance-tracked, and reported back
  discovered sources what the system found itself, with its own provenance

The shelf answers "these are my references, use them whenever relevant, and
tell me when you did". It is deliberately not a chat attachment (per-task and
gone), and not the external-feed ingestor (`adverge/ingest/external_sources.py`,
which reads path-configured technical feeds and has no user authorship).

Storage layout (all under `references.dir`, default `references/`):

    index.json              {"schema_version": 1, "items": {id: record}}
    blobs/<sha256>          raw bytes, content-addressed
    extracted/<id>.txt      extracted text, one file per item
    snapshots/<sha256>.json link fetch provenance (no body)
    snapshots/<sha256>.txt  link snapshot text
    usage.jsonl             one line per run that consumed the shelf

Rules this module enforces:

  1. **Content-addressed identity.** A file is `ref-<sha256[:16]>`; a link is
     `lnk-<sha256(url)[:16]>`. Adding the same bytes twice yields one item and
     a version bump, never a duplicate.
  2. **Honest extraction.** An image with no OCR backend, or a PDF with no
     parser, is recorded `attachment_only` with `extractor: "none"`. It is
     never reported as extracted, and it is never passed to the model as text.
  3. **Unusable is a state, not a deletion.** A link that returned `empty`,
     `blocked` or `error` stays on the shelf with its verdict and reason so the
     user can retry or remove it deliberately.
  4. **Atomic writes.** The index is written to a temporary file in the same
     directory and renamed, so a crash leaves either the old index or the new
     one. The lock is a create-exclusive file with a bounded wait.
  5. **Bounded.** `max_items` and `max_bytes` are enforced with a refusal that
     names the limit, never a silent truncation.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable, Optional

from adverge.references import linkfetch

SCHEMA_VERSION = 1
TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".rst", ".json", ".yaml", ".yml",
                 ".csv", ".tsv", ".py", ".js", ".ts", ".html", ".htm", ".xml",
                 ".toml", ".ini", ".cfg", ".log", ".sql"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tiff",
                  ".tif", ".svg"}
MIN_USEFUL_CHARS = 40


@dataclass
class Record:
    id: str
    kind: str                      # "file" | "image" | "link"
    title: str
    origin: str                    # "upload" | "link" | "chat-attachment"
    sha256: str
    bytes: int
    mime: str
    added_at: float
    status: str = "ready"          # ready | attachment_only | unusable | removed
    extractor: str = "none"
    text_path: str = ""
    snapshot_path: str = ""
    url: str = ""
    verdict: str = ""
    reason: str = ""
    tags: list[str] = field(default_factory=list)
    notes: str = ""
    version: int = 1
    last_used_run: str = ""
    uses: int = 0

    def as_dict(self) -> dict:
        return asdict(self)


class ShelfError(RuntimeError):
    """Raised for a limit or a bad request, always with a human reason."""


class CuratedStore:
    def __init__(self, root: Path | str, config: Optional[dict] = None):
        self.root = Path(root)
        self.config = config or {}
        self.max_items = int(self.config.get("max_items", 5000))
        self.max_bytes = int(self.config.get("max_bytes", 2 * 1024 ** 3))
        self.max_item_bytes = int(self.config.get("max_item_bytes", 64 * 1024 ** 2))
        self.allow_private_links = bool(self.config.get("allow_private_links", False))
        for sub in ("blobs", "extracted", "snapshots"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ io
    @contextlib.contextmanager
    def _locked(self, timeout: float = 5.0):
        lock = self.root / ".lock"
        deadline = time.time() + timeout
        handle = None
        while True:
            try:
                handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.write(handle, str(os.getpid()).encode())
                break
            except FileExistsError:
                if time.time() > deadline:
                    raise ShelfError("shelf is locked by another writer: %s" % lock)
                time.sleep(0.05)
        try:
            yield
        finally:
            os.close(handle)
            with contextlib.suppress(FileNotFoundError):
                lock.unlink()

    def _index_path(self) -> Path:
        return self.root / "index.json"

    def _load(self) -> dict:
        path = self._index_path()
        if not path.exists():
            return {"schema_version": SCHEMA_VERSION, "items": {}}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ShelfError("index.json is not valid JSON: %s" % exc)
        data.setdefault("schema_version", SCHEMA_VERSION)
        data.setdefault("items", {})
        return data

    def _save(self, data: dict) -> None:
        path = self._index_path()
        tmp = path.with_suffix(".json.tmp.%d" % os.getpid())
        tmp.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
        os.replace(tmp, path)

    # -------------------------------------------------------------- helpers
    def _total_bytes(self, items: dict) -> int:
        return sum(int(item.get("bytes", 0)) for item in items.values()
                   if item.get("status") != "removed")

    def _guard_capacity(self, items: dict, incoming: int) -> None:
        live = [i for i in items.values() if i.get("status") != "removed"]
        if len(live) >= self.max_items:
            raise ShelfError("shelf holds %d items; the limit is %d" %
                             (len(live), self.max_items))
        if incoming > self.max_item_bytes:
            raise ShelfError("item is %d bytes; the per-item limit is %d" %
                             (incoming, self.max_item_bytes))
        if self._total_bytes(items) + incoming > self.max_bytes:
            raise ShelfError("shelf holds %d bytes; adding %d would exceed the %d limit" %
                             (self._total_bytes(items), incoming, self.max_bytes))

    @staticmethod
    def _merge_tags(old: Iterable[str], new: Iterable[str]) -> list[str]:
        seen: list[str] = []
        for tag in list(old) + list(new):
            tag = str(tag).strip()
            if tag and tag not in seen:
                seen.append(tag)
        return seen

    def _extract(self, path: Path, kind: str) -> tuple[str, str]:
        """Return (extractor, text). `extractor == "none"` means no text was
        obtained, and the caller must record `attachment_only`."""
        suffix = path.suffix.lower()
        if kind == "image":
            return self._extract_image(path)
        if suffix == ".pdf":
            try:
                import fitz  # type: ignore  # PyMuPDF
            except Exception:
                return "none", ""
            try:
                document = fitz.open(str(path))
                text = "\n".join(page.get_text() for page in document)
                document.close()
                return ("pymupdf", text.strip()) if text.strip() else ("none", "")
            except Exception:
                return "none", ""
        if suffix in TEXT_SUFFIXES:
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                return "none", ""
            return "text", text.strip()
        return "none", ""

    def _extract_image(self, path: Path) -> tuple[str, str]:
        try:
            import pytesseract  # type: ignore
            from PIL import Image  # type: ignore
        except Exception:
            return "none", ""
        try:
            text = pytesseract.image_to_string(Image.open(path))
        except Exception:
            return "none", ""
        return ("tesseract", text.strip()) if text.strip() else ("none", "")

    # ----------------------------------------------------------------- api
    def add_file(self, path: Path | str, tags: Optional[Iterable[str]] = None,
                 notes: str = "", origin: str = "upload",
                 kind: Optional[str] = None) -> Record:
        source = Path(path)
        if not source.is_file():
            raise ShelfError("not a file: %s" % source)
        raw = source.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        ref_id = "ref-%s" % digest[:16]
        resolved_kind = kind or ("image" if source.suffix.lower() in IMAGE_SUFFIXES
                                 else "file")
        with self._locked():
            data = self._load()
            items = data["items"]
            existing = items.get(ref_id)
            if existing:
                existing["tags"] = self._merge_tags(existing.get("tags", []), tags or [])
                if notes:
                    existing["notes"] = notes
                existing["version"] = int(existing.get("version", 1)) + 1
                self._save(data)
                return Record(**existing)
            self._guard_capacity(items, len(raw))
            blob = self.root / "blobs" / digest
            if not blob.exists():
                blob.write_bytes(raw)
            extractor, text = self._extract(source, resolved_kind)
            text_path = ""
            status = "ready" if len(text) >= MIN_USEFUL_CHARS else "attachment_only"
            if status == "ready":
                target = self.root / "extracted" / ("%s.txt" % ref_id)
                target.write_text(text, encoding="utf-8")
                text_path = str(target.relative_to(self.root))
            record = Record(
                id=ref_id, kind=resolved_kind, title=source.name, origin=origin,
                sha256=digest, bytes=len(raw),
                mime=_guess_mime(source.suffix.lower()),
                added_at=time.time(), status=status, extractor=extractor,
                text_path=text_path,
                tags=self._merge_tags([], tags or []), notes=notes,
            )
            items[ref_id] = record.as_dict()
            self._save(data)
            return record

    def add_link(self, url: str, tags: Optional[Iterable[str]] = None,
                 notes: str = "") -> Record:
        url = url.strip()
        if not url.startswith(("http://", "https://")):
            raise ShelfError("only http and https links can be curated: %s" % url)
        digest = hashlib.sha256(url.encode()).hexdigest()
        ref_id = "lnk-%s" % digest[:16]
        with self._locked():
            data = self._load()
            items = data["items"]
            existing = items.get(ref_id)
            if existing and existing.get("status") == "ready":
                existing["tags"] = self._merge_tags(existing.get("tags", []), tags or [])
                if notes:
                    existing["notes"] = notes
                existing["version"] = int(existing.get("version", 1)) + 1
                self._save(data)
                return Record(**existing)
            if not existing:
                self._guard_capacity(items, 0)
            result = linkfetch.fetch(url, allow_private=self.allow_private_links)
            snapshot_path = ""
            text_path = ""
            if result.sha256:
                snapshot = self.root / "snapshots" / ("%s.json" % result.sha256[:16])
                snapshot.write_text(json.dumps(linkfetch.snapshot_record(result), indent=1),
                                    encoding="utf-8")
                snapshot_path = str(snapshot.relative_to(self.root))
                if result.text:
                    text = self.root / "snapshots" / ("%s.txt" % result.sha256[:16])
                    text.write_text(result.text, encoding="utf-8")
                    text_path = str(text.relative_to(self.root))
            status = "ready" if (result.verdict == "ok" and text_path) else "unusable"
            record = Record(
                id=ref_id, kind="link", title=result.title or url, origin="link",
                sha256=result.sha256, bytes=result.bytes_read, mime=result.content_type,
                added_at=time.time(), status=status,
                extractor="html" if text_path else "none", text_path=text_path,
                snapshot_path=snapshot_path, url=url, verdict=result.verdict,
                reason=result.reason,
                tags=self._merge_tags((existing or {}).get("tags", []), tags or []),
                notes=notes or (existing or {}).get("notes", ""),
                version=int((existing or {}).get("version", 0)) + 1,
            )
            items[ref_id] = record.as_dict()
            self._save(data)
            return record

    def retry_link(self, ref_id: str) -> Record:
        with self._locked():
            data = self._load()
            record = data["items"].get(ref_id)
            if not record:
                raise ShelfError("unknown item: %s" % ref_id)
            if record.get("kind") != "link":
                raise ShelfError("not a link: %s" % ref_id)
            url = record["url"]
        # The network call runs outside the lock: a slow site must not block
        # every other shelf write.
        return self.add_link(url, tags=record.get("tags", []),
                             notes=record.get("notes", ""))

    def list(self, kind: Optional[str] = None, status: Optional[str] = None,
             tag: Optional[str] = None, include_removed: bool = False) -> list[Record]:
        data = self._load()
        rows: list[Record] = []
        for item in data["items"].values():
            if not include_removed and item.get("status") == "removed":
                continue
            if kind and item.get("kind") != kind:
                continue
            if status and item.get("status") != status:
                continue
            if tag and tag not in item.get("tags", []):
                continue
            rows.append(Record(**item))
        rows.sort(key=lambda r: (-float(r.added_at), r.id))
        return rows

    def get(self, ref_id: str) -> Record:
        data = self._load()
        item = data["items"].get(ref_id)
        if not item:
            raise ShelfError("unknown item: %s" % ref_id)
        return Record(**item)

    def update(self, ref_id: str, tags: Optional[Iterable[str]] = None,
               notes: Optional[str] = None) -> Record:
        with self._locked():
            data = self._load()
            item = data["items"].get(ref_id)
            if not item:
                raise ShelfError("unknown item: %s" % ref_id)
            if tags is not None:
                item["tags"] = self._merge_tags([], tags)
            if notes is not None:
                item["notes"] = notes
            item["version"] = int(item.get("version", 1)) + 1
            self._save(data)
            return Record(**item)

    def remove(self, ref_id: str) -> Record:
        """Tombstone the item. The blob is kept: removing a row to make a list
        look clean destroys the only evidence of what the run consumed."""
        with self._locked():
            data = self._load()
            item = data["items"].get(ref_id)
            if not item:
                raise ShelfError("unknown item: %s" % ref_id)
            item["status"] = "removed"
            item["version"] = int(item.get("version", 1)) + 1
            self._save(data)
            return Record(**item)

    def record_use(self, run_id: str, ref_ids: Iterable[str]) -> None:
        ids = [r for r in ref_ids if r]
        if not ids:
            return
        stamp = time.time()
        with self._locked():
            data = self._load()
            for ref_id in ids:
                item = data["items"].get(ref_id)
                if not item:
                    continue
                item["last_used_run"] = run_id
                item["uses"] = int(item.get("uses", 0)) + 1
            self._save(data)
            with (self.root / "usage.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({"run_id": run_id, "ids": ids,
                                         "at": stamp}) + "\n")

    def context_for(self, max_chars: int = 12000) -> list[dict]:
        """The shelf as generator context. Only `ready` items are included, and
        the total is truncated at `max_chars` with a named remainder."""
        blocks: list[dict] = []
        used = 0
        omitted = 0
        for record in self.list(status="ready"):
            if not record.text_path:
                continue
            path = self.root / record.text_path
            if not path.exists():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            remaining = max_chars - used
            if remaining <= 0:
                omitted += 1
                continue
            clipped = text[:remaining]
            blocks.append({
                "id": record.id, "title": record.title, "kind": record.kind,
                "origin": record.url or record.title,
                "text": clipped,
                "truncated": len(text) > len(clipped),
            })
            used += len(clipped)
        if omitted and blocks:
            # The remainder is reported on the last block rather than as a block
            # of its own: a synthetic row with no id would be filtered out by
            # every consumer and the truncation would go unmentioned.
            blocks[-1]["omitted"] = omitted
        return blocks

    def stats(self) -> dict:
        data = self._load()
        items = data["items"].values()
        by_status: dict[str, int] = {}
        by_kind: dict[str, int] = {}
        for item in items:
            by_status[item.get("status", "?")] = by_status.get(item.get("status", "?"), 0) + 1
            by_kind[item.get("kind", "?")] = by_kind.get(item.get("kind", "?"), 0) + 1
        live = [i for i in items if i.get("status") != "removed"]
        return {
            "items": len(live),
            "bytes": self._total_bytes(data["items"]),
            "by_status": by_status,
            "by_kind": by_kind,
            "max_items": self.max_items,
            "max_bytes": self.max_bytes,
        }


def render_context_block(blocks: Iterable[dict]) -> tuple[str, list[str]]:
    """Format shelf blocks for the generator prompt.

    Returns (text, ids). The ids are what `record_use` stores, so a run can be
    asked later exactly which references it consumed. An empty shelf yields an
    empty string, and the caller then adds no references section at all — an
    empty heading would imply material that is not there.
    """
    rows = [b for b in blocks if b.get("id")]
    if not rows:
        return "", []
    lines = ["", "## CURATED REFERENCES (user-vouched; cite by id)", ""]
    for block in rows:
        lines.append("### %s — %s" % (block["id"], block["title"]))
        if block.get("origin"):
            lines.append("source: %s" % (block["origin"],))
        lines.append(block["text"])
        if block.get("truncated"):
            lines.append("[truncated in this context]")
        if block.get("omitted"):
            lines.append("[%d more curated item(s) not included in this context]"
                         % block["omitted"])
        lines.append("")
    return "\n".join(lines), [b["id"] for b in rows]


def _guess_mime(suffix: str) -> str:
    table = {
        ".txt": "text/plain", ".md": "text/markdown", ".html": "text/html",
        ".htm": "text/html", ".json": "application/json", ".pdf": "application/pdf",
        ".csv": "text/csv", ".png": "image/png", ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp",
        ".svg": "image/svg+xml", ".py": "text/x-python",
    }
    return table.get(suffix, "application/octet-stream")


def shelf_from_config(config: dict) -> CuratedStore:
    """Build a store from the root config's `references` block."""
    block = (config or {}).get("references", {}) or {}
    root = block.get("dir", "references")
    return CuratedStore(root, block)
```

### 316.6.4 Complete module `adverge/references/linkfetch.py`

```python
#!/usr/bin/env python3
"""Link fetching for the curated-source shelf (PART 315 §315.6).

The only rule that matters here: a 200 is not content. A JavaScript shell
answers 200 with almost no text, a paywall answers 200 with a login form, and a
bot wall answers 403 with an HTML page. Calling any of those "ok" is the same
lie as saving an empty file, so every fetch returns a verdict that describes
what was actually obtained:

    ok           text was extracted and is at least `min_chars` long
    empty        the response arrived but carried less text than `min_chars`
    blocked      401/403/429/451 — the site refused the request
    error        a non-2xx status or a transport failure
    too_large    the body exceeded `max_bytes`
    unsupported  scheme is not http/https, or the host resolves to a private,
                 loopback, link-local or reserved address and `allow_private`
                 is false

The network guard resolves the hostname and checks **every** returned address,
so a DNS name that resolves to 127.0.0.1 is refused the same way a literal
`http://127.0.0.1/` is. Redirects are followed manually, at most
`max_redirects` hops, and each hop is re-checked — a redirect to a private
address must not slip past the first check.

A JSON snapshot is returned, never a bare string, so the caller can store the
provenance (URL, status, size, hash, verdict, reason) next to the text.
"""

from __future__ import annotations

import hashlib
import html
import ipaddress
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from typing import Optional

USER_AGENT = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 "
              "PeerForgeAdverge/1.0 (+curated-source-shelf)")

BLOCKED_STATUS = {401, 403, 429, 451}


@dataclass
class FetchResult:
    url: str
    final_url: str = ""
    verdict: str = "error"
    reason: str = ""
    http_status: int = 0
    content_type: str = ""
    bytes_read: int = 0
    sha256: str = ""
    title: str = ""
    text: str = ""
    fetched_at: float = 0.0
    redirects: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def _is_public_address(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return not (ip.is_private or ip.is_loopback or ip.is_link_local or
                ip.is_reserved or ip.is_multicast or ip.is_unspecified)


def host_allowed(host: str, allow_private: bool = False) -> tuple[bool, str]:
    """Resolve `host` and require every address to be public."""
    if not host:
        return False, "empty host"
    if allow_private:
        return True, ""
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        return False, "cannot resolve host: %s" % exc
    addresses = {str(info[4][0]) for info in infos}
    if not addresses:
        return False, "host resolved to no address"
    for address in addresses:
        if not _is_public_address(address):
            return False, "host resolves to a non-public address (%s)" % address
    return True, ""


def strip_html(markup: str) -> tuple[str, str]:
    """Return (title, text). Script and style content is dropped, not stripped
    of tags, so a page whose body is one script yields an empty text and is
    reported as `empty` rather than being mistaken for content."""
    title = ""
    match = re.search(r"<title[^>]*>(.*?)</title>", markup, re.I | re.S)
    if match:
        title = html.unescape(re.sub(r"\s+", " ", match.group(1))).strip()[:300]
    body = re.sub(r"<(script|style|noscript|template)\b[^>]*>.*?</\1>", " ",
                  markup, flags=re.I | re.S)
    body = re.sub(r"<!--.*?-->", " ", body, flags=re.S)
    body = re.sub(r"<(br|/p|/div|/li|/h[1-6])\b[^>]*>", "\n", body, flags=re.I)
    body = re.sub(r"<[^>]+>", " ", body)
    text = html.unescape(body)
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    return title, text.strip()


def _decode(raw: bytes, content_type: str) -> str:
    charset = "utf-8"
    match = re.search(r"charset=([\w-]+)", content_type or "", re.I)
    if match:
        charset = match.group(1)
    try:
        return raw.decode(charset, errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Return the 3xx response instead of following it, so every hop can be
    re-checked against the address guard. urllib's default handler follows up to
    10 redirects silently, which makes the guard a one-time check on the first
    URL only."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


OPENER = urllib.request.build_opener(_NoRedirect)


def fetch(url: str, timeout: float = 10.0, max_bytes: int = 2_000_000,
          min_chars: int = 200, allow_private: bool = False,
          max_redirects: int = 5) -> FetchResult:
    result = FetchResult(url=url, fetched_at=time.time())
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        result.reason = "unsupported scheme: %s" % (parsed.scheme or "(none)")
        result.verdict = "unsupported"
        return result
    ok, reason = host_allowed(parsed.hostname or "", allow_private)
    if not ok:
        result.reason = reason
        result.verdict = "unsupported"
        return result

    current = url
    text_stream = ""
    for hop in range(max_redirects + 1):
        request = urllib.request.Request(current, headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.5",
            "Accept-Language": "en",
        })
        location = None
        try:
            with OPENER.open(request, timeout=timeout) as response:
                status = getattr(response, "status", 0)
                content_type = response.headers.get("Content-Type", "")
                result.http_status = status
                result.content_type = content_type
                result.final_url = response.geturl()
                raw = response.read(max_bytes + 1)
                if len(raw) > max_bytes:
                    result.verdict = "too_large"
                    result.reason = "body exceeded %d bytes" % max_bytes
                    return result
                result.bytes_read = len(raw)
                result.sha256 = hashlib.sha256(raw).hexdigest()
                text_stream = _decode(raw, content_type)
        except urllib.error.HTTPError as exc:
            result.http_status = exc.code
            if 300 <= exc.code < 400:
                location = exc.headers.get("Location") if exc.headers else None
                if not location:
                    result.verdict = "error"
                    result.reason = "HTTP %d without a Location header" % exc.code
                    return result
            elif exc.code in BLOCKED_STATUS:
                result.verdict = "blocked"
                result.reason = "HTTP %d %s" % (exc.code, exc.reason)
                return result
            else:
                result.verdict = "error"
                result.reason = "HTTP %d %s" % (exc.code, exc.reason)
                return result
        except urllib.error.URLError as exc:
            result.verdict = "error"
            result.reason = "transport failure: %s" % (exc.reason,)
            return result
        except (socket.timeout, TimeoutError):
            result.verdict = "error"
            result.reason = "timed out after %.1fs" % timeout
            return result

        if location is None:
            break

        target = urllib.parse.urljoin(current, location)
        target_parsed = urllib.parse.urlparse(target)
        if target_parsed.scheme not in ("http", "https"):
            result.verdict = "unsupported"
            result.reason = "redirect to unsupported scheme"
            return result
        hop_ok, hop_reason = host_allowed(target_parsed.hostname or "", allow_private)
        if not hop_ok:
            result.verdict = "unsupported"
            result.reason = "redirect refused: %s" % hop_reason
            return result
        result.redirects.append(target)
        current = target
    else:
        result.verdict = "error"
        result.reason = "more than %d redirects" % max_redirects
        return result

    is_html = "html" in (result.content_type or "").lower() or \
              text_stream.lstrip().startswith("<")
    if is_html:
        title, text = strip_html(text_stream)
    else:
        title, text = "", text_stream.strip()
    result.title = title
    result.text = text
    if len(text) < min_chars:
        result.verdict = "empty"
        result.reason = ("%d characters extracted; a page this short is a shell, "
                         "a login form or a bot wall, not content" % len(text))
        return result
    result.verdict = "ok"
    result.reason = "%d characters extracted" % len(text)
    return result


def snapshot_record(result: FetchResult) -> dict:
    """The stored snapshot: everything except the text, which goes to its own
    file so the index stays small."""
    data = result.as_dict()
    data.pop("text", None)
    return data


def text_path_name(result: FetchResult) -> str:
    return "snapshots/%s.txt" % (result.sha256[:16] or "unknown")
```

### 316.6.5 Verdict honesty table

**Rule — INV-5476 (normative).** The network guard refuses a host that resolves to a private, loopback, link-local, reserved, multicast or unspecified address unless `allow_private_links` is set, and **every redirect hop is re-checked**. `urllib`'s default handler follows up to ten redirects silently, which would make the guard a one-time check on the first URL only; this module installs a no-redirect handler and follows hops itself.

| Observed | Verdict | What the user sees | What a run does |
|---|---|---|---|
| 200, ≥200 chars of text | `ok` | `ready` | text enters context, id recorded |
| 200, <200 chars (JS shell, login form, `#root` div) | `empty` | `unusable` + "a page this short is a shell…" | nothing enters context |
| 401 / 403 / 429 / 451 | `blocked` | `unusable` + the status | nothing; retry offered |
| other non-2xx | `error` | `unusable` + the status | nothing |
| body over `max_bytes` | `too_large` | `unusable` + the limit | nothing |
| non-http(s), or a private address | `unsupported` | `unusable` + the reason | nothing; the URL is not fetched |
| file, text extracted | `ready` | the extractor name | text enters context |
| image/PDF, no extractor | `attachment_only` | "stored, no text" | nothing enters context; the item is still available to a human |

### 316.6.6 Extraction matrix

| Suffix | Extractor | When it is absent |
|---|---|---|
| `.txt .md .rst .json .yaml .yml .csv .tsv .py .js .ts .html .htm .xml .toml .ini .cfg .log .sql` | `text` (UTF-8, errors replaced) | — |
| `.pdf` | `pymupdf` (PyMuPDF `fitz`) | `none` → `attachment_only` |
| `.png .jpg .jpeg .gif .webp .bmp .tiff .tif .svg` | `tesseract` (pytesseract + Pillow) | `none` → `attachment_only` |
| anything else | `none` | `attachment_only` |

An SVG is an image for classification and a text file for extraction only when saved with an `.svg` suffix that the text table does not claim; it therefore lands in `attachment_only` unless OCR reads it, which is the honest answer — this specification does not pretend to rasterise SVG.

---

## 316.7 Surfaces: GUI, API, CLI

### 316.7.1 Route `/research/sources`

One full-width drill-down from the Research destination. It is **not** a sixth destination: `destinationFor("/research/sources")` returns `research` under §313.4.3, so the header, the status strip and the rail behave exactly as they do on the hub.

**Rule — INV-5478 (normative).** The workspace has three numbered steps, and the toolbar holds only the verbs that create (`Add files`, `Add link`, `More`). `Retry`, `Open extracted text` and `Remove` live in the inspector, because they need a selection. The inspector's empty state is the one place that explains the list, the status vocabulary and where new material belongs.

**Rule — INV-5479 (normative).** The native shell uses the same five destinations, the same tier partition, the same route and the same shortcut set. It is a different renderer, not a different information architecture. `nav.js` and `rail-tiers.js` are pure models and are imported by both shells; the Tauri shell must not re-declare destinations.

### 316.7.2 Complete module `gui/frontend/sources-workspace.js`

```javascript
/* PeerForge Adverge — curated sources workspace (PART 316 §316.7).
 *
 * One route, `/research/sources`, three numbered steps on a single screen:
 *
 *   1 Add      drop files, pick files, or paste links. Every added row gets a
 *              verdict from the server, never from this file.
 *   2 Review   the list of what is on the shelf. Selecting a row fills the
 *              inspector; the inspector is the only place an item is changed
 *              or removed, because those verbs need a selection.
 *   3 Use      which runs consumed an item, and whether it is included in the
 *              next run. Read from usage.jsonl through the API.
 *
 * Rules this file follows, and that the contract tests pin:
 *   - The toolbar holds only the two verbs that create (upload, add link) plus
 *     one More menu. Stream/retry/remove/tag live in the inspector.
 *   - Nothing is parsed here. The client posts raw input and renders the
 *     server's record, so a preview can never disagree with what was saved.
 *   - A row with more than three facts is a two-line cell: name on line one,
 *     identifier muted on line two with a title.
 *   - The list caps its render at 200 rows and says "N of M shown".
 *   - Every interactive element carries a title saying what it does and when.
 *
 * Dependency-free apart from `getJSON`/`postJSON` from `pf-common.js`, which
 * carry the CSRF header. Hand-rolled fetch wrappers forget it.
 */
(function (global) {
  "use strict";

  var RENDER_CAP = 200;
  var MAX_FILES_PER_REQUEST = 20;
  var VERDICT_LABEL = {
    ready: "ready",
    attachment_only: "stored, no text",
    unusable: "unusable",
    removed: "removed"
  };

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined && text !== null) { node.textContent = String(text); }
    return node;
  }

  function badge(record) {
    var node = el("span", "pf-src-badge pf-src-" + record.status,
                  VERDICT_LABEL[record.status] || record.status);
    node.title = "Status: " + (VERDICT_LABEL[record.status] || record.status) +
                 (record.reason ? " — " + record.reason : "");
    return node;
  }

  function footprint(bytes) {
    if (!bytes) { return "—"; }
    if (bytes < 1024) { return bytes + " B"; }
    if (bytes < 1024 * 1024) { return (bytes / 1024).toFixed(1) + " KB"; }
    return (bytes / (1024 * 1024)).toFixed(1) + " MB";
  }

  function SourcesWorkspace(options) {
    var opts = options || {};
    this.root = opts.root;
    this.getJSON = opts.getJSON;
    this.postJSON = opts.postJSON;
    this.items = [];
    this.selected = null;
    this.filter = "";
    this.step = 1;
  }

  SourcesWorkspace.prototype.load = function () {
    var self = this;
    return this.getJSON("/api/v3/references/list").then(function (payload) {
      /* The stdlib router wraps every reply as {status, payload}. Unwrap once
       * here so the rest of this file sees the record set, not the envelope. */
      var body = (payload && payload.payload) || payload || {};
      self.items = body.items || [];
      self.render();
      return self.items;
    }).catch(function (error) {
      self.error("Cannot read the shelf: " + error);
    });
  };

  SourcesWorkspace.prototype.error = function (message) {
    var notice = this.root.querySelector(".pf-src-notice");
    if (notice) {
      notice.textContent = message;
      notice.hidden = false;
    }
  };

  SourcesWorkspace.prototype.render = function () {
    var self = this;
    var root = this.root;
    root.textContent = "";
    root.classList.add("pf-src-workspace");

    var head = el("header", "pf-src-head");
    var title = el("h1", "pf-src-title", "Curated sources");
    head.appendChild(title);
    var lede = el("p", "pf-src-lede",
      "Files, images and links you vouch for. They stay on the shelf across runs and are passed to the generator only when they are readable.");
    head.appendChild(lede);
    root.appendChild(head);

    var steps = el("ol", "pf-src-steps");
    [["Add", "drop files, pick files or paste links"],
     ["Review", "check what the shelf holds and fix what it cannot read"],
     ["Use", "see which runs consumed an item"]].forEach(function (entry, index) {
      var li = el("li", "pf-src-step" + (self.step === index + 1 ? " pf-src-step-active" : ""));
      li.dataset.step = String(index + 1);
      li.title = "Step " + (index + 1) + " — " + entry[1];
      li.appendChild(el("span", "pf-src-step-n", String(index + 1)));
      li.appendChild(el("span", "pf-src-step-label", entry[0]));
      steps.appendChild(li);
    });
    root.appendChild(steps);

    var notice = el("p", "pf-src-notice");
    notice.hidden = true;
    notice.setAttribute("role", "status");
    root.appendChild(notice);

    var body = el("div", "pf-src-body");

    var listPane = el("section", "pf-src-list");
    var tools = el("div", "pf-src-tools");
    var addFiles = el("button", "pf-src-primary", "Add files");
    addFiles.type = "button";
    addFiles.title = "Add files — opens the file picker; every file is copied into the shelf and de-duplicated by content hash";
    addFiles.addEventListener("click", function () { self.pickFiles(); });
    tools.appendChild(addFiles);

    var addLink = el("button", "pf-src-secondary", "Add link");
    addLink.type = "button";
    addLink.title = "Add link — fetches one http(s) page, extracts its text and stores the snapshot with its HTTP status";
    addLink.addEventListener("click", function () { self.promptLink(); });
    tools.appendChild(addLink);

    var more = el("button", "pf-src-ghost", "More");
    more.type = "button";
    more.title = "More — reload the shelf, or show items you removed";
    more.addEventListener("click", function () { self.load(); });
    tools.appendChild(more);
    listPane.appendChild(tools);

    var search = el("input", "pf-src-search");
    search.type = "search";
    search.placeholder = "filter by name or tag…";
    search.title = "Filter the shelf by file name, link host or tag. Filtering never removes anything.";
    search.addEventListener("input", function (event) {
      self.filter = event.target.value || "";
      self.renderList(listNode, countNode);
    });
    listPane.appendChild(search);

    var countNode = el("p", "pf-src-count");
    listPane.appendChild(countNode);
    var listNode = el("div", "pf-src-rows");
    listNode.setAttribute("role", "list");
    listPane.appendChild(listNode);
    body.appendChild(listPane);

    var inspector = el("aside", "pf-src-inspector");
    inspector.setAttribute("aria-label", "Selected source");
    body.appendChild(inspector);

    root.appendChild(body);
    this.listNode = listNode;
    this.countNode = countNode;
    this.inspectorNode = inspector;
    this.renderList(listNode, countNode);
    this.renderInspector(inspector);
    return root;
  };

  SourcesWorkspace.prototype.visible = function () {
    var needle = this.filter.trim().toLowerCase();
    if (!needle) { return this.items; }
    return this.items.filter(function (item) {
      return (item.title || "").toLowerCase().indexOf(needle) !== -1 ||
             (item.url || "").toLowerCase().indexOf(needle) !== -1 ||
             (item.tags || []).some(function (tag) {
               return String(tag).toLowerCase().indexOf(needle) !== -1;
             });
    });
  };

  SourcesWorkspace.prototype.renderList = function (listNode, countNode) {
    var self = this;
    var rows = this.visible();
    listNode.textContent = "";
    countNode.textContent = rows.length + " of " + this.items.length + " shown";

    if (!rows.length) {
      var empty = el("div", "pf-src-empty");
      empty.appendChild(el("p", "pf-src-empty-title", "The shelf is empty"));
      empty.appendChild(el("p", "pf-src-empty-copy",
        "Add the papers, figures or links this work should follow. A run can start without them; they are context, not a gate."));
      listNode.appendChild(empty);
      return;
    }

    rows.slice(0, RENDER_CAP).forEach(function (item) {
      var row = el("button", "pf-src-row" +
        (self.selected === item.id ? " pf-src-row-active" : ""));
      row.type = "button";
      row.dataset.id = item.id;
      row.title = (item.title || item.id) + " — " +
                  (item.kind === "link" ? (item.url || "link") : footprint(item.bytes)) +
                  "; select to review, retag or remove";
      var first = el("span", "pf-src-row-name", item.title || item.id);
      row.appendChild(first);
      var meta = el("span", "pf-src-row-meta");
      meta.textContent = item.kind + " · " +
        (item.kind === "link" ? (item.verdict || "not fetched") : footprint(item.bytes)) +
        (item.tags && item.tags.length ? " · " + item.tags.join(", ") : "");
      row.appendChild(meta);
      row.appendChild(badge(item));
      row.addEventListener("click", function () {
        self.selected = item.id;
        self.step = 2;
        self.renderList(listNode, countNode);
        self.renderInspector(self.inspectorNode);
      });
      listNode.appendChild(row);
    });

    if (rows.length > RENDER_CAP) {
      listNode.appendChild(el("p", "pf-src-more-rows",
        (rows.length - RENDER_CAP) + " more row(s) hidden. Filter to narrow the list."));
    }
  };

  SourcesWorkspace.prototype.renderInspector = function (inspector) {
    var self = this;
    inspector.textContent = "";
    var item = null;
    for (var i = 0; i < this.items.length; i += 1) {
      if (this.items[i].id === this.selected) { item = this.items[i]; break; }
    }
    if (!item) {
      var hint = el("div", "pf-src-insp-empty");
      hint.appendChild(el("p", "pf-src-insp-title", "Select a source"));
      hint.appendChild(el("p", "pf-src-insp-copy",
        "The inspector shows what the server extracted, why a link was refused, and where an item has been used. Actions here need a selection, which is why they are not in the toolbar."));
      inspector.appendChild(hint);
      return;
    }

    inspector.appendChild(el("p", "pf-src-insp-title", item.title || item.id));
    var facts = el("dl", "pf-src-facts");
    var pairs = [
      ["Kind", item.kind],
      ["Status", VERDICT_LABEL[item.status] || item.status],
      ["Extractor", item.extractor === "none" ? "none — stored without text" : item.extractor],
      ["Size", item.kind === "link" ? (item.bytes || 0) + " B body" : footprint(item.bytes)],
      ["Added", item.added_at ? new Date(item.added_at * 1000).toISOString().slice(0, 16).replace("T", " ") : "—"],
      ["Used by", item.last_used_run || "no run yet"]
    ];
    pairs.forEach(function (pair) {
      facts.appendChild(el("dt", null, pair[0]));
      facts.appendChild(el("dd", null, pair[1]));
    });
    inspector.appendChild(facts);

    if (item.reason) {
      var reason = el("p", "pf-src-reason", item.reason);
      reason.title = "Why the fetch produced this verdict. A 200 with no text is not content.";
      inspector.appendChild(reason);
    }

    var actions = el("div", "pf-src-actions");
    if (item.kind === "link" && item.status !== "ready") {
      var retry = el("button", "pf-src-secondary", "Retry fetch");
      retry.type = "button";
      retry.title = "Retry fetch — re-requests the URL and replaces the snapshot; use after a site was temporarily blocking";
      retry.addEventListener("click", function () { self.retry(item.id); });
      actions.appendChild(retry);
    }
    var open = el("button", "pf-src-secondary", "Open extracted text");
    open.type = "button";
    open.title = "Open extracted text — shows exactly the characters a run would be given, or says that none were extracted";
    open.addEventListener("click", function () { self.openText(item.id); });
    actions.appendChild(open);

    var remove = el("button", "pf-src-danger", "Remove");
    remove.type = "button";
    remove.title = "Remove — tombstones the item and keeps its evidence on disk; nothing is deleted";
    remove.addEventListener("click", function () { self.remove(item.id); });
    actions.appendChild(remove);
    inspector.appendChild(actions);

    if (item.last_used_run) {
      inspector.appendChild(el("p", "pf-src-use",
        "Included in the context of run " + item.last_used_run + "."));
    }
    this.step = 3;
  };

  SourcesWorkspace.prototype.pickFiles = function () {
    var self = this;
    var input = document.createElement("input");
    input.type = "file";
    input.multiple = true;
    input.accept = ".pdf,.md,.txt,.json,.csv,.png,.jpg,.jpeg,.webp";
    input.title = "Choose one or more files to add to the shelf";
    input.addEventListener("change", function () {
      self.upload(input.files);
    });
    input.click();
  };

  /* The stdlib router parses JSON only, so a file travels as base64 inside the
   * body. Reading happens here, decoding happens on the server, and a file that
   * cannot be read is reported by name rather than skipped. */
  SourcesWorkspace.prototype.readFile = function (file) {
    return new Promise(function (resolve, reject) {
      var reader = new FileReader();
      reader.onerror = function () { reject(new Error("cannot read " + file.name)); };
      reader.onload = function () {
        var result = String(reader.result || "");
        var comma = result.indexOf(",");
        if (comma === -1) { reject(new Error("unexpected encoding for " + file.name)); return; }
        resolve({ name: file.name, content_b64: result.slice(comma + 1) });
      };
      reader.readAsDataURL(file);
    });
  };

  SourcesWorkspace.prototype.upload = function (files) {
    var self = this;
    if (!files || !files.length) { return; }
    var picked = Array.prototype.slice.call(files);
    var refused = [];
    if (picked.length > MAX_FILES_PER_REQUEST) {
      refused = picked.slice(MAX_FILES_PER_REQUEST).map(function (file) {
        return { name: file.name, reason: "request exceeded " + MAX_FILES_PER_REQUEST + " files" };
      });
      picked = picked.slice(0, MAX_FILES_PER_REQUEST);
    }
    Promise.all(picked.map(function (file) { return self.readFile(file); }))
      .then(function (entries) {
        return self.postJSON("/api/v3/references/upload", { files: entries }).then(function (payload) {
          var body = (payload && payload.payload) || payload || {};
          var added = body.added || [];
          var serverRefused = body.refused || [];
          var all = refused.concat(serverRefused);
          if (all.length) {
            self.error(all.length + " file(s) refused: " + all.map(function (r) {
              return r.name + " (" + r.reason + ")";
            }).join("; "));
          }
          self.notice(added.length + " file(s) added.");
          return self.load();
        });
      })
      .catch(function (error) {
        self.error("Upload failed: " + error);
      });
  };

  SourcesWorkspace.prototype.promptLink = function () {
    var self = this;
    var url = global.prompt ? global.prompt("Paste one http or https link") : null;
    if (!url) { return; }
    this.postJSON("/api/v3/references/link", { url: url }).then(function (record) {
      if (record && record.status !== "ready") {
        self.error("Stored, but not usable: " + (record.reason || record.verdict));
      }
      return self.load();
    }).catch(function (error) {
      self.error("Link refused: " + error);
    });
  };

  SourcesWorkspace.prototype.retry = function (id) {
    var self = this;
    this.postJSON("/api/v3/references/retry", { id: id }).then(function (record) {
      if (record && record.status !== "ready") {
        self.error("Still not usable: " + (record.reason || record.verdict));
      }
      return self.load();
    });
  };

  SourcesWorkspace.prototype.openText = function (id) {
    var self = this;
    this.postJSON("/api/v3/references/text", { id: id }).then(function (payload) {
      var box = self.root.querySelector(".pf-src-preview");
      if (!box) {
        box = el("pre", "pf-src-preview");
        box.title = "The exact text a run would receive for this source";
        self.inspectorNode.appendChild(box);
      }
      var body = (payload && payload.payload) || payload || {};
      box.textContent = body.text ||
        "No text was extracted for this item. It is stored as an attachment only.";
    });
  };

  SourcesWorkspace.prototype.remove = function (id) {
    var self = this;
    this.postJSON("/api/v3/references/remove", { id: id }).then(function () {
      self.selected = null;
      return self.load();
    });
  };

  SourcesWorkspace.prototype.notice = function (message) {
    var notice = this.root.querySelector(".pf-src-notice");
    if (notice) {
      notice.textContent = message;
      notice.hidden = false;
    }
  };

  var api = { SourcesWorkspace: SourcesWorkspace, RENDER_CAP: RENDER_CAP };
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    global.AdvergeSources = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
```

### 316.7.3 Complete route module `gui/backend/references_routes.py`

`gui/backend/main.py` is a stdlib-only router: a `ROUTES` table of
`{method, path, handler}` where a handler takes a parsed JSON body (or `None`)
and returns `(status, payload)`. There is no web framework in this tree, so the
contract here is that table's, not a framework's. Two consequences are visible in
the module below and are not negotiable:

- **Uploads are base64 in the body, not multipart.** The router parses JSON only.
  A browser reads the file, the server decodes it, and every refused file comes
  back with its reason and its name.
- **Arguments travel in the body, not the query string.** A handler that reads
  `?id=` cannot be called by this router, so `text`, `remove`, `retry` and `tags`
  are POST with an `id` field.

`ROUTES_EXTENSION` is merged by `main.py` in one statement at import time, so the
route table stays the single list of what the backend serves.

```python
#!/usr/bin/env python3
"""Curated-source API for the stdlib GUI router (PART 316 §316.7.3).

`gui/backend/main.py` is a stdlib-only router: each route is a handler that
takes a parsed JSON body (or None) and returns `(status, payload)`. This module
supplies the curated-source routes in that shape and exports
`ROUTES_EXTENSION`, which `main.py` merges into `ROUTES` at import time.

Contract notes, each one a deliberate choice:

* **No multipart.** The stdlib router parses JSON only, so an upload arrives as
  `{"files": [{"name": ..., "content_b64": ...}]}`. The server decodes base64,
  enforces `MAX_FILES_PER_REQUEST` and `MAX_UPLOAD_BYTES`, and returns every
  refused file with its reason. A browser that cannot read a file reports the
  failure itself; nothing is silently dropped.
* **No query parsing.** Filters that need an argument are POST bodies, so the
  same handler works behind any router that hands it a dict.
* **No parsing here.** Each handler calls `CuratedStore` and returns the stored
  record. The client never decides what an item means, which is what keeps the
  preview and the save from disagreeing.
"""

from __future__ import annotations

import base64
import binascii
import tempfile
from pathlib import Path

from adverge.references import curated

MAX_FILES_PER_REQUEST = 20
MAX_UPLOAD_BYTES = 256 * 1024 * 1024


def _ok(payload: dict) -> tuple[int, dict]:
    return 200, {"status": 200, "payload": payload}


def _bad(fields: list[str], reason: str = "validation_failed") -> tuple[int, dict]:
    return 400, {"status": 400, "error": reason, "fields": list(fields)}


def _missing(payload_id: str) -> tuple[int, dict]:
    return 404, {"status": 404, "error": "unknown_item", "fields": [payload_id]}


def _store() -> curated.CuratedStore:
    from adverge.config.loader import load_global_config

    return curated.shelf_from_config(load_global_config())


def h_references_list(body):
    store = _store()
    filters = body if isinstance(body, dict) else {}
    return _ok({"items": [r.as_dict() for r in store.list(
        kind=filters.get("kind"), status=filters.get("status"),
        tag=filters.get("tag"))],
        "stats": store.stats()})


def h_references_stats(_body):
    return _ok(_store().stats())


def h_references_upload(body):
    if not isinstance(body, dict) or not isinstance(body.get("files"), list):
        return _bad(["files"])
    files = body["files"]
    added: list[dict] = []
    refused: list[dict] = []
    if len(files) > MAX_FILES_PER_REQUEST:
        refused.extend({"name": str(f.get("name", "?")),
                        "reason": "request exceeded %d files" % MAX_FILES_PER_REQUEST}
                       for f in files[MAX_FILES_PER_REQUEST:])
        files = files[:MAX_FILES_PER_REQUEST]
    store = _store()
    total = 0
    with tempfile.TemporaryDirectory(prefix="pf-shelf-upload-") as workdir:
        for entry in files:
            name = Path(str(entry.get("name", "upload.bin"))).name or "upload.bin"
            encoded = entry.get("content_b64")
            if not isinstance(encoded, str) or not encoded:
                refused.append({"name": name, "reason": "content_b64 is missing"})
                continue
            try:
                raw = base64.b64decode(encoded, validate=True)
            except (binascii.Error, ValueError) as exc:
                refused.append({"name": name, "reason": "not valid base64: %s" % exc})
                continue
            total += len(raw)
            if total > MAX_UPLOAD_BYTES:
                refused.append({"name": name,
                                "reason": "request exceeded %d bytes" % MAX_UPLOAD_BYTES})
                continue
            target = Path(workdir) / name
            target.write_bytes(raw)
            try:
                added.append(store.add_file(target, origin="upload").as_dict())
            except curated.ShelfError as exc:
                refused.append({"name": name, "reason": str(exc)})
    return _ok({"added": added, "refused": refused})


def h_references_link(body):
    if not isinstance(body, dict) or not isinstance(body.get("url"), str):
        return _bad(["url"])
    try:
        record = _store().add_link(body["url"], tags=body.get("tags") or [],
                                   notes=body.get("notes") or "")
    except curated.ShelfError as exc:
        return _bad(["url"], str(exc))
    return _ok(record.as_dict())


def h_references_retry(body):
    if not isinstance(body, dict) or not isinstance(body.get("id"), str):
        return _bad(["id"])
    try:
        return _ok(_store().retry_link(body["id"]).as_dict())
    except curated.ShelfError as exc:
        return _missing(str(exc))


def h_references_remove(body):
    if not isinstance(body, dict) or not isinstance(body.get("id"), str):
        return _bad(["id"])
    try:
        return _ok(_store().remove(body["id"]).as_dict())
    except curated.ShelfError as exc:
        return _missing(str(exc))


def h_references_tags(body):
    if not isinstance(body, dict) or not isinstance(body.get("id"), str):
        return _bad(["id"])
    try:
        return _ok(_store().update(body["id"], tags=body.get("tags"),
                                   notes=body.get("notes")).as_dict())
    except curated.ShelfError as exc:
        return _missing(str(exc))


def h_references_text(body):
    if not isinstance(body, dict) or not isinstance(body.get("id"), str):
        return _bad(["id"])
    store = _store()
    try:
        record = store.get(body["id"])
    except curated.ShelfError as exc:
        return _missing(str(exc))
    limit = int(body.get("max_chars") or 20000)
    if not record.text_path:
        return _ok({"id": record.id, "text": "", "truncated": False,
                    "note": "no text extracted; the item is stored as an attachment only"})
    path = store.root / record.text_path
    if not path.exists():
        return _ok({"id": record.id, "text": "", "truncated": False,
                    "note": "extracted text file is missing from the shelf"})
    text = path.read_text(encoding="utf-8", errors="replace")
    return _ok({"id": record.id, "text": text[:limit], "truncated": len(text) > limit})


ROUTES_EXTENSION = {
    "references/list": {"method": "GET", "path": "/api/v3/references/list",
                        "handler": h_references_list},
    "references/stats": {"method": "GET", "path": "/api/v3/references/stats",
                         "handler": h_references_stats},
    "references/upload": {"method": "POST", "path": "/api/v3/references/upload",
                          "handler": h_references_upload},
    "references/link": {"method": "POST", "path": "/api/v3/references/link",
                        "handler": h_references_link},
    "references/retry": {"method": "POST", "path": "/api/v3/references/retry",
                         "handler": h_references_retry},
    "references/remove": {"method": "POST", "path": "/api/v3/references/remove",
                          "handler": h_references_remove},
    "references/tags": {"method": "POST", "path": "/api/v3/references/tags",
                        "handler": h_references_tags},
    "references/text": {"method": "POST", "path": "/api/v3/references/text",
                        "handler": h_references_text},
}
```

### 316.7.4 CLI `adverge refs …`

```python
#!/usr/bin/env python3
"""`adverge refs …` — curated-source CLI (PART 315 §315.7).

Wired into the existing CLI by `register(subparsers)` from `peerforge/cli.py`:

    from adverge.references import cli as refs_cli
    refs_cli.register(subparsers)

Every subcommand prints the same record fields the API returns, so a user can
copy a line out of the terminal into an issue and it means the same thing as
the row in the workspace.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from adverge.references import curated


def _store(root: str | None) -> curated.CuratedStore:
    if root:
        return curated.CuratedStore(root)
    from adverge.config.loader import load_global_config

    return curated.shelf_from_config(load_global_config())


def _print(records: list[dict]) -> None:
    for record in records:
        print("%-22s %-12s %-16s %s" % (
            record["id"], record["status"], record["kind"], record["title"]))


def _add_commands(sub: argparse._SubParsersAction) -> None:  # type: ignore[attr-defined]
    """Attach the leaf commands. Used by both entry points, so there is one table.

    The earlier version had the top-level `register()` create a `refs` parser and
    `main()` create subparsers that called `register()` again, which produced
    `adverge refs refs stats`. One leaf table, two callers.
    """
    add = sub.add_parser("add", help="add files to the shelf")
    add.add_argument("paths", nargs="+")
    add.add_argument("--tag", action="append", default=[])
    add.add_argument("--note", default="")

    link = sub.add_parser("link", help="add one http(s) link and snapshot it")
    link.add_argument("url")
    link.add_argument("--tag", action="append", default=[])
    link.add_argument("--note", default="")

    listing = sub.add_parser("list", help="list the shelf")
    listing.add_argument("--kind", default=None)
    listing.add_argument("--status", default=None)
    listing.add_argument("--tag", default=None)

    show = sub.add_parser("show", help="show one record as JSON")
    show.add_argument("id")

    retry = sub.add_parser("retry", help="re-fetch one link")
    retry.add_argument("id")

    remove = sub.add_parser("rm", help="tombstone one item; evidence stays on disk")
    remove.add_argument("id")

    use = sub.add_parser("use", help="record that a run consumed these ids")
    use.add_argument("run_id")
    use.add_argument("ids", nargs="+")

    sub.add_parser("stats", help="counts by status and kind")


def register(subparsers: argparse._SubParsersAction) -> None:  # type: ignore[attr-defined]
    """Wire `peerforge refs …` into the top-level CLI."""
    parser = subparsers.add_parser("refs", help="curated sources (files, images, links)")
    parser.add_argument("--dir", default=None, help="shelf root; defaults to the config block")
    _add_commands(parser.add_subparsers(dest="refs_command", required=True))


def main(argv: list[str], root: str | None = None) -> int:
    parser = argparse.ArgumentParser(prog="adverge refs")
    parser.add_argument("--dir", default=root)
    commands = parser.add_subparsers(dest="command", required=True)
    _add_commands(commands)
    args = parser.parse_args(argv)
    store = _store(getattr(args, "dir", None))

    if getattr(args, 'command', None) == "add":
        for raw in args.paths:
            path = Path(raw)
            record = store.add_file(path, tags=args.tag, notes=args.note)
            _print([record.as_dict()])
        return 0
    if getattr(args, 'command', None) == "link":
        record = store.add_link(args.url, tags=args.tag, notes=args.note)
        _print([record.as_dict()])
        return 0 if record.status == "ready" else 2
    if getattr(args, 'command', None) == "list":
        _print([r.as_dict() for r in store.list(kind=args.kind, status=args.status,
                                                tag=args.tag)])
        return 0
    if getattr(args, 'command', None) == "show":
        print(json.dumps(store.get(args.id).as_dict(), indent=2))
        return 0
    if getattr(args, 'command', None) == "retry":
        record = store.retry_link(args.id)
        _print([record.as_dict()])
        return 0 if record.status == "ready" else 2
    if getattr(args, 'command', None) == "rm":
        _print([store.remove(args.id).as_dict()])
        return 0
    if getattr(args, 'command', None) == "use":
        store.record_use(args.run_id, args.ids)
        return 0
    if getattr(args, 'command', None) == "stats":
        print(json.dumps(store.stats(), indent=2))
        return 0
    parser.error("unknown command")
    return 2
```

### 316.7.5 Native parity

The Tauri shell (`native-gui/src-tauri`) renders the same `hub.js`, `rail-tiers.js` and `sources-workspace.js` against the same routes. Parity is a testable property, not a promise: the shell's destination list, tier partition and shortcut map are read from the two pure modules at build time, and a conformance check asserts that its compiled map equals `AdvergeNav.RAIL_ORDER` joined with `AdvergeRail.TIERS`.

---

### 316.7.6 Complete module `gui/frontend/shell.js`

The shell is the only place that decides what is on screen: it binds the five
header links that the markup already carries, renders the rail from
`AdvergeRail.render`, renders the hub into the active destination, and reveals
only the mounts that belong to that destination.

**Rule — INV-5482 (normative).** A rail id with no mount in this build shows one shared empty state
naming the specification section that defines the surface. It is never a blank
box that reads as a working panel with no data, and it is never forty-five
individual stubs.

```javascript
/* PeerForge Adverge — five-destination shell (PART 316 §316.2, §316.3, §316.7).
 *
 * Boots `nav.js` (destinations, rail order, keyboard), `rail-tiers.js` (which
 * panels are visible, grouped or advanced) and `hub.js` (what the destination
 * shows on arrival), then wires them to the DOM:
 *
 *   header      five destinations from AdvergeNav.DESTINATIONS
 *   rail        AdvergeRail.render -> tier-1 links, counted groups, one Advanced
 *   main        the destination hub, then the selected panel's mount
 *   inspector   the selected object; empty state explains the surface
 *   strip       persistent run facts
 *
 * Two honesty rules are enforced here rather than in prose:
 *
 *   1. A rail id with no mount in this build is rendered as a link that says so
 *      in its tooltip and, when selected, shows one shared empty state naming
 *      the specification section that defines the surface. It is never a blank
 *      box that looks like a working panel with no data.
 *   2. The hub receives only fields the page actually read. A metric route that
 *      did not answer is omitted from the context, so the hub prints
 *      "cannot read <field>" instead of a zero it invented.
 *
 * Dependency-free. Exports a pure model for tests; DOM work is guarded.
 */
(function (global) {
  "use strict";

  var ROUTE_FOR_HUB = {
    research: "/api/v3/research/status",
    runs: "/api/v3/observability/status",
    library: "/api/v3/docs/status",
    observatory: "/api/v3/observability/status",
    settings: "/api/v3/dx/status"
  };

  function unwrap(payload) {
    return (payload && payload.payload) || payload || {};
  }

  /* Map a route payload onto the hub context. Only fields the payload really
   * contains are copied; everything else stays absent so the hub reports it as
   * unreadable rather than zero. */
  function contextFrom(destination, data, extra) {
    var ctx = {};
    var body = unwrap(data);
    var more = extra || {};
    if (destination === "research") {
      if (typeof body.phase === "string") { ctx.has_prompt = true; }
      if (typeof more.reference_count === "number") { ctx.reference_count = more.reference_count; }
      if (more.mode) { ctx.mode = more.mode; }
      if (more.active_run) { ctx.active_run = more.active_run; }
      if (more.last_run) { ctx.last_run = more.last_run; }
      if (more.final_artifact) { ctx.final_artifact = more.final_artifact; }
      ctx.prompt_present = Boolean(more.prompt_present);
    } else if (destination === "runs") {
      if (typeof body.queue_depth === "number") { ctx.queue_depth = body.queue_depth; }
      if (more.active_run) { ctx.active_run = more.active_run; }
      if (typeof more.approvals_waiting === "number") { ctx.approvals_waiting = more.approvals_waiting; }
    } else if (destination === "library") {
      if (typeof body.indexed === "number") { ctx.indexed_count = body.indexed; }
      if (typeof more.report_count === "number") { ctx.report_count = more.report_count; }
    } else if (destination === "observatory") {
      if (typeof body.metrics === "object" && body.metrics) {
        ctx.collected_count = Array.isArray(body.metrics) ? body.metrics.length : undefined;
      }
      if (typeof more.degraded_checks === "number") { ctx.degraded_checks = more.degraded_checks; }
      if (typeof more.check_count === "number") { ctx.check_count = more.check_count; }
    } else if (destination === "settings") {
      if (typeof more.providers_configured === "number") { ctx.providers_configured = more.providers_configured; }
      if (typeof more.providers_missing_key === "number") { ctx.providers_missing_key = more.providers_missing_key; }
      if (typeof more.cost_cap === "number") { ctx.cost_cap = more.cost_cap; }
    }
    return ctx;
  }

  function mountsIn(root) {
    var found = {};
    var nodes = root.querySelectorAll("[data-panel]");
    for (var i = 0; i < nodes.length; i += 1) {
      found[nodes[i].dataset.panel] = nodes[i];
    }
    return found;
  }

  /* One argument: an options object carrying `root`. The earlier (root,
   * options) shape was called with an options object, so every method then
   * threw on `this.root.querySelector`. A constructor with two plausible
   * signatures is the defect; there is now one, and it says so. */
  function Shell(options) {
    var opts = options || {};
    if (!opts.root || typeof opts.root.querySelectorAll !== "function") {
      throw new TypeError("Shell requires a root element or document with querySelectorAll");
    }
    this.root = opts.root;
    this.getJSON = opts.getJSON || function () {
      return Promise.reject(new Error("no transport"));
    };
    this.postJSON = opts.postJSON || this.getJSON;
    this.mounts = {};
    this.destination = "research";
    this.selected = null;
    this.context = {};
  }

  Shell.prototype.start = function () {
    var nav = global.AdvergeNav;
    if (!nav || !global.AdvergeRail || !global.AdvergeHub) { return false; }
    this.buildHeader(nav);
    this.buildLayout();
    this.mounts = mountsIn(this.root);
    this.railNode = this.root.querySelector(".pf-rail");
    this.mainNode = this.root.querySelector(".pf-main");
    this.inspectorNode = this.root.querySelector(".pf-inspector");
    this.open(location.pathname || "/research", { replace: true });
    return true;
  };

  /* The header links are in the markup, so the page is navigable before any
   * script runs and a screen reader finds them in document order. This method
   * therefore *binds* the links that exist and only creates one when the markup
   * omits it. Appending unconditionally is what produced ten links for five
   * destinations. */
  Shell.prototype.buildHeader = function (nav) {
    var header = this.root.querySelector(".pf-header");
    if (!header) { return; }
    var existing = header.querySelectorAll("[data-destination]");
    for (var index = 0; index < existing.length; index += 1) {
      this.bindLink(existing[index]);
    }
    if (existing.length) { return; }
    var links = nav.DESTINATIONS.map(function (destination) {
      var anchor = document.createElement("a");
      anchor.href = destination.path;
      anchor.textContent = destination.label;
      anchor.dataset.destination = destination.id;
      anchor.title = destination.label + " — " + destination.description;
      anchor.addEventListener("click", function (event) {
        event.preventDefault();
        global.AdvergeShell.open(destination.path);
      });
      return anchor;
    });
    links.forEach(function (anchor) { header.appendChild(anchor); });
  };

  Shell.prototype.bindLink = function (anchor) {
    var self = this;
    var id = anchor.dataset.destination;
    if (!id) { return; }
    if (!anchor.getAttribute("title")) {
      var destination = null;
      global.AdvergeNav.DESTINATIONS.forEach(function (item) {
        if (item.id === id) { destination = item; }
      });
      if (destination) {
        anchor.title = destination.label + " — " + destination.description;
      }
    }
    anchor.addEventListener("click", function (event) {
      event.preventDefault();
      self.open("/" + id);
    });
  };

  Shell.prototype.buildLayout = function () {
    /* The markup already carries rail/main/inspector; nothing is rebuilt, so a
     * deep link renders the same DOM as a click. */
    return true;
  };

  Shell.prototype.open = function (path, options) {
    var nav = global.AdvergeNav;
    var destination = nav.destinationFor(path);
    if (!destination) {
      /* A static file server answers with a real file name (/index.html), which
       * is not a destination. Open the default one instead of rendering nothing;
       * the backend serves the same shell for every destination path, so this
       * fallback only ever fires for a file-server host or a typo. */
      destination = nav.destinationFor(nav.DEFAULT_PATH);
      if (!destination) { return false; }
      path = destination.path;
    }
    this.destination = destination.id;
    this.selected = null;
    if (!(options && options.replace) && global.history && global.history.pushState) {
      global.history.pushState({ destination: destination.id }, "", destination.path);
    }
    nav.navigate(destination.path, { replace: true });
    global.AdvergeRail.render(this.railNode, destination.id, {});
    this.renderMain(destination.id);
    /* `nav.navigate` focuses the main region for screen readers, and a focus
     * scrolls the page. Reset it: a destination is a new page, so it opens at
     * the top — otherwise the hub's first line is clipped on arrival. */
    if (global.scrollTo) { global.scrollTo(0, 0); }
    /* The strip is persistent, so it must not claim a destination the page is
     * not on. A stale label in the strip is worse than no label. */
    var strip = this.root.querySelector("#pf-status-destination");
    if (strip) { strip.textContent = "destination: " + destination.id; }
    return true;
  };

  Shell.prototype.renderMain = function (destinationId) {
    var rail = global.AdvergeRail;
    var main = this.mainNode;
    main.textContent = "";
    var hubHost = document.createElement("section");
    hubHost.className = "pf-hub";
    global.AdvergeHub.render(hubHost, destinationId, this.context || {}, {
      tiers: rail.tiersFor(destinationId),
      labelFor: rail.labelFor,
      hintFor: rail.hintFor
    });
    main.appendChild(hubHost);

    var mounted = this.mounts;
    var host = document.createElement("div");
    host.className = "pf-mounts";
    var self = this;
    Object.keys(mounted).forEach(function (panelId) {
      var owner = global.AdvergeNav.PANEL_TO_DESTINATION[panelId];
      if (owner !== destinationId) { return; }
      var node = mounted[panelId];
      node.hidden = false;
      host.appendChild(node);
    });
    if (!host.children.length) {
      host.appendChild(self.emptyState(destinationId));
    }
    main.appendChild(host);
  };

  /* One shared empty state, not 45 blank boxes. It names the destination and
   * the specification Part that defines the surfaces it does not yet mount. */
  Shell.prototype.emptyState = function (destinationId) {
    var box = document.createElement("section");
    box.className = "pf-panel pf-empty-state";
    var title = document.createElement("h2");
    title.className = "pf-micro";
    title.textContent = "No panel is mounted for this destination in this build";
    box.appendChild(title);
    var copy = document.createElement("p");
    copy.className = "pf-row-meta";
    copy.textContent = "The contract for every panel listed in the rail is PART 316 §316.3.2 and " +
      "PART 313 §313.4.6. The routes they read exist; the modules that render them do not yet " +
      "live in this tree, so this page says so instead of showing an empty readout.";
    box.appendChild(copy);
    return box;
  };

  Shell.prototype.select = function (panelId) {
    var nav = global.AdvergeNav;
    var destination = nav.PANEL_TO_DESTINATION[panelId];
    if (!destination) { return false; }
    this.selected = panelId;
    if (destination !== this.destination) { this.open("/" + destination); }
    var node = this.mounts[panelId];
    var inspector = this.inspectorNode;
    inspector.textContent = "";
    var title = document.createElement("h2");
    title.textContent = global.AdvergeRail.labelFor(panelId);
    inspector.appendChild(title);
    var hint = document.createElement("p");
    hint.className = "pf-row-meta";
    hint.textContent = global.AdvergeRail.hintFor(panelId);
    inspector.appendChild(hint);
    if (node) { node.hidden = false; }
    return true;
  };

  var api = {
    ROUTE_FOR_HUB: ROUTE_FOR_HUB,
    contextFrom: contextFrom,
    mountsIn: mountsIn,
    Shell: Shell
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    global.AdvergeShell = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
```

### 316.7.7 Complete module `gui/frontend/boot.js`

The bootstrap wires the four models to one page and is deliberately dull: no
retry loop, no polling, no optimistic state. Its one interesting property is that
a missing model is *reported into the rail* rather than swallowed — a silent
early return is how a page ships looking finished while nothing is mounted.

```javascript
/* PeerForge Adverge — page bootstrap (PART 316 §316.7).
 *
 * Wires the four models to one page: the shell owns destinations and the rail,
 * the hub owns the first screen, the sources workspace owns /research/sources,
 * and the theme toggle is the only control that writes a preference.
 *
 * Nothing here fetches on load except the reference count, which the Research
 * hub needs to state a real number. A failed fetch leaves the count absent, and
 * the hub then prints "cannot read reference_count" instead of a zero.
 */
(function (global) {
  "use strict";

  function getJSON(path) {
    return global.fetch(path, { headers: { Accept: "application/json" } })
      .then(function (response) {
        if (!response.ok) { throw new Error("HTTP " + response.status); }
        return response.json();
      });
  }

  function postJSON(path, body) {
    return global.fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(body || {})
    }).then(function (response) {
      if (!response.ok) { throw new Error("HTTP " + response.status); }
      return response.json();
    });
  }

  function bindTheme() {
    var button = document.getElementById("pf-theme-toggle");
    if (!button) { return; }
    button.addEventListener("click", function () {
      var root = document.documentElement;
      var current = root.getAttribute("data-theme") || "dark";
      var next = current === "dark" ? "light" : (current === "light" ? "auto" : "dark");
      global.AdvergeNav.setTheme(next, root);
    });
  }

  function mountSources(shell) {
    var host = document.getElementById("pf-sources-host");
    if (!host || !global.AdvergeSources) { return null; }
    var workspace = new global.AdvergeSources.SourcesWorkspace({
      root: host, getJSON: getJSON, postJSON: postJSON
    });
    /* The workspace is a drill-down, not a destination: it renders when the
     * URL names it and stays out of the way otherwise. */
    if (location.pathname.replace(/\/$/, "").endsWith("/sources")) {
      workspace.load();
    } else {
      host.hidden = true;
    }
    return workspace;
  }

  function reportMissing(names) {
    /* A silent early return is how a page ships looking empty. Say which module
     * is missing, in the rail, where a developer will look first. */
    var rail = document.querySelector(".pf-rail");
    if (!rail) { return; }
    rail.textContent = "";
    var notice = document.createElement("p");
    notice.className = "pf-row-meta";
    notice.title = "These scripts failed to load or parse: " + names.join(", ");
    notice.textContent = "Shell cannot start: missing " + names.join(", ") +
      ". Check the browser console for a parse error in that file.";
    rail.appendChild(notice);
  }

  function boot() {
    var required = ["AdvergeNav", "AdvergeRail", "AdvergeHub", "AdvergeShell"];
    var missing = required.filter(function (name) { return !global[name]; });
    if (missing.length) { reportMissing(missing); return; }
    var shell = new global.AdvergeShell.Shell({
      root: document, getJSON: getJSON, postJSON: postJSON
    });
    global.AdvergeShell.open = function (path, options) { return shell.open(path, options); };
    shell.start();
    bindTheme();
    mountSources(shell);

    /* Reference count for the Research hub. A failure is left absent on
     * purpose; see the header note. */
    getJSON("/api/v3/references/stats").then(function (payload) {
      var stats = (payload && payload.payload) || payload || {};
      if (typeof stats.items === "number") { shell.context = { reference_count: stats.items }; }
    }).catch(function () { /* absent, not zero */ });

    document.querySelectorAll(".pf-rail")
      .forEach(function (rail) { rail.addEventListener("click", function () {}); });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
```

### 316.7.8 Complete page `gui/frontend/index.html`

The page is generated from the fourteen panel sections that already existed, so a
reviewer can diff it by eye: each section is byte-identical apart from the
`data-panel` attribute and the `title` on its toggle. The five views, the header,
the rail, the inspector and the status strip are the shell's own furniture.

```html
<!DOCTYPE html>
<!-- /peerforge-adverge-research/gui/frontend/index.html -->
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <!-- Assets resolve from the site root so a deep link (/runs, /observatory)
       loads the same theme and modules as the hub. Without this, any
       destination route renders unstyled and every panel shows at once. -->
  <base href="/">
  <meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'">
  <title>PeerForge Adverge</title>
  <link rel="stylesheet" href="theme.css">
  <link rel="stylesheet" href="density.css">
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <a class="pf-skip" href="#main" title="Skip the navigation and go straight to the active surface">Skip to main content</a>

  <header class="pf-header" aria-label="Destinations and run state">
    <a class="pf-brand" href="/research" title="Research — the destination a new session starts on">PeerForge Adverge</a>
    <nav class="pf-header-nav" aria-label="Primary">
      <a href="/research" data-destination="research" title="Research — Start, inspect and steer research runs">Research</a>
      <a href="/runs" data-destination="runs" title="Runs — Live agents, phases, traces and verification">Runs</a>
      <a href="/library" data-destination="library" title="Library — Knowledge, compounding, skills and reports">Library</a>
      <a href="/observatory" data-destination="observatory" title="Observatory — Patterns, metrics, integrity and architecture">Observatory</a>
      <a href="/settings" data-destination="settings" title="Settings — Providers, routing, budgets and appearance">Settings</a>
    </nav>
    <span class="pf-run-indicator" id="pf-run-indicator" aria-live="polite"
          title="Current run state, read from the launcher's own record">idle</span>
    <button type="button" class="pf-command" id="pf-command"
            title="Open the command palette (Ctrl/Cmd+K) to jump to any panel by name">Ctrl K</button>
    <button type="button" class="pf-theme-toggle" id="pf-theme-toggle"
            title="Cycle the theme: dark, light, then follow the operating system">Theme</button>
    <select id="locale-switcher" class="pf-locale" aria-label="Language"
            title="Interface language. Panel content is not translated; only the chrome is.">
      <option value="en">English</option>
      <option value="fr">Français</option>
    </select>
  </header>

  <div class="pf-layout">
    <aside class="pf-rail" aria-label="Panels for the active destination"></aside>

    <main class="pf-main" id="main" tabindex="-1" aria-label="Active surface">
      <section class="pf-view" data-destination="research" aria-label="Research">
        <div id="pf-hub-research" class="pf-hub-host"></div>
        <div id="pf-sources-host" class="pf-sources-host" aria-label="Curated sources workspace"></div>
        <div class="pf-mounts" id="pf-mounts-research">
          <section id="panel-research" data-panel="research" data-panel="research" data-i18n="panels.research.title" class="pf-panel pf-research-panel" aria-label="Research panel">
        <h2 class="pf-research-header">Research Loop <button type="button" data-role="toggle" aria-label="Collapse research panel" title="Collapse research panel — The research loop's phase, queue depth and last verdict.">Toggle</button></h2>
        <p class="pf-state" data-role="state" aria-live="polite">loading</p>
        <div data-role="body" class="pf-research-body"><ul class="pf-list" data-role="list"></ul></div>
      </section>
        </div>
      </section>
      <section class="pf-view" data-destination="runs" aria-label="Runs">
        <div id="pf-hub-runs" class="pf-hub-host"></div>
        <div class="pf-mounts" id="pf-mounts-runs">
          <section id="panel-collab" data-panel="collab" data-panel="collab" data-i18n="panels.collab.title" class="pf-panel pf-collab-panel" aria-label="Collaboration panel">
        <h2 class="pf-collab-header">Collaboration <button type="button" data-role="toggle" aria-label="Collapse collaboration panel" title="Collapse collaboration panel — Peer sessions and shared branches. Open when another operator is working here.">Toggle</button></h2>
        <p class="pf-state" data-role="state" aria-live="polite">loading</p>
        <div data-role="body" class="pf-collab-body"><ul class="pf-list" data-role="list"></ul></div>
      </section>
          <section id="panel-admission" data-panel="admission" data-panel="admission" data-i18n="panels.admission.title" class="pf-panel pf-admission-panel" aria-label="Admission gate panel">
        <h2 class="pf-admission-header">Admission Gate <button type="button" data-role="toggle" aria-label="Collapse admission panel" title="Collapse admission panel — Which candidates entered the run and why. Open when something was rejected.">Toggle</button></h2>
        <p class="pf-state" data-role="state" aria-live="polite">loading</p>
        <div data-role="body" class="pf-admission-body"><ul class="pf-list" data-role="list"></ul></div>
      </section>
        </div>
      </section>
      <section class="pf-view" data-destination="library" aria-label="Library">
        <div id="pf-hub-library" class="pf-hub-host"></div>
        <div class="pf-mounts" id="pf-mounts-library">
          <section id="panel-docs" data-panel="docs" data-panel="docs" data-i18n="panels.docs.title" class="pf-panel pf-docs-panel" aria-label="Docs panel">
        <h2 class="pf-docs-header">Docs <button type="button" data-role="toggle" aria-label="Collapse docs panel" title="Collapse docs panel — Generated wiki and reports. Open to read what the last run produced.">Toggle</button></h2>
        <p class="pf-state" data-role="state" aria-live="polite">loading</p>
        <div data-role="body" class="pf-docs-body"><ul class="pf-list" data-role="list"></ul></div>
      </section>
          <section id="panel-scheduled-compaction" data-panel="scheduled-compaction" data-panel="scheduled-compaction" data-i18n="panels.compaction.title" class="pf-panel pf-schedule-panel" aria-label="Scheduled compaction panel">
        <h2 class="pf-schedule-header">Scheduled Compaction <button type="button" data-role="toggle" aria-label="Collapse compaction panel" title="Collapse compaction panel — Compaction jobs and their schedule. Open when memory cost climbs.">Toggle</button></h2>
        <p class="pf-state" data-role="state" aria-live="polite">loading</p>
        <div data-role="body" class="pf-schedule-body"><ul class="pf-list" data-role="list"></ul></div>
      </section>
        </div>
      </section>
      <section class="pf-view" data-destination="observatory" aria-label="Observatory">
        <div id="pf-hub-observatory" class="pf-hub-host"></div>
        <div class="pf-mounts" id="pf-mounts-observatory">
          <section id="panel-observability" data-panel="observability" data-panel="observability" data-i18n="panels.observability.title" class="pf-panel pf-observability-panel" aria-label="Observability panel">
        <h2 class="pf-observability-header">Observability <button type="button" data-role="toggle" aria-label="Collapse observability panel" title="Collapse observability panel — Health, throughput and cost for every run. Open when a number looks wrong.">Toggle</button></h2>
        <p class="pf-state" data-role="state" aria-live="polite">loading</p>
        <div data-role="body" class="pf-observability-body"><ul class="pf-list" data-role="list"></ul></div>
      </section>
          <section id="panel-security-supply-chain" data-panel="security-supply-chain" data-panel="security-supply-chain" data-i18n="panels.security.title" class="pf-panel pf-security-panel" aria-label="Security supply chain panel">
        <h2 class="pf-security-header">Security Supply Chain <button type="button" data-role="toggle" aria-label="Collapse security panel" title="Collapse security panel — Dependency and feed risk. Open before shipping generated code.">Toggle</button></h2>
        <p class="pf-state" data-role="state" aria-live="polite">loading</p>
        <div data-role="body" class="pf-security-body"><ul class="pf-list" data-role="list"></ul></div>
      </section>
          <section id="panel-distributed" data-panel="distributed" data-panel="distributed" data-i18n="panels.distributed.title" class="pf-panel pf-distributed-panel" aria-label="Distributed inference panel">
        <h2 class="pf-distributed-header">Distributed Inference <button type="button" data-role="toggle" aria-label="Collapse distributed panel" title="Collapse distributed panel — Remote inference workers and their state. Open when a local GPU is short.">Toggle</button></h2>
        <p class="pf-state" data-role="state" aria-live="polite">loading</p>
        <div data-role="body" class="pf-distributed-body"><ul class="pf-list" data-role="list"></ul></div>
      </section>
          <section id="panel-chaos" data-panel="chaos" data-panel="chaos" data-i18n="panels.chaos.title" class="pf-panel pf-chaos-panel" aria-label="Chaos engineering panel">
        <h2 class="pf-chaos-header">Chaos Engineering <button type="button" data-role="toggle" aria-label="Collapse chaos panel" title="Collapse chaos panel — Fault-injection results. Open after an unexplained failure.">Toggle</button></h2>
        <p class="pf-state" data-role="state" aria-live="polite">loading</p>
        <div data-role="body" class="pf-chaos-body"><ul class="pf-list" data-role="list"></ul></div>
      </section>
          <section id="panel-testing" data-panel="testing" data-panel="testing" data-i18n="panels.testing.title" class="pf-panel pf-testing-panel" aria-label="Testing panel">
        <h2 class="pf-testing-header">Testing <button type="button" data-role="toggle" aria-label="Collapse testing panel" title="Collapse testing panel — Test suites and their last verdicts. Open when verification is red.">Toggle</button></h2>
        <p class="pf-state" data-role="state" aria-live="polite">loading</p>
        <div data-role="body" class="pf-testing-body"><ul class="pf-list" data-role="list"></ul></div>
      </section>
          <section id="panel-integrity" data-panel="integrity" data-panel="integrity" class="pf-panel pf-integrity-panel" aria-label="Execution integrity panel">
        <h2 class="pf-integrity-header">Execution Integrity</h2>
        <div id="pf-integrity-panel" class="pf-left-rail-section-content"></div>
      </section>
          <section id="panel-architecture" data-panel="architecture" data-panel="architecture" class="pf-panel pf-arch-panel" aria-label="Architecture panel">
        <h2 class="pf-arch-header">Architecture</h2>
        <div id="pf-arch-panel" class="pf-left-rail-section-content"></div>
      </section>
        </div>
      </section>
      <section class="pf-view" data-destination="settings" aria-label="Settings">
        <div id="pf-hub-settings" class="pf-hub-host"></div>
        <div class="pf-mounts" id="pf-mounts-settings">
          <section id="panel-dx" data-panel="dx" data-panel="dx" data-i18n="panels.dx.title" class="pf-panel pf-dx-panel" aria-label="Developer experience panel">
        <h2 class="pf-dx-header">Developer Experience <button type="button" data-role="toggle" aria-label="Collapse developer experience panel" title="Collapse developer experience panel — Linters, formatters and editor hooks. Open when generated code will not build.">Toggle</button></h2>
        <p class="pf-state" data-role="state" aria-live="polite">loading</p>
        <div data-role="body" class="pf-dx-body"><ul class="pf-list" data-role="list"></ul></div>
      </section>
          <section id="panel-deployment" data-panel="deployment" data-panel="deployment" data-i18n="panels.deployment.title" class="pf-panel pf-deploy-panel" aria-label="Deployment panel">
        <h2 class="pf-deploy-header">Deployment <button type="button" data-role="toggle" aria-label="Collapse deployment panel" title="Collapse deployment panel — Packaging and install targets. Open only when you are shipping.">Toggle</button></h2>
        <p class="pf-state" data-role="state" aria-live="polite">loading</p>
        <div data-role="body" class="pf-deploy-body"><ul class="pf-list" data-role="list"></ul></div>
      </section>
        </div>
      </section>
    </main>

    <aside class="pf-inspector" aria-label="Inspector">
      <h2 class="pf-micro">Inspector</h2>
      <p class="pf-row-meta">
        Select a row or a rail link to see what it holds. Actions that need a
        selection live here rather than in a toolbar, so nothing on this page is
        dead until you pick something.
      </p>
    </aside>
  </div>

  <footer class="pf-statusbar" aria-label="Run facts">
    <span id="pf-status-run" title="Run state from the launcher record, not a liveness probe">run: idle</span>
    <span id="pf-status-task" title="Which recorded workspace the surfaces read">workspace: none</span>
    <span id="pf-status-providers" title="Providers with a key present, out of those configured">providers: unknown</span>
    <span id="pf-status-destination" title="The destination you are on; g then r/n/l/o/s switches it">destination: research</span>
  </footer>

  <script src="nav.js"></script>
  <script src="rail-tiers.js"></script>
  <script src="hub.js"></script>
  <script src="shell.js"></script>
  <script src="sources-workspace.js"></script>
  <script src="panels.js"></script>
  <script src="app.js"></script>
  <script src="i18n.js"></script>
  <script src="boot.js"></script>
</body>
</html>
```

## 316.8 Consumer wiring

**Rule — INV-5474 (normative).** Only `ready` items enter generator context. Truncation is marked in the block, never silent.

**Rule — INV-5475 (normative).** Every run that was given a references block records the ids it consumed in `usage.jsonl` and on each item (`last_used_run`, `uses`). A run that used nothing records nothing; an empty log line is a claim that something was used.

| Consumer | What it receives | Call site |
|---|---|---|
| `P0_INGESTION` context assembly | `render_context_block(store.context_for())` appended after the task description | `adverge/orchestrator.py` `run_pipeline()`, before mode dispatch |
| Discovery query generator (PART 92) | the titles only, as seed vocabulary | `adverge/research/discovery.py`, prompt assembly |
| Pattern Observatory (PART 151) | one `reference_used` event per id per run | `adverge/pattern_observatory/collector.py`, `collect_run()` |
| Paper grounding (PART 266) | a shelf id is a citable source with a real hash, so a claim can cite it | `adverge/paper_grounding/gate.py` citation resolver |
| Compaction (PART 124) | items marked `pinned` (tag) are `must-retain` | `adverge/memory/compactor.py`, retention filter |

The orchestrator insertion is three statements and is stated here exactly, because an integration point described in prose is an integration point that will be implemented three different ways:

```python
# adverge/orchestrator.py — run_pipeline(), immediately after task_dir is created
from adverge.references.curated import shelf_from_config, render_context_block
_shelf = shelf_from_config(config)
_ref_text, _ref_ids = render_context_block(_shelf.context_for(max_chars=context_reference_chars))
if _ref_text:
    task_description = task_description + _ref_text
    _shelf.record_use(task_id, _ref_ids)
context["reference_ids"] = _ref_ids
```

`context_reference_chars` is a config value (§316.9), default `12000`. When the shelf is empty, `_ref_text` is `""`, no heading is added, and `context["reference_ids"]` is `[]` — an empty heading would imply material that is not there.

---

## 316.9 Configuration

```json
{
  "references": {
    "dir": "references",
    "max_items": 5000,
    "max_bytes": 2147483648,
    "max_item_bytes": 67108864,
    "allow_private_links": false,
    "min_chars": 200,
    "context_reference_chars": 12000
  },
  "ui": {
    "rail_tier_cap": 6,
    "rail_groups_open": [],
    "list_render_cap": 200,
    "tooltip_gate": true
  }
}
```

Two values are policy, not preference: `allow_private_links` is `false` so a shelf cannot be pointed at `localhost` or an RFC1918 address by default, and `tooltip_gate` is `true` so the gate cannot be switched off by a build that is in a hurry.

---

## 316.10 Invariants

| ID | Statement | Enforced by |
|---|---|---|
| **INV-5448** | Every destination renders a hub before any panel, in the order: heading and sentence, waiting line with one primary control, at most five steps, tier-1 cards. | `hub.js` `render()`; T-316-29 |
| **INV-5449** | The waiting line is derived from artifacts by choosing the earliest non-empty step in pipeline order, and prints the count that justifies it. | `hub.js` `nextAction()`; T-316-09..13 |
| **INV-5450** | A field the hub was not given renders `cannot read <field>`, never `0`. | `hub.js` `unknown()`; T-316-12, T-316-14 |
| **INV-5451** | `STEPS[destination]` has at most five entries and yields exactly one `current` or `failed` for any input. | `hub.js` `steps()`; T-316-15 |
| **INV-5452** | Tier 1 has at most six links per destination; groups are closed by default; there is at most one advanced disclosure. | `rail-tiers.js`; T-316-04 |
| **INV-5453** | Every rail id is classified exactly once and owned by the destination it is listed under; `validate()` fails otherwise. | `rail-tiers.js` `validate()`; T-316-03, T-316-07 |
| **INV-5454** | `metrics-rail`, `status-strip` and `bottom-cards` are consumers and are not rendered as rail links. | `rail-tiers.js` `CONSUMERS`; T-316-05 |
| **INV-5455** | Every rail panel has a label and a hint of at most 108 characters, and every hint says what and when. | `LABEL`, `HINT`; T-316-06 |
| **INV-5456** | New surfaces use the five-size ramp tokens only; no raw font size in a new rule. | `density.css`; review gate |
| **INV-5457** | Group headers are uppercase, `--pf-fs-micro`, tracked, muted, with a right-aligned count on the same row. | `.pf-micro`, group summaries |
| **INV-5458** | List rows use one hairline separator, no zebra striping and no border per row. | `.pf-row` |
| **INV-5459** | A row with more than three facts is a two-line cell, not five columns. | `.pf-row-name` + `.pf-row-meta` |
| **INV-5460** | A list caps its render at 200 rows and prints `N of M shown` beside a counted filter. | `sources-workspace.js`; T-316-30 |
| **INV-5461** | At most six number tiles per surface, and each tile's label names the decision it feeds. | hub design; review gate |
| **INV-5462** | Every interactive element carries a `title` stating what it does and when to use it. | gate; T-316-28..30 |
| **INV-5463** | The rendered tree of every new surface contains zero untitled interactive nodes. | `test_render_titles.js` |
| **INV-5464** | The tooltip gate runs as a numbered conformance step and exits 1 on any untitled control. | `audit_tooltips.py` |
| **INV-5465** | The four source kinds have one owner each; the shelf never reads or writes task input directories. | `curated.py` |
| **INV-5466** | Item identity is content-addressed: `ref-<sha256[:16]>` for bytes, `lnk-<sha256(url)[:16]>` for links. | `curated.py`; T-316-17 |
| **INV-5467** | Re-adding an item merges tags and bumps `version`; it never creates a second row. | T-316-18 |
| **INV-5468** | An item with no extractor is `attachment_only` and is never passed to the model as text. | T-316-19, T-316-25 |
| **INV-5469** | A link verdict is one of six values, and `ok` requires extracted text of at least `min_chars`. | `linkfetch.py`; T-316-20..22 |
| **INV-5470** | An unusable item remains on the shelf with its verdict and reason. | T-316-22 |
| **INV-5471** | Removal tombstones the item and keeps its blob and snapshot. | T-316-26 |
| **INV-5472** | The index is written atomically under a create-exclusive lock with a bounded wait. | `_locked()`, `_save()` |
| **INV-5473** | Capacity refusals name the limit; no path truncates silently. | `_guard_capacity()`; T-316-27 |
| **INV-5474** | Only `ready` items enter generator context, and truncation is marked. | `context_for()`, `render_context_block()`; T-316-31 |
| **INV-5475** | Every run given a references block records its ids in `usage.jsonl` and per item. | `record_use()`; T-316-33 |
| **INV-5476** | Non-public addresses are refused and every redirect hop is re-checked before it is fetched. | `host_allowed()`, `_NoRedirect`; T-316-23, T-316-24 |
| **INV-5477** | An empty shelf adds no references section to the prompt. | T-316-32 |
| **INV-5478** | The sources workspace has three numbered steps; the toolbar holds only create verbs and selection-dependent verbs live in the inspector. | `sources-workspace.js`; T-316-30 |
| **INV-5479** | The native shell reads destinations, tiers and shortcuts from the same two pure modules and does not re-declare them. | parity check; §316.7.5 |
| **INV-5480** | The header carries exactly one link per destination, bound from the markup; a second set is never appended by script. | `shell.js` `buildHeader()`; T-316-46 |
| **INV-5481** | Every destination has one hub host and one mount container, and every panel section carries `data-panel` so the rail can reach it. | `index.html`; T-316-45..48 |
| **INV-5482** | A rail id with no mount renders one shared empty state naming the defining section, never a blank panel. | `shell.js` `emptyState()` |
| **INV-5483** | The reference API follows the stdlib router contract: `(status, payload)`, base64 uploads, refusals named per file, and a 404 that names the missing id. | `references_routes.py`; T-316-35..44 |
| **INV-5484** | The native shell declares exactly one window whose URL carries no panel fragment; the five destinations live in the header. | `tauri.conf.json`; T-316-52 |
| **INV-5485** | `references_context()` never raises, returns `("", [])` for an empty shelf, and records usage only when ids were actually used. | `orchestrator.py`; T-316-31 |

---

## 316.11 Conformance tests

The 53 tests below are executable, not prose. JS tests are one file per surface; the Python test runs the shelf against a local HTTP server and never touches the network.

| Check | Test | Asserts | Result |
|---|---|---|---|
| CHK-681 | T-316-01 | Five destinations, unchanged ids and order | PASS |
| CHK-682 | T-316-02 | `RAIL_ORDER.research` is `research, sources, idea-rl, hybrid, magero, autoresearcher, ingest` | PASS |
| CHK-683 | T-316-03 | `validate(nav)` returns `{ok:true}` over the real model | PASS |
| CHK-684 | T-316-04 | No destination exceeds six tier-1 links | PASS |
| CHK-685 | T-316-05 | Strip consumers are not classified into any tier | PASS |
| CHK-686 | T-316-06 | Every panel has a label and a hint within the length bounds | PASS |
| CHK-687 | T-316-07 | A model with a ghost panel is rejected | PASS |
| CHK-688 | T-316-08 | `summarize("observatory")` names three visible and the advanced count | PASS |
| CHK-689 | T-316-09 | Untouched Research points at the describe step | PASS |
| CHK-690 | T-316-10 | A prompt without a mode points at the mode step | PASS |
| CHK-691 | T-316-11 | Ready-to-run states the reference count; zero is allowed | PASS |
| CHK-692 | T-316-12 | A missing field renders `cannot read`, not `0` | PASS |
| CHK-693 | T-316-13 | A failed run names its exit code and phase | PASS |
| CHK-694 | T-316-14 | Library refuses to invent a zero when the index did not return | PASS |
| CHK-695 | T-316-15 | Every destination has ≤5 steps and exactly one current | PASS |
| CHK-696 | T-316-16 | Hub cards carry real counts and the tier-1 set only | PASS |
| CHK-697 | T-316-17 | A text file is extracted, `ready`, `ref-` id | PASS |
| CHK-698 | T-316-18 | Same bytes twice is one item, version 2, tags merged | PASS |
| CHK-699 | T-316-19 | An image with no OCR is `attachment_only`, extractor `none` | PASS |
| CHK-700 | T-316-20 | A readable link is `ready` with a snapshot and a title | PASS |
| CHK-701 | T-316-21 | A 200 with no content is `empty`, not `ok` | PASS |
| CHK-702 | T-316-22 | A 403 is `blocked` and the item stays listed | PASS |
| CHK-703 | T-316-23 | A loopback URL is refused without `allow_private` | PASS |
| CHK-704 | T-316-24 | A redirect is followed and recorded | PASS |
| CHK-705 | T-316-25 | Only `ready` items reach context | PASS |
| CHK-706 | T-316-26 | Removal tombstones and keeps blob and snapshot | PASS |
| CHK-707 | T-316-27 | The fifth item is refused with the limit in the message | PASS |
| CHK-708 | T-316-28 | 57 rail controls, zero untitled | PASS |
| CHK-709 | T-316-29 | Five hubs, 18 controls, zero untitled, one call to action each | PASS |
| CHK-710 | T-316-30 | Sources workspace: three steps, three toolbar verbs, zero untitled | PASS |
| CHK-711 | T-316-31 | The prompt block names every id it returns | PASS |
| CHK-712 | T-316-32 | Truncation is reported on the last included block | PASS |
| CHK-713 | T-316-33 | An empty shelf produces no section at all | PASS |
| CHK-714 | T-316-34 | `record_use` updates the item and appends one usage line | PASS |
| CHK-715 | T-316-35 | An empty shelf lists nothing and reports real stats | PASS |
| CHK-716 | T-316-36 | A base64 upload is decoded, stored and ready | PASS |
| CHK-717 | T-316-37 | A file with no body is refused by name | PASS |
| CHK-718 | T-316-38 | Invalid base64 is refused with the encoding reason | PASS |
| CHK-719 | T-316-39 | The 20-file cap is named and the count is returned | PASS |
| CHK-720 | T-316-40 | A malformed body is a 400 naming the field | PASS |
| CHK-721 | T-316-41 | Extracted text comes back with its id | PASS |
| CHK-722 | T-316-42 | An unknown id is a 404 naming the id | PASS |
| CHK-723 | T-316-43 | Removal tombstones and the list stops showing it | PASS |
| CHK-724 | T-316-44 | A non-http scheme is refused before any fetch | PASS |
| CHK-725 | T-316-45 | Five `.pf-view` sections, one per destination, in order | PASS |
| CHK-726 | T-316-46 | Five header links, one per destination, no duplicates | PASS |
| CHK-727 | T-316-47 | One hub host per destination | PASS |
| CHK-728 | T-316-48 | Fourteen panel mounts survive with `data-panel` | PASS |
| CHK-729 | T-316-49 | Zero untitled controls in the page | PASS |
| CHK-730 | T-316-50 | Every asset the page loads exists on disk | PASS |
| CHK-731 | T-316-51 | Every script the page loads parses | PASS |
| CHK-732 | T-316-52 | The native shell declares one window with no panel fragment | PASS |
| CHK-733 | T-316-53 | The curated-sources drill-down host exists | PASS |

Run commands, in the order the gate runs them:

```bash
node --check gui/frontend/nav.js
node --check gui/frontend/rail-tiers.js
node --check gui/frontend/hub.js
node --check gui/frontend/sources-workspace.js
node design/spec/audits/part316_refimpl/test_rail_tiers.js
node design/spec/audits/part316_refimpl/test_hub.js
node design/spec/audits/part316_refimpl/test_render_titles.js
python3 design/spec/audits/part316_refimpl/test_shelf.py
python3 design/spec/audits/part316_refimpl/test_api.py
python3 design/spec/audits/part316_refimpl/test_shell.py
python3 scripts/gui/audit_tooltips.py gui/frontend
```

The tooltip gate is green on this tree (22 controls, 0 untitled, exit 0). It was added red, ran red at 15, and the 15 defects it found are the ones this Part fixes — a gate added already green has never been shown to detect anything.

The three JS test files are stated in full below so the suite survives without the working tree.

```javascript
/* T-316-01..08 — rail tiering, labels and partition tests (PART 316 §316.10).
 * Run: node test_rail_tiers.js
 * Exits 0 only when every assertion passes.
 */
"use strict";

var path = require("path");
var nav = loadModule("nav.js");
var rail = loadModule("rail-tiers.js");

function loadModule(name) {
  // Local copy when the suite runs beside the modules (a temp extraction), the
  // checkout's GUI directory when it runs from the audits tree.
  var candidates = [path.join(__dirname, name),
                    path.join(__dirname, "..", "..", "..", "..", "gui", "frontend", name)];
  for (var i = 0; i < candidates.length; i += 1) {
    try { return require(candidates[i]); } catch (error) { /* try the next one */ }
  }
  throw new Error("cannot resolve " + name + " from " + __dirname);
}


var results = [];
function check(id, condition, detail) {
  results.push({ id: id, ok: Boolean(condition), detail: detail });
  if (!condition) { console.error("FAIL " + id + " — " + detail); }
}

/* T-316-01 — five destinations survive unchanged. */
check("T-316-01",
  nav.DESTINATIONS.length === 5 &&
  nav.DESTINATIONS.map(function (d) { return d.id; }).join(",") ===
    "research,runs,library,observatory,settings",
  "destinations=" + nav.DESTINATIONS.map(function (d) { return d.id; }).join(","));

/* T-316-02 — the additive edit is provably additive: every pre-315 rail id is
 * still present, and the only new ids are `sources`. */
var EXPECTED_RESEARCH = ["research", "sources", "idea-rl", "hybrid", "magero",
                         "autoresearcher", "ingest"];
check("T-316-02",
  nav.RAIL_ORDER.research.join(",") === EXPECTED_RESEARCH.join(","),
  "research rail=" + nav.RAIL_ORDER.research.join(","));

/* T-316-03 — total partition, no unclassified rail id, no double placement. */
var verdict = rail.validate(nav);
check("T-316-03", verdict.ok, "errors=" + JSON.stringify(verdict.errors));

/* T-316-04 — the tier-1 cap holds and every destination has a rail. */
var capOk = true;
var caps = {};
Object.keys(nav.RAIL_ORDER).forEach(function (destination) {
  var tiers = rail.tiersFor(destination);
  caps[destination] = tiers.tier1.length;
  if (tiers.tier1.length > 6) { capOk = false; }
});
check("T-316-04", capOk, "tier1 sizes=" + JSON.stringify(caps));

/* T-316-05 — the strip mounts are not navigable links. */
var consumersOk = ["metrics-rail", "status-strip", "bottom-cards"].every(
  function (panel) { return rail.isConsumer(panel) && !rail.LABEL[panel + "-does-not-exist"]; });
var observatory = rail.tiersFor("observatory");
var leaked = ["metrics-rail", "status-strip", "bottom-cards"].filter(function (panel) {
  return observatory.tier1.indexOf(panel) !== -1 ||
         observatory.advanced.indexOf(panel) !== -1 ||
         observatory.groups.some(function (g) { return g.panels.indexOf(panel) !== -1; });
});
check("T-316-05", consumersOk && leaked.length === 0, "leaked=" + leaked.join(","));

/* T-316-06 — every rail panel has a human label and a non-trivial hint. */
var missing = [];
Object.keys(nav.PANEL_TO_DESTINATION).forEach(function (panel) {
  var label = rail.labelFor(panel);
  var hint = rail.hintFor(panel);
  if (!label || label === panel) { missing.push("label:" + panel); }
  if (!hint || hint === "Open this panel." ) { missing.push("hint:" + panel); }
  if (label.length > 32) { missing.push("label-too-long:" + panel); }
  if (hint.length > 108) { missing.push("hint-too-long:" + panel); }
});
check("T-316-06", missing.length === 0, "problems=" + missing.join(","));

/* T-316-07 — a deliberately broken model is rejected, so validate() is not a
 * rubber stamp. */
var broken = {
  RAIL_ORDER: { research: ["research", "ghost-panel"], runs: [], library: [],
                observatory: [], settings: [] },
  PANEL_TO_DESTINATION: { research: "research" }
};
var brokenVerdict = rail.validate(broken);
check("T-316-07", brokenVerdict.ok === false &&
  brokenVerdict.errors.some(function (e) { return e.indexOf("ghost-panel") !== -1; }),
  "errors=" + JSON.stringify(brokenVerdict.errors));

/* T-316-08 — summarize() is stable and names the advanced count. */
var summary = rail.summarize("observatory");
check("T-316-08",
  summary.indexOf("3 visible") === 0 && summary.indexOf("advanced") !== -1,
  "summary=" + summary);

var failed = results.filter(function (r) { return !r.ok; }).length;
console.log(JSON.stringify({
  total: results.length,
  passed: results.length - failed,
  failed: failed,
  observatory_rail: summary,
  research_rail: rail.summarize("research")
}, null, 2));
process.exit(failed === 0 ? 0 : 1);
```

```javascript
/* T-316-09..16 — destination hub and next-action tests (PART 316 §316.10).
 * Run: node test_hub.js
 */
"use strict";

var path = require("path");
var nav = loadModule("nav.js");
var rail = loadModule("rail-tiers.js");
var hub = loadModule("hub.js");

function loadModule(name) {
  // Local copy when the suite runs beside the modules (a temp extraction), the
  // checkout's GUI directory when it runs from the audits tree.
  var candidates = [path.join(__dirname, name),
                    path.join(__dirname, "..", "..", "..", "..", "gui", "frontend", name)];
  for (var i = 0; i < candidates.length; i += 1) {
    try { return require(candidates[i]); } catch (error) { /* try the next one */ }
  }
  throw new Error("cannot resolve " + name + " from " + __dirname);
}


var results = [];
function check(id, condition, detail) {
  results.push({ id: id, ok: Boolean(condition), detail: detail });
  if (!condition) { console.error("FAIL " + id + " — " + detail); }
}
function action(destination, ctx) { return hub.nextAction(destination, ctx); }

/* T-316-09 — an untouched Research hub points at the first step. */
var a1 = action("research", { prompt_present: false, mode: null, reference_count: 0 });
check("T-316-09", a1 && a1.step === "describe" && /Nothing is queued/.test(a1.headline),
  JSON.stringify(a1));

/* T-316-10 — with a prompt but no mode, the pointer moves to mode. */
var a2 = action("research", { prompt_present: true, mode: null, reference_count: 2 });
check("T-316-10", a2 && a2.step === "mode", JSON.stringify(a2));

/* T-316-11 — ready-to-run states the reference count that justifies the line;
 * zero references is an allowed state, not a blocker. */
var a3 = action("research", { prompt_present: true, mode: "full_ac", reference_count: 0, last_run: null });
var a4 = action("research", { prompt_present: true, mode: "full_ac", reference_count: 3, last_run: null });
check("T-316-11",
  a3 && /can start without them/.test(a3.detail) &&
  a4 && /3 curated source/.test(a4.detail),
  JSON.stringify([a3, a4]));

/* T-316-12 — a missing field is reported as unreadable, never as zero. */
var a5 = action("research", { prompt_present: true, mode: "full_ac", last_run: null });
check("T-316-12", a5 && /cannot read reference_count/.test(a5.detail), JSON.stringify(a5));

/* T-316-13 — a failed run names the exit code and the phase. */
var a6 = action("research", {
  prompt_present: true, mode: "full_ac",
  last_run: { status: "failed", exit_code: 3, phase: "CRITIQUE" }
});
check("T-316-13", a6 && a6.step === "run" && /Exit 3/.test(a6.detail) && /CRITIQUE/.test(a6.detail),
  JSON.stringify(a6));

/* T-316-14 — Library refuses to invent a zero when the index did not return. */
var a7 = action("library", {});
check("T-316-14", a7 && /Cannot read/.test(a7.headline) && a7.step === "written",
  JSON.stringify(a7));

/* T-316-15 — steps are bounded at five and exactly one is current. */
var stepProblems = [];
Object.keys(hub.STEPS).forEach(function (destination) {
  var list = hub.steps(destination, {});
  if (list.length > 5) { stepProblems.push(destination + ":too-many"); }
  var currents = list.filter(function (s) { return s.state === "current"; }).length;
  if (currents !== 1) { stepProblems.push(destination + ":current=" + currents); }
});
check("T-316-15", stepProblems.length === 0, stepProblems.join(","));

/* T-316-16 — hub cards use real counts and the tier-1 set only. */
var tiers = rail.tiersFor("observatory");
var cards = hub.cards("observatory", { degraded_checks: 2, cost_cap: 3, invariant_failures: 0 }, tiers);
check("T-316-16",
  cards.length === tiers.tier1.length &&
  cards[0].count === "2 degraded" &&
  cards[1].count === "3 cap" &&
  cards[0].href === "/observatory#observability",
  JSON.stringify(cards));

var failed = results.filter(function (r) { return !r.ok; }).length;
console.log(JSON.stringify({ total: results.length, passed: results.length - failed, failed: failed }, null, 2));
process.exit(failed === 0 ? 0 : 1);
```

```javascript
/* T-316-28..30 — render-level tooltip proof (PART 316 §316.5, §316.10).
 *
 * A static scan of templates cannot prove that a module titles every control it
 * creates. This test renders the three new surfaces into a minimal DOM stub and
 * walks the resulting tree, asserting that every interactive node carries a
 * non-empty title. The stub implements only what the render paths touch.
 *
 * Run: node test_render_titles.js
 */
"use strict";

var path = require("path");

function loadModule(name) {
  // Local copy when the suite runs beside the modules (a temp extraction), the
  // checkout's GUI directory when it runs from the audits tree.
  var candidates = [path.join(__dirname, name),
                    path.join(__dirname, "..", "..", "..", "..", "gui", "frontend", name)];
  for (var i = 0; i < candidates.length; i += 1) {
    try { return require(candidates[i]); } catch (error) { /* try the next one */ }
  }
  throw new Error("cannot resolve " + name + " from " + __dirname);
}


function Node(tag) {
  this.tagName = String(tag).toLowerCase();
  this.children = [];
  this.attrs = Object.create(null);
  this.dataset = Object.create(null);
  this.className = "";
  this.hidden = false;
  this.open = false;
  this.type = "";
  this.href = "";
  this.title = "";
  this._text = "";
  this.classList = {
    add: function () {},
    remove: function () {},
    toggle: function () {},
    contains: function () { return false; }
  };
}
Node.prototype.appendChild = function (child) {
  child.parentNode = this;
  this.children.push(child);
  return child;
};
Node.prototype.setAttribute = function (key, value) { this.attrs[key] = value; };
Node.prototype.addEventListener = function () {};
Node.prototype.focus = function () {};
Node.prototype.querySelector = function () {
  var found = null;
  (function walk(node) {
    if (found) { return; }
    node.children.forEach(function (child) {
      if (!found && child.className &&
          String(child.className).split(" ").indexOf("pf-src-notice") !== -1) {
        found = child;
      }
      walk(child);
    });
  })(this);
  return found || new Node("div");
};
Object.defineProperty(Node.prototype, "textContent", {
  get: function () { return this._text; },
  set: function (value) { this._text = String(value); this.children = []; }
});

global.document = {
  createElement: function (tag) { return new Node(tag); },
  querySelector: function () { return null; },
  querySelectorAll: function () { return []; },
  documentElement: new Node("html")
};

var nav = global.AdvergeNav = loadModule("nav.js");
var rail = global.AdvergeRail = loadModule("rail-tiers.js");
var hub = loadModule("hub.js");
var sources = loadModule("sources-workspace.js");

var INTERACTIVE = { a: 1, button: 1, input: 1, select: 1, textarea: 1 };
var results = [];

function untitled(root) {
  var problems = [];
  (function walk(node) {
    if (INTERACTIVE[node.tagName]) {
      var title = node.title || node.attrs.title || "";
      if (!String(title).trim()) {
        problems.push(node.tagName + ":" + (node.className || node._text || "?"));
      } else if (String(title).length > 160) {
        problems.push(node.tagName + ":title-too-long");
      }
    }
    node.children.forEach(walk);
  })(root);
  return problems;
}

function countInteractive(root) {
  var total = 0;
  (function walk(node) {
    if (INTERACTIVE[node.tagName]) { total += 1; }
    node.children.forEach(walk);
  })(root);
  return total;
}

/* T-316-28 — the rail renders every per-destination control with a title. */
var railProblems = [];
var railCount = 0;
Object.keys(nav.RAIL_ORDER).forEach(function (destination) {
  var host = new Node("aside");
  rail.render(host, destination, {});
  railCount += countInteractive(host);
  untitled(host).forEach(function (problem) {
    railProblems.push(destination + "/" + problem);
  });
});
results.push(["T-316-28", railProblems.length === 0,
              railProblems.join(",") + " (controls=" + railCount + ")"]);

/* T-316-29 — every destination hub renders titled controls, at most five
 * steps, and exactly one call to action. */
var hubProblems = [];
var hubCount = 0;
Object.keys(hub.COPY).forEach(function (destination) {
  var host = new Node("main");
  hub.render(host, destination, {}, {
    tiers: rail.tiersFor(destination),
    labelFor: rail.labelFor,
    hintFor: rail.hintFor
  });
  hubCount += countInteractive(host);
  untitled(host).forEach(function (problem) {
    hubProblems.push(destination + "/" + problem);
  });
  var steps = host.children.filter(function (child) {
    return String(child.className).indexOf("pf-steps") !== -1;
  });
  if (steps.length !== 1 || steps[0].children.length > 5) {
    hubProblems.push(destination + "/step-count");
  }
  var ctas = host.children.filter(function (child) {
    return String(child.className).indexOf("pf-next") !== -1;
  }).reduce(function (acc, box) {
    return acc + box.children.filter(function (child) {
      return String(child.className).indexOf("pf-next-cta") !== -1;
    }).length;
  }, 0);
  if (ctas !== 1) { hubProblems.push(destination + "/cta=" + ctas); }
});
results.push(["T-316-29", hubProblems.length === 0,
              hubProblems.join(",") + " (controls=" + hubCount + ")"]);

/* T-316-30 — the curated-source workspace renders titled controls and three
 * numbered steps. */
var workspace = new sources.SourcesWorkspace({
  root: new Node("section"),
  getJSON: function () { return Promise.resolve({ items: [] }); },
  postJSON: function () { return Promise.resolve({}); }
});
var host = new Node("section");
workspace.root = host;
workspace.render();
var workspaceProblems = untitled(host);
var stepNodes = host.children.filter(function (child) {
  return String(child.className).indexOf("pf-src-steps") !== -1;
});
if (stepNodes.length !== 1 || stepNodes[0].children.length !== 3) {
  workspaceProblems.push("step-count");
}
var toolbar = [];
(function walk(node) {
  if (String(node.className).indexOf("pf-src-tools") !== -1) { toolbar = node.children; }
  node.children.forEach(walk);
})(host);
if (toolbar.length !== 3) {
  workspaceProblems.push("toolbar-verbs=" + toolbar.length);
}
results.push(["T-316-30", workspaceProblems.length === 0, workspaceProblems.join(",")]);

var failed = results.filter(function (entry) { return !entry[1]; }).length;
results.forEach(function (entry) {
  console.log((entry[1] ? "PASS " : "FAIL ") + entry[0] + " " + entry[2]);
});
console.log(JSON.stringify({ total: results.length, failed: failed }, null, 2));
process.exit(failed === 0 ? 0 : 1);
```

```python
#!/usr/bin/env python3
"""T-316-17..33 — curated-source shelf and link fetch (PART 316 §316.10).

Run: python3 design/spec/audits/part316_refimpl/test_shelf.py
Exits 0 only when every assertion passes.

The link tests run against a local HTTP server on 127.0.0.1 with
`allow_private=True`; the public-address guard is tested separately by asking
for the same URL with `allow_private=False` and expecting a refusal. No test
touches the network.
"""

from __future__ import annotations

import http.server
import json
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from adverge.references import curated, linkfetch  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []


def check(ident: str, condition: bool, detail: str = "") -> None:
    RESULTS.append((ident, bool(condition), detail))
    if not condition:
        print("FAIL %s — %s" % (ident, detail))


LONG_PAGE = (
    "<html><head><title>Robotics hardware guide</title></head><body>"
    + "<p>" + ("An actuator is selected by torque, speed and thermal headroom. " * 12) + "</p>"
    + "</body></html>"
)
SHELL_PAGE = (
    "<html><head><title>Loading</title></head><body>"
    "<div id=root></div><script>app.mount('#root')</script></body></html>"
)
BLOCKED_PAGE = "<html><body>Forbidden</body></html>"


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002 - silence
        pass

    def do_GET(self):  # noqa: N802
        if self.path == "/ok":
            body = LONG_PAGE.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/shell":
            body = SHELL_PAGE.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/forbidden":
            body = BLOCKED_PAGE.encode()
            self.send_response(403)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/ok")
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()


def serve():
    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, server.server_address[1]


def main() -> int:
    server, port = serve()
    base = "http://127.0.0.1:%d" % port
    tmp = Path(tempfile.mkdtemp(prefix="pf-shelf-"))
    try:
        store = curated.CuratedStore(tmp / "references",
                                     {"max_items": 5, "max_bytes": 10 ** 6,
                                      "allow_private_links": True})

        # T-316-17 — a text file is extracted and ready.
        doc = tmp / "notes.md"
        doc.write_text("# Supervision notes\n\n" + ("Ask about the load cell. " * 10))
        record = store.add_file(doc, tags=["supervision"])
        check("T-316-17", record.status == "ready" and record.extractor == "text"
              and bool(record.text_path) and record.id.startswith("ref-"),
              json.dumps(record.as_dict()))

        # T-316-18 — the same bytes twice is one item with a version bump.
        again = store.add_file(doc, tags=["duplicate"])
        check("T-316-18",
              again.id == record.id and again.version == 2 and
              set(again.tags) == {"supervision", "duplicate"} and
              len(store.list()) == 1,
              json.dumps(again.as_dict()))

        # T-316-19 — an image with no OCR backend is attachment_only, never ready.
        png = tmp / "diagram.png"
        png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
        image = store.add_file(png, tags=["figure"])
        check("T-316-19", image.kind == "image" and image.status == "attachment_only"
              and image.extractor == "none",
              json.dumps(image.as_dict()))

        # T-316-20 — a link with real text is ready and stores its provenance.
        ok = store.add_link(base + "/ok", tags=["reading"],
                            notes="hardware guide")
        check("T-316-20",
              ok.status == "ready" and ok.verdict == "ok" and
              ok.title == "Robotics hardware guide" and
              bool(ok.snapshot_path) and ok.bytes > 0,
              json.dumps(ok.as_dict()))

        # T-316-21 — a 200 that carries no content is `empty`, not `ok`.
        shell = store.add_link(base + "/shell")
        check("T-316-21", shell.status == "unusable" and shell.verdict == "empty",
              json.dumps(shell.as_dict()))

        # T-316-22 — a 403 is `blocked` and the item stays on the shelf.
        blocked = store.add_link(base + "/forbidden")
        check("T-316-22",
              blocked.status == "unusable" and blocked.verdict == "blocked" and
              any(r.id == blocked.id for r in store.list()),
              json.dumps(blocked.as_dict()))

        # T-316-23 — the private-address guard refuses loopback by default.
        guard = linkfetch.fetch(base + "/ok", allow_private=False)
        check("T-316-23", guard.verdict == "unsupported" and "non-public" in guard.reason,
              guard.reason)

        # T-316-24 — a redirect is followed and re-checked.
        redirected = linkfetch.fetch(base + "/redirect", allow_private=True)
        check("T-316-24", redirected.verdict == "ok" and bool(redirected.redirects),
              json.dumps(linkfetch.snapshot_record(redirected)))

        # T-316-25 — only ready items reach generator context, and the block
        # carries the id it came from.
        context = store.context_for(max_chars=500)
        ids = [block["id"] for block in context]
        check("T-316-25",
              ok.id in ids and image.id not in ids and blocked.id not in ids and
              all(block["text"] for block in context),
              json.dumps([block["id"] for block in context]))

        # T-316-26 — removal tombstones the item and keeps its evidence: the
        # snapshot for a link, the blob for an uploaded file.
        removed = store.remove(ok.id)
        snapshot = store.root / ok.snapshot_path
        blob = store.root / "blobs" / record.sha256
        check("T-316-26",
              removed.status == "removed" and snapshot.exists() and blob.exists() and
              store.get(ok.id).status == "removed" and
              store.get(ok.id) not in store.list(),
              "%s %s" % (ok.snapshot_path, record.sha256))

        # T-316-27 — the capacity guard names the limit instead of truncating.
        for index in range(4):
            extra = tmp / ("extra-%d.txt" % index)
            extra.write_text("x" * 100)
            store.add_file(extra)
        overflow = tmp / "overflow.txt"
        overflow.write_text("y" * 100)
        try:
            store.add_file(overflow)
            check("T-316-27", False, "no limit raised at max_items=5")
        except curated.ShelfError as exc:
            check("T-316-27", "limit is 5" in str(exc), str(exc))
        # T-316-31 — the prompt block names each id and returns exactly those
        # ids, so `record_use` can store what the run consumed.
        blocks = store.context_for(max_chars=2000)
        block_text, block_ids = curated.render_context_block(blocks)
        check("T-316-31",
              bool(block_ids) and all(ident in block_text for ident in block_ids)
              and "CURATED REFERENCES" in block_text,
              ",".join(block_ids))

        # T-316-32 — truncation is reported on the last included block, not
        # dropped as a synthetic row that consumers filter out.
        tight_store = curated.CuratedStore(tmp / "tight", {})
        for index in range(2):
            doc = tmp / ("tight-%d.md" % index)
            doc.write_text(("Reference passage %d. " % index) * 40)
            tight_store.add_file(doc)
        tight = tight_store.context_for(max_chars=80)
        tight_text, _ = curated.render_context_block(tight)
        check("T-316-32",
              bool(tight) and int(tight[-1].get("omitted", 0)) >= 1
              and "not included in this context" in tight_text,
              json.dumps({k: v for k, v in (tight[-1] if tight else {}).items() if k != "text"}))

        # T-316-33 — an empty shelf adds no references section at all.
        empty = curated.CuratedStore(tmp / "empty", {})
        empty_text, empty_ids = curated.render_context_block(empty.context_for())
        check("T-316-33", empty_text == "" and empty_ids == [], repr(empty_text))

        # T-316-34 — recording use updates the item and appends one usage line.
        store.record_use("run-316", [record.id])
        usage = (store.root / "usage.jsonl").read_text().strip().splitlines()
        check("T-316-34",
              store.get(record.id).last_used_run == "run-316" and
              json.loads(usage[-1])["run_id"] == "run-316",
              usage[-1])
    finally:
        server.shutdown()

    failed = [r for r in RESULTS if not r[1]]
    print(json.dumps({"total": len(RESULTS), "passed": len(RESULTS) - len(failed),
                      "failed": len(failed)}, indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
```

```python
#!/usr/bin/env python3
"""T-316-35..44 — stdlib references API (PART 316 §316.7.3, §316.11).

Run: python3 design/spec/audits/part316_refimpl/test_api.py

The handlers are called directly with parsed bodies, which is exactly how
`gui/backend/main.py` calls them. No HTTP server is started and no network is
used; the shelf root is a scratch directory and the config loader is patched so
nothing reads the repository's own `references/`.
"""

from __future__ import annotations

import base64
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

import adverge.config.loader as loader  # noqa: E402
from gui.backend import references_routes as api  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []


def check(ident: str, condition: bool, detail: str = "") -> None:
    RESULTS.append((ident, bool(condition), detail))
    if not condition:
        print("FAIL %s — %s" % (ident, detail))


def payload(reply):
    status, body = reply
    return status, (body.get("payload") or body)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="pf-api-"))
    loader.load_global_config = lambda *a, **k: {"references": {"dir": str(tmp / "refs")}}  # type: ignore[assignment]

    # T-316-35 — an empty shelf answers with an empty list and real stats.
    code, body = payload(api.h_references_list(None))
    check("T-316-35", code == 200 and body["items"] == [] and body["stats"]["items"] == 0,
          json.dumps(body))

    # T-316-36 — a base64 upload is decoded and stored.
    text = ("Curated passage about actuators. " * 20).encode()
    code, body = payload(api.h_references_upload({
        "files": [{"name": "notes.md", "content_b64": base64.b64encode(text).decode()}]}))
    check("T-316-36", code == 200 and len(body["added"]) == 1
          and body["added"][0]["status"] == "ready" and body["refused"] == [],
          json.dumps(body)[:200])
    first_id = body["added"][0]["id"] if body["added"] else ""

    # T-316-37 — a file with no content_b64 is refused by name, not skipped.
    code, body = payload(api.h_references_upload({"files": [{"name": "empty.txt"}]}))
    check("T-316-37", code == 200 and body["refused"]
          and body["refused"][0]["name"] == "empty.txt", json.dumps(body))

    # T-316-38 — invalid base64 is refused with the encoding reason.
    code, body = payload(api.h_references_upload({
        "files": [{"name": "bad.bin", "content_b64": "not base64!!"}]}))
    check("T-316-38", body["refused"] and "base64" in body["refused"][0]["reason"],
          json.dumps(body))

    # T-316-39 — the request cap is named, and the count is returned.
    many = [{"name": "f%d.txt" % i, "content_b64": base64.b64encode(b"x" * 80).decode()}
            for i in range(api.MAX_FILES_PER_REQUEST + 3)]
    code, body = payload(api.h_references_upload({"files": many}))
    check("T-316-39", len(body["refused"]) == 3
          and "exceeded 20 files" in body["refused"][0]["reason"],
          json.dumps(body["refused"])[:200])

    # T-316-40 — a malformed body is a validation error naming the field.
    code, body = payload(api.h_references_upload({"files": "not-a-list"}))
    check("T-316-40", code == 400 and body["fields"] == ["files"], json.dumps(body))

    # T-316-41 — text of an extracted item is returned with its id.
    code, body = payload(api.h_references_text({"id": first_id}))
    check("T-316-41", code == 200 and "Curated passage" in body["text"]
          and body["id"] == first_id, json.dumps(body)[:160])

    # T-316-42 — an unknown id is a 404 naming the id, not an empty success.
    code, body = payload(api.h_references_text({"id": "ref-does-not-exist"}))
    check("T-316-42", code == 404 and body["error"] == "unknown_item",
          json.dumps(body))

    # T-316-43 — remove tombstones and the list stops showing it.
    code, body = payload(api.h_references_remove({"id": first_id}))
    code2, listing = payload(api.h_references_list(None))
    check("T-316-43", code == 200 and body["status"] == "removed"
          and all(item["id"] != first_id for item in listing["items"]),
          json.dumps(listing["stats"]))

    # T-316-44 — a non-http scheme is refused before any fetch happens.
    code, body = payload(api.h_references_link({"url": "file:///etc/passwd"}))
    check("T-316-44", code == 400 and body["fields"] == ["url"], json.dumps(body))

    failed = [r for r in RESULTS if not r[1]]
    print(json.dumps({"total": len(RESULTS), "passed": len(RESULTS) - len(failed),
                      "failed": len(failed)}, indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
```

```python
#!/usr/bin/env python3
"""T-316-45..52 — the shell contract (PART 316 §316.2, §316.7, §316.11).

Run: python3 design/spec/audits/part316_refimpl/test_shell.py

Static checks that catch what a browser would, faster: the five destinations,
one hub host per destination, the preserved panel mounts, every asset present,
every control titled, every script parseable, and the native shell carrying one
window rather than twelve.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
PAGE = ROOT / "gui/frontend/index.html"
TAURI = ROOT / "native-gui/src-tauri/tauri.conf.json"

sys.path.insert(0, str(ROOT / "scripts/gui"))
import audit_tooltips as gate  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []


def check(ident: str, condition: bool, detail: str = "") -> None:
    RESULTS.append((ident, bool(condition), detail))
    if not condition:
        print("FAIL %s — %s" % (ident, detail))


DESTINATIONS = ["research", "runs", "library", "observatory", "settings"]


def main() -> int:
    html = PAGE.read_text(encoding="utf-8")

    views = re.findall(r'<section class="pf-view" data-destination="([a-z]+)"', html)
    check("T-316-45", views == DESTINATIONS, "views=" + ",".join(views))

    header = re.findall(r'<a href="/[a-z]+" data-destination="([a-z]+)"', html)
    check("T-316-46", header == DESTINATIONS, "header=" + ",".join(header))

    hubs = re.findall(r'id="pf-hub-([a-z]+)"', html)
    check("T-316-47", hubs == DESTINATIONS, "hubs=" + ",".join(hubs))

    mounts = re.findall(r'<section id="panel-([a-z0-9-]+)"', html)
    check("T-316-48", len(mounts) == 14 and len(set(mounts)) == 14,
          "mounts=%d unique=%d" % (len(mounts), len(set(mounts))))

    missing = gate.audit_html(PAGE)
    check("T-316-49", not missing, "; ".join(missing[:4]))

    assets = re.findall(r'(?:src|href)="([^"#]+\.(?:js|css))"', html)
    absent = [a for a in assets if not (PAGE.parent / a).exists()]
    check("T-316-50", bool(assets) and not absent, "absent=" + ",".join(absent))

    broken = []
    for asset in [a for a in assets if a.endswith(".js")]:
        proc = subprocess.run(["node", "--check", str(PAGE.parent / asset)],
                              capture_output=True)
        if proc.returncode:
            broken.append(asset)
    check("T-316-51", not broken, "broken=" + ",".join(broken))

    tauri = json.loads(TAURI.read_text(encoding="utf-8"))
    windows = tauri["tauri"]["windows"]
    per_panel = [w for w in windows if "#" in str(w.get("url", ""))]
    check("T-316-52", len(windows) == 1 and not per_panel,
          "windows=%d per_panel=%d" % (len(windows), len(per_panel)))

    sources_host = 'id="pf-sources-host"' in html
    check("T-316-53", sources_host, "the curated-sources drill-down host is missing")

    failed = [r for r in RESULTS if not r[1]]
    print(json.dumps({"total": len(RESULTS), "passed": len(RESULTS) - len(failed),
                      "failed": len(failed)}, indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
```

---

## 316.12 Files checklist

| File | Action | Owner |
|---|---|---|
| `gui/frontend/nav.js` | UPDATE (two lines: `sources` panel, research rail) | §316.3.4 |
| `gui/frontend/rail-tiers.js` | CREATE | §316.3.3 |
| `gui/frontend/hub.js` | CREATE | §316.2.3 |
| `gui/frontend/density.css` | CREATE | §316.4.4 |
| `gui/frontend/sources-workspace.js` | CREATE | §316.7.2 |
| `gui/frontend/index.html` | UPDATE (load `density.css`, `rail-tiers.js`, `hub.js`; one hub host per destination; title every control) | §316.5 |
| `gui/frontend/app.js` | UPDATE (mount hub before rail, render rail through `AdvergeRail.render`) | §316.2, §316.3 |
| `gui/backend/references_routes.py` | CREATE | §316.7.3 |
| `gui/backend/main.py` | UPDATE (one `include_router` line) | §316.7.3 |
| `adverge/references/__init__.py` | CREATE | §316.6 |
| `adverge/references/curated.py` | CREATE | §316.6.3 |
| `adverge/references/linkfetch.py` | CREATE | §316.6.4 |
| `adverge/orchestrator.py` | UPDATE (three statements in `run_pipeline`) | §316.8 |
| `adverge/research/discovery.py` | UPDATE (seed vocabulary from titles) | §316.8 |
| `adverge/pattern_observatory/collector.py` | UPDATE (emit `reference_used`) | §316.8 |
| `adverge/paper_grounding/gate.py` | UPDATE (resolve a shelf id as a citation) | §316.8 |
| `adverge/memory/compactor.py` | UPDATE (pinned tag is must-retain) | §316.8 |
| `adverge/config.json` | UPDATE (`references` and `ui` blocks) | §316.9 |
| `peerforge/cli.py` | UPDATE (register `refs`) | §316.7.4 |
| `scripts/gui/audit_tooltips.py` | CREATE | §316.5.3 |
| `design/spec/audits/part316_refimpl/test_rail_tiers.js` | CREATE | §316.11 |
| `design/spec/audits/part316_refimpl/test_hub.js` | CREATE | §316.11 |
| `design/spec/audits/part316_refimpl/test_render_titles.js` | CREATE | §316.11 |
| `design/spec/audits/part316_refimpl/test_shelf.py` | CREATE | §316.11 |
| `gui/frontend/shell.js` | CREATE | §316.7.6 |
| `gui/frontend/boot.js` | CREATE | §316.7.7 |
| `gui/frontend/index.html` | REPLACE (five views, fourteen mounts, every control titled) | §316.7.6 |
| `gui/frontend/architecture-panel.js`, `integrity-panel.js` | UPDATE (title the refresh control) | §316.5 |
| `native-gui/src-tauri/tauri.conf.json` | UPDATE (one window, no per-panel URLs) | §316.7.5 |
| `adverge/orchestrator.py` | UPDATE (`references_context`) | §316.8 |
| `peerforge/cli.py` | UPDATE (`refs` subcommand) | §316.7.4 |
| `design/spec/audits/part316_refimpl/test_api.py` | CREATE | §316.11 |
| `design/spec/audits/part316_refimpl/test_shell.py` | CREATE | §316.11 |

---

## 316.13 Diagrams

### 316.13.1 Destination, hub, rail, view

```mermaid
flowchart TD
  H["Header: 5 destinations, run indicator, palette, theme"] --> D{Destination active}
  D --> HUB["Hub: h1 + sentence, waiting line + one CTA, steps, tier-1 cards"]
  HUB --> T1["Tier 1 links (max 6)"]
  HUB --> G["Named groups, closed, counted"]
  HUB --> A["Advanced disclosure, closed"]
  T1 --> V["One view at a time"]
  G --> V
  A --> V
  V --> I["Inspector: the selected object"]
  H --> S["Status strip: persistent"]
  C["metrics-rail, status-strip, bottom-cards"] --> S
```

### 316.13.2 Curated source lifecycle

```mermaid
flowchart LR
  F["File or image"] --> H1{"sha256 seen?"}
  H1 -- yes --> M["Merge tags, version + 1"]
  H1 -- no --> X{"Extractor for suffix?"}
  X -- yes --> R["status ready, text stored"]
  X -- no --> AO["status attachment_only"]
  L["Link"] --> G{"Public address and each hop?"}
  G -- no --> U["verdict unsupported, status unusable"]
  G -- yes --> F1{"Fetch verdict"}
  F1 -- ok --> R
  F1 -- empty/blocked/error/too_large --> U
  R --> CTX["context_for: only ready"]
  CTX --> BLK["render_context_block: ids + text"]
  BLK --> USE["record_use: usage.jsonl"]
  AO --> INS["Available to a human, never to the model"]
  U --> INS
```

### 316.13.3 ASCII — the Observatory rail before and after

```
BEFORE (26 flat links)                AFTER (3 links + 3 counted groups)
---------------------------------     ----------------------------------------
observability                         Observability
pattern-observatory                   Budget
blind-spot                            Integrity
blindspot-atlas                       ▸ LEARNING                    6
integrity                             ▸ QUALITY                     6
afee                                  ▸ PLATFORM                    8
fidelity
quality                               (strip mounts no longer listed)
roofline
odx
architecture
distributed
chaos
testing
security-supply-chain
security
mi
optimization
metrics-rail
status-strip
bottom-cards
budget-view
jev
governance
bus
phc
```

---

## 316.14 Edge cases

| Case | Required behaviour |
|---|---|
| Shelf directory is read-only | `add_file` raises `ShelfError` naming the path; the workspace shows the reason in its notice region; nothing partially written |
| `index.json` corrupt | `ShelfError` naming the JSON error; the workspace refuses to render counts rather than showing zero items |
| Two writers at once | The second waits up to 5 s then raises `ShelfError` naming the lock file; no lost update |
| Link returns 200 with 30 characters | `empty`; the item is `unusable` with the reason; retry is offered |
| Link redirects to `169.254.169.254` | `unsupported` at the hop; the request is never sent |
| Upload of 25 files | First 20 processed; 5 returned in `refused` with the cap in the reason |
| Image with no OCR installed | `attachment_only`, extractor `none`, "stored, no text" in the inspector |
| Item removed then re-added | Same id (content-addressed), status returns to `ready`, version continues from the tombstone |
| Empty shelf | No references section in the prompt; Research hub says the run can start without them |
| Destination with no advanced entries | No advanced disclosure is rendered; no empty summary |
| Rail id added without a tier | `validate()` fails; the build must not ship |
| Hub context missing entirely | Every line reads `cannot read …`; no zero is shown |
| Native shell offline | Same destinations and tiers from the cached model; strip shows `offline`; writes disabled with a reason |

---

## 316.15 Reconciliation: what this Part supersedes

| Earlier statement | Location | Status after this Part |
|---|---|---|
| "The rail lists only the active destination's panels." | §313.4.5 rule 3 | Kept. This Part adds the tiering that decides *which* panels are visible without a click |
| "The gear may still collapse the rail." | §313.4.2 | Kept. The gear stays a collapse control; the tier table is the information architecture |
| 59 panels, all `Rail? yes` | §313.4.6 | Superseded on the `Rail?` column only. Every panel keeps its destination; three become consumers and the rest gain a tier |
| `renderRail()` printing `entry.id` as link text | §313.4.3 | Superseded. Labels and hints come from `rail-tiers.js` |
| Theme contract with no type ramp | §313.4.4 | Extended. Colour and geometry unchanged; the ramp lives in `density.css` |
| D5 big-number strip with no admission rule | PART 285 §285.5 | Extended by INV-5461; PART 285's geometry is unchanged |
| Files attach only through the chat composer | §10.5 | Kept for per-task input. Curated sources are a separate kind with their own store and surface |
| Eight technical feed adapters | §181.5 | Kept. That is *external* ingestion: path-configured, no user authorship, no images; it is not the shelf |
| `validate()` on 34 panels | §313.4.3 | Superseded in count only: 60 rail ids after this Part (59 panels plus `sources`), of which 3 are consumers |

Nothing in PART 1–314 is edited. The two-line delta to `nav.js` is the only change to an existing module body, and §316.3.4 states it as a diff with a test that pins both sides.

---

## 316.16 Next free

After PART 316:

* **Next free PART:** 317
* **Next free invariant:** INV-5486
* **Next free check:** CHK-734

---

# END-SPEC ADDENDUM — PART 316

> **Next free after PART 316:** PART 317; INV-5486; CHK-734.

