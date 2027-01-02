/* R-02 regression: the command palette must open on every use.
 *
 * Browser QA measured: first click opened the overlay, Escape/click-outside
 * closed it, and every later click (button or Ctrl+K) did nothing. The cause was
 * `open()` calling `build()`, which returned false once the root existed, so the
 * early return fired before `hidden = false`.
 *
 *   node tests/fixtures/qa_rc/palette_reopen_test.js <repo root>
 */
const fs = require("fs");
const path = require("path");

const REPO = process.argv[2] || ".";

function makeNode(tag) {
  const node = {
    tagName: String(tag).toUpperCase(),
    children: [],
    attrs: {},
    listeners: {},
    className: "",
    hidden: false,
    value: "",
    dataset: {},
    ownerDocument: null,
    get firstChild() { return this.children.length ? this.children[0] : null; },
    appendChild(child) { this.children.push(child); child.parent = this; return child; },
    removeChild(child) {
      const at = this.children.indexOf(child);
      if (at >= 0) { this.children.splice(at, 1); }
      return child;
    },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) {
      return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null;
    },
    removeAttribute(k) { delete this.attrs[k]; },
    addEventListener(name, fn) { (this.listeners[name] = this.listeners[name] || []).push(fn); },
    dispatch(name, event) {
      (this.listeners[name] || []).forEach((fn) => fn(event || { preventDefault() {} }));
    },
    focus() { this.focused = true; },
    scrollIntoView() {},
    querySelector() { return null; },
    querySelectorAll() { return []; }
  };
  return node;
}

const document = {
  readyState: "loading",
  body: makeNode("body"),
  createElement: (tag) => { const n = makeNode(tag); n.ownerDocument = document; return n; },
  addEventListener() {},
  getElementById() { return null; },
  querySelector() { return null; },
  querySelectorAll() { return []; }
};
document.body.ownerDocument = document;
global.window = global;
global.document = document;
global.addEventListener = () => {};

eval(fs.readFileSync(path.join(REPO, "gui/frontend/palette.js"), "utf8"));

const palette = global.AdvergePalette;
let pass = 0;
let fail = 0;
function check(label, ok, detail) {
  if (ok) { pass += 1; } else { fail += 1; }
  console.log((ok ? "PASS " : "FAIL ") + label + (detail ? "  " + detail : ""));
}

check("the module exposes open/close", typeof palette.open === "function" &&
      typeof palette.close === "function");
check("the first open succeeds", palette.open() === true);
check("the first open shows the overlay", palette.isOpen() === true);
check("close hides the overlay", palette.close() === true && palette.isOpen() === false);
check("the second open succeeds (the R-02 defect)", palette.open() === true,
      "open() returned false after the overlay already existed");
check("the second open shows the overlay again", palette.isOpen() === true);
check("opening again while open is idempotent", palette.open() === true &&
      palette.isOpen() === true);
palette.close();
check("a third open succeeds after two close/open cycles", palette.open() === true &&
      palette.isOpen() === true);
const overlay = document.body.children.filter((n) => n.id === "pf-palette")[0];
check("only one overlay is ever built", document.body.children.length === 1,
      String(document.body.children.length));
check("the overlay is visible after reopening", Boolean(overlay) && overlay.hidden === false);

console.log("SUMMARY: " + pass + "/" + (pass + fail));
process.exit(fail === 0 ? 0 : 1);
