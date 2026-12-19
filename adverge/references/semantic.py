"""Cross-host semantic candidates from a local embedding model.

The embedding is a *candidate* signal, never identity: two pages on different
sites above a cosine threshold are reported for review, and no retention policy
may drop them. A missing model is a typed `unavailable`, never a fabricated
vector.
"""
from __future__ import annotations

import hashlib
import json
import math
import urllib.request
from typing import Any, Callable, Dict, List, Mapping, Sequence

DEFAULT_MODEL = "nomic-embed-text"
DEFAULT_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_THRESHOLD = 0.82
MAX_TEXT = 12000
_CACHE: Dict[tuple, List[float]] = {}


def embed_text(text: str, *, model: str = DEFAULT_MODEL,
               base_url: str = DEFAULT_BASE_URL,
               timeout: float = 30.0) -> Dict[str, Any]:
    value = str(text or "")[:MAX_TEXT]
    if not value.strip():
        return {"ok": False, "unavailable": True, "reason": "empty_text"}
    key = (model, hashlib.sha256(value.encode("utf-8")).hexdigest())
    if key in _CACHE:
        return {"ok": True, "vector": list(_CACHE[key]), "model": model}
    body = json.dumps({"model": model, "prompt": value}).encode("utf-8")
    request = urllib.request.Request(
        base_url.rstrip("/") + "/api/embeddings", data=body,
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 - a missing model is unavailable
        return {"ok": False, "unavailable": True,
                "reason": "embedding_unavailable: " + type(exc).__name__}
    vector = payload.get("embedding") if isinstance(payload, dict) else None
    if not isinstance(vector, list) or not vector:
        return {"ok": False, "unavailable": True, "reason": "no_embedding"}
    try:
        clean = [float(item) for item in vector]
    except (TypeError, ValueError):
        return {"ok": False, "unavailable": True, "reason": "bad_embedding"}
    _CACHE[key] = clean
    return {"ok": True, "vector": clean, "model": model}


def cosine(left: Sequence[float], right: Sequence[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if not left_norm or not right_norm:
        return 0.0
    return max(-1.0, min(1.0, dot / (left_norm * right_norm)))


def candidates(items: Sequence[Mapping[str, Any]], *,
               embed: Callable[..., Dict[str, Any]] = embed_text,
               model: str = DEFAULT_MODEL,
               threshold: float = DEFAULT_THRESHOLD,
               limit: int = 200) -> Dict[str, Any]:
    rows = []
    for row in list(items)[:200]:
        if not isinstance(row, Mapping):
            continue
        ident = str(row.get("id") or "")
        site = str(row.get("site") or "")
        text = str(row.get("text") or "")
        if not ident or not site or not text.strip():
            continue
        result = embed(text, model=model)
        if not result.get("ok"):
            return {"ok": False, "unavailable": True,
                    "reason": result.get("reason") or "embedding_unavailable",
                    "candidates": []}
        rows.append((ident, site, result["vector"]))
    out = []
    for index, (left_id, left_site, left_vec) in enumerate(rows):
        for right_id, right_site, right_vec in rows[index + 1:]:
            if left_site == right_site:
                continue
            score = cosine(left_vec, right_vec)
            if score < float(threshold):
                continue
            out.append({
                "older": left_id, "newer": right_id,
                "site_left": left_site, "site_right": right_site,
                "cosine": round(score, 4),
                "kind": "cross_host_semantic_candidate",
                "advisory": True,
                "model": model,
                "reason": "different hosts; local embedding similarity; operator review only",
            })
    out.sort(key=lambda row: (-row["cosine"], row["older"], row["newer"]))
    return {"ok": True, "candidates": out[:limit], "count": len(out),
            "model": model, "threshold": float(threshold),
            "advisory": True, "authorized_action": False}
