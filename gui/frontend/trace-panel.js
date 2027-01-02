/* /peerforge-adverge-research/gui/frontend/trace-panel.js
 *
 * The run's own telemetry, drawn densely (PART 358 §358.5, §358.6).
 *
 * The Observatory's six request tiles answer "how fast is this API". They do not
 * answer "what did the last run actually do", which is the question the
 * reference console's `Metrics & Observability` page is built around: a data-flow
 * chain with a count at every node, a bucketed event timeline, one table of the
 * jobs that did the work, and the evidence ladder those jobs produced.
 *
 * Every block here reads `/api/v3/trace/timeline`, which reads the run's own
 * `tasks/<id>/retrieval_trace.jsonl` and the authority histogram in
 * `/api/v3/research/facts`. Nothing is recomputed in the browser and nothing is
 * invented: a payload with no trace renders one sentence saying so.
 *
 * Two rules inherited from the design system and kept here:
 *   * the arrow between two nodes is a *data dependency*. The caption under the
 *     chain says so, because an arrow in a live console otherwise reads as "a
 *     run is happening now".
 *   * a rung or a table row with no measurement says "not measured"; a zero is
 *     only printed when a zero was measured.
 *
 * Dependency-free. Exports a pure model for the harness; the DOM work is guarded.
 */
(function (global) {
  "use strict";

  /* Count agreement, resolved at render time from the catalogue's own rule.
   * This mirrors tr() because the catalogue loads after this module and a Node
   * import may load this module alone. */
  function plural(n, one, many) {
    var i18n = (typeof global !== "undefined" && global.PeerForgeI18n) ||
               (typeof window !== "undefined" && window.PeerForgeI18n);
    if (i18n && typeof i18n.plural === "function") { return i18n.plural(n, one, many); }
    return Number(n) === 1 ? one : many;
  }

  var ROUTE = "/api/v3/trace/timeline";

  /* The chain the run walks. Each node names the payload field its count comes
   * from, so the picture and the data cannot drift: adding a node means naming
   * where its number is read.
   *
   * The stages are the evidence ladder's own — a reading becomes a claim, a claim
   * earns an authority rung, and the rungs this chain shows are the two that
   * matter for trust (primary, and primary that was cross-checked). Verdicts are
   * deliberately NOT a node: they describe the transport, and they have their own
   * table below.
   */
  var CHAIN = [
    { id: "acquire", label: "acquire", from: "adapters", note: "adapter calls" },
    { id: "readings", label: "readings", from: "timeline", note: "trace events" },
    { id: "claims", label: "claims", from: "ladder", note: "authority graded" },
    { id: "primary", label: "primary", from: "ladder", note: "level 3" },
    { id: "cross-checked", label: "cross-checked", from: "ladder", note: "level 4" }
  ];

  function num(value) {
    return typeof value === "number" && isFinite(value) ? value : null;
  }

  function el(tag, cls, text) {
    var node = global.document.createElement(tag);
    if (cls) { node.className = cls; }
    if (text !== undefined && text !== null) { node.textContent = text; }
    return node;
  }

  /* --------------------------------------------------------------- the model */

  /* One count per chain node, from the payload the route actually sent. A node
   * whose field is absent is `null` and prints "not measured". */
  function chainCounts(payload) {
    var body = unwrap(payload);
    var adapters = body.adapters || [];
    var timeline = body.timeline || {};
    var ladder = body.ladder || {};
    var requests = 0;
    adapters.forEach(function (row) { requests += num(row.requests) || 0; });
    var rungs = ladder.rungs || [];
    function rung(level) {
      var found = null;
      rungs.forEach(function (item) {
        if (num(item.level) === level) { found = num(item.count); }
      });
      return found;
    }
    var claims = num(ladder.n);
    if (claims === null && rungs.length) {
      claims = rungs.reduce(function (sum, r) { return sum + (num(r.count) || 0); }, 0);
    }
    var measured = body.state === "measured";
    return [
      { id: "acquire", count: measured ? requests : null, note: "adapter calls" },
      { id: "readings", count: num(timeline.events), note: "trace events" },
      { id: "claims", count: claims, note: "authority graded" },
      { id: "primary", count: rung(3), note: "level 3" },
      { id: "cross-checked", count: rung(4), note: "level 4" }
    ];
  }

  function unwrap(payload) {
    if (payload && typeof payload === "object" && payload.payload && typeof payload.payload === "object") {
      return payload.payload;
    }
    return payload && typeof payload === "object" ? payload : {};
  }

  /* Bucket heights as a fraction of the busiest bucket, so the renderer only has
   * to multiply. A row of all-zero buckets returns an empty list: an empty
   * timeline is a sentence, not a flat line. */
  function sparkHeights(timeline) {
    var buckets = (timeline && timeline.buckets) || [];
    var peak = 0;
    buckets.forEach(function (b) { peak = Math.max(peak, num(b.count) || 0); });
    if (!peak) { return []; }
    return buckets.map(function (bucket) {
      var count = num(bucket.count) || 0;
      return { count: count, height: count / peak, peak: count === peak };
    });
  }

  /* A measured duration, with its digits grouped. `1000000000000 ms` is the
   * value the file recorded and stays the value; grouping is typography, not a
   * judgement about whether the number is reasonable. */
  function ms(value) {
    var size = num(value);
    if (size === null || size < 0) { return "—"; }
    var rounded = Math.round(size);
    return String(rounded).replace(/\B(?=(\d{3})+(?!\d))/g, ",") + " ms";
  }

  function bytes(value) {
    var size = num(value);
    /* A size that was never recorded is not zero bytes, and one that cannot
     * exist (negative) is not a measurement either. Both print the words. */
    if (size === null || size < 0) { return "not measured"; }
    var units = [["TiB", 1099511627776], ["GiB", 1073741824],
                 ["MiB", 1048576], ["KiB", 1024]];
    for (var i = 0; i < units.length; i += 1) {
      if (size >= units[i][1]) { return (size / units[i][1]).toFixed(1) + " " + units[i][0]; }
    }
    return Math.round(size) + " B";
  }

  /* The adapter table's columns, in the reference's order: subject, status word,
   * then the measurements right-aligned. The status word is derived from the
   * tone so a row never shows a colour without a word. */
  var ADAPTER_COLUMNS = ["adapter", "verdict", "requests", "degraded", "failed",
                         "cached", "p50", "bytes", "unreadable"];

  function adapterRows(payload) {
    var body = unwrap(payload);
    var adapters = body.adapters || [];
    return adapters.map(function (row) {
      var tone = row.tone || "muted";
      return {
        tone: tone,
        word: tone === "ok" ? "ok" : (tone === "warn" ? "degraded" : (tone === "fail" ? "failed" : tone)),
        cells: [
          String(row.adapter || "unknown"),
          tone === "ok" ? "ok" : (tone === "warn" ? "degraded" : (tone === "fail" ? "failed" : "unknown")),
          String(num(row.requests) === null ? "—" : row.requests),
          String(num(row.degraded) === null ? "—" : row.degraded),
          String(num(row.failed) === null ? "—" : row.failed),
          String(num(row.cached) === null ? "—" : row.cached),
          ms(row.p50_ms),
          bytes(row.bytes),
          String(num(row.unreadable_fields) === null ? "0" : row.unreadable_fields)
        ]
      };
    });
  }

  /* ----------------------------------------------------------------- drawing */

  function renderChain(host, payload) {
    var body = unwrap(payload);
    var counts = chainCounts(payload);
    var wrap = el("section", "pf-block");
    wrap.appendChild(el("h3", "pf-micro", "Run flow"));
    var chain = el("div", "pf-chain");
    counts.forEach(function (node, index) {
      if (index) { chain.appendChild(el("span", "pf-chain-arrow", "→")); }
      var box = el("div", "pf-chain-node");
      box.dataset.node = node.id;
      box.dataset.tone = node.count === null ? "unknown" : (node.count > 0 ? "ok" : "warn");
      box.appendChild(el("span", "pf-chain-name", node.id));
      box.appendChild(el("span", "pf-chain-count",
                         node.count === null ? "not measured" : String(node.count)));
      box.appendChild(el("span", "pf-chain-note", node.note));
      chain.appendChild(box);
    });
    wrap.appendChild(chain);
    wrap.appendChild(el("span", "pf-chain-caption",
      "The arrow is a data dependency, not a claim that a run is live." +
      (body.state === "measured" ? "" : " No trace has been recorded in this workspace yet.")));
    host.appendChild(wrap);
    return true;
  }

  function renderSpark(host, payload) {
    var body = unwrap(payload);
    var timeline = body.timeline || {};
    var heights = sparkHeights(timeline);
    var wrap = el("section", "pf-block");
    wrap.appendChild(el("h3", "pf-micro", "Event timeline"));
    if (!heights.length) {
      wrap.appendChild(el("p", "pf-spark-empty",
        timeline.events ? "no readings in this window" : "no events recorded"));
      host.appendChild(wrap);
      return false;
    }
    var row = el("div", "pf-spark-row");
    row.setAttribute("role", "img");
    row.setAttribute("aria-label",
      timeline.events + " " + plural(timeline.events, "event over", "events over") +
        " " + (timeline.span || "the recorded window"));
    heights.forEach(function (bar) {
      var node = el("span", "pf-spark-bar" + (bar.peak ? " pf-spark-peak" : ""));
      node.style.height = Math.max(6, Math.round(bar.height * 100)) + "%";
      node.title = bar.count + " " + plural(bar.count, "event", "events") +
        (bar.peak ? " — busiest bucket" : "");
      row.appendChild(node);
    });
    wrap.appendChild(row);
    var caption = el("div", "pf-spark-caption");
    caption.appendChild(el("span", null,
      timeline.events + " " + plural(timeline.events, "event", "events") +
        " · " + (timeline.span || "no window")));
    caption.appendChild(el("span", null,
      heights.length + " " + plural(heights.length, "bucket", "buckets")));
    wrap.appendChild(caption);
    host.appendChild(wrap);
    return true;
  }

  function renderAdapterTable(host, payload) {
    var rows = adapterRows(payload);
    var wrap = el("section", "pf-block");
    wrap.appendChild(el("h3", "pf-micro", "Retrieval jobs"));
    if (!rows.length) {
      wrap.appendChild(el("p", "pf-spark-empty", "no adapter recorded a call"));
      host.appendChild(wrap);
      return false;
    }
    var table = el("table", "pf-table");
    var body0 = unwrap(payload);
    var skipped = num(body0.skipped) || 0;
    /* Count the unusable readings from the payload's own numbers, not from the
     * rendered cells: the cells are strings, and `num()` refuses strings, so
     * reading them back silently counted zero. */
    var unreadable = (body0.adapters || []).reduce(function (sum, row) {
      return sum + (num(row.unreadable_fields) || 0);
    }, 0);
    /* An omitted row is an omission, so the caption names it: a table that
     * silently reads fewer calls than the run made is worse than no table. */
    var captionText = "One row per adapter; a degraded call is named, not rounded away";
    if (skipped) {
      captionText += " · " + skipped + " " +
        plural(skipped, "trace line skipped", "trace lines skipped");
    }
    if (unreadable) {
      captionText += " · " + unreadable + " " +
        plural(unreadable, "reading unusable", "readings unusable");
    }
    var caption = el("caption", null, captionText);
    table.appendChild(caption);
    var head = el("thead");
    var headRow = el("tr");
    ADAPTER_COLUMNS.forEach(function (name, index) {
        var th = el("th", index === 0 ? "pf-table-subject" : (index > 1 ? "pf-num" : ""), name);
        headRow.appendChild(th);
      });
    head.appendChild(headRow);
    table.appendChild(head);
    var body = el("tbody");
    rows.forEach(function (row) {
      var tr = el("tr");
      tr.dataset.tone = row.tone;
      row.cells.forEach(function (cell, index) {
        tr.appendChild(el("td", index === 0 ? "pf-table-subject" : (index > 1 ? "pf-num" : ""), cell));
      });
      body.appendChild(tr);
    });
    table.appendChild(body);
    /* Eight columns are wider than a 1fr pane at 1280px, and a dense table that
     * paints past its panel's border reads as a layout fault. The wrapper takes
     * the overflow; the panel keeps its edge. */
    var scroller = el("div", "pf-table-scroll");
    scroller.appendChild(table);
    wrap.appendChild(scroller);
    host.appendChild(wrap);
    return true;
  }

  function renderLadder(host, payload) {
    var ladder = unwrap(payload).ladder || {};
    var rungs = ladder.rungs || [];
    if (!rungs.length) { return false; }
    var wrap = el("section", "pf-block");
    wrap.appendChild(el("h3", "pf-micro", "Evidence ladder"));
    var row = el("div", "pf-authority");
    row.appendChild(el("span", "pf-authority-label", "authority"));
    rungs.forEach(function (rung) {
      var chip = el("span", "pf-authority-chip pf-authority-" + rung.level);
      chip.appendChild(el("span", "pf-authority-level", "L" + rung.level));
      chip.appendChild(el("span", "pf-authority-count",
                          num(rung.count) === null ? "—" : String(rung.count)));
      chip.title = rung.label + ": " + rung.count + " of " +
                   (num(ladder.n) === null ? "?" : ladder.n) +
                   " (" + Math.round((rung.share || 0) * 100) + "%)";
      row.appendChild(chip);
    });
    row.appendChild(el("span", "pf-authority-none",
      num(ladder.n) === null ? "no total measured" : ladder.n + " graded"));
    wrap.appendChild(row);
    host.appendChild(wrap);
    return true;
  }

  /* ------------------------------------------------------- health checks
   * The reference's centre-pane HEALTH CHECKS block: a dot, the check's name and
   * measured value, and the verb that answers it on the right. The rows are built
   * by `AdvergeShell.integrityChecks` — the same reducer the inspector uses — so
   * the two panes cannot disagree about whether a check is green.
   */
  function renderChecks(host, checks) {
    if (!host || !global.document) { return false; }
    var list = checks || [];
    var wrap = el("section", "pf-block");
    var head = el("h3", "pf-micro", "Health checks");
    var green = list.filter(function (c) { return c.state === "ok"; }).length;
    var warn = list.filter(function (c) { return c.state === "degraded"; }).length;
    var unknown = list.filter(function (c) { return c.state === "unknown"; }).length;
    head.appendChild(el("span", "pf-micro-count",
      green + " ok · " + warn + " warn · " + (list.length - green - warn - unknown) +
      " fail · " + unknown + " info"));
    wrap.appendChild(head);
    if (!list.length) {
      wrap.appendChild(el("p", "pf-spark-empty", "no check was measured on this destination"));
      host.appendChild(wrap);
      return false;
    }
    list.forEach(function (check) {
      var tone = check.state === "ok" ? "ok"
        : (check.state === "degraded" ? "warn"
        : (check.state === "unknown" ? "info" : "muted"));
      var row = el("div", "pf-check");
      row.dataset.tone = tone;
      row.appendChild(el("span", "pf-check-dot"));
      row.appendChild(el("span", "pf-check-name", check.name));
      row.appendChild(el("span", "pf-check-value", check.value));
      if (check.action && check.state !== "ok") {
        var verb = el("a", "pf-check-action", check.action);
        verb.href = check.target ? "/" + ownerDestination(check.target) + "#" + check.target : "#";
        verb.title = check.action + (check.target ? " — opens " + check.target : "");
        row.appendChild(verb);
      } else {
        row.appendChild(el("span", "pf-check-action", ""));
      }
      wrap.appendChild(row);
    });
    host.appendChild(wrap);
    return true;
  }

  function ownerDestination(panel) {
    var nav = global.AdvergeNav;
    var found = nav && nav.PANEL_TO_DESTINATION ? nav.PANEL_TO_DESTINATION[panel] : null;
    return found || "observatory";
  }

  /* The checks live behind a route the shell also reads, so this fetches it once
   * per page and reduces it with the shell's own function. A route that does not
   * answer renders the block's empty sentence rather than five green rows. */
  function mountChecks(host, transport) {
    if (!host) { return false; }
    var shell = global.AdvergeShell;
    if (!shell || typeof shell.integrityChecks !== "function") { return false; }
    var get = transport && typeof transport.getJSON === "function"
      ? transport.getJSON
      : function (path) {
          return global.fetch(path, { headers: { accept: "application/json" } })
            .then(function (response) { return response.json(); });
        };
    get("/api/v3/integrity/status").then(function (payload) {
      var body = unwrap(payload);
      renderChecks(host, shell.integrityChecks(body));
    }).catch(function () {
      renderChecks(host, []);
    });
    return true;
  }

  /* The full block set for one payload. Absent trace: one sentence, and the
   * chain still draws (with "not measured" at every node) so the shape of what
   * is missing is visible rather than absent. */
  function renderAll(host, payload) {
    if (!host || !global.document) { return false; }
    host.textContent = "";
    var body = unwrap(payload);
    if (!body || !Object.keys(body).length) {
      host.appendChild(el("p", "pf-spark-empty", "the trace route did not answer"));
      return false;
    }
    renderChain(host, payload);
    renderSpark(host, payload);
    renderAdapterTable(host, payload);
    renderLadder(host, payload);
    return true;
  }
  var loaded = null;

  function mount(host, transport) {
    if (!host) { return false; }
    var get = transport && typeof transport.getJSON === "function"
      ? transport.getJSON
      : function (path) {
          return global.fetch(path, { headers: { accept: "application/json" } })
            .then(function (response) { return response.json(); });
        };
    if (loaded) {
      renderAll(host, loaded);
      return true;
    }
    get(ROUTE).then(function (payload) {
      loaded = payload;
      renderAll(host, payload);
    }).catch(function () {
      host.textContent = "";
      host.appendChild(el("p", "pf-spark-empty", "the trace route did not answer"));
    });
    return true;
  }

  var api = {
    ROUTE: ROUTE,
    CHAIN: CHAIN,
    ADAPTER_COLUMNS: ADAPTER_COLUMNS,
    chainCounts: chainCounts,
    sparkHeights: sparkHeights,
    adapterRows: adapterRows,
    bytes: bytes,
    ms: ms,
    unwrap: unwrap,
    renderChain: renderChain,
    renderSpark: renderSpark,
    renderAdapterTable: renderAdapterTable,
    renderLadder: renderLadder,
    renderChecks: renderChecks,
    mountChecks: mountChecks,
    renderAll: renderAll,
    mount: mount
  };

  global.PeerForgeTrace = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
}(typeof window !== "undefined" ? window : globalThis));
