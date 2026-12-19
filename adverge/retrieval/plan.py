# adverge/retrieval/plan.py
"""The pre-run research plan (PART 373).

The plan is the contract a run is started against. It is built without a model:
the four questions come from what the operator's own sentence does and does not
say, and every answer has a default that the plan prints. A plan is therefore
reviewable before it costs anything, and an operator who presses "accept the
defaults" gets exactly the plan the console showed.

Three rules keep this honest:

* A question is only asked when the answer changes the run. Depth changes the
  fetch ceiling; source types change which adapters fan out; a time horizon
  changes the query; population restricts a biomedical search. A question whose
  answer nothing reads would be a form field, not a clarification.
* An unanswered question takes its printed default and the plan says
  `defaults_used: true`. It is never silently blank.
* Approval increments `version`. A run records the version it executed, so a
  later edit cannot be mistaken for the plan that produced an old report.

The module owns plan shape and validation only. It performs no I/O beyond the
two atomic file helpers, and it imports nothing from the loop.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

SCHEMA_VERSION = 1
SOURCE_TYPES = ("web", "academic", "biomedical", "clinical_trials",
                "regulatory", "library", "user_documents")
DEFAULT_SOURCE_TYPES = ("web", "academic")
DEPTHS = ("standard", "deep")
# GAP-STEER-10: breadth is the cap on how many queries one round may issue.
# The ceiling is the planner's own existing maximum — three clause queries plus
# up to five citation-snowball references (`loop._gap_queries`) — so the
# default narrows nothing and a run that never sets the field behaves exactly
# as it did. A value below the ceiling can only reduce the fan-out; no value
# can raise it.
BREADTH_MAX = 8
BREADTHS = tuple(range(1, BREADTH_MAX + 1))
DEFAULT_BREADTH = BREADTH_MAX
OUTPUT_FORMATS = ("prose", "table", "both")
TIME_HORIZONS = ("any", "5y", "10y")
POPULATIONS = ("any", "human", "animal", "in_vitro")

# Fields an approved plan may carry. Anything else is refused by name, so a
# client cannot smuggle a setting the engine does not read into the contract.
ALLOWED_FIELDS = ("scope", "depth", "breadth", "source_types", "time_horizon",
                  "output_format", "population")

DEFAULTS: Dict[str, Any] = {
    "scope": "",
    "depth": "standard",
    "breadth": DEFAULT_BREADTH,
    "source_types": list(DEFAULT_SOURCE_TYPES),
    "time_horizon": "any",
    "output_format": "prose",
    "population": "any",
}

_BIOMEDICAL = re.compile(
    r"\b(patient|patients|clinical|trial|drug|dose|dosing|therapy|treatment|"
    r"disease|syndrome|cancer|tumou?r|cardio|cardiovascular|diabet|obesity|"
    r"semaglutide|metformin|statin|vaccine|cohort|mortality|morbidity|"
    r"randomi[sz]ed|placebo|efficacy|safety|adverse|diagnos|glp|agonist|"
    r"heart\s+failure|stroke|mace|insulin|hba1c|ldl|blood\s+pressure|"
    r"hypertension|obesity|renal|kidney|openfda|pacemaker|catheter|"
    r"medical\s+device)\w*", re.I)
_HUMAN = re.compile(r"\b(adults?|children|women|men|elderly|pregnant|patients?|human)\b", re.I)
_RECENCY = re.compile(r"\b(recent|latest|new|current|since\s+20\d\d|last\s+\d+\s+years?)\b", re.I)
_ANIMAL = re.compile(r"\b(mice|mouse|rats?|murine|animal|in\s+vivo|zebrafish)\b", re.I)
_VITRO = re.compile(r"\b(in\s+vitro|cell\s+lines?|culture|organoid)\b", re.I)


def _clean(value: Any, limit: int = 4000) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _choices(values: Iterable[Any]) -> List[Dict[str, Any]]:
    return [{"value": v, "label": str(v).replace("_", " ")} for v in values]


def _question(qid: str, prompt: str, kind: str, default: Any,
              choices: Optional[Iterable[Any]] = None,
              why: str = "") -> Dict[str, Any]:
    row: Dict[str, Any] = {"id": qid, "question": prompt, "kind": kind,
                           "default": default, "why": why}
    if choices:
        row["choices"] = _choices(choices)
    return row


def is_biomedical(question: str, category: str = "general") -> bool:
    """Does this question belong to the biomedical domain?"""
    text = _clean(question)
    return bool(_BIOMEDICAL.search(text)) or category in (
        "medical", "biomedical", "cardiology", "oncology", "pharma")


def infer_source_types(question: str, category: str = "general") -> List[str]:
    """The smallest useful source set for this question.

    The general pair is the default. Biomedical is added only when the wording
    is biomedical; clinical-trial and regulatory sources are added only when
    the wording names a trial or a regulator/drug. The operator can still tick
    any of the seven types explicitly; this is the default, not a ceiling.
    """
    text = _clean(question).lower()
    types = ["web", "academic"]
    if is_biomedical(question, category):
        types.append("biomedical")
        if re.search(r"\b(trial|randomi[sz]ed|phase\s+[i1-4]|nct\d{8}|"
                     r"clinical\s+study|patients?)\b", text):
            types.append("clinical_trials")
        if re.search(r"\b(openfda|fda|ema|approval|label|drug\s+safety|"
                     r"adverse\s+event|recall)\b", text):
            types.append("regulatory")
    return types


def clarifying_questions(question: str, category: str = "general",
                         provided: Optional[Dict[str, Any]] = None) -> List[Dict]:
    """One to four questions whose answers change this run.

    `provided` is what the caller already supplied. A key present there is not
    asked again: the contract is "only essential clarification", not "always
    four questions".
    """
    provided = provided or {}
    text = _clean(question)
    lowered = text.lower()
    biomedical = bool(_BIOMEDICAL.search(text)) or category in (
        "medical", "biomedical", "cardiology", "oncology", "pharma")
    questions: List[Dict] = []

    if "source_types" not in provided:
        default_types = infer_source_types(text, category)
        questions.append(_question(
            "source_types",
            "Which source types should this run search?",
            "multi",
            default_types,
            SOURCE_TYPES,
            "The retrieval gate applies this before any agent runs."))

    if "depth" not in provided:
        questions.append(_question(
            "depth", "How deep should retrieval go?", "single", "standard",
            DEPTHS, "Deep doubles the fetch ceiling for this run."))

    # GAP-STEER-10: breadth caps a round's query fan-out. It sits beside depth
    # because they are the same kind of control — a cost the operator chooses —
    # and it is only asked when the caller did not supply one, like every other
    # question here.
    if "breadth" not in provided:
        questions.append(_question(
            "breadth", "How broad should each round search?", "single",
            DEFAULT_BREADTH, BREADTHS,
            "Fewer queries per round narrows the search; the default is the "
            "planner's own ceiling."))

    if biomedical and "population" not in provided:
        default_pop = "animal" if _ANIMAL.search(text) else (
            "in_vitro" if _VITRO.search(text) else "human")
        questions.append(_question(
            "population", "Which population should the evidence cover?",
            "single", default_pop, POPULATIONS,
            "A population mismatch is the most common reason a medical search returns noise."))
    elif not _HUMAN.search(text) and len(text.split()) < 12 and "population" not in provided:
        questions.append(_question(
            "population", "Who is the subject of this investigation?", "single",
            "any", POPULATIONS, "A short question often names no population."))

    if "time_horizon" not in provided and (biomedical or "academic" in (
            provided.get("source_types") or DEFAULTS["source_types"])):
        if not _RECENCY.search(lowered):
            questions.append(_question(
                "time_horizon", "Should older literature be included?", "single",
                "any", TIME_HORIZONS,
                "A horizon narrows the query; 'any' searches the whole index."))

    return questions[:4]


def build_plan(question: str, category: str = "general",
               answers: Optional[Dict[str, Any]] = None,
               source_types: Optional[Iterable[str]] = None,
               depth: Optional[str] = None,
               breadth: Optional[int] = None,
               output_format: Optional[str] = None) -> Dict[str, Any]:
    """A complete, editable plan. No model, no empty field.

    Answers supplied explicitly win over answers supplied in `answers`, which
    win over defaults. The typed arguments exist because the composer already
    holds them as controls; collapsing them into `answers` would let a string
    reach a field that expects a list.
    """
    text = _clean(question)
    answers = dict(answers or {})
    if source_types is not None:
        answers["source_types"] = list(source_types)
    if depth is not None:
        answers["depth"] = depth
    if breadth is not None:
        answers["breadth"] = breadth
    if output_format is not None:
        answers["output_format"] = output_format

    questions = clarifying_questions(text, category, answers)
    resolved: Dict[str, Any] = {}
    for key in ALLOWED_FIELDS:
        if key in answers:
            resolved[key] = answers[key]
        elif key == "scope":
            resolved[key] = text
        elif key == "source_types":
            resolved[key] = infer_source_types(text, category)
        else:
            resolved[key] = DEFAULTS[key]
    resolved["scope"] = _clean(resolved.get("scope") or text)
    return {
        "schema_version": SCHEMA_VERSION,
        "version": 1,
        "approved": False,
        "created_at": time.time(),
        "question": text,
        "category": _clean(category, 40) or "general",
        "questions": questions,
        "answers": {k: resolved[k] for k in ALLOWED_FIELDS},
        "answers_given": sorted(k for k in answers if k in ALLOWED_FIELDS),
        "defaults_used": any(k not in answers for k in ALLOWED_FIELDS),
    }


class PlanError(ValueError):
    """A plan a client tried to approve against its own schema."""

    def __init__(self, field: str, reason: str):
        super().__init__("%s: %s" % (field, reason))
        self.field = field
        self.reason = reason


_BREADTH_REASON = "expected an integer 1..%d" % BREADTH_MAX


def normalise_breadth(value: Any) -> int:
    """One validated breadth integer, from a plan answer or a request field.

    `None`/`""` is the default. Booleans, fractions, out-of-range numbers and
    non-numeric strings are refused by `ValueError` with a sentence; the plan
    and the request record each re-raise it as their own typed error. A numeric
    string is accepted because a form control and a CLI flag both arrive that
    way.
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        return DEFAULT_BREADTH
    if isinstance(value, bool):
        raise ValueError(_BREADTH_REASON)
    if isinstance(value, float):
        if not value.is_integer():
            raise ValueError(_BREADTH_REASON)
        number = int(value)
    elif isinstance(value, str):
        try:
            number = int(value.strip())
        except ValueError:
            raise ValueError(_BREADTH_REASON) from None
    else:
        try:
            number = int(value)
        except (TypeError, ValueError):
            raise ValueError(_BREADTH_REASON) from None
    if number not in BREADTHS:
        raise ValueError(_BREADTH_REASON)
    return number


def validate_plan(plan: Any) -> Dict[str, Any]:
    """Normalise and approve one plan. Raises `PlanError` on a bad field/type."""
    if not isinstance(plan, dict):
        raise PlanError("plan", "must be an object")
    answers = plan.get("answers")
    if not isinstance(answers, dict):
        raise PlanError("answers", "must be an object")
    unknown = sorted(set(answers) - set(ALLOWED_FIELDS))
    if unknown:
        raise PlanError(unknown[0], "unknown plan field")

    clean: Dict[str, Any] = {}
    clean["scope"] = _clean(answers.get("scope") or plan.get("question"))
    if not clean["scope"]:
        raise PlanError("scope", "a plan needs a non-empty scope")
    depth = str(answers.get("depth") or DEFAULTS["depth"])
    if depth not in DEPTHS:
        raise PlanError("depth", "expected one of " + ", ".join(DEPTHS))
    clean["depth"] = depth
    try:
        clean["breadth"] = normalise_breadth(answers.get("breadth"))
    except ValueError as exc:
        raise PlanError("breadth", str(exc)) from None
    horizon = str(answers.get("time_horizon") or DEFAULTS["time_horizon"])
    if horizon not in TIME_HORIZONS:
        raise PlanError("time_horizon", "expected one of " + ", ".join(TIME_HORIZONS))
    clean["time_horizon"] = horizon
    population = str(answers.get("population") or DEFAULTS["population"])
    if population not in POPULATIONS:
        raise PlanError("population", "expected one of " + ", ".join(POPULATIONS))
    clean["population"] = population
    fmt = str(answers.get("output_format") or DEFAULTS["output_format"])
    if fmt not in OUTPUT_FORMATS:
        raise PlanError("output_format", "expected one of " + ", ".join(OUTPUT_FORMATS))
    clean["output_format"] = fmt
    types = answers.get("source_types")
    if isinstance(types, str):
        types = [types]
    if not isinstance(types, list) or not types:
        raise PlanError("source_types", "choose at least one source type")
    bad = [t for t in types if t not in SOURCE_TYPES]
    if bad:
        raise PlanError("source_types", "unknown type(s): " + ", ".join(map(str, bad)))
    clean["source_types"] = sorted(dict.fromkeys(str(t) for t in types))

    version = plan.get("version", 1)
    try:
        version = max(1, int(version))
    except (TypeError, ValueError):
        raise PlanError("version", "must be an integer")
    return {
        "schema_version": SCHEMA_VERSION,
        "version": version + 1,
        "approved": True,
        "approved_at": time.time(),
        "question": _clean(plan.get("question")),
        "category": _clean(plan.get("category"), 40) or "general",
        "questions": plan.get("questions") or [],
        "answers": clean,
        "answers_given": sorted(plan.get("answers_given") or []),
        "defaults_used": bool(plan.get("defaults_used", False)),
    }


def defaults_plan(question: str, category: str = "general", *,
                  source_types: Optional[Iterable[str]] = None,
                  depth: Optional[str] = None,
                  breadth: Optional[int] = None,
                  output_format: Optional[str] = None) -> Dict[str, Any]:
    """The plan a run uses when the caller supplied none, with its notice.

    The composer's request fields are already validated by the time this runs;
    dropping them here made a `library`-only ask search the web because the plan
    fell back to the inferred source types.
    """
    plan = build_plan(question, category, source_types=source_types,
                      depth=depth, breadth=breadth,
                      output_format=output_format)
    plan["approved"] = True
    plan["approved_at"] = time.time()
    plan["defaults_used"] = True
    plan["notice"] = "No plan was approved; the defaults in this plan were used."
    return plan


def plan_path(task_dir: Path | str) -> Path:
    return Path(task_dir) / "research_plan.json"


def save_plan(task_dir: Path | str, plan: Dict[str, Any]) -> Path:
    """Atomic write. A plan is small but it is the contract, so it is written
    through a temporary file and renamed like the session."""
    path = plan_path(task_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp.%d" % os.getpid())
    tmp.write_text(json.dumps(plan, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)
    return path


def load_plan(task_dir: Path | str) -> Optional[Dict[str, Any]]:
    try:
        data = json.loads(plan_path(task_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None
