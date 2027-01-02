# adverge/retrieval/eval_rigor.py
"""Per-slice eval rigour for the research capability.

A single global recall number hides the slice that failed: a capability that
answers 80% of guideline questions and 20% of retraction questions reports 0.8 and
looks finished. This module aggregates per `system_slice`, reports a point
estimate always and a binomial standard error only when the slice is large enough
to carry one, and measures a declared target metric when the operator configured
one.

Self-contained: standard library only, no project import, no I/O beyond the file
it is handed. Nothing here invents a number — a slice with no measurable rows
reports `n = 0` and `recall = None`, never `0.0`.
"""
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Mapping, Optional


def load_eval_set(path: Path) -> List[Dict]:
    """Read a JSONL eval set. One row per line; blank lines are skipped.

    This is a parser and only a parser. The `system_slice` requirement is
    enforced in `recall_by_slice`, so there is exactly one place that decides
    what an unpartitioned eval set means (a load failure) and exactly one error
    message a caller has to handle.
    """
    rows: List[Dict] = []
    text = Path(path).read_text(encoding="utf-8")
    for line in text.splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def _row_hits(row: Dict, seen: set) -> bool:
    """A row hits when the fraction of its known identifiers that were retrieved
    reaches the row's own `min_recall`. Default 0.5: half of a row's known
    answers is a hit, because one paper of a two-paper row is partial recall, not
    a miss.
    """
    known = row.get("known_answer_identifiers") or []
    if not known:
        return False
    found = sum(1 for identifier in known if identifier in seen)
    return (found / len(known)) >= float(row.get("min_recall", 0.5))


def recall_by_slice(eval_rows: List[Dict], retrieved_ids: List[str],
                    min_n_for_ci: int = 10) -> Dict[str, Dict]:
    """Aggregate recall per `system_slice`.

    Each slice reports:

    * `n` — rows that carry at least one known answer identifier. A row without
      identifiers cannot be measured; it is counted in `skipped` and excluded
      from `n`, because counting it as a miss would make the eval set's own gaps
      look like the capability's failure.
    * `hits` — rows whose recalled fraction reached their `min_recall`.
    * `recall` — `hits / n`, or `None` when `n` is 0. Never 0.0 for an empty
      slice: a slice with nothing to measure has no recall, and 0.0 would read
      as measured failure.
    * `recall_se` — `sqrt(p(1-p)/n)` only when `n >= min_n_for_ci` **and**
      `0 < p < 1`. At p = 0 or p = 1 the variance estimate is 0, which would
      print a confidence interval of zero width — certainty the sample cannot
      support.
    * `recall_with_ci` — `"0.833 ± 0.088"`, or `None` when there is no SE.
    * `point_only` — `True` whenever no SE was computed, so a renderer cannot
      mistake a point estimate for an interval.

    `system_slice` is required: a row without one raises, naming the row. The
    document's INV-5877 and INV-5880 rest on that, and INV-5881 keeps
    `system_slice` distinct from `category` — the speciality is not the slice.
    """
    per_slice: Dict[str, List[Dict]] = defaultdict(list)
    for row in eval_rows:
        if "system_slice" not in row:
            raise ValueError("row missing system_slice: %r" % (row.get("id"),))
        per_slice[row["system_slice"]].append(row)

    seen = set(retrieved_ids)
    out: Dict[str, Dict] = {}
    for name in sorted(per_slice):
        rows = per_slice[name]
        n = 0
        hits = 0
        skipped = 0
        for row in rows:
            if not (row.get("known_answer_identifiers") or []):
                skipped += 1
                continue
            n += 1
            if _row_hits(row, seen):
                hits += 1

        # `se is None` and `p is None` are different facts: one slice has no
        # interval, the other has nothing to measure. Both are stated, and
        # neither is rounded into a number. The rule lives in `_slice_stats`.
        out[name] = _slice_stats(n, hits, skipped, min_n_for_ci)
    return out


def recall_by_slice_per_row(eval_rows: List[Dict], retrieved_by_row: Dict[str, List[str]],
                            min_n_for_ci: int = 10) -> Dict[str, Dict]:
    """Per-slice recall where **each row is judged on its own retrievals**.

    `recall_by_slice` answers "given one query's identifiers, how does the set
    score?". An eval run is not one query: each row is its own search, and pooling
    every identifier from every row into one set credits a slice with what another
    slice found. That inflates every slice and destroys the independence the slices
    exist to show, so the harness uses this function, not the pooled one.

    `retrieved_by_row` maps a row id to the identifiers that row retrieved. A row
    missing from the map retrieved nothing, which is a miss, not a skip.
    """
    per_slice: Dict[str, List[Dict]] = defaultdict(list)
    for row in eval_rows:
        if "system_slice" not in row:
            raise ValueError("row missing system_slice: %r" % (row.get("id"),))
        per_slice[row["system_slice"]].append(row)

    out: Dict[str, Dict] = {}
    for name in sorted(per_slice):
        n = hits = skipped = 0
        for row in per_slice[name]:
            known = (row.get("known_answer_identifiers")
                     or row.get("verified_identifiers") or [])
            if not known:
                skipped += 1
                continue
            n += 1
            seen = {str(x).lower() for x in (retrieved_by_row.get(row.get("id")) or [])}
            if _row_hits(row, seen):
                hits += 1
        out[name] = _slice_stats(n, hits, skipped, min_n_for_ci)
    return out


def _slice_stats(n: int, hits: int, skipped: int, min_n_for_ci: int) -> Dict:
    """The one place the interval rule lives, shared by both entry points."""
    p: Optional[float] = (hits / n) if n else None
    if p is not None and n >= min_n_for_ci and 0.0 < p < 1.0:
        se: Optional[float] = math.sqrt(p * (1.0 - p) / n)
    else:
        se = None
    return {
        "n": n, "hits": hits, "skipped": skipped,
        "recall": p, "recall_se": se,
        "recall_with_ci": ("%.3f ± %.3f" % (p, se)) if (p is not None and se is not None) else None,
        "point_only": se is None,
    }


def target_met(session: Dict, target_metric: Optional[Dict]) -> Optional[bool]:
    """Whether a run reached the declared target metric.

    Three outcomes, and they are not interchangeable:

    * `None` — no target configured. The report says "no target", not "not met".
    * `True` — a record carries the named field within the declared tolerance.
    * `False` — the metric was declared and the run did not reach it.

    A target that is enabled without a `name` or a `value` is a configuration
    error, not a silent no-op: it raises, and the configuration loader surfaces
    the message with the field it is missing. `tolerance` defaults to 0.0, which
    means exact — a caller that wanted a band has to say so.
    """
    if not target_metric or not target_metric.get("enabled", False):
        return None
    name = target_metric.get("name")
    value = target_metric.get("value")
    if not name or value is None:
        raise ValueError("target_metric enabled but name/value missing")
    tolerance = float(target_metric.get("tolerance", 0.0))
    for sub_question in session.get("sub_questions", []) or []:
        for round_record in sub_question.get("rounds", []) or []:
            for record in round_record.get("records", []) or []:
                if name not in record:
                    continue
                try:
                    measured = float(record[name])
                except (TypeError, ValueError):
                    continue
                if abs(measured - float(value)) <= tolerance:
                    return True
    return False


def validate_eval_config(config: Dict) -> List[str]:
    """Every way the eval configuration can be wrong, named field by field.

    Called by the eval harness before it starts a run, so a misconfigured target
    fails in a second rather than after thirty questions. The configuration is
    validated at its reader, not at parse time: the shared loader reads forty
    other blocks, and a block it does not use must not be able to refuse a
    document the rest of the program can read.

    Returns a list of messages; an empty list means the block is usable.
    """
    errors: List[str] = []
    retrieval = config.get("retrieval") or {}
    eval_cfg = retrieval.get("eval")
    if eval_cfg is not None and not isinstance(eval_cfg, dict):
        errors.append("retrieval.eval must be an object")
        eval_cfg = {}
    eval_cfg = eval_cfg or {}
    if eval_cfg.get("enabled", False):
        if not eval_cfg.get("eval_set_path"):
            errors.append("retrieval.eval.eval_set_path is required when eval is enabled")
        min_n = eval_cfg.get("min_n_for_ci", 10)
        if not isinstance(min_n, int) or isinstance(min_n, bool) or min_n < 1:
            errors.append("retrieval.eval.min_n_for_ci must be an integer >= 1")
        # A method name nobody implements is a decoration: this module computes a
        # binomial standard error and nothing else, so any other value is refused.
        method = eval_cfg.get("ci_method", "binomial_standard_error")
        if method != "binomial_standard_error":
            errors.append("retrieval.eval.ci_method must be 'binomial_standard_error'")
    target = retrieval.get("target_metric")
    if isinstance(target, dict) and target.get("enabled", False):
        if not target.get("name"):
            errors.append("retrieval.target_metric.name is required when the target is enabled")
        if target.get("value") is None:
            errors.append("retrieval.target_metric.value is required when the target is enabled")
        tolerance = target.get("tolerance", 0.0)
        if not isinstance(tolerance, (int, float)) or isinstance(tolerance, bool) or tolerance < 0:
            errors.append("retrieval.target_metric.tolerance must be a number >= 0")
    elif target is not None and not isinstance(target, dict):
        errors.append("retrieval.target_metric must be an object")
    micro = (retrieval.get("performance") or {}).get("cpu_microarch")
    if isinstance(micro, dict) and micro.get("enabled", True):
        budget = micro.get("budget_failures_per_million_calls", 50)
        for key in ("events_x86", "events_arm"):
            events = micro.get(key)
            if events is not None and (not isinstance(events, list)
                                       or not all(isinstance(e, str) and e for e in events)):
                errors.append("retrieval.performance.cpu_microarch.%s must be a list of names" % key)
        if not isinstance(budget, int) or isinstance(budget, bool) or budget < 0:
            errors.append("retrieval.performance.cpu_microarch.budget_failures_per_million_calls "
                          "must be an integer >= 0")
    return errors


def target_line(session: Dict, config: Dict) -> str:
    """The one line a surface prints for the target metric.

    Three sentences, and none of them is a zero:

    * ``target: none declared`` — no target is configured, so there is nothing to
      meet. Printing ``0 / 0`` here is the fabricated zero PART 333 rejected.
    * ``target: f1=0.910/0.900 met`` — measured, compared, reached.
    * ``target: f1=0.880/0.900 not met`` — declared, measured, missed.

    ``measured`` is the value the run recorded for the named field; when no record
    carries it, the line says ``not measured`` rather than borrowing a number.
    """
    target = ((config or {}).get("retrieval") or {}).get("target_metric") or {}
    if not target.get("enabled", False):
        return "target: none declared"
    name = target.get("name") or "unnamed"
    value = target.get("value")
    tolerance = float(target.get("tolerance", 0.0))
    measured = None
    for sub_question in session.get("sub_questions", []) or []:
        for round_record in sub_question.get("rounds", []) or []:
            for record in round_record.get("records", []) or []:
                if name in record:
                    try:
                        candidate = float(record[name])
                    except (TypeError, ValueError):
                        continue
                    if measured is None or abs(candidate - float(value)) < abs(measured - float(value)):
                        measured = candidate
    if measured is None:
        return "target: %s=not measured (declared %s)" % (name, value)
    met = abs(measured - float(value)) <= tolerance
    return "target: %s=%.3f/%.3f %s" % (name, measured, float(value), "met" if met else "not met")


# --- RES-02: the three claim states as rates, and what an abstention is worth --
#
# `report.py` renders the three counts. A count cannot be compared between two
# runs of different size, and an `unverified` claim is not free: the Fuse study
# prices abstention with a credit parameter and warns that the credit compresses
# the very gaps it measures. So the rates are reported as rates, and the credit is
# an *eval* function — it is never read by a gate, a verdict or a CTA.

#: The three states the claims gate writes. `unverified` is the abstention.
CLAIM_STATES = ("grounded", "contradicted", "unverified")

#: Where the credit parameter is declared. A missing declaration is a missing
#: measurement, not a default.
CREDIT_SOURCE = "mode-audit/fixed-sets.json"


def claim_state_rates(verification) -> Dict:
    """`{grounded, contradicted, unverified}` as fractions of `n`, or None.

    A run with no claims reports `n = 0` and three `None`s. It does not report
    `0.0`, because a zero is a measurement and nothing was measured.
    """
    counts = {}
    if isinstance(verification, Mapping):
        counts = verification.get("counts") or verification
    if not isinstance(counts, Mapping):
        return {"n": 0, "grounded": None, "contradicted": None, "unverified": None}
    values: Dict[str, float] = {}
    for state in CLAIM_STATES:
        try:
            values[state] = float(counts.get(state) or 0.0)
        except (TypeError, ValueError):
            values[state] = 0.0
    n = sum(values.values())
    if n <= 0:
        return {"n": 0, "grounded": None, "contradicted": None, "unverified": None}
    out = {"n": int(n)}
    for state in CLAIM_STATES:
        out[state] = round(values[state] / n, 4)
    return out


def credited_score(verification, credit: Optional[float] = None) -> Optional[float]:
    """`(grounded + credit * unverified) / n`, or None when it cannot be stated.

    `credit` must be declared — by the caller, or by the fixed set — because the
    weight abstention carries is a study design decision, not a constant. The
    score is None when there are no claims and when no credit is declared; it is
    never `0.0` and never a default weight.
    """
    if credit is None:
        return None
    try:
        weight = float(credit)
    except (TypeError, ValueError):
        return None
    if not 0.0 <= weight <= 1.0:
        return None
    rates = claim_state_rates(verification)
    if not rates.get("n"):
        return None
    grounded = float(rates.get("grounded") or 0.0)
    unverified = float(rates.get("unverified") or 0.0)
    return round(grounded + weight * unverified, 4)


def declared_credit(path) -> Optional[float]:
    """The credit the fixed set declares, or None when it declares none."""
    try:
        import json as _json
        from pathlib import Path as _Path
        document = _json.loads(_Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(document, dict):
        return None
    block = document.get("claim_credit") or {}
    if isinstance(block, dict):
        try:
            return float(block.get("d"))
        except (TypeError, ValueError):
            return None
    return None
