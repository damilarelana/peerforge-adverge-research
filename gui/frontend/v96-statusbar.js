/* v9.6 union status bar + PART 333 cost cell (PART 337 §337.4).
 *
 * Every reader here used to treat the router envelope as the payload, so a
 * route that answered with real counts still produced a badge of zeroes, and
 * the strip it appended to was looked up by an id the shipped page does not
 * carry. Both are fixed here; the badges themselves are unchanged.
 */
(function () {
  function unwrap(data) {
    return (data && data.payload) || data || {};
  }

  /* Read the key, fall back to the literal this module already rendered. */
  function t(key, fallback) {
    var i18n = (typeof window !== "undefined" && window.PeerForgeI18n) ||
               (typeof globalThis !== "undefined" && globalThis.PeerForgeI18n);
    if (!i18n || typeof i18n.t !== "function") { return fallback; }
    var value = i18n.t(key);
    return value === key ? fallback : value;
  }

  function bar() {
    return document.getElementById("pf-statusbar") ||
           document.querySelector(".pf-statusbar") ||
           document.body;
  }

  /* Diagnostics live behind one disclosure. Lessons, benchmark, cost, grader
   * and offload are operator facts, not the everyday status of the screen;
   * printed inline they crowded the four facts that answer "is it running,
   * on what, and where am I". The facts stay one click away. */
  function diagHost() {
    let host = document.getElementById("pf-status-diag");
    if (!host) {
      host = document.createElement("details");
      host.id = "pf-status-diag";
      host.className = "pf-status-diag";
      const summary = document.createElement("summary");
      summary.textContent = t("status.diagnostics", "Diagnostics");
      host.appendChild(summary);
      bar().appendChild(host);
    }
    return host;
  }

  function badge(id, label) {
    let el = document.getElementById(id);
    if (!el) {
      el = document.createElement("span");
      el.id = id;
      el.className = "pf-badge";
      diagHost().appendChild(el);
    }
    el.textContent = label;
    return el;
  }

  /* The badges are composed from a payload that arrives once; a locale change
   * re-renders them from the payloads this module last saw. */
  var last = {};

  function rerender() {
    if (last.calibration) { renderCalibration(last.calibration); }
    if (last.lessons) { renderLessons(last.lessons); }
    if (last.grader) { renderGrader(last.grader); }
  }

  if (typeof document !== "undefined" && document.addEventListener) {
    document.addEventListener("pf:locale", rerender);
  }

  function renderCalibration(data) {
    last.calibration = data;
    const d = unwrap(data);
    badge("pf-calibration-badge",
          t("status.benchmark", "Benchmark") + `: ${d.stale_count || 0} ` +
          t("status.stale", "stale") + `, ${d.noise_count || 0} ` + t("status.noise", "noise"));
  }

  function renderLessons(data) {
    last.lessons = data;
    const d = unwrap(data);
    const count = d.injected !== undefined ? d.injected : (d.ledger_size || 0);
    badge("pf-lessons-badge", t("status.lessons", "Lessons") + `: ${count} ` +
          t("status.injected", "injected"));
  }

  function renderGrader(data) {
    last.grader = data;
    const d = unwrap(data);
    badge("pf-grader-badge", t("status.grader", "Grader") + `: ${d.status || t("status.idle", "idle")}`);
  }

  function renderOffload(data) {
    const d = unwrap(data);
    badge("pf-offload-badge", `Offload: ${d.blobs || 0} blobs`);
  }

  /* PART 333 §333.4: the cost of the last run, in the strip. "Not measured" and
   * "no declared rate" are printed as facts; a run with no accounting never
   * shows $0. */
  function renderCost(payload) {
    const p = unwrap(payload);
    const run = p.last_run;
    let text = "Cost: not measured";
    if (run && run.usage) {
      text = (run.usage.cost_usd === null || run.usage.cost_usd === undefined)
        ? "Cost: no declared rate"
        : `Cost: $${Number(run.usage.cost_usd).toFixed(4)}`;
    } else if (Array.isArray(p.unreadable) && p.unreadable.length) {
      text = `Cost: unreadable (${p.unreadable.length})`;
    }
    return badge("pf-cost-badge", text);
  }

  window.addEventListener("calibration_update", (e) => renderCalibration(e.detail || {}));
  window.addEventListener("lesson_injected", (e) => renderLessons(e.detail || {}));
  window.addEventListener("grader_validated", (e) => renderGrader(e.detail || {}));
  window.addEventListener("harness_opt_update", (e) => renderOffload(e.detail || {}));
  document.addEventListener("DOMContentLoaded", () => {
    fetch("/api/v3/calibration/report").then((r) => r.json()).then(renderCalibration).catch(() => {});
    fetch("/api/v3/lessons/stats").then((r) => r.json()).then(renderLessons).catch(() => {});
    fetch("/api/v3/runs/status").then((r) => r.json()).then(renderCost)
      .catch(() => badge("pf-cost-badge", "Cost: unavailable"));
  });
})();
