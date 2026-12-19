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
    "h_no_command",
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
