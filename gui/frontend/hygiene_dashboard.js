/* Hygiene dashboard (PART 270 W-series + PART 272 informational metric). */
(function () {
  "use strict";
  const STATES = ["empty", "loading", "error", "active", "completed"];
  function render(el, state) {
    if (!el) { return { ok: false, error: "missing_element" }; }
    if (STATES.indexOf(state.name) === -1) { return { ok: false, error: "unknown_state" }; }
    el.setAttribute("role", "region");
    el.setAttribute("aria-label", "Spec hygiene dashboard with informational compliance score");
    el.setAttribute("tabindex", "0");
    const d = state.data || {};
    el.innerHTML = "<ul><li>hygiene: " + String(d.hygiene || "unknown") + "</li>"
      + "<li>ste_score_info_only: " + String(d.steScore || "null") + "</li></ul>";
    return { ok: true, state: state.name };
  }
  if (typeof module !== "undefined" && module.exports) { module.exports = { render: render, STATES: STATES }; }
  else { window.HygieneDashboard = { render: render, STATES: STATES }; }
})();
