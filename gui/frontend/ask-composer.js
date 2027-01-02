/**
 * Ask and run — the composer on the research destination (PART 365).
 *
 * The rail calls this panel "Ask and run" and the hub's first step is "Describe", but the
 * panel had no input: a run could only be started from `peerforge research run`. This
 * module owns the form that starts one, and nothing else: the panel below it still renders
 * the loop from the stream, and the engine still owns the run.
 *
 * It writes one thing (the ask), reads one thing (the status it just queued), and maps
 * every refusal the route can return to a sentence that names the field. It never invents
 * a phase: until a route answers, the status line says nothing about the run.
 */
(function () {
  "use strict";

  var API = "/api/v3/research";
  var API_V3 = "/api/v3";
  var POLL_MS = 3000;
  /* A session is over when its phase is one of these. The chain's own terminal
   * words (`no_improvement`, `no_lift`, `stopped`) are included because the
   * research status route reports the latest task, and a chain leaves one of
   * them behind. Without them a finished chain looked live on the next load:
   * the submit button became "Inject follow-up" and a new run could not start. */
  var TERMINAL = ["completed", "failed", "halted", "error", "absent", "cancelled",
                  "no_lift", "no_improvement", "aborted", "interrupted",
                  "skipped", "stopped"];
  /* GAP-STEER-10: the breadth control mirrors the server's `BREADTHS` and its
   * default (the planner's own ceiling). The default is deliberately the
   * maximum: a run that never touches the control issues exactly the queries it
   * issued before the control existed. */
  var BREADTHS = [1, 2, 3, 4, 5, 6, 7, 8];
  var DEFAULT_BREADTH = 8;

  var state = {
    mounted: false,
    modes: null,
    stages: null,
    gates: null,
    utilityCalls: null,
    busy: false,
    taskId: "",
    idempotencyKey: "",
    timer: null,
    phase: "",
    running: false,
    activity: null,
    activityTimer: null,
    approvedPlan: null,
    planFor: "",
    /* OPEN_GAPS §21.1 / AG5: the compact summary only. The editor lives on
     * Settings › Agents; this composer never writes a saved plan. */
    agentPlan: { loaded: false, reading: false, modes: null },
    /* PART 374 (plan §6.6.1): the ordered sequence strip. `selected` is the one
     * source of truth; the agents input mirrors it and the chips render from it.
     * `byId` is the health view, kept apart from `pool` because health is a
     * separate predicate: a failed health read is `unknown`, never green. */
    sequence: {
      form: null,
      loaded: false,
      busy: false,
      pool: [],
      byId: {},
      /* harness -> why the chain cannot launch it. Non-empty when agents.yaml
       * declares no command for a matrix pool: the pool is shown, each entry
       * marked unavailable with the reason, instead of claiming no harness is
       * schedulable. */
      unavailable: {},
      declaredCount: 0,
      poolError: "",
      healthError: "",
      selected: [],
      taskId: "",
      facts: null,
      stopping: false,
      applied: null,
      lastPoolAt: 0,
      originalTitle: undefined,
      applyBusy: false
    }
  };

  function t(key, fallback, vars) {
    // `PeerForgeI18n.t` takes (key, locale); the catalogue is the source of truth and the
    // English literal is only what a page shows if the catalogue did not load. A key the
    // catalogue does not know answers the key itself, which is how missingKeys() finds it.
    var api = window.PeerForgeI18n;
    var text = (api && api.t) ? api.t(key) : null;
    if (!text || text === key) { text = fallback || key; }
    return String(text).replace(/\{(\w+)\}/g, function (_m, name) {
      return vars && vars[name] !== undefined ? vars[name] : "";
    });
  }

  function el(root, tag, cls, text) {
    var node = root.ownerDocument.createElement(tag);
    if (cls) { node.className = cls; }
    if (text !== undefined) { node.textContent = text; }
    return node;
  }

  function status(form, text, tone) {
    var node = form.querySelector("[data-role='ask-status']");
    if (!node) { return; }
    node.textContent = text;
    node.setAttribute("data-tone", tone || "muted");
  }

  function counter(form) {
    var area = form.querySelector("textarea[name='task']");
    var out = form.querySelector("[data-role='ask-counter']");
    if (!area || !out) { return; }
    var length = (area.value || "").length;
    if (!length && !state.busy) {
      /* PART 475: the submit button is disabled until a task is written, and a
       * disabled control that does not say why is a dead end (measured by the
       * 2026-12-02 first-run pass). The existing hint line carries the reason
       * and one concrete example, so no new control is added. */
      out.textContent = t("research.ask.empty_hint",
        "Write a task to enable Ask and run — e.g. \u201cDoes spaced repetition improve long-term retention?\u201d");
      out.title = t("research.ask.empty_hint", "Research question");
      return;
    }
    if (length < 15000) {
      out.textContent = "";
      return;
    }
    out.textContent = length + " / 20000 " + t("research.ask.chars", "characters");
  }

  function sentenceFor(payload) {
    var error = String((payload && payload.error) || "");
    var fields = (payload && payload.fields) || [];
    // PART 374: a sequence refusal is a named E_SEQ_* code; the strip renders it
    // with the agent and the positions the route named, not a generic sentence.
    if (error.indexOf("E_SEQ_") === 0 || String((payload && payload.code) || "").indexOf("E_SEQ_") === 0 ||
        String(fields.join(" ")).match(/E_SEQ_/)) {
      return sequenceRefusal(payload);
    }
    if (error === "provider_key_missing") {
      return t("research.ask.err.keys",
        "No provider key is present ({names}). Set one in Providers & routing.",
        { names: fields.join(", ") || "-" });
    }
    if (error === "research_disabled") {
      return t("research.ask.err.disabled",
        "Research is disabled in the configuration, so a run would not start.");
    }
    if (error === "run_active") {
      return t("research.ask.err.active",
        "A run is already active ({task}); stop it first.", { task: fields[0] || "-" });
    }
    if (error === "spawn_failed") {
      return t("research.ask.err.spawn",
        "The run could not be started: {detail}", { detail: fields[0] || "-" });
    }
    if (error === "invalid_task_id" || error === "unknown_task") {
      return t("research.ask.err.task_id", "That task id is not one this console knows.");
    }
    if (error === "not_running") {
      return t("research.ask.err.not_running", "That run is no longer running.");
    }
    if (error === "validation_failed") {
      return t("research.ask.err.invalid", "Refused: {detail}",
        { detail: fields.join(", ") || "-" });
    }
    return t("research.ask.err.generic", "Refused: {detail}",
      { detail: error || (fields.join(", ")) || "-" });
  }

  function jsonFetch(url, options) {
    var opts = options || {};
    // A status poll is a measurement; a cached answer is the previous run.
    if (!opts.cache) { opts.cache = "no-store"; }
    return fetch(url, opts).then(function (res) {
      return res.json().then(function (body) {
        return { ok: res.ok, status: res.status, body: body };
      });
    });
  }

  function payloadOf(body) {
    return (body && body.payload) || body || {};
  }

  /* ── run activity (immediate feedback) ───────────────────────────────────
   * The status strip at the bottom of the form was the only evidence a click
   * produced a run, and it sat below the fold. The pipeline below the composer
   * is correct but it is a stream consumer: its next frame can be seconds
   * away, and a refusal that names an already-active run had no surface at all.
   * This banner is fed by the same answers the composer already receives, and
   * it repaints the pipeline from that answer in the same tick, so a click has
   * a visible result before any stream frame arrives. */
  var ACTIVITY_WORDS = {
    starting: "Starting", submitted: "Queued", running: "Running",
    planning: "Planning", searching: "Searching", acquiring: "Acquiring",
    assessing: "Assessing", binding: "Binding", reporting: "Reporting",
    completed: "Complete", failed: "Failed", halted: "Halted",
    error: "Error", cancelled: "Stopped", stopped: "Stopped",
    no_lift: "No lift", no_improvement: "No improvement", aborted: "Aborted",
    interrupted: "Interrupted", skipped: "Skipped", absent: "Not running",
    refused: "Refused"
  };

  function activityTone(phase, running) {
    var word = String(phase || "");
    if (word === "failed" || word === "error" || word === "refused") { return "bad"; }
    if (word === "halted" || word === "cancelled" || word === "stopped" ||
        word === "aborted" || word === "interrupted" || word === "skipped" ||
        word === "no_lift" || word === "no_improvement") { return "warn"; }
    if (word === "completed") { return "ok"; }
    return running ? "live" : "muted";
  }

  function activityHost(form) {
    var doc = (form && form.ownerDocument) || document;
    return doc.querySelector("[data-role='ask-activity']");
  }

  function activityNode(host, tag, cls, text) {
    var node = el(host, tag, cls, text);
    if (host && host.appendChild) { host.appendChild(node); }
    return node;
  }

  function ensureActivity(form) {
    var host = activityHost(form);
    if (!host) { return null; }
    if (host.getAttribute("data-built") === "1") { return host; }
    host.setAttribute("data-built", "1");
    host.hidden = false;
    var main = activityNode(host, "div", "pf-activity-main");
    var dot = activityNode(main, "span", "pf-activity-dot");
    dot.setAttribute("aria-hidden", "true");
    dot.setAttribute("data-role", "activity-dot");
    var text = activityNode(main, "div", "pf-activity-text");
    var title = activityNode(text, "span", "pf-activity-title");
    title.setAttribute("data-role", "activity-title");
    var meta = activityNode(text, "span", "pf-activity-meta");
    meta.setAttribute("data-role", "activity-meta");
    var elapsed = activityNode(main, "span", "pf-activity-elapsed");
    elapsed.setAttribute("data-role", "activity-elapsed");
    var actions = activityNode(main, "div", "pf-activity-actions");
    var pipeline = activityNode(actions, "button", "pf-activity-action", "View pipeline");
    pipeline.type = "button";
    pipeline.setAttribute("data-role", "activity-pipeline");
    pipeline.addEventListener("click", function () {
      var root = document.querySelector("[data-role='pipeline']");
      if (!root) { return; }
      root.scrollIntoView({ block: "center", behavior: "smooth" });
      var focus = root.querySelector("button, [tabindex]");
      if (focus && focus.focus) { focus.focus({ preventScroll: true }); }
    });
    var followButton = activityNode(actions, "button", "pf-activity-action is-primary", "Follow this run");
    followButton.type = "button";
    followButton.setAttribute("data-role", "activity-follow");
    followButton.hidden = true;
    followButton.addEventListener("click", function () {
      var task = state.activity && state.activity.taskId;
      if (!task) { return; }
      state.taskId = task;
      state.running = true;
      showStop(form, true);
      showInject(form, true);
      followButton.hidden = true;
      follow(form, task);
    });
    var final = activityNode(actions, "button", "pf-activity-action", "Open final output");
    final.type = "button";
    final.setAttribute("data-role", "activity-final");
    final.hidden = true;
    final.addEventListener("click", function () {
      var button = document.querySelector("[data-role='final-open']");
      if (button && !button.disabled) { button.click(); }
    });
    host.appendChild(main);
    var event = activityNode(host, "p", "pf-activity-event");
    event.setAttribute("data-role", "activity-event");
    host.appendChild(event);
    return host;
  }

  function activityPatch(body, extra) {
    var source = body || {};
    var pipeline = source.pipeline || {};
    var stages = pipeline.stages || [];
    var running = stages.filter(function (row) { return row.status === "running"; })[0] || null;
    var done = stages.filter(function (row) { return row.status === "complete"; }).length;
    var events = pipeline.events || [];
    var phase = String(source.phase || (extra && extra.phase) || "");
    var terminal = TERMINAL.indexOf(phase) >= 0;
    return {
      taskId: String(source.session || (extra && extra.taskId) || state.taskId || ""),
      phase: phase,
      running: !terminal && phase !== "starting" && phase !== "refused",
      startedAt: Number(pipeline.started_at) ||
        (extra && extra.startedAt) || (state.activity && state.activity.startedAt) || 0,
      elapsedSeconds: Number(pipeline.elapsed_seconds) || 0,
      done: done,
      total: stages.length,
      stage: running ? String(running.label || running.id || "") : "",
      stageStatus: running ? String(running.status || "") : "",
      event: events.length ? events[events.length - 1] : null,
      refused: Boolean(extra && extra.refused),
      follow: Boolean(extra && extra.follow),
      finalReady: terminal && phase !== "failed" && phase !== "error" &&
        phase !== "refused" && phase !== "absent"
    };
  }

  function announceActivity(info) {
    var doc = window.document;
    if (!doc || typeof doc.dispatchEvent !== "function" ||
        typeof window.CustomEvent !== "function" || !info) { return; }
    try {
      doc.dispatchEvent(new window.CustomEvent("pf:run-activity", {
        bubbles: true,
        detail: {
          phase: info.phase || "",
          running: Boolean(info.running),
          refused: Boolean(info.refused),
          done: info.done || 0,
          total: info.total || 0,
          stage: info.stage || "",
          stageStatus: info.stageStatus || "",
          taskId: info.taskId || ""
        }
      }));
    } catch (err) { /* the banner and the dock are additive */ }
  }

  function setActivity(form, patch) {
    if (!patch) { return; }
    var next = {};
    var prev = state.activity || {};
    Object.keys(prev).forEach(function (key) { next[key] = prev[key]; });
    Object.keys(patch).forEach(function (key) { next[key] = patch[key]; });
    state.activity = next;
    paintActivity(form);
    announceActivity(next);
  }

  function paintActivity(form) {
    var host = activityHost(form);
    if (!host || !state.activity) { return; }
    var info = state.activity;
    if (!info.taskId && !info.refused && info.phase !== "starting") { return; }
    ensureActivity(form);
    host.hidden = false;
    host.setAttribute("data-tone", activityTone(info.phase, info.running));
    var dot = host.querySelector("[data-role='activity-dot']");
    if (dot) { dot.setAttribute("data-tone", activityTone(info.phase, info.running)); }
    var title = host.querySelector("[data-role='activity-title']");
    if (title) {
      var word = ACTIVITY_WORDS[info.phase] || String(info.phase || "Running");
      title.textContent = word + (info.taskId ? " · " + info.taskId : "");
    }
    var meta = host.querySelector("[data-role='activity-meta']");
    if (meta) {
      var bits = [];
      if (info.total) {
        bits.push(info.done + "/" + info.total + " stages");
      }
      if (info.stage) { bits.push(info.stage); }
      if (info.stageStatus && info.stageStatus !== "running") { bits.push(info.stageStatus); }
      if (!bits.length) { bits.push(info.running ? "waiting for the first stage" : "no stage recorded"); }
      meta.textContent = bits.join(" · ");
    }
    var elapsed = host.querySelector("[data-role='activity-elapsed']");
    if (elapsed) {
      var seconds = info.elapsedSeconds;
      if (info.running && info.startedAt) {
        seconds = Math.max(0, (Date.now() / 1000) - info.startedAt);
      }
      elapsed.textContent = seconds > 0 ? formatActivityElapsed(seconds) : "";
      elapsed.title = "Elapsed since this run started";
    }
    var event = host.querySelector("[data-role='activity-event']");
    if (event) {
      var row = info.event || null;
      if (row && row.message) {
        var level = String(row.level || "ok");
        event.textContent = (row.stage ? String(row.stage).replace(/_/g, " ") + " · " : "") +
          String(row.message);
        event.setAttribute("data-tone", level === "error" ? "bad" : level === "warn" ? "warn" : "muted");
      } else {
        event.textContent = info.running
          ? "The run is live; its first stage event has not been recorded yet."
          : "";
        event.setAttribute("data-tone", "muted");
      }
    }
    var followButton = host.querySelector("[data-role='activity-follow']");
    if (followButton) { followButton.hidden = !info.follow; }
    var finalButton = host.querySelector("[data-role='activity-final']");
    if (finalButton) { finalButton.hidden = !info.finalReady; }
  }

  function formatActivityElapsed(seconds) {
    var total = Math.max(0, Math.floor(Number(seconds) || 0));
    var hours = Math.floor(total / 3600);
    var minutes = Math.floor((total % 3600) / 60);
    var rest = total % 60;
    function pad(n) { return (n < 10 ? "0" : "") + n; }
    return (hours ? pad(hours) + ":" : "") + pad(minutes) + ":" + pad(rest);
  }

  /* Re-read the pipeline from the same status answer, instead of waiting for
   * the panel stream's next frame. Also tell the workbench, which listens for
   * the same event the panel dispatches. */
  function paintRunFromStatus(form, body) {
    setActivity(form, activityPatch(body, null));
    var global = window;
    try {
      if (global.AdvergeResearchPipeline && global.AdvergeResearchPipeline.fromPayload) {
        global.AdvergeResearchPipeline.fromPayload(body);
      }
    } catch (err) { /* the panel stream still paints the pipeline */ }
    try {
      document.dispatchEvent(new CustomEvent("pf:research-state",
        { bubbles: true, detail: { state: payloadOf(body) } }));
    } catch (err) { /* an old browser keeps the panel path */ }
  }

  function activityForRefusal(form, body, message) {
    var payload = payloadOf(body);
    var fields = payload.fields || [];
    if (String(payload.error || "") === "run_active") {
      var active = String(fields[0] || (state.activity && state.activity.taskId) || "");
      setActivity(form, {
        taskId: active, phase: "running", running: true, follow: true,
        startedAt: (state.activity && state.activity.startedAt) || Date.now() / 1000,
        done: 0, total: 0, stage: "", stageStatus: "", event: null,
        elapsedSeconds: 0, refused: false, finalReady: false
      });
      if (active && state.taskId !== active) {
        state.taskId = active;
        state.running = true;
        showStop(form, true);
        showInject(form, true);
        follow(form, active);
      }
      return;
    }
    setActivity(form, {
      taskId: (state.activity && state.activity.taskId) || "",
      phase: "refused", running: false, refused: true, follow: false,
      event: { level: "error", message: message || "The run was refused." },
      finalReady: false
    });
  }

  function syncUtilityTooltip(form) {
    var box = form.querySelector("input[name='utility']");
    if (!box) { return; }
    var rows = state.utilityCalls || [];
    if (!rows.length) {
      box.disabled = true;
      box.checked = false;
      box.title = "No utility model calls are registered in this build; the switch is disabled.";
      return;
    }
    box.disabled = false;
    box.title = "On: one call per utility action, routed through the selected mode's "
      + "utility role. " + rows.map(function (row) {
        return (row.id || "utility") + ": " + (row.description || "");
      }).join(" ");
  }

  function bindUtility(form) {
    var box = form.querySelector("input[name='utility']");
    if (!box) { return; }
    try { box.checked = localStorage.getItem("peerforge-research-utility") === "1"; }
    catch (ignored) { box.checked = false; }
    box.addEventListener("change", function () {
      try {
        localStorage.setItem("peerforge-research-utility", box.checked ? "1" : "0");
      } catch (ignored) { /* private mode keeps the in-memory value */ }
      // The judge row changes from the single off option to the full mode
      // list, so this is a re-render, not a text update.
      renderStageMatrix(form);
    });
  }

  function isUtilityStage(stage) {
    return Boolean(stage && (stage.scope === "utility"
      || stage.id === "entailment_judge"));
  }

  function stageRow(form, stageId) {
    if (!form) { return null; }
    var row = form.querySelector("[data-stage='" + stageId + "']");
    return row || null;
  }

  function stageSelect(form, stageId) {
    var row = stageRow(form, stageId);
    return row ? row.querySelector("select") : null;
  }

  function stageMode(stage, mode) {
    return (stage && stage.calls && stage.calls[mode]) || 0;
  }

  function stageLabel(stage) {
    return t("research.stage." + stage.id, stage.label || stage.id);
  }

  function stageInheritText(mode) {
    var row = (state.modes || []).filter(function (item) {
      return item.id === mode;
    })[0];
    return t("research.ask.stage_inherit", "Inherit · {mode}",
      { mode: row ? (row.short || row.label || row.id) : mode });
  }

  function stageOptions(select, stage, current) {
    var selected = select.value;
    select.innerHTML = "";
    var inherit = el(select, "option", null, stageInheritText(current));
    inherit.value = "";
    select.appendChild(inherit);
    (state.modes || []).forEach(function (row) {
      var option = el(select, "option", null, row.short || row.label || row.id);
      option.value = row.id;
      option.title = row.contract || "";
      select.appendChild(option);
    });
    if (selected && (state.modes || []).some(function (row) {
      return row.id === selected;
    })) {
      select.value = selected;
    }
  }

  function renderStageMatrix(form) {
    var host = form && form.querySelector("[data-role='ask-stage-matrix']");
    if (!host) { return; }
    var stages = state.stages || [];
    if (!stages.length) { host.hidden = true; return; }
    var utility = !!(form.querySelector("input[name='utility']") || {}).checked;
    var modeSelect = form.querySelector("select[name='mode']");
    var mode = modeSelect && modeSelect.value ? modeSelect.value : "swarm_convergence";
    var previous = {};
    stages.forEach(function (stage) {
      var current = stageSelect(form, stage.id);
      if (current) { previous[stage.id] = current.value; }
    });
    host.hidden = false;
    host.textContent = "";
    var head = el(host, "div", "pf-stage-head");
    head.appendChild(el(head, "span", "pf-stage-title",
      t("research.ask.stages", "Stage modes")));
    head.appendChild(el(head, "span", "pf-micro",
      t("research.ask.stage_gate_short", "gates stay final")));
    stages.forEach(function (stage) {
      var row = el(host, "div", "pf-stage-row");
      row.setAttribute("data-stage", stage.id);
      row.appendChild(el(row, "label", "pf-stage-label", stageLabel(stage)));
      var select = el(row, "select");
      select.name = "stage_" + stage.id;
      select.title = stage.description || "";
      stageOptions(select, stage, mode);
      if (previous[stage.id]) { select.value = previous[stage.id]; }
      if (isUtilityStage(stage)) {
        select.disabled = !utility;
        select.title = utility
          ? (stage.description || "")
          : "Enable AC for utilities to choose a utility mode.";
        if (!utility) {
          select.innerHTML = "";
          var off = el(select, "option", null,
            t("research.ask.stage_off", "Off — enable AC for utilities"));
          off.value = "";
          select.appendChild(off);
        }
      }
      select.addEventListener("change", function () {
        updateStageMatrix(form);
      });
      row.appendChild(select);
      row.appendChild(el(row, "span", "pf-stage-cost"));
      host.appendChild(row);
    });
    var gate = el(host, "p", "pf-sr-only");
    gate.textContent = t("research.ask.stage_gate", "Gates stay final.");
    host.title = t("research.ask.mode_note", "Modes change the panel; gates stay final.");
    host.appendChild(gate);
    updateStageMatrix(form);
  }

  function updateStageMatrix(form) {
    var host = form && form.querySelector("[data-role='ask-stage-matrix']");
    if (!host || host.hidden) { return; }
    var modeSelect = form.querySelector("select[name='mode']");
    var globalMode = modeSelect && modeSelect.value ? modeSelect.value : "swarm_convergence";
    var utility = !!(form.querySelector("input[name='utility']") || {}).checked;
    (state.stages || []).forEach(function (stage) {
      var row = stageRow(form, stage.id);
      if (!row) { return; }
      var select = row.querySelector("select");
      var cost = row.querySelector(".pf-stage-cost");
      var disabled = isUtilityStage(stage) && !utility;
      if (select) {
        select.disabled = disabled;
        if (disabled) {
          select.title = "Enable AC for utilities to choose a utility mode.";
        }
        if (select.options.length === 1 && disabled) {
          // keep the Off label in sync with the locale and master switch
          select.options[0].textContent = t("research.ask.stage_off",
            "Off — enable AC for utilities");
        }
      }
      if (cost) {
        var effective = disabled ? "swarm_solo" : (select && select.value ? select.value : globalMode);
        var calls = stageMode(stage, effective);
        if (disabled) {
          // The disabled select already prints the off word; repeating it in
          // the cost column made one state look like two controls.
          cost.textContent = "";
        } else if (stage.id === "entailment_judge") {
          cost.textContent = t(calls === 1
            ? "research.ask.stage_call_candidate"
            : "research.ask.stage_calls_candidate",
            calls === 1 ? "{calls} call per candidate" : "{calls} calls per candidate",
            { calls: calls });
        } else if (isUtilityStage(stage)) {
          cost.textContent = select && select.value ? "utility override" : "inherit utility mode";
        } else {
          cost.textContent = t(calls === 1
            ? "research.ask.stage_call"
            : "research.ask.stage_calls",
            calls === 1 ? "{calls} call" : "{calls} calls",
            { calls: calls });
        }
      }
      var label = row.querySelector(".pf-stage-label");
      if (label) { label.textContent = stageLabel(stage); }
    });
  }

  function stageRequest(form) {
    var stageModes = {};
    var utilityModes = {};
    (state.stages || []).forEach(function (stage) {
      var select = stageSelect(form, stage.id);
      if (!select || !select.value || select.disabled) { return; }
      if (isUtilityStage(stage)) {
        utilityModes[stage.id] = select.value;
      } else if (stage.control) {
        stageModes[stage.id] = select.value;
      }
    });
    return { stage_modes: stageModes, utility_modes: utilityModes };
  }

  function fillModes(form) {
    if (state.modes || state.busy) { return; }
    jsonFetch(API + "/modes", { headers: { Accept: "application/json" } })
      .then(function (res) {
        var payload = payloadOf(res.body);
        var rows = payload.modes || [];
        if (!rows.length) { return; }
        state.modes = rows;
        state.utilityCalls = payload.utility_calls || [];
        var declaredStages = payload.stages || [];
        var declaredIds = {};
        declaredStages.forEach(function (row) { declaredIds[row.id] = true; });
        var utilityStages = state.utilityCalls.filter(function (row) {
          /* The same utility can be declared as a stage by the registry (for
           * example entailment_judge). Rendering it twice put two controls with
           * one `name` on the form; the stage row already carries its mode. */
          return !declaredIds[row.id];
        }).map(function (row) {
          return {
            id: row.id,
            label: row.id,
            description: row.description || "",
            scope: "utility",
            control: false,
            calls: {},
            estimated_calls: 1
          };
        });
        state.stages = declaredStages.concat(utilityStages);
        state.gates = payload.gates || [];
        var select = form.querySelector("select[name='mode']");
        if (!select) { return; }
        // Rebuilding the list (a locale change) must not silently change the
        // chosen mode back to the default.
        var previous = select.value;
        select.innerHTML = "";
        rows.forEach(function (row) {
          var flags = row.id === "swarm_tasktree"
            ? t("research.ask.mode_tasktree", "lead + helpers")
            : (row.critique && row.revise
              ? t("research.ask.mode_full", "critique + revise")
              : t("research.ask.mode_light", "no revision"));
          var calls = row.panel && row.panel.calls ? row.panel.calls : 1;
          var text = (row.label || row.id) + " \u00b7 " + flags +
            " \u00b7 " + calls + " call" + (calls === 1 ? "" : "s") +
            " \u00b7 \u2265" + row.min_agents;
          var option = el(form, "option", null, text);
          option.value = row.id;
          option.title = row.contract || "";
          if (row.panel && row.panel.roles && row.panel.roles.length) {
            option.title += " \u2014 panel: " + row.panel.roles.join(", ");
          }
          if (row.default) { option.selected = true; }
          select.appendChild(option);
        });
        if (previous && rows.some(function (row) { return row.id === previous; })) {
          select.value = previous;
        }
        syncUtilityTooltip(form);
        renderStageMatrix(form);
      })
      .catch(function () {
        status(form, t("research.ask.err.modes",
          "The mode list could not be read; the run will use Swarm · Convergence."), "warn");
      });
  }

  /* ── OPEN_GAPS §21.1 / AG5: the composer's compact plan summary ────────────
   * It names the exact selected agents and whether that came from a saved mode
   * default or the engine default, then links to the one editor. It is a read:
   * opening or changing the mode writes nothing. */
  function renderAgentPlanSummary(form) {
    var node = form && form.querySelector("[data-role='ask-agent-plan-summary']");
    if (!node) { return; }
    var select = form.querySelector("select[name='mode']");
    var mode = select && select.value ? select.value : "swarm_convergence";
    var modes = state.agentPlan.modes || [];
    var plan = null;
    modes.forEach(function (row) { if (row.mode === mode) { plan = row; } });
    if (!plan) {
      node.textContent = "";
      return;
    }
    var selected = plan.selected || [];
    var sourceText = plan.source === "mode-default" ? "saved default"
      : (plan.source === "session" ? "this run" : "engine default");
    var text;
    if (mode === "swarm_tasktree" && plan.roles && Object.keys(plan.roles).length) {
      text = Object.keys(plan.roles).map(function (role) {
        return role + "=" + plan.roles[role];
      }).join(" · ") + " · " + sourceText;
    } else {
      text = selected.length + " agent" + (selected.length === 1 ? "" : "s") +
        (selected.length ? " · " + selected.join(" → ") : "") + " · " + sourceText;
    }
    node.textContent = text;
    var link = el(form, "a", "pf-ask-plan-link", " · Plan agents");
    link.href = "/settings?mode=" + encodeURIComponent(mode) + "#agents";
    link.title = "Open the Agents page for this mode; changing a plan there writes only when you press Save";
    node.appendChild(link);
  }

  function readAgentPlan(form) {
    if (state.agentPlan.reading) { return; }
    state.agentPlan.reading = true;
    jsonFetch(API_V3 + "/agent-plan", { headers: { Accept: "application/json" } })
      .then(function (res) {
        state.agentPlan.reading = false;
        if (!res.ok) { return; }
        var body = payloadOf(res.body);
        state.agentPlan.modes = body.modes || [];
        state.agentPlan.loaded = true;
        renderAgentPlanSummary(form);
      })
      .catch(function () { state.agentPlan.reading = false; });
  }

  /* ── PART 374 (plan §6.6.1): the swarm-sequential sequence strip ───────────
   * One control inside the composer, visible only for Swarm · Sequential: the
   * ordered harnesses the chain will run, one step each. The active pool is the
   * membership surface the matrix editor already uses
   * (`POST /api/v3/agents/matrix` — `schedulable`), and the health badges come
   * from `POST /api/v3/agents/health/axes`. They are read apart on purpose: a
   * failed health read leaves every badge `unknown`, never green, and a failed
   * pool read says "pool unavailable" instead of rendering a stale list. The
   * input is relabelled "ordered sequence" for this mode and the request carries
   * `sequence`; it never sends the same value as `agents`. Every visible string
   * is a `research.ask.sequence*` key (the second argument here is the key, not
   * an English sentence, so a locale gap prints the key rather than English).
   */
  var SEQUENCE_MODE = "swarm_sequential";
  var SEQUENCE_WORKFLOW = "default";
  var SEQUENCE_HEALTH_MS = 8000;
  var SEQUENCE_RUNNING = ["running", "queued", "pending", "stopping"];
  var SEQUENCE_TERMINAL = ["completed", "no_lift", "no_improvement", "skipped",
                           "aborted", "failed", "interrupted", "cancelled"];
  var SEQUENCE_APPLY_STATUSES = ["completed", "no_lift"];

  function ts(key, vars) {
    // A key, not an English sentence, is the fallback: a locale that genuinely
    // lacks the band prints the key name (which missingKeys() reports) instead
    // of quietly showing English, and no English literal enters the strip.
    return t(key, key, vars);
  }

  function isSequenceMode(form) {
    var select = form.querySelector("select[name='mode']");
    return Boolean(select && select.value === SEQUENCE_MODE);
  }

  function sequenceInput(form) {
    return form.querySelector("input[name='agents']");
  }

  function sequencePart(form, role) {
    return form.querySelector("[data-role='" + role + "']");
  }

  function sequenceTokens(text) {
    return String(text || "").split(/[\s,]+/).filter(function (item) {
      return item.length > 0;
    });
  }

  function sequenceWrite(form) {
    var input = sequenceInput(form);
    if (input) { input.value = state.sequence.selected.join(", "); }
  }

  function sequenceSetError(form, text) {
    var node = sequencePart(form, "ask-sequence-error");
    if (!node) { return; }
    node.textContent = text || "";
    node.setAttribute("data-tone", text ? "bad" : "muted");
  }

  function sequenceSetStatus(form, text) {
    var node = sequencePart(form, "ask-sequence-status");
    if (node) { node.textContent = text || ""; }
  }

  function sequenceHealthEntry(harness) {
    return state.sequence.byId[harness] || null;
  }

  function sequenceHealth(harness) {
    var entry = sequenceHealthEntry(harness);
    return entry ? entry.health : "unknown";
  }

  function sequenceHealthText(entry) {
    var health = entry ? entry.health : "unknown";
    if (health === "healthy") { return ts("research.ask.sequence.health_healthy"); }
    if (health === "unavailable") {
      return ts("research.ask.sequence.health_unavailable_reason", {
        reason: String((entry && entry.reason) || ts("research.ask.sequence.unavailable"))
      });
    }
    if (health === "unhealthy") {
      var reason = String((entry && entry.reason) || "");
      return reason
        ? ts("research.ask.sequence.health_reason", { reason: reason })
        : ts("research.ask.sequence.health_unhealthy");
    }
    return ts("research.ask.sequence.health_unknown");
  }

  function sequenceHealthClass(health) {
    if (health === "healthy") { return "pf-badge pf-badge-ok"; }
    if (health === "unhealthy") { return "pf-badge pf-badge-alert"; }
    if (health === "unavailable") { return "pf-badge pf-badge-muted"; }
    // `unknown` is never green: it is a measurement that did not happen.
    return "pf-badge pf-badge-muted";
  }

  function sequenceStateText(word) {
    var known = {
      pending: "state_pending",
      running: "state_running",
      accepted: "state_accepted",
      rejected: "state_rejected",
      skipped: "state_skipped",
      failed: "state_failed",
      inactive: "state_inactive",
      cancelled: "state_cancelled",
      duplicate: "state_duplicate"
    };
    if (known[word]) { return ts("research.ask.sequence." + known[word]); }
    return String(word || ts("research.ask.sequence.state_pending"));
  }

  /* The chain's step words are the engine's, not a second vocabulary. Anything
   * unmapped is printed verbatim: a machine token the operator can paste into
   * the CLI beats a guess. */
  function sequenceStepState(raw) {
    var word = String(raw || "").toLowerCase();
    var table = { accepted: "accepted", kept: "accepted", committed: "accepted",
                  verified: "accepted", passed: "accepted",
                  rejected: "rejected", reverted: "rejected",
                  skipped: "skipped", failed: "failed", error: "failed",
                  running: "running", in_progress: "running", pending: "pending" };
    return table[word] || (word ? word : "pending");
  }

  function sequenceRunning() {
    var seq = state.sequence;
    if (seq.stopping) { return true; }
    if (state.running) { return true; }
    var facts = seq.facts;
    if (!facts) { return false; }
    if (facts.running === true) { return true; }
    return SEQUENCE_RUNNING.indexOf(String(facts.status || "")) >= 0;
  }

  function sequenceRecord(body) {
    // The status surface may put the chain record at the top level or under a
    // named key; every shape names the same facts, so all are read and the one
    // that carries them wins. A body with none of them is not a chain record.
    var roots = [body && body.run, body && body.chain, body && body.seq,
                 body && body.sequence_run];
    if (body && Array.isArray(body.items) && body.items.length) {
      roots.push(body.items[0]);
    }
    roots.push(body);
    for (var i = 0; i < roots.length; i += 1) {
      var candidate = roots[i];
      if (candidate && typeof candidate === "object" &&
          ("steps" in candidate || "stop_reason" in candidate ||
           "winner" in candidate || "spawned_harnesses" in candidate ||
           "skipped_harnesses" in candidate)) {
        return candidate;
      }
    }
    return null;
  }

  function sequenceCount(value) {
    if (Array.isArray(value)) { return value.length; }
    var number = Number(value);
    return isFinite(number) && value !== null && value !== "" ? number : null;
  }

  function sequenceCurrentStep(facts) {
    var steps = Array.isArray(facts.steps) ? facts.steps : [];
    for (var i = 0; i < steps.length; i += 1) {
      var row = steps[i] || {};
      var word = String(row.status || row.decision || "").toLowerCase();
      if (word === "running" || word === "in_progress") {
        return { step: row.step || i + 1,
                 agent: row.agent || row.harness || "-",
                 state: sequenceStepState(word) };
      }
    }
    var current = Number(facts.current_step || facts.step || 0);
    if (current) {
      var running = steps[current - 1] || {};
      return { step: current,
               agent: running.agent || running.harness || "-",
               state: sequenceStepState(running.status || "running") };
    }
    return null;
  }

  function sequenceFailure(facts) {
    if (!facts) { return ""; }
    var error = facts.error;
    if (error) {
      var detail = typeof error === "string"
        ? error
        : String(error.message || error.code || "");
      var step = facts.failed_step || facts.error_step ||
        ((facts.winner && facts.winner.step) || "-");
      if (detail) {
        return ts("research.ask.sequence.run_error", { step: step, detail: detail });
      }
    }
    var steps = Array.isArray(facts.steps) ? facts.steps : [];
    for (var i = 0; i < steps.length; i += 1) {
      var row = steps[i] || {};
      var stateWord = String(row.status || row.decision || "").toLowerCase();
      if (stateWord === "failed" || stateWord === "error") {
        return ts("research.ask.sequence.run_error", {
          step: row.step || i + 1,
          detail: String(row.error || row.reason || row.detail ||
                          ts("research.ask.sequence.state_failed"))
        });
      }
    }
    return "";
  }

  function sequenceChipState(harness, index) {
    var facts = state.sequence.facts;
    if (!facts) { return "pending"; }
    var steps = Array.isArray(facts.steps) ? facts.steps : [];
    var matched = null;
    var stepNumber = index + 1;
    steps.forEach(function (row, position) {
      if (!row || typeof row !== "object") { return; }
      // A step record names the registry id (`agent`) and the pool harness
      // (`harness`); the chip is keyed by the pool harness. Match either, and
      // number from `n` when the record uses it (the chain's own field).
      var agent = String(row.agent || "");
      var rowHarness = String(row.harness || row.agent || "");
      var number = Number(row.step || row.n || position + 1);
      var named = agent === harness || rowHarness === harness;
      if (named && number <= stepNumber) {
        if (!matched || number >= Number(matched.step || matched.n || 0)) { matched = row; }
      }
    });
    if (matched) { return sequenceStepState(matched.status || matched.decision); }
    var skipped = facts.skipped_harnesses;
    if (Array.isArray(skipped) && skipped.indexOf(harness) >= 0) { return "skipped"; }
    var current = Number(facts.current_step || facts.step || 0);
    if (current && stepNumber === current) { return "running"; }
    return "pending";
  }

  /* Pure: which matrix harnesses may this chain actually launch, and — when
   * the answer is "none" — why each one is refused.
   *
   * A harness is accepted when the matrix schedules it AND `agents.yaml`
   * declares a command for it. With no agents.yaml the intersection is empty;
   * the matrix still named a pool, so the strip shows that pool with each entry
   * marked unavailable for the recorded reason. Saying "the active pool has no
   * schedulable harness" while the matrix lists two is a false statement about
   * the matrix (measured in the browser, 2026-11-20). */
  function sequencePoolDecision(pool, statusBody) {
    var entries = (statusBody && Array.isArray(statusBody.entries))
      ? statusBody.entries : [];
    var available = {};
    entries.forEach(function (entry) {
      if (entry && entry.harness && entry.available !== false) {
        available[String(entry.harness)] = true;
      }
    });
    var accepted = pool.filter(function (harness) { return available[harness]; });
    var decision = { accepted: accepted, declaredCount: entries.length,
                     unavailable: {} };
    if (accepted.length) { return decision; }
    var fallback;
    if (statusBody && statusBody.error) {
      fallback = ts("research.ask.sequence.reason_agents_error",
        { detail: String(statusBody.error) });
    } else if (statusBody && statusBody.exists === false) {
      fallback = ts("research.ask.sequence.reason_agents_missing");
    } else if (!entries.length) {
      fallback = ts("research.ask.sequence.reason_agents_empty");
    } else {
      fallback = ts("research.ask.sequence.reason_agents_empty");
    }
    pool.forEach(function (harness) {
      var reason = fallback;
      entries.forEach(function (entry) {
        if (!entry || String(entry.harness || "") !== harness) { return; }
        if (entry.available === false) {
          reason = ts("research.ask.sequence.reason_agents_unavailable", {
            detail: String(entry.unavailable_reason || entry.reason || "-")
          });
        }
      });
      decision.unavailable[harness] = reason;
    });
    return decision;
  }

  function sequencePoolRead(form) {
    var seq = state.sequence;
    if (seq.busy) { return; }
    seq.form = form;
    seq.busy = true;
    sequenceSetStatus(form, "");
    jsonFetch(API_V3 + "/agents/matrix", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ workflow: SEQUENCE_WORKFLOW })
    }).then(function (res) {
      var payload = payloadOf(res.body);
      if (!res.ok) {
        throw new Error(String(payload.error || payload.detail || res.status));
      }
      var rows = payload.schedulable;
      if (!Array.isArray(rows)) {
        rows = (payload.cells || []).filter(function (row) {
          return row && row.eligible;
        }).map(function (row) { return row.harness; });
      }
      var pool = [];
      rows.forEach(function (row) {
        var id = typeof row === "string" ? row
          : String((row && (row.harness || row.id)) || "");
        if (id && pool.indexOf(id) < 0) { pool.push(id); }
      });
      if (!pool.length) { throw { poolEmpty: true }; }
      // The chain's pool is a matrix cell *and* an `agents.yaml` command: the
      // runner resolves both, so a roster harness with no declared command is
      // refused as E_SEQ_UNKNOWN_AGENT. The strip must offer the pool the run
      // will accept, not the wider matrix — showing a green chip the run then
      // refuses was measured in the browser, 2026-11-19.
      return jsonFetch(API_V3 + "/agents/status", {
        method: "GET",
        headers: { Accept: "application/json" }
      }).then(function (statusRes) {
        var statusBody = payloadOf(statusRes.body);
        if (!statusRes.ok) {
          throw new Error(String(statusBody.error || statusBody.detail ||
            statusRes.status));
        }
        var decision = sequencePoolDecision(pool, statusBody);
        seq.declaredCount = decision.declaredCount;
        if (!decision.accepted.length) {
          /* The matrix named a pool, but no harness has a declared command.
           * Show the pool — the add/refresh row stays usable — and mark every
           * entry unavailable with the recorded reason. */
          seq.pool = pool.slice(0);
          seq.unavailable = decision.unavailable;
          seq.poolError = "";
          seq.byId = {};
          pool.forEach(function (harness) {
            seq.byId[harness] = { id: harness, health: "unavailable",
                                  reason: decision.unavailable[harness] };
          });
          seq.lastPoolAt = Date.now();
          seq.loaded = true;
          seq.healthError = "";
          seq.busy = false;
          renderSequence();
          return;
        }
        seq.pool = decision.accepted;
        seq.unavailable = {};
        seq.poolError = "";
        seq.lastPoolAt = Date.now();
        sequenceHealthRead(form);
      });
    }).catch(function (err) {
      seq.busy = false;
      seq.pool = [];
      seq.byId = {};
      seq.unavailable = {};
      seq.declaredCount = 0;
      seq.poolError = err && err.poolEmpty
        ? "pool_empty"
        : ((err && err.message) || ts("research.ask.sequence.unavailable"));
      seq.healthError = "";
      seq.loaded = true;
      renderSequence();
    });
  }

  function sequenceHealthRead(form) {
    var seq = state.sequence;
    jsonFetch(API_V3 + "/agents/health/axes", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ workflow: SEQUENCE_WORKFLOW, mode: SEQUENCE_MODE })
    }).then(function (res) {
      var payload = payloadOf(res.body);
      if (!res.ok) {
        throw new Error(String(payload.error || payload.detail || res.status));
      }
      var cells = Array.isArray(payload.cells) ? payload.cells : [];
      var byHarness = {};
      cells.forEach(function (cell) {
        if (cell && cell.harness) { byHarness[cell.harness] = cell; }
      });
      var view = {};
      var unavailable = seq.unavailable || {};
      seq.pool.forEach(function (harness) {
        if (unavailable[harness]) {
          /* Health is a measurement; "no declared command" is not a health
           * verdict, and the health route would overwrite the real reason with
           * "unknown". The recorded refusal outranks it. */
          view[harness] = { id: harness, health: "unavailable",
                            reason: unavailable[harness] };
          return;
        }
        var cell = byHarness[harness];
        var entry = { id: harness, health: "unknown", reason: "" };
        if (cell) {
          var reason = String(cell.reason || "");
          var runtime = String(cell.runtime_state || "active");
          if (cell.harness_ok === false) {
            entry.health = "unhealthy";
            entry.reason = reason || "health_check_failed";
          } else if (cell.llm_ok === false) {
            entry.health = "unhealthy";
            entry.reason = reason || "llm_unavailable";
          } else if (runtime && runtime !== "active") {
            entry.health = "unhealthy";
            entry.reason = runtime;
          } else if (cell.harness_ok === true && cell.llm_ok === true) {
            entry.health = "healthy";
          }
        }
        view[harness] = entry;
      });
      seq.byId = view;
      seq.healthError = "";
    }).catch(function (err) {
      // A separate predicate failed: every badge is `unknown`, never green.
      var view = {};
      seq.pool.forEach(function (harness) {
        view[harness] = { id: harness, health: "unknown", reason: "" };
      });
      seq.byId = view;
      seq.healthError = (err && err.message) || ts("research.ask.sequence.unavailable");
    }).then(function () {
      seq.busy = false;
      seq.loaded = true;
      renderSequence();
    });
  }

  function sequenceRefresh(form) {
    state.sequence.loaded = false;
    sequencePoolRead(form);
  }

  function sequencePoolDetail() {
    var error = state.sequence.poolError;
    return error === "pool_empty"
      ? ts("research.ask.sequence.pool_empty")
      : error;
  }

  function sequenceMaybeRefresh(form) {
    var seq = state.sequence;
    if (!isSequenceMode(form) || seq.busy) { return; }
    if (Date.now() - seq.lastPoolAt < SEQUENCE_HEALTH_MS) { return; }
    sequencePoolRead(form);
  }

  function sequenceLabel(form) {
    var input = sequenceInput(form);
    var label = form.querySelector("[data-role='ask-agents-label']") ||
      form.querySelector("label[for='pf-ask-agents']");
    var active = isSequenceMode(form);
    if (label) {
      var key = active ? "research.ask.sequence.input" : "research.ask.agents";
      label.setAttribute("data-i18n", key);
      label.textContent = ts(key);
    }
    if (!input) { return; }
    if (active) {
      if (state.sequence.originalTitle === undefined) {
        state.sequence.originalTitle = input.getAttribute("title");
      }
      input.setAttribute("data-i18n-title", "research.ask.sequence.input_hint");
      input.setAttribute("title", ts("research.ask.sequence.input_hint"));
    } else {
      input.removeAttribute("data-i18n-title");
      if (state.sequence.originalTitle) {
        input.setAttribute("title", state.sequence.originalTitle);
      }
    }
  }

  function sequenceSummary(host) {
    var node = host.querySelector("[data-role='ask-sequence-summary']");
    if (!node) { return; }
    node.textContent = "";
    var seq = state.sequence;
    if (seq.poolError) {
      node.appendChild(el(host, "span", "pf-micro-count",
        ts("research.ask.sequence.pool_unavailable", { detail: sequencePoolDetail() })));
      return;
    }
    if (!seq.loaded) {
      node.appendChild(el(host, "span", "pf-micro-count",
        ts("research.ask.sequence.summary", { selected: seq.selected.length, pool: 0 })));
      return;
    }
    if (seq.pool.length && sequenceUnavailableCount()) {
      /* Both facts, in one line: the matrix has a pool, agents.yaml declares
       * none of it. Neither number is allowed to hide the other. */
      node.appendChild(el(host, "span", "pf-micro-count",
        ts("research.ask.sequence.pool_matrix_only",
           { pool: seq.pool.length, declared: seq.declaredCount })));
      return;
    }
    node.appendChild(el(host, "span", null,
      ts("research.ask.sequence.summary",
         { selected: seq.selected.length, pool: seq.pool.length })));
  }

  function sequenceChipButton(chip, action, glyph, label, index, disabled) {
    var button = el(chip, "button", "pf-ask-sequence-action", glyph);
    button.type = "button";
    button.setAttribute("data-action", action);
    button.setAttribute("aria-label", label);
    button.setAttribute("title", label);
    if (disabled) {
      button.disabled = true;
      button.setAttribute("aria-disabled", "true");
    }
    button.addEventListener("click", function (event) {
      event.preventDefault();
      sequenceAction(action, index);
    });
    return button;
  }

  function sequenceChips(host) {
    var list = host.querySelector("[data-role='ask-sequence-chips']");
    if (!list) { return; }
    list.setAttribute("aria-label", ts("research.ask.sequence.list"));
    list.textContent = "";
    var seq = state.sequence;
    var running = sequenceRunning();
    var seen = {};
    seq.selected.forEach(function (harness, index) {
      var step = index + 1;
      var first = seen[harness];
      if (first === undefined) { seen[harness] = step; }
      var duplicate = first !== undefined;
      var inactive = Boolean(seq.loaded && !seq.poolError && seq.pool.length &&
                             seq.pool.indexOf(harness) < 0);
      var health = inactive ? "unknown" : sequenceHealth(harness);
      var entry = inactive ? null : sequenceHealthEntry(harness);
      var chipState = duplicate ? "duplicate" : sequenceChipState(harness, index);
      var healthText = inactive
        ? ts("research.ask.sequence.state_inactive")
        : sequenceHealthText(entry);
      var chip = el(list, "div", "pf-ask-plan-choice");
      chip.setAttribute("role", "listitem");
      chip.setAttribute("data-role", "ask-sequence-chip");
      chip.setAttribute("data-harness", harness);
      chip.setAttribute("data-step", String(step));
      chip.setAttribute("aria-label", ts("research.ask.sequence.chip_label", {
        step: step, agent: harness, health: healthText,
        state: sequenceStateText(chipState)
      }));
      if (inactive) {
        chip.setAttribute("data-inactive", "true");
      } else if (health === "unhealthy") {
        // Unhealthy is a refusal at launch; the chip states it in words, not colour.
        chip.setAttribute("aria-disabled", "true");
      }
      chip.appendChild(el(chip, "span", "pf-badge",
        (duplicate ? "#" + step : ts("research.ask.sequence.step_label", { step: step })) +
        " \u00b7 " + harness));
      chip.appendChild(el(chip, "span",
        duplicate ? "pf-badge pf-badge-alert" : sequenceHealthClass(health),
        healthText));
      chip.appendChild(el(chip, "span", "pf-badge pf-badge-muted",
        sequenceStateText(chipState)));
      var actions = el(chip, "span", "pf-row-actions");
      actions.appendChild(sequenceChipButton(chip, "up", "\u2191",
        ts("research.ask.sequence.move_up", { agent: harness }), index, running || index === 0));
      actions.appendChild(sequenceChipButton(chip, "down", "\u2193",
        ts("research.ask.sequence.move_down", { agent: harness }), index,
        running || index === seq.selected.length - 1));
      actions.appendChild(sequenceChipButton(chip, "remove", "\u00d7",
        ts("research.ask.sequence.remove", { agent: harness }), index, running));
      chip.appendChild(actions);
      list.appendChild(chip);
    });
  }

  function sequenceAddRow(host) {
    var row = host.querySelector("[data-role='ask-sequence-add-row']");
    var select = host.querySelector("[data-role='ask-sequence-add']");
    var add = host.querySelector("[data-role='ask-sequence-add-button']");
    if (!row || !select || !add) { return; }
    var seq = state.sequence;
    var running = sequenceRunning();
    row.hidden = Boolean(seq.poolError) || !seq.loaded;
    select.textContent = "";
    select.disabled = running;
    add.disabled = running;
    var firstEnabled = null;
    seq.pool.forEach(function (harness) {
      var entry = sequenceHealthEntry(harness);
      var selected = seq.selected.indexOf(harness) >= 0;
      var unhealthy = Boolean(entry && entry.health === "unhealthy");
      var unavailable = Boolean(entry && entry.health === "unavailable");
      var text = harness + " \u00b7 " + sequenceHealthText(entry);
      if (selected) { text += " \u00b7 " + ts("research.ask.sequence.add_selected"); }
      var option = el(select, "option", null, text);
      option.value = harness;
      var disabled = running || selected || unhealthy || unavailable;
      option.disabled = disabled;
      if (unhealthy || unavailable) {
        option.setAttribute("title", String((entry && entry.reason) || "unavailable"));
      }
      if (!disabled && firstEnabled === null) { firstEnabled = harness; }
      select.appendChild(option);
    });
    if (firstEnabled !== null) { select.value = firstEnabled; }
    if (firstEnabled === null) {
      add.disabled = true;
      var blocked = null;
      seq.pool.forEach(function (harness) {
        if (blocked) { return; }
        var entry = sequenceHealthEntry(harness);
        if (entry && entry.health === "unavailable") { blocked = entry.reason; }
      });
      if (blocked) { add.setAttribute("title", String(blocked)); }
      return;
    }
    add.removeAttribute("title");
  }

  function sequenceUnavailableCount() {
    var unavailable = state.sequence.unavailable || {};
    return Object.keys(unavailable).length;
  }

  function sequenceUnavailableReason() {
    var unavailable = state.sequence.unavailable || {};
    var keys = Object.keys(unavailable);
    return keys.length ? String(unavailable[keys[0]]) : "";
  }

  function sequenceInline(host) {
    var status = host.querySelector("[data-role='ask-sequence-status']");
    if (!status) { return; }
    var seq = state.sequence;
    var parts = [];
    if (seq.poolError) {
      parts.push(ts("research.ask.sequence.pool_unavailable", { detail: sequencePoolDetail() }));
    } else if (seq.healthError) {
      parts.push(ts("research.ask.sequence.health_unavailable", { detail: seq.healthError }));
    }
    if (seq.pool.length && sequenceUnavailableCount()) {
      // The matrix's pool and the missing command are both stated; asking the
      // operator to "select at least two" when every offered entry is refused
      // would be advice they cannot follow (measured in the browser, 2026-11-20).
      parts.push(ts("research.ask.sequence.pool_no_command",
        { pool: seq.pool.length, reason: sequenceUnavailableReason() }));
    } else if (!sequenceRunning() && seq.selected.length < 2) {
      // The inline refusal under two, not a silent disabled button.
      parts.push(ts("research.ask.sequence.use_solo"));
    }
    status.textContent = parts.join(" \u00b7 ");
  }

  function sequenceApplyState(facts) {
    var status = String((facts && facts.status) || "");
    var offered = SEQUENCE_APPLY_STATUSES.indexOf(status) >= 0;
    if (!offered) { return { offered: false, enabled: false, reason: "" }; }
    if (state.sequence.applied) { return { offered: true, enabled: false, reason: "" }; }
    var winner = (facts && facts.winner) || null;
    var commit = String((winner && (winner.commit || winner.sha)) || "");
    var info = (facts && (facts.apply || facts.apply_ready ||
                          facts.apply_preconditions)) || null;
    if (!info) {
      // The preconditions are evaluated by `seq apply` itself; an unreported
      // readiness leaves the action available, and its refusal is the answer.
      return { offered: true, enabled: true, commit: commit,
               reason: commit
                 ? ts("research.ask.sequence.apply_ready",
                      { commit: commit.slice(0, 12) })
                 : "" };
    }
    if (info.dirty === true) {
      return { offered: true, enabled: false, commit: commit,
               reason: ts("research.ask.sequence.apply_dirty") };
    }
    if (info.head_moved === true || info.operator_head_moved === true ||
        info.head_matches === false) {
      return { offered: true, enabled: false, commit: commit,
               reason: ts("research.ask.sequence.apply_moved") };
    }
    if (info.allowed === false) {
      return { offered: true, enabled: false, commit: commit,
               reason: String(info.reason || "") ||
                 ts("research.ask.sequence.apply_unreported") };
    }
    return { offered: true, enabled: true, commit: commit,
             reason: commit
               ? ts("research.ask.sequence.apply_ready",
                    { commit: commit.slice(0, 12) })
               : "" };
  }

  function sequenceAppliedText() {
    var applied = state.sequence.applied || {};
    var text = ts("research.ask.sequence.apply_applied", {
      sha: String(applied.commit || "").slice(0, 12) || "-"
    });
    return text + " \u00b7 " + (applied.branchDeleted
      ? ts("research.ask.sequence.apply_branch_removed")
      : ts("research.ask.sequence.apply_branch_kept"));
  }

  function sequenceRun(host) {
    var node = host.querySelector("[data-role='ask-sequence-run']");
    var stopButton = host.querySelector("[data-role='ask-sequence-stop']");
    var applyButton = host.querySelector("[data-role='ask-sequence-apply']");
    var applyReason = host.querySelector("[data-role='ask-sequence-apply-reason']");
    var seq = state.sequence;
    var facts = seq.facts;
    var running = sequenceRunning();
    var status = String((facts && facts.status) || "");
    var terminal = SEQUENCE_TERMINAL.indexOf(status) >= 0;
    var parts = [];
    if (seq.stopping) {
      parts.push(ts("research.ask.sequence.stopping"));
    }
    if (facts) {
      if (status) {
        parts.push(ts("research.ask.sequence.run_finished", { status: status }));
      }
      var currentStep = sequenceCurrentStep(facts);
      if (running && currentStep) {
        parts.push(ts("research.ask.sequence.run_running", {
          step: currentStep.step, agent: currentStep.agent, state: currentStep.state
        }));
      }
      var spawned = sequenceCount(facts.spawned_harnesses);
      var skipped = sequenceCount(facts.skipped_harnesses);
      if (spawned !== null || skipped !== null) {
        parts.push(ts("research.ask.sequence.run_counts", {
          spawned: spawned === null ? "-" : spawned,
          skipped: skipped === null ? "-" : skipped
        }));
      }
      var winner = facts.winner;
      if (winner && (winner.agent || winner.harness)) {
        parts.push(ts("research.ask.sequence.run_winner", {
          agent: winner.agent || winner.harness,
          commit: String(winner.commit || winner.sha || "").slice(0, 12) || "-"
        }));
      } else if (terminal) {
        parts.push(ts("research.ask.sequence.run_no_winner"));
      }
      if (facts.stop_reason) {
        parts.push(ts("research.ask.sequence.run_stop_reason",
          { reason: facts.stop_reason }));
      }
      var failure = sequenceFailure(facts);
      if (failure) { parts.push(failure); }
      // Every terminal failure path removes its worktrees; the strip says so
      // instead of leaving the operator to guess whether cleanup happened.
      if (facts.stop_reason === "cancelled" || status === "cancelled" ||
          status === "failed" || status === "aborted" ||
          status === "interrupted") {
        parts.push(ts("research.ask.sequence.run_cleanup"));
      }
    }
    if (node) { node.textContent = parts.join(" \u00b7 "); }
    if (stopButton) {
      stopButton.hidden = !running;
      stopButton.disabled = Boolean(seq.stopping);
      stopButton.setAttribute("aria-disabled", seq.stopping ? "true" : "false");
    }
    var apply = sequenceApplyState(facts);
    if (applyButton) {
      applyButton.hidden = !apply.offered || Boolean(seq.applied);
      applyButton.disabled = !apply.enabled || seq.applyBusy;
      applyButton.setAttribute("aria-busy", seq.applyBusy ? "true" : "false");
      applyButton.setAttribute("aria-disabled", apply.enabled ? "false" : "true");
      applyButton.setAttribute("title", seq.applied ? sequenceAppliedText() : apply.reason);
    }
    if (applyReason) {
      if (seq.applied) { applyReason.textContent = sequenceAppliedText(); }
      else if (apply.offered && !apply.enabled && apply.reason) {
        applyReason.textContent = ts("research.ask.sequence.apply_disabled",
          { reason: apply.reason });
      } else if (apply.offered) {
        applyReason.textContent = apply.reason;
      } else {
        applyReason.textContent = "";
      }
    }
  }

  function sequenceSubmitGate(form) {
    var submit = form.querySelector("[data-role='ask-submit']");
    if (!submit) { return; }
    // The button's own title promises it is "disabled until a task is written").
    // Only the sequence-count gate used to be implemented, so the visual and
    // ARIA state said the opposite of the control's contract with an empty box
    // (measured in the browser, 2026-11-20). Task text is the primary gate.
    var area = form.querySelector("textarea[name='task']");
    var hasTask = Boolean(area && String(area.value || "").trim());
    // While a chain runs the same button is the follow-up injection control, so
    // the two-harness gate applies only to a fresh submit.
    var gated = !hasTask || state.busy ||
      (isSequenceMode(form) && !state.running &&
       state.sequence.selected.length < 2);
    if (gated) {
      submit.disabled = true;
      submit.setAttribute("aria-disabled", "true");
    } else {
      submit.disabled = false;
      submit.removeAttribute("aria-disabled");
    }
  }

  function renderSequence() {
    var form = state.sequence.form;
    if (!form) { return; }
    var host = sequencePart(form, "ask-sequence");
    var help = sequencePart(form, "ask-sequence-help");
    var active = isSequenceMode(form);
    sequenceLabel(form);
    if (help) { help.hidden = !active; }
    var input = sequenceInput(form);
    if (input) {
      if (active) {
        input.setAttribute("aria-describedby",
          "pf-ask-sequence-status pf-ask-sequence-error");
        input.readOnly = sequenceRunning();
      } else {
        input.removeAttribute("aria-describedby");
        input.readOnly = false;
      }
    }
    if (!host) { sequenceSubmitGate(form); return; }
    host.hidden = !active;
    if (!active) { sequenceSubmitGate(form); return; }
    sequenceSummary(host);
    sequenceChips(host);
    sequenceAddRow(host);
    sequenceInline(host);
    sequenceRun(host);
    sequenceSubmitGate(form);
  }

  function sequenceSync(form) {
    state.sequence.form = form;
    if (isSequenceMode(form)) {
      var details = form.querySelector(".pf-ask-options");
      if (details) { details.open = true; }
      if (!state.sequence.loaded && !state.sequence.busy) {
        sequencePoolRead(form);
        return;
      }
    }
    renderSequence();
  }

  function sequenceAction(action, index) {
    var form = state.sequence.form;
    if (!form) { return; }
    var seq = state.sequence;
    var harness = seq.selected[index];
    if (!harness) { return; }
    if (action === "remove") {
      seq.selected.splice(index, 1);
      sequenceSetError(form, "");
    } else if (action === "up" && index > 0) {
      seq.selected.splice(index - 1, 2, seq.selected[index], seq.selected[index - 1]);
    } else if (action === "down" && index < seq.selected.length - 1) {
      seq.selected.splice(index, 2, seq.selected[index + 1], seq.selected[index]);
    }
    sequenceWrite(form);
    renderSequence();
    sequenceFocus(form, harness, action);
  }

  function sequenceFocus(form, harness, action) {
    var chips = form.querySelectorAll("[data-role='ask-sequence-chip']");
    for (var i = 0; i < chips.length; i += 1) {
      if (chips[i].getAttribute("data-harness") !== harness) { continue; }
      var target = chips[i].querySelector("[data-action='" + action + "']");
      if (target && target.focus) {
        try { target.focus({ preventScroll: true }); } catch (err) { target.focus(); }
        return;
      }
      var remove = chips[i].querySelector("[data-action='remove']");
      if (remove && remove.focus) { remove.focus(); return; }
    }
  }

  function sequenceAdd(form) {
    var select = sequencePart(form, "ask-sequence-add");
    var seq = state.sequence;
    if (!select) { return; }
    var harness = String(select.value || "");
    if (!harness || seq.selected.indexOf(harness) >= 0) { return; }
    var entry = sequenceHealthEntry(harness);
    if (entry && entry.health === "unhealthy") { return; }
    if (seq.pool.indexOf(harness) < 0) { return; }
    seq.selected.push(harness);
    sequenceWrite(form);
    sequenceSetError(form, "");
    renderSequence();
    sequenceFocus(form, harness, "up");
  }

  function sequenceProblem() {
    var selected = state.sequence.selected;
    var seen = {};
    for (var i = 0; i < selected.length; i += 1) {
      var harness = selected[i];
      if (seen[harness] !== undefined) {
        return ts("research.ask.sequence.err_duplicate",
          { agent: harness, first: seen[harness], second: i + 1 });
      }
      seen[harness] = i + 1;
    }
    if (selected.length < 2) { return ts("research.ask.sequence.use_solo"); }
    var seq = state.sequence;
    // Only the facts this composer actually read can be refused locally. When the
    // pool is unavailable an explicit sequence may still be typed: the run
    // validates it and answers with the same code.
    if (seq.loaded && !seq.poolError && seq.pool.length) {
      for (var j = 0; j < selected.length; j += 1) {
        if (seq.pool.indexOf(selected[j]) < 0) {
          return ts("research.ask.sequence.err_inactive", { agent: selected[j] });
        }
      }
      for (var k = 0; k < selected.length; k += 1) {
        var entry = sequenceHealthEntry(selected[k]);
        if (entry && entry.health === "unhealthy") {
          return ts("research.ask.sequence.err_unhealthy", {
            agent: selected[k],
            reason: String(entry.reason || ts("research.ask.sequence.health_unhealthy"))
          });
        }
      }
    }
    return "";
  }

  function sequenceStop(form) {
    if (!state.taskId) { return; }
    state.sequence.stopping = true;
    renderSequence();
    sequenceSetStatus(form, ts("research.ask.sequence.stopping"));
    stop(form);
  }

  function sequenceApply(form) {
    var seq = state.sequence;
    var taskId = seq.taskId || state.taskId;
    if (!taskId || seq.applyBusy) { return; }
    seq.applyBusy = true;
    renderSequence();
    jsonFetch(API + "/apply", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ task_id: taskId, delete_branch: false })
    }).then(function (res) {
      var payload = payloadOf(res.body);
      seq.applyBusy = false;
      if (!res.ok || !payload.applied) {
        var error = payload.error;
        var detail = payload.message
          || (error && typeof error === "object" && (error.message || error.code))
          || (typeof error === "string" ? error : "")
          || String(res.status);
        sequenceSetError(form,
          ts("research.ask.sequence.apply_failed", { detail: String(detail) }));
        renderSequence();
        return;
      }
      seq.applied = {
        commit: String(payload.commit || ""),
        branchDeleted: payload.branch_deleted === true,
        message: String(payload.message || "")
      };
      sequenceSetError(form, "");
      renderSequence();
    }).catch(function (err) {
      seq.applyBusy = false;
      sequenceSetError(form, ts("research.ask.sequence.apply_failed",
        { detail: (err && err.message) || "-" }));
      renderSequence();
    });
  }

  function sequenceOnModeChange(form) {
    var input = sequenceInput(form);
    if (isSequenceMode(form)) {
      if (input) { state.sequence.selected = sequenceTokens(input.value); }
      sequenceSetError(form, "");
      sequenceSync(form);
      sequenceHydrate(form);
    } else {
      state.sequence.selected = [];
      sequenceSetError(form, "");
      sequenceSync(form);
    }
  }

  /* A chain started from the CLI (or a console reload) has no ask response in
   * this tab. The status route reports the newest run — a chain task's phase is
   * its chain status — so the strip hydrates the finished run it did not watch,
   * instead of pretending no chain exists. Never overwrites a live tab's seen
   * facts. */
  function sequenceHydrate(form) {
    if (!isSequenceMode(form) || state.sequence.facts) { return; }
    jsonFetch(API + "/status", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: "{}"
    }).then(function (res) {
      var body = payloadOf(res.body);
      if (!body || !body.chain || state.sequence.facts) { return; }
      if (!state.sequence.taskId) {
        state.sequence.taskId = String(body.session || body.task_id || "");
      }
      // The finished chain already names its order; showing "0 of N" beside its
      // result would be a second, wrong fact. Adopt the recorded order so the
      // chips can print each step's decision and a re-run is one click away.
      var recorded = Array.isArray(body.sequence) ? body.sequence : [];
      if (!state.sequence.selected.length && recorded.length) {
        state.sequence.selected = recorded.filter(function (name) {
          return typeof name === "string" && name;
        });
        sequenceWrite(form);
      }
      updateSequenceRun(form, body, String(body.phase || ""));
    }).catch(function () { /* the strip stays at its honest empty state */ });
  }

  function updateSequenceRun(form, body, phase) {
    if (!isSequenceMode(form)) { return; }
    var facts = sequenceRecord(body);
    if (facts) {
      facts = Object.assign({}, facts);
      if (!facts.error && body && (body.error || body.chain_error)) {
        facts.error = body.error || body.chain_error;
      }
      if (!facts.failed_step && body && body.failed_step) {
        facts.failed_step = body.failed_step;
      }
      state.sequence.facts = facts;
      var status = String(facts.status || phase || "");
      if (SEQUENCE_TERMINAL.indexOf(status) >= 0) {
        state.sequence.stopping = false;
      }
      if (!state.sequence.taskId && body && body.session) {
        state.sequence.taskId = String(body.session);
      }
    }
    renderSequence();
  }

  function sequenceRefusal(payload) {
    var error = payload && payload.error;
    var code = "";
    var detail = "";
    if (error && typeof error === "object") {
      code = String(error.code || "");
      detail = String(error.message || "");
    } else if (typeof error === "string") {
      code = error;
    }
    if (!code && payload && payload.code) { code = String(payload.code); }
    var fields = (payload && payload.fields) || [];
    if (!code || code.indexOf("E_SEQ_") !== 0) {
      var joined = fields.join(" ");
      var match = String(joined).match(/E_SEQ_[A-Z_]+/);
      code = match ? match[0] : code;
    }
    if (code === "E_SEQ_USE_SOLO") { return ts("research.ask.sequence.use_solo"); }
    if (code === "E_SEQ_DUPLICATE_HARNESS") {
      return ts("research.ask.sequence.err_duplicate", {
        agent: (payload && (payload.harness || payload.agent)) || fields[0] || "-",
        first: (payload && payload.first_step) || fields[1] || "-",
        second: (payload && payload.second_step) || fields[2] || "-"
      });
    }
    if (code === "E_SEQ_INACTIVE_HARNESS") {
      return ts("research.ask.sequence.err_inactive", {
        agent: (payload && (payload.harness || payload.agent)) || fields[0] || "-"
      });
    }
    if (code === "E_SEQ_UNHEALTHY") {
      return ts("research.ask.sequence.err_unhealthy", {
        agent: (payload && (payload.harness || payload.agent)) || fields[0] || "-",
        reason: (payload && payload.reason) || fields[1] || "-"
      });
    }
    return ts("research.ask.sequence.err_refused", {
      detail: detail || code || fields.join(", ") || "-"
    });
  }

  /* A run's session file is written by the child after the spawn receipt, so a
   * single refresh at submit time asked before the new session existed and the
   * panel kept the previous run. Measured in the browser, 2026-11-18. Four
   * bounded reads (not a poll: they stop) cover the write; a live run then
   * follows by task id, a background run intentionally stops here. */
  function refreshPanelAfterStart() {
    refreshPanel();
    [600, 1800, 4000].forEach(function (ms) {
      window.setTimeout(refreshPanel, ms);
    });
  }

  function showInject(form, visible) {
    var inject = form.querySelector("[data-role='ask-inject']");
    if (inject) { inject.hidden = !visible; }
    var submit = form.querySelector("[data-role='ask-submit']");
    if (submit) {
      submit.textContent = visible
        ? t("research.ask.inject", "Inject follow-up")
        : t("research.ask.submit", "Ask and run");
    }
  }

  function refreshPanel() {
    // The panel's stream is a snapshot, not a subscription. A run that starts
    // or ends is exactly the moment that snapshot is stale; ask the panel to
    // re-read it instead of waiting for the operator to press Refresh.
    try {
      // A document listener does not receive a window event: dispatch on the
      // document the panel listens to, and fall back to window only if there is
      // no document (a harness).
      (document || window).dispatchEvent(new CustomEvent("pf:research-refresh", { bubbles: true }));
    } catch (err) { /* an old browser keeps the manual Refresh control */ }
  }

  function showStop(form, visible) {
    var stop = form.querySelector("[data-role='ask-stop']");
    if (stop) { stop.hidden = !visible; }
  }

  function follow(form, taskId) {
    if (state.timer) { window.clearTimeout(state.timer); state.timer = null; }
    var startedAt = Date.now();
    var tick = function () {
      // Ask about THIS task, not "the latest". A just-spawned run has not
      // written its session for a few milliseconds; the latest-session read
      // then returns the previous terminal run and the composer believes the
      // new run finished instantly.
      jsonFetch(API + "/status", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ task_id: taskId })
      })
        .then(function (res) {
          var body = payloadOf(res.body);
          var phase = String(body.phase || "");
          state.phase = phase;
          /* Same answer, same tick: the banner and the pipeline both update
           * from the status route instead of waiting for the panel stream. */
          paintRunFromStatus(form, body);
          if (phase === "absent" && Date.now() - startedAt < 5000) {
            state.timer = window.setTimeout(tick, 500);
            return;
          }
          if (body.session && !state.taskId) { state.taskId = String(body.session); }
          if (phase) {
            status(form, t("research.ask.phase", "Run {task} \u00b7 {phase}",
              { task: taskId, phase: phase }), "ok");
            /* PART 385: the panel stream is a snapshot, so a live pipeline
             * would stand still between submit and completion. The follow tick
             * already asks the status route; re-reading the panel from the
             * same answer keeps the stage bar and the log current without a
             * second timer or a second source of truth. */
            if (TERMINAL.indexOf(phase) < 0) { refreshPanel(); }
          }
          updateSequenceRun(form, body, phase);
          if (TERMINAL.indexOf(phase) >= 0) {
            state.running = false;
            showStop(form, false);
            showInject(form, false);
            state.timer = null;
            updateSequenceRun(form, body, phase);
            refreshPanel();
            return;
          }
          if (phase) {
            state.running = true;
            showStop(form, true);
            showInject(form, true);
          }
          state.timer = window.setTimeout(tick, POLL_MS);
        })
        .catch(function () {
          state.timer = window.setTimeout(tick, POLL_MS);
        });
    };
    tick();
  }

  function optionValues(form) {
    var values = { source_types: [] };
    var boxes = form.querySelectorAll("input[name='source_types']");
    if (!boxes.length) {
      // A host that does not render the source controls (an older page or a
      // test harness) gets the general discovery pair. The biomedical,
      // clinical and regulatory types are opt-in by wording or by checkbox;
      // the old five-type fallback sent every pop-culture question to PubMed.
      values.source_types = ["web", "academic"];
    }
    form.querySelectorAll("input[name='source_types']:checked").forEach(function (box) {
      values.source_types.push(box.value);
    });
    ["depth", "breadth", "output_format", "run_mode"].forEach(function (name) {
      var node = form.querySelector("[name='" + name + "']");
      if (node && node.value) { values[name] = node.value; }
    });
    return values;
  }

  function fillPlan(form, plan) {
    var host = form.querySelector("[data-role='ask-plan']");
    if (!host) { return; }
    host.textContent = "";
    host.hidden = false;
    var title = el(form, "h3", "pf-ask-plan-title",
      t("research.ask.plan", "Plan for this run"));
    title.setAttribute("data-i18n", "research.ask.plan");
    host.appendChild(title);
    var list = el(form, "div", "pf-ask-plan-questions");
    (plan.questions || []).forEach(function (question) {
      var row = el(form, "div", "pf-ask-plan-question");
      row.appendChild(el(form, "label", "pf-ask-plan-label", question.question));
      var input;
      if (question.kind === "multi") {
        input = el(form, "div", "pf-ask-plan-multi");
        (question.choices || []).forEach(function (choice) {
          var wrap = el(form, "label", "pf-ask-plan-choice");
          var box = el(form, "input", null, null);
          box.type = "checkbox";
          box.value = choice.value;
          box.checked = (question.default || []).indexOf(choice.value) >= 0;
          wrap.appendChild(box);
          wrap.appendChild(el(form, "span", null, choice.label));
          input.appendChild(wrap);
        });
      } else {
        input = el(form, "select", "pf-ask-plan-select");
        (question.choices || []).forEach(function (choice) {
          var opt = el(form, "option", null, choice.label);
          opt.value = choice.value;
          if (choice.value === question.default) { opt.selected = true; }
          input.appendChild(opt);
        });
      }
      input.setAttribute("data-question", question.id);
      row.appendChild(input);
      if (question.why) {
        row.appendChild(el(form, "p", "pf-ask-plan-why", question.why));
      }
      list.appendChild(row);
    });
    host.appendChild(list);
    var actions = el(form, "div", "pf-ask-plan-actions");
    var approve = el(form, "button", "pf-ask-plan-approve",
      t("research.ask.approve", "Approve and run"));
    approve.type = "button";
    approve.setAttribute("data-i18n", "research.ask.approve");
    approve.addEventListener("click", function () {
      var answers = {};
      list.querySelectorAll("[data-question]").forEach(function (node) {
        var id = node.getAttribute("data-question");
        if (node.classList.contains("pf-ask-plan-multi")) {
          answers[id] = Array.prototype.slice.call(
            node.querySelectorAll("input:checked")).map(function (b) { return b.value; });
        } else {
          answers[id] = node.value;
        }
      });
      var approved = JSON.parse(JSON.stringify(plan));
      approved.answers = Object.assign({}, plan.answers || {}, answers);
      approved.approved = true;
      // The server's validate_plan increments the version exactly once; doing
      // it here too made every console plan version 3 for a single approval.
      approved.version = plan.version || 1;
      state.approvedPlan = approved;
      state.planFor = String(plan.question || "");
      host.hidden = true;
      sendAsk(form, approved);
    });
    actions.appendChild(approve);
    var cancel = el(form, "button", "pf-ask-plan-cancel",
      t("research.ask.cancel", "Cancel"));
    cancel.type = "button";
    cancel.setAttribute("data-i18n", "research.ask.cancel");
    cancel.addEventListener("click", function () { host.hidden = true; });
    actions.appendChild(cancel);
    host.appendChild(actions);
    // Measured in the browser: with Options expanded the plan opened below the
    // fold and the only visible change was a status line, so the operator could
    // not tell that a question was waiting. Bring the plan into view and put
    // the caret on its first control; nothing else in the form moves.
    try {
      // Centre, not nearest: the console has a fixed status strip, and
      // `nearest` aligned the panel's last control with the viewport edge,
      // where the strip covered it (measured in the browser, 2026-11-18).
      host.scrollIntoView({ block: "center" });
    } catch (err) {
      if (host.scrollIntoView) { host.scrollIntoView(false); }
    }
    var first = host.querySelector("select, input, button");
    if (first && first.focus) {
      try { first.focus({ preventScroll: true }); } catch (err) { first.focus(); }
    }
  }

  function requestPlan(form, task) {
    var options = optionValues(form);
    status(form, t("research.ask.planning", "Preparing the plan…"), "muted");
    jsonFetch(API + "/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({
        question: task,
        category: (form.querySelector("input[name='category']") || {}).value || "general",
        source_types: options.source_types,
        depth: options.depth,
        breadth: options.breadth,
        output_format: options.output_format
      })
    }).then(function (res) {
      var body = payloadOf(res.body);
      if (!res.ok || !body.plan) {
        state.busy = false;
        status(form, sentenceFor(body), "bad");
        return;
      }
      state.busy = false;
      fillPlan(form, body.plan);
      status(form, t("research.ask.plan_ready",
        "1–4 answers. Each has a default; change what matters."), "muted");
    }).catch(function (err) {
      state.busy = false;
      status(form, t("research.ask.err.network",
        "The console could not be reached: {detail}",
        { detail: (err && err.message) || "-" }), "bad");
    });
  }

  function sendAsk(form, plan) {
    var area = form.querySelector("textarea[name='task']");
    var select = form.querySelector("select[name='mode']");
    var category = form.querySelector("input[name='category']");
    var task = (area && area.value || "").trim();
    var options = optionValues(form);
    if (!options.source_types.length) {
      status(form, t("research.ask.err.sources",
        "Choose at least one source type."), "warn");
      return;
    }
    if (!state.idempotencyKey) {
      state.idempotencyKey = (window.crypto && window.crypto.randomUUID)
        ? window.crypto.randomUUID()
        : String(Date.now()) + "-" + Math.random().toString(16).slice(2);
    }
    var payload = {
      task: task,
      mode: select && select.value ? select.value : "swarm_convergence",
      category: category && category.value ? category.value.trim() : "general",
      idempotency_key: state.idempotencyKey,
      plan: plan,
      source_types: options.source_types,
      depth: options.depth,
      breadth: options.breadth,
      output_format: options.output_format,
      run_mode: options.run_mode,
      ac_scope: {
        utility: !!(form.querySelector("input[name='utility']") || {}).checked
      }
    };
    var stageRequestPayload = stageRequest(form);
    payload.stage_modes = stageRequestPayload.stage_modes;
    payload.utility_modes = stageRequestPayload.utility_modes;
    if (isSequenceMode(form)) {
      // The relabelled input keeps its value in sync with the chips; the two are
      // one ordered selection and the request carries that order as `sequence`.
      var seqInput = sequenceInput(form);
      if (seqInput) { state.sequence.selected = sequenceTokens(seqInput.value); }
      payload.sequence = state.sequence.selected.slice();
    } else {
      var agents = form.querySelector("input[name='agents']");
      var agentList = (agents && agents.value ? agents.value : "")
        .split(",").map(function (part) { return part.trim(); })
        .filter(function (part) { return part.length > 0; });
      if (agentList.length) { payload.agents = agentList; }
    }

    state.busy = true;
    var button = form.querySelector("[data-role='ask-submit']");
    if (button) { button.setAttribute("aria-busy", "true"); button.disabled = true; }
    status(form, t("research.ask.starting", "Starting…"), "muted");
    setActivity(form, {
      taskId: "", phase: "starting", running: true, follow: false,
      startedAt: Date.now() / 1000, elapsedSeconds: 0,
      done: 0, total: 0, stage: "", stageStatus: "", event: null,
      refused: false, finalReady: false
    });
    try {
      var hostNode = activityHost(form);
      if (hostNode) {
        hostNode.hidden = false;
        hostNode.scrollIntoView({ block: "nearest" });
      }
    } catch (err) { /* the banner is additive */ }

    jsonFetch(API + "/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(payload)
    }).then(function (res) {
      var body = payloadOf(res.body);
      state.busy = false;
      if (button) { button.removeAttribute("aria-busy"); button.disabled = false; }
      if (!res.ok) {
        status(form, sentenceFor(body), "bad");
        activityForRefusal(form, body, sentenceFor(body));
        if (isSequenceMode(form)) {
          sequenceSetError(form, sentenceFor(body));
          sequenceSubmitGate(form);
          renderSequence();
        }
        return;
      }
      state.taskId = String(body.task_id || "");
      state.idempotencyKey = "";
      state.approvedPlan = null;
      setActivity(form, {
        taskId: state.taskId, phase: "submitted", running: true, follow: false,
        startedAt: (state.activity && state.activity.startedAt) || Date.now() / 1000,
        elapsedSeconds: 0, done: 0, total: 0, stage: "", stageStatus: "",
        event: null, refused: false, finalReady: false
      });
      if (isSequenceMode(form)) {
        // A chain is not the previous chain: its status is read, never carried over.
        state.sequence.taskId = state.taskId;
        state.sequence.facts = null;
        state.sequence.stopping = false;
        state.sequence.applied = null;
        sequenceSetError(form, "");
        renderSequence();
      }
      // "Running" is a fact the status route reports, not a prediction made at
      // submit time. Background runs do not auto-follow at all.
      state.running = false;
      status(form, t("research.ask.started", "Started {task}", { task: state.taskId }),
        "ok");
      showStop(form, true);
      refreshPanelAfterStart();
      if (payload.run_mode !== "background") { follow(form, state.taskId); }
    }).catch(function (err) {
      state.busy = false;
      if (button) { button.removeAttribute("aria-busy"); button.disabled = false; }
      status(form, t("research.ask.err.network",
        "The console could not be reached: {detail}",
        { detail: (err && err.message) || "-" }), "bad");
      activityForRefusal(form, { error: "network", fields: [(err && err.message) || "-"] },
        t("research.ask.err.network", "The console could not be reached: {detail}",
          { detail: (err && err.message) || "-" }));
      if (isSequenceMode(form)) {
        sequenceSetError(form, sentenceFor({ error: "spawn_failed",
          fields: [(err && err.message) || "-"] }));
        sequenceSubmitGate(form);
        renderSequence();
      }
    });
  }

  function inject(form) {
    var area = form.querySelector("textarea[name='task']");
    var text = (area && area.value || "").trim();
    if (!text || !state.taskId) { return; }
    if (text.length > 2000) {
      status(form, t("research.ask.err.steer_long",
        "A follow-up is at most 2000 characters."), "warn");
      return;
    }
    jsonFetch(API + "/steer", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ task_id: state.taskId, instruction: text })
    }).then(function (res) {
      var body = payloadOf(res.body);
      if (!res.ok) {
        status(form, sentenceFor(body), "bad");
        return;
      }
      status(form, t("research.ask.steered",
        "Follow-up queued. The loop applies it at the next round boundary."), "ok");
    }).catch(function (err) {
      status(form, t("research.ask.err.network",
        "The console could not be reached: {detail}",
        { detail: (err && err.message) || "-" }), "bad");
    });
  }

  function submit(form) {
    if (state.busy) { return; }
    var area = form.querySelector("textarea[name='task']");
    var task = (area && area.value || "").trim();
    if (!task) {
      status(form, t("research.ask.err.empty", "Write a paragraph first."), "warn");
      if (area) { area.focus(); }
      return;
    }
    if (state.running) { inject(form); return; }
    if (isSequenceMode(form)) {
      // The plan flow is the same, but an ordered sequence that cannot launch is
      // refused here with the named code instead of after the plan questions.
      var problem = sequenceProblem();
      if (problem) {
        sequenceSetError(form, problem);
        status(form, problem, "warn");
        if (isSequenceMode(form) && state.sequence.selected.length < 2) {
          var add = sequencePart(form, "ask-sequence-add");
          if (add && add.focus) { add.focus(); }
        }
        renderSequence();
        return;
      }
    }
    if (state.approvedPlan && state.planFor === task) {
      sendAsk(form, state.approvedPlan);
      return;
    }
    var planHost = form.querySelector("[data-role='ask-plan']");
    if (!planHost) {
      // A host that carries no plan container cannot show the questions. It
      // starts with the defaults, which the server records as such.
      sendAsk(form, null);
      return;
    }
    state.busy = true;
    requestPlan(form, task);
  }

  function stop(form) {
    if (!state.taskId) { return; }
    jsonFetch(API + "/stop", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ task_id: state.taskId })
    }).then(function (res) {
      var body = payloadOf(res.body);
      if (!res.ok) {
        status(form, sentenceFor(body), "bad");
        return;
      }
      state.running = false;
      showInject(form, false);
      status(form, t("research.ask.stopping",
        "Stop requested \u00b7 {task} \u00b7 the loop halts at its next checkpoint",
        { task: state.taskId }), "warn");
      if (isSequenceMode(form)) {
        state.sequence.stopping = true;
        renderSequence();
      }
    }).catch(function () {
      status(form, t("research.ask.err.network", "The console could not be reached: {detail}",
        { detail: "-" }), "bad");
    });
  }

  /* GAP-STEER-10: one select beside Depth. It is built here, not in the page,
   * for the same reason the plan panel is: the module owns the composer's
   * controls, and a page-only control would silently drop its value on a host
   * that renders an older form. Idempotent, and it is the plan question's
   * counterpart for surfaces that approve a plan from the API. */
  function mountBreadthControl(form) {
    if (!form || form.querySelector("select[name='breadth']")) { return; }
    var depth = form.querySelector("select[name='depth']");
    var label = el(form, "label", "pf-ask-breadth-label",
      t("research.ask.breadth", "Breadth"));
    label.setAttribute("for", "pf-ask-breadth");
    label.setAttribute("data-i18n", "research.ask.breadth");
    label.title = t("research.ask.breadth_hint",
      "Breadth — the most queries a round may issue; the default is the planner's ceiling");
    label.setAttribute("data-i18n-title", "research.ask.breadth_hint");
    var select = el(form, "select", "pf-ask-breadth");
    select.id = "pf-ask-breadth";
    select.name = "breadth";
    select.setAttribute("aria-label", t("research.ask.breadth", "Breadth"));
    select.title = label.title;
    BREADTHS.forEach(function (number) {
      var option = el(form, "option", null, String(number));
      option.value = String(number);
      if (number === DEFAULT_BREADTH) { option.selected = true; }
      select.appendChild(option);
    });
    if (depth && depth.parentNode) {
      depth.parentNode.insertBefore(label, depth.nextSibling);
      depth.parentNode.insertBefore(select, label.nextSibling);
    } else {
      form.appendChild(label);
      form.appendChild(select);
    }
  }

  function mount(root) {
    var scope = root || document;
    var form = scope.querySelector("[data-role='ask']");
    if (!form || form.getAttribute("data-mounted") === "1") { return form; }
    form.setAttribute("data-mounted", "1");
    state.mounted = true;

    var area = form.querySelector("textarea[name='task']");
    if (area) {
      // The i18n catalogue translates text and titles; a placeholder is neither, so the
      // module sets it from the same catalogue rather than duplicating a sentence in HTML.
      area.setAttribute("placeholder", t("research.ask.placeholder",
        "One paragraph. What to investigate, and what a good answer must contain."));
      counter(form);
      area.addEventListener("input", function () {
        // A new intent is a new idempotency key; editing the text must not replay.
        state.idempotencyKey = "";
        counter(form);
        // The submit gate reads the task text, so the first keystroke is what
        // enables the button that was honestly disabled a moment before.
        sequenceSubmitGate(form);
      });
      area.addEventListener("keydown", function (event) {
        if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
          event.preventDefault();
          submit(form);
        }
      });
      area.addEventListener("focus", function () { fillModes(form); });
    }
    mountBreadthControl(form);
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      submit(form);
    });
    var stopButton = form.querySelector("[data-role='ask-stop']");
    if (stopButton) {
      stopButton.addEventListener("click", function (event) {
        event.preventDefault();
        stop(form);
      });
    }
    var injectButton = form.querySelector("[data-role='ask-inject']");
    if (injectButton) {
      injectButton.addEventListener("click", function (event) {
        event.preventDefault();
        inject(form);
      });
    }
    // PART 374: the sequence strip's own controls. Every one is a button or a
    // select, so keyboard access is the native path; the select's disabled
    // entries are the refusal, with the reason in the option text.
    var modeSelect = form.querySelector("select[name='mode']");
    if (modeSelect) {
      modeSelect.addEventListener("change", function () {
        sequenceOnModeChange(form);
        renderAgentPlanSummary(form);
        // The inherit option names the run mode, so changing the run mode is a
        // re-render of the stage matrix, not a text update of one row. Preserve
        // each stage's explicit override; only the inherit labels move.
        renderStageMatrix(form);
      });
    }
    bindUtility(form);
    var agentsInput = sequenceInput(form);
    if (agentsInput) {
      agentsInput.addEventListener("input", function () {
        if (!isSequenceMode(form)) { return; }
        state.sequence.selected = sequenceTokens(agentsInput.value);
        sequenceSetError(form, "");
        renderSequence();
      });
    }
    var sequenceAddButton = sequencePart(form, "ask-sequence-add-button");
    if (sequenceAddButton) {
      sequenceAddButton.addEventListener("click", function (event) {
        event.preventDefault();
        sequenceAdd(form);
      });
    }
    var sequenceAddSelect = sequencePart(form, "ask-sequence-add");
    if (sequenceAddSelect) {
      sequenceAddSelect.addEventListener("change", function () { renderSequence(); });
    }
    var sequenceRefreshButton = sequencePart(form, "ask-sequence-refresh");
    if (sequenceRefreshButton) {
      sequenceRefreshButton.addEventListener("click", function (event) {
        event.preventDefault();
        sequenceRefresh(form);
      });
    }
    var sequenceStopButton = sequencePart(form, "ask-sequence-stop");
    if (sequenceStopButton) {
      sequenceStopButton.addEventListener("click", function (event) {
        event.preventDefault();
        sequenceStop(form);
      });
    }
    var sequenceApplyButton = sequencePart(form, "ask-sequence-apply");
    if (sequenceApplyButton) {
      sequenceApplyButton.addEventListener("click", function (event) {
        event.preventDefault();
        sequenceApply(form);
      });
    }
    if (sequencePart(form, "ask-sequence")) {
      // A matrix edit can land while the composer is open; re-read the pool when
      // the operator returns to the strip instead of trusting a stale list.
      form.addEventListener("focusin", function () { sequenceMaybeRefresh(form); });
    }
    // A reload during a live run: the status route names the session, and the
    // composer becomes an injection surface without pretending it started this
    // run. A terminal session leaves the form in its start state.
    jsonFetch(API + "/status", { headers: { Accept: "application/json" } })
      .then(function (res) {
        var body = payloadOf(res.body);
        var phase = String(body.phase || "");
        if (body.session && TERMINAL.indexOf(phase) < 0) {
          state.taskId = String(body.session);
          state.running = true;
          showStop(form, true);
          showInject(form, true);
          /* A reload is not evidence of nothing: paint the run that holds the
           * lock, then follow it. The pipeline below repaints from this same
           * answer. */
          paintRunFromStatus(form, body);
          follow(form, state.taskId);
        }
      })
      .catch(function () { /* no console node: the form still starts runs */ });
    // The hub's "Open Ask and run" is an anchor to #research: focusing the box there is
    // the difference between a call to action and a call to look at a panel.
    scope.addEventListener("click", function (event) {
      var link = event.target && event.target.closest
        ? event.target.closest("a[href$='#research']") : null;
      if (!link || !area) { return; }
      window.setTimeout(function () { area.focus(); }, 0);
    });
    document.addEventListener("pf:locale", function () {
      // Static labels are translated in place by i18n.js. The two strings this
      // module writes itself are the placeholder and the mode options, so it
      // rewrites those from the same catalogue after the locale event.
      if (area) {
        area.setAttribute("placeholder", t("research.ask.placeholder",
          "One paragraph. What to investigate, and what a good answer must contain."));
      }
      // The empty-state sentence is written by this module too; a locale change
      // must not leave the English hint under a French label.
      counter(form);
      state.modes = null;
      state.agentPlan.loaded = false;
      fillModes(form);
      readAgentPlan(form);
      showInject(form, Boolean(state.running));
      renderSequence();
    });
    fillModes(form);
    sequenceSync(form);
    readAgentPlan(form);
    if (!state.activityTimer) {
      state.activityTimer = window.setInterval(function () { paintActivity(form); }, 1000);
    }
    return form;
  }

  var api = {
    mount: mount,
    submit: submit,
    stop: stop,
    state: state,
    sentenceFor: sentenceFor,
    /* Test seams: the pure pool decision and the submit gate are the two
     * behaviours the QA pass measured in the browser. */
    _poolDecision: sequencePoolDecision,
    _submitGate: sequenceSubmitGate
  };
  window.AdvergeAskComposer = api;

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () { mount(document); });
  } else {
    mount(document);
  }
})();
