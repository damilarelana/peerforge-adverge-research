# adverge/decision/contract.py
"""Typed decision contract shared by fake and optional real backends."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Protocol, Sequence


@dataclass(frozen=True)
class Question:
    kind: str                 # yesno | choice | score | box
    question: str
    options: Sequence[str] = ()
    levels: Sequence[str] = ()

    def as_dict(self) -> Dict[str, Any]:
        return {"kind": self.kind, "question": self.question,
                "options": list(self.options), "levels": list(self.levels)}


@dataclass
class DecisionResult:
    question: str
    answer: Optional[str]
    probs: Dict[str, float]
    confidence: Optional[float]
    kind: str
    backend: str = ""
    model_id: str = ""
    revision: str = ""
    latency_ms: float = 0.0
    status: str = "decided"    # decided | abstain | unavailable | refused
    reason: str = ""
    advisory: bool = True
    authorized_action: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)


class TypedDecisionBackend(Protocol):
    name: str
    model_id: str
    revision: str

    def available(self) -> Dict[str, Any]: ...

    def ask(self, state: Any, questions: Sequence[Question],
            timeout: float = 10.0) -> List[DecisionResult]: ...
