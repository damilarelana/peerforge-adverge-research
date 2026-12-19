/* PeerForge Adverge — toasts (PART 315 §315.6 KUDU-9..KUDU-14; PART 334 §334.3).
 *
 * The specification defined this component in PART 315 and no file implemented
 * it: `grep -c toast gui/frontend` was 0. This is the implementation, and it
 * follows the clauses rather than approximating them:
 *
 *   one container   #pf-toast-container, a direct child of <body>, created on
 *                   first use, aria-live="polite", role="status"
 *   no HTML         `textContent` only — an agent-controlled string must never
 *                   reach innerHTML
 *   burst           at most four visible; the fifth evicts the oldest at once
 *   politeness      `alert` gets role="alert" and aria-live="assertive"
 *   focus           a toast never takes focus and never blocks a click outside
 *                   its own box
 *   triggers        a closed list. PART 334 adds `run.halted` to it, because a
 *                   stopped run is exactly "a human must act".
 *
 * The listener is opt-in by construction: without `EventSource` (a Node test, an
 * old browser) `listen()` returns null and nothing else happens.
 */
(function (global) {
  "use strict";

  var CONTAINER_ID = "pf-toast-container";
  var MAX_VISIBLE = 4;
  var DEFAULT_MS = 3500;
  var STREAM_PATH = "/api/v3/events";
  var KINDS = {
    ok: "pf-toast--ok",
    warn: "pf-toast--warn",
    alert: "pf-toast--alert",
    info: "pf-toast--info"
  };

  function container() {
    var doc = global.document;
    var existing = doc.getElementById(CONTAINER_ID);
    if (existing) { return existing; }
    var node = doc.createElement("div");
    node.id = CONTAINER_ID;
    node.setAttribute("role", "status");
    node.setAttribute("aria-live", "polite");
    node.setAttribute("aria-atomic", "false");
    doc.body.appendChild(node);
    return node;
  }

  function dismiss(node, host) {
    if (!node || !host) { return; }
    node.className = node.className + " pf-toast--out";
    global.setTimeout(function () {
      if (node.parentNode === host) { host.removeChild(node); }
    }, 150);
  }

  function showToast(message, kind, durationMs) {
    var doc = global.document;
    if (!doc || !doc.body) { return null; }
    var chosen = KINDS[kind] ? kind : "info";
    var host = container();
    while (host.children.length >= MAX_VISIBLE) {
      host.removeChild(host.children[0]);
    }
    var node = doc.createElement("div");
    node.className = "pf-toast " + KINDS[chosen];
    node.textContent = String(message);       // never innerHTML
    if (chosen === "alert") {
      node.setAttribute("role", "alert");
      node.setAttribute("aria-live", "assertive");
    }
    host.appendChild(node);
    var ms = (typeof durationMs === "number" && durationMs > 0) ? durationMs : DEFAULT_MS;
    global.setTimeout(function () { dismiss(node, host); }, ms);
    return node;
  }

  /* What a halt says, in one sentence, from the payload the engine sends.
   * The reasons are the engine's own. */
  function haltMessage(payload) {
    var p = payload || {};
    var budget = p.budget || {};
    var reason = p.reason || "";
    if (reason === "budget_cost") {
      var ceiling = (typeof budget.max_cost_usd === "number")
        ? " Ceiling $" + budget.max_cost_usd.toFixed(2) + "."
        : "";
      return "Run stopped: cost ceiling reached." + ceiling;
    }
    if (reason === "budget_wall_clock") {
      return "Run stopped: time ceiling reached.";
    }
    if (reason === "budget_agent_calls") {
      return "Run stopped: call ceiling reached.";
    }
    if (reason === "cost_rate_missing") {
      return "Run stopped: a cost ceiling was armed without declared rates.";
    }
    return "Run stopped: " + (reason || "a ceiling was reached") + ".";
  }

  /* One EventSource per page. The event name is the contract; the payload is
   * the same object the engine emitted. */
  function listen(url) {
    if (typeof global.EventSource !== "function") { return null; }
    var source = new global.EventSource(url || STREAM_PATH);
    source.addEventListener("run.halted", function (event) {
      var data = {};
      try { data = JSON.parse(event.data || "{}"); } catch (err) { data = {}; }
      showToast(haltMessage(data.payload || data), "alert");
    });
    return source;
  }

  function start() {
    if (typeof global.document === "undefined") { return null; }
    if (typeof global.EventSource !== "function") { return null; }
    if (global.document.readyState === "loading") {
      global.document.addEventListener("DOMContentLoaded", function () { listen(STREAM_PATH); });
      return null;
    }
    return listen(STREAM_PATH);
  }

  var api = {
    CONTAINER_ID: CONTAINER_ID,
    MAX_VISIBLE: MAX_VISIBLE,
    STREAM_PATH: STREAM_PATH,
    showToast: showToast,
    haltMessage: haltMessage,
    listen: listen
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    global.AdvergeToast = api;
    start();
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
