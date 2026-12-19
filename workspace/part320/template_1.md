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

<<<FILE:harness_hermes.sh>>>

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

<<<FILE:window_cargo>>>

**File:** `native-gui/window/build.rs`

<<<FILE:window_build_rs>>>

**File:** `native-gui/window/tauri.conf.json`

<<<FILE:window_conf>>>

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

<<<FILE:test_native_shell.py>>>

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

<<<FILE:test_live_prompts.py>>>

`test_window_ready.py`

<<<FILE:test_window_ready.py>>>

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
