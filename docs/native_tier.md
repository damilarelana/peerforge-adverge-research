# The native tier: what is Rust, what is not, and the gates

This build is Python. That is a measurement, not a preference: the CLI starts in
40 ms, the server answers a status route in 0.4 ms, the corpus pass at envelope
scale is 0.147 s and ledger verification is 83 ms per 100 000 rows. The two costs
that were real — the specification linter at 17.4 s and the swarm graph at 32.4 s
— were algorithmic, and PART 364 removes them without a language boundary.

## What ships as Rust

| Crate | Path | Built | Why it is Rust |
|---|---|---|---|
| `pf-native` (parity core) | `native-gui/src-tauri` | `cargo build --offline`, empty `[dependencies]` | parses `native-gui/nav_contract.tsv`; proves the native information architecture on a host with no registry and no WebKit |
| Tauri window | `native-gui/window` | conditional: needs system WebKit/GTK development packages | the only Rust a user sees; loads `http://127.0.0.1:8593` |

Two invariants make them safe to depend on:

- **`custom-protocol` stays a default feature of the window.** Without it a
  release build embeds nothing and points the webview at `devUrl`; the window is
  white until a development server is started beside it.
- **The window stays optional at package time.** `scripts/build_deb.sh` installs
  it when `target/release/peerforge-window` exists and packages without it
  otherwise; the launcher falls back to `xdg-open`. A server-only host must still
  be able to build the package.

## The rule for any future native code

**A native component is a subprocess with a deadline — never an in-process
extension.** No import-time native load, no `abi3` extension, no C ABI, no PyO3.
The reasons are properties of this product, not of Rust:

- one `.deb`, no compilation after install, so an extension would have to be built
  per Python minor version and per architecture;
- the server runs under `ProtectSystem=strict`; a crash inside an extension
  crashes the server, while a subprocess crash is a non-zero exit the caller
  handles;
- the GIL means an in-process extension cannot parallelise Python-callable work,
  while a separate process has its own address space and cores;
- the binary's whole surface is argv, stdin and stdout, which is auditable; an
  extension's `unsafe` runs inside the server.

Python drives, the process computes at a boundary, Python verifies. The native
side never decides whether a result is acceptable.

## The audit seam

`adverge/security/rust_auditor.py` runs `cargo-audit`/`cargo-deny` when present,
bounds each subprocess at 120 s and 1 MiB, and reports `unavailable` (with
`code: "toolchain-absent"` and the missing tools named) rather than a fabricated
`ok` or a permanent `deferred`. The operator path is in
[`USER-RUNBOOK.md`](USER-RUNBOOK.md#enabling-the-rust-audit).

`audit_all()` chooses the targets — the two crates above — because the seam
previously pointed at `adverge-rs/Cargo.toml`, which does not exist, so no build
step audited a crate the package actually ships. A crate missing from a checkout
is reported `absent`, never skipped: the two have different supply chains.

```bash
python3 -c "from adverge.security import rust_auditor as r; print(r.audit_all('.'))"
```

## When Rust would be justified again

Only when a measurement says so. The gates, as numbers:

| Component | Trigger |
|---|---|
| Rust CLI | cold start > 250 ms p50 for three consecutive releases (today 40 ms) |
| Ledger verifier | verify > 1 s at production size (today 0.083 s / 100 000 rows) |
| Stream parser | parsing > 5% of run wall time (today 0.36 s / 200 000 lines) |
| Evidence index (`pf-index`) | retrieval CPU share > 10%, or shelf > 2 000 sources, or merged corpus > 50 MB |
| Go tier | > 1 000 concurrent sockets in one process (the envelope allows ≤ 4 agents) |
| PyO3 hot path | never: an in-process extension is refused by the process rule |
| 3D visualiser / CMV | only if re-admitted to the specification |

The std-only Rust prototype that measured the evidence index (431 lines, no
dependencies) lives in `design/specs/audits/mlr_v6_refimpl/pf-spec/` as evidence
and is deliberately not built: it buys at most 6% of a 1.34 s tool.

## The four fixes PART 364 lands

| Fix | File | What changed |
|---|---|---|
| linter stall window | `design/specs/audits/spec_lint_v992.py` | the per-fence prefix slice is gone; line numbers come from `str.count("\n", 0, offset)` (17.40 s → 1.41 s) |
| linter fence bodies | same file, `fence_body` | the closer is the opener's own character, read from the opener line; a `~~~` fence no longer runs to end of file |
| swarm graph | `adverge/swarm/swarm_graph.py` | canonical pair index, label set, `MAX_NODES`/`MAX_EDGES` with `SwarmLimit`, `deque` BFS, sorted edges, index rebuilt on `load()` (32.4 s → 0.08 s at 100 nodes) |
| launcher wait | `peerforge/cli.py` + `packaging/deb/peerforge-adverge` | `serve --wait` polls inside one interpreter against a wall-clock deadline; the launcher's 50-interpreter shell loop is gone |

All four are covered by `tests/test_part364_native_tier.py`, which asserts the
shape of each fix rather than a wall-clock number, except for the linter's
generous 10 s budget — it fails only if the quadratic pass returns.
