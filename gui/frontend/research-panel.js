/* /peerforge-adverge-research/gui/frontend/research-panel.js
 * PART 340 §340.3. The body renderer and mount for the existing
 * `panel-research` container.
 *
 * Contract with `panels.js`: `mountResearch()` opens
 * `mountPanel("panel-research", "/api/v3/research/stream", render)` and hands
 * the parsed frame to `render(root, payload)`. `panels.js` owns the mount, the
 * EventSource and the disposer, and registers the mount with
 * `AdvergePanelModules` so the shell decides when it runs; this module owns
 * only the body. It does not register itself and it opens no stream of its own
 * — one mount owner, one stream.
 *
 * The body is rebuilt with document.createElement; no innerHTML with data, no
 * setInterval, no optional chaining, no private i18n stub. Strings read
 * through window.PeerForgeI18n.t and fall back to the key, so a missing
 * translation shows the key rather than a blank.
 *
 * The three compounding readings are compact facts from the same payload, each
 * linking to the rail entry that owns the detail. They are never rendered as a
 * tab and never as a second independent view.
 */
(function (global) {
  "use strict";

  var STATES = ["absent", "idle", "running", "halted", "error"];
  var PHASE_MAP = {
    planning: "running", searching: "running", acquiring: "running",
    assessing: "running", binding: "running", reporting: "running",
    completed: "idle"
  };
  var STREAM_PATH = "/api/v3/research/stream";
  var STATUS_PATH = "/api/v3/research/status";
  var REFUSE_PATH = "/api/v3/research/blind-spots/refuse";
  var ROTATE_PATH = "/api/v3/research/magero/rotate";

  var READINGS = [
    { key: "observatory", label: "research.reading.observatory",
      dest: "observatory", panel: "pattern-observatory" },
    { key: "blind_spots", label: "research.reading.blind_spot",
      dest: "observatory", panel: "blind-spot" },
    { key: "magero", label: "research.reading.magero",
      dest: "research", panel: "magero" }
  ];

  function t(key) {
    var i18n = global.PeerForgeI18n;
    if (i18n && typeof i18n.t === "function") {
      return i18n.t(key);
    }
    return key;
  }

  function el(tag, cls, text) {
    var node = global.document.createElement(tag);
    if (cls) { node.className = cls; }
    if (text !== undefined && text !== null) { node.textContent = String(text); }
    return node;
  }

  function clear(node) {
    while (node.firstChild) { node.removeChild(node.firstChild); }
  }

  function formatState(state) {
    if (!state) { return "absent"; }
    if (STATES.indexOf(state.phase) !== -1) { return state.phase; }
    return PHASE_MAP[state.phase] || "absent";
  }

  function stateOf(payload) {
    if (!payload || !payload.items || !payload.items.length) { return null; }
    var first = payload.items[0];
    if (first && typeof first === "object") { return first; }
    return { phase: "error", error: String(first) };
  }

  function row(labelKey, value) {
    var line = el("div", "pf-research-row");
    line.appendChild(el("span", "pf-research-label", t(labelKey)));
    line.appendChild(el("span", "pf-research-value",
                        (value === null || value === undefined) ? "\u2014" : value));
    return line;
  }

  /* Spend is printed in exactly two forms: a measured figure, or the sentence
   * that says it was not measured. "$0.0000" for a run with no declared price
   * is the fabricated zero PART 333 rejected. */
  function spendText(state) {
    if (state.budget_measured === false) {
      return t("research.label.spend_unmeasured");
    }
    if (state.budget_used_usd === null || state.budget_used_usd === undefined) {
      return t("research.label.spend_unmeasured");
    }
    return "$" + Number(state.budget_used_usd).toFixed(4);
  }

  function emptySentence(body) {
    /* PART 373 §373.5.5: the workbench carries the first-load sentence. This
     * panel printed the retired copy ("No research session for this task.")
     * directly under it, so the page said the same thing twice in two voices —
     * the exact copy the UX plan replaced. It is printed only on a host with
     * no workbench to carry it. */
    var host = body.ownerDocument && body.ownerDocument.querySelector
      ? body.ownerDocument.querySelector("[data-role='workbench']") : null;
    if (host) { return; }
    body.appendChild(el("p", "pf-empty", t("research.empty.no_session")));
  }

  function renderRun(body, state, announce) {
    var phase = formatState(state);
    if (phase === "absent") {
      emptySentence(body);
      return;
    }
    var warning = state.blind_spot_message || state.blind_spot_warning;
    if (warning) {
      var warn = el("div", "pf-warning");
      warn.setAttribute("role", "alert");
      warn.textContent = t("research.warning.blind_spot") + ": " +
        (typeof warning === "string" ? warning : t("research.warning.blind_spot_known"));
      body.appendChild(warn);
    }
    var live = el("div", "pf-research-live");
    /* Announce once per phase change, not once per streamed frame. */
    live.setAttribute("aria-live", announce ? "polite" : "off");
    live.appendChild(row("research.label.phase", t("research.state." + phase)));
    live.appendChild(row("research.label.round",
                         (state.round === null || state.round === undefined)
                           ? "\u2014" : state.round));
    live.appendChild(row("research.label.records",
                         (state.records === null || state.records === undefined)
                           ? "\u2014" : state.records));
    live.appendChild(row("research.label.spend", spendText(state)));
    live.appendChild(row("research.label.refutation",
                         t("research.refutation." + (state.refutation || "not_run"))));
    body.appendChild(live);
    body.appendChild(el("p", "pf-research-privacy",
                        t("research.privacy.hosts." + (state.profile || "general"))));
    if (phase === "halted") {
      body.appendChild(el("p", "pf-halted",
                          t("research.error." + (state.halted_reason || "budget"))));
      body.appendChild(el("p", "pf-hint",
                          t("research.halted.repair") + ": " +
                          (state.repair || t("research.error.repair_default"))));
    }
    if (phase === "error" && state.error) {
      /* A machine token (corrupt_session) is rendered verbatim; it is not a
       * label and has no translation. */
      body.appendChild(el("p", "pf-state", state.error));
    }
  }

  function readingValue(readingKey, state) {
    var data = state[readingKey];
    if (!data) { return "\u2014"; }
    /* An absent count is not a zero. `0` claims a measurement; "\u2014" says the
     * panel has nothing to report. PART 350. */
    if (readingKey === "observatory") {
      return (data.patterns === null || data.patterns === undefined)
        ? "\u2014" : String(data.patterns);
    }
    if (readingKey === "blind_spots") {
      return Array.isArray(data.regions) ? String(data.regions.length) : "\u2014";
    }
    if (readingKey === "magero") {
      if (!data.phase) { return "\u2014"; }
      var since = data.sessions_since_rotate;
      return t("research.magero.phase." + data.phase) +
        ((since === null || since === undefined) ? "" : " (" + since + ")");
    }
    return "\u2014";
  }

  /* PART 350.2: the three facts PART 349 added — the target line, the per-slice
   * eval block and the microarchitectural budget. Each is rendered in the state it
   * arrived in: a block that was not measured prints the dash and the command that
   * produces it, never a 0, and a slice below the interval threshold prints a dash
   * in the CI column rather than an interval it cannot support. */
  function factText(fact) {
    if (!fact || fact.status === "not_measured") { return "\u2014"; }
    if (fact.status === "unreadable") { return t("research.facts.unreadable"); }
    return null;
  }

  /* PART 352: the authority mix of the records the session retrieved. `authority` is
   * a 0..4 integer `adapters.authority_for` computed at retrieval time, so this is a
   * count of real records, not a score anyone guessed. A session with no records
   * prints "not measured", never five zeroes. */
  function renderAuthority(section, authority) {
    if (!authority) { return null; }
    var strip = el("div", "pf-authority");
    strip.setAttribute("data-role", "authority");
    var label = el("span", "pf-authority-label", t("research.facts.authority"));
    strip.appendChild(label);
    if (authority.status !== "measured") {
      strip.appendChild(el("span", "pf-authority-none",
                           authority.status === "unreadable"
                             ? t("research.facts.unreadable")
                             : t("research.facts.not_measured")));
      section.appendChild(strip);
      return strip;
    }
    Object.keys(authority.counts || {}).sort().forEach(function (level) {
      var chip = el("span", "pf-authority-chip pf-authority-" + level);
      chip.setAttribute("data-level", level);
      chip.setAttribute("title", t("research.facts.authority." + level));
      chip.appendChild(el("span", "pf-authority-level", level));
      chip.appendChild(el("span", "pf-authority-count",
                          String(authority.counts[level])));
      strip.appendChild(chip);
    });
    section.appendChild(strip);
    return strip;
  }

  /* PART 354: the depth control writes the configuration the engine reads. The value
   * shown is the value the status route reported, so the control cannot disagree with
   * the budget until someone changes it — and then the reply replaces it with the
   * ceiling the engine will actually use. */
  /* PART 355: the per-adapter meter. Rows come from the session's own budget block;
   * an adapter with no spend is absent, not a zero row, and a session that measured
   * nothing says so instead of drawing five empty bars. */
  function renderSources(section, sources) {
    if (!sources) { return null; }
    var block = el("div", "pf-sources");
    block.appendChild(el("h4", "pf-sources-title", t("research.facts.sources")));
    if (sources.status !== "measured") {
      block.appendChild(el("span", "pf-sources-none",
                           sources.status === "unreadable"
                             ? t("research.facts.unreadable")
                             : t("research.facts.not_measured")));
      section.appendChild(block);
      return block;
    }
    var names = Object.keys(sources.sources || {}).sort();
    var max = 1;
    names.forEach(function (n) {
      var r = (sources.sources[n] || {}).requests || 0;
      if (r > max) { max = r; }
    });
    names.forEach(function (name) {
      var row = sources.sources[name] || {};
      var line = el("div", "pf-source-row");
      line.appendChild(el("span", "pf-source-name", name));
      var track = el("span", "pf-source-track");
      var bar = el("span", "pf-source-bar");
      bar.style.width = Math.round((((row.requests || 0) / max) * 100)) + "%";
      track.appendChild(bar);
      line.appendChild(track);
      line.appendChild(el("span", "pf-source-count", String(row.requests || 0)));
      line.appendChild(el("span", "pf-source-usd",
                          "$" + Number(row.usd || 0).toFixed(4)));
      block.appendChild(line);
    });
    section.appendChild(block);
    return block;
  }

  function renderDepth(section, depth, context) {
    if (!depth) { return null; }
    var line = el("div", "pf-research-depth");
    line.appendChild(el("span", "pf-research-label", t("research.facts.depth")));
    var select = el("select", "pf-depth-select");
    select.setAttribute("data-role", "depth");
    select.setAttribute("aria-label", t("research.facts.depth"));
    ["standard", "deep"].forEach(function (mode) {
      var option = el("option", "", t("research.facts.depth." + mode));
      option.value = mode;
      if (mode === depth.mode) { option.selected = true; }
      select.appendChild(option);
    });
    var note = el("span", "pf-depth-note",
                  String(depth.fetch_ceiling === null ? "\u2014" : depth.fetch_ceiling));
    note.setAttribute("title", t("research.facts.depth.hint"));
    var send = (context && typeof context.postJSON === "function") ? context.postJSON : postJSON;
    select.addEventListener("change", function () {
      send("/api/v3/research/depth", { mode: select.value }).then(function (reply) {
        var next = reply && reply.payload && reply.payload.depth;
        if (!next) { return; }
        note.textContent = String(next.fetch_ceiling === null ? "\u2014" : next.fetch_ceiling);
      }).catch(function () { select.value = depth.mode; });
    });
    line.appendChild(select);
    line.appendChild(note);
    section.appendChild(line);
    return line;
  }

  function renderFacts(body, facts, context) {
    if (!facts) { return null; }
    var section = el("div", "pf-research-facts");
    section.appendChild(el("h3", "pf-research-facts-title", t("research.facts.title")));

    var target = facts.target;
    section.appendChild(row("research.facts.target",
                            target ? String(target).replace(/^target:\s*/, "") : "\u2014"));

    var evaluation = facts.eval || {};
    var table = el("table", "pf-research-slices");
    /* An unnamed table is announced as "table" with its headers but no title;
     * every settings table in this build had the same gap (R-10). */
    table.setAttribute("aria-label", t("research.facts.table_label"));
    var head = el("tr", "pf-research-slices-head");
    ["slice", "n", "hits", "skipped", "recall", "ci"].forEach(function (key) {
      head.appendChild(el("th", "", t("research.facts.column." + key)));
    });
    table.appendChild(head);
    var slices = evaluation.per_slice || {};
    var names = Object.keys(slices).sort();
    if (!names.length) {
      var empty = el("tr", "pf-research-slices-empty");
      var cell = el("td", "", factText(evaluation) || t("research.facts.not_measured"));
      cell.setAttribute("colspan", "6");
      empty.appendChild(cell);
      table.appendChild(empty);
    }
    names.forEach(function (name) {
      var slice = slices[name] || {};
      var line = el("tr", "pf-research-slice");
      line.appendChild(el("td", "", name));
      line.appendChild(el("td", "", slice.n === undefined ? "\u2014" : String(slice.n)));
      line.appendChild(el("td", "", slice.hits === undefined ? "\u2014" : String(slice.hits)));
      line.appendChild(el("td", "", slice.skipped === undefined ? "\u2014" : String(slice.skipped)));
      line.appendChild(el("td", "", (slice.recall === null || slice.recall === undefined)
        ? "\u2014" : (Math.round(slice.recall * 1000) / 10) + "%"));
      line.appendChild(el("td", "", (slice.point_only || !slice.recall_with_ci)
        ? "\u2014" : slice.recall_with_ci));
      table.appendChild(line);
    });
    section.appendChild(table);

    var micro = facts.microarch || {};
    var verdict = factText(micro);
    if (verdict === null) {
      var rows = micro.rows || [];
      var skipped = rows.filter(function (r) {
        return r && r.verdict && r.verdict.met === null;
      }).length;
      verdict = (skipped === rows.length && rows.length)
        ? t("research.facts.not_measured")
        : String(micro.budget_failures_per_million_calls) + " / 1e6 calls";
    }
    section.appendChild(row("research.facts.microarch", verdict));
    renderAuthority(section, facts.authority);
    renderDepth(section, facts.depth, arguments[2]);
    renderSources(section, facts.sources);
    body.appendChild(section);
    return section;
  }

  function renderReadings(body, state) {
    var section = el("div", "pf-research-readings");
    section.appendChild(el("h3", "pf-research-readings-title",
                           t("research.readings.title")));
    READINGS.forEach(function (reading) {
      var line = el("div", "pf-research-reading");
      line.appendChild(el("span", "pf-research-label", t(reading.label)));
      line.appendChild(el("span", "pf-research-value",
                          readingValue(reading.key, state)));
      var link = el("a", "pf-research-link", t("research.readings.open"));
      link.href = "/" + reading.dest + "#" + reading.panel;
      line.appendChild(link);
      section.appendChild(line);
    });
    body.appendChild(section);
  }

  function postJSON(path, body) {
    if (!global.fetch) {
      return Promise.reject(new Error("no transport"));
    }
    return global.fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {})
    }).then(function (response) { return response.json(); });
  }

  /* Destructive writes ask first. The panel had two controls that persisted
   * server state on one click with no dialog at all (measured in Chromium,
   * 2026-11-20): a rotation and the blind-spot refusal checkbox. The dialog is
   * the in-app primitive (`pf-dialog.js`), not browser chrome: it is DOM,
   * testable, focus-managed and cannot be suppressed by the browser. A
   * declined dialog performs no request and leaves the rendered state alone. */
  async function confirmWrite(message) {
    var dialog = global.PF && global.PF.dialog;
    if (!dialog || typeof dialog.confirm !== "function") { return false; }
    try {
      return await dialog.confirm({
        title: "Confirm research action",
        body: String(message),
        confirmLabel: "Continue",
        danger: true
      });
    } catch (error) {
      return false;
    }
  }

  function renderActions(body, state, root, context) {
    var actions = el("div", "pf-research-actions");
    var send = (context && typeof context.postJSON === "function")
      ? context.postJSON : postJSON;

    var refresh = el("button", "pf-research-refresh", t("research.action.refresh"));
    refresh.type = "button";
    refresh.setAttribute("title", t("research.action.refresh_hint"));
    refresh.addEventListener("click", function () {
      var taskId = state && state.session;
      send(STATUS_PATH, taskId ? { task_id: taskId } : {})
        .then(function (reply) {
          var payload = (reply && reply.payload) ? reply.payload : reply;
          var next = (payload && payload.items && payload.items.length)
            ? payload.items[0] : null;
          if (next) { render(root, { items: [next] }, context); }
        })
        .catch(function () {
          /* A refresh that fails leaves the last honest frame on screen. */
        });
    });
    actions.appendChild(refresh);

    var refuse = el("label", "pf-research-refuse");
    var box = el("input", "pf-research-refuse-box");
    box.type = "checkbox";
    var blind = state && state.blind_spots;
    var previousRefuse = Boolean(blind && blind.refuse);
    box.checked = previousRefuse;
    box.setAttribute("title", t("research.action.refuse_hint"));
    box.addEventListener("change", async function () {
      var question = box.checked
        ? t("research.action.refuse_confirm_on")
        : t("research.action.refuse_confirm_off");
      if (!(await confirmWrite(question))) {
        box.checked = previousRefuse;
        return;
      }
      send(REFUSE_PATH, { refuse: box.checked }).catch(function () {
        box.checked = previousRefuse;
      });
    });
    refuse.appendChild(box);
    refuse.appendChild(global.document.createTextNode(" " + t("research.action.refuse")));
    actions.appendChild(refuse);

    var rotate = el("button", "pf-research-rotate", t("research.action.rotate"));
    rotate.type = "button";
    rotate.setAttribute("title", t("research.action.rotate_hint"));
    rotate.addEventListener("click", async function () {
      if (!(await confirmWrite(t("research.action.rotate_confirm")))) { return; }
      send(ROTATE_PATH, {}).catch(function () {});
    });
    actions.appendChild(rotate);

    body.appendChild(actions);
  }

  function attachLocale(root) {
    /* One listener per container. A locale change does not touch the DOM the
     * renderer built, so the panel re-renders from the frame it last saw; the
     * frame is kept on the node, not in module state, so two containers cannot
     * show each other's session. */
    if (!root || typeof document === "undefined" || !document.addEventListener) {
      return;
    }
    if (root.getAttribute("data-pf-locale-hook") === "1") { return; }
    root.setAttribute("data-pf-locale-hook", "1");
    document.addEventListener("pf:locale", function () {
      if (root && root.__pfResearchPayload) {
        render(root, root.__pfResearchPayload);
      }
    });
    document.addEventListener("pf:research-refresh", function () {
      if (!root || !global.fetch) { return; }
      global.fetch(STATUS_PATH, { cache: "no-store",
                                  headers: { Accept: "application/json" } })
        .then(function (response) { return response.json(); })
        .then(function (reply) {
          var payload = (reply && reply.payload) ? reply.payload : reply;
          var next = (payload && payload.items && payload.items.length)
            ? payload.items[0] : null;
          if (next) { render(root, { items: [next] }, root.__pfContext); }
        })
        .catch(function () { /* the last honest frame stays */ });
    });
  }

  /* PART 350.3: the facts live on their own read-only route, so the panel asks for
   * them once per mount and paints what came back. The request is made after the
   * synchronous render, so a slow or failing route cannot delay the panel; a reply
   * without facts leaves the panel exactly as it was. */
  function loadFacts(body, root) {
    if (!global.fetch) { return; }
    var pending = root.__pfFactsPending;
    if (pending) { return; }
    root.__pfFactsPending = true;
    global.fetch("/api/v3/research/facts", { headers: { "Accept": "application/json" } })
      .then(function (response) { return response.json(); })
      .then(function (reply) {
        root.__pfFactsPending = false;
        var facts = reply && reply.payload && reply.payload.facts;
        if (!facts) { return; }
        var existing = body.querySelector(".pf-research-facts");
        if (existing && existing.parentNode) { existing.parentNode.removeChild(existing); }
        renderFacts(body, facts);
      })
      .catch(function () { root.__pfFactsPending = false; });
  }

  function render(root, payload, context) {
    if (!root) { return false; }
    var body = root.querySelector("[data-role='body']");
    if (!body) { return false; }
    attachLocale(root);
    if (payload) { root.__pfResearchPayload = payload; }
    if (context) { root.__pfContext = context; }
    var state = stateOf(payload);
    var phase = formatState(state);
    /* PART 373: the workbench is a second renderer of the same frame, not a
     * second stream. The event carries the structured state; the workbench
     * fetches the tree and report only when the task or report stamp changes. */
    if (global.CustomEvent) {
      try {
        root.dispatchEvent(new global.CustomEvent("pf:research-state", {
          bubbles: true, detail: { state: state }
        }));
      } catch (err) { /* an old browser without CustomEvent keeps the panel */ }
    }
    var announce = root.getAttribute('data-pf-phase') !== phase;
    root.setAttribute("data-pf-phase", phase);
    /* The badge belongs to panels.js: `setState(root, "ready")` marks every
     * stream ready before the renderer runs. For this panel "ready" and the
     * research phase disagree — the badge read READY while the body read Error
     * or "No research session" (measured in the browser, 2026-11-05). The
     * renderer is the only thing that knows the phase, so it relabels the badge
     * after the mount has had its say. */
    var badge = root.querySelector("[data-role='state']");
    if (badge) {
      badge.textContent = t("research.state." + phase);
      root.setAttribute("data-state", phase);
    }
    clear(body);
    if (!state) {
      emptySentence(body);
      return true;
    }
    renderRun(body, state, announce);
    /* Automatic settings (tuning, compounding, measurements, cycle controls)
     * are internal defaults. A first run needs the run, the report and the
     * evidence — not "Magero cycle: blind (0)". They live inside two closed
     * disclosures so the operator sees the note, then chooses to inspect; no
     * manual configuration is required. */
    var diagnostics = el("details", "pf-research-advanced");
    diagnostics.appendChild(el("summary", "pf-research-advanced-summary",
                               t("research.advanced.summary")));
    diagnostics.appendChild(el("p", "pf-research-advanced-note",
                              t("research.advanced.note")));
    var advanced = el("details", "pf-research-diagnostics");
    advanced.appendChild(el("summary", "pf-research-advanced-diagnostics",
                            t("research.advanced.diagnostics")));
    diagnostics.appendChild(advanced);
    body.appendChild(diagnostics);
    renderReadings(advanced, state);
    renderFacts(advanced, state.facts, context);
    renderActions(advanced, state, root, context);
    loadFacts(advanced, root);
    return true;
  }

  global.AdvergeResearchPanel = {
    render: render,
    formatState: formatState,
    spendText: spendText,
    readingValue: readingValue,
    renderFacts: renderFacts,
    renderAuthority: renderAuthority,
    renderDepth: renderDepth,
    renderSources: renderSources,
    loadFacts: loadFacts,
    /* Test seam: the destructive-write confirmation gate. */
    _confirmWrite: confirmWrite
  };

}(typeof window !== "undefined" ? window : globalThis));
