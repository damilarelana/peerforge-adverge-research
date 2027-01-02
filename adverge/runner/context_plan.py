#!/usr/bin/env python3
"""The composed context plan for one `swarm_sequential` step (PART 484).

The five products each solved "the carried context grows until the prompt
overflows" in a different place, and the mode was brittle because those
solutions were never composed: the ladder bounded the carried reports, a
per-model window fitter existed but only the non-chain engine called it, an
invocation ledger measured context utilisation but the chain never opened one,
and the compaction guards that refuse to lose identifiers lived in modules the
chain never imported.

This module is the composition, in the order that loses the least:

1. **pre-render** — the ladder's own pre-pass (``handoff.render_prior_outputs_tiered``
   strips inline media and redacts secret shapes before any rung is considered).
2. **ladder** — verbatim → distill → fold → ref → drop, newest report last to
   lose anything (the rung mechanics stay in :mod:`adverge.runner.handoff`).
3. **guard** — the composition's addition: a short chain's ladder can drop the
   *pointer* to a step (its commit, artifact ref, report path) while keeping its
   prose, or drop an old step entirely. A pointer is provenance and is cheap, so
   any required identifier the ladder lost is appended as a bounded
   ``Provenance`` footer. Information is never silently gone while the record
   that holds it can still be named.
4. **fit** — the assembled prompt is fitted to the model's published context
   window (``context_budget.fit_prompt``), with a reserve sized to the window so
   the fitted prompt lands under the compaction threshold instead of at the
   edge. An unpublished window is not guessed: the prompt is unchanged and the
   facts say ``window_not_published``.
5. **budget** — the measured utilisation maps to the existing invocation
   vocabulary (``continue`` / ``refresh`` / ``compact`` / ``stop``). The chain
   records the action; it does not silently drop work.
6. **post-spawn** — the invocation ledger observes the step, so the next step's
   decision is based on a measurement rather than a fixed 6000-character guess.

Two rules are enforced, not merely documented:

* **A pointer is never lost to compression.** If the ladder reduced an earlier
  step out of the prompt, its commit/ref/path is named in the provenance footer.
* **An unknown window is not zero.** No window means no truncation (the exact
  prompt is passed), and the record says so.

The module is byte-identical in all five products; the chain that uses it
supplies only values.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from adverge.runner import handoff

try:  # the estimator/fitter lives beside this module in every product
    from adverge.runner import context_budget
except Exception:  # pragma: no cover - a product that ships the plan without it
    context_budget = None  # type: ignore[assignment]

SCHEMA_VERSION = 1

#: The six points at which the composition intervenes. Every step record that
#: uses this module names the points that acted.
TRIGGER_PRE_RENDER = "pre_render"
TRIGGER_LADDER = "ladder"
TRIGGER_GUARD = "guard"
TRIGGER_FIT = "fit"
TRIGGER_BUDGET = "budget"
TRIGGER_POST_SPAWN = "post_spawn"
TRIGGERS = (TRIGGER_PRE_RENDER, TRIGGER_LADDER, TRIGGER_GUARD,
            TRIGGER_FIT, TRIGGER_BUDGET, TRIGGER_POST_SPAWN)

#: The most identifiers the provenance footer will name. A longer set is
#: truncated and counted: the step records still hold every id.
REQUIRED_CAP = 64
#: The footer's own ceiling. It is *additional* to the ladder cap, and bounded so
#: "never lose a pointer" cannot itself become an unbounded carry.
PROVENANCE_CAP_CHARS = 1200

#: The share of the model window the chain aims to leave free. The fit reserve
#: is at least `DEFAULT_RESERVE` and at least `window // WINDOW_RESERVE_DIVISOR`,
#: so the fitted prompt lands under the 0.85 compaction threshold of
#: `adverge.runner.invocation` instead of at the window edge.
WINDOW_RESERVE_DIVISOR = 6
#: The per-model fitter's own floor; kept here so a caller does not import two
#: constants for one rule.
DEFAULT_RESERVE_TOKENS = 1024

#: An artifact whose decoded text is more than this share U+FFFD is binary or
#: non-text content, not prose: a step is shown a pointer, never the mojibake.
BINARY_REPLACEMENT_RATIO = 0.30

#: A runaway guard for a prompt whose model window is not published. It is not a
#: replacement for the window fit: a known window always fits first and this only
#: catches the "eight evidence blocks multiplied by a config value" class.
MAX_PROMPT_CHARS = 200_000

#: The visible marker a bounded prompt carries. Mirrors the fitter's marker so a
#: harness cannot tell two cuts apart in a way that matters.
_BOUND_MARKER = "\n\n[... context-budget cut: %d of %d characters omitted ...]\n\n"

_SHORT_SHA = re.compile(r"^[0-9a-f]{40}$")


def short(value: Any) -> str:
    """The 12-hex form the records use for a commit, else the value itself."""
    text = str(value or "").strip()
    if _SHORT_SHA.match(text):
        return text[:12]
    return text


def _add(ids: List[str], value: Any, cap: int) -> None:
    text = str(value or "").strip()
    if not text or text in ids or len(ids) >= cap:
        return
    ids.append(text)


def required_identifiers(entries: Iterable[Mapping[str, Any]], *,
                         head_commit: Any = None,
                         cap: int = REQUIRED_CAP) -> List[str]:
    """The pointers a later step must be able to reach after compression.

    A carried report is useful; the *place the report lives* is what makes it
    recoverable when only a fold line survived. The set is deliberately small:
    commit (short and full), the report path, and its digest. Prose is not an
    identifier — it is what the ladder is allowed to reduce.
    """
    ids: List[str] = []
    _add(ids, short(head_commit), cap)
    _add(ids, head_commit, cap)
    for entry in entries or []:
        entry = dict(entry or {})
        commit = entry.get("commit")
        _add(ids, short(commit), cap)
        _add(ids, commit, cap)
        _add(ids, entry.get("message_path"), cap)
        _add(ids, entry.get("message_sha256"), cap)
        _add(ids, entry.get("artifact_ref"), cap)
    return ids


def missing_identifiers(text: str, required: Sequence[str]) -> List[str]:
    """The required pointers that ``text`` does not contain, in order."""
    body = str(text or "")
    return [needle for needle in required or [] if needle and needle not in body]


def provenance_footer(missing: Sequence[str], *,
                      cap: int = PROVENANCE_CAP_CHARS) -> Tuple[str, bool]:
    """A bounded footer naming pointers the ladder dropped: ``(text, cut)``."""
    rows = [str(item) for item in missing or [] if str(item).strip()]
    if not rows:
        return "", False
    prefix = ("Provenance (kept so no earlier step is lost to the ladder): ")
    body = prefix + ", ".join(rows)
    if len(body) <= cap:
        return body, False
    cut = body[:max(0, cap - 1)].rstrip() + "\u2026"
    return cut, True


def _salient_middle(text: str, budget: int) -> str:
    """Keep structure, citations and measured claims from the cut middle."""
    if budget <= 0 or not text:
        return ""
    try:
        from adverge.runner import context_budget

        return context_budget._salient_middle(text, budget)
    except Exception:  # noqa: BLE001 - an even slice is the safe fallback
        windows = 6
        size = max(40, budget // windows)
        step = max(1, (len(text) - size) // max(1, windows - 1))
        parts = [text[index * step:index * step + size]
                 for index in range(windows)]
        return "".join(parts)[:budget]


def bound_text(text: Any, *, max_chars: int,
               head_share: float = 0.40, tail_share: float = 0.25,
               label: str = "context",
               memory_path: Optional[Path | str] = None,
               query: str = "", use_field: bool = False,
               max_wells: int = 12,
               recall_k: int = 4) -> Tuple[str, Dict[str, Any]]:
    """Redact, de-payload and bound one prompt-context string. Never a silent cut.

    The direction is chosen for a prompt: keep the head (instructions, goal), the
    tail (the current state/conclusion) and a salient middle, and state exactly
    how many characters were omitted. This is the correct default where a
    legacy path used a head-only or tail-only slice.
    """
    body, media = handoff.strip_inline_media(str(text or ""))
    body = handoff.redact(body)
    facts: Dict[str, Any] = {"original_chars": len(str(text or "")),
                             "media_removed": int(media),
                             "truncated": False, "chars": len(body)}
    cap = int(max_chars or 0)
    if cap <= 0 or len(body) <= cap:
        return body, facts
    if use_field:
        try:
            from adverge.runner import context_field as _context_field
            field_text, field_facts = _context_field.compact_text(
                body, cap, query=query, memory_path=memory_path,
                max_wells=max_wells, recall_k=recall_k)
            if field_facts.get("field"):
                facts.update({
                    "truncated": True,
                    "chars": len(field_text),
                    "label": str(label),
                    "field": field_facts["field"],
                    "recalled_ids": field_facts.get("recalled_ids") or [],
                    "gist_wells": field_facts.get("gist_wells") or 0,
                })
                return field_text, facts
        except Exception:  # noqa: BLE001 - fall through to the existing bounder
            pass
    # Size the marker first so the head+middle+tail truly fit the cap; otherwise
    # a long marker at a small cap would force the final cut to eat the tail.
    marker_len = len(_BOUND_MARKER % (len(body), len(body)))
    if cap <= marker_len + 4:
        out = body[:max(0, cap - 1)].rstrip() + "\u2026"
        facts.update({"truncated": True, "chars": len(out),
                      "head_chars": len(out), "tail_chars": 0,
                      "middle_chars": 0, "label": str(label)})
        return out, facts
    available = cap - marker_len
    total_share = max(0.01, float(head_share) + float(tail_share))
    head = max(1, int(available * float(head_share) / total_share))
    tail = max(1, int(available * float(tail_share) / total_share))
    middle_budget = max(0, available - head - tail)
    middle = _salient_middle(body[head:len(body) - tail], middle_budget)
    marker = _BOUND_MARKER % (len(body) - head - len(middle) - tail, len(body))
    out = body[:head] + marker + middle + body[-tail:]
    if len(out) > cap:  # pragma: no cover - arithmetic guard only
        out = out[:cap]
    facts.update({"truncated": True, "chars": len(out),
                  "head_chars": head, "tail_chars": tail,
                  "middle_chars": len(middle), "label": str(label)})
    return out, facts


def prepare_prompt(prompt: Any, *, window: Optional[int] = None,
                   max_chars: int = MAX_PROMPT_CHARS,
                   memory_path: Optional[Path | str] = None,
                   query: str = "", use_field: bool = False,
                   field_max_wells: int = 12,
                   field_recall_k: int = 4) -> Tuple[str, Dict[str, Any]]:
    """The one pre-send rule for any non-chain prompt.

    * payloads and secrets never reach a prompt (the PART 485 contract applies to
      every model call, not only a sequential step);
    * a published window is fitted with the shared rule;
    * an unpublished window is still bounded by a runaway guard so a
      config-multiplied evidence block cannot send megabytes.
    """
    target = int(max_chars or 0)
    if use_field and window:
        reserve = reserve_for_window(window)
        target = min(target, max(256, (int(window) - reserve) * 4))
    body, facts = bound_text(
        prompt, max_chars=target, label="prompt", memory_path=memory_path,
        query=query, use_field=use_field, max_wells=field_max_wells,
        recall_k=field_recall_k)
    facts["window"] = int(window) if window else None
    if window:
        fitted, fit_facts = fit(body, window)
        facts["fitted"] = bool(fit_facts.get("applied"))
        facts["util"] = fit_facts.get("util")
        facts["action"] = fit_facts.get("action")
        facts["fit_reason"] = fit_facts.get("reason")
        return fitted, facts
    facts["fitted"] = False
    facts["fit_reason"] = "window_not_published"
    return body, facts


def decode_for_carry(data: bytes, *,
                     ratio: float = BINARY_REPLACEMENT_RATIO
                     ) -> Tuple[str, Dict[str, Any]]:
    """Decode an artifact for carrying: text, or a binary pointer decision.

    The carry contract is format-agnostic in one direction only — *no bytes cross
    a step boundary*. A text artifact is decoded with replacement so one bad byte
    cannot kill the chain; a binary or non-text artifact (NUL, or a decoded text
    that is mostly U+FFFD) returns ``""`` and ``binary: True`` so the caller
    carries a bounded pointer instead of megabytes of mojibake.
    """
    raw = bytes(data or b"")
    facts: Dict[str, Any] = {"bytes": len(raw), "binary": False,
                             "replacement_ratio": 0.0, "reason": ""}
    if not raw:
        return "", facts
    if b"\x00" in raw:
        facts["binary"] = True
        facts["reason"] = "nul"
        return "", facts
    text = raw.decode("utf-8", "replace")
    if not text:
        facts["binary"] = True
        facts["reason"] = "empty"
        return "", facts
    bad = text.count("\ufffd")
    share = bad / float(max(1, len(text)))
    facts["replacement_ratio"] = round(share, 4)
    if share > float(ratio):
        facts["binary"] = True
        facts["reason"] = "non_text"
        return "", facts
    return text, facts


def binary_pointer(path: Any = "", nbytes: Any = 0,
                   kind: str = "binary or non-text artifact") -> str:
    """The bounded pointer a step sees in place of dense, non-text content."""
    return "[%s: %s (%d bytes); not carried]" % (
        str(kind), str(path or "unnamed"), int(nbytes or 0))


def compose(entries: Iterable[Any], *, cap: int = handoff.PRIOR_OUTPUTS_CAP,
            head_commit: Any = None,
            required: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    """Render the ladder, then guarantee its pointers survive inside the cap.

    The cap is a hard promise: the ladder *and* the provenance footer together
    never exceed it. When the footer needs room, the ladder is rendered smaller
    so the pointer is carried at the prose's expense — a pointer is cheaper and
    more useful than a paragraph. If even that cannot fit (an operator set a
    budget of a few dozen characters), the footer is cut and the record states
    it, rather than silently exceeding the budget the operator asked for.

    Returns the rendered ``text`` plus the facts a step record carries:
    ``chars``, ``truncated``, ``tiers``, ``cap``, ``required``,
    ``missing_before_footer``, ``provenance`` and ``triggers``.
    """
    rows = list(entries or [])
    binary_entries = sum(1 for row in rows
                         if isinstance(row, Mapping) and row.get("binary"))
    budget = max(0, int(cap))
    text, truncated, chars, tiers = handoff.render_prior_outputs_tiered(
        rows, cap=budget)
    wanted = list(required) if required is not None else required_identifiers(
        rows, head_commit=head_commit)

    # The footer may use at most half the cap, so the ladder keeps the other half
    # on a small budget; a bigger budget gives the footer its own ceiling.
    footer_budget = min(PROVENANCE_CAP_CHARS, max(0, budget // 2))
    missing = missing_identifiers(text, wanted)
    footer, footer_cut = provenance_footer(missing, cap=footer_budget)
    if footer and len(text) + 2 + len(footer) > budget:
        # Re-render the ladder smaller so the pointer is carried, not the prose.
        ladder_cap = max(0, budget - len(footer) - 2)
        text, truncated, chars, tiers = handoff.render_prior_outputs_tiered(
            rows, cap=ladder_cap)
        missing = missing_identifiers(text, wanted)
        footer, footer_cut = provenance_footer(missing, cap=footer_budget)
    if footer and len(text) + 2 + len(footer) <= budget:
        text = (text + "\n\n" + footer) if text else footer
    else:
        footer = ""
    if len(text) > budget:
        text = (text[:max(0, budget - 1)].rstrip() + "\u2026") if budget > 0 else ""
        truncated = True
    triggers = [TRIGGER_PRE_RENDER, TRIGGER_LADDER]
    if footer:
        triggers.append(TRIGGER_GUARD)
    # A pointer that could not be carried is still *recorded*, never silent.
    uncarried = [needle for needle in missing if needle not in text]
    return {
        "schema_version": SCHEMA_VERSION,
        "text": text,
        "chars": len(text),
        "truncated": bool(truncated or footer_cut or uncarried),
        "tiers": dict(tiers or {}),
        "cap": budget,
        "required": wanted,
        "missing_before_footer": missing,
        "provenance": bool(footer),
        "provenance_cut": bool(footer_cut),
        "uncarried": uncarried,
        "binary": int(binary_entries),
        "triggers": triggers,
    }


def field_options(config: Any) -> Dict[str, Any]:
    """Read the additive ``context_field`` block; absent means disabled.

    Disabled is the default so callers that do not opt in keep the exact
    pre-field prompt bytes. Products enable the block in ``config.json``.
    """
    block = {}
    if isinstance(config, Mapping):
        raw = config.get("context_field")
        if isinstance(raw, Mapping):
            block = dict(raw)
    enabled = bool(block.get("enabled", False))
    try:
        max_wells = max(1, int(block.get("max_wells", 12)))
    except (TypeError, ValueError):
        max_wells = 12
    try:
        recall_k = max(0, int(block.get("recall_k", 4)))
    except (TypeError, ValueError):
        recall_k = 4
    try:
        memory_file = str(block.get("memory_file") or "context/orbital_memory.jsonl")
    except Exception:
        memory_file = "context/orbital_memory.jsonl"
    return {"enabled": enabled, "max_wells": max_wells, "recall_k": recall_k,
            "memory_file": memory_file}


def memory_path_for(task_dir: Any, config: Any = None) -> Path:
    """The per-task orbital memory path for the additive field stack."""
    options = field_options(config)
    return Path(task_dir) / str(options.get("memory_file") or
                                "context/orbital_memory.jsonl")


def estimate_tokens(text: Any) -> int:
    """A conservative character estimate; never presented as a measurement."""
    if context_budget is not None:
        try:
            return int(context_budget.estimate_tokens(text))
        except Exception:  # pragma: no cover - a broken estimator is not fatal
            pass
    return max(1, (len(str(text or "")) + 3) // 4)


def reserve_for_window(window: Optional[int]) -> int:
    """The reserve the chain keeps back from a published window."""
    try:
        value = int(window or 0)
    except (TypeError, ValueError):
        value = 0
    if value <= 0:
        return DEFAULT_RESERVE_TOKENS
    return max(DEFAULT_RESERVE_TOKENS, value // WINDOW_RESERVE_DIVISOR)


def window_for_row(row: Mapping[str, Any]) -> Optional[int]:
    """A roster row's declared window, if any.

    The roster is the one place an operator can state the window of a *CLI
    harness* whose model the product never selects. ``context_window``,
    ``model_context_window`` and ``context_length`` are accepted; the first
    positive integer wins. A row that says nothing returns ``None`` — unknown,
    not zero.
    """
    for key in ("context_window", "model_context_window", "context_length"):
        raw = (row or {}).get(key)
        if isinstance(raw, bool):
            continue
        try:
            value = int(raw)
        except (TypeError, ValueError):
            continue
        if value > 0:
            return value
    return None


def fit(prompt: str, window: Optional[int], *,
        reserve_tokens: Optional[int] = None) -> Tuple[str, Dict[str, Any]]:
    """Fit the assembled prompt to ``window``; unknown window is a no-op.

    Returns ``(text, facts)``. ``facts`` always names ``applied``, ``window``,
    ``prompt_tokens_est``, ``kept_tokens_est``, ``reason`` and the budget
    ``action`` the measured utilisation maps to.
    """
    reserve = int(reserve_tokens) if reserve_tokens is not None \
        else reserve_for_window(window)
    if context_budget is not None and window:
        try:
            text, facts = context_budget.fit_prompt(
                prompt, window, reserve_tokens=reserve)
        except Exception as exc:  # pragma: no cover - never fail a step on a fit
            text = str(prompt or "")
            facts = {"applied": False, "window": window,
                     "prompt_tokens_est": estimate_tokens(text),
                     "kept_tokens_est": estimate_tokens(text),
                     "reason": "fit_error:%s" % exc}
    else:
        text = str(prompt or "")
        facts = {"applied": False, "window": int(window) if window else None,
                 "prompt_tokens_est": estimate_tokens(text),
                 "kept_tokens_est": estimate_tokens(text),
                 "reason": "window_not_published" if not window else "no_fitter"}
    facts = dict(facts)
    facts["reserve_tokens"] = reserve
    window_value = facts.get("window")
    tokens = int(facts.get("kept_tokens_est") or 0)
    if isinstance(window_value, int) and window_value > 0:
        util = round(tokens / float(window_value), 4)
        facts["util"] = util
        facts["action"] = _action_for(util)
    else:
        facts["util"] = None
        facts["action"] = "continue"
    facts["triggers"] = [TRIGGER_FIT, TRIGGER_BUDGET] if window_value \
        else [TRIGGER_FIT]
    return text, facts


def _action_for(util: Optional[float]) -> str:
    """The shared threshold vocabulary; falls back to a local copy."""
    try:
        from adverge.runner.invocation import action_for
        return str(action_for(util))
    except Exception:  # pragma: no cover - the thresholds are pinned here too
        if util is None:
            return "continue"
        if util >= 0.92:
            return "stop"
        if util >= 0.85:
            return "compact"
        if util >= 0.70:
            return "refresh"
        return "continue"


def plan(prompt: str, window: Optional[int], *,
         reserve_tokens: Optional[int] = None,
         memory_path: Optional[Path | str] = None,
         query: str = "", use_field: bool = False,
         field_max_wells: int = 12,
         field_recall_k: int = 4) -> Tuple[str, Dict[str, Any]]:
    """The one call a chain makes after assembling a step's prompt.

    ``use_field`` adds the optional semantic-field/orbital-memory stack before
    the existing window fitter. With the flag off this is byte-identical to
    ``fit``.
    """
    if not use_field:
        return fit(prompt, window, reserve_tokens=reserve_tokens)
    reserve = int(reserve_tokens) if reserve_tokens is not None \
        else reserve_for_window(window)
    target = int(MAX_PROMPT_CHARS or 0)
    if window:
        target = min(target, max(512, (int(window) - reserve) * 4))
    body, field_facts = bound_text(
        prompt, max_chars=target, label="prompt", memory_path=memory_path,
        query=query, use_field=True, max_wells=field_max_wells,
        recall_k=field_recall_k)
    text, facts = fit(body, window, reserve_tokens=reserve)
    facts = dict(facts)
    if field_facts.get("field"):
        facts["field"] = field_facts["field"]
        facts["field_stack"] = field_facts["field"].get("stack")
        facts["field_truncated"] = True
        if not facts.get("applied"):
            facts["applied"] = True
    return text, facts


__all__ = [
    "SCHEMA_VERSION", "TRIGGER_PRE_RENDER", "TRIGGER_LADDER", "TRIGGER_GUARD",
    "TRIGGER_FIT", "TRIGGER_BUDGET", "TRIGGER_POST_SPAWN", "TRIGGERS",
    "REQUIRED_CAP", "PROVENANCE_CAP_CHARS", "WINDOW_RESERVE_DIVISOR",
    "DEFAULT_RESERVE_TOKENS", "BINARY_REPLACEMENT_RATIO", "MAX_PROMPT_CHARS",
    "short", "bound_text", "prepare_prompt",
    "required_identifiers", "missing_identifiers", "provenance_footer",
    "decode_for_carry", "binary_pointer", "compose", "estimate_tokens",
    "reserve_for_window", "window_for_row", "fit", "plan",
    "field_options", "memory_path_for",
]
