# PART 317 — AGENT ACTIVATION MATRIX, WORKFLOW MEMBERSHIP, AND GRACEFUL LOSS

**Status:** ADDITIVE. Default-on for the matrix switch, legacy-safe for an unconfigured tree. FREEZE-1 preserved: no predicate, threshold, or weight inside GENERATE, CRITIQUE, REVISE, VERIFY, convergence or the tiebreaker is modified; §317.16 names every additive call site.

**Purpose:** answer four operator questions with code rather than intent, and keep a run alive while the answers change underneath it.

1. *May I leave a harness with no LLM assigned, and does that switch it off?* Yes — and the answer names which of four layers turned it off.
2. *May I switch a configured harness off for one workflow without editing its configuration?* Yes — membership is a separate, per-workflow layer.
3. *May I add or remove a harness from a workflow?* Yes — `add` admits, `remove` drains, and neither edits `agents.yaml`.
4. *What happens when the last few agents die mid-run, including the case where the LLM API dies and takes every harness bound to it at once?* The run continues on what is left, labels what it produced, reports health continuously, and asks the operator to continue or hold when the choice changes the meaning of the result.

**Provenance:** the operator requirement, stated across three rounds of review: an agent is the combination of a harness and an LLM; either half can fail; a deliberate stop must be expressible; the workflow must survive the loss of almost every agent; and the GUI polish already delivered must not be disturbed. Every existing behaviour this Part extends is cited by Part and section inside this document.

---

## 317.0 Why this Part exists

### 317.0.1 What was read, and what was not

Read in full or at the cited anchors: Part 3.1 (`agents.yaml` schema, ten-harness roster, `harness` uniqueness), Part 63 (§63.1 `agent_health.py`, §63.2 `select_harness_for_role`), Part 95 (§95.8 `agent_failover.py`, POOL-12 failure log), Part 105 (harness-provider matrix, MP-1..MP-26), Part 141 (§1.5 `harness_mappings[agent] = {provider_id, model_id}`), INV-601/602 (roster and prohibition), INV-603/604/605 (health persistence, three failures, five-minute recovery), INV-609/610 (fallback and selector strategies), INV-687/688/689/694 (diversity, deterministic cycling, log, pre-phase gate), Part 313 (navigation model, 60 panels, five destinations), Part 316 (density contract, tooltip gate, `sources` panel, native parity).

Not read: the implementation of the frozen phases. This Part adds call sites at their boundaries only, so it does not need their internals — and does not claim to have audited them.

### 317.0.2 The four questions, and the one-sentence answers

| Question | Answer in this Part |
|---|---|
| Is an unassigned harness disabled? | Yes. `unassigned` is a first-class reason, reported at the matrix layer, and an unassigned cell is never spawned. §317.6.3 |
| Can a configured harness be inactive in one workflow only? | Yes. Workflow membership is a separate layer; a cell can be active in `full` and inactive in `quick`. §317.6.4 |
| Can a harness be added to or removed from a workflow? | Yes. `add` makes it a member; `remove` drains it — no new work, in-flight work finishes. §317.6.5 |
| What survives when almost everything fails? | The last survivor finishes, labelled `verification_only_pass`; zero survivors hold with a resume token; health is always visible; continue/pause is always available. §317.7, §317.8 |

### 317.0.3 What is not in this Part

No new destination, no new panel, no ninth surface, no palette literal, no change to `nav.js`, `rail-tiers.js`, `shell.js`, `panels.js` or `theme.css`. The operator surface is one status-strip cell and two regions mounted inside the existing `agents-view` panel. No provider record is created, edited, or invented: a cell binds to an *existing* `routing_overrides.providers[].id`.

### 317.0.4 Identifier allocation

| Family | Range | Count |
|---|---|---|
| Invariants | INV-5487..5519 | 33 |
| Checks | CHK-735..769 | 35 |
| Tests | T-MATX-01..37 | 37 |
| Config keys | `agent_matrix.*`, `agent_membership.*` | two blocks |
| Events | `agent_activation.frozen`, `membership.*`, `health.*` | ten types |

The previous banner and tail disagreed about the next free identifier (the banner said `INV-5480`, the tail said `INV-5486`). Measured against the file, `INV-5486` and `CHK-734` already exist, so this Part begins at `INV-5487` and `CHK-735`, and §317.20 states the corrected cursor. That is a correction, not a renumbering: no identifier in this file changes value.

---

## 317.1 Composition: an agent is a cell

An `agents.yaml` entry declares `id`, `harness`, `api_backend`, `api_base`, `api_key_env`, `command`. The matrix binds that harness to one LLM record — a `routing_overrides.providers[]` entry carrying `{id, provider, model, base_url, api_key_env}`. The effective agent is therefore the pair `(harness, llm)`; this Part calls it a **cell**.

Three consequences drive every rule that follows, and each was verified against the shipped tree rather than assumed:

1. **One cell per harness.** `agents.yaml` requires unique `harness` values (POOL-2), so the harness id *is* the cell key and the LLM is an attribute. A second agent on the same harness is not expressible, and this Part does not invent a way to express it.
2. **Failures correlate on the LLM axis.** Two harnesses bound to one LLM share one failure domain. A pool of ten harnesses bound to three LLM records is three failure domains, not ten. This is why §317.4 keeps one circuit per LLM and not one per harness.
3. **The matrix is not the whole answer.** A cell may be perfectly configured and still not runnable: switched off, not a member of this workflow, withdrawn for this run, or quarantined because its LLM's circuit is open. Four different conditions, four different repairs — so the system reports four different reasons.

**Terminology.** *Roster* — the ten approved harnesses of INV-601. *Cell* — one harness plus at most one LLM. *Layer* — one of matrix, workflow, runtime. *Member* — an entry in a run's `membership.json`. *Present* — a member that produced a usable draft this round. *Floor* — the quorum minimum for the mode.

---

## 317.2 The activation cascade

Eligibility is a conjunction of four layers, evaluated in a fixed order, and the **first failing layer names the reason**. A bare boolean would be cheaper and useless: "off" has four repairs, and an operator who is told only "off" cannot tell an unassigned cell from a withdrawn one.

```
L1 matrix     cell exists and has an assigned LLM          reason: not_configured | unassigned
L2 switch     cell.enabled is true                         reason: cell_disabled
L3 workflow   member of this workflow, not draining        reason: not_in_workflow | draining
L4 runtime    harness probe ok, LLM circuit not open       reason: harness_missing | circuit_open
              membership state active                      reason: withdrawn | failed | paused | quarantined
                                                           reason: eligible
```

**Truth table for the three operator gestures**, because these are the gestures that answer the question:

| Matrix cell | LLM assigned | Switch | Workflow membership | Result |
|---|---|---|---|---|
| absent | — | — | — | `not_configured` (or `legacy_unconfigured` in legacy mode) |
| present | no | any | any | `unassigned` — disabled by construction |
| present | yes | off | any | `cell_disabled` — binding preserved |
| present | yes | on | not a member | `not_in_workflow` — off in this workflow only |
| present | yes | on | draining | `draining` — expected, not schedulable |
| present | yes | on | active | `eligible` unless the runtime layer says otherwise |

**Rule — the reason is data, not prose.** `Resolution.reason` is a stable token from the table above, and every consumer (API, CLI, GUI, health) prints it rather than re-deriving a sentence. A test asserts the token for every row of the table (`T-MATX-01..08`), so a future layer cannot be added without adding its reason.

---

## 317.3 Failure classification

Every spawn outcome is classified before any policy runs. The classifier is pure, total, and deterministic: the same `(returncode, stderr, flags)` always yields the same code, and it never invents a cause.

**File:** `adverge/health/failure_codes.py`

<<<FILE:failure_codes.py>>>

**Rules.**

1. **Evidence only.** A code is assigned from an exit status or a stderr signature. Draft quality, refusal text, and wall-clock duration are not spawn evidence; draft rejection has its own path (`classify_draft`) and its own `d_*` codes so the two cannot double-count.
2. **Unmatched is honest.** An unrecognised failure is `u_unclassified`; its *axis* is then taken from observed route health, and both the code and the derived axis are recorded, so an indirect attribution stays auditable.
3. **Exhausted transients only.** A `429` that the spawner already retried does not demote a healthy route. `attempts_exhausted=False` keeps `retry_eligible` false.
4. **Key failures are harness-axis.** A missing `api_key_env` is a configuration fact about the harness entry, not an API refusal, so it is `h_key_env_missing` and repairs by fixing the environment, not by failing over the LLM.

---

## 317.4 Two-axis health: one circuit per LLM

Health is two values, not one. A cell is reachable when its harness is executable **and** its LLM's circuit is not open.

**File:** `adverge/health/route_circuit.py`

<<<FILE:route_circuit.py>>>

**File:** `adverge/health/circuit_registry.py`

<<<FILE:circuit_registry.py>>>

**Rules.**

1. **LLM-scoped, not harness-scoped.** The circuit is keyed by the LLM record id. Five harnesses on one dead API produce one circuit, one cooldown, and one quarantine sweep — not five retry storms.
2. **Half-open is single-probe.** After `cooldown_seconds`, exactly `half_open_probes` spawns are admitted. A success closes the circuit; a failed probe re-opens it and restarts the cooldown, so a flapping provider cannot be hammered by a probe per round.
3. **Quarantine is not withdrawal.** An open circuit sets member state `quarantined`; the binding and the identity survive, and the member re-enters the pool automatically when the circuit closes. Only an operator withdrawals, and only an operator restores.
4. **`measured_at` on every value.** A health value older than `telemetry.stale_after_seconds` renders as stale in every consumer; it is never presented as fresh. This is the same 15-second rule the status strip already uses.
5. **A present member is never quarantined by a peer.** If a member produced a real draft this round, a peer's failure on the same LLM does not remove it: a draft is better evidence that the route works than another cell's failure is evidence that it does not.

---

## 317.5 Composite health

One number and one categorical state, so "how bad is it" has a single answer on a status strip and a legible answer without arithmetic.

**File:** `adverge/health/composite.py`

<<<FILE:composite.py>>>

**The four components and their fixed weights.**

| Component | Weight | Meaning |
|---|---|---|
| alive | 0.40 | present drafts / cells the workflow expects |
| harness | 0.25 | cells whose executable probe passed |
| llm | 0.20 | cells whose LLM circuit is not open |
| margin | 0.15 | `min(1, (alive − floor) / floor)`, 0 below the floor |

**Rules.**

1. **Weights are constants, not configuration.** A score that can be re-weighted is a score two operators cannot compare. The component map ships with the value, so a disagreement can be located rather than argued about.
2. **Health counts what was expected, not what exists.** A cell the operator deliberately disabled is excluded from `configured`; choosing to run with three harnesses scores the same as a healthy three. A harness that was never assigned was never expected.
3. **States are ordered and total.** `nominal` (score ≥ 0.75 and alive ≥ floor), `degraded` (some loss, workable), `critical` (exactly one survivor or score < 0.35), `halted` (no survivor — the only state in which nothing can be generated).
4. **Stale is a state, not a rounding.** `stale: true` plus `age_seconds` ships in the payload; a GUI renders `agents — (stale)` rather than the last known numbers.

---

## 317.6 The matrix as state

The matrix is a document, not a sentence in a log: cells, workflow memberships, and a revision that every consumer can cite.

**File:** `adverge/matrix/cells.py`

<<<FILE:cells.py>>>

### 317.6.1 Two modes, and why the distinction is the whole non-breaking argument

| Mode | When | Behaviour |
|---|---|---|
| `legacy` | no cell has ever been configured (`cells == {}`), or the block is disabled | every roster harness resolves `legacy_unconfigured` and is eligible; routing is exactly what it was before this Part |
| `authoritative` | at least one cell exists | the matrix is the operator's expressed intent, so a harness with no assigned LLM is deliberately off, not "unconfigured, use the default chain" |

The shipped `adverge/config.json` carries `"cells": {}`, so a tree that never opens the matrix behaves identically to the pre-Part tree. The moment the operator assigns one cell, the matrix becomes authoritative — because at that point "no assignment" is a decision the operator can see, not an omission they cannot.

This is also where the file's existing MP-10 rule is preserved and narrowed. MP-10 says a *removed provider* falls back to the default chain. That rule stands for a provider record that no longer exists. It does not apply to a *deliberately unassigned* cell: falling back there would resurrect exactly the harness the operator switched off. §317.16 states the reconciliation.

### 317.6.2 Cells, bindings, and the four gestures

| Gesture | Method | Effect on the binding | Effect on eligibility | Reversible by |
|---|---|---|---|---|
| assign | `assign(harness, llm)` | sets the LLM | on (matrix layer passes) | unassign |
| unassign | `unassign(harness)` | clears the LLM | off, reason `unassigned` | assign again — no operator restore needed |
| disable | `set_enabled(harness, False)` | **kept** | off, reason `cell_disabled` | enable |
| enable | `set_enabled(harness, True)` | kept | on | disable |
| add | `add_harness(harness)` | none (unassigned cell) | off until assigned | remove |
| remove | `remove_harness(harness)` | cell deleted | absent from the matrix; roster unchanged | add |

Two invariants follow, and they are the reason `unassign` and `withdraw` are different words:

* **A withdrawal is operator intent with a reason and it outlives a task.** It is written to `adverge/membership/withdrawals.json` with `scope: global`, and every later run freezes that cell as already withdrawn. Re-assigning an LLM must never clear it.
* **An unassignment is the absence of a binding.** Restoring it needs nothing but an assignment; it carries no reason because there is no decision to record beyond the edit itself.

### 317.6.3 Unassigned is off, and it is reported as unassigned

`resolve()` returns `unassigned` at the matrix layer for any cell with `llm is None`. No code path substitutes the default chain for an unassigned cell in authoritative mode. The cell also stops counting toward health (`expected: false`), so switching a harness off deliberately does not look like a sick pool.

Empty-string LLM ids are rejected by `assign()` rather than coerced: silently accepting `""` would create a cell that looks configured and can never spawn — the exact class of defect this Part exists to remove.

### 317.6.4 Workflow membership, and the empty-means-inherit rule

Membership is per workflow: `agent_matrix.workflows[<name>].members = {harness: active|draining|inactive}`.

* **Empty map means inherit.** A workflow with no explicit members inherits every configured cell. An empty workflow is never "nobody may run", because that would make a fresh workflow silently disable the pipeline.
* **The first explicit entry makes the workflow authoritative.** From then on, a harness not listed is `not_in_workflow`.
* **Removing the last member is expressed as `inactive`**, not by emptying the map — otherwise removing the last permission would silently re-grant every permission.

### 317.6.5 Removing a harness from a workflow: drain by default

`remove_member(workflow, harness, mode="drain")` writes `draining`. A draining cell is not scheduled and its current phase is not aborted; at the next round boundary `finalize_drains()` turns it into `withdrawn`. `mode="now"` writes `withdrawn` immediately and is the only form that can strand an in-flight spawn, so it is opt-in and its caller owns the process group.

The distinction matters for the case the operator named — *"survive removing a specific harness-llm agent while it is currently being used"*: the default removal cannot corrupt a phase in progress, and the fast removal is available when a phase is known to be stuck.

### 317.6.6 The dispatch freeze

`freeze_at_dispatch(task_dir, config, session_config)` writes `tasks/<task_id>/activation.json` once, before any spawn: mode, revision, workflow, one row per resolved cell, and the eligible set. A later edit bumps the matrix revision and cannot change what that run was allowed to use. A mutation that arrives for a frozen run appends `membership.frozen_ignored` naming the request and continues — the run is never mutated and never aborted, and the operator is never left believing otherwise.

### 317.6.7 Membership as state

The matrix says what *could* run; the membership store records what *did*, and in which state. It is a file, not a sentence in a log, and it is the only writer of a member's state.

**File:** `adverge/membership/store.py`

<<<FILE:store.py>>>

**The state vocabulary is closed**, and each state has exactly one writer:

| State | Meaning | Written by | Schedulable |
|---|---|---|---|
| `active` | configured, a member, and reachable | freeze, circuit close, restore | yes |
| `draining` | being removed; in-flight work may finish | operator `drain` | no |
| `quarantined` | its LLM's circuit is open; identity and binding intact | circuit open | no |
| `withdrawn` | the operator removed it for this run or durably | operator, drain finalization | no |
| `failed` | harness-axis terminal for this run | round boundary | no |
| `paused` | held by an operator decision | `pause_all` | no |

**Rules.**

1. **Frozen at dispatch, idempotent.** `freeze()` runs once and never re-snapshots mid-run; a second call returns the same ids.
2. **Atomic writes, append-only history.** `save()` writes a sibling temporary file, fsyncs, and replaces; every transition appends exactly one full record to `ledger/agent_membership.jsonl`, so replay never has to fold diffs.
3. **A durable stop outlives the task.** `save_withdrawal()` writes `adverge/membership/withdrawals.json`; `freeze()` seeds every later run from it. `restore()` clears the run record and the durable one together, and nothing else clears the durable one.
4. **No state is invented.** A caller can only call a transition method; there is no `set_state()` for a shortcut.

---
