/* PeerForge Adverge — the activation-matrix editor (PART 317 §317.10.2).
 *
 * A region inside the existing `agents-view` panel, next to the AGENTS region.
 * It renders the four activation layers per harness and turns one operator
 * gesture into one request; it does not decide what the request means, because
 * `adverge.matrix.cells` owns that rule and two implementations of one rule is
 * how a GUI and a CLI start disagreeing.
 *
 * The shipped matrix is `legacy` until the first cell is assigned. The editor
 * states that in the region, so an operator who has never opened Settings is not
 * told that nine harnesses are "disabled" when they are simply unconfigured.
 *
 * Actions, each mapped to exactly one endpoint:
 *
 *   assign      POST /agents/matrix/assign    {harness, llm}
 *   unassign    POST /agents/matrix/unassign  {harness}
 *   enable      POST /agents/matrix/enable    {harness, enabled}
 *   add         POST /agents/matrix/add       {harness}
 *   remove      POST /agents/matrix/remove    {harness}
 *   wf_add      POST /workflows/members       {workflow, harness, action: add}
 *   wf_remove   POST /workflows/members       {workflow, harness, action: remove}
 *
 * `remove` takes a cell out of the matrix entirely; `wf_remove` takes it out of
 * one workflow only. They are different questions with different repairs, so
 * they are different controls with different hints.
 */
(function (global) {
  "use strict";

  var ROUTE = {
    matrix: "/api/v3/agents/matrix",
    assign: "/api/v3/agents/matrix/assign",
    unassign: "/api/v3/agents/matrix/unassign",
    enable: "/api/v3/agents/matrix/enable",
    add: "/api/v3/agents/matrix/add",
    remove: "/api/v3/agents/matrix/remove",
    members: "/api/v3/workflows/members"
  };

  /* Count agreement, resolved at render time from the catalogue's own rule.
   * This mirrors tr() because the catalogue loads after this module and a Node
   * import may load this module alone. */
  function plural(n, one, many) {
    var i18n = (typeof global !== "undefined" && global.PeerForgeI18n) ||
               (typeof window !== "undefined" && window.PeerForgeI18n);
    if (i18n && typeof i18n.plural === "function") { return i18n.plural(n, one, many); }
    return Number(n) === 1 ? one : many;
  }

  var COLUMNS = ["HARNESS", "LLM", "SWITCH", "WORKFLOW", "LAYER", "REASON"];

  var LAYER_TEXT = {
    matrix: "matrix",
    workflow: "workflow",
    runtime: "runtime",
    ok: "ready"
  };

  var REASON_TEXT = {
    unassigned: "No LLM assigned — not used",
    cell_disabled: "Switched off",
    not_in_workflow: "Not in this workflow",
    draining: "Finishing, then removed",
    withdrawn: "Withdrawn by operator",
    failed: "Failed this run",
    paused: "Held by operator",
    quarantined: "LLM circuit open",
    circuit_open: "LLM circuit open",
    harness_missing: "Executable missing",
    eligible: "Ready",
    not_in_roster: "Not an approved harness",
    not_configured: "Not in the matrix",
    legacy_unconfigured: "Unconfigured — legacy routing"
  };

  function unwrap(payload) {
    return (payload && payload.payload) || payload || {};
  }

  function reasonText(reason) {
    return REASON_TEXT[reason] || String(reason || "—");
  }

  /* One row per harness, with the four layers collapsed into two honest cells:
   * the layer that decided, and the reason it decided that. */
  function rows(payload) {
    var body = unwrap(payload);
    var cells = body.cells || [];
    return cells.map(function (cell) {
      var member = cell.member_state || cell.runtime_state || "active";
      return {
        harness: cell.harness,
        llm: cell.llm || "—",
        assigned: Boolean(cell.llm),
        switch_on: cell.reason !== "cell_disabled" && cell.reason !== "unassigned"
          && cell.reason !== "not_configured",
        workflow_state: cell.reason === "not_in_workflow" ? "inactive"
          : (cell.reason === "draining" ? "draining" : "active"),
        layer: LAYER_TEXT[cell.layer] || cell.layer,
        reason: reasonText(cell.reason),
        reason_code: cell.reason,
        eligible: Boolean(cell.eligible),
        member_state: member
      };
    });
  }

  function summary(payload) {
    var body = unwrap(payload);
    var mode = body.mode || "legacy";
    var counts = (body.summary && body.summary.by_reason) || {};
    var off = (counts.unassigned || 0) + (counts.cell_disabled || 0)
      + (counts.not_in_workflow || 0);
    return {
      mode: mode,
      text: mode === "legacy"
        ? "Unconfigured matrix — every approved harness routes as before."
        : "Matrix is authoritative — " + off + " " +
          plural(off, "cell is", "cells are") + " deliberately off.",
      revision: body.revision || 0,
      workflow: body.workflow || "default",
      eligible: (body.summary && body.summary.eligible) || 0,
      configured: (body.summary && body.summary.configured) || 0
    };
  }

  function plan(edit) {
    var kind = String((edit && edit.kind) || "");
    var harness = String((edit && edit.harness) || "");
    var workflow = String((edit && edit.workflow) || "default");
    if (!harness) { return null; }
    if (kind === "assign") {
      var llm = String((edit.llm) || "");
      if (!llm) { return null; }
      return { endpoint: ROUTE.assign, body: { harness: harness, llm: llm },
               label: "Assign", confirm: false,
               hint: "Binds this harness to one LLM record; no other cell changes" };
    }
    if (kind === "unassign") {
      return { endpoint: ROUTE.unassign, body: { harness: harness },
               label: "Unassign", confirm: false,
               hint: "Clears the LLM: this harness is then not used in any workflow" };
    }
    if (kind === "enable" || kind === "disable") {
      return { endpoint: ROUTE.enable,
               body: { harness: harness, enabled: kind === "enable" },
               label: kind === "enable" ? "Enable" : "Disable", confirm: false,
               hint: kind === "enable"
                 ? "Switches the cell on; its LLM binding is kept"
                 : "Switches the cell off; its LLM binding is kept" };
    }
    if (kind === "add") {
      return { endpoint: ROUTE.add, body: { harness: harness },
               label: "Add", confirm: false,
               hint: "Re-admits an approved harness as an unassigned cell" };
    }
    if (kind === "remove") {
      return { endpoint: ROUTE.remove, body: { harness: harness },
               label: "Remove", confirm: true,
               hint: "Deletes the cell from the matrix; the harness stays in the roster" };
    }
    if (kind === "wf_add") {
      return { endpoint: ROUTE.members,
               body: { workflow: workflow, harness: harness, action: "add" },
               label: "Add to workflow", confirm: false,
               hint: "Makes this cell available to the selected workflow" };
    }
    if (kind === "wf_remove") {
      return { endpoint: ROUTE.members,
               body: { workflow: workflow, harness: harness, action: "remove" },
               label: "Remove from workflow", confirm: false,
               hint: "Drains the cell: no new work, the current phase finishes" };
    }
    return null;
  }

  /* The minimal edit list for "this harness is off": unassign outranks disable,
   * because an unassigned cell cannot be re-enabled into a working state. */
  function offPath(row) {
    if (!row) { return null; }
    if (!row.assigned) { return plan({ kind: "unassign", harness: row.harness }); }
    return plan({ kind: "disable", harness: row.harness });
  }

  function el(tag, attrs, text) {
    var node = global.document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (key) { node.setAttribute(key, attrs[key]); });
    if (text != null) { node.textContent = String(text); }
    return node;
  }

  function mount(root, payload, providers, onEdit) {
    if (!root || !global.document) { return null; }
    var body = unwrap(payload);
    var model = summary(payload);
    var region = el("section", { class: "pf-region pf-matrix-region", "data-region": "matrix" });
    var head = el("header", { class: "pf-region-head" });
    head.appendChild(el("span", { class: "pf-region-noun" }, "MATRIX"));
    head.appendChild(el("span", { class: "pf-region-dot", "aria-hidden": "true" }, "·"));
    head.appendChild(el("span", { class: "pf-region-count" },
                        model.configured + " configured · " + model.eligible + " ready"));
    region.appendChild(head);
    region.appendChild(el("p", { class: "pf-region-purpose" }, model.text));

    var table = el("table", { class: "pf-table pf-matrix-table" });
    /* The routing matrix had headers but no accessible name (R-10). */
    table.setAttribute("aria-label", "Harness routing matrix: cell, workflow, layer and reason");
    var thead = el("thead", {});
    var hrow = el("tr", {});
    COLUMNS.forEach(function (name) { hrow.appendChild(el("th", {}, name)); });
    thead.appendChild(hrow);
    table.appendChild(thead);

    var tbody = el("tbody", {});
    rows(body).forEach(function (row) {
      var tr = el("tr", { "data-harness": row.harness });
      tr.appendChild(el("td", {}, row.harness));

      var llmCell = el("td", {});
      var select = el("select", { class: "pf-select", "aria-label": "LLM for " + row.harness,
                                  title: "Bind this harness to one LLM record; — none — leaves it unused" });
      var blank = el("option", { value: "" }, "— none —");
      select.appendChild(blank);
      (providers || []).forEach(function (provider) {
        var option = el("option", { value: provider.id }, provider.id);
        if (provider.id === row.llm) { option.setAttribute("selected", "selected"); }
        select.appendChild(option);
      });
      select.addEventListener("change", function () {
        var chosen = select.value;
        var edit = chosen
          ? plan({ kind: "assign", harness: row.harness, llm: chosen })
          : plan({ kind: "unassign", harness: row.harness });
        if (edit && onEdit) { onEdit(edit); }
      });
      llmCell.appendChild(select);
      tr.appendChild(llmCell);

      var switchCell = el("td", {});
      var toggle = el("button", {
        type: "button",
        class: "pf-action",
        "aria-label": "Enable " + row.harness + " cell",
        "aria-pressed": row.switch_on ? "true" : "false",
        title: row.switch_on
          ? "Switches the cell off; its LLM binding is kept"
          : "Switches the cell on; its LLM binding is kept",
        "data-action": row.switch_on ? "disable" : "enable"
      }, row.switch_on ? "on" : "off");
      toggle.addEventListener("click", function () {
        var edit = plan({ kind: row.switch_on ? "disable" : "enable",
                          harness: row.harness });
        if (edit && onEdit) { onEdit(edit); }
      });
      switchCell.appendChild(toggle);
      tr.appendChild(switchCell);

      tr.appendChild(el("td", {}, row.workflow_state));
      tr.appendChild(el("td", {}, row.layer));
      tr.appendChild(el("td", { title: row.reason_code }, row.reason));
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    region.appendChild(table);
    region.appendChild(el("footer", { class: "pf-region-foot" },
      "Source: config.json agent_matrix; a matrix edit never edits another section."));
    root.appendChild(region);
    return region;
  }

  var api = {
    ROUTE: ROUTE,
    COLUMNS: COLUMNS,
    unwrap: unwrap,
    rows: rows,
    summary: summary,
    plan: plan,
    offPath: offPath,
    reasonText: reasonText,
    mount: mount
  };

  global.AdvergeMatrixEditor = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
}(typeof window !== "undefined" ? window : globalThis));
