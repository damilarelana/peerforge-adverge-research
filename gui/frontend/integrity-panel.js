// gui/frontend/integrity-panel.js — v9.2 PART 280, PART 337 §337.4, PART 356 §356.4
// Read-only panel. Fetches from /api/v3/integrity/*. No writes to AC engine.
//
// PART 356: this is a registry module, not a self-mounting script.
//
// Before PART 356 this file ended with a `DOMContentLoaded` handler that built
// the panel whether or not the shell had selected it. Two things followed:
// `AdvergePanelModules.mount("integrity", …)` answered `no_module` because
// nothing had registered, so the shell silently skipped the panel; and the
// request ran at page load for a surface nobody was looking at. The panel also
// carried its own `<h4>` title inside a section that already had an `<h2>`, and
// both elements used `.pf-integrity-panel`, which is why this one surface drew a
// box inside a box.
//
// The shell now owns the mount point, the title and the unmount. This module owns
// the rows, the one refresh control and the disposer. The transport the shell
// passes (`getJSON`) is used when present; the page's `fetch` is the fallback for
// a harness or a page whose boot did not supply one.
(function (global) {
    "use strict";

    function element(doc, tag, className, text) {
        var node = doc.createElement(tag);
        if (className) { node.className = className; }
        if (text !== undefined && text !== null) { node.textContent = text; }
        return node;
    }

    function setState(node, state, message) {
        if (!node) { return; }
        node.setAttribute("data-state", state);
        var i18n = global.PeerForgeI18n;
        var word = state;
        if (i18n && typeof i18n.t === "function") {
            var translated = i18n.t("state." + state);
            if (translated && translated !== "state." + state) { word = translated; }
        }
        node.textContent = word + (message ? ": " + message : "");
    }

    class IntegrityPanel {
        constructor(node, context) {
            this.node = node;
            this.context = context || {};
            this.body = node ? node.querySelector('[data-role="body"]') : null;
            this.stateLine = node ? node.querySelector('[data-role="state"]') : null;
            this.button = node ? node.querySelector('[data-role="refresh"]') : null;
            this.error = null;
            this.settled = false;
            this.disposed = false;
            this.state = {
                protocol_conformance: "unknown",
                cdr: 0.0,
                runnable_invalid: false,
                drifts: 0,
                probe_findings: 0,
                prohibited_count: 0,
                control: {},
                pool: {},
                chain: {},
                violations: {}
            };
            this.onReload = this.load.bind(this);
            this.onDeviation = this.load.bind(this);
            this.onDrift = this.load.bind(this);
            if (this.button) { this.button.addEventListener("click", this.onReload); }
            this.subscribe();
            this.render();
            this.load();
        }

        /* A refusal keeps its message: `AdvergeHttp` already attaches the status,
         * the code and the body to the error, so the panel can say what the route
         * said instead of printing the word "error". */
        read() {
            var context = this.context;
            if (typeof context.getJSON === "function") {
                return context.getJSON("/api/v3/integrity/status");
            }
            return fetch("/api/v3/integrity/status").then(function (response) {
                if (!response.ok) {
                    return Promise.reject(new Error("HTTP " + response.status));
                }
                return response.json();
            });
        }

        load() {
            var self = this;
            if (this.disposed) { return Promise.resolve(false); }
            setState(this.stateLine, "loading");
            return this.read().then(function (reply) {
                if (self.disposed) { return false; }
                /* The router wraps every reply as {status, payload}. Reading the
                 * envelope as the state is why this panel used to print zeros
                 * beside a server that had answered with the real counts. */
                var data = (reply && reply.payload) || reply || {};
                self.state = Object.assign(self.state, data);
                self.settled = true;
                self.error = null;
                self.render();
                return true;
            }).catch(function (error) {
                if (self.disposed) { return false; }
                self.settled = false;
                self.error = error;
                self.render();
                return false;
            });
        }

        subscribe() {
            if (!global.addEventListener) { return; }
            global.addEventListener("protocol_deviation_detected", this.onDeviation);
            global.addEventListener("hygiene_drift_detected", this.onDrift);
        }

        render() {
            if (!this.body || !global.document) { return; }
            var doc = global.document;
            var s = this.state;
            this.body.textContent = "";

            var box = element(doc, "div", "pf-integrity-rows");

            var row = function (label, value, className) {
                var line = element(doc, "div", "pf-integrity-row");
                line.appendChild(element(doc, "span", null, label));
                line.appendChild(element(doc, "span", className, value));
                box.appendChild(line);
            };

            row("Protocol:", s.protocol_conformance, "pf-status-" + s.protocol_conformance);
            row("CDR:", Number(s.cdr || 0).toFixed(2) +
                (s.runnable_invalid ? " ⚠️ runnable-invalid" : ""),
                s.cdr > 0 ? "pf-status-fail" : "pf-status-pass");
            row("Hygiene drifts:", String(s.drifts));
            row("Probe findings:", String(s.probe_findings));

            /* PART 413: the four facts that decide whether a run may claim an
             * adversarial verdict. Each prints its reason: "monoculture" alone
             * does not tell an operator what to change. The four rows above keep
             * their positions so a reader who learned this panel still finds
             * them where they were. */
            var pool = s.pool || {};
            var prohibited = Number(s.prohibited_count || 0);
            row("Excluded vendor:", prohibited === 0 ? "none" : String(prohibited),
                prohibited === 0 ? "pf-status-pass" : "pf-status-fail");
            row("Pool independence:",
                String(pool.independent === undefined ? "unknown" : pool.independent) +
                (pool.members ? " of " + String(pool.members) + " members" : "") +
                (pool.verdict && pool.verdict !== "diverse" ? " \u2014 " + pool.verdict : ""),
                pool.verdict === "diverse" ? "pf-status-pass"
                    : (pool.verdict === "prohibited" ? "pf-status-fail" : "pf-status-warn"));
            if (pool.reason) {
                row("Pool reason:", String(pool.reason), "pf-integrity-reason");
            }
            var chain = s.chain || {};
            row("Artifact chain:",
                chain.ok ? "verified (" + String(chain.entries || 0) + ")"
                         : "broken: " + String(chain.reason || chain.broken_at || "unknown"),
                chain.ok ? "pf-status-pass" : "pf-status-fail");
            var violations = s.violations || {};
            row("Violations:", String(violations.total || 0),
                Number(violations.total || 0) === 0 ? "pf-status-pass" : "pf-status-warn");

            /* PART 416: the gate the other rows come from. A server that does
             * not report it renders `unknown` — never a pass, because a pass
             * here means the code that produced the rows above is the code that
             * was sealed. `anchor` is printed beside the count: `worktree` is a
             * weaker anchor than `head`, and the row says which one it used. */
            var control = s.control || {};
            var controlText;
            if (!control.verdict && !control.ok) {
                controlText = "unknown";
            } else if (control.ok) {
                controlText = "sealed (" + String(control.checked || 0) + " files, anchor " +
                    String(control.anchor || "unknown") + ")";
            } else {
                controlText = String(control.verdict || "modified") + ": " +
                    String(control.reason || "not measured");
            }
            row("Trust plane:", controlText,
                control.ok ? "pf-status-pass"
                    : (control.verdict ? "pf-status-fail" : "pf-status-warn"));
            if (!control.ok && control.reason) {
                row("Trust reason:", String(control.reason), "pf-integrity-reason");
            }

            this.body.appendChild(box);

            /* A failed read is stated, not rendered as four zeroes: the four rows
             * above would otherwise be indistinguishable from a clean system. */
            if (this.error) {
                setState(this.stateLine, "error", String(this.error.message || this.error));
            } else if (this.settled) {
                setState(this.stateLine, "ready");
            }
        }

        dispose() {
            if (this.button) { this.button.removeEventListener("click", this.onReload); }
            if (global.removeEventListener) {
                global.removeEventListener("protocol_deviation_detected", this.onDeviation);
                global.removeEventListener("hygiene_drift_detected", this.onDrift);
            }
            this.disposed = true;
            if (this.body) { this.body.textContent = ""; }
        }
    }

    function mount(node, context) {
        var panel = new IntegrityPanel(node, context);
        global.integrityPanel = panel;
        return function () {
            panel.dispose();
            if (global.integrityPanel === panel) { global.integrityPanel = null; }
        };
    }

    global.IntegrityPanel = IntegrityPanel;

    if (global.AdvergePanelModules &&
        typeof global.AdvergePanelModules.register === "function") {
        /* PART 323 §323.6 / PART 356: the shell mounts on selection, with the
         * page's transport. One mount path, one owner. */
        global.AdvergePanelModules.register("integrity", mount);
    } else if (global.document && global.document.addEventListener) {
        /* A page whose boot did not load the registry still renders the panel
         * once, on load: the behaviour this file had before PART 356. */
        global.document.addEventListener("DOMContentLoaded", function () {
            var node = global.document.querySelector('[data-panel="integrity"]');
            if (node) { mount(node, {}); }
        });
    }
})(typeof window !== "undefined" ? window : globalThis);
