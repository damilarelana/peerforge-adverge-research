/* PeerForge Adverge — page-aware lower-left progress dock.
 *
 * Why this file exists
 * --------------------
 * The left rail ends in a large empty corner on every destination. Magnitude's
 * desktop sidebar uses that corner for its update pill: a compact status block
 * with a spinner, one line of context and a 2 px progress bar along its bottom
 * edge. This module brings the same shape to the research console, fed by the
 * live state of the page the reader is actually on:
 *
 *   Research · Ask and run  -> the eight-stage research pipeline from
 *                              /api/v3/research/status, one segment per stage
 *                              (complete / running / failed / stopped / pending)
 *   Runs · Pipeline status  -> the same pipeline, titled for the runs view
 *   Research · Curated sources -> upload/link batch progress reported by
 *                              sources-workspace.js
 *   every other page/panel  -> a quiet page-aware label with no invented bar
 *
 * It never opens a stream. It listens to the events the other modules already
 * dispatch (`pf:research-state`, `pf:run-activity`, `pf:view-change`) and makes
 * one read-only status GET on load so the dock is populated before the first
 * stream frame. No raw font sizes or colour literals live here; everything is
 * a token in theme.css/density.css.
 */
(function (global) {
  "use strict";

  var DOC = global.document || null;
  var DOCK_ID = "pf-progress-dock";
  var STATUS_ROUTE = "/api/v3/research/status";
  var STAGE_KEY = {
    prompt: "research.pipeline.stage.prompt",
    literature_review: "research.pipeline.stage.literature_review",
    refutation: "research.pipeline.stage.refutation",
    evidence_assessment: "research.pipeline.stage.evidence_assessment",
    prompt_optimization: "research.pipeline.stage.prompt_optimization",
    synthesis: "research.pipeline.stage.synthesis",
    verification: "research.pipeline.stage.verification",
    report: "research.pipeline.stage.report"
  };
  var DEST_LABEL = {
    research: "Research",
    runs: "Runs",
    library: "Library",
    observatory: "Observatory",
    settings: "Settings"
  };
  var LIVE_PHASES = {
    starting: true, submitted: true, queued: true, running: true,
    planning: true, searching: true, acquiring: true, assessing: true,
    binding: true, reporting: true
  };

  var reports = Object.create(null);
  var activity = null;
  var activityTimer = null;
  var lastView = null;
  var dockNode = null;
  var listening = false;

  function t(key, fallback, vars) {
    var api = global.PeerForgeI18n;
    var text = (api && typeof api.t === "function") ? api.t(key) : null;
    if (!text || text === key) { text = fallback || key; }
    return String(text).replace(/\{(\w+)\}/g, function (_match, name) {
      return vars && vars[name] !== undefined ? vars[name] : "";
    });
  }

  function stageLabel(id, fallback) {
    return t(STAGE_KEY[id] || ("research.pipeline.stage." + id), fallback || id || "");
  }

  function statusLabel(status) {
    return t("research.pipeline.status." + (status || "inactive"), status || "inactive");
  }

  function make(tag, cls, text) {
    var node = DOC.createElement(tag);
    if (cls) { node.className = cls; }
    if (text !== undefined && text !== null) { node.textContent = String(text); }
    return node;
  }

  function clear(node) {
    while (node && node.firstChild) { node.removeChild(node.firstChild); }
  }

  /* Pure summary of a pipeline payload -> what the dock should render. */
  function summarizePipeline(pipeline, destination) {
    var source = (pipeline && typeof pipeline === "object") ? pipeline : {};
    var raw = Array.isArray(source.stages) ? source.stages : [];
    var stages = raw.map(function (row) {
      var id = String((row && row.id) || "");
      var status = String((row && row.status) || "inactive").toLowerCase();
      return {
        id: id,
        status: status,
        label: stageLabel(id, (row && row.label) || id)
      };
    });
    var total = stages.length;
    var done = 0;
    var running = null;
    var failed = null;
    var stopped = null;
    stages.forEach(function (stage) {
      if (stage.status === "complete") { done += 1; }
      if (stage.status === "running" && !running) { running = stage; }
      if (stage.status === "failed" && !failed) { failed = stage; }
      if (stage.status === "stopped" && !stopped) { stopped = stage; }
    });
    var phase = String(source.phase || "").toLowerCase();
    var live = source.running === true || Boolean(running);
    var state = "idle";
    if (live) {
      state = "live";
    } else if (failed || phase === "failed" || phase === "error") {
      state = "bad";
    } else if (stopped || phase === "stopped" || phase === "halted" ||
               phase === "aborted" || phase === "cancelled" ||
               phase === "interrupted") {
      state = "warn";
    } else if (phase === "completed" || (total > 0 && done === total)) {
      state = "ok";
    }
    var detail;
    if (live) {
      detail = running ? (running.label + " \u00b7 " + statusLabel("running"))
                       : t("progress.dock.running", "Running");
    } else if (failed) {
      detail = failed.label + " \u00b7 " + statusLabel("failed");
    } else if (stopped) {
      detail = stopped.label + " \u00b7 " + statusLabel("stopped");
    } else if (state === "ok") {
      detail = t("progress.dock.stages_done",
                 "{done} of {total} stages complete", { done: done, total: total });
    } else {
      detail = t("progress.dock.no_run", "No active run");
    }
    var percent = total ? Math.round((done / total) * 100) : 0;
    return {
      title: destination === "runs"
        ? t("progress.dock.title.runs", "Run pipeline")
        : t("progress.dock.title.research", "Research pipeline"),
      detail: detail,
      value: total ? done + "/" + total : "",
      percent: percent,
      state: state,
      stages: stages,
      done: done,
      total: total,
      valueText: total
        ? t("progress.dock.stages_done", "{done} of {total} stages complete",
            { done: done, total: total })
        : detail,
      scope: destination === "runs" ? "runs" : "research"
    };
  }

  function isLiveActivity(info) {
    if (!info) { return false; }
    return info.running === true || LIVE_PHASES[String(info.phase || "").toLowerCase()] === true;
  }

  function activityReport(info, destination) {
    if (!info) { return null; }
    var phase = String(info.phase || "").toLowerCase();
    var live = isLiveActivity(info);
    var refused = info.refused === true || phase === "refused";
    var detail;
    if (refused) {
      detail = t("progress.dock.refused", "Run refused");
    } else if (phase === "starting") {
      detail = t("progress.dock.starting", "Starting run");
    } else if (phase === "submitted" || phase === "queued") {
      detail = t("progress.dock.queued", "Queued");
    } else if (info.stage) {
      detail = String(info.stage) + " \u00b7 " +
        statusLabel(info.stageStatus || "running");
    } else if (live) {
      detail = t("progress.dock.running", "Running");
    } else {
      detail = phase ? statusLabel(phase) : t("progress.dock.idle", "No active task");
    }
    var total = Number(info.total) || 0;
    var done = Number(info.done) || 0;
    return {
      title: destination === "runs"
        ? t("progress.dock.title.runs", "Run pipeline")
        : t("progress.dock.title.research", "Research pipeline"),
      detail: detail,
      value: total ? done + "/" + total : "",
      percent: total ? Math.round((done / total) * 100) : null,
      state: refused ? "bad" : (live ? "live" : "idle"),
      stages: null,
      valueText: detail,
      scope: "activity"
    };
  }

  /* Pick the report that matches the destination and open central pane. */
  function chooseReport(view, map, currentActivity) {
    var dest = (view && view.destination) || "research";
    var panel = (view && (view.drilldown || view.panel)) || "";
    var store = map || {};
    if (panel === "sources") {
      return store["panel:sources"] || null;
    }
    if (dest === "research" && panel === "research") {
      var pipe = store["panel:research"] || null;
      var act = activityReport(currentActivity, "research");
      if (act && (act.state === "live" || act.state === "bad") &&
          (!pipe || pipe.state === "idle" || pipe.state === "ok")) {
        return act;
      }
      return pipe || act || null;
    }
    if (dest === "runs" && panel === "pipeline-status") {
      var runPipe = store["panel:runs"] || store["panel:research"] || null;
      var runAct = activityReport(currentActivity, "runs");
      if (runAct && (runAct.state === "live" || runAct.state === "bad") &&
          (!runPipe || runPipe.state === "idle" || runPipe.state === "ok")) {
        return runAct;
      }
      return runPipe || runAct || null;
    }
    if (panel && store["panel:" + panel]) { return store["panel:" + panel]; }
    if (!panel && store["destination:" + dest]) { return store["destination:" + dest]; }
    return null;
  }

  function destinationLabel(dest) {
    var label = DEST_LABEL[dest] || dest || "";
    var nav = global.AdvergeNav;
    if (nav && Array.isArray(nav.DESTINATIONS)) {
      for (var i = 0; i < nav.DESTINATIONS.length; i += 1) {
        if (nav.DESTINATIONS[i].id === dest) {
          label = nav.DESTINATIONS[i].label || label;
          break;
        }
      }
    }
    var translated = t("nav." + dest, label);
    return translated || label;
  }

  function panelLabel(panel) {
    if (!panel) { return ""; }
    var rail = global.AdvergeRail;
    if (rail && typeof rail.labelFor === "function") {
      var label = rail.labelFor(panel);
      if (label) { return label; }
    }
    return panel;
  }

  function baselineFor(view) {
    var dest = (view && view.destination) || "research";
    var panel = (view && (view.drilldown || view.panel)) || "";
    var title = destinationLabel(dest);
    var panelName = panelLabel(panel);
    if (panelName) { title += " \u00b7 " + panelName; }
    return {
      title: title,
      detail: t("progress.dock.idle", "No active task"),
      value: "",
      percent: null,
      state: "idle",
      stages: null,
      valueText: "",
      baseline: true
    };
  }

  function normalizeView(detail) {
    var body = (detail && typeof detail === "object") ? detail : {};
    return {
      destination: String(body.destination || "research"),
      panel: String(body.panel || ""),
      drilldown: String(body.drilldown || body.panel || "")
    };
  }

  function currentView() {
    var view = { destination: "research", panel: "", drilldown: "" };
    var nav = global.AdvergeNav;
    if (DOC && DOC.querySelector) {
      var node = DOC.querySelector(".pf-view:not([hidden])");
      if (node && node.dataset && node.dataset.destination) {
        view.destination = node.dataset.destination;
      }
    }
    if (nav && typeof nav.destinationFor === "function" && global.location) {
      var destination = nav.destinationFor(global.location.pathname || "");
      if (destination) { view.destination = destination.id; }
    }
    var hash = String((global.location && global.location.hash) || "").replace(/^#/, "");
    if (hash && nav && nav.PANEL_TO_DESTINATION && nav.PANEL_TO_DESTINATION[hash]) {
      view.panel = hash;
      view.drilldown = hash;
    }
    if (lastView && lastView.destination === view.destination) {
      view.panel = lastView.panel || view.panel;
      view.drilldown = lastView.drilldown || view.drilldown;
    }
    return view;
  }

  function pipelineFromEvent(detail) {
    var body = detail || {};
    var state = body.state || body.detail || body;
    var payload = (state && state.payload) ? state.payload : state;
    if (payload && Array.isArray(payload.items) && payload.items.length) {
      payload = payload.items[0];
    }
    if (!payload || typeof payload !== "object") { return null; }
    return payload.pipeline && typeof payload.pipeline === "object"
      ? payload.pipeline : null;
  }

  function applyPipeline(pipeline) {
    if (!pipeline) { return; }
    reports["panel:research"] = summarizePipeline(pipeline, "research");
    reports["panel:runs"] = summarizePipeline(pipeline, "runs");
  }

  function fetchPipeline() {
    if (!global.fetch || typeof global.fetch !== "function") { return; }
    global.fetch(STATUS_ROUTE, {
      cache: "no-store",
      headers: { Accept: "application/json" }
    }).then(function (response) {
      return response && response.ok ? response.json() : null;
    }).then(function (reply) {
      if (!reply) { return; }
      var payload = (reply && reply.payload) ? reply.payload : reply;
      if (payload && Array.isArray(payload.items) && payload.items.length) {
        payload = payload.items[0];
      }
      if (payload && payload.pipeline) {
        applyPipeline(payload.pipeline);
        render();
      }
    }).catch(function () { /* the live stream frame still feeds the dock */ });
  }

  /* Build/refresh the dock inside the rail. Safe to call after every rail
   * render: a wiped host loses the node from the DOM, not the reference. */
  function mount(rail) {
    if (!DOC) { return null; }
    var host = rail || DOC.querySelector(".pf-rail");
    if (!host) { return null; }
    if (!dockNode || !DOC.body || !DOC.documentElement.contains(dockNode)) {
      if (!dockNode) {
        dockNode = make("section", "pf-progress-dock");
        dockNode.id = DOCK_ID;
        dockNode.setAttribute("data-role", "progress-dock");
        dockNode.setAttribute("role", "status");
        dockNode.setAttribute("aria-live", "polite");
      }
    }
    if (dockNode.parentNode !== host) { host.appendChild(dockNode); }
    render();
    return dockNode;
  }

  function render() {
    if (!DOC || !dockNode) { return; }
    var view = lastView || currentView();
    var report = chooseReport(view, reports, activity) || baselineFor(view);
    dockNode.hidden = false;
    dockNode.setAttribute("data-state", report.state || "idle");
    dockNode.setAttribute("data-view-destination", view.destination || "");
    dockNode.setAttribute("data-panel", view.drilldown || view.panel || "");
    if (dockNode.classList) { dockNode.classList.remove("pf-active"); }
    if (typeof dockNode.removeAttribute === "function") {
      dockNode.removeAttribute("aria-current");
    }
    dockNode.setAttribute("aria-label",
      String(report.title || "") + ": " + String(report.detail || ""));

    clear(dockNode);
    var head = make("div", "pf-dock-head");
    var icon = make("span", "pf-dock-icon");
    icon.setAttribute("aria-hidden", "true");
    var live = report.state === "live";
    icon.appendChild(make("span", live ? "pf-dock-spinner" : "pf-dock-dot"));
    head.appendChild(icon);
    head.appendChild(make("span", "pf-dock-title", report.title || ""));
    if (report.value) { head.appendChild(make("span", "pf-dock-value", report.value)); }
    dockNode.appendChild(head);
    dockNode.appendChild(make("p", "pf-dock-detail", report.detail || ""));

    var track = make("div", "pf-dock-track");
    if (report.stages && report.stages.length) {
      track.setAttribute("role", "progressbar");
      track.setAttribute("aria-label", report.title || "Progress");
      track.setAttribute("aria-valuemin", "0");
      track.setAttribute("aria-valuemax", String(report.total || report.stages.length));
      track.setAttribute("aria-valuenow", String(report.done || 0));
      track.setAttribute("aria-valuetext", report.valueText || report.detail || "");
      var segments = make("div", "pf-dock-segments");
      report.stages.forEach(function (stage) {
        var segment = make("span", "pf-dock-segment");
        segment.setAttribute("data-status", stage.status || "inactive");
        segment.title = stage.label + ": " + statusLabel(stage.status);
        segments.appendChild(segment);
      });
      track.appendChild(segments);
    } else if (report.percent !== null && report.percent !== undefined) {
      track.setAttribute("role", "progressbar");
      track.setAttribute("aria-label", report.title || "Progress");
      track.setAttribute("aria-valuemin", "0");
      track.setAttribute("aria-valuemax", "100");
      track.setAttribute("aria-valuenow", String(report.percent));
      track.setAttribute("aria-valuetext", report.valueText || report.detail || "");
      var fill = make("span", "pf-dock-fill");
      fill.style.width = Math.max(0, Math.min(100, Number(report.percent) || 0)) + "%";
      track.appendChild(fill);
    }
    dockNode.appendChild(track);
  }

  function report(scope, payload) {
    if (!scope || !payload) { return; }
    reports[String(scope)] = payload;
    render();
  }

  function clearReport(scope) {
    if (!scope) { return; }
    delete reports[String(scope)];
    render();
  }

  function setActivity(next) {
    activity = next || null;
    if (activityTimer) {
      global.clearTimeout(activityTimer);
      activityTimer = null;
    }
    var info = activity;
    if (info && (info.refused === true || String(info.phase || "") === "refused")) {
      activityTimer = global.setTimeout(function () {
        if (activity === info) { activity = null; render(); }
      }, 8000);
    }
    render();
  }

  function onViewChange(event) {
    lastView = normalizeView(event && event.detail);
    mount();
  }

  function onResearchState(event) {
    var pipeline = pipelineFromEvent(event && event.detail);
    if (!pipeline) { return; }
    applyPipeline(pipeline);
    render();
  }

  function onRunActivity(event) {
    setActivity((event && event.detail) || null);
  }

  function bind() {
    if (listening || !DOC || typeof DOC.addEventListener !== "function") { return; }
    listening = true;
    DOC.addEventListener("pf:view-change", onViewChange);
    DOC.addEventListener("pf:research-state", onResearchState);
    DOC.addEventListener("pf:run-activity", onRunActivity);
    DOC.addEventListener("pf:locale", function () { render(); });
    global.addEventListener("hashchange", function () {
      lastView = null;
      lastView = currentView();
      render();
    });
    global.addEventListener("popstate", function () {
      lastView = null;
      lastView = currentView();
      render();
    });
  }

  function init() {
    bind();
    mount();
    fetchPipeline();
  }

  bind();
  if (DOC && typeof DOC.addEventListener === "function") {
    if (DOC.readyState === "loading") {
      DOC.addEventListener("DOMContentLoaded", init);
    } else {
      init();
    }
  }

  var api = {
    init: init,
    mount: mount,
    render: render,
    report: report,
    clear: clearReport,
    summarizePipeline: summarizePipeline,
    activityReport: activityReport,
    chooseReport: chooseReport,
    baselineFor: baselineFor,
    normalizeView: normalizeView,
    pipelineFromEvent: pipelineFromEvent,
    currentView: currentView
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    global.AdvergeProgressDock = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
