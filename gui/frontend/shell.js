/* PeerForge Adverge — five-destination shell (PART 316 §316.2, §316.3, §316.7).
 *
 * Boots `nav.js` (destinations, rail order, keyboard), `rail-tiers.js` (which
 * panels are visible, grouped or advanced) and `hub.js` (what the destination
 * shows on arrival), then wires them to the DOM:
 *
 *   header      five destinations from AdvergeNav.DESTINATIONS
 *   rail        AdvergeRail.render -> tier-1 links, counted groups, one Advanced
 *   main        the destination hub, then the selected panel's mount
 *   inspector   the selected object; empty state explains the surface
 *   strip       persistent run facts
 *
 * Two honesty rules are enforced here rather than in prose:
 *
 *   1. A rail id with no mount in this build is rendered as a link that says so
 *      in its tooltip and, when selected, shows one shared empty state naming
 *      the specification section that defines the surface. It is never a blank
 *      box that looks like a working panel with no data.
 *   2. The hub receives only fields the page actually read. A metric route that
 *      did not answer is omitted from the context, so the hub prints
 *      "cannot read <field>" instead of a zero it invented.
 *
 * Dependency-free. Exports a pure model for tests; DOM work is guarded.
 */
(function (global) {
  "use strict";

  /* Drill-downs are routes that replace a destination's hub for one task.
   * They are not destinations: the header, strip and rail behave normally
   * (§316.7.1), and leaving the path puts the hub back. */
  var DRILLDOWNS = {
    "/research/sources": "sources"
  };

  /* A drill-down is a built surface without a `[data-panel]` container, so it
   * is absent from `mountsIn()`. The rail's build state is therefore the
   * containers plus these panels, or "Curated sources" would be filed under
   * "Declared, not in this build" while its workspace is one click away. */
  function builtPanels(mounts) {
    var list = Object.keys(mounts || {});
    Object.keys(DRILLDOWNS).forEach(function (route) {
      var panel = DRILLDOWNS[route];
      if (list.indexOf(panel) === -1) { list.push(panel); }
    });
    return list;
  }

  function drilldownPathFor(panelId) {
    var found = null;
    Object.keys(DRILLDOWNS).forEach(function (route) {
      if (DRILLDOWNS[route] === panelId) { found = route; }
    });
    return found;
  }

  var ROUTE_FOR_HUB = {
    research: "/api/v3/research/status",
    runs: "/api/v3/runs/status",
    library: "/api/v3/docs/status",
    observatory: "/api/v3/observability/status",
    settings: "/api/v3/settings/config"
  };

  function unwrap(payload) {
    return (payload && payload.payload) || payload || {};
  }

  /* Map a route payload onto the hub context. Only fields the payload really
   * contains are copied; everything else stays absent so the hub reports it as
   * unreadable rather than zero.
   *
   * The table below is the contract. Before PART 323 the mapper copied eleven
   * fields and the hub read twenty-seven: twelve hub probes — the Library's
   * `learned_count`, `index_ok` and `latest_report_ts`, the Observatory's
   * `report_ts` and `invariant_failures`, Settings' `routing_set`, `budget_set`
   * and `harness_count`, and the card counts for `doc_count` and `trace_count`
   * — could never resolve, so three destinations permanently printed "cannot
   * read …" beside a number the server had sent. A mapper and a consumer that
   * disagree is not a rendering bug to be noticed in a screenshot; it is a
   * missing contract test, which §323.7 adds.
   */
  /* The Observatory's advice is about health, and health is a different route
   * than the latency facts: `/api/v3/integrity/status` carries five checks, and
   * `/api/v3/observability/status` carries none. The hub asked the second route
   * for `degraded_checks`, a field nothing has ever sent, so every visit opened
   * on "Cannot read the health checks" — a permanent failure state rendered as
   * though the service were broken.
   *
   * Five checks, three states. A check that could not be measured is `unknown`,
   * not `ok`: the integrity route reports `protocol_conformance: "unknown"` in
   * this build, and calling that green would be the same defect one layer down. */
  function integrityChecks(body) {
    var b = body || {};
    function number(value) {
      return typeof value === "number" && isFinite(value) ? value : null;
    }
    /* PART 358 §358.7: a check carries the verb that answers it. A red row that
     * only says "2 drifts" leaves the reader to work out what to do; the
     * reference console puts the repair in the row (`fix permissions`,
     * `archive + restart states`), and so does this. `action` is the verb,
     * `target` the panel that owns the repair — a verb with no destination is a
     * suggestion, not a control. */
    function counted(value, label, zeroIsGreen, action, target) {
      var n = number(value);
      if (n === null) {
        return { name: label, value: "unknown", state: "unknown",
                 action: action || "", target: target || "" };
      }
      var green = zeroIsGreen ? n === 0 : n !== 0;
      return { name: label, value: String(n), state: green ? "ok" : "degraded",
               action: action || "", target: target || "" };
    }
    var checks = [
      counted(b.cdr, "contradiction ratio", true, "inspect contradictions", "integrity"),
      counted(b.drifts, "anchor drifts", true, "re-anchor the ledger", "integrity"),
      counted(b.probe_findings, "probe findings", true, "open the probe log", "trace-view")
    ];
    if (typeof b.runnable_invalid === "boolean") {
      checks.push({
        name: "runner validity",
        value: b.runnable_invalid ? "invalid" : "valid",
        state: b.runnable_invalid ? "degraded" : "ok",
        action: b.runnable_invalid ? "validate the runner" : "",
        target: "integrity"
      });
    } else {
      checks.push({ name: "runner validity", value: "unknown", state: "unknown",
                    action: "measure the runner", target: "integrity" });
    }
    var conformance = typeof b.protocol_conformance === "string"
      ? b.protocol_conformance : null;
    if (conformance === null) {
      checks.push({ name: "protocol conformance", value: "unknown", state: "unknown",
                    action: "re-run conformance", target: "testing" });
    } else {
      var green = conformance === "pass" || conformance === "ok";
      checks.push({
        name: "protocol conformance",
        value: conformance,
        state: green ? "ok" : (conformance === "unknown" ? "unknown" : "degraded"),
        action: green ? "" : "re-run conformance",
        target: "testing"
      });
    }
    return checks;
  }

  function healthFacts(checks) {
    var degraded = 0;
    var unread = 0;
    (checks || []).forEach(function (check) {
      if (check.state === "degraded") { degraded += 1; }
      else if (check.state === "unknown") { unread += 1; }
    });
    return { check_count: (checks || []).length, degraded_checks: degraded, unknown_checks: unread };
  }

  var FLAT_FIELDS = {
    research: ["reference_count", "prompt_present", "mode",
               "active_run", "last_run", "final_artifact",
               "providers_missing_key", "providers_keys_declared",
               "providers_configured", "providers_roster", "providers_enabled",
               "providers_schedulable"],
    runs: ["trace_count", "agent_count", "approvals_waiting", "queue_depth",
           "active_run", "last_run"],
    library: ["doc_count", "report_count", "indexed_count", "learned_count",
              "index_ok", "latest_report_ts"],
    observatory: ["collected_count", "check_count", "degraded_checks", "unknown_checks",
                  "health_checks", "report_ts", "invariant_failures", "cost_cap"],
    settings: ["providers_configured", "providers_missing_key", "cost_cap",
               "harness_count", "routing_set", "budget_set", "matrix_configured"]
  };

  /* Names that a route may use for the same fact. An alias is declared, never
   * guessed: a mapper that greps for "something timestamp-ish" invents data. */
  var ALIASES = {
    report_ts: ["report_ts", "generated_at", "measured_at"],
    latest_report_ts: ["latest_report_ts", "latest_report_at"],
    index_ok: ["index_ok", "index_healthy"],
    /* `/api/v3/docs/status` sends `indexed`; the library surface asks how many
     * documents are indexed. Same fact, one name. */
    indexed_count: ["indexed_count", "indexed"],
    learned_count: ["learned_count", "lessons"],
    routing_set: ["routing_set", "routing_configured"],
    budget_set: ["budget_set", "budget_configured"]
  };

  function countLeaves(value) {
    var total = 0;
    (function walk(node) {
      if (node === null || typeof node !== "object" || Array.isArray(node)) { total += 1; return; }
      Object.keys(node).forEach(function (key) { walk(node[key]); });
    })(value);
    return total;
  }

  function contextFrom(destination, data, extra) {
    var ctx = {};
    var body = unwrap(data);
    var more = extra || {};
    var names = FLAT_FIELDS[destination] || [];
    names.forEach(function (name) {
      var keys = ALIASES[name] || [name];
      for (var i = 0; i < keys.length; i += 1) {
        var key = keys[i];
        if (body && Object.prototype.hasOwnProperty.call(body, key) &&
            body[key] !== undefined && body[key] !== null) {
          ctx[name] = body[key];
          return;
        }
        if (more && Object.prototype.hasOwnProperty.call(more, key) &&
            more[key] !== undefined && more[key] !== null) {
          ctx[name] = more[key];
          return;
        }
      }
    });
    /* Settings: the route sends the whole configuration object. Its leaf count
     * is what the hub can honestly print, and its presence is what makes
     * "read" a done step rather than an unknown one. */
    if (destination === "settings" && body.values &&
        typeof body.values === "object" && !Array.isArray(body.values)) {
      ctx.settings_read = true;
      ctx.settings_leaf_count = countLeaves(body.values);
    }
    /* The Library's docs route is a declared diagnostic when its index is not
     * built. Carry that fact so the hub can say "not built" instead of
     * misreading a null count as a failed request. */
    if (destination === "library" && body && body.declared === true) {
      ctx.docs_declared = true;
      if (body.built === false) { ctx.docs_built = false; }
    }
    /* A collected-count reported as a list is a count, not a field name
     * mismatch: the observability route sends `metrics` and the hub asks how
     * many there are. */
    if (destination === "observatory" && ctx.collected_count === undefined &&
        Array.isArray(body.metrics)) {
      ctx.collected_count = body.metrics.length;
    }
    /* The hub distinguishes "a prompt exists" from "the prompt field was not
     * read". Only the caller knows which of those is true, so it says so. */
    if (destination === "research") {
      ctx.prompt_present = Boolean(
        Object.prototype.hasOwnProperty.call(more, "prompt_present")
          ? more.prompt_present
          : (typeof body.phase === "string"));
    }
    return ctx;
  }

  function mountsIn(root) {
    var found = {};
    var nodes = root.querySelectorAll("[data-panel]");
    for (var i = 0; i < nodes.length; i += 1) {
      found[nodes[i].dataset.panel] = nodes[i];
    }
    return found;
  }

  /* One argument: an options object carrying `root`. The earlier (root,
   * options) shape was called with an options object, so every method then
   * threw on `this.root.querySelector`. A constructor with two plausible
   * signatures is the defect; there is now one, and it says so. */
  function Shell(options) {
    var opts = options || {};
    if (!opts.root || typeof opts.root.querySelectorAll !== "function") {
      throw new TypeError("Shell requires a root element or document with querySelectorAll");
    }
    this.root = opts.root;
    this.getJSON = opts.getJSON || function () {
      return Promise.reject(new Error("no transport"));
    };
    this.postJSON = opts.postJSON || this.getJSON;
    this.mounts = {};
    this.destination = "research";
    this.selected = null;
    this.context = {};
    /* PART 348 §348.5: false until the first context arrives. The hub would
     * otherwise print "Cannot read the configuration" for the first paint — the
     * sentence a failed route earns — and then replace it a moment later with the
     * real value. A state that is not yet known is not a failure. */
    this.contextLoaded = false;
    /* The inspector is closed by the reader, not by navigation. `inspectorOpen`
     * is the pane's own state: false is a real choice, so a refresh that
     * re-paints the same surface must not flip it back (that was the "open a
     * panel, close it, the loop re-opened it" loop). A genuine selection of
     * another surface reopens the pane, because the facts belong to the new
     * selection. */
    this.inspectorOpen = true;
    this.inspectorPanel = null;
  }

  /* Close the inspector and let `.pf-main` reclaim the column it occupied.
   * Closing is a layout choice, not a data one: the pane is cleared so no
   * surface is described by facts that stopped being current. The attribute is
   * set on the document element so the stylesheet can switch the three-column
   * grid to two (and hide the pane); a selection removes the attribute and
   * repaints the pane. */
  Shell.prototype.closeInspector = function () {
    this.inspectorOpen = false;
    var rootElement = this.root && this.root.documentElement ? this.root.documentElement : this.root;
    if (rootElement && typeof rootElement.setAttribute === "function") {
      rootElement.setAttribute("data-inspector", "closed");
    }
    if (this.inspectorNode && typeof this.inspectorNode.textContent !== "undefined") {
      this.inspectorNode.textContent = "";
    }
    return true;
  };

  /* Open the inspector (a selection made it current). The attribute is removed
   * so the grid returns to three columns before the pane is repainted. */
  Shell.prototype.openInspector = function () {
    this.inspectorOpen = true;
    var rootElement = this.root && this.root.documentElement ? this.root.documentElement : this.root;
    if (rootElement && typeof rootElement.removeAttribute === "function") {
      rootElement.removeAttribute("data-inspector");
    }
    return true;
  };

  Shell.prototype.initResizers = function () {
    var doc = this.root && this.root.ownerDocument ? this.root.ownerDocument : global.document;
    var layout = (doc && doc.querySelector(".pf-layout")) || this.root.querySelector(".pf-layout");
    if (!layout) return;
    var limits = { rail: [200, 460], inspector: [240, 520] };
    var keys = { rail: "pf-research.rail-w", inspector: "pf-research.inspector-w" };
    function get(k) { try { return Number(global.localStorage.getItem(k) || 0); } catch (e) { return 0; } }
    function set(k, v) { try { global.localStorage.setItem(k, String(v)); } catch (e) { /* private */ } }
    function apply(name, width) {
      var prop = name === "rail" ? "--pf-rail-width" : "--pf-inspector-width";
      if (!width) { layout.style.removeProperty(prop); return; }
      var b = limits[name];
      layout.style.setProperty(prop, Math.max(b[0], Math.min(b[1], Math.round(width))) + "px");
    }
    function wire(id, name, selector, sign) {
      var handle = doc.getElementById(id);
      if (!handle) return;
      apply(name, get(keys[name]));
      handle.addEventListener("dblclick", function () { set(keys[name], 0); apply(name, 0); });
      handle.addEventListener("pointerdown", function (ev) {
        if (global.matchMedia && global.matchMedia("(max-width: 1100px)").matches) return;
        ev.preventDefault();
        var startX = ev.clientX;
        var pane = doc.querySelector(selector);
        if (!pane) return;
        var startWidth = pane.getBoundingClientRect().width;
        handle.classList.add("dragging");
        if (handle.setPointerCapture) handle.setPointerCapture(ev.pointerId);
        function move(e) { apply(name, startWidth + (e.clientX - startX) * sign); }
        function up() {
          handle.classList.remove("dragging");
          var raw = parseInt(layout.style.getPropertyValue(name === "rail" ? "--pf-rail-width" : "--pf-inspector-width"), 10);
          if (raw) set(keys[name], raw);
          handle.removeEventListener("pointermove", move);
          handle.removeEventListener("pointerup", up);
          handle.removeEventListener("pointercancel", up);
        }
        handle.addEventListener("pointermove", move);
        handle.addEventListener("pointerup", up);
        handle.addEventListener("pointercancel", up);
      });
    }
    wire("pf-resizer-rail", "rail", ".pf-rail", 1);
    wire("pf-resizer-inspector", "inspector", ".pf-inspector", -1);
  };

  Shell.prototype.start = function () {
    var nav = global.AdvergeNav;
    if (!nav || !global.AdvergeRail || !global.AdvergeHub) { return false; }
    var self = this;
    this.buildHeader(nav);
    this.buildLayout();
    this.mounts = mountsIn(this.root);
    this.railNode = this.root.querySelector(".pf-rail");
    this.mainNode = this.root.querySelector(".pf-main");
    this.inspectorNode = this.root.querySelector(".pf-inspector");
    this.initResizers();
    /* PART 323 §323.7: selection is what opens a panel, and until now nothing
     * called `select()`. Every rail link is an anchor to `/{destination}#{panel}`
     * and no handler read the hash, so a destination showed its hub and no
     * surface at all. Two listeners close it: one for the hash (deep links,
     * back and forward) and one delegated click for same-page links, which must
     * not reload the document and lose the hub's context. */
    if (global.addEventListener) {
      global.addEventListener("hashchange", function () { self.selectFromHash(); });
      /* PART 337 §337.3: the shell pushed history entries for each
       * destination but never read one back, so Back changed the URL and left
       * the previous page on screen. Re-open the route the browser landed on;
       * `replace` keeps the history stack as the browser wrote it. */
      global.addEventListener("popstate", function () {
        var path = (global.location && global.location.pathname) || "/research";
        self.open(path, { replace: true, reset: !(global.location && global.location.hash) });
        if (global.location && global.location.hash) { self.selectFromHash(); }
      });
    }
    if (this.root && typeof this.root.addEventListener === "function") {
      this.root.addEventListener("click", function (event) { self.handleClick(event); });
    }
    this.open((global.location && global.location.pathname) || "/research", { replace: true });
    /* A locale change repaints the strip in place: the four facts are composed
     * here, and the two static ones (run, workspace) are rewritten from their
     * current value so nothing is invented. */
    if (global.document && global.document.addEventListener) {
      global.document.addEventListener("pf:locale", function () {
        self.paintStripLabels();
        if (self._providerFacts !== undefined) { self.paintProviders(self._providerFacts); }
      });
      /* The workbench streams the run's phase; the strip follows it. One event
       * from the module that already owns the stream — no second EventSource,
       * no polling interval. */
      global.document.addEventListener("pf:run-state", function (event) {
        var detail = (event && event.detail) || {};
        self.paintRunState(detail);
        self.paintRunIndicator(detail);
        self.paintVitalPhase(detail);
      });
    }
    return true;
  };

  /* A panel link is `/{destination}#{panel}`. Intercept it: a full page load
   * would discard the context and re-fetch every route. */
  Shell.prototype.handleClick = function (event) {
    var target = event && event.target;
    var anchor = target && typeof target.closest === "function" ? target.closest("a") : null;
    if (!anchor || anchor.target === "_blank") { return; }
    var href = anchor.getAttribute ? (anchor.getAttribute("href") || "") : "";
    /* A bare in-page anchor (`#main`) belongs to the browser. */
    if (!href || href.charAt(0) === "#") { return; }
    var nav = global.AdvergeNav;
    var path = href;
    var hashPanel = "";
    var hashAt = href.indexOf("#");
    if (hashAt !== -1) {
      path = href.slice(0, hashAt) || "/";
      hashPanel = href.slice(hashAt + 1);
    }
    /* Resolve relative hrefs against the page. Without this, a link written as
     * `research` or the brand's `/research` both fell through to a full page
     * load, which the server answered with its JSON 404. */
    try {
      var resolved = new global.URL(anchor.href, global.location.href);
      if (resolved.origin !== global.location.origin) { return; }
      /* Keep the query string: #/settings/agents?mode=... (and the research
       * /settings?mode=<mode>#agents plan link) carry the selected mode. Dropping
       * it here opened the editor on the first mode instead. */
      path = (resolved.pathname || "/") + (resolved.search || "");
    } catch (error) { /* an older runtime: use the literal href */ }
    var destination = nav && nav.destinationFor ? nav.destinationFor(path) : null;
    if (!destination) { return; }
    if (destination.id === this.destination) {
      if (hashPanel) {
        /* Same destination with a panel: let the browser set the hash. It keeps
         * the surface addressable and `hashchange` does the selection — but only
         * when the page is already ON the destination path. A drill-down route
         * (`/research/sources`) is the same destination and a different
         * document, so letting the anchor through reloaded the console; the
         * rebuilt rail then lost the open "Declared, not in this build" group,
         * and the next four unbuilt items were hidden (measured in Chromium,
         * 2026-11-20). Navigate in-page instead. */
        var here = global.location || {};
        if (here.pathname && here.pathname !== destination.path) {
          if (typeof event.preventDefault === "function") { event.preventDefault(); }
          this.open(destination.path, { reset: true });
          if (global.location) { global.location.hash = hashPanel; }
        }
        return;
      }
      /* A link to the destination itself (the brand, or the active header
       * link) closes the chosen surface and returns to the hub. If it is
       * already the hub, leave history alone: a no-op click must not add a
       * second entry that makes Back look broken. */
      if (typeof event.preventDefault === "function") { event.preventDefault(); }
      var here = global.location || {};
      if (here.pathname === destination.path && !here.hash) { return; }
      this.open(path, { reset: true });
      return;
    }
    if (typeof event.preventDefault === "function") { event.preventDefault(); }
    this.open(path, { reset: !hashPanel });
    if (hashPanel) {
      this.select(hashPanel);
      if (global.location && String(global.location.hash || "").replace(/^#/, "") !== hashPanel) {
        global.location.hash = hashPanel;
      }
    }
  };

  Shell.prototype.selectFromHash = function () {
    var hash = (global.location && global.location.hash) || "";
    var panelId = hash.replace(/^#/, "");
    if (!panelId) { return false; }
    return this.select(panelId);
  };

  /* The header links are in the markup, so the page is navigable before any
   * script runs and a screen reader finds them in document order. This method
   * therefore *binds* the links that exist and only creates one when the markup
   * omits it. Appending unconditionally is what produced ten links for five
   * destinations. */
  Shell.prototype.buildHeader = function (nav) {
    var header = this.root.querySelector(".pf-header");
    if (!header) { return; }
    var existing = header.querySelectorAll("[data-destination]");
    for (var index = 0; index < existing.length; index += 1) {
      this.bindLink(existing[index]);
    }
    if (existing.length) { return; }
    var links = nav.DESTINATIONS.map(function (destination) {
      var anchor = document.createElement("a");
      anchor.href = destination.path;
      anchor.textContent = destination.label;
      anchor.dataset.destination = destination.id;
      anchor.title = destination.label + " — " + destination.description;
      return anchor;
    });
    links.forEach(function (anchor) { header.appendChild(anchor); });
  };

  Shell.prototype.bindLink = function (anchor) {
    /* The click is handled once, by the delegated listener in `start()`. An
     * extra listener here called `open()` for the same event, which pushed two
     * history entries per header click; Back then appeared to do nothing. */
    var id = anchor.dataset.destination;
    if (!id) { return; }
    if (!anchor.getAttribute("title")) {
      var destination = null;
      global.AdvergeNav.DESTINATIONS.forEach(function (item) {
        if (item.id === id) { destination = item; }
      });
      if (destination) {
        anchor.title = destination.label + " — " + destination.description;
      }
    }
  };

  Shell.prototype.buildLayout = function () {
    /* The markup already carries rail/main/inspector; nothing is rebuilt, so a
     * deep link renders the same DOM as a click. */
    return true;
  };

  /* The first surface the rail offers for this destination that this build
   * actually mounts. Order comes from the rail's own tier list, so the default
   * is the same surface the rail puts first — there is no second ordering to
   * keep in step. */
  Shell.prototype.firstBuiltSurface = function (destinationId) {
    var rail = global.AdvergeRail;
    if (!rail || typeof rail.tiersFor !== "function") { return null; }
    var tiers = rail.tiersFor(destinationId) || {};
    var order = (tiers.tier1 || []).slice(0);
    /* `/runs` has three tier-1 surfaces and this build mounts none of them: the
     * panels it does mount sit in a group. Stopping at tier 1 left the page
     * empty on arrival, which is the state the default selection exists to
     * remove, so the walk continues through the rail's own group and advanced
     * order. The result is still "the first surface the rail offers", never a
     * surface the rail does not list. */
    (tiers.groups || []).forEach(function (group) {
      order = order.concat(group.panels || []);
    });
    order = order.concat(tiers.advanced || []);
    for (var index = 0; index < order.length; index += 1) {
      if (this.mounts && this.mounts[order[index]]) { return order[index]; }
    }
    return null;
  };

  Shell.prototype.open = function (path, options) {
    var nav = global.AdvergeNav;
    var destination = nav.destinationFor(path);
    if (!destination) {
      /* A static file server answers with a real file name (/index.html), which
       * is not a destination. Open the default one instead of rendering nothing;
       * the backend serves the same shell for every destination path, so this
       * fallback only ever fires for a file-server host or a typo. */
      destination = nav.destinationFor(nav.DEFAULT_PATH);
      if (!destination) { return false; }
      path = destination.path;
    }
    /* The destination we are leaving. The rail is rebuilt only when this value
     * differs from the new one: a same-destination hash navigation (a rail click)
     * used to rebuild the whole rail, which destroyed the anchor the reader was
     * focused on and dropped keyboard focus to `<body>`. */
    var previousDestination = this.destination;
    this.destination = destination.id;
    var cleanPath = String(path || "").replace(/\/+$/, "") || "/";
    this.drilldown = DRILLDOWNS[cleanPath] || null;
    /* A drill-down is a built surface on its own route. It has no
     * `[data-panel]` container, so `selected` is what carries it to the rail
     * and the inspector; leaving it null left the inspector describing the
     * previous surface (measured on `/research/sources`, 2026-11-23). */
    if (this.drilldown) { this.selected = this.drilldown; }
    /* A deep link (`/settings#settings`) names a panel; the plain destination
     * path does not. Reading it here is what makes the hub's own call to action
     * (`/settings#settings`) open the surface it names. `reset` is the caller
     * saying the hash belongs to the previous surface (the brand and the active
     * header link both mean "the hub of this destination"). */
    var hashPanel = (options && options.reset)
      ? ""
      : ((global.location && global.location.hash) || "").replace(/^#/, "");
    if (hashPanel && nav.PANEL_TO_DESTINATION[hashPanel] === destination.id) {
      this.selected = hashPanel;
    } else {
      this.selected = null;
      /* A destination is a page, and a page showing a hub card and a line
       * telling you to pick something, with three quarters of the viewport
       * blank, is not a page (measured at 1600x1000 on all four destinations
       * that have a built surface, 2026-11-05). Arriving selects the first
       * tier-1 surface this build mounts; the rail still lists the rest and
       * choosing one replaces it. Nothing mounted means the choose-hint stays,
       * which is then the truth. */
      if (!this.drilldown) {
        var first = this.firstBuiltSurface(destination.id);
        if (first) { this.selected = first; }
      }
    }
    if (!(options && options.replace) && global.history && global.history.pushState) {
      /* Keep the drill-down path: rewriting `/research/sources` to `/research`
       * made a reload, a bookmark or a shared link lose the open workspace. */
      global.history.pushState({ destination: destination.id }, "", cleanPath);
    }
    nav.navigate(destination.path, { replace: true });
    /* The progress dock may already be mounted in an otherwise-empty rail on a
     * cold load; the rail still needs its navigation rendered once. Check for
     * rail navigation rather than raw child count. */
    var railBuilt = this.railNode.querySelector(".pf-rail-nav, .pf-rail-filter-row");
    if (previousDestination !== destination.id || !railBuilt) {
      global.AdvergeRail.render(this.railNode, destination.id,
                                { built: builtPanels(this.mounts) });
    }
    if (global.AdvergeProgressDock && typeof global.AdvergeProgressDock.mount === "function") {
      global.AdvergeProgressDock.mount(this.railNode);
    }
    this.renderMain(destination.id);
    /* The inspector is a property of the open surface, not of the destination.
     * Draw it here as well as from `select()` so a drill-down does not show the
     * previous surface's facts until the context fetch resolves. */
    if (this.drilldown) { this.renderInspector(this.drilldown, destination.id); }
    /* `nav.navigate` focuses the main region for screen readers, and a focus
     * scrolls the page. Reset it: a destination is a new page, so it opens at
     * the top — otherwise the hub's first line is clipped on arrival. */
    if (global.scrollTo) { global.scrollTo(0, 0); }
    /* The strip is persistent, so it must not claim a destination the page is
     * not on. A stale label in the strip is worse than no label. */
    var strip = this.root.querySelector("#pf-status-destination");
    if (strip) {
      strip.textContent = tr("status.destination", "destination") + ": " + destination.id;
    }
    this.paintStripLabels();
    this.refresh();
    emitViewChange(this);
    return true;
  };

  /* PART 323 §323.7: the hub is given a payload, or it says it was not.
   *
   * `contextFrom` existed and was tested, and nothing called it: every
   * destination opened by drawing the hub with `{}`, so five pages permanently
   * printed "cannot read <field>" beside data the route was serving. A mapper
   * with no caller is worse than no mapper, because it looks like the wiring is
   * done.
   *
   * A failed fetch yields an empty context — except for Settings, where the
   * route's absence is itself the fact the page must report. */
  Shell.prototype.loadContext = function (destination) {
    var self = this;
    /* The `run:` cell is persistent and says how the engine is doing, so it is
     * repainted on *every* navigation — including destinations with no hub
     * route (Settings, Docs), which return before the hub reads below. Painting
     * it only where a hub route existed left the previous destination's word in
     * place: a run that finished while the operator read Settings still read
     * `running`. One small GET, no stream; a route that does not answer paints
     * `unknown` rather than keeping a value it can no longer support. */
    self.getJSON("/api/v3/research/status").then(function (status) {
      self.paintRunState(unwrap(status));
    }, function () {
      self.paintRunState({ unreadable: true });
    });
    var route = ROUTE_FOR_HUB[destination];
    if (!route) { return Promise.resolve({}); }
    return this.getJSON(route).then(function (payload) {
      var extra = {};
      var waits = [];
      /* The `run:` cell is repainted from the status route by `refresh`, before
       * this function decides whether the destination has a hub route. */
      /* Providers and routing are asked for on every destination: a missing key
       * blocks a run, so "what is waiting" cannot depend on which page the user
       * happens to be on. A failure leaves the facts absent, never zero. */
      waits.push(self.getJSON("/api/v3/providers/status").then(function (status) {
        var body = unwrap(status);
        var totals = body.totals;
        if (totals && typeof totals === "object") {
          if (typeof totals.providers_configured === "number") {
            extra.providers_configured = totals.providers_configured;
          }
          if (typeof totals.keys_missing === "number") {
            extra.providers_missing_key = totals.keys_missing;
          }
          if (typeof totals.keys_present === "number") {
            extra.providers_keys_present = totals.keys_present;
          }
          if (typeof totals.keys_declared === "number") {
            extra.providers_keys_declared = totals.keys_declared;
          }
          if (typeof totals.enabled === "number") { extra.providers_enabled = totals.enabled; }
          if (typeof totals.roster === "number") { extra.providers_roster = totals.roster; }
          if (typeof totals.schedulable === "number") {
            extra.providers_schedulable = totals.schedulable;
          }
        }
        self.paintProviders(extra);
      }).catch(function () {
        self.paintProviders(null);
      }));
      if (destination === "research") {
        /* The shelf count comes from a second route; a failure leaves it absent
         * rather than zero, so the hub prints "cannot read reference_count". */
        waits.push(self.getJSON("/api/v3/references/stats").then(function (stats) {
          var body = unwrap(stats);
          if (typeof body.items === "number") { extra.reference_count = body.items; }
        }).catch(function () {}));
      }
      if (destination === "observatory") {
        /* Health is its own route (see `integrityChecks`). A failure leaves the
         * three facts absent, which the hub already renders as unreadable —
         * never as zero, and never as green. */
        waits.push(self.getJSON("/api/v3/integrity/status").then(function (status) {
          var checks = integrityChecks(unwrap(status));
          var facts = healthFacts(checks);
          extra.health_checks = checks;
          extra.check_count = facts.check_count;
          extra.degraded_checks = facts.degraded_checks;
          extra.unknown_checks = facts.unknown_checks;
          self.healthChecks = checks;
        }).catch(function () {
          self.healthChecks = null;
        }));
      }
      return Promise.all(waits).then(function () {
        return contextFrom(destination, payload, extra);
      });
    }).catch(function () {
      return destination === "settings" ? { settings_read: false } : {};
    });
  };

  /* The strip is persistent, so its provider fact must be recomputed on every
   * arrival. Before PART 324 nothing wrote it: the strip said "providers:
   * unknown" for the lifetime of the page, which reads as a broken probe rather
   * than as "not measured". */
  /* One helper, three lines, same contract as the hub's and the rail's: read the
   * key, fall back to the literal this module already rendered. */
  function tr(key, fallback) {
    var i18n = (typeof global !== "undefined" && global.PeerforgeI18n) ||
               (typeof global !== "undefined" && global.PeerForgeI18n) ||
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

  /* Announce the active destination and central pane so the page-aware rail
   * progress dock can show the work that belongs to this surface. */
  function emitViewChange(shell) {
    if (!global.document || typeof global.document.dispatchEvent !== "function") { return; }
    var detail = {
      destination: shell.destination,
      panel: shell.selected || "",
      drilldown: shell.drilldown || ""
    };
    try {
      if (typeof global.CustomEvent === "function") {
        global.document.dispatchEvent(new global.CustomEvent("pf:view-change", { detail: detail }));
      }
    } catch (err) { void err; }
  }

  /* The strip says "label: value" in four places. The values that come from the
   * record (a destination id, a key count) are names and stay as they are; the
   * two that are words — `idle`, `none` — are translated. Anything else is left
   * exactly as the writer set it, because this function does not own that fact. */
  var STRIP_VALUES = {
    idle: "status.idle",
    none: "status.none"
  };

  Shell.prototype.paintStripLabels = function () {
    if (!this.root || !this.root.querySelector) { return; }
    var self = this;
    [["#pf-status-run", "status.run", "run"],
     ["#pf-status-task", "status.workspace", "workspace"]].forEach(function (pair) {
      var node = self.root.querySelector(pair[0]);
      if (!node) { return; }
      var text = String(node.textContent || "");
      var at = text.indexOf(":");
      if (at < 0) { return; }
      var value = text.slice(at + 1).trim();
      var key = STRIP_VALUES[value];
      node.textContent = tr(pair[1], pair[2]) + ": " + (key ? tr(key, value) : value);
    });
    var destination = this.root.querySelector("#pf-status-destination");
    if (destination) {
      var dText = String(destination.textContent || "");
      var dAt = dText.indexOf(":");
      if (dAt >= 0) {
        destination.textContent = tr("status.destination", "destination") + ":" +
                                  dText.slice(dAt + 1);
      }
    }
  };

  /* `run:` — the persistent run cell. The value comes from the research status
   * route (the phase the engine reports) and from the workbench's live frames,
   * so a running pool shows `running` and a stopped one shows `halted`, never
   * the static `idle` the markup shipped with. An unknown phase is left alone
   * rather than guessed into a word. */
  var RUN_WORDS = {
    running: "running",
    planning: "running", searching: "running", acquiring: "running",
    assessing: "running", binding: "running", reporting: "running",
    queued: "running",
    completed: "idle", idle: "idle",
    aborted: "halted", stopped: "halted", halted: "halted", parked: "halted",
    error: "error", failed: "error"
  };

  Shell.prototype.paintRunState = function (state) {
    var node = this.root && this.root.querySelector
      ? this.root.querySelector("#pf-status-run") : null;
    if (!node) { return; }
    var body = state || {};
    var pipeline = body.pipeline || {};
    var phase = String(body.phase || pipeline.phase || "").trim();
    var live = pipeline.running === true;
    var word = body.unreadable ? "unknown" : (live ? "running" : (RUN_WORDS[phase] || ""));
    /* A cell that cannot be supported is painted as unknown, never left holding
     * a word the record no longer backs. */
    if (!word) { word = "unknown"; }
    node.textContent = tr("status.run", "run") + ": " + tr("status." + word, word);
    node.title = body.unreadable
      ? "Run state — the status route did not answer, so this cell claims nothing"
      : "Run state — " + (phase || word) + ", read from the research status record";
  };

  /* The header's run word and the vitals strip's phase cell follow the same
   * event as the footer. Both were painted once — the header at mount, the
   * strip on load — so a run that finished at 09:04 still read `idle` in the
   * header and `acquiring` in the strip at 09:08 until a full reload. */
  Shell.prototype.paintRunIndicator = function (state) {
    var node = this.root && this.root.querySelector
      ? this.root.querySelector("#pf-run-indicator") : null;
    if (!node) { return; }
    var body = state || {};
    var pipeline = body.pipeline || {};
    var phase = String(body.phase || pipeline.phase || "").trim();
    var live = pipeline.running === true;
    var word = body.unreadable ? "unknown" : (live ? "running" : (RUN_WORDS[phase] || "idle"));
    node.textContent = tr("status." + word, word);
    node.setAttribute("data-state", word);
    node.title = "Current run state — " + (phase || word) +
      ", read from the research status record";
  };

  Shell.prototype.paintVitalPhase = function (state) {
    var body = state || {};
    var phase = String(body.phase || (body.pipeline || {}).phase || "").trim();
    if (!phase) { return; }
    var node = this.root && this.root.querySelector
      ? this.root.querySelector(".pf-vital[data-key='phase'] .pf-vital-value") : null;
    if (!node) { return; }
    node.textContent = tr("vitals.value." + phase, phase);
    node.parentNode.title = "phase: " + phase + " — read from the research status stream";
  };

  Shell.prototype.paintProviders = function (facts) {
    this._providerFacts = facts || null;
    var node = this.root && this.root.querySelector ? this.root.querySelector("#pf-status-providers") : null;
    if (!node) { return; }
    var label = tr("status.providers", "providers");
    if (!facts) {
      node.textContent = label + ": " + tr("status.cannot_read", "cannot read");
      node.title = "Provider status — the route did not answer, so nothing here is a count";
      return;
    }
    if (typeof facts.providers_keys_declared === "number" && facts.providers_keys_declared > 0) {
      node.textContent = label + ": " + facts.providers_keys_present + "/" +
                         facts.providers_keys_declared + " " + tr("status.keys", "keys");
    } else if (typeof facts.providers_configured === "number") {
      var count = facts.providers_configured;
      var configured = tr(plural(count, "status.configured_one",
                                 "status.configured_many"), "configured");
      node.textContent = label + ": " + count + " " + configured;
    } else {
      node.textContent = label + ": " + tr("status.cannot_read", "cannot read");
      return;
    }
    if (typeof facts.providers_enabled === "number" && typeof facts.providers_roster === "number") {
      node.title = "Providers — " + facts.providers_enabled + " of " + facts.providers_roster +
                   " " + plural(facts.providers_roster, "harness enabled",
                                 "harnesses enabled") + ", " +
                   (facts.providers_schedulable || 0) +
                   " schedulable; open Settings → Providers & routing for the table";
    } else {
      node.title = "Providers — open Settings → Providers & routing for the per-harness table";
    }
  };

  Shell.prototype.refresh = function () {
    var self = this;
    var destination = this.destination;
    /* A navigation clears the flag: the context in hand belongs to the previous
     * destination, and its advice is not this destination's. */
    this.contextLoaded = false;
    return this.loadContext(destination).then(function (ctx) {
      /* A navigation that finished while this request was in flight wins: the
       * context belongs to the destination that asked for it. */
      if (self.destination !== destination) { return ctx; }
      self.context = ctx;
      self.contextLoaded = true;
      self.renderMain(destination);
      /* Mount after rendering, not before: `select()` mounts into the node the
       * shell has just placed, and the hub is redrawn from the fresh context. */
      if (self.selected) { self.select(self.selected); }
      return ctx;
    });
  };

  /* PART 348 §348.2. The landing page needs the same three inputs wherever it is
   * drawn, and `compact` is the whole point: a subject is open, so the middle
   * pane belongs to the subject.
   *
   * `surfaceCounts` is computed from two real sources — the rail's own model and
   * the shells' mounts — so "22 surfaces · 10 built" cannot drift from the rail
   * beside it. */
  Shell.prototype.hubDeps = function (destinationId) {
    var rail = global.AdvergeRail;
    if (!rail) { return {}; }
    var tiers = rail.tiersFor(destinationId);
    var built = {};
    builtPanels(this.mounts).forEach(function (panel) { built[panel] = true; });
    var counts = { total: 0, built: 0 };
    var add = function (panel) {
      counts.total += 1;
      if (built[panel]) { counts.built += 1; }
    };
    (tiers.tier1 || []).forEach(add);
    (tiers.groups || []).forEach(function (group) { (group.panels || []).forEach(add); });
    (tiers.advanced || []).forEach(add);
    return {
      tiers: tiers,
      labelFor: rail.labelFor,
      hintFor: rail.hintFor,
      compact: Boolean(this.selected),
      pending: !this.contextLoaded,
      /* PART 356: the hub's "Next" line and its cards read the same mount set the
       * rail splits on, so neither can advertise a surface this build lacks. */
      built: built,
      surfaceCounts: counts
    };
  };

  /* Re-paint the hub for a destination without touching its mounts. `select()`
   * calls it when the destination did not change, so choosing a second surface
   * inside one destination collapses the hub immediately rather than on the next
   * refresh. A different destination goes through open() → refresh() →
   * renderMain(), which paints the hub anyway. */
  Shell.prototype.paintHub = function (destinationId) {
    var hub = global.AdvergeHub;
    var host = this.root.querySelector(
      ".pf-view[data-destination='" + destinationId + "'] .pf-hub-host");
    if (!hub || !host || this.drilldown) { return false; }
    host.textContent = "";
    host.hidden = false;
    return hub.render(host, destinationId, this.context || {}, this.hubDeps(destinationId));
  };

  Shell.prototype.renderMain = function (destinationId) {
    var hub = global.AdvergeHub;
    var rail = global.AdvergeRail;
    if (!hub || !rail) { return; }

    /* The page ships one `.pf-view` per destination inside `.pf-main`, each with
     * its own hub host and mount container. This method therefore *selects*
     * rather than rebuilds: it used to clear `.pf-main`, which deleted every
     * static view along with the curated-sources host, so `/research/sources`
     * rendered an empty page and no panel could ever be reached twice. */
    var views = this.root.querySelectorAll(".pf-view");
    var active = null;
    for (var index = 0; index < views.length; index += 1) {
      var isActive = views[index].dataset.destination === destinationId;
      views[index].hidden = !isActive;
      if (isActive) { active = views[index]; }
    }
    if (!active) { return; }

    var hubHost = active.querySelector(".pf-hub-host");
    var mountsHost = active.querySelector(".pf-mounts");
    var sourcesHost = active.querySelector(".pf-sources-host");
    var drilldown = this.drilldown && sourcesHost ? this.drilldown : null;

    if (hubHost) {
      hubHost.textContent = "";
      hubHost.hidden = Boolean(drilldown);
      if (!drilldown) {
        hub.render(hubHost, destinationId, this.context || {}, this.hubDeps(destinationId));
      }
    }

    if (mountsHost) {
      mountsHost.hidden = Boolean(drilldown);
      this.syncChooseHint(mountsHost, Boolean(drilldown));
      /* One surface at a time. Every panel of a destination stacked under the
       * hub is the page the review called "31 panels": the rail is the index
       * and the selection decides what replaces it. */
      var children = mountsHost.children || [];
      for (var slot = 0; slot < children.length; slot += 1) {
        var node = children[slot];
        var panelId = node.dataset ? node.dataset.panel : null;
        if (!panelId) { continue; }
        node.hidden = !(this.selected && panelId === this.selected);
      }
    }

    if (drilldown) { this.renderDrilldown(drilldown, sourcesHost); }
  };

  /* A drill-down is mounted once per node and refreshed on arrival. The factory
   * is registered by the module that owns the surface, so the shell never
   * imports a feature by name. */
  Shell.prototype.renderDrilldown = function (name, host) {
    if (!host) { return false; }
    var factories = global.AdvergeDrilldowns || {};
    var factory = factories[name];
    if (typeof factory !== "function") {
      host.textContent = "";
      var missing = document.createElement("p");
      missing.className = "pf-choose-line";
      missing.textContent = "The " + name + " surface is not part of this build.";
      missing.title = "Missing surface — " + name + " is registered in the " +
                      "specification but no module registers a factory for it";
      host.appendChild(missing);
      host.hidden = false;
      return false;
    }
    host.hidden = false;
    if (host.dataset && host.dataset.drilldown === name) {
      /* Already mounted: refresh the data, keep the DOM. */
      if (typeof factory.refresh === "function") { factory.refresh(); }
      return true;
    }
    host.textContent = "";
    if (host.dataset) { host.dataset.drilldown = name; }
    return factory(host, { getJSON: this.getJSON, postJSON: this.postJSON });
  };

  /* One line, in the mount area, saying where surfaces come from and that the
   * hub above is the first thing to read. It is created once and toggled, so
   * re-rendering does not stack copies. */
  Shell.prototype.syncChooseHint = function (mountsHost, drilldown) {
    var existing = mountsHost.querySelector(".pf-choose");
    var wanted = !drilldown && !this.selected;
    if (!existing) {
      if (!wanted) { return; }
      var box = document.createElement("section");
      box.className = "pf-choose";
      var line = document.createElement("p");
      line.className = "pf-choose-line";
      line.textContent = "Pick a surface from the rail, or press the button above. " +
                         "This destination keeps its surfaces separate rather than stacking them.";
      line.title = "No surface is open — the rail lists every surface for this " +
                   "destination; choosing one opens it here";
      box.appendChild(line);
      mountsHost.appendChild(box);
      return;
    }
    existing.hidden = !wanted;
  };

  /* The state a destination shows before a surface is chosen. It is not an
   * error and not an empty data set: there is simply nothing to show until the
   * rail or the hub names a panel. */
  Shell.prototype.chooseState = function (destinationId) {
    var box = document.createElement("section");
    box.className = "pf-choose";
    var line = document.createElement("p");
    line.className = "pf-choose-line";
    line.textContent = "Pick a surface from the rail, or press the button above. " +
                       "This destination keeps its surfaces separate rather than stacking them.";
    line.title = "No surface is open — the rail lists every surface on " +
                 destinationId + "; choosing one opens it in place of this line";
    box.appendChild(line);
    return box;
  };

  /* One shared empty state, not 45 blank boxes. It names the destination and
   * the specification Part that defines the surfaces it does not yet mount. */
  Shell.prototype.emptyState = function (destinationId, panelId) {
    var box = document.createElement("section");
    box.className = "pf-panel pf-empty-state";
    var title = document.createElement("h2");
    title.className = "pf-micro";
    var label = panelId && global.AdvergeRail
      ? global.AdvergeRail.labelFor(panelId) : null;
    title.textContent = label
      ? label + " is declared but not mounted in this build"
      : "No panel is mounted for this destination in this build";
    box.appendChild(title);
    var copy = document.createElement("p");
    copy.className = "pf-row-meta";
    copy.textContent = "Neither a rendering module nor a read route is in this build for the " +
      "declared surfaces: measured, 39 of the 57 rail entries name a surface with no mount and " +
      "no /api/v3 route of its own. PART 326 §326.2 says which list a surface is in and PART 343 " +
      "registers the files the specification carries and this build does not, so this page says " +
      "so instead of showing an empty readout.";
    box.appendChild(copy);
    return box;
  };

  /* The inspector is the third column. Until this Part it held two lines —
   * a title and the rail's hint — so 320px of a 1600px page carried a sentence
   * the rail had already said, on every destination. It now carries the surface's
   * own facts, the checks the Observatory measured, and the two addresses that
   * answer for this panel. A group with nothing in it says so in one row rather
   * than disappearing, because an absent group is a fact too. */
  Shell.prototype.renderInspector = function (panelId, destination) {
    var shell = this;
    var host = this.inspectorNode;
    var doc = global.document;
    var rail = global.AdvergeRail;
    if (!host || !doc) { return false; }
    /* A selection is the pane's reason to exist: choose a surface, and the pane
     * opens with that surface's facts — even when the reader closed it a moment
     * before (PART 347: the inspector is a property of the open surface, not a
     * standalone drawer). The refresh loop re-selects the same panel; the pane
     * stays closed, because re-opening a pane the reader closed would be a
     * behaviour the reader cannot switch off. */
    if (!this.inspectorOpen) {
      if (this.inspectorPanel === panelId) { return false; }
      this.openInspector();
    }
    this.inspectorPanel = panelId;
    host.textContent = "";

    var close = doc.createElement("button");
    close.type = "button";
    close.className = "pf-inspector-close";
    close.textContent = "✕";
    close.setAttribute("aria-label", tr("inspector.close", "Close the inspector"));
    close.title = tr("inspector.close", "Close the inspector") +
                  " — the middle pane takes the width back; choosing a surface reopens it";
    close.addEventListener("click", function () { shell.closeInspector(); });
    host.appendChild(close);

    var title = doc.createElement("h2");
    title.className = "pf-inspector-title";
    title.textContent = rail ? rail.labelFor(panelId) : panelId;
    host.appendChild(title);
    var hint = doc.createElement("p");
    hint.className = "pf-row-meta";
    hint.textContent = rail ? rail.hintFor(panelId) : "";
    // The inspector is narrow and a destination hint can exceed it. The row is
    // allowed to clip, but the full sentence must stay reachable: a truncated
    // "…Open when" with no title is a dead value (measured on /settings,
    // 2026-11-19). The attribute is the reader's path, not a second rendering.
    hint.setAttribute("title", hint.textContent);
    host.appendChild(hint);

    function group(label, count) {
      var head = doc.createElement("h3");
      head.className = "pf-micro";
      var name = doc.createElement("span");
      name.textContent = label;
      head.appendChild(name);
      if (count !== null && count !== undefined) {
        var badge = doc.createElement("span");
        badge.className = "pf-micro-count";
        badge.textContent = String(count);
        head.appendChild(badge);
      }
      host.appendChild(head);
      return host;
    }

    function row(parent, label, value, tone) {
      var line = doc.createElement("div");
      line.className = "pf-inspector-row" + (tone ? " pf-tone-" + tone : "");
      var name = doc.createElement("span");
      name.className = "pf-inspector-name";
      name.textContent = label;
      var fact = doc.createElement("span");
      fact.className = "pf-inspector-value";
      fact.textContent = value;
      line.appendChild(name);
      line.appendChild(fact);
      parent.appendChild(line);
      return line;
    }

    function routeModelDestination(panel) {
      var model = global.AdvergeNav;
      return (model && model.PANEL_TO_DESTINATION && model.PANEL_TO_DESTINATION[panel]) ||
             "observatory";
    }

    /* The status/stream addresses are API reads, not pages. A plain anchor
     * navigated the whole console (and the Tauri webview) to raw JSON; the
     * screenshot that prompted this fix was `/api/v3/settings/config` filling
     * the native window. A button opens the same bytes in a read-only drawer,
     * so the console is never replaced by a JSON document. */
    function linkRow(parent, label, href) {
      var line = doc.createElement("button");
      line.type = "button";
      line.className = "pf-inspector-row pf-inspector-link";
      line.setAttribute("data-api-read", href);
      line.title = "Read " + href + " in the console; this is an API route, not a page";
      var name = doc.createElement("span");
      name.className = "pf-inspector-name";
      name.textContent = label;
      var fact = doc.createElement("span");
      fact.className = "pf-inspector-value";
      fact.textContent = href;
      line.appendChild(name);
      line.appendChild(fact);
      line.addEventListener("click", function () { openApiReader(href, label); });
      parent.appendChild(line);
      return line;
    }

    function apiReader() {
      var found = doc.getElementById("pf-api-reader");
      if (found) { return found; }
      var dialog = doc.createElement("dialog");
      dialog.id = "pf-api-reader";
      dialog.className = "pf-api-reader";
      dialog.setAttribute("aria-label", "API response");
      var head = doc.createElement("div");
      head.className = "pf-api-reader-head";
      var title = doc.createElement("strong");
      title.className = "pf-api-reader-title";
      var path = doc.createElement("code");
      path.className = "pf-api-reader-path";
      var close = doc.createElement("button");
      close.type = "button";
      close.className = "pf-api-reader-close";
      close.textContent = "Close";
      close.title = "Close the API reader and return to the console";
      close.addEventListener("click", function () { dialog.close(); });
      head.appendChild(title);
      head.appendChild(path);
      head.appendChild(close);
      var pre = doc.createElement("pre");
      pre.className = "pf-api-reader-body";
      pre.setAttribute("tabindex", "0");
      var foot = doc.createElement("div");
      foot.className = "pf-api-reader-foot";
      var copy = doc.createElement("button");
      copy.type = "button";
      copy.className = "pf-api-reader-copy";
      copy.textContent = "Copy JSON";
      copy.title = "Copy the response text";
      copy.addEventListener("click", function () {
        var text = pre.textContent || "";
        if (global.navigator && global.navigator.clipboard) {
          global.navigator.clipboard.writeText(text).then(function () {
            copy.textContent = "Copied";
            global.setTimeout(function () { copy.textContent = "Copy JSON"; }, 1500);
          }).catch(function () { copy.textContent = "Select the text to copy"; });
        } else {
          copy.textContent = "Select the text to copy";
        }
      });
      foot.appendChild(copy);
      dialog.appendChild(head);
      dialog.appendChild(pre);
      dialog.appendChild(foot);
      doc.body.appendChild(dialog);
      return dialog;
    }

    function openApiReader(href, label) {
      var dialog = apiReader();
      var title = dialog.querySelector(".pf-api-reader-title");
      var path = dialog.querySelector(".pf-api-reader-path");
      var pre = dialog.querySelector(".pf-api-reader-body");
      title.textContent = label === "stream" ? "API stream" : "API response";
      path.textContent = href;
      pre.textContent = "Reading…";
      if (typeof dialog.showModal === "function") { dialog.showModal(); }
      else { dialog.setAttribute("open", "open"); }
      global.fetch(href, { headers: { Accept: "application/json" }, cache: "no-store" })
        .then(function (res) { return res.text().then(function (text) { return { ok: res.ok, status: res.status, text: text }; }); })
        .then(function (res) {
          var text = res.text;
          try { text = JSON.stringify(JSON.parse(text), null, 2); } catch (err) { /* keep text */ }
          pre.textContent = res.ok ? text : "HTTP " + res.status + "\n\n" + text;
        })
        .catch(function (err) {
          pre.textContent = "Could not read " + href + ": " + ((err && err.message) || err);
        });
    }

    group(tr("inspector.status", "Status"), null);
    row(host, "destination", destination);
    row(host, "surface", panelId);
    var mounted = Boolean(this.mounts[panelId]) || this.drilldown === panelId;
    row(host, "mount", mounted ? "mounted" : "declared, not mounted",
        mounted ? "ok" : "unknown");

    /* Placement and feed edges are architecture, not a fact about where the
     * user is; printed inline they outweighed Status and Health. They sit in
     * one disclosure. Health probes and the route links stay visible: they are
     * the measured state and the API a reader can open. */
    var inspectorHost = host;

    var checks = this.healthChecks ||
                 (this.context && this.context.health_checks) || null;
    if (!checks) {
      group(tr("inspector.health", "Health"), null);
      row(host, "checks", "not measured on this destination", "unknown");
    } else {
      var bad = 0;
      checks.forEach(function (check) { if (check.state !== "ok") { bad += 1; } });
      group(tr("inspector.health", "Health"), checks.length);
      checks.forEach(function (check) {
        var line = row(host, check.name, check.value, check.state);
        /* PART 358 §358.7: a check that is not green carries the verb that
         * answers it. The verb is a link, because a repair you cannot open is a
         * suggestion. A green row prints no verb: there is nothing to repair. */
        if (check.action && check.state !== "ok") {
          line.className += " pf-inspector-action";
          var verb = doc.createElement("a");
          verb.className = "pf-check-action";
          verb.href = check.target ? "/" + (routeModelDestination(check.target)) + "#" + check.target : "#";
          verb.textContent = check.action;
          verb.title = check.action + (check.target ? " — opens " + check.target : "");
          line.appendChild(verb);
        }
      });
      if (bad === 0) {
        row(host, "verdict", "all " + checks.length + " measured and green", "ok");
      } else {
        row(host, "verdict", bad + " of " + checks.length + " not green", "unknown");
      }
    }

    /* PART 356: the group printed `/api/v3/<panel>/status` and `/stream` for
     * every panel, derived from its id. Measured, that path is served for twelve
     * of the eighteen built surfaces and for none of the thirty-nine declared
     * ones, so the group advertised 45 addresses that answer 404. It now prints
     * the route the build actually serves, and says `none` when it serves one
     * under neither address. */
    var routeModel = global.AdvergeNav || {};
    var statusPath = (routeModel.PANEL_STATUS || {})[panelId] || null;
    var streamPath = (routeModel.PANEL_STREAM || {})[panelId] || null;

    /* PART 358 §358.3: the integration groups. A rail says where a surface sits;
     * it never says what it reads or what reads it. These two groups are the
     * structure the page is actually built out of — and they are links, because a
     * dependency a reader cannot walk is a sentence, not a structure. */
    var placement = routeModel.placementFor ? routeModel.placementFor(panelId) : null;
    var feeds = routeModel.feedsFor
      ? routeModel.feedsFor(panelId, Object.keys(this.mounts || {}))
      : null;
    if (placement || feeds) {
      var diag = doc.createElement("details");
      diag.className = "pf-inspector-diag";
      var diagSummary = doc.createElement("summary");
      diagSummary.textContent = "Diagnostics";
      diag.appendChild(diagSummary);
      inspectorHost.appendChild(diag);
      host = diag;
    }
    if (placement) {
      group(tr("inspector.placement", "Placement"), null);
      row(host, "mode", placement.mode,
          placement.mode === "standalone" ? "ok" : "unknown");
      if (placement.parent) {
        var parentDest = routeModelDestination(placement.parent);
        var line = linkRow(host, "parent",
                           "/" + parentDest + "#" + placement.parent);
        var parentValue = line.querySelector(".pf-inspector-value");
        if (parentValue) {
          parentValue.textContent = (global.AdvergeRail && global.AdvergeRail.labelFor
            ? global.AdvergeRail.labelFor(placement.parent) : placement.parent);
        }
      }
      var childPanels = routeModel.nestedUnder ? routeModel.nestedUnder(panelId) : [];
      if (childPanels.length) {
        row(host, "sections", String(childPanels.length), "muted");
      }
    }

    if (feeds) {
      var incoming = feeds["in"] || [];
      var outgoing = feeds.out || [];
      group(tr("inspector.feeds_in", "Feeds in"), incoming.length);
      if (!incoming.length) { row(host, "reads", tr("inspector.root_surface", "nothing — this is a root surface"), "ok"); }
      incoming.forEach(function (edge) {
        feedRow(host, edge, "in");
      });
      group(tr("inspector.feeds_out", "Feeds out"), outgoing.length);
      if (!outgoing.length) { row(host, "feeds", tr("inspector.nothing_consumes", "nothing consumes it"), "unknown"); }
      outgoing.forEach(function (edge) {
        feedRow(host, edge, "out");
      });
    }

    host = inspectorHost;
    group(tr("inspector.links", "Links"), null);
    if (statusPath) { linkRow(host, "status", statusPath); }
    if (streamPath) { linkRow(host, "stream", streamPath); }
    if (!statusPath && !streamPath) {
      row(host, "route", "none under /api/v3/" + panelId, "unknown");
    }
    return true;
  };

  /* One feed edge: an arrow that says which way the dependency runs, the panel's
   * label, and its route. A declared-but-unmounted edge is printed with its word
   * rather than as a dead link. */
  function feedRow(parent, edge, direction) {
    var doc = global.document;
    var rail = global.AdvergeRail;
    var nav = global.AdvergeNav;
    var label = rail && rail.labelFor ? rail.labelFor(edge.panel) : edge.panel;
    var destination = edge.destination || (nav && nav.PANEL_TO_DESTINATION
      ? nav.PANEL_TO_DESTINATION[edge.panel] : null);
    var href = "/" + (destination || "research") + "#" + edge.panel;
    var line = doc.createElement(edge.mounted ? "a" : "div");
    line.className = "pf-feed-row";
    line.dataset.direction = direction;
    if (edge.mounted) {
      line.href = href;
    } else {
      line.title = label + " — declared, not mounted in this build";
    }
    var arrow = doc.createElement("span");
    arrow.className = "pf-feed-arrow";
    arrow.textContent = direction === "in" ? "←" : "→";
    var name = doc.createElement("span");
    name.className = "pf-feed-name";
    name.textContent = label + (edge.mounted ? "" : " (not mounted)");
    var where = doc.createElement("span");
    where.className = "pf-feed-href";
    where.textContent = destination || "?";
    line.appendChild(arrow);
    line.appendChild(name);
    line.appendChild(where);
    parent.appendChild(line);
    return line;
  }

  Shell.prototype.select = function (panelId) {
    var nav = global.AdvergeNav;
    var destination = nav.PANEL_TO_DESTINATION[panelId];
    if (!destination) { return false; }
    /* The workspace is already open on its own route; re-entering it from the
     * refresh loop would push a second history entry for the same surface. The
     * inspector still has to follow it: the refresh loop calls `select()` with
     * the drill-down id and would otherwise leave the previous surface's facts. */
    if (this.drilldown === panelId) {
      emitViewChange(this);
      this.renderInspector(panelId, destination);
      return true;
    }
    var drillPath = drilldownPathFor(panelId);
    if (drillPath) { return this.open(drillPath); }
    this.selected = panelId;
    if (destination !== this.destination) {
      this.open("/" + destination);
    } else {
      this.paintHub(destination);
    }
    var node = this.mounts[panelId];
    this.renderInspector(panelId, destination);
    var mountsHost = this.root.querySelector(".pf-view[data-destination='" + destination + "'] .pf-mounts");
    if (mountsHost) { this.syncChooseHint(mountsHost, Boolean(this.drilldown)); }
    if (node) {
      node.hidden = false;
      if (mountsHost) {
        var stale = mountsHost.querySelector(".pf-empty-state");
        if (stale && stale.parentNode) { stale.parentNode.removeChild(stale); }
      }
      // PART 319 §319.2: the shell owns the container, the module owns its
      // contents. Mount is idempotent per node, so re-selecting is free.
      var modules = global.AdvergePanelModules;
      if (modules && typeof modules.mount === "function") {
        modules.mount(panelId, node, { getJSON: this.getJSON, postJSON: this.postJSON });
      }
    } else if (mountsHost) {
      /* PART 326: a declared panel with no mount is not a blank page. The rail
       * says which entries those are; choosing one still has to explain itself
       * in the place the panel would have rendered. */
      var existing = mountsHost.querySelector(".pf-empty-state");
      if (!existing) {
        mountsHost.appendChild(this.emptyState(destination, panelId));
      } else {
        var heading = existing.querySelector ? existing.querySelector("h2") : null;
        if (heading && global.AdvergeRail) {
          heading.textContent = global.AdvergeRail.labelFor(panelId) +
            " is declared but not mounted in this build";
        }
      }
    }
    emitViewChange(this);
    return true;
  };

  var api = {
    ROUTE_FOR_HUB: ROUTE_FOR_HUB,
    FLAT_FIELDS: FLAT_FIELDS,
    ALIASES: ALIASES,
    contextFrom: contextFrom,
    integrityChecks: integrityChecks,
    healthFacts: healthFacts,
    mountsIn: mountsIn,
    builtPanels: builtPanels,
    drilldownPathFor: drilldownPathFor,
    Shell: Shell
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    global.AdvergeShell = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
