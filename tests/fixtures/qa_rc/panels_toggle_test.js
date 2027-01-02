/* R-06 regression: the workbench collapse control's label and ARIA state flip
 * with the panel.
 *
 * Browser QA measured: the body collapsed (height 1244 -> 870 px) while the
 * button still read "TOGGLE" and kept `aria-label="Collapse research panel"`.
 *
 *   node tests/fixtures/qa_rc/panels_toggle_test.js <repo root>
 */
const fs = require("fs");
const path = require("path");

const REPO = process.argv[2] || ".";

function makeNode(tag) {
  const node = {
    tagName: String(tag).toUpperCase(),
    children: [],
    attrs: {},
    className: "",
    textContent: "",
    appendChild(child) { this.children.push(child); return child; },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    getAttribute(k) {
      return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null;
    },
    addEventListener() {},
    querySelector(selector) {
      const role = (selector.match(/\[data-role='([a-z-]+)'\]/) || [])[1];
      if (!role) { return null; }
      if (this.attrs["data-role"] === role) { return this; }
      for (const child of this.children) {
        const hit = child.querySelector ? child.querySelector(selector) : null;
        if (hit) { return hit; }
      }
      return null;
    },
    querySelectorAll() { return []; }
  };
  return node;
}

global.window = global;
global.document = {
  readyState: "loading",
  createElement: makeNode,
  getElementById: () => null,
  querySelector: () => null,
  querySelectorAll: () => [],
  addEventListener() {}
};
global.addEventListener = () => {};
global.localStorage = { getItem: () => null, setItem() {} };
global.PeerForgeI18n = {
  t(key) {
    const table = {
      "ui.collapse": "Collapse",
      "ui.expand": "Expand",
      "ui.collapse_hint": "Collapse the panel body; the header and its state badge stay visible",
      "ui.expand_hint": "Expand the panel body"
    };
    return table[key] || key;
  }
};

eval(fs.readFileSync(path.join(REPO, "gui/frontend/panels.js"), "utf8"));
const panels = global.PeerForgePanels;

let pass = 0;
let fail = 0;
function check(label, ok, detail) {
  if (ok) { pass += 1; } else { fail += 1; }
  console.log((ok ? "PASS " : "FAIL ") + label + (detail ? "  " + detail : ""));
}

const root = makeNode("section");
root.setAttribute("aria-label", "Research panel");
root.setAttribute("data-collapsed", "false");
const toggle = makeNode("button");
toggle.setAttribute("data-role", "toggle");
toggle.setAttribute("title",
  "Collapse research panel — The plan, report, evidence and loop state of this investigation.");
toggle.textContent = "Toggle";
root.appendChild(toggle);

panels._setToggleLabel(root, false);
check("expanded panel says Collapse", toggle.textContent === "Collapse", toggle.textContent);
check("expanded ARIA says Collapse", toggle.getAttribute("aria-label") === "Collapse research panel",
  toggle.getAttribute("aria-label"));
check("expanded state is exposed", toggle.getAttribute("aria-expanded") === "true",
  toggle.getAttribute("aria-expanded"));
check("the panel's own explanation survives in the title",
  /The plan, report, evidence/.test(toggle.getAttribute("title") || ""), toggle.getAttribute("title"));

panels._setToggleLabel(root, true);
check("collapsed panel says Expand", toggle.textContent === "Expand", toggle.textContent);
check("collapsed ARIA says Expand", toggle.getAttribute("aria-label") === "Expand research panel",
  toggle.getAttribute("aria-label"));
check("collapsed state is exposed", toggle.getAttribute("aria-expanded") === "false",
  toggle.getAttribute("aria-expanded"));

panels._setToggleLabel(root, false);
check("expanding flips the label back", toggle.textContent === "Collapse" &&
  toggle.getAttribute("aria-label") === "Collapse research panel",
  toggle.getAttribute("aria-label"));
check("the text is a catalogue key, not a one-off word",
  toggle.getAttribute("data-i18n") === "ui.collapse", toggle.getAttribute("data-i18n"));

console.log("SUMMARY: " + pass + "/" + (pass + fail));
process.exit(fail === 0 ? 0 : 1);
