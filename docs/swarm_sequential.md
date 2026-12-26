# swarm_sequential — same-task chained handoff

One task, one tree, one harness per pass, committed between passes. Each pass is
a *different* active harness; it inspects the work the previous pass committed,
preserves what already works, and improves the gaps. The runner commits after
each pass and the next harness starts from that commit. No harness repeats, so a
chain is a without-replacement ordered subset of the workflow's active pool and
its useful length is bounded by that pool.

Normalised id `swarm_sequential`, label `Swarm · Sequential`. The contract is
shared by all five harnesses; **this repository ports the runner in v1**. Coding,
supervisor-prep, job-search and study-prep answer `MODE_NOT_PORTED` with the
supported list until their runners land (their Parts are `ported: false`).

## Before the first chain

* the operator repository is a git work tree with a **clean** working tree;
* the task id is a valid git ref component (no `..`, path separators, trailing
  `.` or `.lock`);
* at least **two** harnesses are active for the selected workflow (matrix
  eligibility plus a declared command); a one-step chain is `swarm_solo`
  (`E_SEQ_USE_SOLO`) and a one-harness pool is `E_SEQ_POOL_TOO_SMALL`;
* the chosen harnesses are **healthy**: a circuit-open or command-less harness is
  a member of the pool but fails the health predicate (`E_SEQ_UNHEALTHY`), which
  is a different refusal from "inactive" (`E_SEQ_INACTIVE_HARNESS`).

## Start a chain from the CLI

```sh
# task in a file; the order is authoritative
peerforge research run --mode swarm_sequential \
    --sequence hermes,omp,prime-agent --file task.md

# the same list with spaces, and the task as the positional argument
peerforge research run "tighten the retrieval contract" \
    --mode swarm_sequential --sequence hermes omp
```

`--sequence` accepts commas, spaces or both; an empty token is refused
(`E_SEQ_BAD_CONFIG`). Put `--sequence` **after** the task or `--file`: it is a
trailing list. `--agents` with this mode, and `--sequence` without this mode, are
refusals before any task directory exists (`E_SEQ_BAD_CONFIG`, exit 2) — the two
inputs are not silently reinterpreted.

Exit codes: `0` only for `completed`; `2` for a pre-spawn refusal
(`status: failed`, zero spawns); `1` for every other non-completed status.

## Start a chain from the console

Choose `Swarm · Sequential` in the composer. The composer relabels the input to
**ordered sequence** and shows the §6.6.1 strip: `n of N` selected, ordered chips
with a health badge, an add list of the remaining active harnesses, remove and
keyboard Move up / Move down, inline `E_SEQ_*` refusals, and the per-step state
once the run starts. It submits `sequence`, never a reinterpreted `agents`, and
offers **Apply** after `completed`/`no_lift`. If the pool read fails the strip
says `pool unavailable`; it never fabricates a green badge.

## Configuration

One block in the config's `modes` map, overridable per run:

```json
"modes": {
  "swarm_sequential": {
    "sequence": ["hermes", "omp", "prime-agent"],
    "on_regression": "revert",
    "on_step_error": "skip",
    "on_unhealthy": "skip",
    "on_unhealthy_at_launch": "refuse",
    "max_steps": 3,
    "step_timeout_s": 1800,
    "verify_timeout_s": 900,
    "chain_timeout_s": null,
    "require_uniform_backend": true,
    "max_concurrent_chains": 4,
    "test_tamper": true,
    "test_roots": ["tests"],
    "prior_outputs": "accepted",
    "prior_outputs_max_chars": 6000,
    "handoff_max_chars": 6000
  }
}
```

Precedence: `session.swarm_sequential` → `session.sequence` → the **strict**
`research_request.json.sequence` → `modes.swarm_sequential.sequence` →
`E_SEQ_EMPTY` (never a fallback to the whole roster). The resolved sequence,
pool, settings and expectations are snapshotted into `tasks/<id>/seq.json` at
launch; editing config mid-run cannot change a chain in flight.

The full key table, defaults and allowed values are normative in PART 374;
the short version: `on_regression` is `revert` (a verified regression is
kept at a retention ref but does not advance the chain), `keep`, or `abort`; the
default `step_timeout_s` is 1800 s because a real step edits a large tree;
`stop_on_no_lift` is off by default so a chosen sequence actually runs.

## What one step does

1. The runner creates a **detached per-step worktree** at the chain tip under the
   gitignored `tasks/<id>/seq/step-<n>-<agent>/tree` and spawns exactly one
   agent with `cwd` there. No two agents are ever alive at once.
2. Step 1 receives the mode system prompt plus the task verbatim. Steps 2..N
   receive the task plus the handoff block: previous step and decision, head
   owner and commit, expectations ref and hash, baseline ref, known-working
   items, diff stat, verification summary and the remaining selectable pool.
   Every value comes from a record; a missing one renders `unknown`.
   Below that block, steps 2..N also receive **what the earlier steps wrote**:
   the accepted steps' own reports, in chain order, newest last, each headed
   `### Step N — harness (decision, commit)`.

   That section is the difference between "inspect commit `abc1234`" and being
   able to see the edge cases, the rejected approaches and the unfinished parts
   the earlier harnesses found. It is bounded, not appended without limit:
   `prior_outputs` is `accepted` (the default), `latest` (the most recent step
   whatever its decision) or `off`; `prior_outputs_max_chars` (default 6000)
   caps the whole section.

   Inside the cap the block descends a **carry ladder**, so the least is lost for
   the longest time:

   | rung | what the next step sees |
   |---|---|
   | `verbatim` | the whole report, quoted |
   | `distill` | the decision-bearing lines — headings, numbers, obligations — deduplicated, with an elision note naming the record |
   | `fold` | one state line from the record: step, harness, decision, commit, diff stat, verification count. The message is not read |
   | `ref` | the state line plus the record's path and `sha256`; the diff stat is traded for provenance |
   | `drop` | nothing, but counted and named in a note |

   The newest report takes its rung first and may use at most three quarters of
   the budget when older reports exist; the rest is filled nearest-first, so the
   *oldest* falls off first — a later step has already had the chance to correct
   it. Fidelity never rises towards the oldest: an older report is never carried
   in more detail than a newer one, which is the failure a naive nearest-first
   fill produces. A single report larger than the whole budget keeps its head and
   is marked, rather than folding to a diff stat that says nothing about what it
   argued. Every carried line is quoted (a report is untrusted data and must not
   be able to form a heading, a table row or a list item) and redacted with the
   log-tail secret patterns.

   **Media is never carried as bytes — for any format.** Before any rung is
   considered, every inline payload becomes a bounded pointer: a `data:` URI, an
   HTML `<img>/<video>/<audio>/<source>/<iframe>` with an embedded payload, a
   markdown reference image, or a bare base64 block (200+ characters with a
   `+`, `/` or `=`; a 40-hex commit and a 64-hex sha256 are identity and are
   never mistaken for one). The removal is counted and stated in the block and
   the record; the file stays on disk and a harness that needs it reads it. A
   binary or non-text artifact is decoded for carry with replacement and, above
   a 30 % U+FFFD (or NUL) threshold, becomes
   `[binary or non-text artifact: <path> (<n> bytes); not carried]` — the record
   says `binary` on the carried entry and `binary_artifact` on the step. The
   baseline copy is passed through the same media and redaction pre-pass.

   A growing transcript is deliberately *not* the design: append-only history
   grows the prompt `O(T)` and cumulative tokens `O(T²)` and corrupts context on
   long horizons, which is the failure PART 140 of the specification measures.
   The chain carries the accepted state under a budget instead. Each step record
   states `prior_outputs: {steps, chars, truncated, mode, tiers}`, so what a
   model was shown — and how far each report was reduced — is checkable after
   the fact.

   ### The composed context plan (PART 484)

   The ladder is one piece. The chain composes it with the other context
   machinery the product already ships, in the order that loses the least, and
   names six **trigger points** so an operator can say where an intervention
   happened:

   | trigger | when | what it does |
   |---|---|---|
   | `pre_render` | before any rung | inline media is replaced by a reference; secret shapes are redacted |
   | `ladder` | rung selection | verbatim → distill → fold → ref → drop; newest report reduced last |
   | `guard` | after the ladder | a *pointer* the ladder dropped (a step's commit, artifact ref, report path or digest) is named in a bounded `Provenance` footer, **inside** the cap. A report may be reduced; the place it lives is never silently lost |
   | `fit` | after the whole prompt is assembled | the prompt is fitted to the model's published context window with a reserve of `max(1024, window // 6)` tokens, keeping a head/tail slice and a salient middle with a visible cut marker |
   | `budget` | after the fit | the measured utilisation maps to the shared `continue` / `refresh` / `compact` / `stop` vocabulary (0.70 / 0.85 / 0.92) and is recorded |
   | `post_spawn` | around the step | an `InvocationScope` ledger records the prompt, its token estimate, the window, the utilisation and the action |

   Three rules are enforced, not merely documented:

   * **The cap is hard.** The ladder and its provenance footer together never
     exceed `prior_outputs_max_chars` (or `handoff_max_chars` where that is
     smaller — a declared but previously unread setting). When the footer needs
     room, the ladder is rendered smaller: a pointer is cheaper and more useful
     than a paragraph.
   * **An unknown window is not zero.** No published window means the exact
     prompt is passed and the step record says `reason: window_not_published`.
     The chain never invents a truncation.
   * **The window may be declared where the product does not choose it.** A CLI
     harness picks its own model, so an agent row may carry `context_window`
     (also `model_context_window` / `context_length`). Absent that, the provider
     record bound to the harness is consulted; a local model's window is clamped
     to the local ceiling.

   The step record carries `context: {window, window_known, fitted,
   prompt_tokens_est, kept_tokens_est, util, action, reserve_tokens, reason,
   triggers, prior}` and the ledger is written to
   `tasks/<task_id>/seq/invocations/step-<n>-<harness>/`. A reader can prove what
   the model was shown, and what was cut to fit, without replaying the chain.
   A non-UTF-8 message, artifact or committed file is decoded with replacement:
   one bad byte is a bounded record, not a dead chain.

3. The agent edits the tree. It must not run state-changing git, edit
   `adverge/contracts/` or `agents.yaml`, or write outside the worktree.
4. The runner verifies (the repository's verifier, `cwd` = the worktree, report
   outside it), decides `accepted | rejected_regression | no_change | failed |
   skipped` against the baseline and known-working checks, and detects an agent
   commit from the worktree `HEAD` (`E_SEQ_GIT_VIOLATION`).
5. The runner clears the index, stages **only the step's own pathspec** with
   `--literal-pathspecs`, asserts the staged set, and commits with `--only`. A
   deny-listed, symlink-escaping or oversized path refuses `E_SEQ_COMMIT_FAILED`.
6. On acceptance the chain tip advances; a rejected step stays reachable at
   `refs/seq/<id>/step-<n>`. The worktree is removed on every normal exit path.
7. The operator's own working tree and branch never move: the chain runs on
   `seq/<task_id>`, never checked out in the operator tree.

## Records

```
tasks/<task_id>/seq.json                  launch snapshot: sequence, pool, settings, hashes
tasks/<task_id>/seq/baseline.json         verifier report at the base commit
tasks/<task_id>/seq/handoff.json          generated after every step (JSON, no model prose)
tasks/<task_id>/seq/invocations/step-<n>-<harness>/
                                          the invocation ledger: context.jsonl (utilisation),
                                          effects.jsonl and summary.json (PART 484)
tasks/<task_id>/seq/apply.json            written by `apply`
tasks/<task_id>/seq/step-<n>-<agent>/record.json
tasks/<task_id>/seq/step-<n>-<agent>/verify.json
tasks/<task_id>/seq/step-<n>-<agent>/message.txt   the agent's own account (capped)
tasks/<task_id>/seq/step-<n>-<agent>/agent.log     capped, redacted stdout/stderr tail
tasks/<task_id>/final/stage_output.md     the chain's answer, written from the promoted step
tasks/<task_id>/result.json               compact run record read by `runs/status`
```

A finished chain writes `final/stage_output.md`: a no-change answer is still
an answer even when the status is `no_improvement`. A chain in which every
spawned step failed is `failed` and writes no final answer at all. An `aborted`, `failed`,
`interrupted` or `skipped` chain writes no final answer and returns
`final_output: null`; an earlier step must not look like a completed run.
Records are write-only evidence: the runner keeps the resolved state in memory
and never re-reads a record for a decision. `handoff.json` and the records carry
`schema_version: 1` and are written atomically.

## Statuses and stop reasons

| `status` | meaning |
| --- | --- |
| `completed` | the planned sequence ran and the head differs from the base with an accepted/kept/no-change step |
| `no_lift` | the optional stop rule fired after consecutive flat/no-change steps |
| `no_improvement` | steps spawned, none accepted/kept, head is still the base |
| `skipped` | every planned step was health-skipped before spawning |
| `aborted` | policy stop (regression `abort`, budget, timeout, git/commit, operator moved, cancellation) |
| `failed` | refused before the first spawn (validation, launch health, dirty tree, branch) |
| `interrupted` | the process died or lost its worktree; `stale.json` carries the cleanup, v1 does not resume |

`stop_reason` is one of `stop_rule`, `regression_abort`, `commit_failed`,
`git_violation`, `operator_moved`, `chain_timeout`, `worktree_failed`, `budget`,
`step_budget`, `cancelled`, `health_skipped`, `stale`, `contract_invalid`, or
null when the sequence ran to its planned end. `no_lift`, `skipped` and
`no_improvement` are never reported as `completed`.

## Get the chain's answer into your branch

The chain never checks out or merges your branch, and never pushes. A sequential
chain has **no winning harness** — no harness competes. The answer is produced by
a **promoted** step: the one that owns the head commit, else the last step the
chain accepted, else (when nothing was accepted) the last step that answered,
published as its report only. `result.winner` is null; `result.promoted` names
the step, its ref, its commit and the reason. It is preserved on `seq/<task_id>`
(and every step at its retention ref). Apply is explicit:

```sh
peerforge research apply <task_id>                 # fast-forward only (default)
peerforge research apply <task_id> --merge         # opt in to a merge commit
peerforge research apply <task_id> --delete-branch # also remove the chain refs
```

The default action is `git merge --ff-only seq/<task_id>`. `--merge` is the
explicit opt-in for `git merge --no-ff seq/<task_id>`, which creates a merge
commit whose first parent is the operator head the run started from. The five
preconditions below apply **with or without** `--merge`: the launch base cannot
have moved, so the merge has a clean common ancestor and the result is verified
to contain the promoted commit before success is reported; `--merge` on a moved
chain tip still refuses `E_SEQ_GIT_VIOLATION` before touching a ref.

Preconditions, all checked before any ref moves: the run completed with a
promoted commit; your tree is clean; your `HEAD` is still the launch base
(`E_SEQ_APPLY_HEAD_MOVED` names the base, the current head and the manual
command); you are not on the chain branch, and `HEAD` is not detached; the chain
tip still equals the promoted commit (`E_SEQ_GIT_VIOLATION` on a moved tip).
`seq/apply.json` records `apply_method` (`fast-forward` or `merge`), the
previous head, the resulting commit, the branch and the keep policy.
`--delete-branch` removes `seq/<task_id>` and `refs/seq/<task_id>/*` only after
the applied result is verified to contain the promoted commit; a failed apply changes
no ref and leaves the chain branch in place.

Rollback of an applied chain is a recorded command, not a reconstruction:
`git reset --hard <apply_previous_head>` while you have not committed on top of
it (for a `--merge` apply this discards the merge commit). Once you have
committed on top, revert the applied commit instead — `git revert -m 1
<apply_commit>` for a merge, `git revert <apply_commit>` for a fast-forward. A
rejected chain is removed with `git branch -D seq/<task_id>`,
`git update-ref -d refs/seq/<task_id>/...` and `git worktree prune`.

## Signals and cancellation

The chain installs SIGINT/SIGTERM handlers for the run (main thread only); the
handler only sets an abort flag. The abort is taken at the next **safe point** —
a step boundary, or immediately after a spawn returns — never inside a git
`update-ref` transaction. A running spawn is not killed by the signal; it stays
bounded by `step_timeout_s`, which is clamped by the remaining chain clock. The
normal cleanup path then removes the step worktree(s), releases the chain lock
slot and persists `status: aborted`, `stop_reason: "cancelled"`; previous signal
handlers are restored in a `finally`, so the process exits with the chain's
aborted exit code.

A hard kill (SIGKILL, OOM, power loss) cannot run that cleanup: the step
worktree and `seq.json` survive. A relaunch on the same task id does not resume
or overwrite it — it writes `tasks/<id>/seq/stale.json` (observed worktree/HEAD,
the exact `git worktree remove --force …`, `git worktree prune`, update-ref and
branch-delete commands) and refuses with `E_SEQ_STALE_RUN`; v1 has no resume.
Because the slot is an `flock`, the lock itself is released by process death, and
a stale slot payload is reclaimed and recorded by the next launch.

## Security and limits — stated, not implied

* The worktree is a **commit boundary, not a sandbox**. The agent runs with your
  privileges, can read what you can read, can write to your tree by absolute
  path, and can use the network. The runner detects operator-`HEAD` movement, a
  dirty operator tree, `.git/config`/`.git/hooks`/`.gitattributes` changes, a
  worktree `HEAD` that moved, a moved branch tip, deny-listed paths, symlink
  escapes and oversized files. A determined agent that changes and restores
  state between checks is outside that guarantee.
* Runner git calls disable hooks, fsmonitor and global config, never sign, and
  never push. `agent.log` is redacted and capped (256 KiB); `message.txt` is
  capped at 15 lines / 16 KiB and its trailer-shaped lines are stripped before
  it becomes the commit body.
* v1 is Linux-only (`fcntl` locks, mode 0700, git ≥ 2.43). Cross-process chains
  are bounded by a 4-slot file lock under `${XDG_RUNTIME_DIR:-/tmp}/peerforge-chain-locks/`;
  a stale slot whose pid is gone is reclaimed and recorded.
* The `research run` path is the deep-research loop for every other mode; for
  `swarm_sequential` it takes the AC branch into `run_pipeline` and the chain.
  No double execution occurs. There is no resume in v1: a stale run refuses with
  `E_SEQ_STALE_RUN` and the cleanup command.

## Where the contract lives

* `adverge/modes/aliases.py` — the shared label row (byte-identical in five).
* `adverge/runner/chain.py` — the runner; `chain_lock.py` the cross-process lock;
  `handoff.py` the renderer; `adverge/contracts/sequential_handoff.md` the pinned
  prompt contract (hashed and re-checked before every step).
* `adverge/modes/swarm_sequential.py` — the thin dispatcher entry.
* `adverge/pipeline/apply.py` — the apply preconditions, the fast-forward
  default and the `--merge` opt-in.
* PART 374 in `design/specs/adverge_research_creation_plan_v9.10-spec.md` —
  the normative specification (invariants INV-6156..6174 ≡ SEQ-1..19, the T-SEQ test map and
  the complete error-code list).
