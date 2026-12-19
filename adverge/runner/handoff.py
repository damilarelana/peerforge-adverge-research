#!/usr/bin/env python3
"""The pinned sequential handoff contract and its renderer (plan §6.6).

Two jobs, both about *not trusting the worktree*:

*   **The pin.** ``sequential_handoff.md`` is read from this installed package
    (``adverge/contracts/``), never from the worktree. The runner records
    ``contract_sha256`` at launch and re-hashes the pinned copy before every
    render, so an agent that edits the worktree copy changes nothing.

*   **The render.** The template is the contract text with its template
    variables substituted from recorded artifacts only. Every value is
    JSON-escaped, newline-stripped and table-escaped; a test id cannot inject a
    row, a heading or a backtick. ``known_working`` and ``verification_summary``
    are capped at :data:`ID_CAP` ids each, and the rendered block is hard-capped
    at :data:`CAP_BYTES`; when either cap bites, the caller records
    ``handoff_truncated: true`` while the full sets stay in the records.

The ten clauses are the contract text; the mode system prompt and the two fixed
``{prior_state_lede}`` paragraphs live here because they are pinned prose, not
model output.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Iterable, List, Mapping, Optional, Tuple

SCHEMA_VERSION = 1
CONTRACT_NAME = "sequential_handoff.md"

#: Hard ceiling on one rendered handoff block (plan §6.6).
CAP_BYTES = 8192
#: Per-field id cap; the overflow note names the record to read instead.
ID_CAP = 20
OVERFLOW_NOTE = "\u2026 %d more in record.json"

#: The agent's own message becomes the commit body, bounded by §6.5 rule 9.
MESSAGE_MAX_LINES = 15
MESSAGE_MAX_BYTES = 16 * 1024
#: The stdout/stderr tail is capped and redacted before it is written.
LOG_MAX_BYTES = 256 * 1024
REDACTION_VERSION = "1"

_PLACEHOLDER = re.compile(r"\{([a-z][a-z0-9_]*)\}")

#: The complete placeholder set. A template placeholder outside this set is a
#: contract defect, so the renderer refuses rather than rendering a literal brace.
PLACEHOLDERS = (
    "prior_state_lede", "prev_step_agent", "prev_step_decision",
    "head_owner_agent", "head_commit", "step_n", "step_total",
    "expectations_ref", "expectations_sha256", "acceptance_checks",
    "baseline_ref", "known_working", "base_commit", "prev_commit",
    "diff_stat", "verification_summary", "remaining_pool",
    "prior_state_note", "message_path", "acceptance_state", "spec_ref",
    "prior_outputs",
)

#: Total character budget for the carried prior outputs (plan §6.6).
#: A chain that carried every earlier message unbounded would grow its prompt
#: `O(T)` and its cumulative tokens `O(T²)`; PART 140 cites that as the failure
#: mode of append-only context. The state, not the transcript, is carried: at
#: most this many characters, newest steps kept when the budget bites.
PRIOR_OUTPUTS_CAP = 6000

PRIOR_OUTPUTS_NONE = (
    "No earlier step wrote an output. The baseline named above is the whole "
    "starting state; there is no earlier reasoning to build on."
)


#: The carry ladder, cheapest-to-lose last. Each rung keeps strictly less of an
#: entry than the one above it, and an entry only descends a rung when the
#: budget cannot be met otherwise. `verbatim` is the whole report; `distill`
#: keeps the sentences that carry decisions, numbers and obligations; `fold`
#: is one state line built from the record; `ref` is a pointer to the record
#: with its hash; `drop` keeps a count and nothing else.
TIER_VERBATIM = "verbatim"
TIER_DISTILL = "distill"
TIER_FOLD = "fold"
TIER_REF = "ref"
TIER_DROP = "drop"
TIERS = (TIER_VERBATIM, TIER_DISTILL, TIER_FOLD, TIER_REF, TIER_DROP)
_TIER_RANK = {tier: index for index, tier in enumerate(TIERS)}

#: A distilled entry keeps at most this fraction of its lines (floored at
#: `DISTILL_MIN_LINES` when the report is long enough to have that many).
DISTILL_SHARE = 3
DISTILL_MIN_LINES = 6

#: A line worth keeping when an entry is distilled: it states a decision, a
#: number, an obligation, or it is a heading. Everything else is prose that the
#: next step can read in the record if it needs it.
_MEDIA_LINK = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
_INLINE_BASE64 = re.compile(r"data:[A-Za-z0-9.+-]+/[A-Za-z0-9.+-]+;base64,[A-Za-z0-9+/=]+")
#: A media payload the ladder must never carry: the HTML forms, the markdown
#: reference form, and a bare base64 block. The bare form requires 200+ characters
#: and at least one `+`, `/` or `=` so a commit sha (40 hex) or a sha256 (64 hex)
#: is never mistaken for a payload.
_HTML_MEDIA = re.compile(
    r"<(img|video|audio|source|iframe)\b[^>]*?\bsrc\s*=\s*[\"'](data:[^\"']+)[\"'][^>]*>",
    re.IGNORECASE)
_REF_MEDIA = re.compile(r"!\[([^\]]*)\]\[([^\]]*)\]")
_BARE_BASE64 = re.compile(
    r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/]{200,}={0,2}(?![A-Za-z0-9+/=])")

_HEADING_LINE = re.compile(r"^#{1,6}\s")
_OBLIGATION = re.compile(r"\b(must|must not|shall|never|required?|ensure|only|always)\b",
                         re.IGNORECASE)


def _strip_bare_payloads(body: str) -> Tuple[str, int]:
    """Remove bare base64 runs, but only a run that really is payload.

    A 200+ character alphanumeric run is not necessarily base64 — a long token,
    a repeated character, an id — so the run must also contain a `+`, `/` or
    `=` before it is treated as an encoded payload.
    """
    removed = 0

    def replace(match: "re.Match[str]") -> str:
        nonlocal removed
        run = match.group(0)
        if not any(char in "+/=" for char in run):
            return run
        removed += 1
        return "[inline media removed: not carried]"

    return _BARE_BASE64.sub(replace, body), removed


def strip_inline_media(body: str) -> Tuple[str, int]:
    """Replace every inline payload with a pointer. Bytes are never carried.

    The carry contract is format-agnostic: whatever the harness emitted — a
    screenshot as a `data:` URI, an HTML `<img>`/`<video>` with an embedded
    payload, a markdown reference image, or a bare base64 block — the next step
    gets a bounded pointer and the file stays on disk. A write to the prompt is
    the one place a binary cannot be used for anything.

    The link form `![alt](path)` is kept but rewritten to a marker so it is
    visibly a reference rather than something to follow blindly. A commit sha
    (40 hex) and a sha256 (64 hex) are identity, not payload: the bare-base64
    rule requires 200+ characters and a `+`, `/` or `=`, so neither is touched.
    Returns the rewritten body and the number of inline payloads removed.
    """
    # The HTML rule runs first so the whole element is replaced and the kind is
    # named; otherwise the data-URI rule would rewrite only the attribute.
    body, html_removed = _HTML_MEDIA.subn(
        lambda m: "[inline media removed: %s not carried]" % m.group(1).lower(), body)
    body, stripped = _INLINE_BASE64.subn("[inline media removed: not carried]", body)
    body, bare_removed = _strip_bare_payloads(body)
    body = _MEDIA_LINK.sub(lambda m: "[media: %s -> %s]" % (m.group(1) or "image",
                                                            m.group(2)), body)
    body = _REF_MEDIA.sub(lambda m: "[media: %s -> reference %s]" % (
        m.group(1) or "image", m.group(2) or "unnamed"), body)
    return body, int(stripped) + int(html_removed) + int(bare_removed)


def _distill_lines(body: str, share: int = DISTILL_SHARE,
                   limit_chars: Optional[int] = None) -> Tuple[str, int, bool]:
    """Keep the decision-bearing lines of a report, in order, and count the rest."""
    lines = body.split("\n")
    limit = max(DISTILL_MIN_LINES, len(lines) // max(1, share))
    kept: List[str] = []
    seen = set()
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        wanted = (index == 0 or _HEADING_LINE.match(stripped)
                  or _OBLIGATION.search(stripped) or any(c.isdigit() for c in stripped))
        if not wanted:
            continue
        key = stripped.lower()
        if key in seen:
            continue
        seen.add(key)
        kept.append(line)
        if len(kept) >= limit:
            break
    elided = len([line for line in lines if line.strip()]) - len(kept)
    text = "\n".join(kept)
    if limit_chars is not None and len(text) > limit_chars:
        # A single sentence longer than the whole budget is still a sentence
        # worth a head: keep it and say it was cut, rather than folding to a
        # diff stat and losing the only thing the report said.
        text = text[:max(0, limit_chars - 1)].rstrip() + "\u2026"
        return text, max(0, elided), True
    return text, max(0, elided), False


def _head(entry: Mapping[str, Any]) -> str:
    commit = str(entry.get("commit") or "")
    return "### Step %s \u2014 %s (%s%s)" % (
        entry.get("n") or "?",
        entry.get("harness") or "unknown",
        entry.get("decision") or "unknown",
        ", %s" % commit[:12] if commit else "")


def _state_line(entry: Mapping[str, Any]) -> str:
    """The one-line statement of a step, from the record and never the message."""
    files = entry.get("files_changed")
    add = entry.get("insertions")
    del_ = entry.get("deletions")
    parts = ["- step %s \u2014 %s (%s%s)" % (
        entry.get("n") or "?", entry.get("harness") or "unknown",
        entry.get("decision") or "unknown",
        ", %s" % str(entry.get("commit"))[:12] if entry.get("commit") else "")]
    if isinstance(files, int):
        delta = ""
        if isinstance(add, int) or isinstance(del_, int):
            delta = " (+%s/-%s)" % (add if isinstance(add, int) else 0,
                                    del_ if isinstance(del_, int) else 0)
        parts.append("%d file(s) changed%s" % (files, delta))
    checks = entry.get("verification")
    if isinstance(checks, int) and checks >= 0:
        parts.append("%d verification record(s)" % checks)
    return parts


def _fold_line(entry: Mapping[str, Any]) -> str:
    """The state line plus the measured diff — the reduction rung.

    Built from fields the chain already records: the point of the rung is that
    the message is no longer read.
    """
    parts = _state_line(entry)
    said = entry.get("summary")
    if said:
        parts.append(str(said))
    return ", ".join(parts)


def _ref_line(entry: Mapping[str, Any]) -> str:
    """The state line plus the record's path and hash — the reference rung.

    The diff stat is *traded* for provenance: a pointer that also repeated the
    diff would be longer than the fold line it replaces, which is how a rung can
    save nothing and still be reached.
    """
    where = entry.get("message_path") or "the step record"
    digest = str(entry.get("message_sha256") or "")
    line = ", ".join(_state_line(entry))
    return line + ("; report at `%s`%s"
                   % (where, " (sha256 %s)" % digest[:12] if digest else ""))


def _render_entry(entry: Mapping[str, Any], tier: str,
                  limit_chars: Optional[int] = None) -> str:
    entry = dict(entry or {})
    body = redact(str(entry.get("message") or "")).strip()
    body, _media = strip_inline_media(body)
    head = _head(entry)
    if tier == TIER_FOLD:
        return _fold_line(entry)
    if tier == TIER_REF:
        return _ref_line(entry)
    if tier == TIER_DROP:
        return ""          # counted by the caller, never printed
    if tier == TIER_DISTILL:
        body, elided, cut = _distill_lines(body, limit_chars=limit_chars)
        note = ("\n\n> \u2026 %d line(s) elided; the whole report is at `%s`"
                % (elided, entry.get("message_path") or "the step record")) if elided else ""
        if cut:
            note = ("\n\n> \u2026 cut to the budget; the whole report is at `%s`"
                    % (entry.get("message_path") or "the step record"))
        quoted = "\n".join("> " + line if line.strip() else ">" for line in body.split("\n"))
        return "%s\n\n%s%s" % (head, quoted, note)
    quoted = "\n".join("> " + line if line.strip() else ">" for line in body.split("\n"))
    return "%s\n\n%s" % (head, quoted)


def render_prior_outputs_tiered(entries: Iterable[Any], *,
                               cap: int = PRIOR_OUTPUTS_CAP
                               ) -> Tuple[str, bool, int, Dict[str, str]]:
    """Render earlier steps' reports, descending the carry ladder only as needed.

    The ladder is the aggregate of the five products' own approaches to growing
    context, in the order that loses least:

    * `verbatim` — the whole report, quoted; what a short chain should always get.
    * `distill` — the decision-bearing lines (headings, numbers, obligations),
      deduplicated, with an elision note pointing at the record.
    * `fold` — one state line from the *record* (`files_changed`,
      `insertions`, `deletions`, `verification`), the message no longer read.
    * `ref` — the same line plus the record's path and hash.
    * `drop` — counted, not named.

    Escalation is oldest-first and only when the budget cannot be met otherwise,
    so the newest report — the one the next step is building on — is the last to
    lose anything, and the tier map is returned so the step record can state what
    the model was actually shown. Returns `(text, truncated, chars, tiers)`.
    """
    items: List[Dict[str, Any]] = []
    for entry in entries:
        entry = dict(entry or {})
        body = redact(str(entry.get("message") or "")).strip()
        if not body:
            continue
        body, media = strip_inline_media(body)
        entry["message"] = body
        entry["_media"] = media
        items.append(entry)
    if not items:
        return PRIOR_OUTPUTS_NONE, False, 0, {}

    newest = items[-1]
    newest_key = str(newest.get("n") or "?")
    distill_cap = max(80, cap - 120)     # room for the head and the elision note

    def render(item: Dict[str, Any], tier: str) -> str:
        return _render_entry(item, tier, limit_chars=distill_cap)

    def best_for(item: Dict[str, Any], room: int,
                 ceiling: int = len(TIERS) - 2,
                 newest: bool = False) -> Optional[str]:
        """The most useful rung, no lower than `ceiling`, whose rendering fits `room`.

        The search order is *not* the loss order, and both differences matter.

        For an older report the order is verbatim, then the state line, then
        distillation: a distillation cut to forty characters is a fragment of a
        sentence, while a state line at forty characters is a true statement
        about the step, so the fragment is never preferred.

        For the newest report — the argument the next step is extending — a cut
        head is worth more than the state line, so distillation *with* the cut is
        tried before the fold. That is the PART 479 rule ("one output larger than
        the whole budget keeps its head and is marked truncated"), kept where it
        belongs.
        """
        if newest:
            if len(_render_entry(item, TIER_VERBATIM)) <= room:
                return TIER_VERBATIM
            # The head and the elision note are part of the block, so the body
            # cut is what is left of the room after them; below ~60 characters a
            # cut body is not worth carrying at all.
            cut = room - len(_head(item)) - 140
            if cut > 60 and len(_render_entry(item, TIER_DISTILL,
                                              limit_chars=cut)) <= room:
                return TIER_DISTILL
            for tier in (TIER_FOLD, TIER_REF):
                if _TIER_RANK[tier] <= ceiling and len(_render_entry(item, tier)) <= room:
                    return tier
            return None
        for tier in (TIER_VERBATIM, TIER_FOLD, TIER_DISTILL, TIER_REF):
            if _TIER_RANK[tier] > ceiling:
                continue
            if len(_render_entry(item, tier)) <= room:
                return tier
        return None

    tiers: Dict[str, str] = {}
    rendered: Dict[int, str] = {}

    # 1. The newest report first: it is the state the next step builds on, so it
    #    takes the highest rung it can afford, and it is the only entry that is
    #    never dropped outright.
    # One report alone may use the whole budget; in a chain it may use three
    # quarters of it, because a newest entry that eats the budget leaves the rest
    # of the chain unrepresented — and the rest of the chain is why the mode exists.
    newest_room = cap if len(items) == 1 else max(80, cap * 3 // 4)
    newest_tier = best_for(newest, newest_room, newest=True) or TIER_REF
    tiers[newest_key] = newest_tier
    rendered[id(newest)] = render(newest, newest_tier)
    room = cap - len(rendered[id(newest)]) - (2 if len(items) > 1 else 0)

    # 2. The older reports, nearest first: the residual budget goes to the most
    #    useful ones and the oldest is what falls off. This is the whole point of
    #    the ladder — the chain is not compacted because it is long, it is
    #    compacted from the end that has already been superseded.
    for item in reversed(items[:-1]):
        key = str(item.get("n") or "?")
        tier = best_for(item, max(0, room))
        if tier is None:
            tiers[key] = TIER_DROP
            rendered[id(item)] = ""
            continue
        tiers[key] = tier
        rendered[id(item)] = render(item, tier)
        room -= len(rendered[id(item)]) + 2

    # Final rule: the newest report is never carried at a lower rung than an
    # older one. "Nearest first" gets the *budget* right and the *ordering*
    # wrong on its own — it will happily give step 2 the whole message while step
    # 3 gets a state line — so any older entry above the newest is brought down
    # to the newest's rung (or dropped if it no longer fits there).
    newest_rank = _TIER_RANK[newest_tier]
    for item in items[:-1]:
        key = str(item.get("n") or "?")
        current = _TIER_RANK[tiers[key]]
        if current < newest_rank:
            fallback = best_for(item, max(0, room), ceiling=newest_rank)
            tiers[key] = fallback or TIER_DROP
            rendered[id(item)] = render(item, fallback) if fallback else ""

    body = "\n\n".join(rendered[id(item)] for item in items if rendered.get(id(item)))
    dropped = [key for key, tier in tiers.items() if tier == TIER_DROP]
    if dropped:
        # A dropped entry is counted, never silently absent: "3 of 5 reports are
        # in the records" is a fact the next step needs, and an empty space is not.
        note = ("(\u2026 %d earlier output(s) not carried (step %s): the reports are "
                "in each step record under `tasks/`)" % (len(dropped), ", ".join(dropped)))
        body = "%s\n\n%s" % (note, body)
    truncated = any(tier != TIER_VERBATIM for tier in tiers.values())
    media = sum(int(item.get("_media") or 0) for item in items)
    if media:
        body += ("\n\n(\u2026 %d inline media payload(s) were removed rather than "
                 "carried; the files are named in each report)" % media)
    if len(body) > cap:
        # The floor is still bounded by the cap: a caller that sets a ten-character
        # budget gets ten characters, not a promise the mode cannot keep.
        body = (body[:max(0, cap - 1)].rstrip() + "\u2026") if cap > 0 else ""
    return body, truncated, len(body), tiers


def render_prior_outputs(entries: Iterable[Any], *,
                        cap: int = PRIOR_OUTPUTS_CAP
                        ) -> Tuple[str, bool, int]:
    """The three-value form of :func:`render_prior_outputs_tiered`.

    Kept because the chain and its tests read this shape; the tiers travel in
    the record alongside it.
    """
    text, truncated, chars, _tiers = render_prior_outputs_tiered(entries, cap=cap)
    return text, truncated, chars


PRIOR_STATE_LEDE_WITH_PRIOR = (
    "You are not the first harness to attempt this task. Earlier steps ran "
    "before you and their commits are in the baseline. The output expectations "
    "are the same scope they worked within. The baseline is the current body of "
    "work \u2014 a repository, document, prompt, dataset or artifact bundle \u2014 and "
    "it may already contain working parts. Inspect it; preserve what already "
    "works; improve only the gaps."
)
PRIOR_STATE_LEDE_NONE = (
    "No earlier step produced a commit: every earlier entry was skipped or "
    "failed, so the baseline is the base commit. The output expectations are "
    "the same scope the chain was given. Inspect the baseline; implement the "
    "task; preserve anything that already works."
)

#: The prior-step outcome vocabulary (plan §6.6). `prior_state_note` renders one.
PRIOR_STATE_TOKENS = ("accepted", "no_change", "rejected (kept)",
                      "rejected (reverted)", "skipped", "failed")

MODE_SYSTEM_PROMPT = """You are executing one step of a swarm-sequential chain. Work only in the current worktree.
Do not run state-changing git: no add, commit, push, checkout, switch, reset, stash or worktree.
Do not edit adverge/contracts/ or agents.yaml. The specification document is a task artifact: edit it
only when the task requires it, report the edit, and the next step sees it.
Do not write outside the worktree; do not edit .git/config, .git/hooks or .gitattributes; do not use
the network to push or fetch.
Report what you changed and why in {message_path}. Your work is verified independently, and the next
harness (if any) will inspect your commit the same way you inspected the prior one, if there was one."""

_TRAILER_RE = re.compile(
    r"^(Agent|Step|Run|Base|Signed-off-by|Co-authored-by|Reviewed-by|Acked-by):",
    re.IGNORECASE)
_SECRET_PATTERNS = (
    # Every family the operator's provider stores publish: DeepSeek/OpenRouter
    # (`sk-`), Cline (`sk_`), NVIDIA (`nvapi-`), Together/THK (`thk_`), the
    # router (`rc-`), AWS, GitHub, Slack, Google and a signed JWT. Bare hex is
    # deliberately absent: a commit sha or sha256 is identity and must survive
    # the redaction so the provenance guard can still name it.
    re.compile(r"sk-[A-Za-z0-9]{16,}"),
    re.compile(r"sk_[A-Za-z0-9]{20,}"),
    re.compile(r"rc-[A-Za-z0-9]{20,}"),
    re.compile(r"nvapi-[A-Za-z0-9_-]{20,}"),
    re.compile(r"thk_[A-Za-z0-9_-]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{20,}"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]{10,}"),
    re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*\S+"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----",
               re.DOTALL),
)


class ContractError(RuntimeError):
    """The pinned contract is missing or unreadable. Never a silent default."""


def contract_path() -> Path:
    """The installed pinned copy. The worktree copy is never consulted."""
    return Path(__file__).resolve().parents[1] / "contracts" / CONTRACT_NAME


def load_contract(path: Optional[Path] = None) -> str:
    """Read the pinned contract text, or refuse with a named error."""
    target = Path(path) if path is not None else contract_path()
    try:
        text = target.read_text(encoding="utf-8")
    except OSError as exc:
        raise ContractError("cannot read pinned contract %s: %s" % (target, exc))
    if not text.strip():
        raise ContractError("pinned contract %s is empty" % target)
    missing = sorted(set(_PLACEHOLDER.findall(text)) - set(PLACEHOLDERS))
    if missing:
        raise ContractError("pinned contract %s carries unknown placeholders: %s"
                            % (target, ", ".join(missing)))
    return text


def sha256_text(text: str) -> str:
    return hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()


def sha256_file(path: Path | str) -> Optional[str]:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def pinned_sha256(path: Optional[Path] = None) -> Tuple[str, str]:
    """``(sha256, text)`` of the pinned contract. Raises :class:`ContractError`."""
    text = load_contract(path)
    return sha256_text(text), text


def _escape_cell(value: Any) -> str:
    """JSON-escape, collapse newlines, and neutralise table/code delimiters."""
    text = "" if value is None else str(value)
    text = text.replace("\r", " ").replace("\n", " ").replace("\t", " ")
    encoded = json.dumps(text, ensure_ascii=False)[1:-1]
    # JSON escaping does not escape the table delimiter or a backtick, and a
    # test id containing either must not break the row or open a code span.
    encoded = encoded.replace("|", "\\|").replace("`", "\\`")
    return encoded or "unknown"


def _escape_scalar(value: Any) -> str:
    """JSON-escape a value used outside a table cell (headings, prose)."""
    return _escape_cell(value)


def render_ids(ids: Optional[Iterable[Any]], *, cap: int = ID_CAP) -> Tuple[str, bool]:
    """Render an id set capped at ``cap`` entries: ``(text, truncated)``.

    The overflow note is fixed prose, so a failing suite of thousands of ids is
    bounded while the next step can still find the full set in the record.
    """
    rows: List[str] = []
    for item in ids or []:
        text = str(item).strip()
        if text:
            rows.append(text)
    if not rows:
        return "none recorded", False
    shown = rows[:max(1, int(cap))]
    rendered = ", ".join(_escape_cell(row) for row in shown)
    if len(rows) > len(shown):
        rendered += " " + (OVERFLOW_NOTE % (len(rows) - len(shown)))
        return rendered, True
    return rendered, False


def prior_state_lede(spawned_harnesses: int) -> str:
    """One of the two fixed paragraphs (plan §6.6), chosen by spawn count."""
    if int(spawned_harnesses or 0) > 0:
        return PRIOR_STATE_LEDE_WITH_PRIOR
    return PRIOR_STATE_LEDE_NONE


def prior_state_note(decision: str, *, kept_at_head: bool = False) -> str:
    """One sentence naming the previous step's outcome, from the decision only."""
    mapping = {
        "accepted": "accepted",
        "no_change": "no_change",
        "skipped": "skipped",
        "failed": "failed",
        "rejected_regression": ("rejected (kept)" if kept_at_head
                                else "rejected (reverted)"),
    }
    token = mapping.get(str(decision), "unknown")
    return "Previous step outcome: %s." % token


def system_prompt(message_path: str) -> str:
    """The mode system prompt for one step; the task text is never rewritten."""
    return MODE_SYSTEM_PROMPT.replace("{message_path}", str(message_path))


def strip_trailers(message: str, *, max_lines: int = MESSAGE_MAX_LINES,
                   max_bytes: int = MESSAGE_MAX_BYTES) -> str:
    """Cap the agent's message and drop lines shaped like runner attribution.

    The message is untrusted prose: it becomes the commit body after this, and
    the runner appends its own trailers last, so the attribution in the record
    cannot be spoofed by the agent.
    """
    lines: List[str] = []
    for raw in str(message or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if _TRAILER_RE.match(raw.strip()):
            continue
        lines.append(raw.rstrip())
    text = "\n".join(lines).strip()
    if len(lines) > max_lines:
        text = "\n".join(lines[:max_lines]).strip()
    encoded = text.encode("utf-8")
    if len(encoded) > max_bytes:
        text = encoded[:max_bytes].decode("utf-8", "ignore").rstrip()
    return text


def truncate_message(message: str) -> Tuple[str, bool]:
    """``(bounded_text, truncated)`` for the 16 KiB / 15-line message cap."""
    original = str(message or "")
    bounded = strip_trailers(original)
    return bounded, bounded != original.strip()


def redact(text: str) -> str:
    """Remove the documented secret shapes from a harness log tail."""
    out = str(text or "")
    for pattern in _SECRET_PATTERNS:
        out = pattern.sub("[REDACTED]", out)
    return out


def tail_log(text: str, *, max_bytes: int = LOG_MAX_BYTES) -> str:
    """A redacted, byte-capped tail of the harness stdout/stderr."""
    redacted = redact(text or "")
    encoded = redacted.encode("utf-8", "replace")
    if len(encoded) <= max_bytes:
        return redacted
    return encoded[-max_bytes:].decode("utf-8", "ignore")


def _enforce_cap(text: str, cap: int = CAP_BYTES) -> Tuple[str, bool]:
    """Cut a rendered block to ``cap`` bytes at a line boundary."""
    encoded = text.encode("utf-8")
    if len(encoded) <= cap:
        return text, False
    cut = encoded[:cap].decode("utf-8", "ignore")
    cut = cut.rsplit("\n", 1)[0]
    cut += "\n\n\u2026 handoff truncated; the full sets are in record.json.\n"
    return cut, True


def render(template: str, values: Mapping[str, Any]) -> Tuple[str, bool]:
    """Substitute every placeholder once and enforce the two caps.

    Returns ``(block, truncated)``. ``truncated`` is True when an id set was
    capped or the byte ceiling cut the block; the caller records
    ``handoff_truncated`` either way.
    """
    unknown = sorted(set(values) - set(PLACEHOLDERS))
    if unknown:  # a renderer bug: refuse instead of rendering silently
        raise ValueError("unknown handoff values: %s" % ", ".join(unknown))
    missing = [name for name in PLACEHOLDERS if name not in values]
    if missing:
        raise ValueError("missing handoff values: %s" % ", ".join(missing))

    prepared = {}
    for name in PLACEHOLDERS:
        value = values[name]
        if name in ("known_working", "verification_summary", "prior_outputs"):
            # Already rendered by their own renderer, including the overflow
            # note. `prior_outputs` is pre-quoted line by line: collapsing it
            # to one line would destroy the structure the writer used, and
            # leaving it unquoted would let the text form a heading.
            prepared[name] = str(value)
        else:
            prepared[name] = _escape_scalar(value)

    def substitute(match: "re.Match[str]") -> str:
        return prepared[match.group(1)]

    if not any(name in template for name in PLACEHOLDERS):  # pragma: no cover
        raise ValueError("contract template has no placeholders")
    rendered = _PLACEHOLDER.sub(substitute, template)
    rendered, cut = _enforce_cap(rendered)
    overflow = any(OVERFLOW_NOTE.split("%d")[-1] in str(values[name])
                   for name in ("known_working", "verification_summary"))
    return rendered, bool(cut or overflow)


def build_prompt(*, task_description: str, step_n: int, contract_text: str,
                 values: Mapping[str, Any], message_path: str) -> Tuple[str, bool]:
    """The full user prompt for one step: system prompt + task + (handoff)."""
    system = system_prompt(message_path)
    prompt = system + "\n\n" + str(task_description)
    if int(step_n) <= 1:
        return prompt, False
    block, truncated = render(contract_text, values)
    return prompt + "\n\n" + block, truncated
