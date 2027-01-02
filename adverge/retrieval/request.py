# adverge/retrieval/request.py
"""The run-request record (PART 373, PART 374).

`research run` and the console's `ask` route both need to hand the loop six
facts that are not the question: mode, category, source types, depth, output
format and run mode. Passing them through six function signatures would make a
seventh caller forget one. Passing them through a file gives every surface the
same contract and makes the request an artifact the run can be reproduced from.

The file is written before the run starts (`tasks/<id>/research_request.json`)
and read by `pipeline_hook.pre_generate`. A missing file is not an error: a task
directory created by an older build, or by a direct `pre_generate` call in a
test, gets the documented defaults. A malformed file is refused by the writer;
a reader that cannot parse one falls back to defaults and records that it did.

PART 374 adds `sequence`: the ordered harness list a `swarm_sequential` run
executes. It is a first-class field because `normalize()` drops unknown keys and
both `write()` and `_run_task`'s merge call it — a strict reader alone could not
recover a value the writer dropped. Its rules are the sequence rules, not the
lenient-reader rules:

* a list of non-empty strings, order preserved, whitespace trimmed;
* `None` is preserved, never turned into `[]` or a default, so the chain can
  refuse it (`E_SEQ_BAD_CONFIG`) instead of running a sequence nobody chose;
* the lenient `read()` drops a malformed `sequence` key rather than inventing
  one, and never resets the other facts (the mode in particular);
* `read_sequence_strict()` is the authoritative reader for the chain. It reads
  the raw JSON and raises `RequestError` for malformed or `null` values.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from .plan import DEFAULTS, OUTPUT_FORMATS, normalise_breadth
from .source_types import DEFAULT_SOURCE_TYPES, SOURCE_TYPES, SourceTypeError, validate as validate_types
from . import stage_modes

REQUEST_NAME = "research_request.json"
RUN_MODES = ("live", "background", "auto_kill")
DEPTHS = ("standard", "deep")
SEQUENCE_FIELD = "sequence"
SCOPE_FIELD = "ac_scope"
STAGE_MODES_FIELD = "stage_modes"
UTILITY_MODES_FIELD = "utility_modes"


class RequestError(ValueError):
    def __init__(self, field: str, reason: str):
        super().__init__("%s: %s" % (field, reason))
        self.field = field
        self.reason = reason


def _normalize_sequence(value: Any) -> Optional[List[str]]:
    """Validate the ordered harness list, or preserve `None` so a caller refuses.

    Ordered and duplicate-preserving: this is transport, not validation of the
    pool. A repeat (`[hermes, hermes]`) is a real value here; the chain resolves
    harnesses and refuses it with `E_SEQ_DUPLICATE_HARNESS`, because two agent
    ids can resolve to one harness and only the pool can know that.
    """
    if value is None:
        return None
    if isinstance(value, (str, bytes)) or not isinstance(value, (list, tuple)):
        raise RequestError("sequence", "expected an ordered list of agent ids")
    out: List[str] = []
    for position, entry in enumerate(value, 1):
        if not isinstance(entry, str):
            raise RequestError("sequence", "entry %d is not a string" % position)
        name = entry.strip()
        if not name:
            raise RequestError("sequence", "entry %d is empty" % position)
        out.append(name)
    return out


def _normalize_scope(value: Any) -> Dict[str, bool]:
    """The per-run AC scope. Only `utility` exists today.

    Absent means off, which is the same result every older request file gets.
    A malformed value is refused rather than read as truthy, because a string
    `"false"` would otherwise enable a route the operator did not choose.
    """
    if value is None:
        return {"utility": False}
    if not isinstance(value, Mapping):
        raise RequestError(SCOPE_FIELD, "expected an object with a boolean utility")
    unknown = sorted(set(value) - {"utility"})
    if unknown:
        raise RequestError(SCOPE_FIELD, "unknown key(s): " + ", ".join(unknown))
    utility = value.get("utility", False)
    if not isinstance(utility, bool):
        raise RequestError(SCOPE_FIELD, "utility must be true or false")
    return {"utility": utility}


def _normalize_stage_modes(value: Any) -> Dict[str, str]:
    """Per-stage overrides; the registry owns the names and supported modes."""
    try:
        return stage_modes.normalize_stage_modes(value)
    except stage_modes.StageModeError as exc:
        raise RequestError(exc.field, exc.reason) from None


def _normalize_utility_modes(value: Any) -> Dict[str, str]:
    """Per-utility overrides, used only when `ac_scope.utility` is true."""
    try:
        return stage_modes.normalize_utility_modes(value)
    except stage_modes.StageModeError as exc:
        raise RequestError(exc.field, exc.reason) from None


def normalize(**options: Any) -> Dict[str, Any]:
    """Validate every field and return the canonical request."""
    out: Dict[str, Any] = {}
    out["mode"] = str(options.get("mode") or "swarm_convergence")
    out["category"] = str(options.get("category") or "general")[:40]
    types = options.get("source_types")
    source_defaulted = options.get("source_types_defaulted")
    if source_defaulted is None:
        source_defaulted = types is None
    else:
        source_defaulted = bool(source_defaulted)
    try:
        out["source_types"] = validate_types(types)
    except SourceTypeError as exc:
        raise RequestError(exc.field, exc.reason)
    out["source_types_defaulted"] = source_defaulted
    depth = str(options.get("depth") or DEFAULTS["depth"])
    if depth not in DEPTHS:
        raise RequestError("depth", "expected one of " + ", ".join(DEPTHS))
    out["depth"] = depth
    # GAP-STEER-10: breadth is the round query cap. It may arrive as its own
    # field, or as an approved plan answer (the composer's plan panel edits
    # answers, not the request record). Falling back to the default keeps every
    # older caller — and every run that never mentions breadth — unchanged.
    breadth_value = options.get("breadth")
    if breadth_value is None:
        plan_value = options.get("plan")
        if isinstance(plan_value, dict) and isinstance(plan_value.get("answers"), dict):
            breadth_value = plan_value["answers"].get("breadth")
    try:
        out["breadth"] = normalise_breadth(breadth_value)
    except ValueError as exc:
        raise RequestError("breadth", str(exc)) from None
    fmt = str(options.get("output_format") or DEFAULTS["output_format"])
    if fmt not in OUTPUT_FORMATS:
        raise RequestError("output_format", "expected one of " + ", ".join(OUTPUT_FORMATS))
    out["output_format"] = fmt
    run_mode = str(options.get("run_mode") or "live")
    if run_mode not in RUN_MODES:
        raise RequestError("run_mode", "expected one of " + ", ".join(RUN_MODES))
    out["run_mode"] = run_mode
    out[SCOPE_FIELD] = _normalize_scope(options.get(SCOPE_FIELD))
    out[STAGE_MODES_FIELD] = _normalize_stage_modes(options.get(STAGE_MODES_FIELD))
    out[UTILITY_MODES_FIELD] = _normalize_utility_modes(
        options.get(UTILITY_MODES_FIELD))
    plan = options.get("plan")
    out["plan"] = plan if isinstance(plan, dict) else None
    out["agents"] = list(options.get("agents") or [])
    # PART 374: only written when a surface supplied it. An absent key means
    # "no sequence declared" (the chain falls through to its config); an
    # explicit null is preserved so the chain can refuse it as a config error.
    if SEQUENCE_FIELD in options:
        out[SEQUENCE_FIELD] = _normalize_sequence(options[SEQUENCE_FIELD])
    return out


#: The ambiguities a request can carry, and what each one changes about the run.
#: A request that does not say something is not refused — it is *disclosed*, because
#: a default silently applied is the reader's problem and not the operator's.
#: `test` takes the canonical request and answers "is this still unstated?".
AMBIGUITIES: "tuple[dict, ...]" = (
    {"code": "source_types_at_default", "field": "source_types",
     # `validate(None)` fills the default set, so an untouched selection is
     # indistinguishable from a deliberate one in the record: the check compares
     # against the default rather than against emptiness.
     "test": lambda doc: tuple(doc.get("source_types") or ()) == DEFAULT_SOURCE_TYPES,
     "consequence": "every default source family is in play"},
    {"code": "depth_at_default", "field": "depth",
     "test": lambda doc: doc.get("depth") == DEFAULTS["depth"],
     "consequence": "the run searches at the standard depth, not a declared one"},
    {"code": "breadth_at_default", "field": "breadth",
     "test": lambda doc: doc.get("breadth") == normalise_breadth(None),
     "consequence": "the round query cap is the default, not a chosen one"},
    {"code": "output_format_at_default", "field": "output_format",
     "test": lambda doc: doc.get("output_format") == DEFAULTS["output_format"],
     "consequence": "the answer's shape is the default"},
    {"code": "category_at_default", "field": "category",
     "test": lambda doc: doc.get("category") == "general",
     "consequence": "adapter weighting uses the general profile"},
    {"code": "plan_unapproved", "field": "plan",
     "test": lambda doc: not isinstance(doc.get("plan"), dict),
     "consequence": "no plan was approved before the run started"},
)


def ambiguities(document: Mapping[str, Any],
                understanding: Mapping[str, Any] | None = None) -> List[Dict[str, str]]:
    """What the request left unstated, and what each gap changes.

    A gap the approved plan later answers is still disclosed — marked
    `resolved_by_plan` — because a reader needs to know it was open when the run
    started. A request is never rewritten to look complete. Query understanding
    can likewise resolve the route domain; the gap stays disclosed as
    `resolved_by_understanding` so the diagnostics name the effective domain.
    """
    if not isinstance(document, Mapping):
        # Nothing was read, so there is nothing to disclose: a gap list about a
        # document that could not be opened would be an invention.
        return []
    answers = ((document.get("plan") or {}).get("answers")
               if isinstance(document.get("plan"), dict) else None) or {}
    understanding = understanding if isinstance(understanding, Mapping) else {}
    found: List[Dict[str, str]] = []
    for entry in AMBIGUITIES:
        try:
            open_gap = bool(entry["test"](document))
        except Exception:
            open_gap = False
        if not open_gap:
            continue
        state = "resolved_by_plan" if entry["field"] in answers else "open"
        consequence = entry["consequence"]
        if entry["field"] == "category":
            domain = str(understanding.get("domain") or "").strip().lower()
            if domain and domain != "general":
                state = "resolved_by_understanding"
                consequence = ("%s; query understanding resolved the domain to %s"
                               % (consequence, domain))
        found.append({"code": entry["code"], "field": entry["field"],
                      "consequence": consequence, "state": state})
    return found


def request_path(task_dir: Path | str) -> Path:
    return Path(task_dir) / REQUEST_NAME


def write(task_dir: Path | str, **options: Any) -> Path:
    path = request_path(task_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = normalize(**options)
    tmp = path.with_suffix(".json.tmp.%d" % os.getpid())
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)
    return path


def read(task_dir: Path | str) -> Dict[str, Any]:
    """The lenient reader the retrieval surfaces use.

    It never invents a sequence: when the stored one is malformed, the key is
    dropped and every other field is kept, so a bad harness list cannot reset
    `mode` (and cannot fall back to a default list the operator did not choose).
    `read_sequence_strict` is the reader the chain must use.
    """
    try:
        data = json.loads(request_path(task_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return normalize()
    if not isinstance(data, dict):
        return normalize()
    try:
        return normalize(**data)
    except RequestError as exc:
        if exc.field != SEQUENCE_FIELD:
            # A hand-edited file with a bad field is not a reason to refuse a
            # run that can still be described. Defaults are recorded as such.
            fallback = normalize()
            fallback["defaults_used"] = True
            return fallback
        rest = {key: value for key, value in data.items() if key != SEQUENCE_FIELD}
        try:
            out = normalize(**rest)
        except RequestError:
            fallback = normalize()
            fallback["defaults_used"] = True
            return fallback
        out["defaults_used"] = True
        return out


def read_sequence_strict(task_dir: Path | str) -> Optional[List[str]]:
    """The authoritative `sequence` read, for a `swarm_sequential` chain.

    Not the lenient `read()`: a malformed value raises instead of becoming a
    default. Returns `None` when the file or the key is absent, so the chain can
    fall through its precedence chain (`session.swarm_sequential` ->
    `session.sequence` -> request -> config -> `E_SEQ_EMPTY`). A present `[]` is
    returned as `[]`: present-but-empty is a refusal, not a fallback. Duplicates
    are preserved; the chain rejects them after resolving harnesses.
    """
    path = request_path(task_dir)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise RequestError(SEQUENCE_FIELD,
                           "cannot read %s: %s" % (REQUEST_NAME, exc))
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise RequestError(SEQUENCE_FIELD,
                           "%s is not valid JSON: %s" % (REQUEST_NAME, exc))
    if not isinstance(data, dict):
        raise RequestError(SEQUENCE_FIELD, "%s is not an object" % REQUEST_NAME)
    if SEQUENCE_FIELD not in data:
        return None
    value = data[SEQUENCE_FIELD]
    if value is None:
        raise RequestError(SEQUENCE_FIELD,
                           "sequence is null, not an ordered list")
    if isinstance(value, (str, bytes)) or not isinstance(value, (list, tuple)):
        raise RequestError(SEQUENCE_FIELD,
                           "expected an ordered list of agent ids")
    out: List[str] = []
    for position, entry in enumerate(value, 1):
        if not isinstance(entry, str):
            raise RequestError(SEQUENCE_FIELD,
                               "entry %d is not a string" % position)
        name = entry.strip()
        if not name:
            raise RequestError(SEQUENCE_FIELD, "entry %d is empty" % position)
        out.append(name)
    return out
