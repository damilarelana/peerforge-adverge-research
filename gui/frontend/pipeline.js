/* /peerforge-adverge-research/gui/frontend/pipeline.js
 * PART 385 — the research pipeline spine and the terminal event log.
 *
 * One renderer, one payload. `research-panel.js` receives the status frame and
 * dispatches `pf:research-state`; this module reads `state.pipeline` from that
 * frame. It opens no stream and writes nothing. Selecting a stage filters the
 * log below it, so the stage and the events are two readings of the same
 * payload rather than a second view that can drift.
 *
 * Status vocabulary (the server owns it): inactive, running, complete, stopped,
 * failed, unrecorded. The word is always printed; colour is never the only
 * label. The one animation (the running dot) is disabled by
 * `prefers-reduced-motion`.
 */
(function (global) {
  "use strict";

  var API = "/api/v3/research";
  var EVENTS_ROUTE = API + "/status";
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
  var SHORT_FALLBACK = {
    literature_review: "Literature",
    refutation: "Refutation",
    evidence_assessment: "Assessment",
    prompt_optimization: "Optimization"
  };
  var MAX_EVENTS = 120;

  var view = {
    mounted: false,
    pipeline: null,
    taskId: "",
    selected: "",
    scrollTop: 0,
    atBottom: true,
    pending: false
  };

  function t(key, fallback, vars) {
    var api = global.PeerForgeI18n;
    var text = (api && api.t) ? api.t(key) : null;
    if (!text || text === key) { text = fallback || key; }
    return String(text).replace(/\{(\w+)\}/g, function (_m, name) {
      return vars && vars[name] !== undefined ? vars[name] : "";
    });
  }

  function plural(n, one, many) {
    var api = global.PeerForgeI18n;
    if (api && typeof api.plural === "function") { return api.plural(n, one, many); }
    return Number(n) === 1 ? one : many;
  }

  function el(tag, cls, text) {
    var node = global.document.createElement(tag);
    if (cls) { node.className = cls; }
    if (text !== undefined && text !== null) { node.textContent = String(text); }
    return node;
  }

  function clear(node) {
    while (node && node.firstChild) { node.removeChild(node.firstChild); }
  }

  function stageLabel(spec) {
    return t(STAGE_KEY[spec.id] || "", spec.label || spec.id || "");
  }

  function statusLabel(status) {
    return t("research.pipeline.status." + status, String(status || "inactive"));
  }

  function clock(at) {
    var value = Number(at);
    if (!isFinite(value) || value <= 0) { return "\u2014"; }
    try {
      return new Date(value * 1000).toLocaleString([], {
        month: "2-digit", day: "2-digit",
        hour: "2-digit", minute: "2-digit", second: "2-digit"
      });
    } catch (err) {
      return "\u2014";
    }
  }

  function shortStage(id) {
    var spec = (view.pipeline && view.pipeline.stages || []).filter(function (row) {
      return row.id === id;
    })[0];
    if (!spec) { return String(id || "").replace(/_/g, " "); }
    return t("research.pipeline.short." + spec.id,
             SHORT_FALLBACK[spec.id] || spec.label || spec.id);
  }

  function rootNode() {
    return global.document.querySelector("[data-role='pipeline']");
  }

  function mount() {
    var root = rootNode();
    if (!root || view.mounted) { return root; }
    view.mounted = true;
    root.setAttribute("data-mounted", "1");
    if (!global.__pfPipelineElapsedTimer) {
      global.__pfPipelineElapsedTimer = global.setInterval(paintElapsed, 1000);
    }
    return root;
  }

  function shell(root) {
    clear(root);
    root.classList.add("pf-pipeline");
    var head = el("div", "pf-pipeline-head");
    head.appendChild(el("h2", "pf-pipeline-title", t("research.pipeline.title", "Pipeline")));
    head.appendChild(el("span", "pf-pipeline-count", ""));
    var elapsed = el("span", "pf-pipeline-elapsed");
    elapsed.setAttribute("data-role", "pipeline-elapsed");
    elapsed.setAttribute("aria-live", "off");
    elapsed.title = t("research.pipeline.elapsed_hint",
      "Total time since this research run started; it ticks while the run is live");
    head.appendChild(elapsed);
    root.appendChild(head);
    var stages = el("div", "pf-pipeline-stages");
    stages.setAttribute("role", "group");
    stages.setAttribute("aria-label", t("research.pipeline.stages", "Research stages"));
    root.appendChild(stages);
    var detail = el("div", "pf-pipeline-detail");
    detail.hidden = true;
    root.appendChild(detail);
    var terminal = el("section", "pf-terminal");
    terminal.setAttribute("aria-label", t("research.pipeline.terminal", "Terminal event logs"));
    root.appendChild(terminal);
    return root;
  }

  function currentSpec() {
    var rows = (view.pipeline && view.pipeline.stages) || [];
    var running = rows.filter(function (row) { return row.status === "running"; })[0];
    return running || rows.filter(function (row) { return row.status === "failed"; })[0] ||
      rows.filter(function (row) { return row.status === "stopped"; })[0] || null;
  }

  function formatElapsed(seconds) {
    var total = Math.max(0, Math.floor(Number(seconds) || 0));
    var hours = Math.floor(total / 3600);
    var minutes = Math.floor((total % 3600) / 60);
    var secs = total % 60;
    function pad(n) { return (n < 10 ? "0" : "") + n; }
    return (hours ? pad(hours) + ":" : "") + pad(minutes) + ":" + pad(secs);
  }

  function paintElapsed() {
    var node = global.document.querySelector("[data-role='pipeline-elapsed']");
    if (!node) { return; }
    var pipeline = view.pipeline || {};
    var started = Number(pipeline.started_at);
    if (!isFinite(started) || started <= 0) {
      node.textContent = "";
      return;
    }
    var seconds = pipeline.running
      ? (Date.now() / 1000) - started
      : Number(pipeline.elapsed_seconds || 0);
    node.textContent = t("research.pipeline.elapsed", "Elapsed") + " " +
      formatElapsed(seconds);
  }

  function renderStages(host) {
    clear(host);
    (view.pipeline.stages || []).forEach(function (spec, index) {
      var button = el("button", "pf-pipeline-stage is-" + spec.status);
      button.type = "button";
      button.setAttribute("data-stage", spec.id);
      button.setAttribute("aria-pressed", view.selected === spec.id ? "true" : "false");
      if (spec.status === "running") { button.setAttribute("aria-current", "step"); }
      button.title = spec.description || stageLabel(spec);
      var dot = el("span", "pf-pipeline-dot");
      dot.setAttribute("aria-hidden", "true");
      button.appendChild(dot);
      button.appendChild(el("span", "pf-pipeline-stage-index", String(index + 1)));
      var stack = el("span", "pf-pipeline-stage-text");
      stack.appendChild(el("span", "pf-pipeline-stage-label", stageLabel(spec)));
      stack.appendChild(el("span", "pf-pipeline-stage-status", statusLabel(spec.status)));
      button.appendChild(stack);
      button.addEventListener("click", function () {
        view.selected = view.selected === spec.id ? "" : spec.id;
        render();
      });
      host.appendChild(button);
      if (index < (view.pipeline.stages || []).length - 1) {
        var link = el("span", "pf-pipeline-link");
        link.setAttribute("aria-hidden", "true");
        host.appendChild(link);
      }
    });
  }

  function renderDetail(root) {
    var host = root.querySelector(".pf-pipeline-detail");
    if (!host) { return; }
    var spec = (view.pipeline.stages || []).filter(function (row) {
      return row.id === view.selected;
    })[0];
    clear(host);
    host.hidden = !spec;
    if (!spec) { return; }
    var title = el("div", "pf-pipeline-detail-head");
    title.appendChild(el("h3", "pf-pipeline-detail-title", stageLabel(spec)));
    title.appendChild(el("span", "pf-pipeline-status is-" + spec.status,
                         statusLabel(spec.status)));
    host.appendChild(title);
    if (spec.description) {
      host.appendChild(el("p", "pf-pipeline-description", spec.description));
    }
    if (spec.detail) {
      host.appendChild(el("p", "pf-pipeline-detail-line", spec.detail));
    }
    var facts = (spec.facts || []).filter(function (row) {
      return row && row.value !== "\u2014" && row.value !== "";
    });
    if (facts.length) {
      var list = el("dl", "pf-pipeline-facts");
      facts.forEach(function (row) {
        list.appendChild(el("dt", "", row.label));
        list.appendChild(el("dd", "", row.value));
      });
      host.appendChild(list);
    }
  }

  function visibleEvents() {
    var rows = (view.pipeline && view.pipeline.events) || [];
    if (view.selected) {
      rows = rows.filter(function (row) { return row.stage === view.selected; });
    }
    return rows.slice(-MAX_EVENTS);
  }

  function renderTerminal(root) {
    var host = root.querySelector(".pf-terminal");
    clear(host);
    var head = el("div", "pf-terminal-head");
    var title = el("div", "pf-terminal-titles");
    title.appendChild(el("h3", "pf-terminal-title",
                         t("research.pipeline.terminal", "Terminal event logs")));
    var count = visibleEvents().length;
    var sub = view.selected
      ? t("research.pipeline.filtered", "{stage} only",
          { stage: shortStage(view.selected) })
      : t("research.pipeline.all_events", "All stages");
    sub += " \u00b7 " + count + " " + plural(
      count,
      t("research.pipeline.event.one", "event"),
      t("research.pipeline.event.many", "events"));
    title.appendChild(el("p", "pf-terminal-sub", sub));
    head.appendChild(title);
    var actions = el("div", "pf-terminal-actions");
    if (view.selected) {
      var all = el("button", "pf-terminal-clear",
                   t("research.pipeline.show_all", "Show all"));
      all.type = "button";
      all.addEventListener("click", function () { view.selected = ""; render(); });
      actions.appendChild(all);
    }
    var running = (view.pipeline.stages || []).some(function (row) {
      return row.status === "running";
    });
    var live = el("span", "pf-terminal-live" + (running ? " is-live" : ""),
                  running ? t("research.pipeline.live", "LIVE")
                          : t("research.pipeline.idle", "IDLE"));
    actions.appendChild(live);
    head.appendChild(actions);
    host.appendChild(head);

    var body = el("div", "pf-terminal-body");
    body.setAttribute("role", "log");
    body.setAttribute("aria-live", "off");
    body.setAttribute("aria-label", t("research.pipeline.terminal", "Terminal event logs"));
    var events = visibleEvents();
    if (!events.length) {
      body.appendChild(el("p", "pf-terminal-empty",
        view.selected
          ? t("research.pipeline.no_stage_events", "No event was recorded for this stage.")
          : t("research.pipeline.no_events", "No run event has been recorded yet.")));
    } else {
      events.forEach(function (row) {
        var line = el("div", "pf-terminal-row is-" + (row.level || "ok"));
        line.appendChild(el("span", "pf-terminal-time", clock(row.at)));
        line.appendChild(el("span", "pf-terminal-stage", shortStage(row.stage)));
        line.appendChild(el("span", "pf-terminal-level", row.level || "ok"));
        var text = el("span", "pf-terminal-message", row.message || "");
        if (row.detail) {
          text.appendChild(el("span", "pf-terminal-detail", " \u00b7 " + row.detail));
        }
        line.appendChild(text);
        body.appendChild(line);
      });
    }
    host.appendChild(body);
    var metricsDetails = el("details", "pf-terminal-metrics-details");
    metricsDetails.appendChild(el("summary", "pf-terminal-metrics-summary",
      t("research.pipeline.metrics", "Run telemetry — requests, cache, latency")));
    var metrics = el("div", "pf-terminal-metrics");
    var facts = (view.pipeline && view.pipeline.metrics) || {};
    [
      ["requests", facts.requests],
      ["cache_hits", facts.cache_hits],
      ["errors", facts.errors],
      ["avg_latency_ms", facts.avg_latency_ms],
      ["rounds", facts.rounds],
      ["records", facts.records],
      ["sources", facts.sources]
    ].forEach(function (pair) {
      var cell = el("span", "pf-terminal-metric");
      cell.appendChild(el("span", "pf-terminal-metric-label",
        t("research.pipeline.metric." + pair[0], pair[0].replace(/_/g, " "))));
      var value = pair[1];
      if (pair[0] === "avg_latency_ms" && value !== null && value !== undefined) {
        value = value + " ms";
      }
      cell.appendChild(el("span", "pf-terminal-metric-value",
                          value === null || value === undefined ? "\u2014" : value));
      metrics.appendChild(cell);
    });
    metricsDetails.appendChild(metrics);
    host.appendChild(metricsDetails);
  }

  function render() {
    var root = mount();
    if (!root) { return; }
    paintElapsed();
    if (!view.pipeline) {
      clear(root);
      root.classList.remove("pf-pipeline");
      root.appendChild(el("p", "pf-pipeline-empty",
        t("research.pipeline.no_run", "No research run is loaded.")));
      return;
    }
    if (!root.classList.contains("pf-pipeline")) { shell(root); }
    if (view.selected && !(view.pipeline.stages || []).some(function (row) {
      return row.id === view.selected;
    })) { view.selected = ""; }
    var head = root.querySelector(".pf-pipeline-head");
    if (head) {
      var title = head.querySelector(".pf-pipeline-title");
      if (title) { title.textContent = t("research.pipeline.title", "Pipeline"); }
      var count = head.querySelector(".pf-pipeline-count");
      if (count) {
        var done = (view.pipeline.stages || []).filter(function (row) {
          return row.status === "complete";
        }).length;
        var running = currentSpec();
        count.textContent = running
          ? t("research.pipeline.now", "{done}/{total} · {stage} {status}", {
              done: done, total: (view.pipeline.stages || []).length,
              stage: stageLabel(running), status: statusLabel(running.status)
            })
          : t("research.pipeline.done", "{done}/{total} complete", {
              done: done, total: (view.pipeline.stages || []).length
            });
      }
    }
    renderStages(root.querySelector(".pf-pipeline-stages"));
    renderDetail(root);
    var oldBody = root.querySelector(".pf-terminal-body");
    if (oldBody) { view.scrollTop = oldBody.scrollTop; }
    renderTerminal(root);
    var body = root.querySelector(".pf-terminal-body");
    if (body) {
      body.scrollTop = view.atBottom
        ? body.scrollHeight
        : Math.min(view.scrollTop, body.scrollHeight);
      body.addEventListener("scroll", function () {
        view.atBottom = body.scrollTop + body.clientHeight >= body.scrollHeight - 24;
      });
    }
  }

  function fromPayload(payload) {
    if (!payload || typeof payload !== "object") { return; }
    if (payload.pipeline) {
      view.pipeline = payload.pipeline;
      if (payload.session) { view.taskId = String(payload.session); }
      render();
    }
  }

  function onState(event) {
    var state = event && event.detail ? event.detail.state : null;
    if (!state) { return; }
    fromPayload(state);
  }

  function readOnce() {
    if (!global.fetch) { return; }
    global.fetch(EVENTS_ROUTE, {
      cache: "no-store",
      headers: { Accept: "application/json" }
    }).then(function (response) {
      return response.json();
    }).then(function (reply) {
      var payload = (reply && reply.payload) ? reply.payload : reply;
      fromPayload(payload);
    }).catch(function () { /* the stream frame still paints the pipeline */ });
  }

  function init() {
    mount();
    if (global.document) {
      global.document.addEventListener("pf:research-state", onState);
      global.document.addEventListener("pf:locale", function () { render(); });
    }
    readOnce();
  }

  global.AdvergeResearchPipeline = {
    init: init,
    render: render,
    fromPayload: fromPayload,
    get pipeline() { return view.pipeline; },
    _clock: clock
  };

  if (global.document) {
    if (global.document.readyState === "loading") {
      global.document.addEventListener("DOMContentLoaded", init);
    } else {
      init();
    }
  }
}(typeof window !== "undefined" ? window : globalThis));
