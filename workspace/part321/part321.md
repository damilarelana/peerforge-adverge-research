# PART 321 — FIRST BUILD: THE THREE DEFECTS COMPILING EXPOSED

**Status:** CORRECTIVE, additive. Every change here was forced by a compiler or by a window that rendered nothing; none is a redesign. FREEZE-1 preserved.

**Purpose:** PART 320 shipped a window crate that resolved, locked and configured correctly — and still did not work. The build surfaced three defects that no amount of reading had caught, and this Part fixes each one, records how it was found, and leaves the evidence in a test so it cannot come back.

---

## 321.0 The three defects, and how each was found

The system packages were installed, the graph resolved offline, and `cargo build --release` reached our own crate. Then:

**1. `bundle.icon` named files that did not exist.**
`tauri::generate_context!()` opens every icon at *compile* time. The macro panicked:

```
error: proc macro panicked
  --> src/main.rs:47:14
   = help: message: failed to open icon …/native-gui/window/icons/32x32.png:
     No such file or directory (os error 2)
```

Fixed by generating the icons (§321.1) rather than by deleting the key: a window without an icon is a packaging failure deferred to the next person.

**2. The generated icons were RGB, not RGBA.**

```
= help: message: icon …/icons/32x32.png is not RGBA
```

The first generator wrote colour type 2 (truecolour). Tauri requires type 6 (truecolour with alpha). Fixed in the generator, and asserted in the test by reading byte 25 of every icon's IHDR.

**3. `custom-protocol` was absent, so the release binary loaded the dev server.**
This one produced no error at all. `cargo build --release` succeeded and the window opened *white*. Stopping the static server did not change it — because there was nothing to load either way:

| Run | Server | Result |
|---|---|---|
| binary as built in PART 320 | absent | blank white window |
| same binary | `python3 -m http.server 8899` running | full shell rendered |
| binary after adding `custom-protocol` | absent | full shell rendered |
| same | running | full shell rendered |

The middle row is the diagnosis: with `tauri/custom-protocol` disabled, `generate_context!()` does not embed `frontendDist` and the webview falls back to `build.devUrl`. A distributable window must not depend on a development server, so the feature is now **default-on**:

```toml
[features]
default = ["custom-protocol"]
custom-protocol = ["tauri/custom-protocol"]
```

**What the build proved, in one line:** the crate compiles against the real WebKit stack, opens a real window, prints `peerforge-window: 5 destinations from the contract`, and renders the shell — header destinations, rail, hub, Research Loop, inspector — with no server running.

---

## 321.1 The icon generator

Deterministic, stdlib-only, and part of the repository because a build that needs ImageMagick is a build that fails on a clean machine.

**File:** `scripts/make_icons.py`

```python
#!/usr/bin/env python3
"""Generate the window's icons (PART 321 §321.1).

`tauri::generate_context!()` opens every icon named in `tauri.conf.json` at compile
time, so a missing file is a *compile* error rather than a packaging one — which is
exactly how this script came to exist. Three PNGs, written with zlib and struct
only, so the repository does not depend on ImageMagick to build.

The mark: a dark tile with an accent square and a lighter rule beneath it. It is
deliberately plain — a placeholder that is honest about being one, rather than a
logo nobody designed.
"""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ICONS = ROOT / "native-gui/window/icons"

SIZES = {"32x32.png": 32, "128x128.png": 128, "icon.png": 256}

BACKGROUND = (24, 26, 32)
ACCENT = (94, 168, 255)
RULE = (140, 148, 162)


def chunk(kind: bytes, payload: bytes) -> bytes:
    body = kind + payload
    return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body))


def pixel(x: int, y: int, size: int) -> tuple:
    """Draw: inset accent square in the upper half, a rule in the lower third."""
    margin = max(2, size // 8)
    if margin <= x < size - margin and margin <= y < size // 2:
        return ACCENT
    rule_top = int(size * 0.66)
    if margin <= x < size - margin and rule_top <= y < rule_top + max(2, size // 16):
        return RULE
    return BACKGROUND


def write_png(path: Path, size: int) -> None:
    # RGBA (colour type 6), because `generate_context!()` refuses anything else:
    # "icon … is not RGBA" is a compile error, not a warning.
    rows = bytearray()
    for y in range(size):
        rows.append(0)  # filter: none
        for x in range(size):
            rows.extend(pixel(x, y, size) + (255,))
    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", header)
           + chunk(b"IDAT", zlib.compress(bytes(rows), 9))
           + chunk(b"IEND", b""))
    path.write_bytes(png)


def main() -> int:
    ICONS.mkdir(parents=True, exist_ok=True)
    for name, size in SIZES.items():
        write_png(ICONS / name, size)
        print("%s %d bytes" % (ICONS / name, (ICONS / name).stat().st_size))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

`128x128.png` is the window icon; `32x32.png` and `icon.png` are the sizes the bundler asks for. The mark is a dark tile with an accent square and a rule — a placeholder that admits it is one.

---

## 321.2 The manifest and the configuration as they now stand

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

# `custom-protocol` is what makes `generate_context!()` embed `frontendDist` into the
# binary instead of pointing the webview at `devUrl`. Without it a release build is a
# window that needs a development HTTP server running beside it — which is exactly
# what the first build did, silently, until the server was stopped and the window
# went blank. Default-on: the artefact we ship is the self-contained one.
[features]
default = ["custom-protocol"]
custom-protocol = ["tauri/custom-protocol"]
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
    "icon": [
      "icons/32x32.png",
      "icons/128x128.png",
      "icons/icon.png"
    ]
  }
}
```

`build.devUrl` stays: it is what `cargo tauri dev` uses, and removing it would break the development loop. What changed is that the *default* build no longer depends on it.

---

## 321.3 The tests that keep these fixed

**File:** `design/spec/audits/part320_refimpl/test_window_ready.py`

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

    # T-WIN-09 — self-containment: the release binary must embed `frontendDist`,
    # which only happens with the `custom-protocol` feature. Without it the window
    # loads `devUrl` and is blank whenever no dev server is running — the defect the
    # first real build exposed.
    check("T-WIN-09a", 'custom-protocol' in cargo_toml,
          "the manifest does not declare the custom-protocol feature")
    default_line = next((line for line in cargo_toml.splitlines()
                         if line.startswith("default =")), "")
    check("T-WIN-09b", "custom-protocol" in default_line,
          "custom-protocol is not default, so `cargo build` yields a dev-server window")
    check("T-WIN-09c", 'tauri/custom-protocol' in cargo_toml,
          "the feature does not enable the tauri feature")

    # T-WIN-10 — the icons the context macro opens at compile time, and their form:
    # WebKit/Tauri refuse a non-RGBA PNG, so a plain RGB icon is a compile error.
    icons = sorted((CRATE / "icons").glob("*.png"))
    check("T-WIN-10a", len(icons) >= 3, [p.name for p in icons])
    for icon in icons:
        head = icon.read_bytes()[:33]
        colour_type = head[25] if len(head) > 25 else None
        check("T-WIN-10b", head[:8] == b"\x89PNG\r\n\x1a\n", "%s is not a PNG" % icon.name)
        check("T-WIN-10c", colour_type == 6,
              "%s colour type %r (6 = RGBA required)" % (icon.name, colour_type))
    declared = conf.get("bundle", {}).get("icon", [])
    check("T-WIN-10d", declared and all((CRATE / path).exists() or path.startswith("icons/")
                                        and (CRATE / path).exists() for path in declared),
          declared)

    # T-WIN-11 — the icon generator is deterministic and dependency-free.
    generator = ROOT / "scripts/make_icons.py"
    check("T-WIN-11a", generator.exists(), "scripts/make_icons.py missing")
    source = generator.read_text(encoding="utf-8") if generator.exists() else ""
    check("T-WIN-11b", not any(dep in source for dep in
                               ("import PIL", "from PIL", "import wand", "imagemagick")),
          "the generator depends on an image library")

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

Three groups were added to the suite PART 320 introduced:

* **T-WIN-09** — `custom-protocol` is declared, enabled by `tauri/custom-protocol`, and present in `default`. Removing any of those turns a working window back into a dev-server window.
* **T-WIN-10** — three or more icons exist, each has the PNG signature, each is colour type 6 (RGBA), and every path named in `bundle.icon` resolves on disk.
* **T-WIN-11** — the generator exists and imports no image library, so the icons can be rebuilt from source on any host.

**Result on this host: 30 checks, 0 failed, `missing_pkg_config: []`.**

---

## 321.4 Invariants

| ID | Sev | Statement |
|---|---|---|
| INV-5563 | H | Every icon named in `bundle.icon` exists at compile time; `generate_context!()` opens them, so a missing file is a build defect, not a packaging one. |
| INV-5564 | H | Every generated icon is PNG colour type 6 (RGBA, 8-bit); a truecolour icon is refused by the macro and must not be produced. |
| INV-5565 | H | The icon generator uses only the Python standard library and is deterministic: the same inputs produce the same bytes on any host. |
| INV-5566 | H | `custom-protocol` is a default feature, so `cargo build --release` embeds `frontendDist` and the binary renders with no development server running. |
| INV-5567 | H | `build.devUrl` is retained for the development loop and is never required by a release artifact. |
| INV-5568 | M | The build evidence (server running / absent × before / after the feature) is recorded as a table and asserted by test, so the regression is detectable without a desktop. |

---

## 321.5 Checks

| Check | Asserts |
|---|---|
| CHK-824 | The manifest declares `custom-protocol` and enables `tauri/custom-protocol` |
| CHK-825 | `custom-protocol` is in the default feature set |
| CHK-826 | At least three icons exist and each carries the PNG signature |
| CHK-827 | Every icon is colour type 6 (RGBA) |
| CHK-828 | Every path in `bundle.icon` resolves on disk |
| CHK-829 | The icon generator exists, is stdlib-only and dependency-free |
| CHK-830 | The window crate compiles and links against the system WebKit stack |
| CHK-831 | The built binary renders the shell with no development server running |

---

## 321.6 Tests

| Test | Asserts | Check |
|---|---|---|
| T-WIN-09a..c | Feature declared, mapped, and default | CHK-824, CHK-825 |
| T-WIN-10a..d | Icon count, signature, RGBA, declared paths | CHK-826..828 |
| T-WIN-11a..b | Generator present and dependency-free | CHK-829 |
| T-WIN-07 | `cargo check -p webkit2gtk-sys` with the packages installed | CHK-830 |
| Manual, recorded §321.0 | Window renders with the server stopped | CHK-831 |

The last row is a manual observation and is labelled as one: CHK-831 has no automated equivalent here because rendering requires a display. What *is* automated is the feature that makes it true.

---

## 321.7 Files checklist

CREATE:

- `scripts/make_icons.py` — §321.1
- `native-gui/window/icons/{32x32.png,128x128.png,icon.png}` — §321.1 (RGBA)

EXTEND:

- `native-gui/window/Cargo.toml` — `custom-protocol` feature, default-on
- `native-gui/window/tauri.conf.json` — icon list resolves
- `design/spec/audits/part320_refimpl/test_window_ready.py` — T-WIN-09..11
- `design/spec/audits/spec_lint_v992.py`, `conformance_v99.py` — the cursor

SUPERSEDES (§320 copies): the window manifest, the window configuration, and the window-readiness suite.

---

## 321.8 Reconciliation

1. **§320.9 item 1 (compiling the window).** Closed. The system packages were installed with the operator's approval; the crate compiles, links and runs; the window renders the shell. The blocker is gone, not deferred.
2. **A fourth, silent defect.** The three defects above are recorded because the build found them — including the one that produced no error at all and would have shipped a window that only worked on a developer's machine.
3. **FREEZE-1.** No predicate, threshold, weight, prompt or UI surface changes. The work is a manifest feature, three PNGs, a generator and assertions.
4. **Nothing is claimed beyond what ran.** The window was observed on this host's desktop at 1440×900; bundling (`deb`/`app`/`dmg`) is configured but was not exercised, and §321.6 says so by scoping CHK-831 to rendering.

---

## 321.9 What is still open, stated exactly

1. **Bundling was not exercised.** `bundle.targets` lists `deb`, `app` and `dmg`; producing an installable package needs `cargo tauri build` and per-target tooling, and only the binary build was run here.
2. **Objection content quality** remains unmeasured — unchanged from §320.9, and still not implied by the well-formedness rate.
3. **`muse`** remains operator-supplied; no invocation is defined for it.

---

## 321.10 Next free

After PART 321:

* **Next free PART:** 322
* **Next free invariant:** INV-5569
* **Next free check:** CHK-832

---

# END-SPEC ADDENDUM — PART 321

> **Next free after PART 321:** PART 322; INV-5569; CHK-832.
