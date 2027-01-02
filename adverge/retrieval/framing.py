"""The opposing-hypothesis arm: one sentence in the prompt, and a delta.

The study this comes from asked a retrieval system to argue *against* the answer it
had produced. The point was not to reach a different answer but to find out whether
the answer survives being attacked. That needs two things this repo did not have: a
framing axis, and a record of what each arm produced.

Two invariants do the work.

* **INV-RES-18 — framing moves the prompt, never the query.** If the opposing arm
  searched for different things, the delta would measure the query change and be
  reported as a framing effect. So the arm records a hash of the queries it ran and
  a comparison between arms with different hashes is *refused*, not reported.
* **INV-RES-19 — the opposing arm never changes the neutral arm's verdicts.** Each
  arm writes its own artifact in its own task directory. Nothing here writes into a
  neutral arm's file, so a neutral verdict cannot move.

The delta is a count, not a score: how many **grounded** claims each arm produced.
(No on-topic classifier exists, so the count is the grounded one and the field is
named `grounded` rather than borrowing a better word.) An
arm that produces fewer claims is a result (E1), not a failure, and a single arm is
`insufficient_evidence` (E3), never a delta of one against zero.

A request that already asserts a hypothesis is refused `already_opposing` (E2) — you
cannot ask a run to argue against a conclusion the question already declares, because
the "neutral" arm would not be neutral and the delta would be meaningless. The
refusal is recorded and the run proceeds neutral; it does not kill the run.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

#: The axis. `neutral` is every run that has ever happened; `opposing` is opt-in.
FRAMINGS = ("neutral", "opposing")

#: One sentence, prepended to the entailment prompt only.
OPPOSING_PREAMBLE = (
    "Consider the contrary case: assume the intended conclusion is false, and "
    "judge a paragraph entailed only if the cited claims still support it under "
    "that assumption.")

ARM_NAME = "framing_arm.json"
PAIR_NAME = "framing_pair.json"

#: Markers of a question that already declares its answer. Conservative on
#: purpose: a false refusal costs an arm, a missed one costs a meaningless delta.
_ASSERTS = re.compile(
    r"\b(we (expect|hypothesi[sz]e|predict)|our (hypothesis|claim)|"
    r"(shows?|proves?|demonstrates?|confirms?) that|it is (clear|obvious) that|"
    r"clearly)\b", re.IGNORECASE)


def normalise(framing: Any) -> str:
    value = str(framing or "neutral").strip().lower()
    return value if value in FRAMINGS else "neutral"


def refusal(question: Any, framing: Any) -> Optional[Dict[str, str]]:
    """E2: can this question be run against its own hypothesis?"""
    if normalise(framing) != "opposing":
        return None
    match = _ASSERTS.search(str(question or ""))
    if not match:
        return None
    return {"code": "already_opposing",
            "marker": match.group(0),
            "reason": "the request already states the hypothesis the arm would "
                      "argue against, so the neutral arm would not be neutral"}


def query_sha(queries: Iterable[Any]) -> str:
    joined = "\n".join(str(query) for query in queries or [])
    return hashlib.sha1(joined.encode("utf-8")).hexdigest()


def prompt_sha(prompt: Any) -> str:
    return hashlib.sha1(str(prompt or "").encode("utf-8")).hexdigest()


def prompt_for(framing: Any, prompt: str) -> str:
    """INV-RES-18: the framing reaches the prompt and nothing else."""
    if normalise(framing) != "opposing" or not prompt:
        return prompt
    return OPPOSING_PREAMBLE + "\n\n" + prompt


def arm_path(task_dir: Path | str) -> Path:
    return Path(task_dir) / ARM_NAME


def pair_path(task_dir: Path | str) -> Path:
    return Path(task_dir) / PAIR_NAME


def record_arm(task_dir: Path | str, framing: Any, question: Any,
               queries: Sequence[Any], grounded: Any,
               prompt: str = "", refused: Optional[Mapping[str, Any]] = None,
               path: Optional[Path] = None) -> Dict[str, Any]:
    """Write this arm's artifact. Only ever inside its own task directory."""
    block = {"framing": normalise(framing),
             "question": str(question or ""),
             "queries": [str(query) for query in queries or []],
             "query_sha": query_sha(queries),
             "prompt_sha": prompt_sha(prompt) if prompt else "",
             # Named for what it is. The plan said "on-topic claim count"; no
             # on-topic classifier exists, so the number is the grounded count and
             # the field says `grounded` rather than borrowing a better word.
             "grounded": (int(grounded) if isinstance(grounded, (int, float))
                          and not isinstance(grounded, bool) else None),
             "refused": dict(refused) if refused else None,
             "at": time.time()}
    target = path or arm_path(task_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(block, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8")
    return block


def read_arm(target: Path | str) -> Optional[Dict[str, Any]]:
    path = Path(target)
    if path.is_dir():
        path = path / ARM_NAME
    if not path.is_file():
        return None
    try:
        block = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (ValueError, OSError):
        return None
    return block if isinstance(block, dict) and block.get("framing") in FRAMINGS else None


def compare(neutral: Mapping[str, Any], opposing: Mapping[str, Any]) -> Dict[str, Any]:
    """The delta between two arms, or why it cannot be stated."""
    if not neutral or not opposing:
        return {"framing_delta": None, "reason": "insufficient_evidence",
                "detail": "one arm only: a delta needs both"}
    # HOLE: two arms that both ran zero queries have the same hash vacuously. An
    # empty query list is not agreement, it is an absence, and a delta from it
    # would be a number about nothing.
    if not (neutral.get("queries") and opposing.get("queries")):
        return {"framing_delta": None, "reason": "insufficient_evidence",
                "detail": "an arm recorded no queries, so there is nothing to hold "
                          "equal"}
    if str(neutral.get("query_sha") or "") != str(opposing.get("query_sha") or ""):
        # INV-RES-18: the queries moved, so the delta would measure the queries.
        return {"framing_delta": None, "reason": "query_mismatch",
                "detail": "the arms searched different queries, so any difference "
                          "is not a framing effect"}
    a = neutral.get("grounded")
    b = opposing.get("grounded")
    if a is None or b is None:
        return {"framing_delta": None, "reason": "insufficient_evidence",
                "detail": "an arm recorded no grounded count"}
    return {"framing_delta": int(b) - int(a), "neutral": int(a), "opposing": int(b),
            "reason": "", "detail": ""}


def record_pair(task_dir: Path | str, neutral_dir: Path | str,
                opposing_dir: Path | str) -> Dict[str, Any]:
    neutral = read_arm(neutral_dir)
    opposing = read_arm(opposing_dir)
    block = compare(neutral or {}, opposing or {})
    block["neutral_arm"] = str(neutral_dir)
    block["opposing_arm"] = str(opposing_dir)
    block["recorded_at"] = time.time()
    target = pair_path(task_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(block, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8")
    return block


def attribution_for(task_dir: Path | str) -> Optional[Dict[str, Any]]:
    path = pair_path(task_dir)
    if not path.is_file():
        return None
    try:
        block = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (ValueError, OSError):
        return None
    return block if isinstance(block, dict) else None


def render(block: Mapping[str, Any]) -> str:
    """One paragraph a reader can act on, or the reason there is no number."""
    if not isinstance(block, Mapping):
        return ""
    delta = block.get("framing_delta")
    if delta is None:
        return ("**Opposing-hypothesis arm:** no delta. %s.\n"
                % (str(block.get("detail") or "").rstrip(".")
                   or block.get("reason") or "insufficient evidence"))
    change = ("the same number of claims" if delta == 0
              else ("%d fewer claims" % -delta if delta < 0
                    else "%d more claims" % delta))
    return ("**Opposing-hypothesis arm:** %d grounded claim(s) neutral vs %d opposing "
            "— %s when the prompt assumes the conclusion is false. The queries were "
            "identical in both arms.\n"
            % (block.get("neutral", 0), block.get("opposing", 0), change))


__all__ = ["ARM_NAME", "FRAMINGS", "OPPOSING_PREAMBLE", "PAIR_NAME", "arm_path",
           "attribution_for", "compare", "normalise", "pair_path", "prompt_for",
           "prompt_sha", "query_sha", "read_arm", "record_arm", "record_pair",
           "refusal", "render"]
