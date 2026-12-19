# adverge/retrieval/cache.py
import threading
import time
from typing import Dict, List, Optional, Tuple

from .contract import SourceRecord


class PromptCache:
    """Per-run cache. Key: (adapter_id, normalised_query, max_results).
    Coalesces identical triples within one run so a duplicate DOI across three
    adapters causes one fetch, not three (CHK-1235)."""

    def __init__(self, ttl_seconds: int = 600):
        self._ttl = ttl_seconds
        self._data: Dict[Tuple[str, str, int], Tuple[float, List[SourceRecord]]] = {}
        self._inflight: Dict[Tuple[str, str, int], threading.Event] = {}
        self._lock = threading.Lock()

    @staticmethod
    def key(adapter_id: str, query: str, max_results: int) -> Tuple[str, str, int]:
        return (adapter_id, " ".join(query.lower().split()), int(max_results))

    def get(self, key) -> Optional[List[SourceRecord]]:
        with self._lock:
            entry = self._data.get(key)
            if not entry:
                return None
            ts, records = entry
            if time.monotonic() - ts > self._ttl:
                del self._data[key]
                return None
            return records

    def put(self, key, records: List[SourceRecord]) -> None:
        with self._lock:
            self._data[key] = (time.monotonic(), records)
            ev = self._inflight.pop(key, None)
        if ev:
            ev.set()

    def wait_or_none(self, key) -> Optional[List[SourceRecord]]:
        """If another thread is already fetching this key, wait; else None."""
        with self._lock:
            cached = self._data.get(key)
            if cached and time.monotonic() - cached[0] <= self._ttl:
                return cached[1]
            ev = self._inflight.get(key)
            if ev is None:
                self._inflight[key] = threading.Event()
                return None
        ev.wait(timeout=30)
        return self.get(key)
