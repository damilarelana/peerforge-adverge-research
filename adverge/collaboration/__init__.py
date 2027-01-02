"""Collaboration package: shared blackboard and consensus voting.

Absolute path:
    /opt/peerforge
"""

from adverge.collaboration.blackboard import LOG_CAP_DEFAULT, MAX_CONCURRENT_AGENTS, Blackboard
from adverge.collaboration.consensus import (
    STATUS_NO_VOTES,
    STATUS_PASSED,
    STATUS_QUORUM_UNMET,
    Consensus,
    Proposal,
)

__all__ = [
    "LOG_CAP_DEFAULT",
    "MAX_CONCURRENT_AGENTS",
    "STATUS_NO_VOTES",
    "STATUS_PASSED",
    "STATUS_QUORUM_UNMET",
    "Blackboard",
    "Consensus",
    "Proposal",
]
