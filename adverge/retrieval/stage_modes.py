"""The research stage-mode registry (PART 401).

One place answers three questions the console, the request record, the loop and
the tests must agree on:

* which stages take an AC mode (``M``) and which are deterministic/external
  gates (``D``/``X``);
* which modes each stage can execute;
* how many model calls a mode's stage pattern makes in the worst case.

The registry is deliberately small. Research has two model-call-dependent
stages today: the synthesis panel and the entailment judge. Retrieval,
refutation, assessment, prompt optimisation, verification and reporting are
gates; they consume no AC mode and expose no control.

Stage overrides are omitted when the operator inherits the run mode. An absent
key is not the same as an empty string: the effective mode and its source are
recorded so the ledger can distinguish an override from an inherited default.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, Mapping, Optional, Tuple

from adverge.modes.aliases import normalize_mode
from adverge.modes.registry import PORTED_MODES

MODE_IDS: Tuple[str, ...] = tuple(PORTED_MODES)

#: The one owner of the per-mode stage call table. The plan projection, the
#: audit manifest and the UI preview all read this mapping, so a number cannot
#: be declared in one place and executed in another. ``mode-audit`` parses the
#: literal with ``ast`` instead of importing the application.
CALLS: Dict[str, Dict[str, int]] = {
    "synthesis": {
        "swarm_solo": 1,
        "swarm_relay": 3,
        "swarm_sidekick": 2,
        "swarm_convergence": 3,
        "swarm_verifier": 3,
        "swarm_sequential": 1,
        # AMS phased: explorers + team*rounds + synthesis + judge.
        "swarm_phased": 13,
        # Task-tree swarm: the direct runner owns its own calls; this is the
        # bounded synthesis-stage estimate the composer/ledger shows.
        "swarm_tasktree": 8,
    },
    "entailment_judge": {
        "swarm_solo": 1,
        "swarm_relay": 2,
        "swarm_sidekick": 2,
        "swarm_convergence": 3,
        "swarm_verifier": 3,
        "swarm_sequential": 1,
        # The phased run judges internally; a stage override contributes the
        # declared internal judge only, never a second nested structure.
        "swarm_phased": 1,
        "swarm_tasktree": 1,
    },
}

#: Worst-case synthesis calls per mode. The panel itself owns the roles; this
#: table is the count the UI and the budget reserve read.
SYNTHESIS_CALLS: Dict[str, int] = dict(CALLS["synthesis"])

#: Strict judge calls per mode. The judge panel is orthogonal redundancy: every
#: judge sees the same paragraph and its cited claims; the merged verdict keeps
#: prose only when the available judges agree it is entailed. A single judge
#: keeps the configured lenient second opinion; a multi-judge panel does not,
#: because the panel already supplies the independent review and doubling every
#: judge would multiply the budget without adding a distinct test.
JUDGE_CALLS: Dict[str, int] = dict(CALLS["entailment_judge"])


@dataclass(frozen=True)
class StageSpec:
    id: str
    label: str
    kind: str               # M | M* | D | X
    control: bool           # only M/M* stages may expose a mode select
    scope: str              # panel | utility | gate
    description: str
    calls: Mapping[str, int]

    def payload(self) -> Dict[str, Any]:
        row = asdict(self)
        row["calls"] = dict(self.calls)
        return row


STAGES: Tuple[StageSpec, ...] = (
    StageSpec("prompt", "Prompt", "D", False, "gate",
              "Question intake and deterministic framing.", {}),
    StageSpec("literature_review", "Literature review", "X", False, "gate",
              "Provider searches, fetches and the source shelf.", {}),
    StageSpec("refutation", "Adversarial refutation", "D", False, "gate",
              "Contradiction and retraction detection.", {}),
    StageSpec("assessment", "Evidence assessment", "D", False, "gate",
              "Claim extraction, citation binding and the token/number rule.", {}),
    StageSpec("prompt_optimization", "Prompt optimization", "D", False, "gate",
              "Deterministic query and prompt shaping.", {}),
    StageSpec("synthesis", "Synthesis", "M", True, "panel",
              "The selected mode's grounded synthesis panel.", SYNTHESIS_CALLS),
    StageSpec("entailment_judge", "Entailment judge", "M", True, "utility",
              "The grounding judge; the citation/number/support gate stays final.",
              JUDGE_CALLS),
    StageSpec("formalise", "Formalisation", "M*", False, "utility",
              "Bounded NL→Lean formalisation composer; Lean typechecking and the forbidden-token gate stay final.",
              {}),
    StageSpec("autosim", "AutoSim", "M*", False, "utility",
              "AutoSim program-discovery agent; resolved through the workflow harness binding.",
              {}),
    StageSpec("verification", "Verification", "D", False, "gate",
              "The deterministic grounding and citation checks.", {}),
    StageSpec("report", "Report", "D", False, "gate",
              "Markdown/table rendering from accepted claims.", {}),
)

_BY_ID: Dict[str, StageSpec] = {stage.id: stage for stage in STAGES}
M_STAGE_IDS: Tuple[str, ...] = tuple(stage.id for stage in STAGES if stage.control)
UTILITY_STAGE_IDS: Tuple[str, ...] = tuple(
    stage.id for stage in STAGES if stage.scope == "utility")
GATE_STAGE_IDS: Tuple[str, ...] = tuple(
    stage.id for stage in STAGES
    if not stage.control and stage.scope != "utility")


class StageModeError(ValueError):
    """A stage or mode that the registry does not accept."""

    def __init__(self, field: str, reason: str):
        super().__init__("%s: %s" % (field, reason))
        self.field = field
        self.reason = reason


def stage(stage_id: str) -> StageSpec:
    try:
        return _BY_ID[stage_id]
    except KeyError:
        raise StageModeError("stage", "unknown stage %r" % stage_id) from None


def _canonical_mode(mode: Any, field: str) -> str:
    if not isinstance(mode, str) or not mode.strip():
        raise StageModeError(field, "mode must be a non-empty string")
    canonical = str(normalize_mode(mode))
    if canonical not in MODE_IDS:
        raise StageModeError(field, "mode %r is not ported" % mode)
    return canonical


def normalize_stage_modes(value: Any) -> Dict[str, str]:
    """Validate ``stage_modes``: model stages only, canonical modes only."""
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise StageModeError("stage_modes", "expected an object")
    out: Dict[str, str] = {}
    for raw_key, raw_mode in value.items():
        if not isinstance(raw_key, str) or not raw_key.strip():
            raise StageModeError("stage_modes", "stage names must be non-empty strings")
        key = raw_key.strip()
        if key not in M_STAGE_IDS or key in UTILITY_STAGE_IDS:
            panel_stages = [stage_id for stage_id in M_STAGE_IDS
                            if stage_id not in UTILITY_STAGE_IDS]
            raise StageModeError(
                "stage_modes",
                "unknown or non-panel stage %r; panel stages: %s "
                "(utility stages use utility_modes)"
                % (key, ", ".join(panel_stages)))
        out[key] = _canonical_mode(raw_mode, "stage_modes." + key)
    return out


def normalize_utility_modes(value: Any) -> Dict[str, str]:
    """Validate ``utility_modes``: registered utility stages only."""
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise StageModeError("utility_modes", "expected an object")
    out: Dict[str, str] = {}
    for raw_key, raw_mode in value.items():
        if not isinstance(raw_key, str) or not raw_key.strip():
            raise StageModeError("utility_modes",
                                 "utility names must be non-empty strings")
        key = raw_key.strip()
        if key not in UTILITY_STAGE_IDS:
            raise StageModeError(
                "utility_modes",
                "unknown utility %r; registered: %s"
                % (key, ", ".join(UTILITY_STAGE_IDS)))
        out[key] = _canonical_mode(raw_mode, "utility_modes." + key)
    return out


def _override(value: Any, stage_id: str, field: str) -> Optional[str]:
    if not isinstance(value, Mapping):
        return None
    raw = value.get(stage_id)
    if raw is None:
        return None
    try:
        return _canonical_mode(raw, field + "." + stage_id)
    except StageModeError:
        # A hand-edited session record is not allowed to crash a run. The
        # fallback is recorded by `effective_mode` as `invalid_override`.
        return None


def _safe_global_mode(mode: Any) -> str:
    try:
        return _canonical_mode(mode, "mode")
    except StageModeError:
        return "swarm_solo"


def effective_mode(stage_id: str, global_mode: str,
                   stage_modes: Optional[Mapping[str, Any]] = None,
                   utility_modes: Optional[Mapping[str, Any]] = None,
                   utility_enabled: bool = True) -> Dict[str, Any]:
    """The stage's effective mode and where it came from.

    ``source`` is ``override``, ``global``, ``utility_off`` or
    ``invalid_override``. The invalid case falls back to the global mode; the
    source names the fallback instead of hiding it.
    """
    spec = stage(stage_id)
    if spec.scope == "utility" and not utility_enabled:
        return {"stage": stage_id, "mode": "swarm_solo", "source": "utility_off",
                "calls": 0, "control": False}
    override_map = utility_modes if spec.scope == "utility" else stage_modes
    field = "utility_modes" if spec.scope == "utility" else "stage_modes"
    raw = (override_map or {}).get(stage_id) if isinstance(override_map, Mapping) else None
    global_mode = _safe_global_mode(global_mode)
    if raw is not None:
        try:
            override = _canonical_mode(raw, field + "." + stage_id)
        except StageModeError:
            return {"stage": stage_id, "mode": global_mode,
                    "source": "invalid_override", "calls": calls_for(stage_id, global_mode),
                    "control": spec.control}
        return {"stage": stage_id, "mode": override, "source": "override",
                "calls": calls_for(stage_id, override), "control": spec.control}
    return {"stage": stage_id, "mode": global_mode, "source": "global",
            "calls": calls_for(stage_id, global_mode), "control": spec.control}


def calls_for(stage_id: str, mode: str) -> int:
    spec = stage(stage_id)
    if not spec.control and spec.scope != "utility":
        return 0
    canonical = _safe_global_mode(mode)
    return int(spec.calls.get(canonical, 1))


def judge_second_opinion_calls(stage_mode: str, enabled: bool = True) -> int:
    """Worst-case extra calls the configured lenient second opinion may add."""
    return 1 if enabled and _safe_global_mode(stage_mode) == "swarm_solo" else 0


def judge_worst_calls(stage_mode: str, second_opinion: bool = True) -> int:
    return calls_for("entailment_judge", stage_mode) + judge_second_opinion_calls(
        stage_mode, second_opinion)


def pipeline_worst_calls(synthesis_mode: str, judge_mode: str,
                         judge_enabled: bool = True,
                         second_opinion: bool = True) -> int:
    """Worst-case model calls for one synthesis run, judges included.

    Each synthesis candidate runs the judge stage. The judge is not a panel in
    the synthesis sense; it is one merged gate per candidate. When the judge is
    disabled by configuration it contributes zero.
    """
    synthesis_calls = calls_for("synthesis", synthesis_mode)
    if not judge_enabled:
        return synthesis_calls
    return synthesis_calls * (1 + judge_worst_calls(judge_mode, second_opinion))


def stage_catalog(global_mode: str,
                  stage_modes: Optional[Mapping[str, Any]] = None,
                  utility_modes: Optional[Mapping[str, Any]] = None,
                  utility_enabled: bool = False) -> list:
    """Every stage with its class, control, effective mode and call estimate."""
    rows = []
    for spec in STAGES:
        effective = effective_mode(spec.id, global_mode, stage_modes,
                                   utility_modes, utility_enabled)
        row = spec.payload()
        row.update({
            "effective_mode": effective["mode"],
            "mode_source": effective["source"],
            "estimated_calls": effective["calls"],
            "enabled": (spec.scope != "utility" or bool(utility_enabled)),
        })
        rows.append(row)
    return rows
