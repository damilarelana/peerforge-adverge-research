# adverge/decision/__init__.py
"""Optional typed-decision contract for perceptual artifact QA.

This package is deliberately backend-neutral: Glance is one optional backend,
not a dependency. Nothing here imports or downloads model weights at import time.
"""
from .contract import DecisionResult, Question, TypedDecisionBackend
from .policy import DecisionCache, evaluate
from .artifact_qa import artifact_questions, review_artifact

__all__ = ["DecisionResult", "Question", "TypedDecisionBackend",
           "DecisionCache", "evaluate", "artifact_questions", "review_artifact"]
