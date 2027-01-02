"""Inference-scaling package: local sharded execution pool.

Absolute path:
    /opt/peerforge

This module never imports from ``adverge/core``.
"""

from adverge.inference_scaling.distributed import (
    DEFAULT_MAX_RETRIES,
    DEFAULT_RETRY_BACKOFF_S,
    DEFAULT_TIMEOUT_S,
    MAX_WORKERS,
    VRAM_CAP_BYTES,
    ShardPool,
    Worker,
    memory_estimate,
)

__all__ = [
    "DEFAULT_MAX_RETRIES",
    "DEFAULT_RETRY_BACKOFF_S",
    "DEFAULT_TIMEOUT_S",
    "MAX_WORKERS",
    "VRAM_CAP_BYTES",
    "ShardPool",
    "Worker",
    "memory_estimate",
]
