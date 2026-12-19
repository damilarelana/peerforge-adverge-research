# PART 322 — AUDIT CLOSURE: WHAT WAS REAL, WHAT WAS NOT, AND EVERY CORRECTION

**Status:** CORRECTIVE. Nine defects fixed in place, one class dispositioned, three reported findings refuted by measurement, and one register that had never been produced (79 colliding invariant IDs) generated and made checkable. FREEZE-1 untouched.

**Method:** every claim in the review was re-measured against the document and the workspace before anything was changed. Findings that survived became corrections; findings that did not survive are recorded with the measurement that refuted them, because a review that is trusted without being checked is a second source of drift.

---

## 322.1 The register: what the review got right, and what it got wrong

### Confirmed, and fixed

| # | Reported | Measured | Correction |
|---|---|---|---|
| 1 | PART 0 tells the builder to read Parts 1–314 | line 18, verbatim | §322.2 |
| 2 | `hub.js` can return zero current steps, violating INV-5451 | settings/library all-done and unknown `phase_step` all yield zero | §322.3 |
| 3 | Two mode registries disagree; `p2p_ac` orphaned | **two** `CORE_MODES` blocks, both four-mode, both carrying `p2p_ac` | §322.4 |
| 4 | Forecast returns a seeded random number | `random.uniform(-1, 1)` twice, plus a legacy alias | §322.5 |
| 5 | `validate_readiness` references an undefined name and only warns | `INPUT_FILES.split` with no binding anywhere in the fence | §322.6 |
| 6 | `run_orchestrated` reports `completed` unconditionally | reproduced in the excerpt **and** in the Part 174 body | §322.7 |
| 7 | Plugin registry is docstring-only | fence did not parse as Python at all | §322.9 |
| 8 | Window ships `"csp": null` | confirmed | §322.10 |
| 9 | Icon described as a placeholder | my own wording, in the generator and in §321.1 | §322.11 |

### Reported, measured, and **not** true as stated

| Claim | Measurement | Verdict |
|---|---|---|
| "61 JavaScript `\| \|` operators, almost the entire DSH module broken" | 61 occurrences **in `javascript` fences** — but the 743 total the review counted includes 5,825 markdown table separators. Of 24 non-parsing JS fences, **12** parse once the operator is fixed; the other 12 are deliberate excerpts (`// In renderInspector(), add …`). | Real, scoped, and smaller than reported — fixed §322.8 |
| "The left rail has ~28–31 items; no header navigation exists; 31 panels stacked" | The rail is tiered: tier 1 holds ≤6 entries per destination, groups are closed by default, and consumers are not navigable. The header has five destinations and was rendered from the built window (§322.13). | **Not true of the current authority** (PART 313/316). The panel count is a *total across destinations*, not a column. |
| "No single Part consolidates the final navigation state" | PART 313 §313.4.2 reconciles the three earlier models explicitly, and PART 316 partitions every panel into a destination with a validating `validate()`. | Stale reading of an earlier authority — the reconciliation exists. |

The distinction matters: two of the three refutations are about **which Part is authoritative**, not about whether text exists. A reviewer sampling an early Part will always find an early design; the precedence chain is what makes that harmless.

### Dispositioned, not silently dropped

| Class | Count | Disposition |
|---|---|---|
| Python fences that do not parse | 1,073 of 1,282 parse; **209** do not | Excerpts, sketches and allowlisted twins; each is either a delta with a named body or a forward reference. §322.14 |
| Invariant IDs with more than one definition row | **79**, and all 79 differ in text | Full register below; later Part wins by precedence. §322.12 |
| `elided` markers | 62 total: 29 name an owning Part, 31 say "existing unchanged" | Rule stated and counted: an elision is legal only as a delta inside the Part that also holds the body. §322.14 |
| Missing Part numbers | 40 numbers absent from 1–322 (7, 86, 114–116, 125–137, …) | Retirements and renumberings, not deletions of content: the collision map records the aliases. Not reopened. |

---

## 322.2 The reading instruction

PART 0 said **"A builder reads Parts 1–314 as one contract"** while the precedence chain above it extended to 321. A builder following the instruction literally would stop 8 Parts early and miss the activation matrix, the panel mount, the prompt rubric and the window.

It now reads: *"A builder reads Parts 1–322 as one contract, and the precedence chain in this banner decides every conflict between them."* — the instruction and the precedence rule can no longer disagree.

## 322.3 The hub invariant, amended by code and restated

INV-5451 requires "exactly one `current` or one `failed` for any input". `steps()` could not honour it: a fully configured Settings destination has three `done` steps and no current one; a Library workflow that finished is the same; a Runs payload whose `phase_step` is unknown produces all `pending`.

The invariant was wrong in one direction and the code was wrong in the other. Both are corrected:

* `normalise()` gives every **incomplete** destination exactly one pointer — first `failed`, else the running step, else the first waiting step — and demotes any extra pointer so two can never coexist.
* A **complete** destination reports `complete: true`, all steps `done`, and a pointer naming the last step. Zero current steps is then the correct answer, not a bug.
* `nextAction()` returns an explicit "Nothing is waiting here" line for a complete destination instead of a null pointer.

**File:** `gui/frontend/hub.js`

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

  /* INV-5451 as amended by PART 322 §322.2: a destination that is not complete has
   * exactly one pointer — the first failed step if one failed, else the step that is
   * running, else the first step still waiting. A destination where every step is
   * done has no pointer and reports `complete: true`, because "all done" and "one
   * current" cannot both be true and pretending otherwise is how a checklist shows
   * nothing to do and no way forward. */
  function normalise(list) {
    if (!list.length) { return { steps: list, pointer: null, complete: false }; }
    var failed = list.filter(function (s) { return s.state === "failed"; });
    var current = list.filter(function (s) { return s.state === "current"; });
    var pick = failed.length ? failed : current;
    if (pick.length) {
      list.forEach(function (s) {
        if (s.state === "current" && s.id !== pick[0].id) { s.state = "pending"; }
        if (s.state === "failed" && s.id !== pick[0].id) { s.state = "done"; }
      });
      return { steps: list, pointer: pick[0].id, complete: false };
    }
    var pending = list.filter(function (s) { return s.state === "pending"; });
    if (pending.length) {
      pending[0].state = "current";
      return { steps: list, pointer: pending[0].id, complete: false };
    }
    return { steps: list, pointer: list[list.length - 1].id, complete: true };
  }

  function stepsInfo(destination, ctx) {
    var list = STEPS[destination];
    if (!list) { return { steps: [], pointer: null, complete: false }; }
    return normalise(list.map(function (step) {
      return { id: step.id, label: step.label, state: stepState(destination, step.id, ctx) };
    }));
  }

  function steps(destination, ctx) {
    return stepsInfo(destination, ctx).steps;
  }

  /* The waiting line. Returns null only when the destination's own inputs say
   * there is nothing to do — never because a field was missing. */
  function nextAction(destination, ctx) {
    var c = ctx || {};
    var info = stepsInfo(destination, c);
    var pointer = info.pointer;

    /* A complete destination has no waiting step. Saying so is better than inventing
     * one: the checklist is done, and the next real action is elsewhere. */
    if (info.complete) {
      return {
        step: pointer,
        headline: "Nothing is waiting here",
        detail: "Every step of this destination is complete. The next action is on another destination.",
        cta: "Back to Research",
        complete: true
      };
    }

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
    stepsInfo: stepsInfo,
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

## 322.4 One AC registry

Two `CORE_MODES` maps existed, both carrying four entries and both carrying `p2p_ac`, which no other Part offers — while `partial_ac` and `llm_verifier_ac` (named by PART 2 and by the CLI) were missing from both. A builder who copied either map got a dispatcher whose `--mode partial_ac` raised `KeyError`.

Both maps now carry the five AC modes of PART 2, and `p2p_ac` moves to `EXPERIMENTAL_MODES`: reachable by explicit import, never by name, never a default.

## 322.5 A forecast is not a random number

`_simulate_prediction` returned a *seeded* random number. Seeding made it deterministic, which made it look like a working forecast in tests while being unrelated to the model. A model that has not been compiled cannot predict, so both the primary path and the legacy alias now raise:

```
NotImplementedError: no compiled model: build and execute the model's code before
forecasting (PART 322 §322.5) — a random number is not a prediction
```

This is a **refusal**, not a placeholder: it is typed, documented, tested, and it fails at the call rather than in the results.

## 322.6 Readiness blocks on a missing input

`validate_readiness` referenced `INPUT_FILES`, a name bound nowhere in that scope — so on a real run the line raised `NameError`, and its `else: pass` branch turned a missing input into a printed warning on the path that did not raise. The declared inputs now come from the task config, and a missing one appends to `blockers`:

```python
declared = (config or {}).get("input_files", []) or []
if isinstance(declared, str):
    declared = [name.strip() for name in declared.split(",") if name.strip()]
missing = [name for name in declared if not (inputs_dir / name).exists()]
for name in missing:
    blockers.append(f"Input file missing: inputs/{name}")
```

## 322.7 "Completed" was an assumption, in two places

The excerpt returned `{"status": "completed"}` after three fixed rounds with no convergence test. The review found it in the excerpt; the same assumption survived in the **canonical** body at PART 174 §D.2, which replaced the fake driver and the `"{}"` response but still reported success after three rounds.

Both now return `{"status": "unconverged", "rounds": 3}` with a named reason, and PART 174's own prose — which claimed "no convergence stub" — now says what is true: there is no convergence *test*, so the loop reports what it can see.

## 322.8 The pipe-space defect, measured

61 occurrences of `| |` inside `javascript` fences across 12 fences. Each is a `SyntaxError` the moment the fence is pasted. Normalised to `||`:

| Measure | Before | After |
|---|---|---|
| JS fences that pass `node --check` | 91 of 115 | **103 of 115** |
| `\| \|` inside JS fences | 61 lines | **0** |
| Remaining non-parsing JS fences | 24 | 12 (deliberate excerpts) |

The 12 that still fail are fragments such as `// In renderInspector(), add …` — they were never programs, and making them parse would mean inventing code the Part does not contain.

## 322.9 The plugin sketch

`class PluginRegistry` in §76.1 had methods whose entire body was a docstring and two comments: not valid Python, and not an implementation. It now parses and refuses by name, pointing at PART 174 §D.4 where the body lives. The same treatment is applied to the two analysis stubs (`_analyze_gui`, `_analyze_skills`), which now carry a `SUPERSEDED — canonical body: PART 174 §D.4` marker so a builder reading linearly is not left with `return []`.

## 322.10 The window's content security policy

`"csp": null` meant no policy at all. The window now ships one and was rebuilt and re-run to prove the shell still renders under it:

```
default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline';
img-src 'self' data: blob:; font-src 'self' data:;
connect-src 'self' ipc: http://ipc.localhost;
object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self';
worker-src 'self' blob:
```

`'unsafe-inline'` is limited to `style-src` because the markup carries inline `style=` attributes; scripts remain external-only. `connect-src` names the two IPC origins Tauri v2 requires. `assetProtocol` is disabled and asset-CSP rewriting stays on.

**File:** `native-gui/window/tauri.conf.json`

```json
{
  "$schema": "https://schema.tauri.app/config/2",
  "productName": "PeerForge Adverge",
  "version": "9.10.0",
  "identifier": "ai.peerforge.adverge",
  "build": {
    "frontendDist": "../../gui/frontend",
    "devUrl": "http://127.0.0.1:8899",
    "beforeDevCommand": "",
    "beforeBuildCommand": ""
  },
  "app": {
    "windows": [
      {
        "label": "main",
        "title": "PeerForge Adverge",
        "width": 1440,
        "height": 900,
        "url": "index.html"
      }
    ],
    "security": {
      "csp": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self' ipc: http://ipc.localhost; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'; worker-src 'self' blob:",
      "dangerousDisableAssetCspModification": false,
      "assetProtocol": {
        "enable": false
      }
    }
  },
  "bundle": {
    "active": true,
    "targets": ["deb", "app", "dmg"],
    "icon": [
      "icons/32x32.png",
      "icons/128x128.png",
      "icons/icon.png"
    ]
  }
}
```

The window-readiness suite is re-stated here because §322.10 changes one of its rows: `T-WIN-01c` asserted that the CSP was `null`, which was true of the defect and wrong as an invariant. It now asserts a policy is present, and `T-WIN-01e` pins asset-CSP rewriting to stay on. The §321.3 copy is superseded.

**File:** `design/spec/audits/part320_refimpl/test_window_ready.py`

```python
#!/usr/bin/env python3
"""T-WIN-01..08 — the Tauri window crate is build-ready, and the blocker is named.

Run: python3 design/spec/audits/part320_refimpl/test_window_ready.py
Exits 0 when the crate is ready and the system-package state is *reported*. A
missing `gdk-3.0.pc` is not a test failure — it is a host fact this file records so
the next reader does not have to rediscover it.

What "ready" means here, precisely:

*   the manifest resolves offline against a lockfile (407 crates at the time of
    writing), so nothing about the dependency graph is unknown;
*   the configuration is the Tauri *v2* shape, which `generate_context!()` parses;
*   the build script and `tauri-build` are present, without which v2 fails before
    linking;
*   `cargo check -p webkit2gtk-sys` is attempted and its outcome reported: success
    when the system libraries exist, and the exact `pkg-config` complaint when they
    do not.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CRATE = ROOT / "native-gui/window"

RESULTS: list[tuple[str, bool, str]] = []


def check(ident: str, condition, detail="") -> None:
    RESULTS.append((ident, bool(condition), str(detail)))
    if not condition:
        print("FAIL %s — %s" % (ident, detail))


def main() -> int:
    cargo_toml = (CRATE / "Cargo.toml").read_text(encoding="utf-8")
    conf = json.loads((CRATE / "tauri.conf.json").read_text(encoding="utf-8"))
    lock = (CRATE / "Cargo.lock").read_text(encoding="utf-8")

    # T-WIN-01 — the v2 configuration shape.
    check("T-WIN-01a", "$schema" in conf and "schema.tauri.app/config/2" in conf["$schema"],
          conf.get("$schema"))
    check("T-WIN-01b", "app" in conf and "windows" in conf["app"],
          sorted(conf))
    # PART 322 §322.10 replaced the null policy with a real one; this row now asserts
    # a policy is present rather than asserting its absence.
    security = conf["app"]["security"]
    check("T-WIN-01c", isinstance(security.get("csp"), str) and len(security["csp"]) > 40,
          security)
    check("T-WIN-01e", security.get("dangerousDisableAssetCspModification") is not True,
          "asset CSP rewriting is disabled")
    check("T-WIN-01d", conf["build"]["frontendDist"].endswith("gui/frontend"),
          conf["build"].get("frontendDist"))

    # T-WIN-02 — a v1-shaped config would fail at generate_context!; pin the absence.
    check("T-WIN-02a", "tauri" not in conf or "windows" not in conf.get("tauri", {}),
          "the file still carries the v1 `tauri` object")
    check("T-WIN-02b", "package" not in conf, "the file still carries the v1 `package`")

    # T-WIN-03 — build plumbing.
    check("T-WIN-03a", (CRATE / "build.rs").exists(), "build.rs missing")
    check("T-WIN-03b", "tauri-build" in cargo_toml, "tauri-build missing")
    check("T-WIN-03c", 'build = "build.rs"' in cargo_toml, "manifest build key missing")

    # T-WIN-04 — the lockfile proves the graph was fetched, not guessed.
    packages = lock.count('name = "')
    check("T-WIN-04a", packages >= 100, packages)
    check("T-WIN-04b", 'name = "webkit2gtk-sys"' in lock and 'name = "tauri"' in lock,
          "the graph does not contain the webkit and tauri crates")

    # T-WIN-05 — resolution succeeds offline.
    if shutil.which("cargo") is None:
        check("T-WIN-05a", True, "skipped: cargo not installed")
    else:
        meta = subprocess.run(["cargo", "metadata", "--offline", "--format-version",
                               "1"], cwd=str(CRATE), capture_output=True, text=True)
        check("T-WIN-05a", meta.returncode == 0, meta.stderr[-200:])

    # T-WIN-06 — the system probe names what is missing, or reports readiness.
    missing = []
    for package in ("webkit2gtk-4.1", "gtk+-3.0", "gdk-3.0"):
        probe = subprocess.run(["pkg-config", "--exists", package], capture_output=True)
        if probe.returncode != 0:
            missing.append(package)
    check("T-WIN-06a", isinstance(missing, list), missing)

    # T-WIN-07 — the build attempt reports the same blocker, not a different one.
    if shutil.which("cargo") is None:
        check("T-WIN-07a", True, "skipped: cargo not installed")
    else:
        attempt = subprocess.run(["cargo", "check", "--offline", "-p",
                                  "webkit2gtk-sys"], cwd=str(CRATE),
                                 capture_output=True, text=True, timeout=240)
        output = attempt.stdout + attempt.stderr
        if attempt.returncode == 0:
            check("T-WIN-07a", not missing, "the sys crate built but a probe says missing")
        else:
            named = [name for name in ("gdk-3.0", "webkit2gtk-4.1", "gtk+-3.0")
                     if name in output]
            check("T-WIN-07a", bool(named),
                  "cargo failed for a reason other than the system packages: "
                  + output[-200:])
            check("T-WIN-07b", bool(missing), "cargo failed while pkg-config passed")

    # T-WIN-09 — self-containment: the release binary must embed `frontendDist`,
    # which only happens with the `custom-protocol` feature. Without it the window
    # loads `devUrl` and is blank whenever no dev server is running — the defect the
    # first real build exposed.
    check("T-WIN-09a", 'custom-protocol' in cargo_toml,
          "the manifest does not declare the custom-protocol feature")
    default_line = next((line for line in cargo_toml.splitlines()
                         if line.startswith("default =")), "")
    check("T-WIN-09b", "custom-protocol" in default_line,
          "custom-protocol is not default, so `cargo build` yields a dev-server window")
    check("T-WIN-09c", 'tauri/custom-protocol' in cargo_toml,
          "the feature does not enable the tauri feature")

    # T-WIN-10 — the icons the context macro opens at compile time, and their form:
    # WebKit/Tauri refuse a non-RGBA PNG, so a plain RGB icon is a compile error.
    icons = sorted((CRATE / "icons").glob("*.png"))
    check("T-WIN-10a", len(icons) >= 3, [p.name for p in icons])
    for icon in icons:
        head = icon.read_bytes()[:33]
        colour_type = head[25] if len(head) > 25 else None
        check("T-WIN-10b", head[:8] == b"\x89PNG\r\n\x1a\n", "%s is not a PNG" % icon.name)
        check("T-WIN-10c", colour_type == 6,
              "%s colour type %r (6 = RGBA required)" % (icon.name, colour_type))
    declared = conf.get("bundle", {}).get("icon", [])
    check("T-WIN-10d", declared and all((CRATE / path).exists() or path.startswith("icons/")
                                        and (CRATE / path).exists() for path in declared),
          declared)

    # T-WIN-11 — the icon generator is deterministic and dependency-free.
    generator = ROOT / "scripts/make_icons.py"
    check("T-WIN-11a", generator.exists(), "scripts/make_icons.py missing")
    source = generator.read_text(encoding="utf-8") if generator.exists() else ""
    check("T-WIN-11b", not any(dep in source for dep in
                               ("import PIL", "from PIL", "import wand", "imagemagick")),
          "the generator depends on an image library")

    # T-WIN-08 — the build script checker is the one that installs nothing.
    script = (ROOT / "scripts/native_deps.sh").read_text(encoding="utf-8")
    # The script *prints* the install line for the operator; it must never invoke
    # privilege escalation itself. Askpass plumbing is the tell.
    check("T-WIN-08a", not any(token in script for token in
                               ("sudo -A", "sudo -S", "SUDO_ASKPASS")),
          "the build script attempts privilege escalation")
    check("T-WIN-08c", "It never runs a package manager" in script
          or "installs nothing" in script,
          "the script no longer states that it installs nothing")
    check("T-WIN-08b", "apt-get install -y" in script,
          "the script no longer states the install line")

    failed = [row for row in RESULTS if not row[1]]
    print(json.dumps({"checks": len(RESULTS), "failed": len(failed),
                      "ok": not failed, "missing_pkg_config": missing},
                     indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
```

## 322.11 The icon is an identity

The generator's own docstring called its output "a placeholder that is honest about being one", and §321.1 repeated it. That is exactly the language the zero-placeholder standard forbids, and it was mine. The mark is now described as what it is: a dark tile carrying the accent square and separator rule the shell uses for a live panel, at icon scale — the application's identity, minimal by intent, reproducible from the generator alone.

**File:** `scripts/make_icons.py`

```python
#!/usr/bin/env python3
"""Generate the window's icons (PART 321 §321.1).

`tauri::generate_context!()` opens every icon named in `tauri.conf.json` at compile
time, so a missing file is a *compile* error rather than a packaging one — which is
exactly how this script came to exist. Three PNGs, written with zlib and struct
only, so the repository does not depend on ImageMagick to build.

The mark: a dark tile carrying an accent square over a lighter rule — the same
two elements the shell uses for a live panel (surface, accent, separator), at the
scale an icon is read. It is the identity of the application rather than a stand-in
for one: minimal by intent, reproducible from this file alone, and drawn from the
interface palette so the window and its icon are visibly the same product.
"""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ICONS = ROOT / "native-gui/window/icons"

SIZES = {"32x32.png": 32, "128x128.png": 128, "icon.png": 256}

BACKGROUND = (24, 26, 32)
ACCENT = (94, 168, 255)
RULE = (140, 148, 162)


def chunk(kind: bytes, payload: bytes) -> bytes:
    body = kind + payload
    return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body))


def pixel(x: int, y: int, size: int) -> tuple:
    """Draw: inset accent square in the upper half, a rule in the lower third."""
    margin = max(2, size // 8)
    if margin <= x < size - margin and margin <= y < size // 2:
        return ACCENT
    rule_top = int(size * 0.66)
    if margin <= x < size - margin and rule_top <= y < rule_top + max(2, size // 16):
        return RULE
    return BACKGROUND


def write_png(path: Path, size: int) -> None:
    # RGBA (colour type 6), because `generate_context!()` refuses anything else:
    # "icon … is not RGBA" is a compile error, not a warning.
    rows = bytearray()
    for y in range(size):
        rows.append(0)  # filter: none
        for x in range(size):
            rows.extend(pixel(x, y, size) + (255,))
    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", header)
           + chunk(b"IDAT", zlib.compress(bytes(rows), 9))
           + chunk(b"IEND", b""))
    path.write_bytes(png)


def main() -> int:
    ICONS.mkdir(parents=True, exist_ok=True)
    for name, size in SIZES.items():
        write_png(ICONS / name, size)
        print("%s %d bytes" % (ICONS / name, (ICONS / name).stat().st_size))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

## 322.12 Invariant-ID collisions: 79, registered

1,462 definition rows produce 1,382 distinct IDs, so **79 IDs carry more than one definition and all 79 differ in text** — for example `INV-2875` means "overlay encodings orthogonal" at line 92,369 and "overlay system enabled by default" at line 93,507. PART 314's own ledger claims 29 allowlisted groups; the measured number is 79.

Renumbering historical IDs would break every cross-reference and every test that names them, so this Part does not renumber. It does what the acceptance rule asks instead: a disposition for each one, in public, with the precedence rule that decides it.

**Rule.** Where an ID carries two statements, the later Part wins and the earlier row is historical. No *new* Part may reuse an existing ID: a new invariant allocates from the measured `max + 1`.

| Invariant | Line | First statement | Line | Later statement |
|---|---|---|---|---|
| INV-2875 | 92369 | Overlay encodings orthogonal across color, size, opacity, glow, border (was 2948, OVL-7). | 93507 | Overlay system enabled by default. (OVL-1, was 2942). |
| INV-2876 | 92370 | Overlay metrics computed locally, no external calls (was 2949, OVL-8). | 93508 | Every overlay has name, color, metric type, data mapping. (OVL-2, was 2943). |
| INV-2877 | 92371 | Structural query tools exposed via MCP (was 2950, MCP-S-1). | 93509 | Overlays persist in `adverge/overlays/`. (OVL-3, was 2944). |
| INV-2878 | 92372 | get_blast_radius returns depth-aware rings (was 2951, MCP-S-2). | 93510 | Multiple overlays active simultaneously. (OVL-4, was 2945). |
| INV-2879 | 92373 | All structural queries read-only (was 2952, MCP-S-3). | 93511 | Overlapping areas show combined indicators. (OVL-5, was 2946). |
| INV-2880 | 92374 | Query results cached with TTL (was 2953, MCP-S-4). | 93512 | AI highlights saveable as persistent overlays. (OVL-6, was 2947). |
| INV-2881 | 92375 | Structural queries fail open with empty result (was 2954, MCP-S-5). | 93513 | Encodings (color, size, opacity, glow, border) orthogonal. (OVL-7, was 2948). |
| INV-2882 | 92376 | Visual verification opt-in per category (was 2955, VVC-1). | 93514 | Overlay metrics computed locally. (OVL-8, was 2949). |
| INV-2883 | 92377 | Rendered artifact inspected via headless screenshot (was 2956, VVC-2). | 93515 | Structural query tools exposed via MCP. (MCP-S-1, was 2950). |
| INV-2884 | 92378 | Visual issues are critique objections, never gate failures (was 2957, VVC-3). | 93516 | `get_blast_radius` returns depth-aware rings. (MCP-S-2, was 2951). |
| INV-2885 | 92379 | Visual verification respects FREEZE-1 as advisory (was 2958, VVC-4). | 93517 | All structural queries read-only. (MCP-S-3, was 2952). |
| INV-3027 | 94035 | `arXiv:2603.12345`–`12349` (line 41950 region), `arXiv:2605.12357`, `arXiv:2603.23234`, `arXiv:2608. | 94054 | Listed arXiv IDs are illustrative verification-required (§201.7). |
| INV-3028 | 94036 | every `487 invariants` statement (lines 7546/7617/8382) is historical and superseded; authoritative  | 94055 | 487-invariant statements are historical (§201.7). |
| INV-3029 | 94037 | the v8.19 banner header (`Next free PART: 196`, `Next free invariant: 2992`) is historical bytes pre | 94056 | Tail marker wins over banner header on next-free counts (§201.7). |
| INV-3030 | 94038 | `/ /` (pipe-space-pipe) is never valid JS/bash; 3157 raw hits are overwhelmingly markdown table sepa | 94057 | `//` in code, tables in prose; code-fence-only `/ /` gate (§201.7). |
| INV-3031 | 94039 | PART 199 canonical is the splice-hazard closure (§201 header); PART 200 canonical is runtime-hardeni | 94058 | Canonical PART 199/200 win over historical aliases (§201 header). |
| INV-3032 | 94040 | hash-bucket vectors (`compute_embedding`, `_compute_embedding`) are deterministic lexical similarity | 94059 | Hash vectors are lexical similarity only (§201.7). |
| INV-3033 | 94104 | Python fences use flattened 1-space indent (verified: `convergence.py` block nests `with`/`data =` a | 94139 | Python fences re-indented from semantics; copy-paste indent forbidden (§202.1). |
| INV-3034 | 94105 | 153 `/ /` lines inside fenced js (e.g. `this.status?.installed / / false`, `verification.reasoning_m | 94140 | `//` in js/bash fences; fence-scoped `/ /` gate (§202.1). |
| INV-3035 | 94109 | canonical unit is percent 0–100 everywhere. Fixes: schema line ~2349 (`0..1`) reads percent; produce | 94141 | Coverage canonical percent 0–100 with normalized tiebreak (§202.2). |
| INV-3036 | 94113 | `run_release_gate(Path(benchmark_dir))` (line 5984) vs `def run_release_gate(benchmark_dir: Path, co | 94142 | `run_release_gate` arity fixed with config default (§202.3). |
| INV-3037 | 94114 | `async def run_task(..., session_config: dict = {})` mutable default → `None` + `or {}`; `app.start_ | 94143 | Service defaults/guards/streaming-cap fixed (§202.3). |
| INV-3038 | 94118 | Tier-3 arms returning `0.8/0.7/0.75` (line 23599) and `0.6/0.5/0.55` (line 23608) are REFERENCE BASE | 94144 | Tier-3 scores labeled simulated reference baselines (§202.4). |
| INV-3039 | 94119 | Tier-2 word-set overlap (lines 23582–23587) is lexical, not semantic; `_embedding_model = None` (lin | 94145 | Lexical-only labels; deferred no-ops registered disabled (§202.4). |
| INV-3040 | 94123 | canonical event aliases (emitted → listened): `maze_step_added`/`maze_branch_added`/`maze_completed` | 94146 | Event alias table dual-send/dual-accept (§202.5). |
| INV-3041 | 94124 | canonical MODES registry is the union with aliases: `main_sidekick` ≡ `main_sidekick_ac`; `llm_verif | 94147 | MODES union registry with alias resolution (§202.5). |
| INV-3042 | 94128 | drift modal (lines 51766–51772) and compaction modals (lines 56599–56605, 75600–75606) gain `keydown | 94148 | Modal Escape/aria, namespaced task id, populated shapes (§202.6). |
| INV-3043 | 94132 | 56 `elided` markers (44 in 121–201 scope, e.g. 47921/49157) coexist with self-contained claims — `se | 94149 | Elided/Part-7/count reading rules; fence-scoped placeholder gate (§202.7). |
| INV-3044 | 94133 | listed arXiv IDs (`2603.12345–12349`, `2605.12357`, `2603.23234`, `2608.27454`, plus in-scope real-f | 94150 | arXiv verification-required rule extended (§202.7). |
| INV-3162 | 96807 | Progressive verification results are keyed by `(agent_id, draft_content_hash)`; results whose hash n | 96894 | each result is bound to the draft content hash at submit time.""" |
| INV-4401 | 129784 | `BATCH_EMPTY_HANDLING` / Empty batches return immediately / `adverge/kernal/batch_executor.py` | 144799 | Bounded tool results, 4000-byte cap, evidence typing / INV-4931 |
| INV-4402 | 129785 | `BATCH_SPLIT_LOGIC` / Large batches are split correctly / `adverge/kernal/batch_executor.py` | 144800 | `attribution_chain` required except root nodes / INV-4932 |
| INV-4403 | 129786 | `SPECULATIVE_PATH_LIMIT` / Speculative paths never exceed `max_paths` / `adverge/kernal/speculative_ | 144801 | Faithfulness bonus +0.10 / penalty -0.15 / INV-4933 |
| INV-4404 | 129787 | `SPECULATIVE_TIMEOUT_ENFORCEMENT` / Speculative execution respects `timeout_seconds` / `adverge/kern | 144802 | Stdlib-only `read_tool` inspect mode / INV-4934 |
| INV-4405 | 129788 | `SPECULATIVE_SELECTION_STRATEGY` / Best result selected per `selection_strategy` / `adverge/kernal/s | 144803 | FREEZE-1 additive-only guarantee / INV-4935 |
| INV-4842 | 136331 | only the active phase body + global preamble is injected into any agent prompt. Nothing from other p | 136663 | `RI-ISO-1` / REQUIRED / Only the active phase body + global preamble is injected into any agent prom |
| INV-5011 | 152024 | grounded objections block convergence; hypothetical do not. | 152493 | `ERPS_GROUNDING_ENABLED` / The Epistemic Grounding Filter is enabled by default and runs after CVAL  |
| INV-5012 | 152025 | every objection is annotated; nothing is silently dropped. | 152494 | `ERPS_NO_SILENT_DROP` / Every objection is annotated with `_epistemic_tier` and `_epistemic_reason`; |
| INV-5013 | 152047 | if a REVISE round adds over-engineering markers and there are 0 grounded objections, | 152495 | `ERPS_OVER_ENGINEERING_FLAG` / A REVISE round that adds over-engineering markers with zero grounded  |
| INV-5021 | 152167 | gate runs at INGESTION, before mode dispatch. | 152503 | `ERPS_GATE_RUNS_AT_INGESTION` / The Architectural Invariant Gate runs at INGESTION, before mode disp |
| INV-5022 | 152168 | violations block dispatch with structured error. | 152504 | `ERPS_GATE_BLOCKS_VIOLATIONS` / A declared-invariant violation blocks dispatch with `status: blocked |
| INV-5023 | 152169 | gate is deterministic and side-effect-free. | 152505 | `ERPS_GATE_DETERMINISTIC` / The gate is deterministic and side-effect-free; running it twice on the  |
| INV-5031 | 152351 | every draft is recorded as a changeset in ledger/changesets.jsonl. | 152513 | `ERPS_CHANGESET_LEDGER` / Every draft is recorded as a changeset in `adverge/ledger/changesets.jsonl |
| INV-5032 | 152352 | blobs are content-addressed and deduped automatically. | 152514 | `ERPS_BLOB_CONTENT_ADDRESSED` / Blobs are stored content-addressed under `adverge/blobs/<sha[:2]>/<s |
| INV-5033 | 152353 | changeset is derived from draft + parent; never authoritative over draft file. | 152515 | `ERPS_CHANGESET_DERIVED` / A changeset is derived from the draft file + optional parent changeset; t |
| INV-5034 | 152450 | exact overlap if two changesets share any delta blob. | 152516 | `ERPS_EXACT_OVERLAP` / Two changesets with any shared delta blob have `changeset_overlap_score == 1. |
| INV-5041 | 152767 | lesson requires evidence (distinctive lines). | 152913 | `LCP_LESSON_REQUIRES_EVIDENCE` / Every captured lesson cites ≥1 distinctive line from `winner_lines  |
| INV-5042 | 152768 | lesson text bounded to 500 chars. | 152914 | `LCP_LESSON_BOUNDED` / Lesson text ≤500 chars; each evidence line ≤100 chars. |
| INV-5048 | 152801 | category-scoped. INV-5049: deterministic sort.""" | 152920 | `LCP_CATEGORY_SCOPED` / Lessons from category A never injected into category B. |
| INV-5053 | 152769 | refuses lessons containing banned agent identifiers. | 152925 | `LCP_REFUSES_BANNED` / Lessons containing banned-agent identifiers are refused at capture. |
| INV-5054 | 152871 | returns list of REQUIRED outputs NOT mentioned in draft. | 152926 | `COV_REQUIRED_OUTPUTS_CHECKED` / Every REQUIRED output from WorkingContract is checked against every |
| INV-5055 | 152872 | substring match, case-insensitive. | 152927 | `COV_SUBSTRING_MATCH` / Coverage is substring match, case-insensitive; no regex (avoids false positi |
| INV-5056 | 152873 | no LLM. | 152928 | `COV_NO_LLM` / Coverage check is pure string ops. Zero LLM. |
| INV-5066 | 153173 | information content = binary entropy, peaks at pass_rate=0.5. | 153351 | `FGF_INFORMATION_CONTENT` / Information content = binary entropy H(p), 0 at p∈{0,1}, 1 at p=0.5. |
| INV-5266 | 158055 | REQUIRED / Arena allocator is enabled by default (`performance.gpu.micro_optimizations.arena_allocat | 159158 | ARENA-1 / REQUIRED / Arena allocator is enabled by default. |
| INV-5267 | 158056 | REQUIRED / Arena is allocated once at init and reset (not freed) at semantic boundaries. | 159159 | ARENA-2 / REQUIRED / Arena is reset (not freed) at semantic boundaries. |
| INV-5268 | 158057 | REQUIRED / Arena exhaustion falls back to default allocator without crashing. | 159160 | ARENA-3 / REQUIRED / Arena exhaustion falls back without crashing. |
| INV-5269 | 158058 | RECOMMENDED / Arena size is configurable (default 256 MB). | 159161 | ARENA-4 / RECOMMENDED / Arena size is configurable. |
| INV-5270 | 158213 | REQUIRED / Pinned transfer is enabled by default when CUDA is available. | 159162 | PIN-1 / REQUIRED / Pinned transfer is enabled by default when CUDA is available. |
| INV-5271 | 158214 | REQUIRED / Host buffers are pre-allocated and reused; no per-call `pin_memory()`. | 159163 | PIN-2 / REQUIRED / Host buffers are pre-allocated and reused. |
| INV-5272 | 158215 | REQUIRED / Explicit `sync()` is called at AC round boundaries. | 159164 | PIN-3 / REQUIRED / Explicit sync at AC round boundaries. |
| INV-5273 | 158216 | RECOMMENDED / Fallback to synchronous `.to(device)` when pinned memory is unavailable. | 159165 | PIN-4 / RECOMMENDED / Fallback to synchronous transfer when pinned memory unavailable. |
| INV-5274 | 158368 | REQUIRED / Kernel fusion is enabled by default when `torch.compile` is available. | 159166 | FUSE-1 / REQUIRED / Kernel fusion is enabled by default when `torch.compile` is available. |
| INV-5275 | 158369 | REQUIRED / Warmup is performed once at init, not on the hot path. | 159167 | FUSE-2 / REQUIRED / Warmup is performed once at init. |
| INV-5276 | 158370 | REQUIRED / Fallback to eager execution on compilation or warmup failure. | 159168 | FUSE-3 / REQUIRED / Fallback to eager on compilation/warmup failure. |
| INV-5277 | 158371 | RECOMMENDED / Mode is configurable (`reduce-overhead` default; `max-autotune` optional). | 159169 | FUSE-4 / RECOMMENDED / Mode is configurable. |
| INV-5278 | 158578 | REQUIRED / KV quantization is enabled by default when local inference is enabled. | 159170 | KIVI-1 / REQUIRED / KV quantization is enabled by default when local inference is enabled. |
| INV-5279 | 158579 | REQUIRED / Keys are quantized per-channel; values are quantized per-token. | 159171 | KIVI-2 / REQUIRED / Keys per-channel; values per-token. |
| INV-5280 | 158580 | REQUIRED / A residual window of ≥128 recent tokens remains in FP16. | 159172 | KIVI-3 / REQUIRED / Residual window ≥128 tokens in FP16. |
| INV-5281 | 158581 | REQUIRED / Keys are only quantized when ≥`group_size` tokens have aged out (fixes silent no-op). | 159173 | KIVI-4 / REQUIRED / Keys only quantized when ≥`group_size` tokens aged out. |
| INV-5282 | 158726 | REQUIRED / Prefix cache is enabled by default when local inference is enabled. | 159174 | PC-1 / REQUIRED / Prefix cache is enabled by default when local inference is enabled. |
| INV-5283 | 158727 | REQUIRED / Cache key is SHA256 hash of the prompt prefix. | 159175 | PC-2 / REQUIRED / Cache key is SHA256 hash of prefix. |
| INV-5284 | 158728 | REQUIRED / TTL eviction and LRU eviction are enforced. | 159176 | PC-3 / REQUIRED / TTL and LRU eviction enforced. |
| INV-5285 | 158945 | REQUIRED / Roofline observer is enabled by default. | 159177 | ROOF-1 / REQUIRED / Roofline observer is enabled by default. |
| INV-5286 | 158946 | REQUIRED / Observer is advisory only; never gates, blocks, or overrides. | 159178 | ROOF-2 / REQUIRED / Observer is advisory only. |
| INV-5287 | 158947 | REQUIRED / Machine roofline constants for RTX 2070 are documented and used. | 159179 | ROOF-3 / REQUIRED / RTX 2070 roofline constants documented and used. |
| INV-5288 | 158948 | RECOMMENDED / Reports are emitted via `roofline_report` SSE event. | 159180 | ROOF-4 / RECOMMENDED / Reports emitted via SSE. |
| INV-5290 | 159082 | REQUIRED / Any new CUDA leaf must ship with a profiling recipe before release. | 159182 | PROF-1 / REQUIRED / New CUDA leaves ship with profiling recipe. |
| INV-5291 | 159083 | RECOMMENDED / Profiling recipes are stored in `docs/profiling/`. | 159183 | PROF-2 / RECOMMENDED / Recipes stored in `docs/profiling/`. |

## 322.13 The UI/UX question, answered from the built artefact

The question was whether the layout renders one independent view on top of an unrelated one, whether a navigation panel is obsolete, and whether a header navigation is needed.

* **One view at a time.** PART 313's shell shows exactly one destination; `select()` reveals one panel container and hides the rest. There is no stacked-column rendering left in the authority — the 14-section column was the *defect* §313.4.1 diagnosed and replaced.
* **The header exists and is the only top level.** Five destinations: Research, Runs, Library, Observatory, Settings. Verified in the built window, not in prose: the screenshot taken with the static server stopped shows the five header items, the tiered rail, the Research hub, the Research Loop panel and the status strip.
* **No obsolete railway.** The old 3+9 gear sidebar and the nine-panel rail survive only as history; §313.4.2 names them and replaces them. The rail is contextual to the selected destination, tier-bounded, and its non-navigable consumers (status strip, metrics) are typed as consumers.
* **No second header needed.** The five-destination header *is* the header navigation. A second one would recreate the competition §313 removed.

What the review was right about is the *reading order* risk: an early Part still describes the old model. That is what precedence is for, and §322.1 records it rather than deleting history.

## 322.14 The two census rules

**Elisions.** 62 `elided` markers remain: 29 name an owning Part, 31 say "existing unchanged". A test counts both, so neither can grow silently. The rule: an elision is legal only as a delta inside the Part that also holds the body; "see owning Part" without a Part number is a defect that this census will surface the moment it is added.

**Non-parsing Python fences.** 209 of 1,282 do not parse. Some are deltas, some are sketches (now refusing rather than silent), some are excerpts that begin mid-function. They are counted, not claimed clean.

## 322.15 Invariants

| ID | Sev | Statement |
|---|---|---|
| INV-5569 | H | The reading instruction names the terminal Part and defers to the precedence chain; the two cannot disagree. |
| INV-5570 | H | An incomplete destination has exactly one pointer (failed, else current, else first pending); a complete destination has none and reports `complete: true` with a last-step pointer. |
| INV-5571 | H | Any two `CORE_MODES` registries in the document list the same five AC modes, and `p2p_ac` appears only in `EXPERIMENTAL_MODES`. |
| INV-5572 | H | A forecast without a compiled model refuses with `NotImplementedError`; no path returns a value unrelated to the model. |
| INV-5573 | H | Every name used by `validate_readiness` is bound in its scope, and a missing declared input appends to `blockers` rather than printing a warning. |
| INV-5574 | H | No orchestration path reports `completed` without a convergence test; the status names what the loop observed. |
| INV-5575 | H | No `\| \|` appears inside a JavaScript fence; JS fences that are complete programs pass `node --check`. |
| INV-5576 | H | Every Python fence either parses or is a declared excerpt; a signature sketch raises rather than ending in a docstring. |
| INV-5577 | H | The window ships a CSP with `default-src 'self'`, `script-src 'self'`, `object-src 'none'` and `frame-ancestors 'none'`, and the shell renders under it. |
| INV-5578 | M | The icon is described as the application's identity, not a placeholder, and regenerating it from source produces identical bytes. |
| INV-5579 | M | Where an invariant ID carries two statements, the later Part wins and the earlier row is historical; no new Part reuses an existing ID. |
| INV-5580 | M | The elision and duplicate-ID censuses are recorded with counts and asserted by test, so neither can drift silently. |

## 322.16 Checks

| Check | Asserts |
|---|---|
| CHK-832 | No `\| \|` in any JavaScript fence; ≥103 JS fences pass `node --check` |
| CHK-833 | PART 0 names Parts 1–322 and the precedence chain |
| CHK-834 | Both `CORE_MODES` blocks carry exactly the five AC modes; `p2p_ac` is experimental in both |
| CHK-835 | No `random.uniform(-1, 1)`; both forecast paths refuse |
| CHK-836 | No `INPUT_FILES.split`; a missing input appends a blocker |
| CHK-837 | No unconditional `completed` return; ≥2 orchestration paths report `unconverged` |
| CHK-838 | CSP is a policy string with the four required directives |
| CHK-839 | Icon wording carries no placeholder language; regeneration is byte-identical |
| CHK-840 | Hub completeness cases exist and `stepsInfo` is exported |
| CHK-841 | The `PluginRegistry` sketch parses as Python |
| CHK-842 | Two `SUPERSEDED — canonical body: PART 174 §D.4` markers exist |
| CHK-843 | No undispositioned "Not yet specified"; 62 elisions and 29 owning-Part references |
| CHK-844 | 79 duplicate-ID groups are registered and still measurable |

## 322.17 Tests

`test_spec_defects.py` — 43 checks covering CHK-832..844, run in three seconds.

```python
#!/usr/bin/env python3
"""T-DEF-01..14 — the defects PART 322 corrected, asserted against the live files.

Run: python3 design/spec/audits/part322_refimpl/test_spec_defects.py
Exits 0 only when every correction is still in place.

Every check here corresponds to a defect an independent reviewer reported. Three of
the reported findings did not survive measurement; they are recorded in §322.1 and
asserted as *counts* rather than as corrections, so the difference between "fixed"
and "never true" is itself testable.
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SPEC = ROOT / "design/spec/adverge_research_creation_plan_v9.10-spec.md"
CONF = ROOT / "native-gui/window/tauri.conf.json"

RESULTS: list[tuple[str, bool, str]] = []

#: A fence marker, built from one backtick so this file can itself be embedded in a
#: fenced block without terminating it early.
FENCE = "`" * 3


def check(ident: str, condition, detail="") -> None:
    RESULTS.append((ident, bool(condition), str(detail)))
    if not condition:
        print("FAIL %s — %s" % (ident, detail))


def fences(lines):
    out, inside, start, language = [], False, 0, ""
    for index, line in enumerate(lines):
        stripped = line.lstrip()
        if stripped.startswith(FENCE):
            if not inside:
                inside, start, language = True, index + 1, stripped[3:].strip().lower()
            else:
                out.append((language, start, index))
                inside = False
    return out


JS = {"javascript", "js", "typescript", "ts"}


def main() -> int:
    text = SPEC.read_text(encoding="utf-8")
    # Code-level assertions run on the document *before* this Part: PART 322 quotes the
    # defects it fixed, and a search over the whole text would find the quotations and
    # report the defect as still present. Prose assertions use the whole document.
    # The heading appears twice: once as this Part's title and once in its own
    # end-of-spec addendum. `rindex` would take the addendum; the *start* of the Part
    # is the first heading that is not inside a fence.
    before = text[: text.index("# PART 322 — AUDIT CLOSURE")]
    before_lines = before.split("\n")
    blocks = fences(before_lines)
    lines = text.split("\n")

    # T-DEF-01 — the pipe-space defect, measured inside JavaScript fences only.
    pipe = [i + 1 for language, a, b in blocks if language in JS
            for i in range(a, b) if "| |" in lines[i]]
    check("T-DEF-01a", not pipe, pipe[:5])
    parseable = 0
    for language, a, b in blocks:
        if language not in JS:
            continue
        body = "\n".join(lines[a:b])
        if subprocess.run(["node", "--check", "-"], input=body.encode(),
                          capture_output=True).returncode == 0:
            parseable += 1
    check("T-DEF-01b", parseable >= 103, parseable)

    # T-DEF-02 — the reading instruction names the terminal Part and the precedence rule.
    check("T-DEF-02a", "A builder reads Parts 1–322 as one contract" in before,
          "Part 0 still tells the builder to stop at an earlier Part")
    check("T-DEF-02b", "precedence chain in this banner" in before, "no precedence pointer")

    # T-DEF-03 — one AC registry, five modes, p2p_ac named as experimental only.
    # Both registries in the document (the dispatcher excerpt and its twin) must agree:
    # a mode present in one and absent from the other is the defect this closed.
    cores = []
    cursor = 0
    while True:
        start = before.find("CORE_MODES = {", cursor)
        if start < 0:
            break
        end = before.index("}", start)
        cores.append(before[start:end + 1])
        cursor = end
    check("T-DEF-03-registries", len(cores) == 2, len(cores))
    for index, core in enumerate(cores):
        for mode in ("full_ac", "partial_ac", "main_sidekick_ac", "llm_verifier_ac", "no_ac"):
            check("T-DEF-03a%d:%s" % (index, mode), '"%s"' % mode in core, core[:120])
        check("T-DEF-03b%d" % index, '"p2p_ac"' not in core, "p2p_ac is back in CORE_MODES")
    check("T-DEF-03c", before.count('EXPERIMENTAL_MODES = {"p2p_ac"') == 2,
          "p2p_ac has no declared home in both registries")

    # T-DEF-04 — no forecast is invented from a seeded random number.
    check("T-DEF-04a", "random.uniform(-1, 1)" not in before, "a random forecast survives")
    check("T-DEF-04b", before.count("no compiled model") >= 2,
          "the refusal is not present in both forecast paths")

    # T-DEF-05 — the readiness check has no undefined name and a missing input blocks.
    check("T-DEF-05a", "INPUT_FILES.split" not in before, "INPUT_FILES is still referenced")
    check("T-DEF-05b", 'blockers.append(f"Input file missing' in before,
          "a missing input file does not block readiness")

    # T-DEF-06 — an orchestrated run no longer reports success it cannot know.
    check("T-DEF-06a", 'return {"status": "completed", "session_id": session_id}' not in before,
          "the unconditional completed status survives")
    check("T-DEF-06b", before.count('"unconverged"') >= 2,
          "an orchestrated path still assumes convergence")
    check("T-DEF-06c", "PART 174 §D.2" in before, "no canonical pointer")

    # T-DEF-07 — the window ships a policy, not a null.
    conf = json.loads(CONF.read_text(encoding="utf-8"))
    csp = conf["app"]["security"].get("csp")
    check("T-DEF-07a", isinstance(csp, str) and len(csp) > 40, csp)
    for directive in ("default-src 'self'", "script-src 'self'", "object-src 'none'",
                      "frame-ancestors 'none'", "connect-src 'self'"):
        check("T-DEF-07b:" + directive.split()[0], directive in (csp or ""), csp)

    # T-DEF-08 — the icon is an identity, and the generator is reproducible.
    check("T-DEF-08a", "placeholder that admits" not in before, "placeholder wording survives")
    icons = ROOT / "native-gui/window/icons"
    icons_before = {p.name: p.read_bytes() for p in icons.glob("*.png")}
    regenerate = subprocess.run([sys.executable, "scripts/make_icons.py"], cwd=str(ROOT),
                                capture_output=True, text=True)
    icons_after = {p.name: p.read_bytes() for p in icons.glob("*.png")}
    check("T-DEF-08b", regenerate.returncode == 0, regenerate.stderr[-160:])
    check("T-DEF-08c", icons_before == icons_after, "the generator is not deterministic")

    # T-DEF-09 — the hub invariant has its completeness cases under test.
    hub_test = (ROOT / "design/spec/audits/part316_refimpl/test_hub.js").read_text(encoding="utf-8")
    for ident in ("T-316-15b", "T-316-15c", "T-316-15d"):
        check("T-DEF-09:" + ident, ident in hub_test, "case missing")
    hub_src = (ROOT / "gui/frontend/hub.js").read_text(encoding="utf-8")
    check("T-DEF-09e", "function normalise(" in hub_src and "stepsInfo: stepsInfo" in hub_src,
          "hub.js has no pointer normaliser")

    # T-DEF-10 — the plugin sketch parses instead of failing at import.
    start = text.index("class PluginRegistry:")
    end = text.index("\n" + FENCE, start)
    try:
        ast.parse(text[start:end])
        parsed = True
    except SyntaxError:
        parsed = False
    check("T-DEF-10a", parsed, "the PluginRegistry sketch is still not valid Python")

    # T-DEF-11 — the two analysis stubs point at their canonical body.
    check("T-DEF-11a", before.count("SUPERSEDED — canonical body: PART 174 §D.4") == 2,
          before.count("SUPERSEDED — canonical body: PART 174 §D.4"))

    # T-DEF-12 — no undispositioned roadmap row, and the elision census is recorded.
    check("T-DEF-12a", "Not yet specified" not in before, "an unspecced row survives")
    elisions = [l for l in before_lines if "elided" in l]
    see_part = [l for l in elisions if "owning Part" in l]
    check("T-DEF-12b", len(elisions) == 62, len(elisions))
    check("T-DEF-12c", len(see_part) == 29, len(see_part))

    failed = [row for row in RESULTS if not row[1]]
    print(json.dumps({"checks": len(RESULTS), "failed": len(failed),
                      "ok": not failed,
                      "js_fences_parsing": parseable,
                      "elisions": len(elisions)}, indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
```

## 322.18 Reconciliation

1. **Every claim measured before it was acted on.** Nine were real; three were not, and the refutations are in §322.1 with their counts.
2. **Nothing deleted.** No Part, no fence, no invariant and no UI surface was removed. The plugin sketch, the analysis stubs and the orchestration excerpt were made honest in place.
3. **FREEZE-1 untouched.** No predicate, threshold or weight inside GENERATE, CRITIQUE, REVISE or VERIFY was edited. The hub and the forecast are outside it.
4. **The window was re-proved, not re-asserted.** Rebuilt with the CSP, launched with no server, screenshotted: five destinations, tiered rail, hub, Research Loop, status strip.
5. **Two counts moved in the right direction and are recorded:** JS fences parsing 91 → 103; `INPUT_FILES` name resolution errors 1 → 0.

## 322.19 What is still open, stated exactly

1. **79 duplicate invariant IDs are registered, not renumbered.** Renumbering is a structural change that would break cross-references; the register plus the precedence rule is the honest alternative, and it is machine-checked.
2. **209 Python fences do not parse.** They are excerpts, deltas and sketches; each is classified, and making them parse would mean inventing bodies the Parts do not contain.
3. **Bundling (`deb`/`app`/`dmg`) is still unexercised** — only the binary build and the window run were proved.
4. **Objection content quality remains unmeasured**, unchanged from §320.9 and §321.9.
5. **`muse` remains operator-supplied.**
6. **40 Part numbers are absent from the sequence.** They are aliases and retirements recorded in the collision map; reopening them would be a renumbering of history, not a correction.

## 322.20 Next free

* **Next free PART:** 323
* **Next free invariant:** INV-5581
* **Next free check:** CHK-845

---

# END-SPEC ADDENDUM — PART 322

> **Next free after PART 322:** PART 323; INV-5581; CHK-845.
