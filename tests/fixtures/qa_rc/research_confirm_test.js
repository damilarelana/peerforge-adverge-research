/* R-09 regression: the two destructive research controls confirm before they
 * write, and a declined dialog performs no request.
 *
 * Browser QA measured `POST /api/v3/research/magero/rotate` and
 * `POST /api/v3/research/blind-spots/refuse` firing with zero dialog events.
 *
 *   node tests/fixtures/qa_rc/research_confirm_test.js <repo root>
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
    textContent: "",
    value: "",
    checked: false,
    hidden: false,
    type: "",
    ownerDocument: null,
    appendChild(child) { this.children.push(child); return child; },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) {
      return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null;
    },
    removeAttribute(k) { delete this.attrs[k]; },
    addEventListener(name, fn) { (this.listeners[name] = this.listeners[name] || []).push(fn); },
    dispatch(name, event) {
      (this.listeners[name] || []).forEach((fn) => fn(event || { preventDefault() {} }));
    },
    querySelector(selector) {
      const role = (selector.match(/\[data-role='([a-z-]+)'\]/) || [])[1];
      if (role) {
        if (this.attrs["data-role"] === role) { return this; }
        for (const child of this.children) {
          const hit = child.querySelector ? child.querySelector(selector) : null;
          if (hit) { return hit; }
        }
      }
      return null;
    },
    querySelectorAll() { return []; }
  };
  return node;
}

function findClass(root, className) {
  if (String(root.className || "").split(/\s+/).indexOf(className) >= 0) { return root; }
  for (const child of root.children) {
    const hit = findClass(child, className);
    if (hit) { return hit; }
  }
  return null;
}

global.window = global;
global.document = {
  createElement: makeNode,
  createTextNode: (text) => ({ textContent: text, children: [] }),
  querySelector: () => null,
  querySelectorAll: () => [],
  addEventListener() {},
  dispatchEvent() {}
};
global.localStorage = { getItem: () => null, setItem() {} };
let asked = null;
let answer = false;
global.PF = {
  dialog: {
    confirm(options) {
      asked = String(options && options.body || "");
      return Promise.resolve(answer);
    }
  }
};

const calls = [];
function response(body) {
  return Promise.resolve({ ok: true, json: () => Promise.resolve(body || {}) });
}
global.fetch = (url) => {
  calls.push(String(url));
  return response({ payload: { facts: null } });
};

eval(fs.readFileSync(path.join(REPO, "gui/frontend/i18n.js"), "utf8"));
eval(fs.readFileSync(path.join(REPO, "gui/frontend/research-panel.js"), "utf8"));
const panel = global.AdvergeResearchPanel;

let pass = 0;
let fail = 0;
function check(label, ok, detail) {
  if (ok) { pass += 1; } else { fail += 1; }
  console.log((ok ? "PASS " : "FAIL ") + label + (detail ? "  " + detail : ""));
}

const root = makeNode("section");
root.setAttribute("aria-label", "Research panel");
const body = makeNode("div");
body.setAttribute("data-role", "body");
root.appendChild(body);

function render() {
  calls.length = 0;
  panel.render(root, { items: [{
    phase: "completed", session: "t1", round: 3, records: 10,
    blind_spots: { regions: [], refuse: false },
    magero: { phase: "blind", sessions_since_rotate: 3, cycle_length: 10 }
  }] });
}

const flush = async () => { for (let i = 0; i < 8; i += 1) { await Promise.resolve(); } };

(async function run() {
  render();
  await flush();
  const rotate = findClass(root, "pf-research-rotate");
  const box = findClass(root, "pf-research-refuse-box");
  check("both destructive controls render", Boolean(rotate) && Boolean(box));

  calls.length = 0;
  asked = null;
  answer = false;
  rotate.dispatch("click");
  await flush();
  check("Rotate cycle asks before writing", asked !== null && /Rotate the Magero cycle/.test(asked),
    String(asked));
  check("a declined Rotate cycle sends no request",
    calls.filter((u) => u.indexOf("/magero/rotate") >= 0).length === 0, JSON.stringify(calls));

  calls.length = 0;
  asked = null;
  answer = true;
  rotate.dispatch("click");
  await flush();
  check("an accepted Rotate cycle posts once",
    calls.filter((u) => u.indexOf("/magero/rotate") >= 0).length === 1, JSON.stringify(calls));

  render();
  await flush();
  const box2 = findClass(root, "pf-research-refuse-box");
  calls.length = 0;
  asked = null;
  box2.checked = true;
  answer = false;
  await Promise.resolve();
  box2.dispatch("change");
  await flush();
  check("the refusal checkbox asks before writing", asked !== null &&
    /Refuse on a high-confidence blind spot/.test(asked), String(asked));
  check("a declined checkbox performs no request",
    calls.filter((u) => u.indexOf("/blind-spots/refuse") >= 0).length === 0, JSON.stringify(calls));
  check("a declined checkbox reverts to the rendered state", box2.checked === false,
    String(box2.checked));

  calls.length = 0;
  box2.checked = true;
  answer = true;
  box2.dispatch("change");
  await flush();
  check("an accepted checkbox posts once",
    calls.filter((u) => u.indexOf("/blind-spots/refuse") >= 0).length === 1, JSON.stringify(calls));

  console.log("SUMMARY: " + pass + "/" + (pass + fail));
  process.exit(fail === 0 ? 0 : 1);
})().catch((err) => {
  console.error("HARNESS ERROR: " + (err && err.stack ? err.stack : err));
  console.log("SUMMARY: " + pass + "/" + (pass + fail + 1));
  process.exit(1);
});
