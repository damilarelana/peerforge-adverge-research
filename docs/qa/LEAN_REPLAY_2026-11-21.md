# Measured Lean replay of the Alpöge RH artifact — build receipt

> Historical attribution: the artifact's announcement named an assistant. That name is a
> record of a published claim, not a dependency of this tree, and it is deliberately not
> repeated here.

**Date:** 2026-11-21 · **Status:** measured build/check receipt · **No correctness claim about the Riemann Hypothesis.**
**Host:** Linux 7.0.0-43-generic x86_64, Intel Core i7-9700K (8 logical CPUs), 62 GiB RAM, NVMe root (646 GiB free at start). No root, no system packages; elan + Lean installed under `/tmp/lean-replay/elan`.

This replaces "a real Lean replay needs the toolchain installed" with the measured cost. The install is minutes; **the build is the wall**, and it was not completed in a 90-minute box.

## 1. Artifact provenance (verified)

`https://alpo.ge/lean.tar.gz.part01 … .part14` (the only artifact URLs, in `remark.pdf` footnote 1), downloaded 2026-11-21 01:46–01:47 with `curl -sSL --retry 5` in parallel, then `cat lean.tar.gz.part* > lean.tar.gz`.

| Fact | Measured |
|---|---|
| parts | 13 × 18,000,000 B + part14 5,275,554 B |
| joined size | **239,275,554 bytes** (matches published) |
| joined sha256 | **`9631b4f020199e580ba86178cb56c6e9b09f690c2369a80dc4334aa93f49c7fc`** |
| published sha256 | same value at <https://math.mit.edu/~drew/grh/> (provenance table); repo's earlier analysis records it truncated `9631b4f0…f49c7fc`; `remark.pdf` has no hash. **Hash match.** |
| extraction | `tar -xzf` → `work/lean/` (top dir `lean/`); 1.4 GB; **175,187** `.lean` files; **17,374,215** lines; no `.olean`/`.lake` shipped |

Per-part sha256 are in the work-dir receipt (`/tmp/lean-replay/work/RECEIPT.md`).

## 2. Toolchain (installed without root)

```bash
ELAN_HOME=/tmp/lean-replay/elan sh elan-init.sh -y --default-toolchain none --no-modify-path
ELAN_HOME=/tmp/lean-replay/elan elan toolchain install leanprover/lean4:v4.33.1
```

| Item | Measured |
|---|---|
| elan | 4.4.0 (`3cc76985a`, 2026-11-18) |
| toolchain install | **2 min 54 s**; at `/tmp/lean-replay/elan/toolchains/leanprover--lean4---v4.33.1`; `~/.elan` not created |
| `lean --version` | `Lean (version 4.33.1, x86_64-unknown-linux-gnu, commit 819816b2e0a3bf405af45ae5c7af2491d8f5bee6, Release)` |
| `lake --version` | `Lake version 5.0.0-src+819816b (Lean version 4.33.1)` |
| artifact `lean-toolchain` | `leanprover/lean4:v4.33.1` — exact match |

All 9 dependencies were materialized at the **exact `lake-manifest.json` revs** (shallow `git fetch <sha>`, nothing re-resolved): mathlib `0df444a360eaa60ab8c11dca51a86af692955474` (= Mathlib v4.33.1), plausible `b7eb3304…`, LeanSearchClient `5f4d51b8…`, importGraph `16f02aa7…`, proofwidgets `4be2e3d5…`, aesop `3448c0bc…`, Qq `92c15be1…`, batteries `4488d40d…`, Cli `6130a478…`.

`lake exe cache get` (pinned Mathlib cache): **1 min 35.9 s**, exit 0, 8,690 files decompressed, 6.5 GB Mathlib `.lake` (8,322 Mathlib `.olean` + dependency oleans; 7.0 GB `.lake/packages` total).

## 3. Replay build — attempted, timed, stopped cleanly

`src/Main.lean` imports `Statements` and `Supplements.Kernels.MainTheoremsAll`; the static import closure of the `Main` lib roots is **174,767 of 175,187 files (17,330,139 lines), i.e. ~99.8 % of the artifact**, and the roots import `Mathlib` (every module loads the full Mathlib environment). There is no small front end to sneak through.

```bash
cd /tmp/lean-replay/work/lean
timeout --signal=INT 5400 lake build Main > build.log 2>&1    # 90-min cap
```

| Metric | Measured |
|---|---|
| start / stop | 2026-11-21T01:59:44+01:00 → 03:00:00+01:00 (`rc=130`, SIGINT, clean stop; no orphan processes) |
| elapsed | **1:00:16 (3,616 s)** of the permitted 90 min |
| compiled | 2,576 modules in log; **2,583 `.olean` + 2,583 `.ilean`** on disk = **1.48 %** of the 174,767 closure |
| errors | **0**; 8,027 warnings (linter `unusedVariables` on generated files, not errors) |
| throughput samples | t+310 s: 280 · t+911 s: 753 · t+1511 s: 1,234 · t+2111 s: 1,700 · t+2711 s: 2,017 · t+3616 s: 2,583 |
| rate | **0.712 modules/s average**; 0.604/s over the last 20 min (declining) |
| projection | 174,767 ÷ 0.712 ≈ 245,000 s ≈ **68 h** (late rate: **81 h**) on this machine |
| CPU / memory | 6.56 of 8 cores busy on average (user 21,488.62 s + sys 2,221.53 s); 7 live `lean` workers at 3.0–7.1 GB RSS; max RSS 8.54 GB; **0 swap**; ~45 GiB RAM available, load ~16 (Mathlib-olean page pressure) |
| bytes on disk from the partial build | `.lake/build/ir` 15 GB, `.lake/build/lib/lean` 2.2 GB |

**The build did not complete**, so `Main.olean` does not exist and the final theorem was never elaborated here. No `.olean` came from the publisher or a third party — every compiled file is this run's output.

## 4. Bounded independent checks on the slice (after the stop)

| command | result |
|---|---|
| `lake env lean src/Statements.lean` | exit 0, 3.98 s, 7.18 GB RSS |
| `lake env lean src/Formalism/LogVandermondeBounds/MultinomialPowerBound.lean` | exit 0, 3.91 s |
| `lake env lean src/Formalism/RankGapBounds/RankAndGapBounds.lean` | exit 0, 3.99 s |
| `lake env lean src/Development/AutomorphicArithmetic/DedekindLFunctions/CharFamily.lean` | exit 0, 3.78 s |
| `lake env lean src/Lemmata/GeneralBFactLeftForm/Imports.lean` | exit 0, 3.71 s |
| `lake env lean src/ReciprocityTheory/…/HeightTheory/TheoremA.lean` | **exit 1**, 12.11 s: `error(lean.synthInstanceFailed)` at line 371 — because `lake env lean` does **not** apply the lakefile's `leanOptions` (`maxSynthPendingDepth=3`, `maxHeartbeats=4000000`, `--tstack=400000`) |
| `lake lean src/ReciprocityTheory/…/HeightTheory/TheoremA.lean` | **exit 0**, 14.93 s — the build-equivalent form; use `lake lean`, not `lake env lean`, for such files |
| (pre-build probe) `lake env lean src/GroundTheory/…/MultinomialWeights/Statements.lean` | exit 1: `error: unknown module prefix 'GroundTheory'` — an unbuilt in-artifact import cannot be checked, so single-file checking cannot bypass the build |

`#print axioms` works on a compiled slice theorem (this is the mechanism, not a substitute for the main receipt):

```lean
import Lemmata.GeneralBFactLeftBisAlt.Imports
#print axioms Bl.general_b_fact_left''''''''.goal1
-- 'Bl.general_b_fact_left''''''''.goal1' depends on axioms: [propext, Classical.choice, Quot.sound]
```

## 5. `#print axioms riemannHypothesis` — not run

It requires `Main.olean`; the build did not finish, so it could not be run. Exact probes:

- `lake env lean` on a file containing `import Main` + `#print axioms riemannHypothesis` → `error: unknown module prefix 'Main'` / `No file 'Main.olean' in the search path`.
- `lake env lean src/Main.lean` → `error: unknown module prefix 'Supplements'` (its own import is unbuilt).

When a build does complete, this probe is the receipt to produce; it was not reached here.

## 6. Comparator — obtained and run, but not applicable to the artifact here

| Item | Measured |
|---|---|
| pinned toolchain (v4.33.1) | **no `comparator` command** in `lake --help` |
| Lean v4.35.0 (installed into the same elan home for the trial) | has **`lake comparator`** (merged into Lean core at v4.35.0) |
| prerequisites | `/usr/bin/bwrap` present; unprivileged user namespaces OK (`unprivileged_userns_clone=1`, `max_user_namespaces=234483`); kernel 7.0.0 |
| trial run | challenge `theorem demo_arith : 1 + 1 = 2 := by sorry`, solution `… := by rfl` → `Lean default kernel accepts the solution` / **`Your solution is okay!`**, exit 0 |
| standalone `leanprover/comparator` | deprecated (merged into core v4.35.0); `lean-toolchain` = v4.35.0; **no GitHub releases**; README requires `landrun` + `lean4export` + `systemd-run`; `go` not installed, so landrun was not built |
| artifact applicability | **not run**: needs the solution module's built `.olean`/export (full build, not achieved), the artifact has no Challenge/Solution split, and the tool sits in the ≥v4.35.0 line while the artifact pins v4.33.1 |

Comparator is installable/runnable without root here; the blocker for this artifact is the missing full build, not the tool. (External context only, not this run: the Scientific American piece quotes the community as still awaiting a Comparator run, and the MIT page reports its own `lake comparator` run still in progress.)

## 7. Resource use and cleanup

- Peak `/tmp/lean-replay`: **32 GB** (elan 5.9 GB incl. two toolchains; `work/lean` 25 GB = `.lake` 24 GB + sources 1.4 GB). Root fs 646 → 614 GiB free; far under the ~80 GB stop threshold.
- `~/.cache/mathlib` (440 MB, cache-tool metadata) removed; the 14 parts + joined `lean.tar.gz` (~458 MB) deleted after hashing; artifact sources, `.lake` and the work-dir receipt retained.
- The receipt lives in the work dir (`/tmp/lean-replay/work/RECEIPT.md`, ephemeral `/tmp`) and is durable here.

## 8. Verified vs not

| Claim | Status |
|---|---|
| bytes are the published artifact | **verified** (size + sha256 match published) |
| pinned toolchain installs without root | **verified** (versions/commit recorded) |
| pinned Mathlib cache downloads/validates | **verified** (8,690 files, exit 0) |
| real artifact modules elaborate | **verified on a bounded slice** (5 exit-0 checks + 1 `lake lean` rescue) |
| full artifact compiles | **not verified** — stopped at 1.48 % after 60 min; measured projection 68–81 h |
| `riemannHypothesis` accepted by the kernel | **not verified here** |
| `#print axioms riemannHypothesis` | **not run** (no `Main.olean`) |
| Comparator runs on this machine | **verified on a toy proof** |
| Comparator judged this artifact | **not run** |

## 9. Honest conclusion

The claim that "a real Lean replay needs the toolchain installed" undersells the wrong thing: the pinned toolchain and Mathlib cache install and verify in **~5 minutes** with no root, and real artifact source files elaborate. The real cost is **the replay build**: `lake build Main` needs ~99.8 % of the 175,187 generated modules, each importing Mathlib, and on this 8-CPU/62 GiB machine it sustained **0.71 modules/s**, projecting to **~68 h (81 h at the late-hour rate)**. A 90-minute box cannot complete it; this run stopped cleanly at 60 min once the projection was measured. On this host a full replay is a ~2–3 day build (or a large-machine run), and higher parallelism needs well over 62 GiB RAM to avoid Mathlib-olean page pressure.

What this receipt does assert: the artifact is byte-verified, the pinned environment reproduces, a bounded slice elaborates (with the `lake env lean` vs `lake lean` caveat), `#print axioms` works on compiled slice theorems, and Comparator is installed and runs here. It asserts **nothing** about whether `riemannHypothesis` compiles or is true.

**Exact commands used** are inline above; the full per-step log, per-part hashes and sample table are in `/tmp/lean-replay/work/RECEIPT.md` and `/tmp/lean-replay/{build.log,samples.txt,build-timeline.txt,build-resources.txt}` on the machine that ran this.

## 10. Resuming or completing the replay (operator)

The measured build state lives in a temp workspace, so on this machine `/tmp` is
ephemeral. To run the replay to completion (expected 68–81 h on this 8-core box;
less on a machine with more cores and >16 GiB RAM headroom), keep the workspace
on durable storage and resume from the retained `.lake`:

```bash
# durable workspace + verified sources (see §2 for the 14-part sha256)
export ELAN_HOME="$HOME/.local/share/peerforge-lean/elan"   # installs without root
curl -sSf https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh | sh -s -- -y
"$ELAN_HOME/bin/elan" toolchain install leanprover/lean4:v4.33.1
mkdir -p ~/peerforge-lean/work && cp -a <artifact-sources> ~/peerforge-lean/work/lean
cd ~/peerforge-lean/work/lean
"$ELAN_HOME/bin/lake" exe cache get          # pinned Mathlib cache
"$ELAN_HOME/bin/lake" build Main 2>&1 | tee build.log
# on completion, produce the kernel receipt:
cat > Axioms.lean <<'EOF'
import Main
#print axioms riemannHypothesis
EOF
"$ELAN_HOME/bin/lake" env lean Axioms.lean
# expected: no 'sorryAx'; the standard Lean axioms propext / Classical.choice /
# Quot.sound are the acceptable floor — record exactly what is printed.
```

Then write the receipt: `python3 -m adverge.assurance.receipt ...` over the
artifact and the checker output, and verify it on a second host with
`python3 verify_assurance_receipt.py verify receipt.json --artifact-dir ...`
(see `docs/assurance.md`). A different host is the only thing that closes the
"cross-machine" layer; this document records the single-host measured facts and
does not claim the full replay completed.

