/* R-03 regression: the stored theme is applied at boot, before the first paint.
 *
 * Browser QA measured: toggling to light wrote `localStorage.pf-theme = light`
 * and reloading came back dark with no `data-theme` on <html>. `nav.js` had
 * `initTheme()` all along; `boot.js` never called it. This harness runs the real
 * nav.js and boot.js against a document shim and records the order of calls.
 *
 *   node tests/fixtures/qa_rc/boot_theme_test.js <repo root>
 */
const fs = require("fs");
const path = require("path");

const REPO = process.argv[2] || ".";

const documentElement = {
  attrs: {},
  getAttribute(name) {
    return Object.prototype.hasOwnProperty.call(this.attrs, name) ? this.attrs[name] : null;
  },
  setAttribute(name, value) { this.attrs[name] = String(value); },
  removeAttribute(name) { delete this.attrs[name]; }
};

const handlers = {};
const document = {
  readyState: "loading",
  documentElement: documentElement,
  body: null,
  addEventListener(name, fn) { (handlers[name] = handlers[name] || []).push(fn); },
  dispatchEvent() {},
  getElementById() { return null; },
  querySelector() { return null; },
  querySelectorAll() { return []; },
  createElement() { return { appendChild() {}, setAttribute() {}, style: {} }; }
};
global.window = global;
global.document = document;
global.location = { pathname: "/research", hash: "", href: "http://127.0.0.1/research" };
const storage = {};
global.localStorage = {
  getItem(key) { return Object.prototype.hasOwnProperty.call(storage, key) ? storage[key] : null; },
  setItem(key, value) { storage[key] = String(value); }
};
global.addEventListener = () => {};
/* The stored preference the QA run left behind. */
storage["pf-theme"] = "light";

let pass = 0;
let fail = 0;
function check(label, ok, detail) {
  if (ok) { pass += 1; } else { fail += 1; }
  console.log((ok ? "PASS " : "FAIL ") + label + (detail ? "  " + detail : ""));
}

const order = [];
global.AdvergeNav = null;
/* `new Function` hides this file's `module`, so nav.js takes its browser
 * branch and publishes on globalThis instead of module.exports. */
new Function(fs.readFileSync(path.join(REPO, "gui/frontend/nav.js"), "utf8"))();
const nav = global.AdvergeNav;
const originalInitTheme = nav.initTheme;
nav.initTheme = function (root) {
  order.push("initTheme");
  return originalInitTheme.call(nav, root);
};
global.AdvergeRail = {};
global.AdvergeHub = {};
global.AdvergeShell = {
  Shell: function Shell() {
    this.start = function () { order.push("shell.start"); return true; };
  }
};

new Function(fs.readFileSync(path.join(REPO, "gui/frontend/boot.js"), "utf8"))();

/* Script evaluation is the moment before first paint: boot.js is the last
 * script in the body. The stored light theme must already be on <html>. */
check("the stored theme is applied at script evaluation",
      documentElement.getAttribute("data-theme") === "light",
      String(documentElement.getAttribute("data-theme")));
check("initTheme runs before the shell is constructed", order.indexOf("initTheme") === 0,
      JSON.stringify(order));

/* DOMContentLoaded: boot() runs, and the theme is re-applied before the first
 * shell render. */
const ready = handlers["DOMContentLoaded"] || [];
check("the page boot is deferred to DOMContentLoaded", ready.length === 1);
ready.forEach((fn) => fn({}));
check("the shell started", order.indexOf("shell.start") >= 0, JSON.stringify(order));
const startAt = order.indexOf("shell.start");
const themeBeforeStart = order.slice(0, startAt).filter((n) => n === "initTheme").length;
check("the theme is re-applied before the shell starts", themeBeforeStart >= 2,
      JSON.stringify(order));
check("the applied theme survives the boot", documentElement.getAttribute("data-theme") === "light",
      String(documentElement.getAttribute("data-theme")));
check("the preference is not rewritten to a different value", storage["pf-theme"] === "light",
      String(storage["pf-theme"]));

console.log("SUMMARY: " + pass + "/" + (pass + fail));
process.exit(fail === 0 ? 0 : 1);
