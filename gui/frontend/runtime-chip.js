/* PeerForge Adverge — the quiet runtime chip (PART 490 §490.7).
 *
 * The header's run indicator says whether a run exists; this chip says what
 * that run is doing: "3 sub-agents · 1 background job", replayed from
 * /api/v3/runtime/status (the run's events.jsonl), with each unit's label,
 * state, elapsed and progress in the hover title. It is deliberately quiet:
 * absent when nothing is live, one line otherwise, details on demand.
 */
(function (global) {
  "use strict";

  var PATH = "/api/v3/runtime/status";
  var POLL_MS = 3000;

  function chip() {
    return global.document ? global.document.getElementById("pf-run-runtime") : null;
  }

  function details(units) {
    if (!units || !units.length) { return "No live sub-agents or background jobs."; }
    return units.map(function (unit) {
      return unit.label + " — " + unit.state + " · " + unit.elapsed_s + "s" +
        (unit.progress ? " · " + unit.progress : "");
    }).join("\n");
  }

  function render(payload) {
    var node = chip();
    if (!node) { return; }
    var units = (payload && payload.runtime && payload.runtime.units) || [];
    node.hidden = !units.length;
    node.textContent = (payload && payload.status_line) || "";
    node.title = details(units);
  }

  function refresh() {
    if (!global.fetch) { return; }
    global.fetch(PATH, { headers: { Accept: "application/json" } })
      .then(function (response) {
        if (!response.ok) { throw new Error("runtime status " + response.status); }
        return response.json();
      })
      .then(function (body) { render((body && body.payload) || body); })
      .catch(function () { /* the chip must never break the console */ });
  }

  if (global.document) {
    global.document.addEventListener("DOMContentLoaded", function () {
      refresh();
      global.setInterval(refresh, POLL_MS);
    });
  }

  global.AdvergeRuntimeChip = { render: render, refresh: refresh, details: details };
})(typeof window !== "undefined" ? window : this);
