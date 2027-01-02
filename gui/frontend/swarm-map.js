/* PeerForge Adverge — Live Swarm Map (Runs destination, agents-view panel).
 *
 * Reads GET /api/v3/runs/swarm-map (bounded projection over the task's
 * swarm_graph.json + runtime/events.jsonl + result.json) and renders a plain
 * 2D SVG grid plus an always-present text list fallback.
 *
 * Safety and accessibility contract:
 *   - no external library, no animation, no 3D/isometric projection;
 *   - every SVG node is built with createElementNS + textContent/setAttribute,
 *     never raw HTML;
 *   - status is carried by shape + colour + text, and each node has an
 *     aria-label so shape/colour are never the only carrier.
 *
 * The model half is pure and dependency-free; DOM access is guarded so this
 * file can be required in Node for tests.
 */
(function (global) {
  "use strict";

  var ROUTE = "/api/v3/runs/swarm-map";
  var SVG_NS = "http://www.w3.org/2000/svg";
  var MAX_RENDER = 64;
  var SPACING_X = 132;
  var SPACING_Y = 104;
  var PAD = 44;

  /* status -> visible shape name + accessible label. Every shape is distinct
   * for the statuses the backend can emit; colour is applied by class. */
  var STATUS = {
    queued: { shape: "diamond", label: "queued" },
    running: { shape: "circle", label: "running" },
    stopping: { shape: "hexagon", label: "stopping" },
    cancelling: { shape: "hexagon", label: "cancelling" },
    completed: { shape: "square", label: "completed" },
    failed: { shape: "triangle", label: "failed" },
    killed: { shape: "square-x", label: "killed" },
    cancelled: { shape: "square-x", label: "cancelled" },
    interrupted: { shape: "pentagon", label: "interrupted" },
    blocked: { shape: "hexagon", label: "blocked" },
    timeout: { shape: "triangle", label: "timed out" },
    partial: { shape: "dashed-square", label: "partial" },
    unknown: { shape: "dashed-square", label: "unknown" }
  };

  function statusInfo(status) {
    var key = String(status || "unknown").toLowerCase();
    return STATUS[key] || STATUS.unknown;
  }

  function unwrap(payload) {
    return (payload && payload.payload) || payload || {};
  }

  function text(value, limit) {
    var out = value === undefined || value === null ? "" : String(value);
    return limit && out.length > limit ? out.slice(0, limit - 1) + "\u2026" : out;
  }

  function mapModel(payload) {
    var body = unwrap(payload);
    var available = body.available !== false;
    var raw = Array.isArray(body.components) ? body.components : [];
    var truncated = Boolean(body.truncated) || raw.length > MAX_RENDER;
    var components = raw.slice(0, MAX_RENDER).map(function (item, index) {
      var row = item && typeof item === "object" ? item : {};
      var info = statusInfo(row.status);
      return {
        id: text(row.id || ("component-" + index), 80),
        label: text(row.label || row.id || ("component " + (index + 1)), 80),
        kind: text(row.kind || "component", 40),
        status: String(row.status || "unknown").toLowerCase(),
        shape: info.shape,
        status_label: info.label,
        group: text(row.group || "", 80),
        detail: text(row.detail || "", 160)
      };
    });
    var cols = Math.max(1, Math.min(8, Math.ceil(Math.sqrt(components.length || 1))));
    var rows = Math.max(1, Math.ceil(components.length / cols));
    var byId = Object.create(null);
    components.forEach(function (component, index) {
      component.col = index % cols;
      component.row = Math.floor(index / cols);
      component.x = PAD + component.col * SPACING_X;
      component.y = PAD + component.row * SPACING_Y;
      byId[component.id] = component;
    });
    var edges = [];
    if (Array.isArray(body.edges)) {
      body.edges.forEach(function (edge) {
        if (!edge || typeof edge !== "object") { return; }
        var source = byId[String(edge.source || "")];
        var target = byId[String(edge.target || "")];
        if (source && target) {
          edges.push({ source: source.id, target: target.id,
                       label: text(edge.label || "", 80) });
        }
      });
    }
    var unreadable = Array.isArray(body.unreadable) ? body.unreadable.slice(0, 16).map(function (row) {
      return { source: text((row && row.source) || "artifact", 80),
               reason: text((row && row.reason) || "unreadable", 160) };
    }) : [];
    return {
      available: available,
      task_id: text(body.task_id || "", 120),
      phase: text(body.phase || "", 60),
      run_status: text((body.run && body.run.status) || "", 60),
      components: components,
      edges: edges,
      counts: body.counts && typeof body.counts === "object" ? body.counts : {},
      truncated: truncated,
      unreadable: unreadable,
      detail: text(body.detail || body.reason || "", 240),
      width: Math.max(240, cols * SPACING_X + PAD),
      height: Math.max(160, rows * SPACING_Y + PAD)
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

  function shapeNode(doc, shape, cx, cy, status) {
    var cls = "pf-swarm-shape pf-swarm-shape--" + status;
    var r = 13;
    if (shape === "circle") {
      return svgEl(doc, "circle", { cx: cx, cy: cy, r: r, "class": cls, "data-status": status });
    }
    if (shape === "square") {
      return svgEl(doc, "rect", { x: cx - r, y: cy - r, width: r * 2, height: r * 2,
                                  "class": cls, "data-status": status });
    }
    if (shape === "diamond") {
      return svgEl(doc, "polygon", {
        points: [cx + "," + (cy - r - 2), (cx + r + 2) + "," + cy,
                 cx + "," + (cy + r + 2), (cx - r - 2) + "," + cy].join(" "),
        "class": cls, "data-status": status });
    }
    if (shape === "triangle") {
      return svgEl(doc, "polygon", {
        points: [cx + "," + (cy - r - 2), (cx + r + 2) + "," + (cy + r),
                 (cx - r - 2) + "," + (cy + r)].join(" "),
        "class": cls, "data-status": status });
    }
    if (shape === "hexagon") {
      return svgEl(doc, "polygon", { points: points(cx, cy, r + 2, 6),
                                     "class": cls, "data-status": status });
    }
    if (shape === "pentagon") {
      return svgEl(doc, "polygon", { points: points(cx, cy, r + 2, 5),
                                     "class": cls, "data-status": status });
    }
    if (shape === "square-x") {
      var group = svgEl(doc, "g", { "class": cls, "data-status": status });
      group.appendChild(svgEl(doc, "rect", { x: cx - r, y: cy - r, width: r * 2,
                                             height: r * 2, "class": cls,
                                             "data-status": status }));
      group.appendChild(svgEl(doc, "line", { x1: cx - 7, y1: cy - 7, x2: cx + 7,
                                             y2: cy + 7, "class": cls }));
      group.appendChild(svgEl(doc, "line", { x1: cx + 7, y1: cy - 7, x2: cx - 7,
                                             y2: cy + 7, "class": cls }));
      return group;
    }
    return svgEl(doc, "rect", { x: cx - r, y: cy - r, width: r * 2, height: r * 2,
                                 "class": cls, "data-status": status,
                                 "stroke-dasharray": "4 3", "fill": "none" });
  }

  function summary(model) {
    var parts = [];
    model.components.forEach(function (component) {
      var found = parts.filter(function (row) { return row.status === component.status; })[0];
      if (found) { found.count += 1; }
      else { parts.push({ status: component.status_label, count: 1 }); }
    });
    var head = "Swarm map: " + model.components.length + " component" +
      (model.components.length === 1 ? "" : "s");
    if (model.task_id) { head += " for " + model.task_id; }
    if (!parts.length) { return head; }
    return head + " — " + parts.map(function (row) {
      return row.count + " " + row.status;
    }).join(", ");
  }

  function render(host, payload) {
    if (!host || !global.document) { return null; }
    var doc = global.document;
    while (host.firstChild) { host.removeChild(host.firstChild); }
    var model = mapModel(payload);
    var section = el(doc, "section", "pf-swarm-map");
    section.setAttribute("data-role", "swarm-map-section");
    section.appendChild(el(doc, "h3", "pf-swarm-map-title", "Live Swarm Map"));

    if (!model.available) {
      var unavailable = el(doc, "p", "pf-state", "Map unavailable" +
        (model.detail ? ": " + model.detail : "."));
      unavailable.setAttribute("data-state", "unavailable");
      unavailable.setAttribute("role", "status");
      section.appendChild(unavailable);
      host.appendChild(section);
      return model;
    }

    var metaBits = [];
    if (model.task_id) { metaBits.push("Task " + model.task_id); }
    if (model.phase) { metaBits.push("Phase " + model.phase); }
    if (model.run_status) { metaBits.push("Run " + model.run_status); }
    metaBits.push(model.components.length + " component" +
      (model.components.length === 1 ? "" : "s") +
      (model.truncated ? " (showing the first " + MAX_RENDER + ")" : ""));
    section.appendChild(el(doc, "p", "pf-row-meta", metaBits.join(" \u00b7 ")));

    if (!model.components.length) {
      var empty = el(doc, "p", "pf-empty",
        model.detail || "No swarm components recorded for this task.");
      empty.setAttribute("data-state", "empty");
      section.appendChild(empty);
      host.appendChild(section);
      return model;
    }

    var canvas = el(doc, "div", "pf-swarm-map-canvas");
    if (typeof doc.createElementNS === "function") {
      var svg = doc.createElementNS(SVG_NS, "svg");
      svg.setAttribute("class", "pf-swarm-map-svg");
      svg.setAttribute("viewBox", "0 0 " + model.width + " " + model.height);
      svg.setAttribute("role", "img");
      var label = summary(model);
      svg.setAttribute("aria-label", label);
      svg.appendChild(svgEl(doc, "title", null, label));
      model.edges.forEach(function (edge) {
        var from = model.components.filter(function (c) { return c.id === edge.source; })[0];
        var to = model.components.filter(function (c) { return c.id === edge.target; })[0];
        if (!from || !to) { return; }
        svg.appendChild(svgEl(doc, "line", {
          x1: from.x, y1: from.y, x2: to.x, y2: to.y,
          "class": "pf-swarm-edge", "aria-hidden": "true" }));
      });
      model.components.forEach(function (component) {
        var node = svgEl(doc, "g", {
          "class": "pf-swarm-node pf-swarm-node--" + component.status,
          "data-status": component.status, "data-kind": component.kind,
          "role": "listitem",
          "aria-label": component.label + ": " + component.status_label +
            " (" + component.shape + ")"
        });
        node.appendChild(svgEl(doc, "title", null,
          component.label + " — " + component.status_label + " (" + component.kind + ")"));
        node.appendChild(shapeNode(doc, component.shape, component.x, component.y,
                                   component.status));
        node.appendChild(svgEl(doc, "text", {
          x: component.x, y: component.y + 32, "text-anchor": "middle",
          "class": "pf-swarm-label" }, text(component.label, 20)));
        node.appendChild(svgEl(doc, "text", {
          x: component.x, y: component.y + 46, "text-anchor": "middle",
          "class": "pf-swarm-status" }, component.status_label));
        svg.appendChild(node);
      });
      canvas.appendChild(svg);
    }
    section.appendChild(canvas);

    /* Legend: shape name + colour swatch + text, never colour alone. */
    var seen = Object.create(null);
    var legend = el(doc, "ul", "pf-swarm-legend");
    legend.setAttribute("aria-label", "Swarm status legend");
    model.components.forEach(function (component) {
      if (seen[component.status]) { return; }
      seen[component.status] = true;
      var item = el(doc, "li", "pf-swarm-legend-item",
        component.status_label + " (" + component.shape + ")");
      item.setAttribute("data-status", component.status);
      legend.appendChild(item);
    });
    section.appendChild(legend);

    /* Always-present text fallback for the map. */
    var list = el(doc, "ul", "pf-list pf-swarm-list");
    list.setAttribute("aria-label", "Swarm components list");
    model.components.forEach(function (component) {
      var row = el(doc, "li", "pf-swarm-list-item",
        component.label + " \u2014 " + component.status_label +
        " \u00b7 " + component.kind + (component.group ? " \u00b7 " + component.group : ""));
      row.setAttribute("data-status", component.status);
      list.appendChild(row);
    });
    section.appendChild(list);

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
    if (host.__pfSwarmMap) { return host.__pfSwarmMap; }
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
          var section = el(doc, "section", "pf-swarm-map");
          section.appendChild(el(doc, "h3", "pf-swarm-map-title", "Live Swarm Map"));
          var line = el(doc, "p", "pf-state", "Map unavailable: " +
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
        try { delete host.__pfSwarmMap; } catch (error) { host.__pfSwarmMap = null; }
      }
    };
    host.__pfSwarmMap = controller;
    controller.refresh();
    return controller;
  }

  var api = {
    ROUTE: ROUTE,
    STATUS: STATUS,
    MAX_RENDER: MAX_RENDER,
    statusInfo: statusInfo,
    mapModel: mapModel,
    render: render,
    mount: mount
  };
  global.AdvergeSwarmMap = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
}(typeof window !== "undefined" ? window : globalThis));
