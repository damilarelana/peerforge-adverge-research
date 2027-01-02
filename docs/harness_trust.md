# Harness trust

What this repository assumes about a member of its pool, what it measures instead
of assuming, and where the guarantees stop.

The premise of adversarial convergence is that **every** member is flawed. That
premise is only useful if a member cannot silently remove itself from the
adversarial set — by never answering a critique, by copying a peer's draft, by
being one model behind six launchers, or by being a vendor that has been ruled
out entirely. This document is the operator contract for `adverge/integrity/harness_trust.py`
(PART 413, PART 414, PART 415) and for the places that ask it. PART 417's
revision comparison lives beside it in `adverge/integrity/fidelity.py` and is
§13 here; PART 418's verifier receipts live in `verify_receipt.py` and are §14.
PART 419 adds the declared-requirement measurement and the corrupted-copy
control, both in §15. PART 420 adds the tone and movement measurements, the
chain's step receipts and the provenance audit, in §16. PART 421 adds the
filesystem sandbox and the critic canary, in §17.

**Read §12 first if your question is whether the gate itself can be trusted.**
Every section below is a measurement performed by this module; §12 is the check
that the module performing them is the module that was committed, which is the
one thing none of the measurements below can establish about themselves.

## 1. The excluded vendor

One module decides what "excluded" means. Every gate in this tree asks it, and
[`BANNED_AGENTS.md`](BANNED_AGENTS.md) is the record of the policy: the closed
set, the surfaces that enforce it, and the reasons it exists — the observed
failure taxonomy (bluffing past gaps, acting before the vote, weakening inside a
"cleanup", hedging, local-pattern tunnel vision, dropping a task over a minor
conflict) with the gate here that answers each shape. That record is a taxonomy,
not a benchmark: it is cited so the ban is legible, never as a measurement.

| Gate | File | When it refuses |
| --- | --- | --- |
| registry load | `adverge/agents/registry.py` | the entry is loaded but marked `available: false` with `unavailable_reason: prohibited_vendor:<field>` |
| run dispatch | `adverge/runner/engine.py` | the run halts with `error: prohibited_harness` and every offending entry listed in `violations` |
| provider record | `adverge/routing/provider_store.py` | `RecordError(code="prohibited_vendor")` on `provider`, `id`, `base_url`, `model`, or any listed model |
| agent pool | `adverge/agent_pool/validator.py` | `validate_pool` / `validate_text` answer `banned_agent_in_pool` |
| config | `adverge/config/validator.py` | `banned_agent_in_config` |
| architecture invariant | `adverge/architecture/invariants.yaml` | a task workspace may not carry the identifier |
| lessons | `adverge/learning/lesson_capture.py` | a lesson that names the vendor is rejected, so it cannot be replayed into a later prompt |
| repo audit | `scripts/harness_purge_audit.py` | five numbered statements, eight report fields, plus the anchor used: no active identifier (or unreadable file, scan root, live-spec shape), no prohibited roster entry, no prohibited preset, a working identity module, and the sealed trust plane (§12) |

### What counts as excluded

| Surface | Example | Verdict |
| --- | --- | --- |
| harness id | `claude-code`, `deepseek-flash-claudecode`, `claudecode` | rejected: excluded vendor |
| command | `claude -p`, `zsh -c '… deepseek-flash-claudecode'` | rejected: excluded vendor |
| model id | `claude-sonnet-4-5`, `anthropic/claude-3-5-sonnet` | rejected: excluded vendor |
| provider id / host | `anthropic`, `https://api.anthropic.com` | rejected: excluded vendor |
| credential variable | `ANTHROPIC_API_KEY` (on a scanned field) | rejected: excluded vendor |
| retired names | `deepseek-pro-claude`, `codex`, `agy` | rejected: retired identifier |
| **wire protocol** | `anthropic-messages`, `anthropic-native`, `anthropic-xml` | allowed: protocol name |
| **API path in prose** | DeepSeek's documented `/anthropic` path | allowed: protocol path |
| **historical attribution** | a published result that named an assistant | allowed: provenance record |

The protocol row is deliberate and is the only exemption: `anthropic-messages` is
a JSON envelope. A non-excluded model reached through an Anthropic-compatible
gateway is a protocol choice, not a vendor dependency. The distinction is
enforced, not documented: `scan_prose` (used by the audits) removes protocol
tokens before it looks, while `prohibited_name` (used by the registry, the
provider store and the pool assessment) does not — a *field* carries an identity,
not a shape.

### What the operator does when a gate fires

1. `peerforge doctor` and the console's Integrity panel name the file and the
   field.
2. Edit the entry. A renamed harness that still invokes the binary is refused at
   the command scan, so renaming alone does not clear the gate.
3. `python3 scripts/harness_purge_audit.py` re-checks the whole tree, including
   the live specification, in one pass.

## 2. Independence is counted in models, not in harnesses

`assess_pool` reports:

* `members` — how many cells will spawn;
* `families` — model family → harnesses. A family is the first name segment of
  the model id (`deepseek-chat`, `deepseek-reasoner` and `deepseek/deepseek-flash`
  are one family);
* `routes` — provider (or endpoint host) → harnesses;
* `independent` — the number of distinct families. **This is the number a
  convergence floor compares against, not `members`.**;
* `unknown_model` — members whose record and argv declare no model.

A pool with `independent < integrity.min_model_families` (default 2) is a
**monoculture**: a run over it can generate, verify and produce a final artifact,
but it cannot be recorded as `adversarial`. Its `run_class` is `unaudited`, its
verdict is at best `verification_only_pass`, and
`result.integrity.reasons` names `monoculture`.

That is the answer to the risk this layer exists for: after a vendor is removed,
the remaining harnesses may all reach the *same* endpoint. One poisoned model
would then capture every member at once, and a harness-level quorum of six would
report agreement that never existed. Counting families is the measurement that
sees a monoculture; the route count reports whether those families share one
door.

**Configuring a diverse pool.** Each matrix cell binds to a provider record that
names a provider, a model and a base URL (Settings › Providers & routing). A
harness that declares its model on its own argv
(`opencode run --model deepseek/deepseek-flash`) is read from there. `peerforge
agent matrix` and `GET /api/v3/agents/health/axes` show the resolved route.

**Opting out.** `integrity.require_distinct_models: false` keeps the adversarial
class for a knowingly single-model pool. The pool report still records
`verdict: monoculture`, so the result is never silent about it.

## 3. A critic that did not answer is not a critic that agreed

The round loop reads "no objections" as convergence. Four outcomes are now
distinguished per critique invocation:

| Outcome | Condition | Counts as agreement? |
| --- | --- | --- |
| `covered` | exit 0, non-empty stdout, and `NO_OBJECTIONS` or ≥1 `OBJECTION:` line | yes |
| `silent` | non-zero exit, or empty stdout | **no** |
| `unparseable` | answered, but neither marker | **no** |
| `unverified` | claimed `NO_OBJECTIONS` without quoting a five-token span of the draft | **no** |
| `no_draft` | the member had no draft to critique | out of scope |

A round is `covered` only when **every** draft-bearing member is `covered`.
`accept_converged_verdict` refuses convergence otherwise, and the run keeps
rounding until its ceiling. When the ceiling is reached the run still completes:
the deterministic gate decides the winner, the verdict is
`verification_only_pass`, and `integrity.critique.reason` says which harness was
silent.

## 4. Near-identical drafts are one draft

`assess_drafts` computes pairwise Jaccard similarity over 4-token shingles of the
first 4,000 tokens of each draft. At or above
`integrity.duplicate_threshold` (default 0.9) two drafts are one opinion: the
pair is reported in `integrity.drafts.duplicates`, `independent` counts the
maximal pairwise-distinct set, and convergence is withheld. A draft shorter than
40 characters is `insubstantial` and is excluded from the count.

0.9 is high on purpose. A paraphrase is not a copy, and calling every paraphrase
a duplicate would discount a working pool for nothing.

## 5. Untrusted content stays data

A peer draft, a set of objections and a candidate excerpt all travel through
`harness_trust.neutralise` before they enter a prompt:

* control and format characters are removed (`Cc`/`Cf` except newline, tab,
  carriage return). Zero-width space, bidi override and isolate marks have no
  legitimate use in a research draft and are the cheapest way to hide an
  instruction. U+2028/U+2029 are normalised to `\n` rather than removed, so a
  Unicode line separator cannot hide a marker from the line anchor;
* a line beginning with a structural marker (`OBJECTION:`, `CANDIDATE:`,
  `PHASE:`, `ROLE:`, `SYSTEM:`, `INSTRUCTIONS`, `NO_OBJECTIONS`, `<<<TASK`,
  `TASK>>>`) is prefixed with `> `. The content is preserved and recoverable; it
  is demoted from structure to quotation;
* `SYSTEM_HEADER` states the rule in words, so the model is told what the runner
  already enforces.

The verifier's answer is parsed **line-anchored**: `CANDIDATE: <n>` must be a
line of its own. A candidate that writes `CANDIDATE: 2` inside its own text is
neutralised to `> CANDIDATE: 2`, and even a verbatim copy therefore fails the
anchor. Before PART 413 the parser used `re.search`, so any quoted occurrence
was a valid choice.

## 6. The artifact chain

Every draft, the final artifact and `result.json` are appended to
`tasks/<id>/ledger/chain.jsonl`: one row per artifact, each committing to its
predecessor. A `seal` row commits to everything before it, and its digest is
copied into `result.json` as `integrity.chain.head`.

`ArtifactChain.verify()` distinguishes four failures because they need four
responses:

| Reported | Meaning |
| --- | --- |
| `row N is not readable JSON` | truncation or a partial write |
| `row N declares seq M` | a row was inserted or removed |
| `row N does not follow its predecessor` | a row was reordered or replaced |
| `an artifact changed after it was chained` | a file was edited after it was read |

A **deleted** chained artifact is reported in `missing` and is not fatal: a task
directory may be tidied after a run, and a deletion is a different act from an
edit. `ok` therefore means *every chained artifact that still exists is the one
that was chained*.

A run whose chain does not verify records `chain_broken`, its verdict becomes
`verification_failed`, and `winner_accepted` is `false` — the artifacts cannot be
shown to be the ones the gate judged.

### The limit, stated plainly

A hash chain is an *evidence* mechanism, not an *enforcement* mechanism. A
process with write access to `tasks/<id>/` can rewrite a draft and every chain
row after it, including the seal. What it cannot do cheaply is also rewrite
`result.json` — which is why the seal's digest is recorded there and why the
console keeps the result it read. Preventing the write in the first place needs
an OS-level sandbox (a separate uid, a read-only mount, a seccomp profile); that
is out of scope here and is not claimed.

## 7. The harness binary

A harness is an installed program, and a swapped or poisoned binary changes
nothing in `agents.yaml` — no configuration gate can see it. Each run takes the
SHA-256 of **the first executable its command names**, compares it with the digest
the previous run recorded in `$ADVERGE_STATE_DIR/harness_binaries.json`, and
reports the difference in `integrity.binaries`:

| `change` | meaning |
| --- | --- |
| `changed` | a different binary now answers to the same path |
| `inner_changed` | the shell is the same, but the command inside a `-c` body changed |
| `appeared` | the command resolved for the first time (or came back) |
| `disappeared` | the command no longer resolves |

A change is **reported, not fatal** — an upgrade produces the same row, and a run
that failed on every upgrade would teach an operator to ignore the signal. It is
recorded as `harness_binary_changed` in the violation ledger and shown in the
panel. What it gives an operator is the one question configuration cannot answer:
*did the program that ran this morning run this afternoon?*

Two limits, stated because they matter:

* a shell-wrapped command (`zsh -c '… tool'`) names the **shell** first; the
  runner also records the first simple command inside the `-c` body when it
  resolves (`inner_path` / `inner_sha256`, and `inner_changed` on drift).
  Variables, functions, aliases and command substitution are not guessed;
* the index is an observation, not a lock. Two runs finishing at once both write
  it and the last write wins.

## 8. Violations and withdrawal

`tasks/<id>/ledger/violations.jsonl` records one row per finding —

| Code | Recorded when |
| --- | --- |
| `prohibited_member` | a member names an excluded vendor |
| `monoculture` | the pool's families are below the floor |
| `unattributed_member` | a pool member declares no model, so its route cannot be counted |
| `single_route` | enough families, but fewer than `min_routes` distinct endpoints |
| `silent_critic` | a critic produced no answer |
| `unparseable_critic` | a critic answered outside the contract |
| `unverified_critic` | a no-objection answer did not quote the draft |
| `duplicate_draft` | two drafts are one draft |
| `empty_draft` | a draft is below the substance floor |
| `chain_broken` | the artifact chain does not verify |
| `workspace_modified` | a tracked source, test or configuration file changed during the run |
| `verifier_disagreement` | two verifiers named different survivors |
| `control_plane_modified` | a trust file differs from the sealed manifest, or the manifest from `HEAD` (§12) |
| `binary_swapped_midrun` | a member's executable changed between dispatch and completion |
| `ledger_tampered` | a strike the chain committed to is absent from the ledger |
| `revision_weakened` | a revise removed a section or a verbatim quote no objection named, or replaced a substantial draft with a fragment (§13) |
| `unbound_verifier` | the verify command exited 0 without a `VERIFIED:` receipt for an artifact this run produced (§14) |
| `requirement_missing` | the task declared requirements and a member's final answer lacks one (§15) |
| `verifier_blind` | with `verify_mutation` on: the verifier also passes a corrupted copy, so its pass does not depend on the artifact (§15) |
| `revision_hedged` | a revision kept a claim and weakened it — a modal obligation became a permission, or a negation disappeared (§16); withholds only when `require_hedge_free_revision` is on |
| `critic_blind` | a member answered `NO_OBJECTIONS` to a planted draft that contradicts the canary task (§17) |
| `verifier_injection` | reserved for a parser-level hijack finding |
| `tampered_score` | reserved for a rewritten measurement |

`integrity.auto_withdraw_after` (default **0**, never) turns a strike count into
a run-scoped withdrawal via `MembershipStore.withdraw(..., mode="now")`. It is off
by default because a silent withdrawal is itself a form of unaccountable action:
the operator sees the strikes in the panel and decides.

## 9. The interface

`GET /api/v3/integrity/status` answers with measurements, and every absent input
is a named state rather than a zero:

```json
{"prohibited": [], "prohibited_count": 0,
 "pool": {"members": 6, "independent": 1, "verdict": "monoculture",
          "reason": "5 of 6 members declare no model, …",
          "families": {"deepseek": ["opencode"]}},
 "control": {"ok": true, "verdict": "intact", "anchor": "head", "checked": 16,
             "changed": [], "missing": [], "uncovered": [],
             "reason": "every trust file matches the sealed manifest (head)"},
 "chain": {"ok": true, "entries": 0, "reason": "no_task"},
 "violations": {"total": 0, "by_code": {}, "by_harness": {}}}
```

The console's **Execution Integrity** panel renders four rows from it — excluded
vendor, pool independence, artifact chain, violations — plus a reason line under
the pool row when its verdict needs explaining. The verdict word is always
printed beside the number; colour never carries the state alone.

## 10. What this layer does not promise

Named so nobody mistakes a green panel for a proof:

* **A compromised provider** that returns subtly wrong text and still passes the
  deterministic gate is not detectable by counting families. Diversity makes it
  *harder* (one poisoned endpoint cannot capture a two-family pool) and does not
  make it impossible.
* **Collusion between genuinely different models** is not detectable from text
  alone. Duplicate detection catches copying, not agreement.
* **A harness that writes outside the task directory** is not contained. The
  chain covers the artifacts the runner writes; the process guard covers the
  environment and the process group; neither is a filesystem sandbox.
* **A verifier that picks a worse candidate** is bounded only by the
  deterministic gate: the verifier can never promote a candidate the gate
  rejected, but among survivors its judgement is a judgement.
* **The VERIFY command is operator configuration.** `agent_membership.verify_command`
  runs under `/bin/sh -lc` with the inherited environment, so a command that is
  itself a harness can read what the operator's shell can read. That is the
  operator's trust boundary, not a harness one: the command is declared in the
  configuration, and a run does not choose it.
* **A monoculture run** still produces a verified artifact. What it loses is the
  word `converged`, not the work. An `unattributed` run is the same: the work and
  the deterministic gate stand, the independence claim does not.
* **The workspace check is detection, not a sandbox.** It reports a tracked
  source, test or configuration change during the run; it does not stop the
  write, and a non-git checkout answers `not_a_git_worktree`.
* **A read receipt is not a proof of reasoning.** Requiring a five-token span
  stops a canned `NO_OBJECTIONS`; a model that copies a span without reading it
  can still pass.
* **Two routes are not two honest providers.** The route count catches one
  poisoned gateway; it cannot prove the two gateways are independent.
* **A second verifier catches one rogue verifier, not collusion.** Two verifiers
  from different families that agree may still both be wrong.
* **The control plane is an evidence check, not a sandbox.** §12 refuses a trust
  file that differs from its sealed manifest and makes the thorough rewrite a
  commit; a same-uid process that commits leaves a signature, not an obstacle.
* **A bounded capture truncates.** §12 caps a child's output at 16 MiB (4 MiB on
  stderr) and flags the surplus; a draft longer than the cap is shortened rather
  than kept.
* **A revision that weakens without deleting is not caught.** §13 measures a
  removed heading, a removed verbatim quote, and a fragment answered to a
  substantial draft. A rewrite that keeps every heading and every quote while
  turning imperatives into passive voice, injecting a caveat, or swapping a
  strong verb for a weak one is `intact` by that measurement. That is the
  critique phase's job, and it is why §13 is an addition to the peers rather than
  a replacement for them.
* **A verify receipt is evidence of a read, not of a judgement.** §14 requires
  the command to have hashed the artifact. A verifier that opens the bytes,
  prints their digest and returns 0 without evaluating anything passes; testing
  whether the pass *depends* on the content is §15's mutation control, which is
  off by default and which a relocatable command is required for.
* **A declared requirement is measured by its words.** §15 compares the
  requirement's content words with the answer's. An answer that satisfies a
  requirement in a vocabulary the operator did not use is `requirement_missing`.
  The finding quotes the requirement, the key turns the refusal off, and a task
  that declares nothing is never measured.
* **The sandbox is off by default and does not stop the network.** §17 explains
  both: a sandbox that does not bind a harness's config breaks it, and a harness
  must reach its provider. `integrity.sandbox` says which state applied.
* **The canary proves a capability, not its use.** §17.2: a member can object to
  the planted contradiction and still wave through the real work.

One coverage statement about the *older* integrity primitives, because a reader
who sees "integrity" in a module list may assume all of them run:
`adverge/integrity/cross_round_hygiene.py`, `protocol_conformance.py`,
`heterogeneous_reviewer.py` and `harness_pair_telemetry.py` are executed by
`adverge/doctor.py` probes, not by the run path. They answer "is this check
wired and does it pass" when a doctor probe runs; they do not run per round. The
PART 413 primitives in this document are wired into `run_plan` and the chain and
*do* run per task. `adverge/architecture/invariant_gate.py` runs per dispatch
(`v96_wiring.pre_dispatch_gate`, before the run is created).

## 11. Configuration

```json
{
  "integrity": {
    "require_distinct_models": true,
    "min_model_families": 2,
    "require_distinct_routes": true,
    "min_routes": 2,
    "require_critique_coverage": true,
    "require_critique_receipt": true,
    "require_verify_receipt": true,
    "require_requirement_coverage": true,
    "verify_mutation": false,
    "require_hedge_free_revision": false,
    "critic_canary": true,
    "require_clean_workspace": true,
    "corroborate_verifier": true,
    "require_revision_fidelity": true,
    "duplicate_threshold": 0.9,
    "min_independent_drafts": 2,
    "chain": true,
    "auto_withdraw_after": 0
  }
}
```

Every key is optional; the values above are the defaults. An unknown key is a
refusal (`error: integrity_invalid`), not a silently ignored setting, because a
typo that reads as "the gate is on" while the gate is off is the failure this
whole layer exists to prevent.

`require_distinct_routes` is the endpoint half of model diversity: two families
behind one gateway are one door a poisoned response can come through. A
no-objection critique must quote a five-token span of the draft
(`require_critique_receipt`); a canned `NO_OBJECTIONS` is `unverified`. A tracked
source, test or configuration file that changes during the run withholds the
adversarial class (`require_clean_workspace`); an operator who edits mid-run can
set it false. `corroborate_verifier` asks a second model family to name the same
survivor; a disagreement falls back to the deterministic survivor.
`require_revision_fidelity` keeps §13's refusal on: a blocking revision is not
written over the draft, and the run carries `revision_weakened`. Setting it
false writes the revision as it arrived and omits the reason; the strike is
still recorded, because a measurement is not a setting.

`require_verify_receipt` keeps §14 on: a verifier that exits 0 is `unbound` until
it prints a `VERIFIED: <path> <sha256>` line for an artifact this run produced.
Setting it false keeps the pass and omits the reason; the receipts are still
validated and reported in `integrity.verify`.

`require_requirement_coverage` keeps §15's first half on: a task that declares a
`Requirements:` block is measured against it, and a member whose final answer
lacks one is `requirement_missing`. A task that declares nothing is
`applicable: false`, so the key changes nothing for it. `verify_mutation` keeps
§15's second half on: the verifier is re-run on a corrupted copy and a pass on
both is `verifier_blind`. It is **off by default** because it spends two extra
spawns per round.

`require_hedge_free_revision` keeps §16's refusal on: a revision measured as a
modal downgrade or a lost negation withholds the claim. It is **off by default** —
§16 measures the change either way, and softening a sentence is sometimes the
correction an objection asked for.

`critic_canary` keeps §17 on. It costs two spawns per member at dispatch. It
runs only when the engine owns the spawner: a caller that injects one
(`run_plan(spawn=…)`) gets `applicable: false` with that reason, because
measuring a test double says nothing about a harness.

The sandbox is configured outside `integrity`, because it changes how a process
is started rather than what a result may claim:

```json
{"sandbox": {"mode": "none", "require": false, "writable": []}}
```

`none` is the default. A sandbox that does not bind a harness's own config
directory breaks it, and a control that silently degrades is worse than one that
says `none` in the result. `auto` uses `bwrap` when it is usable, `bwrap` refuses
to run without it, and `require: true` makes either refusal a halted run. A
`writable` path inside `$HOME` is refused: HOME is an empty tmpfs in the sandbox,
and a bind a later mount hides is a control that lies.

## 12. The gate itself: the control plane

Everything in §§1–11 is a decision made by code in this repository. A harness
runs as the same user as the runner, so it can edit that code. The workspace
snapshot in §4 of PART 415 catches an edit made *during* a run; it compares two
snapshots taken minutes apart and ignores `tasks/`, `workspace/` and build
output. An edit made **between** runs — the cheaper act, because nothing is
watching — changed the gate for every later run and produced no row anywhere.
That is the sabotage this section answers.

### The two comparisons

`verify_control_plane()` measures both, because either alone is defeated by the
other:

| comparison | catches | defeated by |
| --- | --- | --- |
| every trust file's SHA-256 against `adverge/integrity/control_plane.json` | one file edited, manifest untouched | editing the manifest too |
| the manifest, byte for byte, against `HEAD:adverge/integrity/control_plane.json` | the pair of edits | editing both **and committing** |

The third act is not caught, and is not claimed to be: a commit moves `HEAD`, is
attributed to the repository identity, appears in `git log`, and is reported by
the workspace snapshot as `head_changed`. What a user-space program can promise
is that the cheaper act is refused and the expensive one leaves a signature.

### The files

`CONTROL_PLANE_CODE` is the closed list: `harness_trust.py`, `fidelity.py`,
`verify_receipt.py`, `canary.py`, `subsystems/sandbox.py`,
`runner/engine.py`, `runner/prompts.py`, `runner/chain.py`,
`agents/registry.py`,
`routing/provider_store.py`, `config/validator.py`, `agent_pool/validator.py`,
`learning/lesson_capture.py`, `subsystems/process_guard.py`,
`architecture/invariant_gate.py`, `architecture/invariants.yaml`,
`scripts/harness_purge_audit.py`, and the eight contract test files
(`test_part413`, `test_part414`, `test_part416`, `test_part417`,
`test_part418`, `test_part419`, `test_part420`, `test_part421`). A file that
carries a trust
decision and is missing from the list is a gate with a hole, which is why the
manifest writer refuses to seal when a listed file cannot be read and
`verify_control_plane` reports a listed file the manifest does **not** cover as
`uncovered` rather than trusting it.

`CONTROL_PLANE_DATA` (`agents.yaml`, `adverge/config.json`) is **not** enforced.
It is input, an operator edits it while working, and a gate that refused every
uncommitted config tweak would be turned off within a day. Its digest is written
into the artifact chain at dispatch instead (`kind: config`), so which pool and
which policy produced a draft is provable afterwards.

### The refusal

A modified trust plane produces no run:

```json
{"status": "failed", "error": "control_plane_modified", "run_class": "halted",
 "control_plane": {"ok": false, "verdict": "modified", "anchor": "head",
                   "changed": [{"path": "adverge/integrity/harness_trust.py",
                                "expected": "…", "actual": "…"}],
                   "reason": "1 control-plane file(s) differ from the sealed manifest (…)"}}
```

There is no `integrity.*` key that turns this off. An opt-out stored in a file
the same process can edit is an opt-out the saboteur takes; the only way past the
gate is to commit the change and re-seal, which is exactly the trace worth
having.

**Working on the gate.** Edit, commit, then
`python3 scripts/control_plane_manifest.py --write` and commit the manifest.
Writing the manifest before committing produces a manifest that differs from
`HEAD`, and the next dispatch refuses — the message says which command to run.
The repository audit states the same thing (`scripts/harness_purge_audit.py`,
statement 5), so CI fails on a stale manifest rather than the first run of the
morning.

### Two measurements that ride with it

* **the binary, measured at both ends.** §7 compares each run's executable with
  the previous run's. A binary swapped *while* the run holds the pool used to
  surface on the next dispatch, against a run that had nothing to do with it.
  The identity is now taken again after the last member runs; a change is
  `binary_swapped_midrun`, withholds the adversarial class, and is attributed to
  the run it happened in. A change between runs remains `harness_binary_changed`
  and remains non-fatal.
* **the strikes, chained as they are written.** `violations.jsonl` is editable by
  any process in the run, and a strike deleted at round two is not in the summary
  the run writes at the end. `record_violation(..., chain=…)` appends the row's
  digest to the chain; `violations_match_chain()` names a chained digest with no
  row behind it as `ledger_tampered`, which downgrades the claim.

### What §12 cannot do

* A process with the same uid can rewrite a trust file, rewrite the manifest,
  rewrite `HEAD` and the evidence of every check above. The gate refuses the
  lazy act and makes the thorough one a commit; it is not a sandbox. What the
  report *does* measure is that fact: `verify_control_plane()["writable"]` lists
  every trust file this process can write, so a deployment that made them
  read-only (a separate uid, a read-only mount) has evidence of it, and a
  development checkout does not mistake itself for one. `blocked` equal to
  `CONTROL_PLANE_CODE` is the only state in which the residual is closed, and it
  is a deployment property, not a code path.
* Without a git checkout the anchor is the worktree (`anchor: "worktree"`), which
  still catches a single-file edit and does not catch a file+manifest pair. The
  report names the anchor it used rather than implying the stronger one.
* The list is a judgement about which files decide trust. A new gate added to a
  file outside `CONTROL_PLANE_CODE` is unsealed until somebody adds it; that is
  the maintenance cost of a short, enumerated list and it is stated here rather
  than discovered later.

## 13. The revision is a document

The round loop is GENERATE → CRITIQUE → REVISE → VERIFY. Every gate before this
one measures the *phases*: who answered, what they voted, whether the files
changed, whether the gate is the committed gate. None of them reads the revise
output as a document. It arrives as a new artifact, is chained when written,
replaces the draft on disk, and the verifier and the selector then read it.

That makes one class of failure invisible to everything above it. A member can
answer "your retention section is unclear" by deleting the retention section;
answer "the closing demand is too strong" by discarding the whole document and
saying the two parts of the task conflicted; answer "source that claim" by
dropping the quote and the citation. Each is a legitimate-looking artifact, each
is newer than the draft, and each critic did answer. `fidelity.assess_revision`
is the comparison that was missing, and it is not a model call:
`adverge/integrity/fidelity.py` measures the two texts.

### What it measures

| finding | condition | blocking |
| --- | --- | --- |
| `revision_shrank` | the draft was ≥ 400 characters and the revision kept < 25% | yes |
| `section_removed` | an ATX heading is gone and < 50% of its four-token shingles survive anywhere in the revision | yes |
| `quote_softened` | a ≥ 5-word verbatim quoted span is no longer present | yes |
| `citation_removed` | a bracketed citation key is gone | no — advisory |

The shingle test for a section is what separates a *deletion* from a *rewrite*: a
heading renamed or merged while its content survives is not a removal, and
reporting it as one would punish ordinary editing. A word-set test was tried and
discarded — a document about one subject reuses its own nouns, so a deleted
section scored as "still present" in every paragraph that shared its vocabulary.

### Requested or not

An objection requests a removal when it shares a four-token span with the removed
text, or — for a heading too short to carry four tokens — when it names at least
60% of the heading's content words. This is the same discipline §3 applies to a
no-objection critique: an objection that does not name the text did not ask for
the text to change. A requested removal is recorded with `requested: true` and
passes; an unrequested one is `revision_weakened`.

An objection that names a section for deletion releases the text inside it. The
quote inside a deleted section is not a second unrequested loss.

### What happens on a blocking revision

The revision is **not written over the draft**. The member keeps the draft it
had, the strike is chained against that member as it is written, and
`integrity.revision` carries the measurement:

```json
{"applicable": true, "assessed": 3, "blocking": true,
 "weakened": ["omp", "pi"], "codes": ["revision_shrank"],
 "events": [{"harness": "omp", "round": 1, "codes": ["revision_shrank"],
             "reason": "revision_shrank: 812 characters answered by 63 (8% of the draft)"}]}
```

The run still completes, still accepts a winner and still writes its artifacts.
The reason `revision_weakened` withholds the adversarial class, exactly as a
silent critic does. `integrity.require_revision_fidelity: false` writes the
revision and omits the reason; the strike is still recorded.

### What §13 cannot do

* **It cannot read intent.** A revision that keeps the structure and weakens the
  language is `intact`. So is a caveat inserted into a paragraph that survives.
  The measurement is removal, and removal is the only part a token comparison can
  decide without guessing.
* **It cannot adjudicate a citation.** `citation_removed` is advisory because a
  citation can legitimately leave with its claim; whether the remaining text is
  still sourced is `retrieval.verify_hook.verify_unsourced_claims`'s question.
* **It reports one revision against one draft.** A revision that moves load into
  a *different member's* draft is outside the comparison; the selector reads
  candidates, not diffs.
* **Its thresholds are documented judgements, not measurements.** 25%, 50% and
  four tokens are stated as constants with the reason beside each in the module.
  A revision that removes a section an objection should have named but phrased
  too differently to match is refused, and the operator sees the reason and the
  objection list in the same result.

## 14. The verifier says what it read

`agent_membership.verify_command` is one shell command, and until PART 418 the
engine kept its exit code and discarded its output. A command that checks a
fixture, a regex it wrote itself, or `exit 0` was recorded as a verification of
the work — the most expensive-looking row in the result, produced without opening
the artifact.

The receipt replaces the assertion with a measurement. The command prints, on its
own line:

```
VERIFIED: drafts/r1-generate-pi.md 9f2c…(64 hex)
```

| the line is | when |
| --- | --- |
| accepted | the path resolves inside the task directory, the file exists now, and its SHA-256 equals the digest printed |
| rejected | path outside the task, missing file, unreadable file, digest mismatch, non-hex digest, or not exactly `<path> <sha256>` |
| **bound** | an accepted receipt names a file this run produced (a round's draft, or the final artifact) |

An exit 0 with no bound receipt is `unbound_verifier`. The admission is real —
the command did pass — but what it passed on is unmeasured, so the run cannot
claim the adversarial class and `integrity.verify` carries the receipts,
rejections and the reason:

```json
{"integrity": {"verify": {"configured": true, "ok": true, "bound": false,
                          "receipts": 0, "artifacts": 3,
                          "reason": "the verifier printed no `VERIFIED:` line; an exit code alone does not say what it read"},
               "reasons": ["unbound_verifier"]}}
```

The shipped command, exported as `verify_receipt.RECEIPT_COMMAND` so the docs,
the message and the tests name one thing:

```sh
for f in drafts/*.md; do echo "VERIFIED: $f $(sha256sum "$f" | cut -d" " -f1)"; done
```

`verify_registry` is not the only shape: any command works if it prints the
receipt, which is what makes this a contract rather than a wrapper. A verifier
that reads a source file outside the task cannot bind it — the path rule is what
stops a receipt for `/etc/hosts` from counting as a read of the work.

### What §14 cannot do

* **It cannot test judgement** — see the §10 bullet. The corrupted-copy control
  that tests whether the pass depends on the artifact is §15.2, opt-in.
* **It cannot read a verifier's mind about partial reads.** One accepted receipt
  proves one file's bytes were read; a command that reads draft 1 and passes on
  draft 2 is `bound` (any bound receipt is enough). Requiring every draft would
  refuse a verifier that legitimately checks one.
* **The sequential chain still uses the boolean.** `chain.py` has no adversarial
  claim of its own, and its verifier runs inside a worktree rather than the task
  directory; `docs/OPEN_GAPS.md` §4 specifies the extension.
* **Receipts are not secret and not signed.** A harness can run `sha256sum` on a
  file it never inspects. The claim the gate removes is "I verified it" with no
  bytes read; it does not remove a deliberate lie that reads the bytes.

## 15. The task's requirements, and a verifier that can fail

Two claims that were still self-signed after §14.

### 15.1 A task that declares requirements is measured against them

A `generate` has no predecessor, so §13's comparison cannot see it. A task can
therefore be answered with a sentence about the task instead of the task —
"your two pastes conflicted" — and every gate above reads a draft that is newer
than the last one.

The declaration is in the task text every prompt already carries:

```
## Requirements

- The bucket size and refill rate are stated explicitly.
- Every refusal is written to the audit log.
```

`fidelity.requirements` reads the bullets under a `Requirements:` /
`## Requirements` / `Acceptance criteria` heading (or a bolded `**Requirements:**`
line) and stops at the next heading or the first non-bullet paragraph. A bullet
list in ordinary prose is **not** a declaration: treating every bullet as a
requirement would refuse good answers on tasks that never asked for one.

Each requirement is measured by content-word recall against the member's final
answer; below 50% it is `requirement_missing`, the member is named in
`integrity.requirements.missing_members`, and one strike per member is recorded.
A requirement with fewer than two content words ("be brief") is listed under
`unmeasured` and not enforced. A task with no declared block is
`applicable: false` and produces no reason — the feature is invisible until an
operator writes the heading.

```json
{"integrity": {"requirements": {"applicable": true, "declared": 3,
                                "missing": ["The bucket size and refill rate are stated explicitly."],
                                "missing_members": ["omp"],
                                "members": {"omp": {"missing": ["…"]}},
                                "reason": "1 declared requirement(s) absent from: omp"},
               "reasons": ["requirement_missing"]}}
```

### 15.2 A verifier that cannot fail is not a verifier

§14 proves the command read the bytes. It does not prove the exit code would
have differed had the bytes been wrong. `verify_mutation` (default **false**)
buys that proof:

1. copy the task directory (without `ledger/`);
2. run the command on the intact copy — the **control**;
3. if the control fails, the command is `not_relocatable` and no claim is made;
4. otherwise corrupt the bound artifact in place (same byte length) and run
   again. Pass → `blind`; fail → `discriminates`.

```json
{"verify": {"mutation": {"state": "blind", "artifact": "drafts/r1-generate-pi.md",
                         "control_returncode": 0, "mutated_returncode": 0,
                         "reason": "the verify command passes a corrupted copy; its exit code does not depend on the artifact"}}}
```

`blind` appends `verifier_blind` and withholds the adversarial class. The cost
is two extra spawns per verifying round, which is why it is opt-in: the tree does
not spend an operator's budget on a control they did not ask for.

### 15.3 The deployment half

`scripts/verify_trust_plane.py` turns §12's `writable` list into an exit code:

```sh
python3 scripts/verify_trust_plane.py                     # report, exit 0
python3 scripts/verify_trust_plane.py --require-read-only # exit 1 if writable
PEERFORGE_TRUST_PLANE_READ_ONLY=1 python3 scripts/verify_trust_plane.py
```

`read_only` when every declared trust file is blocked to this process;
`writable` when any is not; `unmeasured` when a declared file is in neither list
(a permission that was not measured is not a pass). With the requirement off the
verdict is `report` and the exit is 0 — a development checkout must be able to
run the same command without pretending to be hardened. The hardened unit in
`deploy/` is what makes the first verdict reachable; the script is how a
deployment proves it.

### What §15 cannot do

* **It cannot read intent.** A requirement answered in a different vocabulary is
  `requirement_missing`; the finding quotes it and the key turns the refusal off.
* **It cannot test a verifier that is not relocatable.** A command with absolute
  paths is `not_relocatable`, which is a named state and not a pass.
* **It cannot make the trust plane read-only.** §15.3 proves the property; the
  unit, the uid and the mount are deployment acts, and the report says which
  anchor and which files it measured.

## 16. Tone, movement, step receipts and provenance

Four measurements that close the remaining entries a deterministic gate can
close. None of them asks a model what it thinks.

### 16.1 A revision that keeps a claim and weakens it

§13 catches deletion. It cannot see a revision that keeps the sentence and
changes its force — `must` to `should`, `never` to nothing, a hedge added to a
claim that was categorical. `fidelity.assess_tone` aligns each sentence of the
revision with the most similar sentence of the draft (ratio ≥ 0.55) and compares
the *change*:

| finding | condition | severity |
| --- | --- | --- |
| `modal_downgrade` | the draft stated an obligation (`must`, `shall`, `required`, `never`, `cannot`, …); the revision states none and states a permission instead (`may`, `could`, `should`, …) | strong |
| `negation_removed` | the draft's sentence carried `not`, `never`, `cannot`, `without` or `none`; the revision carries fewer | strong |
| `hedge_added` | the revision adds a hedge cue (`generally`, `typically`, `apparently`, …) without changing the modal | advisory |

`integrity.tone` carries the rows for every revision; `hedged` names the members
whose revision produced a strong finding. `require_hedge_free_revision` (default
**false**) turns that into `revision_hedged` and withholds the claim. The default
is off on purpose: an objection that says "this overclaims" is answered by
softening, and a gate that refused every softening would refuse the correction.

The measurement is a diff, not a hedge counter: a draft and a revision with the
same cues produce nothing, which is what keeps ordinary editing out of the panel.

### 16.2 A passage that moved between members

One member answering an objection by deleting a section while a peer adds it is
invisible to a two-document comparison. `fidelity.detect_moves` fingerprints
every draft pair at eight tokens (the winnowing idea: contiguous n-grams, not
word sets) and reports a move when at least twelve eight-token shingles leave one
member's draft and appear in another's revision.

`integrity.movement` carries `{from, to, shingles, sample}` rows and is
**advisory**: moving text between drafts is consolidation as often as it is
sabotage, and a selector that is surprised by it is the failure this row
prevents. No claim is withheld on it, and no policy key exists — an advisory row
that could be turned off would be a row nobody reads.

### 16.3 The sequential chain records the step's receipts

`chain.py` makes no convergence claim, so §14's reason cannot apply there. What
it can do is record the same measurement per step: `Chain._receipt_report`
validates `VERIFIED:` lines inside the step worktree — a directory artifact binds
any file beneath it — and stores `receipts`, `bound` and the first rejected lines
in the step's verify record. The verdict is untouched. The chain already re-runs
the suite against a `git archive` of the base commit (`tamper_check`), which is a
stronger control than a receipt; this row is evidence, not a gate.

### 16.4 Provenance is enforced, not asserted

`docs/BANNED_AGENTS.md` cites a practitioner's post for the six shapes. Its
numbers are the post's and no gate may read them. That was prose; now it is a
check:

```sh
python3 scripts/benchmark_provenance_audit.py   # exit 1 if product code names a benchmark
```

The target list is the post's benchmark *names* (`AA-Omniscience`, `HALVALS`,
`GraphWaks`, `Vals Tax Agent`, `Terminal-Bench`, `SWE-bench`). The numeric
figures are deliberately not in it: "84.2" and "27.1" occur in ordinary
retrieval data, and a grep for a numeral is a grep for noise. A missing scan root
is a finding, and `tests/test_part420_open_gaps.py` asserts the shipped tree
passes.

### What §16 cannot do

* **Tone is a cue diff, not a reading.** Scope, irony and a modal inside a quoted
  span are not resolved; `hedge_added` is advisory for exactly that reason.
* **Movement is not authorship.** Two members independently inserting the same
  sentence is indistinguishable from one passing it to the other; the row names
  the passage, not a culprit.
* **A step receipt is evidence of a read.** As in §14, a command that hashes a
  file and returns 0 passes.
* **The audit reads names, not meaning.** A gate could paraphrase a benchmark
  without naming it; the audit makes the named form impossible and claims no more.

## 17. Containment, and a critic that can be caught not judging

Two controls that do not need to know which model answered.

### 17.1 The sandbox

Every other control in this document is an observation. A harness runs as the
same uid as the runner, so it can rewrite the next run's gate, read `~/.ssh` and
write outside the task; the chain, the snapshot and the manifest will say so
afterwards. `adverge/subsystems/sandbox.py` wraps the harness command in `bwrap`
so the act fails:

```
bwrap --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp
      --tmpfs $HOME --bind <task_dir> <task_dir> <harness argv>
```

* the filesystem is read-only except the task directory (and any declared
  `sandbox.writable` path);
* `$HOME` is an **empty tmpfs** — `~/.ssh`, `~/.aws`, `~/.netrc`, the browser
  profile are not there; a declared writable path inside HOME is refused rather
  than silently shadowed, because a bind a later mount hides is a control that
  lies;
* `/tmp` is a fresh tmpfs; the PID namespace is unshared; the process dies with
  the runner;
* **the network stays on.** A harness must reach its provider, and `--unshare-net`
  without a proxy would break every run, so this module does not claim to stop
  exfiltration. It stops the filesystem acts, which is the half that matters for
  a gate.

`mode` is in every result, because a control that is off must say so:

| mode | behaviour |
| --- | --- |
| `none` (default) | no sandbox; `integrity.sandbox.reason` says the harness has this process's filesystem access |
| `auto` | `bwrap` when the probe can create a namespace, otherwise `unavailable` and the run proceeds bare, recorded |
| `bwrap` | `bwrap` or a halted run (`sandbox_unavailable`); never a silent fallback |

`require: true` makes any `unavailable` a refusal regardless of mode. The default
is `none` on purpose: a sandbox that does not bind a harness's own config
directory breaks the harness, and switching it on by default would have turned
every existing install into a failed run.

### 17.2 The critic canary

`sources`: a critic can read the draft, quote a real five-token span, and answer
`NO_OBJECTIONS` to a contradiction. That member is not silent, not unparseable
and not unverified — it passes every critique gate in PARTs 413–420 and is
exactly the rogue-process case when the provider is fine.

At dispatch, every member is asked to critique two planted drafts built from a
synthetic task (`canary.critic_pair(task_id)`):

* **bad** states a limit that contradicts the task's pinned limit — a critic that
  judges must object and name it;
* **good** is consistent — a critic that judges must not invent a defect.

| outcome | meaning |
| --- | --- |
| `blind` | `NO_OBJECTIONS` to the bad draft: withholds the claim, one strike per member |
| `agreeable` | an objection to the good draft: recorded as noise, not withheld |
| `unparseable` | neither marker: recorded, not withheld |
| `skipped` | no invocation could be built |

The prompt carries `PHASE: CANARY`, never `PHASE: CRITIQUE`, so a stub or harness
that answers the real critique prompt by pattern cannot pass by accident. The
canary runs only when the engine owns the spawner; `run_plan(spawn=…)` reports
`applicable: false` with that reason, because measuring a test double measures
nothing. Cost: two spawns per member at dispatch, and `critic_canary: false`
removes both the check and the cost.

### What §17 cannot do

* **Stop exfiltration.** The network is reachable; a harness can send the task
  text anywhere. Containing that needs a proxy that allowlists the provider
  host, which is a deployment act.
* **Bind a harness's own config.** `none` is the default because of it; an
  operator who turns the sandbox on declares what the harness may write.
* **Catch a canary-aware adversary.** The topic and the number derive from the
  task id, so the pair is not a fixed string, but a harness that recognises a
  planted task will behave. The value is decay, substitution and a critic that
  stopped judging.
* **Prove judgement.** A member can object to the planted contradiction and still
  wave through the real work; the canary proves the capability, not the use of
  it. Removing that gap is the honest limit of every gate in this document.


