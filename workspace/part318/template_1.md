# PART 318 — MATERIALISATION: AGENT REGISTRY, ROUND ENGINE, AGENT CLI, NATIVE PARITY

**Status:** ADDITIVE. Closes the four items PART 317 §317.19 declared open. FREEZE-1 preserved: no predicate, threshold, or weight inside GENERATE, CRITIQUE, REVISE, VERIFY, convergence or the tiebreaker is modified — this Part supplies the *callers* those phases never had in this tree, not a second implementation of them.

**Purpose:** PART 317 shipped a loss hook, a membership store, a matrix, a health model and routes, and stated honestly that nothing in this tree called the hook because `adverge/modes/*` did not exist. This Part materialises the missing half: a validated agent registry, the round engine that calls the hook once per round for every mode, the CLI face of the routes, and a native parity core that reads the navigation architecture out of `nav.js` instead of re-declaring it.

**What this Part does not claim.** The frozen phase *behaviour* (objection semantics, convergence proof, tiebreaker scoring) is not re-implemented here; the engine drives the phases the mode declares and hands their outputs to the modules that own the rules. Where a behaviour is genuinely new — the phase prompts, the result vocabulary, the native contract — it is stated as new rather than presented as a re-derivation.

**Provenance:** PART 317 §317.19, items 1–4; the operator requirement that nothing stays open once it can be closed. Every file embedded below is the file on disk, byte for byte, re-extracted and compared by `workspace/part318/verify_artifact.py`.

---

## 318.0 The four open items, and the evidence that closes each

| PART 317 §317.19 item | Status before | Closure here | Evidence |
|---|---|---|---|
| 1. `adverge/modes/*` absent, so the hook had no caller | open | `adverge/runner/engine.py` + five mode modules; the process-mode registry finds them | T-RUN-02, T-RUN-09, T-RUN-10 |
| 2. No CLI for the matrix/membership routes | open | `peerforge agent …` (16 actions), each a thin client of one route | T-CLI-01..12 |
| 3. Matrix editor mounted only by an imagined host | open | the engine is the host: it resolves, freezes and reports; the regions render what the routes return | T-RUN-02, T-RUN-13, T-RUN-14 |
| 4. Native parity stated, not built | open | a dependency-free Rust core, a contract generated from `nav.js`, `cargo test` and `cargo run` | T-NAT-01..08 |

A fifth item is added rather than closed: `agents.yaml` was documented in prose and absent from the tree, so no harness could be spawned at all. §318.7 ships a validated example and states exactly which two roster harnesses it omits, and why.

---

## 318.1 The registry: `agents.yaml` as objects

**File:** `adverge/agents/registry.py`

<<<FILE:registry.py>>>

**Rules.**

1. **Fail closed on a bad entry.** A row without `id`, `harness`, or `command` is refused at load, with every offending entry named. A pool that silently drops a member is a pool whose quorum nobody can trust.
2. **Unique harness.** Two entries on one harness is a `RegistryError` (POOL-2), not a silent last-wins.
3. **Absence is not an error.** No file and no `config["agents"]` yields an empty registry; the engine then refuses the run with `error: no_agent_registry` instead of failing to boot.
4. **Two formats.** YAML through PyYAML when importable, JSON through the standard library; a JSON body is valid YAML, so a tree without PyYAML still loads one.
5. **Lookup by harness or by id.** The matrix is keyed by harness; `agents.yaml` is keyed by id; the two are allowed to differ and both resolve.

---

## 318.2 The spawn path: one new parameter, no new spawner

**File:** `adverge/subsystems/process_guard.py` (EXTEND: `stdin_text`)

<<<FILE:process_guard.py>>>

`stdin_text` is additive and defaulted to `None`. With `None` the child receives `/dev/null` exactly as before, so every existing caller keeps byte-identical behaviour; with text, the prompt is written before the wait, a child that exits without reading does not raise, and the quiescent kill, birth-token check and environment scrubber are unchanged.

**Invocation.** `invocation_for()` builds `(argv, env, allow_env_keys)` from the registry entry and the provider record the matrix bound to it. The API key *variable name* is allowlisted through the scrubber and the key *value* is inherited by the child from the operator's environment: this module never reads, stores, or logs it.

**Prompts.** Four phases, one template each, one parsed marker.

**File:** `adverge/runner/prompts.py`

<<<FILE:prompts.py>>>

The contract is one line long: a critic either writes `NO_OBJECTIONS` or one `OBJECTION: …` line per defect. Everything else a critic writes is content. That is deliberate — a harness that rambles cannot change the run's control flow by accident, and the parser has exactly one rule to be wrong about.

---

## 318.3 The round engine

**File:** `adverge/runner/engine.py`

<<<FILE:engine.py>>>

**The five rules that make the record trustworthy.**

1. **The snapshot cannot overstate the pool.** `freeze_at_dispatch(..., restrict_to=registry.harnesses())` — a cell with no command is not in the snapshot, so `activation.json` never claims a harness the run could not spawn.
2. **The hook is called once per round, unconditionally.** Every path that produces drafts reaches `apply_round_boundary`; there is no `if degraded` guard around it, because the hook is also what records the healthy case.
3. **The verdict vocabulary is closed.** `converged`, `verification_only_pass`, `verification_failed`, `unverified`, `none`. A run with no verifier is `unverified` — never `verification_only_pass`, because no verifier ran to pass.
4. **A transient is not a tombstone.** A `503` below the circuit threshold leaves the cell `active` and it is retried next round; only the circuit, the classifier's terminal codes, or an operator decision remove a cell.
5. **Parking is a state, not an exception.** A parked run writes `.blocked.json`, returns `status: parked`, and records one `pause` decision attributed to `system` so the operator can find the moment it held.

**Result record, as written to `tasks/<id>/result.json`.**

```json
{
  "task_id": "run-degraded",
  "status": "completed",
  "verdict": "verification_only_pass",
  "adversarial": false,
  "run_class": "last_agent_standing",
  "degraded": true,
  "rounds": 1,
  "quorum": {"effective_quorum": 1, "required_minimum": 2, "configured_pool": 3,
             "present_agents": ["hermes"], "failed_agents": ["kimi", "muse"]},
  "activation": {"mode": "authoritative", "revision": 1, "workflow": "default",
                 "eligible": ["hermes", "kimi", "muse"]},
  "members": [{"harness": "hermes", "llm": "llm-a", "state": "active"}],
  "objections": [],
  "verified": true,
  "decision": {"action": "degrade", "requires_decision": false}
}
```

### 318.3.1 `adverge/matrix/cells.py` — supersedes the PART 317 copy

Two changes were needed once the engine existed, and both are additive:

*   `freeze_at_dispatch(..., restrict_to=...)` — the snapshot may not name a
    harness the runner cannot spawn.
*   `effective()` now drops a harness the workflow does not list, so "who may
    run" and "who is configured" are different lists; `inventory()` keeps the
    full roster for the editor.

Because the precedence rule is "the highest-numbered Part wins", the copy below
is the authoritative one; the §317.6 copy stays as the record of what PART 317
shipped and is marked superseded in §318.12.

**File:** `adverge/matrix/cells.py`

<<<FILE:cells.py>>>

---

## 318.4 Mode runners

**File:** `adverge/modes/__init__.py`

<<<FILE:modes_init.py>>>

**File:** `adverge/modes/full_ac.py`

<<<FILE:full_ac.py>>>

**File:** `adverge/modes/no_ac.py`

<<<FILE:no_ac.py>>>

**File:** `adverge/modes/partial_ac.py`

<<<FILE:partial_ac.py>>>

**File:** `adverge/modes/main_sidekick_ac.py`

<<<FILE:main_sidekick_ac.py>>>

**File:** `adverge/modes/llm_verifier_ac.py`

<<<FILE:llm_verifier_ac.py>>>

**Plans and floors**, matching the mode table of Part 2:

| Mode | Phases | Floor | Rounds |
|---|---|---|---|
| `full_ac` | GENERATE → CRITIQUE → REVISE → VERIFY | 2 | up to `max_rounds` |
| `partial_ac` | GENERATE (generator, tester, fixer) → VERIFY | 3 | up to `max_rounds` |
| `main_sidekick_ac` | GENERATE (main, sidekick) → CRITIQUE → REVISE → VERIFY | 2 | up to `max_rounds` |
| `llm_verifier_ac` | GENERATE → CRITIQUE (verifier pass) → REVISE → VERIFY | 2 | up to `max_rounds` |
| `no_ac` | GENERATE → VERIFY | 1 | 1 |

A mode module contains no phase logic. That is the point: the hook cannot be skipped by a mode that forgets it, and a new mode is a table row rather than a second engine.

---

## 318.5 The CLI

**File:** `peerforge/agent_cli.py`

<<<FILE:agent_cli.py>>>

**Actions, and the route each one calls.**

| Command | Route |
|---|---|
| `peerforge agent matrix [--workflow W] [--task T]` | `/api/v3/agents/matrix` |
| `peerforge agent health [--mode M]` | `/api/v3/agents/health/axes` |
| `peerforge agent assign <harness> --llm <id>` | `/api/v3/agents/matrix/assign` |
| `peerforge agent unassign <harness>` | `/api/v3/agents/matrix/unassign` |
| `peerforge agent enable\|disable <harness>` | `/api/v3/agents/matrix/enable` |
| `peerforge agent add <harness> [--llm id]` | `/api/v3/agents/matrix/add` |
| `peerforge agent remove <harness>` | `/api/v3/agents/matrix/remove` |
| `peerforge agent workflow <wf> <harness> add\|remove\|remove_now\|activate` | `/api/v3/workflows/members` |
| `peerforge agent status <task>` | `/api/v3/membership/state` |
| `peerforge agent withdraw <task> <harness> [--mode drain\|now] [--scope run\|global]` | `/api/v3/membership/withdraw` |
| `peerforge agent withdraw-global <harness>` | `/api/v3/membership/withdrawals/add` |
| `peerforge agent restore <task> <harness>` | `/api/v3/membership/restore` |
| `peerforge agent withdrawals` | `/api/v3/membership/withdrawals` |
| `peerforge agent decision <task> continue\|pause\|abort` | `/api/v3/membership/decision` |
| `peerforge agent hold <task>` | `/api/v3/membership/hold` |

**Exit codes.** `0` on a 2xx, `1` on any refusal, `2` on a usage error. `--json` prints the payload verbatim; the human form prints one line. No rule is implemented here: the CLI builds one request body and calls the same router the GUI calls, which is what keeps the two from disagreeing.

---

## 318.6 Native parity

The native shell must not re-declare the information architecture. The contract is exported from the authoritative model; the Rust core validates it and renders the plan.

**File:** `scripts/gui/export_nav_contract.py`

<<<FILE:export_nav_contract.py>>>

**File:** `native-gui/nav_contract.tsv` (GENERATED — verified fresh by `--check`)

<<<FILE:nav_contract.tsv>>>

**File:** `native-gui/src-tauri/Cargo.toml`

<<<FILE:cargo_toml>>>

**File:** `native-gui/src-tauri/src/lib.rs`

<<<FILE:lib.rs>>>

**File:** `native-gui/src-tauri/src/main.rs`

<<<FILE:main.rs>>>

**Rules.**

1. **One source.** The contract is produced by running `nav.js` and dumping its model. A hand-edited contract fails `--check`, and the drift is a test failure rather than a user-visible dead link.
2. **Validation is a list, not a first error.** Five destinations, unique ids, absolute paths, at least one rail entry each, every rail panel owned by the destination that lists it, no duplicate rail entry. The binary refuses to print a plan when any rule fails.
3. **Zero dependencies.** A parity core that needs a package registry cannot be verified offline; `Cargo.toml` has an empty `[dependencies]` and the suite asserts it stays empty.
4. **The window binding is separate.** `tauri.conf.json` still declares one window and no per-panel URLs. Compiling the WebKit binding needs system GTK/WebKit development packages; the parity core does not, which is why it is the part that is built and tested here. §318.13 states this as a residual rather than a completion.

---

## 318.7 The example registry, and what it deliberately omits

**File:** `adverge/agents.yaml.example`

<<<FILE:agents_example>>>

Eight of the ten roster harnesses appear. `muse` and `devin` do not, because this specification defines no invocation for either: inventing one would produce a pool that looks complete and fails at spawn with `127`. The matrix still lists them; the run reports them as unspawnable. A copy named `agents.yaml` at the repository root (or `adverge/agents.yaml`) is what the loader reads.

---

## 318.8 Invariants

| ID | Sev | Statement |
|---|---|---|
| INV-5520 | H | `agents.yaml` is validated at load: every entry has `id`, `harness` and `command`, every offending entry is named in the refusal, and a bad entry stops the load rather than being dropped. |
| INV-5521 | H | `harness` values are unique across the registry; a duplicate is refused with `RegistryError`, never resolved last-wins. |
| INV-5522 | H | A registry may be empty. An empty registry is a typed run error (`no_agent_registry`), never a boot failure and never a silent empty run. |
| INV-5523 | H | An invocation carries the provider's `model` and `base_url` in the environment, and the API key *variable name* only. The key value is never read, stored, or logged by the registry or the engine. |
| INV-5524 | H | The process guard's `stdin_text` is additive: with `None` the child's stdin is `/dev/null` exactly as before, and every pre-existing caller is byte-identical. |
| INV-5525 | H | The dispatch snapshot is restricted to harnesses that have a command: `activation.json` never names a cell the run could not spawn. |
| INV-5526 | H | `apply_round_boundary` is called once per round on every path that produced drafts, in every mode, with no conditional guard. |
| INV-5527 | H | The result vocabulary is closed — `completed`, `parked`, `failed`, `error` for status; `converged`, `verification_only_pass`, `verification_failed`, `unverified`, `none` for verdict — and a run with no verifier is `unverified`. |
| INV-5528 | M | A failing verifier yields `verification_failed` and `verified: false`; a missing verifier yields `verified: null`. Neither is reported as a pass. |
| INV-5529 | M | A below-threshold transient failure leaves the cell `active` for the next round; only a circuit, a terminal code, or an operator decision changes a cell's state. |
| INV-5530 | M | A parked run writes `.blocked.json`, returns `status: parked`, and appends exactly one `pause` decision attributed to `system`. |
| INV-5531 | H | Each mode module delegates to the shared engine and holds no phase logic; the process mode registry resolves `no_ac`, `partial_ac`, `full_ac`, `main_sidekick_ac` and `llm_verifier_ac` at boot. |
| INV-5532 | M | Every `peerforge agent` action is a thin client of exactly one route; the CLI implements no matrix, membership, policy or health rule of its own. |
| INV-5533 | M | CLI exit codes are `0` on 2xx, `1` on a refusal, `2` on a usage error, and `--json` always prints exactly one parseable document. |
| INV-5534 | H | The native navigation contract is generated from `nav.js` only; a contract that differs from a fresh export fails `--check`. |
| INV-5535 | H | The native core validates five destinations, unique ids, absolute paths, per-destination rail presence, panel ownership and duplicate freedom, refuses to print a plan when any rule fails, and declares zero dependencies so it builds offline. |

---

## 318.9 Checks

| Check | Asserts |
|---|---|
| CHK-770 | A registry row missing `id`, `harness` or `command` is refused and named |
| CHK-771 | A duplicate `harness` is refused with `RegistryError` |
| CHK-772 | YAML and JSON both load; an absent file yields an empty registry, and an empty registry yields `error: no_agent_registry` |
| CHK-773 | An invocation carries `PEERFORGE_MODEL`, `PEERFORGE_BASE_URL` and `PEERFORGE_API_KEY_ENV`, and the key name is the only allowlisted variable |
| CHK-774 | No invocation, result record or ledger line contains an API key value |
| CHK-775 | `stdin_text=None` keeps `/dev/null`; `stdin_text` delivers the prompt to a real child |
| CHK-776 | The dispatch snapshot lists only harnesses that have a command |
| CHK-777 | Exactly one `apply_round_boundary` call happens per round in a multi-round run |
| CHK-778 | Status and verdict values come only from the closed vocabularies |
| CHK-779 | A run with no `verify_command` reports `unverified` with `verified: null` |
| CHK-780 | A verifier exiting non-zero reports `verification_failed` with `verified: false` |
| CHK-781 | A sub-threshold `503` leaves the member `active` for the next round |
| CHK-782 | A parked run writes `.blocked.json` and one `pause` decision line |
| CHK-783 | The mode registry resolves five mode modules and each returns a result record |
| CHK-784 | CLI exit codes are `0`/`1`/`2` as specified, including a refused non-roster harness |
| CHK-785 | `--json` output parses for `matrix`, `health` and `withdrawals` |
| CHK-786 | `export_nav_contract.py --check` passes; a stale contract fails |
| CHK-787 | The contract has five destinations, sixty panels, sixty rail entries, and every rail panel is owned by its destination |
| CHK-788 | `Cargo.toml` declares no dependencies and `cargo test --offline` passes |
| CHK-789 | The native binary prints a valid plan and refuses a defective contract with a non-zero exit |

---

## 318.10 Tests

| Test | Asserts | Check |
|---|---|---|
| T-RUN-01 | Registry validates, resolves by harness and by id, refuses an entry without a command | CHK-770 |
| T-RUN-02 | A clean three-cell `full_ac` round converges, writes `result.json` and `activation.json`, and reaches CRITIQUE | CHK-776, CHK-777 |
| T-RUN-03 | Two of three cells fail: one survivor, `last_agent_standing`, `verification_only_pass`, `adversarial: false` | CHK-778, CHK-781 |
| T-RUN-04 | No verifier → `unverified` with `verified: null` | CHK-779 |
| T-RUN-05 | A failing verifier → `verification_failed` with `verified: false` | CHK-780 |
| T-RUN-06 | Every cell fails → `parked`, `.blocked.json` with `no_survivor` | CHK-782 |
| T-RUN-07 | `no_ac` runs one round and completes | CHK-783 |
| T-RUN-08 | An unassigned cell is not frozen and not spawned | CHK-776 |
| T-RUN-09 | The process mode registry resolves the five modes | CHK-783 |
| T-RUN-10 | `adverge.pipeline.entry.run_pipeline` reaches the engine through the registry | CHK-783 |
| T-RUN-11 | An empty matrix is legacy: it runs the registry's harnesses and says so | CHK-772, CHK-776 |
| T-RUN-12 | A missing registry refuses with `no_agent_registry` | CHK-772 |
| T-RUN-13 | The activation snapshot names mode, revision and the frozen harnesses | CHK-776 |
| T-RUN-14 | Membership transitions are append-only and include `membership.frozen` | CHK-782 |
| T-RUN-15 | The frozen revision is recorded and survives into the result | CHK-776 |
| T-RUN-16 | A non-member is absent from `effective()` and present in `inventory()` | CHK-776 |
| T-CLI-01 | `agent matrix` reports legacy in one line, and ten cells in JSON | CHK-785 |
| T-CLI-02 | `agent assign` makes the matrix authoritative and writes one config key | CHK-785 |
| T-CLI-03 | `disable`, `enable`, `unassign` produce `cell_disabled` and `unassigned` | CHK-785 |
| T-CLI-04 | A non-roster harness is refused with exit 1 | CHK-784 |
| T-CLI-05 | `agent workflow add` limits schedulability; `remove` drains | CHK-785 |
| T-CLI-06 | `agent health` prints score, state and counts | CHK-785 |
| T-CLI-07 | A task-less membership call is a typed refusal, not a traceback | CHK-784 |
| T-CLI-08 | `withdraw-global` persists a durable withdrawal and lists it | CHK-785 |
| T-CLI-09 | An invalid decision on an unknown task is refused | CHK-784 |
| T-CLI-10 | `--json` output parses for three subcommands | CHK-785 |
| T-CLI-11 | `agent` is registered without displacing `refs`, `calibration`, `doctor`, `part311` | CHK-785 |
| T-CLI-12 | A missing argument exits `2` | CHK-784 |
| T-NAT-01 | The checked-in contract matches a fresh export byte for byte | CHK-786 |
| T-NAT-02 | Five destinations, sixty panels, sixty rail entries, documented order | CHK-787 |
| T-NAT-03 | Every rail panel is owned by the destination that lists it | CHK-787 |
| T-NAT-04 | `agents-view` and `matrix-config` are present in the native rail | CHK-787 |
| T-NAT-05 | `tauri.conf.json` declares one window and the current version | CHK-787 |
| T-NAT-06 | The crate declares zero dependencies and its tests pass with `--offline` | CHK-788 |
| T-NAT-07 | The binary prints a valid plan with the expected counts | CHK-789 |
| T-NAT-08 | A defective contract is refused with a non-zero exit | CHK-789 |

`test_engine.py`

<<<FILE:test_engine.py>>>

`test_cli.py`

<<<FILE:test_cli.py>>>

`test_native.py`

<<<FILE:test_native.py>>>

---

## 318.11 Files checklist

CREATE:

- `adverge/agents/__init__.py`, `adverge/agents/registry.py` — §318.1
- `adverge/runner/__init__.py`, `adverge/runner/prompts.py`, `adverge/runner/engine.py` — §318.2, §318.3
- `adverge/modes/{__init__,no_ac,partial_ac,full_ac,main_sidekick_ac,llm_verifier_ac}.py` — §318.4
- `peerforge/agent_cli.py` — §318.5
- `scripts/gui/export_nav_contract.py` — §318.6
- `native-gui/nav_contract.tsv`, `native-gui/src-tauri/{Cargo.toml,src/lib.rs,src/main.rs}` — §318.6
- `adverge/agents.yaml.example` — §318.7
- `design/spec/audits/part318_refimpl/{test_engine,test_cli,test_native}.py` — §318.10

EXTEND (additive):

- `adverge/subsystems/process_guard.py` — `stdin_text` keyword, default `None`
- `adverge/config.json` — `agent_membership.max_rounds`, `agent_membership.verify_command`
- `peerforge/cli.py` — register the `agent` family
- `native-gui/src-tauri/tauri.conf.json` — version only
- `design/spec/audits/spec_lint_v992.py` — the next-free cursor moves to this Part

---

## 318.12 Reconciliation

PART 317 §317.19 declared four items open. This Part closes them, and under the precedence rule of Part 0 this Part is authoritative where the two touch:

1. **§317.19 item 1 (no mode runner).** Superseded: `adverge/modes/*` exists and every mode delegates to one engine that calls the hook once per round. §317.8.1's call-site table is now realised, and the engine is the single implementation of it.
2. **§317.19 item 2 (no CLI).** Superseded: sixteen `peerforge agent` actions. The routes remain the single writer; the CLI adds no rule.
3. **§317.19 item 3 (editor host).** Narrowed, not fully superseded: the engine resolves, freezes and reports, so the regions have a real data path; wiring the regions into `panels.js` is still a renderer decision and `panels.js` remains untouched on purpose.
4. **§317.19 item 4 (native parity).** Superseded for the parity core: the contract, its validation and the plan renderer are built and tested. The Tauri WebKit window binding remains unbuilt and is named in §318.13.
5. **FREEZE-1.** Nothing in GENERATE, CRITIQUE, REVISE, VERIFY, convergence or the tiebreaker changes. The engine supplies phase *prompts* and a round loop; the objection parser reads one marker, and convergence acceptance still goes through `accept_converged_verdict` from PART 317.
6. **`process_guard`.** One additive keyword. The default path is unchanged, which is why the six PART 316 suites and the four PART 317 suites still pass.
7. **Roster.** The registry does not admit a harness outside INV-601, and the example omits the two whose invocation this document does not define. No identifier is invented.
8. **`cells.py`.** §318.3.1 supersedes the §317.6 copy with two additive changes (`restrict_to`, and `effective()` excluding non-members). Under the precedence rule the newer copy is authoritative; PART 317's own verifier reports the file as superseded rather than as drift, and this Part's verifier compares it with disk.

---

## 318.13 What is still open, stated exactly

1. **The Tauri window binding is not compiled.** `native-gui/src-tauri` is now a dependency-free crate that builds and tests offline, but the WebKit/GTK binding needs system development packages that are not present on this host. The parity *core* is built; the window is configured.
2. **`muse` and `devin` have no documented invocation.** The example registry omits them; a run reports them unspawnable rather than failing at `127`. Closing this needs an operator decision, not a guess.
3. **Phase prompt quality is unmeasured.** The prompts are minimal and self-contained by design; whether a given harness produces good critiques with them is an empirical question this Part does not answer, and does not claim to.
4. **`panels.js` still does not mount the two regions.** The data path exists; the mount is a renderer decision left to the shell owner.

---

## 318.14 Next free

After PART 318:

* **Next free PART:** 319
* **Next free invariant:** INV-5536
* **Next free check:** CHK-790

---

# END-SPEC ADDENDUM — PART 318

> **Next free after PART 318:** PART 319; INV-5536; CHK-790.
