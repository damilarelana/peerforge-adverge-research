"""B7/B8: free-only provider qualification and async job lifecycle."""
from __future__ import annotations

import sys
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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.retrieval import media_providers as mp


class FakeTransport:
    def __init__(self):
        self.calls = []
        self.state = "pending"

    def submit(self, request):
        self.calls.append(("submit", request))
        return {"id": "job-1"}

    def poll(self, job_id):
        self.calls.append(("poll", job_id))
        return {"state": self.state}

    def download(self, job_id):
        self.calls.append(("download", job_id))
        return {"path": "/tmp/result.mp4", "sha256": "a" * 64}

    def cancel(self, job_id):
        self.calls.append(("cancel", job_id))


def test_local_generation_needs_no_key_and_paid_is_refused_by_default():
    assert mp.resolve("animation", {"media": {"free_only": True}})["provider"] == "local_ffmpeg"
    refused = mp.resolve("image", {"media": {"free_only": True}})
    assert refused["ok"] is False and refused["reason"] == "free_only_no_provider"


def test_paid_requires_explicit_approval_and_key(monkeypatch):
    cfg = {"media": {"free_only": False, "approved_providers": [
        {"provider": "qwen_wan", "task_id": "t1"}]}}
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    assert mp.resolve("image", cfg, "t1")["reason"] == "key_unset"
    monkeypatch.setenv("DASHSCOPE_API_KEY", "test-only")
    result = mp.resolve("image", cfg, "t1")
    assert result["ok"] is True and result["provider"] == "qwen_wan"


def test_async_job_submits_polls_downloads_and_never_leaks_a_key():
    transport = FakeTransport()
    client = mp.AsyncMediaClient(transport, "qwen_wan")
    job = client.submit({"prompt": "a scene"})
    assert job.state == mp.JobState.PENDING
    transport.state = "running"
    assert client.poll("job-1").state == mp.JobState.RUNNING
    transport.state = "succeeded"
    job = client.poll("job-1")
    assert job.state == mp.JobState.SUCCEEDED
    assert job.result["sha256"] == "a" * 64
    assert "DASHSCOPE_API_KEY" not in str(job.as_dict())


def test_a_job_expires_and_can_be_cancelled():
    transport = FakeTransport()
    client = mp.AsyncMediaClient(transport, "qwen_wan", ttl_seconds=10)
    client.submit({"prompt": "a scene"})
    assert client.poll("job-1", now=time_now() + 11).state == mp.JobState.EXPIRED
    client2 = mp.AsyncMediaClient(FakeTransport(), "qwen_wan", ttl_seconds=100)
    client2.submit({"prompt": "a scene"})
    assert client2.cancel("job-1").state == mp.JobState.CANCELLED


def time_now():
    import time
    return time.time()
