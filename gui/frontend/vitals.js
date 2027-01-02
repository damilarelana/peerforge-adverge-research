/* /peerforge-adverge-research/gui/frontend/vitals.js
 *
 * The header vitals strip (PART 358 §358.2).
 *
 * The reference console puts the page's vital signs in the header — a row of
 * hairline cells, each a tracked micro-label above a tabular value, each cell
 * carrying the tone of the fact it shows and linking to the surface that owns
 * it. This module is that strip for the five destinations: one request to
 * `/api/v3/vitals`, one cell per fact, repainted when the destination changes.
 *
 * Three rules, inherited from the rest of this shell and not re-litigated here:
 *
 *   1. A vital is a measurement or the words "not measured". Nothing in this
 *      module can turn an absent field into a zero; the backend already
 *      refuses, and the renderer would only be able to do it by inventing text.
 *   2. Tone is never the only label. The word is printed in the cell; the tone
 *      paints the cell's left edge and the value's colour.
 *   3. A cell that names a route says so in its title. A number with no source
 *      is a rumour, so `source` is always in the tooltip.
 *
 * Dependency-free. The DOM mount is guarded, so a Node import never touches
 * `document`, and `cellsFor`/`formatCell` are pure so the harness can check them.
 */
(function (global) {
  "use strict";

  var ROUTE = "/api/v3/vitals";
  var TONES = { ok: 1, warn: 1, fail: 1, info: 1, unknown: 1, muted: 1 };

  /* The destination a panel id belongs to is nav.js's job; read it rather than
   * keeping a second table that can drift. */
  function destinationOwner(panelId) {
    var nav = global.AdvergeNav;
    if (!nav || !nav.PANEL_TO_DESTINATION) { return null; }
    return nav.PANEL_TO_DESTINATION[panelId] || null;
  }

  function toneClass(tone) {
    return TONES[tone] ? " pf-vital-" + tone : " pf-vital-muted";
  }

  /* The label is the catalogue key's leaf, not the cell's `key`: one key can
   * carry two labels — `run` is "last run" on Runs and "live session" when no
   * record exists — so keying on `key` would print one of them under the other
   * name's translation. */
  function slug(text) {
    return String(text).toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  }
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

  /* A vitals label can count things: the backend writes the recorded-runs
   * label with a plural marker. When the catalogue carries both forms of that
   * label, the cell's own value picks one, so a single recorded run never
   * renders the plural. */
  function labelFor(cell) {
    var key = "vitals.label." + slug(cell.label);
    var one = tr(key + ".one", "");
    var many = tr(key + ".many", "");
    if (one && many) { return plural(Number(cell.value), one, many); }
    return tr(key, cell.label);
  }

  /* One cell's text, with the unit kept separate so the number stays the
   * biggest thing in the cell and the unit can sit at caption size beside it. */
  function formatCell(cell) {
    var value = cell && cell.text !== undefined ? String(cell.text) : "not measured";
    return {
      key: cell && cell.key ? String(cell.key) : "",
      label: cell && cell.label ? String(cell.label) : "",
      value: value,
      unit: cell && cell.unit ? String(cell.unit) : "",
      tone: TONES[cell && cell.tone] ? cell.tone : "muted",
      source: cell && cell.source ? String(cell.source) : "",
      href: cell && cell.href ? String(cell.href) : ""
    };
  }

  /* The cells for one destination out of the whole payload. A destination with
   * no cells is an empty list, never a row of placeholders: the strip is
   * hidden rather than drawn empty. */
  function cellsFor(payload, destination) {
    var body = (payload && payload.payload) || payload || {};
    var table = body.destinations || {};
    var list = table[destination];
    if (!Array.isArray(list)) { return []; }
    return list.map(formatCell);
  }

  function el(tag, cls, text) {
    var node = global.document.createElement(tag);
    if (cls) { node.className = cls; }
    if (text !== undefined && text !== null) { node.textContent = text; }
    return node;
  }

  function render(host, cells, destination) {
    if (!host) { return false; }
    host.textContent = "";
    var doc = global.document;
    if (!doc) { return false; }
    if (!cells.length) {
      /* An empty strip is hidden, not emptied: a hairline with nothing in it
       * reads as a failed read. */
      host.setAttribute("hidden", "hidden");
      host.setAttribute("data-destination", destination || "");
      return false;
    }
    host.removeAttribute("hidden");
    host.setAttribute("data-destination", destination || "");
    var list = el("ul", "pf-vitals-row");
    list.setAttribute("aria-label", "Vitals for this destination");
    cells.forEach(function (cell) {
      var item = el("li", "pf-vital" + toneClass(cell.tone));
      item.dataset.key = cell.key || cell.label;
      item.appendChild(el("span", "pf-vital-label", labelFor(cell)));
      /* The value is one node: a link when the cell names the surface that owns
       * it, plain text otherwise. Building the inner node first (rather than
       * replacing the text after the fact) is what keeps the unit beside the
       * number instead of beside a second copy of it. */
      var value;
      /* A word is a reading too, so it is translated when the catalogue knows
       * it: `completed` and `standard` are vocabularies, not measurements. A
       * number is never touched, and an unknown word falls back to itself. */
      var shown = cell.value;
      if (shown === "not measured") {
        shown = tr("vitals.value.not_measured", "not measured");
      } else if (shown && !/^-?[0-9]/.test(shown)) {
        shown = tr("vitals.value." + shown, shown);
      }
      if (cell.href) {
        value = el("a", "pf-vital-value pf-vital-link", shown);
        value.href = cell.href;
      } else {
        value = el("span", "pf-vital-value", shown);
      }
      item.appendChild(value);
      if (cell.unit) {
        item.appendChild(el("span", "pf-vital-unit", tr("vitals.unit." + cell.unit, cell.unit)));
      }
      /* The source route is the cell's provenance; a number with no source is a
       * rumour, so it is always in the tooltip even when nothing links. */
      item.title = cell.label + ": " + cell.value +
        (cell.unit ? " " + cell.unit : "") +
        (cell.source ? " — read from " + cell.source : "");
      list.appendChild(item);
    });
    host.appendChild(list);
    return true;
  }

  /* The strip's data is fetched once per page load and reused; a destination
   * change repaints from the payload already in hand, so moving between the
   * five destinations costs no requests. */
  var lastPayload = null;

  function paint(destination, payload) {
    var doc = global.document;
    if (!doc) { return false; }
    var host = doc.getElementById("pf-vitals") || doc.querySelector(".pf-vitals");
    if (!host) { return false; }
    /* A repaint (locale, destination change) passes no payload and means "the
     * one already in hand". Reading that as `{}` emptied the band, so the
     * fallback is explicit. */
    var source = payload === undefined ? lastPayload : payload;
    var body = (source && source.payload) || source || {};
    var cells = cellsFor(body, destination);
    var drawn = render(host, cells, destination);
    /* The band is a read, not a live feed. Saying *when* it was read is what
     * makes its number comparable with the panel beside it, which streams. */
    if (drawn && body.as_of) {
      var when = new Date(body.as_of * 1000);
      host.dataset.asOf = String(body.as_of);
      host.title = "Vitals read at " + when.toLocaleTimeString() +
        " — the panel below streams, so the two can differ by what arrived between them";
    }
    return drawn;
  }

  /* A tab left open shows an old reading. Refetch when it comes back to the
   * foreground, with a floor so flipping tabs does not hammer the route. */
  var lastFetchAt = 0;
  var MIN_REFETCH_MS = 30000;

  function maybeRefresh() {
    var now = Date.now();
    if (now - lastFetchAt < MIN_REFETCH_MS) { return null; }
    return fetchVitals();
  }

  function fetchVitals() {
    var doc = global.document;
    if (!doc || typeof global.fetch !== "function") { return null; }
    return global.fetch(ROUTE, { headers: { accept: "application/json" } })
      .then(function (response) {
        if (!response || !response.ok) { throw new Error("vitals route answered " +
          (response ? response.status : "nothing")); }
        return response.json();
      })
      .then(function (payload) {
        lastPayload = payload;
        lastFetchAt = Date.now();
        paint(currentDestination(), payload);
        return payload;
      })
      .catch(function () {
        /* A strip that cannot read says so in one cell rather than vanishing:
         * silence would be indistinguishable from "nothing to report". */
        var host = doc.getElementById("pf-vitals") || doc.querySelector(".pf-vitals");
        if (host) { render(host, [formatCell({ label: "vitals", text: "unreadable",
                                               tone: "unknown", source: ROUTE })],
                           currentDestination()); }
        return null;
      });
  }

  /* The footer stamp. One request, once per load; the answer names the commit and
   * the tree, so a page served by an older process is identifiable on sight. */
  function stampBuild() {
    var doc = global.document;
    if (!doc || typeof global.fetch !== "function") { return null; }
    var host = doc.getElementById("pf-status-build");
    if (!host) { return null; }
    return global.fetch("/api/v3/identity", { headers: { accept: "application/json" } })
      .then(function (response) {
        if (!response || !response.ok) { throw new Error("identity " + (response ? response.status : "?")); }
        return response.json();
      })
      .then(function (payload) {
        var body = (payload && payload.payload) || payload || {};
        var build = body.build || {};
        var short = build.commit && build.commit !== "unknown" ? build.commit : "no commit";
        host.textContent = "build: " + short + (build.dirty ? "+dirty" : "") +
          " · " + (build.root || "unknown tree") +
          " · pid " + (body.pid || "?") + " · :" + (body.port || "?");
        host.dataset.commit = build.commit || "unknown";
        host.dataset.root = build.root || "";
        host.dataset.dirty = build.dirty ? "true" : "false";
        host.title = "Build — commit " + short + " from " + (build.frontend || build.root || "?") +
          ", serving since " + (body.uptime_s || 0) + " s ago on port " + (body.port || "?");
        return body;
      })
      .catch(function () {
        host.textContent = "build: unreadable";
        host.title = "Build — the identity route did not answer; this page may be served by an older process";
        return null;
      });
  }

  function currentDestination() {
    var doc = global.document;
    var main = doc && doc.querySelector ? doc.querySelector(".pf-view:not([hidden])") : null;
    if (main && main.dataset && main.dataset.destination) {
      return main.dataset.destination;
    }
    var nav = global.AdvergeNav;
    var path = (global.location && global.location.pathname) || "/research";
    var found = nav && nav.destinationFor ? nav.destinationFor(path) : null;
    return (found && found.id) || "research";
  }

  var api = {
    ROUTE: ROUTE,
    cellsFor: cellsFor,
    formatCell: formatCell,
    toneClass: toneClass,
    render: render,
    paint: paint,
    refresh: fetchVitals,
    stampBuild: stampBuild,
    currentDestination: currentDestination,
    destinationOwner: destinationOwner
  };

  global.PeerForgeVitals = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }

  if (typeof global.document !== "undefined" && global.document.addEventListener) {
    global.document.addEventListener("DOMContentLoaded", function () {
      fetchVitals();
      stampBuild();
    });
    /* A destination change is a history navigation; repaint after the shell has
     * switched the visible view so the strip names the page the reader is on. */
    global.addEventListener("popstate", function () {
      setTimeout(function () { paint(currentDestination()); }, 0);
    });
    global.document.addEventListener("pf:locale", function () { paint(currentDestination()); });
    global.document.addEventListener("visibilitychange", function () {
      if (!global.document.hidden) { maybeRefresh(); }
    });
    global.addEventListener("focus", maybeRefresh);
    global.addEventListener("pf:destination", maybeRefresh);
  }
}(typeof window !== "undefined" ? window : globalThis));
