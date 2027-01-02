"""Adverge shared platform utilities package.

Absolute path:
    /opt/peerforge
"""

from adverge.utils.platform_guards import (
    DEFAULT_CAP_32BIT_BYTES,
    DEFAULT_MAX_READ_BYTES,
    is_32bit,
    mmap_size_guard,
    normalize_token,
    safe_read,
)

__all__ = [
    "DEFAULT_CAP_32BIT_BYTES",
    "DEFAULT_MAX_READ_BYTES",
    "is_32bit",
    "mmap_size_guard",
    "normalize_token",
    "safe_read",
]
