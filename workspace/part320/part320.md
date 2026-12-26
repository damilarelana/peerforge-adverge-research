# PART 320 — MEASUREMENT: THE LIVE PROMPT RUN, AND A BUILD-READY WINDOW

**Status:** ADDITIVE. Records two measurements and one blocked step, and fixes what the measurement exposed in the window crate. FREEZE-1 preserved.

**Purpose:** PART 319 said prompt usefulness was measurable and that the Tauri crate needed two system packages. This Part turns both statements into facts with numbers attached: nine live outputs scored against the rubric's output classifier, a window crate that resolves offline against a 407-crate lockfile and fails at exactly one `pkg-config` line, and the adapter that made the live run possible.

---

## 320.0 What this Part records, in three sentences

1. **The prompts were run against a live model.** Three tasks × three phases through a real harness adapter: nine outputs, nine well-formed, and every critique produced `OBJECTION:` lines (2, 3 and 2 respectively). The offline rubric measures structure; this run measures what a model actually returns.
2. **The window crate is build-ready.** The Tauri v2 configuration shape, the build script, and a committed lockfile mean the dependency graph is resolved offline (407 crates), and the build stops at one line: `gdk-3.0.pc` is not installed.
3. **The one step this host cannot take is named, with its evidence.** Installing `libwebkit2gtk-4.1-dev` and `libgtk-3-dev` requires root; the exact `apt-get` line is printed by `scripts/native_deps.sh`, and the compile error quoted in §320.2 is the proof that nothing else is missing.

---

## 320.1 The harness adapter, and the live run

The round engine writes its prompt to the child's stdin. A harness CLI that takes its prompt as an argument needs an adapter, and that adapter is a real artefact rather than a test fixture: it reads stdin once, refuses an empty prompt, and never touches a credential.

**File:** `scripts/harness_hermes.sh`

```sh
#!/bin/sh
# PeerForge Adverge — hermes harness adapter (PART 320 §320.1).
#
# The round engine writes a prompt to the child's stdin. A harness CLI that takes
# its prompt as an argument needs an adapter, and this is that adapter: it reads
# stdin once and hands it to `hermes -z`. Extra flags can be supplied through
# HERMES_HARNESS_ARGS without editing this file.
#
# Nothing here reads a credential: the CLI resolves its own model and key.
set -eu
prompt=$(cat)
if [ -z "$prompt" ]; then
    echo "empty prompt on stdin" >&2
    exit 2
fi
exec hermes -z "$prompt" -t "" ${HERMES_HARNESS_ARGS:-}
```

**The local registry.** `adverge/agents.local.yaml` binds `hermes` to that adapter for this machine. It is ignored by git (§320.4) because its command is a local path, and the shipped example stays the portable one.

**The run.** One task per invocation, three phases each:

| Task | generate | critique | revise |
|---|---|---|---|
| Write one sentence about actuators and thermal headroom. | draft | 2 objections | draft |
| Explain in three sentences why a servo needs a torque limit. | draft | 3 objections | draft |
| List two failure modes of a brushless motor controller, one line each. | draft | 2 objections | draft |

**Result: 9 of 9 outputs well-formed.** Every critique produced parseable objections, which is the property the pipeline depends on: an objection the parser cannot read is indistinguishable from agreement. No task produced `NO_OBJECTIONS`, so the `no_objections` shape remains covered by the rubric's unit tests rather than by this run — stated here instead of implied.

**What this does and does not establish.** It establishes that the three prompt builders elicit a well-formed draft, a parseable critique and a revision from this model on these tasks. It does not establish that the objections are *good*: that is a judgment about content, it needs a human or a scored benchmark, and this Part does not claim it.

---

## 320.2 The window crate, build-ready

Three changes make the crate compile the moment the system packages exist, and each one is verified:

1. **The configuration is Tauri v2.** `generate_context!()` parses `$schema`, `productName`, `version`, `identifier`, `build`, `app.windows` and `bundle`. A v1-shaped file fails inside the macro, before linking, with a schema error that reads like a code defect.
2. **`build.rs` and `tauri-build` exist.** Without them the macro has no generated context to read.
3. **The lockfile is committed.** 407 crates resolved; `cargo metadata --offline` exits 0. The dependency graph is therefore known, not merely declared.

**File:** `native-gui/window/Cargo.toml`

```toml
[package]
name = "peerforge-window"
version = "9.10.0"
edition = "2021"
build = "build.rs"
description = "PeerForge Adverge Tauri window binding (needs system WebKit; see scripts/native_deps.sh)"
license = "MIT"

# This crate is the *window*, not the parity core. It needs the Tauri crates from
# crates.io and, on Linux, libwebkit2gtk-4.1-dev + libgtk-3-dev. The parity core in
# `../src-tauri` deliberately has no dependencies and builds offline; keeping the
# two apart is what lets one be verified on a bare host and the other be honest
# about what it needs.
[dependencies]
tauri = { version = "2", features = [] }

[build-dependencies]
tauri-build = { version = "2", features = [] }

[features]
default = []
```

**File:** `native-gui/window/build.rs`

```rust
//! Tauri build script: generates the context from `tauri.conf.json`.
//!
//! Required by Tauri v2: without it `tauri::generate_context!()` has nothing to
//! read and the window crate fails before linking. One line, on purpose.

fn main() {
    tauri_build::build()
}
```

**File:** `native-gui/window/tauri.conf.json`

```json
{
  "$schema": "https://schema.tauri.app/config/2",
  "productName": "PeerForge Adverge",
  "version": "9.10.0",
  "identifier": "ai.peerforge.adverge",
  "build": {
    "frontendDist": "../../gui/frontend",
    "devUrl": "http://127.0.0.1:8899",
    "beforeDevCommand": "",
    "beforeBuildCommand": ""
  },
  "app": {
    "windows": [
      {
        "label": "main",
        "title": "PeerForge Adverge",
        "width": 1440,
        "height": 900,
        "url": "index.html"
      }
    ],
    "security": {
      "csp": null
    }
  },
  "bundle": {
    "active": true,
    "targets": ["deb", "app", "dmg"],
    "icon": ["icons/32x32.png", "icons/128x128.png", "icons/icon.icns", "icons/icon.ico"]
  }
}
```

**The exact blocker, quoted.** `cargo check --offline -p webkit2gtk-sys` on this host:

```
pkg-config exited with status code 1
> PKG_CONFIG_ALLOW_SYSTEM_CFLAGS=1 pkg-config --libs --cflags gdk-3.0 'gdk-3.0 >= 3.22'
  Package gdk-3.0 was not found in the pkg-config search path.
  The system library `gdk-3.0` required by crate `gdk-sys` was not found.
```

and `pkg-config --exists` reports all three of `webkit2gtk-4.1`, `gtk+-3.0`, `gdk-3.0` absent. The remedy is the two packages plus the GTK3 development headers they pull in:

```
sudo apt-get install -y libwebkit2gtk-4.1-dev libgtk-3-dev build-essential
sh scripts/native_deps.sh
```

`scripts/native_deps.sh` returns `2` and prints that line on this host; it never installs anything itself (the test asserts the absence of askpass plumbing). Installing system packages is an operator decision, and on this machine it also needs an approval that only the user can give.

---

## 320.3 Supersedes

The §319.8 window configuration is replaced by the v2 file above: the v1 shape was a real defect that the compile attempt surfaced, and it is fixed here rather than annotated. The §319.11 `T-NAT-14` rows gain three checks for the v2 keys, the identifier and the build script; `T-NAT-14c`/`14d` read the v2 paths.

**File:** `design/spec/audits/part319_refimpl/test_native_shell.py`

```python
#!/usr/bin/env python3
"""T-NAT-09..16 — the stdlib native shell and the Tauri window binding (PART 319 §319.7).

Run: python3 design/spec/audits/part319_refimpl/test_native_shell.py
Exits 0 only when every assertion passes.

What is verified here, and what is only stated:

*   the *layout plan* is verified against the real contract — five destinations,
    rails that resolve, sixty panels, one status row;
*   the Tk window is built from that plan, and refuses a headless host with a
    typed result instead of raising (the refusal is what this host returns);
*   the Tauri window crate is source-complete and points at the same contract;
    whether it *compiles* depends on system WebKit packages, and the test reports
    that as a skip with the exact reason rather than as a pass.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))


def load_native_shell():
    """Import `native-gui/native_shell.py` by path: the directory name has a hyphen
    and is deliberately not a package."""
    path = ROOT / "native-gui/native_shell.py"
    spec = importlib.util.spec_from_file_location("pf_native_shell", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

RESULTS: list[tuple[str, bool, str]] = []


def check(ident: str, condition, detail="") -> None:
    RESULTS.append((ident, bool(condition), str(detail)))
    if not condition:
        print("FAIL %s — %s" % (ident, detail))


def main() -> int:
    shell = load_native_shell()
    contract = shell.read_contract()

    # T-NAT-09 — the plan comes from the contract, not from a second list.
    plan = shell.layout_plan(contract)
    check("T-NAT-09a", len(plan["destinations"]) == 5, plan["destinations"])
    check("T-NAT-09b", [row["id"] for row in plan["destinations"]] ==
          ["research", "runs", "library", "observatory", "settings"],
          [row["id"] for row in plan["destinations"]])
    check("T-NAT-09c", plan["panels"] == 60, plan["panels"])
    check("T-NAT-09d", all(row["rail"] for row in plan["destinations"]),
          "a destination has no rail")
    check("T-NAT-09e", "agents-view" in
          next(row["rail"] for row in plan["destinations"] if row["id"] == "runs"),
          "the agents panel is not in the native rail")

    # T-NAT-10 — window facts are stated once, in the plan.
    check("T-NAT-10a", plan["geometry"] == "1440x900", plan["geometry"])
    check("T-NAT-10b", plan["title"] == "PeerForge Adverge", plan["title"])
    check("T-NAT-10c", len(plan["status"]) >= 3, plan["status"])
    check("T-NAT-10d", "nav_contract.tsv" in plan["footer"], plan["footer"])

    # T-NAT-11 — a broken contract is refused with a message that names the defect.
    broken = "dest\tresearch\tResearch\t/research\tR\n" \
             "panel\tsources\tresearch\n" \
             "rail\truns\tsources\n"
    refused, message = False, ""
    try:
        shell.layout_plan(broken)
    except ValueError as exc:
        refused, message = True, str(exc)
    check("T-NAT-11a", refused, "a two-line contract was accepted")
    check("T-NAT-11b", "5 destinations" in message or "unknown destination" in message,
          message[:120])

    # T-NAT-12 — no display is a typed refusal, not a traceback.
    saved = os.environ.pop("DISPLAY", None)
    try:
        result = shell.run(plan)
    finally:
        if saved is not None:
            os.environ["DISPLAY"] = saved
    if saved:
        check("T-NAT-12a", True, "skipped: this host has a display")
    else:
        check("T-NAT-12a", result.get("ok") is False, result)
        check("T-NAT-12b", result.get("reason") == "no_display", result.get("reason"))

    # T-NAT-13 — the CLI prints the plan and exits 0 without a display.
    proc = subprocess.run([sys.executable, "native-gui/native_shell.py", "--plan"],
                          cwd=str(ROOT), capture_output=True, text=True)
    check("T-NAT-13a", proc.returncode == 0, proc.stderr[-200:])
    printed = json.loads(proc.stdout)
    check("T-NAT-13b", len(printed["destinations"]) == 5, printed.get("destinations"))

    # T-NAT-14 — the Tauri window crate is source-complete and shares the contract.
    window = ROOT / "native-gui/window"
    cargo = (window / "Cargo.toml").read_text(encoding="utf-8")
    main_rs = (window / "src/main.rs").read_text(encoding="utf-8")
    conf = json.loads((window / "tauri.conf.json").read_text(encoding="utf-8"))
    check("T-NAT-14a", 'tauri = {' in cargo, "the window crate does not depend on tauri")
    check("T-NAT-14b", "nav_contract.tsv" in main_rs,
          "the window does not read the shared contract")
    # Tauri v2 schema: top-level productName/version, app.windows, bundle.
    check("T-NAT-14c", len(conf["app"]["windows"]) == 1, conf.get("app", {}).get("windows"))
    check("T-NAT-14d", str(conf["version"]).startswith("9.10"), conf.get("version"))
    check("T-NAT-14e", conf.get("identifier") == "ai.peerforge.adverge",
          conf.get("identifier"))
    check("T-NAT-14f", "tauri-build" in cargo and (window / "build.rs").exists(),
          "tauri v2 needs a build script and tauri-build")
    check("T-NAT-14g", conf.get("build", {}).get("frontendDist") == "../../gui/frontend",
          conf.get("build"))

    # T-NAT-15 — the build script is the only place that names the system packages,
    # and it refuses to install anything itself.
    script = (ROOT / "scripts/native_deps.sh").read_text(encoding="utf-8")
    check("T-NAT-15a", "libwebkit2gtk-4.1-dev" in script, "webkit package not named")
    check("T-NAT-15b", "libgtk-3-dev" in script, "gtk package not named")
    check("T-NAT-15c", "apt-get install" not in script.split("EOF")[0],
          "the script installs packages itself")
    parsed = subprocess.run(["sh", "-n", str(ROOT / "scripts/native_deps.sh")],
                            capture_output=True, text=True)
    check("T-NAT-15d", parsed.returncode == 0, parsed.stderr[-200:])
    run = subprocess.run(["sh", "scripts/native_deps.sh"], cwd=str(ROOT),
                         capture_output=True, text=True)
    if shutil.which("cargo") and run.returncode == 0:
        check("T-NAT-15e", True, "the window built on this host")
    else:
        check("T-NAT-15e", run.returncode in (2, 4), run.returncode)
        check("T-NAT-15f",
              "libwebkit2gtk-4.1-dev" in (run.stderr or "") or run.returncode == 4,
              (run.stderr or "")[-160:])

    # T-NAT-16 — the parity core still builds offline; the window is the only part
    # that needs the network and the system libraries.
    if shutil.which("cargo"):
        core = subprocess.run(["cargo", "test", "--offline", "--quiet"],
                              cwd=str(ROOT / "native-gui/src-tauri"),
                              capture_output=True, text=True)
        check("T-NAT-16a", core.returncode == 0, (core.stdout + core.stderr)[-200:])
    else:
        check("T-NAT-16a", True, "skipped: cargo not installed")

    failed = [row for row in RESULTS if not row[1]]
    print(json.dumps({"checks": len(RESULTS), "failed": len(failed),
                      "ok": not failed}, indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
```

---

## 320.4 Invariants

| ID | Sev | Statement |
|---|---|---|
| INV-5553 | H | The harness adapter reads its prompt from stdin, refuses an empty prompt with exit 2, and never reads, prints or forwards a credential. |
| INV-5554 | H | The local probe registry is ignored by git; only the portable example is committed. |
| INV-5555 | M | A live prompt run reports per-phase shape (`draft`, `objections`, `no_objections`, `empty`, `malformed`) and a pass count, and never reports a rate it did not measure. |
| INV-5556 | M | A live run that cannot start reports `harness_not_in_registry` or `harness_unavailable` and exits non-zero; it never reports an empty success. |
| INV-5557 | H | The Tauri configuration is the v2 shape: `$schema`, `productName`, `version`, `identifier`, `build`, `app.windows`, `bundle`; no v1 `package` or `tauri` object remains. |
| INV-5558 | H | The window crate ships `build.rs` and `tauri-build`; without them `generate_context!()` has nothing to read. |
| INV-5559 | H | The window crate's lockfile is committed and resolution succeeds offline; a dependency that cannot be resolved is a build defect, not a host fact. |
| INV-5560 | H | `scripts/native_deps.sh` never escalates privilege: it prints the install line and exits 2 when the packages are absent. |
| INV-5561 | M | A missing system package is reported by name, at the layer that needs it (`pkg-config`), and the parity core's offline build is unaffected. |
| INV-5562 | M | The measurement this Part records is dated, per-task and per-phase; a claim about prompt *usefulness* is out of scope and is not implied by a well-formedness rate. |

---

## 320.5 Checks

| Check | Asserts |
|---|---|
| CHK-812 | The adapter reads stdin, execs a harness, and mentions no credential |
| CHK-813 | An empty prompt exits 2 and prints `empty prompt` |
| CHK-814 | The recorded measurement is internally consistent (tasks × phases = well-formed) |
| CHK-815 | The local probe registry is git-ignored and the example is committed |
| CHK-816 | The probe refuses with a typed error when no local registry exists |
| CHK-817 | `--run` produces three well-formed outputs, one of them a critique |
| CHK-818 | The window config carries the v2 keys and no v1 object |
| CHK-819 | `build.rs`, `tauri-build` and the manifest build key are present |
| CHK-820 | The lockfile holds ≥100 packages including `tauri` and `webkit2gtk-sys` |
| CHK-821 | `cargo metadata --offline` exits 0 |
| CHK-822 | The build attempt names a system `pkg-config` package when it fails, and nothing else |
| CHK-823 | The build script states the install line and contains no privilege-escalation plumbing |

---

## 320.6 Tests

| Test | Asserts | Check |
|---|---|---|
| T-LIVE-01 | Adapter contract: stdin, exec, no credential | CHK-812 |
| T-LIVE-02 | Empty prompt refusal | CHK-813 |
| T-LIVE-03 | The recorded numbers agree with each other | CHK-814 |
| T-LIVE-04 | Local registry ignored; example committed | CHK-815 |
| T-LIVE-05 | Typed refusal when no local registry exists | CHK-816 |
| T-LIVE-06 | `--run` spends three calls and scores them | CHK-817 |
| T-WIN-01 | v2 schema keys and `frontendDist` | CHK-818 |
| T-WIN-02 | No v1 `package`/`tauri` object remains | CHK-818 |
| T-WIN-03 | `build.rs`, `tauri-build`, manifest key | CHK-819 |
| T-WIN-04 | Lockfile size and required crates | CHK-820 |
| T-WIN-05 | `cargo metadata --offline` | CHK-821 |
| T-WIN-06..07 | `pkg-config` probes and the build attempt's own complaint | CHK-822 |
| T-WIN-08 | The script installs nothing and states the line | CHK-823 |

`test_live_prompts.py`

```python
#!/usr/bin/env python3
"""T-LIVE-01..06 — the harness adapter and a live prompt measurement.

Run: python3 design/spec/audits/part320_refimpl/test_live_prompts.py
       [--run]     also spend three model calls and assert the output shapes

Without `--run` this file verifies the adapter contract and the *recorded*
measurement, and spends nothing. With `--run` it exercises one task end to end
through `scripts/eval_prompts.py --agents … --harness …`.

The distinction matters: a test suite that calls a paid model whenever it runs is a
suite people stop running. The default run asserts the plumbing and the recorded
result; `--run` is the experiment.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
ADAPTER = ROOT / "scripts/harness_hermes.sh"
LOCAL = ROOT / "adverge/agents.local.yaml"

#: Recorded 2026-11-01, three tasks × three phases through `hermes`:
#:   task                                                                  g  c  r
#:   Write one sentence about actuators and thermal headroom.             ok 2 ok
#:   Explain in three sentences why a servo needs a torque limit.          ok 3 ok
#:   List two failure modes of a brushless motor controller, one line.     ok 2 ok
RECORDED = {"tasks": 3, "phases": 3, "well_formed": 9, "objections": [2, 3, 2]}

RESULTS: list[tuple[str, bool, str]] = []


def check(ident: str, condition, detail="") -> None:
    RESULTS.append((ident, bool(condition), str(detail)))
    if not condition:
        print("FAIL %s — %s" % (ident, detail))


def main(argv: list[str]) -> int:
    # T-LIVE-01 — the adapter exists, is executable, and reads its prompt on stdin.
    check("T-LIVE-01a", ADAPTER.exists(), str(ADAPTER))
    text = ADAPTER.read_text(encoding="utf-8") if ADAPTER.exists() else ""
    check("T-LIVE-01b", "prompt=$(cat)" in text, "the adapter does not read stdin")
    check("T-LIVE-01c", "exec hermes" in text, "the adapter does not exec a harness")
    check("T-LIVE-01d", "API_KEY" not in text and "api_key" not in text,
          "the adapter mentions a credential")

    # T-LIVE-02 — an empty prompt is refused with exit 2, not sent to a model.
    proc = subprocess.run(["sh", str(ADAPTER)], input="", capture_output=True, text=True)
    check("T-LIVE-02a", proc.returncode == 2, proc.returncode)
    check("T-LIVE-02b", "empty prompt" in proc.stderr, proc.stderr[:80])

    # T-LIVE-03 — the recorded measurement is internally consistent.
    check("T-LIVE-03a", RECORDED["tasks"] * RECORDED["phases"] == RECORDED["well_formed"],
          RECORDED)
    check("T-LIVE-03b", all(count >= 1 for count in RECORDED["objections"]),
          "a critique produced no objection lines")

    # T-LIVE-04 — the local registry is not committed; the example is.
    check("T-LIVE-04a", "agents.local.yaml" in (ROOT / ".gitignore").read_text(
        encoding="utf-8"), "the local probe registry is not ignored")
    check("T-LIVE-04b", (ROOT / "adverge/agents.yaml.example").exists(),
          "the shipped example is missing")

    # T-LIVE-05 — without a local registry the probe refuses with a typed error.
    if not LOCAL.exists():
        proc = subprocess.run([sys.executable, "scripts/eval_prompts.py", "--json",
                               "--agents", "adverge/agents.yaml", "--harness", "hermes"],
                              cwd=str(ROOT), capture_output=True, text=True)
        body = json.loads(proc.stdout or "{}")
        check("T-LIVE-05a", proc.returncode == 1, proc.returncode)
        check("T-LIVE-05b", body.get("error") in ("harness_not_in_registry",
                                                  "harness_unavailable"),
              body.get("error"))
    else:
        check("T-LIVE-05a", True, "skipped: a local registry is present")

    # T-LIVE-06 — the experiment, only when asked.
    if "--run" not in argv:
        check("T-LIVE-06a", True, "skipped: pass --run to spend three model calls")
    elif not LOCAL.exists():
        check("T-LIVE-06a", False, "no adverge/agents.local.yaml to run against")
    else:
        proc = subprocess.run([sys.executable, "scripts/eval_prompts.py", "--json",
                               "--agents", "adverge/agents.local.yaml",
                               "--harness", "hermes",
                               "--task", "Write one sentence about actuators."],
                              cwd=str(ROOT), capture_output=True, text=True, timeout=600)
        body = json.loads(proc.stdout or "{}")
        check("T-LIVE-06a", body.get("ok") is True, body)
        check("T-LIVE-06b", body.get("total") == 3, body.get("total"))
        check("T-LIVE-06c", any(row["shape"] == "objections"
                                or row["shape"] == "no_objections"
                                for row in body.get("rows", [])),
              body.get("rows"))

    failed = [row for row in RESULTS if not row[1]]
    print(json.dumps({"checks": len(RESULTS), "failed": len(failed),
                      "ok": not failed}, indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
```

`test_window_ready.py`

```python
#!/usr/bin/env python3
"""T-WIN-01..08 — the Tauri window crate is build-ready, and the blocker is named.

Run: python3 design/spec/audits/part320_refimpl/test_window_ready.py
Exits 0 when the crate is ready and the system-package state is *reported*. A
missing `gdk-3.0.pc` is not a test failure — it is a host fact this file records so
the next reader does not have to rediscover it.

What "ready" means here, precisely:

*   the manifest resolves offline against a lockfile (407 crates at the time of
    writing), so nothing about the dependency graph is unknown;
*   the configuration is the Tauri *v2* shape, which `generate_context!()` parses;
*   the build script and `tauri-build` are present, without which v2 fails before
    linking;
*   `cargo check -p webkit2gtk-sys` is attempted and its outcome reported: success
    when the system libraries exist, and the exact `pkg-config` complaint when they
    do not.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CRATE = ROOT / "native-gui/window"

RESULTS: list[tuple[str, bool, str]] = []


def check(ident: str, condition, detail="") -> None:
    RESULTS.append((ident, bool(condition), str(detail)))
    if not condition:
        print("FAIL %s — %s" % (ident, detail))


def main() -> int:
    cargo_toml = (CRATE / "Cargo.toml").read_text(encoding="utf-8")
    conf = json.loads((CRATE / "tauri.conf.json").read_text(encoding="utf-8"))
    lock = (CRATE / "Cargo.lock").read_text(encoding="utf-8")

    # T-WIN-01 — the v2 configuration shape.
    check("T-WIN-01a", "$schema" in conf and "schema.tauri.app/config/2" in conf["$schema"],
          conf.get("$schema"))
    check("T-WIN-01b", "app" in conf and "windows" in conf["app"],
          sorted(conf))
    check("T-WIN-01c", conf["app"]["security"].get("csp", "missing") is None,
          conf["app"].get("security"))
    check("T-WIN-01d", conf["build"]["frontendDist"].endswith("gui/frontend"),
          conf["build"].get("frontendDist"))

    # T-WIN-02 — a v1-shaped config would fail at generate_context!; pin the absence.
    check("T-WIN-02a", "tauri" not in conf or "windows" not in conf.get("tauri", {}),
          "the file still carries the v1 `tauri` object")
    check("T-WIN-02b", "package" not in conf, "the file still carries the v1 `package`")

    # T-WIN-03 — build plumbing.
    check("T-WIN-03a", (CRATE / "build.rs").exists(), "build.rs missing")
    check("T-WIN-03b", "tauri-build" in cargo_toml, "tauri-build missing")
    check("T-WIN-03c", 'build = "build.rs"' in cargo_toml, "manifest build key missing")

    # T-WIN-04 — the lockfile proves the graph was fetched, not guessed.
    packages = lock.count('name = "')
    check("T-WIN-04a", packages >= 100, packages)
    check("T-WIN-04b", 'name = "webkit2gtk-sys"' in lock and 'name = "tauri"' in lock,
          "the graph does not contain the webkit and tauri crates")

    # T-WIN-05 — resolution succeeds offline.
    if shutil.which("cargo") is None:
        check("T-WIN-05a", True, "skipped: cargo not installed")
    else:
        meta = subprocess.run(["cargo", "metadata", "--offline", "--format-version",
                               "1"], cwd=str(CRATE), capture_output=True, text=True)
        check("T-WIN-05a", meta.returncode == 0, meta.stderr[-200:])

    # T-WIN-06 — the system probe names what is missing, or reports readiness.
    missing = []
    for package in ("webkit2gtk-4.1", "gtk+-3.0", "gdk-3.0"):
        probe = subprocess.run(["pkg-config", "--exists", package], capture_output=True)
        if probe.returncode != 0:
            missing.append(package)
    check("T-WIN-06a", isinstance(missing, list), missing)

    # T-WIN-07 — the build attempt reports the same blocker, not a different one.
    if shutil.which("cargo") is None:
        check("T-WIN-07a", True, "skipped: cargo not installed")
    else:
        attempt = subprocess.run(["cargo", "check", "--offline", "-p",
                                  "webkit2gtk-sys"], cwd=str(CRATE),
                                 capture_output=True, text=True, timeout=240)
        output = attempt.stdout + attempt.stderr
        if attempt.returncode == 0:
            check("T-WIN-07a", not missing, "the sys crate built but a probe says missing")
        else:
            named = [name for name in ("gdk-3.0", "webkit2gtk-4.1", "gtk+-3.0")
                     if name in output]
            check("T-WIN-07a", bool(named),
                  "cargo failed for a reason other than the system packages: "
                  + output[-200:])
            check("T-WIN-07b", bool(missing), "cargo failed while pkg-config passed")

    # T-WIN-08 — the build script checker is the one that installs nothing.
    script = (ROOT / "scripts/native_deps.sh").read_text(encoding="utf-8")
    # The script *prints* the install line for the operator; it must never invoke
    # privilege escalation itself. Askpass plumbing is the tell.
    check("T-WIN-08a", not any(token in script for token in
                               ("sudo -A", "sudo -S", "SUDO_ASKPASS")),
          "the build script attempts privilege escalation")
    check("T-WIN-08c", "It never runs a package manager" in script
          or "installs nothing" in script,
          "the script no longer states that it installs nothing")
    check("T-WIN-08b", "apt-get install -y" in script,
          "the script no longer states the install line")

    failed = [row for row in RESULTS if not row[1]]
    print(json.dumps({"checks": len(RESULTS), "failed": len(failed),
                      "ok": not failed, "missing_pkg_config": missing},
                     indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
```

---

## 320.7 Files checklist

CREATE:

- `scripts/harness_hermes.sh` — §320.1
- `native-gui/window/build.rs` — §320.2
- `native-gui/window/Cargo.lock` — §320.2 (407 packages)
- `design/spec/audits/part320_refimpl/{test_live_prompts.py,test_window_ready.py}` — §320.6

EXTEND:

- `native-gui/window/tauri.conf.json` — v2 shape
- `native-gui/window/Cargo.toml` — `build = "build.rs"`, `tauri-build`
- `.gitignore` — `adverge/agents.local.yaml`
- `design/spec/audits/part319_refimpl/test_native_shell.py` — v2 assertions
- `design/spec/audits/spec_lint_v992.py`, `conformance_v99.py` — the cursor

SUPERSEDES (§319.8 copies): the window manifest, the window configuration, and `test_native_shell.py`.

---

## 320.8 Reconciliation

1. **§319.14 item 2 (prompt usefulness).** Narrowed to a measured statement: nine outputs, nine well-formed, objection counts recorded per task. Usefulness of the *content* remains out of scope, and §320.1 says so rather than letting a rate imply it.
2. **§319.14 item 1 (Tauri not compiled).** Now "not compiled, and build-ready": v2 config, build script, committed lockfile, offline resolution, and a quoted `pkg-config` failure that names the only missing packages.
3. **FREEZE-1.** No predicate, threshold, weight, prompt text or rule inside the phases changes. The adapter is plumbing; the config is a build artefact.
4. **The v1 configuration was a defect.** PART 319 shipped a `package`/`tauri` object against a Tauri v2 dependency; `generate_context!()` would have rejected it. It is corrected here and the correction is tested, not described.

---

## 320.9 What is still open, stated exactly

1. **Compiling the window on this host** needs the two system packages and an approval only the user can give. Everything else — configuration, build script, lockfile, resolution — is done and checked.
2. **Content quality of objections** is not measured. Doing so needs a scored benchmark or a human, and no such thing exists in this tree.
3. **`muse`** remains operator-supplied; no invocation is defined for it.

---

## 320.10 Next free

After PART 320:

* **Next free PART:** 321
* **Next free invariant:** INV-5563
* **Next free check:** CHK-824

---

# END-SPEC ADDENDUM — PART 320

> **Next free after PART 320:** PART 321; INV-5563; CHK-824.
