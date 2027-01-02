/* PeerForge Adverge — settings page (PART 323 §323.8).
 *
 * Five sections, each one page-length of rows, each ending in exactly one
 * Advanced disclosure. The partition lives in `settings-map.js`; this file only
 * renders it, so the arrangement can be tested without a browser and the
 * disclaimer about what a key does lives beside the key rather than in a wiki.
 *
 * Three product decisions are visible in the markup and are deliberate:
 *
 *   1. **Everyday rows first.** The six (at most) settings a person actually
 *      changes are above the disclosure; the other seventy-one are inside it.
 *      A settings page that shows everything is a settings page that shows
 *      nothing.
 *   2. **The consequence is printed, not implied.** A row carries its value and
 *      one sentence about what changing it costs. Rows whose cost is money or
 *      time say so.
 *   3. **Read-only is stated, not hidden.** The eighty-nine configuration *keys*
 *      have no validated write path to the configuration — no receipt, no schema
 *      check, no rollback — so the page says where the file is instead of
 *      offering a Save button that would corrupt a working config. A disabled
 *      control is a lie about capability; a sentence is not.
 *   4. **The one exception is a provider record (PART 325).** A record is not a
 *      setting: it is the missing half of the diagnosis the table above prints.
 *      It gets a real form, a schema check, a receipt and an undo, and the page
 *      says which of the two this is instead of hiding the difference.
 *   5. **A record is not useful until a cell names it (PART 327).** The records
 *      table prints the cells bound to each record and binds one in a click;
 *      "unbound" is computed from the matrix, not promised by prose. The agents
 *      block above it reports what `agents.yaml` declares and, when the file is
 *      absent, offers the one write this page makes to it: a byte-identical copy
 *      of the template, refused the moment the file exists. The ledger line names
 *      where the receipts live and how to carry them to another machine.
 *
 * Registration: `AdvergePanelModules.register("settings", mount)` when the
 * registry exists, so the shell's panel mount finds it without knowing this
 * file's name.
 */
(function (global) {
  "use strict";

  var ROUTE = "/api/v3/settings/config";
  var PROVIDERS_ROUTE = "/api/v3/providers/status";
  var RECORD_ROUTE = "/api/v3/providers/records";
  var ROUTE_REVERT = "/api/v3/providers/records/revert";
  var KEY_ROUTE = "/api/v3/providers/records/key";
  var DISCOVER_ROUTE = "/api/v3/providers/discover";
  var DISCOVER_USE_ROUTE = "/api/v3/providers/discover/use";
  var MODELS_ROUTE = "/api/v3/providers/records/models";
  var PROMOTE_ROUTE = "/api/v3/providers/records/promote";
  var SELECTION_ROUTE = "/api/v3/providers/records/selection";
  var AGENTS_ROUTE = "/api/v3/agents/status";
  var AGENTS_INIT = "/api/v3/agents/init";
  var MATRIX_ASSIGN = "/api/v3/agents/matrix/assign";
  var WORKSPACE_ROUTE = "/api/v3/settings/workspace";
  var WORKSPACE_OPEN = "/api/v3/settings/workspace/open";
  var WORKSPACE_USE_USER = "/api/v3/settings/workspace/use-user";
  var sectionHashHandler = null;

  /* Count agreement, resolved at render time from the catalogue's own rule.
   * This mirrors tr() because the catalogue loads after this module and a Node
   * import may load this module alone. */
  function plural(n, one, many) {
    var i18n = (typeof global !== "undefined" && global.PeerForgeI18n) ||
               (typeof window !== "undefined" && window.PeerForgeI18n);
    if (i18n && typeof i18n.plural === "function") { return i18n.plural(n, one, many); }
    return Number(n) === 1 ? one : many;
  }

  /* Five fields, in the order a person answers them. `required` is presentational:
   * the route is the authority, and this page never refuses what the route would
   * accept or accept what it would refuse. */
  var RECORD_FIELDS = [
    { name: "id", label: "Record id", placeholder: "muse-sonnet", required: true,
      hint: "the llm id a matrix cell names; lowercase" },
    { name: "provider", label: "Provider", placeholder: "openrouter", required: true,
      hint: "who serves the model; lowercase" },
    { name: "base_url", label: "Base URL", placeholder: "https://api.example.com/v1",
      required: false,
      hint: "the API root — fill it first, then Fetch available models to fill the model field" },
    { name: "api_key_env", label: "Key variable (optional)", placeholder: "OPENROUTER_API_KEY",
      required: false,
      hint: "the NAME of an environment variable that already holds the key; leave blank when you paste the key below" },
    { name: "model", label: "Model (or fetch it)", placeholder: "qwen2.5-coder-32b", required: true,
      hint: "pick from the fetched list, or type the id when the endpoint publishes none" }
  ];

  function el(tag, className, text) {
    var node = global.document.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined && text !== null) { node.textContent = String(text); }
    return node;
  }

  function notify(message, kind) {
    if (global.AdvergeToast && typeof global.AdvergeToast.showToast === "function") {
      global.AdvergeToast.showToast(message, kind || "info");
    }
  }

  /* PART 363: a model list is one list with two subsets marked inside it. These
   * two helpers are the whole client-side arithmetic of that rule; the server
   * still decides whether an id is in the saved list, and refuses it if not. */
  function union(a, b) {
    var out = a.slice();
    b.forEach(function (item) { if (out.indexOf(item) < 0) { out.push(item); } });
    return out;
  }

  function without(a, b) {
    return a.filter(function (item) { return b.indexOf(item) < 0; });
  }

  /* A refusal that names one resolving act (`error.body.action`) renders that act
   * beside the message. The server refuses a model write on a configuration
   * record because the list lives in the provider store; the copy is a real
   * operation with a route, so the operator presses it here instead of being
   * sent to a terminal to retype an id. After the copy the refused action runs
   * again, so the click that produced the refusal is not thrown away. */
  function offerPromote(send, notice, error, retry) {
    var action = (error && error.body && error.body.action) || null;
    if (!action || action.kind !== "promote" || typeof send !== "function") { return false; }
    if (!notice || typeof notice.appendChild !== "function") { return false; }
    var label = action.label || "Copy into the provider store";
    var button = el("button", "pf-model-action", label);
    button.type = "button";
    button.title = "Copy this configuration record into the provider store, keeping its "
      + "base URL, key variable and models — then retry what you were doing";
    button.addEventListener("click", function () {
      button.disabled = true;
      button.textContent = "copying…";
      send(PROMOTE_ROUTE, { id: action.id }).then(function () {
        if (button.parentNode) { button.parentNode.removeChild(button); }
        if (typeof retry === "function") { retry(); }
      }).catch(function (failure) {
        var fields = (failure && failure.fields) || {};
        button.disabled = false;
        button.textContent = label;
        notice.className = "pf-prov-notice pf-prov-refused";
        notice.textContent = "Copy refused: " +
          (fields.id || (failure && failure.message ? failure.message : String(failure)));
      });
    });
    notice.appendChild(global.document.createTextNode(" "));
    notice.appendChild(button);
    return true;
  }

  /* The last default a select chose, so the repaint that follows the write can
   * still show which chip was clicked. The value is the record's default by the
   * time the row repaints, so this is a highlight, never a second truth. */
  var lastPicked = "";

  function valueText(value) {
    if (value === undefined) { return "not in this file"; }
    if (value === null) { return "null"; }
    if (typeof value === "boolean") { return value ? "on" : "off"; }
    if (typeof value === "number") { return String(value); }
    if (Array.isArray(value)) { return value.length ? value.join(", ") : "(empty list)"; }
    if (typeof value === "string") { return value === "" ? "(empty)" : value; }
    return JSON.stringify(value);
  }

  /* The partition classifies leaf keys (`references.dir`), so the page must
   * walk the payload to its leaves. Deriving keys with a plain Object.keys()
   * yields the twenty-four top-level groups and classifies nothing. */
  function leafKeys(value, prefix, out) {
    var rows = out || [];
    var base = prefix || "";
    if (value === null || typeof value !== "object" || Array.isArray(value)) {
      if (base) { rows.push(base); }
      return rows;
    }
    Object.keys(value).forEach(function (key) {
      leafKeys(value[key], base ? base + "." + key : key, rows);
    });
    return rows;
  }

  function readPath(values, key) {
    var parts = String(key).split(".");
    var cursor = values;
    for (var i = 0; i < parts.length; i += 1) {
      if (cursor === null || typeof cursor !== "object" ||
          !Object.prototype.hasOwnProperty.call(cursor, parts[i])) {
        return undefined;
      }
      cursor = cursor[parts[i]];
    }
    return cursor;
  }

  /* Local engine discovery (PART 382): a read-only probe button beside the
   * provider table. It reuses GET /api/v3/providers/discover, never installs or
   * starts an engine, and prints honest "unavailable" reasons. */
  function localEnginesPanel() {
    var box = el("div", "pf-prov pf-prov-discover");
    var head = el("div", "pf-prov-discover-head");
    var title = el("b", null, "Local engines");
    title.title = "Probe Ollama, llama.cpp and vLLM. Use saves the engine and model for all five apps.";
    head.appendChild(title);
    var summary = el("span", "pf-prov-discover-summary", "not probed");
    head.appendChild(summary);
    var button = el("button", "pf-prov-discover-run", "Discover local engines");
    button.type = "button";
    button.title = "Probe the local OpenAI-compatible engines (bounded, read-only)";
    head.appendChild(button);
    box.appendChild(head);
    var activeLine = el("p", "pf-prov-discover-active", "Workflow uses: not probed");
    activeLine.title = "The engine/model the workflows should ask for; the choice is shared by all five PeerForge apps";
    box.appendChild(activeLine);
    var host = el("div", "pf-prov-discover-rows");
    box.appendChild(host);
    var notice = el("p", "pf-prov-notice");
    notice.hidden = true;
    box.appendChild(notice);

    function cell(text, cls, titleText) {
      var td = el("td", cls || null, text == null ? "—" : String(text));
      if (titleText) { td.title = titleText; }
      return td;
    }

    function paint(report) {
      host.textContent = "";
      var engines = (report && report.engines) || [];
      var available = engines.filter(function (row) { return row && row.available; }).length;
      var models = engines.reduce(function (n, row) { return n + (row && row.model_count || 0); }, 0);
      summary.textContent = engines.length
        ? available + "/" + engines.length + " engines available · " + models + " models"
        : "no local engines were reported";
      if (!engines.length) {
        host.appendChild(el("p", "pf-prov-empty", "Nothing was reported; the engine list is empty, not assumed."));
        return;
      }
      var table = el("table", "pf-prov-table pf-prov-discover-table");
      table.setAttribute("aria-label", "Discovered local model engines");
      var thead = el("thead", "pf-prov-head");
      var hrow = el("tr", "pf-prov-head-row");
      ["Engine", "URL", "Models", "State", "Telemetry", "Use"].forEach(function (label) {
        hrow.appendChild(el("th", "pf-prov-th", label));
      });
      thead.appendChild(hrow); table.appendChild(thead);
      var tbody = el("tbody", "pf-prov-body");
      engines.forEach(function (row) {
        var tr = el("tr", "pf-prov-row");
        tr.appendChild(cell(row.engine, "pf-prov-harness"));
        tr.appendChild(cell(row.base_url, null, row.base_url));
        tr.appendChild(cell(row.model_count == null ? "—" : row.model_count));
        var state = row.available ? "available" : "unavailable";
        var stateCell = cell(state, row.available ? "pf-prov-ok" : "pf-prov-warn");
        if (!row.available && row.reason) { stateCell.title = row.reason; }
        tr.appendChild(stateCell);
        var active = (report.selection && report.selection.active) || {};
        if (active.engine && active.model) {
          activeLine.textContent = "Workflow uses: " + active.engine + " · " + active.model +
            (active.context_window
              ? " · " + Math.round(Number(active.context_window) / 1024) + "K context"
              : " · context not published");
        }
        var telemetry = row.telemetry || {};
        var tele = telemetry.available
          ? [telemetry.speed, telemetry.vram, telemetry.ram, telemetry.active_requests]
              .filter(function (value) { return value != null && value !== ""; }).join(" · ")
          : "—";
        var teleCell = cell(tele, null, telemetry.reason || "no telemetry published");
        tr.appendChild(teleCell);
        var actions = el("td", "pf-prov-discover-use");
        if (row.available && row.models && row.models.length) {
          var picker = el("select", "pf-prov-discover-model");
          row.models.forEach(function (model) {
            var context = (row.model_contexts || {})[model];
            var label = model;
            if (context) {
              label += " · " + Math.round(Number(context) / 1024) + "K context";
            } else {
              label += " · context not published";
            }
            var option = el("option", null, label);
            option.value = model;
            picker.appendChild(option);
          });
          picker.title = "Model served by " + row.engine +
            " — the context window is the model's own, not a global assumption";
          picker.setAttribute("aria-label", "Model for " + row.engine);
          actions.appendChild(picker);
          var useBtn = el("button", "pf-prov-discover-use-btn", "Use");
          useBtn.type = "button";
          useBtn.title = "Use this engine and model for the workflow in every PeerForge app";
          useBtn.setAttribute("aria-label", "Use " + row.engine + " for the workflow");
          useBtn.addEventListener("click", function () {
            useBtn.disabled = true;
            notice.hidden = false;
            notice.textContent = "saving " + row.engine + " · " + picker.value + "…";
            fetch(DISCOVER_USE_ROUTE, {
              method: "POST",
              headers: {"Content-Type": "application/json", "Accept": "application/json"},
              body: JSON.stringify({engine: row.engine, model: picker.value,
                                    base_url: row.base_url,
                                    context_window:
                                      (row.model_contexts || {})[picker.value] || null})
            }).then(function (response) {
              return response.json().then(function (payload) {
                if (!response.ok) { throw new Error(payload.error || ("HTTP " + response.status)); }
                return payload;
              });
            }).then(function (reply) {
              var saved = (reply && reply.payload) || reply || {};
              var active = saved.active || {};
              var suffix = active.context_window
                ? " · " + Math.round(Number(active.context_window) / 1024) + "K context"
                : " · context not published";
              activeLine.textContent = "Workflow uses: " + (active.engine || row.engine) +
                " · " + (active.model || picker.value) + suffix;
              notice.textContent = "Saved — every PeerForge app now resolves " +
                (active.engine || row.engine) + " · " + (active.model || picker.value) + suffix + ".";
            }).catch(function (error) {
              notice.textContent = "Could not save selection: " +
                (error && error.message ? error.message : String(error));
            }).then(function () { useBtn.disabled = false; });
          });
          actions.appendChild(useBtn);
        } else {
          actions.textContent = "—";
        }
        tr.appendChild(actions);
        if (!row.available && row.reason) {
          var reason = el("tr", "pf-prov-row pf-prov-discover-reason");
          var td = el("td", null, row.reason);
          td.colSpan = 6;
          reason.appendChild(td);
          tbody.appendChild(tr); tbody.appendChild(reason);
        } else {
          tbody.appendChild(tr);
        }
      });
      table.appendChild(tbody); host.appendChild(table);
    }

    button.addEventListener("click", function () {
      button.disabled = true;
      summary.textContent = "probing…";
      notice.hidden = true;
      fetchJSON(DISCOVER_ROUTE).then(function (reply) {
        var payload = (reply && reply.payload) || reply || {};
        paint(payload);
      }).catch(function (error) {
        notice.hidden = false;
        notice.textContent = "Discovery failed: " + (error && error.message ? error.message : String(error));
      }).then(function () {
        button.disabled = false;
      });
    });
    return box;
  }

  /* The providers section is not a list of settings: it is a table of ten
   * harnesses whose state changes without a config edit (a key appears in the
   * environment, a matrix cell is enabled). Rendering it from the route is what
   * makes "providers: unknown" in the status strip impossible. */
  function providersTable(status) {
    var box = el("div", "pf-prov");
    var totals = status.totals || {};
    var head = el("p", "pf-prov-summary");
    var parts = [
      (totals.providers_configured || 0) + " " +
        plural(totals.providers_configured || 0, "provider record configured",
               "provider records configured"),
      (totals.keys_present || 0) + "/" + (totals.keys_declared || 0) + " " +
        plural(totals.keys_declared || 0, "declared key present", "declared keys present"),
      (totals.enabled || 0) + "/" + (totals.roster || 0) + " " +
        plural(totals.roster || 0, "harness enabled", "harnesses enabled"),
      (totals.schedulable || 0) + " schedulable"
    ];
    head.textContent = parts.join(" · ");
    var modeNote = (status.mode === "legacy" || status.mode === "authoritative")
      ? (status.mode === "legacy"
          ? "legacy: the matrix enables nothing, so the scheduler falls back to the roster"
          : "authoritative: only harnesses the matrix enables may run")
      : "the mode was not reported";
    head.title = "Dispatch mode " + (status.mode || "not reported") + " — " + modeNote +
                 "; the counts beside it come from the same resolution the scheduler uses";
    box.appendChild(head);

    if (!status.providers || !status.providers.length) {
      var empty = el("p", "pf-prov-empty",
        "No provider record is configured, so the matrix has nothing to bind a cell to. Add one below.");
      empty.title = "Empty, not broken — open Add a provider record to write the first one; no record is invented for you";
      box.appendChild(empty);
    }

    var table = el("table", "pf-prov-table");
    table.setAttribute("aria-label",
      "Harnesses, their provider route and whether a key variable is present");
    var thead = el("thead", "pf-prov-head");
    var hrow = el("tr", "pf-prov-head-row");
    ["Harness", "LLM", "Enabled", "Agent", "Key variable", "Key present"].forEach(function (label) {
      var th = el("th", "pf-prov-th", label);
      th.title = label + " — column of the roster status table; hover a row for the resolution reason";
      hrow.appendChild(th);
    });
    thead.appendChild(hrow);
    table.appendChild(thead);
    var tbody = el("tbody", "pf-prov-body");
    (status.harnesses || []).forEach(function (rowData) {
      var tr = el("tr", "pf-prov-row");
      tr.title = rowData.harness + " — " + (rowData.reason || "no reason reported") +
                 (rowData.unavailable_reason ? "; " + rowData.unavailable_reason : "");
      tr.appendChild(el("td", "pf-prov-harness", rowData.harness));
      tr.appendChild(el("td", null, rowData.llm || "—"));
      tr.appendChild(el("td", rowData.enabled ? "pf-prov-on" : "pf-prov-off",
                        rowData.enabled ? "on" : "off"));
      tr.appendChild(el("td", rowData.agent_declared ? "pf-prov-on" : "pf-prov-off",
                        rowData.agent_declared ? "declared" : "not declared"));
      tr.appendChild(el("td", "pf-prov-env", rowData.api_key_env || "—"));
      var key = rowData.key_present;
      var keyCell = el("td",
                       key === true ? "pf-prov-on pf-state pf-field-ok"
                       : (key === false ? "pf-prov-off pf-state pf-field-warn" : ""),
                       key === true ? "present" : (key === false ? "missing" : "none needed"));
      /* PART 327: the fact is read from this process, and the cell says so. A
       * "missing" that reads as a verdict about the operator's machine sends
       * them to export a variable that this page can never see until restart. */
      keyCell.title = rowData.key_source === "server_process"
        ? "Key present — read from this server process's environment when the page loaded; a variable exported elsewhere stays invisible until the server restarts"
        : "Key present — no key variable is declared for this harness, so presence is not a fact that applies";
      tr.appendChild(keyCell);
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    box.appendChild(table);
    box.appendChild(ledgerLine(status));
    return box;
  }

  /* The ledger is machine state by default and the page says where it is. An
   * audit trail you cannot find is a receipt you cannot show anyone; naming the
   * export command turns "per-machine" into "movable" without pretending the
   * browser may write arbitrary paths. */
  function ledgerLine(status) {
    var ledger = (status && status.ledger) || {};
    var count = typeof ledger.receipts === "number" ? ledger.receipts : 0;
    var line = el("p", "pf-prov-ledger",
      "receipts " + count + (ledger.path ? " · " + ledger.path : "") +
      " · export: python3 -m adverge.config.write --export PATH");
    line.title = "Write receipts: every provider-record write and agents.yaml creation. Export is byte-identical.";
    return line;
  }

  /* A record with no cell is a configuration the scheduler cannot dispatch. The
   * table prints the binding computed by the route and offers the one mutation
   * the matrix already owns, so "unbound" has a treatment here and not only a
   * diagnosis. */

  /* Harness routes: which provider record and model answers each harness.
   * The runner reads this mapping before a spawn, so the panel is the write side
   * of a dispatch fact — a select, a Save, and a sentence when it cannot read. */
  var ROUTES_ROUTE = "/api/v3/providers/routes";
  var ROUTES_SAVE = "/api/v3/providers/routes/save";
  var ROUTES_REMOVE = "/api/v3/providers/routes/remove";

  function routesPanel(options) {
    var opts = options || {};
    var box = el("div", "pf-routes");
    var summary = el("p", "pf-prov-summary",
      "Harness routes — the provider record and model each harness runs. The runner reads this before it spawns a cell.");
    summary.title = "Route precedence — a bound route supplies base URL, model and key variable for that harness; Unbind returns it to its configured agent.";
    box.appendChild(summary);
    var body = el("div", "pf-routes-body");
    box.appendChild(body);
    var draft = {};

    function selectOf(values, current, onChange, className, ariaLabel) {
      var node = el("select", className || "pf-prov-select");
      if (ariaLabel) { node.setAttribute("aria-label", ariaLabel); }
      values.forEach(function (row) {
        var option = el("option", null, row.label);
        option.value = row.value;
        if (String(row.value) === String(current || "")) { option.selected = true; }
        node.appendChild(option);
      });
      if (onChange) {
        node.addEventListener("change", function () { onChange(node.value); });
      }
      return node;
    }

    function paint(payload) {
      body.textContent = "";
      var rows = (payload && payload.routes) || {};
      var providers = (payload && payload.providers) || [];
      var taskTree = (payload && payload.task_tree) || {};
      var names = Object.keys(rows).sort();
      if (!names.length) {
        body.appendChild(el("p", "pf-prov-empty",
          "No harness is declared (agents.yaml / config.json), so there is nothing to route yet."));
        return;
      }
      var ttRoles = (taskTree && taskTree.roles) || {};
      var ttBits = Object.keys(ttRoles).map(function (role) {
        return role + "=" + ttRoles[role];
      });
      var ttLine = el("p", "pf-hint",
        ttBits.length
          ? "Task Tree team: " + ttBits.join(" · ") +
            " — these harnesses serve lead/helper roles and use the route below."
          : (taskTree && taskTree.ok === false && taskTree.error
              ? "Task Tree roles unavailable: " + taskTree.error
              : "No Task Tree team is resolved yet; select harnesses and roles in Settings › Agents."));
      ttLine.setAttribute("data-role", "task-tree-roles-summary");
      body.appendChild(ttLine);
      var ttLink = el("a", "pf-set-connections", "Edit Task Tree roles in Settings › Agents →");
      ttLink.href = "/settings#agents";
      ttLink.title = "Settings › Agents: select the Task Tree team and reassign lead/helper roles";
      body.appendChild(ttLink);
      var table = el("table", "pf-prov-table");
      table.setAttribute("aria-label", "Harnesses bound to one provider record and model");
      var thead = el("thead", "pf-prov-head");
      var hrow = el("tr", "pf-prov-head-row");
      ["Harness", "Task Tree role", "Provider", "Model", "State", ""].forEach(function (label) {
        hrow.appendChild(el("th", "pf-prov-th", label));
      });
      thead.appendChild(hrow);
      table.appendChild(thead);
      var tbody = el("tbody", "pf-prov-body");
      names.forEach(function (harness) {
        var row = rows[harness] || {};
        var state = draft[harness] || {
          provider_id: row.provider_id || "",
          model_id: row.route_model || ""
        };
        draft[harness] = state;
        var tr = el("tr", "pf-prov-row");
        tr.appendChild(el("td", "pf-prov-harness", harness));
        var roleCell = el("td", "pf-prov-harness",
          (row.task_tree_roles || []).length ? row.task_tree_roles.join(", ") : "—");
        roleCell.setAttribute("data-role", "task-tree-role");
        roleCell.title = (row.task_tree_roles || []).length
          ? harness + " serves Task Tree roles: " + row.task_tree_roles.join(", ")
          : harness + " is not in the current Task Tree team";
        tr.appendChild(roleCell);

        var providerCell = el("td");
        var modelCell = el("td");
        var options = [{ value: "", label: "— config default —" }].concat(
          providers.map(function (record) {
            return { value: record.id, label: record.label || record.id };
          }));
        function paintModel() {
          modelCell.textContent = "";
          var record = null;
          providers.forEach(function (candidate) {
            if (candidate.id === state.provider_id) { record = candidate; }
          });
          var models = (record && record.models) || [];
          if (!models.length) {
            var input = el("input", "pf-prov-input");
            input.type = "text";
            input.value = state.model_id || "";
            input.placeholder = record ? "endpoint published no list" : "model id";
            /* A placeholder is not a label: the six per-harness model fields had
             * no programmatic name at all (R-11). */
            input.setAttribute("aria-label", "Model id for " + harness);
            input.title = "Model id for " + harness +
              " — the model this harness runs; blank uses the record's own list";
            input.addEventListener("input", function () { state.model_id = input.value; });
            modelCell.appendChild(input);
            return;
          }
          var values = [{ value: "", label: "— pick a model —" }].concat(
            models.map(function (id) { return { value: id, label: id }; }));
          modelCell.appendChild(selectOf(values, state.model_id, function (value) {
            state.model_id = value;
          }, null, "Model for " + harness));
        }
        providerCell.appendChild(selectOf(options, state.provider_id, function (value) {
          state.provider_id = value;
          var record = null;
          providers.forEach(function (candidate) {
            if (candidate.id === value) { record = candidate; }
          });
          state.model_id = (record && record.model) || "";
          paintModel();
        }, null, "Provider for " + harness));
        paintModel();
        tr.appendChild(providerCell);
        tr.appendChild(modelCell);

        var stateCell = el("td", row.schedulable ? "pf-prov-on" : "pf-prov-off",
                           row.bound ? (row.schedulable ? "bound" : "blocked") : "config");
        if (row.last_error) { stateCell.title = row.last_error; }
        tr.appendChild(stateCell);

        var actions = el("td");
        var save = el("button", "pf-set-button", "Save");
        save.type = "button";
        save.setAttribute("aria-label", "Save route for " + harness);
        save.title = "Bind route — assigns the selected record and model to this harness; the next run uses it";
        save.addEventListener("click", function () {
          if (!opts.postJSON) { return; }
          opts.postJSON(ROUTES_SAVE, {
            harness: harness,
            provider_id: state.provider_id,
            model_id: state.model_id,
            enabled: true
          }).then(function (reply) {
            draft[harness] = null;
            paint((reply && reply.payload) || reply);
            notify(harness + " routed" + (state.model_id ? " · " + state.model_id : ""));
          }).catch(function (error) { notify("Route not saved: " + error, "error"); });
        });
        var unbind = el("button", "pf-set-button", "Unbind");
        unbind.type = "button";
        unbind.setAttribute("aria-label", "Unbind " + harness);
        unbind.title = "Unbind — returns the harness to its configured agent; the route record is kept";
        unbind.addEventListener("click", function () {
          if (!opts.postJSON) { return; }
          opts.postJSON(ROUTES_REMOVE, { harness: harness })
            .then(function (reply) {
              draft[harness] = null;
              paint((reply && reply.payload) || reply);
              notify(harness + " unbound");
            })
            .catch(function (error) { notify("Unbind failed: " + error, "error"); });
        });
        actions.appendChild(save);
        actions.appendChild(unbind);
        tr.appendChild(actions);
        tbody.appendChild(tr);
      });
      table.appendChild(tbody);
      body.appendChild(table);
    }

    function load() {
      return fetchJSON(ROUTES_ROUTE)
        .then(function (payload) { paint((payload && payload.payload) || payload); })
        .catch(function (error) {
          body.textContent = "";
          body.appendChild(el("p", "pf-set-error",
            "Cannot read harness routes: " + error + "."));
        });
    }
    load();
    return box;
  }

  function recordsTable(status, options) {
    var opts = options || {};
    var box = el("div", "pf-rec");
    var records = (status && status.providers) || [];
    var unbound = (status && status.totals && status.totals.providers_unbound) || 0;
    var summary = el("p", "pf-rec-summary",
      records.length + " " +
      plural(records.length, "provider record", "provider records") + " · " +
      unbound + " unbound");
    summary.title = "Provider records — a record no matrix cell names cannot be dispatched; bind it here, and the cell keeps its own route and validation";
    box.appendChild(summary);
    if (!records.length) {
      var empty = el("p", "pf-rec-empty",
        "No record to bind — the form below writes the first one.");
      empty.title = "No provider records — add one below before binding a matrix cell to an LLM";
      box.appendChild(empty);
      return box;
    }

    var table = el("table", "pf-rec-table");
    table.setAttribute("aria-label", "Provider records: endpoints, models and key state");
    var head = el("thead", "pf-rec-head");
    var headRow = el("tr", "pf-rec-head-row");
    ["Record", "Provider", "Model", "Curated", "Free", "Cells", "Bind"].forEach(function (label) {
      var th = el("th", "pf-rec-th", label);
      th.title = label + " — column of the provider-record table; a record is bound when a matrix cell names its id";
      headRow.appendChild(th);
    });
    head.appendChild(headRow);
    table.appendChild(head);

    var body = el("tbody", "pf-rec-body");
    var roster = (status && status.roster) || [];

    /* Choosing a candidate from a subset makes it the record's default. One
     * route, one rule: the store refuses an id outside the saved list, and the
     * row repaints from the status the reply's own reload reads. */
    function pickDefault(record, model, anchor) {
      if (typeof opts.postJSON !== "function") { return; }
      lastPicked = String(record.id) + "|" + model;
      opts.postJSON(SELECTION_ROUTE, { id: record.id, default: model })
        .then(function () {
          if (anchor && anchor.classList) {
            anchor.classList.add("pf-picked");
            global.setTimeout(function () { anchor.classList.remove("pf-picked"); }, 1400);
          }
          notify((record.id || "record") + ": default " + model);
          if (typeof opts.reloadStatus === "function") {
            return opts.reloadStatus().then(function (fresh) {
              if (fresh && typeof opts.onStatus === "function") { opts.onStatus(fresh); }
            });
          }
          return null;
        })
        .catch(function (error) {
          notify("Default not saved: " + (error && error.message ? error.message : error),
                 "error");
          /* The same refusal a model write gets, met while choosing a default:
           * the row offers the copy instead of leaving the operator with a
           * toast that says no. */
          var action = error && error.body && error.body.action;
          if (!action || typeof opts.postJSON !== "function"
              || !anchor || !anchor.parentNode) { return; }
          var holder = el("p", "pf-rec-notice pf-prov-refused");
          holder.textContent = "Default not saved: " +
            ((error.fields && error.fields.id) || error.message);
          anchor.parentNode.insertBefore(holder, anchor.nextSibling);
          offerPromote(opts.postJSON, holder, error, function () {
            if (holder.parentNode) { holder.parentNode.removeChild(holder); }
            pickDefault(record, model, anchor);
          });
        });
    }

    /* One cell per subset: the marked ids as chips and a select over exactly
     * that subset's candidates — never the whole fetched list, which for a big
     * provider is hundreds of ids in a table cell. */
    function subsetCell(record, kind) {
      var td = el("td", "pf-rec-subset");
      var marked = record[kind] || [];
      var candidates = kind === "free" ? (record.free_candidates || [])
                                       : (record.curated || []);
      var chips = el("div", "pf-rec-subset-chips");
      if (!marked.length) {
        chips.appendChild(el("span", "pf-rec-unbound", "—"));
      } else {
        marked.slice(0, 3).forEach(function (id) {
          var chip = el("span", "pf-rec-chip", id);
          chip.title = id === record.model ? id + " is this record's default"
            : "Click to make " + id + " this record's default";
          if (id === record.model) { chip.classList.add("pf-rec-chip-on"); }
          if (lastPicked === String(record.id) + "|" + id) { chip.classList.add("pf-picked"); }
          chip.addEventListener("click", function () { pickDefault(record, id, chip); });
          chips.appendChild(chip);
        });
        if (marked.length > 3) {
          /* Not a control, so not a chip that invites a click. */
          var more = el("span", "pf-model-chip", "+" + (marked.length - 3));
          more.title = "Also marked — " + marked.slice(3).join(", ");
          chips.appendChild(more);
        }
      }
      td.appendChild(chips);
      if (!candidates.length) {
        if (!marked.length) {
          var saved = (record.models || []).length;
          td.appendChild(el("span", "pf-prov-hint",
            kind === "free"
              ? (saved ? "no free label — mark free in the model editor"
                       : "save a model list first")
              : (saved ? "none curated — tick models in the model editor"
                       : "save a model list first")));
        }
        return td;
      }
      var select = el("select", "pf-rec-subset-select");
      select.setAttribute("aria-label",
        (kind === "free" ? "Free" : "Curated") + " default model for " + (record.id || "record"));
      select.title = kind === "free"
        ? "Free candidates from the saved list — choosing one makes it the default"
        : "Curated models — choosing one makes it the default";
      var placeholder = el("option", null, "— set default —");
      placeholder.value = "";
      select.appendChild(placeholder);
      candidates.forEach(function (id) {
        var option = el("option", null, id + (id === record.model ? " · default" : ""));
        option.value = id;
        select.appendChild(option);
      });
      if (record.model && candidates.indexOf(record.model) >= 0) { select.value = record.model; }
      select.addEventListener("change", function () {
        if (select.value) { pickDefault(record, select.value, select); }
      });
      td.appendChild(select);
      return td;
    }

    records.forEach(function (record) {
      var cells = record.cells || [];
      var tr = el("tr", "pf-rec-row");
      tr.title = (record.id || "record") + " — " +
        (cells.length ? "bound to " + cells.join(", ") : "no matrix cell names this record yet") +
        (record.record_source === "config" ? " · configuration record"
          : record.record_source === "policy" ? " · policy default" : "");
      tr.appendChild(el("td", "pf-rec-id", record.id || "—"));
      tr.appendChild(el("td", null, record.provider || "—"));

      var modelCell = el("td");
      modelCell.appendChild(el("code", null, record.model || "—"));
      if (record.default_in_list === false) {
        var stale = el("span", "pf-model-chip", "not in list");
        stale.title = "Stale default — the saved list no longer carries this default; choose one from Curated, Free, or the model editor";
        modelCell.appendChild(stale);
      }
      tr.appendChild(modelCell);

      tr.appendChild(subsetCell(record, "curated"));
      tr.appendChild(subsetCell(record, "free"));
      tr.appendChild(el("td", cells.length ? "pf-rec-bound" : "pf-rec-unbound",
                        cells.length ? cells.join(", ") : "unbound"));

      var action = el("td", "pf-rec-action");
      var select = el("select", "pf-rec-harness");
      select.setAttribute("aria-label", "Harness to bind to " + (record.id || "this record"));
      select.title = "Harness to bind — choosing one assigns this record's llm id to that matrix cell; a harness already bound elsewhere moves here";
      roster.forEach(function (harness) {
        var option = el("option", "pf-rec-option", harness);
        option.value = harness;
        select.appendChild(option);
      });
      action.appendChild(select);
      var bind = el("button", "pf-rec-bind", "Bind");
      bind.type = "button";
      bind.setAttribute("aria-label", "Bind " + (record.id || "this record"));
      bind.title = "Bind this record — writes the matrix cell for the chosen harness to this record's id; the matrix route validates the harness and the id";
      action.appendChild(bind);
      tr.appendChild(action);

      var notice = el("p", "pf-rec-notice");
      notice.title = "Binding result — what the matrix route answered, including a refusal and its field";
      bind.addEventListener("click", function () {
        if (typeof opts.postJSON !== "function") {
          notice.textContent = "No transport: nothing was sent.";
          return;
        }
        var harness = String(select.value || (roster[0] || "")).trim();
        if (!harness) {
          notice.textContent = "Choose a harness first.";
          return;
        }
        notice.className = "pf-rec-notice";
        notice.textContent = "binding " + harness + " to " + (record.id || "the record") + "…";
        opts.postJSON(MATRIX_ASSIGN, { harness: harness, llm: record.id })
          .then(function (reply) {
            var result = (reply && reply.payload) || reply || {};
            notice.textContent = "Bound " + harness + " to " + (result.cell && result.cell.llm
              ? result.cell.llm : record.id) + ".";
            return (typeof opts.reloadStatus === "function" ? opts.reloadStatus() : Promise.resolve(null))
              .then(function (fresh) {
                if (fresh && typeof opts.onStatus === "function") { opts.onStatus(fresh); }
              });
          })
          .catch(function (error) {
            notice.className = "pf-rec-notice pf-prov-refused";
            notice.textContent = "Cannot bind: " +
              (error && error.message ? error.message : String(error));
          });
      });
      action.appendChild(notice);
      body.appendChild(tr);
    });
    table.appendChild(body);
    var tableScroll = el("div", "pf-rec-scroll");
    tableScroll.appendChild(table);
    box.appendChild(tableScroll);
    return box;
  }

  /* What `agents.yaml` declares, and the one way this page may create it. The
   * asymmetry is the design: a copy of the template destroys nothing, while a
   * rewrite of an existing file would delete the comments explaining it. */
  function agentsBlock(agents, options) {
    var opts = options || {};
    var box = el("div", "pf-agents");
    var totals = (agents && agents.totals) || {};
    var summary = el("p", "pf-agents-summary",
      "Agents: " + (totals.declared || 0) + " declared · " +
      (totals.available || 0) + " available in this process");
    summary.title = "Agents — entries in agents.yaml; available means the command or command variable it names exists in this server process";
    box.appendChild(summary);

    if (agents && agents.error) {
      var broken = el("p", "pf-agents-error", "The registry cannot load: " + agents.error);
      broken.title = "Registry error — the file exists but cannot be read; this sentence names the entry, and no entry is hidden to make the table look complete";
      box.appendChild(broken);
      return box;
    }

    var notice = el("p", "pf-agents-notice");
    notice.title = "Create result — whether the file was created and where; an existing file is refused rather than rewritten";

    if (!agents || !agents.source) {
      var template = (agents && agents.template) || {};
      var empty = el("p", "pf-agents-empty",
        "No agents.yaml · template " + (template.path || "agents.example.yaml") +
        " is present; creating copies it once and never rewrites the file.");
      empty.title = "Empty, not broken — no registry is an empty registry; create one from the template or edit agents.yaml by hand";
      box.appendChild(empty);
      if (template.exists) {
        var create = el("button", "pf-agents-create", "Create agents.yaml from the template");
        create.type = "button";
        create.title = "Create agents.yaml once; refuses if it exists.";
        create.addEventListener("click", function () {
          if (typeof opts.postJSON !== "function") {
            notice.textContent = "No transport: nothing was sent.";
            return;
          }
          notice.className = "pf-agents-notice";
          notice.textContent = "creating agents.yaml…";
          opts.postJSON(AGENTS_INIT, {}).then(function (reply) {
            var result = (reply && reply.payload) || reply || {};
            var message = result.created
              ? "Created " + result.created + " — the entries below are that file, loaded."
              : "The route answered without a created path.";
            notice.textContent = message;
            notify(message, result.created ? "ok" : "warn");
            if (result.agents && typeof opts.onAgents === "function") {
              /* This repaints the agents block, which replaces `notice` with a
               * fresh, empty one. The toast is what makes the outcome survive
               * that repaint; without it a successful create looked like a
               * button that did nothing. */
              opts.onAgents(result.agents);
            }
          }).catch(function (error) {
            var fields = (error && error.fields) || {};
            var detail = fields.agents || fields.template || fields.receipt;
            var refused = "Refused: " +
              (detail || (error && error.message ? error.message : String(error)));
            notice.className = "pf-agents-notice pf-prov-refused";
            notice.textContent = refused;
            notify(refused, "alert");
          });
        });
        box.appendChild(create);
      } else {
        var missing = el("p", "pf-agents-error",
          "The template is missing at " + (template.path || "agents.example.yaml") +
          ", so there is no shape to copy. Restore it before creating the registry.");
        missing.title = "Template missing — no file is created from a shape that is not there";
        box.appendChild(missing);
      }
      box.appendChild(notice);
      return box;
    }

    var source = el("p", "pf-agents-source",
      "Source: " + agents.source +
      (agents.origin === "config" ? " (from the configuration, not agents.yaml)" : ""));
    source.title = "Registry source — the file the loader actually read, so a table of entries is never guessing which file it describes";
    box.appendChild(source);

    var table = el("table", "pf-agents-table");
    table.setAttribute("aria-label", "Declared agents, their availability and command");
    var head = el("thead", "pf-agents-head");
    var headRow = el("tr", "pf-agents-head-row");
    ["Agent", "Harness", "Command variable", "Key variable", "State"].forEach(function (label) {
      var th = el("th", "pf-agents-th", label);
      th.title = label + " — column of the declared-agent table; state is available or the exact reason it is not";
      headRow.appendChild(th);
    });
    head.appendChild(headRow);
    table.appendChild(head);
    var body = el("tbody", "pf-agents-body");
    (agents.entries || []).forEach(function (entry) {
      var state = entry.available ? "available" : (entry.unavailable_reason || "unavailable");
      var tr = el("tr", "pf-agents-row");
      tr.title = (entry.id || "entry") + " — " +
        (entry.available ? "available in this process" : "unavailable: " + state);
      tr.appendChild(el("td", "pf-agents-id", entry.id || "—"));
      tr.appendChild(el("td", null, entry.harness || "—"));
      tr.appendChild(el("td", "pf-agents-env", entry.command_env || "command"));
      tr.appendChild(el("td", "pf-agents-env", entry.api_key_env || "—"));
      tr.appendChild(el("td", entry.available ? "pf-prov-on" : "pf-prov-off", state));
      body.appendChild(tr);
    });
    table.appendChild(body);
    box.appendChild(table);
    box.appendChild(notice);
    return box;
  }

  /* PART 328: a row is one line. The hint sits beside the value rather than
   * under it, so the nineteen everyday rows are nineteen lines and not
   * thirty-eight; the hint's full text stays in its title, which is where a
   * reader looks when the truncated line is not enough. */
  function row(entry, values) {
    var node = el("div", "pf-set-row");
    node.dataset.key = entry.key;
    var label = el("span", "pf-set-label", entry.label);
    label.title = entry.label + " — " + entry.hint;
    node.appendChild(label);
    var value = el("code", "pf-set-value", valueText(readPath(values, entry.key)));
    value.title = entry.key + " — current value from the configuration file";
    node.appendChild(value);
    var hint = el("span", "pf-set-hint", entry.hint);
    hint.title = entry.key + " — " + entry.hint;
    node.appendChild(hint);
    return node;
  }

  /* The form is the treatment for the diagnosis above it. It is a `<details>` so
   * the ten-row table stays the first thing on the section, and it is NOT inside
   * the Advanced disclosure: adding the first provider is the opposite of an
   * advanced setting. The route validates; this page only reports, and it reports
   * per field so a refusal is actionable rather than a banner. */
  function providerForm(options) {
    var opts = options || {};
    var node = el("details", "pf-prov-write");
    var summary = el("summary", "pf-prov-write-summary", "Add a provider record");
    summary.title = "Add a provider record — open when a matrix cell names an LLM that no record describes";
    node.appendChild(summary);
    node.appendChild(el("p", "pf-prov-write-note",
      "One record binds a cell to a provider: URL, models, optional key."));

    var inputs = {};
    var slots = {};
    var modelOptions = null;
    RECORD_FIELDS.forEach(function (field) {
      var group = el("div", "pf-prov-field");
      var label = el("label", "pf-prov-label", field.label);
      var input = el("input", "pf-prov-input");
      input.type = "text";
      input.placeholder = field.placeholder;
      input.title = field.label + " — " + field.hint;
      if (field.name === "model") {
        // A datalist keeps the field typeable — an endpoint that publishes no list
        // still needs an id — while turning the fetched rows into a dropdown.
        var list = global.document.createElement("datalist");
        list.id = "pf-prov-model-options";
        input.setAttribute("list", "pf-prov-model-options");
        label.appendChild(list);
        modelOptions = list;
      }
      label.appendChild(input);
      group.appendChild(label);
      group.appendChild(el("p", "pf-prov-hint", field.hint));
      var slot = el("p", "pf-prov-err");
      group.appendChild(slot);
      inputs[field.name] = input;
      slots[field.name] = slot;
      node.appendChild(group);
    });

    var keyGroup = el("div", "pf-prov-field");
    var keyLabel = el("label", "pf-prov-label", "API key (write-only)");
    var keyInput = el("input", "pf-prov-input");
    keyInput.type = "password";
    keyInput.autocomplete = "new-password";
    keyInput.placeholder = "Paste the key; it is stored outside config with mode 0600";
    keyInput.title = "API key — written to workspace/provider_state/credentials.json and never returned";
    keyLabel.appendChild(keyInput);
    keyGroup.appendChild(keyLabel);
    keyGroup.appendChild(el("p", "pf-prov-hint",
      "Stored write-only. Leave blank to keep an existing key; the environment named by the record remains the fallback."));
    node.appendChild(keyGroup);
    inputs.api_key = keyInput;

    var discovery = el("div", "pf-prov-actions");
    var fetchModels = el("button", "pf-prov-fetch", "Fetch available models");
    fetchModels.type = "button";
    fetchModels.title = "Fetch models — ask the record's endpoint for its list; nothing is written";
    discovery.appendChild(fetchModels);
    var candidates = el("div", "pf-prov-candidates");
    discovery.appendChild(candidates);
    node.appendChild(discovery);

    var actions = el("div", "pf-prov-actions");
    var save = el("button", "pf-prov-save", "Save record");
    save.type = "button";
    save.title = "Save record — writes routing_overrides.providers, leaves a receipt, and can be undone";
    actions.appendChild(save);
    var notice = el("p", "pf-prov-notice");
    notice.title = "Write result — what changed, what was refused, and whether it can be taken back";
    actions.appendChild(notice);
    node.appendChild(actions);

    var undo = null;
    var post = opts.postJSON;

    function clearErrors() {
      Object.keys(slots).forEach(function (name) { slots[name].textContent = ""; });
    }

    function values() {
      var body = {};
      RECORD_FIELDS.forEach(function (field) {
        var value = String(inputs[field.name].value || "").trim();
        if (value) { body[field.name] = value; }
      });
      return body;
    }

    function applyFields(fields) {
      var unknown = [];
      Object.keys(fields || {}).forEach(function (name) {
        if (slots[name]) { slots[name].textContent = String(fields[name]); }
        else { unknown.push(name + ": " + fields[name]); }
      });
      return unknown;
    }

    function sentence(result) {
      var record = result.record || {};
      var action = result.action || "";
      if (action === "remove") { return "Removed the record for " + (record.id || "that id") + "."; }
      if (action === "revert") { return "Restored the provider list this form replaced."; }
      return (result.replaced ? "Updated the record for " : "Added the record for ") +
        (record.id || "that id") + ".";
    }

    function offerUndo() {
      if (!undo) {
        undo = el("button", "pf-prov-undo", "Undo this write");
        undo.type = "button";
        undo.title = "Undo this write — restores the provider list this form replaced, refused if the file changed since";
        undo.addEventListener("click", function () { revert(); });
        actions.appendChild(undo);
      }
      undo.hidden = false;
    }

    function applyStatus(result) {
      if (result && result.providers && typeof opts.onStatus === "function") {
        opts.onStatus(result.providers);
      }
    }

    function revert() {
      if (typeof post !== "function") {
        notice.textContent = "No transport: nothing was sent.";
        return Promise.resolve(null);
      }
      notice.className = "pf-prov-notice";
      notice.textContent = "reverting…";
      return post(ROUTE_REVERT, {}).then(function (reply) {
        var result = (reply && reply.payload) || reply || {};
        applyStatus(result);
        notice.textContent = "Reverted: the provider list is back to the state before the last write.";
        if (undo) { undo.hidden = true; }
        return result;
      }).catch(function (error) {
        notice.className = "pf-prov-notice pf-prov-refused";
        notice.textContent = "Cannot revert: " + (error && error.message ? error.message : String(error));
        return null;
      });
    }

    function submit() {
      clearErrors();
      notice.className = "pf-prov-notice";
      if (typeof post !== "function") {
        notice.textContent = "No transport: this page cannot write, so nothing was sent.";
        return Promise.resolve(null);
      }
      notice.textContent = "saving…";
      return post(RECORD_ROUTE, values()).then(function (reply) {
        var result = (reply && reply.payload) || reply || {};
        applyStatus(result);
        if (result.unchanged) {
          notice.textContent = "Already saved: the file would be byte-identical, so no receipt was written.";
          return result;
        }
        notice.textContent = sentence(result);
        offerUndo();
        return result;
      }).catch(function (error) {
        var unknown = applyFields(error && error.fields);
        notice.className = "pf-prov-notice pf-prov-refused";
        notice.textContent = "Refused: " +
          (error && error.message ? error.message : String(error)) +
          (unknown.length ? " (" + unknown.join("; ") + ")" : "");
        return null;
      });
    }

    var saveKey = el("button", "pf-prov-key", "Save key");
    saveKey.type = "button";
    saveKey.title = "Save key — store the API key write-only for this record";
    actions.appendChild(saveKey);
    saveKey.addEventListener("click", function () {
      var id = String(inputs.id.value || "").trim();
      if (!id) { notice.textContent = "Record id is required before a key can be stored."; return; }
      if (typeof post !== "function") { notice.textContent = "No transport: nothing was sent."; return; }
      post(KEY_ROUTE, { id: id, api_key: String(keyInput.value || "") }).then(function (reply) {
        var result = (reply && reply.payload) || reply || {};
        notice.textContent = result.message || "key stored write-only";
        keyInput.value = "";
        applyStatus(result);
      }).catch(function (error) {
        notice.className = "pf-prov-notice pf-prov-refused";
        notice.textContent = "Key refused: " + (error && error.message ? error.message : String(error));
      });
    });

    /* PART 363: the model editor. A fetch shows the endpoint's own list; the
     * operator ticks the ids they mean and one action marks them curated, free
     * or unmarks them. The filter states shown/total, because a provider that
     * publishes four hundred ids in a form is unreadable, and an unstated cap
     * reads as "the endpoint has this many". */
    function modelEditor(rows, record) {
      candidates.textContent = "";
      var ids = [];
      (rows || []).forEach(function (row) {
        var id = String((row && row.id) || "");
        if (id && ids.indexOf(id) < 0) { ids.push(id); }
      });
      var ticked = {};
      var marked = {
        curated: ((record && record.curated) || []).slice(),
        free: ((record && record.free) || []).slice()
      };
      var defaultModel = (record && record.model) || "";
      var box = el("div", "pf-model-editor");
      if (!ids.length) {
        box.appendChild(el("p", "pf-prov-hint",
          "The endpoint published no model ids, so this record stays at its own list."));
        candidates.appendChild(box);
        return;
      }

      var bar = el("div", "pf-model-bar");
      var filter = el("input", "pf-model-filter");
      filter.type = "search";
      filter.placeholder = "filter models…";
      filter.title = "Filter — narrows the fetched list; the count says how many of how many are shown";
      filter.setAttribute("aria-label", "Filter provider models");
      var count = el("span", "pf-model-count");
      bar.appendChild(filter);
      bar.appendChild(count);
      box.appendChild(bar);

      var buttons = el("div", "pf-model-actions");
      var saveList = el("button", "pf-model-action", "Save list (" + ids.length + ")");
      saveList.type = "button";
      saveList.title = "Replace this record's saved list with the fetched one — in place, deduped; a subset loses what the list drops";
      buttons.appendChild(saveList);
      [["All", "all", "Tick every model the filter matches"],
       ["Curated", "curated", "Mark the ticked models curated"],
       ["Free", "free", "Mark the ticked models free (they join the free candidates)"],
       ["Unmark", "unmark", "Remove the ticked models from both subsets"]
      ].forEach(function (row) {
        var button = el("button", "pf-model-action", row[0]);
        button.type = "button";
        button.title = row[2];
        button.addEventListener("click", function () {
          if (row[1] === "all") {
            var needle = String(filter.value || "").trim().toLowerCase();
            ids.forEach(function (id) {
              if (!needle || id.toLowerCase().indexOf(needle) >= 0) { ticked[id] = true; }
            });
            paint();
            return;
          }
          apply(row[1]);
        });
        buttons.appendChild(button);
      });
      box.appendChild(buttons);

      var list = el("div", "pf-model-list");
      box.appendChild(list);

      function paint() {
        list.textContent = "";
        var needle = String(filter.value || "").trim().toLowerCase();
        var shown = ids.filter(function (id) {
          return !needle || id.toLowerCase().indexOf(needle) >= 0;
        });
        count.textContent = shown.length + " / " + ids.length;
        if (!shown.length) {
          list.appendChild(el("p", "pf-prov-hint", "No model matches “" + filter.value + "”."));
          return;
        }
        shown.forEach(function (id) {
          var line = el("div", "pf-model-line");
          var tickBox = el("input");
          tickBox.type = "checkbox";
          tickBox.checked = !!ticked[id];
          tickBox.title = "Include in the next action — tick to apply the next Curated / Free / Unmark action to " + id;
          tickBox.setAttribute("aria-label", "Include " + id + " in the next Curated / Free / Unmark action");
          tickBox.addEventListener("change", function () { ticked[id] = tickBox.checked; });
          line.appendChild(tickBox);
          var code = el("code", null, id);
          code.title = id;
          line.appendChild(code);
          if (marked.curated.indexOf(id) >= 0) {
            line.appendChild(el("span", "pf-model-chip pf-model-chip-on", "curated"));
          }
          if (marked.free.indexOf(id) >= 0) {
            line.appendChild(el("span", "pf-model-chip", "free"));
          }
          if (defaultModel === id) {
            line.appendChild(el("span", "pf-model-chip", "default"));
          }
          list.appendChild(line);
        });
      }

      function pickedIds() {
        return ids.filter(function (id) { return ticked[id]; });
      }

      function apply(kind) {
        var id = String(inputs.id.value || "").trim();
        if (!id) { notice.textContent = "Record id is required before a selection is saved."; return; }
        if (typeof post !== "function") { notice.textContent = "No transport: nothing was sent."; return; }
        var picked = pickedIds();
        if (!picked.length) {
          notice.textContent = "Tick at least one fetched model first.";
          return;
        }
        var next = {
          curated: kind === "curated" ? union(marked.curated, picked)
                   : (kind === "unmark" ? without(marked.curated, picked) : marked.curated.slice()),
          free: kind === "free" ? union(marked.free, picked)
                : (kind === "unmark" ? without(marked.free, picked) : marked.free.slice())
        };
        post(SELECTION_ROUTE, { id: id, curated: next.curated, free: next.free })
          .then(function (reply) {
            var result = (reply && reply.payload) || reply || {};
            var saved = result.record || {};
            marked = { curated: saved.curated || [], free: saved.free || [] };
            defaultModel = saved.model || defaultModel;
            ticked = {};
            notice.className = "pf-prov-notice";
            notice.textContent = kind === "unmark"
              ? "Unmarked " + picked.length + " " +
                plural(picked.length, "model", "models") + " on " + id + "."
              : "Marked " + picked.length + " " +
                plural(picked.length, "model", "models") + " " + kind + " on " + id + ".";
            paint();
            /* The reply carries the recomputed provider status, so repaint the
             * records table from it — without this the Curated and Free columns
             * keep the pre-save lists until the page is reloaded. */
            if (result.providers && typeof opts.onStatus === "function") {
              opts.onStatus(result.providers);
            }
          })
          .catch(function (error) {
            var fields = (error && error.fields) || {};
            var detail = fields.curated || fields.free || fields.id || fields.model;
            notice.className = "pf-prov-notice pf-prov-refused";
            notice.textContent = "Selection refused: " +
              (detail || (error && error.message ? error.message : String(error)));
            offerPromote(post, notice, error, function () { apply(kind); });
          });
      }

      saveList.addEventListener("click", function () {
        var id = String(inputs.id.value || "").trim();
        if (!id) { notice.textContent = "Record id is required before a list is saved."; return; }
        if (typeof post !== "function") { notice.textContent = "No transport: nothing was sent."; return; }
        post(MODELS_ROUTE, {
          id: id,
          models: ids.map(function (modelId) { return { id: modelId }; })
        }).then(function (reply) {
          var result = (reply && reply.payload) || reply || {};
          var saved = result.record || {};
          marked = { curated: saved.curated || [], free: saved.free || [] };
          defaultModel = saved.model || defaultModel;
          ticked = {};
          notice.className = "pf-prov-notice";
          notice.textContent = "Saved " + (result.model_count || ids.length) + " " +
            plural(result.model_count || ids.length, "model", "models") +
            (result.default ? " · default " + result.default : "") +
            (Object.keys(result.pruned || {}).length ? " · pruned a subset the list dropped" : "");
          inputs.model.value = defaultModel || inputs.model.value;
          paint();
        }).catch(function (error) {
          var fields = (error && error.fields) || {};
          var detail = fields.models || fields.id || fields.model;
          notice.className = "pf-prov-notice pf-prov-refused";
          notice.textContent = "List refused: " +
            (detail || (error && error.message ? error.message : String(error)));
          offerPromote(post, notice, error, function () { saveList.click(); });
        });
      });

      filter.addEventListener("input", function () { paint(); });
      paint();
      candidates.appendChild(box);
    }

    fetchModels.addEventListener("click", function () {
      var id = String(inputs.id.value || "").trim();
      var base = String(inputs.base_url.value || "").trim();
      if (!base && !id) {
        notice.textContent = "Enter the base URL first — the fetch has to know which endpoint to ask.";
        return;
      }
      if (typeof post !== "function") { notice.textContent = "No transport: nothing was sent."; return; }
      candidates.textContent = "fetching…";
      var body = { id: id };
      if (base) { body.base_url = base; }
      var envName = String(inputs.api_key_env.value || "").trim();
      if (envName) { body.api_key_env = envName; }
      var pasted = String(inputs.api_key.value || "").trim();
      if (pasted) { body.api_key = pasted; }
      post(DISCOVER_ROUTE, body).then(function (reply) {
        var result = (reply && reply.payload) || reply || {};
        var rows = result.models || [];
        candidates.textContent = "";
        notice.className = "pf-prov-notice";
        notice.textContent = rows.length + " " + plural(rows.length, "model", "models") +
          " from " + (result.url || "the endpoint") +
          (rows.length ? " — the Model field now offers them" : "");
        if (modelOptions && rows.length) {
          // The reply carries objects ({id, name, …}) as well as plain ids; the
          // editor below already understands both, and the datalist must too —
          // String(object) wrote "[object Object]" into the model field.
          modelOptions.textContent = "";
          var ids = rows.map(function (row) {
            return String(row && typeof row === "object"
              ? (row.id || row.name || row.model || "")
              : row);
          }).filter(Boolean);
          ids.forEach(function (id) {
            var option = global.document.createElement("option");
            option.value = id;
            modelOptions.appendChild(option);
          });
          if (!String(inputs.model.value || "").trim() && ids.length) { inputs.model.value = ids[0]; }
        }
        modelEditor(rows, result.record || null);
      }).catch(function (error) {
        candidates.textContent = "";
        notice.className = "pf-prov-notice pf-prov-refused";
        notice.textContent = "Fetch refused: " + (error && error.message ? error.message : String(error));
      });
    });

    save.addEventListener("click", function () { submit(); });

    return { node: node, submit: submit, revert: revert, notice: notice,
             inputs: inputs, slots: slots, save: save };
  }

  /* Settings -> Data workspace. The section validates a design workspace
   * path through the server and shows the persisted binding; it never uses
   * alert/confirm and never silently falls back to user data on a refusal. */
  function workspacePanel(initial, options) {
    var opts = options || {};
    var box = el("section", "pf-set-workspace");
    box.setAttribute("aria-label", "Data workspace");
    var heading = el("h2", "pf-set-workspace-title", "Data workspace");
    heading.title = "Data workspace — choose a local workspace folder or return to private user data";
    box.appendChild(heading);
    var lede = el("p", "pf-set-workspace-lede",
      "The curated corpus writes to the configured workspace folder when a local workspace is active; runtime state stays in the normal state root.");
    lede.title = "Workspace scope — curated sources, uploads, profiles and wiki/context follow the active binding; logs, tasks and ledgers stay in the state root";
    box.appendChild(lede);

    var badgeRow = el("div", "pf-set-workspace-status");
    var badge = el("span", "pf-set-workspace-badge", "User data");
    badge.title = "Active data workspace mode — Local workspace routes curated writes to the configured folder; User data keeps them private";
    badgeRow.appendChild(badge);
    var pathLine = el("code", "pf-set-workspace-path", "not loaded");
    pathLine.title = "Active data path — the exact directory this app is currently writing curated data to";
    badgeRow.appendChild(pathLine);
    box.appendChild(badgeRow);

    var configLine = el("p", "pf-set-workspace-config", "");
    configLine.title = "Workspace binding file — the local mode and path written atomically with mode 0600";
    box.appendChild(configLine);

    var controls = el("div", "pf-set-workspace-controls");
    var input = el("input", "pf-set-workspace-input");
    input.type = "text";
    input.placeholder = "/absolute/path/to/workspace";
    input.title = "Workspace path — absolute, writable directory containing .peerforge-workspace.json";
    input.setAttribute("aria-label", "Workspace path");
    controls.appendChild(input);
    var openButton = el("button", "pf-set-workspace-open", "Open workspace…");
    openButton.type = "button";
    openButton.title = "Open workspace… — validate the path and atomically save workspace.json";
    controls.appendChild(openButton);
    var userButton = el("button", "pf-set-workspace-user", "Switch to user data");
    userButton.type = "button";
    userButton.title = "Switch to user data — clear workspace mode in workspace.json without touching the corpus";
    controls.appendChild(userButton);
    box.appendChild(controls);

    var notice = el("p", "pf-set-workspace-notice", "");
    notice.hidden = true;
    notice.title = "Workspace result — what the API answered, including any refusal naming the path";
    box.appendChild(notice);

    function showNotice(kind, text) {
      notice.hidden = false;
      notice.className = "pf-set-workspace-notice " + (kind || "info");
      notice.textContent = text;
    }

    function paint(reply) {
      var data = (reply && reply.payload) || reply || {};
      var mode = data.mode || "user";
      if (mode === "design") {
        badge.textContent = "Local workspace";
        badge.className = "pf-set-workspace-badge pf-set-workspace-badge-design";
      } else if (mode === "error") {
        badge.textContent = "Workspace error";
        badge.className = "pf-set-workspace-badge pf-set-workspace-badge-error";
      } else {
        badge.textContent = "User data";
        badge.className = "pf-set-workspace-badge";
      }
      pathLine.textContent = data.active_path || data.design_workspace || "not set";
      configLine.textContent = data.config_path ? ("Config: " + data.config_path) : "";
      if (data.error) {
        showNotice("error", data.error);
      } else if (data.mode === "design") {
        showNotice("ok", "Local workspace active: curated writes go to " + (data.design_workspace || data.active_path || ""));
      } else {
        showNotice("info", "User data active: curated writes stay in your private user data root.");
      }
    }

    function readError(error) {
      return (error && error.body && error.body.reason) ||
        (error && error.message ? error.message : String(error));
    }

    function reload() {
      if (typeof opts.getJSON !== "function") { return; }
      opts.getJSON(WORKSPACE_ROUTE).then(paint).catch(function (error) {
        showNotice("error", "Cannot read the workspace binding: " + readError(error));
      });
    }

    openButton.addEventListener("click", function () {
      var requested = String(input.value || "").trim();
      if (!requested) {
        showNotice("error", "Enter an absolute path to a workspace folder before opening a workspace.");
        return;
      }
      if (typeof opts.postJSON !== "function") {
        showNotice("error", "This console cannot save workspace settings.");
        return;
      }
      openButton.disabled = true;
      opts.postJSON(WORKSPACE_OPEN, { path: requested }).then(function (reply) {
        paint(reply);
        openButton.disabled = false;
        notify("Local workspace saved.", "ok");
      }).catch(function (error) {
        openButton.disabled = false;
        showNotice("error", "Workspace refused: " + readError(error));
      });
    });

    userButton.addEventListener("click", function () {
      if (typeof opts.postJSON !== "function") {
        showNotice("error", "This console cannot save workspace settings.");
        return;
      }
      userButton.disabled = true;
      opts.postJSON(WORKSPACE_USE_USER, {}).then(function (reply) {
        paint(reply);
        userButton.disabled = false;
        notify("Switched to user data; the design corpus is untouched.", "ok");
      }).catch(function (error) {
        userButton.disabled = false;
        showNotice("error", "Switch refused: " + readError(error));
      });
    });

    if (initial !== undefined && initial !== null) {
      paint(initial);
    } else {
      reload();
    }
    return box;
  }

  function render(root, payload, providerStatus, options) {
    var opts = options || {};
    var map = global.AdvergeSettingsMap;
    root.textContent = "";
    root.classList.add("pf-set-page");
    if (!map) {
      root.appendChild(el("p", "pf-set-error",
        "settings-map.js did not load, so the arrangement of this page is unknown. Nothing is shown rather than a guessed layout."));
      return false;
    }
    var data = payload || {};
    var values = data.values || {};
    var keys = leafKeys(values);

    /* One title per page. The hub strip names the destination ("Settings") and
     * the panel header names the surface ("Configuration"); a third heading here
     * repeated the destination at the same size as the panel title, which reads
     * as a mistake. The lede stays — it explains what the page is for — and the
     * sections below carry their own labels. */
    var head = el("header", "pf-set-head");
    head.appendChild(el("p", "pf-set-lede",
      "Every setting, grouped by what it governs. A few sit on each section; the rest are under Advanced."));
    if (data.editable !== true) {
      var banner = el("p", "pf-set-banner",
        "Read-only: the settings below are the values in " + (data.path || "adverge/config.json") +
        " — there is no validated writer for a key: no schema check, no receipt, no rollback. Provider records are the exception and have all three.");
      banner.title = "Keys are read-only: no schema check, receipt or rollback path here; provider records have all three.";
      head.appendChild(banner);
    }
    root.appendChild(head);

    /* P3: the one-screen Connections page is a static page, not a sixth
     * destination. Link it from the surface that owns providers and routing. */
    var connections = el("a", "pf-set-connections", "Connections →");
    connections.href = "/connections.html";
    connections.title = "Connections — point another agent at this console: one model, one copyable command per harness";
    head.appendChild(connections);
    root.appendChild(workspacePanel(opts.workspaceStatus, {
      getJSON: opts.getJSON,
      postJSON: opts.postJSON
    }));

    var tabNodes = [];
    var sectionNodes = [];
    var hashSection = (typeof global.location === "object" && global.location.hash)
      ? String(global.location.hash).replace(/^#/, "") : "";
    var DATA_CLEAN_ID = "data-clean";
    var activeId = (hashSection === DATA_CLEAN_ID)
      ? DATA_CLEAN_ID
      : (hashSection && map.sectionById(hashSection)) ? hashSection : map.SECTIONS[0].id;

    /* PART 328: the section index becomes a tab list. All five panels stay in
     * the DOM — a check that counts the composition must keep counting five —
     * and exactly one is visible. The active tab is state, not a hash: the shell
     * owns the hash for destinations, and a second writer on it is how deep
     * links start opening the wrong panel. */
    function activate(id) {
      activeId = id;
      tabNodes.forEach(function (node) {
        var on = node.dataset.section === id;
        node.setAttribute("aria-selected", on ? "true" : "false");
        node.setAttribute("tabindex", on ? "0" : "-1");
        node.classList.toggle("pf-set-tab-active", on);
      });
      sectionNodes.forEach(function (entry) {
        entry.node.hidden = entry.id !== id;
        entry.node.setAttribute("aria-hidden", entry.id === id ? "false" : "true");
      });
    }

    var tabs = el("div", "pf-set-tabs");
    tabs.setAttribute("role", "tablist");
    tabs.setAttribute("aria-label", "Settings sections");
    map.SECTIONS.forEach(function (section) {
      var rows = map.rowsFor(section.id, keys);
      var tab = el("button", "pf-set-tab");
      tab.type = "button";
      tab.id = "pf-set-tab-" + section.id;
      tab.dataset.section = section.id;
      tab.setAttribute("role", "tab");
      tab.setAttribute("aria-controls", "pf-set-" + section.id);
      tab.setAttribute("tabindex", section.id === activeId ? "0" : "-1");
      tab.title = section.title + " — " + section.lede;
      tab.appendChild(el("span", "pf-set-tab-label", section.title));
      tab.appendChild(el("span", "pf-set-tab-count",
        rows.primary.length + (rows.advanced.length ? " + " + rows.advanced.length : "")));
      tab.addEventListener("click", function () { activate(section.id); });
      tabs.appendChild(tab);
      tabNodes.push(tab);
    });
    tabs.addEventListener("keydown", function (event) {
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      var index = tabNodes.indexOf(event.target);
      if (index < 0 || !tabNodes.length) return;
      var next = -1;
      if (event.key === "ArrowRight" || event.key === "ArrowDown") {
        next = (index + 1) % tabNodes.length;
      } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
        next = (index - 1 + tabNodes.length) % tabNodes.length;
      } else if (event.key === "Home") {
        next = 0;
      } else if (event.key === "End") {
        next = tabNodes.length - 1;
      }
      if (next < 0) return;
      event.preventDefault();
      var target = tabNodes[next];
      activate(target.dataset.section);
      if (target.focus) { target.focus(); }
    });
    root.appendChild(tabs);

    var search = el("input", "pf-set-search");
    search.type = "search";
    search.placeholder = "filter settings by key or label…";
    search.setAttribute("aria-label", "Filter settings by key or label");
    search.title = "Filter settings — matches the key and the label; hidden rows are filtered, never removed from the file";
    root.appendChild(search);

    map.SECTIONS.forEach(function (section) {
      var rows = map.rowsFor(section.id, keys);
      var block = el("section", "pf-set-section");
      block.id = "pf-set-" + section.id;
      block.setAttribute("role", "tabpanel");
      block.setAttribute("aria-labelledby", "pf-set-tab-" + section.id);
      block.hidden = section.id !== activeId;
      sectionNodes.push({ id: section.id, node: block });

      var heading = el("h2", "pf-set-section-title", section.title);
      heading.title = section.title + " — " + section.lede;
      block.appendChild(heading);
      block.appendChild(el("p", "pf-set-section-lede", section.lede));

      /* OPEN_GAPS §21.1 / AG5: the Agents section owns its own 3-pane editor.
       * It is a plan surface, not a list of configuration keys, so the generic
       * rows and Advanced disclosure below do not apply. */
      if (section.live === "agents") {
        var planHost = el("div", "pf-agent-plan-mount");
        block.appendChild(planHost);
        if (global.AdvergeAgentPlanPanel && typeof global.AdvergeAgentPlanPanel.mount === "function") {
          var requestedMode = "";
          var search = (typeof global.location === "object" && global.location &&
                        typeof global.location.search === "string") ? global.location.search : "";
          if (search && typeof global.URLSearchParams === "function") {
            try { requestedMode = new global.URLSearchParams(search).get("mode") || ""; }
            catch (error) { requestedMode = ""; }
          }
          global.AdvergeAgentPlanPanel.mount(planHost, {
            getJSON: opts.getJSON,
            postJSON: opts.postJSON,
            initialMode: requestedMode
          });
        } else {
          block.appendChild(el("p", "pf-set-error",
            "agent-plan-panel.js did not load; the plan editor is unavailable."));
        }
        root.appendChild(block);
        return;
      }

      if (section.live === "providers" && providerStatus) {
        /* PART 327: three hosts, three paints. A write repaints the table *and*
         * the records table from the reply's recomputed status, so the binding
         * column cannot keep a stale "unbound" after the form wrote the record. */
        var tableHost = el("div", "pf-prov-table-host");
        var recordsHost = el("div", "pf-rec-host");
        var routesHost = el("div", "pf-routes-host");
        var agentsHost = el("div", "pf-agents-host");
        function paintProviders(status) {
          tableHost.textContent = "";
          tableHost.appendChild(providersTable(status));
          recordsHost.textContent = "";
          recordsHost.appendChild(recordsTable(status, {
            postJSON: opts.postJSON,
            reloadStatus: opts.reloadStatus,
            onStatus: paintProviders
          }));
        }
        function paintAgents(status) {
          agentsHost.textContent = "";
          agentsHost.appendChild(agentsBlock(status, {
            postJSON: opts.postJSON,
            onAgents: paintAgents
          }));
        }
        paintProviders(providerStatus);
        block.appendChild(tableHost);
        block.appendChild(localEnginesPanel());
        block.appendChild(recordsHost);
        block.appendChild(routesHost);
        routesHost.appendChild(routesPanel({ postJSON: opts.postJSON }));
        block.appendChild(providerForm({
          postJSON: opts.postJSON,
          onStatus: paintProviders,
          reloadStatus: opts.reloadStatus
        }).node);
        if (opts.agentsStatus) {
          paintAgents(opts.agentsStatus);
          block.appendChild(agentsHost);
        }
      }

      if (!rows.primary.length) {
        block.appendChild(el("p", "pf-set-empty",
          "No everyday setting in this section. Open Advanced; the rows there are still real settings."));
      }
      rows.primary.forEach(function (entry) { block.appendChild(row(entry, values)); });

      if (rows.advanced.length) {
        var details = el("details", "pf-set-advanced");
        var summary = el("summary", "pf-set-advanced-summary",
                         "Advanced — " + rows.advanced.length + " more " +
                         plural(rows.advanced.length, "setting", "settings"));
        summary.title = "Advanced — rarely changed settings for " + section.title.toLowerCase() +
                        "; open when a default is genuinely wrong for your machine or task";
        details.appendChild(summary);
        rows.advanced.forEach(function (entry) { details.appendChild(row(entry, values)); });
        block.appendChild(details);
      }
      root.appendChild(block);
    });

    if (global.PFDataClean && typeof global.PFDataClean.mount === "function") {
      var cleanTab = el("button", "pf-set-tab");
      cleanTab.type = "button";
      cleanTab.id = "pf-set-tab-data-clean";
      cleanTab.dataset.section = DATA_CLEAN_ID;
      cleanTab.setAttribute("role", "tab");
      cleanTab.setAttribute("aria-controls", "pf-set-data-clean");
      cleanTab.setAttribute("tabindex", activeId === DATA_CLEAN_ID ? "0" : "-1");
      cleanTab.title = "Data clean — delete runs, exports, caches and generated data with 30-day recovery";
      cleanTab.appendChild(el("span", "pf-set-tab-label", "Data clean"));
      cleanTab.appendChild(el("span", "pf-set-tab-count", "delete"));
      cleanTab.addEventListener("click", function () { activate(DATA_CLEAN_ID); });
      tabs.appendChild(cleanTab);
      tabNodes.push(cleanTab);

      var cleanBlock = el("section", "pf-set-section");
      cleanBlock.id = "pf-set-data-clean";
      cleanBlock.setAttribute("role", "tabpanel");
      cleanBlock.setAttribute("aria-labelledby", "pf-set-tab-data-clean");
      cleanBlock.hidden = activeId !== DATA_CLEAN_ID;
      cleanBlock.appendChild(el("h2", "pf-set-section-title", "Data clean"));
      cleanBlock.appendChild(el("p", "pf-set-section-lede",
        "Delete failed runs, caches, exports and generated data. Every deletion asks for confirmation; trash keeps items 30 days."));
      var cleanHost = el("div", "pf-data-clean-host");
      cleanBlock.appendChild(cleanHost);
      root.appendChild(cleanBlock);
      sectionNodes.push({ id: DATA_CLEAN_ID, node: cleanBlock });
      global.PFDataClean.mount(cleanHost, {
        apiBase: "/api/v3/data-clean",
        get: function (url) {
          return opts.getJSON(url).then(function (body) {
            var value = (body && body.payload) || body || {};
            if (value.status && value.status >= 400) {
              throw new Error(value.error || ("HTTP " + value.status));
            }
            return value;
          });
        },
        post: function (url, payload) {
          if (typeof opts.postJSON !== "function") {
            return Promise.reject(new Error("This console cannot delete data."));
          }
          return opts.postJSON(url, payload).then(function (body) {
            var value = (body && body.payload) || body || {};
            if (value.status && value.status >= 400) {
              throw new Error(value.error || ("HTTP " + value.status));
            }
            return value;
          });
        }
      });
    }

    activate(activeId);
    function activateFromHash() {
      var next = String((global.location && global.location.hash) || "").replace(/^#/, "");
      if (next === DATA_CLEAN_ID && tabNodes.some(function (node) {
        return node.dataset && node.dataset.section === DATA_CLEAN_ID;
      })) { activate(next); return; }
      if (next && map.sectionById(next)) { activate(next); }
    }
    if (sectionHashHandler && typeof global.removeEventListener === "function") {
      global.removeEventListener("hashchange", sectionHashHandler);
    }
    sectionHashHandler = activateFromHash;
    if (typeof global.addEventListener === "function") {
      global.addEventListener("hashchange", sectionHashHandler);
    }

    if (typeof search.addEventListener === "function") {
      search.addEventListener("input", function (event) {
        var needle = String((event && event.target && event.target.value) || "").toLowerCase();
        var searching = Boolean(needle);
        /* A search is a question about the whole file, so it overrides the tab
         * rule while a needle is present; clearing it restores the active tab
         * rather than leaving six sections expanded. */
        sectionNodes.forEach(function (entry) {
          entry.node.hidden = searching ? false : entry.id !== activeId;
        });
        collectRows(root).forEach(function (node) {
          var key = String(node.dataset.key || "").toLowerCase();
          var text = String(node.textContent || "").toLowerCase();
          node.hidden = searching && key.indexOf(needle) === -1 && text.indexOf(needle) === -1;
        });
      });
    }
    return true;
  }

  function collectRows(root) {
    var found = [];
    (function walk(node) {
      if (node && node.dataset && node.dataset.key) { found.push(node); }
      var children = (node && node.children) || [];
      for (var i = 0; i < children.length; i += 1) { walk(children[i]); }
    })(root);
    return found;
  }

  /* The shell mounts into the panel `<section>`, which already carries its own
   * heading. This module therefore renders into the section's body slot and
   * leaves the heading alone: clearing the section deleted the title of every
   * panel that used the registry. */
  function hostFor(node) {
    if (!node) { return null; }
    var body = typeof node.querySelector === "function" ? node.querySelector("[data-role='body']") : null;
    return body || node;
  }

  function fetchJSON(path) {
    if (typeof global.fetch !== "function") {
      return Promise.reject(new Error("no transport"));
    }
    return global.fetch(path, { headers: { Accept: "application/json" } })
      .then(function (response) {
        if (!response.ok) { throw new Error("HTTP " + response.status); }
        return response.json();
      });
  }

  function mount(node, ctx) {
    var host = hostFor(node);
    if (!host) { return function () {}; }
    var transport = (ctx && ctx.getJSON) || fetchJSON;
    var live = true;
    host.textContent = "";
    host.appendChild(el("p", "pf-set-state", "loading"));
    /* The reads are independent; a provider route that fails must not blank the
     * configuration page, so its failure only removes the table. The agents read
     * is a third independent read for the same reason: a registry that cannot
     * load is one sentence on this page, not a blank Settings surface. */
    function readStatus() {
      return transport(PROVIDERS_ROUTE)
        .then(function (payload) { return (payload && payload.payload) || payload || null; });
    }
    var statusRead = readStatus().catch(function () { return null; });
    var agentsRead = transport(AGENTS_ROUTE)
      .then(function (payload) { return (payload && payload.payload) || payload || null; })
      .catch(function () { return null; });
    var workspaceRead = transport(WORKSPACE_ROUTE)
      .then(function (payload) { return (payload && payload.payload) || payload || null; })
      .catch(function () { return null; });
    Promise.all([transport(ROUTE), statusRead, agentsRead, workspaceRead]).then(function (results) {
      if (!live) { return; }
      var data = (results[0] && results[0].payload) || results[0] || {};
      render(host, data, results[1], {
        postJSON: ctx && ctx.postJSON,
        getJSON: transport,
        agentsStatus: results[2],
        workspaceStatus: results[3],
        reloadStatus: readStatus
      });
    }).catch(function (error) {
      if (!live) { return; }
      host.textContent = "";
      host.appendChild(el("p", "pf-set-error",
        "Cannot read the configuration: " + error +
        ". Nothing on this page is a default invented to fill the gap."));
    });
    return function dispose() {
      live = false;
      host.textContent = "";
    };
  }

  var api = {
    ROUTE: ROUTE,
    PROVIDERS_ROUTE: PROVIDERS_ROUTE,
    AGENTS_ROUTE: AGENTS_ROUTE,
    AGENTS_INIT: AGENTS_INIT,
    MATRIX_ASSIGN: MATRIX_ASSIGN,
    WORKSPACE_ROUTE: WORKSPACE_ROUTE,
    WORKSPACE_OPEN: WORKSPACE_OPEN,
    WORKSPACE_USE_USER: WORKSPACE_USE_USER,
    workspacePanel: workspacePanel,
    mount: mount,
    providersTable: providersTable,
    providerForm: providerForm,
    recordsTable: recordsTable,
    routesPanel: routesPanel,
    agentsBlock: agentsBlock,
    ledgerLine: ledgerLine,
    RECORD_ROUTE: RECORD_ROUTE,
    ROUTE_REVERT: ROUTE_REVERT,
    hostFor: hostFor,
    render: render,
    leafKeys: leafKeys,
    valueText: valueText,
    readPath: readPath,
    collectRows: collectRows
  };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
  global.AdvergeSettingsPage = api;
  if (global.AdvergePanelModules && typeof global.AdvergePanelModules.register === "function") {
    global.AdvergePanelModules.register("settings", mount);
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
