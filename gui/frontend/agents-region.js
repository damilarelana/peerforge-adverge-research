/* PeerForge Adverge — the AGENTS region (PART 317 §317.10).
 *
 * One region inside the existing `agents-view` panel: what is alive, what is
 * degraded, and the decision to continue or hold. It adds no panel, no
 * destination and no palette literal, and it does not edit `nav.js`,
 * `rail-tiers.js`, `shell.js` or `panels.js` — the five destinations and the
 * 60-panel partition of PART 313/316 are unchanged.
 *
 * Two honesty rules are enforced here rather than in prose:
 *
 *   1. A cell that was not measured prints `—` with `title="Not measured"` and
 *      never a zero, a green dot, or the last known value.
 *   2. State is text plus a glyph. Colour is never the only carrier, so the
 *      region survives a monochrome screen and a colour-blind reader.
 *
 * The model half is pure and dependency-free; the DOM half is guarded so this
 * file can be required in Node for tests without a document.
 */
(function (global) {
  "use strict";

  var ROUTE = {
    matrix: "/api/v3/agents/matrix",
    health: "/api/v3/agents/health/axes",
    state: "/api/v3/membership/state",
    decision: "/api/v3/membership/decision",
    hold: "/api/v3/membership/hold"
  };

  /* Six columns at rest, in this order, and no seventh. The failure code, the
   * attempt history and the raw event lines live behind the Details disclosure. */
  var COLUMNS = ["MEMBER", "HARNESS", "LLM", "STATE", "AXIS", "SINCE"];

  var GLYPH = {
    active: "●",
    draining: "◐",
    quarantined: "◍",
    failed: "✕",
    withdrawn: "○",
    paused: "❚❚"
  };

  var LABEL = {
    active: "active",
    not_in_run: "not in run",
    unconfigured: "unconfigured",
    draining: "draining",
    quarantined: "quarantined",
    failed: "failed",
    withdrawn: "withdrawn",
    paused: "paused",
    not_measured: "—"
  };

  function unwrap(payload) {
    return (payload && payload.payload) || payload || {};
  }

  function since(seconds) {
    if (typeof seconds !== "number" || !isFinite(seconds) || seconds < 0) {
      return { text: "—", title: "Not measured" };
    }
    if (seconds < 60) { return { text: Math.round(seconds) + "s" }; }
    if (seconds < 3600) { return { text: Math.round(seconds / 60) + "m" }; }
    return { text: Math.round(seconds / 3600) + "h" };
  }

  var REASON_STATE = {
    unassigned: "not_in_run",
    cell_disabled: "not_in_run",
    not_in_workflow: "not_in_run",
    not_configured: "unconfigured",
    legacy_unconfigured: "unconfigured"
  };

  function stateCell(member) {
    var state = member && member.state ? String(member.state) : "not_measured";
    if (state === "not_measured") {
      return { text: LABEL.not_measured, glyph: "—", title: "Not measured" };
    }
    return {
      text: LABEL[state] || state,
      glyph: GLYPH[state] || "·",
      title: (member.cause ? member.cause + " · " : "") + state
    };
  }

  /* The header count names the worst non-active state once, with a number. */
  function worstState(rows) {
    var order = ["failed", "quarantined", "withdrawn", "paused", "draining"];
    for (var i = 0; i < order.length; i += 1) {
      var count = rows.filter(function (r) { return r.state === order[i]; }).length;
      if (count) { return { state: order[i], count: count }; }
    }
    return null;
  }

  function purpose(rows, alive, configured, runClass) {
    if (runClass === "last_agent_standing") {
      return "One member is verified alone; the result is labelled non-adversarial.";
    }
    if (alive === 0) {
      return "No member can generate; the run is holding until a cell recovers.";
    }
    if (alive < configured) {
      return "Some members are unavailable; the run continues with the rest.";
    }
    return "Every configured member is running or ready.";
  }

  /* Build the whole region from one API answer. Nothing here is recomputed:
   * the counts come from `summary`, the rows from `cells`. */
  function regionModel(snapshot) {
    var body = unwrap(snapshot);
    var cells = body.cells || [];
    var summary = body.summary || {};
    var health = body.health || {};
    var configured = typeof summary.configured === "number"
      ? summary.configured
      : cells.filter(function (c) { return c.expected; }).length;
    var alive = typeof summary.eligible === "number"
      ? summary.eligible
      : cells.filter(function (c) { return c.eligible; }).length;
    var rows = cells.map(function (cell) {
      var member = cell;
      /* The display state is derived from the reason, not guessed from
       * eligibility: an unassigned cell is "not in run", never "withdrawn". */
      var display = cell.runtime_state && cell.runtime_state !== "active"
        ? cell.runtime_state
        : (cell.eligible ? "active" : (REASON_STATE[cell.reason] ||
           (cell.reason === "draining" ? "draining" : "not_in_run")));
      var state = stateCell({ state: display, cause: cell.reason });
      var when = since(cell.measured_at);
      return {
        member: cell.harness,
        harness: cell.harness,
        llm: cell.llm || "—",
        state: state.text,
        glyph: state.glyph,
        state_title: state.title,
        axis: cell.reason === "circuit_open" ? "llm" : (cell.reason === "harness_missing" ? "harness" : "—"),
        since: when.text,
        since_title: when.title,
        reason: cell.reason,
        eligible: Boolean(cell.eligible)
      };
    });
    var worst = worstState(rows);
    return {
      columns: COLUMNS.slice(0),
      rows: rows,
      header: {
        noun: "AGENTS",
        count: alive + " of " + configured + " present",
        worst: worst,
        actions: alive === 0 ? ["resume", "abort"] : ["pause"]
      },
      purpose: {
        text: purpose(rows, alive, configured, summary.run_class),
        length: purpose(rows, alive, configured, summary.run_class).length
      },
      health: {
        score: typeof health.score === "number" ? health.score : null,
        state: health.state || "unknown",
        stale: Boolean(health.stale),
        text: typeof health.score === "number"
          ? (health.state + " · " + health.score.toFixed(2))
          : "health — (not measured)"
      },
      footer: "Source: membership.json and LLM circuits; nothing here is recomputed.",
      empty: rows.length === 0 ? "Select a run to see its members" : ""
    };
  }

  /* The one status-strip cell. Stale is stated, never silently rendered fresh. */
  function badgeModel(health) {
    var value = health || {};
    if (typeof value.score !== "number") {
      return { id: "pf-agents-badge", text: "agents —", title: "Not measured", warn: false };
    }
    if (value.stale) {
      return { id: "pf-agents-badge", text: "agents — (stale)", title: "Not measured", warn: true };
    }
    var counts = value.counts || {};
    var text = "agents " + (counts.alive || 0) + "/" + (counts.configured || 0);
    if (value.state && value.state !== "nominal") { text += " · " + value.state; }
    return {
      id: "pf-agents-badge",
      text: text,
      title: "Composite health " + value.score.toFixed(2) + " (" + value.state + ")",
      warn: value.state === "degraded" || value.state === "critical" || value.state === "halted"
    };
  }

  /* Decision bodies, so the region and the CLI cannot disagree about the wire. */
  function decisionBody(taskId, action) {
    return { task_id: String(taskId || ""), action: String(action || "") };
  }

  function decisionPlan(choice) {
    var map = {
      continue: { label: "Continue", hint: "Keeps the surviving members and marks the result degraded", confirm: false },
      pause: { label: "Pause", hint: "Holds at the round boundary; drafts are kept", confirm: false },
      abort: { label: "Abort", hint: "Ends the run; completed artifacts stay on disk", confirm: true }
    };
    return map[choice] || null;
  }

  function el(tag, attrs, text) {
    var node = global.document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (key) {
      node.setAttribute(key, attrs[key]);
    });
    if (text != null) { node.textContent = String(text); }
    return node;
  }

  /* Mount into an existing container. Never creates a panel, never moves one. */
  function mount(root, model, onDecision) {
    if (!root || !global.document) { return null; }
    var region = el("section", { class: "pf-region pf-agents-region", "data-region": "agents" });
    var head = el("header", { class: "pf-region-head" });
    head.appendChild(el("span", { class: "pf-region-noun" }, model.header.noun));
    head.appendChild(el("span", { class: "pf-region-dot", "aria-hidden": "true" }, "·"));
    head.appendChild(el("span", { class: "pf-region-count" }, model.header.count));
    model.header.actions.forEach(function (action) {
      var plan = decisionPlan(action) || { label: action, hint: "", confirm: false };
      var button = el("button", {
        type: "button",
        class: "pf-action",
        title: plan.hint,
        "data-action": action
      }, plan.label);
      /* PART 337 §337.3: the header actions were rendered without listeners,
       * so Pause/Abort/Resume were labels shaped like buttons. Abort keeps the
       * model's two-press rule; the others decide immediately. */
      var armed = false;
      button.addEventListener("click", function () {
        if (typeof onDecision !== "function") { return; }
        if (plan.confirm && !armed) {
          armed = true;
          button.textContent = "Confirm " + plan.label;
          button.title = "Press again to " + String(plan.label).toLowerCase() +
                         " — " + plan.hint;
          return;
        }
        armed = false;
        button.textContent = plan.label;
        button.title = plan.hint;
        onDecision(action);
      });
      head.appendChild(button);
    });
    region.appendChild(head);
    region.appendChild(el("p", { class: "pf-region-purpose" }, model.purpose.text));

    var table = el("table", { class: "pf-table pf-agents-table" });
    var thead = el("thead", {});
    var hrow = el("tr", {});
    model.columns.forEach(function (name) { hrow.appendChild(el("th", {}, name)); });
    thead.appendChild(hrow);
    table.appendChild(thead);
    var tbody = el("tbody", {});
    model.rows.forEach(function (row) {
      var tr = el("tr", { "data-harness": row.harness });
      tr.appendChild(el("td", {}, row.member));
      tr.appendChild(el("td", {}, row.harness));
      tr.appendChild(el("td", {}, row.llm));
      tr.appendChild(el("td", { title: row.state_title }, row.glyph + " " + row.state));
      tr.appendChild(el("td", {}, row.axis));
      tr.appendChild(el("td", { title: row.since_title }, row.since));
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    region.appendChild(table);

    if (model.empty) { region.appendChild(el("p", { class: "pf-empty" }, model.empty)); }
    region.appendChild(el("footer", { class: "pf-region-foot" }, model.footer));
    root.appendChild(region);
    updateBadge(model.health);
    return region;
  }

  function updateBadge(health) {
    if (!global.document) { return null; }
    var model = badgeModel(health);
    var badge = global.document.getElementById(model.id);
    if (!badge) {
      badge = el("span", { id: model.id, class: "pf-badge" });
      /* The shipped strip is `<footer class="pf-statusbar">`, not an element
       * with id `pf-statusbar`. Falling straight through to <body> put the
       * badge below the page instead of in the strip. */
      var bar = global.document.getElementById("pf-statusbar") ||
                global.document.querySelector(".pf-statusbar") ||
                global.document.body;
      bar.appendChild(badge);
    }
    badge.textContent = model.text;
    badge.setAttribute("title", model.title);
    badge.setAttribute("data-warn", model.warn ? "true" : "false");
    return badge;
  }

  var api = {
    ROUTE: ROUTE,
    COLUMNS: COLUMNS,
    GLYPH: GLYPH,
    LABEL: LABEL,
    unwrap: unwrap,
    since: since,
    stateCell: stateCell,
    regionModel: regionModel,
    badgeModel: badgeModel,
    decisionBody: decisionBody,
    decisionPlan: decisionPlan,
    mount: mount,
    updateBadge: updateBadge
  };

  global.AdvergeAgents = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
}(typeof window !== "undefined" ? window : globalThis));
