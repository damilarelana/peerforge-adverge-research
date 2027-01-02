/* PeerForge Adverge — rail tiering and panel labels (PART 316).
 *
 * Why this file exists
 * --------------------
 * PART 313 gave every panel exactly one destination but left the destination
 * rail as a flat list of 26 ids for Observatory and 12 for Runs. A flat rail is
 * the same "wall" the destination model removed, one level down. This module
 * classifies every rail id into exactly one tier and renders the rail from that
 * classification:
 *
 *   tier 1    always visible, at most six per destination
 *   group     a named collapsible block, closed by default, header carries a count
 *   advanced  one disclosure at the foot of the rail
 *   consumer  a status-strip mount, not a navigable panel
 *
 * PART 326 adds one more shape: panels the specification names but no module
 * mounts here are moved into a single collapsed "Declared, not in this build"
 * group. They are not deleted from the rail — the map stays available — but a
 * first visit shows only the surfaces that can actually open. The build state
 * comes from the shell's computed mounts (`state.built`), never from a second
 * hand-maintained list that would drift away from the page.
 *
 * The partition is total: `validate()` fails if any rail id from
 * `AdvergeNav.RAIL_ORDER` is unclassified, classified twice, or placed in a
 * destination that does not own it. A panel is therefore never silently
 * dropped from the rail by a tier edit.
 *
 * Every rendered control carries `title` naming what it does and when to use
 * it (PART 316 §316.5). The strings live in LABEL and HINT so the tooltip gate
 * can read them without parsing rendered DOM.
 *
 * Dependency-free. The DOM mount is guarded, so a Node import never touches
 * `document`.
 */
(function (global) {
  "use strict";

  /* Tier 1 — the panels a user needs on arrival. Six is the cap; the
   * destinations below use two or three because a rail is scanned, not read. */
  var TIER1 = {
    research: ["research", "sources"],
    runs: ["pipeline-status", "approvals", "trace-view"],
    library: ["docs", "reports", "search"],
    observatory: ["observability", "budget-view", "integrity"],
    settings: ["settings", "matrix-config"]
  };

  /* Tier 2 — named groups, closed by default. Group names carry the
   * consequence, never the subsystem codename. */
  var GROUPS = {
    research: [
      { id: "feeds", label: "External feeds", panels: ["ingest"] }
    ],
    runs: [
      { id: "agents", label: "Agents and collaboration",
        panels: ["agents-view", "subagent-tree", "collab", "admission"] }
    ],
    library: [
      { id: "knowledge", label: "Knowledge",
        panels: ["compounding", "importance", "c4"] }
    ],
    observatory: [
      { id: "learning", label: "Learning",
        panels: ["pattern-observatory", "blind-spot", "blindspot-atlas",
                 "afee", "jev", "phc"] },
      { id: "quality", label: "Quality",
        panels: ["quality", "fidelity", "roofline", "odx", "mi",
                 "optimization"] },
      { id: "platform", label: "Platform",
        panels: ["architecture", "distributed", "chaos", "testing",
                 "security", "security-supply-chain", "governance", "bus"] }
    ],
    settings: [
      { id: "platform", label: "Platform",
        panels: ["dx", "deployment"] }
    ]
  };

  /* Tier 3 — occasional and diagnostic. One disclosure, never a group. */
  var ADVANCED = {
    research: ["idea-rl", "hybrid", "magero", "autoresearcher"],
    runs: ["speedrun-view", "a2a-view", "continuity-view", "activity",
           "workflow"],
    library: ["env-synth", "formalization", "scheduled-compaction", "sessions",
              "skill-distill"],
    observatory: [],
    settings: []
  };

  /* Mounts that render into the persistent strip. They are listed in
   * `AdvergeNav.RAIL_ORDER` for provenance and are deliberately not links: a
   * navigation entry named "status-strip" points at nothing a user can open. */
  var CONSUMERS = ["metrics-rail", "status-strip", "bottom-cards"];

  /* Human labels. A rail that prints `pattern-observatory` is a slug, not a
   * navigation item. */
  var LABEL = {
    observability: "Observability",
    research: "Ask and run",
    sources: "Curated sources",
    collab: "Collaboration",
    "security-supply-chain": "Supply chain",
    distributed: "Distributed inference",
    dx: "Developer tools",
    chaos: "Chaos drills",
    docs: "Documents",
    testing: "Test suites",
    deployment: "Deployment",
    admission: "Run admission",
    "scheduled-compaction": "Scheduled compaction",
    integrity: "Integrity",
    architecture: "Architecture",
    compounding: "Reusable findings",
    "env-synth": "Environment builder",
    "idea-rl": "Idea ranking",
    hybrid: "Decision routing",
    afee: "Admission scoring",
    "metrics-rail": "Metrics rail",
    "status-strip": "Status strip",
    "bottom-cards": "Bottom cards",
    settings: "Configuration",
    odx: "Edge-case exploration",
    roofline: "Compute limits",
    fidelity: "Output fidelity",
    quality: "Quality gates",
    "pattern-observatory": "Recurring patterns",
    "blind-spot": "Blind spots",
    magero: "Improvement loop",
    security: "Security",
    formalization: "Proof checks",
    mi: "Maintainability",
    optimization: "Optimization",
    "matrix-config": "Provider matrix",
    "agents-view": "Agents",
    "subagent-tree": "Agent tree",
    "trace-view": "Trace",
    "pipeline-status": "Pipeline status",
    autoresearcher: "Autonomous search",
    "blindspot-atlas": "Coverage map",
    "continuity-view": "Session continuity",
    "budget-view": "Budget",
    "speedrun-view": "Fast runs",
    "a2a-view": "Agent messages",
    jev: "Decision sources",
    governance: "Run rules",
    bus: "Shared state",
    phc: "Prompt cache",
    importance: "Importance",
    c4: "Architecture diagrams",
    ingest: "External feeds",
    sessions: "Sessions",
    activity: "Activity",
    reports: "Reports",
    "skill-distill": "Skill distillation",
    search: "Search",
    approvals: "Approvals",
    workflow: "Workflow"
  };

  /* One sentence per panel: what it shows and when to open it. This is the
   * tooltip text. Keep under 100 characters so it renders without truncation. */
  var HINT = {
    observability: "Health, throughput and cost for every run. Open when a number looks wrong.",
    research: "Describe what to investigate, pick a mode and start the run.",
    sources: "Files, images and links you vouch for. Open when the work needs your references.",
    collab: "Peer sessions and shared branches. Open when another operator is working here.",
    "security-supply-chain": "Dependency and feed risk. Open before shipping generated code.",
    distributed: "Remote inference workers and their state. Open when a local GPU is short.",
    dx: "Linters, formatters and editor hooks. Open when generated code will not build.",
    chaos: "Fault-injection results. Open after an unexplained failure.",
    docs: "Generated wiki and reports. Open to read what the last run produced.",
    testing: "Test suites and their last verdicts. Open when verification is red.",
    deployment: "Packaging and install targets. Open only when you are shipping.",
    admission: "Which candidates entered the run and why. Open when something was rejected.",
    "scheduled-compaction": "Compaction jobs and their schedule. Open when memory cost climbs.",
    integrity: "Invariant checks and drift. Open when a result contradicts an earlier one.",
    architecture: "Module map and dependency direction. Open when planning a change.",
    compounding: "Reusable findings from past runs. Open before starting similar work.",
    "env-synth": "Synthetic environments for a task. Open for benchmark-style work.",
    "idea-rl": "Idea ranking by expected value. Open when choosing between directions.",
    hybrid: "Decision routing between rules and the model. Diagnose an unexpected choice.",
    afee: "Admission and fitness scores. Open when a score looks too high.",
    "metrics-rail": "Inline per-panel metrics. Rendered in the strip, not opened.",
    "status-strip": "Persistent run facts. Rendered in the strip, not opened.",
    "bottom-cards": "Run summary cards. Rendered in the strip, not opened.",
    settings: "Every key in six sections, plus the provider records you author here. Open when a default is wrong.",
    odx: "Edge-case variants beyond the usual path. Open when results cluster too tightly.",
    roofline: "Compute and memory ceilings. Open when a kernel is unexpectedly slow.",
    fidelity: "Fidelity of reconstructed results. Open when outputs drift from inputs.",
    quality: "Gate thresholds and their pass rates. Open to tighten or relax a gate.",
    "pattern-observatory": "Recurring patterns across runs. Open to see what repeats.",
    "blind-spot": "Known gaps in coverage. Open when a claim has no evidence.",
    magero: "Improvement loops, blind and informed. Open to review a proposed change.",
    security: "Permission and sandbox posture. Open before enabling a new tool.",
    formalization: "Proof obligations and their status. Open when a claim needs a proof.",
    mi: "Maintainability index per module. Open when a file is hard to change.",
    optimization: "Applied speed and cost changes. Open to see what tuning is active.",
    "matrix-config": "Harness to provider mapping. Open to point a harness at another model.",
    "agents-view": "Every agent in the run. Open to inspect one agent's transcript.",
    "subagent-tree": "Subagent hierarchy. Open when a child agent misbehaves.",
    "trace-view": "Ordered decision trace. Open to explain why a step happened.",
    "pipeline-status": "Current phase, round and stage. Open while a run is in flight.",
    autoresearcher: "Autonomous research loop state. Open when discovery stalls.",
    "blindspot-atlas": "Gap map by region. Open to choose the next thing to cover.",
    "continuity-view": "Continuity artifacts across sessions. Open to resume prior work.",
    "budget-view": "Spend against the cap. Open before starting an expensive run.",
    "speedrun-view": "Fast-path timings. Open when latency matters more than depth.",
    "a2a-view": "Agent to agent messages. Open to trace a disagreement.",
    jev: "Decision sources and citations. Open when a claim needs its source.",
    governance: "Rules that bind a run. Open to see which rule blocked an action.",
    bus: "Shared state events. Open when two surfaces disagree about the same fact.",
    phc: "Prompt cache hits and misses. Open when cost per run rises.",
    importance: "Retention scores for artifacts. Open before compacting memory.",
    c4: "Generated architecture diagrams. Open when onboarding or documenting.",
    ingest: "Technical feeds: OpenAPI, RFC, CVE, OSV. Open to refresh a feed.",
    sessions: "Saved sessions. Open to reopen a past run.",
    activity: "Session frequency by day and hour. Open to see when work happens.",
    reports: "Generated reports. Open to publish or compare.",
    "skill-distill": "Candidate skills from repeated work. Open to promote or reject one.",
    search: "Full-text search over sessions and artifacts. Open with a phrase.",
    approvals: "Actions waiting for your decision. Open when the rail badge shows a count.",
    workflow: "Saved workflow definitions. Open to change the step order."
  };

  var DEFAULT_HINT = "Open this panel.";

  /* The label table stays the English fallback it has always been; the
   * catalogue answers first. A rail that prints its own literals is a rail
   * that ignores the language switch above it — the labels were the one part
   * of this module `tr()` never reached, so French pages carried an English
   * list under a French heading. */
  function labelFor(panel) {
    return tr("rail.surface." + panel, LABEL[panel] || String(panel).replace(/[-_]/g, " "));
  }

  function hintFor(panel) {
    return HINT[panel] || DEFAULT_HINT;
  }

  function tiersFor(destinationId) {
    var groups = (GROUPS[destinationId] || []).map(function (group) {
      return {
        id: group.id,
        label: group.label,
        count: group.panels.length,
        panels: group.panels.slice()
      };
    });
    return {
      tier1: (TIER1[destinationId] || []).slice(),
      groups: groups,
      advanced: (ADVANCED[destinationId] || []).slice()
    };
  }

  function isConsumer(panel) {
    return CONSUMERS.indexOf(panel) !== -1;
  }

  /* Total partition check against the navigation model. `nav` is
   * `AdvergeNav` (or any object exposing RAIL_ORDER and PANEL_TO_DESTINATION),
   * so this file never imports the shell and the shell never imports this file. */
  function validate(nav) {
    var errors = [];
    if (!nav || !nav.RAIL_ORDER || !nav.PANEL_TO_DESTINATION) {
      return { ok: false, errors: ["nav model missing RAIL_ORDER or PANEL_TO_DESTINATION"] };
    }
    var destinations = Object.keys(nav.RAIL_ORDER);
    destinations.forEach(function (destination) {
      var rail = nav.RAIL_ORDER[destination] || [];
      var tiers = tiersFor(destination);
      var seen = {};
      var mark = function (panel, where) {
        if (!panel) { return; }
        if (seen[panel]) {
          errors.push(panel + " classified twice in " + destination +
                      " (" + seen[panel] + " and " + where + ")");
          return;
        }
        seen[panel] = where;
        var owner = nav.PANEL_TO_DESTINATION[panel];
        if (owner !== destination) {
          errors.push(panel + " attributed to " + destination + " but owned by " + owner);
        }
      };
      if (tiers.tier1.length > 6) {
        errors.push(destination + " has " + tiers.tier1.length +
                    " tier-1 entries; the cap is 6");
      }
      tiers.tier1.forEach(function (panel) { mark(panel, "tier1"); });
      tiers.groups.forEach(function (group) {
        if (!group.panels.length) {
          errors.push(destination + " group " + group.id + " is empty");
        }
        group.panels.forEach(function (panel) { mark(panel, "group:" + group.id); });
      });
      tiers.advanced.forEach(function (panel) { mark(panel, "advanced"); });
      rail.forEach(function (panel) {
        if (isConsumer(panel)) {
          if (seen[panel]) {
            errors.push(panel + " is a strip consumer and is also classified in " + seen[panel]);
          }
          return;
        }
        if (!seen[panel]) {
          errors.push(destination + " rail id unclassified: " + panel);
        }
      });
      Object.keys(seen).forEach(function (panel) {
        if (rail.indexOf(panel) === -1 && !isConsumer(panel)) {
          errors.push(panel + " classified under " + destination + " but absent from RAIL_ORDER");
        }
      });
    });
    Object.keys(TIER1).forEach(function (destination) {
      if (destinations.indexOf(destination) === -1) {
        errors.push("tier table names unknown destination: " + destination);
      }
    });
    return { ok: errors.length === 0, errors: errors };
  }

  /* Compact description used by tests and by the command palette index. */
  function summarize(destinationId) {
    var tiers = tiersFor(destinationId);
    var parts = [];
    parts.push(tiers.tier1.length + " visible");
    tiers.groups.forEach(function (group) {
      parts.push(group.label + " " + group.count);
    });
    parts.push(tiers.advanced.length + " advanced");
    return parts.join(" · ");
  }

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

  function link(document, panel, destination, unbuilt) {
    var node = document.createElement("a");
    node.className = unbuilt ? "pf-rail-link pf-rail-unbuilt-link" : "pf-rail-link";
    node.href = "/" + destination + "#" + panel;
    node.dataset.panel = panel;
    /* PART 358 §358.4: the rail honours the placement taxonomy. A surface
     * declared `nested` keeps its own address but is drawn one level in under
     * the page that owns it, so the rail's shape and the inspector's `mode` row
     * cannot tell two different stories about the same surface. The declaration
     * is read from nav.js, never repeated here. */
    var nav = global.AdvergeNav;
    var placement = nav && nav.placementFor ? nav.placementFor(panel) : null;
    if (placement) {
      node.dataset.placement = placement.mode;
      if (placement.mode === "nested") {
        node.className += " pf-rail-nested";
        if (placement.parent) { node.dataset.parent = placement.parent; }
      }
    }
    var sections = nav && nav.nestedUnder ? nav.nestedUnder(panel).length : 0;
    node.title = (unbuilt
      ? tr("rail.unbuilt_hint", "Declared, not built") + " — " + labelFor(panel)
      : labelFor(panel)) + " — " + hintFor(panel) +
      (placement && placement.mode === "nested" && placement.parent
        ? " (" + tr("rail.nested_in", "a section of") + " " + labelFor(placement.parent) + ")"
        : "") +
      (sections
        ? " (" + sections + " " + plural(sections,
            tr("rail.sections.one", "section inside"),
            tr("rail.sections.many", "sections inside")) + ")"
        : "");
    var name = document.createElement("span");
    name.className = "pf-rail-link-label";
    name.textContent = labelFor(panel);
    node.appendChild(name);
    return node;
  }

  /* Which rail ids have a mount in this build. `state.built` is the shell's
   * computed set. When it is absent, a real page is read once from its
   * `[data-panel]` nodes. When even that is absent (a Node import with no DOM),
   * the build state is unknowable and nothing is hidden, so a standalone model
   * test keeps the full rail. */
  function builtSet(state) {
    if (state && state.built) {
      var given = {};
      if (Array.isArray(state.built)) {
        for (var i = 0; i < state.built.length; i += 1) { given[state.built[i]] = true; }
      } else {
        Object.keys(state.built).forEach(function (panel) {
          if (state.built[panel]) { given[panel] = true; }
        });
      }
      return given;
    }
    if (!global.document || typeof global.document.querySelectorAll !== "function") {
      return null;
    }
    var nodes = global.document.querySelectorAll("[data-panel]");
    if (!nodes || !nodes.length) { return null; }
    var found = {};
    for (var j = 0; j < nodes.length; j += 1) {
      if (nodes[j].dataset && nodes[j].dataset.panel) {
        found[nodes[j].dataset.panel] = true;
      }
    }
    return found;
  }

  function split(panels, built, intoUnbuilt) {
    if (!built) { return panels.slice(); }
    return panels.filter(function (panel) {
      if (built[panel]) { return true; }
      intoUnbuilt.push(panel);
      return false;
    });
  }

  function disclosure(document, kind, label, count, hint, key) {
    var details = document.createElement("details");
    details.className = "pf-rail-" + kind;
    /* A stable key, so a repaint can put the disclosure back the way the reader
     * left it (see `savedRailState`). Without a key the only identity a block has
     * is its position, and position changes when a surface mounts. */
    details.dataset.railKey = key || kind;
    var summary = document.createElement("summary");
    summary.title = hint;
    var text = document.createElement("span");
    text.textContent = label;
    summary.appendChild(text);
    var badge = document.createElement("span");
    badge.className = "pf-rail-count";
    badge.textContent = String(count);
    summary.appendChild(badge);
    details.appendChild(summary);
    return details;
  }

  /* Render the rail. `state` may carry `{advancedOpen, openGroups, built}`;
   * anything not supplied is closed, which is the default posture. `built` is
   * the shell's list of panel ids with a mount; ids absent from it are collected
   * into one collapsed group instead of being spread through the tiers. */
  /* ------------------------------------------------------------ scope filter
   *
   * PART 348 §348.3. The rail is this surface's scope, not an index of the
   * application: the filter narrows the current destination's own list, by label
   * or by purpose, and nothing else. It never navigates, it is not remembered
   * across destinations (a query typed under Runs would hide surfaces under
   * Library for no reason), and a group with no match is hidden rather than shown
   * empty — an empty disclosure reads as a broken panel.
   */
  var lastQuery = "";

  function filterRow(document) {
    var row = document.createElement("div");
    row.className = "pf-rail-filter-row";

    var input = document.createElement("input");
    input.type = "search";
    input.className = "pf-rail-filter";
    input.placeholder = tr("rail.filter_placeholder", "Filter surfaces");
    input.setAttribute("aria-label",
      tr("rail.filter_label", "Filter the surfaces of this destination"));
    input.title = tr("rail.filter_hint",
      "Filter — narrows this destination's surface list by name or purpose; Escape clears it");

    var count = document.createElement("span");
    count.className = "pf-rail-filter-count";
    count.setAttribute("aria-live", "polite");

    var empty = document.createElement("p");
    empty.className = "pf-rail-filter-empty";
    empty.hidden = true;
    empty.textContent = tr("rail.filter_empty", "No surface here matches that.");

    row.appendChild(input);
    row.appendChild(count);
    row.appendChild(empty);

    input.addEventListener("input", function () {
      applyFilter(row.parentNode || row, input.value);
    });
    input.addEventListener("keydown", function (event) {
      if (event.key === "Escape") {
        input.value = "";
        applyFilter(row.parentNode || row, "");
      }
    });
    return row;
  }

  /* Hide what does not match and say how much is left. Returns the two counts so
   * a test can assert them without reading the DOM twice. */
  function applyFilter(rail, query) {
    if (!rail || typeof rail.querySelectorAll !== "function") {
      return { shown: 0, total: 0 };
    }
    var q = String(query == null ? "" : query).trim().toLowerCase();
    lastQuery = q;
    var total = 0;
    var shown = 0;

    var blocks = [];
    var children = rail.children || [];
    for (var i = 0; i < children.length; i += 1) {
      var child = children[i];
      if (child.className && String(child.className).indexOf("pf-rail-filter-row") !== -1) {
        continue;
      }
      blocks.push(child);
    }

    blocks.forEach(function (block) {
      var links = typeof block.querySelectorAll === "function"
        ? block.querySelectorAll("a[data-panel]") : [];
      var visible = 0;
      for (var index = 0; index < links.length; index += 1) {
        var anchor = links[index];
        var haystack = (anchor.textContent || "") + " " + (anchor.title || "");
        var match = !q || haystack.toLowerCase().indexOf(q) !== -1;
        anchor.hidden = !match;
        total += 1;
        if (match) { visible += 1; }
      }
      if (links.length) {
        block.hidden = visible === 0;
        /* A matching surface inside a closed disclosure is a match nobody can
         * see, so a query opens what it matched. The default stays closed: an
         * empty query never changes a disclosure's state. */
        if (q && visible > 0 && block.tagName === "DETAILS") { block.open = true; }
      }
      shown += visible;
    });

    var row = rail.querySelector ? rail.querySelector(".pf-rail-filter-row") : null;
    if (row) {
      var count = row.querySelector(".pf-rail-filter-count");
      if (count) {
        count.textContent = q ? shown + " of " + total : String(total);
        count.title = q
          ? "Filter — " + shown + " of " + total + " surfaces match"
          : "Filter — " + total + " surfaces for this destination";
      }
      var empty = row.querySelector(".pf-rail-filter-empty");
      if (empty) { empty.hidden = shown !== 0; }
    }
    return { shown: shown, total: total };
  }

  /* PART 358 QA: the rail is rebuilt on every `Shell.open` (a destination change,
   * a hash navigation the browser routes through popstate, and a locale change).
   * Rebuilding it used to discard two things the reader had just done: the
   * disclosures they had opened, and the filter they had typed. Measured in
   * Chromium, clicking one rail link closed every open group. The working set is
   * therefore captured before the rebuild and restored after it — a repaint must
   * not cost the reader their place. */
  function captureRailState(rail) {
    var captured = { open: [], query: "" };
    if (!rail || typeof rail.querySelectorAll !== "function") { return captured; }
    var blocks = rail.querySelectorAll("details");
    for (var i = 0; i < blocks.length; i += 1) {
      blocks[i].open = blocks[i].open || false;
      if (blocks[i].open) {
        captured.open.push(blocks[i].dataset.railKey || blocks[i].className);
      }
    }
    var input = rail.querySelector(".pf-rail-filter");
    if (input && input.value) { captured.query = input.value; }
    return captured;
  }

  function restoreRailState(rail, captured) {
    if (!rail || !captured) { return; }
    var blocks = rail.querySelectorAll("details");
    for (var i = 0; i < blocks.length; i += 1) {
      var key = blocks[i].dataset.railKey || blocks[i].className;
      if (captured.open.indexOf(key) !== -1) { blocks[i].open = true; }
    }
    if (captured.query) {
      var input = rail.querySelector(".pf-rail-filter");
      if (input) {
        input.value = captured.query;
        applyFilter(rail, captured.query);
      }
    }
  }

  function render(rail, destinationId, state) {
    if (!rail || !global.document || !global.AdvergeNav) { return false; }
    var document = global.document;
    var nav = global.AdvergeNav;
    if (nav.RAIL_ORDER[destinationId] === undefined) { return false; }
    var tiers = tiersFor(destinationId);
    var opts = state || {};
    var built = builtSet(opts);
    var unbuilt = [];

    var carried = captureRailState(rail);
    rail.textContent = "";
    /* The filter lives inside the rail and is rebuilt with it; a re-render on a
     * locale change therefore keeps a query the reader can still see. */
    rail.appendChild(filterRow(document));

    var primary = document.createElement("nav");
    primary.className = "pf-rail-nav";
    primary.setAttribute("aria-label", tr("rail.panels_for", "Panels for ") + destinationId);
    split(tiers.tier1, built, unbuilt).forEach(function (panel) {
      primary.appendChild(link(document, panel, destinationId, false));
    });
    /* `/runs` declares three tier-1 surfaces and this build mounts none of them,
     * so this list is empty. An empty `<nav>` is still a navigation landmark: it
     * is announced as "navigation", leads nowhere, and leaves a gap above the
     * first group. The entries are already collected into the "Declared, not in
     * this build" disclosure below, so the element is dropped instead of being
     * rendered empty. */
    if (primary.children.length) { rail.appendChild(primary); }

    tiers.groups.forEach(function (group) {
      var visible = split(group.panels, built, unbuilt);
      if (!visible.length) { return; }
      var groupLabel = tr("rail.group." + group.id, group.label);
      var box = disclosure(document, "group", groupLabel, visible.length,
                           groupLabel + " — " + visible.length + " " +
                           tr("rail.panels_closed", "panels, closed by default"),
                           "group:" + group.id);
      box.dataset.group = group.id;
      if (opts.openGroups && opts.openGroups.indexOf(group.id) !== -1) {
        box.open = true;
      }
      visible.forEach(function (panel) {
        box.appendChild(link(document, panel, destinationId, false));
      });
      rail.appendChild(box);
    });

    var advancedPanels = split(tiers.advanced, built, unbuilt);
    if (advancedPanels.length) {
      var advanced = disclosure(
        document, "advanced", tr("rail.advanced", "Advanced"), advancedPanels.length,
        tr("rail.advanced_hint",
           "Diagnostic and occasional panels. Nothing here is needed to start or read a run."),
        "advanced");
      advanced.classList.add("pf-rail-advanced-315");
      if (opts.advancedOpen) { advanced.open = true; }
      advancedPanels.forEach(function (panel) {
        advanced.appendChild(link(document, panel, destinationId, false));
      });
      rail.appendChild(advanced);
    }

    if (unbuilt.length) {
      var declared = disclosure(
        document, "unbuilt", tr("rail.unbuilt", "Declared, not in this build"), unbuilt.length,
        "Surfaces the specification names but no module mounts here. They stay " +
        "listed so the map is not erased; choosing one says so instead of showing a blank panel.",
        "unbuilt");
      unbuilt.forEach(function (panel) {
        declared.appendChild(link(document, panel, destinationId, true));
      });
      rail.appendChild(declared);
    }

    applyFilter(rail, carried.query || lastQuery);
    restoreRailState(rail, carried);
    /* A locale change or any other re-render wipes the rail children; put the
     * page-aware progress dock back at the lower-left corner in the same tick. */
    if (global.AdvergeProgressDock && typeof global.AdvergeProgressDock.mount === "function") {
      global.AdvergeProgressDock.mount(rail);
    }
    return true;
  }

  var api = {
    TIER1: TIER1,
    GROUPS: GROUPS,
    ADVANCED: ADVANCED,
    CONSUMERS: CONSUMERS,
    LABEL: LABEL,
    HINT: HINT,
    labelFor: labelFor,
    hintFor: hintFor,
    tiersFor: tiersFor,
    isConsumer: isConsumer,
    validate: validate,
    summarize: summarize,
    render: render,
    captureRailState: captureRailState,
    restoreRailState: restoreRailState,
    filterRow: filterRow,
    applyFilter: applyFilter,
    query: function () { return lastQuery; }
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
  /* Same contract as the hub: the rail composes its labels in JavaScript, so a
   * locale change re-renders it from the arguments of its last call. The
   * selection lives in the disclosure's `open` attribute and the shell's state;
   * render() reads state.opts.openGroups, so the open groups survive. */
  var lastRender = null;
  var renderInner = render;
  render = function (rail, destinationId, state) {
    lastRender = { rail: rail, destinationId: destinationId, state: state };
    return renderInner(rail, destinationId, state);
  };
  // api was built above, so it still holds the original: it is the export
  // surface the shell calls, and it has to be the wrapper.
  api.render = render;

  if (typeof document !== "undefined" && document.addEventListener) {
    document.addEventListener("pf:locale", function () {
      if (lastRender) {
        renderInner(lastRender.rail, lastRender.destinationId, lastRender.state);
      }
    });
  }

    global.AdvergeRail = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
