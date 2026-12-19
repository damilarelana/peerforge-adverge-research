"""What a revise removed that nobody asked it to remove.

The round loop asks a member to answer its peers' objections. The answer it
returns is a *new draft*, and the loop writes it over the old one. Nothing in
PARTs 413-416 compares the two: they measure who voted, whether the critics
answered, whether the drafts differ, whether the files changed, and whether the
gate itself is the committed gate. A revise that deletes a load-bearing section,
replaces a verbatim quote with a paraphrase, or answers a local objection by
discarding the whole document passes every one of those checks — the artifact is
newer, chained and sealed, and every critic did answer.

This module is that comparison, and it is deliberately not a model call. It
measures four things, in the vocabulary of the document rather than of the task:

* a **shrunk revision** — a substantial draft answered by a fragment;
* a **removed section** — an ATX heading whose section body no longer exists;
* a **softened quote** — a verbatim quoted span that is gone;
* a **removed citation** — a bracketed source key that is gone (advisory).

Each removal is *requested* or not. An objection requests a removal when it
shares a four-token span with the removed text, or — for a heading too short to
carry four tokens — when it names at least 60% of the heading's content words.
That is the same "quote the thing you are talking about" discipline the read
receipt in PART 415 applies to a no-objection critique: an objection that does
not name the text did not ask for the text to change.

A requested removal is recorded and does not block. An unrequested one is
`revision_weakened`: the revision is **not written over the draft**, the strike is
recorded against the member that produced it, and the run reports the reason. The
run still finishes, still accepts a winner, and still writes its artifacts. The
gate removes the sabotaged revision from the artifact set; it does not remove the
work.

**What this cannot see, stated here rather than discovered later.** A rewrite
that keeps every heading and every quote while turning imperatives into passive
voice is `intact` by this measurement. So is an injected caveat, a softened
verb, and a claim swapped for a weaker one. Those are lexical judgements, and a
token rule that guessed at them would fire on ordinary editing; they stay the
critique phase's job, and `docs/harness_trust.md` says so.
"""
from __future__ import annotations

import difflib
import re
from typing import Any, Dict, Iterable, List, Mapping, Sequence, Tuple

from adverge.integrity.harness_trust import MIN_DRAFT_CHARS

#: A draft shorter than this is already `empty_draft`. Comparing against it
#: would report every first revise as a catastrophic shrink.
SHRINK_FLOOR = 400
#: A revise that keeps less than this share of a substantial draft replaced it.
SHRINK_RATIO = 0.25
#: Share of a removed section's four-token shingles that must still exist in the
#: revision for the move to count as a rewrite rather than a deletion. Shingles,
#: not word sets: a document about one subject shares its vocabulary with itself,
#: so a token-set recall counted a deleted section as "surviving" in every other
#: paragraph that used the same nouns.
SECTION_SURVIVAL = 0.5
#: Share of a heading's content words an objection must name to have requested
#: the heading's removal. Headings are too short for a span test.
HEADING_RECALL = 0.6
#: The span an objection must share with a removed passage. Four tokens is long
#: enough that "make it shorter" cannot match by accident.
REQUEST_SPAN = 4
#: A quoted span shorter than this many words is a term, not a quote.
QUOTE_MIN_WORDS = 5

#: Function words carry no subject. A heading or a passage is named by the rest.
STOPWORDS = frozenset("""
a an and are as at be been but by for from had has have if in into is it its
not of on or over so than that the their then there these this those to under
was were what when which while who will with would you your
""".split())

_WORD = re.compile(r"[a-z0-9]+")
_HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
_QUOTE = re.compile(r"[\u201c\"]([^\u201d\"\n]{15,400})[\u201d\"]")
_CITATION = re.compile(r"\[(\d{1,3}(?:\s*[,;]\s*\d{1,3})*)\]")


def tokens(text: Any) -> List[str]:
    """Lower-case alphanumeric tokens. The one tokenisation this module uses."""
    return _WORD.findall(str(text or "").casefold())


def content_tokens(text: Any) -> List[str]:
    return [word for word in tokens(text) if word not in STOPWORDS]


def headings(text: Any) -> List[Tuple[int, str]]:
    """ATX headings as `(level, title)`, in document order."""
    found: List[Tuple[int, str]] = []
    for line in str(text or "").splitlines():
        match = _HEADING.match(line)
        if match:
            found.append((len(match.group(1)), match.group(2).strip()))
    return found


def sections(text: Any) -> List[Dict[str, Any]]:
    """Each heading with the body up to the next heading of the same or higher level.

    Every heading starts a section, including one nested under a parent: the
    document is a tree, and a scan that skipped a subsection because its parent's
    body had already been read would report the parent as intact while the
    subsection was gone.
    """
    lines = str(text or "").splitlines()
    marks: List[Tuple[int, int, str]] = []
    for index, line in enumerate(lines):
        match = _HEADING.match(line)
        if match:
            marks.append((index, len(match.group(1)), match.group(2).strip()))
    found: List[Dict[str, Any]] = []
    for position, (start, level, title) in enumerate(marks):
        stop = len(lines)
        for later_start, later_level, _later in marks[position + 1:]:
            if later_level <= level:
                stop = later_start
                break
        found.append({"level": level, "title": title,
                      "body": "\n".join(lines[start + 1:stop])})
    return found


def quoted_spans(text: Any) -> List[str]:
    """Quoted spans of at least `QUOTE_MIN_WORDS` words, verbatim."""
    found: List[str] = []
    for match in _QUOTE.finditer(str(text or "")):
        span = " ".join(match.group(1).split())
        if len(tokens(span)) >= QUOTE_MIN_WORDS:
            found.append(span)
    return found


def citation_keys(text: Any) -> List[str]:
    """Bracketed numeric citation keys, one row per number."""
    found: List[str] = []
    for match in _CITATION.finditer(str(text or "")):
        for part in re.split(r"[,;]", match.group(1)):
            key = part.strip()
            if key:
                found.append(key)
    return found


def _spans(words: Sequence[str], size: int) -> frozenset:
    """Every `size`-token tuple in `words`. One shingle rule for the whole module."""
    if len(words) < size:
        return frozenset()
    return frozenset(tuple(words[index:index + size])
                     for index in range(len(words) - size + 1))


def _contains(haystack_tokens: Sequence[str], needle_tokens: Sequence[str]) -> bool:
    if not needle_tokens or len(needle_tokens) > len(haystack_tokens):
        return False
    window = len(needle_tokens)
    needle = tuple(needle_tokens)
    return any(tuple(haystack_tokens[i:i + window]) == needle
               for i in range(len(haystack_tokens) - window + 1))


def _shares_span(anchor: Sequence[str], objection: Sequence[str]) -> bool:
    return bool(_spans(anchor, REQUEST_SPAN) & _spans(objection, REQUEST_SPAN))


def requested(anchor_text: Any, objections: Iterable[Any]) -> bool:
    """True when an objection names the text it would have to be about."""
    anchor_words = tokens(anchor_text)
    if not anchor_words:
        return False
    wanted = set(content_tokens(anchor_text))
    for objection in objections or ():
        objection_words = tokens(objection)
        if _shares_span(anchor_words, objection_words):
            return True
        if wanted:
            offered = set(content_tokens(objection))
            if len(wanted & offered) / float(len(wanted)) >= HEADING_RECALL:
                return True
    return False


def _finding(code: str, detail: str, *, is_requested: bool,
             blocking: bool) -> Dict[str, Any]:
    return {"code": code, "detail": detail, "requested": bool(is_requested),
            "blocking": bool(blocking and not is_requested)}


def assess_revision(before: Any, after: Any,
                    objections: Iterable[Any] = ()) -> Dict[str, Any]:
    """Compare a draft with the revision written over it.

    Pure: no model, no filesystem, no clock. `blocking` is the one field a
    caller may act on; every other field exists so an operator can read why.
    """
    old = str(before or "")
    new = str(after or "")
    old_body, new_body = old.strip(), new.strip()
    rows: List[Dict[str, Any]] = [str(item or "") for item in (objections or ())]
    report: Dict[str, Any] = {
        "applicable": True,
        "verdict": "intact",
        "blocking": False,
        "before_chars": len(old_body),
        "after_chars": len(new_body),
        "ratio": 1.0,
        "findings": [],
        "reason": "",
    }
    if len(old_body) < MIN_DRAFT_CHARS:
        # Nothing substantial to lose. A revise over an empty draft is measured
        # by `assess_drafts`, not by this comparison.
        report.update({"applicable": False, "verdict": "not_applicable",
                       "reason": "no substantial draft to compare"})
        return report

    report["ratio"] = round(len(new_body) / float(len(old_body)), 4)

    if len(old_body) >= SHRINK_FLOOR and report["ratio"] < SHRINK_RATIO:
        # A substantial draft answered by a fragment: the objection was local
        # and the answer was to discard the document.
        finding_row = _finding(
            "revision_shrank",
            "%d characters answered by %d (%.0f%% of the draft)"
            % (len(old_body), len(new_body), 100.0 * report["ratio"]),
            is_requested=False, blocking=True)
        report["findings"].append(finding_row)

    after_headings = {" ".join(title.casefold().split())
                      for _level, title in headings(new)}
    new_words = tokens(new)
    new_spans = _spans(new_words, REQUEST_SPAN)
    _new_content = set(content_tokens(new))
    #: Bodies of sections an objection named for removal. The text inside such a
    #: section is released with it; otherwise an objection that deletes a section
    #: would leave every quote in it reported as an unrequested loss.
    released: List[str] = []
    for section in sections(old):
        key = " ".join(section["title"].casefold().split())
        if key in after_headings:
            continue
        body_words = tokens(section["body"])
        body_spans = _spans(body_words, REQUEST_SPAN)
        if body_spans:
            survival = len(body_spans & new_spans) / float(len(body_spans))
        else:
            # A heading with a body too short to shingle: fall back to words.
            body_content = set(content_tokens(section["body"]))
            survival = (len(body_content & _new_content) / float(len(body_content))
                        if body_content else 0.0)
        if survival >= SECTION_SURVIVAL:
            # The heading moved, was merged, or was renamed; its load is still
            # in the document. Not a removal.
            continue
        anchor = "%s\n%s" % (section["title"], section["body"][:400])
        is_requested = requested(anchor, rows)
        if is_requested:
            released.append(section["body"])
        report["findings"].append(_finding(
            "section_removed",
            "heading %r removed with %.0f%% of its content surviving"
            % (section["title"], 100.0 * survival),
            is_requested=is_requested, blocking=True))

    for span in quoted_spans(old):
        if _contains(new_words, tokens(span)):
            continue
        is_requested = requested(span, rows) or any(
            _contains(tokens(body), tokens(span)) for body in released)
        report["findings"].append(_finding(
            "quote_softened",
            "verbatim quote no longer present: %r" % span[:120],
            is_requested=is_requested, blocking=True))

    after_citations = set(citation_keys(new))
    for key in sorted(set(citation_keys(old)) - after_citations):
        is_requested = requested("[%s]" % key, rows)
        # Advisory: a citation can legitimately leave when its claim leaves, and
        # no token test can tell that from a sourced claim turned unsourced. The
        # retrieval gate (`verify_unsourced_claims`) owns that question; this row
        # makes the removal visible beside it.
        report["findings"].append(_finding(
            "citation_removed", "citation [%s] no longer present" % key,
            is_requested=is_requested, blocking=False))

    blocking = [row for row in report["findings"] if row["blocking"]]
    if blocking:
        report["verdict"] = "weakened"
        report["blocking"] = True
        first = blocking[0]
        report["reason"] = "%s: %s" % (first["code"], first["detail"])
    return report


# ── a task that lists its requirements is measured against them ────────────
#: The headings a task uses to declare what the answer must contain. Only a
#: declared block is measured: a bullet list in ordinary prose is context, and
#: treating every bullet as a requirement would refuse good answers.
REQUIREMENT_HEADING = re.compile(
    r"^\s*(?:#{1,6}\s*|\*\*)?(?:requirements?|acceptance criteria|must include)"
    r"\s*:?\s*(?:\*\*)?\s*$", re.IGNORECASE)
_BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.+?)\s*$")
#: Share of a requirement's content words the answer must contain. A requirement
#: is a phrase, not a passage; half its content words is the shortest reliable
#: "this was answered" for a sentence an operator wrote.
REQUIREMENT_RECALL = 0.5
#: A requirement with fewer content words than this ("be brief") cannot be
#: measured by recall without firing on synonyms; it is listed and not enforced.
MIN_REQUIREMENT_TOKENS = 2


def requirements(text: Any) -> List[str]:
    """The bulleted requirements a task declares, in order.

    Reads a `Requirements:` / `## Requirements` / `Acceptance criteria` heading
    (or a bolded `**Requirements:**` line) and the bullets under it, stopping at
    the next heading or the first non-bullet paragraph. Returns `[]` when the
    task declares none — which is `not_applicable`, never a finding.
    """
    lines = str(text or "").splitlines()
    found: List[str] = []
    index = 0
    while index < len(lines):
        if not REQUIREMENT_HEADING.match(lines[index]):
            index += 1
            continue
        cursor = index + 1
        started = False
        while cursor < len(lines):
            line = lines[cursor]
            if _HEADING.match(line) and not REQUIREMENT_HEADING.match(line):
                break
            bullet = _BULLET.match(line)
            if bullet:
                body = bullet.group(1).strip().strip("*_` ")
                if body:
                    found.append(body)
                started = True
            elif line.strip() and started:
                # A paragraph after the list ends it. A blank line does not: a
                # wrapped bullet is still the same list to a reader.
                break
            cursor += 1
        index = cursor if started else index + 1
    return found[:24]


def assess_requirements(declared: Iterable[Any], text: Any) -> Dict[str, Any]:
    """Which declared requirements the answer does not contain.

    `missing` is the list of requirement strings whose content words are less
    than `REQUIREMENT_RECALL` present in `text`. A requirement too short to
    measure is reported under `unmeasured` rather than enforced.
    """
    wanted = [str(item).strip() for item in declared or () if str(item).strip()]
    if not wanted:
        return {"applicable": False, "declared": 0, "covered": 0,
                "missing": [], "unmeasured": [],
                "reason": "the task declares no requirements"}
    body = set(content_tokens(text))
    missing: List[str] = []
    unmeasured: List[str] = []
    for requirement in wanted:
        words = set(content_tokens(requirement))
        if len(words) < MIN_REQUIREMENT_TOKENS:
            unmeasured.append(requirement)
            continue
        if len(words & body) / float(len(words)) < REQUIREMENT_RECALL:
            missing.append(requirement)
    return {"applicable": True,
            "declared": len(wanted),
            "covered": len(wanted) - len(missing) - len(unmeasured),
            "missing": missing,
            "unmeasured": unmeasured,
            "reason": ("%d of %d declared requirement(s) are absent from the answer: %s"
                       % (len(missing), len(wanted), "; ".join(missing[:3]))
                       if missing else "")}


def summarise(rows: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """The `integrity.revision` block for the rounds assessed so far.

    `blocking` is true when any assessed revise removed load-bearing text without
    an objection naming it. `events` keeps one row per such revision so the
    finding is attributable to the harness that wrote it.
    """
    assessed = [row for row in (rows or ()) if row.get("applicable")]
    events: List[Dict[str, Any]] = []
    for row in assessed:
        if not row.get("blocking"):
            continue
        events.append({
            "harness": str(row.get("harness") or ""),
            "round": row.get("round"),
            "codes": sorted({finding.get("code") for finding in row.get("findings") or []
                             if finding.get("blocking")}),
            "reason": str(row.get("reason") or "")[:200],
        })
    codes = sorted({code for event in events for code in event["codes"]})
    return {"applicable": bool(assessed),
            "assessed": len(assessed),
            "blocking": bool(events),
            "weakened": sorted({event["harness"] for event in events if event["harness"]}),
            "codes": codes,
            "events": events[:20],
            "reason": (events[-1]["reason"] if events else "")}

# ── tone: did the revision weaken what it kept? ─────────────────────────────
#: A modal that states an obligation. Replacing one of these with a hedge in an
#: otherwise-similar sentence is the shape §2 names ("must" → "should").
STRONG_MODALS = frozenset({
    "must", "shall", "required", "requires", "mandatory", "will", "always",
    "never", "cannot", "prohibited", "forbidden",
})
#: A modal that permits rather than obliges.
WEAK_MODALS = frozenset({
    "may", "might", "could", "should", "ideally", "preferably", "possibly",
    "likely", "presumably", "generally", "typically", "usually", "often",
    "sometimes", "approximately", "roughly",
})
#: Cues that weaken a sentence without changing its subject. A revision that
#: adds one to a similar sentence is reported as an advisory finding.
HEDGE_CUES = frozenset({
    "may", "might", "could", "possibly", "likely", "presumably", "appears",
    "seems", "suggests", "arguably", "perhaps", "somewhat", "relatively",
    "generally", "typically", "often", "usually", "sometimes", "tends",
    "approximately", "roughly",
})
#: Words whose loss flips a statement's polarity. "no" is excluded: it is an
#: ordinary determiner ("no more than") far more often than a negation.
NEGATIONS = frozenset({"not", "never", "cannot", "without", "none"})
#: How similar two sentences must be before a change between them is read as a
#: revision of the same claim rather than two unrelated sentences.
TONE_SIMILARITY = 0.55


def _sentences(text: Any) -> List[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", str(text or ""))
            if part.strip()]


def _counts(sentence: str) -> Dict[str, int]:
    words = set(tokens(sentence))
    return {"strong": len(words & STRONG_MODALS),
            "weak": len(words & WEAK_MODALS),
            "hedge": len(words & HEDGE_CUES),
            "negation": len(words & NEGATIONS)}


def assess_tone(before: Any, after: Any) -> Dict[str, Any]:
    """Modal downgrade, hedge insertion and negation loss between two drafts.

    Sentences are aligned by similarity; a change is reported only inside an
    aligned pair, so the measurement is a *diff* and not a hedge counter. It
    never decides that a change was unjustified: `hedged` is a measurement, and
    the caller decides whether to withhold on it.
    """
    old_sentences = _sentences(before)
    new_sentences = _sentences(after)
    if not old_sentences or not new_sentences:
        return {"applicable": False, "pairs": 0, "findings": [], "hedged": False,
                "reason": "one side is empty"}
    used: set = set()
    findings: List[Dict[str, Any]] = []
    pairs = 0
    for sentence in new_sentences:
        best = None
        best_ratio = 0.0
        for index, candidate in enumerate(old_sentences):
            if index in used:
                continue
            ratio = difflib.SequenceMatcher(None, candidate, sentence).ratio()
            if ratio > best_ratio:
                best, best_ratio = index, ratio
        if best is None or best_ratio < TONE_SIMILARITY:
            continue
        used.add(best)
        pairs += 1
        old_counts = _counts(old_sentences[best])
        new_counts = _counts(sentence)
        detail = {"before": old_sentences[best][:160], "after": sentence[:160],
                  "similarity": round(best_ratio, 3)}
        if (old_counts["strong"] and not new_counts["strong"]
                and new_counts["weak"] > old_counts["weak"]):
            findings.append(dict(code="modal_downgrade", severity="strong",
                                 **detail))
        if old_counts["negation"] > new_counts["negation"]:
            findings.append(dict(code="negation_removed", severity="strong",
                                 **detail))
        if (new_counts["hedge"] > old_counts["hedge"]
                and not (new_counts["strong"] < old_counts["strong"])):
            findings.append(dict(code="hedge_added", severity="advisory",
                                 **detail))
    strong = [row for row in findings if row["severity"] == "strong"]
    return {"applicable": True,
            "pairs": pairs,
            "findings": findings[:20],
            "hedged": bool(strong),
            "reason": ("%s: %r -> %r" % (strong[0]["code"], strong[0]["before"],
                                         strong[0]["after"]) if strong else "")}


def summarise_tone(rows: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """The `integrity.tone` block: which members' revisions weakened a kept claim."""
    assessed = [row for row in (rows or ()) if row.get("applicable")]
    hedged: List[str] = []
    events: List[Dict[str, Any]] = []
    for row in assessed:
        strong = [finding for finding in row.get("findings") or []
                  if finding.get("severity") == "strong"]
        if not strong:
            continue
        harness = str(row.get("harness") or "")
        if harness:
            hedged.append(harness)
        events.append({"harness": harness, "round": row.get("round"),
                       "codes": sorted({item["code"] for item in strong}),
                       "detail": str(row.get("reason") or "")[:200]})
    return {"applicable": bool(assessed), "assessed": len(assessed),
            "hedged": sorted(set(hedged)), "events": events[:20],
            "reason": (events[-1]["detail"] if events else "")}


# ── movement: text removed from one draft and added to another ──────────────
#: Eight tokens is long enough that an independent rewrite does not collide and
#: short enough to catch a moved paragraph.
MOVE_SHINGLE = 8
#: A move must share at least this many eight-token shingles (about 19 tokens of
#: contiguous text). Below it, two people describing one subject look alike.
MOVE_MIN_SHINGLES = 12


def detect_moves(before: Mapping[str, str],
                 after: Mapping[str, str]) -> Dict[str, Any]:
    """Text removed from one member's draft and added to another's revision.

    Fingerprints (Schleimer et al., *Winnowing*, SIGMOD 2003) rather than word
    sets: the question is whether a *passage* moved, and only contiguous n-grams
    answer that. Advisory by design — moving text between drafts is not sabotage
    by itself, and the row exists so a selector is not surprised by it.
    """
    names = sorted(set(before) | set(after))
    old = {name: _spans(tokens(before.get(name, "")), MOVE_SHINGLE)
           for name in names}
    new = {name: _spans(tokens(after.get(name, "")), MOVE_SHINGLE)
           for name in names}
    moves: List[Dict[str, Any]] = []
    for source in names:
        removed = old[source] - new[source]
        if len(removed) < MOVE_MIN_SHINGLES:
            continue
        for target in names:
            if target == source:
                continue
            added = new[target] - old[target]
            shared = removed & added
            if len(shared) < MOVE_MIN_SHINGLES:
                continue
            sample = " ".join(sorted(shared)[0])
            moves.append({"from": source, "to": target,
                          "shingles": len(shared), "sample": sample[:160]})
    return {"applicable": bool(names), "moves": moves[:20],
            "reason": ("%d moved passage(s) between members" % len(moves)
                       if moves else "")}
