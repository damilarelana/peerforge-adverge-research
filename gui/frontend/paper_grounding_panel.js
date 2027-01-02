/* Paper-grounding panel (PART 266 §266.6). Gate A/B, M1-M6, revision badge. */
(function () {
  "use strict";
  const STATES = ["empty", "loading", "error", "active", "completed"];
  function render(el, state) {
    if (!el) { return { ok: false, error: "missing_element" }; }
    if (STATES.indexOf(state.name) === -1) { return { ok: false, error: "unknown_state" }; }
    el.setAttribute("role", "region");
    el.setAttribute("aria-label", "Paper grounding gate A and B with M1 to M6 measures");
    el.setAttribute("tabindex", "0");
    const d = state.data || {};
    el.innerHTML = "<ul><li>gateA: " + String(d.gateA || "unknown") + "</li>"
      + "<li>gateB: " + String(d.gateB || "unknown") + "</li>"
      + "<li>measures: " + String(JSON.stringify(d.measures || {})) + "</li>"
      + "<li>revision: " + String(d.revision || "none") + "</li></ul>";
    return { ok: true, state: state.name };
  }
  if (typeof module !== "undefined" && module.exports) { module.exports = { render: render, STATES: STATES }; }
  else { window.PaperGroundingPanel = { render: render, STATES: STATES }; }
})();
