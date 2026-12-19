/* PeerForge Adverge — the Agents page inside Settings (OPEN_GAPS §21.1 / AG5).
 *
 * One mode's plan is edited here and nowhere else. The composer keeps a compact
 * summary and links to this page; it does not duplicate the editor. A draft is
 * local: only Save posts `/api/v3/agent-plan`, so a one-run override in the
 * composer can never silently rewrite the saved mode default.
 *
 * Three panes in the console's existing grammar:
 *   left   modes, roster count, schedulability
 *   centre pool, min/max, preferred, ordered fallback, sequence, role slots
 *   right  the exact preview, warnings, Save and Reset
 */
(function (global) {
  "use strict";

  var ROUTE = "/api/v3/agent-plan";

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) { node.className = cls; }
    if (text !== undefined) { node.textContent = text; }
    return node;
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

  function payloadOf(reply) {
    if (!reply) { return null; }
    return reply.payload || reply;
  }

  function label(mode) {
    return String(mode || "").replace(/^swarm_/, "").replace(/_/g, " ");
  }

  function rosterOrder(names, roster) {
    var wanted = {};
    (names || []).forEach(function (name) { wanted[name] = true; });
    return roster.filter(function (row) { return wanted[row.id]; })
      .map(function (row) { return row.id; });
  }

  function schedulable(roster, name) {
    for (var i = 0; i < roster.length; i += 1) {
      if (roster[i].id === name) { return roster[i].schedulable === true; }
    }
    return false;
  }

  /* A local, deterministic preview. It mirrors the resolver's contract: roster
   * order for phase modes, sequence order for a chain, one chosen agent for
   * solo. It is labelled a preview; Save is what writes the plan the next run
   * will read. */
  function preview(state) {
    var mode = state.mode;
    var plan = state.draft;
    var roster = state.data.roster || [];
    var order = roster.map(function (row) { return row.id; });
    // The plan's pool order is the dispatch order. For a saved plan the server
    // resolves it to roster order; for the absent default it is the engine's
    // eligible order, which the preview must not renumber.
    var pool = (plan.pool || []).filter(function (name) { return order.indexOf(name) >= 0; });
    var warnings = [];
    pool.forEach(function (name) {
      if (!schedulable(roster, name)) {
        warnings.push(name + " is disabled or unavailable");
      }
    });
    var runnable = pool.filter(function (name) { return schedulable(roster, name); });
    var selected = [];
    if (mode === "swarm_sequential") {
      selected = (plan.sequence || []).filter(function (name) {
        return runnable.indexOf(name) >= 0;
      });
    } else if (mode === "swarm_solo") {
      var chosen = plan.preferred_agent;
      if (!chosen || runnable.indexOf(chosen) < 0) {
        chosen = (plan.fallback || []).filter(function (name) {
          return runnable.indexOf(name) >= 0;
        })[0] || runnable[0] || "";
      }
      if (chosen) { selected = [chosen]; }
    } else {
      // This editor persists the pool; the engine dispatches that exact set.
      // Show the whole eligible pool, never a min_agents-sized fragment.
      selected = runnable.slice();
    }
    if (mode !== "swarm_sequential") {
      selected = pool.filter(function (name) { return selected.indexOf(name) >= 0; });
    }
    var roles = {};
    Object.keys(plan.roles || {}).forEach(function (role) {
      var agent = plan.roles[role];
      if (selected.indexOf(agent) >= 0) { roles[role] = agent; }
      else { warnings.push("role " + role + " names " + agent + " outside the selection"); }
    });
    var fallback = (plan.fallback || []).filter(function (name) {
      return name !== selected[0] && runnable.indexOf(name) >= 0;
    });
    if (plan.min_agents > pool.length) {
      warnings.push("min_agents " + plan.min_agents + " exceeds the pool of " + pool.length);
    }
    return { pool: pool, selected: selected, fallback: fallback, roles: roles,
             warnings: warnings };
  }

  function draftFrom(plan) {
    return {
      pool: (plan.pool || []).slice(),
      min_agents: Number(plan.min_agents) || 1,
      preferred_agent: plan.preferred_agent || "",
      fallback: (plan.fallback_agents || []).slice(),
      sequence: (plan.sequence || []).slice(),
      roles: Object.assign({}, plan.roles || {})
    };
  }

  function move(list, index, delta) {
    var target = index + delta;
    if (target < 0 || target >= list.length) { return; }
    var item = list[index];
    list.splice(index, 1);
    list.splice(target, 0, item);
  }

  function mount(host, options) {
    var opts = options || {};
    var state = {
      data: null, mode: "", draft: null, dirty: false, busy: false,
      notice: "", noticeTone: "muted", live: true
    };
    var getJSON = opts.getJSON || fetchJSON;
    var postJSON = opts.postJSON;

    function notify(text, tone) {
      state.notice = text || "";
      state.noticeTone = tone || "muted";
      render();
    }

    function currentPlan() {
      var modes = (state.data && state.data.modes) || [];
      for (var i = 0; i < modes.length; i += 1) {
        if (modes[i].mode === state.mode) { return modes[i]; }
      }
      return null;
    }

    function selectMode(mode) {
      var modes = (state.data && state.data.modes) || [];
      var found = null;
      modes.forEach(function (row) { if (row.mode === mode) { found = row; } });
      if (!found) { return; }
      state.mode = mode;
      state.draft = draftFrom(found);
      state.dirty = false;
      state.notice = "";
      render();
    }

    function renderLeft() {
      var left = el("div", "pf-agent-plan-col pf-agent-plan-modes");
      left.appendChild(el("h3", "pf-set-section-title", "Modes"));
      var roster = state.data.roster || [];
      var available = roster.filter(function (row) { return row.schedulable; }).length;
      left.appendChild(el("p", "pf-set-section-lede",
        roster.length + " in the roster · " + available + " schedulable"));
      (state.data.modes || []).forEach(function (plan) {
        var button = el("button", "pf-agent-plan-mode" +
          (plan.mode === state.mode ? " pf-agent-plan-mode-active" : ""));
        button.type = "button";
        button.title = "Edit " + label(plan.mode) + "'s plan";
        button.appendChild(el("span", "pf-agent-plan-mode-name", label(plan.mode)));
        button.appendChild(el("span", "pf-badge pf-badge-muted",
          (plan.selected || []).length + " selected"));
        if (plan.source === "engine-default") {
          button.appendChild(el("span", "pf-badge", "whole roster"));
        }
        button.addEventListener("click", function () { selectMode(plan.mode); });
        left.appendChild(button);
      });
      return left;
    }

    function poolEditor() {
      var wrap = el("fieldset", "pf-agent-plan-fieldset");
      wrap.appendChild(el("legend", null, "Pool"));
      var roster = state.data.roster || [];
      roster.forEach(function (row) {
        var line = el("label", "pf-agent-plan-choice");
        var box = el("input");
        box.type = "checkbox";
        box.checked = state.draft.pool.indexOf(row.id) >= 0;
        box.disabled = !row.schedulable;
        box.setAttribute("aria-label", "Pool: " + row.id +
          (row.schedulable ? "" : " (disabled: " + row.status + ")"));
        box.addEventListener("change", function () {
          var at = state.draft.pool.indexOf(row.id);
          if (box.checked && at < 0) { state.draft.pool.push(row.id); }
          if (!box.checked && at >= 0) { state.draft.pool.splice(at, 1); }
          state.draft.pool = rosterOrder(state.draft.pool, roster);
          state.dirty = true;
          render();
        });
        line.appendChild(box);
        line.appendChild(el("span", null, row.id));
        line.appendChild(el("span", row.schedulable ? "pf-prov-on" : "pf-prov-off",
          row.schedulable ? "available" : row.status));
        wrap.appendChild(line);
      });
      return wrap;
    }

    function minEditor() {
      var row = el("label", "pf-ask-row");
      row.appendChild(el("span", null, "Minimum agents"));
      var input = el("input");
      input.type = "number";
      input.min = "1";
      input.max = String(state.draft.pool.length || 1);
      input.value = String(state.draft.min_agents);
      input.title = "Minimum selected agents; invalid values are refused before dispatch";
      input.addEventListener("change", function () {
        state.draft.min_agents = Math.max(1, Number(input.value) || 1);
        state.dirty = true;
        render();
      });
      row.appendChild(input);
      return row;
    }

    function preferredEditor() {
      var row = el("label", "pf-ask-row");
      row.appendChild(el("span", null, "Preferred (solo)"));
      var select = el("select");
      select.title = "Solo tries this agent first; on a hard failure it tries the ordered fallback";
      var blank = el("option", null, "— none —");
      blank.value = "";
      select.appendChild(blank);
      state.draft.pool.forEach(function (name) {
        var option = el("option", null, name);
        option.value = name;
        option.selected = state.draft.preferred_agent === name;
        select.appendChild(option);
      });
      select.addEventListener("change", function () {
        state.draft.preferred_agent = select.value;
        state.dirty = true;
        render();
      });
      row.appendChild(select);
      return row;
    }

    function orderedEditor(field, title, hint) {
      var wrap = el("fieldset", "pf-agent-plan-fieldset");
      wrap.appendChild(el("legend", null, title));
      wrap.appendChild(el("p", "pf-hint", hint));
      var list = state.draft[field] || [];
      list.forEach(function (name, index) {
        var row = el("div", "pf-ask-plan-choice");
        row.appendChild(el("span", "pf-badge", (index + 1) + " · " + name));
        var up = el("button", "pf-set-button", "↑");
        up.type = "button";
        up.title = "Move " + name + " earlier";
        up.disabled = index === 0;
        up.addEventListener("click", function () { move(list, index, -1); state.dirty = true; render(); });
        var down = el("button", "pf-set-button", "↓");
        down.type = "button";
        down.title = "Move " + name + " later";
        down.disabled = index === list.length - 1;
        down.addEventListener("click", function () { move(list, index, 1); state.dirty = true; render(); });
        var remove = el("button", "pf-set-button", "×");
        remove.type = "button";
        remove.title = "Remove " + name + " from this list";
        remove.addEventListener("click", function () {
          list.splice(index, 1);
          if (field === "sequence") { state.draft.sequence = list; }
          if (field === "fallback") { state.draft.fallback = list; }
          state.dirty = true;
          render();
        });
        row.appendChild(up);
        row.appendChild(down);
        row.appendChild(remove);
        wrap.appendChild(row);
      });
      var addRow = el("div", "pf-ask-row");
      var select = el("select");
      var add = el("button", "pf-set-button", "Add");
      add.type = "button";
      var candidates = rosterOrder(state.draft.pool, state.data.roster || []).filter(function (name) {
        return list.indexOf(name) < 0 && schedulable(state.data.roster || [], name) &&
          (field !== "fallback" || name !== state.draft.preferred_agent);
      });
      candidates.forEach(function (name) {
        var option = el("option", null, name);
        option.value = name;
        select.appendChild(option);
      });
      add.disabled = candidates.length === 0;
      add.addEventListener("click", function () {
        if (!select.value) { return; }
        list.push(select.value);
        if (field === "sequence") { state.draft.sequence = list; }
        if (field === "fallback") { state.draft.fallback = list; }
        state.draft.roles = state.draft.roles || {};
        state.dirty = true;
        render();
      });
      addRow.appendChild(select);
      addRow.appendChild(add);
      wrap.appendChild(addRow);
      return wrap;
    }

    function rolesEditor() {
      var roles = Object.keys(state.draft.roles || {});
      if (!roles.length) { return null; }
      var wrap = el("fieldset", "pf-agent-plan-fieldset");
      wrap.appendChild(el("legend", null, "Role slots"));
      var pv = preview(state);
      roles.forEach(function (role) {
        var row = el("label", "pf-ask-row");
        row.appendChild(el("span", null, role));
        var select = el("select");
        pv.selected.forEach(function (name) {
          var option = el("option", null, name);
          option.value = name;
          option.selected = state.draft.roles[role] === name;
          select.appendChild(option);
        });
        select.addEventListener("change", function () {
          state.draft.roles[role] = select.value;
          state.dirty = true;
          render();
        });
        row.appendChild(select);
        wrap.appendChild(row);
      });
      return wrap;
    }

    function renderCenter() {
      var centre = el("div", "pf-agent-plan-col pf-agent-plan-editor");
      centre.appendChild(el("h3", "pf-set-section-title", "Plan · " + label(state.mode)));
      centre.appendChild(el("p", "pf-hint",
        "A draft is local. Nothing here is written until Save."));
      centre.appendChild(poolEditor());
      centre.appendChild(minEditor());
      centre.appendChild(preferredEditor());
      var solo = state.mode === "swarm_solo";
      centre.appendChild(orderedEditor("fallback", "Fallback order",
        solo ? "Tried in order after the preferred agent fails or times out."
             : "Saved for solo failover; other modes select from the pool."));
      if (state.mode === "swarm_sequential") {
        centre.appendChild(orderedEditor("sequence", "Sequence",
          "At least two harnesses, in the exact order the chain runs them."));
      }
      var roles = rolesEditor();
      if (roles) { centre.appendChild(roles); }
      return centre;
    }

  function renderLastRun() {
    var box = el("div", "pf-agent-plan-last");
    box.appendChild(el("h3", "pf-set-section-title", "Last run"));
    var run = state.data && state.data.last_run;
    if (!run) {
      box.appendChild(el("p", "pf-set-section-lede", "No run recorded."));
      return box;
    }
    box.appendChild(el("p", "pf-hint",
      (run.task_id || "unknown task") + " · " + (run.mode || "mode not recorded") +
      " · " + (run.status || "status not recorded")));
    if (!run.plan_available || !run.planned) {
      box.appendChild(el("p", "pf-hint",
        "The last run recorded no frozen plan; planned agents are not shown."));
    } else {
      box.appendChild(el("p", "pf-hint", "Planned: " +
        ((run.planned.selected || []).join(" → ") || "none")));
      if ((run.planned.fallback || []).length) {
        box.appendChild(el("p", "pf-hint", "Planned fallback: " +
          run.planned.fallback.join(" → ")));
      }
    }
    var attempts = (run.actual && run.actual.attempts) || [];
    if (attempts.length) {
      box.appendChild(el("p", "pf-hint", "Actual attempts: " + attempts.map(function (row) {
        return row.agent + " → " + row.outcome;
      }).join(" · ")));
    } else {
      box.appendChild(el("p", "pf-hint", "No agent attempts were recorded."));
    }
    if (run.plan_available && run.match) {
      if (run.match.identical) {
        box.appendChild(el("p", "pf-hint", "Actual attempts match the frozen plan."));
      } else {
        var bits = [];
        if ((run.match.missing || []).length) {
          bits.push("not attempted: " + run.match.missing.join(", "));
        }
        if ((run.match.extra || []).length) {
          bits.push("unplanned: " + run.match.extra.join(", "));
        }
        box.appendChild(el("p", "pf-hint", "Differs from the frozen plan" +
          (bits.length ? ": " + bits.join("; ") : ".")));
      }
    }
    return box;
  }

    function renderRight() {
      var right = el("div", "pf-agent-plan-col pf-agent-plan-effective");
      right.appendChild(el("h3", "pf-set-section-title", "Effective plan"));
      var pv = preview(state);
      var summary = pv.selected.length
        ? pv.selected.join(" → ")
        : "No eligible agent selected";
      right.appendChild(el("p", "pf-agent-plan-preview", summary));
      right.appendChild(el("p", "pf-hint",
        pv.selected.length + " " + (pv.selected.length === 1 ? "agent" : "agents") +
        " · " +
        (currentPlan() && currentPlan().source === "engine-default"
          ? "engine default (no saved plan)" : "saved default")));
      if (pv.warnings.length) {
        var warnings = el("div", "pf-agent-plan-warnings");
        warnings.appendChild(el("p", "pf-set-section-lede", "Warnings"));
        pv.warnings.forEach(function (text) {
          warnings.appendChild(el("p", "pf-hint", text));
        });
        right.appendChild(warnings);
      }
      if (pv.fallback.length) {
        right.appendChild(el("p", "pf-hint", "Fallback: " + pv.fallback.join(" → ")));
      }
      if (Object.keys(pv.roles).length) {
        right.appendChild(el("p", "pf-hint", "Roles: " + Object.keys(pv.roles).map(function (role) {
          return role + "=" + pv.roles[role];
        }).join(" · ")));
      }
      var actions = el("div", "pf-ask-row");
      var save = el("button", "pf-set-button", "Save as mode default");
      save.type = "button";
      save.disabled = state.busy || !postJSON;
      save.title = "Write this mode's plan once; a per-run override elsewhere is not persisted";
      save.addEventListener("click", function () {
        if (state.busy || !postJSON) { return; }
        state.busy = true;
        render();
        var body = {
          mode: state.mode,
          pool: state.draft.pool,
          min_agents: state.draft.min_agents,
          preferred_agent: state.draft.preferred_agent || null,
          fallback: state.draft.fallback,
          sequence: state.mode === "swarm_sequential" ? state.draft.sequence : null,
          roles: state.draft.roles
        };
        postJSON(ROUTE, body).then(function (reply) {
          var payload = payloadOf(reply);
          state.busy = false;
          if (payload && payload.plan) {
            (state.data.modes || []).forEach(function (row, index) {
              if (row.mode === payload.plan.mode) { state.data.modes[index] = payload.plan; }
            });
            state.draft = draftFrom(payload.plan);
          }
          state.dirty = false;
          notify("Saved " + label(state.mode) + " as the mode default", "ok");
        }).catch(function (error) {
          state.busy = false;
          notify("Not saved: " + error, "error");
        });
      });
      var reset = el("button", "pf-set-button", "Reset");
      reset.type = "button";
      reset.disabled = state.busy || !postJSON;
      reset.title = "Remove the saved plan for this mode; the engine default applies until Save";
      reset.addEventListener("click", function () {
        if (state.busy || !postJSON) { return; }
        state.busy = true;
        render();
        postJSON(ROUTE, { mode: state.mode, reset: true }).then(function (reply) {
          var payload = payloadOf(reply);
          state.busy = false;
          if (payload && payload.plan) {
            (state.data.modes || []).forEach(function (row, index) {
              if (row.mode === payload.plan.mode) { state.data.modes[index] = payload.plan; }
            });
            state.draft = draftFrom(payload.plan);
          }
          state.dirty = false;
          notify("Reset " + label(state.mode) + "; unsaved state discarded", "ok");
        }).catch(function (error) {
          state.busy = false;
          notify("Reset refused: " + error, "error");
        });
      });
      actions.appendChild(save);
      actions.appendChild(reset);
      right.appendChild(actions);
      if (state.notice) {
        right.appendChild(el("p", "pf-hint", state.notice));
      }
      right.appendChild(renderLastRun());
      return right;
    }

    function render() {
      if (!state.live) { return; }
      host.textContent = "";
      if (!state.data) {
        host.appendChild(el("p", "pf-set-state", "loading"));
        return;
      }
      var grid = el("div", "pf-agent-plan-grid");
      grid.appendChild(renderLeft());
      grid.appendChild(renderCenter());
      grid.appendChild(renderRight());
      host.appendChild(grid);
    }

    function load() {
      getJSON(ROUTE).then(function (reply) {
        if (!state.live) { return; }
        state.data = payloadOf(reply) || {};
        if (!state.data.roster) { state.data.roster = []; }
        if (!state.data.modes) { state.data.modes = []; }
        if (!state.mode && state.data.modes.length) {
          state.mode = state.data.modes[0].mode;
        }
        var plan = currentPlan();
        state.draft = plan ? draftFrom(plan) : null;
        render();
      }).catch(function (error) {
        if (!state.live) { return; }
        host.textContent = "";
        host.appendChild(el("p", "pf-set-error",
          "Cannot read the agent plan: " + error +
          ". Nothing is shown rather than a guessed plan."));
      });
    }

    host.classList.add("pf-agent-plan-host");
    render();
    load();
    return function dispose() {
      state.live = false;
      host.textContent = "";
    };
  }

  var api = { mount: mount, ROUTE: ROUTE, _preview: preview };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
  global.AdvergeAgentPlanPanel = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
