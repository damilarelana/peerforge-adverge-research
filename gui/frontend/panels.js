/* /peerforge-adverge-research/gui/frontend/panels.js
 * Twelve lazily-mounted panels. Each mount function wires one container to
 * its /api/v3 event stream via EventSource, renders loading, empty, data,
 * and error states, manages keyboard focus, and returns an explicit
 * disposer that closes the stream and removes listeners. No orphan streams:
 * every mount has exactly one close path, and page unload disposes all.
 * No external dependencies; browser natives only.
 */
(function () {
  "use strict";

  var PANEL_DISPOSERS = [];
  /* Long enough that a slow first frame is not reported as a failure, short
   * enough that a person does not sit in front of "connecting" without an
   * answer. */
  var CONNECT_DEADLINE_MS = 12000;

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) {
      node.className = cls;
    }
    if (text !== undefined && text !== null) {
      node.textContent = text;
    }
    return node;
  }

  /* Read the catalogue, fall back to the literal this module already renders.
   * The catalogue loads after this module, so a captured value would print a
   * key name. */
  function tr(key, fallback) {
    var i18n = window.PeerForgeI18n;
    if (!i18n || typeof i18n.t !== "function") { return fallback; }
    var value = i18n.t(key);
    return value === key ? fallback : value;
  }

  /* The collapse control must say what pressing it does, in every state.
   * It used to keep the word "TOGGLE" and `aria-label="Collapse research
   * panel"` after the panel was already collapsed, so a screen reader was told
   * to collapse something collapsed (measured in Chromium, 2026-11-20). The
   * label is derived from the panel's own accessible name. */
  function setToggleLabel(root, collapsed) {
    var toggle = root.querySelector("[data-role='toggle']");
    if (!toggle) { return ""; }
    var panel = root.getAttribute("aria-label") || "panel";
    var verbKey = collapsed ? "ui.expand" : "ui.collapse";
    var verb = tr(verbKey, collapsed ? "Expand" : "Collapse");
    var hintKey = collapsed ? "ui.expand_hint" : "ui.collapse_hint";
    var hint = tr(hintKey, "");
    if (root.id === "panel-research") {
      hint = collapsed
        ? "the pipeline, total elapsed time and your question stay visible"
        : "the configuration folds away; the pipeline, total elapsed time and your question stay visible";
    }
    var label = verb + " " + panel.charAt(0).toLowerCase() + panel.slice(1);
    toggle.textContent = verb;
    toggle.setAttribute("data-i18n", verbKey);
    toggle.setAttribute("aria-label", label);
    toggle.setAttribute("aria-expanded", collapsed ? "false" : "true");
    /* Keep the explanatory half of the title the markup wrote, and flip only
     * the action it starts with. */
    if (root.__pfToggleHint === undefined) {
      var current = toggle.getAttribute("title") || "";
      var at = current.indexOf(" — ");
      root.__pfToggleHint = at >= 0 ? current.slice(at + 3) : "";
    }
    var suffix = root.__pfToggleHint;
    toggle.setAttribute("title", label + (suffix ? " — " + suffix : "") +
                        (hint ? " (" + hint + ")" : ""));
    return label;
  }

  function setState(root, state, message) {
    root.setAttribute("data-state", state);
    var badge = root.querySelector("[data-role='state']");
    if (badge) {
      /* The panel's title is translated by i18n.js; its state word should not
       * stay English beside it. `state.*` carries all four words in both
       * locales; a state with no key falls back to the word itself rather than
       * to a key name, so an unforeseen verdict never renders "state.foo". The
       * suffix after it is a technical fact — a route path, a duration in
       * seconds — and stays as recorded. */
      var i18n = window.PeerForgeI18n;
      var word = state;
      if (i18n && typeof i18n.t === "function") {
        var translated = i18n.t("state." + state);
        if (translated && translated !== "state." + state) { word = translated; }
      }
      badge.textContent = word + (message ? ": " + message : "");
    }
  }

  function onEscape(root, disposer) {
    function handler(evt) {
      if (evt.key === "Escape") {
        evt.stopPropagation();
        collapse(root);
      }
    }
    root.addEventListener("keydown", handler);
    return function () {
      root.removeEventListener("keydown", handler);
    };
  }

  function collapse(root) {
    var body = root.querySelector("[data-role='body']");
    if (body) {
      body.hidden = true;
    }
    root.setAttribute("data-collapsed", "true");
    setToggleLabel(root, true);
    var toggle = root.querySelector("[data-role='toggle']");
    if (toggle) {
      toggle.focus();
    }
  }

  function expand(root) {
    var body = root.querySelector("[data-role='body']");
    if (body) {
      body.hidden = false;
    }
    root.setAttribute("data-collapsed", "false");
    setToggleLabel(root, false);
  }

  function wireToggle(root) {
    var toggle = root.querySelector("[data-role='toggle']");
    if (!toggle) {
      return function () {};
    }
    function handler() {
      if (root.getAttribute("data-collapsed") === "true") {
        expand(root);
      } else {
        collapse(root);
      }
    }
    toggle.addEventListener("click", handler);
    // The markup ships "Toggle"/"Collapse research panel"; the mounted control
    // starts with the action it will take.
    setToggleLabel(root, root.getAttribute("data-collapsed") === "true");
    return function () {
      toggle.removeEventListener("click", handler);
    };
  }

  // Generic mount: loading first, then stream-driven updates. Returns a
  // disposer that closes the EventSource and detaches every listener.
  function mountPanel(containerId, streamPath, render) {
    var root = document.getElementById(containerId);
    if (!root) {
      return function () {};
    }
    root.setAttribute("tabindex", "0");
    root.setAttribute("data-collapsed", "false");
    setState(root, "loading", "connecting to " + streamPath);

    var body = root.querySelector("[data-role='body']");
    if (body) {
      body.hidden = false;
    }

    var source = null;
    var closed = false;
    /* A stream that never answers left the badge saying "connecting to ..." for
     * as long as the tab stayed open: a panel that is neither loading nor done,
     * reported as though it were still working (measured on /observatory,
     * 2026-11-05). The deadline does not abort the request — a late frame is
     * still welcome — it makes the panel say what is true. */
    var settle = setTimeout(function () {
      settle = null;
      if (!closed && root.getAttribute("data-state") === "loading") {
        setState(root, "error", "no frame after " + Math.round(CONNECT_DEADLINE_MS / 1000) +
                                " s; retry from the panel toggle");
      }
    }, CONNECT_DEADLINE_MS);

    function settled() {
      if (settle) {
        clearTimeout(settle);
        settle = null;
      }
    }
    try {
      source = new EventSource(streamPath);
    } catch (err) {
      setState(root, "error", "stream unavailable");
      render(root, { error: "EventSource construction failed" });
    }

    function onMessage(evt) {
      if (closed) {
        return;
      }
      settled();
      var payload = null;
      try {
        payload = JSON.parse(evt.data);
      } catch (err) {
        setState(root, "error", "unparseable frame");
        return;
      }
      if (!payload || (Array.isArray(payload.items) && payload.items.length === 0)) {
        setState(root, "empty", "no records yet");
        render(root, { items: [] });
        return;
      }
      setState(root, "ready", "");
      render(root, payload);
      /* The stream is a snapshot: the server sends the current answer once and
       * then heartbeats a read that cannot change on its own. Holding the
       * connection open spent one of the browser's six connections per host for
       * the life of the tab, and after five panels the page could not fetch
       * anything else — navigation hung with twelve sockets established and no
       * request completing (measured 2026-11-05). One frame is the whole answer,
       * so the connection is closed as soon as it has been read; the server ends
       * the matching thread on its next heartbeat. */
      if (source) {
        source.close();
        source = null;
      }
    }

    function onError() {
      if (closed) {
        return;
      }
      settled();
      setState(root, "error", "stream interrupted; retry from the panel toggle");
    }

    if (source) {
      source.addEventListener("message", onMessage);
      source.addEventListener("error", onError);
    }

    var removeEscape = onEscape(root, null);
    var removeToggle = wireToggle(root);

    function disposer() {
      closed = true;
      settled();
      if (source) {
        source.removeEventListener("message", onMessage);
        source.removeEventListener("error", onError);
        source.close();
        source = null;
      }
      removeEscape();
      removeToggle();
    }

    PANEL_DISPOSERS.push(disposer);
    return disposer;
  }

  function renderList(root, payload, itemClass) {
    var list = root.querySelector("[data-role='list']");
    if (!list) {
      return;
    }
    while (list.firstChild) {
      list.removeChild(list.firstChild);
    }
    var items = payload.items || [];
    if (items.length === 0) {
      list.appendChild(itemRow(itemClass, "No records yet."));
      return;
    }
    items.forEach(function (item) {
      list.appendChild(itemRow(itemClass, String(item)));
    });
  }

  /* A status payload is a set of named facts, and a sentence per line spends a
   * line on each: eight facts took eight rows and the eye had to re-find the
   * colon on every one. The row is the same `<li>`; it carries the name and the
   * value in two spans and the stylesheet lays them out as a grid. A fact with
   * no name in it keeps the whole width, so an empty state still reads as a
   * sentence and not as a tile with a long title. */
  function itemRow(itemClass, text) {
    var li = el("li", itemClass);
    var match = /^([^:]{1,40}):\s*(.*)$/.exec(text);
    if (!match) {
      li.classList.add("pf-item-wide");
      li.appendChild(el("span", "pf-item-value", text));
      return li;
    }
    li.appendChild(el("span", "pf-item-key", match[1]));
    li.appendChild(el("span", "pf-item-value", match[2] === "" ? "none" : match[2]));
    return li;
  }

  /* PART 347 §347.4: six numbers read as six tiles.
   *
   * The sentence renderer spent a row on "p50 0.4 ms · p99 557.5 ms", and the
   * reader had to parse it back into two numbers to compare the tail with the
   * median — the one comparison this panel exists for. A tile is a value at the
   * title size with a micro label; six of them fit on one row of the same width.
   *
   * `numbers` is the snapshot the strings were formatted from, so the two
   * renderings cannot disagree. An empty window keeps the sentence: a tile
   * reading 0 ms for a service nobody has called is a measurement that was
   * never taken. */
  function fmtNumber(value, places) {
    if (typeof value !== "number" || !isFinite(value)) { return "—"; }
    return value.toFixed(places);
  }

  function renderKpis(root, payload) {
    var list = root.querySelector("[data-role='list']");
    if (!list || !payload || !payload.numbers) { return false; }
    var numbers = payload.numbers;
    while (list.firstChild) {
      list.removeChild(list.firstChild);
    }
    if (!numbers.samples) {
      list.classList.remove("pf-kpi-row");
      list.appendChild(itemRow("pf-observability-item",
        "No samples yet: nothing has called this API since the process started."));
      return true;
    }
    var tiles = [
      ["samples", String(numbers.samples), "requests"],
      ["p50", fmtNumber(numbers.latency_p50_ms, 1) + " ms", "median"],
      ["p99", fmtNumber(numbers.latency_p99_ms, 1) + " ms", "tail"],
      ["errors", fmtNumber(numbers.error_rate * 100.0, 1) + " %", "of " + numbers.samples],
      ["throughput", fmtNumber(numbers.throughput_per_s, 2), "req/s"],
      ["window", String(numbers.window_seconds) + " s", "rolling"]
    ];
    list.classList.add("pf-kpi-row");
    tiles.forEach(function (tile) {
      var li = el("li", "pf-kpi");
      li.appendChild(el("span", "pf-kpi-value", tile[1]));
      li.appendChild(el("span", "pf-kpi-label", tile[0]));
      li.appendChild(el("span", "pf-kpi-unit", tile[2]));
      list.appendChild(li);
    });
    return true;
  }

  function mountObservability() {
    return mountPanel("panel-observability", "/api/v3/observability/stream", function (root, payload) {
      if (!renderKpis(root, payload)) {
        renderList(root, payload, "pf-observability-item");
      }
      /* PART 358 §358.5: the request tiles answer "how fast is this API". The
       * trace blocks answer "what did the last run do" — the run flow with a
       * count at every node, the bucketed event timeline, the adapter table and
       * the evidence ladder. They are a second host inside the same panel
       * because they read a second route; the tiles stay exactly as measured. */
      var trace = window.PeerForgeTrace;
      if (!trace || typeof trace.mount !== "function") { return; }
      var transport = { getJSON: window.PeerForgeHttp && window.PeerForgeHttp.getJSON };
      var host = root.querySelector("[data-role='trace']");
      if (!host) {
        host = el("div", "pf-trace-host");
        host.setAttribute("data-role", "trace");
        root.appendChild(host);
      }
      trace.mount(host, transport);
      /* The health checks belong in the centre pane as well as in the inspector:
       * the reference puts the list where the reader is looking and the four-way
       * count where the facts about the subject live. One reducer feeds both. */
      var checkHost = root.querySelector("[data-role='checks']");
      if (!checkHost) {
        checkHost = el("div", "pf-checks-host");
        checkHost.setAttribute("data-role", "checks");
        root.appendChild(checkHost);
      }
      if (typeof trace.mountChecks === "function") { trace.mountChecks(checkHost, transport); }
    });
  }

  function mountResearch() {
    /* PART 340 §340.4: one mount, one stream, one disposer. `mountPanel` is
     * panels.js's own helper `(containerId, streamPath, render)`; it opens the
     * EventSource and returns the disposer the shell later calls. The renderer
     * is delegated to `research-panel.js`, with the list renderer kept as the
     * fallback so a module that has not loaded cannot blank the panel. */
    return mountPanel("panel-research", "/api/v3/research/stream", function (root, payload) {
      var panel = window.AdvergeResearchPanel;
      if (panel && typeof panel.render === "function") {
        panel.render(root, payload);
        return;
      }
      renderList(root, payload, "pf-research-item");
    });
  }

  function mountCollab() {
    return mountPanel("panel-collab", "/api/v3/collab/stream", function (root, payload) {
      renderList(root, payload, "pf-collab-item");
    });
  }

  function mountSecuritySupplyChain() {
    return mountPanel("panel-security-supply-chain", "/api/v3/security/sbom/stream", function (root, payload) {
      renderList(root, payload, "pf-security-item");
    });
  }

  function mountDistributed() {
    return mountPanel("panel-distributed", "/api/v3/distributed/stream", function (root, payload) {
      renderList(root, payload, "pf-distributed-item");
    });
  }

  function mountDx() {
    return mountPanel("panel-dx", "/api/v3/dx/stream", function (root, payload) {
      renderList(root, payload, "pf-dx-item");
    });
  }

  function mountChaos() {
    return mountPanel("panel-chaos", "/api/v3/chaos/stream", function (root, payload) {
      renderList(root, payload, "pf-chaos-item");
    });
  }

  function mountDocs() {
    return mountPanel("panel-docs", "/api/v3/docs/stream", function (root, payload) {
      renderList(root, payload, "pf-docs-item");
      mountReports(root);
    });
  }

  /* The report a finished run wrote, read from `/api/v3/research/reports`.
   * Before this, Library said "open to read what the last run produced" and
   * offered only three counters: the report existed on disk with no route and
   * no control. The section is built once per panel, outside the streamed
   * list, so a status frame cannot erase what the operator opened. */
  function mountReports(root) {
    if (!root || root.querySelector("[data-role='reports']")) { return; }
    var box = el("section", "pf-reports");
    box.setAttribute("data-role", "reports");
    var head = el("h3", "pf-reports-title", tr("docs.reports", "Reports"));
    var toolbar = el("div", "pf-reports-tools");
    var filter = el("input", "pf-reports-filter");
    filter.type = "search";
    filter.placeholder = tr("docs.reports_filter", "Filter reports");
    filter.setAttribute("aria-label", tr("docs.reports_filter", "Filter reports"));
    var refresh = el("button", "pf-report-close", tr("docs.reports_refresh", "Refresh"));
    refresh.type = "button";
    toolbar.appendChild(filter);
    toolbar.appendChild(refresh);
    var state = el("p", "pf-reports-state", tr("docs.reports_loading", "reading reports…"));
    var list = el("ul", "pf-list pf-reports-list");
    var reader = el("div", "pf-report-reader");
    reader.hidden = true;
    box.appendChild(head);
    box.appendChild(toolbar);
    box.appendChild(state);
    box.appendChild(list);
    box.appendChild(reader);
    root.appendChild(box);

    function read(taskId, title) {
      reader.hidden = false;
      reader.textContent = "";
      var bar = el("div", "pf-report-bar");
      var label = el("span", "pf-report-name", title || taskId);
      var close = el("button", "pf-report-close", tr("docs.reports_close", "Close"));
      close.type = "button";
      close.addEventListener("click", function () {
        reader.hidden = true;
        reader.textContent = "";
      });
      bar.appendChild(label);
      bar.appendChild(close);
      var article = el("div", "pf-report-article pf-final-article",
        tr("docs.reports_loading", "reading reports…"));
      reader.appendChild(bar);
      reader.appendChild(article);
      fetch("/api/v3/research/reports", {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({ task_id: taskId })
      }).then(function (response) {
        if (!response.ok) { throw new Error("read " + response.status); }
        return response.json();
      }).then(function (body) {
        var payload = (body && body.payload) || body || {};
        var markdown = String(payload.markdown || "");
        var provenance = [];
        var bodyMarkdown = markdown.split(/\r?\n/).filter(function (line) {
          var trimmed = line.trim();
          if (/^_[^_].*_$/.test(trimmed)) {
            provenance.push(trimmed.replace(/^_|_$/g, "").trim());
            return false;
          }
          return true;
        }).join("\n");
        article.textContent = "";
        provenance.forEach(function (line) {
          if (line) { article.appendChild(el("p", "pf-final-provenance", line)); }
        });
        if (window.PFDocStyle && PFDocStyle.renderBlocks) {
          article.insertAdjacentHTML("beforeend",
            PFDocStyle.renderBlocks(PFDocStyle.markdownBlocks(bodyMarkdown)));
        } else {
          article.appendChild(el("pre", "pf-report-text", bodyMarkdown));
        }
      }).catch(function (error) {
        article.textContent = tr("docs.reports_unreadable", "the report could not be read") +
          " (" + ((error && error.message) || "request failed") + ")";
      });
      reader.scrollIntoView({ block: "nearest" });
    }

    var rows = [];

    function paint() {
      var needle = String(filter.value || "").trim().toLowerCase();
      list.textContent = "";
      var shown = rows.filter(function (row) {
        if (!needle) { return true; }
        return (String(row.title || "") + " " + String(row.task_id || "")).toLowerCase()
          .indexOf(needle) >= 0;
      });
      if (!shown.length) {
        state.textContent = rows.length
          ? tr("docs.reports_no_match", "no report matches the filter")
          : tr("docs.reports_empty", "no report yet");
        return;
      }
      state.textContent = tr("docs.reports_count", "newest first") +
        (needle ? " · " + shown.length + "/" + rows.length : "");
      shown.forEach(function (row) {
        var li = el("li", "pf-report-row");
        var button = el("button", "pf-report-open", String(row.title || row.task_id));
        button.type = "button";
        button.title = String(row.path || row.task_id) +
          (typeof row.bytes === "number" ? " · " + row.bytes + " B" : "");
        button.addEventListener("click", function () { read(row.task_id, row.title); });
        li.appendChild(button);
        list.appendChild(li);
      });
    }

    function load() {
      refresh.disabled = true;
      state.textContent = tr("docs.reports_loading", "reading reports…");
      fetch("/api/v3/research/reports", {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept": "application/json" },
        credentials: "same-origin",
        body: "{}"
      }).then(function (response) {
        if (!response.ok) { throw new Error("list " + response.status); }
        return response.json();
      }).then(function (body) {
        var payload = (body && body.payload) || body || {};
        rows = Array.isArray(payload.reports) ? payload.reports : [];
        paint();
      }).catch(function (error) {
        state.textContent = tr("docs.reports_unreadable", "the report could not be read") +
          " (" + ((error && error.message) || "request failed") + ")";
      }).then(function () { refresh.disabled = false; });
    }

    filter.addEventListener("input", paint);
    refresh.addEventListener("click", load);
    load();
  }

  function mountTesting() {
    return mountPanel("panel-testing", "/api/v3/tests/stream", function (root, payload) {
      renderList(root, payload, "pf-testing-item");
    });
  }

  function mountDeployment() {
    return mountPanel("panel-deployment", "/api/v3/deployment/stream", function (root, payload) {
      renderList(root, payload, "pf-deploy-item");
    });
  }

  function mountAdmission() {
    return mountPanel("panel-admission", "/api/v3/admission/stream", function (root, payload) {
      renderList(root, payload, "pf-admission-item");
    });
  }

  function mountScheduledCompaction() {
    return mountPanel("panel-scheduled-compaction", "/api/v3/compaction/schedule/stream", function (root, payload) {
      renderList(root, payload, "pf-schedule-item");
    });
  }

  var MOUNTS = [
    ["panel-observability", mountObservability],
    ["panel-research", mountResearch],
    ["panel-collab", mountCollab],
    ["panel-security-supply-chain", mountSecuritySupplyChain],
    ["panel-distributed", mountDistributed],
    ["panel-dx", mountDx],
    ["panel-chaos", mountChaos],
    ["panel-docs", mountDocs],
    ["panel-testing", mountTesting],
    ["panel-deployment", mountDeployment],
    ["panel-admission", mountAdmission],
    ["panel-scheduled-compaction", mountScheduledCompaction],
  ];

  // Lazy mount: only containers present in the DOM are wired. Missing
  // containers are skipped without error so partial pages keep working.
  function init() {
    var modules = window.AdvergePanelModules;
    MOUNTS.forEach(function (pair) {
      var id = pair[0];
      var fn = pair[1];
      if (!document.getElementById(id)) { return; }
      /* PART 337 §337.2: the shell already mounts registered panels when the
       * operator selects one. Opening twelve streams for twelve hidden panels
       * on arrival was the old behaviour — it wasted a connection per surface
       * and made every panel fetch before its data could be seen. Registering
       * keeps the same mount function but lets the shell decide when. */
      if (modules && typeof modules.register === "function") {
        var panelId = id.replace(/^panel-/, "");
        modules.register(panelId, function () { return fn(); });
      } else {
        fn();
      }
    });

    /* PART 323 §323.7: the registry is mounted by the shell, on selection, with
     * the page's transport. This block used to call `mountAll(document, {})`
     * here — every registered panel mounted at load with no transport, which
     * put a "no transport" error inside the Settings page and marked the node as
     * already mounted, so the shell's transport-aware mount was then refused as
     * `already_mounted`. Two mount paths for one container is the defect; the
     * shell's is the one that carries data. */
  }

  function disposeAll() {
    PANEL_DISPOSERS.forEach(function (dispose) {
      try {
        dispose();
      } catch (err) {
        void err;
      }
    });
    PANEL_DISPOSERS.length = 0;
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
  window.addEventListener("beforeunload", disposeAll);

  window.PeerForgePanels = {
    mountObservability: mountObservability,
    mountResearch: mountResearch,
    mountCollab: mountCollab,
    mountSecuritySupplyChain: mountSecuritySupplyChain,
    mountDistributed: mountDistributed,
    mountDx: mountDx,
    mountChaos: mountChaos,
    mountDocs: mountDocs,
    mountTesting: mountTesting,
    mountDeployment: mountDeployment,
    mountAdmission: mountAdmission,
    mountScheduledCompaction: mountScheduledCompaction,
    disposeAll: disposeAll,
    /* Test seam: the row builder is pure, and its markup is the contract the
     * stylesheet reads. Nothing in the page calls it from here. */
    _itemRow: itemRow,
    /* Test seam: the tile builder takes a root and a payload, so the six-tile
     * contract is checked without an EventSource. */
    _renderKpis: renderKpis,
    /* Test seam: the collapse control's label/ARIA contract. */
    _setToggleLabel: setToggleLabel,
  };
})();
