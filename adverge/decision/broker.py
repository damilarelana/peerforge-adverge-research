# adverge/decision/broker.py
"""Cross-process serialization for a shared local GPU decision engine (Q20).

The five apps share one card. Ollama already serializes its own queue, but the
decision layer must also avoid piling requests from five processes while a
vision model is resident. This broker takes one OS file lock per decision call,
records queue wait, and delegates to the PART 452 policy. It adds no engine.
"""
from __future__ import annotations

import os
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, Optional, Sequence

from .contract import Question, TypedDecisionBackend
from .policy import DecisionCache, evaluate

DEFAULT_LOCK = Path(tempfile.gettempdir()) / "peerforge-inference.lock"


class InferenceBroker:
    def __init__(self, lock_path: Optional[Path | str] = None,
                 cache: Optional[DecisionCache] = None,
                 timeout: float = 120.0):
        self.lock_path = Path(lock_path or os.environ.get(
            "PEERFORGE_INFERENCE_LOCK", DEFAULT_LOCK))
        self.cache = cache
        self.timeout = float(timeout)

    @contextmanager
    def lease(self, timeout: Optional[float] = None) -> Iterator[None]:
        import fcntl
        deadline = time.time() + float(timeout if timeout is not None else self.timeout)
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        handle = open(self.lock_path, "a+")
        try:
            while True:
                try:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.time() >= deadline:
                        raise TimeoutError("inference_broker_lock_timeout")
                    time.sleep(0.01)
            yield
        finally:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            finally:
                handle.close()

    def run(self, backend: TypedDecisionBackend, state: Any,
            questions: Sequence[Question], *, min_confidence: float = 0.75,
            timeout: float = 120.0) -> Dict[str, Any]:
        started = time.time()
        try:
            with self.lease(timeout):
                waited = time.time() - started
                result = evaluate(backend, state, questions,
                                  min_confidence=min_confidence,
                                  cache=self.cache, timeout=timeout)
        except TimeoutError as exc:
            return {"ok": False, "reason": str(exc), "backend": backend.name,
                    "results": [], "queue_wait_seconds": round(time.time() - started, 3)}
        result.update({"broker": "shared_file_lock",
                       "lock_path": str(self.lock_path),
                       "queue_wait_seconds": round(waited, 3),
                       "total_seconds": round(time.time() - started, 3)})
        return result
