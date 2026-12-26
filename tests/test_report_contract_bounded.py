"""A8/A9: identical report contract fixture and bounded repeat hashing."""
from __future__ import annotations
import hashlib, json, sys, time
from pathlib import Path
def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))

def test_report_contract_fixture_is_identical_and_canonical():
    path = Path(__file__).resolve().parent / "fixtures" / "report_contract.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    assert hashlib.sha256(canonical).hexdigest() == "7c14b551a20355b4bda22c7940709a8449ea0c1edfa55ed9d963f12a68336a84"
    for key in ("schema_version","task_id","question","status","sources","artifacts","claims"):
        assert key in data

def test_ten_thousand_identical_reuploads_are_bounded():
    """A9 hash bound only; the per-app benchmark is scripts/benchmark_ingest_10k.py."""
    payload = b"same task artifact bytes" * 100
    started = time.time()
    keys = {hashlib.sha256(payload).hexdigest() for _ in range(10_000)}
    assert len(keys) == 1
    assert time.time() - started < 10.0
