"""Proposal cards and deterministic quorum voting.

Absolute path:
    /opt/peerforge

Agents create proposal cards, cast one vote each, and resolve outcomes
through :meth:`Consensus.tally`. Ties break deterministically in favour
of the lowest option id. Double votes are rejected, empty ballots yield
a ``no-votes`` status, and ballots below quorum yield
``quorum-unmet``.

Hardware envelope: at most ``MAX_CONCURRENT_AGENTS`` (4) distinct
voters per proposal and quorum values above 4 are rejected.

This module is self-contained and imports only the Python standard library.
"""

from __future__ import annotations

import copy
import time

MAX_CONCURRENT_AGENTS = 4

STATUS_NO_VOTES = "no-votes"
STATUS_QUORUM_UNMET = "quorum-unmet"
STATUS_PASSED = "passed"


def _check_id(value: str, label: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError("%s must be a non-empty string" % label)
    return value


class Proposal:
    """A single proposal card with its ballot box."""

    def __init__(self, proposal_id: str, title: str, description: str = "", options=None, author: str = "system") -> None:
        _check_id(proposal_id, "proposal_id")
        if not isinstance(title, str) or not title:
            raise ValueError("title must be a non-empty string")
        if options is None:
            resolved = ["accept", "reject"]
        else:
            try:
                resolved = list(options)
            except TypeError as exc:
                raise ValueError("options must be a sequence of non-empty strings") from exc
            if len(resolved) < 2:
                raise ValueError("options must contain at least two choices")
            for option in resolved:
                if not isinstance(option, str) or not option:
                    raise ValueError("options must be non-empty strings")
            if len(set(resolved)) != len(resolved):
                raise ValueError("options must be unique")
        if not isinstance(author, str) or not author:
            raise ValueError("author must be a non-empty string")
        self.id = proposal_id
        self.title = title
        self.description = description if isinstance(description, str) else ""
        self.options = list(resolved)
        self.author = author
        self.created_ts = time.time()
        self.votes: dict[str, dict] = {}

    def to_dict(self) -> dict:
        """Return the proposal including a copy of all votes."""
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "options": list(self.options),
            "author": self.author,
            "created_ts": self.created_ts,
            "votes": copy.deepcopy(self.votes),
        }


class Consensus:
    """Registry of proposals with one-vote-per-agent enforcement."""

    def __init__(self, max_voters: int = MAX_CONCURRENT_AGENTS) -> None:
        if not isinstance(max_voters, int) or max_voters < 1:
            raise ValueError("max_voters must be a positive int")
        if max_voters > MAX_CONCURRENT_AGENTS:
            raise ValueError("max_voters must not exceed MAX_CONCURRENT_AGENTS (%d)" % MAX_CONCURRENT_AGENTS)
        self._max_voters = int(max_voters)
        self._proposals: dict[str, Proposal] = {}

    def propose(self, proposal_id: str, title: str, description: str = "", options=None, author: str = "system") -> dict:
        """Create a proposal idempotently; same id returns the existing card."""
        _check_id(proposal_id, "proposal_id")
        existing = self._proposals.get(proposal_id)
        if existing is not None:
            return existing.to_dict()
        proposal = Proposal(
            proposal_id=proposal_id,
            title=title,
            description=description,
            options=options,
            author=author,
        )
        self._proposals[proposal_id] = proposal
        return proposal.to_dict()

    def get(self, proposal_id: str) -> dict | None:
        """Return a copy of a proposal card, or None when unknown."""
        _check_id(proposal_id, "proposal_id")
        proposal = self._proposals.get(proposal_id)
        if proposal is None:
            return None
        return proposal.to_dict()

    def list_proposals(self) -> list[dict]:
        """Return all proposal cards in deterministic (id-sorted) order."""
        return [self._proposals[key].to_dict() for key in sorted(self._proposals.keys())]

    def retract(self, proposal_id: str) -> bool:
        """Remove a proposal and its ballots; True when one was removed."""
        _check_id(proposal_id, "proposal_id")
        if proposal_id in self._proposals:
            del self._proposals[proposal_id]
            return True
        return False

    def vote(self, proposal_id: str, agent_id: str, choice: str) -> dict:
        """Cast a vote; double votes and invalid choices are rejected.

        Returns ``{"accepted": bool, "reason": str}`` and never raises
        for ballot-level problems (unknown proposal, double vote,
        invalid choice, voter-cap overflow). Raises ``ValueError`` only
        for malformed (empty/non-string) identifiers.
        """
        _check_id(proposal_id, "proposal_id")
        _check_id(agent_id, "agent_id")
        if not isinstance(choice, str) or not choice:
            return {"accepted": False, "reason": "invalid-choice"}
        proposal = self._proposals.get(proposal_id)
        if proposal is None:
            return {"accepted": False, "reason": "unknown-proposal"}
        if choice not in proposal.options:
            return {"accepted": False, "reason": "invalid-choice"}
        if agent_id in proposal.votes:
            return {"accepted": False, "reason": "double-vote"}
        if len(proposal.votes) >= self._max_voters:
            return {"accepted": False, "reason": "voter-cap-reached"}
        proposal.votes[agent_id] = {"choice": choice, "ts": time.time()}
        return {"accepted": True, "reason": "recorded"}

    def unvote(self, proposal_id: str, agent_id: str) -> bool:
        """Withdraw an agent's vote; True when a vote was removed."""
        _check_id(proposal_id, "proposal_id")
        _check_id(agent_id, "agent_id")
        proposal = self._proposals.get(proposal_id)
        if proposal is None:
            return False
        if agent_id in proposal.votes:
            del proposal.votes[agent_id]
            return True
        return False

    def tally(self, proposal_id: str, quorum: int = 1) -> dict:
        """Resolve a proposal; deterministic lowest-id tiebreak.

        ``quorum`` is the minimum number of votes required (capped at
        ``MAX_CONCURRENT_AGENTS``; larger values raise ``ValueError``).
        Zero ballots yield ``no-votes``; below-quorum ballots yield
        ``quorum-unmet``; otherwise ``passed`` with the winning option
        (ties favour the lowest option id string).
        """
        _check_id(proposal_id, "proposal_id")
        try:
            required = int(quorum)
        except (TypeError, ValueError) as exc:
            raise ValueError("quorum must be an int >= 1") from exc
        if required < 1:
            raise ValueError("quorum must be >= 1")
        if required > MAX_CONCURRENT_AGENTS:
            raise ValueError("quorum must not exceed MAX_CONCURRENT_AGENTS (%d)" % MAX_CONCURRENT_AGENTS)
        proposal = self._proposals.get(proposal_id)
        if proposal is None:
            raise KeyError("unknown proposal: %s" % proposal_id)
        counts: dict[str, int] = {option: 0 for option in proposal.options}
        for ballot in proposal.votes.values():
            choice = ballot.get("choice")
            if choice in counts:
                counts[choice] += 1
        total = sum(counts.values())
        if total == 0:
            return {
                "proposal_id": proposal_id,
                "status": STATUS_NO_VOTES,
                "winner": None,
                "counts": dict(counts),
                "total": 0,
                "quorum": required,
            }
        if total < required:
            ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
            return {
                "proposal_id": proposal_id,
                "status": STATUS_QUORUM_UNMET,
                "winner": None,
                "leader": ranked[0][0],
                "counts": dict(counts),
                "total": total,
                "quorum": required,
            }
        ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
        return {
            "proposal_id": proposal_id,
            "status": STATUS_PASSED,
            "winner": ranked[0][0],
            "counts": dict(counts),
            "total": total,
            "quorum": required,
        }

    def clear(self) -> None:
        """Remove all proposals and ballots (keeps configuration)."""
        self._proposals.clear()
