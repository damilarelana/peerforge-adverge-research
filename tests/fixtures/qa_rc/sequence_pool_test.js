/* R-08 regression: with no agents.yaml the sequential strip must show the
 * matrix's pool with every entry marked unavailable for the real reason, not
 * claim "the active pool has no schedulable harness" while the matrix lists
 * harnesses.
 *
 *   node tests/fixtures/qa_rc/sequence_pool_test.js <repo root>
 */
const fs = require("fs");
const path = require("path");

const REPO = process.argv[2] || ".";
global.window = global;
global.document = {
  readyState: "loading",
  addEventListener() {},
  dispatchEvent() {},
  createElement: () => ({ appendChild() {}, setAttribute() {}, style: {} }),
  querySelector: () => null,
  querySelectorAll: () => []
};
global.localStorage = { getItem: () => null, setItem() {} };

eval(fs.readFileSync(path.join(REPO, "gui/frontend/i18n.js"), "utf8"));
eval(fs.readFileSync(path.join(REPO, "gui/frontend/ask-composer.js"), "utf8"));
const composer = global.AdvergeAskComposer;

let pass = 0;
let fail = 0;
function check(label, ok, detail) {
  if (ok) { pass += 1; } else { fail += 1; }
  console.log((ok ? "PASS " : "FAIL ") + label + (detail ? "  " + detail : ""));
}

const pool = ["opencode", "prime-agent"];

let decision = composer._poolDecision(pool, { exists: false, entries: [] });
check("an empty agents.yaml accepts nothing", decision.accepted.length === 0,
  JSON.stringify(decision.accepted));
check("the matrix pool is still offered", Object.keys(decision.unavailable).length === 2,
  JSON.stringify(Object.keys(decision.unavailable)));
check("the real reason names the missing file",
  /agents\.yaml is missing/.test(decision.unavailable["opencode"]),
  decision.unavailable["opencode"]);
check("both entries carry the same recorded reason",
  decision.unavailable["opencode"] === decision.unavailable["prime-agent"],
  JSON.stringify(decision.unavailable));

decision = composer._poolDecision(pool, { exists: true, entries: [] });
check("an empty agents.yaml file is a different fact from a missing one",
  /declares no harnesses/.test(decision.unavailable["opencode"]),
  decision.unavailable["opencode"]);

decision = composer._poolDecision(pool, {
  exists: true,
  entries: [{ harness: "opencode", available: true }]
});
check("the intersection is still the pool bound to declared commands",
  JSON.stringify(decision.accepted) === '["opencode"]',
  JSON.stringify(decision.accepted));
check("a runnable pool carries no unavailable reasons",
  Object.keys(decision.unavailable).length === 0,
  JSON.stringify(decision.unavailable));

decision = composer._poolDecision(pool, {
  exists: true,
  entries: [{ harness: "opencode", available: false, unavailable_reason: "command missing" }]
});
check("a declared-but-unavailable command keeps its own reason",
  /command missing/.test(decision.unavailable["opencode"]),
  decision.unavailable["opencode"]);

console.log("SUMMARY: " + pass + "/" + (pass + fail));
process.exit(fail === 0 ? 0 : 1);
