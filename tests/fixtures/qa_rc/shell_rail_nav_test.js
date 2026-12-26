/* R-07 regression: choosing an unbuilt rail item from a drill-down route must
 * stay an in-page navigation.
 *
 * Browser QA measured: on `/research/sources`, clicking a "Declared, not in this
 * build" item let the anchor load `/research#ingest` as a new document. The
 * reload rebuilt the rail with the unbuilt disclosure closed, so the next four
 * declared items were hidden behind a collapsed group. The shell's click
 * handler returned early because the destination id matched, without noticing
 * the page was on a different path.
 *
 *   node tests/fixtures/qa_rc/shell_rail_nav_test.js <repo root>
 */
const fs = require("fs");
const path = require("path");

const REPO = process.argv[2] || ".";
global.window = global;

const shellApi = require(require("path").resolve(path.join(REPO, "gui/frontend/shell.js")));

let pass = 0;
let fail = 0;
function check(label, ok, detail) {
  if (ok) { pass += 1; } else { fail += 1; }
  console.log((ok ? "PASS " : "FAIL ") + label + (detail ? "  " + detail : ""));
}

function anchorFor(href) {
  return {
    href: "http://127.0.0.1:8613" + href,
    target: "_self",
    getAttribute(name) { return name === "href" ? href : null; },
    closest() { return this; }
  };
}

function runClick(shell, locationPath, href) {
  const opened = [];
  let prevented = false;
  global.location = {
    pathname: locationPath,
    href: "http://127.0.0.1:8613" + locationPath,
    origin: "http://127.0.0.1:8613",
    hash: ""
  };
  global.AdvergeNav = {
    PANEL_TO_DESTINATION: {},
    destinationFor(p) {
      if (p === "/research" || p === "/research/sources") {
        return { id: "research", path: "/research" };
      }
      if (p === "/settings") {
        return { id: "settings", path: "/settings" };
      }
      return null;
    }
  };
  shell.destination = "research";
  shell.drilldown = locationPath === "/research/sources" ? "sources" : null;
  shell.open = function (target, options) { opened.push({ path: target, options }); return true; };
  shell.handleClick({
    target: anchorFor(href),
    preventDefault() { prevented = true; }
  });
  return { opened, prevented, location: global.location };
}

const shell = new shellApi.Shell({ root: { querySelectorAll() { return []; } } });

let result = runClick(shell, "/research/sources", "/research#ingest");
check("a rail item chosen on a drill-down route does not reload the page",
      result.prevented === true, JSON.stringify(result.prevented));
check("it navigates in-page to the destination path",
      result.opened.length === 1 && result.opened[0].path === "/research",
      JSON.stringify(result.opened));
check("the drilled-through destination is reset before the hash selects the surface",
      Boolean(result.opened[0] && result.opened[0].options &&
              result.opened[0].options.reset === true),
      JSON.stringify(result.opened[0] && result.opened[0].options));
check("the URL keeps the chosen rail item's hash", result.location.hash === "ingest",
      JSON.stringify(result.location.hash));

result = runClick(shell, "/research", "/research#ingest");
check("on the destination itself the browser owns the hash navigation",
      result.prevented === false, JSON.stringify(result.prevented));
check("no in-page destination reset is needed on the destination path",
      result.opened.length === 0, JSON.stringify(result.opened));

result = runClick(shell, "/research", "/settings#agents");
check("a cross-destination settings section link keeps its hash",
      result.location.hash === "agents", JSON.stringify(result.location.hash));
check("the cross-destination link opens settings without discarding its section",
      result.opened.length === 1 && result.opened[0].path === "/settings" &&
      result.opened[0].options && result.opened[0].options.reset === false,
      JSON.stringify(result.opened));

console.log("SUMMARY: " + pass + "/" + (pass + fail));
process.exit(fail === 0 ? 0 : 1);
