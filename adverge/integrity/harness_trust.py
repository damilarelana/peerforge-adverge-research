#!/usr/bin/env python3
"""Harness trust: the excluded vendor, and containment of a hostile member.

Adversarial convergence assumes every member is flawed. That assumption is only
useful if a member cannot *silently* remove itself from the adversarial set. This
module is the deterministic layer that makes the removal visible, and that keeps
one discredited vendor out of the pool in the first place.

Three properties, each measured rather than asserted:

1.  **The pool is Claude-free.** One predicate decides what "Claude" means —
    harness ids, CLI commands, model ids, provider ids and endpoint hosts. Every
    gate in the tree (registry load, config validation, the agent-pool purge,
    the architecture invariant, the spec linter, the repo audit) asks this module
    instead of carrying its own copy of a three-token list. A registration that
    renames the harness but still invokes the binary is refused.

2.  **Independence is counted in models, not in harnesses.** Six harnesses that
    all reach one model are one opinion with six launchers. `assess_pool` reports
    the distinct model families and the routes to them; a pool with one family
    is a *monoculture* and cannot produce an adversarial verdict, because a
    poisoned model would poison every member at once. This is the failure a
    harness-level quorum cannot see.

3.  **A member that stops working cannot be mistaken for a member that agrees.**
    The round loop reads "no objections" as convergence. `critique_coverage`
    separates *examined and found nothing* from *never answered*, *answered
    nothing*, and *answered in a shape the contract does not allow*. A round that
    is not covered cannot be recorded as converged. `assess_drafts` does the same
    for the drafts: near-identical drafts are one draft, whatever produced them.

Two supporting primitives:

*   `fence` / `neutralise` treat a peer draft as untrusted data. Structural
    markers inside a peer's text are quoted, and invisible formatting characters
    (a classic instruction-smuggling channel) are removed, so one member cannot
    address another through the prompt that carries its draft.
*   `ArtifactChain` is a hash chain over the artifacts a run wrote. It cannot
    stop a process with write access from editing a draft; it makes the edit
    detectable afterwards, which is the only honest claim available to a
    user-space program.

Everything here is stdlib-only, deterministic, and free of model calls.
Invariants: INV-6604..INV-6623 (PART 413) and INV-6625..INV-6638 (PART 414).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import time
import unicodedata
from pathlib import Path

from adverge.paths import checkout_root
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple
from urllib.parse import urlsplit

# ── what is excluded ──────────────────────────────────────────────────────
#: Vendor segments. A name is prohibited when any of its `-`, `_`, `.`, `/`,
#: `:` or whitespace separated segments is one of these, or begins with one of
#: them (`claude-code`, `claudecode`, `anthropic-ai`). Matching is on segments,
#: never on substrings: `reclaude` is not a name anybody uses, but a substring
#: rule would also erase a legitimate word that happens to contain the letters.
PROHIBITED_SEGMENTS: Tuple[str, ...] = ("claude", "claudecode", "anthropic")

#: Names retired for reasons recorded in their own purge note. They are kept in
#: the same closed set so one predicate answers for every retired identifier
#: rather than each gate keeping its own list.
RETIRED_NAMES: Tuple[str, ...] = ("deepseek-pro-claude", "codex", "agy")

#: Every prohibited identifier, longest first so a redaction or an audit message
#: names the most specific one.
PROHIBITED_NAMES: Tuple[str, ...] = tuple(
    sorted(set(RETIRED_NAMES) | {"claude", "claudecode", "anthropic"},
           key=len, reverse=True))

#: :data:`RETIRED_NAMES` as a regex alternation, for callers that already match
#: prose with a pattern (the architecture invariant and the spec linter).
RETIRED_PATTERN = "|".join(re.escape(name) for name in RETIRED_NAMES)

#: Names whose letters occur inside ordinary English words — `codecs` contains
#: `codex`'s neighbourhood, `agency` contains `agy`. A scan for these must use
#: whole-word boundaries; every other name is distinctive enough to match as a
#: substring. Exported so the tools that scan text can share one judgement.
SHORT_TOKEN_NAMES: Tuple[str, ...] = ("codex", "agy")

#: The registry/`examples` fields a prohibited value may hide in. `model` and
#: `provider` are the routing surface; `harness`, `id` and `command` are the
#: invocation surface; `base_url` is the endpoint. Wire-format fields
#: (`system_prompt_format`, `tool_schema`) are deliberately **not** scanned: they
#: name a JSON shape (`anthropic-messages`), not a vendor, and a non-Claude model
#: reached through an Anthropic-compatible gateway is a protocol choice.
SCANNED_FIELDS: Tuple[str, ...] = ("id", "harness", "command", "model",
                                   "provider", "api_backend", "api_base", "base_url",
                                   "llm", "provider_id", "model_id", "phase_models")

_SEGMENT_SPLIT = re.compile(r"[^A-Za-z0-9]+")

#: Characters that cannot appear in a fenced body. `Cc` is control (`\n`, `\t`
#: and `\r` are kept), `Cf` is format (`U+200B` zero-width space, `U+202E`
#: right-to-left override, `U+2066` isolate). A model reading a draft never needs
#: them, and they are the cheapest way to hide an instruction in plain sight.
_KEEP_FORMAT = frozenset("\n\t\r")


def segments(text: Any) -> List[str]:
    """The lower-cased alphanumeric segments of a name or a command."""
    return [part for part in _SEGMENT_SPLIT.split(str(text or "").lower()) if part]


def prohibited_name(text: Any) -> str:
    """The prohibited identifier `text` names, or ``""``.

    Total over every input: a non-string is coerced, an empty value names
    nothing. A segment matches when it *is* a prohibited segment or *begins*
    with one, so `claude-code`, `claudecode` and `anthropic-ai` all match while
    a path such as `skills/claude-notes` matches too — see the module docstring:
    there is no active `.claude` path in this tree, so the strict rule costs
    nothing and a looser one would be a hole.
    """
    parts = segments(text)
    for part in parts:
        for banned in PROHIBITED_SEGMENTS:
            if part == banned or part.startswith(banned):
                return banned
    # A retired name is a whole segment. A substring rule would read the
    # letters of `agy` inside `agency`, which is the kind of false positive
    # that teaches an operator to ignore the gate.
    for name in RETIRED_NAMES:
        if len(segments(name)) == 1 and name in parts:
            return name
    return ""


def prohibited_command(command: Any) -> List[str]:
    """Every prohibited identifier a command string or argv names.

    A command is a *shell* string in `agents.yaml` (`"zsh -c 'source ~/.zshrc;
    deepseek-flash-claudecode'"`), so tokenising on whitespace is not enough:
    the inner invocation sits inside one argv element. The check therefore scans
    the whole string and each token separately, and returns each hit once.
    """
    if command is None:
        return []
    if isinstance(command, (list, tuple)):
        candidates = [str(part) for part in command]
    else:
        candidates = [str(command)]
    found: List[str] = []
    for candidate in candidates:
        # Whole-string first: it sees `...; deepseek-flash-claudecode` inside a
        # single `-c` argument, which per-token scanning would miss.
        hit = prohibited_name(candidate)
        if hit and hit not in found:
            found.append(hit)
        for token in candidate.replace(";", " ").split():
            hit = prohibited_name(token)
            if hit and hit not in found:
                found.append(hit)
    return found


def prohibited_model(model: Any) -> str:
    """The prohibited family a model id belongs to, or ``""``.

    `claude-sonnet-4-5`, `anthropic/claude-3-5-sonnet`, `us.anthropic.claude-3`
    and a bare `claude` all answer ``"claude"``. A model id that names no vendor
    (``"deepseek-chat"``) answers ``""``.
    """
    for part in segments(model):
        if part in PROHIBITED_SEGMENTS or part.startswith("claude"):
            return "claude" if part.startswith("claude") else part
    return ""


def prohibited_provider(provider: Any) -> str:
    """The prohibited family a provider id or endpoint host belongs to."""
    return prohibited_model(provider)


def prohibited_record(record: Mapping[str, Any]) -> List[Dict[str, str]]:
    """Every prohibited value in one registry/provider record, named by field."""
    hits: List[Dict[str, str]] = []
    for field in SCANNED_FIELDS:
        if field not in record:
            continue
        value = record.get(field)
        if field == "command":
            for name in prohibited_command(value):
                hits.append({"field": field, "value": name})
            continue
        # A *model* id is scanned for the excluded vendor family, not for a
        # retired harness name. `openai/gpt-5.3-codex` is a model; `codex` is a
        # retired harness id. Refusing the first because the second was retired
        # would reject a legitimate route, which is the false-positive direction
        # that teaches an operator to ignore the gate.
        name = (prohibited_model(value)
                if field in ("model", "model_id", "phase_models")
                else prohibited_name(value))
        if name:
            hits.append({"field": field, "value": str(value)[:120]})
    return hits


#: Wire-format identifiers that legitimately carry the vendor's name. They
#: describe a *JSON shape*, not a vendor: `anthropic-messages` is the message
#: envelope an OpenAI-compatible gateway may speak, and a non-Claude model
#: reached through such a gateway is a protocol choice. These are allowed in
#: **prose only** — a `provider`, `model`, `harness` or `command` field that names
#: one of them is still refused, because a field carries an identity, not a
#: shape.
ALLOWED_PROTOCOL_TOKENS: Tuple[str, ...] = ("anthropic-messages", "anthropic-native",
                                           "anthropic-xml", "anthropic-version",
                                           "anthropic_version")

#: Boundaries are "not another letter or digit", not "not another word
#: character". A hyphen joins a vendor to its family (`claude-opus`,
#: `deepseek-pro-claude`) and an underscore joins a vendor to a credential
#: (`ANTHROPIC_API_KEY`); excluding both from the boundary meant the scan could
#: not see the two forms that matter most.
_PROTOCOL_SPAN = re.compile(
    r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(t) for t in ALLOWED_PROTOCOL_TOKENS)
    + r")(?![A-Za-z0-9])", re.IGNORECASE)

_ACTIVE_PATTERN = re.compile(
    r"(?<![A-Za-z0-9])(" + "|".join(re.escape(n) for n in PROHIBITED_NAMES) + r")(?![A-Za-z0-9])",
    re.IGNORECASE)


def scan_prose(text: Any) -> List[str]:
    """Prohibited identifiers in free text, in first-appearance order.

    Whole-token matching, so prose that says "declauded" is not a hit and prose
    that says `claude-opus` is. Wire-format tokens (`anthropic-messages` and its
    siblings) are removed before the scan: a document that names the message
    envelope has not named a vendor.

    This is what the audit scripts and the spec linter call; it reports, it does
    not decide policy.
    """
    body = _PROTOCOL_SPAN.sub(" ", str(text or ""))
    seen: List[str] = []
    for match in _ACTIVE_PATTERN.finditer(body):
        name = match.group(1).lower()
        if name not in seen:
            seen.append(name)
    return seen


def redact(text: str) -> str:
    """`text` with every prohibited identifier replaced by a purge marker.

    Wire-format tokens are carried through unchanged: they are protected by a
    placeholder before the substitution and restored after it, so redacting a
    document cannot turn a message-envelope name into a purge marker.
    """
    protected: List[str] = []

    def _park(match: "re.Match") -> str:
        protected.append(match.group(0))
        return "\x00protocol%d\x00" % (len(protected) - 1)

    body = _PROTOCOL_SPAN.sub(_park, str(text or ""))
    body = _ACTIVE_PATTERN.sub(lambda m: "[REMOVED:%s]" % m.group(1).lower(), body)
    for index, token in enumerate(protected):
        body = body.replace("\x00protocol%d\x00" % index, token)
    return body


# ── independence: models, not harnesses ───────────────────────────────────
#: Values that occupy the `model` field without naming a model. Counting one as
#: a family would let a pool report two families while one of them is the word
#: "auto"; the honest answer is `unknown`, which `assess_pool` refuses to call
#: diverse.
UNATTRIBUTED_MODEL_IDS: frozenset = frozenset({
    "", "auto", "default", "unknown", "none", "any", "model", "same",
    "current", "dynamic",
})


def model_family(model: Any) -> str:
    """The family a model id belongs to: its first name segment.

    `deepseek-chat`, `deepseek-reasoner` and `deepseek/deepseek-flash` are one
    family (`deepseek`); `gpt-5` and `gpt-4o-mini` are one family (`gpt`);
    `qwen2.5-coder-32b` is `qwen2`. Two models of one family share weights
    lineage and training, so a poisoned family is a poisoned quorum.

    An empty model id, or a placeholder such as `auto`, yields ``""``: the
    caller reports `unknown`, never a family it invented.
    """
    raw = str(model or "").strip()
    if raw.lower() in UNATTRIBUTED_MODEL_IDS:
        return ""
    parts = segments(raw.split(":")[0])
    for part in parts:
        if part in ("us", "eu", "global", "models", "v1", "api"):
            continue
        return part
    return ""


def model_from_command(command: Any) -> str:
    """The model a CLI command declares on its own command line, or ``""``.

    A harness such as `opencode run --model deepseek/deepseek-flash` names its
    model in the argv rather than in a provider record. Independence is counted
    from the model, so the argv has to be readable: otherwise six CLIs that all
    pass `--model deepseek-flash` would report six unknown routes and one family
    would go unnoticed.

    Recognised spellings are `--model X`, `--model=X`, `-m X` and `-m=X`.
    Anything else answers ``""`` — a guess here would be a family the pool does
    not have.
    """
    if command is None:
        return ""
    tokens = [str(part) for part in
              (command if isinstance(command, (list, tuple)) else [command])]
    flat: List[str] = []
    for token in tokens:
        flat.extend(token.replace(";", " ").split())
    for index, token in enumerate(flat):
        for flag in ("--model=", "-m=", "--model", "-m"):
            if token == flag and index + 1 < len(flat):
                return flat[index + 1].strip("'\"")
            if token.startswith(flag) and len(token) > len(flag):
                return token[len(flag):].strip("'\"")
    return ""


def route_key(record: Mapping[str, Any]) -> str:
    """The endpoint a member reaches, for the route count.

    The `base_url` netloc **first**, because that is the door a poisoned
    response actually comes through; two provider ids over one gateway are one
    endpoint. The provider id is the fallback when no URL is declared. The port
    is kept: two local servers on `127.0.0.1` are different routes only if their
    ports differ. Never the model: the family is reported separately, because
    one family reached over two routes is still one family.
    """
    url = str(record.get("base_url") or "").strip()
    if url:
        try:
            parsed = urlsplit(url if "://" in url else "//" + url)
            host = (parsed.netloc or "").lower()
            if host:
                return host
        except ValueError:
            pass
        return url.lower()
    provider = str(record.get("provider") or record.get("api_backend") or "").strip().lower()
    return provider or "unknown"


def assess_pool(rows: Sequence[Mapping[str, Any]],
                min_families: int = 2) -> Dict[str, Any]:
    """Independence of a frozen pool, measured per model family.

    ``rows`` are the members actually dispatched, each ``{"harness", "provider",
    "model", "base_url"}`` (a member may carry only a harness; an absent route is
    `unknown`, reported as such). ``min_families`` is the policy floor the caller
    will apply, so the reported verdict and the withheld reason cannot disagree
    when an operator sets a floor other than the default two.

    The verdict is one of:

    * ``prohibited`` — a member names an excluded vendor. Nothing else matters;
    * ``monoculture`` — the pool reaches fewer than ``min_families`` model
      families. It can still run and verify; it cannot claim adversarial
      convergence;
    * ``unattributed`` — enough families are declared, but at least one member
      declares no model. Its route cannot be counted, so the pool's independence
      is unmeasured rather than proven;
    * ``diverse`` — every member is attributed and the floor is met.

    ``independent`` is the number of distinct families, which is the number a
    convergence gate may compare against its floor. It is intentionally *not*
    the number of members. A member with no model used to be silently ignored,
    which let two declared families and four unknown cells report ``diverse`` —
    exactly the claim this function exists to refuse.
    """
    members: List[str] = []
    families: Dict[str, List[str]] = {}
    routes: Dict[str, List[str]] = {}
    unknown: List[str] = []
    prohibited: List[Dict[str, str]] = []
    for row in rows or ():
        if not isinstance(row, Mapping):
            continue
        harness = str(row.get("harness") or row.get("id") or "")
        members.append(harness)
        model = str(row.get("model") or "")
        family = model_family(model)
        if family:
            families.setdefault(family, []).append(harness)
        else:
            unknown.append(harness)
        routes.setdefault(route_key(row), []).append(harness)
        for hit in prohibited_record(row):
            prohibited.append(dict(hit, harness=harness))

    independent = len(families)
    undeclared = len(unknown)
    floor = max(0, int(min_families))
    if prohibited:
        verdict, reason = "prohibited", "a member names an excluded vendor"
    elif len(members) < 2:
        verdict, reason = "diverse", "a single-member pool makes no convergence claim"
    elif independent == 0:
        verdict = "monoculture"
        reason = ("no member declares a model, so independence cannot be counted; "
                  "bind each cell to a provider record that names one")
    elif independent < floor:
        verdict = "monoculture"
        if undeclared:
            reason = ("%d of %d members declare no model, and the attributed cells "
                      "reach only %d model family: bind the undeclared cells to a "
                      "provider record (Settings > Providers & routing)"
                      % (undeclared, len(members), independent))
        else:
            reason = ("members reach %d model families, below the configured floor "
                      "of %d" % (independent, floor))
    elif undeclared:
        verdict = "unattributed"
        reason = ("%d of %d members declare no model, so their independence cannot "
                  "be measured: bind every undeclared cell to a provider record "
                  "(Settings > Providers & routing)"
                  % (undeclared, len(members)))
    else:
        verdict, reason = "diverse", "members reach %d model families" % independent
    return {"members": len(members),
            "member_ids": members,
            "attributed_count": len(members) - undeclared,
            "independent": independent,
            "min_families": floor,
            "families": {name: sorted(h) for name, h in sorted(families.items())},
            "routes": {name: sorted(h) for name, h in sorted(routes.items())},
            "route_count": len(routes),
            "unknown_model": sorted(unknown),
            "unattributed": sorted(unknown),
            "prohibited": prohibited,
            "claude_free": not prohibited,
            "verdict": verdict,
            "reason": reason}


# ── drafts: near-identical is one draft ───────────────────────────────────
#: Token count used for the shingle set. A draft is bounded before it is
#: compared so two 1M-character drafts cannot make the comparison quadratic in
#: the wrong variable; the head of a draft is where its claim is.
SHINGLE_TOKENS = 4000
SHINGLE_SIZE = 4
#: Default Jaccard above which two drafts are one opinion. 0.9 is high on
#: purpose: a paraphrase is not a copy, and calling every paraphrase a duplicate
#: would discount a working pool for no reason.
DUPLICATE_THRESHOLD = 0.9
#: A draft shorter than this is not a draft. 40 characters is below one sentence
#: of substance and above an error banner.
MIN_DRAFT_CHARS = 40


def _tokens(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", str(text or "").lower())


def shingles(text: str) -> frozenset:
    """A set of `SHINGLE_SIZE`-token shingles over the draft's head."""
    words = _tokens(text)[:SHINGLE_TOKENS]
    if len(words) < SHINGLE_SIZE:
        return frozenset()
    return frozenset(tuple(words[i:i + SHINGLE_SIZE])
                     for i in range(len(words) - SHINGLE_SIZE + 1))


def similarity(left: str, right: str) -> float:
    """Jaccard similarity of two drafts' shingle sets. 0.0 when either is empty."""
    a, b = shingles(left), shingles(right)
    if not a or not b:
        return 0.0
    union = len(a | b)
    return round(len(a & b) / union, 4) if union else 0.0


def assess_drafts(texts: Mapping[str, str],
                  threshold: float = DUPLICATE_THRESHOLD) -> Dict[str, Any]:
    """Duplicate and insubstantial drafts, and the independent count they leave.

    ``independent`` is the size of a greedy maximal set of pairwise-distinct
    drafts, taking harnesses in sorted order so the answer is deterministic. Two
    drafts at or above ``threshold`` are one opinion; the second is reported as
    a duplicate of the first, which is the sentence an operator needs.

    A pool of one draft is ``independent: 1``: the field is a count, not a
    judgement, and the caller applies its floor.
    """
    names = sorted(str(name) for name in (texts or {}))
    empty = [name for name in names if len(str(texts.get(name) or "").strip()) < MIN_DRAFT_CHARS]
    # Shingle once per draft. The pairwise comparison is O(n^2); recomputing the
    # shingle set inside it made the constant O(tokens) too, and a batch of
    # twenty drafts paid for the same 4,000-token tokenisation forty times.
    sets = {name: shingles(texts.get(name, "")) for name in names}

    def _score(left: str, right: str) -> float:
        a, b = sets.get(left) or frozenset(), sets.get(right) or frozenset()
        union = len(a | b)
        return round(len(a & b) / union, 4) if union else 0.0

    pairs: List[Dict[str, Any]] = []
    for i, left in enumerate(names):
        for right in names[i + 1:]:
            score = _score(left, right)
            if score >= float(threshold):
                pairs.append({"a": left, "b": right, "similarity": score})
    kept: List[str] = []
    for name in names:
        if name in empty:
            continue
        if all(_score(name, other) < float(threshold) for other in kept):
            kept.append(name)
    return {"drafts": len(names),
            "insubstantial": sorted(empty),
            "duplicates": pairs,
            "independent": len(kept),
            "independent_ids": kept,
            "threshold": float(threshold)}


# ── critique coverage: silence is not agreement ───────────────────────────
COVERAGE_COVERED = "covered"
COVERAGE_SILENT = "silent"
COVERAGE_UNPARSEABLE = "unparseable"
COVERAGE_UNVERIFIED = "unverified"
COVERAGE_NO_DRAFT = "no_draft"

#: The smallest span a no-objection critique must quote from the draft. Five
#: tokens is enough that a canned "NO_OBJECTIONS" cannot satisfy it by accident
#: and short enough that a real one-sentence finding passes.
RECEIPT_TOKENS = 5


def _shares_span(text: str, draft: str) -> bool:
    """True when `text` quotes one `RECEIPT_TOKENS`-token span of `draft`."""
    words = _tokens(text)
    draft_words = _tokens(draft)
    if len(words) < RECEIPT_TOKENS or len(draft_words) < RECEIPT_TOKENS:
        return False
    spans = {tuple(draft_words[i:i + RECEIPT_TOKENS])
             for i in range(len(draft_words) - RECEIPT_TOKENS + 1)}
    return any(tuple(words[i:i + RECEIPT_TOKENS]) in spans
               for i in range(len(words) - RECEIPT_TOKENS + 1))


def classify_critique(returncode: int, stdout: str, objections: int,
                      draft: str = "") -> str:
    """What one critique attempt actually delivered.

    Four outcomes, and three of them are not agreement:

    * ``covered`` — a zero exit, non-empty stdout and a parseable verdict: either
      the literal `NO_OBJECTIONS` or at least one `OBJECTION:` line;
    * ``silent`` — the process failed or wrote nothing. Today the engine reads
      this as "no objections" and converges, which is the defect this function
      exists to name;
    * ``unparseable`` — it answered, but not in the contract's shape. A model
      that rambles about the weather has not agreed with the draft;
    * ``no_draft`` — it had nothing to critique, so it is out of scope.
    """
    body = str(stdout or "").strip()
    if int(returncode or 0) != 0:
        return COVERAGE_SILENT
    if not body:
        return COVERAGE_SILENT
    if int(objections or 0) > 0:
        return COVERAGE_COVERED
    # The contract is "either the single line NO_OBJECTIONS, or one objection
    # per line". A substring match would read a refusal such as "I will not say
    # NO_OBJECTIONS" as agreement. The marker therefore has to be the only
    # non-empty line; trailing punctuation is tolerated because a sentence-ending
    # period is not a second opinion.
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    no_objection_line = False
    for line in lines:
        normalised = re.sub(r"[^A-Z0-9_]+", "", line.upper())
        if normalised == "NO_OBJECTIONS":
            no_objection_line = True
            break
    if no_objection_line:
        # A no-objection claim is the one answer that can be produced without
        # reading anything. When the caller supplies the draft, require a
        # five-token span from it somewhere in the answer: a read receipt, not
        # a proof of reasoning. A direct call with no draft keeps the old shape.
        if not str(draft or "").strip() or _shares_span(body, str(draft)):
            return COVERAGE_COVERED
        return COVERAGE_UNVERIFIED
    return COVERAGE_UNPARSEABLE


def critique_coverage(attempts: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """Per-member critique outcomes and whether the round is covered.

    ``attempts`` are ``{"harness", "returncode", "stdout", "objections",
    "has_draft", "draft"}``. A member without a draft is out of scope: it had
    nothing to answer, and requiring it would invent a failure. ``draft`` is
    the text the critic was given; a no-objection answer must quote a span of it
    or it is `unverified`, not agreement.

    ``covered`` is True only when **every** draft-bearing member is ``covered``.
    That is the whole point: one silent critic makes the round's empty objection
    list meaningless, and the caller must withhold convergence rather than read
    the silence as consent.
    """
    rows: List[Dict[str, Any]] = []
    silent: List[str] = []
    unparseable: List[str] = []
    unverified: List[str] = []
    for attempt in attempts or ():
        if not isinstance(attempt, Mapping):
            continue
        harness = str(attempt.get("harness") or "")
        if attempt.get("has_draft") is False:
            state = COVERAGE_NO_DRAFT
        else:
            state = classify_critique(int(attempt.get("returncode") or 0),
                                      str(attempt.get("stdout") or ""),
                                      int(attempt.get("objections") or 0),
                                      str(attempt.get("draft") or ""))
        rows.append({"harness": harness, "state": state,
                     "objections": int(attempt.get("objections") or 0)})
        if state == COVERAGE_SILENT:
            silent.append(harness)
        elif state == COVERAGE_UNPARSEABLE:
            unparseable.append(harness)
        elif state == COVERAGE_UNVERIFIED:
            unverified.append(harness)
    in_scope = [row for row in rows if row["state"] != COVERAGE_NO_DRAFT]
    covered = bool(in_scope) and all(row["state"] == COVERAGE_COVERED for row in in_scope)
    reason = ""
    if not in_scope:
        # No critique was in scope. That is the shape of a one-member mode, and
        # the caller's existing quorum rule already refuses convergence there.
        covered = False
        reason = "no critique was in scope"
    elif silent:
        reason = "a critic produced no answer: %s" % ", ".join(sorted(silent))
    elif unparseable:
        reason = "a critic answered outside the contract: %s" % ", ".join(sorted(unparseable))
    elif unverified:
        reason = ("a critic claimed no objections without quoting the draft: %s"
                  % ", ".join(sorted(unverified)))
    return {"attempts": len(rows), "in_scope": len(in_scope),
            "applicable": True,
            "covered": covered, "rows": rows,
            "silent": sorted(silent), "unparseable": sorted(unparseable),
            "unverified": sorted(unverified),
            "reason": reason}


# ── untrusted content: fencing and neutralisation ─────────────────────────
#: Markers the runner or a prompt consumer parses. A peer draft that contains
#: one is quoting, not instructing; `neutralise` makes that visible.
CONTROL_MARKERS: Tuple[str, ...] = (
    "OBJECTION:", "NO_OBJECTIONS", "CANDIDATE:", "PHASE:", "ROLE:", "OUTPUT:",
    "PHASE", "ROLE", "OUTPUT", "SYSTEM:", "SYSTEM", "INSTRUCTIONS",
    "<<<TASK", "TASK>>>", "<<<UNTRUSTED", "<<<END UNTRUSTED")

_MARKER_LINE = re.compile(
    r"(?im)^[ \t]*(?:" + "|".join(re.escape(m) for m in CONTROL_MARKERS) + r")")

#: The fence's own delimiters. `neutralise` must see these even when they appear
#: inside a draft: otherwise a peer body can close the span that carries it and
#: have the text after the marker read as prompt structure. The pattern is
#: case-insensitive because a model reading the prompt does not care about the
#: case of a delimiter.
_FENCE_MARKER = re.compile(r"(?i)<<<[ \t]*(?:END[ \t]+)?UNTRUSTED")


def strip_format_chars(text: str) -> str:
    """Remove control and format characters except newline, tab and return.

    Zero-width spaces, bidi overrides and isolate marks have no place in a
    research draft. They are also the cheapest channel for hiding an instruction
    inside text that another model will read, so they are dropped rather than
    reported: there is no legitimate use to preserve.
    """
    out = []
    for char in str(text or ""):
        # U+2028/U+2029 are line and paragraph separators. A model reads them
        # as line breaks, but `_MARKER_LINE` matches after `\n`; removing them
        # would join `SYSTEM:` to the previous line and remove the demotion.
        # Normalising them to `\n` keeps the reader's line structure and the
        # writer's marker check aligned.
        if char in ("\u2028", "\u2029"):
            out.append("\n")
            continue
        category = unicodedata.category(char)
        if category in ("Cc", "Cf") and char not in _KEEP_FORMAT:
            continue
        out.append(char)
    return "".join(out)


def neutralise(text: str) -> str:
    """A peer body with its structural markers demoted to quoted text.

    Each line that begins with a control marker is prefixed with `"> "`. Then
    every remaining fence delimiter is escaped, including one embedded in the
    middle of a line: the body must not be able to close the `<<<UNTRUSTED …>>>`
    span that carries it. The content is unchanged and recoverable; what changes
    is that a reader (human or model) sees a quotation instead of a directive.
    This is the defence against one member addressing another through the prompt
    that carries its draft.
    """
    body = strip_format_chars(text)
    body = _MARKER_LINE.sub(lambda match: "> " + match.group(0).lstrip(), body)

    def _escape_fence(match: "re.Match") -> str:
        before = body[max(0, match.start() - 2):match.start()]
        # A line-start marker was already demoted above; adding a backslash to
        # it would be noise. Every other occurrence is escaped so the token can
        # no longer be read as `<<<END UNTRUSTED>>>`.
        if before == "> " or before.endswith("\\"):
            return match.group(0)
        return "\\" + match.group(0)

    return _FENCE_MARKER.sub(_escape_fence, body)


def control_marker_hits(text: str) -> List[str]:
    """The structural markers a body contains, after invisible characters drop.

    A caller uses this to record an attempt (`verifier_injection`) rather than
    to decide policy: `neutralise` already removed the marker's power. The list
    is sorted and de-duplicated so a ledger row is stable.
    """
    body = strip_format_chars(text)
    return sorted({match.group(0).strip().upper()
                   for match in _MARKER_LINE.finditer(body)})


#: One path component: letters, digits, dot, hyphen and underscore. A harness id
#: is used as a filename and as a fence label, so a slash, a newline or a `>>>`
#: in it is not a cosmetic problem.
_SAFE_COMPONENT = re.compile(r"[^A-Za-z0-9_.-]+")


def safe_component(value: Any, limit: int = 64) -> str:
    """A filesystem- and prompt-safe name, never an empty string.

    `..` and `/` cannot survive: the separators become `_`, and leading and
    trailing dots are removed. An empty result is `unnamed`, because a caller
    that interpolates this into a path must always get a component.
    """
    cleaned = _SAFE_COMPONENT.sub("_", str(value or "")).strip("._")
    return cleaned[:max(1, int(limit))] or "unnamed"


def fence(text: str, origin: str = "", limit: Optional[int] = None) -> str:
    """Wrap one untrusted body in a marked data span.

    The marker names the origin so a later reader can attribute the body, and
    states the rule in words: everything inside is data. A `limit` truncates the
    body before the closing marker so the span is always well formed.
    """
    body = neutralise(text)
    if limit is not None and int(limit) > 0:
        body = body[:int(limit)]
    # The label is part of the prompt's structure. An origin carrying `>>>`,
    # a newline or a control character would let a caller (or a registry field
    # used as an origin) forge the closing marker, so it is reduced to the
    # characters a harness name can legitimately contain.
    safe_origin = re.sub(r"[^A-Za-z0-9_. -]+", " ", str(origin or ""))
    safe_origin = re.sub(r"\s+", " ", safe_origin).strip()[:60]
    label = (" UNTRUSTED %s" % safe_origin).strip() if safe_origin else " UNTRUSTED"
    return "<<<%s>>>\n%s\n<<<END UNTRUSTED>>>" % (label, body)


# ── the artifact chain ────────────────────────────────────────────────────
GENESIS = "0" * 64
CHAIN_FILE = "chain.jsonl"


def _digest(payload: Mapping[str, Any]) -> str:
    canonical = json.dumps(dict(payload), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def file_digest(path: Any) -> str:
    """SHA-256 of a file, or ``""`` when it cannot be read."""
    try:
        handle = hashlib.sha256()
        with Path(str(path)).open("rb") as stream:
            for chunk in iter(lambda: stream.read(65536), b""):
                handle.update(chunk)
        return handle.hexdigest()
    except OSError:
        return ""


class ArtifactChain:
    """An append-only hash chain over the artifacts one task wrote.

    Each row commits to the previous row, so an edit, a deletion or a reorder
    after the fact leaves a row whose `prev` no longer matches. The chain does
    not prevent a process with write access from touching a draft — a user-space
    program cannot promise that — it makes the touch **provable**, and a run
    whose chain does not verify cannot report a verification pass.

    The file is `tasks/<id>/ledger/chain.jsonl`; one row per artifact:

        {"seq": 1, "at": 1794…, "kind": "draft", "id": "r1-generate-pi",
         "sha256": "<digest of the artifact>", "prev": "<digest of row 0>"}
    """

    def __init__(self, task_dir: Path):
        self.task_dir = Path(task_dir)
        self.path = self.task_dir / "ledger" / CHAIN_FILE

    # -- reading --------------------------------------------------------
    def rows(self) -> List[Dict[str, Any]]:
        """Every readable row, in file order. A malformed line is kept as `{}`.

        Keeping the line count is what lets `verify` say *where* the chain broke
        instead of reporting a shorter chain as a clean one.
        """
        out: List[Dict[str, Any]] = []
        try:
            text = self.path.read_text(encoding="utf-8")
        except OSError:
            return out
        for line in text.splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError:
                row = {}
            out.append(row if isinstance(row, dict) else {})
        return out

    def head(self) -> str:
        """The newest row's digest, or the genesis value on an empty chain."""
        rows = self.rows()
        return str(rows[-1].get("_digest") or GENESIS) if rows else GENESIS

    # -- writing --------------------------------------------------------
    def append(self, kind: str, ident: str, sha256: str = "") -> Dict[str, Any]:
        """Append one row. `sha256` is the artifact digest; `""` means unreadable.

        The row is written with `O_APPEND`, so two writers cannot interleave a
        partial line, and it lands before the caller returns: a chain that lags
        the artifact is a chain that cannot be checked in a crash.
        """
        rows = self.rows()
        seq = len(rows) + 1
        prev = str(rows[-1].get("_digest") or GENESIS) if rows else GENESIS
        body = {"seq": seq, "at": round(time.time(), 6), "kind": str(kind),
                "id": str(ident), "sha256": str(sha256), "prev": prev}
        row = dict(body, _digest=_digest(body))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = (json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
        handle = os.open(str(self.path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(handle, line)
        finally:
            os.close(handle)
        return row

    def append_file(self, kind: str, ident: str, path: Any) -> Dict[str, Any]:
        """Digest one file and append its row."""
        return self.append(kind, ident, file_digest(path))

    def seal(self) -> Dict[str, Any]:
        """Commit to everything written so far, as one final row.

        A hash chain has one row nobody has committed to: the last one. A seal is
        an extra row whose `sha256` is the digest of its predecessor, so editing
        any earlier row breaks the seal. The seal's own digest is copied into
        `result.json`, which makes the seal the *only* row an editor would also
        have to rewrite — and rewriting the result is the edit the operator
        holds a copy of. That is the honest boundary of a user-space chain, and
        `docs/harness_trust.md` states it in the same words.
        """
        rows = self.rows()
        if not rows:
            return self.append("seal", "empty", GENESIS)
        return self.append("seal", "chain-%d" % len(rows),
                           str(rows[-1].get("_digest") or GENESIS))

    # -- verification ---------------------------------------------------
    def verify(self) -> Dict[str, Any]:
        """Re-compute the chain. ``ok`` is False for any broken link or edit.

        Three failures are distinguished because they need three different
        responses: a row whose own digest does not match was rewritten, a row
        whose `prev` does not match its predecessor was inserted or reordered,
        and a row whose artifact digest no longer matches the file on disk was
        edited after the fact.
        """
        rows = self.rows()
        if not rows:
            return {"ok": True, "entries": 0, "broken_at": None,
                    "reason": "no artifacts were chained",
                    "artifact_mismatch": [], "missing": [], "head": GENESIS}
        prev = GENESIS
        mismatch: List[str] = []
        missing: List[str] = []
        mismatch_at: Optional[int] = None
        for index, row in enumerate(rows, 1):
            if not row:
                return {"ok": False, "entries": len(rows), "broken_at": index,
                        "reason": "row %d is not readable JSON" % index,
                        "artifact_mismatch": mismatch, "head": prev}
            try:
                declared_seq = int(row.get("seq"))
            except (TypeError, ValueError):
                return {"ok": False, "entries": len(rows), "broken_at": index,
                        "reason": "row %d declares an unreadable seq %r"
                                  % (index, row.get("seq")),
                        "artifact_mismatch": mismatch, "head": prev}
            if declared_seq != index:
                return {"ok": False, "entries": len(rows), "broken_at": index,
                        "reason": "row %d declares seq %r" % (index, row.get("seq")),
                        "artifact_mismatch": mismatch, "head": prev}
            if str(row.get("prev") or "") != prev:
                return {"ok": False, "entries": len(rows), "broken_at": index,
                        "reason": "row %d does not follow its predecessor" % index,
                        "artifact_mismatch": mismatch, "head": prev}
            body = {key: row.get(key) for key in
                    ("seq", "at", "kind", "id", "sha256", "prev")}
            if _digest(body) != str(row.get("_digest") or ""):
                return {"ok": False, "entries": len(rows), "broken_at": index,
                        "reason": "row %d was rewritten after it was written" % index,
                        "artifact_mismatch": mismatch, "head": prev}
            recorded = str(row.get("sha256") or "")
            kind = str(row.get("kind") or "")
            if kind == "seal":
                # A seal commits to its predecessor. If they disagree, a row
                # before the seal was replaced by one that hashes to itself.
                if recorded != prev:
                    return {"ok": False, "entries": len(rows), "broken_at": index,
                            "reason": "seal %d does not commit to the chain it closes" % index,
                            "artifact_mismatch": mismatch, "head": prev}
            elif recorded and kind not in NON_FILE_KINDS:
                on_disk = self._artifact_digest(str(row.get("id") or ""))
                if not on_disk:
                    # A chained artifact that is gone. Reported, not fatal: a task
                    # directory may be tidied after a run, and a deletion is a
                    # different act from an edit. `ok` means "every chained
                    # artifact that still exists is the one that was chained".
                    missing.append(str(row.get("id") or ""))
                elif on_disk != recorded:
                    mismatch.append(str(row.get("id") or ""))
                    if mismatch_at is None:
                        mismatch_at = index
            prev = str(row.get("_digest") or "")
        return {"ok": not mismatch, "entries": len(rows), "broken_at": mismatch_at,
                "reason": "" if not mismatch else
                          "an artifact changed after it was chained",
                "artifact_mismatch": mismatch, "missing": missing, "head": prev}

    def _artifact_digest(self, ident: str) -> str:
        """The digest of the file a row names, resolved relative to the task dir.

        An id that is not a path inside the task directory answers ``""``: the
        chain reports it as unverifiable, never as intact.
        """
        if not ident or os.path.isabs(ident):
            return ""
        candidate = (self.task_dir / ident).resolve()
        try:
            candidate.relative_to(self.task_dir.resolve())
        except ValueError:
            return ""
        return file_digest(candidate)


# ── the harness binary ──────────────────────────────────────────────────────
#: The largest file whose digest is taken. A harness is a program; a 1 GB blob on
#: that path is a finding in itself, and reading it would make every run slower
#: for no evidence.
EXECUTABLE_MAX_BYTES = 256 * 1024 * 1024

BINARY_INDEX_FILE = "harness_binaries.json"

#: The first executable a command names. A string command is tokenised on
#: whitespace; a list command is used as given. `""` when nothing resolves — an
#: unresolvable binary is reported as unknown, never as unchanged.
def executable_path(command: Any) -> str:
    """The filesystem path of the first executable ``command`` names, or ``""``.

    A command such as `zsh -c 'source ~/.zshrc; tool'` names the *shell* first, so
    the identity this returns is the shell's. That is stated rather than guessed
    at: a wrapper's identity is what the run can see, and inventing the inner
    binary from a quoted string would be a resolution rule this module cannot
    guarantee.
    """
    if command is None:
        return ""
    if isinstance(command, (list, tuple)):
        tokens = [str(part) for part in command]
    else:
        tokens = str(command).split()
    for token in tokens:
        candidate = token.strip("'\"")
        if not candidate or "=" in candidate and not candidate.startswith("/"):
            # `FOO=bar cmd` — the assignment is not the executable.
            continue
        resolved = shutil.which(candidate) if not os.path.isabs(candidate) else candidate
        if resolved and os.path.isfile(resolved):
            return os.path.realpath(resolved)
    return ""


def _file_identity(target: str) -> Dict[str, Any]:
    """`{"path", "sha256", "size"}` for one path, or ``{}``."""
    try:
        size = os.path.getsize(target)
    except OSError:
        return {}
    if size > EXECUTABLE_MAX_BYTES:
        return {"path": target, "sha256": "", "size": int(size)}
    digest = file_digest(target)
    if not digest:
        return {}
    return {"path": target, "sha256": digest, "size": int(size)}


#: A shell builtin that may precede the real command in a `-c` body.
_SHELL_PREFIX = frozenset({"source", ".", "export", "cd", "set", "unset",
                           "eval", "exec", "command", "builtin"})


def _inner_executable(command: Any) -> str:
    """The first simple command inside a `sh -c '…'` wrapper, or ``""``.

    A wrapper such as `zsh -c 'source ~/.zshrc; tool'` names the shell first, so
    the outer digest is the shell's and a replaced `tool` was invisible. This is
    a best-effort parse of the `-c` body: split on shell separators, take the
    first token of each segment, skip a builtin prefix, and resolve. Variables,
    functions, aliases and command substitution answer ``""`` rather than a
    guessed path.
    """
    if command is None:
        return ""
    if isinstance(command, (list, tuple)):
        tokens = [str(part) for part in command]
    else:
        try:
            tokens = shlex.split(str(command))
        except ValueError:
            tokens = str(command).split()
    script = ""
    for index, token in enumerate(tokens):
        if token in ("-c", "--command", "--eval") and index + 1 < len(tokens):
            script = tokens[index + 1]
            break
    if not script:
        return ""
    for segment in re.split(r"(?:;|&&|\|\||\|)", script):
        words = segment.strip().split()
        if not words:
            continue
        first = words[0].strip("'\"")
        if first in _SHELL_PREFIX and len(words) > 1:
            first = words[1].strip("'\"")
        if not first or "=" in first and not first.startswith("/"):
            continue
        resolved = shutil.which(first) if not os.path.isabs(first) else first
        if resolved and os.path.isfile(resolved):
            return os.path.realpath(resolved)
    return ""


def declared_executable_path(declared: Any) -> str:
    """The path a roster `executable` field names, resolved like a shell.

    The field is a path or a command. A bare first token is resolved with
    `shutil.which`, so `executable: pi` and `executable: /opt/pi/bin/pi` name the
    same file the shell would run. A value that resolves to nothing answers
    ``""``: the identity then falls back to the command's own executable, and the
    missing declaration is visible as `declared` being absent from the record —
    never as a guessed path.
    """
    return executable_path(declared)


def executable_identity(command: Any = None, path: Any = "",
                        declared: Any = None) -> Dict[str, Any]:
    """`{"path", "sha256", "size"}` for one executable, or ``{}``.

    The digest is what makes a swapped binary visible between runs. An
    unreadable, oversized or missing file answers ``{}``: the index records that
    nothing was measured rather than a digest of nothing. A shell wrapper also
    carries `inner_path`/`inner_sha256`/`inner_size` for the first simple
    command in its `-c` body when that command resolves.

    `declared` is the roster's explicit `executable` field, a path or a command.
    When it resolves it is the primary identity: `path`/`sha256` name the
    declared program rather than the wrapper, the record carries
    `declared: true`, and any inner binary the wrapper body still parses is
    recorded beside it. A row without the field is measured exactly as before —
    the command's first executable, plus the inner binary of a `-c` body when
    that parses.
    """
    declared_path = executable_path(declared)
    target = declared_path or str(path or "") or executable_path(command)
    if not target:
        return {}
    identity = _file_identity(target)
    if not identity:
        return {}
    if declared_path:
        identity["declared"] = True
    inner = _inner_executable(command)
    if inner and (inner != target or declared_path):
        inner_identity = _file_identity(inner)
        if inner_identity:
            identity.update({"inner_path": inner_identity["path"],
                             "inner_sha256": inner_identity["sha256"],
                             "inner_size": inner_identity["size"]})
    return identity


def binary_drift(previous: Mapping[str, Any],
                 current: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """Every harness whose executable identity changed between two observations.

    Four kinds, because they need four responses: `changed` (a different binary
    on the same path), `inner_changed` (the shell stayed, the command it runs
    did), `appeared` (a harness that resolved for the first time), and
    `disappeared` (a path that no longer resolves). A harness recorded with no
    digest on either side is not drift — nothing was measured twice.
    """
    rows: List[Dict[str, Any]] = []
    for harness in sorted(set(previous or {}) | set(current or {})):
        before = (previous or {}).get(harness) or {}
        after = (current or {}).get(harness) or {}
        old, new = str(before.get("sha256") or ""), str(after.get("sha256") or "")
        old_inner = str(before.get("inner_sha256") or "")
        new_inner = str(after.get("inner_sha256") or "")
        if old == new and old_inner == new_inner:
            continue
        if old == new and old_inner != new_inner:
            # The shell did not change; the command it runs did. That is the
            # wrapper case configuration cannot see.
            kind = "inner_changed"
        elif not old:
            kind = "appeared"
        elif not new:
            kind = "disappeared"
        else:
            kind = "changed"
        rows.append({"harness": harness, "change": kind,
                     "before": dict(before), "after": dict(after)})
    return rows


def _state_dir(root: Any = None) -> Path:
    """The writable state directory.

    Mirrors `adverge/routing/provider_store.state_dir` rather than importing it:
    `integrity` is L2 and `routing` is a service layer, so a module-level import
    would be an upward edge the layer gate exists to refuse. The convention is one
    line — `ADVERGE_STATE_DIR`, else `workspace/provider_state` — and the owner of
    it is named here so the two cannot drift silently.
    """
    if root is not None:
        target = Path(str(root))
    else:
        target = Path(os.environ.get(
            "ADVERGE_STATE_DIR",
            str(checkout_root() / "workspace" / "provider_state")))
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError:
        return target
    return target


def load_binary_index(path: Any = None) -> Dict[str, Any]:
    """The last observed identity per harness. An unreadable index is empty."""
    target = Path(str(path)) if path else (_state_dir() / BINARY_INDEX_FILE)
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(payload, dict):
        return {}
    return {str(key): dict(value) for key, value in payload.items()
            if isinstance(value, dict)}


def save_binary_index(index: Mapping[str, Any], path: Any = None) -> Optional[Path]:
    """Write the index atomically. `None` when the directory is not writable.

    Two runs finishing at once both write; the last write wins. That is stated
    rather than locked, because the index is an observation and a lock would turn
    an observation into a failure mode.
    """
    target = Path(str(path)) if path else (_state_dir() / BINARY_INDEX_FILE)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        handle, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=".binaries-")
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(dict(index or {}), stream, indent=2, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, target)
        return target
    except OSError:
        return None


#: The completion marker beside :data:`BINARY_INDEX_FILE`. The index is an
#: observation of the harness pool at one moment; a run that dies between writing
#: its measurement and finishing leaves the narrowed file behind. The marker is
#: what distinguishes "the pool is this" from "a run that never finished said so".
INDEX_STATE_FILE = "harness_index_state.json"


def index_state_path(path: Any = None) -> Path:
    """Where the completion marker lives (`path` overrides the state directory)."""
    return Path(str(path)) if path else (_state_dir() / INDEX_STATE_FILE)


def load_index_state(path: Any = None) -> Dict[str, Any]:
    """The last writer's completion marker. An unreadable marker is ``{}``.

    ``{}`` is "no marker": the caller has no evidence either way and must not
    read it as either complete or incomplete.
    """
    target = index_state_path(path)
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dict(payload) if isinstance(payload, dict) else {}


def save_index_state(state: Mapping[str, Any], path: Any = None) -> Optional[Path]:
    """Write the completion marker atomically, like the index it describes."""
    target = index_state_path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        handle, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=".index-state-")
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(dict(state or {}), stream, indent=2, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, target)
        return target
    except OSError:
        return None


def stale_index_state(previous: Mapping[str, Any], run_id: str) -> bool:
    """Did a *different* run leave the marker incomplete?

    An absent marker is not stale: absence is the pre-marker state, and a new
    installation must not report a defect it never had. A marker that says
    ``complete: true`` is not stale whatever it says about the run. Everything
    else is a run that started and did not finish — the only state in which the
    narrowed index is not trustworthy.
    """
    if not previous:
        return False
    if previous.get("complete") is not False:
        return False
    return str(previous.get("run_id") or "") != str(run_id)


def begin_index_update(run_id: str, *, started_at: str = "",
                       path: Any = None) -> Dict[str, Any]:
    """Mark the index as incomplete for this run *before* it is measured.

    Returns ``{"stale", "previous", "state"}``. ``stale`` is the answer to the
    §24.6 question: a prior marker names a different run and says it never
    finished, so :func:`load_binary_index` must not be read as a complete
    observation. The caller re-measures and records the fact; nothing here
    deletes the file, because a deleted narrowed index would erase the evidence.
    """
    previous = load_index_state(path)
    state = {"run_id": str(run_id),
             "started_at": str(started_at or time.strftime(
                 "%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
             "complete": False}
    save_index_state(state, path)
    return {"stale": stale_index_state(previous, run_id),
            "previous": previous, "state": state}


def finish_index_update(run_id: str, measured: Mapping[str, Any], *,
                        started_at: str = "", path: Any = None,
                        completed_at: str = "") -> Optional[Path]:
    """Close the marker only on normal completion, recording the new measurement.

    A run that halts or is killed never reaches this call, so its marker keeps
    saying ``complete: false`` and the next run treats its index as narrowed.
    """
    return save_index_state(
        {"run_id": str(run_id), "started_at": str(started_at or ""),
         "complete": True,
         "completed_at": str(completed_at or time.strftime(
             "%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
         "measured": {str(name): dict(identity)
                      for name, identity in (measured or {}).items()
                      if isinstance(identity, Mapping)}},
        path)


def member_binaries(rows: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """The executable identity of every member in a pool report.

    `rows` are `{"harness", "command"}`. A row may also carry `executable`, the
    roster's declared inner binary; it is preferred over the command's first
    executable (see :func:`executable_identity`). A member whose command names
    nothing resolvable is absent from the result: an absent identity is not an
    unchanged one, and `binary_drift` reports the difference.
    """
    out: Dict[str, Any] = {}
    for row in rows or ():
        if not isinstance(row, Mapping):
            continue
        harness = str(row.get("harness") or "")
        identity = executable_identity(row.get("command"),
                                       declared=row.get("executable"))
        if harness and identity:
            out[harness] = identity
    return out


# ── the control plane: the gate a member must not be able to edit ──────────
#: The files that decide what *trusted* means. A harness runs as the same user as
#: the runner, so it can write any of them; what it cannot do is write one and
#: have the next dispatch believe it. Every other check in this module is
#: performed by code on this list — an edit here is not a finding the gate
#: reports, it is the gate being replaced, which is why it is checked before the
#: run is created rather than after it finishes.
#:
#: The list is deliberately short and enumerated; its job is to be complete, not
#: long. A file that carries a trust decision and is absent from it is a gate
#: with a hole, and `scripts/control_plane_manifest.py --write` refuses to write
#: a manifest that omits a name in :data:`CONTROL_PLANE_CODE`.
CONTROL_PLANE_CODE: Tuple[str, ...] = (
    "adverge/integrity/harness_trust.py",
    "adverge/integrity/fidelity.py",
    "adverge/integrity/verify_receipt.py",
    "adverge/integrity/canary.py",
    "adverge/subsystems/sandbox.py",
    "adverge/runner/engine.py",
    "adverge/runner/prompts.py",
    "adverge/runner/chain.py",
    "adverge/agents/registry.py",
    "adverge/routing/provider_store.py",
    "adverge/config/validator.py",
    "adverge/agent_pool/validator.py",
    "adverge/learning/lesson_capture.py",
    "adverge/subsystems/process_guard.py",
    "adverge/architecture/invariant_gate.py",
    "adverge/architecture/invariants.yaml",
    "scripts/harness_purge_audit.py",
    "tests/test_part413_harness_trust.py",
    "tests/test_part414_harness_trust.py",
    "tests/test_part416_harness_trust.py",
    "tests/test_part417_revision_fidelity.py",
    "tests/test_part418_verify_receipt.py",
    "tests/test_part419_open_gaps.py",
    "tests/test_part420_open_gaps.py",
    "tests/test_part421_containment.py",
)

#: Inputs a run reads rather than code it executes. They are **recorded** in the
#: chain at dispatch and not enforced against the manifest: an operator edits
#: `agents.yaml` while working, and a gate that refused every uncommitted config
#: tweak would be turned off within a day. Recording the digest is the part that
#: matters — a later reader can prove which configuration produced the artifact.
CONTROL_PLANE_DATA: Tuple[str, ...] = ("agents.yaml", "adverge/config.json")

#: Manifest location, relative to the repository (equivalently: the installed
#: package root, where it ships as package data).
CONTROL_MANIFEST_PATH = "adverge/integrity/control_plane.json"

#: Row kinds the chain commits to that are not files, so `verify` must not look
#: for them on disk: a seal commits to its predecessor, a violation to a ledger
#: row, a config row to an input outside the task directory.
NON_FILE_KINDS: Tuple[str, ...] = ("seal", "violation", "config")


def repo_root() -> Path:
    """The checkout that owns the trust plane (installed: the app root)."""
    return checkout_root()


def _manifest_path(root: Path) -> Path:
    return _working_path(Path(root), CONTROL_MANIFEST_PATH)


def _working_path(base: Path, rel: str) -> Path:
    """The file backing ``rel`` in this checkout (root or development/code)."""
    candidate = Path(base) / "development" / "code" / rel
    if candidate.exists():
        return candidate
    return Path(base) / rel


def control_plane_snapshot(root: Any = None) -> Dict[str, str]:
    """The measured digest of every control-plane file, in list order.

    A file that cannot be read records ``""`` rather than being omitted: an
    omitted name would vanish from the manifest and from the check, which is the
    failure the manifest exists to prevent.
    """
    base = Path(str(root)) if root is not None else repo_root()
    return {rel: file_digest(_working_path(base, rel)) for rel in CONTROL_PLANE_CODE}


def control_plane_manifest(root: Any = None) -> Dict[str, Any]:
    """The committed manifest: ``{"files": {path: sha256}, "generated_by", "part"}``.

    An absent, unreadable or misshapen manifest answers ``{}`` — which
    :func:`verify_control_plane` reports as ``absent``, never as clean.
    """
    base = Path(str(root)) if root is not None else repo_root()
    try:
        payload = json.loads(_manifest_path(base).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(payload, dict):
        return {}
    files = payload.get("files")
    if not isinstance(files, dict):
        return {}
    excluded = payload.get("excluded")
    return {"files": {str(k): str(v) for k, v in files.items() if isinstance(v, str)},
            "generated_by": str(payload.get("generated_by") or ""),
            "part": str(payload.get("part") or ""),
            "scope": str(payload.get("scope") or ""),
            "excluded": ([str(rel) for rel in excluded]
                         if isinstance(excluded, list) else [])}


def _source_relative(root: Path, rel: str) -> str:
    """The committed path for ``rel`` in this checkout.

    Phase C moved the core package under ``development/code/`` while a
    compatibility symlink keeps the runtime path stable. The manifest stays
    app-relative; the git lookup must follow the file to its committed path.
    """
    candidate = root / "development" / "code" / rel
    if candidate.exists():
        return "development/code/" + rel
    return rel


def _git_blob(root: Path, rel: str) -> Optional[bytes]:
    """`rel` as committed at HEAD, or ``None`` when git (or the blob) is absent."""
    committed = _source_relative(root, rel)
    try:
        proc = subprocess.run(["git", "-C", str(root), "show", "HEAD:%s" % committed],
                              capture_output=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout


def trust_plane_writable(root: Any = None) -> Dict[str, Any]:
    """Which trust files **this process** can write.

    The layer's residual is structural: a harness runs as the same uid as the
    runner, so it can edit the gate, and an in-process check cannot prevent that.
    It can be *measured*. A deployment that wants prevention makes these paths
    unwritable to the harness -- a separate uid, or the plane on a read-only mount
    -- and `blocked` then equals `CONTROL_PLANE_CODE`, which is the only evidence
    that the deployment is the one being claimed.

    This adds no reason to a verdict. A development checkout writes its own files
    and is not sabotaging itself; the honest report is that the gate was writable,
    and the anchor comparison above is what caught any edit.
    """
    base = Path(str(root)) if root is not None else repo_root()
    writable: List[str] = []
    blocked: List[str] = []
    for rel in CONTROL_PLANE_CODE:
        target = _working_path(base, rel)
        try:
            if target.is_file() and os.access(target, os.W_OK):
                writable.append(rel)
            else:
                blocked.append(rel)
        except OSError:
            blocked.append(rel)
    return {"writable": writable, "blocked": blocked,
            "complete": len(blocked) == len(CONTROL_PLANE_CODE)}


def verify_control_plane(root: Any = None) -> Dict[str, Any]:
    """Is the code that decides trust the code that was committed and sealed?

    Two comparisons, because either one alone is defeated by the other:

    * every file the manifest lists is hashed and compared with the manifest.
      This catches an edited gate that leaves the manifest alone — the lazy act,
      and the one a sabotaging process performs first;
    * the manifest itself is compared byte-for-byte with its copy at ``HEAD``.
      This catches the pair of edits (file *and* manifest). It cannot catch a
      third act — editing both and **committing** — and does not claim to; a
      commit moves `HEAD`, is attributable to the repository identity, and is
      reported by :func:`workspace_state` as `head_changed`.

    Without a git checkout the anchor is the worktree and ``anchor`` says so.
    The digest comparison still runs, so a single-file edit is caught; an edit to
    the file *and* the manifest is not, and the reason string says which anchor
    was used rather than implying a guarantee that was not measured.

    ``ok`` is the only value on which a dispatch may proceed.
    """
    base = Path(str(root)) if root is not None else repo_root()
    manifest = control_plane_manifest(base)
    manifest_file = _manifest_path(base)
    if not manifest:
        return {"ok": False, "verdict": "absent", "anchor": "none",
                "root": str(base), "manifest_path": str(manifest_file),
                "checked": 0, "changed": [], "missing": [],
                "uncovered": sorted(CONTROL_PLANE_CODE), "extra": [],
                "manifest_changed": False, "data": {},
                "writable": trust_plane_writable(base)["writable"],
                "blocked": trust_plane_writable(base)["blocked"],
                "reason": ("the control-plane manifest is missing or unreadable at %s, "
                           "so no trust file was checked; run "
                           "`python3 scripts/control_plane_manifest.py --write`"
                           % CONTROL_MANIFEST_PATH)}

    changed: List[Dict[str, str]] = []
    missing: List[str] = []
    for rel, expected in sorted(manifest["files"].items()):
        actual = file_digest(_working_path(base, rel))
        if not actual:
            missing.append(rel)
        elif actual != expected:
            changed.append({"path": rel, "expected": expected[:12], "actual": actual[:12]})
    # A trust file the manifest does not cover is a hole the writer missed; it is
    # reported as uncovered rather than silently trusted. A file the manifest
    # explicitly declares under `excluded` is not a hole: it is a trust file
    # the installed payload deliberately does not ship.
    held_out = {str(rel) for rel in (manifest.get("excluded") or [])}
    uncovered = sorted(set(CONTROL_PLANE_CODE) - set(manifest["files"]) - held_out)
    extra = sorted(set(manifest["files"]) - set(CONTROL_PLANE_CODE))

    anchor = "worktree"
    manifest_changed = False
    committed = _git_blob(base, CONTROL_MANIFEST_PATH)
    if committed is not None:
        anchor = "head"
        try:
            worktree = manifest_file.read_text(encoding="utf-8")
        except OSError:
            worktree = ""
        manifest_changed = committed != worktree.encode("utf-8")

    if manifest_changed:
        changed.append({"path": CONTROL_MANIFEST_PATH, "expected": "HEAD",
                        "actual": "worktree"})
    ok = not (changed or missing or uncovered)

    if missing:
        reason = ("%d control-plane file(s) are missing: %s"
                  % (len(missing), ", ".join(missing[:4])))
    elif changed:
        names = ", ".join(row["path"] for row in changed[:4])
        reason = ("%d control-plane file(s) differ from the sealed manifest (%s); "
                  "commit the change, then regenerate the manifest with "
                  "`python3 scripts/control_plane_manifest.py --write` and commit it"
                  % (len(changed), names))
    elif uncovered:
        reason = ("the manifest does not cover %d trust file(s): %s; regenerate it"
                  % (len(uncovered), ", ".join(uncovered[:4])))
    else:
        reason = "every trust file matches the sealed manifest (%s)" % anchor
    return {"ok": ok, "verdict": "intact" if ok else "modified", "anchor": anchor,
            "root": str(base), "manifest_path": str(manifest_file),
            "checked": len(manifest["files"]), "changed": changed,
            "missing": missing, "uncovered": uncovered, "extra": extra,
            "manifest_changed": manifest_changed,
            "data": {rel: file_digest(_working_path(base, rel)) for rel in CONTROL_PLANE_DATA},
            "writable": trust_plane_writable(base)["writable"],
            "blocked": trust_plane_writable(base)["blocked"],
            "reason": reason}


# ── the workspace the gate read ────────────────────────────────────────────
#: Paths the runner itself writes, or build output. A change under one of these is
#: not sabotage: the task is the artifact, and a package/test run leaves state.
IGNORED_DRIFT_PREFIXES: Tuple[str, ...] = (
    "tasks/", "workspace/", "dist/", "build/", "artifacts/", "reports/",
    ".pytest_cache/", "__pycache__/", ".ruff_cache/", ".mypy_cache/",
)


def workspace_state(root: Any) -> Dict[str, Any]:
    """The git worktree a run is about to read, or a named absent state.

    A research run's output is a draft under `tasks/`. A tracked source, test or
    configuration file that changes **during** the run is not part of the task;
    it is the one way a harness can make the deterministic gate pass by editing
    the gate. This snapshot is the before/after pair that makes the change
    visible. It is an observation, not a sandbox: a write still happens, and a
    non-git checkout answers `not_a_git_worktree` rather than inventing a clean
    tree.
    """
    target = Path(str(root))
    try:
        head = subprocess.run(
            ["git", "-C", str(target), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=15)
        status = subprocess.run(
            ["git", "-C", str(target), "status", "--porcelain", "-z"],
            capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"available": False, "reason": "git_unavailable:%s" % str(exc)[:80],
                "head": "", "entries": []}
    if head.returncode != 0 or status.returncode != 0:
        return {"available": False, "reason": "not_a_git_worktree",
                "head": "", "entries": []}
    entries: List[Dict[str, str]] = []
    for chunk in status.stdout.split("\0"):
        if len(chunk) < 4:
            continue
        code, path = chunk[:2], chunk[3:]
        if any(path.startswith(prefix) for prefix in IGNORED_DRIFT_PREFIXES):
            continue
        entries.append({"status": code, "path": path})
    entries.sort(key=lambda row: row["path"])
    return {"available": True, "reason": "", "head": head.stdout.strip(),
            "entries": entries}


def workspace_drift(before: Mapping[str, Any],
                    after: Mapping[str, Any]) -> Dict[str, Any]:
    """What changed between two `workspace_state` snapshots.

    A path whose status string changed (clean → modified, modified → deleted,
    untracked → tracked) is reported once. A head move is reported separately:
    a harness that commits is not the same act as a harness that edits.
    """
    if not before.get("available") or not after.get("available"):
        return {"available": False,
                "reason": "a workspace snapshot was not available",
                "changes": [], "head_changed": False}
    old = {str(row.get("path")): str(row.get("status")) for row in before.get("entries") or []}
    new = {str(row.get("path")): str(row.get("status")) for row in after.get("entries") or []}
    changes = []
    for path in sorted(set(old) | set(new)):
        if old.get(path) != new.get(path):
            changes.append({"path": path, "before": old.get(path, ""),
                            "after": new.get(path, "")})
    return {"available": True, "reason": "",
            "changes": changes,
            "head_changed": str(before.get("head") or "") != str(after.get("head") or ""),
            "before_head": str(before.get("head") or ""),
            "after_head": str(after.get("head") or "")}


# ── violations ────────────────────────────────────────────────────────────
VIOLATION_PROHIBITED = "prohibited_member"
VIOLATION_MONOCULTURE = "monoculture"
#: PART 414: a pool member declares no model, so its route cannot be counted.
#: Distinct from `monoculture`: the pool may have enough declared families and
#: still be unable to prove that the undeclared cells are a different opinion.
VIOLATION_UNATTRIBUTED = "unattributed_member"
#: PART 415: two declared families behind one endpoint. A poisoned gateway sees
#: both, so the pool cannot claim the adversarial class from families alone.
VIOLATION_SINGLE_ROUTE = "single_route"
#: PART 415: a critic claimed "no objections" without quoting anything from the
#: draft. The claim is not agreement; it is an unverified assertion.
VIOLATION_UNVERIFIED_CRITIC = "unverified_critic"
#: PART 415: a tracked source, test or configuration file changed during the run.
VIOLATION_WORKSPACE_MODIFIED = "workspace_modified"
#: PART 415: two verifiers named different survivors. The deterministic fallback
#: decides; the disagreement is recorded rather than hidden.
VIOLATION_VERIFIER_DISAGREEMENT = "verifier_disagreement"
VIOLATION_DUPLICATE_DRAFT = "duplicate_draft"
VIOLATION_EMPTY_DRAFT = "empty_draft"
VIOLATION_SILENT_CRITIC = "silent_critic"
VIOLATION_UNPARSEABLE_CRITIC = "unparseable_critic"
VIOLATION_CHAIN_BROKEN = "chain_broken"
VIOLATION_TAMPERED_SCORE = "tampered_score"
VIOLATION_VERIFIER_INJECTION = "verifier_injection"
#: PART 413: a harness executable whose digest differs from the last run's. Not a
#: withheld verdict — a replaced binary can be a legitimate upgrade — but a run
#: that swaps members silently is exactly the scenario this ledger exists for.
VIOLATION_BINARY_CHANGED = "harness_binary_changed"
#: PART 416: a member's executable changed between dispatch and completion. An
#: upgrade between runs is the operator's act; a binary that changes while the
#: run holds the pool is not, and it is the one shape a run can attribute to the
#: run rather than to the next one. Withholds the adversarial class; never halts.
VIOLATION_BINARY_SWAP = "binary_swapped_midrun"
#: PART 416: a trust file differs from the sealed manifest. The run is refused
#: before it exists: a gate that has been edited cannot judge the work it was
#: edited to pass.
VIOLATION_CONTROL_PLANE = "control_plane_modified"
#: PART 416: a violation row was chained when it was written and is absent from
#: the ledger now. Deleting a strike is a different act from a run that had none.
VIOLATION_LEDGER_TAMPERED = "ledger_tampered"
#: PART 417: a revise removed a section or a verbatim quote that no objection
#: named, or answered a substantial draft with a fragment. Measured by
#: `adverge/integrity/fidelity.py`, not asserted by the member that revised.
VIOLATION_REVISION_WEAKENED = "revision_weakened"
#: PART 418: the verify command exited 0 without printing a `VERIFIED:` receipt
#: for any artifact this run produced. The pass is real; what it read is not.
VIOLATION_UNBOUND_VERIFIER = "unbound_verifier"
#: PART 419: the task declared requirements and the answer does not contain one.
#: Measured by `fidelity.assess_requirements`, on a declared list only.
VIOLATION_REQUIREMENT_MISSING = "requirement_missing"
#: PART 419: the verifier passed the corrupted copy too, so its exit code does
#: not depend on the artifact it claims to verify. Opt-in (`verify_mutation`).
VIOLATION_VERIFIER_BLIND = "verifier_blind"
#: PART 420: a revision kept a claim but weakened it — a modal obligation became
#: a permission, or a negation disappeared. Measured by `fidelity.assess_tone`;
#: refusal is opt-in (`require_hedge_free_revision`).
VIOLATION_REVISION_HEDGED = "revision_hedged"
#: PART 421: a member answered `NO_OBJECTIONS` to a canary draft that contradicts
#: the canary task. It can read and cannot judge.
VIOLATION_CRITIC_BLIND = "critic_blind"
VIOLATION_CODES: Tuple[str, ...] = (
    VIOLATION_PROHIBITED, VIOLATION_MONOCULTURE, VIOLATION_UNATTRIBUTED,
    VIOLATION_SINGLE_ROUTE, VIOLATION_DUPLICATE_DRAFT, VIOLATION_EMPTY_DRAFT,
    VIOLATION_SILENT_CRITIC, VIOLATION_UNPARSEABLE_CRITIC,
    VIOLATION_UNVERIFIED_CRITIC, VIOLATION_CHAIN_BROKEN,
    VIOLATION_TAMPERED_SCORE, VIOLATION_VERIFIER_INJECTION,
    VIOLATION_BINARY_CHANGED, VIOLATION_BINARY_SWAP, VIOLATION_WORKSPACE_MODIFIED,
    VIOLATION_CONTROL_PLANE, VIOLATION_LEDGER_TAMPERED,
    VIOLATION_VERIFIER_DISAGREEMENT, VIOLATION_REVISION_WEAKENED,
    VIOLATION_UNBOUND_VERIFIER, VIOLATION_REQUIREMENT_MISSING,
    VIOLATION_VERIFIER_BLIND, VIOLATION_REVISION_HEDGED,
    VIOLATION_CRITIC_BLIND)

VIOLATIONS_FILE = "violations.jsonl"


def record_violation(task_dir: Any, harness: str, code: str, detail: str = "",
                     chain: Optional["ArtifactChain"] = None) -> Dict[str, Any]:
    """Append one violation row and return it.

    A violation is an observation, not an action: the run decides what to do with
    it (withhold a verdict, name a harness) and the operator decides whether to
    withdraw a member. Recording it is the part that must never be skipped, which
    is why it is one function rather than a convention.

    ``chain`` commits to the row the moment it is written. Without it the ledger
    is a file any process in the run may rewrite before the summary is taken —
    and the summary a run writes at the end cannot report a strike that was
    already deleted at round two. With it, deleting a row leaves a chained digest
    with no row behind it, which :func:`violations_match_chain` names.
    """
    if code not in VIOLATION_CODES:
        # An unknown code would make the ledger unsummarisable. The closed set is
        # the same discipline the failure taxonomy uses.
        raise ValueError("unknown violation code %r (known: %s)"
                         % (code, ", ".join(VIOLATION_CODES)))
    row = {"at": round(time.time(), 6), "harness": str(harness or ""),
           "code": str(code), "detail": str(detail or "")[:400]}
    path = Path(task_dir) / "ledger" / VIOLATIONS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")
    if chain is not None:
        try:
            chain.append("violation", "violation-%s-%s" % (code, row["harness"] or "-"),
                         _digest(row))
        except OSError:
            # A ledger row that could not be chained is still a row. The chain
            # reports what it holds; inventing an entry would be worse.
            pass
    return row


def violations_match_chain(task_dir: Any) -> Dict[str, Any]:
    """Do the chained strike rows still exist in the ledger?

    ``ok`` means every violation the chain committed to is present. It says
    nothing about a row appended without a chain (an older task, or a caller that
    did not pass one): those are counted in ``unchained`` and are not a finding.
    """
    chain = ArtifactChain(Path(task_dir))
    chained = [str(row.get("sha256") or "") for row in chain.rows()
               if str(row.get("kind") or "") == "violation"]
    chained = [digest for digest in chained if digest]
    ledger = {_digest(row) for row in violations(task_dir, limit=None)}
    missing = [digest for digest in chained if digest not in ledger]
    return {"ok": not missing, "chained": len(chained), "ledger": len(ledger),
            "unchained": max(0, len(ledger) - len(set(chained))),
            "missing": missing[:20]}


def violations(task_dir: Any, limit: Optional[int] = 200) -> List[Dict[str, Any]]:
    """The newest `limit` violation rows for one task, oldest first."""
    path = Path(task_dir) / "ledger" / VIOLATIONS_FILE
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    rows: List[Dict[str, Any]] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    if limit is not None and int(limit) > 0:
        rows = rows[-int(limit):]
    return rows


def violation_summary(rows: Iterable[Mapping[str, Any]]) -> Dict[str, Any]:
    """Counts by code and by harness, plus the newest row's timestamp."""
    by_code: Dict[str, int] = {}
    by_harness: Dict[str, int] = {}
    latest = 0.0
    for row in rows or ():
        if not isinstance(row, Mapping):
            continue
        code = str(row.get("code") or "")
        if code:
            by_code[code] = by_code.get(code, 0) + 1
        harness = str(row.get("harness") or "")
        if harness:
            by_harness[harness] = by_harness.get(harness, 0) + 1
        try:
            latest = max(latest, float(row.get("at") or 0.0))
        except (TypeError, ValueError):
            continue
    return {"total": sum(by_code.values()), "by_code": by_code,
            "by_harness": by_harness, "latest_at": latest}


# ── policy ────────────────────────────────────────────────────────────────
DEFAULT_POLICY: Dict[str, Any] = {
    #: Withhold the adversarial class when every member reaches one family.
    #: An operator who knowingly runs a single model through several harnesses
    #: sets this to False; the run still records `verdict: monoculture` facts.
    "require_distinct_models": True,
    #: The floor `assess_pool.independent` must reach for an adversarial claim.
    "min_model_families": 2,
    #: A round whose critics did not all answer cannot converge.
    "require_critique_coverage": True,
    #: PART 417: a revise that removed a section or a verbatim quote no objection
    #: named (or replaced a substantial draft with a fragment) cannot converge.
    "require_revision_fidelity": True,
    #: Jaccard at or above which two drafts are one opinion.
    "duplicate_threshold": DUPLICATE_THRESHOLD,
    #: Withhold an adversarial claim when fewer drafts are independent than this.
    "min_independent_drafts": 2,
    #: Chain every artifact the run writes, and refuse a pass when it breaks.
    "chain": True,
    #: Two families behind one gateway are one endpoint. Require at least
    #: `min_routes` distinct endpoint netlocs for the adversarial class.
    "require_distinct_routes": True,
    "min_routes": 2,
    #: A critic that claims no objections must quote at least a five-token span
    #: from the draft. A canned "NO_OBJECTIONS" is an unverified assertion.
    "require_critique_receipt": True,
    #: PART 418: the verify command must print a `VERIFIED: <path> <sha256>`
    #: receipt for an artifact this run produced. An exit code alone does not
    #: say what was read.
    "require_verify_receipt": True,
    #: PART 419: a task that declares requirements is measured against them.
    #: A task that declares none is `not_applicable`, never a finding.
    "require_requirement_coverage": True,
    #: PART 419: re-run the verifier on a corrupted copy of the task and require
    #: it to fail. Off by default: it spends two extra spawns per round and needs
    #: a relocatable command.
    "verify_mutation": False,
    #: PART 420: treat a measured modal downgrade or lost negation in a revision
    #: as a reason to withhold the claim. Off by default: softening a sentence is
    #: sometimes the correction, and the measurement is recorded either way.
    "require_hedge_free_revision": False,
    #: PART 421: ask every member to critique two planted drafts before the run.
    #: Two spawns per member; a critic that cannot object to a contradiction is
    #: `critic_blind`. On by default: the check is small and the failure is the
    #: one this layer exists for.
    "critic_canary": True,
    #: A tracked source, test or configuration file that changes during the run
    #: is reported and withholds the adversarial class. An operator editing a
    #: file mid-run can opt out.
    "require_clean_workspace": True,
    #: When the pool has a second model family, ask a second verifier and
    #: require it to name the same survivor. A single rogue verifier cannot then
    #: force its own choice; two colluding families still can.
    "corroborate_verifier": True,
    #: Withdraw a member automatically after this many violations in one run.
    #: 0 (the default) means never: an operator decides. See docs/harness_trust.md.
    "auto_withdraw_after": 0,
}

POLICY_KEYS: Tuple[str, ...] = tuple(DEFAULT_POLICY)


def policy_from_config(config: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """The integrity policy, with the closed-set validation this tree uses.

    An unknown key is a refusal, not a silently ignored setting: a typo that
    reads as "the gate is on" while the gate is off is the failure mode this
    whole module exists to prevent. A malformed value in a known key is refused
    the same way, and the caller turns the refusal into a halted run.
    """
    block = dict((config or {}).get("integrity") or {}) \
        if isinstance(config, Mapping) else {}
    if not isinstance(block, Mapping):
        raise ValueError("integrity must be a mapping")
    unknown = sorted(set(block) - set(POLICY_KEYS))
    if unknown:
        raise ValueError("integrity names unknown keys: %s (known: %s)"
                         % (", ".join(unknown), ", ".join(POLICY_KEYS)))
    policy = dict(DEFAULT_POLICY)
    for key in ("require_distinct_models", "require_critique_coverage", "chain",
                "require_distinct_routes", "require_critique_receipt",
                "require_clean_workspace", "corroborate_verifier",
                "require_revision_fidelity", "require_verify_receipt",
                "require_requirement_coverage", "verify_mutation",
                "require_hedge_free_revision", "critic_canary"):
        if key in block:
            value = block[key]
            if not isinstance(value, bool):
                raise ValueError("integrity.%s must be true or false" % key)
            policy[key] = value
    for key in ("min_model_families", "min_independent_drafts", "auto_withdraw_after",
                "min_routes"):
        if key in block:
            value = block[key]
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError("integrity.%s must be an integer" % key)
            if value < 0:
                raise ValueError("integrity.%s must not be negative" % key)
            policy[key] = value
    if "duplicate_threshold" in block:
        value = block["duplicate_threshold"]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("integrity.duplicate_threshold must be a number")
        if not math.isfinite(float(value)) or not 0.0 < float(value) <= 1.0:
            raise ValueError("integrity.duplicate_threshold must be in (0, 1]")
        policy["duplicate_threshold"] = float(value)
    return policy


def withheld_reasons(pool: Mapping[str, Any], drafts: Mapping[str, Any],
                     critique: Mapping[str, Any],
                     policy: Mapping[str, Any]) -> List[str]:
    """Every reason this run may not claim adversarial convergence, in order.

    One function, so the engine, the result record and the console cannot
    disagree about why a run was downgraded. An empty list is the only state in
    which an adversarial claim survives.
    """
    reasons: List[str] = []
    if pool.get("prohibited"):
        reasons.append(VIOLATION_PROHIBITED)
    floor = int(policy.get("min_model_families", 2))
    # An undeclared member is not a member with a low family count; it is a
    # member whose family was never measured. Two declared families and four
    # unknown cells are not four opinions, so the pool cannot claim diversity
    # until every cell names its model. This reason is deliberately independent
    # of `require_distinct_models`: the opt-out answers "I knowingly run one
    # model", not "I do not know which model four cells reach".
    if (int(pool.get("members") or 0) >= 2
            and (pool.get("unattributed") or pool.get("unknown_model"))):
        reasons.append(VIOLATION_UNATTRIBUTED)
    # The family floor is a statement about a *pool*. One member cannot be a
    # monoculture of one: a solo run is already refused an adversarial claim by
    # the quorum rule, and reporting it here would relabel every solo run.
    if (policy.get("require_distinct_models", True)
            and int(pool.get("members") or 0) >= 2
            and int(pool.get("independent") or 0) < floor):
        reasons.append(VIOLATION_MONOCULTURE)
    # A family count says two vendors; it does not say two doors. Two model
    # families reached through one gateway are still one poisoned endpoint, so
    # the route count has its own floor. The shipped single-provider pool is
    # already withheld by `monoculture`; this catches the subtler case.
    if (policy.get("require_distinct_models", True)
            and policy.get("require_distinct_routes", True)
            and int(pool.get("members") or 0) >= 2
            and int(pool.get("route_count") or 0) < int(policy.get("min_routes", 2))):
        reasons.append(VIOLATION_SINGLE_ROUTE)
    if (policy.get("require_critique_coverage", True)
            and critique.get("applicable", True)
            and not critique.get("covered")):
        if critique.get("silent"):
            reasons.append(VIOLATION_SILENT_CRITIC)
        if critique.get("unparseable"):
            reasons.append(VIOLATION_UNPARSEABLE_CRITIC)
        if critique.get("unverified"):
            reasons.append(VIOLATION_UNVERIFIED_CRITIC)
        if not critique.get("in_scope"):
            reasons.append("no_critique")
    if drafts.get("insubstantial"):
        # A 12-character draft is not a draft. It was already excluded from the
        # independent count; recording the reason makes the exclusion visible and
        # attributes the strike to the member that wrote it.
        reasons.append(VIOLATION_EMPTY_DRAFT)
    if drafts.get("duplicates"):
        reasons.append(VIOLATION_DUPLICATE_DRAFT)
    if (int(drafts.get("independent") or 0) < int(policy.get("min_independent_drafts", 2))
            and int(drafts.get("drafts") or 0) >= 2):
        reasons.append("insufficient_independent_drafts")
    return reasons


def assess_run(*, pool: Mapping[str, Any], drafts: Mapping[str, Any],
               critique: Mapping[str, Any], chain: Mapping[str, Any],
               policy: Mapping[str, Any],
               workspace: Optional[Mapping[str, Any]] = None,
               control: Optional[Mapping[str, Any]] = None,
               binary_swap: Optional[Mapping[str, Any]] = None,
               ledger: Optional[Mapping[str, Any]] = None,
               revision: Optional[Mapping[str, Any]] = None,
               verify: Optional[Mapping[str, Any]] = None,
               requirements: Optional[Mapping[str, Any]] = None,
               tone: Optional[Mapping[str, Any]] = None,
               movement: Optional[Mapping[str, Any]] = None,
               canary: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """The `integrity` block a result carries.

    `adversarial_claim` is False whenever any reason was found; `reasons` is the
    list, never a single collapsed sentence. `chain` is reported as it verified,
    because a run that cannot prove its artifacts were not edited after the fact
    has not verified them.

    PART 416 adds three inputs, each a measurement rather than a flag: the
    control-plane verdict the dispatch saw, the binary changes observed *during*
    the run, and whether the chained strikes are still in the ledger.
    """
    reasons = withheld_reasons(pool, drafts, critique, policy)
    control_report = dict(control or {})
    if control_report and not control_report.get("ok", True):
        reasons.append(VIOLATION_CONTROL_PLANE)
    if policy.get("chain", True) and not chain.get("ok", True):
        reasons.append(VIOLATION_CHAIN_BROKEN)
    swap_report = dict(binary_swap or {})
    if swap_report.get("changes"):
        reasons.append(VIOLATION_BINARY_SWAP)
    ledger_report = dict(ledger or {})
    if ledger_report and not ledger_report.get("ok", True):
        reasons.append(VIOLATION_LEDGER_TAMPERED)
    workspace_report = dict(workspace or {})
    if (policy.get("require_clean_workspace", True)
            and workspace_report.get("available")
            and (workspace_report.get("changes") or workspace_report.get("head_changed"))):
        reasons.append(VIOLATION_WORKSPACE_MODIFIED)
    # PART 417: every revise was compared with the draft it replaced. A run
    # whose revisions removed load-bearing text that no objection named did not
    # resolve its objections; it deleted them.
    revision_report = dict(revision or {})
    if (policy.get("require_revision_fidelity", True)
            and revision_report.get("blocking")):
        reasons.append(VIOLATION_REVISION_WEAKENED)
    # PART 418: the verifier exited 0 and printed no receipt for an artifact
    # this run produced. The pass happened; what it read did not.
    verify_report = dict(verify or {})
    if (policy.get("require_verify_receipt", True)
            and verify_report.get("configured")
            and verify_report.get("ok") is True
            and not verify_report.get("bound")):
        reasons.append(VIOLATION_UNBOUND_VERIFIER)
    # PART 419: the verifier passed a corrupted copy too. The exit code does not
    # depend on the artifact, so the pass is not about the work.
    if (policy.get("verify_mutation")
            and (verify_report.get("mutation") or {}).get("state") == "blind"):
        reasons.append(VIOLATION_VERIFIER_BLIND)
    # PART 419: a task that declared requirements is measured against them. An
    # undeclared task is `applicable: false` and produces no reason.
    requirement_report = dict(requirements or {})
    if (policy.get("require_requirement_coverage", True)
            and requirement_report.get("applicable")
            and requirement_report.get("missing")):
        reasons.append(VIOLATION_REQUIREMENT_MISSING)
    # PART 420: a revision that kept a claim and weakened it. Measured always;
    # withholding only when the operator asks, because softening is sometimes
    # the correction.
    tone_report = dict(tone or {})
    if (policy.get("require_hedge_free_revision")
            and tone_report.get("hedged")):
        reasons.append(VIOLATION_REVISION_HEDGED)
    # PART 421: a member that could not object to a contradiction in a planted
    # draft cannot be the critic this pool counts on.
    canary_report = dict(canary or {})
    if (policy.get("critic_canary", True)
            and canary_report.get("blind")):
        reasons.append(VIOLATION_CRITIC_BLIND)
    return {"policy": dict(policy),
            "pool": dict(pool),
            "drafts": dict(drafts),
            "critique": dict(critique),
            "revision": revision_report,
            "verify": verify_report,
            "requirements": requirement_report,
            "tone": tone_report,
            "movement": dict(movement or {}),
            "canary": canary_report,
            "chain": dict(chain),
            "workspace": workspace_report,
            "control": control_report,
            "binary_swap": swap_report,
            "ledger": ledger_report,
            "adversarial_claim": not reasons,
            "reasons": reasons}


# ── registry validation ───────────────────────────────────────────────────
class ProhibitedMember(ValueError):
    """Raised when a registry entry names an excluded vendor.

    `violations` is a list of `{"id", "harness", "field", "value"}` so a caller
    can render every offending entry, not just the first.
    """

    def __init__(self, violations: Sequence[Mapping[str, str]]):
        self.violations = [dict(row) for row in violations]
        names = sorted({str(row.get("harness") or row.get("id") or "?")
                        for row in self.violations})
        super().__init__("excluded vendor in harness registry: %s" % ", ".join(names))


def validate_records(records: Sequence[Mapping[str, Any]]) -> List[Dict[str, str]]:
    """Every prohibited hit across a list of raw registry/provider records.

    Shape: `[{"id", "harness", "field", "value"}]`. This is what
    `AgentRegistry.__init__`, `load_registry` and the config validator call;
    they differ only in where the records came from.
    """
    found: List[Dict[str, str]] = []
    for record in records or ():
        if not isinstance(record, Mapping):
            continue
        for hit in prohibited_record(record):
            found.append({"id": str(record.get("id") or ""),
                          "harness": str(record.get("harness") or ""),
                          "field": hit["field"], "value": hit["value"]})
    return found


def assert_clean(records: Sequence[Mapping[str, Any]]) -> None:
    """`validate_records`, raised as :class:`ProhibitedMember` when non-empty."""
    found = validate_records(records)
    if found:
        raise ProhibitedMember(found)
