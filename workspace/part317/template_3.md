## 317.12 Invariants

| ID | Sev | Statement |
|---|---|---|
| INV-5487 | H | An agent is the cell `(harness, llm)`. The matrix is authoritative for *where* a cell runs; membership is authoritative for *whether* it may run; neither silently overwrites the other. |
| INV-5488 | H | Eligibility is resolved through four layers in the fixed order matrix → switch → workflow → runtime, and the first failing layer names the reason. No eligibility answer is a bare boolean that hides which layer failed. |
| INV-5489 | H | With `agent_matrix.cells == {}` the system is in `legacy` mode: every roster harness resolves `legacy_unconfigured` and is eligible, and the run is byte-identical to the pre-Part behaviour. |
| INV-5490 | H | Once at least one cell exists the matrix is `authoritative`: a harness with no assigned LLM resolves `unassigned` and is never spawned, and no code path substitutes the default routing chain for it. |
| INV-5491 | H | Unassigning an LLM clears a binding and needs no operator restore; withdrawing a cell records an operator decision with a reason and is never cleared by assigning a route. A `scope: global` withdrawal is honoured by every later run until restored. |
| INV-5492 | H | The cell switch is independent of the binding: disabling a cell keeps its LLM id, so re-enabling needs no reassignment. |
| INV-5493 | H | The roster of INV-601 is unchanged. `add_harness` refuses a non-roster identifier and `remove_harness` never edits the roster; the matrix may hold fewer cells than the roster at any time. |
| INV-5494 | H | Workflow membership is a separate layer per workflow. An empty membership map inherits every configured cell; the first explicit entry makes the workflow authoritative; removing the last member is expressed as `inactive`, never by emptying the map. |
| INV-5495 | H | Removing a cell from a workflow drains by default: no new work is scheduled, the in-flight phase is not aborted, and `finalize_drains()` writes `withdrawn` at the next boundary. Immediate removal is opt-in and its caller owns the process group. |
| INV-5496 | H | A matrix edit rewrites only the `agent_matrix` block of `adverge/config.json`, atomically, preserving every other key byte-identically. |
| INV-5497 | H | Every mutation increments `revision`. Dispatch freezes a snapshot naming that revision; a later mutation appends `membership.frozen_ignored` and never mutates or aborts the in-flight run. |
| INV-5498 | H | Every spawn outcome is classified into exactly one code before any policy runs. Classification uses exit status and stderr only; an unmatched outcome is `u_unclassified` with its axis derived from route health, and both code and axis are recorded. |
| INV-5499 | H | Exactly one circuit exists per LLM id and is shared by every cell bound to it. A correlated outage opens one circuit, produces one sweep, and quarantines each affected active, non-present member once. |
| INV-5500 | H | A half-open circuit admits at most `half_open_probes` spawns; a failed probe re-opens the circuit and restarts the cooldown; a success closes it. |
| INV-5501 | H | A member that produced a draft in the round is never quarantined because a peer on the same LLM failed. |
| INV-5502 | H | Quarantine is not withdrawal: a quarantined cell keeps its identity and binding and re-enters the pool automatically when its circuit closes. |
| INV-5503 | H | Quorum is counted from present drafts, never from configured members: a configured-but-dead cell cannot satisfy a floor. |
| INV-5504 | H | The loss decision order is fixed: LLM-axis failover, then harness-axis substitution, then zero-present park, then the below-floor policy, then none. No other order is permitted. |
| INV-5505 | H | Failover preserves the harness id and therefore critic identity; it is bounded to `max_failovers_per_agent` per cell per run and every hop is recorded. |
| INV-5506 | H | Substitution is bounded to `max_substitutions_per_phase`, records a tombstone for the lost cell, and never transfers per-agent statistics to the replacement. |
| INV-5507 | H | A run with exactly one present member is `run_class: last_agent_standing`, reports `verdict: verification_only_pass` and `adversarial: false`, skips REVISE, and suppresses the group-experience convergence write. |
| INV-5508 | H | A converged verdict is accepted only when `effective_quorum >= 2` and the run class is adversarial. The convergence predicate, its thresholds, and the tiebreaker weights are unchanged (FREEZE-1). |
| INV-5509 | H | With no present member the run parks: `.blocked.json` carries the reason, the stage, the round, the revision and a resume token, and exactly one `health.requires_decision` event is emitted on the transition. |
| INV-5510 | H | Resume re-evaluates the gate and refuses with a named reason (`no_eligible_member`) when nothing can generate; a refusal never clears the hold and never raises. |
| INV-5511 | H | Continue, pause and abort are always available while a run is live. Pause takes effect at a round boundary only; abort is explicit and is the only decision that discards remaining work. |
| INV-5512 | M | A decision request is announced once per transition, not once per round; an acknowledged degradation is not re-asked until the state changes again. |
| INV-5513 | H | Health is one score, one categorical state, a component map with fixed weights (0.40/0.25/0.20/0.15), and a `measured_at`. A value older than `stale_after_seconds` reports `stale: true` and is never rendered as fresh. |
| INV-5514 | M | Cells the operator deliberately disabled or never assigned are excluded from the health denominator; deliberate off is not sickness. |
| INV-5515 | M | Every new route is additive, uses an exact path with no path parameters, and refuses with a typed status: `400` with `fields`, `404` naming the id, `409` for a run that is not frozen. No route returns `200` with an empty list in place of a refusal. |
| INV-5516 | M | No route returns a secret. Provider records are read for ids only; `api_key_env` is returned as a variable name and an API key value is never read or echoed. |
| INV-5517 | M | The GUI delta is additive: no new destination, no new panel, no new palette literal, and no edit to `nav.js`, `rail-tiers.js`, `shell.js`, `panels.js` or `theme.css`. The AGENTS region and the matrix editor mount inside the existing `agents-view` panel; the status strip gains one cell; `index.html` gains two script tags. |
| INV-5518 | M | The AGENTS region renders exactly six columns at rest, a purpose line of at most 120 characters, state as text plus glyph, and `—` with `title="Not measured"` for any value that was not measured. Abort is the only decision that requires confirmation. |
| INV-5519 | M | `agent_matrix.enabled = false` yields byte-identical run behaviour, result record and ledger content to the pre-Part system. A degrade, failover or substitution never changes the mode, the role bindings, the tiebreaker weights, or the verification thresholds of the run it rescues. |

---

## 317.13 Checks

| Check | Asserts |
|---|---|
| CHK-735 | The classifier is total and deterministic: the same `(returncode, stderr, flags)` always yields the same code, and every code is in the §317.3 table |
| CHK-736 | Each documented stderr sample classifies to its own code (`401`, `402`, `403`, model-retired, `429`, context, `5xx`, network, key-missing) |
| CHK-737 | Exit status outranks stderr: `127`, `124`, and a negative return code classify to their harness codes |
| CHK-738 | An unmatched outcome is `u_unclassified`, its axis follows route health, and both code and axis are recorded |
| CHK-739 | N cells on one LLM produce one open circuit, and the circuit opens at `failure_threshold`, not at the first failure |
| CHK-740 | A half-open circuit admits one probe, a failed probe re-opens and restarts the cooldown, and a success closes it |
| CHK-741 | A member that produced a draft is not quarantined by a peer's failure on the same LLM |
| CHK-742 | In legacy mode all ten roster harnesses resolve `legacy_unconfigured` and are eligible |
| CHK-743 | The first assignment makes the matrix authoritative, and an unassigned harness resolves `unassigned` and is absent from the eligible set |
| CHK-744 | Disabling a cell keeps its LLM id, and re-enabling restores eligibility with no reassignment |
| CHK-745 | `add_harness` refuses a non-roster identifier and stores nothing; `assign` refuses an empty LLM id |
| CHK-746 | Workflow `add`, `remove` (drain) and `remove_now` produce `active`, `draining` and `inactive`; membership in one workflow never leaks into another |
| CHK-747 | `remove_harness` deletes the cell, leaves the roster intact, and returns `False` on a second call |
| CHK-748 | The runtime layer reports `circuit_open` and `withdrawn` and only fires after the matrix, switch and workflow layers pass |
| CHK-749 | Every mutation increments `revision` exactly once and `summary()["revision"]` agrees with it |
| CHK-750 | Saving the matrix preserves every other config key byte-identically and writes atomically |
| CHK-751 | The dispatch snapshot is written once, cites the frozen revision, and lists the eligible set the run actually had |
| CHK-752 | Quorum is computed from present drafts; a configured-but-dead cell cannot satisfy it |
| CHK-753 | Every `(present, floor, on_degrade, auto_continue_when, allow_last_agent_standing)` combination returns the documented action and `run_class` |
| CHK-754 | Failover keeps the harness id, increments `failovers` once, and records the hop |
| CHK-755 | Substitution records a tombstone for the lost cell, respects the per-phase budget, and never picks an ineligible cell |
| CHK-756 | A one-member run reports `verification_only_pass`, `adversarial: false`, skips REVISE, and writes no group-experience convergence record |
| CHK-757 | A converged verdict with `effective_quorum < 2` is withheld, and the convergence predicate and tiebreaker weights are byte-identical to the pre-Part implementation |
| CHK-758 | Park writes `.blocked.json` with reason, stage, round, revision and resume token, and emits exactly one decision event |
| CHK-759 | Resume is refused with `no_eligible_member` while nothing is eligible, succeeds after a restore, and clears the hold |
| CHK-760 | Health returns score, state, component map and fixed weights; an old measurement reports `stale: true` |
| CHK-761 | A deliberately disabled or unassigned cell is excluded from the health denominator |
| CHK-762 | Every new route is registered, every path is exact and parameter-free, and no pre-existing route is displaced |
| CHK-763 | Refusals are typed: `400` with `fields`, `404` naming the id, `409` for a run that is not frozen |
| CHK-764 | No response carries an API key value; provider reads are id-only |
| CHK-765 | `nav.js`, `rail-tiers.js`, `shell.js`, `panels.js` and `theme.css` are unmodified, and the destination/panel counts are unchanged |
| CHK-766 | The AGENTS region renders six columns, a purpose line of at most 120 characters, text plus glyph for state, and `—` for an unmeasured value |
| CHK-767 | Each of the eight editor gestures maps to exactly one endpoint and one body, and `assign` without an LLM produces no plan |
| CHK-768 | `agent_matrix.enabled = false` produces a byte-identical result record and ledger |
| CHK-769 | A mutation arriving for a frozen run is recorded as `membership.frozen_ignored` and the run's member list is unchanged |

---

## 317.14 Tests

| Test | Asserts | Check |
|---|---|---|
| T-MATX-01 | Empty cells → legacy mode, ten eligible, `legacy_unconfigured`; a disabled block is never authoritative | CHK-742 |
| T-MATX-02 | The first assignment → authoritative mode, three eligible, a fifth harness `not_configured` | CHK-743 |
| T-MATX-03 | `unassign` → `unassigned` at the matrix layer, absent from the eligible set | CHK-743 |
| T-MATX-04 | `disable` → `cell_disabled` with the LLM id kept; `enable` restores eligibility | CHK-744 |
| T-MATX-05 | `assign` admits a roster harness; a non-roster identifier raises and stores nothing | CHK-745 |
| T-MATX-06 | Workflow `add` limits eligibility to the member; `remove` gives `draining` (still expected); `remove_now` gives `not_in_workflow`; another workflow is unaffected | CHK-746 |
| T-MATX-07 | `remove_harness` deletes the cell, the roster keeps the id, a second remove returns `False` | CHK-747 |
| T-MATX-08 | The runtime layer reports `circuit_open` and `withdrawn` | CHK-748 |
| T-MATX-09 | One mutation → one revision increment; `summary()` agrees | CHK-749 |
| T-MATX-10 | `save()` preserves another config section, persists the cell, and reloads the revision | CHK-750 |
| T-MATX-11 | The dispatch snapshot persists, lists the eligible set, and cites the revision | CHK-751 |
| T-MATX-12 | Nine stderr samples map to their codes; axis helpers agree | CHK-736 |
| T-MATX-13 | Exit-status precedence, honest `u_unclassified`, derived axis, non-integer input, empty draft | CHK-735, CHK-737, CHK-738 |
| T-MATX-14 | Threshold behaviour, one circuit per LLM, a second LLM unaffected | CHK-739 |
| T-MATX-15 | Half-open admits one probe, a failed probe re-opens, a success closes, `measured_at` present | CHK-740 |
| T-MATX-16 | Composite states, weight bounds, staleness, count capping, exclusion of unconfigured cells | CHK-760, CHK-761 |
| T-MATX-17 | A durable withdrawal seeds the next run with the recorded reason and `decided_by: operator` | INV-5491 |
| T-MATX-18 | `drain` marks `draining`, removes the cell from the eligible set, and finalizes at the boundary | CHK-746, INV-5495 |
| T-MATX-19 | `mode="now"` writes `withdrawn` immediately | INV-5495 |
| T-MATX-20 | Two harnesses on one dead LLM produce one circuit and a two-cell sweep; the member with a draft survives | CHK-739, CHK-741 |
| T-MATX-21 | Failover keeps the harness id, spends one hop, lands on the fallback LLM | CHK-754 |
| T-MATX-22 | A harness failure substitutes an unused active member and tombstones the lost one | CHK-755 |
| T-MATX-23 | One survivor degrades without a decision, with `run_class: last_agent_standing` | CHK-753, CHK-756 |
| T-MATX-24 | Zero survivors park, write the hold with a resume token, and ask once | CHK-758 |
| T-MATX-25 | Resume refuses with `no_eligible_member`, succeeds after a restore, clears the hold | CHK-759 |
| T-MATX-26 | Eight policy combinations return the documented action, and two survivors stay adversarial | CHK-753 |
| T-MATX-27 | One-survivor convergence is withheld; genuine convergence is accepted; unconverged is never labelled converged | CHK-757 |
| T-MATX-28 | A frozen mutation is recorded as `membership.frozen_ignored`; the member list is unchanged; `runtime_view` names the open circuit | CHK-769 |
| T-MATX-29 | All seventeen routes are registered, no path carries a parameter, a pre-existing route survives | CHK-762 |
| T-MATX-30 | The unconfigured matrix reports legacy mode with ten eligible cells | CHK-742 |
| T-MATX-31 | Assign makes the matrix authoritative, rewrites one key, and the inventory reports `not_configured` for the rest | CHK-743, CHK-750 |
| T-MATX-32 | Unassign, disable, workflow add and drain each produce their own reason; the inventory stays ten rows | CHK-743, CHK-744, CHK-746 |
| T-MATX-33 | Health names both axes and a composite; `404`, `400` and `409` paths are typed | CHK-760, CHK-763 |
| T-MATX-34 | Region model: six columns, bounded purpose line, worst-state header, glyph plus text, `—` for a missing LLM | CHK-766 |
| T-MATX-35 | Unmeasured values, minute/hour formatting, stale badge, `data-warn`, empty health | CHK-760, CHK-766 |
| T-MATX-36 | Decision wire shape, abort-only confirmation, unknown choice rejected, hint length | INV-5518 |
| T-MATX-37 | Eight gestures map to one endpoint and one body each; `assign` without an LLM and `add` without a harness produce no plan | CHK-767 |

**Files, and how to run them.**

```bash
python3 design/spec/audits/part317_refimpl/test_matrix.py        # 35 checks
python3 design/spec/audits/part317_refimpl/test_health.py        # 39 checks
python3 design/spec/audits/part317_refimpl/test_membership.py    # 57 checks
python3 design/spec/audits/part317_refimpl/test_routes.py        # 42 checks
node    design/spec/audits/part317_refimpl/test_agents_region.js # 53 checks
```

`test_matrix.py`

<<<FILE:test_matrix.py>>>

`test_health.py`

<<<FILE:test_health.py>>>

`test_membership.py`

<<<FILE:test_membership.py>>>

`test_routes.py`

<<<FILE:test_routes.py>>>

`test_agents_region.js`

<<<FILE:test_agents_region.js>>>

---

## 317.15 Files checklist

CREATE:

- `adverge/health/__init__.py` — package surface for the three health modules
- `adverge/health/failure_codes.py` — §317.3 classifier (`classify_spawn`, `classify_draft`, `axis_of`)
- `adverge/health/route_circuit.py` — §317.4 `ProviderCircuit`, `RouteHealth`, injected clock
- `adverge/health/circuit_registry.py` — process-wide circuit built from configuration
- `adverge/health/composite.py` — §317.5 score, state, staleness
- `adverge/matrix/__init__.py` — package surface for the matrix
- `adverge/matrix/cells.py` — §317.6 `MatrixState`, `Cell`, `Resolution`, `freeze_at_dispatch`
- `adverge/membership/__init__.py` — package surface for membership
- `adverge/membership/store.py` — §317.6 `MembershipStore`, `Member`, durable withdrawals, decision ledger
- `adverge/membership/policy.py` — §317.7 `LossPolicy`, `decide_loss`, verdict helpers
- `adverge/membership/hook.py` — §317.8 `apply_round_boundary`, `resume_parked`, `runtime_view`
- `adverge/membership/withdrawals.json` — created on the first durable withdrawal, never shipped empty
- `gui/backend/membership_routes.py` — §317.9 routes and `ROUTES_EXTENSION`
- `gui/frontend/agents-region.js` — §317.10.1 region model and mount
- `gui/frontend/matrix-editor.js` — §317.10.2 editor model and mount
- `design/spec/audits/part317_refimpl/test_matrix.py` — T-MATX-01..11
- `design/spec/audits/part317_refimpl/test_health.py` — T-MATX-12..16
- `design/spec/audits/part317_refimpl/test_membership.py` — T-MATX-17..28
- `design/spec/audits/part317_refimpl/test_routes.py` — T-MATX-29..33
- `design/spec/audits/part317_refimpl/test_agents_region.js` — T-MATX-34..37

EXTEND (additive only; no existing body is rewritten):

- `adverge/config.json` — the two blocks of §317.11, inserted alphabetically first
- `adverge/pipeline/entry.py` — one freeze call after the mode is resolved, before dispatch
- `gui/backend/main.py` — one `ROUTES.update(...)` for the membership extension
- `gui/frontend/index.html` — two `<script>` tags after `sources-workspace.js`
- `design/spec/audits/spec_lint_v992.py` — the `registry.next_free` expectation moves to the cursor this Part sets

---

## 317.16 Compatibility and reconciliation

This Part adds modules, two config blocks, one dispatch call, one route mount, two script tags and two GUI regions. It changes no predicate, threshold, weight, mode, role binding, destination or panel. Eight earlier statements are now read through this Part, and because the build rule requires an explicit naming to override, they are named here.

1. **Part 105 MP-10** — "if a provider is removed while in use, the mapping falls back to the default chain." That rule stands for a provider record that no longer exists. It does **not** apply to a deliberately unassigned cell: falling back there would resurrect the harness the operator switched off. The two cases are distinguished by `unassigned` versus `provider_missing`, and only the second falls back.
2. **Part 105 MP-14** — "all changes are saved immediately to `config.json`." Unchanged, and narrowed to one key: a matrix edit replaces `agent_matrix` and nothing else, atomically.
3. **Part 105 MP-19..MP-21** — per-harness workflow config files and `HarnessConfigManager`. Unchanged: a cell's LLM is still applied through the existing manager, so a harness that needs a generated config file still gets one.
4. **INV-601/INV-602 (roster and prohibition).** Unchanged. The matrix holds a subset of the roster and never admits a non-roster id; `validate_pool()` still runs at load.
5. **INV-603/604/605 (persisted health, three consecutive failures, five-minute recovery).** Unchanged at the harness level. This Part adds a *second* breaker at the LLM level, because the harness probe (`command -v`) cannot see a revoked key. Both are reported; neither replaces the other.
6. **INV-609 (Full AC falls back to any available agent) and INV-610 (selector strategies).** The fallback now happens through the policy: LLM-axis failures fail over, harness-axis failures substitute, and the selection strategies are untouched.
7. **INV-687 (Full AC maintains harness diversity).** Restated precisely: diversity is over *harnesses*, not LLMs. Two cells sharing one LLM are still two harnesses, and a Full AC group must contain two distinct harness ids. The correlated-failure risk of a shared LLM is handled by §317.4, not by banning the sharing.
8. **INV-694 (pre-phase availability gate).** The gate still runs before every phase. Its failure mode is now the policy decision: `fail` keeps the descriptive error existing consumers expect, while `degrade` and `park` are the new, explicit outcomes. `low_effective_quorum` keeps its status and reason string.
9. **Part 63 §63.2 `select_harness_for_role` and Part 95 `AgentFailover`.** Untouched. Spawn-level retry stays where it is; the round boundary is a new layer above it, which is why one member's `429` still costs one retry and one circuit, not two of each.
10. **Part 313 §7.5 quorum gate.** Its counting rule is reused verbatim (`assert_effective_quorum`); its action is now the policy decision, whose `fail` branch reproduces the original status and reason.
11. **Part 316 density, tooltip gate, `sources` panel, native parity.** Unchanged. The new regions use the existing type ramp and row grammar; the tooltip gate reports `23 module(s), 22 control(s), 0 untitled` after this Part, against `21 module(s)` before it.

**What is explicitly unchanged.** The five destinations and their order; the 60 rail ids and their partition; the density budget; the five provenance values; the status-strip staleness rule; the mode table and `min_agents`; `validate_pool()` and the agent purge; the `harness_mappings` schema of Part 141; and every predicate, threshold and weight inside GENERATE, CRITIQUE, REVISE, VERIFY, convergence and the tiebreaker.

---

## 317.17 Anti-FOMO rejection-reason row

| Rejected idea | Reason |
|---|---|
| Retry every member independently when the LLM fails | Multiplies a correlated outage by the pool size: ten cells × two spawner attempts × the CLI timeout before the round notices. One LLM circuit is cheaper and produces one record. |
| Switch to a different *harness* when the LLM fails | Hides harness-specific defects and breaks critic identity: the cell that failed a model call is not the cell that produced every draft it is scored on. Failover keeps the id; substitution is reserved for harness-axis failures. |
| Silent single-agent convergence | An empty critique set satisfies the convergence predicate vacuously, so a one-member run would be recorded as adversarial agreement and would train the learning layer on a sick pool. |
| Unbounded failover chains | Each hop changes which LLM is billed and how long a round takes; two hops per cell per run is indistinguishable from retrying a dead route. One hop, one restore probe. |
| A ninth surface, a health dashboard, or a new panel | The status strip is already the only always-visible element and already owns degradation honesty; a second dashboard violates the density budget and competes with the surfaces that were just consolidated. |
| A modal decision dialog | A modal containing a form containing a table is a prohibited composition and blocks the operator from reading the run they are deciding about. The decision lives in the AGENTS region header. |
| Treating a rate limit as a harness failure | A `429` is a route fact. Attributing it to the harness removes a working cell and preserves a broken route — the exact inversion of the correct policy. |
| Auto-continuing after an unanswered decision | A timeout is not consent. A non-zero `decision_timeout_seconds` converts to `abort` with `cause: decision_timeout`, never to a silent continue. |
| A per-workflow copy of the matrix | Two copies of one truth diverge the first time a cell is edited in one workflow. Membership is the per-workflow dimension; the cell definition stays single. |
| Writing health into `config.json` on every read | A read that writes is a write amplification problem and a crash hazard. Runtime health lives in `membership.json` and the circuit; configuration holds decisions only. |
| A single `enabled: false` pool flag instead of reasons | One boolean cannot distinguish "never configured", "switched off", "not in this workflow" and "withdrawn by you" — and each needs a different repair. |
| Disabling the whole pipeline when the matrix is empty | Breaks every existing deployment on upgrade. Legacy mode exists precisely so an unconfigured tree behaves exactly as it did before. |

---

## 317.18 Diagrams

```mermaid
%%{init: {'theme':'base','themeVariables':{'primaryColor':'#4DD0E1','primaryTextColor':'#1A1A2E','primaryBorderColor':'#4DD0E1','lineColor':'#4DD0E1','secondaryColor':'#FFB74D','tertiaryColor':'#81C784','background':'#1A1A2E','mainBkg':'#1A1A2E','nodeBorder':'#4DD0E1','clusterBkg':'#1A1A2E','clusterBorder':'#4DD0E1','titleColor':'#f8f8f2','edgeLabelBackground':'#1A1A2E'}}}%%
flowchart LR
    classDef cell fill:#fff9c4,stroke:#f9a825;
    classDef gate fill:#e8f5e9,stroke:#2e7d32;
    classDef bad fill:#fce4ec,stroke:#c62828;
    classDef ok fill:#e3f2fd,stroke:#1565c0;

    A["cell<br>harness + llm"]:::cell --> L1{"L1 assigned?"}:::gate
    L1 -->|no| X1["unassigned<br>matrix layer"]:::bad
    L1 -->|yes| L2{"L2 switched on?"}:::gate
    L2 -->|no| X2["cell_disabled<br>matrix layer"]:::bad
    L2 -->|yes| L3{"L3 in this workflow?"}:::gate
    L3 -->|no| X3["not_in_workflow<br>workflow layer"]:::bad
    L3 -->|draining| X4["draining<br>workflow layer"]:::bad
    L3 -->|yes| L4{"L4 harness ok<br>and circuit closed?"}:::gate
    L4 -->|no| X5["harness_missing / circuit_open<br>runtime layer"]:::bad
    L4 -->|yes| OK["eligible"]:::ok
    %% legend: ─── Primary #4DD0E1 · ┈┈┈ Optional #B0BEC5 · ╌╌╌ Training dashed
```

```
ROUND BOUNDARY (one pass, fixed order)

  spawn outcomes
      │
      ▼
  ┌────────────────────┐  one circuit per LLM: 1 open, 1 sweep
  │ classify 317.3     │──► circuit open? ──► quarantine peers on that LLM
  └────────────────────┘                     (never a peer with a draft)
      │
      ▼
  ┌────────────────────┐  keeps harness id and critic identity
  │ llm axis?          │──► failover ────────────────┐
  └────────────────────┘                             │
      │ harness axis?                                │
      ▼                                              │
  ┌────────────────────┐  withdrawn/draining never    │
  │ substitute?        │  eligible ───────────────────┤
  └────────────────────┘                              │
      │ present vs floor                              │
      ▼                                               │
  ┌───────────────────────────────────────────────┐   │
  │ 0 present      → park + resume token          │   │
  │ 1 present      → verification_only_pass       │◄──┘
  │ below floor    → on_degrade ask|continue|fail │
  │ >= floor       → continue, adversarial        │
  └───────────────────────────────────────────────┘
      │
      ▼
  membership.json (atomic) · ledger/*.jsonl (append)
  health.updated · health.requires_decision (transition only)
      │
      ▼
  STATUS STRIP   agents 3/4 · degraded · ●        data-warn=true
  AGENTS region  MEMBER HARNESS LLM STATE AXIS SINCE   [Continue][Pause]
  MATRIX region  HARNESS LLM SWITCH WORKFLOW LAYER REASON
```

```
ACTIVATION, AS THE OPERATOR SEES IT

  config.json                     runtime
  ┌──────────────────────┐        ┌──────────────────────┐
  │ agent_matrix.cells   │        │ membership.json      │
  │  hermes → llm-a   on │        │  hermes  active      │
  │  kimi   → llm-a   on │        │  kimi    quarantined │
  │  muse   → (none)     │        │  muse    withdrawn   │
  │  pi     → llm-b   off│        │  pi      active      │
  └──────────┬───────────┘        └──────────┬───────────┘
             │                               │
             └──────────┬────────────────────┘
                        ▼
                 resolve(harness)
                        │
      eligible: hermes  │  every other cell names its layer and reason
```

---

## 317.19 What is not done, and why

1. **The mode runners do not call the hook in this tree.** `adverge/modes/*` does not exist here; §317.8.1 states the exact call site for each mode, and the hook is exercised end-to-end by T-MATX-17..28 through its public signature. Claiming the call is wired when the module it belongs to is absent would be a false PASS.
2. **No CLI subcommands are added.** The routes are the single writer, and `adverge agent ...` remains as specified in Part 63; adding a second writer path in this Part would create the divergence §317.17 rejects. The CLI gap is named, not hidden.
3. **The matrix editor is a model plus a mount, not a wired panel.** `agents-view` has no module in this tree; the two regions mount when a host passes the container. `panels.js` is untouched on purpose.
4. **Native parity is stated, not built.** The Tauri shell is configured and contains no Rust source; the regions are DOM-agnostic models, so parity is a renderer decision rather than a second implementation.
5. **Health is measured per process.** Cross-process aggregation would need a shared store; `measured_at` plus `stale` is the honest boundary of what one process can assert.

---

## 317.20 Next free

After PART 317:

* **Next free PART:** 318
* **Next free invariant:** INV-5520
* **Next free check:** CHK-770

The previous tail declared `INV-5486 / CHK-734` while `INV-5486` and `CHK-734` already existed; the cursor above is measured against this file, and `design/spec/audits/spec_lint_v992.py` is updated in the same change so the gate checks the corrected value rather than the stale one.

---

# END-SPEC ADDENDUM — PART 317

> **Next free after PART 317:** PART 318; INV-5520; CHK-770.
