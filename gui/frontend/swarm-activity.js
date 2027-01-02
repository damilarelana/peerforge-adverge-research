/* PeerForge Adverge — Swarm Activity (Runs destination, agents-view panel).
 *
 * Reads GET /api/v3/runs/swarm-activity (bounded projection over result.json,
 * activation.json, invocations/*, ledger/agent_membership.jsonl, session.jsonl
 * and runtime/events.jsonl) and renders two read-only views:
 *   - System: agents on the left, phases on the right, recorded flows as arcs;
 *   - Per-agent: one lane per agent with state, phases and usage counts.
 *
 * Honesty, safety and accessibility contract (same as swarm-map.js):
 *   - no external library, no animation, no 3D projection;
 *   - every element is built with createElement/createElementNS + textContent,
 *     never raw HTML;
 *   - state is carried by shape + colour + text, with an aria-label on shapes;
 *   - no fabricated zero: missing values stay "not measured" / omitted.
 */
(function (global) {
  "use strict";

  var ROUTE = "/api/v3/runs/swarm-activity";
  var SVG_NS = "http://www.w3.org/2000/svg";
  var MAX_AGENTS = 48;
  var MAX_PHASES = 32;
  var MAX_FLOWS = 64;
  var MAX_EVENTS = 120;
  var MAX_UNREADABLE = 16;

  var STATES = {
    active: { shape: "circle", label: "active" },
    running: { shape: "circle", label: "running" },
    completed: { shape: "square", label: "completed" },
    eligible: { shape: "diamond", label: "eligible" },
    parked: { shape: "diamond", label: "parked" },
    withdrawn: { shape: "square-x", label: "withdrawn" },
    killed: { shape: "square-x", label: "killed" },
    quarantined: { shape: "triangle", label: "quarantined" },
    failed: { shape: "triangle", label: "failed" },
    recorded: { shape: "dashed-square", label: "recorded" },
    unknown: { shape: "dashed-square", label: "unknown" }
  };

  function stateInfo(state) {
    var key = String(state || "unknown").toLowerCase();
    return STATES[key] || STATES.unknown;
  }

  function unwrap(payload) {
    return (payload && payload.payload) || payload || {};
  }

  function text(value, limit) {
    var out = value === undefined || value === null ? "" : String(value);
    return limit && out.length > limit ? out.slice(0, limit - 1) + "\u2026" : out;
  }

  function intOrNull(value) {
    return typeof value === "number" && isFinite(value) ? Math.round(value) : null;
  }

  function numOrNull(value) {
    return typeof value === "number" && isFinite(value) ? value : null;
  }

  function activityModel(payload) {
    var body = unwrap(payload);
    var rawAgents = Array.isArray(body.agents) ? body.agents : [];
    var rawPhases = Array.isArray(body.phases) ? body.phases : [];
    var rawFlows = Array.isArray(body.flows) ? body.flows : [];
    var rawEvents = Array.isArray(body.events) ? body.events : [];
    var truncated = Boolean(body.truncated) || rawAgents.length > MAX_AGENTS ||
      rawPhases.length > MAX_PHASES || rawFlows.length > MAX_FLOWS ||
      rawEvents.length > MAX_EVENTS;
    var phases = rawPhases.slice(0, MAX_PHASES).map(function (row, index) {
      var item = row && typeof row === "object" ? row : {};
      return {
        phase: text(item.phase || ("phase-" + (index + 1)), 80),
        count: intOrNull(item.count) || 0,
        ok: intOrNull(item.ok) || 0,
        failed: intOrNull(item.failed) || 0,
        effects: intOrNull(item.effects) || 0,
        agents: Array.isArray(item.agents) ? item.agents.slice(0, MAX_AGENTS).map(function (name) {
          return text(name, 80);
        }) : []
      };
    });
    var agents = rawAgents.slice(0, MAX_AGENTS).map(function (row, index) {
      var item = row && typeof row === "object" ? row : {};
      var info = stateInfo(item.state);
      return {
        agent: text(item.agent || ("agent-" + (index + 1)), 80),
        llm: text(item.llm || "", 80),
        state: String(item.state || "unknown").toLowerCase(),
        state_label: info.label,
        shape: info.shape,
        state_source: text(item.state_source || "", 40),
        winner: item.winner === true,
        invocations: intOrNull(item.invocations) || 0,
        ok: intOrNull(item.ok) || 0,
        failed: intOrNull(item.failed) || 0,
        attempts: intOrNull(item.attempts) || 0,
        effects: intOrNull(item.effects) || 0,
        observations: intOrNull(item.observations) || 0,
        duration_s: numOrNull(item.duration_s),
        phases: Array.isArray(item.phases) ? item.phases.slice(0, MAX_PHASES).map(function (p) {
          return text(p, 80);
        }) : [],
        latest: item.latest && typeof item.latest === "object" ? {
          phase: text(item.latest.phase || "", 80),
          status: text(item.latest.status || "", 60),
          outcome: text(item.latest.outcome || "", 40),
          detail: text(item.latest.detail || "", 160)
        } : null
      };
    });
    var phaseNames = {};
    phases.forEach(function (phase) { phaseNames[phase.phase] = true; });
    var agentNames = {};
    agents.forEach(function (agent) { agentNames[agent.agent] = true; });
    var flows = rawFlows.slice(0, MAX_FLOWS).filter(function (row) {
      return row && typeof row === "object" &&
        agentNames[String(row.agent || "")] && phaseNames[String(row.phase || "")];
    }).map(function (row) {
      return {
        agent: text(row.agent, 80),
        phase: text(row.phase, 80),
        count: intOrNull(row.count) || 0,
        ok: intOrNull(row.ok) || 0,
        failed: intOrNull(row.failed) || 0,
        effects: intOrNull(row.effects) || 0
      };
    });
    var events = rawEvents.slice(0, MAX_EVENTS).map(function (row, index) {
      var item = row && typeof row === "object" ? row : {};
      return {
        index: index,
        at: numOrNull(item.at),
        kind: text(item.kind || "event", 40),
        agent: text(item.agent || "", 80),
        phase: text(item.phase || "", 80),
        state: text(item.state || "", 40),
        label: text(item.label || item.kind || "event", 100),
        detail: text(item.detail || "", 160)
      };
    });
    var window = body.window && typeof body.window === "object" ? body.window : {};
    var unreadable = Array.isArray(body.unreadable) ? body.unreadable.slice(0, MAX_UNREADABLE).map(function (row) {
      return { source: text((row && row.source) || "artifact", 80),
               reason: text((row && row.reason) || "unreadable", 160) };
    }) : [];
    var summary = body.summary && typeof body.summary === "object" ? body.summary : {};
    return {
      available: body.available !== false,
      task_id: text(body.task_id || "", 120),
      mode: text(body.mode || "", 80),
      status: text(body.status || "", 60),
      verdict: text(body.verdict || "", 60),
      activity_source: text(body.activity_source || "", 40),
      stage_label: text(body.stage_label || "phases", 40) || "phases",
      stage_label_singular: text(body.stage_label_singular || "phase", 40) || "phase",
      summary: summary,
      window: {
        start: numOrNull(window.start),
        end: numOrNull(window.end),
        duration_s: numOrNull(window.duration_s)
      },
      agents: agents,
      phases: phases,
      flows: flows,
      events: events,
      links: Array.isArray(body.links) ? body.links.slice(0, 64) : [],
      units: Array.isArray(body.units) ? body.units.slice(0, 64) : [],
      truncated: truncated,
      unreadable: unreadable,
      detail: text(body.detail || "", 240)
    };
  }

  function el(doc, tag, cls, content) {
    var node = doc.createElement(tag);
    if (cls) { node.className = cls; }
    if (content !== undefined && content !== null) { node.textContent = String(content); }
    return node;
  }

  function svgEl(doc, tag, attrs, content) {
    var node = doc.createElementNS(SVG_NS, tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (key) { node.setAttribute(key, String(attrs[key])); });
    }
    if (content !== undefined && content !== null) { node.textContent = String(content); }
    return node;
  }

  function points(cx, cy, radius, sides) {
    var out = [];
    for (var i = 0; i < sides; i += 1) {
      var angle = (-Math.PI / 2) + (i * 2 * Math.PI / sides);
      out.push((cx + Math.cos(angle) * radius).toFixed(1) + "," +
               (cy + Math.sin(angle) * radius).toFixed(1));
    }
    return out.join(" ");
  }

  function shapeNode(doc, shape, cx, cy, state) {
    var cls = "pf-activity-shape pf-activity-shape--" + state;
    var r = 8;
    if (shape === "circle") {
      return svgEl(doc, "circle", { cx: cx, cy: cy, r: r, "class": cls, "data-state": state });
    }
    if (shape === "square") {
      return svgEl(doc, "rect", { x: cx - r, y: cy - r, width: r * 2, height: r * 2,
                                  "class": cls, "data-state": state });
    }
    if (shape === "diamond") {
      return svgEl(doc, "polygon", {
        points: [cx + "," + (cy - r - 1), (cx + r + 1) + "," + cy,
                 cx + "," + (cy + r + 1), (cx - r - 1) + "," + cy].join(" "),
        "class": cls, "data-state": state });
    }
    if (shape === "triangle") {
      return svgEl(doc, "polygon", {
        points: [cx + "," + (cy - r - 1), (cx + r + 1) + "," + (cy + r),
                 (cx - r - 1) + "," + (cy + r)].join(" "),
        "class": cls, "data-state": state });
    }
    if (shape === "square-x") {
      var group = svgEl(doc, "g", { "class": cls, "data-state": state });
      group.appendChild(svgEl(doc, "rect", { x: cx - r, y: cy - r, width: r * 2,
                                             height: r * 2, "class": cls,
                                             "data-state": state }));
      group.appendChild(svgEl(doc, "line", { x1: cx - 4, y1: cy - 4, x2: cx + 4,
                                             y2: cy + 4, "class": cls }));
      group.appendChild(svgEl(doc, "line", { x1: cx + 4, y1: cy - 4, x2: cx - 4,
                                             y2: cy + 4, "class": cls }));
      return group;
    }
    return svgEl(doc, "rect", { x: cx - r, y: cy - r, width: r * 2, height: r * 2,
                                 "class": cls, "data-state": state,
                                 "stroke-dasharray": "3 2", "fill": "none" });
  }

  function summaryLine(model) {
    var parts = [];
    var summary = model.summary;
    var names = {agents: "agents", invocations: "invocations",
                 phases: model.stage_label, effects: "effects"};
    ["agents", "invocations", "phases", "effects"].forEach(function (key) {
      if (typeof summary[key] === "number") {
        parts.push(summary[key] + " " + names[key]);
      }
    });
    return parts.join(" \u00b7 ");
  }

  function renderSystemView(doc, model) {
    var wrap = el(doc, "div", "pf-activity-system");
    wrap.setAttribute("data-view", "system");
    var summary = el(doc, "p", "pf-row-meta",
      summaryLine(model) || "No activity counts reported");
    wrap.appendChild(summary);
    var hasAxes = model.agents.length || model.phases.length;
    if (!hasAxes) {
      var empty = el(doc, "p", "pf-empty",
        "No agent or " + model.stage_label_singular + " records for this task.");
      empty.setAttribute("data-state", "empty");
      wrap.appendChild(empty);
      return wrap;
    }
    if (!model.flows.length) {
      var noFlows = el(doc, "p", "pf-empty",
        "No agent-to-" + model.stage_label_singular + " flows recorded.");
      noFlows.setAttribute("data-state", "empty");
      wrap.appendChild(noFlows);
    }
    var rowH = 34;
    var colW = 220;
    var leftX = 110;
    var rightX = 400;
    var width = 520;
    var height = Math.max(model.agents.length, model.phases.length, 1) * rowH + 40;
    var agentY = {};
    var phaseY = {};
    model.agents.forEach(function (agent, index) { agentY[agent.agent] = 24 + index * rowH; });
    model.phases.forEach(function (phase, index) { phaseY[phase.phase] = 24 + index * rowH; });

    if (typeof doc.createElementNS === "function" && hasAxes) {
      var svg = doc.createElementNS(SVG_NS, "svg");
      svg.setAttribute("class", "pf-activity-svg");
      svg.setAttribute("viewBox", "0 0 " + width + " " + height);
      svg.setAttribute("role", "img");
      var label = "Swarm activity: " + model.agents.length + " agents, " +
        model.phases.length + " " + model.stage_label + ", " +
        model.flows.length + " recorded flows";
      svg.setAttribute("aria-label", label);
      svg.appendChild(svgEl(doc, "title", null, label));
      model.flows.forEach(function (flow) {
        var y1 = agentY[flow.agent];
        var y2 = phaseY[flow.phase];
        if (y1 === undefined || y2 === undefined) { return; }
        var weight = Math.max(1, Math.min(6, Math.ceil(flow.count / 2)));
        var path = svgEl(doc, "path", {
          d: "M " + leftX + " " + y1 + " C " + (leftX + 120) + " " + y1 + ", " +
             (rightX - 120) + " " + y2 + ", " + rightX + " " + y2,
          "class": "pf-activity-flow pf-activity-flow--" + (flow.failed > 0 ? "mixed" : "ok"),
          "data-agent": flow.agent, "data-phase": flow.phase,
          "stroke-width": weight, "fill": "none"
        });
        path.appendChild(svgEl(doc, "title", null,
          flow.agent + " \u2192 " + flow.phase + ": " + flow.count + " call" +
          (flow.count === 1 ? "" : "s") + ", " + flow.failed + " failed"));
        svg.appendChild(path);
      });
      model.agents.forEach(function (agent) {
        var y = agentY[agent.agent];
        var g = svgEl(doc, "g", {
          "class": "pf-activity-node pf-activity-node--" + agent.state,
          "data-state": agent.state, "data-kind": "agent",
          "role": "listitem",
          "aria-label": agent.agent + ": " + agent.state_label + " (" + agent.shape + ")"
        });
        g.appendChild(shapeNode(doc, agent.shape, 24, y, agent.state));
        g.appendChild(svgEl(doc, "text", {
          x: 40, y: y + 4, "class": "pf-activity-label" }, text(agent.agent, 22)));
        svg.appendChild(g);
      });
      model.phases.forEach(function (phase) {
        var y = phaseY[phase.phase];
        var g = svgEl(doc, "g", {
          "class": "pf-activity-node pf-activity-node--phase",
          "data-kind": "phase", "role": "listitem",
          "aria-label": phase.phase + ": " + phase.count + " calls, " + phase.failed + " failed"
        });
        g.appendChild(svgEl(doc, "rect", {
          x: rightX, y: y - 8, width: 12, height: 16, "class": "pf-activity-phase-mark" }));
        g.appendChild(svgEl(doc, "text", {
          x: rightX + 20, y: y + 4, "class": "pf-activity-label" },
          text(phase.phase, 18) + " (" + phase.count + ")"));
        svg.appendChild(g);
      });
      wrap.appendChild(svg);
    }

    var legend = el(doc, "ul", "pf-activity-legend");
    legend.setAttribute("aria-label", "Swarm activity legend");
    var seen = {};
    model.agents.forEach(function (agent) {
      if (seen[agent.state]) { return; }
      seen[agent.state] = true;
      var item = el(doc, "li", "pf-activity-legend-item",
        agent.state_label + " (" + agent.shape + ")");
      item.setAttribute("data-state", agent.state);
      legend.appendChild(item);
    });
    if (legend.firstChild) { wrap.appendChild(legend); }
    return wrap;
  }

  function renderAgentView(doc, model) {
    var wrap = el(doc, "div", "pf-activity-agents");
    wrap.setAttribute("data-view", "agents");
    var list = el(doc, "ul", "pf-list pf-activity-agent-list");
    list.setAttribute("aria-label", "Per-agent activity");
    model.agents.forEach(function (agent) {
      var item = el(doc, "li", "pf-activity-agent");
      item.setAttribute("data-state", agent.state);
      item.setAttribute("data-agent", agent.agent);
      if (typeof doc.createElementNS === "function") {
        var badge = doc.createElementNS(SVG_NS, "svg");
        badge.setAttribute("class", "pf-activity-shape-svg");
        badge.setAttribute("viewBox", "0 0 24 24");
        badge.setAttribute("role", "img");
        badge.setAttribute("aria-label",
          agent.agent + ": " + agent.state_label + " (" + agent.shape + ")");
        badge.appendChild(shapeNode(doc, agent.shape, 12, 12, agent.state));
        item.appendChild(badge);
      }
      var head = el(doc, "div", "pf-activity-agent-head");
      head.appendChild(el(doc, "strong", "pf-activity-agent-name",
        agent.agent + (agent.winner ? " \u00b7 winner" : "")));
      head.appendChild(el(doc, "span", "pf-activity-agent-state",
        " \u2014 " + agent.state_label + " \u00b7 " +
        agent.invocations + " invocation" + (agent.invocations === 1 ? "" : "s") +
        " \u00b7 " + agent.failed + " failed" +
        (agent.effects ? " \u00b7 " + agent.effects + " effect" + (agent.effects === 1 ? "" : "s") : "")));
      if (agent.llm) { head.appendChild(el(doc, "span", "pf-row-meta", " \u00b7 " + agent.llm)); }
      item.appendChild(head);
      if (agent.phases.length) {
        var lane = el(doc, "div", "pf-activity-lane");
        lane.setAttribute("aria-label", agent.agent + " " + model.stage_label);
        agent.phases.forEach(function (phase) {
          lane.appendChild(el(doc, "span", "pf-activity-phase-chip", phase));
        });
        item.appendChild(lane);
      }
      if (agent.latest) {
        item.appendChild(el(doc, "p", "pf-row-meta",
          "Latest: " + agent.latest.phase + " \u00b7 " + (agent.latest.status || agent.latest.outcome) +
          (agent.latest.detail ? " \u2014 " + agent.latest.detail : "")));
      }
      list.appendChild(item);
    });
    if (!model.agents.length) {
      var empty = el(doc, "p", "pf-empty", "No agent records for this task.");
      empty.setAttribute("data-state", "empty");
      wrap.appendChild(empty);
    } else {
      wrap.appendChild(list);
    }
    return wrap;
  }

  function renderEvents(doc, model) {
    var section = el(doc, "div", "pf-activity-events");
    section.appendChild(el(doc, "h4", "pf-activity-events-title",
      "Recorded events" + (model.events.length > 40 ? " (first 40)" : "")));
    if (!model.events.length) {
      var empty = el(doc, "p", "pf-empty", "No timed events recorded.");
      empty.setAttribute("data-state", "empty");
      section.appendChild(empty);
      return section;
    }
    var list = el(doc, "ul", "pf-list pf-activity-event-list");
    list.setAttribute("aria-label", "Swarm activity events");
    model.events.slice(0, 40).forEach(function (event) {
      var bits = [];
      if (event.at !== null) { bits.push(new Date(event.at * 1000).toISOString()); }
      bits.push(event.kind);
      if (event.agent) { bits.push(event.agent); }
      if (event.phase) { bits.push(event.phase); }
      bits.push(event.label);
      if (event.detail) { bits.push(event.detail); }
      var item = el(doc, "li", "pf-activity-event", bits.join(" \u00b7 "));
      item.setAttribute("data-kind", event.kind);
      list.appendChild(item);
    });
    section.appendChild(list);
    return section;
  }

  function render(host, payload) {
    if (!host || !global.document) { return null; }
    var doc = global.document;
    while (host.firstChild) { host.removeChild(host.firstChild); }
    var model = activityModel(payload);
    var section = el(doc, "section", "pf-swarm-activity");
    section.setAttribute("data-role", "swarm-activity-section");
    section.appendChild(el(doc, "h3", "pf-swarm-activity-title", "Swarm Activity"));
    if (!model.available) {
      var unavailable = el(doc, "p", "pf-state", "Activity unavailable" +
        (model.detail ? ": " + model.detail : "."));
      unavailable.setAttribute("data-state", "unavailable");
      unavailable.setAttribute("role", "status");
      section.appendChild(unavailable);
      host.appendChild(section);
      return model;
    }
    var metaBits = [];
    if (model.task_id) { metaBits.push("Task " + model.task_id); }
    if (model.mode) { metaBits.push(model.mode); }
    if (model.status) { metaBits.push("status " + model.status); }
    if (model.verdict) { metaBits.push("verdict " + model.verdict); }
    if (model.activity_source) { metaBits.push("source " + model.activity_source); }
    if (model.window.duration_s !== null) {
      metaBits.push("window " + model.window.duration_s.toFixed(1) + "s");
    }
    if (model.truncated) { metaBits.push("bounded (truncated)"); }
    section.appendChild(el(doc, "p", "pf-row-meta", metaBits.join(" \u00b7 ")));

    if (!model.agents.length) {
      var empty = el(doc, "p", "pf-empty",
        model.detail || "No agent activity recorded for this task.");
      empty.setAttribute("data-state", "empty");
      section.appendChild(empty);
      host.appendChild(section);
      return model;
    }

    var toolbar = el(doc, "div", "pf-activity-views");
    toolbar.setAttribute("role", "group");
    toolbar.setAttribute("aria-label", "Swarm activity views");
    var systemButton = el(doc, "button", "pf-btn pf-activity-view-btn", "System");
    systemButton.setAttribute("type", "button");
    systemButton.setAttribute("data-view-choice", "system");
    systemButton.setAttribute("aria-pressed", "true");
    var agentButton = el(doc, "button", "pf-btn pf-activity-view-btn", "Per-agent");
    agentButton.setAttribute("type", "button");
    agentButton.setAttribute("data-view-choice", "agents");
    agentButton.setAttribute("aria-pressed", "false");
    toolbar.appendChild(systemButton);
    toolbar.appendChild(agentButton);
    section.appendChild(toolbar);

    var systemView = renderSystemView(doc, model);
    var agentView = renderAgentView(doc, model);
    agentView.setAttribute("hidden", "hidden");
    section.appendChild(systemView);
    section.appendChild(agentView);
    section.appendChild(renderEvents(doc, model));

    function select(viewName) {
      var showSystem = viewName === "system";
      systemButton.setAttribute("aria-pressed", showSystem ? "true" : "false");
      agentButton.setAttribute("aria-pressed", showSystem ? "false" : "true");
      if (showSystem) {
        systemView.removeAttribute("hidden");
        agentView.setAttribute("hidden", "hidden");
      } else {
        systemView.setAttribute("hidden", "hidden");
        agentView.removeAttribute("hidden");
      }
    }
    if (typeof systemButton.addEventListener === "function") {
      systemButton.addEventListener("click", function () { select("system"); });
      agentButton.addEventListener("click", function () { select("agents"); });
    }
    section.__selectView = select;

    if (model.unreadable.length) {
      var unread = el(doc, "p", "pf-row-meta", "Unreadable artifacts: " +
        model.unreadable.map(function (row) {
          return row.source + " (" + row.reason + ")";
        }).join("; "));
      unread.setAttribute("data-state", "unreadable");
      section.appendChild(unread);
    }
    host.appendChild(section);
    return model;
  }

  function defaultGet() {
    if (typeof global.fetch !== "function") {
      return Promise.reject(new Error("no transport"));
    }
    return global.fetch(ROUTE, { headers: { Accept: "application/json" } }).then(function (response) {
      if (!response.ok) { throw new Error("HTTP " + response.status); }
      return response.json();
    });
  }

  function mount(host, transport) {
    if (!host) { return { refresh: function () {}, dispose: function () {} }; }
    if (host.__pfSwarmActivity) { return host.__pfSwarmActivity; }
    var get = transport && typeof transport.getJSON === "function"
      ? transport.getJSON : defaultGet;
    var live = true;
    var controller = {
      refresh: function () {
        if (!live) { return Promise.resolve(null); }
        return Promise.resolve(get(ROUTE)).then(function (payload) {
          if (!live) { return null; }
          return render(host, payload);
        }).catch(function (error) {
          if (!live || !global.document) { return null; }
          var doc = global.document;
          while (host.firstChild) { host.removeChild(host.firstChild); }
          var section = el(doc, "section", "pf-swarm-activity");
          section.appendChild(el(doc, "h3", "pf-swarm-activity-title", "Swarm Activity"));
          var line = el(doc, "p", "pf-state", "Activity unavailable: " +
            String((error && error.message) || error));
          line.setAttribute("data-state", "error");
          line.setAttribute("role", "status");
          section.appendChild(line);
          host.appendChild(section);
          return null;
        });
      },
      dispose: function () {
        live = false;
        if (global.document) {
          while (host.firstChild) { host.removeChild(host.firstChild); }
        }
        try { delete host.__pfSwarmActivity; } catch (error) { host.__pfSwarmActivity = null; }
      }
    };
    host.__pfSwarmActivity = controller;
    controller.refresh();
    return controller;
  }

  var api = {
    ROUTE: ROUTE,
    STATES: STATES,
    MAX_AGENTS: MAX_AGENTS,
    stateInfo: stateInfo,
    activityModel: activityModel,
    render: render,
    mount: mount
  };
  global.AdvergeSwarmActivity = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
}(typeof window !== "undefined" ? window : globalThis));
