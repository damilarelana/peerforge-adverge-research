# Manual QA — `swarm_sequential` (2026-11-19)

**Scope.** The chained-handoff mode shipped in v9.10.14: the console sequence
strip, the production entry point (`research run --mode swarm_sequential
--sequence …`), the on-disk records, the status surfaces and `research apply`.
This is an executed test record, not a plan: every row below was run against the
merged tree, with a real HTTP server, a real browser engine and real git
repositories — except row 17, which is an automated pytest re-test added after
this pass and is labelled as such in its own section.

**Environment.**
- Merged `main` of this repository (identity `BUILD_INFO.json` in the 9.10.14
  package records the commit the QA ran on).
- A throwaway local clone with an `agents.yaml` of four fake harnesses (a shell
  script that appends one line to a file in its cwd; no model, no network).
- `peerforge serve` bound to `127.0.0.1:8595` (composer QA) and the clone at
  `127.0.0.1:8597` (console end-to-end), started from the repository root.
- Playwright Chromium 156, 1440×1000 viewport, service workers blocked so the
  browser read the shipped files rather than a cached shell.
- Python 3.12, git 2.43. No test used a simulated backend: the mode spawned the
  real chain process, which created real worktrees and real commits.

## Results

| # | What was exercised | Expected | Observed |
|---|---|---|---|
| 1 | Research destination, default mode | strip hidden | hidden, no console errors |
| 2 | Mode `Swarm · Sequential` selected | strip appears, pool read from the membership + registry surfaces | `Sequence: 0 of 6`, add list of 6 roster harnesses, submit disabled with `select at least two harnesses; one is swarm_solo (E_SEQ_USE_SOLO)` |
| 3 | Add three harnesses | ordered chips `Step 1..3`, renumber, disabled submit becomes enabled | chips ordered, `Sequence: 3 of 6`, submit enabled, selected entries disabled in the add list |
| 4 | Move up / remove | order and step numbers follow the control | second chip moved to step 1, labels renumbered, no stale index |
| 5 | Switch to another mode | strip and ordered-sequence label disappear | hidden; `Agents (blank: the pool)` restored |
| 6 | Font/layout consistency | no new type sizes, no horizontal overflow, padding kept | strip uses the shipped ramp only (9.5 px summary, 10.5 px controls, 12.5 px body), `document.scrollWidth <= innerWidth`, chips wrap inside the composer column |
| 7 | CLI chain, launch refusals | named refusals before any spawn | `E_SEQ_BAD_CONFIG` (task dir not gitignored), `E_SEQ_DIRTY_TREE` (untracked config), exit 2, zero spawns, no branch |
| 8 | CLI chain, three harnesses | three ordered spawns, commits between passes, operator branch untouched | `status: completed`, steps 1–3 `accepted` in sequence order, branch `seq/<id>` at `80d604a`, operator `HEAD` unchanged at the launch base, tree clean, `verification: unverified` (no verifier configured — not claimed as passed) |
| 9 | Records | `seq.json`, `baseline.json`, `handoff.json`, per-step `record.json`/`verify.json`/`message.txt`/`agent.log`, `result.json` | all present; step 2's `base_commit` is step 1's commit; `remaining_pool_after` shrinks each step |
| 10 | `research apply <id>` | fast-forward only, `apply.json`, refusal when the operator moved | fast-forwarded `main` to the winner commit, `apply.json` carries previous/apply commit and branch; second apply refused `E_SEQ_APPLY_HEAD_MOVED` with base, current head and the manual command |
| 11 | Console reload after a CLI chain | the finished chain is not invisible | strip hydrates `Sequence: 3 of 6`, chips `accepted`, `Apply — Fast-forward to 80d604a`, `Chain completed · 3 spawned · 0 skipped · winner prime-agent` |
| 12 | Console Apply after a moved operator head | refusal text, no ref moves | `POST /research/apply → 409`, inline `Apply refused: the operator's HEAD moved … manual command`, branch and HEAD unchanged |
| 13 | Console end-to-end run (task → plan approval → run → terminal → apply) | the composer drives the real chain and applies it | `POST /research/ask → 202`, plan approved, chain `completed` with 3 accepted steps, `POST /research/apply → 200`, `applied at 62fa7ae51852 · branch kept`, operator `main` fast-forwarded to the winner |
| 14 | i18n | no hard-coded English in the strip; en/fr parity | all strip strings through `research.ask.sequence.*`; `453 keys each`; `tests/test_part346_docs.py` green |
| 15 | Pool honesty | only harnesses the chain can resolve are offered | **finding F1**: a matrix cell with no `agents.yaml` command (`pi`) was offered as healthy and then refused by the chain (`E_SEQ_UNKNOWN_AGENT`). Fixed: the strip intersects the membership surface with `GET /api/v3/agents/status`; re-tested — `Sequence: 3 of 4`, `pi` absent. |
| 16 | All five destinations, font ramp and overflow | the shipped five-step ramp only, no horizontal scroll | Research / Runs / Library / Observatory / Settings each render with exactly `9.5, 10.5, 12.5, 15, 21 px`, `scrollWidth <= innerWidth`; the chain result appears in Runs and Research, no new panel, no second navigation |
| 17 | Automated re-test (pytest, not a browser pass): `research apply --merge`, and SIGINT/SIGTERM on a real chain subprocess | a merge commit whose first parent is the old operator head and whose tree contains the winner; the signal abort persisted as `aborted`/`cancelled`, no worktree left, lock released | `tests/test_sequential_apply.py` 30 passed, `tests/test_sequential_signals.py` 3 passed (SIGINT and SIGTERM each: exit 1, `result.json` `status: aborted` / `stop_reason: "cancelled"`, step not committed, step worktree gone, second lock acquisition succeeds; SIGKILL: `E_SEQ_STALE_RUN` + `seq/stale.json` cleanup) |

| 18 | Native Tauri/WebKit window (the packaged binding) against the final console | opens the same console, renders the strip with the shipped type ramp, no overflow | binary `native-gui/window/target/release/peerforge-window` with `PEERFORGE_URL=http://127.0.0.1:8598` opened at 1440×900 on monitor 0 (`DP-0`, geometry 60,122); the hydrated chain strip and Apply rendered identically to Chromium; no console/page errors |
| 19 | Two-monitor placement | the window can live on either X11 monitor and keeps rendering | moved to monitor 1 (`HDMI-0`, 1920×1080) with `wmctrl -r … -e`; geometry (2610,132 1440×900) and a full-desktop capture confirm the same UI on the second monitor. Placement is compositor-decided; this records where it opened, it does not claim a fixed monitor |

## Findings and dispositions

* **F1 — the strip offered harnesses the chain cannot resolve** (matrix cell
  without a declared command). Fixed in `fix(ui)` and pinned by the strip's node
  harness (a matrix-only `ghost` harness must not appear).
* **F2 — a chain started from the CLI was invisible in the Research destination
  after a reload** (the reader's "latest" only globbed `research_session.json`).
  Fixed by the newest-wins chain/session reader plus composer hydration; pinned
  by `tests/test_sequential_status_latest.py` and re-tested in rows 11 and 13.
* **F3 — pre-existing native-WebKit source-type label overlap at 1440 px.**
  In the native window the SOURCE TYPES row draws its labels on top of each
  other at this width. It reproduces with `swarm_convergence` selected and the
  Options disclosure open (no sequential strip present), so it is not caused by
  this work and no font/CSS rule was changed here. Recorded for the next pass
  rather than "fixed" blind.
* No other defect was found in the exercised surfaces.

## Automated re-tests after this pass (row 17)

Row 17 is **pytest, not a second browser pass**, and it was added after the
manual rows above to close two v1 residuals. It proves only what it asserts:

* `research apply --merge` runs `git merge --no-ff`; `apply.json` records
  `apply_method: "merge"` and the resulting commit; the merge commit's first
  parent is the old operator head and its tree contains the winner; the result
  is verified to contain `winner.commit` before success is reported and before
  `--delete-branch` deletes `seq/<id>` / `refs/seq/<id>/*`; a moved operator head
  still refuses `E_SEQ_APPLY_HEAD_MOVED` before any ref moves. The console's
  apply route still exposes the default fast-forward only — no `--merge` control
  was added to the console, so no console merge is tested or claimed.
* A real chain subprocess that receives SIGINT or SIGTERM exits with the
  persisted `status: aborted` / `stop_reason: "cancelled"`, the step is not
  committed, no `step-*/tree` worktree survives (asserted in the records and in
  `git worktree list`), and the chain lock slot can be acquired again. SIGKILL
  is the contrast case only: the leftover worktree survives and a relaunch on the
  same task id refuses `E_SEQ_STALE_RUN` with `seq/stale.json` cleanup commands.

## Artifacts

| Screenshot | Shows |
|---|---|
| [`images/swarm-sequential-strip-selected.png`](images/swarm-sequential-strip-selected.png) | four chips, health + step badges, add row, no overflow |
| [`images/swarm-sequential-strip-completed.png`](images/swarm-sequential-strip-completed.png) | hydrated completed chain, accepted chips, Apply target |
| [`images/swarm-sequential-strip-apply-refused.png`](images/swarm-sequential-strip-apply-refused.png) | moved-HEAD refusal rendered inline, no silent retry |
| [`images/swarm-sequential-console-completed.png`](images/swarm-sequential-console-completed.png) | the console end-to-end chain result in the Research destination |
| [`images/swarm-sequential-console-applied.png`](images/swarm-sequential-console-applied.png) | `applied at 62fa7ae51852 · branch kept` |
| [`images/swarm-sequential-native-strip.png`](images/swarm-sequential-native-strip.png) | the native Tauri/WebKit window on monitor 0 showing the hydrated chain strip |
| [`images/swarm-sequential-native-monitor2.png`](images/swarm-sequential-native-monitor2.png) | the same window moved to the second X11 monitor (1920×1080) |

## Not covered by this record

* The native Tauri window was opened and captured, but not driven by synthetic
  pointer input: its mode selection was forced in a throwaway clone so the strip
  could be photographed without clicking. The packaged window binary is present
  in the package (`scripts/build_deb.sh` reports it).
* Two-monitor placement was exercised by moving the window and capturing the
  desktop; it was not repeated across restarts, so placement remains
  compositor-decided rather than pinned by this record.
* No real model harness was called (by design): the chain's model-facing path is
  the same `spawn_member` used by every other mode, and the fake harness exercises
  the process, edit, verify, commit and record path this mode adds.
