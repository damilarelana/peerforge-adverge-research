"""What counts as the same thing, for the reference shelf.

Four questions, four answers, none of them a guess:

* **Is it the same bytes?** `sha256` of the file. That is what the shelf already
  stores as `blobs/<sha256>` — adding the same bytes twice yields one item.
* **Is it the same link?** `canonical_url` collapses http/https, `www.`, a
  trailing slash, `index.html`, the fragment and campaign parameters. The raw URL
  is stored untouched; the canonical form is only a comparison key.
* **Is it the same document, re-encoded?** `text_key` — the extracted text with
  case, punctuation and whitespace normalised. A PDF and a DOCX of one paper are
  one document; two pages of one site are not.
* **Is one a version of the other?** `relation` compares five-token shingles:
  a new text that contains essentially all of the old is a **superset**; the
  reverse is a **subset**. That is what "the new CV is the old one plus one
  section" means, and it is the only one of the four that needs the text.

`site_key` groups pages of one host without claiming they are duplicates: the
contact page and the about page of one site are one *site*, two documents.

Retention is a separate decision, and `plan` is the whole of it: a policy names
what to keep, and the result names what would be dropped and how many bytes that
returns. Nothing here deletes; the shelf does, behind `trash/` and a 30-day
deadline.
"""
from __future__ import annotations

import hashlib
import re
import urllib.parse
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

#: Query keys that identify a campaign, not a document.
TRACKING_KEYS = frozenset({
    "fbclid", "gclid", "dclid", "msclkid", "yclid", "igshid", "mc_cid",
    "mc_eid", "_ga", "ref", "ref_src", "source", "spm",
})
SHINGLE = 5
#: How much of one text must be in the other before it is a superset/subset
#: rather than an overlap. 0.95 admits a moved paragraph and a fixed typo;
#: 0.8 would call two papers with a shared introduction versions of each other.
CONTAINMENT = 0.95
#: Below this Jaccard the two texts are different documents that share words.
OVERLAP = 0.5

POLICIES = ("keep_newest", "keep_oldest", "keep_largest", "keep_superset",
            "notify_only", "sanitize_only")

_WORD = re.compile(r"[a-z0-9]+")
_TAG = re.compile(r"<[^>]{0,400}>")


def canonical_url(url: Any) -> str:
    """Comparison key for a link. Returns ``""`` for anything not http(s)."""
    if not isinstance(url, str):
        return ""
    raw = url.strip()
    if not raw:
        return ""
    try:
        parts = urllib.parse.urlsplit(raw)
        port = parts.port
    except ValueError:
        return ""
    if (parts.scheme or "").lower() not in ("http", "https"):
        return ""
    host = (parts.hostname or "").lower()
    if not host:
        return ""
    if host.startswith("www."):
        host = host[4:]
    try:
        host = host.encode("idna").decode("ascii")
    except (UnicodeError, ValueError):
        pass
    if port and port not in (80, 443):
        host = "%s:%d" % (host, port)
    path = re.sub(r"/{2,}", "/", parts.path or "/")
    if path.lower().endswith("/index.html"):
        path = path[: -len("/index.html")]
    path = path.rstrip("/")
    kept = [(key, value) for key, value in
            urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
            if key.lower() not in TRACKING_KEYS and not key.lower().startswith("utm_")]
    query = urllib.parse.urlencode(sorted(kept))
    return "https://%s%s%s" % (host, path, "?%s" % query if query else "")


def site_key(url: Any) -> str:
    """The host of a canonical URL: `https://host`. Never a document identity."""
    key = canonical_url(url)
    if not key:
        return ""
    parts = urllib.parse.urlsplit(key)
    return "https://%s" % parts.netloc


def digest_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw or b"").hexdigest()


def normalise_text(text: Any) -> str:
    """Extracted text with markup, case, punctuation and spacing flattened."""
    body = _TAG.sub(" ", str(text or ""))
    return " ".join(_WORD.findall(body.casefold()))


def text_key(text: Any) -> str:
    """Digest of the normalised text. Equal keys are one document re-encoded."""
    normalised = normalise_text(text)
    if len(normalised) < 40:
        # Too little text to call two short strings one document; the byte digest
        # is the only identity they have.
        return ""
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


def shingles(text: Any, size: int = SHINGLE) -> frozenset:
    words = _WORD.findall(str(text or "").casefold())
    if len(words) < size:
        return frozenset()
    return frozenset(tuple(words[index:index + size])
                     for index in range(len(words) - size + 1))


def relation(old: Any, new: Any) -> Dict[str, Any]:
    """How `new` relates to `old`: identical, superset, subset, overlap or disjoint.

    `containment` is the share of `old`'s words present in `new`; `jaccard` is
    the shingle overlap. Word containment, not shingle containment, because a
    sentence appended to a document breaks the four boundary shingles before it
    and would otherwise score a superset as an overlap. A relation of
    `superset`/`subset` also requires the larger text to be strictly larger.
    """
    old_norm = normalise_text(old)
    new_norm = normalise_text(new)
    if old_norm and old_norm == new_norm:
        return {"relation": "identical", "containment": 1.0, "jaccard": 1.0}
    old_words = set(_WORD.findall(old_norm))
    new_words = set(_WORD.findall(new_norm))
    if not old_words or not new_words:
        return {"relation": "disjoint", "containment": 0.0, "jaccard": 0.0}
    old_shingles = shingles(old)
    new_shingles = shingles(new)
    union = len(old_shingles | new_shingles)
    jaccard = (len(old_shingles & new_shingles) / float(union)) if union else 0.0
    shared = len(old_words & new_words)
    containment = shared / float(len(old_words))
    if containment >= CONTAINMENT and len(new_words) > len(old_words):
        name = "superset"
    elif (shared / float(len(new_words))) >= CONTAINMENT \
            and len(old_words) > len(new_words):
        name = "subset"
    elif jaccard >= OVERLAP:
        name = "overlap"
    else:
        name = "disjoint"
    return {"relation": name, "containment": round(containment, 4),
            "jaccard": round(jaccard, 4)}


def _order(entries: Sequence[Mapping[str, Any]], field: str, *,
           reverse: bool) -> List[Mapping[str, Any]]:
    return sorted(entries, key=lambda row: (row.get(field) or 0), reverse=reverse)


def plan(entries: Sequence[Mapping[str, Any]], policy: str = "notify_only",
         *, now: Optional[float] = None) -> Dict[str, Any]:
    """What a retention policy would keep and drop for one duplicate group.

    `entries` are the members of one group: `{id, bytes, added_at}`. Nothing is
    deleted here; a caller that chooses `sanitize_only` gets a recommendation,
    and a caller that chooses an automatic policy gets the ids to move to trash.
    """
    if policy not in POLICIES:
        raise ValueError("unknown retention policy %r (known: %s)"
                         % (policy, ", ".join(POLICIES)))
    rows = [dict(row) for row in entries or ()]
    if len(rows) < 2:
        return {"policy": policy, "keep": [row.get("id") for row in rows],
                "drop": [], "notify": [], "reclaimable": 0, "automatic": False}
    if policy == "keep_newest":
        ordered = _order(rows, "added_at", reverse=True)
    elif policy == "keep_oldest":
        ordered = _order(rows, "added_at", reverse=False)
    elif policy == "keep_largest":
        ordered = _order(rows, "bytes", reverse=True)
    else:
        # `keep_superset` cannot be decided per identical-content group; the
        # shelf composes its version decisions from the relation pairs and uses
        # this newest-first order only as the fallback for a group with no
        # version relation. It must not raise: `recommend` calls this for every
        # content group under that policy.
        ordered = _order(rows, "added_at", reverse=True)
    keep = ordered[0].get("id")
    rest = [row for row in ordered if row.get("id") != keep]
    reclaimable = sum(int(row.get("bytes") or 0) for row in rest)
    if policy in ("notify_only", "sanitize_only"):
        return {"policy": policy, "keep": [row.get("id") for row in rows],
                "drop": [], "notify": [str(row.get("id")) for row in rest],
                "reclaimable": reclaimable, "automatic": False}
    return {"policy": policy, "keep": [keep],
            "drop": [{"id": str(row.get("id")), "bytes": int(row.get("bytes") or 0),
                      "reason": "%s: another copy of the same content" % policy}
                     for row in rest],
            "notify": [], "reclaimable": reclaimable, "automatic": True}
