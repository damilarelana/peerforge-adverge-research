"""Phased orchestration (AMS): explore apart, prove together, judge independently.

The Agent Management Science programme (Lattimer et al., 2026) reports that a
single agent or a single tightly coupled team settles into one *idea basin*;
the system that escaped it reorganized the *same* agents across phases:
independent exploration, a coupled team that works on the surviving candidate,
and an outside judge that did not take part in drafting, with a bounded return
to an archived earlier state when the judge rejects. The blog's measured
headline (35% naive -> 57% coupled prover -> 78% phased system on 23 ArXivMath
problems) is their number on their model; this module only reproduces the
*structure*, and any local claim must be measured locally.

This is the integral layer a mode adapter calls, in the same spirit as
``adverge.orchestration.batch`` / ``rsi`` / ``system``:

* every agent call has its own :class:`~adverge.runner.invocation.InvocationScope`,
  its own directory and its own bounded payload — no transcript is shared;
* the team's first round is **blind** (each member writes before reading peers);
  later rounds see only the preceding round's notes, bounded;
* the judge receives the task and the proof **only** — never the explorers'
  notes, the team's discussion or the candidate list. :meth:`PhaseRunner.run`
  builds that prompt in one place so the isolation is auditable;
* a rejection never becomes an acceptance: the only accepted verdict is an
  explicit ``ACCEPT`` from the judge. An ambiguous or failed judge call is a
  rejection with the reason recorded;
* the archive keeps each attempt's state; a retry samples one archived attempt
  and carries its ruled-out approaches into a genuinely different exploration,
  which is the ``MAP-Elites``-style backtracking the AMS prover uses.

Two deliberate non-goals, so this does not become a second product:

* it does not invent a semantic ``correctness`` score. :func:`agreement_metrics`
  measures literal agreement between independently produced texts (distinct
  fingerprints, pairwise token-set overlap) and says so. A run may use it to
  flag opinion collapse; no acceptance decision depends on it;
* it does not choose a structure for the operator. The AMS post says the task
  properties that predict the better structure are not established, so a
  classifier would be a guess dressed as advice. The mode is opt-in and its
  result names the structure it used.

``INTEGRAL`` is the measured fact the capability contract reads: true only
where this layer exists.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from adverge.orchestration.runtime import ActivityRegistry, snapshot_from

#: The capability contract reads this. A repo without this module reports
#: ``integral: false``; a script wrapper does not get to set it.
INTEGRAL = True

DEFAULT_EXPLORERS = 3
DEFAULT_TEAM = 4
DEFAULT_ROUNDS = 2
DEFAULT_MAX_RETRIES = 1
DEFAULT_WORKERS = 3

#: Caps for the text a phase may carry forward. The exact numbers are a product
#: choice; what matters is that a long artifact cannot crowd out the task.
CANDIDATE_CAP = 6000
NOTE_CAP = 4000
PEER_NOTE_CAP = 2000
PROOF_CAP = 12000

ACCEPT = "ACCEPT"
REJECT = "REJECT"

#: The AMS explorer task, verbatim in spirit: challenge one of your own
#: assumptions and name an alternative angle. This is the anti-groupthink
#: instruction; it is a constant so a snapshot test pins the wording.
EXPLORE_TASK = (
    "Work on the problem independently. Propose a candidate answer, challenge "
    "one of your own assumptions, and note an alternative angle worth testing. "
    "You have not seen any other worker's work and must not assume it exists."
)

#: The AMS team roles (construct / edge cases / step audit / alternate method).
TEAM_ROLES: Tuple[str, ...] = (
    "Construct the main answer clearly from start to finish.",
    "Test edge cases, domain bounds, and potential counterexamples.",
    "Audit every decisive step for hidden assumptions.",
    "Explore an alternate method or independent verification check.",
)

TEAM_TASK = (
    "Select the strongest candidate answer and work together to prove or "
    "disprove it rigorously. Record every decisive check and open objection."
)

JUDGE_TASK = (
    "Accept only a complete, sound result with every decisive step "
    "independently re-verified; otherwise reject with the exact gap."
)

#: Marks a synthesis prompt so an adapter can tell a synthesis call from a
#: member call without a second callback.
_SYNTHESIS_ROLE = "synthesizer"


def _bounded(text: Any, cap: int, label: str = "context") -> Tuple[str, Dict[str, Any]]:
    """Bound one carried text with the shared pre-send rule when available.

    A missing shared module is not a licence to paste megabytes: the fallback
    keeps both ends and states the omission, the same contract in miniature.
    """
    value = str(text or "")
    try:
        from adverge.runner.context_plan import bound_text
        return bound_text(value, max_chars=cap, label=label)
    except Exception:  # noqa: BLE001 - the fallback is the documented contract
        if len(value) <= cap:
            return value, {"original_chars": len(value), "truncated": False}
        keep = max(0, cap - 40)
        head = value[: int(keep * 0.6)]
        tail = value[-int(keep * 0.4):] if keep else ""
        omitted = len(value) - len(head) - len(tail)
        marker = "\n[... %s cut: %d of %d characters omitted ...]\n" % (
            label, omitted, len(value))
        return (head + marker + tail), {"original_chars": len(value),
                                        "truncated": True,
                                        "omitted": omitted}


def _normalise(text: Any) -> str:
    """A literal fingerprint: lower-case, whitespace-collapsed, punctuation-free."""
    value = re.sub(r"\s+", " ", str(text or "").strip().lower())
    return re.sub(r"[^a-z0-9 ]+", "", value).strip()


def agreement_metrics(texts: Sequence[Any]) -> Dict[str, Any]:
    """Literal agreement between independently produced texts.

    This is a *deterministic* measurement, not a judgment of correctness and not
    a semantic similarity score. It answers one narrow question: did several
    independent workers produce the same text (or nearly the same tokens)?

    * ``count`` — texts carrying at least one alphanumeric character;
    * ``blank`` — texts that carry none (an empty answer is not an agreement);
    * ``distinct`` — unique normalised fingerprints;
    * ``identical_pairs`` / ``pairs`` — pairs whose fingerprints are equal;
    * ``mean_overlap`` — mean pairwise Jaccard overlap of token sets, ``None``
      when there are fewer than two texts (a mean over no pairs is not 0.0).

    The AMS groupthink measure counts pairs that give the *same wrong answer*.
    That requires a ground truth this module does not have; a caller with labels
    can count them from the same fingerprints. The metric here is the honest
    subset: agreement, not accuracy.
    """
    fingerprints: List[str] = []
    blank = 0
    for text in texts:
        value = _normalise(text)
        if value:
            fingerprints.append(value)
        else:
            blank += 1
    tokens = [set(value.split()) for value in fingerprints]
    pairs = 0
    identical = 0
    overlaps: List[float] = []
    for left in range(len(tokens)):
        for right in range(left + 1, len(tokens)):
            pairs += 1
            if fingerprints[left] == fingerprints[right]:
                identical += 1
            union = tokens[left] | tokens[right]
            if union:
                overlaps.append(len(tokens[left] & tokens[right]) / float(len(union)))
    return {
        "count": len(fingerprints),
        "blank": blank,
        "distinct": len(set(fingerprints)),
        "identical_pairs": identical,
        "pairs": pairs,
        "mean_overlap": (round(sum(overlaps) / len(overlaps), 4)
                         if overlaps else None),
    }


def parse_verdict(text: Any) -> Tuple[str, str]:
    """Read an explicit ``ACCEPT``/``REJECT`` verdict from a judge's reply.

    The rule is *explicit line wins*: a line of the form ``VERDICT: ACCEPT`` or
    ``VERDICT: REJECT`` is the judge's decision, even when the rest of the reply
    discusses the other word (the pilot found a judge whose report quoted the
    instruction "VERDICT: ACCEPT or VERDICT: REJECT" and was then misread as
    ambiguous). Two contradictory explicit lines are ambiguous, and a reply with
    no explicit line is ambiguous unless it contains exactly one verdict word.
    An ambiguous or failed judge is never an accepting judge.
    """
    value = str(text or "")
    explicit = re.findall(r"(?im)^\s*VERDICT\s*[:\-]\s*(ACCEPT|REJECT)\b", value)
    if explicit:
        distinct = sorted(set(word.upper() for word in explicit))
        if len(distinct) > 1:
            return REJECT, "ambiguous verdict: %s" % ", ".join(distinct)
        verdict = distinct[0]
        line = re.search(r"(?im)^\s*VERDICT.*$", value)
        reason, _ = _bounded(
            value[line.start():].strip() if line else value.strip(), 600,
            label="verdict")
        return verdict, reason
    # No explicit verdict line: accept only a reply whose verdict words agree.
    words = re.findall(r"(?i)\b(ACCEPT|REJECT)\b", value)
    distinct = sorted(set(word.upper() for word in words))
    if len(distinct) == 1:
        verdict = distinct[0]
        start = value.upper().find(verdict)
        reason, _ = _bounded(value[start:].strip(), 600, label="verdict")
        return verdict, reason
    return REJECT, ("no unambiguous verdict in the judge reply" if not words
                    else "ambiguous verdict: %s" % ", ".join(distinct))


def explore_prompt(task: str, *, ruled_out: Sequence[str] = (),
                   variation: str = "") -> str:
    """The explorer prompt: the independent task, then any ruled-out directions."""
    parts = [task.strip(), "", EXPLORE_TASK]
    if ruled_out:
        parts.append("")
        parts.append("Already ruled out (do not repeat these):")
        for item in list(ruled_out)[:8]:
            text, _ = _bounded(item, 400, label="ruled out")
            if text.strip():
                parts.append("- %s" % text.strip())
    if variation.strip():
        parts.append("")
        parts.append("Counterfactual variation to try: %s" % variation.strip())
    return "\n".join(parts)


def team_prompt(task: str, candidates: Sequence[str], *, role: str = "",
                round_index: int = 1, own_note: str = "",
                peer_notes: Sequence[str] = ()) -> str:
    """A team member's prompt. Round 1 carries no peer note (blind round)."""
    parts = [task.strip(), "", TEAM_TASK]
    parts.append("")
    parts.append("Candidate answers to select from:")
    for index, candidate in enumerate(candidates, 1):
        text, _ = _bounded(candidate, CANDIDATE_CAP, label="candidate")
        parts.append("--- candidate %d ---" % index)
        parts.append(text.strip() or "(empty)")
    if role:
        parts += ["", "Your role: %s" % role.strip()]
    if round_index > 1 and own_note.strip():
        own, _ = _bounded(own_note, NOTE_CAP, label="own note")
        parts += ["", "Your note from the previous round:", own.strip()]
        for index, note in enumerate(peer_notes, 1):
            peer, _ = _bounded(note, PEER_NOTE_CAP, label="peer note")
            parts += ["", "Peer note %d from the previous round:" % index, peer.strip()]
    return "\n".join(parts).strip()


def synthesis_prompt(task: str, candidates: Sequence[str], notes: Sequence[str],
                     roles: Sequence[str] = ()) -> str:
    """The synthesis prompt: preserve unresolved disagreements, do not average."""
    parts = [task.strip(), "", "Synthesize the team's work into one proof or answer.",
             "Record every decisive check and every unresolved objection; do not "
             "smooth a disagreement away."]
    parts.append("")
    parts.append("Candidate answers:")
    for index, candidate in enumerate(candidates, 1):
        text, _ = _bounded(candidate, CANDIDATE_CAP, label="candidate")
        parts.append("--- candidate %d ---" % index)
        parts.append(text.strip() or "(empty)")
    for index, note in enumerate(notes, 1):
        text, _ = _bounded(note, NOTE_CAP, label="member note")
        parts.append("--- member %d%s ---" % (
            index, " (%s)" % roles[index - 1] if index - 1 < len(roles) and roles[index - 1] else ""))
        parts.append(text.strip() or "(empty)")
    return "\n".join(parts).strip()


def judge_prompt(task: str, proof: str) -> str:
    """The judge prompt. It carries the task and the proof and nothing else.

    This is the single place the judge's inputs are assembled, so the
    independence contract is auditable: no candidate list, no member note, no
    discussion transcript can reach the judge without changing this function.
    """
    body, _ = _bounded(proof, PROOF_CAP, label="proof")
    return "\n".join([task.strip(), "", JUDGE_TASK, "",
                      "Answer with exactly one line of the form",
                      "`VERDICT: ACCEPT` or `VERDICT: REJECT`, followed by the",
                      "exact gap or objection. Do not restate this instruction.", "",
                      "Result under review:", body.strip() or "(empty)"]).strip()


def archive_sample(archive: Sequence[Mapping[str, Any]], attempt: int,
                   task_id: str) -> Optional[Dict[str, Any]]:
    """Pick one archived attempt deterministically (uniform over the archive).

    Deterministic on ``task_id`` + attempt so a rerun of the same task explores
    the same archived state. The teaching prover retries from the rejected
    candidate; the full prover samples a state from the archive and applies a
    counterfactual variation. This is the seed for that variation.
    """
    rows = [dict(row) for row in archive]
    if not rows:
        return None
    seed = hashlib.sha256(("%s:%d" % (task_id, attempt)).encode()).hexdigest()
    index = random.Random(int(seed[:16], 16)).randrange(len(rows))
    return rows[index]


@dataclass
class AgentCall:
    """One model call in a phase, with its own scope and bounded payload."""

    phase: str
    role: str
    attempt: int
    round_index: int = 0
    text: str = ""
    artifact: str = ""
    invocation: str = ""
    error: str = ""
    status: str = "failed"

    def as_dict(self) -> Dict[str, Any]:
        return {"phase": self.phase, "role": self.role, "attempt": self.attempt,
                "round": self.round_index, "artifact": self.artifact,
                "invocation": self.invocation, "error": self.error,
                "status": self.status}


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n",
                   encoding="utf-8")
    tmp.replace(path)


class PhaseRunner:
    """Run explore -> prove -> judge with a bounded archive-backed retry."""

    def __init__(self, *, task_id: str, task_dir: Path | str,
                 run_agent: Callable[[str, str, Dict[str, Any], Any], Dict[str, Any]],
                 judge: Optional[Callable[[str, str, Dict[str, Any], Any],
                                          Dict[str, Any]]] = None,
                 explorers: int = DEFAULT_EXPLORERS,
                 team_size: int = DEFAULT_TEAM,
                 rounds: int = DEFAULT_ROUNDS,
                 max_retries: int = DEFAULT_MAX_RETRIES,
                 workers: int = DEFAULT_WORKERS,
                 goal: str = "", window: Optional[int] = None,
                 runtime: Optional[ActivityRegistry] = None,
                 topology=None) -> None:
        self.task_id = str(task_id)
        self.task_dir = Path(task_dir)
        self.run_agent = run_agent
        self.judge = judge
        self.explorers = max(1, int(explorers))
        self.team_size = max(1, int(team_size))
        self.rounds = max(1, int(rounds))
        self.max_retries = max(0, int(max_retries))
        self.workers = max(1, int(workers))
        self.goal = str(goal or "")
        self.window = window
        self.runtime = runtime
        if topology is None:
            from adverge.swarm import topology as _topology_mod

            topology = _topology_mod.parse_topology("mesh")
        self.topology = topology

    # ── one call ───────────────────────────────────────────────────────────
    @staticmethod
    def _settle_live(live: Any, payload: Any) -> None:
        """Settle the live unit from what the agent call actually produced."""
        if not isinstance(payload, Mapping):
            live.settle("failed", error="agent returned no mapping")
            return
        text = str(payload.get("text") or "")
        artifact = str(payload.get("artifact") or "")
        if text.strip() or artifact:
            live.append_output(text[:2000]).settle("completed")
        else:
            live.settle("failed", error=str(payload.get("error") or "no text"))

    def _call(self, phase: str, role: str, prompt: str, *, attempt: int,
              round_index: int = 0,
              runner: Optional[Callable[..., Dict[str, Any]]] = None) -> AgentCall:
        from adverge.runner.invocation import InvocationScope

        root = (self.task_dir / "phases" / ("attempt-%02d" % attempt) / phase /
                ("round-%02d" % round_index if round_index else "") / role)
        root.mkdir(parents=True, exist_ok=True)
        invocation_id = "%s.phased.a%02d.%s.%s" % (
            self.task_id, attempt, phase,
            (("r%02d." % round_index) if round_index else "") + role)
        call = AgentCall(phase=phase, role=role, attempt=attempt,
                         round_index=round_index)
        live = None
        if self.runtime is not None:
            live = self.runtime.unit("subagent", "%s/%s" % (phase, role))
            live.registry._start(live.unit)
            live.progress("attempt %d" % attempt)
        try:
            scope = InvocationScope.begin(
                root, task_id=self.task_id, invocation_id=invocation_id,
                harness="phased", phase=phase, window=self.window,
                goal=self.goal or prompt[:200],
                constraints=("phased structure", "no transcript shared",
                             "bounded payload"),
                refs=(),
                runtime_id=live.unit.id if live is not None else "",
                parent_id=self.task_id)
            call.invocation = invocation_id
            scope.observe(prompt)
            try:
                call_runner = runner or self.run_agent
                payload = call_runner(role, prompt, {
                    "phase": phase, "attempt": attempt,
                    "round": round_index, "task_id": self.task_id}, scope)
                if live is not None:
                    self._settle_live(live, payload)
            except Exception as exc:  # noqa: BLE001 - a failed worker is named
                call.error = "%s: %s" % (type(exc).__name__, exc)
                if live is not None:
                    live.settle("failed", error=call.error)
                scope.handoff(status="failed", pending=("continue without this worker",),
                              evidence=[{"error": call.error[:200]}])
                scope.complete(status="failed")
                return call
            if not isinstance(payload, Mapping):
                call.error = "agent returned no mapping"
                if live is not None:
                    live.settle("failed", error=call.error)
                scope.handoff(status="failed", pending=("continue without this worker",),
                              evidence=[{"error": call.error}])
                scope.complete(status="failed")
                return call
            text = str(payload.get("text") or "")
            artifact = str(payload.get("artifact") or "")
            if not text and artifact:
                try:
                    text = Path(artifact).read_text(encoding="utf-8", errors="replace")
                except OSError:
                    text = ""
            if not text.strip():
                call.error = str(payload.get("error") or "agent produced no text")
                if live is not None:
                    live.settle("failed", error=call.error)
                scope.handoff(status="failed", pending=("continue without this worker",),
                              evidence=[{"error": call.error[:200]}])
                scope.complete(status="failed")
                return call
            if not artifact:
                artifact_path = root / "response.md"
                artifact_path.write_text(text, encoding="utf-8")
                artifact = str(artifact_path)
            call.text = text
            call.artifact = artifact
            call.status = "completed"
            scope.effect("artifact", artifact)
            scope.handoff(status="accepted",
                          pending=("next phase", ),
                          evidence=[{"artifact": artifact}])
            scope.complete(status="accepted")
            return call
        except Exception as exc:  # noqa: BLE001 - the scope itself failed
            call.error = "%s: %s" % (type(exc).__name__, exc)
            return call

    def _run_calls(self, phase: str, specs: Sequence[Tuple[str, str]],
                   attempt: int, round_index: int = 0) -> List[AgentCall]:
        """Run independent calls, at most ``workers`` at a time, order kept."""
        results: List[Optional[AgentCall]] = [None] * len(specs)

        def work(index: int, role: str, prompt: str) -> None:
            results[index] = self._call(phase, role, prompt, attempt=attempt,
                                        round_index=round_index)

        if self.workers <= 1 or len(specs) <= 1:
            for index, (role, prompt) in enumerate(specs):
                work(index, role, prompt)
        else:
            with ThreadPoolExecutor(max_workers=min(self.workers, len(specs))) as pool:
                futures = [pool.submit(work, index, role, prompt)
                           for index, (role, prompt) in enumerate(specs)]
                for future in futures:
                    future.result()
        return [row for row in results if row is not None]

    # ── phases ─────────────────────────────────────────────────────────────
    def _explore(self, task: str, attempt: int, ruled_out: Sequence[str],
                 variation: str) -> List[AgentCall]:
        prompt = explore_prompt(task, ruled_out=ruled_out, variation=variation)
        specs = [("explorer-%02d" % index, prompt)
                 for index in range(1, self.explorers + 1)]
        return self._run_calls("explore", specs, attempt)

    def _prove(self, task: str, attempt: int,
               candidates: Sequence[str]) -> List[AgentCall]:
        from adverge.swarm import topology as _topology_mod

        calls: List[AgentCall] = []
        notes: List[str] = []
        member_labels = ["member-%02d" % index
                         for index in range(1, self.team_size + 1)]
        visible_notes: Dict[str, set] = {}
        for label in member_labels:
            visible_notes[label] = set(_topology_mod.visible_peers(
                member_labels, label, self.topology))
        for round_index in range(1, self.rounds + 1):
            specs: List[Tuple[str, str]] = []
            for member in range(1, self.team_size + 1):
                role = TEAM_ROLES[(member - 1) % len(TEAM_ROLES)]
                label = "member-%02d" % member
                own = notes[member - 1] if round_index > 1 and member - 1 < len(notes) else ""
                allowed = visible_notes.get(label, set())
                peers = [note for index, note in enumerate(notes)
                         if index != member - 1
                         and member_labels[index] in allowed] if round_index > 1 else []
                specs.append((label,
                              team_prompt(task, candidates, role=role,
                                          round_index=round_index,
                                          own_note=own, peer_notes=peers)))
            round_calls = self._run_calls("prove", specs, attempt,
                                          round_index=round_index)
            calls.extend(round_calls)
            # A member that failed keeps its previous note (or blank); the
            # round does not pretend a failed worker contributed.
            notes = [call.text if call.status == "completed" else
                     (notes[index] if index < len(notes) else "")
                     for index, call in enumerate(round_calls)]
            if not any(call.status == "completed" for call in round_calls):
                break
        synthesis = self._call(
            "synthesize", _SYNTHESIS_ROLE,
            synthesis_prompt(task, candidates, [note for note in notes if note],
                             list(TEAM_ROLES[:len(notes)])),
            attempt=attempt)
        calls.append(synthesis)
        return calls

    def _judge(self, task: str, proof: str, attempt: int) -> Tuple[AgentCall, str, str]:
        prompt = judge_prompt(task, proof)
        call = self._call("judge", "judge", prompt, attempt=attempt,
                          runner=self.judge)
        verdict, reason = parse_verdict(call.text)
        if call.status != "completed":
            return call, REJECT, call.error or "judge produced no verdict"
        return call, verdict, reason

    # ── entry point ────────────────────────────────────────────────────────
    def run(self, task_description: str) -> Dict[str, Any]:
        task = str(task_description or "")
        attempts: List[Dict[str, Any]] = []
        archive: List[Dict[str, Any]] = []
        ruled_out: List[str] = []
        phase_calls: Dict[str, List[Dict[str, Any]]] = {
            "explore": [], "prove": [], "judge": []}
        verdict = REJECT
        reason = "no attempt ran"
        proof = ""
        final_status = "failed"
        sampled: Optional[Dict[str, Any]] = None

        for attempt in range(1, self.max_retries + 2):
            variation = ""
            if ruled_out and archive:
                sampled = archive_sample(archive, attempt, self.task_id)
                if sampled is not None:
                    variation = ("the earlier direction that was ruled out "
                                 "(%s); vary its decisive assumption"
                                 % str(sampled.get("reason") or "")[:200])
            explore_calls = self._explore(task, attempt, ruled_out, variation)
            phase_calls["explore"].extend(call.as_dict() for call in explore_calls)
            candidates = [call.text for call in explore_calls
                          if call.status == "completed"]
            if not candidates:
                attempts.append({"attempt": attempt, "status": "failed",
                                 "phase": "explore", "error": "no explorer produced text",
                                 "verdict": REJECT, "reason": "exploration failed"})
                break
            prove_calls = self._prove(task, attempt, candidates)
            phase_calls["prove"].extend(call.as_dict() for call in prove_calls)
            syntheses = [call for call in prove_calls
                         if call.role == _SYNTHESIS_ROLE and call.status == "completed"]
            if not syntheses:
                attempts.append({"attempt": attempt, "status": "failed",
                                 "phase": "prove", "error": "no synthesis produced text",
                                 "verdict": REJECT, "reason": "team synthesis failed"})
                break
            proof = syntheses[-1].text
            judge_call, verdict, reason = self._judge(task, proof, attempt)
            phase_calls["judge"].append(judge_call.as_dict())
            diversity = agreement_metrics(candidates)
            row = {
                "attempt": attempt,
                "status": "accepted" if verdict == ACCEPT else "rejected",
                "verdict": verdict,
                "reason": reason,
                "candidates": len(candidates),
                "candidate_artifacts": [call.artifact for call in explore_calls
                                        if call.status == "completed"],
                "proof_artifact": syntheses[-1].artifact,
                "judge_artifact": judge_call.artifact,
                "judge_invocation": judge_call.invocation,
                "sampled_attempt": (sampled or {}).get("attempt"),
                "diversity": diversity,
            }
            attempts.append(row)
            archive.append({"attempt": attempt, "verdict": verdict,
                            "reason": reason,
                            "candidates": list(candidates)})
            if verdict == ACCEPT:
                final_status = "completed"
                break
            if judge_call.status != "completed":
                # A judge that could not run is not a rejection to learn from;
                # retrying the same task without a verdict would be noise.
                final_status = "failed"
                break
            ruled_out.extend([reason] if reason else [])
            for candidate in candidates:
                text, _ = _bounded(candidate, 300, label="ruled out")
                if text.strip():
                    ruled_out.append(text.strip())
            final_status = "exhausted" if attempt > self.max_retries else "running"

        final_output = ""
        if final_status == "completed" and proof:
            path = self.task_dir / "final" / "verified_result.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(proof, encoding="utf-8")
            final_output = str(path)
        else:
            path = self.task_dir / "final" / "gap_report.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            lines = ["# Gap report — %s" % self.task_id, "",
                     "Verdict: %s" % verdict,
                     "Reason: %s" % (reason or "not accepted"), ""]
            if proof:
                body, _ = _bounded(proof, PROOF_CAP, label="proof")
                lines += ["## Last result under review", body, ""]
            lines += ["## Attempts", ""]
            for row in attempts:
                lines.append("- attempt %d: %s — %s" % (
                    row.get("attempt"), row.get("status"),
                    str(row.get("reason") or row.get("error") or "")))
            path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
            final_output = str(path)

        summary: Dict[str, Any] = {
            "task_id": self.task_id,
            "mode": "swarm_phased",
            "structure": "explore-apart/prove-together/judge-independently",
            "status": final_status,
            "verdict": verdict,
            "reason": reason,
            "attempts": len(attempts),
            "max_retries": self.max_retries,
            "explorers": self.explorers,
            "team": self.team_size,
            "rounds": self.rounds,
            "phase_calls": phase_calls,
            "archive": [{key: row[key] for key in
                         ("attempt", "verdict", "reason")} for row in archive],
            "attempt_rows": attempts,
            "final_output": final_output,
            "proof": proof if final_status == "completed" else "",
        }
        _write_json(self.task_dir / "phases" / "report.json", summary)
        summary["report_path"] = str(self.task_dir / "phases" / "report.json")
        return summary
