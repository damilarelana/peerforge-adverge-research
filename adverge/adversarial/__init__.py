"""Portable adversarial code-review gate (contract, critics, moderator, CLI)."""
from __future__ import annotations

from .contract import (CONTRACT_SCHEMA, check_diff, contract_summary, identity_violations,
                       load_contract, parse_diff)
from .review import (LANES, REVIEW_SCHEMA, build_lane_prompt, parse_lane_result,
                     render_markdown, run_adversarial_review, topology_payload)

__all__ = [
    "CONTRACT_SCHEMA", "REVIEW_SCHEMA", "LANES",
    "check_diff", "contract_summary", "identity_violations", "load_contract",
    "parse_diff", "build_lane_prompt", "parse_lane_result", "render_markdown",
    "run_adversarial_review", "topology_payload",
]
