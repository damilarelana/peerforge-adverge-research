# adverge/decision/policy.py
"""Advisory decision policy with abstain, caching and no authority.

A model result never authorizes an action. Low confidence becomes `abstain`, not
a silent accept. The deterministic layer that called us still owns the decision.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .contract import DecisionResult, Question, TypedDecisionBackend


class DecisionCache:
    """Small TTL cache keyed by state bytes/text + questions + model id."""

    def __init__(self, ttl_seconds: float = 300.0, max_entries: int = 64):
        self.ttl = max(0.0, float(ttl_seconds))
        self.max_entries = max(1, int(max_entries))
        self._rows: Dict[str, tuple[float, List[DecisionResult]]] = {}
        self.hits = 0
        self.misses = 0

    def _key(self, state: Any, questions: Sequence[Question], model_id: str) -> str:
        if isinstance(state, (str, Path)):
            path = Path(state)
            if path.is_file():
                raw = hashlib.sha256(path.read_bytes()).hexdigest()
            else:
                raw = "text:" + hashlib.sha256(str(state).encode("utf-8")).hexdigest()
        else:
            raw = "state:" + hashlib.sha256(repr(state).encode("utf-8")).hexdigest()
        q = json.dumps([question.as_dict() for question in questions], sort_keys=True)
        return hashlib.sha256((raw + q + model_id).encode("utf-8")).hexdigest()

    def get(self, state: Any, questions: Sequence[Question],
            model_id: str) -> Optional[List[DecisionResult]]:
        key = self._key(state, questions, model_id)
        row = self._rows.get(key)
        if row is None or (self.ttl and time.time() - row[0] > self.ttl):
            self.misses += 1
            self._rows.pop(key, None)
            return None
        self.hits += 1
        return row[1]

    def put(self, state: Any, questions: Sequence[Question], model_id: str,
            results: List[DecisionResult]) -> None:
        if len(self._rows) >= self.max_entries:
            self._rows.pop(next(iter(self._rows)), None)
        self._rows[self._key(state, questions, model_id)] = (time.time(), results)


def evaluate(backend: TypedDecisionBackend, state: Any,
             questions: Sequence[Question], *, min_confidence: float = 0.75,
             cache: Optional[DecisionCache] = None,
             timeout: float = 10.0,
             allow_action: bool = False) -> Dict[str, Any]:
    """Ask a backend and apply abstain policy; never grants authority."""
    if not questions:
        return {"ok": False, "reason": "no_questions", "results": []}
    availability = backend.available()
    if not availability.get("ok"):
        return {"ok": False, "reason": availability.get("reason") or "unavailable",
                "backend": backend.name, "results": []}
    if allow_action:
        # Decision models are advisory by construction in this application.
        return {"ok": False, "reason": "model_cannot_authorize",
                "backend": backend.name, "results": []}
    model_id = getattr(backend, "model_id", "") or backend.name
    if cache is not None:
        hit = cache.get(state, questions, model_id)
        if hit is not None:
            return {"ok": True, "cached": True, "backend": backend.name,
                    "results": [result.__dict__.copy() for result in hit],
                    "cache": {"hits": cache.hits, "misses": cache.misses}}
    try:
        results = backend.ask(state, questions, timeout=timeout)
    except Exception as exc:  # noqa: BLE001 - a backend failure is a typed result
        return {"ok": False, "reason": "backend_error:" + type(exc).__name__,
                "backend": backend.name, "results": []}
    out = []
    for result in results:
        conf = result.confidence
        if conf is None:
            result.status = "abstain"
            result.reason = "no_calibrated_confidence"
        elif conf < float(min_confidence):
            result.status = "abstain"
            result.reason = "below_threshold %.2f < %.2f" % (conf, min_confidence)
        else:
            result.status = "decided"
            result.reason = ""
        result.advisory = True
        result.authorized_action = False
        out.append(result)
    if cache is not None:
        cache.put(state, questions, model_id, results)
    return {"ok": True, "cached": False, "backend": backend.name,
            "results": [result.__dict__.copy() for result in out],
            "cache": ({"hits": cache.hits, "misses": cache.misses}
                      if cache is not None else {})}
