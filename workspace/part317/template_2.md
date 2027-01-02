## 317.7 The loss policy

One deterministic decision per round boundary. No policy is applied mid-spawn, because a spawn that is already running has already spent its tokens.

**File:** `adverge/membership/policy.py`

<<<FILE:policy.py>>>

### 317.7.1 Fixed decision order

The order is normative because the alternatives record different facts for the same failure:

1. **LLM axis first.** A route-class failure with a fallback LLM and budget left becomes `failover`. Failover keeps the harness id, so it keeps critic identity and the pool size; it is strictly preferable to substitution whenever the *route* is sick.
2. **Harness axis second.** A harness-class failure with an unused active member becomes `substitute`, bounded by `max_substitutions_per_phase`. A cell that is `withdrawn`, `quarantined`, `failed`, `paused` or `draining` is never a substitute.
3. **Zero present third.** No draft at all becomes `park`: the run holds with a resume token and asks once. There is nothing to continue with, so `continue` is not offered as a silent default.
4. **Below the floor fourth.** `on_degrade` decides: `ask` holds, `continue` degrades, `fail` fails the stage. `auto_continue_when: last_agent_standing` pre-answers the one-survivor case so an unattended run is not blocked by a question nobody is there to answer.
5. **Otherwise** the run continues and reports its `run_class`.

### 317.7.2 The three policy values that matter

| Key | Values | Default | What it decides |
|---|---|---|---|
| `on_degrade` | `ask` \| `continue` \| `fail` | `ask` | what a below-floor round does |
| `auto_continue_when` | `never` \| `last_agent_standing` | `last_agent_standing` | whether exactly one survivor proceeds without a human |
| `allow_last_agent_standing` | `true` \| `false` | `true` | whether one survivor may run at all |

The shipped pair is `ask` + `last_agent_standing`. That is the operator requirement in one line: *finish if you can — half a loaf beats nothing — ask when finishing would change what the result means, and never call one member's verdict convergence.* A run that wants to hold in every degraded round sets `on_degrade: ask` and `auto_continue_when: never`; a headless CI run sets `on_degrade: continue`. Both are configuration, not code.

### 317.7.3 What a one-survivor run actually is

With one member, CRITIQUE produces `N*(N-1) = 0` pairs, so the objection set is empty; VERIFY still runs the full deterministic suite; the convergence predicate compares an empty set to an empty set and reports convergence as soon as verification passes. That verdict is *not* adversarial agreement. The system therefore:

1. Skips REVISE (there is nothing to revise against) and runs one GENERATE, one CRITIQUE-that-produces-nothing, one VERIFY per stage.
2. Reports `verdict: verification_only_pass`, `adversarial: false`, `run_class: last_agent_standing`, plus a `quorum` block naming the configured pool, the survivor, and the codes that removed every other member.
3. Suppresses the convergence write to the group-experience pool: recording a one-member "convergence" would teach the learning layer that a sick pool produces good outcomes.
4. Delivers the artifact. Verification is the deterministic judge; the product of a one-member run is a verified draft with no adversarial corroboration, labelled exactly that way.

**The pair-collapse rule.** With two members the critique set is two ordered pairs, which is genuine disagreement, so `run_class` stays `adversarial`. The one-survivor rule is scoped to `present == 1`, not to `present < floor`; a two-member run below a three-member floor is `quorum_degraded: true` alongside `adversarial: true`.

---

## 317.8 The round boundary

**File:** `adverge/membership/hook.py`

<<<FILE:hook.py>>>

### 317.8.1 Where the hook is called

| Mode | Call site | Gate applied |
|---|---|---|
| `full_ac` | after `verify_run` returns and after the convergence block, once per round | full policy |
| `batch`, `rsi`, `llm_verifier_ac`, `explore_ac` | after each inner dispatch returns | full policy |
| `partial_ac` | after each role step | failover only; fixed roles are not substituted |
| `main_sidekick_ac` | after each review round | failover only; a lost Main or Sidekick degrades, holds or fails |
| `no_ac` | after the single GENERATE | failover only; a lost sole agent holds or fails |

The call is additive at the boundary; no predicate, threshold, or weight inside the phases changes. This is the same discipline Part 313's quorum gate already established.

### 317.8.2 The correlated-outage sweep, step by step

1. Finalize drains (`draining` → `withdrawn`) — after the phases that were already running have returned.
2. Count present drafts. A path that is missing, empty, or `None` is absent; a configured-but-dead member never satisfies a floor.
3. Classify every non-present outcome onto its axis.
4. Aggregate route failures: one `record_failure` per failing member, one circuit decision per LLM.
5. For each LLM whose circuit just opened, quarantine every **active, non-present** member bound to it, with one cause. A member that produced a draft this round is skipped.
6. Ask the policy for exactly one action, execute it through the injected spawn callables, record the outcome.

### 317.8.3 The four mid-run scenarios the operator named

| Scenario | What the system does | What the operator sees |
|---|---|---|
| A harness is withdrawn while in use | state `draining`; current phase finishes; `withdrawn` at the next boundary | AGENTS region row: `draining` then `withdrawn`, with the reason |
| A harness is removed with `mode="now"` | immediate `withdrawn`; the caller kills the process group | the same row, one boundary earlier |
| The LLM API fails for one cell | `l_401/402/429/5xx` classified; circuit per LLM; failover if a fallback is declared, else quarantine | `circuit_open` on every affected row, one health event |
| Every LLM fails at once | all cells quarantined, `present == 0`, `park`, `.blocked.json` with a resume token, one `health.requires_decision` | a held run, the reason, and Continue/Pause/Abort that actually do something |

### 317.8.4 Resume is a gate, not a button that pretends

`resume_parked()` clears the hold only when at least one member is eligible. With nothing eligible it returns `{"resumed": false, "reason": "no_eligible_member"}` and leaves the hold in place — releasing a hold that would immediately re-hold reads to an operator as a broken control, and a control that lies is worse than one that refuses.

---

## 317.9 Service routes

All routes are additive to Part 13 and follow the stdlib router's existing contract: one JSON body in, `(status, payload)` out.

**File:** `gui/backend/membership_routes.py`

<<<FILE:membership_routes.py>>>

**Endpoints, in words.**

| Route | Method | Effect |
|---|---|---|
| `/api/v3/agents/matrix` | POST | mode, revision, one row per roster harness, the schedulable subset, and a reason histogram |
| `/api/v3/agents/matrix/assign` | POST | `{harness, llm}` — binds a cell; 400 on an empty LLM |
| `/api/v3/agents/matrix/unassign` | POST | `{harness}` — clears the binding; reason becomes `unassigned` |
| `/api/v3/agents/matrix/enable` | POST | `{harness, enabled}` — the switch, binding preserved |
| `/api/v3/agents/matrix/add` | POST | `{harness}` — re-admits a roster harness as an unassigned cell; 400 for a non-roster id |
| `/api/v3/agents/matrix/remove` | POST | `{harness}` — deletes the cell; roster untouched; 404 when absent |
| `/api/v3/workflows/members` | POST | `{workflow, harness, action: add\|remove\|remove_now\|activate}` |
| `/api/v3/agents/health/axes` | POST | composite health, per-cell axes, LLM circuits, revision |
| `/api/v3/agents/activation` | POST | freeze or re-read a task's activation snapshot without spawning |
| `/api/v3/membership/state` | POST | `{task_id}` — members, states, codes, durable withdrawals |
| `/api/v3/membership/withdraw` | POST | `{task_id, harness, mode, scope, reason}` — `drain` by default |
| `/api/v3/membership/restore` | POST | `{task_id, harness}` — clears the run record and the durable one |
| `/api/v3/membership/withdrawals` | POST | the durable list |
| `/api/v3/membership/withdrawals/add` | POST | durable withdrawal with no task id, for use before a run exists |
| `/api/v3/membership/withdrawals/clear` | POST | clears one; 404 when there was nothing to clear |
| `/api/v3/membership/decision` | POST | `{task_id, action: continue\|pause\|abort}` — recorded once |
| `/api/v3/membership/hold` | POST | `{task_id}` — the hold record and the resume token |

**Rules.**

1. **No path parameters.** The router matches an exact `(method, path)`; anything needing an argument is a body field. This is stated because it is the reason every route above is a POST, including the two reads.
2. **Typed refusals.** `400` carries `error` and `fields`; `404` names the missing id; `409` means the run exists but is not frozen. A refusal never returns `200` with an empty list, because that is indistinguishable from success.
3. **Secrets are never returned.** A provider is read for its `id` only; `api_key_env` is a variable name, and an API key value is never read or echoed.
4. **The legacy answer is unchanged.** `GET /api/v3/agents/health` and every pre-existing route keep their shapes; the axis detail is a separate route (INV-5508).

---

## 317.10 Operator surface

The operator needs three things and nothing else: what is alive, what is degraded, and the choice to continue or hold. All three live inside surfaces that already exist.

### 317.10.1 The AGENTS region

**File:** `gui/frontend/agents-region.js`

<<<FILE:agents-region.js>>>

Region contract, point by point:

1. **Header** — `AGENTS`, a middot, `N of M present`, then the actions. Two actions at most; the rest live in the existing overflow.
2. **Purpose line** — at most 120 characters, states the consequence, never restates the header. Three cases: one survivor (`verified alone; the result is labelled non-adversarial`), zero survivors (`the run is holding`), partial loss (`continues with the rest`).
3. **Table** — exactly six columns at rest: `MEMBER · HARNESS · LLM · STATE · AXIS · SINCE`, one row per member, single-line cells, `—` for not applicable.
4. **State is text plus glyph.** `● active · ◐ draining · ◍ quarantined · ✕ failed · ○ withdrawn · ❚❚ paused`. Colour is never the only carrier, so the region survives a monochrome screen and a colour-blind reader.
5. **Footer** — the provenance rule: values come from `membership.json` and the LLM circuits; nothing in the region is recomputed.
6. **Unmeasured prints `—`** with `title="Not measured"`, never a zero and never the last known value.

### 317.10.2 The matrix editor

**File:** `gui/frontend/matrix-editor.js`

<<<FILE:matrix-editor.js>>>

The editor renders the four layers as `LAYER` plus `REASON` and turns one gesture into one request. It deliberately does not re-implement the cascade: `plan(edit)` produces `{endpoint, body, label, hint, confirm}` and the backend decides what the edit means. Two implementations of one rule is how a GUI and a CLI start disagreeing, and the disagreement is invisible until an operator acts on it.

In legacy mode the region says so in one sentence — `Unconfigured matrix — every approved harness routes as before.` — instead of printing nine rows that say "disabled" when the truth is "never configured".

### 317.10.3 What does not change, stated as a list because it is the requirement

| Surface | Status |
|---|---|
| Five destinations, their order, their paths | unchanged (`nav.js` untouched) |
| 60 rail ids and their partition | unchanged (`rail-tiers.js` untouched) |
| Panel mounts and the shared empty state | unchanged (`shell.js`, `panels.js` untouched) |
| Palette and theme tokens | unchanged (no new colour literal) |
| Density budget and the tooltip gate | unchanged; the gate stays green (`0 untitled`) |
| Status strip | one added cell: `agents N/M · state`, `data-warn` on degrade, `agents — (stale)` when the measurement is old |
| `index.html` | two added `<script>` tags, nothing else |

The two new modules mount into the existing `agents-view` panel when it is selected. A panel with no module still renders the shared empty state; the agents view now has one.

---

## 317.11 Configuration

The two blocks ship in `adverge/config.json` exactly as below.

```json
{
  "agent_matrix": {
    "enabled": true,
    "revision": 0,
    "cells": {},
    "workflows": {}
  },
  "agent_membership": {
    "enabled": true,
    "freeze_pool_at_dispatch": true,
    "llm_circuit": {
      "failure_threshold": 3,
      "cooldown_seconds": 60,
      "half_open_probes": 1
    },
    "loss_policy": {
      "on_degrade": "ask",
      "auto_continue_when": "last_agent_standing",
      "quorum_floor_source": "mode_minimum",
      "degrade_floor": 1,
      "allow_last_agent_standing": true,
      "max_failovers_per_agent": 1,
      "max_substitutions_per_phase": 1,
      "decision_timeout_seconds": 0
    },
    "telemetry": {
      "emit_every_round": true,
      "stale_after_seconds": 15
    }
  }
}
```

**Defaults and rationale.**

1. **`cells: {}` is the non-breaking default.** No assignment has ever been made, so the matrix is legacy and every roster harness routes as before. The first `assign` is what makes the matrix authoritative, and that is an operator act, not an upgrade side effect.
2. **`on_degrade: ask` plus `auto_continue_when: last_agent_standing`** — hold when the choice changes the meaning of the result, finish when one survivor can still be verified. Both are visible in the AGENTS region while the run is live.
3. **`quorum_floor_source: mode_minimum`** reads the mode table (`no_ac` 1, `partial_ac` 3, `full_ac` 2, `main_sidekick_ac` 2, `llm_verifier_ac` 2) so the floor cannot drift from the mode definitions; an explicit integer overrides it.
4. **`decision_timeout_seconds: 0`** means wait indefinitely when a decision is required. A non-zero value converts a timeout into `abort` with `cause: decision_timeout`; a timeout is never consent to continue.
5. **`max_failovers_per_agent: 1`** — each hop changes which LLM is billed and how long a round takes; two hops per cell per run is indistinguishable from retrying a dead route.
6. **Session override.** `session_config.agent_membership.loss_policy` deep-merges over the file, so one headless run can set `on_degrade: continue` without editing configuration on disk.

---
