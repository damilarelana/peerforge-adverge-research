"""NVD feed fetcher with honest hash-chained tamper evidence.

Absolute path:
    /opt/peerforge

Downloads NVD data feeds over TLS using only the standard library
(``ssl``/``urllib``) with a caller-controlled timeout and a byte cap
(default 10 MiB). Oversize responses are rejected before caching.

NVD publishes no per-feed detached signatures consumed here, so this
module fabricates none. Tamper evidence is provided by hash chaining:
every successful download appends a JSONL record to a local chain file
containing the payload SHA-256 chained to the previous record hash.
:func:`verify_chain` recomputes the linkage and reports ``ok: False``
on any gap, rewrite, backfill, or corrupt line.

:func:`fetch` never raises for transport problems. It returns an
explicit status dict with ``status`` in ``{"ok", "cached", "failed"}``
plus a human-readable ``reason``. When offline and a cache file exists,
``fetch`` reports ``cached``; when offline with no cache it reports
``failed``.

Edge cases handled: unreachable host / DNS / TLS / timeout errors,
oversize payload cap, corrupt chain file, missing cache, and
unwritable cache or chain locations.

Hardware envelope: single-threaded, bounded in-memory buffering
(capped at ``max_bytes`` + 1), no agent spawning (0 agents). This
module never imports from ``adverge/core``.
"""

from __future__ import annotations

import datetime
import http.client
import hashlib
import json
import os
import ssl
import urllib.error
import urllib.request

DEFAULT_MAX_BYTES = 10 * 1024 * 1024
DEFAULT_TIMEOUT_SECONDS = 30
CHAIN_VERSION = 1


def _utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _record_hash(prev: str, digest: str, url: str) -> str:
    return _sha256_hex(("|".join([prev, digest, url])).encode("utf-8"))


def _read_chain_lines(chain_path: str) -> tuple[list[dict] | None, str | None]:
    try:
        with open(chain_path, "r", encoding="utf-8") as handle:
            raw_lines = handle.read().splitlines()
    except OSError as exc:
        return None, "cannot read chain file: %s" % exc
    records: list[dict] = []
    for lineno, line in enumerate(raw_lines, start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except (json.JSONDecodeError, ValueError) as exc:
            return None, "chain file corrupt at line %d: %s" % (lineno, exc)
        if not isinstance(record, dict):
            return None, "chain file corrupt at line %d: not an object" % lineno
        for key in ("seq", "ts", "url", "digest", "prev", "record_hash"):
            if key not in record:
                return None, "chain file corrupt at line %d: missing key %s" % (lineno, key)
        records.append(record)
    return records, None


def verify_chain(chain_path: str) -> dict:
    """Verify hash-chain linkage; fail-closed on any problem.

    Returns ``{"ok", "records", "error"}``. An absent chain file is
    reported as ``ok: False`` (nothing verified yet) rather than as a
    success. Any linkage break, sequence gap, or corrupt line yields
    ``ok: False`` with the offending record index named.
    """
    if not isinstance(chain_path, str) or not chain_path:
        return {"ok": False, "records": 0, "error": "chain path must be a non-empty string"}
    if not os.path.exists(chain_path):
        return {"ok": False, "records": 0, "error": "chain file does not exist: %s" % chain_path}
    records, error = _read_chain_lines(chain_path)
    if error is not None or records is None:
        return {"ok": False, "records": 0, "error": error}
    expected_prev = "GENESIS"
    for index, record in enumerate(records):
        if record.get("seq") != index + 1:
            return {"ok": False, "records": len(records), "error": "sequence gap at record %d" % (index + 1)}
        if record.get("prev") != expected_prev:
            return {"ok": False, "records": len(records), "error": "linkage break at record %d: prev mismatch" % (index + 1)}
        recomputed = _record_hash(str(record["prev"]), str(record["digest"]), str(record["url"]))
        if recomputed != record.get("record_hash"):
            return {"ok": False, "records": len(records), "error": "tamper detected at record %d: record hash mismatch" % (index + 1)}
        expected_prev = str(record["record_hash"])
    return {"ok": True, "records": len(records)}


def _append_chain(chain_path: str, url: str, digest: str) -> tuple[dict | None, str | None]:
    prev = "GENESIS"
    seq = 1
    if os.path.exists(chain_path):
        records, error = _read_chain_lines(chain_path)
        if error is not None or records is None:
            return None, error
        if records:
            prev = str(records[-1]["record_hash"])
            seq = len(records) + 1
    record = {
        "version": CHAIN_VERSION,
        "seq": seq,
        "ts": _utc_now(),
        "url": url,
        "digest": digest,
        "prev": prev,
        "record_hash": _record_hash(prev, digest, url),
    }
    try:
        parent = os.path.dirname(os.path.abspath(chain_path))
        os.makedirs(parent, exist_ok=True)
        with open(chain_path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
    except OSError as exc:
        return None, "cannot append chain file: %s" % exc
    return record, None


def _download(url: str, timeout: int, max_bytes: int) -> tuple[bytes | None, str | None]:
    context = ssl.create_default_context()
    request = urllib.request.Request(url, headers={"User-Agent": "adverge-nvd-client/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            chunks: list[bytes] = []
            total = 0
            while True:
                piece = response.read(65536)
                if not piece:
                    break
                total += len(piece)
                if total > max_bytes:
                    return None, "response exceeds cap of %d bytes" % max_bytes
                chunks.append(piece)
            return b"".join(chunks), None
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as exc:
        return None, "download failed: %s" % exc


def fetch(feed_url: str, cache_path: str, chain_path: str, timeout: int = DEFAULT_TIMEOUT_SECONDS, max_bytes: int = DEFAULT_MAX_BYTES) -> dict:
    """Fetch an NVD feed; return an explicit status dict (never raises).

    ``status`` is ``"ok"`` (fresh download cached + chained),
    ``"cached"`` (offline or oversize, usable cache returned), or
    ``"failed"`` (no data available). ``reason`` always explains the
    outcome. No signatures are verified or fabricated: integrity here
    means SHA-256 hash chaining of locally observed bytes only.
    """
    if not isinstance(feed_url, str) or not feed_url:
        return {"status": "failed", "reason": "feed_url must be a non-empty string", "cache_path": cache_path}
    if not isinstance(cache_path, str) or not cache_path:
        return {"status": "failed", "reason": "cache_path must be a non-empty string", "cache_path": cache_path}
    if not isinstance(chain_path, str) or not chain_path:
        return {"status": "failed", "reason": "chain_path must be a non-empty string", "cache_path": cache_path}
    if not isinstance(timeout, int) or timeout < 1:
        return {"status": "failed", "reason": "timeout must be a positive int", "cache_path": cache_path}
    if not isinstance(max_bytes, int) or max_bytes < 1:
        return {"status": "failed", "reason": "max_bytes must be a positive int", "cache_path": cache_path}
    payload, error = _download(feed_url, timeout, max_bytes)
    if error is not None or payload is None:
        reason_text = error if error is not None else "unknown download error"
        if "exceeds cap" in reason_text:
            if os.path.exists(cache_path):
                return {"status": "cached", "reason": "rejected oversize response; serving cache: %s" % reason_text, "cache_path": cache_path}
            return {"status": "failed", "reason": reason_text, "cache_path": cache_path}
        if os.path.exists(cache_path):
            return {"status": "cached", "reason": "offline or transport error; serving cache: %s" % reason_text, "cache_path": cache_path}
        return {"status": "failed", "reason": reason_text, "cache_path": cache_path}
    digest = _sha256_hex(payload)
    try:
        parent = os.path.dirname(os.path.abspath(cache_path))
        os.makedirs(parent, exist_ok=True)
        tmp_path = cache_path + ".tmp"
        with open(tmp_path, "wb") as handle:
            handle.write(payload)
        os.replace(tmp_path, cache_path)
    except OSError as exc:
        return {"status": "failed", "reason": "cannot write cache: %s" % exc, "cache_path": cache_path}
    record, chain_error = _append_chain(chain_path, feed_url, digest)
    if chain_error is not None or record is None:
        return {"status": "failed", "reason": chain_error, "cache_path": cache_path, "sha256": digest}
    return {"status": "ok", "reason": "downloaded %d bytes" % len(payload), "cache_path": cache_path, "sha256": digest, "chain_seq": record["seq"]}
