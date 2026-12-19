/* Host-integration panel (PART 264 §264.7). Five states; aria + keyboard. */
(function () {
  "use strict";
  const STATES = ["empty", "loading", "error", "active", "completed"];
  function render(el, state) {
    if (!el) { return { ok: false, error: "missing_element" }; }
    if (STATES.indexOf(state.name) === -1) { return { ok: false, error: "unknown_state" }; }
    el.setAttribute("role", "region");
    el.setAttribute("aria-label", "Host integration: direction, capacity, nesting depth, receipt status");
    el.setAttribute("tabindex", "0");
    const d = state.data || {};
    el.innerHTML = "<ul><li>direction: " + String(d.direction || "unknown") + "</li>"
      + "<li>capacity: " + String(d.capacity || 0) + "</li>"
      + "<li>depth: " + String(d.depth || 0) + "</li>"
      + "<li>receipt: " + String(d.receipt || "none") + "</li></ul>";
    return { ok: true, state: state.name };
  }
  if (typeof module !== "undefined" && module.exports) { module.exports = { render: render, STATES: STATES }; }
  else { window.HostIntegrationPanel = { render: render, STATES: STATES }; }
})();
