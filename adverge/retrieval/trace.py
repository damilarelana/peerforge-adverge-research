# adverge/retrieval/trace.py
import hashlib
import json
import threading
import time
from pathlib import Path


class TraceEmitter:
    def __init__(self, task_dir: Path):
        self.path = Path(task_dir) / "retrieval_trace.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def emit(self, run_id: str, round_num: int, adapter: str,
             query: str, verdict: str, latency_ms: int,
             cached: bool, n_bytes: int) -> None:
        record = {
            "ts": time.time(),
            "run_id": run_id,
            "round": round_num,
            "adapter": adapter,
            "query_hash": "sha256:" + hashlib.sha256(query.encode()).hexdigest()[:16],
            "verdict": verdict,
            "latency_ms": int(latency_ms),
            "cached": bool(cached),
            "bytes": int(n_bytes),
        }
        with self._lock:
            with self.path.open("a") as f:
                f.write(json.dumps(record) + "\n")
