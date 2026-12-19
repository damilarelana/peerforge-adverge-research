/* PeerForge Adverge — page bootstrap (PART 316 §316.7).
 *
 * Wires the four models to one page: the shell owns destinations and the rail,
 * the hub owns the first screen, the sources workspace owns /research/sources,
 * and the theme toggle is the only control that writes a preference.
 *
 * Nothing here fetches on load except the reference count, which the Research
 * hub needs to state a real number. A failed fetch leaves the count absent, and
 * the hub then prints "cannot read reference_count" instead of a zero.
 */
(function (global) {
  "use strict";

  /* PART 325 §325.5: one transport, built in `http.js`, because the two readers
   * that used to live here threw the reply body away and turned every refusal —
   * a 413 with its limit, a 400 with per-field validation — into "HTTP 400". */
  var transport = (global.AdvergeHttp && global.AdvergeHttp.make(global.fetch)) || {
    getJSON: function () { return Promise.reject(new Error("http.js did not load")); },
    postJSON: function () { return Promise.reject(new Error("http.js did not load")); }
  };

  function getJSON(path) { return transport.getJSON(path); }

  function postJSON(path, body) { return transport.postJSON(path, body); }

  /* PART 341 QA (R-03): `nav.js` has exported `initTheme()` since the theme
   * control shipped, but nothing called it, so the stored `pf-theme` was
   * written and never read: a light theme reverted to dark on every reload.
   * Apply it here, at script-evaluation time — this file is the last script in
   * the body, so this runs before the first paint — and again from `boot()`
   * so a page that mounts the shell after a locale/theme event still agrees
   * with the stored preference. */
  function applyStoredTheme() {
    if (!global.AdvergeNav || typeof global.AdvergeNav.initTheme !== "function") {
      return false;
    }
    try {
      global.AdvergeNav.initTheme(global.document && global.document.documentElement);
      return true;
    } catch (error) {
      /* A private-mode localStorage refusal must not stop the shell. */
      return false;
    }
  }

  function bindTheme() {
    var button = document.getElementById("pf-theme-toggle");
    if (!button) { return; }
    button.addEventListener("click", function () {
      var root = document.documentElement;
      var current = root.getAttribute("data-theme") || "dark";
      var next = current === "dark" ? "light" : (current === "light" ? "auto" : "dark");
      global.AdvergeNav.setTheme(next, root);
    });
  }

  /* PART 337 §337.3: the language control existed in the markup and i18n.js
   * exported `setLocale`, but nothing joined them. The select therefore showed
   * English forever no matter what was chosen. */
  function bindLocale() {
    var select = document.getElementById("locale-switcher");
    var i18n = global.PeerForgeI18n;
    if (!select || !i18n) { return; }
    try {
      if (typeof i18n.applyToDom === "function") { i18n.applyToDom(document); }
      select.value = i18n.getLocale();
    } catch (error) { /* a private-mode localStorage refusal is not fatal */ }
    select.addEventListener("change", function () {
      try { i18n.setLocale(select.value); } catch (error) { /* keep the page alive */ }
    });
  }

  /* `nav.js` exposes the keyboard model, but the real page never called its
   * `boot()`; only this file mounts the shell. The result was that `g r` and
   * the other shortcuts were documented and inert. Bind the model here, and
   * leave Ctrl+K to the palette (which owns the same chord) so the overlay is
   * not toggled twice. */
  function bindKeyboard(shell) {
    if (!global.AdvergeNav || !global.AdvergeNav.Keyboard) { return; }
    document.addEventListener("keydown", function (event) {
      var target = event && event.target;
      var tag = target && target.tagName ? String(target.tagName).toUpperCase() : "";
      /* A shortcut must not fire while the operator is typing in a search
       * field, the sources filter or the palette itself. */
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" ||
          (target && target.isContentEditable)) {
        return;
      }
      var action = global.AdvergeNav.Keyboard.handle(event);
      if (!action) { return; }
      if (action === "command-palette" || action === "close") { return; }
      if (action === "help") {
        if (global.AdvergePalette) { global.AdvergePalette.open(); }
        return;
      }
      if (global.AdvergeNav.destinationFor(action)) {
        event.preventDefault();
        shell.open(action);
      }
    });
  }

  function reportMissing(names) {
    /* A silent early return is how a page ships looking empty. Say which module
     * is missing, in the rail, where a developer will look first. */
    var rail = document.querySelector(".pf-rail");
    if (!rail) { return; }
    rail.textContent = "";
    var notice = document.createElement("p");
    notice.className = "pf-row-meta";
    notice.title = "Scripts failed to load — these files are missing or unparsable: " +
                   names.join(", ");
    notice.textContent = "Shell cannot start: missing " + names.join(", ") +
      ". Check the browser console for a parse error in that file.";
    rail.appendChild(notice);
  }

  function boot() {
    /* Theme first: a saved light/auto preference is a fact the page is about to
     * paint, not a control state to restore later. */
    applyStoredTheme();
    var required = ["AdvergeNav", "AdvergeRail", "AdvergeHub", "AdvergeShell"];
    var missing = required.filter(function (name) { return !global[name]; });
    if (missing.length) { reportMissing(missing); return; }
    var shell = new global.AdvergeShell.Shell({
      root: document, getJSON: getJSON, postJSON: postJSON
    });
    global.AdvergeShell.open = function (path, options) { return shell.open(path, options); };
    global.AdvergeShell.select = function (panelId) { return shell.select(panelId); };
    global.AdvergeShell.instance = shell;
    shell.start();
    bindTheme();
    bindLocale();
    bindKeyboard(shell);
    if (global.AdvergePalette && typeof global.AdvergePalette.bind === "function") {
      global.AdvergePalette.bind();
    }

    /* The reference count for the Research hub is fetched by
     * `Shell.loadContext()` (PART 323 §323.7), which owns every hub field. It
     * used to be fetched here as well, and the two writers raced: this one could
     * land after the shell's and replace the whole context with one number. */

    document.querySelectorAll(".pf-rail")
      .forEach(function (rail) { rail.addEventListener("click", function () {}); });
  }

  /* Before first paint: this script is the last one in the body. `boot()` runs
   * later on DOMContentLoaded, so the stored theme is applied twice — once to
   * stop the flash and once to survive a page whose scripts loaded after the
   * document was already interactive. */
  applyStoredTheme();
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
