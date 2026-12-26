#!/usr/bin/env python3
"""A deterministic rubric for the four phase prompts (PART 319 §319.6).

"Prompt quality" was an open item because nothing measured it. This module makes
the part that *can* be measured without a model measurable: structure, contract
completeness, quoting, bounds, and unicode fidelity. It deliberately does not
claim to measure whether a given harness writes good critiques with these
prompts — that is empirical, and `scripts/eval_prompts.py` runs that experiment
against a configured harness rather than pretending it can be asserted.

Rubric, one point each, all-or-nothing per criterion:

    header      the system header is present exactly once
    phase       exactly one `PHASE: <expected>` line, and it is the expected one
    role        the role is named
    round       the round number is named
    task        the task text appears verbatim, or the explicit empty-task marker
    output      the OUTPUT contract is present
    objections  the objection marker appears only where it is parsed (critique)
    bounds      the prompt is between 40 and 12,000 characters
    quoting     a task containing instructions still yields one PHASE and one OUTPUT
    unicode     a non-ASCII task survives byte-for-byte

A prompt that fails `quoting` is a prompt-injection surface, which is why it is a
criterion and not a note.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Sequence

from adverge.runner.prompts import (
    EMPTY_TASK,
    OBJECTION_MARKER,
    SYSTEM_HEADER,
    critique_prompt,
    generate_prompt,
    parse_objections,
    revise_prompt,
    strip_task_block,
)

MIN_CHARS = 40
MAX_CHARS = 12000

PHASE_LINES = {
    "generate": "PHASE: GENERATE",
    "critique": "PHASE: CRITIQUE",
    "revise": "PHASE: REVISE",
}


@dataclass
class PromptScore:
    phase: str
    passed: List[str] = field(default_factory=list)
    failed: List[str] = field(default_factory=list)
    chars: int = 0

    @property
    def score(self) -> float:
        total = len(self.passed) + len(self.failed)
        return round(len(self.passed) / total, 3) if total else 0.0

    @property
    def ok(self) -> bool:
        return not self.failed

    def __getitem__(self, key: str):
        """Dict-style access, so a caller can treat a score as its report."""
        return self.to_dict()[key]

    def to_dict(self) -> Dict[str, object]:
        return {"phase": self.phase, "score": self.score, "ok": self.ok,
                "passed": list(self.passed), "failed": list(self.failed),
                "chars": self.chars}


def _add(result: PromptScore, name: str, condition: bool) -> None:
    (result.passed if condition else result.failed).append(name)


def score_prompt(phase: str, prompt: str, task: str,
                 role: str = "", round_num: int = 1) -> PromptScore:
    """Score one prompt against the rubric. Total: never raises on odd input."""
    text = str(prompt or "")
    # Structural counts run on the prompt with the quoted task removed: a task
    # containing "PHASE: CRITIQUE" must not look like a second phase line.
    structure = strip_task_block(text)
    result = PromptScore(phase=str(phase), chars=len(text))
    _add(result, "header", structure.count(SYSTEM_HEADER) == 1)
    expected = PHASE_LINES.get(str(phase), "")
    _add(result, "phase",
         bool(expected) and structure.count(expected) == 1
         and structure.count("PHASE: ") == 1)
    _add(result, "role", ("ROLE: %s" % role) in text if role else True)
    _add(result, "round", ("ROUND: %d" % int(round_num)) in text)
    wanted = str(task or "").strip() or EMPTY_TASK
    _add(result, "task", wanted in text)
    _add(result, "output", "OUTPUT" in structure)
    if str(phase) == "critique":
        _add(result, "objections", OBJECTION_MARKER in structure)
    else:
        _add(result, "objections", OBJECTION_MARKER not in structure)
    _add(result, "bounds", MIN_CHARS <= len(text) <= MAX_CHARS)
    _add(result, "quoting",
         structure.count("PHASE: ") == 1 and structure.count("\nOUTPUT") == 1)
    _add(result, "unicode", str(task or "").strip() in text
         or wanted == EMPTY_TASK)
    return result


def score_suite(task: str = "Write a short note about actuators.",
                role: str = "generator", round_num: int = 1) -> Dict[str, object]:
    """Score the three prompt builders with one task. The form of the report the
    GUI, the CLI and the tests all read."""
    own = "# draft\nAn actuator converts energy into motion."
    peers = {"kimi": "# draft\nA servo is a motor with feedback."}
    prompts = {
        "generate": generate_prompt(task, role=role, round_num=round_num),
        "critique": critique_prompt(task, own, peers, round_num=round_num),
        "revise": revise_prompt(task, own, ["the draft omits torque limits"],
                                round_num=round_num),
    }
    roles = {"generate": role, "critique": "critic", "revise": "reviser"}
    scores = [score_prompt(phase, text, task, role=roles[phase], round_num=round_num)
              for phase, text in prompts.items()]
    return {
        "ok": all(score.ok for score in scores),
        "mean": round(sum(score.score for score in scores) / len(scores), 3),
        "scores": [score.to_dict() for score in scores],
        "chars": {phase: len(text) for phase, text in prompts.items()},
    }


def score_critique_output(text: str) -> Dict[str, object]:
    """Score one critic answer: is it a well-formed verdict or a ramble?

    Three shapes are accepted: `NO_OBJECTIONS` alone, one or more `OBJECTION:`
    lines, or empty. Anything else is `malformed`, and a caller may treat a
    malformed critique as no critique rather than as agreement.
    """
    body = str(text or "").strip()
    objections = parse_objections(body)
    if not body:
        return {"shape": "empty", "objections": [], "well_formed": False}
    if body.upper().startswith("NO_OBJECTIONS") and len(body) <= 64:
        return {"shape": "no_objections", "objections": [], "well_formed": True}
    if objections:
        return {"shape": "objections", "objections": objections,
                "well_formed": True}
    return {"shape": "malformed", "objections": [],
            "well_formed": False, "sample": body[:120]}


def score_outputs(outputs: Sequence[Dict[str, str]]) -> Dict[str, object]:
    """Aggregate a live run: `[{phase, text}]` -> pass counts the CLI prints."""
    rows = []
    for row in outputs:
        phase = str(row.get("phase") or "")
        text = str(row.get("text") or "")
        if phase == "critique":
            verdict = score_critique_output(text)
            rows.append({"phase": phase, "well_formed": verdict["well_formed"],
                         "shape": verdict["shape"],
                         "objections": len(verdict["objections"])})
        else:
            rows.append({"phase": phase, "well_formed": bool(text.strip()),
                         "shape": "draft" if text.strip() else "empty",
                         "objections": 0})
    passed = sum(1 for row in rows if row["well_formed"])
    return {"total": len(rows), "passed": passed,
            "rate": round(passed / len(rows), 3) if rows else 0.0,
            "rows": rows}
