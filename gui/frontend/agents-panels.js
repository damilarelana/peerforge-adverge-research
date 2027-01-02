/* PeerForge Adverge — the two agent panels (PART 319 §319.3).
 *
 * `agents-view` renders the AGENTS region and the MATRIX editor from two routes;
 * `matrix-config` renders the editor alone. Both are registered with
 * `AdvergePanelModules` and both return a disposer, so the shell can select them
 * as often as it likes without a second fetch or an orphan listener.
 *
 * The renderer is the pure model in `agents-region.js` and `matrix-editor.js`:
 * this file only fetches, decides loading/empty/error, and hands the payload
 * over. No table is built here, which is why the region contract test covers
 * both panels at once.
 *
 * A missing route is not a blank panel: the panel states which route failed and
 * keeps the rest of the page alive. With no API server (a static file server)
 * both panels therefore say so, and the shell still works.
 */
(function (global) {
  "use strict";

  var ROUTES = {
    matrix: "/api/v3/agents/matrix",
    health: "/api/v3/agents/health/axes",
    decision: "/api/v3/membership/decision",
    runs: "/api/v3/runs/status"
  };

  var PANELS = {
    agents: "agents-view",
    matrix: "matrix-config"
  };

  function unwrap(payload) {
    return (payload && payload.payload) || payload || {};
  }

  function transport(context) {
    var ctx = context || {};
    if (typeof ctx.postJSON === "function") { return ctx.postJSON; }
    if (typeof global.fetch === "function") {
      return function (path, body) {
        return global.fetch(path, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body || {})
        }).then(function (response) {
          return response.json();
        });
      };
    }
    return function () {
      return Promise.reject(new Error("no transport"));
    };
  }

  function getTransport(context) {
    var ctx = context || {};
    if (typeof ctx.getJSON === "function") { return ctx.getJSON; }
    if (typeof global.fetch === "function") {
      return function (path) {
        return global.fetch(path, { headers: { Accept: "application/json" } }).then(function (response) {
          if (!response.ok) { throw new Error("HTTP " + response.status); }
          return response.json();
        });
      };
    }
    return function () {
      return Promise.reject(new Error("no transport"));
    };
  }

  /* Recent runs are compact rows from /api/v3/runs/status (`recent` is bounded
   * server-side); `unreadable` is kept alongside so a corrupt result is named
   * rather than silently dropped. */
  function recentRunsModel(payload) {
    var body = unwrap(payload);
    var supported = Array.isArray(body.recent);
    var rows = supported ? body.recent.slice(0, 50).map(function (row) {
      var item = row && typeof row === "object" ? row : {};
      return {
        task_id: String(item.task_id || ""),
        status: String(item.status || ""),
        verdict: String(item.verdict || ""),
        mode: String(item.mode || ""),
        rounds: typeof item.rounds === "number" ? item.rounds : null,
        agent_count: typeof item.agent_count === "number" ? item.agent_count : null,
        cost_usd: typeof item.cost_usd === "number" ? item.cost_usd : null,
        error: String(item.error || "")
      };
    }) : [];
    var unreadable = Array.isArray(body.unreadable) ? body.unreadable.slice(0, 50).map(function (row) {
      return { task_id: String((row && row.task_id) || ""),
               reason: String((row && row.reason) || "unreadable") };
    }) : [];
    return {
      supported: supported,
      rows: rows,
      unreadable: unreadable,
      total: typeof body.runs === "number" ? body.runs : null,
      detail: typeof body.detail === "string" ? body.detail : ""
    };
  }

  function ensureHost(node, selector, cls) {
    if (!node || !global.document) { return null; }
    var host = node.querySelector(selector);
    if (host) { return host; }
    host = global.document.createElement("div");
    host.setAttribute("data-role", selector.replace(/^\[data-role=['"]?|['"]?\]$/g, ""));
    host.className = cls;
    node.appendChild(host);
    return host;
  }

  function clearHost(host) {
    if (!host) { return; }
    while (host.firstChild) { host.removeChild(host.firstChild); }
  }

  function renderRecentRuns(node, payload) {
    if (!global.document) { return null; }
    var host = ensureHost(node, "[data-role='pf-recent-runs']", "pf-recent-runs-host");
    if (!host) { return null; }
    var doc = global.document;
    clearHost(host);
    var model = recentRunsModel(payload);
    var section = doc.createElement("section");
    section.className = "pf-recent-runs";
    section.setAttribute("data-role", "recent-runs-section");
    var title = doc.createElement("h3");
    title.className = "pf-recent-runs-title";
    title.textContent = "Recent runs";
    section.appendChild(title);
    if (!model.supported) {
      var missing = doc.createElement("p");
      missing.className = "pf-state";
      missing.setAttribute("data-state", "unavailable");
      missing.textContent = "Recent runs were not reported by this route.";
      section.appendChild(missing);
      host.appendChild(section);
      return model;
    }
    var meta = doc.createElement("p");
    meta.className = "pf-row-meta";
    meta.textContent = (model.total === null ? "Recent runs" : model.total + " recorded") +
      " · newest first · list capped at 50";
    section.appendChild(meta);
    if (!model.rows.length && !model.unreadable.length) {
      var empty = doc.createElement("p");
      empty.className = "pf-empty";
      empty.setAttribute("data-state", "empty");
      empty.textContent = model.detail || "No runs recorded yet.";
      section.appendChild(empty);
      host.appendChild(section);
      return model;
    }
    var list = doc.createElement("ul");
    list.className = "pf-list pf-recent-runs-list";
    list.setAttribute("aria-label", "Recent runs");
    model.rows.forEach(function (row) {
      var item = doc.createElement("li");
      item.className = "pf-recent-run-row";
      item.setAttribute("data-status", row.status || "unknown");
      var bits = [row.task_id || "(no task id)", row.status || "status unknown"];
      if (row.mode) { bits.push(row.mode); }
      if (row.verdict) { bits.push("verdict " + row.verdict); }
      if (row.rounds !== null) { bits.push(row.rounds + " " + (row.rounds === 1 ? "round" : "rounds")); }
      if (row.cost_usd !== null) { bits.push("$" + row.cost_usd.toFixed(4)); }
      else { bits.push("cost not measured"); }
      item.textContent = bits.join(" · ");
      list.appendChild(item);
    });
    model.unreadable.forEach(function (row) {
      var item = doc.createElement("li");
      item.className = "pf-recent-run-row pf-recent-run-unreadable";
      item.setAttribute("data-state", "unreadable");
      item.textContent = (row.task_id || "(no task id)") + " · unreadable: " + row.reason;
      list.appendChild(item);
    });
    section.appendChild(list);
    host.appendChild(section);
    return model;
  }

  function renderRecentRunsError(node, error) {
    if (!global.document) { return; }
    var host = ensureHost(node, "[data-role='pf-recent-runs']", "pf-recent-runs-host");
    if (!host) { return; }
    var doc = global.document;
    clearHost(host);
    var section = doc.createElement("section");
    section.className = "pf-recent-runs";
    var title = doc.createElement("h3");
    title.className = "pf-recent-runs-title";
    title.textContent = "Recent runs";
    section.appendChild(title);
    var line = doc.createElement("p");
    line.className = "pf-state";
    line.setAttribute("data-state", "error");
    line.textContent = "Recent runs unavailable: " + String((error && error.message) || error);
    section.appendChild(line);
    host.appendChild(section);
  }

  function host(node) {
    if (!global.document || !node) { return null; }
    var body = node.querySelector("[data-role='pf-agents-body']");
    if (body) { return body; }
    var created = global.document.createElement("div");
    created.setAttribute("data-role", "pf-agents-body");
    node.appendChild(created);
    return created;
  }

  function setState(node, state, message) {
    if (!node) { return; }
    var badge = node.querySelector("[data-role='state']");
    if (badge) {
      badge.textContent = state + (message ? ": " + message : "");
      badge.setAttribute("data-state", state);
    }
  }

  function clear(node) {
    var body = node && node.querySelector("[data-role='pf-agents-body']");
    if (!body) { return; }
    while (body.firstChild) { body.removeChild(body.firstChild); }
  }

  function fail(node, label, error) {
    setState(node, "error", label + " — " + String(error));
    if (!global.document || !node) { return; }
    clear(node);
    var line = global.document.createElement("p");
    line.className = "pf-row-meta";
    line.textContent = "Route " + label + " did not answer. The panel stays empty rather " +
      "than showing a zero it invented.";
    host(node).appendChild(line);
  }

  /* A matrix gesture is a request, not a local edit. Before PART 337 the shell
   * passed `function (edit) { return edit; }`, so every select and every
   * on/off button redrew nothing and wrote nothing: the cells looked editable
   * and were inert. This adapter posts the plan the editor produced and
   * refreshes from the server. */
  function applyEdit(post, reload, edit) {
    if (!edit || !edit.endpoint) { return Promise.resolve(null); }
    return Promise.resolve(post(edit.endpoint, edit.body)).then(function (reply) {
      reload();
      notify((edit.label || "Matrix edit") + " — saved.", "ok");
      return reply;
    }).catch(function (error) {
      notify((edit.label || "Matrix edit") + " failed: " +
             (error && error.message ? error.message : String(error)), "alert");
      return null;
    });
  }

  function notify(message, kind) {
    if (global.AdvergeToast && typeof global.AdvergeToast.showToast === "function") {
      global.AdvergeToast.showToast(message, kind || "info");
    }
  }

  function renderAgents(node, matrixPayload, healthPayload, onEdit, onDecision) {
    if (!global.AdvergeAgents) {
      fail(node, "agents-region.js", "model not loaded");
      return false;
    }
    clear(node);
    var matrix = unwrap(matrixPayload);
    var health = unwrap(healthPayload);
    /* AGENTS is a run-scoped region: it lists the cells the workflow expects.
     * The editor below keeps the full roster, so a cell that is not configured
     * is still visible where it can be fixed. */
    var members = (matrix.cells || []).filter(function (cell) { return cell.expected; });
    var merged = Object.assign({}, matrix, { cells: members,
                                            health: health.health || {} });
    global.AdvergeAgents.mount(host(node), global.AdvergeAgents.regionModel(merged),
                               onDecision);
    global.AdvergeAgents.updateBadge(health.health || {});
    global.AdvergeMatrixEditor = global.AdvergeMatrixEditor || null;
    if (global.AdvergeMatrixEditor && global.AdvergeMatrixEditor.mount) {
      global.AdvergeMatrixEditor.mount(host(node), matrix,
                                       matrix.providers || [], onEdit);
    }
    setState(node, "ready", matrix.summary
      ? (matrix.summary.eligible + " of " + matrix.summary.configured + " ready")
      : "");
    return true;
  }

  function renderMatrix(node, matrixPayload, onEdit) {
    if (!global.AdvergeMatrixEditor) {
      fail(node, "matrix-editor.js", "model not loaded");
      return false;
    }
    clear(node);
    var matrix = unwrap(matrixPayload);
    global.AdvergeMatrixEditor.mount(host(node), matrix, matrix.providers || [],
                                     onEdit);
    setState(node, "ready", matrix.mode || "");
    return true;
  }

  /* A pause/abort is a decision about one run. The panel does not carry a task
   * id, so it asks the run route which run is current; with none it says so
   * rather than posting an empty id the membership route would refuse. */
  function decideAction(context, post, reload, action) {
    var get = context && context.getJSON;
    if (typeof get !== "function") {
      notify("No run is selected — start one from Research, then pause or abort it here.", "warn");
      return Promise.resolve(null);
    }
    return Promise.resolve(get("/api/v3/runs/status")).then(function (payload) {
      var data = unwrap(payload);
      /* A decision belongs to a live run. The route returns `last_run` even
       * when it is a completed or failed task, and the old `last_run ||
       * active_run` order offered Pause for a finished run; pressing it wrote a
       * pause decision to that task (measured 2026-11-23). Only an active run
       * can be paused or aborted; a paused/halted run may still be resumed. */
      var run = data.active_run;
      if ((!run || !run.task_id) && (action === "resume" || action === "continue")) {
        var last = data.last_run;
        var resumable = last && ["paused", "halted", "degraded"].indexOf(String(last.status)) >= 0;
        if (resumable) { run = last; }
      }
      if (!run || !run.task_id) {
        throw new Error("No active run — start one from Research first.");
      }
      return post("/api/v3/membership/decision", {
        task_id: run.task_id, action: action
      }).then(function (reply) {
        reload();
        notify("Run " + action + " recorded for " + run.task_id + ".", "ok");
        return reply;
      });
    }).catch(function (error) {
      notify("Decision not recorded: " +
             (error && error.message ? error.message : String(error)), "alert");
      return null;
    });
  }

  function mountAgentsView(node, context) {
    var post = transport(context);
    var get = getTransport(context);
    var live = true;
    var streams = [];
    var mapController = null;
    var activityController = null;
    setState(node, "loading", "");
    clear(node);
    var onEdit = function (edit) { return applyEdit(post, load, edit); };

    function refreshExtras() {
      var mapHost = node.querySelector("[data-role='pf-swarm-map']");
      if (mapHost && global.AdvergeSwarmMap && typeof global.AdvergeSwarmMap.mount === "function") {
        if (!mapController) { mapController = global.AdvergeSwarmMap.mount(mapHost, { getJSON: get }); }
        else if (typeof mapController.refresh === "function") { mapController.refresh(); }
      }
      var activityHost = node.querySelector("[data-role='pf-swarm-activity']");
      if (activityHost && global.AdvergeSwarmActivity && typeof global.AdvergeSwarmActivity.mount === "function") {
        if (!activityController) { activityController = global.AdvergeSwarmActivity.mount(activityHost, { getJSON: get }); }
        else if (typeof activityController.refresh === "function") { activityController.refresh(); }
      }
      Promise.resolve(get(ROUTES.runs)).then(function (payload) {
        if (live) { renderRecentRuns(node, payload); }
      }).catch(function (error) {
        if (live) { renderRecentRunsError(node, error); }
      });
    }

    function load() {
      Promise.all([post(ROUTES.matrix, {}), post(ROUTES.health, {})])
        .then(function (results) {
          if (!live) { return; }
          renderAgents(node, results[0], results[1], onEdit,
                       function (action) {
                         return decideAction(context, post, load, action);
                       });
        })
        .catch(function (error) {
          if (!live) { return; }
          fail(node, ROUTES.matrix, error);
        });
    }

    load();
    refreshExtras();

    /* Health changes are pushed; a panel that only polls is a panel that lies
     * between polls. EventSource is optional so a host without it still works. */
    if (typeof global.EventSource === "function") {
      try {
        var stream = new global.EventSource("/api/v3/events");
        var onHealth = function () { load(); refreshExtras(); };
        stream.addEventListener("health.updated", onHealth);
        stream.addEventListener("membership.quarantined", onHealth);
        streams.push(function () {
          try { stream.removeEventListener("health.updated", onHealth); } catch (error) { void error; }
          try { stream.removeEventListener("membership.quarantined", onHealth); } catch (error) { void error; }
          stream.close();
        });
      } catch (error) {
        void error;
      }
    }

    return function dispose() {
      live = false;
      streams.forEach(function (close) { try { close(); } catch (error) { void error; } });
      if (mapController && typeof mapController.dispose === "function") { mapController.dispose(); }
      if (activityController && typeof activityController.dispose === "function") { activityController.dispose(); }
      clear(node);
      clearHost(node.querySelector("[data-role='pf-recent-runs']"));
      clearHost(node.querySelector("[data-role='pf-swarm-map']"));
      clearHost(node.querySelector("[data-role='pf-swarm-activity']"));
    };
  }

  function mountMatrixConfig(node, context) {
    var post = transport(context);
    var live = true;
    setState(node, "loading", "");
    clear(node);
    var onEdit = function (edit) { return applyEdit(post, load, edit); };

    function load() {
      post(ROUTES.matrix, {})
        .then(function (payload) {
          if (!live) { return; }
          renderMatrix(node, payload, onEdit);
        })
        .catch(function (error) {
          if (!live) { return; }
          fail(node, ROUTES.matrix, error);
        });
    }

    load();
    return function dispose() {
      live = false;
      clear(node);
    };
  }

  function registerAll(registry) {
    var modules = registry || global.AdvergePanelModules;
    if (!modules || typeof modules.register !== "function") {
      return { ok: false, reason: "no_registry" };
    }
    var agents = modules.register(PANELS.agents, mountAgentsView);
    var matrix = modules.register(PANELS.matrix, mountMatrixConfig);
    return { ok: Boolean(agents.ok && matrix.ok), agents: agents, matrix: matrix };
  }

  var api = {
    ROUTES: ROUTES,
    PANELS: PANELS,
    transport: transport,
    getTransport: getTransport,
    recentRunsModel: recentRunsModel,
    renderRecentRuns: renderRecentRuns,
    renderAgents: renderAgents,
    renderMatrix: renderMatrix,
    mountAgentsView: mountAgentsView,
    mountMatrixConfig: mountMatrixConfig,
    registerAll: registerAll
  };

  if (global.AdvergePanelModules) { registerAll(global.AdvergePanelModules); }

  global.AdvergeAgentPanels = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
}(typeof window !== "undefined" ? window : globalThis));
