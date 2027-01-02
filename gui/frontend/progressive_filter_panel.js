/* Progressive-filter panel (PART 265 §265.8). L1-L4 flow, counts, cache ratio. */
(function () {
  "use strict";
  const STATES = ["empty", "loading", "error", "active", "completed"];
  function render(el, state) {
    if (!el) { return { ok: false, error: "missing_element" }; }
    if (STATES.indexOf(state.name) === -1) { return { ok: false, error: "unknown_state" }; }
    el.setAttribute("role", "region");
    el.setAttribute("aria-label", "Progressive filter: layers L1 to L4, rejections, cache hits");
    el.setAttribute("tabindex", "0");
    const d = state.data || {};
    el.innerHTML = "<ul><li>layers: " + String((d.layers || []).join(",")) + "</li>"
      + "<li>rejected: " + String(d.rejected || 0) + "</li>"
      + "<li>cache_hit_ratio: " + String(d.cacheHitRatio || 0) + "</li>"
      + "<li>intensity: " + String(d.intensity || "") + "</li></ul>";
    return { ok: true, state: state.name };
  }
  if (typeof module !== "undefined" && module.exports) { module.exports = { render: render, STATES: STATES }; }
  else { window.ProgressiveFilterPanel = { render: render, STATES: STATES }; }
})();
