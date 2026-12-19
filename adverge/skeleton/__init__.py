"""Deterministic skeleton structure layer (Part 364).

A skeleton is an operator-supplied YAML document naming modules, functions,
signatures, and contracts. This package validates it and measures a draft's
compliance. It never calls a model, never generates code, and never treats an
LLM as a judge: every answer is AST or schema work.
"""
from .parser import Skeleton, SkeletonError, parse
from .validator import validate
from .quality import score
from .compliance import check_draft
from .state_machine import Lifecycle, LifecycleError

__all__ = ["Skeleton", "SkeletonError", "parse", "validate", "score",
           "check_draft", "Lifecycle", "LifecycleError"]
