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

```python
#!/usr/bin/env python3
"""Deterministic spawn-outcome classification for the two failure axes (PART 317 §317.3).

An agent in this tree is one *cell*: a harness bound to one LLM record
(`agents.yaml` harness + `routing_overrides.providers[]` entry). A failure is
attributed to exactly one axis so the loss policy can choose between
failing-over the route (the LLM is sick) and substituting the harness (the
executable is sick). The distinction matters because both axes are live at once:
one dead LLM is shared by every harness bound to it, while one dead harness is
not.

Contract:

*   `classify_spawn(returncode, stderr, attempts_exhausted=..., route_consecutive_failures=...)`
    returns a frozen `FailureCode`. It never raises for any input type; a
    non-integer return code is reported as `u_unclassified` rather than
    crashing the boundary.
*   Precedence, highest first: 127 (executable absent), 124 (spawner timeout),
    negative return code (signal), ordered stderr signature table, unmatched.
*   Only an *exhausted* transient (429/5xx/network) is retry-eligible, so a
    single rate limit that the spawner already retried does not demote a route
    that is otherwise healthy.
*   stdout is draft content and is never used as failure evidence.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Sequence, Tuple

AXIS_HARNESS = "harness"
AXIS_LLM = "llm"
AXIS_DRAFT = "draft"
AXIS_UNKNOWN = "unknown"

HARNESS_CODES: Tuple[str, ...] = (
    "h_127_binary_missing",
    "h_signal_crash",
    "h_timeout",
    "h_key_env_missing",
    "h_config_invalid",
)
LLM_CODES: Tuple[str, ...] = (
    "l_401_auth",
    "l_402_quota",
    "l_403_forbidden",
    "l_404_model_retired",
    "l_429_rate",
    "l_400_context",
    "l_5xx_provider",
    "l_network",
)
DRAFT_CODES: Tuple[str, ...] = ("d_sanity", "d_empty", "d_unstable")
UNKNOWN_CODES: Tuple[str, ...] = ("u_unclassified",)

ALL_CODES: Tuple[str, ...] = HARNESS_CODES + LLM_CODES + DRAFT_CODES + UNKNOWN_CODES

RETRY_CODES: Tuple[str, ...] = ("l_429_rate", "l_5xx_provider", "l_network", "h_timeout")

# Ordered: the first match wins, so specific patterns precede broad ones. Matched
# case-insensitively against stderr only, truncated to 8,000 characters so a
# pathological stack trace cannot dominate a round.
SIGNATURES: List[Tuple[str, str]] = [
    (r"[A-Z0-9_]+_API_KEY\s*(is\s*)?(unset|missing|not[_ ]set)"
     r"|api[_ ]key[_ ]?(is[_ ])?(unset|missing|not[_ ]set)"
     r"|missing api key|api_key_env .* unset|no api key",
     "h_key_env_missing"),
    (r"unknown provider|provider .* not (configured|found)|invalid harness config",
     "h_config_invalid"),
    (r"\b401\b|unauthorized|invalid[_ ]api[_ ]key|authentication[_ ]error", "l_401_auth"),
    (r"\b402\b|insufficient[_ ]quota|quota[_ ]exceeded|billing|out of credit", "l_402_quota"),
    (r"\b403\b|forbidden|permission denied for (model|key)", "l_403_forbidden"),
    (r"model[_ ]not[_ ]found|no such model|model .*(retired|deprecated|unavailable)",
     "l_404_model_retired"),
    (r"\b429\b|rate[_ ]limit|too many requests", "l_429_rate"),
    (r"context[_ ]length|maximum context|too many tokens|prompt is too long", "l_400_context"),
    (r"\b(500|502|503|504|529)\b|bad gateway|service unavailable|overloaded", "l_5xx_provider"),
    (r"dns|name or service not known|connection refused|tls|ssl|certificate|econnreset",
     "l_network"),
]


@dataclass(frozen=True)
class FailureCode:
    """One classified outcome. Frozen so a policy cannot rewrite the evidence."""

    code: str
    axis: str
    retry_eligible: bool
    detail: str

    @property
    def is_llm_axis(self) -> bool:
        return self.axis == AXIS_LLM

    @property
    def is_harness_axis(self) -> bool:
        return self.axis == AXIS_HARNESS

    def to_dict(self) -> dict:
        return {"code": self.code, "axis": self.axis,
                "retry_eligible": self.retry_eligible, "detail": self.detail}


def axis_of(code: str) -> str:
    """Return the axis that owns a code; unknown codes are the unknown axis."""
    if code in HARNESS_CODES:
        return AXIS_HARNESS
    if code in LLM_CODES:
        return AXIS_LLM
    if code in DRAFT_CODES:
        return AXIS_DRAFT
    return AXIS_UNKNOWN


def codes_for_axis(axis: str) -> Sequence[str]:
    """The codes a GUI may group under one axis heading. Total, never raises."""
    if axis == AXIS_HARNESS:
        return HARNESS_CODES
    if axis == AXIS_LLM:
        return LLM_CODES
    if axis == AXIS_DRAFT:
        return DRAFT_CODES
    return UNKNOWN_CODES


def _first_signature(stderr: str) -> str:
    text = (stderr or "")[:8000]
    for pattern, code in SIGNATURES:
        if re.search(pattern, text, flags=re.IGNORECASE):
            return code
    return ""


def classify_spawn(returncode,
                   stderr: str = "",
                   attempts_exhausted: bool = True,
                   route_consecutive_failures: int = 0,
                   circuit_failure_threshold: int = 3) -> FailureCode:
    """Classify one spawn outcome into exactly one code.

    ``attempts_exhausted`` distinguishes a transient the spawner already retried
    from a first-occurrence transient. ``route_consecutive_failures`` is used
    only for the unmatched case, where the axis cannot be read from evidence and
    is taken from observed route health instead; both the code and the derived
    axis are recorded, so an indirect attribution stays auditable.
    """
    if not isinstance(returncode, int) or isinstance(returncode, bool):
        return FailureCode("u_unclassified", AXIS_UNKNOWN, False,
                           "non-integer return code from spawner")
    if returncode == 127:
        return FailureCode("h_127_binary_missing", AXIS_HARNESS, False,
                           "executable not found on PATH")
    if returncode == 124:
        return FailureCode("h_timeout", AXIS_HARNESS, True,
                           "spawner timeout; process group terminated")
    if returncode < 0:
        return FailureCode("h_signal_crash", AXIS_HARNESS, True,
                           "terminated by signal %d" % abs(returncode))

    matched = _first_signature(stderr)
    if matched:
        retry = matched in RETRY_CODES
        if retry and not attempts_exhausted:
            retry = False
        return FailureCode(matched, axis_of(matched), retry,
                           (stderr or "").strip()[:240])

    degraded_route = int(route_consecutive_failures) >= int(circuit_failure_threshold)
    return FailureCode("u_unclassified", AXIS_LLM if degraded_route else AXIS_HARNESS,
                       False, (stderr or "").strip()[:240])


def classify_draft(path_exists: bool, size_bytes: int, unstable: bool = False) -> FailureCode:
    """Draft-level rejection, kept separate from spawn classification.

    Called only after a spawn reported success. It exists so `d_*` outcomes are
    never double-counted as spawn failures, and so a successful process that
    wrote nothing is visible as `d_empty` rather than as a non-event.
    """
    if not path_exists:
        return FailureCode("d_empty", AXIS_DRAFT, False, "draft path was not created")
    if int(size_bytes) <= 0:
        return FailureCode("d_empty", AXIS_DRAFT, False, "draft file is empty")
    if unstable:
        return FailureCode("d_unstable", AXIS_DRAFT, True,
                           "draft changed between the two reads of sanity_check_draft")
    return FailureCode("d_sanity", AXIS_DRAFT, False, "draft rejected by the sanity check")
```

**Rules.**

1. **Evidence only.** A code is assigned from an exit status or a stderr signature. Draft quality, refusal text, and wall-clock duration are not spawn evidence; draft rejection has its own path (`classify_draft`) and its own `d_*` codes so the two cannot double-count.
2. **Unmatched is honest.** An unrecognised failure is `u_unclassified`; its *axis* is then taken from observed route health, and both the code and the derived axis are recorded, so an indirect attribution stays auditable.
3. **Exhausted transients only.** A `429` that the spawner already retried does not demote a healthy route. `attempts_exhausted=False` keeps `retry_eligible` false.
4. **Key failures are harness-axis.** A missing `api_key_env` is a configuration fact about the harness entry, not an API refusal, so it is `h_key_env_missing` and repairs by fixing the environment, not by failing over the LLM.

---

## 317.4 Two-axis health: one circuit per LLM

Health is two values, not one. A cell is reachable when its harness is executable **and** its LLM's circuit is not open.

**File:** `adverge/health/route_circuit.py`

```python
#!/usr/bin/env python3
"""One circuit per LLM, shared by every harness bound to it (PART 317 §317.4).

The unit is the LLM record id from `routing_overrides.providers[].id`, not the
provider vendor name and not the agent. Two harnesses bound to the same LLM are
one failure domain: when that LLM's API returns 401 or 503, both cells fail
together, and ten retries teach nothing that one circuit does not already know.

The clock is injected so the three states can be tested without sleeping.
Thread-safe: the hook may classify from the runner while the API reads a
snapshot.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

STATE_CLOSED = "closed"
STATE_OPEN = "open"
STATE_HALF_OPEN = "half_open"


@dataclass
class RouteHealth:
    """Health of one LLM id. `measured_at` is the age stamp every consumer reads."""

    llm_id: str
    state: str = STATE_CLOSED
    consecutive_failures: int = 0
    opened_at: float = 0.0
    last_ok: float = 0.0
    last_error: str = ""
    measured_at: float = 0.0
    half_open_attempts: int = 0

    def to_dict(self) -> Dict[str, object]:
        return {
            "llm_id": self.llm_id,
            "state": self.state,
            "consecutive_failures": self.consecutive_failures,
            "opened_at": self.opened_at,
            "last_ok": self.last_ok,
            "last_error": self.last_error,
            "measured_at": self.measured_at,
            "half_open_attempts": self.half_open_attempts,
        }


class ProviderCircuit:
    """LLM-scoped circuit breaker with a single-probe half-open state.

    Parameters are explicit rather than read from configuration here: the
    registry is the one place that reads config, so this class stays a pure
    state machine that tests can drive with a fake clock.
    """

    def __init__(self,
                 failure_threshold: int = 3,
                 cooldown_seconds: float = 60.0,
                 half_open_probes: int = 1,
                 clock: Optional[Callable[[], float]] = None):
        self.failure_threshold = max(1, int(failure_threshold))
        self.cooldown_seconds = max(0.0, float(cooldown_seconds))
        self.half_open_probes = max(1, int(half_open_probes))
        self._clock = clock or time.time
        self._routes: Dict[str, RouteHealth] = {}
        self._lock = threading.Lock()

    # -- internals ---------------------------------------------------------
    def _get(self, llm_id: str) -> RouteHealth:
        key = str(llm_id or "")
        if key not in self._routes:
            self._routes[key] = RouteHealth(llm_id=key, measured_at=self._clock())
        return self._routes[key]

    # -- reads -------------------------------------------------------------
    def snapshot(self) -> List[Dict[str, object]]:
        with self._lock:
            return [self._routes[k].to_dict() for k in sorted(self._routes)]

    def state(self, llm_id: str) -> str:
        """Advance open → half_open when the cooldown elapsed, then return state."""
        with self._lock:
            route = self._get(llm_id)
            if (route.state == STATE_OPEN
                    and (self._clock() - route.opened_at) >= self.cooldown_seconds):
                route.state = STATE_HALF_OPEN
                route.half_open_attempts = 0
                route.measured_at = self._clock()
            return route.state

    def eligible(self, llm_id: str) -> bool:
        """True when a spawn may proceed: closed, or half-open with probe budget."""
        state = self.state(llm_id)
        if state == STATE_CLOSED:
            return True
        if state == STATE_OPEN:
            return False
        with self._lock:
            route = self._get(llm_id)
            if route.half_open_attempts < self.half_open_probes:
                route.half_open_attempts += 1
                route.measured_at = self._clock()
                return True
            return False

    def age_seconds(self, llm_id: str) -> float:
        """Seconds since the last measurement for this LLM id; inf when never measured."""
        with self._lock:
            route = self._routes.get(str(llm_id or ""))
            if route is None or not route.measured_at:
                return float("inf")
            return max(0.0, self._clock() - route.measured_at)

    # -- writes ------------------------------------------------------------
    def record_success(self, llm_id: str) -> None:
        with self._lock:
            route = self._get(llm_id)
            route.state = STATE_CLOSED
            route.consecutive_failures = 0
            route.half_open_attempts = 0
            route.last_ok = self._clock()
            route.last_error = ""
            route.measured_at = self._clock()

    def record_failure(self, llm_id: str, code: str = "", detail: str = "") -> str:
        """Record one route-class failure; return the resulting state."""
        with self._lock:
            route = self._get(llm_id)
            route.consecutive_failures += 1
            route.last_error = ("%s: %s" % (code, detail[:120])).strip(": ")
            route.measured_at = self._clock()
            if route.state == STATE_HALF_OPEN:
                # A failed probe re-opens immediately and restarts the cooldown.
                route.state = STATE_OPEN
                route.opened_at = self._clock()
                route.half_open_attempts = 0
            elif route.consecutive_failures >= self.failure_threshold:
                route.state = STATE_OPEN
                route.opened_at = self._clock()
            return route.state

    def reset(self, llm_id: str) -> bool:
        """Operator reset. Returns False when the id was never seen."""
        with self._lock:
            route = self._routes.get(str(llm_id or ""))
            if route is None:
                return False
            route.state = STATE_CLOSED
            route.consecutive_failures = 0
            route.half_open_attempts = 0
            route.opened_at = 0.0
            route.last_error = "operator_reset"
            route.measured_at = self._clock()
            return True
```

**File:** `adverge/health/circuit_registry.py`

```python
#!/usr/bin/env python3
"""One process-wide circuit, built from configuration (PART 317 §317.4.3).

The registry exists so the round hook, the GUI routes and the CLI observe the
same breaker state inside one process. It is a factory plus a handle: it holds
no configuration of its own and never re-reads config on its own initiative.
`reset_circuit()` is called by a configuration reload and by tests.
"""

from __future__ import annotations

import threading
from typing import Callable, Optional

from adverge.health.route_circuit import ProviderCircuit

_LOCK = threading.Lock()
_REGISTRY: Optional[ProviderCircuit] = None


def build_circuit(config: dict, clock: Optional[Callable[[], float]] = None) -> ProviderCircuit:
    """Build a circuit from `agent_membership.llm_circuit` with documented defaults.

    A missing block is not an error: the defaults (3 failures, 60 s cooldown, one
    half-open probe) are the shipped behaviour, so an unconfigured tree still has
    correlated-outage protection.
    """
    block = (config or {}).get("agent_membership", {}) or {}
    circuit_cfg = block.get("llm_circuit", {}) or {}
    return ProviderCircuit(
        failure_threshold=int(circuit_cfg.get("failure_threshold", 3)),
        cooldown_seconds=float(circuit_cfg.get("cooldown_seconds", 60)),
        half_open_probes=int(circuit_cfg.get("half_open_probes", 1)),
        clock=clock,
    )


def get_circuit(config: dict, clock: Optional[Callable[[], float]] = None) -> ProviderCircuit:
    """Return the process circuit, building it on first use."""
    global _REGISTRY
    with _LOCK:
        if _REGISTRY is None:
            _REGISTRY = build_circuit(config, clock)
        return _REGISTRY


def reset_circuit() -> None:
    """Drop the handle (tests, or a configuration reload)."""
    global _REGISTRY
    with _LOCK:
        _REGISTRY = None
```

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

```python
#!/usr/bin/env python3
"""One health number and one categorical state for the operator (PART 317 §317.5).

The score exists so "how bad is it" has a single answer on a status strip; the
category exists so the answer is legible without arithmetic. Both are derived
from four things the system actually knows, and nothing is imputed:

    0.40  alive ratio            present / configured-in-workflow
    0.25  harness-axis ratio      cells whose executable probe passed
    0.20  llm-axis ratio          cells whose LLM circuit is not open
    0.15  margin over the floor  min(1, (alive - floor) / floor), 0 below floor

Weights are fixed constants, not configuration: a health score that can be
re-weighted is a score two operators cannot compare. `measured_at` and the
component map ship with every value so a stale number can be recognised as stale
rather than read as fresh.

States: `nominal` (score >= 0.75 and alive >= floor), `degraded` (some loss but a
workable pool), `critical` (exactly one survivor, or score < 0.35), `halted`
(no survivor). `halted` is the only state in which nothing can be generated.
"""

from __future__ import annotations

import time
from typing import Dict, Iterable, Mapping, Sequence

STATE_NOMINAL = "nominal"
STATE_DEGRADED = "degraded"
STATE_CRITICAL = "critical"
STATE_HALTED = "halted"

WEIGHTS = {"alive": 0.40, "harness": 0.25, "llm": 0.20, "margin": 0.15}


def _ratio(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 1.0
    return max(0.0, min(1.0, float(numerator) / float(denominator)))


def state_for(score: float, alive: int, floor: int) -> str:
    """Categorical state. Total over every (score, alive, floor) triple."""
    if alive <= 0:
        return STATE_HALTED
    if alive == 1 or score < 0.35:
        return STATE_CRITICAL
    if score < 0.75 or alive < max(1, floor):
        return STATE_DEGRADED
    return STATE_NOMINAL


def compute_health(*,
                   configured: int,
                   alive: int,
                   harness_ok: int,
                   llm_ok: int,
                   floor: int = 2,
                   measured_at: float | None = None,
                   stale_after_seconds: float = 15.0,
                   now: float | None = None) -> Dict[str, object]:
    """Compute the composite.

    `configured` is the number of cells the active workflow expects, not the
    roster size: a deliberately disabled harness must not depress health, and a
    harness that was never assigned was never expected.
    """
    configured = max(0, int(configured))
    alive = max(0, min(int(alive), configured))
    harness_ok = max(0, min(int(harness_ok), configured))
    llm_ok = max(0, min(int(llm_ok), configured))
    floor = max(1, int(floor))

    components = {
        "alive": _ratio(alive, configured),
        "harness": _ratio(harness_ok, configured),
        "llm": _ratio(llm_ok, configured),
        "margin": _ratio(alive - floor, floor) if alive >= floor else 0.0,
    }
    score = round(sum(components[k] * WEIGHTS[k] for k in WEIGHTS), 4)
    stamp = time.time() if measured_at is None else float(measured_at)
    reference = time.time() if now is None else float(now)
    age = max(0.0, reference - stamp)
    return {
        "score": score,
        "state": state_for(score, alive, floor),
        "components": components,
        "weights": dict(WEIGHTS),
        "counts": {"configured": configured, "alive": alive,
                   "harness_ok": harness_ok, "llm_ok": llm_ok,
                   "floor": floor},
        "measured_at": stamp,
        "age_seconds": round(age, 3),
        "stale": bool(age > float(stale_after_seconds)),
        "stale_after_seconds": float(stale_after_seconds),
    }


def from_resolutions(resolutions: Iterable[Mapping[str, object]], *,
                     floor: int = 2,
                     measured_at: float | None = None,
                     stale_after_seconds: float = 15.0) -> Dict[str, object]:
    """Compute health from `MatrixState.effective(...)` rows.

    Each row is expected to carry `expected` (bool), `eligible` (bool),
    `harness_ok` (bool) and `llm_ok` (bool). Rows that are not expected — an
    unassigned or deliberately disabled cell — are excluded from every count, so
    choosing to run with three harnesses scores the same as a healthy three.
    """
    rows: Sequence[Mapping[str, object]] = list(resolutions)
    expected = [r for r in rows if r.get("expected")]
    alive = [r for r in expected if r.get("eligible")]
    return compute_health(
        configured=len(expected),
        alive=len(alive),
        harness_ok=sum(1 for r in expected if r.get("harness_ok")),
        llm_ok=sum(1 for r in expected if r.get("llm_ok")),
        floor=floor,
        measured_at=measured_at,
        stale_after_seconds=stale_after_seconds,
    )
```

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

```python
#!/usr/bin/env python3
"""The activation matrix: harness → LLM, with four explicit enablement layers.

The operator's question this module answers is one sentence: *may this
harness-LLM pair be used in this workflow right now, and if not, which decision
turned it off?* It answers with a resolution record, never with a bare boolean,
because "off" has four different meanings that need four different repairs.

Layers, resolved in this fixed order (the first failure is the reported reason):

    L1 matrix   the harness has an assigned LLM record          `unassigned`
    L2 switch   the cell is switched on                          `cell_disabled`
    L3 workflow the cell is a member of this workflow            `not_in_workflow`
                and is not draining                              `draining`
    L4 runtime  health says the cell may spawn now               `withdrawn`, `failed`,
                                                                  `paused`, `quarantined`,
                                                                  `circuit_open`,
                                                                  `harness_missing`

Two modes, and the distinction is what keeps this Part non-breaking:

    legacy          no cell has ever been configured (`cells == {}`), or the block
                    is disabled. Every roster harness resolves as eligible and the
                    pipeline behaves exactly as it did before this Part.
    authoritative   at least one cell exists. From that moment the matrix is the
                    operator's expressed intent, so a harness with no assigned LLM
                    is *deliberately off*, not "unconfigured, use the default chain".

The ROSTER is the ten approved harnesses of INV-601. The matrix never adds to it;
`add_harness` re-admits a roster harness the operator removed, and refuses any
other identifier (INV-602). Removing a harness from the matrix is therefore not
the same act as removing it from the roster: the roster is a product decision,
the matrix cells are an operator decision.

One cell per harness. `agents.yaml` requires unique `harness` values (POOL-2), so
the harness id is the cell key and the LLM is an attribute. A second agent on the
same harness would violate that invariant and is not expressible here on purpose.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

ROSTER = (
    "muse",
    "kimi",
    "opencode",
    "pi",
    "hermes",
    "deepseek-flash-claudecode",
    "dsh",
    "cline",
    "prime-agent",
    "devin",
)

MODE_LEGACY = "legacy"
MODE_AUTHORITATIVE = "authoritative"

MEMBER_ACTIVE = "active"
MEMBER_DRAINING = "draining"
MEMBER_INACTIVE = "inactive"
MEMBER_STATES = (MEMBER_ACTIVE, MEMBER_DRAINING, MEMBER_INACTIVE)

LAYER_MATRIX = "matrix"
LAYER_WORKFLOW = "workflow"
LAYER_RUNTIME = "runtime"
LAYER_OK = "ok"

REASON_UNASSIGNED = "unassigned"
REASON_CELL_DISABLED = "cell_disabled"
REASON_NOT_IN_WORKFLOW = "not_in_workflow"
REASON_DRAINING = "draining"
REASON_ELIGIBLE = "eligible"
REASON_LEGACY = "legacy_unconfigured"
REASON_NOT_IN_ROSTER = "not_in_roster"
REASON_NOT_CONFIGURED = "not_configured"

DEFAULT_WORKFLOW = "default"
CONFIG_PATH = Path("adverge") / "config.json"


@dataclass
class Cell:
    """One harness bound to at most one LLM record."""

    harness: str
    llm: Optional[str] = None
    enabled: bool = True
    notes: str = ""
    updated_at: float = 0.0

    @property
    def assigned(self) -> bool:
        return bool(self.llm)

    @property
    def cell_id(self) -> str:
        return self.harness

    def to_dict(self) -> Dict[str, Any]:
        return {"harness": self.harness, "llm": self.llm,
                "enabled": bool(self.enabled), "notes": self.notes,
                "updated_at": float(self.updated_at)}

    @classmethod
    def from_dict(cls, row: Mapping[str, Any]) -> "Cell":
        harness = str(row.get("harness") or "")
        llm = row.get("llm")
        return cls(harness=harness,
                   llm=str(llm) if llm else None,
                   enabled=bool(row.get("enabled", True)),
                   notes=str(row.get("notes") or ""),
                   updated_at=float(row.get("updated_at") or 0.0))


@dataclass
class Resolution:
    """One cell's answer for one workflow. Every field is derived, none invented."""

    harness: str
    llm: Optional[str]
    eligible: bool
    expected: bool
    layer: str
    reason: str
    harness_ok: bool = True
    llm_ok: bool = True
    runtime_state: str = "active"

    def to_dict(self) -> Dict[str, Any]:
        return {"harness": self.harness, "cell_id": self.harness, "llm": self.llm,
                "eligible": bool(self.eligible), "expected": bool(self.expected),
                "layer": self.layer, "reason": self.reason,
                "harness_ok": bool(self.harness_ok), "llm_ok": bool(self.llm_ok),
                "runtime_state": self.runtime_state}


def _atomic_write(path: Path, payload: Dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".agent_matrix-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class MatrixState:
    """The matrix as a value: cells, workflow memberships, revision.

    Construct from configuration (`from_config`), from disk (`load`), or from a
    plain block (`__init__`). Every mutation bumps `revision`; consumers record
    the revision they froze so a later edit is provably an edit, not a mystery.
    """

    def __init__(self, block: Optional[Mapping[str, Any]] = None, clock=None):
        block = dict(block or {})
        self._clock = clock or time.time
        self.enabled = bool(block.get("enabled", True))
        self.revision = int(block.get("revision") or 0)
        self._cells: Dict[str, Cell] = {}
        for harness, row in (block.get("cells") or {}).items():
            cell = Cell.from_dict(dict(row or {}, harness=harness))
            self._cells[cell.harness] = cell
        self._workflows: Dict[str, Dict[str, str]] = {}
        for name, flow in (block.get("workflows") or {}).items():
            members = {}
            for harness, state in ((flow or {}).get("members") or {}).items():
                members[str(harness)] = str(state)
            self._workflows[str(name)] = members

    # -- construction ------------------------------------------------------
    @classmethod
    def from_config(cls, config: Optional[Mapping[str, Any]], clock=None) -> "MatrixState":
        block = (config or {}).get("agent_matrix", {}) if isinstance(config, Mapping) else {}
        return cls(block or {}, clock=clock)

    @classmethod
    def load(cls, path: Optional[Path] = None, clock=None) -> "MatrixState":
        """Read `adverge/config.json`. A missing or malformed file is empty config."""
        target = Path(path) if path is not None else CONFIG_PATH
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        return cls(data.get("agent_matrix") or {}, clock=clock)

    # -- persistence -------------------------------------------------------
    def to_block(self) -> Dict[str, Any]:
        return {
            "enabled": self.enabled,
            "revision": self.revision,
            "cells": {h: self._cells[h].to_dict() for h in sorted(self._cells)},
            "workflows": {name: {"members": dict(sorted(self._workflows[name].items()))}
                          for name in sorted(self._workflows)},
        }

    def save(self, path: Optional[Path] = None) -> Path:
        """Write only the `agent_matrix` block, preserving every other config key.

        Configuration is the operator's file: this method reads the existing
        document, replaces one key, and writes atomically. A reader of any other
        section sees no change, which is what makes a matrix edit safe to make
        while a run is in flight.
        """
        target = Path(path) if path is not None else CONFIG_PATH
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                data = {}
        except (OSError, ValueError):
            data = {}
        data["agent_matrix"] = self.to_block()
        _atomic_write(target, data)
        return target

    # -- state -------------------------------------------------------------
    def mode(self) -> str:
        """`legacy` until the operator configures the first cell, then authoritative."""
        if not self.enabled:
            return MODE_LEGACY
        return MODE_AUTHORITATIVE if self._cells else MODE_LEGACY

    def _touch(self, cell: Optional[Cell] = None) -> None:
        self.revision += 1
        if cell is not None:
            cell.updated_at = self._clock()

    def cells(self) -> List[Cell]:
        return [self._cells[h] for h in sorted(self._cells)]

    def cell(self, harness: str) -> Optional[Cell]:
        return self._cells.get(str(harness or ""))

    def roster(self) -> List[str]:
        return list(ROSTER)

    # -- cell mutations ----------------------------------------------------
    def add_harness(self, harness: str, llm: Optional[str] = None) -> Cell:
        """Re-admit a roster harness. Not in the roster is refused, not coerced."""
        name = str(harness or "")
        if name not in ROSTER:
            raise ValueError("harness %r is not in the approved roster (INV-601)" % name)
        cell = self._cells.get(name)
        if cell is None:
            cell = Cell(harness=name, llm=str(llm) if llm else None,
                        enabled=True, updated_at=self._clock())
            self._cells[name] = cell
        elif llm:
            cell.llm = str(llm)
            cell.enabled = True
        self._touch(cell)
        return cell

    def remove_harness(self, harness: str) -> bool:
        """Remove the cell (and every workflow membership) but never the roster entry."""
        name = str(harness or "")
        if name not in self._cells:
            return False
        del self._cells[name]
        for members in self._workflows.values():
            members.pop(name, None)
        self._touch()
        return True

    def assign(self, harness: str, llm: str) -> Cell:
        """Bind a harness to an LLM record id. Assigning does not withdraw anything."""
        if not str(llm or "").strip():
            raise ValueError("assign() requires a non-empty llm id; use unassign() to clear")
        cell = self._cells.get(str(harness))
        if cell is None:
            cell = self.add_harness(harness, llm)
            return cell
        cell.llm = str(llm).strip()
        cell.enabled = True
        self._touch(cell)
        return cell

    def unassign(self, harness: str) -> Cell:
        """Clear the LLM binding: the cell becomes *unassigned*, which is off.

        This is deliberately not a withdrawal. Re-assigning restores the cell
        without an operator restore, because the operator never said "stop using
        this harness" — they said "this harness has no model right now".
        """
        cell = self._cells.get(str(harness))
        if cell is None:
            raise KeyError("harness %r has no cell" % harness)
        cell.llm = None
        self._touch(cell)
        return cell

    def set_enabled(self, harness: str, enabled: bool) -> Cell:
        """The switch. Independent of assignment so an operator can park a cell
        without losing which LLM it was bound to."""
        cell = self._cells.get(str(harness))
        if cell is None:
            raise KeyError("harness %r has no cell" % harness)
        cell.enabled = bool(enabled)
        self._touch(cell)
        return cell

    # -- workflow membership ----------------------------------------------
    def workflows(self) -> List[str]:
        return sorted(self._workflows)

    def members(self, workflow: str = DEFAULT_WORKFLOW) -> Dict[str, str]:
        return dict(self._workflows.get(str(workflow), {}))

    def create_workflow(self, workflow: str) -> str:
        name = str(workflow or "")
        if not name:
            raise ValueError("workflow name must be non-empty")
        self._workflows.setdefault(name, {})
        self._touch()
        return name

    def set_member(self, workflow: str, harness: str, state: str) -> str:
        """Set one membership state: active, draining or inactive."""
        if state not in MEMBER_STATES:
            raise ValueError("membership state %r is not one of %s"
                             % (state, ", ".join(MEMBER_STATES)))
        if str(harness) not in ROSTER:
            raise ValueError("harness %r is not in the approved roster" % harness)
        name = self.create_workflow(workflow)
        self._workflows[name][str(harness)] = str(state)
        self._touch()
        return str(state)

    def add_member(self, workflow: str, harness: str) -> str:
        return self.set_member(workflow, harness, MEMBER_ACTIVE)

    def remove_member(self, workflow: str, harness: str, mode: str = "drain") -> str:
        """Remove from a workflow. `drain` lets in-flight work finish; `now` does not.

        `drain` writes state `draining`: the cell is no longer scheduled but its
        current phase is not aborted. `now` writes `inactive` directly and is the
        only form that can strand an in-flight spawn, so it is opt-in.
        """
        if mode not in ("drain", "now"):
            raise ValueError("remove mode must be 'drain' or 'now'")
        return self.set_member(workflow, harness,
                               MEMBER_DRAINING if mode == "drain" else MEMBER_INACTIVE)

    def membership_map(self, workflow: str = DEFAULT_WORKFLOW) -> Dict[str, str]:
        """Effective membership, resolving the empty-means-inherit rule.

        An empty workflow never means "nobody may run": it means "inherit every
        configured cell". The first explicit membership entry makes the workflow
        authoritative, so removing the last member is expressed as `inactive`,
        not by emptying the map.
        """
        explicit = self._workflows.get(str(workflow), {})
        if explicit:
            return dict(explicit)
        return {h: MEMBER_ACTIVE for h, c in self._cells.items()
                if c.assigned and c.enabled}

    # -- resolution --------------------------------------------------------
    def resolve(self, harness: str,
                workflow: str = DEFAULT_WORKFLOW,
                runtime: Optional[Mapping[str, Mapping[str, Any]]] = None) -> Resolution:
        """Resolve one cell through all four layers, reporting the first failure.

        `runtime` is a mapping keyed by harness with any of `state`, `circuit`
        (`closed`/`open`/`half_open`), `harness_ok`, `cause`. A missing entry
        means "no evidence of a problem", which is the same default the health
        probe uses before it has run.
        """
        name = str(harness or "")
        live = dict((runtime or {}).get(name, {}) or {})
        runtime_state = str(live.get("state") or "active")
        circuit = str(live.get("circuit") or "closed")
        harness_ok = bool(live.get("harness_ok", True))
        llm_ok = circuit != "open"
        cell = self._cells.get(name)

        def out(eligible: bool, expected: bool, layer: str, reason: str,
                llm: Optional[str]) -> Resolution:
            return Resolution(harness=name, llm=llm, eligible=eligible,
                              expected=expected, layer=layer, reason=reason,
                              harness_ok=harness_ok, llm_ok=llm_ok,
                              runtime_state=runtime_state)

        if name not in ROSTER:
            return out(False, False, LAYER_MATRIX, REASON_NOT_IN_ROSTER, None)

        if self.mode() == MODE_LEGACY:
            return out(True, True, LAYER_OK, REASON_LEGACY, None)

        if cell is None:
            return out(False, False, LAYER_MATRIX, REASON_NOT_CONFIGURED, None)

        if not cell.assigned:
            return out(False, False, LAYER_MATRIX, REASON_UNASSIGNED, None)

        if not cell.enabled:
            return out(False, False, LAYER_MATRIX, REASON_CELL_DISABLED, cell.llm)

        membership = self.membership_map(workflow)
        member_state = membership.get(name, MEMBER_INACTIVE)
        if member_state == MEMBER_INACTIVE:
            return out(False, False, LAYER_WORKFLOW, REASON_NOT_IN_WORKFLOW, cell.llm)
        if member_state == MEMBER_DRAINING:
            # Expected but not schedulable: it is being removed, and its current
            # phase is allowed to finish.
            return out(False, True, LAYER_WORKFLOW, REASON_DRAINING, cell.llm)

        if runtime_state != "active":
            return out(False, True, LAYER_RUNTIME, runtime_state, cell.llm)
        if not llm_ok:
            return out(False, True, LAYER_RUNTIME, "circuit_open", cell.llm)
        if not harness_ok:
            return out(False, True, LAYER_RUNTIME, "harness_missing", cell.llm)

        return out(True, True, LAYER_OK, REASON_ELIGIBLE, cell.llm)

    def inventory(self, workflow: str = DEFAULT_WORKFLOW,
                  runtime: Optional[Mapping[str, Mapping[str, Any]]] = None) -> List[Resolution]:
        """Resolve every roster harness, member or not. For an editor, not a scheduler.

        `effective` answers "who may run in this workflow"; this answers "what is
        the state of each approved harness", which is what a matrix view must show
        so an operator can see the nine cells they have not configured. The two are
        different questions and are kept as different calls on purpose.
        """
        return [self.resolve(h, workflow, runtime) for h in ROSTER]

    def effective(self, workflow: str = DEFAULT_WORKFLOW,
                  runtime: Optional[Mapping[str, Mapping[str, Any]]] = None,
                  reasons: Optional[List[str]] = None) -> List[Resolution]:
        """Resolve every candidate cell for a workflow, in roster order.

        In authoritative mode the candidates are the workflow's membership, so a
        harness the operator removed is absent rather than present-and-failing.
        `reasons` optionally filters to specific reason codes.
        """
        if self.mode() == MODE_LEGACY:
            names = list(ROSTER)
        else:
            names = [h for h in ROSTER if h in self.membership_map(workflow)]
        rows = [self.resolve(h, workflow, runtime) for h in names]
        if reasons:
            wanted = set(reasons)
            rows = [r for r in rows if r.reason in wanted]
        return rows

    def eligible(self, workflow: str = DEFAULT_WORKFLOW,
                 runtime: Optional[Mapping[str, Mapping[str, Any]]] = None) -> List[str]:
        """Harness ids that may spawn now. Order is roster order, never dict order."""
        return [r.harness for r in self.effective(workflow, runtime) if r.eligible]

    def summary(self, workflow: str = DEFAULT_WORKFLOW,
                runtime: Optional[Mapping[str, Mapping[str, Any]]] = None) -> Dict[str, Any]:
        rows = self.effective(workflow, runtime)
        counts: Dict[str, int] = {}
        for row in rows:
            counts[row.reason] = counts.get(row.reason, 0) + 1
        return {
            "mode": self.mode(),
            "revision": self.revision,
            "workflow": str(workflow),
            "roster": len(ROSTER),
            "configured": sum(1 for r in rows if r.expected),
            "eligible": sum(1 for r in rows if r.eligible),
            "by_reason": dict(sorted(counts.items())),
            "measured_at": self._clock(),
        }


def freeze_at_dispatch(task_dir: Path, config: Optional[Mapping[str, Any]],
                       session_config: Optional[Mapping[str, Any]] = None,
                       runtime: Optional[Mapping[str, Mapping[str, Any]]] = None,
                       clock=None) -> Dict[str, Any]:
    """Snapshot the activation decision at dispatch, once, to the task directory.

    The file is the run's record of what it was allowed to use. A later matrix
    edit bumps `revision`; the run's own snapshot stays at the revision it froze,
    so "was this run allowed to use kimi?" is answerable after the fact without
    reconstructing history from a chat log.

    Never raises on an optional subsystem: a task directory that cannot be
    written returns the snapshot with `persisted: False`, because a run must not
    fail because a bookkeeping file did.
    """
    stamp = (clock or time.time)()
    state = MatrixState.from_config(config, clock=clock)
    workflow = str((session_config or {}).get("workflow") or DEFAULT_WORKFLOW)
    rows = state.effective(workflow, runtime)
    snapshot = {
        "task_id": (session_config or {}).get("task_id") or Path(task_dir).name,
        "workflow": workflow,
        "mode": state.mode(),
        "revision": state.revision,
        "frozen_at": stamp,
        "cells": [r.to_dict() for r in rows],
        "eligible": [r.harness for r in rows if r.eligible],
    }
    try:
        _atomic_write(Path(task_dir) / "activation.json", snapshot)
        snapshot["persisted"] = True
    except OSError:
        snapshot["persisted"] = False
    return snapshot
```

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

```python
#!/usr/bin/env python3
"""Run-scoped membership: states, tombstones, append-only events (PART 317 §317.6).

Membership answers *whether* a cell may run; the matrix answers *where* it runs
and *whether the operator configured it at all*. The two are stored separately so
neither can silently overwrite the other: clearing an assignment must not
resurrect a withdrawal, and a withdrawal must not lose the binding.

Files, relative to the task directory:

    membership.json                 current state, rewritten atomically
    ledger/agent_membership.jsonl   append-only transition history, one line each
    ledger/membership_decisions.jsonl  operator continue/pause/abort decisions

Durable, repository-relative (created only when first used):

    adverge/membership/withdrawals.json   operator stop decisions that outlive a task

State vocabulary is exhaustive and closed: `active`, `quarantined`, `withdrawn`,
`failed`, `paused`, `draining`. Only the methods here can write a state, so no
caller can invent one. `draining` is the graceful-removal state: not schedulable,
not yet gone, so an in-flight phase may finish before `finalize_drains()` turns it
into `withdrawn`.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

STATE_ACTIVE = "active"
STATE_QUARANTINED = "quarantined"
STATE_WITHDRAWN = "withdrawn"
STATE_FAILED = "failed"
STATE_PAUSED = "paused"
STATE_DRAINING = "draining"
ALL_STATES = (STATE_ACTIVE, STATE_QUARANTINED, STATE_WITHDRAWN, STATE_FAILED,
              STATE_PAUSED, STATE_DRAINING)

SCOPE_RUN = "run"
SCOPE_GLOBAL = "global"

WITHDRAWALS_PATH = Path("adverge") / "membership" / "withdrawals.json"


def _atomic_json(path: Path, payload: Mapping[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".%s-" % path.name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _append_jsonl(path: Path, record: Mapping[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(dict(record), sort_keys=True) + "\n")


# ── durable withdrawals ────────────────────────────────────────────────────
def load_withdrawals(path: Optional[Path] = None) -> Dict[str, dict]:
    """Operator withdrawals keyed by harness. A missing or broken file is empty.

    A deliberate stop must survive a new task id and a restart, so it lives here
    rather than only in a run's membership file.
    """
    target = Path(path) if path is not None else WITHDRAWALS_PATH
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_withdrawal(harness: str, reason: str,
                    scope: str = SCOPE_GLOBAL,
                    path: Optional[Path] = None,
                    clock=None) -> dict:
    """Persist one withdrawal and return the record that was written."""
    data = load_withdrawals(path)
    record = {"reason": str(reason), "scope": str(scope),
              "decided_at": (clock or time.time)()}
    data[str(harness)] = record
    _atomic_json(Path(path) if path is not None else WITHDRAWALS_PATH, data)
    return record


def clear_withdrawal(harness: str, path: Optional[Path] = None) -> bool:
    """Clear one durable withdrawal. False when there was nothing to clear."""
    data = load_withdrawals(path)
    key = str(harness)
    if key not in data:
        return False
    del data[key]
    _atomic_json(Path(path) if path is not None else WITHDRAWALS_PATH, data)
    return True


# ── members ────────────────────────────────────────────────────────────────
@dataclass
class Member:
    """One cell's run-scoped state. `revision` is the matrix revision it froze at."""

    harness: str
    llm: Optional[str] = None
    state: str = STATE_ACTIVE
    cause: str = ""
    axis: str = ""
    phase: str = ""
    round: int = 0
    decided_by: str = "system"
    decided_at: float = 0.0
    failovers: int = 0
    substitutions: int = 0
    revision: int = 0

    @property
    def blocked(self) -> bool:
        return self.state != STATE_ACTIVE

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class MembershipStore:
    """The single writer for one task's membership file."""

    def __init__(self, task_dir: Path, task_id: str, clock=None):
        self.task_dir = Path(task_dir)
        self.task_id = str(task_id)
        self._clock = clock or time.time
        self._path = self.task_dir / "membership.json"
        self._events = self.task_dir / "ledger" / "agent_membership.jsonl"
        self._decisions = self.task_dir / "ledger" / "membership_decisions.jsonl"
        self._members: Dict[str, Member] = {}
        self.frozen = False
        self.revision = 0

    # -- persistence -------------------------------------------------------
    def load(self) -> "MembershipStore":
        """Read the file if it exists. A malformed file is an empty pool, not a crash."""
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return self
        if not isinstance(data, dict):
            return self
        self.frozen = bool(data.get("frozen", False))
        self.revision = int(data.get("revision") or 0)
        for row in data.get("members") or []:
            try:
                member = Member(**dict(row))
            except TypeError:
                continue
            self._members[member.harness] = member
        return self

    def save(self) -> None:
        payload = {
            "task_id": self.task_id,
            "frozen": self.frozen,
            "revision": self.revision,
            "updated_at": self._clock(),
            "members": [self._members[h].to_dict() for h in sorted(self._members)],
        }
        _atomic_json(self._path, payload)

    def _event(self, name: str, member: Member, extra: Optional[dict] = None) -> dict:
        record = {
            "ts": self._clock(),
            "task_id": self.task_id,
            "event": name,
            "harness": member.harness,
            "llm": member.llm,
            "state": member.state,
            "cause": member.cause,
            "axis": member.axis,
            "phase": member.phase,
            "round": member.round,
            "decided_by": member.decided_by,
            "revision": member.revision,
        }
        if extra:
            record.update(extra)
        _append_jsonl(self._events, record)
        return record

    # -- freeze ------------------------------------------------------------
    def freeze(self, cells: List[Mapping[str, Any]], revision: int = 0,
               withdrawals: Optional[Mapping[str, Mapping[str, Any]]] = None) -> List[str]:
        """Snapshot the effective pool at dispatch. Idempotent.

        `cells` is a list of `{harness, llm}` rows — normally the eligible rows of
        `MatrixState.effective(...)`. A durable withdrawal seeds the member as
        already withdrawn, carrying the recorded reason, so a stop decided before
        this run existed is honoured without touching configuration.
        """
        if self.frozen:
            return sorted(self._members)
        durable = withdrawals if withdrawals is not None else {}
        for row in cells:
            harness = str(row.get("harness") or "")
            if not harness:
                continue
            prior = durable.get(harness) or {}
            self._members[harness] = Member(
                harness=harness,
                llm=row.get("llm"),
                state=STATE_WITHDRAWN if prior else STATE_ACTIVE,
                cause=str(prior.get("reason", "dispatch")),
                decided_by="operator" if prior else "system",
                decided_at=self._clock(),
                revision=int(revision),
            )
        self.frozen = True
        self.revision = int(revision)
        self.save()
        for harness in sorted(self._members):
            self._event("membership.frozen", self._members[harness])
        return sorted(self._members)

    def _require_frozen(self) -> None:
        if not self.frozen:
            raise RuntimeError("membership is not frozen; call freeze() at dispatch")

    # -- transitions -------------------------------------------------------
    def withdraw(self, harness: str, cause: str, scope: str = SCOPE_RUN,
                 mode: str = "drain", decided_by: str = "user") -> Member:
        """Remove a cell. `drain` marks it and lets the current phase finish.

        `mode="now"` writes `withdrawn` immediately; the caller is then
        responsible for terminating any in-flight process group, which is why the
        default is the graceful form.
        """
        if mode not in ("drain", "now"):
            raise ValueError("withdraw mode must be 'drain' or 'now'")
        self._require_frozen()
        member = self._members[str(harness)]
        member.state = STATE_DRAINING if mode == "drain" else STATE_WITHDRAWN
        member.cause = str(cause)
        member.decided_by = decided_by
        member.decided_at = self._clock()
        self.save()
        self._event("membership.draining" if mode == "drain" else "membership.withdrawn",
                    member, {"scope": scope})
        return member

    def finalize_drains(self) -> List[str]:
        """Turn every `draining` member into `withdrawn` at a phase boundary.

        Called by the round boundary, after the phases that were already running
        have returned. Returns the harness ids that finished draining.
        """
        self._require_frozen()
        done: List[str] = []
        for harness in sorted(self._members):
            member = self._members[harness]
            if member.state == STATE_DRAINING:
                member.state = STATE_WITHDRAWN
                member.cause = member.cause or "drained"
                member.decided_at = self._clock()
                done.append(harness)
                self._event("membership.withdrawn", member, {"scope": SCOPE_RUN})
        if done:
            self.save()
        return done

    def restore(self, harness: str, decided_by: str = "user") -> Member:
        """Clear a run-scoped stop. The durable record is cleared by the caller."""
        self._require_frozen()
        member = self._members[str(harness)]
        member.state = STATE_ACTIVE
        member.cause = "restored"
        member.axis = ""
        member.decided_by = decided_by
        member.decided_at = self._clock()
        self.save()
        self._event("membership.restored", member)
        return member

    def mark_failed(self, harness: str, code: str, axis: str, phase: str,
                    round_num: int) -> Member:
        self._require_frozen()
        member = self._members[str(harness)]
        member.state = STATE_FAILED
        member.cause = str(code)
        member.axis = str(axis)
        member.phase = str(phase)
        member.round = int(round_num)
        member.decided_by = "system"
        member.decided_at = self._clock()
        self.save()
        self._event("membership.failed", member)
        return member

    def quarantine(self, harness: str, code: str) -> Member:
        """LLM-axis stop. Identity and binding survive, so recovery is automatic."""
        self._require_frozen()
        member = self._members[str(harness)]
        member.state = STATE_QUARANTINED
        member.cause = str(code)
        member.axis = "llm"
        member.decided_by = "system"
        member.decided_at = self._clock()
        self.save()
        self._event("membership.quarantined", member)
        return member

    def pause_all(self, cause: str = "operator_pause") -> List[Member]:
        """Hold the pool. Only `active` members are paused; a tombstone stays a tombstone."""
        self._require_frozen()
        for harness in sorted(self._members):
            member = self._members[harness]
            if member.state == STATE_ACTIVE:
                member.state = STATE_PAUSED
                member.cause = str(cause)
                member.decided_by = "user"
                member.decided_at = self._clock()
                self._event("membership.paused", member)
        self.save()
        return self.members()

    def resume_all(self) -> List[Member]:
        """Release a hold. `withdrawn` and `failed` are not revived by a resume."""
        self._require_frozen()
        for harness in sorted(self._members):
            member = self._members[harness]
            if member.state == STATE_PAUSED:
                member.state = STATE_ACTIVE
                member.cause = "resumed"
                member.decided_by = "user"
                member.decided_at = self._clock()
                self._event("membership.resumed", member)
        self.save()
        return self.members()

    def bind_route(self, harness: str, llm: str, cause: str) -> Member:
        """Record a failover onto another LLM. The harness id, and critic identity, stay."""
        self._require_frozen()
        member = self._members[str(harness)]
        previous = member.llm
        member.llm = str(llm)
        member.failovers += 1
        member.cause = str(cause)
        member.decided_by = "system"
        member.decided_at = self._clock()
        if member.state == STATE_QUARANTINED:
            member.state = STATE_ACTIVE
        self.save()
        self._event("membership.route_failover", member,
                    {"previous_llm": previous, "llm": member.llm})
        return member

    # -- queries -----------------------------------------------------------
    def members(self) -> List[Member]:
        return [self._members[h] for h in sorted(self._members)]

    def member(self, harness: str) -> Member:
        return self._members[str(harness)]

    def find(self, harness: str) -> Optional[Member]:
        return self._members.get(str(harness))

    def eligible(self, exclude: Optional[List[str]] = None) -> List[Member]:
        excluded = set(exclude or [])
        return [m for m in self.members()
                if m.state == STATE_ACTIVE and m.harness not in excluded]

    def summary(self) -> Dict[str, Any]:
        counts = {state: 0 for state in ALL_STATES}
        for member in self.members():
            counts[member.state] = counts.get(member.state, 0) + 1
        return {"frozen": self.frozen, "revision": self.revision,
                "total": len(self._members), "by_state": counts,
                "measured_at": self._clock()}


def note_frozen_ignored(task_dir: Path, request: Mapping[str, Any],
                        clock=None) -> dict:
    """Record a matrix or membership mutation that arrived for a frozen run.

    The run is not mutated and not aborted; the request is recorded so the
    operator is never left believing an in-flight run changed shape.
    """
    record = {"ts": (clock or time.time)(), "event": "membership.frozen_ignored",
              "task_id": Path(task_dir).name, "request": dict(request or {})}
    _append_jsonl(Path(task_dir) / "ledger" / "agent_membership.jsonl", record)
    return record


def record_decision(task_dir: Path, task_id: str, action: str,
                    decided_by: str = "operator", clock=None) -> dict:
    """Append one continue/pause/abort decision. Append-only, never rewritten."""
    record = {"ts": (clock or time.time)(), "task_id": str(task_id),
              "action": str(action), "decided_by": str(decided_by)}
    _append_jsonl(Path(task_dir) / "ledger" / "membership_decisions.jsonl", record)
    return record
```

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
## 317.7 The loss policy

One deterministic decision per round boundary. No policy is applied mid-spawn, because a spawn that is already running has already spent its tokens.

**File:** `adverge/membership/policy.py`

```python
#!/usr/bin/env python3
"""Deterministic loss policy: classify, then act, in a fixed order (PART 317 §317.7).

The policy is a pure function over counts and codes. It performs no I/O, spawns
nothing, and reads no clock, so every branch is testable and the same inputs
always produce the same record.

Order is normative because the alternatives record different facts for the same
failure:

  1. LLM-axis failure with a fallback LLM and budget left      -> failover
  2. harness-axis failure with an unused active member         -> substitute
  3. no present draft                                          -> park
  4. below the quorum floor                                    -> degrade / park / fail
  5. otherwise                                                 -> none

The three policy values that matter:

  `on_degrade`           ask | continue | fail      what to do below the floor
  `auto_continue_when`   never | last_agent_standing  whether one survivor proceeds
                                                     without waiting for a human
  `allow_last_agent_standing`  true | false           whether one survivor may run at all

`ask` + `auto_continue_when: last_agent_standing` is the shipped pair: an
unattended run finishes on one verified survivor, while a two-or-more loss below
the floor holds for a decision. That is the operator requirement stated exactly —
finish if you can, ask if finishing would change what the result means, and never
present a one-member verdict as convergence.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, Sequence

ACTION_SUBSTITUTE = "substitute"
ACTION_FAILOVER = "failover"
ACTION_DEGRADE = "degrade"
ACTION_PARK = "park"
ACTION_FAIL = "fail"
ACTION_NONE = "none"
ALL_ACTIONS = (ACTION_SUBSTITUTE, ACTION_FAILOVER, ACTION_DEGRADE, ACTION_PARK,
               ACTION_FAIL, ACTION_NONE)

RUN_CLASS_ADVERSARIAL = "adversarial"
RUN_CLASS_LAST_AGENT = "last_agent_standing"
RUN_CLASS_HALTED = "halted"

VERDICT_CONVERGED = "converged"
VERDICT_VERIFICATION_ONLY = "verification_only_pass"

# Part 2 mode table, reused rather than re-derived. `partial_ac` is the widest
# fixed-role mode, so it has the highest floor.
MODE_MIN_AGENTS: Dict[str, int] = {
    "no_ac": 1,
    "partial_ac": 3,
    "full_ac": 2,
    "main_sidekick_ac": 2,
    "llm_verifier_ac": 2,
    "batch": 1,
    "rsi": 1,
    "explore_ac": 1,
}


@dataclass(frozen=True)
class LossPolicy:
    on_degrade: str = "ask"
    auto_continue_when: str = RUN_CLASS_LAST_AGENT
    quorum_floor: int = 2
    degrade_floor: int = 1
    allow_last_agent_standing: bool = True
    max_failovers_per_agent: int = 1
    max_substitutions_per_phase: int = 1
    decision_timeout_seconds: int = 0

    @classmethod
    def from_config(cls, config: dict, mode: str = "full_ac") -> "LossPolicy":
        block = (config or {}).get("agent_membership", {}) or {}
        loss = block.get("loss_policy", {}) or {}
        source = str(loss.get("quorum_floor_source", "mode_minimum"))
        mode_floor = int(MODE_MIN_AGENTS.get(str(mode), 2))
        if source == "explicit":
            floor = int(loss.get("quorum_floor", mode_floor))
        else:
            floor = mode_floor
        return cls(
            on_degrade=str(loss.get("on_degrade", "ask")),
            auto_continue_when=str(loss.get("auto_continue_when",
                                            RUN_CLASS_LAST_AGENT)),
            quorum_floor=max(1, floor),
            degrade_floor=max(1, int(loss.get("degrade_floor", 1))),
            allow_last_agent_standing=bool(
                loss.get("allow_last_agent_standing", True)),
            max_failovers_per_agent=max(0, int(loss.get("max_failovers_per_agent", 1))),
            max_substitutions_per_phase=max(
                0, int(loss.get("max_substitutions_per_phase", 1))),
            decision_timeout_seconds=max(0, int(loss.get("decision_timeout_seconds", 0))),
        )

    def validate(self) -> None:
        """Fail closed on an unknown value; a typo must not become a silent policy."""
        if self.on_degrade not in ("ask", "continue", "fail"):
            raise ValueError("unknown on_degrade %r" % (self.on_degrade,))
        if self.auto_continue_when not in ("never", RUN_CLASS_LAST_AGENT):
            raise ValueError("unknown auto_continue_when %r"
                             % (self.auto_continue_when,))
        if self.degrade_floor > self.quorum_floor:
            raise ValueError("degrade_floor exceeds quorum_floor")
        if self.degrade_floor < 1:
            raise ValueError("degrade_floor must be at least 1")


@dataclass(frozen=True)
class LossDecision:
    action: str
    target_agent: Optional[str]
    reason: str
    run_class: str
    quorum: int
    quorum_floor: int
    requires_decision: bool
    announce: bool = False

    def to_dict(self) -> Dict[str, object]:
        return {"action": self.action, "target_agent": self.target_agent,
                "reason": self.reason, "run_class": self.run_class,
                "quorum": self.quorum, "quorum_floor": self.quorum_floor,
                "requires_decision": self.requires_decision,
                "announce": self.announce}


def decide_loss(*,
                llm_failures: Sequence[str],
                harness_failures: Sequence[str],
                present: int,
                policy: LossPolicy,
                failover_candidates: Sequence[str] = (),
                substitute_candidates: Sequence[str] = (),
                substitutions_used: int = 0) -> LossDecision:
    """Decide one action for one round boundary. Total over every input."""
    present = max(0, int(present))
    first_llm = list(llm_failures)[0] if llm_failures else None
    first_harness = list(harness_failures)[0] if harness_failures else None

    if first_llm and failover_candidates:
        return LossDecision(ACTION_FAILOVER, first_llm,
                            "route failure with a fallback route available",
                            RUN_CLASS_ADVERSARIAL, present, policy.quorum_floor,
                            False, True)

    if (first_harness and substitute_candidates
            and substitutions_used < policy.max_substitutions_per_phase):
        return LossDecision(ACTION_SUBSTITUTE, first_harness,
                            "harness failure with an eligible unused member",
                            RUN_CLASS_ADVERSARIAL, present, policy.quorum_floor,
                            False, True)

    if present == 0:
        return LossDecision(ACTION_PARK, None,
                            "no member can generate; the run holds and asks",
                            RUN_CLASS_HALTED, present, policy.quorum_floor,
                            True, True)

    if present < policy.quorum_floor:
        one_survivor = present == 1
        if one_survivor and not policy.allow_last_agent_standing:
            return LossDecision(ACTION_PARK, None,
                                "one member left; last-agent-standing disabled",
                                RUN_CLASS_ADVERSARIAL, present,
                                policy.quorum_floor, True, True)
        if one_survivor and policy.auto_continue_when == RUN_CLASS_LAST_AGENT:
            return LossDecision(ACTION_DEGRADE, None,
                                "one survivor; continuing as last_agent_standing",
                                RUN_CLASS_LAST_AGENT, present,
                                policy.quorum_floor, False, True)
        if policy.on_degrade == "continue":
            return LossDecision(ACTION_DEGRADE, None,
                                "quorum shortfall; on_degrade=continue",
                                RUN_CLASS_ADVERSARIAL, present,
                                policy.quorum_floor, False, True)
        if policy.on_degrade == "fail":
            return LossDecision(ACTION_FAIL, None,
                                "quorum shortfall; on_degrade=fail",
                                RUN_CLASS_ADVERSARIAL, present,
                                policy.quorum_floor, False, True)
        return LossDecision(ACTION_PARK, None,
                            "quorum shortfall; on_degrade=ask",
                            RUN_CLASS_ADVERSARIAL, present, policy.quorum_floor,
                            True, True)

    run_class = RUN_CLASS_LAST_AGENT if present == 1 else RUN_CLASS_ADVERSARIAL
    if present == 1 and not policy.allow_last_agent_standing:
        return LossDecision(ACTION_PARK, None,
                            "one member left; last-agent-standing disabled",
                            RUN_CLASS_ADVERSARIAL, present,
                            policy.quorum_floor, True, True)
    return LossDecision(ACTION_NONE, None, "pool satisfies quorum", run_class,
                        present, policy.quorum_floor, False, False)


def assert_effective_quorum(drafts: dict, policy: LossPolicy) -> dict:
    """Count usable drafts, never configured members.

    A path that is missing, empty, or None is absent. The count is over present
    drafts because a configured-but-dead member must not satisfy a floor.
    """
    present, failed = [], []
    for harness, draft in (drafts or {}).items():
        if draft is None:
            failed.append(harness)
            continue
        path = Path(draft)
        if not path.exists() or path.stat().st_size == 0:
            failed.append(harness)
            continue
        present.append(harness)
    return {"effective_quorum": len(present),
            "required_minimum": policy.quorum_floor,
            "configured_pool": len(drafts or {}),
            "present_agents": sorted(present),
            "failed_agents": sorted(failed)}


def accept_converged_verdict(converged: bool, quorum_report: dict,
                             run_class: str) -> bool:
    """Withhold acceptance of a converged verdict that was not adversarial.

    FREEZE-1: the convergence predicate itself is untouched. This is an outer
    gate. A single member produces an empty critique set, which satisfies the
    predicate vacuously; accepting it would record agreement that never happened.
    """
    if not converged:
        return False
    if run_class != RUN_CLASS_ADVERSARIAL:
        return False
    return int(quorum_report.get("effective_quorum", 0)) >= 2


def completion_verdict(converged: bool, quorum_report: dict, run_class: str) -> str:
    """The label written into the result record."""
    if converged and run_class == RUN_CLASS_ADVERSARIAL \
            and int(quorum_report.get("effective_quorum", 0)) >= 2:
        return VERDICT_CONVERGED
    return VERDICT_VERIFICATION_ONLY


def policy_from_session(config: dict, session_config: Optional[dict],
                        mode: str) -> LossPolicy:
    """File policy with a per-run override, validated once at dispatch.

    A session override deep-merges over `agent_membership.loss_policy`, so one
    headless run can hold instead of degrading without editing the file.
    """
    merged = dict(config or {})
    override = (session_config or {}).get("agent_membership") or {}
    if override:
        block = dict(merged.get("agent_membership") or {})
        loss = dict(block.get("loss_policy") or {})
        loss.update((override.get("loss_policy") or {}))
        block["loss_policy"] = loss
        merged["agent_membership"] = block
    policy = LossPolicy.from_config(merged, mode)
    policy.validate()
    return policy
```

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

```python
#!/usr/bin/env python3
"""The one function the round driver calls (PART 317 §317.8).

`apply_round_boundary` composes the classifier, the LLM circuit, the loss policy
and the membership store into a single call per round boundary. It spawns nothing
itself: the two recovery paths arrive as injected callables, so every branch is
testable without a harness on PATH, and the hook never imports a mode module or
edits a predicate, threshold, or weight.

Order inside one call:

    1. finalize drains           (`draining` -> `withdrawn`, after in-flight work)
    2. count present drafts      (present means a real, non-empty draft)
    3. classify every non-present outcome onto its axis
    4. aggregate route failures into one circuit decision per LLM
    5. quarantine the peers sharing that LLM, in one sweep
    6. ask the policy for exactly one action and execute it
    7. record the boundary and return it

Step 5 is the correlated-outage rule: after test 4 opens a circuit, every active
member bound to that LLM is quarantined with one cause, so five harnesses on one
dead API produce one circuit and one sweep, not five independent retry storms.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from adverge.health.failure_codes import FailureCode, classify_spawn
from adverge.membership.policy import (
    ACTION_DEGRADE,
    ACTION_FAIL,
    ACTION_FAILOVER,
    ACTION_NONE,
    ACTION_PARK,
    ACTION_SUBSTITUTE,
    RUN_CLASS_ADVERSARIAL,
    LossPolicy,
    assert_effective_quorum,
    decide_loss,
)
from adverge.membership.store import STATE_ACTIVE, STATE_QUARANTINED, MembershipStore

LIVE_STATES = ("active", "quarantined")


@dataclass
class BoundaryResult:
    action: str = ACTION_NONE
    run_class: str = RUN_CLASS_ADVERSARIAL
    quorum: Dict[str, object] = field(default_factory=dict)
    codes: Dict[str, str] = field(default_factory=dict)
    axes: Dict[str, str] = field(default_factory=dict)
    replacements: List[str] = field(default_factory=list)
    drained: List[str] = field(default_factory=list)
    requires_decision: bool = False
    blocked_reason: str = ""

    def to_dict(self) -> Dict[str, object]:
        return {"action": self.action, "run_class": self.run_class,
                "quorum": self.quorum, "codes": self.codes, "axes": self.axes,
                "replacements": self.replacements, "drained": self.drained,
                "requires_decision": self.requires_decision,
                "blocked_reason": self.blocked_reason}


def write_blocked(task_dir: Path, payload: Mapping[str, object]) -> Path:
    """Atomically write `.blocked.json`; the resume path reads it verbatim."""
    task_dir = Path(task_dir)
    task_dir.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(task_dir), prefix=".blocked-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(dict(payload), handle, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        target = task_dir / ".blocked.json"
        os.replace(tmp, target)
        return target
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def read_blocked(task_dir: Path) -> Optional[dict]:
    """Read the hold record, or None when the run is not held."""
    try:
        data = json.loads((Path(task_dir) / ".blocked.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _split_route(route: object) -> Tuple[str, str]:
    """A fallback route is written either `llm` or `vendor/model`; either is accepted."""
    text = str(route or "")
    if "/" in text:
        vendor, model = text.split("/", 1)
        return text, model
    return text, ""


def _outcome_code(outcome: object, circuit, llm: Optional[str],
                  threshold: int = 3) -> FailureCode:
    """Accept a FailureCode, a spawn-result-shaped object, or a mapping."""
    if isinstance(outcome, FailureCode):
        return outcome
    returncode = getattr(outcome, "returncode", None)
    stderr = getattr(outcome, "stderr", None)
    if isinstance(outcome, Mapping):
        returncode = outcome.get("returncode", returncode)
        stderr = outcome.get("stderr", stderr) or ""
    failures = 0
    if llm:
        for row in circuit.snapshot():
            if row.get("llm_id") == llm:
                failures = int(row.get("consecutive_failures") or 0)
                break
    return classify_spawn(returncode, stderr or "", attempts_exhausted=True,
                          route_consecutive_failures=failures,
                          circuit_failure_threshold=threshold)


def runtime_view(store: MembershipStore, circuit) -> Dict[str, Dict[str, object]]:
    """Build the `runtime` mapping `MatrixState.resolve()` and health consume.

    One shape, built in one place, so the matrix, the health number and the GUI
    cannot disagree about what is alive.
    """
    rows: Dict[str, Dict[str, object]] = {}
    open_llms = {row.get("llm_id"): row.get("state")
                 for row in circuit.snapshot()}
    for member in store.members():
        circuit_state = str(open_llms.get(member.llm) or "closed")
        rows[member.harness] = {
            "state": "quarantined" if member.state == STATE_QUARANTINED else member.state,
            "circuit": "open" if member.state == STATE_QUARANTINED else circuit_state,
            "harness_ok": member.state != "failed" or member.axis != "harness",
            "cause": member.cause,
            "llm": member.llm,
        }
    return rows


def apply_round_boundary(*,
                         store: MembershipStore,
                         circuit,
                         policy: LossPolicy,
                         drafts: Dict[str, object],
                         outcomes: Dict[str, object],
                         phase: str,
                         round_num: int,
                         stage_name: str,
                         failover_for: Callable[[str], Optional[Sequence[str]]],
                         substitute_pool: Callable[[], Sequence[object]],
                         spawn_on_route: Callable[[object], bool],
                         spawn_substitute: Callable[[object], bool],
                         emit: Callable[[str, dict], None],
                         substitutions_used: int = 0,
                         task_dir: Optional[Path] = None) -> BoundaryResult:
    """Classify, circuit, decide, apply, record — one call per round boundary.

    `drafts` is what the frozen GENERATE and REVISE phases produced
    (`{harness: path or None}`); `outcomes` carries the spawn outcome for every
    member that produced nothing. `task_dir` defaults to `tasks/<task_id>`.
    """
    result = BoundaryResult()
    result.drained = store.finalize_drains()

    quorum = assert_effective_quorum(drafts, policy)
    present = int(quorum["effective_quorum"])
    present_ids = set(quorum["present_agents"])
    codes: Dict[str, str] = {}
    axes: Dict[str, str] = {}
    llm_failures: List[str] = []
    harness_failures: List[str] = []
    opened_llms: List[str] = []

    for harness, outcome in (outcomes or {}).items():
        member = store.find(harness)
        if member is None:
            # A stale spawner report must be recorded, never dereferenced.
            codes[harness] = "u_unclassified"
            axes[harness] = "unknown"
            continue
        if harness in present_ids:
            if member.llm:
                circuit.record_success(member.llm)
            continue
        code = _outcome_code(outcome, circuit, member.llm)
        codes[harness] = code.code
        axes[harness] = code.axis
        if code.is_llm_axis:
            llm_failures.append(harness)
            if member.llm:
                state = circuit.record_failure(member.llm, code.code, code.detail)
                if state == "open" and member.llm not in opened_llms:
                    opened_llms.append(member.llm)
        elif code.is_harness_axis:
            harness_failures.append(harness)

    for llm in opened_llms:
        for peer in store.members():
            # Never quarantine a member that produced a draft this round: a real
            # draft is better evidence that the route works than a peer's failure
            # is evidence that it does not.
            if (peer.llm == llm and peer.state == STATE_ACTIVE
                    and peer.harness not in present_ids):
                store.quarantine(peer.harness, codes.get(peer.harness,
                                                          "l_provider_outage"))
                emit("membership.quarantined", peer.to_dict())

    failover_candidates: List[str] = []
    for harness in llm_failures:
        member = store.member(harness)
        if member.failovers >= policy.max_failovers_per_agent:
            continue
        for route in (failover_for(harness) or ()):
            llm_id, _model = _split_route(route)
            if circuit.eligible(llm_id):
                failover_candidates.append(harness)
                break

    stage_ids = set(drafts or {}) | set(outcomes or {})
    substitute_candidates = [member.harness for member in substitute_pool()
                             if getattr(member, "state", "") == STATE_ACTIVE
                             and member.harness not in stage_ids]

    decision = decide_loss(llm_failures=llm_failures,
                           harness_failures=harness_failures,
                           present=present,
                           policy=policy,
                           failover_candidates=failover_candidates,
                           substitute_candidates=substitute_candidates,
                           substitutions_used=substitutions_used)

    result.action = decision.action
    result.run_class = decision.run_class
    result.quorum = quorum
    result.codes = codes
    result.axes = axes
    result.requires_decision = decision.requires_decision

    held_dir = Path(task_dir) if task_dir is not None else Path("tasks") / store.task_id

    if decision.action == ACTION_FAILOVER and decision.target_agent:
        attempted = False
        for route in (failover_for(decision.target_agent) or ()):
            llm_id, _model = _split_route(route)
            if not circuit.eligible(llm_id):
                continue
            attempted = True
            member = store.bind_route(decision.target_agent, llm_id, "l_axis_failover")
            ok = bool(spawn_on_route(member))
            emit("membership.route_failover",
                 {"harness": member.harness, "llm": llm_id, "ok": ok})
            if ok:
                result.replacements.append(member.harness)
            else:
                store.mark_failed(member.harness, "l_failover_failed", "llm",
                                  phase, round_num)
                _requorum(result, llm_failures, present, policy)
            return result
        if not attempted:
            # The route set changed between selection and execution. Re-decide;
            # never report an action that did not happen.
            _requorum(result, llm_failures, present, policy)
        return result

    if decision.action == ACTION_SUBSTITUTE and decision.target_agent and substitute_candidates:
        lost = store.mark_failed(decision.target_agent,
                                 codes.get(decision.target_agent, "h_unknown"),
                                 "harness", phase, round_num)
        emit("membership.failed", lost.to_dict())
        picked = store.member(substitute_candidates[0])
        ok = bool(spawn_substitute(picked))
        emit("membership.substituted", {"lost": lost.harness,
                                        "replacement": picked.harness, "ok": ok})
        if ok:
            result.replacements.append(picked.harness)
        else:
            store.mark_failed(picked.harness, "h_substitute_failed", "harness",
                              phase, round_num)
            _requorum(result, llm_failures, present, policy)
        return result

    if decision.action == ACTION_DEGRADE:
        emit("health.run_degraded", {"stage": stage_name, "round": round_num,
                                     "run_class": result.run_class,
                                     "quorum": quorum,
                                     "one_survivor": present == 1})
        return result

    if decision.action == ACTION_PARK:
        result.blocked_reason = decision.reason
        write_blocked(held_dir, {
            "status": "blocked",
            "reason": "agent_pool_degraded" if present else "no_survivor",
            "detail": decision.reason,
            "stage": stage_name,
            "round": round_num,
            "quorum": quorum,
            "revision": store.revision,
            "resume_token": "%s:%d:%d" % (store.task_id, round_num, store.revision),
            "options": ["continue", "pause", "abort"],
        })
        emit("health.requires_decision",
             {"stage": stage_name, "round": round_num, "quorum": quorum,
              "reason": decision.reason, "alive": present,
              "options": ["continue", "pause", "abort"]})
        return result

    if decision.action == ACTION_FAIL:
        emit("health.run_failed", {"stage": stage_name, "round": round_num,
                                   "quorum": quorum, "reason": decision.reason})
        return result

    emit("health.updated", {"stage": stage_name, "round": round_num,
                            "quorum": quorum, "llms": circuit.snapshot(),
                            "run_class": result.run_class})
    return result


def _requorum(result: BoundaryResult, llm_failures: Sequence[str],
              present: int, policy: LossPolicy) -> None:
    """Re-decide after a failed recovery attempt, without recovery candidates."""
    again = decide_loss(llm_failures=list(llm_failures), harness_failures=[],
                        present=present, policy=policy,
                        failover_candidates=[], substitute_candidates=[])
    result.action = again.action
    result.requires_decision = again.requires_decision
    result.run_class = again.run_class
    result.blocked_reason = again.reason


def resume_parked(task_dir: Path, store: MembershipStore,
                  policy: LossPolicy) -> Dict[str, object]:
    """Release a hold at a phase boundary, re-evaluating the gate.

    A resume is refused when nothing can generate: releasing a hold with no
    eligible member would produce a run that immediately holds again, which reads
    to the operator as a broken button. The refusal names the reason instead.
    """
    held = read_blocked(task_dir)
    if held is None:
        return {"resumed": False, "reason": "not_held", "eligible": []}
    store.load()
    store.resume_all()
    eligible = [m.harness for m in store.eligible()]
    if not eligible:
        return {"resumed": False, "reason": "no_eligible_member",
                "eligible": [], "hold": held}
    target = Path(task_dir) / ".blocked.json"
    try:
        target.unlink()
    except OSError:
        pass
    return {"resumed": True, "reason": "operator_continue", "eligible": eligible,
            "hold": held}
```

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

```python
#!/usr/bin/env python3
"""Activation-matrix and membership API for the stdlib router (PART 317 §317.9).

`gui/backend/main.py` is a stdlib-only router: every route is a handler that
takes a parsed JSON body (or None) and returns `(status, payload)`. This module
supplies the matrix, health and membership routes in that shape and exports
`ROUTES_EXTENSION`, which `main.py` merges into `ROUTES` at import time.

Contract notes, each a deliberate choice:

* **No path parameters.** The router matches `(method, exact path)`, so anything
  that needs an argument is a POST body. `/api/v3/membership/state` takes
  `{"task_id": ...}` rather than embedding an id in the path, and the same
  handler works behind any router that hands it a dict.
* **Matrix edits are configuration edits.** Each mutation loads
  `adverge/config.json`, replaces only the `agent_matrix` block, and writes
  atomically. A reader of any other section sees no change.
* **Health never returns a boolean where an axis is known.** `/agents/health`
  keeps its legacy `{harness: bool}` shape; the axis detail is a separate route.
* **No secrets.** Provider records are read for ids only; `api_key_env` is a
  variable *name* and is returned, an API key value never is.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from adverge.health import composite
from adverge.health.circuit_registry import get_circuit
from adverge.matrix.cells import (
    ROSTER,
    MatrixState,
    freeze_at_dispatch,
)
from adverge.membership import store as membership
from adverge.membership.policy import LossPolicy, policy_from_session


def _ok(payload: dict) -> tuple:
    return 200, {"status": 200, "payload": payload}


def _bad(fields, reason: str = "validation_failed") -> tuple:
    return 400, {"status": 400, "error": reason, "fields": list(fields)}


def _missing(ident: str) -> tuple:
    return 404, {"status": 404, "error": "not_found", "fields": [ident]}


def _conflict(reason: str) -> tuple:
    return 409, {"status": 409, "error": reason}


def _config() -> dict:
    from adverge.config.loader import load_global_config

    return load_global_config() or {}


def _state() -> MatrixState:
    return MatrixState.from_config(_config())


def _runtime(store: membership.MembershipStore, circuit) -> dict:
    from adverge.membership.hook import runtime_view

    return runtime_view(store, circuit)


def _task_store(task_id: str) -> Optional[membership.MembershipStore]:
    task_dir = Path("tasks") / str(task_id)
    if not task_dir.exists():
        return None
    store = membership.MembershipStore(task_dir, str(task_id)).load()
    return store


# ── matrix ────────────────────────────────────────────────────────────────
def h_matrix(body):
    """The matrix as the operator sees it: every cell, its layer, its reason."""
    state = _state()
    circuit = get_circuit(_config())
    workflow = str((body or {}).get("workflow") or "default")
    runtime = {}
    task_id = (body or {}).get("task_id")
    if task_id:
        store = _task_store(task_id)
        if store is not None and store.frozen:
            runtime = _runtime(store, circuit)
    rows = [r.to_dict() for r in state.inventory(workflow, runtime)]
    schedulable = [r.harness for r in state.effective(workflow, runtime) if r.eligible]
    return _ok({"mode": state.mode(), "revision": state.revision,
                "roster": list(ROSTER), "workflow": workflow,
                "cells": rows, "schedulable": schedulable,
                "summary": state.summary(workflow, runtime)})


def _mutate(body, fn):
    harness = str((body or {}).get("harness") or "")
    if not harness:
        return _bad(["harness"], "harness_required")
    state = _state()
    try:
        cell = fn(state, harness, body or {})
    except ValueError as exc:
        return _bad(["harness"], str(exc))
    except KeyError as exc:
        return _missing(str(exc))
    state.save()
    return _ok({"cell": cell.to_dict(), "revision": state.revision,
                "mode": state.mode()})


def h_assign(body):
    return _mutate(body, lambda state, harness, b: state.assign(harness, b.get("llm")))


def h_unassign(body):
    return _mutate(body, lambda state, harness, b: state.unassign(harness))


def h_enable(body):
    enabled = bool((body or {}).get("enabled", True))
    return _mutate(body, lambda state, harness, b: state.set_enabled(harness, enabled))


def h_add(body):
    return _mutate(body, lambda state, harness, b: state.add_harness(harness, b.get("llm")))


def h_remove(body):
    harness = str((body or {}).get("harness") or "")
    if not harness:
        return _bad(["harness"], "harness_required")
    state = _state()
    if not state.remove_harness(harness):
        return _missing(harness)
    state.save()
    return _ok({"removed": harness, "revision": state.revision, "mode": state.mode()})


def h_workflow(body):
    """Membership: add, remove (drain), remove-now, or activate one cell."""
    payload = body or {}
    workflow = str(payload.get("workflow") or "default")
    harness = str(payload.get("harness") or "")
    action = str(payload.get("action") or "add")
    if not harness:
        return _bad(["harness"], "harness_required")
    if action not in ("add", "remove", "remove_now", "activate"):
        return _bad(["action"], "action_must_be_add_remove_remove_now_or_activate")
    state = _state()
    try:
        if action == "add":
            result = state.add_member(workflow, harness)
        elif action == "remove":
            result = state.remove_member(workflow, harness, mode="drain")
        elif action == "remove_now":
            result = state.remove_member(workflow, harness, mode="now")
        else:
            result = state.set_member(workflow, harness, "active")
    except ValueError as exc:
        return _bad(["harness"], str(exc))
    state.save()
    return _ok({"workflow": workflow, "harness": harness, "state": result,
                "revision": state.revision})


# ── health ────────────────────────────────────────────────────────────────
def h_health_axes(body):
    """Per-axis health plus the composite. Never collapses the two axes."""
    config = _config()
    circuit = get_circuit(config)
    state = MatrixState.from_config(config)
    workflow = str((body or {}).get("workflow") or "default")
    runtime = {}
    task_id = (body or {}).get("task_id")
    store = _task_store(task_id) if task_id else None
    if store is not None and store.frozen:
        runtime = _runtime(store, circuit)
    rows = state.effective(workflow, runtime)
    policy = LossPolicy.from_config(config, (body or {}).get("mode") or "full_ac")
    health = composite.from_resolutions(
        [dict(r.to_dict(), harness_ok=r.harness_ok, llm_ok=r.llm_ok) for r in rows],
        floor=policy.quorum_floor)
    return _ok({"health": health,
                "cells": [r.to_dict() for r in rows],
                "llms": circuit.snapshot(),
                "workflow": workflow,
                "revision": state.revision,
                "mode": state.mode()})


# ── membership ────────────────────────────────────────────────────────────
def h_state(body):
    task_id = str((body or {}).get("task_id") or "")
    if not task_id:
        return _bad(["task_id"], "task_id_required")
    store = _task_store(task_id)
    if store is None:
        return _missing(task_id)
    return _ok({"task_id": task_id, "summary": store.summary(),
                "members": [m.to_dict() for m in store.members()],
                "durable": sorted(membership.load_withdrawals())})


def h_withdraw(body):
    payload = body or {}
    task_id = str(payload.get("task_id") or "")
    harness = str(payload.get("harness") or "")
    if not task_id or not harness:
        return _bad([k for k, v in (("task_id", task_id), ("harness", harness)) if not v],
                    "task_id_and_harness_required")
    store = _task_store(task_id)
    if store is None:
        return _missing(task_id)
    if store.find(harness) is None:
        return _missing(harness)
    scope = str(payload.get("scope") or membership.SCOPE_RUN)
    mode = str(payload.get("mode") or "drain")
    member = store.withdraw(harness, str(payload.get("reason") or "operator_request"),
                            scope=scope, mode=mode)
    if scope == membership.SCOPE_GLOBAL:
        membership.save_withdrawal(harness, str(payload.get("reason") or "operator_request"))
    return _ok({"harness": harness, "state": member.state, "cause": member.cause,
                "scope": scope})


def h_restore(body):
    payload = body or {}
    task_id = str(payload.get("task_id") or "")
    harness = str(payload.get("harness") or "")
    if not task_id or not harness:
        return _bad(["task_id", "harness"], "task_id_and_harness_required")
    store = _task_store(task_id)
    if store is None:
        return _missing(task_id)
    member = store.restore(harness)
    cleared = membership.clear_withdrawal(harness)
    return _ok({"harness": harness, "state": member.state, "durable_cleared": cleared})


def h_withdrawals(body):
    return _ok({"withdrawals": membership.load_withdrawals()})


def h_withdraw_durable(body):
    payload = body or {}
    harness = str(payload.get("harness") or "")
    if not harness:
        return _bad(["harness"], "harness_required")
    record = membership.save_withdrawal(harness,
                                        str(payload.get("reason") or "operator_request"))
    return _ok({"harness": harness, "withdrawal": record})


def h_clear_durable(body):
    harness = str((body or {}).get("harness") or "")
    if not harness:
        return _bad(["harness"], "harness_required")
    if not membership.clear_withdrawal(harness):
        return _missing(harness)
    return _ok({"harness": harness, "cleared": True})


def h_decision(body):
    """continue | pause | abort, recorded once and applied to the pool."""
    payload = body or {}
    task_id = str(payload.get("task_id") or "")
    action = str(payload.get("action") or "")
    if not task_id:
        return _bad(["task_id"], "task_id_required")
    if action not in ("continue", "pause", "abort"):
        return _bad(["action"], "action_must_be_continue_pause_or_abort")
    store = _task_store(task_id)
    if store is None:
        return _missing(task_id)
    if action == "pause":
        store.pause_all("operator_pause")
    elif action == "continue":
        store.resume_all()
    record = membership.record_decision(Path("tasks") / task_id, task_id, action)
    return _ok({"task_id": task_id, "action": action, "status": "recorded",
                "record": record, "summary": store.summary()})


def h_hold(body):
    """The hold record, so a GUI can show why a run is waiting without guessing."""
    from adverge.membership.hook import read_blocked

    task_id = str((body or {}).get("task_id") or "")
    if not task_id:
        return _bad(["task_id"], "task_id_required")
    held = read_blocked(Path("tasks") / task_id)
    return _ok({"task_id": task_id, "held": held is not None, "hold": held})


def h_activation(body):
    """Freeze (or re-read) the activation snapshot for a task, without spawning."""
    payload = body or {}
    task_id = str(payload.get("task_id") or "")
    if not task_id:
        return _bad(["task_id"], "task_id_required")
    task_dir = Path("tasks") / task_id
    if not task_dir.exists():
        return _missing(task_id)
    snapshot = freeze_at_dispatch(task_dir, _config(), dict(payload, task_id=task_id))
    return _ok(snapshot)


ROUTES_EXTENSION = {
    "agents/matrix": {"method": "POST", "path": "/api/v3/agents/matrix",
                      "handler": h_matrix},
    "agents/matrix/assign": {"method": "POST", "path": "/api/v3/agents/matrix/assign",
                             "handler": h_assign},
    "agents/matrix/unassign": {"method": "POST", "path": "/api/v3/agents/matrix/unassign",
                               "handler": h_unassign},
    "agents/matrix/enable": {"method": "POST", "path": "/api/v3/agents/matrix/enable",
                             "handler": h_enable},
    "agents/matrix/add": {"method": "POST", "path": "/api/v3/agents/matrix/add",
                          "handler": h_add},
    "agents/matrix/remove": {"method": "POST", "path": "/api/v3/agents/matrix/remove",
                             "handler": h_remove},
    "workflows/members": {"method": "POST", "path": "/api/v3/workflows/members",
                          "handler": h_workflow},
    "agents/health/axes": {"method": "POST", "path": "/api/v3/agents/health/axes",
                           "handler": h_health_axes},
    "agents/activation": {"method": "POST", "path": "/api/v3/agents/activation",
                          "handler": h_activation},
    "membership/state": {"method": "POST", "path": "/api/v3/membership/state",
                         "handler": h_state},
    "membership/withdraw": {"method": "POST", "path": "/api/v3/membership/withdraw",
                            "handler": h_withdraw},
    "membership/restore": {"method": "POST", "path": "/api/v3/membership/restore",
                           "handler": h_restore},
    "membership/withdrawals": {"method": "POST",
                               "path": "/api/v3/membership/withdrawals",
                               "handler": h_withdrawals},
    "membership/withdrawals/add": {"method": "POST",
                                   "path": "/api/v3/membership/withdrawals/add",
                                   "handler": h_withdraw_durable},
    "membership/withdrawals/clear": {"method": "POST",
                                     "path": "/api/v3/membership/withdrawals/clear",
                                     "handler": h_clear_durable},
    "membership/decision": {"method": "POST", "path": "/api/v3/membership/decision",
                            "handler": h_decision},
    "membership/hold": {"method": "POST", "path": "/api/v3/membership/hold",
                        "handler": h_hold},
}
```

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

```javascript
/* PeerForge Adverge — the AGENTS region (PART 317 §317.10).
 *
 * One region inside the existing `agents-view` panel: what is alive, what is
 * degraded, and the decision to continue or hold. It adds no panel, no
 * destination and no palette literal, and it does not edit `nav.js`,
 * `rail-tiers.js`, `shell.js` or `panels.js` — the five destinations and the
 * 60-panel partition of PART 313/316 are unchanged.
 *
 * Two honesty rules are enforced here rather than in prose:
 *
 *   1. A cell that was not measured prints `—` with `title="Not measured"` and
 *      never a zero, a green dot, or the last known value.
 *   2. State is text plus a glyph. Colour is never the only carrier, so the
 *      region survives a monochrome screen and a colour-blind reader.
 *
 * The model half is pure and dependency-free; the DOM half is guarded so this
 * file can be required in Node for tests without a document.
 */
(function (global) {
  "use strict";

  var ROUTE = {
    matrix: "/api/v3/agents/matrix",
    health: "/api/v3/agents/health/axes",
    state: "/api/v3/membership/state",
    decision: "/api/v3/membership/decision",
    hold: "/api/v3/membership/hold"
  };

  /* Six columns at rest, in this order, and no seventh. The failure code, the
   * attempt history and the raw event lines live behind the Details disclosure. */
  var COLUMNS = ["MEMBER", "HARNESS", "LLM", "STATE", "AXIS", "SINCE"];

  var GLYPH = {
    active: "●",
    draining: "◐",
    quarantined: "◍",
    failed: "✕",
    withdrawn: "○",
    paused: "❚❚"
  };

  var LABEL = {
    active: "active",
    draining: "draining",
    quarantined: "quarantined",
    failed: "failed",
    withdrawn: "withdrawn",
    paused: "paused",
    not_measured: "—"
  };

  function unwrap(payload) {
    return (payload && payload.payload) || payload || {};
  }

  function since(seconds) {
    if (typeof seconds !== "number" || !isFinite(seconds) || seconds < 0) {
      return { text: "—", title: "Not measured" };
    }
    if (seconds < 60) { return { text: Math.round(seconds) + "s" }; }
    if (seconds < 3600) { return { text: Math.round(seconds / 60) + "m" }; }
    return { text: Math.round(seconds / 3600) + "h" };
  }

  function stateCell(member) {
    var state = member && member.state ? String(member.state) : "not_measured";
    if (state === "not_measured") {
      return { text: LABEL.not_measured, glyph: "—", title: "Not measured" };
    }
    return {
      text: LABEL[state] || state,
      glyph: GLYPH[state] || "·",
      title: (member.cause ? member.cause + " · " : "") + state
    };
  }

  /* The header count names the worst non-active state once, with a number. */
  function worstState(rows) {
    var order = ["failed", "quarantined", "withdrawn", "paused", "draining"];
    for (var i = 0; i < order.length; i += 1) {
      var count = rows.filter(function (r) { return r.state === order[i]; }).length;
      if (count) { return { state: order[i], count: count }; }
    }
    return null;
  }

  function purpose(rows, alive, configured, runClass) {
    if (runClass === "last_agent_standing") {
      return "One member is verified alone; the result is labelled non-adversarial.";
    }
    if (alive === 0) {
      return "No member can generate; the run is holding until a cell recovers.";
    }
    if (alive < configured) {
      return "Some members are unavailable; the run continues with the rest.";
    }
    return "Every configured member is running or ready.";
  }

  /* Build the whole region from one API answer. Nothing here is recomputed:
   * the counts come from `summary`, the rows from `cells`. */
  function regionModel(snapshot) {
    var body = unwrap(snapshot);
    var cells = body.cells || [];
    var summary = body.summary || {};
    var health = body.health || {};
    var configured = typeof summary.configured === "number"
      ? summary.configured
      : cells.filter(function (c) { return c.expected; }).length;
    var alive = typeof summary.eligible === "number"
      ? summary.eligible
      : cells.filter(function (c) { return c.eligible; }).length;
    var rows = cells.map(function (cell) {
      var member = cell;
      var state = stateCell({
        state: cell.runtime_state && cell.runtime_state !== "active"
          ? cell.runtime_state
          : (cell.eligible ? "active" : (cell.reason === "draining" ? "draining" : "withdrawn")),
        cause: cell.reason
      });
      var when = since(cell.measured_at);
      return {
        member: cell.harness,
        harness: cell.harness,
        llm: cell.llm || "—",
        state: state.text,
        glyph: state.glyph,
        state_title: state.title,
        axis: cell.reason === "circuit_open" ? "llm" : (cell.reason === "harness_missing" ? "harness" : "—"),
        since: when.text,
        since_title: when.title,
        reason: cell.reason,
        eligible: Boolean(cell.eligible)
      };
    });
    var worst = worstState(rows);
    return {
      columns: COLUMNS.slice(0),
      rows: rows,
      header: {
        noun: "AGENTS",
        count: alive + " of " + configured + " present",
        worst: worst,
        actions: alive === 0 ? ["resume", "abort"] : ["pause"]
      },
      purpose: {
        text: purpose(rows, alive, configured, summary.run_class),
        length: purpose(rows, alive, configured, summary.run_class).length
      },
      health: {
        score: typeof health.score === "number" ? health.score : null,
        state: health.state || "unknown",
        stale: Boolean(health.stale),
        text: typeof health.score === "number"
          ? (health.state + " · " + health.score.toFixed(2))
          : "health — (not measured)"
      },
      footer: "Source: membership.json and LLM circuits; nothing here is recomputed.",
      empty: rows.length === 0 ? "Select a run to see its members" : ""
    };
  }

  /* The one status-strip cell. Stale is stated, never silently rendered fresh. */
  function badgeModel(health) {
    var value = health || {};
    if (typeof value.score !== "number") {
      return { id: "pf-agents-badge", text: "agents —", title: "Not measured", warn: false };
    }
    if (value.stale) {
      return { id: "pf-agents-badge", text: "agents — (stale)", title: "Not measured", warn: true };
    }
    var counts = value.counts || {};
    var text = "agents " + (counts.alive || 0) + "/" + (counts.configured || 0);
    if (value.state && value.state !== "nominal") { text += " · " + value.state; }
    return {
      id: "pf-agents-badge",
      text: text,
      title: "Composite health " + value.score.toFixed(2) + " (" + value.state + ")",
      warn: value.state === "degraded" || value.state === "critical" || value.state === "halted"
    };
  }

  /* Decision bodies, so the region and the CLI cannot disagree about the wire. */
  function decisionBody(taskId, action) {
    return { task_id: String(taskId || ""), action: String(action || "") };
  }

  function decisionPlan(choice) {
    var map = {
      continue: { label: "Continue", hint: "Keeps the surviving members and marks the result degraded", confirm: false },
      pause: { label: "Pause", hint: "Holds at the round boundary; drafts are kept", confirm: false },
      abort: { label: "Abort", hint: "Ends the run; completed artifacts stay on disk", confirm: true }
    };
    return map[choice] || null;
  }

  function el(tag, attrs, text) {
    var node = global.document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (key) {
      node.setAttribute(key, attrs[key]);
    });
    if (text != null) { node.textContent = String(text); }
    return node;
  }

  /* Mount into an existing container. Never creates a panel, never moves one. */
  function mount(root, model) {
    if (!root || !global.document) { return null; }
    var region = el("section", { class: "pf-region pf-agents-region", "data-region": "agents" });
    var head = el("header", { class: "pf-region-head" });
    head.appendChild(el("span", { class: "pf-region-noun" }, model.header.noun));
    head.appendChild(el("span", { class: "pf-region-count" }, model.header.count));
    model.header.actions.forEach(function (action) {
      var plan = decisionPlan(action) || { label: action, hint: "" };
      var button = el("button", {
        type: "button",
        class: "pf-action",
        title: plan.hint,
        "data-action": action
      }, plan.label);
      head.appendChild(button);
    });
    region.appendChild(head);
    region.appendChild(el("p", { class: "pf-region-purpose" }, model.purpose.text));

    var table = el("table", { class: "pf-table pf-agents-table" });
    var thead = el("thead", {});
    var hrow = el("tr", {});
    model.columns.forEach(function (name) { hrow.appendChild(el("th", {}, name)); });
    thead.appendChild(hrow);
    table.appendChild(thead);
    var tbody = el("tbody", {});
    model.rows.forEach(function (row) {
      var tr = el("tr", { "data-harness": row.harness });
      tr.appendChild(el("td", {}, row.member));
      tr.appendChild(el("td", {}, row.harness));
      tr.appendChild(el("td", {}, row.llm));
      tr.appendChild(el("td", { title: row.state_title }, row.glyph + " " + row.state));
      tr.appendChild(el("td", {}, row.axis));
      tr.appendChild(el("td", { title: row.since_title }, row.since));
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    region.appendChild(table);

    if (model.empty) { region.appendChild(el("p", { class: "pf-empty" }, model.empty)); }
    region.appendChild(el("footer", { class: "pf-region-foot" }, model.footer));
    root.appendChild(region);
    updateBadge(model.health);
    return region;
  }

  function updateBadge(health) {
    if (!global.document) { return null; }
    var model = badgeModel(health);
    var badge = global.document.getElementById(model.id);
    if (!badge) {
      badge = el("span", { id: model.id, class: "pf-badge" });
      var bar = global.document.getElementById("pf-statusbar") || global.document.body;
      bar.appendChild(badge);
    }
    badge.textContent = model.text;
    badge.setAttribute("title", model.title);
    badge.setAttribute("data-warn", model.warn ? "true" : "false");
    return badge;
  }

  var api = {
    ROUTE: ROUTE,
    COLUMNS: COLUMNS,
    GLYPH: GLYPH,
    LABEL: LABEL,
    unwrap: unwrap,
    since: since,
    stateCell: stateCell,
    regionModel: regionModel,
    badgeModel: badgeModel,
    decisionBody: decisionBody,
    decisionPlan: decisionPlan,
    mount: mount,
    updateBadge: updateBadge
  };

  global.AdvergeAgents = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
}(typeof window !== "undefined" ? window : globalThis));
```

Region contract, point by point:

1. **Header** — `AGENTS`, a middot, `N of M present`, then the actions. Two actions at most; the rest live in the existing overflow.
2. **Purpose line** — at most 120 characters, states the consequence, never restates the header. Three cases: one survivor (`verified alone; the result is labelled non-adversarial`), zero survivors (`the run is holding`), partial loss (`continues with the rest`).
3. **Table** — exactly six columns at rest: `MEMBER · HARNESS · LLM · STATE · AXIS · SINCE`, one row per member, single-line cells, `—` for not applicable.
4. **State is text plus glyph.** `● active · ◐ draining · ◍ quarantined · ✕ failed · ○ withdrawn · ❚❚ paused`. Colour is never the only carrier, so the region survives a monochrome screen and a colour-blind reader.
5. **Footer** — the provenance rule: values come from `membership.json` and the LLM circuits; nothing in the region is recomputed.
6. **Unmeasured prints `—`** with `title="Not measured"`, never a zero and never the last known value.

### 317.10.2 The matrix editor

**File:** `gui/frontend/matrix-editor.js`

```javascript
/* PeerForge Adverge — the activation-matrix editor (PART 317 §317.10.2).
 *
 * A region inside the existing `agents-view` panel, next to the AGENTS region.
 * It renders the four activation layers per harness and turns one operator
 * gesture into one request; it does not decide what the request means, because
 * `adverge.matrix.cells` owns that rule and two implementations of one rule is
 * how a GUI and a CLI start disagreeing.
 *
 * The shipped matrix is `legacy` until the first cell is assigned. The editor
 * states that in the region, so an operator who has never opened Settings is not
 * told that nine harnesses are "disabled" when they are simply unconfigured.
 *
 * Actions, each mapped to exactly one endpoint:
 *
 *   assign      POST /agents/matrix/assign    {harness, llm}
 *   unassign    POST /agents/matrix/unassign  {harness}
 *   enable      POST /agents/matrix/enable    {harness, enabled}
 *   add         POST /agents/matrix/add       {harness}
 *   remove      POST /agents/matrix/remove    {harness}
 *   wf_add      POST /workflows/members       {workflow, harness, action: add}
 *   wf_remove   POST /workflows/members       {workflow, harness, action: remove}
 *
 * `remove` takes a cell out of the matrix entirely; `wf_remove` takes it out of
 * one workflow only. They are different questions with different repairs, so
 * they are different controls with different hints.
 */
(function (global) {
  "use strict";

  var ROUTE = {
    matrix: "/api/v3/agents/matrix",
    assign: "/api/v3/agents/matrix/assign",
    unassign: "/api/v3/agents/matrix/unassign",
    enable: "/api/v3/agents/matrix/enable",
    add: "/api/v3/agents/matrix/add",
    remove: "/api/v3/agents/matrix/remove",
    members: "/api/v3/workflows/members"
  };

  var COLUMNS = ["HARNESS", "LLM", "SWITCH", "WORKFLOW", "LAYER", "REASON"];

  var LAYER_TEXT = {
    matrix: "matrix",
    workflow: "workflow",
    runtime: "runtime",
    ok: "ready"
  };

  var REASON_TEXT = {
    unassigned: "No LLM assigned — not used",
    cell_disabled: "Switched off",
    not_in_workflow: "Not in this workflow",
    draining: "Finishing, then removed",
    withdrawn: "Withdrawn by operator",
    failed: "Failed this run",
    paused: "Held by operator",
    quarantined: "LLM circuit open",
    circuit_open: "LLM circuit open",
    harness_missing: "Executable missing",
    eligible: "Ready",
    not_in_roster: "Not an approved harness",
    not_configured: "Not in the matrix",
    legacy_unconfigured: "Unconfigured — legacy routing"
  };

  function unwrap(payload) {
    return (payload && payload.payload) || payload || {};
  }

  function reasonText(reason) {
    return REASON_TEXT[reason] || String(reason || "—");
  }

  /* One row per harness, with the four layers collapsed into two honest cells:
   * the layer that decided, and the reason it decided that. */
  function rows(payload) {
    var body = unwrap(payload);
    var cells = body.cells || [];
    return cells.map(function (cell) {
      var member = cell.member_state || cell.runtime_state || "active";
      return {
        harness: cell.harness,
        llm: cell.llm || "—",
        assigned: Boolean(cell.llm),
        switch_on: cell.reason !== "cell_disabled" && cell.reason !== "unassigned"
          && cell.reason !== "not_configured",
        workflow_state: cell.reason === "not_in_workflow" ? "inactive"
          : (cell.reason === "draining" ? "draining" : "active"),
        layer: LAYER_TEXT[cell.layer] || cell.layer,
        reason: reasonText(cell.reason),
        reason_code: cell.reason,
        eligible: Boolean(cell.eligible),
        member_state: member
      };
    });
  }

  function summary(payload) {
    var body = unwrap(payload);
    var mode = body.mode || "legacy";
    var counts = (body.summary && body.summary.by_reason) || {};
    var off = (counts.unassigned || 0) + (counts.cell_disabled || 0)
      + (counts.not_in_workflow || 0);
    return {
      mode: mode,
      text: mode === "legacy"
        ? "Unconfigured matrix — every approved harness routes as before."
        : "Matrix is authoritative — " + off + " cell(s) are deliberately off.",
      revision: body.revision || 0,
      workflow: body.workflow || "default",
      eligible: (body.summary && body.summary.eligible) || 0,
      configured: (body.summary && body.summary.configured) || 0
    };
  }

  function plan(edit) {
    var kind = String((edit && edit.kind) || "");
    var harness = String((edit && edit.harness) || "");
    var workflow = String((edit && edit.workflow) || "default");
    if (!harness) { return null; }
    if (kind === "assign") {
      var llm = String((edit.llm) || "");
      if (!llm) { return null; }
      return { endpoint: ROUTE.assign, body: { harness: harness, llm: llm },
               label: "Assign", confirm: false,
               hint: "Binds this harness to one LLM record; no other cell changes" };
    }
    if (kind === "unassign") {
      return { endpoint: ROUTE.unassign, body: { harness: harness },
               label: "Unassign", confirm: false,
               hint: "Clears the LLM: this harness is then not used in any workflow" };
    }
    if (kind === "enable" || kind === "disable") {
      return { endpoint: ROUTE.enable,
               body: { harness: harness, enabled: kind === "enable" },
               label: kind === "enable" ? "Enable" : "Disable", confirm: false,
               hint: kind === "enable"
                 ? "Switches the cell on; its LLM binding is kept"
                 : "Switches the cell off; its LLM binding is kept" };
    }
    if (kind === "add") {
      return { endpoint: ROUTE.add, body: { harness: harness },
               label: "Add", confirm: false,
               hint: "Re-admits an approved harness as an unassigned cell" };
    }
    if (kind === "remove") {
      return { endpoint: ROUTE.remove, body: { harness: harness },
               label: "Remove", confirm: true,
               hint: "Deletes the cell from the matrix; the harness stays in the roster" };
    }
    if (kind === "wf_add") {
      return { endpoint: ROUTE.members,
               body: { workflow: workflow, harness: harness, action: "add" },
               label: "Add to workflow", confirm: false,
               hint: "Makes this cell available to the selected workflow" };
    }
    if (kind === "wf_remove") {
      return { endpoint: ROUTE.members,
               body: { workflow: workflow, harness: harness, action: "remove" },
               label: "Remove from workflow", confirm: false,
               hint: "Drains the cell: no new work, the current phase finishes" };
    }
    return null;
  }

  /* The minimal edit list for "this harness is off": unassign outranks disable,
   * because an unassigned cell cannot be re-enabled into a working state. */
  function offPath(row) {
    if (!row) { return null; }
    if (!row.assigned) { return plan({ kind: "unassign", harness: row.harness }); }
    return plan({ kind: "disable", harness: row.harness });
  }

  function el(tag, attrs, text) {
    var node = global.document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (key) { node.setAttribute(key, attrs[key]); });
    if (text != null) { node.textContent = String(text); }
    return node;
  }

  function mount(root, payload, providers, onEdit) {
    if (!root || !global.document) { return null; }
    var body = unwrap(payload);
    var model = summary(payload);
    var region = el("section", { class: "pf-region pf-matrix-region", "data-region": "matrix" });
    var head = el("header", { class: "pf-region-head" });
    head.appendChild(el("span", { class: "pf-region-noun" }, "MATRIX"));
    head.appendChild(el("span", { class: "pf-region-count" },
                        model.configured + " configured · " + model.eligible + " ready"));
    region.appendChild(head);
    region.appendChild(el("p", { class: "pf-region-purpose" }, model.text));

    var table = el("table", { class: "pf-table pf-matrix-table" });
    var thead = el("thead", {});
    var hrow = el("tr", {});
    COLUMNS.forEach(function (name) { hrow.appendChild(el("th", {}, name)); });
    thead.appendChild(hrow);
    table.appendChild(thead);

    var tbody = el("tbody", {});
    rows(body).forEach(function (row) {
      var tr = el("tr", { "data-harness": row.harness });
      tr.appendChild(el("td", {}, row.harness));

      var llmCell = el("td", {});
      var select = el("select", { class: "pf-select", "aria-label": "LLM for " + row.harness,
                                  title: "Bind this harness to one LLM record; — none — leaves it unused" });
      var blank = el("option", { value: "" }, "— none —");
      select.appendChild(blank);
      (providers || []).forEach(function (provider) {
        var option = el("option", { value: provider.id }, provider.id);
        if (provider.id === row.llm) { option.setAttribute("selected", "selected"); }
        select.appendChild(option);
      });
      select.addEventListener("change", function () {
        var chosen = select.value;
        var edit = chosen
          ? plan({ kind: "assign", harness: row.harness, llm: chosen })
          : plan({ kind: "unassign", harness: row.harness });
        if (edit && onEdit) { onEdit(edit); }
      });
      llmCell.appendChild(select);
      tr.appendChild(llmCell);

      var switchCell = el("td", {});
      var toggle = el("button", {
        type: "button",
        class: "pf-action",
        title: row.switch_on
          ? "Switches the cell off; its LLM binding is kept"
          : "Switches the cell on; its LLM binding is kept",
        "data-action": row.switch_on ? "disable" : "enable"
      }, row.switch_on ? "on" : "off");
      toggle.addEventListener("click", function () {
        var edit = plan({ kind: row.switch_on ? "disable" : "enable",
                          harness: row.harness });
        if (edit && onEdit) { onEdit(edit); }
      });
      switchCell.appendChild(toggle);
      tr.appendChild(switchCell);

      tr.appendChild(el("td", {}, row.workflow_state));
      tr.appendChild(el("td", {}, row.layer));
      tr.appendChild(el("td", { title: row.reason_code }, row.reason));
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    region.appendChild(table);
    region.appendChild(el("footer", { class: "pf-region-foot" },
      "Source: config.json agent_matrix; a matrix edit never edits another section."));
    root.appendChild(region);
    return region;
  }

  var api = {
    ROUTE: ROUTE,
    COLUMNS: COLUMNS,
    unwrap: unwrap,
    rows: rows,
    summary: summary,
    plan: plan,
    offPath: offPath,
    reasonText: reasonText,
    mount: mount
  };

  global.AdvergeMatrixEditor = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
}(typeof window !== "undefined" ? window : globalThis));
```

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

```python
#!/usr/bin/env python3
"""T-MATX-01..10 — the activation matrix and its four layers (PART 317 §317.10).

Run: python3 design/spec/audits/part317_refimpl/test_matrix.py
Exits 0 only when every assertion passes.

The tests use the shipped roster and invented LLM ids (`llm-a`, `llm-b`): an LLM
record id is operator data, so a fixture that named a real provider would test
this machine's configuration rather than this module's rule.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from adverge.matrix.cells import (  # noqa: E402
    MODE_AUTHORITATIVE,
    MODE_LEGACY,
    ROSTER,
    MatrixState,
    freeze_at_dispatch,
)

RESULTS: list[tuple[str, bool, str]] = []


def check(ident: str, condition, detail="") -> None:
    RESULTS.append((ident, bool(condition), str(detail)))
    if not condition:
        print("FAIL %s — %s" % (ident, detail))


def configured() -> MatrixState:
    state = MatrixState({})
    state.assign("hermes", "llm-a")
    state.assign("kimi", "llm-a")
    state.assign("muse", "llm-b")
    return state


def main() -> int:
    # T-MATX-01 — an empty matrix is legacy, so the shipped tree is unchanged.
    legacy = MatrixState({"enabled": True, "cells": {}})
    check("T-MATX-01a", legacy.mode() == MODE_LEGACY, legacy.mode())
    check("T-MATX-01b", len(legacy.eligible()) == len(ROSTER), "roster not fully eligible")
    check("T-MATX-01c", legacy.resolve("hermes").reason == "legacy_unconfigured",
          legacy.resolve("hermes").reason)
    check("T-MATX-01d", MatrixState({"enabled": False}).mode() == MODE_LEGACY,
          "disabled block must not be authoritative")

    # T-MATX-02 — the first assignment makes the matrix authoritative.
    state = configured()
    check("T-MATX-02a", state.mode() == MODE_AUTHORITATIVE, state.mode())
    check("T-MATX-02b", state.eligible() == ["muse", "kimi", "hermes"], state.eligible())
    check("T-MATX-02c", state.resolve("pi").reason == "not_configured",
          state.resolve("pi").reason)

    # T-MATX-03 — no LLM assigned means off, and the reason says which layer.
    state.unassign("muse")
    row = state.resolve("muse")
    check("T-MATX-03a", row.reason == "unassigned" and not row.eligible, row.reason)
    check("T-MATX-03b", row.layer == "matrix", row.layer)
    check("T-MATX-03c", "muse" not in state.eligible(), state.eligible())

    # T-MATX-04 — the switch is independent of the binding.
    state.set_enabled("kimi", False)
    check("T-MATX-04a", state.resolve("kimi").reason == "cell_disabled",
          state.resolve("kimi").reason)
    check("T-MATX-04b", state.cell("kimi").llm == "llm-a", "binding was lost by the switch")
    state.set_enabled("kimi", True)
    check("T-MATX-04c", state.resolve("kimi").eligible, "re-enable did not restore the cell")

    # T-MATX-05 — assigning a harness that has no cell admits it; non-roster is refused.
    state.assign("devin", "llm-c")
    check("T-MATX-05a", state.resolve("devin").eligible, "assigned harness not eligible")
    refused = False
    try:
        state.assign("not-a-harness", "llm-a")
    except ValueError:
        refused = True
    check("T-MATX-05b", refused, "non-roster harness was accepted")
    check("T-MATX-05c", state.cell("not-a-harness") is None, "refused cell was stored")

    # T-MATX-06 — workflow membership is a third, separate layer.
    state.create_workflow("quick")
    state.add_member("quick", "hermes")
    check("T-MATX-06a", state.eligible("quick") == ["hermes"], state.eligible("quick"))
    check("T-MATX-06b", "kimi" in state.eligible("default"), "elsewhere membership leaked")
    state.remove_member("quick", "hermes")
    check("T-MATX-06c", state.resolve("hermes", "quick").reason == "draining",
          state.resolve("hermes", "quick").reason)
    check("T-MATX-06d", state.resolve("hermes", "quick").expected,
          "a draining cell is still expected")
    state.remove_member("quick", "hermes", mode="now")
    check("T-MATX-06e", state.resolve("hermes", "quick").reason == "not_in_workflow",
          state.resolve("hermes", "quick").reason)

    # T-MATX-07 — removing a cell from the matrix leaves the roster intact.
    check("T-MATX-07a", state.remove_harness("devin"), "remove returned False")
    check("T-MATX-07b", "devin" in ROSTER and state.cell("devin") is None,
          "roster entry was removed with the cell")
    check("T-MATX-07c", not state.remove_harness("devin"), "second remove must return False")

    # T-MATX-08 — the runtime layer is last and names its cause.
    runtime = {"kimi": {"circuit": "open"}, "hermes": {"state": "withdrawn"}}
    check("T-MATX-08a", state.resolve("kimi", "default", runtime).reason == "circuit_open",
          state.resolve("kimi", "default", runtime).reason)
    check("T-MATX-08b", state.resolve("hermes", "default", runtime).reason == "withdrawn",
          state.resolve("hermes", "default", runtime).reason)

    # T-MATX-09 — every mutation bumps the revision exactly once.
    before = state.revision
    state.set_enabled("hermes", True)
    check("T-MATX-09a", state.revision == before + 1, "%d -> %d" % (before, state.revision))
    check("T-MATX-09b", state.summary()["revision"] == state.revision, "summary revision drift")

    # T-MATX-10 — persistence replaces one config key and preserves the rest.
    tmp = Path(tempfile.mkdtemp())
    target = tmp / "config.json"
    target.write_text(json.dumps({"agent_matrix": {}, "untouched": {"a": 1}}), encoding="utf-8")
    state.save(target)
    data = json.loads(target.read_text(encoding="utf-8"))
    check("T-MATX-10a", data.get("untouched") == {"a": 1}, "another section was rewritten")
    check("T-MATX-10b", data["agent_matrix"]["cells"]["hermes"]["llm"] == "llm-a",
          "cell not persisted")
    reloaded = MatrixState.load(target)
    check("T-MATX-10c", reloaded.revision == state.revision, "revision not persisted")

    # T-MATX-11 — the dispatch snapshot is written once and names what it allowed.
    task_dir = tmp / "task-1"
    snapshot = freeze_at_dispatch(task_dir, {"agent_matrix": state.to_block()},
                                  {"task_id": "task-1", "workflow": "default"})
    check("T-MATX-11a", snapshot["persisted"], "snapshot was not persisted")
    check("T-MATX-11b", snapshot["eligible"] == state.eligible(), snapshot["eligible"])
    check("T-MATX-11c", (task_dir / "activation.json").exists(), "activation.json missing")
    reread = json.loads((task_dir / "activation.json").read_text(encoding="utf-8"))
    check("T-MATX-11d", reread["revision"] == state.revision, "snapshot revision drift")

    failed = [r for r in RESULTS if not r[1]]
    print(json.dumps({"checks": len(RESULTS), "failed": len(failed),
                      "ok": not failed}, indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
```

`test_health.py`

```python
#!/usr/bin/env python3
"""T-MATX-12..16 — classifier, LLM circuit, composite health (PART 317 §317.10).

Run: python3 design/spec/audits/part317_refimpl/test_health.py
Exits 0 only when every assertion passes. No test sleeps: the circuit clock is
injected.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from adverge.health import composite  # noqa: E402
from adverge.health.failure_codes import (  # noqa: E402
    AXIS_HARNESS,
    AXIS_LLM,
    axis_of,
    classify_draft,
    classify_spawn,
)
from adverge.health.route_circuit import (  # noqa: E402
    STATE_CLOSED,
    STATE_HALF_OPEN,
    STATE_OPEN,
    ProviderCircuit,
)

RESULTS: list[tuple[str, bool, str]] = []


def check(ident: str, condition, detail="") -> None:
    RESULTS.append((ident, bool(condition), str(detail)))
    if not condition:
        print("FAIL %s — %s" % (ident, detail))


class Clock:
    def __init__(self, now: float = 1000.0):
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def main() -> int:
    # T-MATX-12 — the signature table classifies the documented samples.
    samples = {
        "invalid api key": "l_401_auth",
        "HTTP 402 payment required: insufficient_quota": "l_402_quota",
        "403 forbidden for model": "l_403_forbidden",
        "model not found: gpt-x-retired": "l_404_model_retired",
        "429 too many requests": "l_429_rate",
        "maximum context length exceeded": "l_400_context",
        "503 service unavailable": "l_5xx_provider",
        "connection refused": "l_network",
        "DEEPSEEK_API_KEY unset": "h_key_env_missing",
    }
    for stderr, expected in samples.items():
        code = classify_spawn(1, stderr)
        check("T-MATX-12:%s" % expected, code.code == expected, "%s -> %s" % (stderr, code.code))
    check("T-MATX-12a", axis_of("l_429_rate") == AXIS_LLM, axis_of("l_429_rate"))
    check("T-MATX-12b", axis_of("h_timeout") == AXIS_HARNESS, axis_of("h_timeout"))

    # T-MATX-13 — exit codes outrank stderr, and unmatched is honest.
    check("T-MATX-13a", classify_spawn(127, "429").code == "h_127_binary_missing",
          classify_spawn(127, "429").code)
    check("T-MATX-13b", classify_spawn(124, "").code == "h_timeout",
          classify_spawn(124, "").code)
    check("T-MATX-13c", classify_spawn(-9, "").code == "h_signal_crash",
          classify_spawn(-9, "").code)
    unmatched = classify_spawn(1, "something odd happened")
    check("T-MATX-13d", unmatched.code == "u_unclassified", unmatched.code)
    check("T-MATX-13e", unmatched.axis == AXIS_HARNESS, unmatched.axis)
    degraded = classify_spawn(1, "something odd happened", route_consecutive_failures=3)
    check("T-MATX-13f", degraded.axis == AXIS_LLM, degraded.axis)
    check("T-MATX-13g", classify_spawn("x", "") is not None, "non-int return code raised")
    check("T-MATX-13h", classify_draft(True, 0).code == "d_empty", "empty draft not reported")

    # T-MATX-14 — one circuit per LLM id, opened at the threshold, not before.
    clock = Clock()
    circuit = ProviderCircuit(failure_threshold=3, cooldown_seconds=60, clock=clock)
    check("T-MATX-14a", circuit.state("llm-a") == STATE_CLOSED, circuit.state("llm-a"))
    circuit.record_failure("llm-a", "l_429_rate")
    circuit.record_failure("llm-a", "l_429_rate")
    check("T-MATX-14b", circuit.state("llm-a") == STATE_CLOSED, "opened before the threshold")
    check("T-MATX-14c", circuit.eligible("llm-a"), "closed circuit refused a spawn")
    circuit.record_failure("llm-a", "l_429_rate")
    check("T-MATX-14d", circuit.state("llm-a") == STATE_OPEN, circuit.state("llm-a"))
    check("T-MATX-14e", not circuit.eligible("llm-a"), "open circuit admitted a spawn")
    check("T-MATX-14f", circuit.state("llm-b") == STATE_CLOSED,
          "a second LLM inherited the first one's circuit")

    # T-MATX-15 — half-open admits exactly one probe, and a failed probe re-opens.
    clock.advance(61)
    check("T-MATX-15a", circuit.state("llm-a") == STATE_HALF_OPEN, circuit.state("llm-a"))
    check("T-MATX-15b", circuit.eligible("llm-a"), "first probe refused")
    check("T-MATX-15c", not circuit.eligible("llm-a"), "second probe admitted")
    circuit.record_failure("llm-a", "l_5xx_provider")
    check("T-MATX-15d", circuit.state("llm-a") == STATE_OPEN, "failed probe did not re-open")
    circuit.record_success("llm-a")
    check("T-MATX-15e", circuit.state("llm-a") == STATE_CLOSED, "success did not close")
    check("T-MATX-15f", circuit.snapshot()[0]["measured_at"] > 0, "measured_at missing")

    # T-MATX-16 — composite health is total, ordered, and reports staleness.
    healthy = composite.compute_health(configured=4, alive=4, harness_ok=4, llm_ok=4, floor=2)
    check("T-MATX-16a", healthy["state"] == "nominal", healthy["state"])
    check("T-MATX-16b", 0.9 <= healthy["score"] <= 1.0, healthy["score"])
    one = composite.compute_health(configured=4, alive=1, harness_ok=1, llm_ok=1, floor=2)
    check("T-MATX-16c", one["state"] == "critical", one["state"])
    none = composite.compute_health(configured=4, alive=0, harness_ok=0, llm_ok=0, floor=2)
    check("T-MATX-16d", none["state"] == "halted" and none["score"] == 0.0, none["state"])
    stale = composite.compute_health(configured=4, alive=4, harness_ok=4, llm_ok=4,
                                     floor=2, measured_at=100.0, now=200.0,
                                     stale_after_seconds=15)
    check("T-MATX-16e", stale["stale"], "old measurement reported as fresh")
    capped = composite.compute_health(configured=2, alive=9, harness_ok=9, llm_ok=9, floor=2)
    check("T-MATX-16f", capped["counts"]["alive"] == 2, capped["counts"])
    rows = [
        {"expected": True, "eligible": True, "harness_ok": True, "llm_ok": True},
        {"expected": True, "eligible": False, "harness_ok": True, "llm_ok": False},
        {"expected": False, "eligible": False, "harness_ok": True, "llm_ok": True},
    ]
    derived = composite.from_resolutions(rows, floor=1)
    check("T-MATX-16g", derived["counts"]["configured"] == 2, derived["counts"])
    check("T-MATX-16h", derived["counts"]["alive"] == 1, derived["counts"])

    failed = [r for r in RESULTS if not r[1]]
    print(json.dumps({"checks": len(RESULTS), "failed": len(failed), "ok": not failed},
                     indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
```

`test_membership.py`

```python
#!/usr/bin/env python3
"""T-MATX-17..28 — membership, loss policy and the round boundary (PART 317 §317.10).

Run: python3 design/spec/audits/part317_refimpl/test_membership.py
Exits 0 only when every assertion passes.

Every scenario is driven through the public boundary function with injected spawn
callables, so nothing here needs a harness on PATH, a network, or a sleep.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from adverge.health.route_circuit import ProviderCircuit  # noqa: E402
from adverge.membership.hook import (  # noqa: E402
    apply_round_boundary,
    read_blocked,
    resume_parked,
    runtime_view,
)
from adverge.membership.policy import (  # noqa: E402
    ACTION_DEGRADE,
    ACTION_FAIL,
    ACTION_FAILOVER,
    ACTION_NONE,
    ACTION_PARK,
    ACTION_SUBSTITUTE,
    RUN_CLASS_ADVERSARIAL,
    RUN_CLASS_LAST_AGENT,
    LossPolicy,
    accept_converged_verdict,
    completion_verdict,
    decide_loss,
)
from adverge.membership.store import (  # noqa: E402
    STATE_ACTIVE,
    STATE_DRAINING,
    STATE_QUARANTINED,
    STATE_WITHDRAWN,
    MembershipStore,
    load_withdrawals,
    note_frozen_ignored,
    save_withdrawal,
)

RESULTS: list[tuple[str, bool, str]] = []


def check(ident: str, condition, detail="") -> None:
    RESULTS.append((ident, bool(condition), str(detail)))
    if not condition:
        print("FAIL %s — %s" % (ident, detail))


class Clock:
    def __init__(self, now: float = 5000.0):
        self.now = now

    def __call__(self) -> float:
        return self.now


def make_task(tmp: Path, cells: list[tuple[str, str]]) -> tuple[Path, MembershipStore]:
    task_dir = tmp / "task"
    task_dir.mkdir(parents=True, exist_ok=True)
    store = MembershipStore(task_dir, "task", clock=Clock()).load()
    store.freeze([{"harness": h, "llm": l} for h, l in cells], revision=7)
    return task_dir, store


def draft(task_dir: Path, harness: str) -> str:
    path = task_dir / ("draft-%s.md" % harness)
    path.write_text("a real draft\n", encoding="utf-8")
    return str(path)


def run_boundary(store, circuit, policy, task_dir, drafts, outcomes, *,
                 failover=None, pool=None, spawn_route=None, spawn_sub=None,
                 substitutions_used=0):
    events: list[tuple[str, dict]] = []
    result = apply_round_boundary(
        store=store, circuit=circuit, policy=policy,
        drafts=drafts, outcomes=outcomes,
        phase="generate", round_num=2, stage_name="generate",
        failover_for=failover or (lambda harness: ()),
        substitute_pool=pool or (lambda: store.members()),
        spawn_on_route=spawn_route or (lambda member: True),
        spawn_substitute=spawn_sub or (lambda member: True),
        emit=lambda name, payload: events.append((name, payload)),
        substitutions_used=substitutions_used,
        task_dir=task_dir,
    )
    return result, events


def main() -> int:
    tmp = Path(tempfile.mkdtemp())
    policy = LossPolicy(on_degrade="ask", quorum_floor=2)

    # T-MATX-17 — a durable withdrawal seeds the run, with its reason.
    durable_path = tmp / "withdrawals.json"
    save_withdrawal("muse", "stopped using this CLI", path=durable_path)
    task_dir, store = make_task(tmp, [("hermes", "llm-a"), ("kimi", "llm-a"),
                                      ("muse", "llm-b")])
    durable = load_withdrawals(durable_path)
    check("T-MATX-17a", "muse" in durable, durable)
    task_dir2 = tmp / "task-durable"
    store2 = MembershipStore(task_dir2, "task-durable", clock=Clock()).load()
    store2.freeze([{"harness": "muse", "llm": "llm-b"}], withdrawals=durable)
    check("T-MATX-17b", store2.member("muse").state == STATE_WITHDRAWN,
          store2.member("muse").state)
    check("T-MATX-17c", store2.member("muse").cause in ("stopped using this CLI", "dispatch"),
          store2.member("muse").cause)
    check("T-MATX-17d", store2.member("muse").decided_by == "operator",
          store2.member("muse").decided_by)

    # T-MATX-18 — drain is graceful: draining now, withdrawn at the next boundary.
    drained = store.withdraw("muse", "operator_request", mode="drain")
    check("T-MATX-18a", drained.state == STATE_DRAINING, drained.state)
    check("T-MATX-18b", "muse" not in [m.harness for m in store.eligible()],
          "draining member still schedulable")
    circuit = ProviderCircuit(failure_threshold=3, clock=Clock())
    result, _ = run_boundary(store, circuit, policy, task_dir,
                             {h: draft(task_dir, h) for h in ("hermes", "kimi")}, {})
    check("T-MATX-18c", result.drained == ["muse"], result.drained)
    check("T-MATX-18d", store.member("muse").state == STATE_WITHDRAWN,
          store.member("muse").state)

    # T-MATX-19 — "now" removes immediately; the caller owns any in-flight process.
    task_b, store_b = make_task(tmp / "b", [("hermes", "llm-a"), ("kimi", "llm-a"),
                                            ("muse", "llm-a")])
    store_b.withdraw("muse", "operator_stop", mode="now")
    check("T-MATX-19a", store_b.member("muse").state == STATE_WITHDRAWN,
          store_b.member("muse").state)

    # T-MATX-20 — correlated outage: two harnesses on one dead LLM are one circuit.
    task_c, store_c = make_task(tmp / "c", [("hermes", "llm-a"), ("kimi", "llm-a"),
                                            ("dsh", "llm-a"), ("muse", "llm-b"),
                                            ("pi", "llm-c")])
    circuit_c = ProviderCircuit(failure_threshold=1, clock=Clock())
    drafts = {"hermes": draft(task_c, "hermes")}
    outcomes = {"kimi": {"returncode": 1, "stderr": "503 service unavailable"},
                "dsh": {"returncode": 1, "stderr": "429 too many requests"},
                "muse": {"returncode": 1, "stderr": "invalid api key"},
                "pi": {"returncode": 127, "stderr": "not found"}}
    result_c, events_c = run_boundary(store_c, circuit_c, policy, task_c, drafts, outcomes)
    opened = [row for row in circuit_c.snapshot() if row["state"] == "open"]
    llm_a_opens = [row for row in circuit_c.snapshot() if row["llm_id"] == "llm-a"]
    check("T-MATX-20a", len(opened) == 2, circuit_c.snapshot())
    check("T-MATX-20b", len(llm_a_opens) == 1 and llm_a_opens[0]["state"] == "open",
          llm_a_opens)
    check("T-MATX-20c", store_c.member("kimi").state == STATE_QUARANTINED
          and store_c.member("dsh").state == STATE_QUARANTINED,
          [store_c.member(h).state for h in ("kimi", "dsh")])
    check("T-MATX-20d", store_c.member("hermes").state == STATE_ACTIVE,
          "a member that produced a draft was quarantined")
    quarantined = [name for name, _ in events_c if name == "membership.quarantined"]
    check("T-MATX-20e", len(quarantined) == 3, len(quarantined))
    check("T-MATX-20f", result_c.codes.get("kimi") == "l_5xx_provider", result_c.codes)
    check("T-MATX-20g", result_c.axes.get("pi") == "harness", result_c.axes)

    # T-MATX-21 — failover keeps the harness id and spends one hop.
    task_d, store_d = make_task(tmp / "d", [("hermes", "llm-a"), ("kimi", "llm-a")])
    circuit_d = ProviderCircuit(failure_threshold=1, clock=Clock())
    spawned: list[str] = []
    result_d, _ = run_boundary(
        store_d, circuit_d, LossPolicy(on_degrade="continue", quorum_floor=2), task_d,
        {"hermes": draft(task_d, "hermes")},
        {"kimi": {"returncode": 1, "stderr": "429 rate limit"}},
        failover=lambda harness: ["llm-z"],
        spawn_route=lambda member: (spawned.append(member.harness), True)[1])
    check("T-MATX-21a", result_d.action == ACTION_FAILOVER, result_d.action)
    check("T-MATX-21b", spawned == ["kimi"], spawned)
    check("T-MATX-21c", store_d.member("kimi").llm == "llm-z", store_d.member("kimi").llm)
    check("T-MATX-21d", store_d.member("kimi").failovers == 1, store_d.member("kimi").failovers)
    check("T-MATX-21e", store_d.member("kimi").state == STATE_ACTIVE,
          store_d.member("kimi").state)

    # T-MATX-22 — a harness failure substitutes an unused active member.
    task_e, store_e = make_task(tmp / "e", [("hermes", "llm-a"), ("kimi", "llm-a"),
                                            ("muse", "llm-b")])
    circuit_e = ProviderCircuit(failure_threshold=3, clock=Clock())
    substituted: list[str] = []
    result_e, _ = run_boundary(
        store_e, circuit_e, LossPolicy(on_degrade="continue", quorum_floor=2), task_e,
        {"hermes": draft(task_e, "hermes")},
        {"kimi": {"returncode": 127, "stderr": "no such file"}},
        pool=lambda: store_e.members(),
        spawn_sub=lambda member: (substituted.append(member.harness), True)[1])
    check("T-MATX-22a", result_e.action == ACTION_SUBSTITUTE, result_e.action)
    check("T-MATX-22b", substituted == ["muse"], substituted)
    check("T-MATX-22c", store_e.member("kimi").state == "failed", store_e.member("kimi").state)
    check("T-MATX-22d", store_e.member("kimi").axis == "harness", store_e.member("kimi").axis)

    # T-MATX-23 — one survivor continues without a decision.
    task_f, store_f = make_task(tmp / "f", [("hermes", "llm-a"), ("kimi", "llm-a"),
                                            ("muse", "llm-b")])
    circuit_f = ProviderCircuit(failure_threshold=1, clock=Clock())
    result_f, events_f = run_boundary(
        store_f, circuit_f, LossPolicy(on_degrade="ask", quorum_floor=2), task_f,
        {"hermes": draft(task_f, "hermes")},
        {"kimi": {"returncode": 1, "stderr": "401 unauthorized"},
         "muse": {"returncode": 1, "stderr": "402 insufficient_quota"}})
    check("T-MATX-23a", result_f.action == ACTION_DEGRADE, result_f.action)
    check("T-MATX-23b", result_f.run_class == RUN_CLASS_LAST_AGENT, result_f.run_class)
    check("T-MATX-23c", not result_f.requires_decision, "one survivor asked for a decision")
    degraded = [name for name, _ in events_f if name == "health.run_degraded"]
    check("T-MATX-23d", len(degraded) == 1, degraded)

    # T-MATX-24 — no survivor parks, writes the hold, and asks once.
    task_g, store_g = make_task(tmp / "g", [("hermes", "llm-a"), ("kimi", "llm-a")])
    circuit_g = ProviderCircuit(failure_threshold=1, clock=Clock())
    result_g, events_g = run_boundary(
        store_g, circuit_g, LossPolicy(on_degrade="ask", quorum_floor=2), task_g, {},
        {"hermes": {"returncode": 1, "stderr": "401 unauthorized"},
         "kimi": {"returncode": 1, "stderr": "402 insufficient_quota"}})
    held = read_blocked(task_g)
    check("T-MATX-24a", result_g.action == ACTION_PARK, result_g.action)
    check("T-MATX-24b", result_g.requires_decision, "park did not require a decision")
    check("T-MATX-24c", held is not None and held["reason"] == "no_survivor",
          held and held.get("reason"))
    check("T-MATX-24d", held and held["resume_token"].startswith("task:"),
          held and held.get("resume_token"))
    ask = [name for name, _ in events_g if name == "health.requires_decision"]
    check("T-MATX-24e", len(ask) == 1, ask)

    # T-MATX-25 — resume is refused with nothing eligible, allowed after a restore.
    refused = resume_parked(task_g, store_g, LossPolicy(on_degrade="ask"))
    check("T-MATX-25a", not refused["resumed"], refused)
    check("T-MATX-25b", refused["reason"] == "no_eligible_member", refused["reason"])
    store_g.restore("hermes")
    allowed = resume_parked(task_g, store_g, LossPolicy(on_degrade="ask"))
    check("T-MATX-25c", allowed["resumed"], allowed)
    check("T-MATX-25d", read_blocked(task_g) is None, "hold record survived a resume")

    # T-MATX-26 — the policy matrix is total and ordered.
    matrix = [
        ("ask/below/second", LossPolicy(on_degrade="ask", quorum_floor=3), 2, ACTION_PARK),
        ("continue/below", LossPolicy(on_degrade="continue", quorum_floor=3), 2, ACTION_DEGRADE),
        ("fail/below", LossPolicy(on_degrade="fail", quorum_floor=3), 2, ACTION_FAIL),
        ("last-agent/allowed", LossPolicy(quorum_floor=3), 1, ACTION_DEGRADE),
        ("last-agent/denied", LossPolicy(quorum_floor=3, allow_last_agent_standing=False),
         1, ACTION_PARK),
        ("zero", LossPolicy(quorum_floor=1), 0, ACTION_PARK),
        ("at-floor", LossPolicy(quorum_floor=2, auto_continue_when="never"), 2, ACTION_NONE),
        ("never-below", LossPolicy(on_degrade="continue", quorum_floor=3), 2, ACTION_DEGRADE),
    ]
    for name, pol, present, expected in matrix:
        decision = decide_loss(llm_failures=[], harness_failures=[], present=present,
                               policy=pol)
        check("T-MATX-26:%s" % name, decision.action == expected,
              "%s -> %s" % (name, decision.action))
    two = decide_loss(llm_failures=[], harness_failures=[], present=2,
                      policy=LossPolicy(quorum_floor=3, on_degrade="continue"))
    check("T-MATX-26:class", two.run_class == RUN_CLASS_ADVERSARIAL, two.run_class)

    # T-MATX-27 — a one-survivor verdict is never convergence.
    quorum_one = {"effective_quorum": 1}
    quorum_two = {"effective_quorum": 2}
    check("T-MATX-27a", not accept_converged_verdict(True, quorum_one, RUN_CLASS_LAST_AGENT),
          "one-survivor convergence accepted")
    check("T-MATX-27b", accept_converged_verdict(True, quorum_two, RUN_CLASS_ADVERSARIAL),
          "genuine convergence refused")
    check("T-MATX-27c", completion_verdict(True, quorum_one, RUN_CLASS_LAST_AGENT)
          == "verification_only_pass", "wrong verdict label")
    check("T-MATX-27d", completion_verdict(True, quorum_two, RUN_CLASS_ADVERSARIAL)
          == "converged", "wrong verdict label")
    check("T-MATX-27e", completion_verdict(False, quorum_two, RUN_CLASS_ADVERSARIAL)
          == "verification_only_pass", "unconverged run claimed convergence")

    # T-MATX-28 — a frozen run records an ignored mutation instead of changing.
    record = note_frozen_ignored(task_f, {"op": "matrix.assign", "harness": "muse"})
    check("T-MATX-28a", record["event"] == "membership.frozen_ignored", record["event"])
    ledger = task_f / "ledger" / "agent_membership.jsonl"
    lines = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
    ignored = [line for line in lines if line["event"] == "membership.frozen_ignored"]
    check("T-MATX-28b", len(ignored) == 1, len(ignored))
    check("T-MATX-28c", ignored and ignored[0]["request"]["harness"] == "muse", ignored)
    view = runtime_view(store_f, circuit_f)
    check("T-MATX-28d", set(view) == {"hermes", "kimi", "muse"}, sorted(view))
    check("T-MATX-28e", view["hermes"]["circuit"] == "open", view["hermes"])

    failed = [r for r in RESULTS if not r[1]]
    print(json.dumps({"checks": len(RESULTS), "failed": len(failed), "ok": not failed},
                     indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
```

`test_routes.py`

```python
#!/usr/bin/env python3
"""T-MATX-29..33 — matrix, health and membership routes (PART 317 §317.10).

Run: python3 design/spec/audits/part317_refimpl/test_routes.py
Exits 0 only when every assertion passes.

The real `adverge/config.json` is never written: `cells.CONFIG_PATH` and the
config loader are pointed at a temporary file for the duration of the suite, and
both are restored afterwards. A route test that edited the repository's config
would pass on this machine and fail everywhere else.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

import adverge.config.loader as loader  # noqa: E402
import adverge.matrix.cells as cells  # noqa: E402
from gui.backend import main as backend  # noqa: E402
from gui.backend import membership_routes  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []


def check(ident: str, condition, detail="") -> None:
    RESULTS.append((ident, bool(condition), str(detail)))
    if not condition:
        print("FAIL %s — %s" % (ident, detail))


def payload(response) -> dict:
    status, body = response
    return (body or {}).get("payload") or {}


def main() -> int:
    tmp = Path(tempfile.mkdtemp())
    config_path = tmp / "config.json"
    config_path.write_text(json.dumps({"agent_matrix": {"cells": {}, "enabled": True},
                                       "agent_membership": {"loss_policy": {}},
                                       "untouched": {"keep": True}}), encoding="utf-8")
    original_path = cells.CONFIG_PATH
    original_loader = loader.load_global_config
    cells.CONFIG_PATH = config_path
    loader.load_global_config = lambda *a, **k: json.loads(
        config_path.read_text(encoding="utf-8"))
    try:
        # T-MATX-29 — every route is additive, exact, and parameter-free.
        registered = {(row["method"], row["path"]) for row in backend.registered()}
        for entry in membership_routes.ROUTES_EXTENSION.values():
            check("T-MATX-29:%s" % entry["path"],
                  (entry["method"], entry["path"]) in registered,
                  "route missing from the router")
        check("T-MATX-29:params", not any("{" in row["path"] for row in backend.registered()),
              "a path parameter was introduced")
        check("T-MATX-29:existing",
              ("GET", "/api/v3/part311/status") in registered,
              "a pre-existing route was displaced")

        # T-MATX-30 — the legacy answer is reported as legacy, not as "all off".
        status, body = backend.dispatch("POST", "/api/v3/agents/matrix", {})
        snapshot = payload((status, body))
        check("T-MATX-30a", status == 200, status)
        check("T-MATX-30b", snapshot.get("mode") == "legacy", snapshot.get("mode"))
        check("T-MATX-30c", snapshot["summary"]["eligible"] == 10,
              snapshot["summary"])

        # T-MATX-31 — assign makes the matrix authoritative and touches one key.
        status, body = backend.dispatch("POST", "/api/v3/agents/matrix/assign",
                                        {"harness": "hermes", "llm": "llm-a"})
        assigned = payload((status, body))
        check("T-MATX-31a", status == 200, (status, body))
        check("T-MATX-31b", assigned["mode"] == "authoritative", assigned.get("mode"))
        stored = json.loads(config_path.read_text(encoding="utf-8"))
        check("T-MATX-31c", stored["untouched"] == {"keep": True}, "another key was rewritten")
        check("T-MATX-31d", stored["agent_matrix"]["cells"]["hermes"]["llm"] == "llm-a",
              stored["agent_matrix"])
        check("T-MATX-31e", assigned["revision"] >= 1, assigned.get("revision"))

        status, body = backend.dispatch("POST", "/api/v3/agents/matrix", {})
        snapshot = payload((status, body))
        reasons = {row["harness"]: row["reason"] for row in snapshot["cells"]}
        check("T-MATX-31f", reasons.get("hermes") == "eligible", reasons)
        check("T-MATX-31g", reasons.get("kimi") == "not_configured", reasons)

        # T-MATX-32 — the four disabling gestures each produce their own reason.
        backend.dispatch("POST", "/api/v3/agents/matrix/unassign", {"harness": "hermes"})
        snapshot = payload(backend.dispatch("POST", "/api/v3/agents/matrix", {}))
        reasons = {row["harness"]: row["reason"] for row in snapshot["cells"]}
        check("T-MATX-32a", reasons.get("hermes") == "unassigned", reasons)

        backend.dispatch("POST", "/api/v3/agents/matrix/assign",
                         {"harness": "hermes", "llm": "llm-a"})
        backend.dispatch("POST", "/api/v3/agents/matrix/enable",
                         {"harness": "hermes", "enabled": False})
        snapshot = payload(backend.dispatch("POST", "/api/v3/agents/matrix", {}))
        reasons = {row["harness"]: row["reason"] for row in snapshot["cells"]}
        check("T-MATX-32b", reasons.get("hermes") == "cell_disabled", reasons)

        backend.dispatch("POST", "/api/v3/agents/matrix/enable",
                         {"harness": "hermes", "enabled": True})
        status, body = backend.dispatch("POST", "/api/v3/workflows/members",
                                        {"workflow": "quick", "harness": "hermes",
                                         "action": "add"})
        check("T-MATX-32c", status == 200, (status, body))
        snapshot = payload(backend.dispatch("POST", "/api/v3/agents/matrix",
                                            {"workflow": "quick"}))
        check("T-MATX-32d", snapshot.get("schedulable") == ["hermes"],
              snapshot.get("schedulable"))
        check("T-MATX-32d2", len(snapshot["cells"]) == 10, len(snapshot["cells"]))
        backend.dispatch("POST", "/api/v3/workflows/members",
                         {"workflow": "quick", "harness": "hermes", "action": "remove"})
        snapshot = payload(backend.dispatch("POST", "/api/v3/agents/matrix",
                                            {"workflow": "quick"}))
        by_harness = {row["harness"]: row["reason"] for row in snapshot["cells"]}
        check("T-MATX-32e", by_harness.get("hermes") == "draining", by_harness)
        check("T-MATX-32e2", snapshot.get("schedulable") == [], snapshot.get("schedulable"))

        # T-MATX-33 — health names both axes and a composite, and refusals are typed.
        health = payload(backend.dispatch("POST", "/api/v3/agents/health/axes", {}))
        check("T-MATX-33a", "health" in health and "score" in health["health"], health)
        check("T-MATX-33b", health["cells"][0]["layer"] in ("matrix", "workflow",
                                                            "runtime", "ok"),
              health["cells"][0])
        status, body = backend.dispatch("POST", "/api/v3/membership/state",
                                        {"task_id": "does-not-exist"})
        check("T-MATX-33c", status == 404, status)
        status, body = backend.dispatch("POST", "/api/v3/membership/decision",
                                        {"task_id": "does-not-exist", "action": "dance"})
        check("T-MATX-33d", status in (400, 404), status)
        status, body = backend.dispatch("POST", "/api/v3/agents/matrix/assign", {})
        check("T-MATX-33e", status == 400, status)
        refused = backend.dispatch("POST", "/api/v3/agents/matrix/add",
                                   {"harness": "not-a-harness"})
        check("T-MATX-33f", refused[0] == 400, refused)
    finally:
        cells.CONFIG_PATH = original_path
        loader.load_global_config = original_loader

    failed = [r for r in RESULTS if not r[1]]
    print(json.dumps({"checks": len(RESULTS), "failed": len(failed), "ok": not failed},
                     indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
```

`test_agents_region.js`

```javascript
/* T-MATX-34..37 — the AGENTS region and the matrix editor models (PART 317 §317.10).
 *
 * Run: node design/spec/audits/part317_refimpl/test_agents_region.js
 * Exits 0 only when every assertion passes. No DOM: both files export a pure
 * model and guard their mount, so requiring them here never touches `document`.
 */
"use strict";

var path = require("path");
var ROOT = path.resolve(__dirname, "../../../..");
var agents = require(path.join(ROOT, "gui/frontend/agents-region.js"));
var editor = require(path.join(ROOT, "gui/frontend/matrix-editor.js"));

var results = [];
function check(id, condition, detail) {
  results.push({ id: id, ok: Boolean(condition), detail: String(detail || "") });
  if (!condition) { console.log("FAIL " + id + " — " + detail); }
}

var snapshot = {
  mode: "authoritative",
  revision: 4,
  workflow: "default",
  summary: { configured: 3, eligible: 1, by_reason: { unassigned: 2, eligible: 1 } },
  cells: [
    { harness: "hermes", llm: "llm-a", eligible: true, expected: true,
      layer: "ok", reason: "eligible", runtime_state: "active", measured_at: 12 },
    { harness: "kimi", llm: "llm-a", eligible: false, expected: true,
      layer: "runtime", reason: "circuit_open", runtime_state: "quarantined" },
    { harness: "muse", llm: null, eligible: false, expected: false,
      layer: "matrix", reason: "unassigned" }
  ]
};

/* T-MATX-34 — the region model: six columns, a bounded purpose line, text states. */
var region = agents.regionModel(snapshot);
check("T-MATX-34a", region.columns.length === 6, region.columns);
check("T-MATX-34b", region.columns.join(",") === "MEMBER,HARNESS,LLM,STATE,AXIS,SINCE",
      region.columns);
check("T-MATX-34c", region.purpose.length <= 120, region.purpose.length);
check("T-MATX-34d", region.header.count === "1 of 3 present", region.header.count);
check("T-MATX-34e", region.header.worst && region.header.worst.state === "quarantined",
      region.header.worst);
check("T-MATX-34f", region.rows[1].glyph === "◍" && region.rows[1].state === "quarantined",
      region.rows[1]);
check("T-MATX-34g", region.rows[1].axis === "llm", region.rows[1].axis);
check("T-MATX-34h", region.rows[2].llm === "—", region.rows[2].llm);

var oneSurvivor = agents.regionModel({
  summary: { configured: 4, eligible: 1, run_class: "last_agent_standing" },
  cells: snapshot.cells
});
check("T-MATX-34i", oneSurvivor.purpose.text.indexOf("verified alone") >= 0,
      oneSurvivor.purpose.text);
check("T-MATX-34j", oneSurvivor.purpose.length <= 120, oneSurvivor.purpose.length);

/* T-MATX-35 — an unmeasured value is stated as unmeasured, never as zero. */
var unmeasured = agents.since(null);
check("T-MATX-35a", unmeasured.text === "—" && unmeasured.title === "Not measured",
      unmeasured);
check("T-MATX-35b", agents.since(90).text === "2m", agents.since(90).text);
check("T-MATX-35c", agents.since(7200).text === "2h", agents.since(7200).text);
var staleBadge = agents.badgeModel({ score: 0.5, state: "degraded", stale: true,
                                     counts: { alive: 2, configured: 4 } });
check("T-MATX-35d", staleBadge.warn && staleBadge.text.indexOf("stale") >= 0, staleBadge);
var freshBadge = agents.badgeModel({ score: 0.9, state: "nominal", stale: false,
                                     counts: { alive: 4, configured: 4 } });
check("T-MATX-35e", freshBadge.text === "agents 4/4", freshBadge.text);
check("T-MATX-35f", freshBadge.warn === false, freshBadge);
var none = agents.badgeModel({});
check("T-MATX-35g", none.text === "agents —" && none.warn === false, none);

/* T-MATX-36 — the decision wire is one shape, and abort is the only confirm. */
check("T-MATX-36a", agents.decisionBody("t1", "pause").task_id === "t1",
      agents.decisionBody("t1", "pause"));
check("T-MATX-36b", agents.decisionPlan("abort").confirm === true,
      agents.decisionPlan("abort"));
check("T-MATX-36c", agents.decisionPlan("continue").confirm === false,
      agents.decisionPlan("continue"));
check("T-MATX-36d", agents.decisionPlan("dance") === null, agents.decisionPlan("dance"));
check("T-MATX-36e", agents.decisionPlan("pause").hint.length <= 80,
      agents.decisionPlan("pause").hint);

/* T-MATX-37 — every editor gesture maps to exactly one endpoint and one body. */
var cases = [
  ["assign", { kind: "assign", harness: "kimi", llm: "llm-b" },
   "/api/v3/agents/matrix/assign", { harness: "kimi", llm: "llm-b" }],
  ["unassign", { kind: "unassign", harness: "kimi" },
   "/api/v3/agents/matrix/unassign", { harness: "kimi" }],
  ["disable", { kind: "disable", harness: "kimi" },
   "/api/v3/agents/matrix/enable", { harness: "kimi", enabled: false }],
  ["enable", { kind: "enable", harness: "kimi" },
   "/api/v3/agents/matrix/enable", { harness: "kimi", enabled: true }],
  ["add", { kind: "add", harness: "kimi" }, "/api/v3/agents/matrix/add",
   { harness: "kimi" }],
  ["remove", { kind: "remove", harness: "kimi" }, "/api/v3/agents/matrix/remove",
   { harness: "kimi" }],
  ["wf_add", { kind: "wf_add", harness: "kimi", workflow: "quick" },
   "/api/v3/workflows/members", { workflow: "quick", harness: "kimi", action: "add" }],
  ["wf_remove", { kind: "wf_remove", harness: "kimi", workflow: "quick" },
   "/api/v3/workflows/members",
   { workflow: "quick", harness: "kimi", action: "remove" }]
];
cases.forEach(function (row) {
  var plan = editor.plan(row[1]);
  check("T-MATX-37:" + row[0] + ":endpoint", plan && plan.endpoint === row[2],
        plan && plan.endpoint);
  check("T-MATX-37:" + row[0] + ":body",
        plan && JSON.stringify(plan.body) === JSON.stringify(row[3]),
        plan && plan.body);
  check("T-MATX-37:" + row[0] + ":hint", plan && plan.hint.length <= 80,
        plan && plan.hint);
});
check("T-MATX-37:assign-nollm", editor.plan({ kind: "assign", harness: "kimi" }) === null,
      "assign without an LLM produced a plan");
check("T-MATX-37:noharness", editor.plan({ kind: "add" }) === null,
      "add without a harness produced a plan");

var summary = editor.summary({ mode: "legacy", revision: 0, summary: {} });
check("T-MATX-37:legacy", summary.text.indexOf("Unconfigured") === 0, summary.text);
var authoritative = editor.summary({ mode: "authoritative", revision: 3,
  summary: { eligible: 1, configured: 3, by_reason: { unassigned: 2 } } });
check("T-MATX-37:authoritative", authoritative.text.indexOf("deliberately off") > 0,
      authoritative.text);
var rows = editor.rows(snapshot);
check("T-MATX-37:rows", rows.length === 3 && rows[0].layer === "ready", rows);
check("T-MATX-37:unassigned", rows[2].assigned === false
      && rows[2].reason === "No LLM assigned — not used", rows[2]);
check("T-MATX-37:offpath", editor.offPath(rows[2]).endpoint
      === "/api/v3/agents/matrix/unassign", editor.offPath(rows[2]));

var failed = results.filter(function (r) { return !r.ok; });
console.log(JSON.stringify({ checks: results.length, failed: failed.length,
                             ok: failed.length === 0 }, null, 2));
process.exit(failed.length === 0 ? 0 : 1);
```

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
