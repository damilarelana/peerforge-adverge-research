"""Portability guards shared by every Adverge subsystem.

Absolute path:
    /opt/peerforge

Covers three recurring edge cases:

* 32-bit interpreters cannot address large memory maps, so
  :func:`mmap_size_guard` clamps requests and says so explicitly;
* token normalisation (:func:`normalize_token`) applies Unicode NFKC
  plus lowercase only, and passes non-English text through unchanged
  (no stemming or language-specific folding is claimed or performed);
* :func:`safe_read` reads text files with an explicit byte cap and
  reports whether truncation occurred.

This module is self-contained and imports only the Python standard library.
"""

from __future__ import annotations

import os
import sys
import unicodedata

DEFAULT_CAP_32BIT_BYTES = 1 << 30
DEFAULT_MAX_READ_BYTES = 200 * 1024


def is_32bit() -> bool:
    """Return True when the interpreter address space is 32-bit.

    Uses ``sys.maxsize``: values at or below 2**31 - 1 indicate a
    32-bit build. No platform string sniffing is involved.
    """
    return sys.maxsize <= (2**31 - 1)


def mmap_size_guard(requested: int, cap_32bit: int = DEFAULT_CAP_32BIT_BYTES) -> dict:
    """Clamp a requested mapping size on 32-bit interpreters.

    Returns ``{"size": int, "clamped": bool, "note": str}``. On 64-bit
    the request passes through with ``clamped`` False and a note saying
    no clamp was applied. On 32-bit, requests above ``cap_32bit`` are
    reduced to the cap with ``clamped`` True and a note recording the
    original value. Non-positive or non-integer requests raise.
    """
    if isinstance(requested, bool):
        raise TypeError("requested must be an integer byte count, got bool")
    if not isinstance(requested, int):
        raise TypeError("requested must be an integer byte count")
    if isinstance(cap_32bit, bool):
        raise TypeError("cap_32bit must be an integer byte count, got bool")
    if not isinstance(cap_32bit, int):
        raise TypeError("cap_32bit must be an integer byte count")
    if requested <= 0:
        raise ValueError("requested must be a positive byte count")
    if cap_32bit <= 0:
        raise ValueError("cap_32bit must be a positive byte count")
    if is_32bit() and requested > cap_32bit:
        return {
            "size": cap_32bit,
            "clamped": True,
            "note": "32-bit interpreter: clamped %d bytes to %d-byte cap" % (requested, cap_32bit),
        }
    return {
        "size": requested,
        "clamped": False,
        "note": "no clamp applied; request fits this interpreter",
    }


def normalize_token(text: str) -> str:
    """Normalise a token with Unicode NFKC plus lowercase.

    Non-English input is passed through the same two steps unchanged in
    structure: no stemming, no stop-word removal and no transliteration
    are performed. Non-string input raises :class:`TypeError`.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    return unicodedata.normalize("NFKC", text).lower()


def safe_read(path: str, max_bytes: int = DEFAULT_MAX_READ_BYTES) -> dict:
    """Read a text file with a byte cap; report truncation explicitly.

    Returns ``{"content": str, "truncated": bool, "bytes_read": int,
    "path": str}``. At most ``max_bytes + 1`` bytes are pulled from disk
    so truncation is detected without loading huge files. Decoding uses
    UTF-8 with replacement for invalid sequences. Missing paths raise
    :class:`FileNotFoundError`; directories raise :class:`ValueError`;
    non-positive caps raise :class:`ValueError`.
    """
    if not isinstance(path, str) or not path:
        raise ValueError("path must be a non-empty string")
    if isinstance(max_bytes, bool):
        raise TypeError("max_bytes must be an integer byte count, got bool")
    if not isinstance(max_bytes, int):
        raise TypeError("max_bytes must be an integer byte count")
    if max_bytes <= 0:
        raise ValueError("max_bytes must be a positive byte count")
    if not os.path.exists(path):
        raise FileNotFoundError("no such file: %s" % path)
    if os.path.isdir(path):
        raise ValueError("path is a directory, not a file: %s" % path)
    with open(path, "rb") as handle:
        raw = handle.read(max_bytes + 1)
    truncated = len(raw) > max_bytes
    bounded = raw[:max_bytes]
    return {
        "content": bounded.decode("utf-8", errors="replace"),
        "truncated": truncated,
        "bytes_read": len(bounded),
        "path": path,
    }
