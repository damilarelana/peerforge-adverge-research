"""Work-kind detection and the pattern catalogue (Agent Management Science).

The AMS programme argues that the *structure* should match the *task*: the same
agents explore apart / prove together / judge independently for a hard problem,
but a review, a set of meeting minutes, a story, an image brief and a code repair
are different kinds of work with different natural steps. The ASRI builder makes
this concrete with named systems; this module is the product-side answer:

* :func:`classify_work` decides **what kind of work this is** from weighted,
  deterministic evidence (operator hint, declared input artifact, requested
  output, sub-process role). A confident decision names a pattern; an unconfident
  one says `general` with low confidence and records why. It never guesses
  silently.
* :data:`PATTERNS` is the catalogue: the general phased structure plus the
  task-specific systems (review a draft, the prover, write a story, prepare
  meeting minutes, create an image), as ordered steps of typed kinds —
  work-apart, work-together, combine, choose, outside-check (with a bounded
  retry edge), work-alone, final. Only the *pattern structure* comes from the
  ASRI builder systems (`agent-sciences/systems`, fetched 2026-12-04, which
  carries no license); the wording here is this product's own.
* :class:`PatternRunner` executes a pattern with the product's own agent
  callable: one invocation scope per step call, bounded payloads, the same
  explicit-verdict check, the pattern's retry edge, and a report that names the
  work kind, the pattern, every call and every unresolved objection.

The catalogue is **advisory by default** in every product. It is recorded at
ingress and on child units (batch items, chain steps, phased sub-steps); only an
operator opt-in changes which structure runs, and the general structure remains
the measured PhaseRunner path, not a second implementation in this module.

``INTEGRAL`` is the measured fact a capability contract reads.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from adverge.orchestration.runtime import ActivityRegistry, snapshot_from

INTEGRAL = True

#: The kinds of work a unit can be. `general` is the honest fallback.
WORK_KINDS: Tuple[str, ...] = (
    "general",
    "review",
    "proof",
    "creative_writing",
    "minutes_extraction",
    "image_generation",
    "code_repair",
)

#: Which named pattern a kind should use.
PATTERN_FOR_KIND: Dict[str, str] = {
    "general": "general",
    "review": "review_a_draft",
    "proof": "general",          # the prover *is* the general structure
    "creative_writing": "write_a_story",
    "minutes_extraction": "prepare_meeting_minutes",
    "image_generation": "create_an_image",
    "code_repair": "general",
}

#: Below this weighted score the classifier answers `general` with low confidence.
CONFIDENT_AT = 3.0

#: An outside check judges evidence; it must not carry a step's whole transcript.
CHECK_INPUT_CAP = 2500
CHECK_EVIDENCE_CAP = 2500
CHECK_PROMPT_CAP = 14000

#: An explicit operator hint outranks every textual signal.
HINT_WEIGHT = 10.0
#: The product's existing task_kind classifier is a strong second.
TASK_KIND_WEIGHT = 6.0
#: A declared input artifact or a requested output form.
ARTIFACT_WEIGHT = 3.0
#: A sub-process role label ("critique", "verify", "draft", ...).
ROLE_WEIGHT = 2.0

#: (regex, weight, label) per kind. Deterministic and case-insensitive.
KIND_SIGNALS: Dict[str, Tuple[Tuple[str, float, str], ...]] = {
    "review": (
        (r"\breview (this|my|the) (draft|essay|paper|text|chapter)\b", 4.0, "review-a-draft phrasing"),
        (r"\bcritique\b", 2.0, "critique"),
        (r"\b(proofread|editorial feedback)\b", 3.0, "proofread/editorial"),
        (r"\bverified review\b", 4.0, "verified-review output"),
        (r"\bthree angles\b|\b3 angles\b", 3.0, "three-angle review"),
    ),
    "minutes_extraction": (
        (r"\bmeeting (transcript|minutes)\b", 4.0, "meeting transcript/minutes"),
        (r"\baction items?\b", 2.5, "action items"),
        (r"\b(attendees|decisions|open questions)\b", 1.5, "minutes sections"),
        (r"\btranscript\b", 2.0, "transcript input"),
        (r"\bverified (meeting )?minutes\b", 4.0, "verified-minutes output"),
    ),
    "creative_writing": (
        (r"\b(short story|flash fiction|narrative)\b", 4.0, "story output"),
        (r"\bpremises?\b", 2.5, "premises"),
        (r"\b(story|fiction)\b", 1.5, "story"),
        (r"\btitle\b.*\bword\b|\bword count\b", 1.0, "word-count output"),
    ),
    "image_generation": (
        (r"\b(image|photo|illustration|poster|visual)\b.*\b(brief|prompt|direction)\b", 4.0, "image brief/direction"),
        (r"\bgenerate (an? )?(image|picture|illustration)\b", 4.0, "generate-image request"),
        (r"\b(camera framing|lighting|color palette|visual composition)\b", 2.0, "visual-composition terms"),
        (r"\bart direction\b", 2.0, "art direction"),
    ),
    "proof": (
        (r"\b(prove|disprove|theorem|lemma|conjecture|counterexample)\b", 3.0, "proof vocabulary"),
        (r"\b(proof or gap report|gap report)\b", 4.0, "proof-or-gap output"),
        (r"\bfind all (integers|functions|pairs)\b", 2.5, "olympiad phrasing"),
    ),
    "code_repair": (
        (r"\b(bug|stack trace|traceback|failing test|regression)\b", 3.0, "bug vocabulary"),
        (r"\b(repo|repository|patch|unit tests?)\b", 1.5, "code-repair vocabulary"),
        (r"\b(failing|broken)\b", 1.5, "failure vocabulary"),
        (r"```(python|js|typescript|rust|go|java)\b", 2.0, "embedded code"),
    ),
}

#: The product's own `task_kind` vocabulary mapped onto work kinds.
TASK_KIND_MAP: Dict[str, str] = {
    "proof": "proof",
    "math": "proof",
    "research": "general",
    "review": "review",
    "critique": "review",
    "code": "code_repair",
    "coding": "code_repair",
    "patch": "code_repair",
    "extract": "minutes_extraction",
    "extraction": "minutes_extraction",
    "minutes": "minutes_extraction",
    "writing": "creative_writing",
    "story": "creative_writing",
    "image": "image_generation",
    "visual": "image_generation",
    "draft_finalization": "review",
    "finalization": "review",
    "final_output": "review",
    "meeting_minutes": "minutes_extraction",
    "minutes_preparation": "minutes_extraction",
    "story_writing": "creative_writing",
    "prover": "proof",
    "verification": "review",
    "general": "general",
}


def _task_kind_hint(value: Any) -> str:
    """Read a task-kind hint from a string or the pipeline's advisory record.

    ``run_pipeline`` stores ``task_kind`` as the advisory dict
    ``{"task_kind": {"kind": ...}, "route": ...}``; a mode runner that reads
    that block must not stringify the whole dict and lose the kind. A direct
    string remains the public test/CLI shape.
    """
    if isinstance(value, Mapping):
        nested = value.get("task_kind")
        if isinstance(nested, Mapping):
            value = nested.get("kind") or nested.get("task_kind") or ""
        elif nested:
            value = nested
        else:
            value = value.get("kind") or value.get("work_kind") or ""
    return str(value or "").strip().lower()

#: Role labels that *imply* a step's work kind inside a workflow.
ROLE_SIGNALS: Dict[str, str] = {
    "critic": "review", "critique": "review", "reviewer": "review",
    "verify": "review", "verifier": "review", "judge": "review",
    "extract": "minutes_extraction", "minutes": "minutes_extraction",
    "story": "creative_writing", "writer": "creative_writing",
    "premise": "creative_writing", "editor": "creative_writing",
    "image": "image_generation", "render": "image_generation",
    "direction": "image_generation", "brief": "image_generation",
    "prove": "proof", "proof": "proof", "theorem": "proof",
    "repair": "code_repair", "fix": "code_repair", "test": "code_repair",
}


def _scores(text: str) -> Dict[str, List[Dict[str, Any]]]:
    value = str(text or "")
    rows: Dict[str, List[Dict[str, Any]]] = {}
    for kind, signals in KIND_SIGNALS.items():
        for pattern, weight, label in signals:
            if re.search(pattern, value, re.I):
                rows.setdefault(kind, []).append(
                    {"signal": label, "weight": weight})
    return rows


def classify_work(text: Any, *, hints: Optional[Mapping[str, Any]] = None,
                  role: str = "", inherited: str = "") -> Dict[str, Any]:
    """Decide what kind of work a unit is, with evidence, never silently.

    Signals, strongest first: an explicit operator hint (`hints["work_kind"]`),
    the product's `task_kind` (`hints["task_kind"]`), textual signals in the
    unit's own text, and the role label. Below :data:`CONFIDENT_AT` the answer is
    `general` with low confidence; a child unit with no strong signal of its own
    inherits its parent's kind and says so.
    """
    hints = dict(hints or {})
    scores: Dict[str, float] = {}
    evidence: List[Dict[str, Any]] = []

    def add(kind: str, weight: float, signal: str) -> None:
        if kind not in WORK_KINDS:
            return
        scores[kind] = scores.get(kind, 0.0) + weight
        evidence.append({"kind": kind, "signal": signal, "weight": weight})

    explicit = str(hints.get("work_kind") or "").strip().lower()
    if explicit:
        add(explicit if explicit in WORK_KINDS else "general",
            HINT_WEIGHT, "operator work_kind hint")
    task_kind = _task_kind_hint(hints.get("task_kind"))
    if task_kind:
        mapped = TASK_KIND_MAP.get(task_kind)
        if mapped:
            add(mapped, TASK_KIND_WEIGHT, "task_kind=%s" % task_kind)
    for kind, rows in _scores(text).items():
        for row in rows:
            add(kind, float(row["weight"]),
                "%s: %s" % (kind, row["signal"]))
    role_key = re.sub(r"[^a-z]+", " ", str(role or "").lower()).split()
    for word in role_key:
        mapped = ROLE_SIGNALS.get(word)
        if mapped:
            add(mapped, ROLE_WEIGHT, "role=%s" % word)

    ranked = sorted(scores.items(), key=lambda pair: -pair[1])
    total = sum(scores.values()) or 0.0
    top_kind, top_score = ranked[0] if ranked else ("general", 0.0)
    low_confidence = top_score < CONFIDENT_AT
    if low_confidence and inherited in WORK_KINDS:
        return {
            "kind": inherited,
            "pattern": PATTERN_FOR_KIND[inherited],
            "confidence": 0.4,
            "low_confidence": False,
            "evidence": evidence + [{"kind": inherited,
                                     "signal": "inherited from parent unit",
                                     "weight": 0.0}],
            "alternatives": [{"kind": kind, "score": round(score, 2)}
                             for kind, score in ranked],
        }
    kind = "general" if low_confidence else top_kind
    confidence = 0.0 if total <= 0 else min(1.0, top_score / total)
    return {
        "kind": kind,
        "pattern": PATTERN_FOR_KIND[kind],
        "confidence": round(confidence, 3) if not low_confidence else round(
            max(confidence, 0.2), 3),
        "low_confidence": low_confidence,
        "evidence": evidence,
        "alternatives": [{"kind": other, "score": round(score, 2)}
                         for other, score in ranked],
    }


def child_work_unit(parent: Mapping[str, Any], text: Any, *,
                    role: str = "") -> Dict[str, Any]:
    """Classify a sub-workflow/sub-process unit, inheriting the parent's kind.

    A batch item or a chain step is a child of the surrounding workflow; it keeps
    the parent's kind unless its own text carries a strong signal. The returned
    dict is the same shape as :func:`classify_work`.
    """
    parent_kind = str((parent or {}).get("kind") or "")
    return classify_work(text, role=role, inherited=parent_kind)


# ── pattern catalogue ─────────────────────────────────────────────────────

@dataclass(frozen=True)
class Step:
    """One step of a pattern, in the vocabulary of the ASRI builder systems."""

    id: str
    name: str
    kind: str                    # work_apart | work_together | combine |
                                 # choose | outside_check | work_alone | final
    task: str
    inputs: Tuple[str, ...] = ()     # "$input:<id>" or a prior step id
    lenses: Tuple[str, ...] = ()     # distinct angles for work-apart members
    members: int = 1
    rounds: int = 1
    criterion: str = ""              # outside_check acceptance criterion
    artifact_input: str = ""         # the input an outside check publishes
    artifact_inputs: Tuple[str, ...] = ()  # several steps, concatenated
    coverage_items: str = ""         # step whose `ITEM:` lines must appear
    coverage_min_overlap: float = 0.5
    evidence_chars: int = 0          # per-member cap for lists (0 = default)
    retry_target: str = ""
    max_retries: int = 0
    on_exhausted: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "name": self.name, "kind": self.kind,
            "inputs": list(self.inputs), "members": self.members,
            "rounds": self.rounds, "lenses": list(self.lenses),
            "criterion": self.criterion,
            "artifact_input": self.artifact_input,
            "artifact_inputs": list(self.artifact_inputs),
            "coverage_items": self.coverage_items,
            "coverage_min_overlap": self.coverage_min_overlap,
            "evidence_chars": self.evidence_chars,
            "retry_target": self.retry_target,
            "max_retries": self.max_retries, "on_exhausted": self.on_exhausted,
        }


@dataclass(frozen=True)
class Pattern:
    """One named structure: the general phased one or a task-specific system."""

    id: str
    name: str
    description: str
    inputs: Tuple[Tuple[str, str], ...]   # (input id, human name)
    steps: Tuple[Step, ...]
    output_step: str
    source: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {"id": self.id, "name": self.name,
                "description": self.description,
                "inputs": [{"id": key, "name": name} for key, name in self.inputs],
                "steps": [step.as_dict() for step in self.steps],
                "output_step": self.output_step, "source": self.source}


GENERAL_STEPS: Tuple[Step, ...] = (
    Step("explore", "Explore", "work_apart",
         "Work on the problem independently. Propose a candidate answer, "
         "challenge one of your own assumptions, and note an alternative angle "
         "worth testing.", inputs=("$input:problem",), members=3),
    Step("prove", "Prove", "work_together",
         "Select the strongest candidate answer and work together to prove or "
         "disprove it rigorously. Record every decisive check and open "
         "objection.", inputs=("$input:problem", "explore"), members=4, rounds=2),
    Step("judge", "Judge", "outside_check",
         "Accept only a complete, sound result with every decisive step "
         "independently re-verified; otherwise reject with the exact gap.",
         inputs=("$input:problem", "prove"), artifact_input="prove", criterion=(
             "Accept only a complete, sound result with every decisive step "
             "independently re-verified; otherwise reject with the exact gap."),
         retry_target="explore", max_retries=1,
         on_exhausted="Report the unresolved gap and the checks attempted."),
)

PATTERNS: Dict[str, Pattern] = {
    "general": Pattern(
        id="general", name="General phased problem solving",
        description=("Explore apart, prove together, judge independently, with a "
                     "bounded backtrack to the exploration."),
        inputs=(("problem", "Problem"),), steps=GENERAL_STEPS,
        output_step="judge", source="AMS general structure (AGENTS.md 2026-12-04)"),
    "review_a_draft": Pattern(
        id="review_a_draft", name="Review a draft",
        description=("Three independent critics, a synthesis that preserves "
                     "disagreements, and an outside check of the review's claims."),
        inputs=(("draft", "Draft text"),),
        steps=(
            Step("critics", "Review from 3 angles", "work_apart",
                 "Critique the draft strictly from your assigned angle, quoting "
                 "specific claims and explaining concrete consequences. End with "
                 "one line per distinct blocking issue: `ITEM: <one sentence, "
                 "with the concrete consequence>` — never merge two issues into "
                 "one ITEM line.",
                 inputs=("$input:draft",), members=3, lenses=(
                     "Clarity and structure: vague terms, unstated assumptions, "
                     "places where the argument leaps.",
                     "Evidence and edge cases: whether the cited evidence "
                     "supports the claim, including sample, variance and "
                     "confound risks.",
                     "Counterarguments and alternatives: the strongest opposing "
                     "view or a simpler design the author did not consider.")),
            Step("synthesize", "Synthesize review", "combine",
                 "Merge the angle critiques into one actionable review with "
                 "three sections: Blocking issues, Concrete recommendations, and "
                 "Open tensions. Under Blocking issues, write one numbered item "
                 "for every distinct blocking issue raised by any critic — do "
                 "not merge, drop or reinterpret one; if two critics raise the "
                 "same issue, list it once and cite both. Preserve genuine "
                 "disagreements instead of averaging them away.",
                 inputs=("$input:draft", "critics"), evidence_chars=2500),
            Step("verify", "Verify claims", "outside_check",
                 "Accept only if every critique accurately quotes the draft (no "
                 "strawmanning), survives a counterfactual check on the "
                 "reviewer's own recommendation, preserves genuine "
                 "disagreements, and contains every blocking issue raised by any "
                 "critic — a synthesis that silently drops an issue fails.",
                 inputs=("$input:draft", "synthesize", "critics"),
                 artifact_input="synthesize", coverage_items="critics",
                 criterion=(
                     "Accept only if every critique accurately quotes the draft "
                     "(no strawmanning), survives a counterfactual check on the "
                     "reviewer's own recommendation, preserves genuine "
                     "disagreements, and contains every blocking issue raised by "
                     "any critic — a synthesis that silently drops an issue "
                     "fails."),
                 retry_target="synthesize", max_retries=1,
                 on_exhausted="Return the review alongside any unresolved "
                              "factual or counterfactual objections."),
        ),
        output_step="verify",
        source="ASRI builder system review-a-draft (structure only)"),
"review_a_draft_split": Pattern(
        id="review_a_draft_split", name="Review a draft (two-call synthesis)",
        description=("Three critics, then a blocking-issues call and a "
                     "recommendations/open-tensions call, then an outside check "
                     "of the combined review — the split defends the synthesis "
                     "against the output-budget truncation measured in §53–56."),
        inputs=(("draft", "Draft text"),),
        steps=(
            Step("critics", "Review from 3 angles", "work_apart",
                 "Critique the draft strictly from your assigned angle, quoting "
                 "specific claims and explaining concrete consequences. End with "
                 "one line per distinct blocking issue: `ITEM: <one sentence, "
                 "with the concrete consequence>` — never merge two issues into "
                 "one ITEM line.", inputs=("$input:draft",), members=3, lenses=(
                     "Clarity and structure: vague terms, unstated assumptions, "
                     "places where the argument leaps.",
                     "Evidence and edge cases: whether the cited evidence "
                     "supports the claim, including sample, variance and "
                     "confound risks.",
                     "Counterarguments and alternatives: the strongest opposing "
                     "view or a simpler design the author did not consider.")),
            Step("blocking", "Synthesize the blocking issues", "combine",
                 "Write only the Blocking issues section of a review: one "
                 "numbered item for every distinct blocking issue raised by any "
                 "critic, each with its concrete consequence. List an issue once "
                 "and cite both critics if two raised it. Do not add other "
                 "sections.", inputs=("$input:draft", "critics"),
                 evidence_chars=2500),
            Step("rest", "Synthesize recommendations and open tensions", "combine",
                 "Using the critiques and the blocking-issues draft, write the "
                 "remaining sections: Concrete recommendations, then Open "
                 "tensions. Do not repeat the blocking issues verbatim; preserve "
                 "genuine disagreements instead of averaging them away.",
                 inputs=("$input:draft", "critics", "blocking"),
                 evidence_chars=2500),
            Step("verify", "Verify claims", "outside_check",
                 "Accept only if every critique accurately quotes the draft (no "
                 "strawmanning), survives a counterfactual check on the "
                 "reviewer's own recommendation, preserves genuine "
                 "disagreements, and contains every blocking issue raised by any "
                 "critic — a synthesis that silently drops an issue fails.",
                 inputs=("$input:draft", "blocking", "rest", "critics"),
                 artifact_inputs=("blocking", "rest"), coverage_items="critics",
                 criterion=(
                     "Accept only if every critique accurately quotes the draft "
                     "(no strawmanning), survives a counterfactual check on the "
                     "reviewer's own recommendation, preserves genuine "
                     "disagreements, and contains every blocking issue raised by "
                     "any critic — a synthesis that silently drops an issue "
                     "fails."),
                 retry_target="blocking", max_retries=1,
                 on_exhausted="Return the review alongside any unresolved "
                              "factual or counterfactual objections."),
        ),
        output_step="verify",
        source="ASRI builder system review-a-draft (structure only), split for the "
               "measured output-budget limit (§53–56)"),
    "prepare_meeting_minutes": Pattern(
        id="prepare_meeting_minutes", name="Prepare meeting minutes",
        description=("Extract separately, combine into minutes, verify every "
                     "decision, action and quote against the transcript."),
        inputs=(("transcript", "Meeting transcript"),),
        steps=(
            Step("extract", "Extract separately", "work_apart",
                 "Extract only items directly supported by what the speakers "
                 "said, quoting the supporting line for every item.",
                 inputs=("$input:transcript",), members=3, lenses=(
                     "Confirmed decisions only, with exact quotes; exclude "
                     "tentative proposals.",
                     "Action items with owner and due date; mark a missing owner "
                     "as Unassigned and a missing date as TBD, never guess.",
                     "Open questions, risks and unresolved disagreements so "
                     "dissenting views are preserved.")),
            Step("draft", "Draft minutes", "combine",
                 "Combine the separate extractions into concise Markdown minutes "
                 "with three sections: Decisions, Action items (a table with "
                 "item, owner, due date and quote), and Open questions. If "
                 "revision objections are supplied, fix every cited issue.",
                 inputs=("$input:transcript", "extract")),
            Step("verify", "Verify minutes", "outside_check",
                 "Accept only if every decision, action item, owner, due date "
                 "and quote is supported by the transcript, missing owners and "
                 "dates are marked Unassigned/TBD, and open disagreements are "
                 "preserved.",
                 inputs=("$input:transcript", "draft"), artifact_input="draft",
                 criterion=(
                     "Accept only if every decision, action item, owner, due "
                     "date and quote is supported by the transcript, missing "
                     "owners and dates are marked Unassigned/TBD, and open "
                     "disagreements are preserved."),
                 retry_target="draft", max_retries=1,
                 on_exhausted="Return the draft minutes with an explicit list of "
                              "any unverified items."),
        ),
        output_step="verify",
        source="ASRI builder system prepare-meeting-minutes (structure only)"),
    "create_an_image": Pattern(
        id="create_an_image", name="Create an image",
        description=("Three visual directions, one chosen brief, an outside "
                     "check of the brief, then the render from the checked brief."),
        inputs=(("concept", "Concept"),),
        steps=(
            Step("directions", "Explore directions", "work_apart",
                 "Pitch one distinct visual composition for the concept: camera "
                 "framing, lighting, colour palette, focal detail and mood.",
                 inputs=("$input:concept",), members=3, lenses=(
                     "Cinematic wide shot emphasising atmosphere, scale and "
                     "dramatic light.",
                     "Storybook illustration emphasising warm handcrafted texture "
                     "and character detail.",
                     "Graphic editorial poster emphasising bold silhouette, "
                     "negative space and colour contrast.")),
            Step("brief", "Write image brief", "choose",
                 "Select the strongest visual direction and expand it into a "
                 "crisp, concrete image-generation prompt: subject, setting, "
                 "lighting, composition, style, and details to avoid. Drop the "
                 "unselected directions.",
                 inputs=("$input:concept", "directions")),
            Step("brief_check", "Check image brief", "outside_check",
                 "Accept only if the brief is faithful to the concept, free of "
                 "conflicting style cues, and specific enough to render; reject "
                 "with the exact ambiguity.",
                 inputs=("$input:concept", "brief"), artifact_input="brief",
                 criterion=(
                     "Accept only if the brief is faithful to the concept, free "
                     "of conflicting style cues, and specific enough to render; "
                     "reject with the exact ambiguity."),
                 retry_target="brief", max_retries=1,
                 on_exhausted="Proceed with the clearest brief and note any "
                              "remaining trade-off."),
            Step("render", "Generate image", "work_alone",
                 "Generate the final image directly from the checked brief using "
                 "your image tool; present the image with a two-sentence summary "
                 "of the chosen direction.", inputs=("brief_check",)),
        ),
        output_step="render",
        source="ASRI builder system create-an-image (structure only)"),
    "write_a_story": Pattern(
        id="write_a_story", name="Write a story",
        description=("Generate diverse premises, choose one winner, write from "
                     "it alone, then edit for clarity without losing the choice."),
        inputs=(("topic", "Topic"),),
        steps=(
            Step("premises", "Generate premises", "work_alone",
                 "Invent distinct story premises with varied conflicts and a "
                 "consequential choice for a character; two sentences per "
                 "premise.", inputs=("$input:topic",)),
            Step("select", "Choose a premise", "choose",
                 "Ignore probability estimates. Choose the single premise where "
                 "the topic forces the most interesting choice, and expand it "
                 "into one concrete paragraph: the pressure, the choice, and "
                 "what changes afterward. Discard the unselected premises.",
                 inputs=("premises",)),
            Step("write", "Write the story", "work_alone",
                 "Write an original 500-700 word short story from the winning "
                 "sketch. Choose a point of view that lets the reader feel the "
                 "choice and see its consequence.", inputs=("$input:topic",
                                                             "select")),
            Step("edit", "Edit the story", "work_alone",
                 "Edit for clarity, continuity and economy while preserving the "
                 "central choice and its consequence. Return the finished story "
                 "with a title.", inputs=("select", "write")),
        ),
        output_step="edit",
        source="ASRI builder system write-a-story (structure only)"),
}

#: A named pattern that is the general structure under another name.
PATTERN_ALIASES: Dict[str, str] = {"prover": "general"}


def pattern(pattern_id: Any) -> Pattern:
    """Resolve a pattern id (alias-aware); ``general`` for an unknown id."""
    key = str(pattern_id or "general").strip().lower().replace("-", "_")
    key = PATTERN_ALIASES.get(key, key)
    return PATTERNS.get(key) or PATTERNS["general"]


def patterns_payload() -> List[Dict[str, Any]]:
    """The catalogue as data, for an API or a doc generator."""
    return [PATTERNS[key].as_dict() for key in PATTERNS]


# ── runner ────────────────────────────────────────────────────────────────

def _bounded(text: Any, cap: int) -> str:
    value = str(text or "")
    if len(value) <= cap:
        return value
    head = value[: int(cap * 0.6)]
    tail = value[-int(cap * 0.35):]
    return head + "\n[... context cut: %d of %d characters omitted ...]\n" % (
        len(value) - len(head) - len(tail), len(value)) + tail


def _parse_verdict(text: Any) -> Tuple[str, str]:
    try:
        from adverge.orchestration.phases import parse_verdict
        return parse_verdict(text)
    except Exception:  # noqa: BLE001 - a missing parser is a conservative reject
        words = re.findall(r"(?i)\b(ACCEPT|REJECT)\b", str(text or ""))
        if len(set(word.upper() for word in words)) == 1:
            return words[0].upper(), str(text or "")[:400]
        return "REJECT", "no unambiguous verdict"



#: Function words a coverage comparison should not count as evidence.
_COVERAGE_STOP = frozenset("""
about above after again against almost also although always among another
because before being below between both cannot could does doing down during
each either enough even every from further have having here however into
itself just like made make many more most much must neither never only
other over same should since some such than that their them then there
these they this those through under until very want were what when where
which while with within without would your
""".split())


def _content_tokens(text: Any) -> set:
    return {word for word in re.findall(r"[a-z0-9]{4,}", str(text or "").lower())
            if word not in _COVERAGE_STOP}


def _item_lines(texts: Sequence[str]) -> List[str]:
    """Every distinct ``ITEM:`` line a source step declared, in order.

    Critics often raise the same issue from two angles; the gate must count
    *distinct* issues or a synthesis is asked to cover the same point twice and
    the output budget explodes. Near-duplicates (Jaccard >= 0.6 on content words)
    are merged into the first occurrence.
    """
    items: List[str] = []
    seen: List[set] = []
    for text in texts:
        for line in str(text or "").splitlines():
            match = re.match(r"\s*ITEM\s*:\s*(.+?)\s*$", line, re.I)
            if not match:
                continue
            label = match.group(1)
            wanted = _content_tokens(label)
            if wanted and any(
                    len(wanted & other) / max(1, len(wanted | other)) >= 0.6
                    for other in seen):
                continue
            seen.append(wanted)
            items.append(label)
    return items


def _coverage_missing(items: Sequence[str], artifact: Any,
                      min_overlap: float) -> List[str]:
    """Items whose content words the artifact does not carry."""
    review = _content_tokens(artifact)
    missing: List[str] = []
    for item in items:
        wanted = _content_tokens(item)
        if not wanted:
            continue
        overlap = len(wanted & review) / len(wanted)
        if overlap < float(min_overlap):
            missing.append(item)
    return missing


def _settle_pattern_live(live: Any, payload: Any) -> None:
    """Settle one live unit from what its step call produced."""
    if not isinstance(payload, Mapping):
        live.settle("failed", error="step returned no mapping")
        return
    text = str(payload.get("text") or "")
    if text.strip():
        live.append_output(text[:2000]).settle("completed")
    else:
        live.settle("failed", error=str(payload.get("error") or "no text"))


class PatternRunner:
    """Run one named pattern with the product's own agent callable."""

    def __init__(self, *, task_id: str, task_dir: Path | str,
                 run_agent: Callable[[str, str, Dict[str, Any], Any],
                                     Dict[str, Any]],
                 pattern_id: str = "general", inputs: Optional[Mapping[str, str]] = None,
                 check: Optional[Callable[[str, str, Dict[str, Any], Any],
                                          Dict[str, Any]]] = None,
                 work_kind: str = "", workers: int = 3,
                 window: Optional[int] = None, goal: str = "",
                 split_synthesis: bool = False,
                 runtime: Optional[ActivityRegistry] = None) -> None:
        self.task_id = str(task_id)
        self.task_dir = Path(task_dir)
        self.run_agent = run_agent
        self.check = check
        self.pattern = pattern(pattern_id)
        # The two-call synthesis is an opt-in variant: it exists because the
        # single-call review was measured to exhaust the model's output budget
        # (§53–56), and the split keeps each call short enough to finish.
        if split_synthesis and self.pattern.id == "review_a_draft":
            self.pattern = PATTERNS["review_a_draft_split"]
        self.inputs = {key: str(value) for key, value in (inputs or {}).items()}
        missing = [key for key, _name in self.pattern.inputs
                   if not self.inputs.get(key)]
        if missing:
            raise ValueError("pattern %s needs input(s): %s"
                             % (self.pattern.id, ", ".join(missing)))
        self.work_kind = str(work_kind or "")
        self.workers = max(1, int(workers))
        self.window = window
        self.runtime = runtime
        self.goal = str(goal or "")
        self._lock = threading.Lock()

    # ── calls and prompts ────────────────────────────────────────────────
    def _prompt(self, step: Step, output: Dict[str, Any],
                feedback: str = "", *, check: bool = False) -> str:
        cap_in = CHECK_INPUT_CAP if check else 8000
        cap_ev = ((CHECK_EVIDENCE_CAP if check else 4000)
                  if not step.evidence_chars else step.evidence_chars)
        parts = [step.task]
        refs = []
        for ref in step.inputs:
            if ref.startswith("$input:"):
                key = ref[len("$input:"):]
                refs.append("Input — %s:\n%s" % (
                    key, _bounded(self.inputs.get(key, ""), cap_in)))
            elif output.get(ref):
                value = output[ref]
                if isinstance(value, list):
                    for index, item in enumerate(value, 1):
                        refs.append("Step %s — member %d:\n%s" % (
                            ref, index, _bounded(item, cap_ev)))
                else:
                    refs.append("Step %s output:\n%s" % (ref, _bounded(value, cap_in)))
        if refs:
            parts += ["", "\n\n".join(refs)]
        if feedback:
            parts += ["", "Revision objections to fix (address every one):",
                      _bounded(feedback, cap_ev)]
        prompt = "\n".join(parts).strip()
        if check:
            prompt = _bounded(prompt, CHECK_PROMPT_CAP)
        return prompt

    def _resolve(self, ref: str, output: Mapping[str, Any]) -> str:
        if ref.startswith("$input:"):
            return self.inputs.get(ref[len("$input:"):], "")
        value = output.get(ref, "")
        if isinstance(value, list):
            return "\n\n---\n\n".join(str(item) for item in value)
        return str(value)

    def _call(self, step: Step, role: str, prompt: str,
              meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        from adverge.runner.invocation import InvocationScope

        root = self.task_dir / "pattern" / self.pattern.id / step.id / role
        root.mkdir(parents=True, exist_ok=True)
        invocation = "%s.pattern.%s.%s" % (self.task_id, step.id, role)
        call: Dict[str, Any] = {"step": step.id, "role": role,
                                "invocation": invocation, "status": "failed",
                                "text": "", "artifact": "", "error": "",
                                "kind": step.kind, "prompt": _bounded(prompt, 2000)}
        live = None
        if self.runtime is not None:
            kind = ("phase" if step.kind == "outside_check" else "subagent")
            live = self.runtime.unit(kind, "%s/%s" % (step.id, role))
            live.registry._start(live.unit)
        try:
            scope = InvocationScope.begin(
                root, task_id=self.task_id, invocation_id=invocation,
                harness="pattern", phase=step.id, window=self.window,
                goal=self.goal or prompt[:200],
                constraints=("pattern step", "bounded payload", "fresh scope"),
                refs=(),
                runtime_id=live.unit.id if live is not None else "",
                parent_id=self.task_id)
            scope.observe(prompt)
            try:
                callable_ = (self.check if step.kind == "outside_check"
                             else self.run_agent)
                payload = callable_(
                    role, prompt, dict(meta or {}, step=step.id,
                                       kind=step.kind), scope)
                if live is not None:
                    _settle_pattern_live(live, payload)
            except Exception as exc:  # noqa: BLE001 - a failed step is named
                call["error"] = "%s: %s" % (type(exc).__name__, exc)
                if live is not None:
                    live.settle("failed", error=call["error"])
                scope.handoff(status="failed", pending=("continue or retry",),
                              evidence=[{"error": call["error"][:200]}])
                scope.complete(status="failed")
                return call
            text = str((payload or {}).get("text") or "")
            if not text.strip():
                call["error"] = str((payload or {}).get("error") or "no text")
                if live is not None:
                    live.settle("failed", error=call["error"])
                scope.complete(status="failed")
                return call
            call["text"] = text
            call["status"] = "completed"
            scope.effect("result", "%s:%s" % (step.id, role),
                         "%d chars" % len(text))
            scope.complete(status="completed")
            return call
        except Exception as exc:  # noqa: BLE001 - the scope itself failed
            call["error"] = "%s: %s" % (type(exc).__name__, exc)
            return call

    def _parallel(self, step: Step,
                  jobs: Sequence[Tuple[str, str]]) -> List[Dict[str, Any]]:
        """Run independent member calls, at most ``workers`` at a time, in order."""
        if self.workers <= 1 or len(jobs) <= 1:
            return [self._call(step, role, prompt) for role, prompt in jobs]
        with ThreadPoolExecutor(max_workers=min(self.workers, len(jobs))) as pool:
            futures = [pool.submit(self._call, step, role, prompt)
                       for role, prompt in jobs]
            return [future.result() for future in futures]

    def run(self) -> Dict[str, Any]:
        output: Dict[str, Any] = {}
        calls: List[Dict[str, Any]] = []
        attempts: List[Dict[str, Any]] = []
        feedback = ""
        retries = 0
        status = "completed"
        unresolved: List[str] = []

        steps = list(self.pattern.steps)
        index = 0
        while index < len(steps):
            step = steps[index]
            if step.kind == "work_apart":
                lenses = list(step.lenses) or [""] * step.members
                jobs = []
                for number, lens in enumerate(lenses, 1):
                    prompt = self._prompt(step, output, feedback)
                    if lens:
                        prompt += "\n\nYour lens: %s" % lens
                    jobs.append(("%s-%02d" % (step.id, number), prompt))
                rows = self._parallel(step, jobs)
                calls.extend(rows)
                output[step.id] = [row["text"] for row in rows
                                   if row["status"] == "completed"]
                if not output[step.id]:
                    status = "failed"
                    break
            elif step.kind == "work_together":
                notes: List[str] = []
                for round_index in range(1, step.rounds + 1):
                    jobs = []
                    for member in range(1, step.members + 1):
                        prompt = self._prompt(step, output, feedback)
                        if round_index > 1:
                            if member - 1 < len(notes):
                                prompt += "\n\nYour previous note:\n%s" % _bounded(
                                    notes[member - 1], 2000)
                            peers = [note for pos, note in enumerate(notes)
                                     if pos != member - 1]
                            for peer_number, peer in enumerate(peers, 1):
                                prompt += "\n\nPeer note %d:\n%s" % (
                                    peer_number, _bounded(peer, 1500))
                        jobs.append(("%s-r%02d-%02d" % (step.id, round_index,
                                                        member), prompt))
                    rows = self._parallel(step, jobs)
                    calls.extend(rows)
                    notes = [row["text"] for row in rows
                             if row["status"] == "completed"]
                    if not notes:
                        break
                if not notes:
                    status = "failed"
                    break
                synthesis = self._call(
                    Step(id=step.id, name=step.name, kind="combine", task=""),
                    "%s-synthesis" % step.id,
                    step.task + "\n\nTeam notes:\n" + "\n\n---\n\n".join(
                        _bounded(note, 4000) for note in notes))
                calls.append(synthesis)
                output[step.id] = synthesis["text"]
                if synthesis["status"] != "completed":
                    status = "failed"
                    break
            elif step.kind in ("combine", "choose", "work_alone"):
                call = self._call(step, "%s-agent" % step.id,
                                  self._prompt(step, output, feedback))
                calls.append(call)
                output[step.id] = call["text"]
                if call["status"] != "completed":
                    status = "failed"
                    break
            elif step.kind == "outside_check":
                prompt = step.criterion + "\n\n" + self._prompt(
                    step, output, feedback, check=True)
                call = self._call(step, "%s-check" % step.id, prompt)
                calls.append(call)
                verdict, reason = _parse_verdict(call["text"])
                if call["status"] != "completed":
                    verdict, reason = "REJECT", call["error"] or "check failed"
                if verdict == "ACCEPT":
                    if step.artifact_inputs:
                        artifact = "\n\n".join(
                            self._resolve(ref, output)
                            for ref in step.artifact_inputs)
                    else:
                        artifact = self._resolve(
                            step.artifact_input or (
                                step.inputs[-1] if step.inputs else ""), output)
                    # Deterministic coverage: an accepted review must still carry
                    # every issue the critics declared. The model check cannot
                    # guarantee this (measured twice in §53); this gate can.
                    items = (_item_lines(output.get(step.coverage_items) or [])
                             if step.coverage_items else [])
                    missing = _coverage_missing(
                        items, artifact, step.coverage_min_overlap) if items else []
                    if missing:
                        attempts.append({
                            "step": step.id, "verdict": "REJECT_COVERAGE",
                            "reason": "the review omits %d of %d declared "
                                      "issue(s)" % (len(missing), len(items)),
                            "coverage_missing": missing,
                            "coverage_checked": len(items)})
                        retries += 1
                        if (step.retry_target and retries <= step.max_retries
                                and any(s.id == step.retry_target for s in steps)):
                            feedback = ("The review omits these declared blocking "
                                        "issues; include each with its concrete "
                                        "consequence:\n" + "\n".join(
                                            "- %s" % item for item in missing))
                            index = next(pos for pos, candidate in enumerate(steps)
                                         if candidate.id == step.retry_target)
                            continue
                        status = "exhausted"
                        unresolved = ["omitted: %s" % item for item in missing]
                        if step.on_exhausted:
                            unresolved.append(step.on_exhausted)
                        output["gap_report"] = (
                            "# Gap report — %s\n\n%s\n\n%s\n" % (
                                self.pattern.id,
                                step.on_exhausted or "coverage gate failed",
                                "\n".join("- %s" % item for item in unresolved)))
                        break
                    output[step.id] = artifact
                    attempts.append({
                        "step": step.id, "verdict": "ACCEPT", "reason": reason,
                        "coverage_checked": len(items),
                        "coverage_missing": []})
                else:
                    attempts.append({"step": step.id, "verdict": "REJECT",
                                     "reason": reason})
                    unresolved = [reason]
                    retries += 1
                    if (step.retry_target and retries <= step.max_retries
                            and any(s.id == step.retry_target for s in steps)):
                        feedback = reason
                        index = next(pos for pos, candidate in enumerate(steps)
                                     if candidate.id == step.retry_target)
                        continue
                    status = "exhausted"
                    if step.on_exhausted:
                        unresolved.append(step.on_exhausted)
                    output["gap_report"] = (
                        "# Gap report — %s\n\n%s\n\n%s\n" % (
                            self.pattern.id, step.on_exhausted or "check failed",
                            "\n".join("- %s" % item for item in unresolved)))
                    break
            elif step.kind == "final":
                output[step.id] = output.get(step.inputs[-1], "") \
                    if step.inputs else ""
            index += 1

        final_text = ""
        if status in ("completed", "exhausted"):
            produced = [key for key in output
                        if isinstance(output[key], str) and key != "gap_report"]
            if produced:
                final_text = str(output[produced[-1]])
            if status == "exhausted" and output.get("gap_report"):
                # The builder's on_exhausted contract: publish the produced
                # artifact *alongside* the unresolved objections, never the gap
                # report instead of it.
                final_text = (final_text.rstrip() + "\n\n---\n\n"
                              + str(output["gap_report"]))
        final_path = self.task_dir / "final" / (
            "pattern_result.md" if status == "completed" else "pattern_gap_report.md")
        final_path.parent.mkdir(parents=True, exist_ok=True)
        final_path.write_text(final_text or "", encoding="utf-8")
        summary = {
            "task_id": self.task_id,
            "runtime": snapshot_from(self.runtime),
            "pattern": self.pattern.id,
            "pattern_name": self.pattern.name,
            "work_kind": self.work_kind,
            "status": status,
            "retries": retries,
            "attempts": attempts,
            "calls": calls,
            "call_count": len(calls),
            "unresolved": unresolved,
            "final_output": str(final_path),
            "inputs": sorted(self.inputs),
            "source": self.pattern.source,
        }
        report = self.task_dir / "pattern" / self.pattern.id / "report.json"
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(json.dumps(summary, indent=2, sort_keys=True,
                                     default=str) + "\n", encoding="utf-8")
        summary["report_path"] = str(report)
        return summary
