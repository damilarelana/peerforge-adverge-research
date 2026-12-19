/* PeerForge Adverge — command palette (PART 337 §337.3).
 *
 * The header has carried a `Ctrl K` button since PART 316 and `nav.js` has
 * returned `command-palette` for the same chord since PART 313, but no module
 * ever opened anything: the button was a control with no listener and the
 * shortcut was a string nobody read. This file is the missing half.
 *
 * The index is built from the same two models the rail and hub use
 * (`AdvergeNav` and `AdvergeRail`), so there is no second list of panels to
 * drift. A destination opens its hub; a panel opens its destination and then
 * selects the surface, which is the same path a rail link takes.
 *
 * The model half is pure and dependency-free. DOM work is guarded, so Node can
 * require this file and test `entries()` / `filter()` without a document.
 */
(function (global) {
  "use strict";

  /* A consumer is rendered in the status strip, not opened as a surface. The
   * rail already excludes it; the palette must not offer a destination it
   * cannot reach. */
  function entries(nav, rail) {
    var out = [];
    if (!nav) { return out; }
    (nav.DESTINATIONS || []).forEach(function (destination) {
      out.push({
        kind: "destination",
        id: destination.id,
        label: destination.label,
        hint: destination.description || "",
        destination: destination.id,
        path: destination.path
      });
    });
    var order = nav.RAIL_ORDER || {};
    Object.keys(order).forEach(function (destinationId) {
      (order[destinationId] || []).forEach(function (panelId) {
        if (rail && typeof rail.isConsumer === "function" && rail.isConsumer(panelId)) {
          return;
        }
        out.push({
          kind: "panel",
          id: panelId,
          label: rail && typeof rail.labelFor === "function"
            ? rail.labelFor(panelId) : panelId,
          hint: rail && typeof rail.hintFor === "function"
            ? rail.hintFor(panelId) : "",
          destination: destinationId,
          path: "/" + destinationId + "#" + panelId
        });
      });
    });
    return out;
  }

  function filter(list, query) {
    var needle = String(query || "").trim().toLowerCase();
    if (!needle) { return list.slice(0); }
    return list.filter(function (item) {
      return String(item.label || "").toLowerCase().indexOf(needle) !== -1 ||
             String(item.id || "").toLowerCase().indexOf(needle) !== -1 ||
             String(item.destination || "").toLowerCase().indexOf(needle) !== -1 ||
             String(item.hint || "").toLowerCase().indexOf(needle) !== -1;
    });
  }

  var DOM_ID = "pf-palette";

  function Palette(options) {
    var opts = options || {};
    this.items = opts.items || [];
    this.onChoose = typeof opts.onChoose === "function" ? opts.onChoose : function () {};
    this.root = null;
    this.input = null;
    this.list = null;
    this.empty = null;
    this.active = 0;
    this.filtered = [];
  }

  Palette.prototype.build = function () {
    if (this.root || !global.document) { return false; }
    var document = global.document;
    var overlay = document.createElement("div");
    overlay.id = DOM_ID;
    overlay.className = "pf-palette-overlay";
    overlay.hidden = true;

    var dialog = document.createElement("div");
    dialog.className = "pf-palette";
    dialog.setAttribute("role", "dialog");
    dialog.setAttribute("aria-modal", "true");
    dialog.setAttribute("aria-label", "Command palette");

    var input = document.createElement("input");
    input.type = "search";
    input.className = "pf-palette-input";
    input.placeholder = "Jump to a destination or panel…";
    input.title = "Search — type part of a destination or panel name; arrows move, Enter opens, Escape closes";
    input.setAttribute("aria-label", "Search destinations and panels");
    input.setAttribute("autocomplete", "off");
    dialog.appendChild(input);

    var list = document.createElement("ul");
    list.className = "pf-palette-list";
    list.setAttribute("role", "listbox");
    list.setAttribute("aria-label", "Matches");
    dialog.appendChild(list);

    var empty = document.createElement("p");
    empty.className = "pf-palette-empty";
    empty.hidden = true;
    empty.textContent = "No destination or panel matches that. Try a shorter word.";
    dialog.appendChild(empty);

    var foot = document.createElement("p");
    foot.className = "pf-palette-foot";
    foot.textContent = "Enter opens the highlighted item · Arrow keys move · Escape closes";
    dialog.appendChild(foot);

    overlay.appendChild(dialog);
    document.body.appendChild(overlay);

    var self = this;
    overlay.addEventListener("click", function (event) {
      if (event.target === overlay) { self.close(); }
    });
    input.addEventListener("input", function () { self.render(); });
    input.addEventListener("keydown", function (event) { self.onKey(event); });

    this.root = overlay;
    this.input = input;
    this.list = list;
    this.empty = empty;
    return true;
  };

  /* `build()` answers "is a document available", not "did I just create the
   * overlay". Returning `false` when the root already exists made `open()` bail
   * on the second call: close() only hid the overlay, and every later open()
   * stopped at the early return, so the palette worked exactly once per page
   * load (measured in Chromium, 2026-11-20). A built palette is ready, not a
   * failure. */
  Palette.prototype.open = function () {
    if (!this.root) { this.build(); }
    if (!this.root) { return false; }
    if (this.root.hidden === false) {
      if (this.input && this.input.focus) { this.input.focus(); }
      return true;
    }
    this.root.hidden = false;
    if (this.input) {
      this.input.value = "";
      this.render();
      if (this.input.focus) { this.input.focus(); }
    }
    return true;
  };

  Palette.prototype.close = function () {
    if (!this.root) { return false; }
    this.root.hidden = true;
    return true;
  };

  Palette.prototype.isOpen = function () {
    return Boolean(this.root && this.root.hidden === false);
  };

  Palette.prototype.toggle = function () {
    return this.isOpen() ? this.close() : this.open();
  };

  Palette.prototype.render = function () {
    if (!this.list) { return false; }
    var document = global.document;
    var self = this;
    this.filtered = filter(this.items, this.input ? this.input.value : "");
    if (this.active >= this.filtered.length) { this.active = 0; }
    while (this.list.firstChild) { this.list.removeChild(this.list.firstChild); }
    this.filtered.forEach(function (item, index) {
      var row = document.createElement("li");
      row.className = "pf-palette-item" + (index === self.active ? " pf-palette-active" : "");
      row.setAttribute("role", "option");
      row.setAttribute("aria-selected", index === self.active ? "true" : "false");
      row.dataset.destination = item.destination;
      row.title = item.label + " — " + item.hint + " (open with Enter)";
      var label = document.createElement("span");
      label.className = "pf-palette-label";
      label.textContent = item.label;
      row.appendChild(label);
      var where = document.createElement("span");
      where.className = "pf-palette-where";
      where.textContent = item.kind === "destination" ? "destination" : item.destination;
      row.appendChild(where);
      row.addEventListener("mousedown", function (event) {
        /* mousedown, not click: the input keeps focus and the overlay does not
         * close on blur before the choice lands. */
        if (event && event.preventDefault) { event.preventDefault(); }
        self.choose(item);
      });
      self.list.appendChild(row);
    });
    if (this.empty) { this.empty.hidden = this.filtered.length !== 0; }
    return true;
  };

  Palette.prototype.move = function (delta) {
    if (!this.filtered.length) { return; }
    this.active = (this.active + delta + this.filtered.length) % this.filtered.length;
    this.render();
    var rows = this.list ? this.list.children : [];
    var active = rows[this.active];
    if (active && active.scrollIntoView) {
      active.scrollIntoView({ block: "nearest" });
    }
  };

  Palette.prototype.onKey = function (event) {
    if (!event || !event.key) { return; }
    if (event.key === "ArrowDown") {
      event.preventDefault();
      this.move(1);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      this.move(-1);
    } else if (event.key === "Enter") {
      event.preventDefault();
      if (this.filtered[this.active]) { this.choose(this.filtered[this.active]); }
    } else if (event.key === "Escape") {
      event.preventDefault();
      this.close();
    }
  };

  Palette.prototype.choose = function (item) {
    if (!item) { return false; }
    this.close();
    this.onChoose(item);
    return true;
  };

  /* The page's one palette. `bind()` is idempotent: boot may call it, and the
   * module also binds itself on DOMContentLoaded, so a page that forgets the
   * call still has a working button. */
  var instance = null;
  var bound = false;

  function chooseItem(item) {
    var shell = global.AdvergeShell;
    var nav = global.AdvergeNav;
    if (!item) { return false; }
    if (!shell || typeof shell.open !== "function") { return false; }
    if (item.kind === "destination") {
      return shell.open(item.path);
    }
    var destination = nav && nav.PANEL_TO_DESTINATION
      ? nav.PANEL_TO_DESTINATION[item.id] : item.destination;
    shell.open("/" + destination);
    /* Set the hash rather than calling select directly: the shell already
     * treats `hashchange` as the one selection path, and the URL keeps the
     * surface addressable after the palette closes. */
    if (global.location) {
      global.location.hash = item.id;
      return true;
    }
    return typeof shell.select === "function" ? shell.select(item.id) : true;
  }

  function build() {
    if (instance) { return instance; }
    instance = new Palette({
      items: entries(global.AdvergeNav, global.AdvergeRail),
      onChoose: chooseItem
    });
    return instance;
  }

  function bind() {
    if (bound || !global.document) { return false; }
    bound = true;
    var button = global.document.getElementById("pf-command");
    if (button) {
      button.addEventListener("click", function () { build().toggle(); });
    }
    global.document.addEventListener("keydown", function (event) {
      if (!event || !event.key) { return; }
      var chord = (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k";
      if (chord) {
        event.preventDefault();
        build().toggle();
        return;
      }
      if (event.key === "Escape" && instance && instance.isOpen()) {
        event.preventDefault();
        instance.close();
      }
    });
    return true;
  }

  function open() { return build().open(); }
  function close() { return instance ? instance.close() : false; }
  function toggle() { return build().toggle(); }

  var api = {
    entries: entries,
    filter: filter,
    Palette: Palette,
    build: build,
    bind: bind,
    open: open,
    close: close,
    toggle: toggle,
    isOpen: function () { return Boolean(instance && instance.isOpen()); }
  };

  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
  global.AdvergePalette = api;
  if (global.document) {
    if (global.document.readyState === "loading") {
      global.document.addEventListener("DOMContentLoaded", bind);
    } else {
      bind();
    }
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
