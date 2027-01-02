/* PeerForge Adverge — the panel-module registry (PART 319 §319.2).
 *
 * The shell owns one mount per panel container and the layout that shows it; a
 * panel *module* owns what renders inside that container. This file is the
 * contract between the two, so a surface can ship a module without the shell
 * knowing its name and without a second mount path.
 *
 * Rules:
 *
 *   1. One module per panel id. A second `register()` for the same id is refused
 *      and reported, because two renderers in one container is the defect this
 *      registry exists to prevent.
 *   2. Mount is idempotent per node: a container is mounted at most once until
 *      it is disposed. Re-selecting a panel must not re-fetch or duplicate.
 *   3. A module that throws renders one error line in its own container and the
 *      shell keeps working. A broken panel never blanks the page.
 *   4. Every mount returns a disposer. `disposeAll()` runs them in reverse
 *      registration order, so listeners and streams close the way they opened.
 *
 * The model half is pure and dependency-free; DOM work is guarded, so this file
 * can be required in Node for tests without a document.
 */
(function (global) {
  "use strict";

  var registry = Object.create(null);
  var order = [];
  var disposers = [];

  function list() {
    return order.slice(0);
  }

  function has(id) {
    return Object.prototype.hasOwnProperty.call(registry, String(id));
  }

  function register(id, mountFn) {
    var key = String(id || "");
    if (!key) { return { ok: false, reason: "empty_id" }; }
    if (typeof mountFn !== "function") { return { ok: false, reason: "not_a_function" }; }
    if (has(key)) { return { ok: false, reason: "already_registered" }; }
    registry[key] = mountFn;
    order.push(key);
    return { ok: true, id: key };
  }

  function markMounted(node, id) {
    if (node && node.dataset) { node.dataset.pfModuleMounted = id; }
  }

  function isMounted(node) {
    return Boolean(node && node.dataset && node.dataset.pfModuleMounted);
  }

  function mount(id, node, context) {
    var key = String(id || "");
    if (!node) { return { mounted: false, reason: "no_container" }; }
    if (!has(key)) { return { mounted: false, reason: "no_module" }; }
    if (isMounted(node)) { return { mounted: false, reason: "already_mounted" }; }
    var dispose = null;
    try {
      dispose = registry[key](node, context || {});
    } catch (error) {
      renderError(node, error);
      markMounted(node, key);
      return { mounted: false, reason: "error", detail: String(error) };
    }
    markMounted(node, key);
    if (typeof dispose === "function") { disposers.push(dispose); }
    return { mounted: true, reason: "mounted" };
  }

  function renderError(node, error) {
    if (!global.document || !node) { return; }
    var document = global.document;
    var line = document.createElement("p");
    line.className = "pf-state";
    line.setAttribute("data-state", "error");
    line.setAttribute("role", "status");
    line.textContent = "error: panel module failed — " + String(error);
    node.appendChild(line);
  }

  /* Mount every registered module whose container is present in `root`.
   * `root` is a Document or an element; the lookup is by `[data-panel]` so the
   * container id and the panel id stay independent. */
  function mountAll(root, context) {
    var results = [];
    if (!root || typeof root.querySelectorAll !== "function") { return results; }
    var nodes = root.querySelectorAll("[data-panel]");
    var byPanel = Object.create(null);
    for (var index = 0; index < nodes.length; index += 1) {
      byPanel[nodes[index].dataset.panel] = nodes[index];
    }
    order.forEach(function (id) {
      if (!byPanel[id]) { return; }
      var result = mount(id, byPanel[id], context);
      result.id = id;
      results.push(result);
    });
    return results;
  }

  function disposeAll() {
    var count = 0;
    while (disposers.length) {
      var dispose = disposers.pop();
      try {
        dispose();
        count += 1;
      } catch (error) {
        void error;
      }
    }
    if (global.document && global.document.querySelectorAll) {
      var nodes = global.document.querySelectorAll("[data-panel]");
      for (var index = 0; index < nodes.length; index += 1) {
        if (nodes[index].dataset) { delete nodes[index].dataset.pfModuleMounted; }
      }
    }
    return count;
  }

  var api = {
    register: register,
    has: has,
    list: list,
    mount: mount,
    mountAll: mountAll,
    isMounted: isMounted,
    disposeAll: disposeAll,
    _reset: function () { registry = Object.create(null); order = []; disposers = []; }
  };

  global.AdvergePanelModules = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
}(typeof window !== "undefined" ? window : globalThis));
