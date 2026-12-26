/* CLM context panel (PART 267). Timeline, edit hash, retention countdown. */
(function () {
  "use strict";
  const STATES = ["empty", "loading", "error", "active", "completed"];
  function render(el, state) {
    if (!el) { return { ok: false, error: "missing_element" }; }
    if (STATES.indexOf(state.name) === -1) { return { ok: false, error: "unknown_state" }; }
    el.setAttribute("role", "region");
    el.setAttribute("aria-label", "Context lifecycle timeline with edit hash and retention");
    el.setAttribute("tabindex", "0");
    const d = state.data || {};
    el.innerHTML = "<ul><li>hash: " + String(d.hash || "none") + "</li>"
      + "<li>state: " + String(d.lifecycle || "queued") + "</li>"
      + "<li>retention_days_left: " + String(d.retentionDaysLeft || 0) + "</li></ul>";
    return { ok: true, state: state.name };
  }
  if (typeof module !== "undefined" && module.exports) { module.exports = { render: render, STATES: STATES }; }
  else { window.ClmContextPanel = { render: render, STATES: STATES }; }
})();
