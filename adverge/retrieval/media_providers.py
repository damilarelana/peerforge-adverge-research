# adverge/retrieval/media_providers.py
"""Media-provider qualification + async job framework (B7/B8).

No provider is called here. This module owns the decisions an adapter must not
invent for itself:

* which provider is allowed (free/local first; paid only with an explicit,
  recorded approval);
* whether its credential is present (never returning the value);
* the async job lifecycle submit → poll → download/expire/cancel;
* cost/quota gates and provider terms metadata.

A fake transport is used in tests; the real adapters live outside the core loop.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Mapping, Optional


class Tier(str, Enum):
    LOCAL = "local"
    FREE = "free"
    TRIAL = "trial"
    PAID = "paid"


@dataclass(frozen=True)
class Provider:
    id: str
    capabilities: tuple
    tier: Tier
    auth_env: str = ""
    endpoint: str = ""
    async_job: bool = False
    notes: str = ""


REGISTRY: Dict[str, Provider] = {
    "local_ffmpeg": Provider("local_ffmpeg", ("animation", "video"), Tier.LOCAL,
                             notes="deterministic frames encoded locally"),
    "local_manim": Provider("local_manim", ("animation", "mathematical"), Tier.LOCAL,
                            notes="Manim Community/ManimGL scene"),
    "local_html": Provider("local_html", ("html", "interactive"), Tier.LOCAL),
    "local_workbook": Provider("local_workbook", ("workbook", "chart"), Tier.LOCAL),
    "qwen_wan": Provider("qwen_wan", ("video", "image"), Tier.PAID,
                         auth_env="DASHSCOPE_API_KEY",
                         endpoint="https://ap-southeast-1.maas.qwencloudapi.com",
                         async_job=True),
    "kling": Provider("kling", ("video", "image"), Tier.PAID,
                      auth_env="KLING_API_KEY", endpoint="https://api.klingai.com",
                      async_job=True),
    "hailuo": Provider("hailuo", ("video",), Tier.PAID,
                       auth_env="HAILUO_API_KEY",
                       endpoint="https://api.minimax.io", async_job=True),
    "seedance": Provider("seedance", ("video",), Tier.PAID,
                         auth_env="SEEDANCE_API_KEY",
                         endpoint="https://ark.ap-southeast-1.byteplusapi.com",
                         async_job=True),
    "vidu": Provider("vidu", ("video",), Tier.PAID,
                     auth_env="VIDU_API_KEY", endpoint="https://api.vidu.com",
                     async_job=True),
}


def _media_config(config: Mapping[str, Any] | None) -> Mapping[str, Any]:
    media = (config or {}).get("media") if isinstance(config, Mapping) else None
    return media if isinstance(media, Mapping) else {}


def _approved(config: Mapping[str, Any] | None, provider_id: str,
              task_id: str = "") -> bool:
    media = _media_config(config)
    approvals = media.get("approved_providers") or []
    for row in approvals if isinstance(approvals, list) else []:
        if isinstance(row, Mapping):
            if str(row.get("provider") or "") == provider_id:
                if not task_id or str(row.get("task_id") or task_id) == task_id:
                    return True
        elif str(row) == provider_id:
            return True
    return False


def resolve(capability: str, config: Mapping[str, Any] | None = None,
            task_id: str = "") -> Dict[str, Any]:
    """Choose one provider, or return a typed refusal; never call it."""
    media = _media_config(config)
    free_only = bool(media.get("free_only", True))
    candidates = [p for p in REGISTRY.values() if capability in p.capabilities]
    if not candidates:
        return {"ok": False, "reason": "no_provider_for_capability",
                "capability": capability}
    local = [p for p in candidates if p.tier is Tier.LOCAL]
    if local:
        return {"ok": True, "provider": local[0].id, "tier": local[0].tier.value,
                "auth": "none", "reason": "local"}
    free = [p for p in candidates if p.tier is Tier.FREE]
    if free:
        p = free[0]
        key = bool(os.environ.get(p.auth_env)) if p.auth_env else True
        return {"ok": key, "provider": p.id, "tier": p.tier.value,
                "auth": "present" if key else "missing",
                "reason": "free" if key else "key_unset"}
    if free_only:
        return {"ok": False, "reason": "free_only_no_provider",
                "capability": capability}
    paid = [p for p in candidates if p.tier is Tier.PAID]
    for p in paid:
        if _approved(config, p.id, task_id):
            key = bool(os.environ.get(p.auth_env)) if p.auth_env else False
            return {"ok": key, "provider": p.id, "tier": p.tier.value,
                    "auth": "present" if key else "missing",
                    "reason": "approved" if key else "key_unset"}
    return {"ok": False, "reason": "no_approved_paid_provider",
            "capability": capability}


class JobState(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


@dataclass
class AsyncJob:
    id: str
    provider: str
    state: JobState = JobState.PENDING
    submitted_at: float = field(default_factory=time.time)
    deadline: float = 0.0
    result: Dict[str, Any] = field(default_factory=dict)
    error: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {"id": self.id, "provider": self.provider, "state": self.state.value,
                "submitted_at": self.submitted_at, "deadline": self.deadline,
                "result": dict(self.result), "error": self.error}


class AsyncMediaClient:
    """Provider-agnostic async state machine with an injectable transport.

    The transport exposes ``submit(request)``, ``poll(id)`` and
    ``download(id)``; tests use a fake. No secret is ever put in the job record.
    """

    def __init__(self, transport: Any, provider: str, ttl_seconds: int = 900):
        self.transport = transport
        self.provider = provider
        self.ttl_seconds = max(1, int(ttl_seconds))
        self.jobs: Dict[str, AsyncJob] = {}

    def submit(self, request: Mapping[str, Any]) -> AsyncJob:
        if not isinstance(request, Mapping) or not request.get("prompt"):
            raise ValueError("a media request needs a prompt")
        result = self.transport.submit(dict(request))
        job_id = str(result.get("id") or "")
        if not job_id:
            raise RuntimeError("transport returned no job id")
        job = AsyncJob(id=job_id, provider=self.provider,
                       deadline=time.time() + self.ttl_seconds)
        self.jobs[job_id] = job
        return job

    def poll(self, job_id: str, now: Optional[float] = None) -> AsyncJob:
        job = self.jobs.get(job_id)
        if job is None:
            raise KeyError(job_id)
        if job.state in (JobState.SUCCEEDED, JobState.FAILED, JobState.CANCELLED,
                         JobState.EXPIRED):
            return job
        now = time.time() if now is None else now
        if now > job.deadline:
            job.state = JobState.EXPIRED
            job.error = "deadline_exceeded"
            return job
        state = self.transport.poll(job_id)
        raw = str(state.get("state") or "pending")
        job.state = {
            "pending": JobState.PENDING,
            "running": JobState.RUNNING,
            "succeeded": JobState.SUCCEEDED,
            "failed": JobState.FAILED,
        }.get(raw, JobState.FAILED)
        if job.state is JobState.SUCCEEDED:
            job.result = dict(self.transport.download(job_id) or {})
        elif job.state is JobState.FAILED:
            job.error = str(state.get("error") or "provider_failed")[:300]
        return job

    def cancel(self, job_id: str) -> AsyncJob:
        job = self.jobs.get(job_id)
        if job is None:
            raise KeyError(job_id)
        if job.state not in (JobState.SUCCEEDED, JobState.FAILED, JobState.CANCELLED,
                             JobState.EXPIRED):
            try:
                self.transport.cancel(job_id)
            finally:
                job.state = JobState.CANCELLED
        return job


@dataclass
class Quota:
    limit: int
    used: int = 0
    period: str = ""

    def remaining(self) -> int:
        return max(0, int(self.limit) - int(self.used))


class UsageLedger:
    """Operator-configured quota/usage. No invented provider quotas.

    `media.quotas` maps provider id -> {limit, used, period}. Local providers are
    not quota-limited. The ledger is a policy check, not a billing system.
    """

    def __init__(self, config: Mapping[str, Any] | None = None):
        media = _media_config(config)
        raw = media.get("quotas") if isinstance(media, Mapping) else None
        self.quotas: Dict[str, Quota] = {}
        for provider, row in (raw or {}).items() if isinstance(raw, Mapping) else []:
            if not isinstance(row, Mapping):
                continue
            try:
                limit = int(row.get("limit") or 0)
                used = int(row.get("used") or 0)
            except (TypeError, ValueError):
                continue
            if limit > 0:
                self.quotas[str(provider)] = Quota(limit, max(0, used),
                                                   str(row.get("period") or ""))

    def status(self, provider_id: str) -> Dict[str, Any]:
        row = self.quotas.get(provider_id)
        if row is None:
            return {"limited": False, "remaining": None, "reason": ""}
        if row.remaining() <= 0:
            return {"limited": True, "remaining": 0, "reason": "quota_exhausted"}
        return {"limited": True, "remaining": row.remaining(), "reason": ""}

    def consume(self, provider_id: str, units: int = 1) -> bool:
        row = self.quotas.get(provider_id)
        if row is None:
            return True
        units = max(1, int(units))
        if row.remaining() < units:
            return False
        row.used += units
        return True


def resolve_with_quota(capability: str, config: Mapping[str, Any] | None = None,
                       task_id: str = "", ledger: Optional[UsageLedger] = None) -> Dict[str, Any]:
    """Resolve a provider and enforce the operator's quota before use."""
    result = resolve(capability, config, task_id)
    if not result.get("ok"):
        return result
    provider = str(result.get("provider") or "")
    ledger = ledger or UsageLedger(config)
    status = ledger.status(provider)
    if status["limited"] and status["remaining"] <= 0:
        return {**result, "ok": False, "reason": "quota_exhausted",
                "quota": status}
    return {**result, "quota": status}
