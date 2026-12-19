"""RSI orchestration (W6): improve → measure → accept, one trial at a time.

``run()`` is the small Part 141 helper kept for compatibility. ``RSIRunner`` is
the integral layer the capability contract reads:

* every trial gets its own ``InvocationScope`` and a bounded handoff;
* a trial cannot be accepted without an existing artifact and a finite,
  deterministic measurement;
* a failed trial hands its reason to the next trial; it never becomes an
  "improvement";
* the knowledge summary is bounded and carries lessons, not transcripts.

The runner takes the repo's trial call and measurement. The adapters
(``adverge.modes.swarm_rsi``) supply trial variants; tests supply fakes.
``INTEGRAL`` is true only where this layer exists.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence

#: The capability contract reads this. A script wrapper does not get to set it.
INTEGRAL = True

DEFAULT_MAX_TRIALS = 3
DEFAULT_ACCEPT_AT = 0.02
KNOWLEDGE_CHARS = 600
KNOWLEDGE_ROWS = 24

#: Re-evaluation defaults for the winner's-curse gate. An accepted trial is
#: re-measured and must keep an advantage of at least ``REVALIDATION_MARGIN_SE``
#: pooled standard errors over the reference. Two repeats is the floor that can
#: carry a sample standard deviation at all; a smaller sample is refused rather
#: than treated as zero variance.
DEFAULT_REVALIDATION_RUNS = 2
REVALIDATION_MARGIN_SE = 1.0


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n",
                   encoding="utf-8")
    tmp.replace(path)


def score_verification(result: Dict[str, Any], artifact: str = "") -> float:
    """A deterministic score from a run result, for adapters with verification.

    Passing checks dominate; test counts and a small artifact-size term break
    ties. A missing verification is not a zero: it is a failed measurement and
    the caller must not accept it. This helper is intentionally explicit so a
    repo can replace it with its own objective.
    """
    verification = result.get("verification") or result.get("verification_result") or {}
    if not isinstance(verification, dict):
        verification = {}
    passed = bool(result.get("verification_passed")
                  or verification.get("all_checks_passed"))
    tests_passed = int(verification.get("tests_passed") or 0)
    tests_total = int(verification.get("tests_total") or 0)
    errors = len(verification.get("errors") or [])
    if not verification and "verification_passed" not in result:
        quality = result.get("quality_score")
        if isinstance(quality, (int, float)):
            size = 0
            if artifact:
                try:
                    size = min(500, max(0, Path(artifact).stat().st_size // 500))
                except OSError:
                    size = 0
            return round(float(quality) + size, 6)
        raise ValueError("no deterministic verification in the trial result")
    size = 0
    if artifact:
        try:
            size = min(500, max(0, Path(artifact).stat().st_size // 500))
        except OSError:
            size = 0
    score = (100.0 if passed else 0.0) + 10.0 * tests_passed - 5.0 * errors + size
    if tests_total:
        score += 5.0 * (tests_passed / tests_total)
    return round(score, 6)


def score_report(summary: Dict[str, Any], artifact: str = "") -> float:
    """A deterministic score for a research report, never a model's opinion."""
    report = summary.get("report") if isinstance(summary, dict) else None
    if not isinstance(report, dict):
        raise ValueError("no report metadata in the trial result")
    claims = int(report.get("claims") or 0)
    cited = int(report.get("sources_cited") or 0)
    gaps = int(report.get("gaps") or 0)
    if claims <= 0 or cited <= 0:
        raise ValueError("report has no claims or citations to measure")
    return round(float(cited) + 0.1 * float(claims) - 2.0 * float(gaps), 6)


def _bounded(value: Any, limit: int = KNOWLEDGE_CHARS) -> str:
    try:
        from adverge.runner.invocation import redact
        text = redact(value)
    except Exception:  # noqa: BLE001 - a knowledge note is not worth a crash
        text = str(value or "")
    return text[:limit]


def measurement_summary(scores: Iterable[float]) -> Dict[str, Any]:
    """Mean and standard error of repeated measurements, or a named absence.

    ``se`` is the sample standard deviation over ``sqrt(n)``. With fewer than
    two measurements there is no sample standard deviation, so ``se`` is
    ``None`` — not ``0.0``, which would read as a measured certainty.
    """
    values = [float(score) for score in scores if score is not None]
    n = len(values)
    if n == 0:
        return {"n": 0, "mean": None, "se": None, "stdev": None}
    mean = sum(values) / n
    if n < 2:
        return {"n": 1, "mean": round(mean, 6), "se": None, "stdev": None}
    variance = sum((value - mean) ** 2 for value in values) / (n - 1)
    stdev = math.sqrt(max(0.0, variance))
    return {"n": n, "mean": round(mean, 6),
            "se": round(stdev / math.sqrt(n), 6), "stdev": round(stdev, 6)}


def compare_revalidation(candidate: Iterable[float], reference: Iterable[float],
                         *, margin_se: float = REVALIDATION_MARGIN_SE,
                         min_delta: float = 0.0,
                         min_samples: int = DEFAULT_REVALIDATION_RUNS) -> Dict[str, Any]:
    """Decide whether a re-measured candidate actually beats the reference.

    The rule is the AMS superstitious-learning guard: an accepted edit keeps an
    advantage of at least ``margin_se`` *pooled standard errors* over its
    parent; within that band the difference is noise and the candidate is not
    retained. Fail-closed by construction:

    * fewer than ``min_samples`` measurements on either side is ``unverified``
      and never accepted;
    * an undefined standard error is treated as noise, not as certainty;
    * the verdict names the arithmetic so a record can be audited.
    """
    candidate_summary = measurement_summary(candidate)
    reference_summary = measurement_summary(reference)
    facts: Dict[str, Any] = {"candidate": candidate_summary,
                             "reference": reference_summary,
                             "margin_se": float(margin_se),
                             "min_delta": float(min_delta)}
    if (candidate_summary["n"] < min_samples
            or reference_summary["n"] < min_samples):
        facts.update({"accept": False, "status": "unverified",
                      "reason": "sample below minimum (%d/%d)" % (
                          candidate_summary["n"], reference_summary["n"])})
        return facts
    delta = candidate_summary["mean"] - reference_summary["mean"]
    candidate_se = candidate_summary["se"]
    reference_se = reference_summary["se"]
    if candidate_se is None or reference_se is None:
        facts.update({"accept": False, "status": "unverified",
                      "reason": "standard error undefined", "delta": round(delta, 6)})
        return facts
    pooled = math.sqrt(candidate_se ** 2 + reference_se ** 2)
    threshold = max(float(min_delta), float(margin_se) * pooled)
    facts.update({"delta": round(delta, 6), "pooled_se": round(pooled, 6),
                  "threshold": round(threshold, 6)})
    if delta >= threshold and delta > 0.0:
        facts.update({"accept": True, "status": "retained",
                      "reason": "advantage %.6f >= threshold %.6f" % (delta, threshold)})
    elif delta > 0.0:
        facts.update({"accept": False, "status": "noisy",
                      "reason": "advantage %.6f inside the %.6f noise band" % (
                          delta, threshold)})
    else:
        facts.update({"accept": False, "status": "worse",
                      "reason": "no advantage on re-evaluation (delta %.6f)" % delta})
    return facts


@dataclass(frozen=True)
class Trial:
    """One improvement trial, identified by its position and strategy."""

    index: int
    description: str
    strategy: str = ""

    @property
    def trial_id(self) -> str:
        return "%03d" % self.index


@dataclass
class TrialResult:
    index: int
    status: str                # baseline / accepted / rejected / failed
    score: Optional[float]
    best: Optional[float]
    accepted: bool
    artifact: str = ""
    error: str = ""
    invocation: str = ""
    knowledge: str = ""
    revalidation: Optional[Dict[str, Any]] = None

    def as_dict(self) -> Dict[str, Any]:
        return {
            "index": self.index,
            "status": self.status,
            "score": self.score,
            "best": self.best,
            "accepted": self.accepted,
            "artifact": self.artifact,
            "error": self.error,
            "invocation": self.invocation,
            "knowledge": self.knowledge,
            "revalidation": self.revalidation,
        }


class RSIRunner:
    """Run bounded improvement trials with per-trial scope and measurement."""

    def __init__(self, *, task_id: str, task_dir: Path | str, mode: str = "swarm_rsi",
                 run_trial: Callable[[Trial, Any], Dict[str, Any]],
                 measure: Callable[[Dict[str, Any], Trial], float],
                 max_trials: int = DEFAULT_MAX_TRIALS,
                 accept_at: float = DEFAULT_ACCEPT_AT, goal: str = "",
                 window: Optional[int] = None,
                 revalidate: Optional[Callable[[str, Dict[str, Any]],
                                               Sequence[float]]] = None,
                 revalidation_margin_se: float = REVALIDATION_MARGIN_SE,
                 revalidation_min_samples: int = DEFAULT_REVALIDATION_RUNS
                 ) -> None:
        self.task_id = str(task_id)
        self.task_dir = Path(task_dir)
        self.mode = str(mode)
        self.run_trial = run_trial
        self.measure = measure
        self.max_trials = max(1, int(max_trials))
        self.accept_at = float(accept_at)
        self.goal = str(goal or "")
        self.window = window
        #: Optional winner's-curse gate. ``revalidate(artifact, payload)``
        #: returns repeated measurements of the same candidate. Absent, the
        #: runner keeps its historical single-measurement behaviour exactly.
        self.revalidate = revalidate
        self.revalidation_margin_se = float(revalidation_margin_se)
        self.revalidation_min_samples = max(2, int(revalidation_min_samples))

    def run(self, trials: Iterable[Trial]) -> Dict[str, Any]:
        """Run each trial once; write trial records, handoffs and the summary."""
        from adverge.runner.invocation import InvocationScope

        rows: List[TrialResult] = []
        knowledge: List[Dict[str, Any]] = []
        best: Optional[float] = None
        baseline: Optional[float] = None
        accepted = 0
        reference_scores: Optional[List[float]] = None
        reference_artifact: str = ""
        reference_payload: Dict[str, Any] = {}
        noisy = 0
        unverified = 0
        retained_by_revalidation = 0

        def _measure_repeated(artifact: str,
                              payload: Dict[str, Any]) -> List[float]:
            """Re-measure one artifact; a malformed reply is a refusal, not zero."""
            if self.revalidate is None:
                raise ValueError("no revalidation routine")
            raw = self.revalidate(artifact, payload)
            values = [float(value) for value in (raw or [])]
            if len(values) < self.revalidation_min_samples:
                raise ValueError("revalidation returned %d measurement(s), need %d"
                                 % (len(values), self.revalidation_min_samples))
            if any(not math.isfinite(value) for value in values):
                raise ValueError("revalidation produced a non-finite measurement")
            return values

        def _ensure_reference() -> bool:
            nonlocal reference_scores
            if reference_scores is not None:
                return True
            if self.revalidate is None or not reference_artifact:
                return False
            try:
                reference_scores = _measure_repeated(reference_artifact,
                                                     reference_payload)
                return True
            except Exception:  # noqa: BLE001 - reference unavailable is recorded
                return False

        for trial in list(trials)[:self.max_trials]:
            trial_dir = self.task_dir / "rsi" / "trials" / trial.trial_id
            trial_dir.mkdir(parents=True, exist_ok=True)
            scope = InvocationScope.begin(
                trial_dir, task_id=self.task_id,
                invocation_id="%s.rsi.%s" % (self.task_id, trial.trial_id),
                harness="rsi", phase="trial", window=self.window,
                goal=self.goal or trial.description,
                constraints=("one trial", "measure before accept",
                             "artifact required"),
                refs=())
            scope.observe(trial.description)
            result = TrialResult(index=trial.index, status="failed", score=None,
                                 best=best, accepted=False,
                                 invocation=scope.invocation_id)
            try:
                payload = self.run_trial(trial, scope)
                if not isinstance(payload, dict):
                    raise TypeError("run_trial must return a dict")
                artifact = str(payload.get("artifact") or "")
                if not artifact:
                    raise ValueError("trial produced no artifact")
                artifact_path = Path(artifact)
                if not artifact_path.is_absolute():
                    artifact_path = self.task_dir / artifact_path
                if not artifact_path.is_file():
                    raise FileNotFoundError("trial artifact is missing: %s" % artifact)
                result.artifact = str(artifact_path)
                scope.effect("artifact", str(artifact_path))
                score = float(self.measure(payload, trial))
                if not math.isfinite(score):
                    raise ValueError("measurement is not finite")
                result.score = round(score, 6)
                if best is None:
                    baseline = result.score
                    best = result.score
                    result.status = "baseline"
                    reference_artifact = result.artifact
                    reference_payload = payload
                    if self.revalidate is not None:
                        try:
                            reference_scores = _measure_repeated(
                                result.artifact, payload)
                            result.revalidation = {
                                "status": "reference",
                                "reference": measurement_summary(reference_scores)}
                        except Exception as exc:  # noqa: BLE001 - recorded, not hidden
                            result.revalidation = {
                                "status": "unavailable",
                                "reason": "%s: %s" % (type(exc).__name__, exc)}
                elif result.score > best + self.accept_at:
                    if self.revalidate is not None:
                        # Winner's-curse gate: a single favourable measurement is
                        # a hypothesis, not an improvement. Re-measure the
                        # candidate and the reference and keep the candidate only
                        # when it clears the declared noise band.
                        try:
                            if not _ensure_reference():
                                raise RuntimeError(
                                    "reference could not be re-measured")
                            candidate_scores = _measure_repeated(
                                result.artifact, payload)
                            gate = compare_revalidation(
                                candidate_scores, reference_scores or [],
                                margin_se=self.revalidation_margin_se,
                                min_delta=self.accept_at,
                                min_samples=self.revalidation_min_samples)
                        except Exception as exc:  # noqa: BLE001 - fail closed
                            gate = {"accept": False, "status": "unverified",
                                    "reason": "%s: %s" % (type(exc).__name__, exc)}
                            candidate_scores = []
                        result.revalidation = dict(gate)
                        if gate.get("accept"):
                            reference_scores = candidate_scores
                            best = result.score
                            accepted += 1
                            retained_by_revalidation += 1
                            result.status = "accepted"
                            result.accepted = True
                        else:
                            result.status = str(gate.get("status") or "noisy")
                            result.knowledge = _bounded(
                                "single measurement %.6f not retained: %s"
                                % (result.score, gate.get("reason") or ""))
                            unverified += 1
                    else:
                        best = result.score
                        accepted += 1
                        result.status = "accepted"
                        result.accepted = True
                else:
                    result.status = "rejected"
                if result.status in ("noisy", "worse"):
                    noisy += 1
                result.best = best
                result.knowledge = _bounded(result.knowledge or
                                            payload.get("knowledge") or
                                            "score=%s" % result.score)
                result.error = str(payload.get("detail") or "")
                scope.handoff(status=result.status,
                              pending=("next trial" if result.status != "rejected"
                                       else "try a different strategy"),
                              evidence=[{"score": result.score,
                                         "artifact": result.artifact}])
                scope.complete(status=result.status)
            except Exception as exc:  # noqa: BLE001 - one trial must not stop RSI
                result.error = "%s: %s" % (type(exc).__name__, exc)
                result.status = "failed"
                result.knowledge = _bounded(result.error)
                scope.handoff(status="failed",
                              pending=("retry with a different strategy",),
                              evidence=[{"error": result.error[:200]}])
                scope.complete(status="failed")
            rows.append(result)
            write_json(trial_dir / "result.json", result.as_dict())
            knowledge.append(result.as_dict())
            if len(rows) >= self.max_trials:
                break

        summary = {
            "task_id": self.task_id,
            "mode": self.mode,
            "trials": len(rows),
            "baseline": baseline,
            "best": best,
            "accepted": accepted,
            "improved": accepted > 0,
            "failed": sum(1 for row in rows if row.status == "failed"),
            "partial": bool(accepted and any(row.status == "failed" for row in rows)),
            "status": "completed" if baseline is not None else "failed",
            "revalidation": {
                "enabled": self.revalidate is not None,
                "margin_se": self.revalidation_margin_se,
                "min_samples": self.revalidation_min_samples,
                "retained": retained_by_revalidation,
                "noisy": noisy,
                "unverified": unverified,
                "reference": measurement_summary(reference_scores or []),
            },
            "artifacts": [row.artifact for row in rows if row.artifact],
            "results": [row.as_dict() for row in rows],
        }
        knowledge_path = self.task_dir / "rsi" / "knowledge.md"
        knowledge_path.parent.mkdir(parents=True, exist_ok=True)
        lines = ["# RSI knowledge — %s\n" % self.task_id,
                 "Bounded lessons from %d trial(s). No transcript is included.\n" % len(rows)]
        for row in knowledge[:KNOWLEDGE_ROWS]:
            label = "trial %03d · %s" % (row["index"], row["status"])
            score = "—" if row["score"] is None else "%.6f" % row["score"]
            lines.append("- **%s** · score %s · %s" % (
                label, score, _bounded(row.get("knowledge") or row.get("error") or "")))
        knowledge_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
        summary["knowledge_path"] = str(knowledge_path)
        write_json(self.task_dir / "rsi" / "summary.json", summary)
        return summary


def run(rounds: int, *, improve: Callable[[int], Any],
        measure: Callable[[], float], accept_at: float = 0.0) -> Dict[str, Any]:
    """Part 141 compatibility helper: one round at a time, no invented score."""
    if rounds < 1:
        raise ValueError("rounds must be >= 1")
    history: List[Dict[str, Any]] = []
    best = None
    for index in range(1, rounds + 1):
        improve(index)
        score = round(float(measure()), 6)
        accepted = best is None or score > best + accept_at
        if accepted:
            best = score
        history.append({"round": index, "score": score, "accepted": accepted,
                        "best": best})
    return {"rounds": len(history), "best": best,
            "accepted": sum(1 for row in history if row["accepted"]),
            "history": history}
