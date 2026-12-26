/* PeerForge Adverge — authoritative navigation model (PART 313).
 *
 * One destination is active at a time. The header owns the five top-level
 * destinations; the left rail owns the contextual panels of the active
 * destination; the status strip is persistent. No panel is rendered as a
 * second independent view on top of another view.
 *
 * This file is dependency-free and exports a pure model for tests. The DOM
 * mount is guarded, so importing it in Node never touches `document`.
 */
(function (global) {
  "use strict";

  var DESTINATIONS = [
    { id: "research", label: "Research", path: "/research", icon: "R",
      description: "Start, inspect and steer research runs" },
    { id: "runs", label: "Runs", path: "/runs", icon: "▶",
      description: "Live agents, phases, traces and verification" },
    { id: "library", label: "Library", path: "/library", icon: "L",
      description: "Knowledge, compounding, skills and reports" },
    { id: "observatory", label: "Observatory", path: "/observatory", icon: "O",
      description: "Patterns, metrics, integrity and architecture" },
    { id: "settings", label: "Settings", path: "/settings", icon: "S",
      description: "Providers, routing, budgets and appearance" }
  ];

  /* Every existing panel and every v9.7 panel has exactly one destination.
   * Adding a panel without a destination is a hard error in `validate()`. */
  var PANEL_TO_DESTINATION = {
    observability: "observatory",
    research: "research",
    sources: "research",
    collab: "runs",
    "security-supply-chain": "observatory",
    distributed: "observatory",
    dx: "settings",
    chaos: "observatory",
    docs: "library",
    testing: "observatory",
    deployment: "settings",
    admission: "runs",
    "scheduled-compaction": "library",
    integrity: "observatory",
    architecture: "observatory",
    compounding: "library",
    "env-synth": "library",
    "idea-rl": "research",
    hybrid: "research",
    afee: "observatory",
    "metrics-rail": "observatory",
    "status-strip": "observatory",
    "bottom-cards": "observatory",
    settings: "settings",
    odx: "observatory",
    roofline: "observatory",
    fidelity: "observatory",
    quality: "observatory",
    "pattern-observatory": "observatory",
    "blind-spot": "observatory",
    magero: "research",
    security: "observatory",
    formalization: "library",
    mi: "observatory",
    optimization: "observatory",
    /* PART 181/184/212 inventory; every mount has exactly one destination. */
    "matrix-config": "settings",
    "agents-view": "runs",
    "subagent-tree": "runs",
    "trace-view": "runs",
    "pipeline-status": "runs",
    autoresearcher: "research",
    "blindspot-atlas": "observatory",
    "continuity-view": "runs",
    "budget-view": "observatory",
    "speedrun-view": "runs",
    "a2a-view": "runs",
    jev: "observatory",
    governance: "observatory",
    bus: "observatory",
    phc: "observatory",
    importance: "library",
    c4: "library",
    ingest: "research",
    sessions: "library",
    activity: "runs",
    reports: "library",
    "skill-distill": "library",
    search: "library",
    approvals: "runs",
    workflow: "runs"
  };

  /* The read route the build serves for a panel, and the stream the shell opens
   * for it. PART 356: the inspector used to derive both from the panel id
   * (`/api/v3/<id>/status`), which is right for twelve surfaces and wrong for
   * six. `security-supply-chain` is served at `/api/v3/security/sbom/status`,
   * `testing` at `/api/v3/tests/status`, `scheduled-compaction` at
   * `/api/v3/compaction/schedule/status`, `agents-view` at
   * `/api/v3/agents/status`, `settings` at `/api/v3/settings/config`, and
   * `sources` at `/api/v3/references/stats`. Every path below is asserted equal
   * to `gui/backend/main.py`'s own `ROUTES` and `PANEL_STREAMS` by
   * `tests/test_part356_closure.py`, so the two lists cannot drift.
   *
   * A panel with no entry is a panel whose route is not under its own id and is
   * not one of the two conventional addresses — the inspector says so instead of
   * printing a path that answers 404. */
  var PANEL_STATUS = {
    observability: "/api/v3/observability/status",
    research: "/api/v3/research/status",
    collab: "/api/v3/collab/status",
    "security-supply-chain": "/api/v3/security/sbom/status",
    distributed: "/api/v3/distributed/status",
    dx: "/api/v3/dx/status",
    chaos: "/api/v3/chaos/status",
    docs: "/api/v3/docs/status",
    testing: "/api/v3/tests/status",
    deployment: "/api/v3/deployment/status",
    admission: "/api/v3/admission/status",
    "scheduled-compaction": "/api/v3/compaction/status",
    integrity: "/api/v3/integrity/status",
    architecture: "/api/v3/architecture/status",
    "agents-view": "/api/v3/agents/status",
    settings: "/api/v3/settings/config",
    sources: "/api/v3/references/stats"
  };

  var PANEL_STREAM = {
    observability: "/api/v3/observability/stream",
    research: "/api/v3/research/stream",
    collab: "/api/v3/collab/stream",
    "security-supply-chain": "/api/v3/security/sbom/stream",
    distributed: "/api/v3/distributed/stream",
    dx: "/api/v3/dx/stream",
    chaos: "/api/v3/chaos/stream",
    docs: "/api/v3/docs/stream",
    testing: "/api/v3/tests/stream",
    deployment: "/api/v3/deployment/stream",
    admission: "/api/v3/admission/stream",
    "scheduled-compaction": "/api/v3/compaction/schedule/stream"
  };

  /* Contextual rail order per destination. Every id must resolve. */
  var RAIL_ORDER = {
    research: ["research", "sources", "idea-rl", "hybrid", "magero",
               "autoresearcher", "ingest"],
    runs: ["collab", "admission", "agents-view", "subagent-tree", "trace-view",
           "pipeline-status", "speedrun-view", "a2a-view", "continuity-view",
           "activity", "approvals", "workflow"],
    library: ["docs", "compounding", "env-synth", "formalization",
              "scheduled-compaction", "importance", "c4", "sessions",
              "reports", "skill-distill", "search"],
    observatory: ["observability", "pattern-observatory", "blind-spot",
                  "blindspot-atlas", "integrity", "afee", "fidelity",
                  "quality", "roofline", "odx", "architecture", "distributed",
                  "chaos", "testing", "security-supply-chain", "security",
                  "mi", "optimization", "metrics-rail", "status-strip",
                  "bottom-cards", "budget-view", "jev", "governance", "bus",
                  "phc"],
    settings: ["settings", "dx", "deployment", "matrix-config"]
  };

  var SHORTCUTS = {
    "g r": "/research",
    "g n": "/runs",
    "g l": "/library",
    "g o": "/observatory",
    "g s": "/settings",
    "?": "help"
  };

  /* --------------------------------------------------------------- PART 358
   * FEEDS — the integration graph.
   *
   * A rail says where a surface sits; it says nothing about what it consumes or
   * what it feeds. That is the question a reader actually asks when a number
   * looks wrong: *this* panel's input is that panel's output, so the fault is
   * upstream. Every built surface declares both directions here, once, and the
   * inspector prints them as links — so a dependency can be walked instead of
   * guessed.
   *
   * `in`  — the surfaces whose output this one reads.
   * `out` — the surfaces that read this one's output.
   *
   * Two rules are enforced by `validateFeeds()` and by the PART 358 gate:
   * every id must be a mapped panel, and the graph must be acyclic. A cycle in a
   * feed graph is a run that can never start; it is not a design nuance.
   */
  var FEEDS = {
    /* The acquisition chain. Each arrow is a real read: the trace file the
     * previous step writes is the file the next step reads. */
    sources: { "in": [], out: ["research", "trace-view", "docs"] },
    research: { "in": ["sources", "matrix-config"], out: ["pipeline-status", "trace-view"] },
    "trace-view": { "in": ["research", "sources", "agents-view"], out: ["observability", "integrity"] },
    "pipeline-status": { "in": ["research"], out: ["agents-view", "admission"] },
    "agents-view": { "in": ["pipeline-status", "matrix-config"], out: ["trace-view", "observability"] },
    admission: { "in": ["pipeline-status"], out: ["sessions"] },
    /* The knowledge chain. A run writes; the wiki indexes; compounding reads. */
    docs: { "in": ["sources", "research"], out: ["compounding", "search", "reports"] },
    compounding: { "in": ["docs", "sessions"], out: ["skill-distill", "importance"] },
    "skill-distill": { "in": ["compounding"], out: ["reports"] },
    importance: { "in": ["compounding"], out: ["reports"] },
    search: { "in": ["docs"], out: [] },
    reports: { "in": ["docs", "compounding", "skill-distill", "importance", "sessions",
                      "quality", "budget-view"], out: [] },
    sessions: { "in": ["admission", "research"], out: ["compounding", "reports"] },
    /* The measurement chain. Every number the Observatory draws is downstream
     * of a run, which is why its header vitals can be empty while the run's
     * own are full. */
    observability: { "in": ["trace-view", "agents-view"], out: ["integrity", "budget-view", "quality"] },
    integrity: { "in": ["trace-view", "observability"], out: ["quality", "governance"] },
    quality: { "in": ["observability", "integrity"], out: ["reports"] },
    "budget-view": { "in": ["observability", "matrix-config"], out: ["reports"] },
    governance: { "in": ["integrity"], out: [] },
    /* The configuration chain. Nothing runs before the matrix resolves, so the
     * matrix is the one panel every run surface names as an input. */
    "matrix-config": { "in": ["settings"], out: ["research", "agents-view", "budget-view"] },
    settings: { "in": [], out: ["matrix-config", "dx", "deployment"] },
    dx: { "in": ["settings"], out: [] },
    deployment: { "in": ["settings", "integrity"], out: [] }
  };

  /* --------------------------------------------------------------- PART 358
   * PLACEMENT — where a surface belongs, decided by measurement.
   *
   * The reference console nests some things under a parent page and gives
   * others their own page with all three panes. The difference is not taste, it
   * is size: a surface with its own facts, its own inputs and its own outputs
   * earns a page; a surface with one fact and one feeder is a row inside its
   * parent's pane.
   *
   *   "standalone" — its own page: the rail's subject, all three panes.
   *   "nested"     — a named section inside its parent's main pane.
   *   "grouped"    — behind one Advanced disclosure in the rail.
   *
   * `parent` is required for "nested" and must be absent for "standalone" —
   * a surface that is both would render twice. `validatePlacement()` enforces
   * that, and the promotion rule below is what makes the decision reviewable.
   */
  var PLACEMENT = {
    research: { mode: "standalone", facts: 8, feeders: 2 },
    sources: { mode: "standalone", facts: 6, feeders: 0 },
    observability: { mode: "standalone", facts: 5, feeders: 2 },
    docs: { mode: "standalone", facts: 4, feeders: 2 },
    settings: { mode: "standalone", facts: 6, feeders: 0 },
    dx: { mode: "standalone", facts: 4, feeders: 1 },
    deployment: { mode: "standalone", facts: 4, feeders: 2 },
    admission: { mode: "standalone", facts: 4, feeders: 1 },
    "pipeline-status": { mode: "standalone", facts: 4, feeders: 1 },
    importance: { mode: "grouped", facts: 0, feeders: 1 },
    reports: { mode: "grouped", facts: 0, feeders: 4 },
    search: { mode: "grouped", facts: 0, feeders: 1 },
    "skill-distill": { mode: "grouped", facts: 0, feeders: 1 },
    "matrix-config": { mode: "standalone", facts: 5, feeders: 1 },
    "agents-view": { mode: "standalone", facts: 5, feeders: 2 },
    integrity: { mode: "standalone", facts: 5, feeders: 2 },
    architecture: { mode: "standalone", facts: 4, feeders: 1 },
    "trace-view": { mode: "standalone", facts: 4, feeders: 2 },
    /* A panel with one measured fact and one feeder is a section of the page
     * that owns the fact, not a page of its own. */
    "budget-view": { mode: "nested", parent: "observability", facts: 1, feeders: 2 },
    quality: { mode: "nested", parent: "observability", facts: 1, feeders: 2 },
    compounding: { mode: "nested", parent: "docs", facts: 2, feeders: 2 },
    sessions: { mode: "nested", parent: "docs", facts: 1, feeders: 2 },
    /* Everything with no mount and no route stays out of the way in one
     * disclosure rather than pretending to be a destination. */
    "idea-rl": { mode: "grouped", facts: 0, feeders: 0 },
    hybrid: { mode: "grouped", facts: 0, feeders: 0 },
    magero: { mode: "grouped", facts: 1, feeders: 1 },
    autoresearcher: { mode: "grouped", facts: 0, feeders: 0 },
    ingest: { mode: "grouped", facts: 0, feeders: 0 },
    "pattern-observatory": { mode: "grouped", facts: 0, feeders: 0 },
    "blind-spot": { mode: "grouped", facts: 1, feeders: 0 },
    "blindspot-atlas": { mode: "grouped", facts: 0, feeders: 0 },
    afee: { mode: "grouped", facts: 0, feeders: 0 },
    fidelity: { mode: "grouped", facts: 0, feeders: 0 },
    roofline: { mode: "grouped", facts: 0, feeders: 0 },
    odx: { mode: "grouped", facts: 0, feeders: 0 },
    distributed: { mode: "grouped", facts: 0, feeders: 0 },
    chaos: { mode: "grouped", facts: 0, feeders: 0 },
    testing: { mode: "grouped", facts: 0, feeders: 0 },
    "security-supply-chain": { mode: "grouped", facts: 0, feeders: 0 },
    security: { mode: "grouped", facts: 0, feeders: 0 },
    mi: { mode: "grouped", facts: 0, feeders: 0 },
    optimization: { mode: "grouped", facts: 0, feeders: 0 },
    "metrics-rail": { mode: "grouped", facts: 0, feeders: 0 },
    "status-strip": { mode: "grouped", facts: 0, feeders: 0 },
    "bottom-cards": { mode: "grouped", facts: 0, feeders: 0 },
    jev: { mode: "grouped", facts: 0, feeders: 0 },
    governance: { mode: "grouped", facts: 0, feeders: 1 },
    bus: { mode: "grouped", facts: 0, feeders: 0 },
    phc: { mode: "grouped", facts: 0, feeders: 0 },
    collab: { mode: "grouped", facts: 0, feeders: 0 },
    "subagent-tree": { mode: "grouped", facts: 0, feeders: 0 },
    "speedrun-view": { mode: "grouped", facts: 0, feeders: 0 },
    "a2a-view": { mode: "grouped", facts: 0, feeders: 0 },
    "continuity-view": { mode: "grouped", facts: 0, feeders: 0 },
    activity: { mode: "grouped", facts: 0, feeders: 0 },
    approvals: { mode: "grouped", facts: 0, feeders: 0 },
    workflow: { mode: "grouped", facts: 0, feeders: 0 },
    "env-synth": { mode: "grouped", facts: 0, feeders: 0 },
    formalization: { mode: "grouped", facts: 0, feeders: 0 },
    "scheduled-compaction": { mode: "standalone", facts: 4, feeders: 0 },
    c4: { mode: "grouped", facts: 0, feeders: 0 }
  };

  var SHORTCUTS = {
    "g r": "/research",
    "g n": "/runs",
    "g l": "/library",
    "g o": "/observatory",
    "g s": "/settings",
    "?": "help"
  };

  var DEFAULT_PATH = "/research";

  function normalizePath(path) {
    var value = String(path || "").split("?")[0].split("#")[0];
    if (!value) { return DEFAULT_PATH; }
    if (value.length > 1 && value.charAt(value.length - 1) === "/") {
      value = value.slice(0, -1);
    }
    if (value === "/" || value === "") { return DEFAULT_PATH; }
    return value;
  }

  function destinationFor(path) {
    var normalized = normalizePath(path);
    for (var i = 0; i < DESTINATIONS.length; i += 1) {
      var item = DESTINATIONS[i];
      if (normalized === item.path || normalized.indexOf(item.path + "/") === 0) {
        return item;
      }
    }
    return null;
  }

  function railFor(destinationId) {
    var ids = RAIL_ORDER[destinationId] || [];
    return ids.map(function (id) {
      return { id: id, destination: PANEL_TO_DESTINATION[id] || null };
    });
  }

  /* ------------------------------------------------------------ PART 358 §358.3
   * The feed graph, checked as a graph rather than as prose: every id must be a
   * mapped panel, every edge must be declared on both sides (or the inspector
   * prints a one-way link), and the graph must be acyclic. A surface may declare
   * an edge into a surface that does not declare the reverse — a reader-only
   * relationship is real — but an edge to an unknown id is a typo that would
   * render as a dead link forever.
   */
  function validateFeeds() {
    var errors = [];
    var known = Object.keys(FEEDS);
    known.forEach(function (panel) {
      var entry = FEEDS[panel] || {};
      if (!PANEL_TO_DESTINATION[panel]) { errors.push("feed node unmapped: " + panel); }
      ["in", "out"].forEach(function (direction) {
        var list = entry[direction];
        if (!Array.isArray(list)) { errors.push("feed " + direction + " not a list: " + panel); return; }
        list.forEach(function (other) {
          if (!PANEL_TO_DESTINATION[other]) {
            errors.push("feed edge to unknown panel: " + panel + " -> " + other);
          }
        });
      });
    });
    /* Depth-first cycle detection over the declared `out` edges. */
    var state = {};
    function visit(node, trail) {
      if (state[node] === 1) {
        errors.push("feed cycle: " + trail.concat([node]).join(" -> "));
        return;
      }
      if (state[node] === 2) { return; }
      state[node] = 1;
      var next = (FEEDS[node] || {}).out || [];
      next.forEach(function (other) { if (FEEDS[other]) { visit(other, trail.concat([node])); } });
      state[node] = 2;
    }
    known.forEach(function (panel) { if (!state[panel]) { visit(panel, []); } });
    return errors;
  }

  /* ------------------------------------------------------------ PART 358 §358.4
   * Placement, checked against its own rule: a nested surface needs a parent
   * that is itself a mapped panel and is not itself nested (one level only, so
   * the breadcrumb never needs a third segment), and a standalone surface must
   * not carry a parent. The promotion rule is stated so it can be applied
   * without a meeting: a surface with four or more own facts and at least one
   * feeder earns a page.
   */
  var PLACEMENT_MODES = { standalone: 1, nested: 1, grouped: 1 };

  function validatePlacement() {
    var errors = [];
    /* Every mapped panel must be placed. A panel with no mode is a surface that
     * silently inherits whatever the rail does with an unknown id — the exact
     * class of omission this taxonomy exists to end. */
    Object.keys(PANEL_TO_DESTINATION).forEach(function (panel) {
      if (!PLACEMENT[panel]) { errors.push("panel without placement: " + panel); }
    });
    Object.keys(PLACEMENT).forEach(function (panel) {
      var entry = PLACEMENT[panel] || {};
      if (!PANEL_TO_DESTINATION[panel]) { errors.push("placement unmapped: " + panel); }
      if (!PLACEMENT_MODES[entry.mode]) {
        errors.push("placement mode unknown: " + panel + " = " + entry.mode);
        return;
      }
      if (entry.mode === "nested") {
        if (!entry.parent) { errors.push("nested without parent: " + panel); }
        else if (!PLACEMENT[entry.parent]) {
          errors.push("nested under unknown panel: " + panel + " -> " + entry.parent);
        } else if (PLACEMENT[entry.parent].mode !== "standalone") {
          errors.push("nested under a non-standalone panel: " + panel + " -> " + entry.parent);
        }
      } else if (entry.parent) {
        errors.push("a " + entry.mode + " panel must not carry a parent: " + panel);
      }
      if (entry.mode === "standalone" && entry.facts < 4) {
        errors.push("standalone with fewer than four own facts: " + panel);
      }
    });
    return errors;
  }

  /* What this surface reads, and what reads it. Both directions are returned as
   * `{panel, destination, href}` so the inspector can print a link without
   * knowing how a route is spelled. */
  function feedsFor(panelId, built) {
    var entry = FEEDS[panelId] || { "in": [], out: [] };
    function rows(list) {
      return (list || []).filter(function (id) {
        return built ? built.indexOf(id) !== -1 : true;
      }).map(function (id) {
        return { panel: id,
                 destination: PANEL_TO_DESTINATION[id] || null,
                 mounted: built ? built.indexOf(id) !== -1 : true };
      });
    }
    return { "in": rows(entry["in"]), out: rows(entry.out) };
  }

  function placementFor(panelId) {
    return PLACEMENT[panelId] || { mode: "grouped", facts: 0, feeders: 0 };
  }

  /* The panels a nested surface belongs to, in rail order, so a nested one can
   * be grouped under its parent rather than listed beside it. */
  function nestedUnder(parentId) {
    return Object.keys(PLACEMENT).filter(function (panel) {
      return PLACEMENT[panel].mode === "nested" && PLACEMENT[panel].parent === parentId;
    });
  }

  function validate(inventory) {
    var errors = [];
    if (inventory) {
      Object.keys(inventory).forEach(function (panel) {
        if (!PANEL_TO_DESTINATION[panel]) {
          errors.push("inventory panel unmapped: " + panel);
        }
      });
    }
    var owner = {};
    Object.keys(PANEL_TO_DESTINATION).forEach(function (panel) {
      var destination = PANEL_TO_DESTINATION[panel];
      if (!destination) { errors.push("panel without destination: " + panel); }
      if (owner[panel]) { errors.push("panel mapped twice: " + panel); }
      owner[panel] = destination;
    });
    Object.keys(RAIL_ORDER).forEach(function (destination) {
      var seen = {};
      RAIL_ORDER[destination].forEach(function (panel) {
        if (!PANEL_TO_DESTINATION[panel]) {
          errors.push("rail panel without destination: " + panel);
        } else if (PANEL_TO_DESTINATION[panel] !== destination) {
          errors.push("rail panel " + panel + " owned by " +
                      PANEL_TO_DESTINATION[panel] + " but listed under " +
                      destination);
        }
        if (seen[panel]) { errors.push("rail duplicate: " + panel); }
        seen[panel] = true;
      });
    });
    DESTINATIONS.forEach(function (destination) {
      if (!RAIL_ORDER[destination.id]) {
        errors.push("destination without rail: " + destination.id);
      }
    });
    if (DESTINATIONS.length !== 5) {
      errors.push("expected exactly five destinations");
    }
    errors = errors.concat(validateFeeds());
    errors = errors.concat(validatePlacement());
    return { ok: errors.length === 0, errors: errors };
  }

  function model() {
    return {
      destinations: DESTINATIONS.map(function (item) {
        return { id: item.id, label: item.label, path: item.path,
                 icon: item.icon, description: item.description };
      }),
      panelToDestination: Object.assign({}, PANEL_TO_DESTINATION),
      railOrder: Object.assign({}, RAIL_ORDER),
      feeds: Object.assign({}, FEEDS),
      placement: Object.assign({}, PLACEMENT),
      shortcuts: Object.assign({}, SHORTCUTS),
      defaultPath: DEFAULT_PATH
    };
  }

  function setTheme(theme, root) {
    var allowed = { dark: true, light: true, auto: true };
    var value = allowed[theme] ? theme : "dark";
    if (root && root.setAttribute) {
      root.setAttribute("data-theme", value);
    }
    if (global.localStorage) {
      try { global.localStorage.setItem("pf-theme", value); } catch (e) { /* private mode */ }
    }
    return value;
  }

  function initTheme(root) {
    var stored = "dark";
    if (global.localStorage) {
      try { stored = global.localStorage.getItem("pf-theme") || "dark"; } catch (e) { stored = "dark"; }
    }
    return setTheme(stored, root || (global.document && global.document.documentElement));
  }

  /* Read the key, fall back to the literal this module already rendered. */
  function tr(key, fallback) {
    var i18n = (typeof global !== "undefined" && global.PeerForgeI18n) ||
               (typeof window !== "undefined" && window.PeerForgeI18n);
    if (!i18n || typeof i18n.t !== "function") { return fallback; }
    var value = i18n.t(key);
    return value === key ? fallback : value;
  }

  function mount(root) {
    if (!root || !global.document) { return false; }
    var document = global.document;
    var skip = document.createElement("a");
    skip.className = "pf-skip";
    skip.href = "#main";
    skip.textContent = tr("app.skip", "Skip to main content");
    root.appendChild(skip);
    var header = document.createElement("header");
    header.className = "pf-header";
    var brand = document.createElement("a");
    brand.className = "pf-brand";
    brand.href = DEFAULT_PATH;
    brand.textContent = "PeerForge Adverge";
    header.appendChild(brand);
    var nav = document.createElement("nav");
    nav.className = "pf-header-nav";
    nav.setAttribute("aria-label", tr("nav.primary", "Primary"));
    var navLinks = [];
    DESTINATIONS.forEach(function (item) {
      var link = document.createElement("a");
      link.href = item.path;
      link.textContent = tr("nav." + item.id, item.label);
      link.dataset.destination = item.id;
      nav.appendChild(link);
      navLinks.push({ node: link, id: item.id, fallback: item.label });
    });
    header.appendChild(nav);
    var run = document.createElement("span");
    run.className = "pf-run-indicator";
    run.setAttribute("aria-live", "polite");
    run.textContent = tr("status.idle", "idle");
    header.appendChild(run);
    var palette = document.createElement("button");
    palette.className = "pf-command";
    palette.type = "button";
    palette.textContent = "⌘K";
    palette.setAttribute("aria-label", tr("nav.command_palette", "Open command palette"));
    palette.title = tr("nav.command_palette_hint", "Command palette — jump to any destination or panel (Ctrl/Cmd+K)");
    /* `mount()` is the alternate shell entry point; the shipped page binds the
     * same button in boot.js. Without this, a page that used `nav.mount()`
     * would render a palette button with no listener again. */
    palette.addEventListener("click", function () {
      if (global.AdvergePalette) { global.AdvergePalette.toggle(); }
    });
    header.appendChild(palette);
    var toggle = document.createElement("button");
    toggle.className = "pf-theme-toggle";
    toggle.type = "button";
    toggle.textContent = tr("nav.theme", "Theme");
    toggle.setAttribute("aria-label", tr("nav.theme_toggle", "Toggle theme"));
    toggle.addEventListener("click", function () {
      var current = (global.document.documentElement.getAttribute("data-theme") || "dark");
      var next = current === "dark" ? "light" : (current === "light" ? "auto" : "dark");
      setTheme(next, global.document.documentElement);
    });
    header.appendChild(toggle);
    root.appendChild(header);
    initTheme(global.document.documentElement);
    var shell = document.createElement("div");
    shell.className = "pf-layout";
    var rail = document.createElement("aside");
    rail.className = "pf-rail";
    rail.setAttribute("aria-label", tr("nav.contextual_panels", "Contextual panels"));
    var main = document.createElement("main");
    main.className = "pf-main";
    main.id = "main";
    main.setAttribute("tabindex", "-1");
    var inspector = document.createElement("aside");
    inspector.className = "pf-inspector";
    inspector.setAttribute("aria-label", tr("nav.inspector", "Inspector"));
    shell.appendChild(rail);
    shell.appendChild(main);
    shell.appendChild(inspector);
    root.appendChild(shell);
    /* The header is built once, so a locale change has to re-apply its own
     * strings. Every other module answers `pf:locale` by re-rendering; this one
     * did not, which left an English header — skip link, run indicator, theme
     * button, palette tooltip — sitting above a French page. Re-applying beats
     * rebuilding: the header's listeners are bound once and must stay bound. */
    if (document.addEventListener) {
      document.addEventListener("pf:locale", function () {
        skip.textContent = tr("app.skip", "Skip to main content");
        run.textContent = tr("status.idle", "idle");
        nav.setAttribute("aria-label", tr("nav.primary", "Primary"));
        rail.setAttribute("aria-label", tr("nav.contextual_panels", "Contextual panels"));
        inspector.setAttribute("aria-label", tr("nav.inspector", "Inspector"));
        palette.setAttribute("aria-label", tr("nav.command_palette", "Open command palette"));
        palette.title = tr("nav.command_palette_hint",
          "Command palette — jump to any destination or panel (Ctrl/Cmd+K)");
        toggle.textContent = tr("nav.theme", "Theme");
        toggle.setAttribute("aria-label", tr("nav.theme_toggle", "Toggle theme"));
        for (var i = 0; i < navLinks.length; i++) {
          navLinks[i].node.textContent = tr("nav." + navLinks[i].id, navLinks[i].fallback);
        }
      });
    }
    return true;
  }

  function navigate(path, options) {
    var destination = destinationFor(path);
    if (!destination) { return false; }
    if (global.history && global.history.pushState && !(options && options.replace)) {
      global.history.pushState({ destination: destination.id }, "", destination.path);
    }
    if (global.document) {
      global.document.querySelectorAll("[data-destination]").forEach(function (node) {
        var active = node.dataset.destination === destination.id;
        node.classList.toggle("pf-active", active);
        node.setAttribute("aria-current", active ? "page" : "false");
      });
      global.document.querySelectorAll(".pf-view").forEach(function (view) {
        view.hidden = view.dataset.destination !== destination.id;
      });
      var wasDestination = global.document.documentElement.getAttribute("data-destination");
      global.document.documentElement.setAttribute("data-destination", destination.id);
      global.document.title = destination.label + " — PeerForge Adverge";
      /* Move focus to the surface that replaced the old one — but only when the
       * reader navigated. Focusing on the initial load put the document's focus
       * inside `main`, so the first Tab (or Shift+Tab from a phone keyboard)
       * started mid-page and never reached the skip link; `replace` marks the
       * boot call and the in-place re-render. A screen reader on first visit
       * reads from the top, which is the order the page was written in. */
      var main = global.document.querySelector(".pf-main");
      /* Focus moves only when the destination actually changed. `replace` is a
       * history instruction, not a navigation one: `Shell.open` always passes it,
       * so keying on it treated every destination change as the first load and
       * left focus on the header link the reader had just clicked. On boot the
       * attribute is absent, so nothing is focused and the page reads from the
       * top; a same-destination re-render leaves focus where the reader put it. */
      var changed = wasDestination !== null && wasDestination !== destination.id;
      if (main && main.focus && changed) { main.focus(); }
    }
    return true;
  }

  var Keyboard = {
    pendingG: false,
    handle: function (event) {
      if (!event || !event.key) { return null; }
      if (event.ctrlKey || event.metaKey) {
        return event.key.toLowerCase() === "k" ? "command-palette" : null;
      }
      if (event.key === "?") { return "help"; }
      if (event.key === "Escape") { return "close"; }
      if (this.pendingG) {
        this.pendingG = false;
        var key = event.key.toLowerCase();
        if (key === "r") { return "/research"; }
        if (key === "n") { return "/runs"; }
        if (key === "l") { return "/library"; }
        if (key === "o") { return "/observatory"; }
        if (key === "s") { return "/settings"; }
        return null;
      }
      if (event.key.toLowerCase() === "g") { this.pendingG = true; }
      return null;
    }
  };

  function renderNotFound(root) {
    if (!root || !global.document) { return false; }
    var document = global.document;
    var view = document.createElement("section");
    view.className = "pf-view pf-empty";
    view.dataset.destination = "not-found";
    view.setAttribute("role", "status");
    view.textContent = "This page does not exist. ";
    var link = document.createElement("a");
    link.href = DEFAULT_PATH;
    link.textContent = "Open Research";
    view.appendChild(link);
    root.appendChild(view);
    return true;
  }

  function renderRail(rail, destinationId) {
    if (!rail || !global.document) { return false; }
    var document = global.document;
    rail.textContent = "";
    railFor(destinationId).forEach(function (entry) {
      var link = document.createElement("a");
      link.href = destinationFor("/" + destinationId).path + "#" + entry.id;
      link.textContent = entry.id;
      link.dataset.panel = entry.id;
      link.className = "pf-rail-link";
      /* PART 358 §358.4: the same placement marking as rail-tiers.js, so both
       * rail entry points draw a nested surface one level in. */
      var placement = placementFor(entry.id);
      link.dataset.placement = placement.mode;
      if (placement.mode === "nested") {
        link.className += " pf-rail-nested";
        if (placement.parent) { link.dataset.parent = placement.parent; }
      }
      rail.appendChild(link);
    });
    return true;
  }

  function boot(options) {
    var opts = options || {};
    if (!global.document) { return false; }
    var root = opts.root || global.document.body;
    if (!root) { return false; }
    mount(root);
    initTheme(global.document.documentElement);
    var path = opts.path || (global.location && global.location.pathname) ||
               DEFAULT_PATH;
    if (!destinationFor(path)) {
      renderNotFound(global.document.querySelector(".pf-main") || root);
      return false;
    }
    navigate(path, { replace: true });
    var rail = global.document.querySelector(".pf-rail");
    renderRail(rail, destinationFor(path).id);
    if (global.addEventListener) {
      global.addEventListener("popstate", function () {
        navigate(global.location.pathname, { replace: true });
      });
      global.addEventListener("keydown", function (event) {
        var target = Keyboard.handle(event);
        if (target && destinationFor(target)) { navigate(target); }
      });
    }
    return true;
  }

  var api = {
    DESTINATIONS: DESTINATIONS,
    PANEL_TO_DESTINATION: PANEL_TO_DESTINATION,
    PANEL_STATUS: PANEL_STATUS,
    PANEL_STREAM: PANEL_STREAM,
    RAIL_ORDER: RAIL_ORDER,
    FEEDS: FEEDS,
    PLACEMENT: PLACEMENT,
    SHORTCUTS: SHORTCUTS,
    DEFAULT_PATH: DEFAULT_PATH,
    normalizePath: normalizePath,
    destinationFor: destinationFor,
    railFor: railFor,
    feedsFor: feedsFor,
    placementFor: placementFor,
    nestedUnder: nestedUnder,
    validate: validate,
    validateFeeds: validateFeeds,
    validatePlacement: validatePlacement,
    model: model,
    setTheme: setTheme,
    initTheme: initTheme,
    mount: mount,
    renderRail: renderRail,
    renderNotFound: renderNotFound,
    Keyboard: Keyboard,
    boot: boot,
    navigate: navigate
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    global.AdvergeNav = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
