/* R-13 regression: French count agreement in the status strip.
 *
 * Browser QA measured the French strip printing "fournisseurs: 1 configurés".
 * The strip asked the catalogue for one static word; the catalogue's plural rule
 * now chooses the singular form for a count of one.
 *
 *   node tests/fixtures/qa_rc/providers_plural_test.js <repo root>
 */
const fs = require("fs");
const path = require("path");

const REPO = process.argv[2] || ".";
global.window = global;
global.document = {
  documentElement: { getAttribute: () => null, setAttribute() {} },
  querySelectorAll: () => [],
  addEventListener() {},
  dispatchEvent() {},
  createElement: () => ({ appendChild() {}, setAttribute() {}, style: {} })
};
global.localStorage = { getItem: () => "fr", setItem() {} };

eval(fs.readFileSync(path.join(REPO, "gui/frontend/i18n.js"), "utf8"));
const shellApi = require(require("path").resolve(path.join(REPO, "gui/frontend/shell.js")));

let pass = 0;
let fail = 0;
function check(label, ok, detail) {
  if (ok) { pass += 1; } else { fail += 1; }
  console.log((ok ? "PASS " : "FAIL ") + label + (detail ? "  " + detail : ""));
}

const providerNode = { textContent: "", title: "" };
const shell = new shellApi.Shell({
  root: {
    querySelectorAll() { return []; },
    querySelector(selector) {
      return selector === "#pf-status-providers" ? providerNode : null;
    }
  }
});

shell.paintProviders({ providers_configured: 1 });
check("one provider is singular in French",
  providerNode.textContent === "fournisseurs: 1 configuré", providerNode.textContent);
check("the singular form is not the plural",
  providerNode.textContent.indexOf("configurés") < 0, providerNode.textContent);

shell.paintProviders({ providers_configured: 2 });
check("two providers are plural in French",
  providerNode.textContent === "fournisseurs: 2 configurés", providerNode.textContent);

shell.paintProviders({ providers_configured: 0 });
check("zero providers take the plural in French",
  providerNode.textContent === "fournisseurs: 0 configurés", providerNode.textContent);

console.log("SUMMARY: " + pass + "/" + (pass + fail));
process.exit(fail === 0 ? 0 : 1);
