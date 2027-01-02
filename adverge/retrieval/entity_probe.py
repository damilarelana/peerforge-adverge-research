# adverge/retrieval/entity_probe.py
"""Bounded entity/sense probing (R9 first slice).

The local model can suggest senses; this probe asks a public encyclopedia for
candidate titles for an ambiguous surface form. It is a *candidate generator*,
not a resolver: the controller decides whether to widen, and no candidate is a
claim. Network access is opt-in via a transport; tests use a fake.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Mapping, Optional, Protocol


class Transport(Protocol):
    def get(self, url: str, timeout: float) -> bytes: ...


class UrlTransport:
    def get(self, url: str, timeout: float) -> bytes:
        req = urllib.request.Request(url, headers={"User-Agent":
                                                    "PeerForgeAdverge/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.read(256 * 1024)


def candidates(entity: str, transport: Optional[Transport] = None,
               limit: int = 5, timeout: float = 5.0) -> Dict[str, Any]:
    """Return candidate titles for an entity, or a typed unavailable result."""
    entity = str(entity or "").strip()
    if not entity:
        return {"ok": False, "reason": "empty_entity", "candidates": []}
    transport = transport or UrlTransport()
    url = ("https://en.wikipedia.org/w/api.php?action=opensearch&format=json"
           "&limit=%d&search=%s" % (max(1, min(10, int(limit))),
                                    urllib.parse.quote(entity)))
    try:
        body = transport.get(url, timeout)
        data = json.loads(body.decode("utf-8", "replace"))
    except Exception as exc:  # noqa: BLE001 - probe failure is a typed result
        return {"ok": False, "reason": "probe_failed:" + type(exc).__name__,
                "candidates": []}
    if not isinstance(data, list) or len(data) < 2:
        return {"ok": False, "reason": "malformed_probe", "candidates": []}
    titles = data[1] if isinstance(data[1], list) else []
    descriptions = data[2] if len(data) > 2 and isinstance(data[2], list) else []
    rows = []
    for index, title in enumerate(titles[:limit]):
        text = str(title or "").strip()
        if not text:
            continue
        description = str(descriptions[index] if index < len(descriptions) else "")[:240]
        base = 1.0 if entity.lower() in text.lower() else 0.5
        # earlier candidates are more likely the primary sense, but the score is
        # a ranking hint only; it is not a resolved identity.
        score = round(max(0.0, min(1.0, base - index * 0.05)), 3)
        rows.append({"title": text, "description": description,
                     "score": score, "ambiguous": len(titles) > 1})
    rows.sort(key=lambda row: row["score"], reverse=True)
    return {"ok": bool(rows), "candidates": rows,
            "reason": "" if rows else "no_candidates",
            "ambiguous": len(rows) > 1}
