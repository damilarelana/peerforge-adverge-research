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

  /* One helper per module: read the key, fall back to the literal this module
   * already rendered. A locale switch can never produce a blank or a raw key
   * where English used to be — the fallback is the string that was there. */
  function tr(key, fallback) {
    var i18n = (typeof global !== "undefined" && global.PeerForgeI18n) ||
               (typeof window !== "undefined" && window.PeerForgeI18n);
    if (!i18n || typeof i18n.t !== "function") { return fallback; }
    var value = i18n.t(key);
    return value === key ? fallback : value;
  }

  /* Count agreement, resolved at render time from the catalogue's own rule.
   * This mirrors tr() because the catalogue loads after this module and a Node
   * import may load this module alone. */
  function plural(n, one, many) {
    var i18n = (typeof global !== "undefined" && global.PeerForgeI18n) ||
               (typeof window !== "undefined" && window.PeerForgeI18n);
    if (i18n && typeof i18n.plural === "function") { return i18n.plural(n, one, many); }
    return Number(n) === 1 ? one : many;
  }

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
      lede: "What runs may read, what must pass, how they behave, and how dense the UI is. Providers first; rare settings under Advanced."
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
    /* Settings is read → change → reload in this build, because that is the
     * only pipeline it has: the configuration is a file, there is no validated
     * write path (§323.8.3), and a checklist that named Providers/Routing/
     * Budgets promised a surface the route never sent. */
    settings: [
      { id: "read", label: "Read values" },
      { id: "change", label: "Change what is wrong" }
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

  /* PART 333 §333.3: what a run cost, in the one place the page states what
   * happened. Three outcomes, and the third one is not zero: a run with no
   * measured usage says so, a run with tokens but no declared rate says that,
   * and only a priced run prints a number. */
  function costLine(run) {
    var usage = run && run.usage;
    if (!usage || typeof usage !== "object") {
      return "Cost: not measured for this run.";
    }
    if (num(usage.cost_usd) === null) {
      return "Cost: tokens measured, no declared rate.";
    }
    var tokens = (num(usage.tokens_in) || 0) + (num(usage.tokens_out) || 0);
    return "Cost: $" + Number(usage.cost_usd).toFixed(4) + " across " + tokens + " tokens.";
  }

  /* A halt is a stop with a named cause, not a generic failure. The reasons
   * are the ones the engine emits; anything else prints as-is. */
  function haltLine(reason) {
    var map = {
      "budget_cost": "cost ceiling reached",
      "budget_wall_clock": "time ceiling reached",
      "budget_agent_calls": "call ceiling reached",
      "cost_rate_missing": "a cost ceiling was armed without declared rates"
    };
    return map[reason] || String(reason || "");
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
      /* Unknown is not failure. A page that has not fetched yet must not open on
       * a red step; `failed` is reserved for a caller that says the route itself
       * did not answer (settings_read === false). */
      if (stepId === "read") {
        if (c.settings_read === true) { return "done"; }
        return c.settings_read === false ? "failed" : "current";
      }
      if (stepId === "change") { return c.settings_read === true ? "current" : "pending"; }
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
      return { id: step.id,
               label: tr("hub." + destination + ".step." + step.id, step.label),
               state: stepState(destination, step.id, ctx) };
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

    /* A finished run has a report on disk. That is a standing offer to read it,
     * not a step that disappears the moment the file exists: the checklist's
     * `read` step is marked done by the artifact's presence, so keying the card
     * off "not complete" made the result unreachable from this page. */
    if (has(c.final_artifact)) {
      return {
        step: "read",
        headline: tr("hub.read_ready", "The last run finished and its result is on disk"),
        detail: String(c.final_artifact),
        cta: tr("hub.read_cta", "Read the result"),
        panel: "docs"
      };
    }

    /* A complete destination has no waiting step. Saying so is better than inventing
     * one: the checklist is done, and the next real action is elsewhere. */
    if (info.complete) {
      return {
        step: pointer,
        headline: tr("hub.nothing_waiting", "Nothing is waiting here"),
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
          detail: "Full adversarial convergence is the default; pick a lighter mode only if the task is small." +
            (num(c.providers_missing_key) > 0
              ? " " + c.providers_missing_key + " " +
                plural(c.providers_missing_key, "provider key is", "provider keys are") +
                " missing, so no run will dispatch until that is fixed."
              : ""),
          cta: "Choose a mode",
          panel: "research"
        };
      }
      /* A missing provider key blocks the very first run, so it outranks "ready
       * to run". It is not an error state and it is not hidden in Settings: the
       * destination that starts runs is where it is reported. */
      var missingKeys = num(c.providers_missing_key);
      if (missingKeys !== null && missingKeys > 0) {
        return {
          step: "run",
          headline: missingKeys + " " +
            plural(missingKeys, "provider key missing", "provider keys missing"),
          detail: num(c.providers_keys_declared) === null
            ? "A harness whose key variable is unset cannot be dispatched. Settings → Providers & routing lists which."
            : missingKeys + " of " + c.providers_keys_declared + " " +
              plural(c.providers_keys_declared, "declared key variable is",
                     "declared key variables are") +
              " unset in this process; a harness without its key cannot be dispatched.",
          cta: "Open Providers & routing",
          panel: "matrix-config"
        };
      }
      /* Unconfigured routing is not a blocker while the scheduler still has
       * candidates: legacy mode dispatches from the roster. It becomes the
       * waiting line only when nothing can run at all, and otherwise it is a
       * sentence in the ready line, because a headline that says "nothing is
       * configured" beside a runnable state is a headline that trains people to
       * ignore headlines. */
      if (num(c.providers_schedulable) === 0) {
        return {
          step: "run",
          headline: "Nothing can be dispatched",
          detail: num(c.providers_roster) === null
            ? "The scheduler resolved no candidates and the roster count could not be read."
            : c.providers_roster + " " +
              plural(c.providers_roster, "harness is", "harnesses are") +
              " on the roster and none is enabled for this workflow. Open the matrix and enable one.",
          cta: "Open Providers & routing",
          panel: "matrix-config"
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
      var readiness = num(c.reference_count) === null
        ? "Curated sources: " + unknown("reference_count") + "."
        : (c.reference_count === 0
            ? "No curated sources yet. The run can start without them."
            : c.reference_count + " " +
              plural(c.reference_count, "curated source will be passed to the generator.",
                     "curated sources will be passed to the generator."));
      if (num(c.providers_configured) === 0) {
        readiness += " Routing falls back to the roster: no provider record is configured.";
      }
      return {
        step: "run",
        headline: "Ready to run",
        detail: readiness,
        cta: "Start the run",
        panel: "research"
      };
    }

    if (destination === "runs") {
      var waiting = num(c.approvals_waiting);
      if (waiting !== null && waiting > 0) {
        return {
          step: "agents",
          headline: waiting + " " + plural(waiting, "action is", "actions are") +
            " waiting for your decision",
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
      // `/api/v3/runs/status` reports a compact run record. It carries
      // `status`, `rounds`, `mode`, `agent_count` and the task id; it does not
      // carry `phase` (a live-run field). Reading `run.phase` unconditionally
      // printed "Phase cannot read run.phase, round cannot read run.round" on a
      // perfectly readable last run. Name the fact that exists; fall back to
      // the phase only when a live run actually supplies one.
      var runName = has(run.task_id) ? String(run.task_id) : "the last run";
      var statusWord = has(run.status) ? String(run.status).replace(/_/g, " ") : "";
      if (run.status === "failed") {
        var stopped = has(run.stop_reason)
          ? "Stopped: " + haltLine(run.stop_reason) + ". "
          : (has(run.halted_reason) ? "Stopped: " + haltLine(run.halted_reason) + ". " : "");
        return {
          step: pointer || "verified",
          headline: "The run stopped" + (has(run.phase) ? " at " + run.phase : ""),
          detail: stopped + (statusWord ? "Status: " + statusWord + ". " : "") +
                  "Task " + runName + ". " + costLine(run) +
                  " The trace holds the last decision before the stop.",
          cta: "Open the trace",
          panel: "trace-view"
        };
      }
      if (has(run.phase)) {
        return {
          step: pointer || "agents",
          headline: "Phase " + run.phase + ", round " +
                    (num(run.round) === null ? unknown("run.round") : run.round),
          detail: (num(run.agent_count) === null
            ? "Agents: " + unknown("run.agent_count") + "."
            : run.agent_count + " " +
              plural(run.agent_count, "agent recorded", "agents recorded") +
              " for this run.") + " " + costLine(run),
          cta: "Open Pipeline status",
          panel: "pipeline-status"
        };
      }
      var rounds = num(run.rounds);
      return {
        step: pointer || "agents",
        headline: (statusWord ? "Last run: " + statusWord : "Last run " + runName),
        detail: (has(run.mode) ? "Mode " + run.mode + " · " : "") +
                (rounds === null ? "Rounds: " + unknown("run.rounds") : rounds + " " +
                 plural(rounds, "round", "rounds")) +
                (num(run.agent_count) === null ? "" : " · " + run.agent_count + " " +
                 plural(run.agent_count, "agent", "agents")) +
                " · Task " + runName + ". " + costLine(run),
        cta: "Open Agents",
        panel: "agents-view"
      };
    }

    if (destination === "library") {
      /* PART 348 §348.5. This branch used to lead with `report_count` and say
       * "Cannot read what has been published" on every visit: no route in this
       * build serves a report index, so the sentence described a field that does
       * not exist rather than a state. It now leads with the document index that
       * `/api/v3/docs/status` really sends, and says plainly that reports have no
       * index of their own — a fact, not a failure. */
      if (c.docs_declared === true && c.docs_built === false) {
        return {
          step: "indexed",
          headline: "No document index in this build",
          detail: "The library index route reports that the document index is not built. Reports written by runs are listed in Documents.",
          cta: "Open Documents",
          panel: "docs"
        };
      }
      var indexed = num(c.indexed_count);
      if (indexed === null) {
        return {
          step: "indexed",
          headline: "Cannot read the library index",
          detail: "The index route did not return, so nothing here is a zero. Open the index and it will say which of the two is true.",
          cta: "Open the library index",
          panel: "docs"
        };
      }
      if (indexed === 0) {
        return {
          step: "learned",
          headline: "Nothing has been indexed yet",
          detail: "The index fills as runs write their notes; a run has to reach its final step before anything lands here.",
          cta: "Open Research",
          panel: "research"
        };
      }
      return {
        step: "indexed",
        headline: indexed + " " + plural(indexed, "document available", "documents available"),
        detail: "Report documents are counted from the task store; the library does not claim a separate wiki index.",
        cta: "Open Documents",
        panel: "docs"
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
          headline: degraded + " " + plural(degraded, "check is", "checks are") + " degraded",
          detail: "Open the check that is red before trusting any number below it.",
          cta: "Open Observability",
          panel: "observability"
        };
      }
      /* A check that did not report is not a passing check. This build's
       * protocol conformance is `unknown`, so the honest headline is neither
       * "all green" nor "degraded" — it is the count that could not be read. */
      var unread = num(c.unknown_checks);
      if (unread !== null && unread > 0) {
        return {
          step: "checked",
          headline: unread + " " + plural(unread, "check could", "checks could") +
            " not be measured",
          detail: "Nothing is failing, and nothing unread counts as green. The " +
                  "inspector names each one.",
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
      if (c.settings_read !== true) {
        return {
          step: "read",
          headline: "Cannot read the configuration",
          detail: "The settings route did not return. Nothing here is a default filled in to look complete.",
          cta: "Retry",
          panel: "settings"
        };
      }
      return {
        step: "change",
        headline: num(c.settings_leaf_count) === null
          ? "The configuration is readable"
          : c.settings_leaf_count + " " +
            plural(c.settings_leaf_count, "setting is", "settings are") + " readable",
        detail: "Five sections; the handful you will change are on the section itself and the rest are behind its Advanced disclosure. Provider records are the one thing written from here; keys are edited in the file, then a reload.",
        cta: "Open Settings",
        panel: "settings"
      };
    }

    return null;
  }

  /* PART 356: a call to action may not advertise a surface this build does not
   * mount. `built` is the shell's own computed mount list — the same one the
   * rail splits on — so the two panes cannot disagree about what exists.
   *
   * The measurement still renders: the headline and the detail are facts about
   * the run, not about the build. Only the promise changes. A primary control
   * that opens "declared but not mounted" is worse than no control, because it
   * teaches the reader to stop trusting the "Next" line. */
  function builtMap(built) {
    if (!built) { return null; }
    var out = Object.create(null);
    if (Array.isArray(built)) {
      for (var index = 0; index < built.length; index += 1) { out[built[index]] = true; }
      return out;
    }
    if (typeof built === "object") {
      Object.keys(built).forEach(function (panel) {
        if (built[panel]) { out[panel] = true; }
      });
      return out;
    }
    return null;
  }

  function panelName(panel) {
    var rail = global.AdvergeRail;
    if (rail && typeof rail.labelFor === "function") { return rail.labelFor(panel); }
    return String(panel);
  }

  /* PART 356: a panel belongs to exactly one destination, and a link is
   * `/<destination>#<panel>` — the destination the *panel* lives on, not the one
   * the reader happens to be looking at. `/runs`'s "Open Research" action named
   * `research`, and the old expression built `/runs#research`, which the shell
   * discards (the hash belongs to another destination) and then opens the
   * first built surface instead. The label promised Research and delivered
   * Agents. */
  function destinationFor(panel, fallback) {
    var nav = global.AdvergeNav;
    var owned = nav && nav.PANEL_TO_DESTINATION ? nav.PANEL_TO_DESTINATION[panel] : null;
    return owned || fallback;
  }

  /* `built` absent (a caller that does not know the mount list) means "do not
   * second-guess": every action is returned unchanged, so an older host keeps
   * working and only the shell's own call site gains the filter. */
  function resolveAction(destination, ctx, built) {
    var action = nextAction(destination, ctx);
    var map = builtMap(built);
    if (!action || !action.panel || !map) { return action; }
    if (map[action.panel]) { return action; }
    return {
      step: action.step,
      headline: action.headline,
      detail: action.detail + " " + panelName(action.panel) + " " +
              tr("hub.unbuilt_detail", "is declared and not mounted in this build."),
      cta: action.cta,
      complete: Boolean(action.complete),
      unbuilt: true,
      panel: action.panel
    };
  }

  /* Tier-1 cards for the hub. Each card carries a real count or the word
   * "unknown"; a card whose count cannot be computed is still shown, because
   * hiding the surface would be worse than admitting the gap. */
  function cards(destination, ctx, tiers, built) {
    var c = ctx || {};
    var tier1 = tiers && tiers.tier1 ? tiers.tier1 : [];
    var map = builtMap(built);
    var COUNTS = {
      research: { research: function () { return has(c.prompt_present) && c.prompt_present ? "draft ready" : "no draft"; },
                  sources: function () { return num(c.reference_count) === null ? UNKNOWN : c.reference_count + " added"; } },
      runs: { "pipeline-status": function () { return c.active_run && c.active_run.phase ? c.active_run.phase : "idle"; },
              approvals: function () { return num(c.approvals_waiting) === null ? UNKNOWN : c.approvals_waiting + " waiting"; },
              "trace-view": function () { return num(c.trace_count) === null ? UNKNOWN : c.trace_count + " steps"; } },
      library: { docs: function () { return num(c.doc_count) === null ? UNKNOWN : c.doc_count + " files"; },
                 reports: function () { return num(c.report_count) === null ? UNKNOWN : c.report_count + " published"; },
                 search: function () { return num(c.indexed_count) === null ? UNKNOWN : c.indexed_count + " indexed"; } },
      observatory: { observability: function () {
                      if (num(c.degraded_checks) === null) { return UNKNOWN; }
                      if (c.degraded_checks > 0) { return c.degraded_checks + " degraded"; }
                      if (num(c.unknown_checks) !== null && c.unknown_checks > 0) {
                        return c.unknown_checks + " unread";
                      }
                      return c.check_count + " green";
                    },
                     "budget-view": function () { return num(c.cost_cap) === null ? UNKNOWN : c.cost_cap + " cap"; },
                     integrity: function () { return num(c.invariant_failures) === null ? UNKNOWN : c.invariant_failures + " failed"; } },
      settings: { settings: function () { return num(c.settings_leaf_count) === null ? UNKNOWN : c.settings_leaf_count + " settings"; },
                  "matrix-config": function () { return num(c.harness_count) === null ? UNKNOWN : c.harness_count + " harnesses"; } }
    };
    var table = COUNTS[destination] || {};
    return tier1.map(function (panel) {
      var counter = table[panel];
      var count = counter ? counter() : UNKNOWN;
      var split = splitCount(count);
      var unbuilt = Boolean(map) && !map[panel];
      return {
        panel: panel,
        count: count,
        value: split.value,
        unit: split.unit,
        numeric: split.numeric,
        /* A card for a surface with no mount keeps its count — the count is
         * read from the route, not from the panel — and loses its link. */
        unbuilt: unbuilt,
        href: unbuilt ? null
          : "/" + destinationFor(panel, destination) + "#" + panel
      };
    });
  }

  /* The card's number is the point of the card. "0 added" is a number and its
   * unit, and a tile that shows both at caption size wastes the one thing the
   * card was added to say. A count with no number in front ("draft ready",
   * "unknown") is a phrase, not a statistic, and keeps phrase sizing: the
   * stylesheet keys the difference off `numeric`, never off the string's shape
   * at render time. */
  function splitCount(count) {
    var text = String(count === null || count === undefined ? "" : count).trim();
    var match = /^([-+]?\d[\d.,]*%?|unknown|none)\s*(.*)$/i.exec(text);
    if (!match) {
      return { value: text, unit: "", numeric: false };
    }
    var numeric = /^[-+]?\d/.test(match[1]);
    return { value: match[1], unit: match[2], numeric: numeric };
  }


  /* PART 348 §348.2 — the strip.
   *
   * With a subject open the landing page is not a banner above the subject: it is
   * the empty state of the middle pane, and this is what replaces it. Three facts
   * survive, because they are the three a reader still needs while working: where
   * I am, what needs me next, and how far the pipeline got. The lede (a sentence
   * describing the destination you are already looking at), the surface cards
   * (the rail, one column to the left) and the step list's spacing do not.
   *
   * Measured before: 340px of hub above a 164px panel on /observatory.
   */
  /* A pending context is not an unreadable one. Used by both renderers so the
   * first paint never prints a failure the route has not earned. */
  function pendingLine(document) {
    var span = document.createElement("span");
    span.className = "pf-hub-pending";
    span.textContent = tr("hub.reading", "Reading…");
    span.title = "Reading — the context for this destination has not arrived yet; " +
                 "nothing is reported as unreadable until the request settles";
    return span;
  }

  function renderStrip(host, destination, ctx, deps) {
    var document = global.document;
    var copy = COPY[destination];
    if (!copy) { return false; }

    /* The full hub clears its host; the strip did not, so a locale change (which
     * re-renders from `lastRender`) appended one more strip every time. Measured:
     * two locale switches left three strips stacked above the panel. */
    host.textContent = "";

    var strip = document.createElement("div");
    strip.className = "pf-hub-strip";

    var heading = document.createElement("h1");
    heading.className = "pf-hub-title";
    heading.textContent = tr("hub." + destination + ".title", copy.title);
    strip.appendChild(heading);

    var action = resolveAction(destination, ctx, deps && deps.built);
    var next = document.createElement("p");
    next.className = "pf-hub-strip-next";
    /* The strip's next line used to open with an uppercase "NEXT" kicker. The
     * step list below already names the pipeline, so the kicker repeated it; a
     * heading like "NEXT Choose how much scrutiny this needs" reads as a step
     * itself. The kicker is gone; the step chips carry the current step with a
     * pulsing dot, and this line states the action plainly. */
    if (deps && deps.pending) {
      next.appendChild(pendingLine(document));
    } else if (action && action.unbuilt) {
      /* The fact is real, the surface is not: print the headline as text and
       * name the reason, so the "Next" line never offers a link that opens a
       * "declared but not mounted" page. */
      var held = document.createElement("span");
      held.className = "pf-hub-strip-cta pf-hub-unbuilt";
      held.title = action.cta + " — " + action.detail;
      held.textContent = action.headline;
      next.appendChild(held);
      var why = document.createElement("span");
      why.className = "pf-hub-unbuilt-note";
      why.textContent = " " + tr("hub.unbuilt", "declared, not mounted in this build");
      next.appendChild(why);
    } else if (action) {
      var cta = document.createElement("a");
      cta.className = "pf-hub-strip-cta";
      cta.href = action.panel
        ? "/" + destinationFor(action.panel, destination) + "#" + action.panel
        : "/" + destination;
      cta.title = action.cta + " — " + action.detail;
      cta.textContent = action.headline;
      next.appendChild(cta);
    } else {
      var idle = document.createElement("span");
      idle.textContent = tr("hub.idle", "Nothing needs you here.");
      next.appendChild(idle);
    }
    strip.appendChild(next);

    var list = steps(destination, ctx);
    if (list.length) {
      var ol = document.createElement("ol");
      ol.className = "pf-hub-strip-steps";
      ol.setAttribute("aria-label", tr("hub.steps", "Pipeline steps"));
      list.forEach(function (step) {
        var li = document.createElement("li");
        li.className = "pf-step pf-step-" + step.state;
        li.dataset.step = step.id;
        li.title = step.label + " — " + step.state;
        li.textContent = step.label;
        ol.appendChild(li);
      });
      strip.appendChild(ol);
    }

    var counts = deps && deps.surfaceCounts;
    if (counts && counts.total) {
      var line = document.createElement("p");
      line.className = "pf-hub-strip-counts";
      line.textContent = counts.total + " " + tr("hub.surfaces", "surfaces") + " · " +
                         counts.built + " " + tr("hub.built", "built");
      strip.appendChild(line);
    }

    host.appendChild(strip);
    lastRender = { host: host, destination: destination, ctx: ctx, deps: deps };
    return true;
  }

  function render(host, destination, ctx, deps) {
    if (!host || !global.document) { return false; }
    var copy = COPY[destination];
    if (!copy) { return false; }
    var document = global.document;
    /* PART 348 §348.2: a subject is open, so the middle pane is the subject. */
    if (deps && deps.compact) { return renderStrip(host, destination, ctx, deps); }
    var tiers = deps && deps.tiers;
    var labelFor = deps && deps.labelFor ? deps.labelFor : function (id) { return id; };
    var hintFor = deps && deps.hintFor ? deps.hintFor : function () { return "Open this panel."; };

    host.textContent = "";

    var heading = document.createElement("h1");
    heading.className = "pf-hub-title";
    heading.textContent = tr("hub." + destination + ".title", copy.title);
    host.appendChild(heading);

    var lede = document.createElement("p");
    lede.className = "pf-hub-lede";
    lede.textContent = tr("hub." + destination + ".lede", copy.lede);
    host.appendChild(lede);

    var action = resolveAction(destination, ctx, deps && deps.built);
    var box = document.createElement("section");
    box.className = "pf-next";
    box.setAttribute("aria-live", "polite");
    if (deps && deps.pending) {
      box.appendChild(pendingLine(document));
    } else if (action) {
      var headline = document.createElement("p");
      headline.className = "pf-next-headline";
      headline.textContent = action.headline;
      box.appendChild(headline);
      var detail = document.createElement("p");
      detail.className = "pf-next-detail";
      detail.textContent = action.detail;
      box.appendChild(detail);
      var cta = document.createElement(action.unbuilt ? "span" : "a");
      cta.className = action.unbuilt ? "pf-next-cta pf-hub-unbuilt" : "pf-next-cta";
      /* A complete destination has no waiting panel: its action is "the next
       * real action is elsewhere", so the link goes to the destination, not to
       * `#undefined`. Measured on /library and /settings, both of which reach a
       * complete state. A destination whose named surface has no mount in this
       * build is the third case: the detail already says which surface and why,
       * so the control becomes a statement rather than a link to a stub. */
      if (action.unbuilt) {
        cta.textContent = tr("hub.unbuilt", "declared, not mounted in this build");
        cta.title = action.cta + " — " + action.detail;
      } else {
        cta.href = action.panel
          ? "/" + destinationFor(action.panel, destination) + "#" + action.panel
          : "/" + destination;
        cta.textContent = action.cta;
        cta.title = action.cta + " — " + action.detail;
      }
      box.appendChild(cta);
    } else {
      var idle = document.createElement("p");
      idle.className = "pf-next-detail";
      idle.textContent = tr("hub.idle", "Nothing needs you here.");
      box.appendChild(idle);
    }
    host.appendChild(box);

    var list = steps(destination, ctx);
    if (list.length) {
      var ol = document.createElement("ol");
      ol.className = "pf-steps";
      ol.setAttribute("aria-label", tr("hub.steps", "Pipeline steps"));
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

    var cardList = cards(destination, ctx, tiers, deps && deps.built);
    if (cardList.length) {
      var grid = document.createElement("div");
      grid.className = "pf-hub-cards";
      cardList.forEach(function (card) {
        var anchor = document.createElement(card.unbuilt ? "div" : "a");
        anchor.className = card.unbuilt ? "pf-hub-card pf-hub-card-unbuilt" : "pf-hub-card";
        if (!card.unbuilt) { anchor.href = card.href; }
        anchor.title = labelFor(card.panel) + " — " + hintFor(card.panel) +
          (card.unbuilt ? " (" + tr("hub.unbuilt", "declared, not mounted in this build") + ")" : "");
        var title = document.createElement("span");
        title.className = "pf-hub-card-title";
        title.textContent = labelFor(card.panel);
        anchor.appendChild(title);
        var value = document.createElement("span");
        value.className = "pf-hub-card-count" + (card.numeric ? " pf-hub-card-num" : "");
        value.textContent = card.value;
        anchor.appendChild(value);
        if (card.unit) {
          var unit = document.createElement("span");
          unit.className = "pf-hub-card-unit";
          unit.textContent = card.unit;
          anchor.appendChild(unit);
        }
        grid.appendChild(anchor);
      });
      host.appendChild(grid);
    }
    lastRender = { host: host, destination: destination, ctx: ctx, deps: deps };
    return true;
  }

  /* The hub composes its text in JavaScript, so a locale change has to re-render
   * it. `lastRender` is the arguments of the most recent call, which is enough:
   * render() is a pure function of (host, destination, ctx, deps). */
  var lastRender = null;

  if (typeof document !== "undefined" && document.addEventListener) {
    document.addEventListener("pf:locale", function () {
      if (lastRender) {
        render(lastRender.host, lastRender.destination, lastRender.ctx, lastRender.deps);
      }
    });
  }

  var api = {
    COPY: COPY,
    STEPS: STEPS,
    UNKNOWN: UNKNOWN,
    steps: steps,
    nextAction: nextAction,
    resolveAction: resolveAction,
    stepsInfo: stepsInfo,
    costLine: costLine,
    haltLine: haltLine,
    cards: cards,
    render: render,
    renderStrip: renderStrip
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    global.AdvergeHub = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
