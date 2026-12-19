#!/usr/bin/env python3
"""Declared usage formats (PART 331 §331.2).

The build does not control a harness command, so it cannot know what the command
prints. It can read a *declaration* — an entry in `agents.yaml` that says where
the numbers are — and refuse anything it does not understand. That is the whole
design: one extractor, two formats, no guesses.

    usage:
      format: json                 # json | regex
      stream: stdout               # stdout (default) | stderr
      tokens_in: /usage/prompt_tokens
      tokens_out: /usage/completion_tokens

    usage:
      format: regex
      stream: stderr
      pattern: 'in=(?P<tokens_in>\\d+)\\s+out=(?P<tokens_out>\\d+)'

Rules, each of which is a refusal rather than a fallback:

* an unknown `format`, `stream` or key is a load-time error naming the entry —
  a typo must not silently degrade to "unaccounted forever";
* a `json` block must name at least one pointer, and a pointer that does not
  resolve is `unaccounted` with the pointer in the reason, not a zero;
* a `regex` block must compile and must name `tokens_in` and/or `tokens_out` as
  groups; a non-matching pattern is `unaccounted`, because "the command changed
  its output" is a fact a user needs to see.

The parse itself never raises: a spawn's stdout is untrusted text.
"""

from __future__ import annotations

import json
import re
from typing import Any, Mapping, Optional

from adverge.budget.usage import UsageRecord, accounted, unaccounted

FORMAT_JSON = "json"
FORMAT_REGEX = "regex"
FORMATS = (FORMAT_JSON, FORMAT_REGEX)

STREAM_STDOUT = "stdout"
STREAM_STDERR = "stderr"
STREAMS = (STREAM_STDOUT, STREAM_STDERR)

SOURCE_HARNESS = "harness"

_RATE_KEYS = ("cost_per_mtok_in", "cost_per_mtok_out")
_KEYS = frozenset({"format", "stream", "tokens_in", "tokens_out", "pattern"}
                 | set(_RATE_KEYS))


# ── validation (load time, raises) ─────────────────────────────────────────


def validate_spec(spec: Any) -> dict:
    """Return a normalised block, or raise ``ValueError`` with a sentence."""
    if not isinstance(spec, Mapping):
        raise ValueError("usage must be a mapping")
    unknown = sorted(set(str(k) for k in spec) - _KEYS)
    if unknown:
        raise ValueError("usage has unknown key(s): %s" % ", ".join(unknown))

    fmt = spec.get("format")
    if fmt not in FORMATS:
        raise ValueError("usage.format must be one of %s (got %r)"
                         % (", ".join(FORMATS), fmt))
    stream = spec.get("stream", STREAM_STDOUT)
    if stream not in STREAMS:
        raise ValueError("usage.stream must be one of %s (got %r)"
                         % (", ".join(STREAMS), stream))

    block: dict = {"format": fmt, "stream": stream}
    for key in _RATE_KEYS:
        if key not in spec or spec.get(key) is None:
            continue
        block[key] = _rate(key, spec[key])
    if fmt == FORMAT_JSON:
        for key in ("tokens_in", "tokens_out"):
            pointer = spec.get(key)
            if pointer is None:
                continue
            if not isinstance(pointer, str) or not pointer.startswith("/"):
                raise ValueError("usage.%s must be a JSON pointer beginning with '/' "
                                 "(got %r)" % (key, pointer))
            block[key] = pointer
        if not (block.get("tokens_in") or block.get("tokens_out")):
            raise ValueError("a json usage block needs tokens_in and/or tokens_out")
    else:
        pattern = spec.get("pattern")
        if not isinstance(pattern, str) or not pattern:
            raise ValueError("a regex usage block needs pattern")
        try:
            compiled = re.compile(pattern)
        except re.error as exc:
            raise ValueError("usage.pattern does not compile: %s" % exc)
        if not any(name in compiled.groupindex for name in ("tokens_in", "tokens_out")):
            raise ValueError("usage.pattern must name tokens_in and/or tokens_out "
                             "as named groups")
        block["pattern"] = pattern
    return block


# ── parsing (run time, never raises) ───────────────────────────────────────


def _rate(name: str, value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("usage.%s must be a number of USD per million tokens" % name)
    rate = float(value)
    if rate != rate or rate in (float("inf"), float("-inf")) or rate < 0:
        raise ValueError("usage.%s must be a finite, non-negative number" % name)
    return rate


def _cost(tokens_in: Optional[int], tokens_out: Optional[int],
          spec: Mapping[str, Any]) -> Optional[float]:
    """USD from measured tokens and declared rates. None when a rate is absent
    for a direction that has tokens — an unknown cost is not zero."""
    total = 0.0
    known = False
    for tokens, key in ((tokens_in, "cost_per_mtok_in"),
                        (tokens_out, "cost_per_mtok_out")):
        if not tokens:
            continue
        rate = spec.get(key)
        if rate is None:
            continue
        total += (int(tokens) / 1_000_000.0) * float(rate)
        known = True
    return round(total, 9) if known else None


def _count(value: Any) -> Optional[int]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if value >= 0 else None


def _resolve(document: Any, pointer: str) -> Any:
    """RFC 6901 subset: ``/a/b/0``. Returns the ``_MISSING`` sentinel on a miss."""
    node = document
    for token in pointer.lstrip("/").split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(node, Mapping):
            if token not in node:
                return _MISSING
            node = node[token]
        elif isinstance(node, list):
            if not token.isdigit() or int(token) >= len(node):
                return _MISSING
            node = node[int(token)]
        else:
            return _MISSING
    return node


class _Missing:
    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return "<missing>"


_MISSING = _Missing()


def _record(tokens_in: Optional[int], tokens_out: Optional[int],
            pointers: Mapping[str, str], agent_id: str, detail: str,
            spec: Mapping[str, Any], extra: Optional[dict] = None) -> UsageRecord:
    missing = [name for name, value in (("tokens_in", tokens_in),
                                        ("tokens_out", tokens_out))
               if value is None and name in pointers]
    if missing:
        detail = "partial: %s did not resolve" % ", ".join(missing)
    return accounted(source=SOURCE_HARNESS, agent_id=agent_id,
                     tokens_in=tokens_in or 0, tokens_out=tokens_out or 0,
                     detail=detail,
                     cost_usd=_cost(tokens_in, tokens_out, spec),
                     extra=extra or {})


def parse(text: str, spec: Mapping[str, Any], agent_id: str = "") -> UsageRecord:
    """Read one usage record from a stream, according to a validated block."""
    if spec.get("format") == FORMAT_JSON:
        return _parse_json(text, spec, agent_id)
    if spec.get("format") == FORMAT_REGEX:
        return _parse_regex(text, spec, agent_id)
    return unaccounted(SOURCE_HARNESS, "unknown usage format %r"
                       % (spec.get("format"),), agent_id)


def _parse_json(text: str, spec: Mapping[str, Any], agent_id: str) -> UsageRecord:
    raw = (text or "").strip()
    if not raw:
        return unaccounted(SOURCE_HARNESS, "the stream was empty", agent_id)
    try:
        document = json.loads(raw)
    except (ValueError, TypeError) as exc:
        return unaccounted(SOURCE_HARNESS, "the stream was not JSON: %s" % exc, agent_id)

    pointers = {key: spec[key] for key in ("tokens_in", "tokens_out") if key in spec}
    found = {}
    unresolved = []
    for key, pointer in pointers.items():
        value = _count(_resolve(document, pointer))
        if value is None:
            unresolved.append(pointer)
        else:
            found[key] = value
    if not found:
        return unaccounted(SOURCE_HARNESS,
                           "no declared pointer resolved to a token count (%s)"
                           % ", ".join(unresolved), agent_id)
    return _record(found.get("tokens_in"), found.get("tokens_out"), pointers,
                   agent_id, "", spec,
                   {"unresolved": unresolved} if unresolved else None)


def _parse_regex(text: str, spec: Mapping[str, Any], agent_id: str) -> UsageRecord:
    raw = text or ""
    if not raw.strip():
        return unaccounted(SOURCE_HARNESS, "the stream was empty", agent_id)
    try:
        compiled = re.compile(spec["pattern"])
    except (re.error, KeyError) as exc:
        return unaccounted(SOURCE_HARNESS, "usage.pattern does not compile: %s" % exc,
                           agent_id)
    match = compiled.search(raw)
    if match is None:
        return unaccounted(SOURCE_HARNESS, "the declared pattern did not match the stream",
                           agent_id)
    groups = match.groupdict()
    tokens_in = _count(int(groups["tokens_in"])) if groups.get("tokens_in", "").isdigit() else None
    tokens_out = _count(int(groups["tokens_out"])) if groups.get("tokens_out", "").isdigit() else None
    if tokens_in is None and tokens_out is None:
        return unaccounted(SOURCE_HARNESS,
                           "the pattern matched but named no integer token count", agent_id)
    return _record(tokens_in, tokens_out, {"tokens_in": "", "tokens_out": ""},
                   agent_id, "", spec)
