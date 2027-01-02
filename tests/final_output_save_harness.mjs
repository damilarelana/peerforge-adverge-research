#!/usr/bin/env node
/* The final-output modal's save session, driven with a DOM shim.
 *
 *   node tests/final_output_save_harness.mjs [repo root]
 *
 * The shipped research-workbench.js is evaluated in a sandbox without a
 * document (so its DOM init does not run), then its test seam calls the same
 * save helpers the modal buttons call. Asserts:
 *   - the first native save asks the window for a folder;
 *   - later header, diagram and "Save as…" saves reuse or replace that folder;
 *   - closing the dialog forgets it, so the next opening asks again;
 *   - a browser directory picker follows the same one-ask-per-session rule.
 */
import { readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(process.argv[2] || join(HERE, ".."));
const MODULE = join(ROOT, "gui", "frontend", "research-workbench.js");

let failures = 0;
function check(label, ok, detail) {
  if (!ok) {
    failures += 1;
    console.error("FAIL " + label + (detail ? " — " + detail : ""));
  } else {
    console.log("PASS " + label);
  }
}

function fakeNode(tag) {
  return {
    tagName: String(tag).toUpperCase(),
    children: [],
    attrs: {},
    className: "",
    hidden: false,
    textContent: "",
    classList: { toggle() {}, add() {}, remove() {} },
    appendChild(child) { this.children.push(child); child.parentNode = this; return child; },
    removeChild(child) { this.children = this.children.filter((row) => row !== child); return child; },
    setAttribute(name, value) { this.attrs[name] = value; },
    getAttribute(name) { return this.attrs[name] === undefined ? null : this.attrs[name]; },
    addEventListener() {},
    removeEventListener() {},
    querySelector() { return null; },
    querySelectorAll() { return []; },
    focus() {},
    getBoundingClientRect() { return { left: 20, top: 20, bottom: 40 }; }
  };
}

const sandbox = {
  console, setTimeout, clearTimeout, Date, JSON, Math, Object, Array, String,
  Number, Boolean, RegExp, Promise, isFinite,
  encodeURIComponent, decodeURIComponent, unescape, TextEncoder,
  Uint8Array, ArrayBuffer, Blob: globalThis.Blob, URL: globalThis.URL,
  btoa: globalThis.btoa, atob: globalThis.atob,
  global: null
};
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(readFileSync(MODULE, "utf8"), sandbox, { filename: MODULE });
const W = sandbox.AdvergeResearchWorkbench;
if (!W || !W._save) { throw new Error("research-workbench.js did not publish the save seam"); }

sandbox.document = {
  body: fakeNode("body"),
  readyState: "complete",
  createElement(tag) { return fakeNode(tag); },
  addEventListener() {},
  removeEventListener() {},
  querySelector() { return null; },
  querySelectorAll() { return []; }
};
const status = fakeNode("p");
const dialog = fakeNode("div");
dialog.querySelector = function (selector) {
  if (selector === "[data-role='final-save-status']") { return status; }
  return null;
};

const nativeCalls = [];
let nativeFolder = "/home/lana/Documents";
sandbox.__TAURI_INTERNALS__ = {
  invoke(command, args) {
    nativeCalls.push({ command, args: args || {} });
    if (command === "pf_choose_save_dir") { return Promise.resolve(nativeFolder); }
    if (command === "pf_save_file") {
      return Promise.resolve(String(args.dir).replace(/\/+$/, "") + "/" + args.name);
    }
    return Promise.resolve();
  }
};
const chooseCalls = () => nativeCalls.filter((row) => row.command === "pf_choose_save_dir").length;
const saveCalls = () => nativeCalls.filter((row) => row.command === "pf_save_file");

/* ---- native window session ------------------------------------------------ */
await W._save.saveFinal("md", { question: "Q" }, null, "# Q", dialog);
check("first native save asks for a folder", chooseCalls() === 1, String(chooseCalls()));
check("first native save writes one file", saveCalls().length === 1, String(saveCalls().length));
const firstSave = saveCalls()[0].args;
check("native save targets the chosen folder", firstSave.dir === "/home/lana/Documents", firstSave.dir);
check("native save keeps the requested name", firstSave.name === "final-output.md", firstSave.name);
check("native save carries the exact bytes",
  Buffer.from(firstSave.dataB64, "base64").toString("utf8") === "# Q",
  Buffer.from(firstSave.dataB64, "base64").toString("utf8"));
check("status names the saved path",
  status.textContent === "Saved to /home/lana/Documents/final-output.md", status.textContent);

await W._save.saveFinal("md", { question: "Q" }, null, "# Q", dialog);
check("second save reuses the session folder", chooseCalls() === 1, String(chooseCalls()));
check("second save wrote another file", saveCalls().length === 2, String(saveCalls().length));

await W._save.saveDiagram({ id: "pipeline", svg: "<svg/>" }, { querySelector() { return null; } }, false);
check("inline diagram save reuses the session folder", chooseCalls() === 1, String(chooseCalls()));
check("inline diagram save keeps its own file name",
  saveCalls()[2].args.name === "pipeline.svg", saveCalls()[2].args.name);

W._save.requestSaveAs();
await W._save.saveFinal("md", { question: "Q" }, null, "# Q", dialog);
check("Save as asks again even inside the session", chooseCalls() === 2, String(chooseCalls()));

W._save.close();
check("closing the dialog forgets the folder", W._save.target() === null,
  JSON.stringify(W._save.target()));
await W._save.saveFinal("md", { question: "Q" }, null, "# Q", dialog);
check("reopening asks for a folder again", chooseCalls() === 3, String(chooseCalls()));

const savesBeforeCancel = saveCalls().length;
nativeFolder = null;
W._save.close();
await W._save.saveFinal("md", { question: "Q" }, null, "# Q", dialog);
check("cancelled folder chooser saves nothing", saveCalls().length === savesBeforeCancel,
  String(saveCalls().length));
check("cancelled folder chooser reports cancellation",
  status.textContent === "Save cancelled", status.textContent);

nativeFolder = "/home/lana/Artifacts";
W._save.close();
await W._save.saveFinal("md", { question: "Q" }, null, "# Q", dialog);
let fetchedUrl = "";
sandbox.fetch = function (url) {
  fetchedUrl = String(url);
  return Promise.resolve({
    ok: true,
    headers: {
      get(name) {
        return String(name).toLowerCase() === "content-disposition"
          ? 'inline; filename="peerforge-evidence.xlsx"' : null;
      }
    },
    blob() { return Promise.resolve(new Blob(["xlsx-bytes"])); }
  });
};
const savedArtifact = await W._save.artifact({ id: "workbook", mime: "application/octet-stream" },
  W._save.target());
check("artifact save reads the artifact stream", fetchedUrl.indexOf(
  "/api/v3/research/final-output-artifact?task_id=&artifact=workbook") >= 0, fetchedUrl);
check("artifact save writes into the session folder",
  savedArtifact === "/home/lana/Artifacts/peerforge-evidence.xlsx", savedArtifact);
const lastArtifactSave = saveCalls()[saveCalls().length - 1].args;
check("artifact save uses the response file name",
  lastArtifactSave.name === "peerforge-evidence.xlsx", lastArtifactSave.name);

const originalInvoke = sandbox.__TAURI_INTERNALS__.invoke;
sandbox.__TAURI_INTERNALS__.invoke = function (command, args) {
  if (command === "pf_save_file") { return Promise.reject("the save folder is not available: /gone"); }
  return originalInvoke(command, args);
};
await W._save.saveFinal("md", { question: "Q" }, null, "# Q", dialog);
check("native rejection text reaches the dialog status",
  status.textContent === "the save folder is not available: /gone", status.textContent);
sandbox.__TAURI_INTERNALS__.invoke = originalInvoke;

/* ---- browser directory picker session ------------------------------------ */
delete sandbox.__TAURI_INTERNALS__;
let pickerCalls = 0;
const writes = [];
sandbox.showDirectoryPicker = function (options) {
  pickerCalls += 1;
  check("browser picker requests a writable folder", options && options.mode === "readwrite",
    JSON.stringify(options));
  return Promise.resolve({
    name: "Outputs",
    getFileHandle(name) {
      return Promise.resolve({
        createWritable() {
          return Promise.resolve({
            write(blob) { writes.push({ name, blob }); return Promise.resolve(); },
            close() { return Promise.resolve(); }
          });
        }
      });
    }
  });
};
W._save.close();
await W._save.saveFinal("md", { question: "Q" }, null, "# Q", dialog);
check("browser first save asks once", pickerCalls === 1, String(pickerCalls));
check("browser first save wrote the file", writes.length === 1 && writes[0].name === "final-output.md",
  JSON.stringify(writes.map((row) => row.name)));
check("browser status shows the folder and name",
  status.textContent === "Saved to Outputs/final-output.md", status.textContent);
await W._save.saveFinal("md", { question: "Q" }, null, "# Q", dialog);
check("browser second save reuses the folder", pickerCalls === 1 && writes.length === 2,
  pickerCalls + "/" + writes.length);
W._save.close();
await W._save.saveFinal("md", { question: "Q" }, null, "# Q", dialog);
check("browser reopen asks again", pickerCalls === 2, String(pickerCalls));

if (failures) {
  console.error(failures + " check(s) failed");
  process.exit(1);
}
console.log("OK");
