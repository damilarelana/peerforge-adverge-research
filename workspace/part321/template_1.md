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

<<<FILE:make_icons.py>>>

`128x128.png` is the window icon; `32x32.png` and `icon.png` are the sizes the bundler asks for. The mark is a dark tile carrying an accent square over a lighter rule — the same three elements the shell uses for a live panel, at icon scale. It is the application's identity, minimal by intent and reproducible from the generator alone.

---

## 321.2 The manifest and the configuration as they now stand

**File:** `native-gui/window/Cargo.toml`

<<<FILE:window_cargo>>>

**File:** `native-gui/window/tauri.conf.json`

<<<FILE:window_conf>>>

`build.devUrl` stays: it is what `cargo tauri dev` uses, and removing it would break the development loop. What changed is that the *default* build no longer depends on it.

---

## 321.3 The tests that keep these fixed

**File:** `design/spec/audits/part320_refimpl/test_window_ready.py`

<<<FILE:test_window_ready.py>>>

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
