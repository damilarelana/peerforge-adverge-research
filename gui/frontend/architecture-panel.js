// gui/frontend/architecture-panel.js — v9.2 PART 281, PART 337 §337.4, PART 356 §356.4
// Read-only architecture panel. Fetches from /api/v3/architecture/*.
//
// PART 356: a registry module, not a self-mounting script. See
// `integrity-panel.js` for the full note: the same `DOMContentLoaded` mount, the
// same `no_module` answer from the shell, the same duplicated title and the same
// box-inside-a-box. The shell owns the mount point and the unmount; this module
// owns the rows, the refresh control and the disposer.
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

    class ArchitecturePanel {
        constructor(node, context) {
            this.node = node;
            this.context = context || {};
            this.body = node ? node.querySelector('[data-role="body"]') : null;
            this.stateLine = node ? node.querySelector('[data-role="state"]') : null;
            this.button = node ? node.querySelector('[data-role="refresh"]') : null;
            this.error = null;
            this.settled = false;
            this.disposed = false;
            this.state = { cycles: 0, violations: 0, layers: 0 };
            this.onReload = this.load.bind(this);
            if (this.button) { this.button.addEventListener("click", this.onReload); }
            this.render();
            this.load();
        }

        read() {
            var context = this.context;
            if (typeof context.getJSON === "function") {
                return context.getJSON("/api/v3/architecture/status");
            }
            return fetch("/api/v3/architecture/status").then(function (response) {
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
                // Unwrap the router envelope; otherwise the panel renders its
                // initial zeros beside a payload that carried the real counts.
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

        render() {
            if (!this.body || !global.document) { return; }
            var doc = global.document;
            var s = this.state;
            this.body.textContent = "";

            var box = element(doc, "div", "pf-arch-rows");
            var row = function (label, value, className) {
                var line = element(doc, "div", "pf-arch-row");
                line.appendChild(element(doc, "span", null, label));
                line.appendChild(element(doc, "span", className, value));
                box.appendChild(line);
            };

            row("Cycles:", String(s.cycles),
                s.cycles > 0 ? "pf-status-fail" : "pf-status-pass");
            row("Layer violations:", String(s.violations),
                s.violations > 0 ? "pf-status-fail" : "pf-status-pass");
            row("Declared layers:", String(s.layers));

            this.body.appendChild(box);

            if (this.error) {
                setState(this.stateLine, "error", String(this.error.message || this.error));
            } else if (this.settled) {
                setState(this.stateLine, "ready");
            }
        }

        dispose() {
            if (this.button) { this.button.removeEventListener("click", this.onReload); }
            this.disposed = true;
            if (this.body) { this.body.textContent = ""; }
        }
    }

    function mount(node, context) {
        var panel = new ArchitecturePanel(node, context);
        global.architecturePanel = panel;
        return function () {
            panel.dispose();
            if (global.architecturePanel === panel) { global.architecturePanel = null; }
        };
    }

    global.ArchitecturePanel = ArchitecturePanel;

    if (global.AdvergePanelModules &&
        typeof global.AdvergePanelModules.register === "function") {
        global.AdvergePanelModules.register("architecture", mount);
    } else if (global.document && global.document.addEventListener) {
        global.document.addEventListener("DOMContentLoaded", function () {
            var node = global.document.querySelector('[data-panel="architecture"]');
            if (node) { mount(node, {}); }
        });
    }
})(typeof window !== "undefined" ? window : globalThis);
