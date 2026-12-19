# adverge/runner/context_budget.py
"""Per-model prompt fitting for the adversarial rounds (PART 386).

The four AC phases build one prompt and hand it to a harness. A provider record
may name the model's context window, and the same workflow can run two cells
with very different windows (a 64K local model beside a 200K API model). A
prompt that fits one and overflows the other is a run that fails halfway with a
provider error instead of a bounded, recorded truncation.

This module is the one rule every phase uses:

* **Unknown is not zero.** A record or model with no context window returns
  ``None``; the prompt is unchanged and the receipt says the window was not
  published.
* **The window is the provider's number.** ``context_window``,
  ``context_length``, ``contextMax``, ``max_context_length`` and ``n_ctx`` are
  read from the record's matching model row, then the record itself. The first
  positive integer wins.
* **Truncation keeps both ends.** The system/phase instructions at the head and
  the output contract at the tail are the parts a model needs; the middle is the
  quoted task and evidence. A cut keeps a head/tail slice and inserts a visible
  marker, so the harness never receives a silently half sentence.
* **The estimate is named.** ``chars / 4`` is a conservative English estimate,
  not a tokenizer. It is recorded as ``prompt_tokens_est`` and never presented as
  a measured token count.
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any, Dict, Mapping, Optional, Tuple
from urllib.parse import urlsplit

CHARS_PER_TOKEN = 4
DEFAULT_RESERVE_TOKENS = 1024
MIN_PROMPT_TOKENS = 256
# A local model's advertised window is a capability, not a safe working budget.
# This is the same ceiling the shared selector and discovery publish.
LOCAL_CONTEXT_CEILING = 8192
LOCAL_CONTEXT_UNKNOWN = 4096
LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}
_CUT = "\n\n[... context-budget cut: prompt exceeded this model's window ...]\n\n"
_CONTEXT_KEYS = ("context_window", "context_length", "contextMax",
                 "max_context_length", "max_input_tokens", "n_ctx")
_SALIENT = re.compile(
    r"(^#{1,6}\s)|(^[-*]\s)|(^\d+[.)]\s)|(\[\d{1,3}\])|"
    r"(doi:|https?://)|(\bhowever\b|\bcontradict|\blimitation|\brisk\b|"
    r"\bno effect\b|\bfailed\b|\bsignificant|\b\d+(?:\.\d+)?\s*%)",
    re.I)


def _salient_middle(text: str, budget_chars: int) -> str:
    """Keep structure, citations and measured claims from the cut middle.

    The head and tail hold the phase instructions and the output contract; the
    middle is the task, the peer draft and the evidence. A blind slice loses the
    citation lines that make a handoff useful, so this keeps headings, list
    items, citation markers and sentences carrying numbers or contrary findings
    first, then fills any remaining room with evenly spaced slices of the
    original middle.
    """
    if budget_chars <= 0 or not text:
        return ""
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    picked: List[str] = []
    used = 0
    for line in lines:
        if not _SALIENT.search(line):
            continue
        length = len(line) + 1
        if used + length > budget_chars:
            break
        picked.append(line)
        used += length
    if used >= budget_chars * 0.6:
        return "\n".join(picked)[:budget_chars]
    # Sparse structure: fill the remaining room with evenly spaced windows so a
    # long prose handoff keeps its opening, middle and closing arguments.
    remaining = budget_chars - used - (1 if picked else 0)
    if remaining <= 0:
        return "\n".join(picked)[:budget_chars]
    windows = 6
    size = max(40, remaining // windows)
    step = max(1, (len(text) - size) // max(1, windows - 1))
    slices = []
    for index in range(windows):
        start = min(len(text), index * step)
        chunk = text[start:start + size].strip()
        if chunk:
            slices.append(chunk)
    filler = "\n".join(slices)[:remaining]
    return ("\n".join(picked) + ("\n" if picked else "") + filler)[:budget_chars]


def estimate_tokens(text: Any) -> int:
    """A conservative character estimate. Not a tokenizer measurement."""
    return max(1, (len(str(text or "")) + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN)


def _positive(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _is_local(record: Mapping) -> bool:
    if record.get("local") is True:
        return True
    try:
        return urlsplit(str(record.get("base_url") or "")).hostname in LOOPBACK_HOSTS
    except ValueError:
        return False


def window_for_record(record: Any, model_id: str = "") -> Optional[int]:
    """The context window named by a provider record, or None.

    The matching model row wins over the record default, because two models on
    one endpoint can have different windows. A row with no matching model id
    contributes nothing; the record's own keys are the fallback. A loopback
    record is clamped to the local 8K ceiling, and an unpublished local window
    is assumed to be 4K.
    """
    if not isinstance(record, Mapping):
        return None
    local = _is_local(record)
    wanted = str(model_id or record.get("model") or "").strip()
    candidates = [wanted, str(record.get("model") or "").strip()]
    number: Optional[int] = None
    for candidate in candidates:
        if not candidate or number is not None:
            continue
        for row in record.get("models") or []:
            if not isinstance(row, Mapping):
                continue
            ident = str(row.get("id") or row.get("model") or "").strip()
            if ident != candidate:
                continue
            for key in _CONTEXT_KEYS:
                number = _positive(row.get(key))
                if number is not None:
                    break
            if number is None:
                meta = row.get("meta") if isinstance(row.get("meta"), Mapping) else {}
                for key in ("n_ctx", "context"):
                    number = _positive(meta.get(key))
                    if number is not None:
                        break
            if number is not None:
                break
    if number is None:
        for key in _CONTEXT_KEYS:
            number = _positive(record.get(key))
            if number is not None:
                break
    if local:
        return min(number, LOCAL_CONTEXT_CEILING) if number is not None \
            else LOCAL_CONTEXT_UNKNOWN
    return number


def fit_prompt(prompt: str, window: Optional[int], *,
               reserve_tokens: int = DEFAULT_RESERVE_TOKENS
               ) -> Tuple[str, Dict[str, Any]]:
    """Fit one prompt to a window. Returns ``(text, facts)``.

    ``facts`` always has ``applied``, ``window``, ``prompt_tokens_est`` and
    ``kept_tokens_est``. ``applied`` is false for an unknown or sufficient
    window, and the returned text is then the exact input object.
    """
    text = str(prompt or "")
    facts: Dict[str, Any] = {
        "applied": False,
        "window": window,
        "prompt_tokens_est": estimate_tokens(text),
        "kept_tokens_est": estimate_tokens(text),
        "reason": "",
    }
    if window is None or window <= 0:
        facts["reason"] = "window_not_published"
        return prompt, facts
    budget = max(MIN_PROMPT_TOKENS, int(window) - max(0, int(reserve_tokens)))
    if facts["prompt_tokens_est"] <= budget:
        facts["reason"] = "fits"
        return prompt, facts
    budget_chars = budget * CHARS_PER_TOKEN
    if budget_chars <= len(_CUT) + 200:
        # A window too small for a head and a tail keeps the head only; the
        # marker still says what happened.
        kept = text[:max(1, budget_chars - len(_CUT))] + _CUT
    else:
        head_chars = max(200, int(budget_chars * 0.40))
        tail_chars = max(200, int(budget_chars * 0.25))
        middle_chars = max(0, budget_chars - head_chars - tail_chars
                           - (2 * len(_CUT)))
        middle = _salient_middle(text[head_chars:len(text) - tail_chars],
                                 middle_chars)
        kept = text[:head_chars] + _CUT + middle + _CUT + text[-tail_chars:]
    facts.update(applied=True, reason="over_window",
                 kept_tokens_est=estimate_tokens(kept))
    return kept, facts


def with_context_env(invocation: Any, window: Optional[int],
                     truncated: bool) -> Any:
    """The invocation with the window exposed to the harness, when known."""
    if not window:
        return invocation
    env = dict(getattr(invocation, "env", {}) or {})
    env["PEERFORGE_CONTEXT_WINDOW"] = str(int(window))
    if truncated:
        env["PEERFORGE_CONTEXT_TRUNCATED"] = "1"
    try:
        return replace(invocation, env=env)
    except (TypeError, ValueError):
        return invocation
