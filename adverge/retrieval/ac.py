"""Research adversarial synthesis panels (mode cascade).

The deep-research loop is deterministic until synthesis. This module turns the
selected AC mode into an execution plan over that synthesis: how many drafts,
which roles, how many revisions, and which route each role uses. It does not
reuse the coding worktree engine, and it never bypasses the entailment gate.

Panel shape (calls are model calls, not agents with tools):

    solo           writer                                    1 draft
    relay          generator -> tester -> fixer              3 sequential
    sidekick       main -> sidekick                          2 sequential
    convergence    two drafts -> chair revision              3
    verifier       three drafts -> grounded selection        3
    sequential     one ordered step only when this module is called directly;
                   the console/CLI dispatches the ordered harness chain

A route is (record, provider_id, model) plus its harness provenance. Routes
come from the selected mode's plan (pool/selected/roles) -> harness ->
`harness_mappings.json` -> provider record + model. When fewer distinct bound
harnesses exist than the panel needs, the same route is reused with a different
temperature and the result records `diversity: temperature_only`.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from . import call_ledger, routing, stage_modes, synthesize

#: The number of model calls a mode is allowed to reserve. Sequential is not a
#: synthesis panel; it returns one here so a caller that asks still has a safe
#: answer, but the chain never uses this module. The table lives in the stage
#: registry so the UI, the budget and the panel cannot drift apart.
MODE_CALLS = dict(stage_modes.SYNTHESIS_CALLS)

#: The role that answers a utility call when the operator enables the utility
#: cascade. It is always a single call, never the panel.
UTILITY_ROLE = {
    "swarm_solo": "writer",
    "swarm_relay": "fixer",
    "swarm_sidekick": "main",
    "swarm_convergence": "chair",
    "swarm_verifier": "verifier",
    "swarm_sequential": "step1",
    "swarm_tasktree": "lead",
}

#: The utility call sites this build can route. The switch's tooltip is built
#: from this registry, not from prose, so a call site cannot exist unregistered.
UTILITY_CALLS = {
    "entailment_judge": "Run the entailment judge as the stage's mode pattern (one judge, or several independent judges merged conservatively). The citation/number/support gate still runs and stays final.",
    "formalise": "Run the bounded NL→Lean formalisation composer through the resolved utility mode and harness binding.",
    "autosim": "Resolve the AutoSim agent through the workflow harness binding rather than a fixed vendor default.",
}

#: A deterministic role order per mode. `temperature` is the only entropy when
#: one route is all the machine has; it is never presented as model diversity.
PANELS = {
    "swarm_solo": [("writer", 0.10)],
    "swarm_relay": [("generator", 0.10), ("tester", 0.25), ("fixer", 0.10)],
    "swarm_sidekick": [("main", 0.10), ("sidekick", 0.25)],
    "swarm_convergence": [("draft-1", 0.10), ("draft-2", 0.35), ("chair", 0.10)],
    "swarm_verifier": [("candidate-1", 0.10), ("candidate-2", 0.35),
                        ("candidate-3", 0.55), ("verifier", 0.0)],
    "swarm_phased": [("explorer-1", 0.10), ("explorer-2", 0.35),
                     ("prover", 0.20), ("judge", 0.0)],
    "swarm_sequential": [("step1", 0.10)],
    "swarm_tasktree": [("lead", 0.10), ("helper-1", 0.25), ("helper-2", 0.25)],
}

ROLE_PROMPT = {
    "writer": ("You are the writer. Answer the question directly using only facts "
               "stated in the on-topic claims. Avoid evaluative or meta framing "
               "that no claim states, cite claims with [c0001] markers, and do "
               "not list unrelated findings."),
    "generator": "You are the generator. Produce a complete first answer about the question's subject.",
    "tester": ("You are the tester. Prune anything the claims do not support and "
               "anything off the question's subject; then revise the answer."),
    "fixer": ("You are the fixer. Produce the final, tightly grounded answer; "
              "remove off-topic or unsupported material rather than aggregating it."),
    "main": "You are the main author. Answer directly from the on-topic claims.",
    "sidekick": "You are the sidekick. Review the draft and revise only where the claims demand it.",
    "draft-1": ("You are one independent committee member. Answer from the on-topic "
                "claims; state the question's subject before answering."),
    "draft-2": ("You are a second independent committee member. Answer from the "
                "on-topic claims with a different line of reasoning; do not "
                "copy the first draft."),
    "chair": ("You are the chair. Converge the branches into one answer: prune "
              "unrelated material, resolve disagreements against the claims, "
              "and keep unresolved tensions in uncertainties. Never merge "
              "unrelated outputs into a list."),
    "candidate-1": "You are candidate one. Produce a grounded answer.",
    "candidate-2": "You are candidate two. Produce an independently worded grounded answer.",
    "candidate-3": "You are candidate three. Produce an independently worded grounded answer.",
    "verifier": "You are the verifier. Choose/repair the most grounded answer.",
    "explorer-1": ("You are explorer one. Produce a grounded draft from the on-topic "
                   "claims and name the strongest evidence."),
    "explorer-2": ("You are explorer two. Produce an independent grounded draft from "
                   "the on-topic claims, exploring a different line of reasoning."),
    "prover": ("You are the prover. Combine the explorers' grounded findings into one "
               "supported answer; prune anything the claims do not support."),
    "judge": ("You are the judge. Accept only an answer whose every factual assertion "
              "is supported by the cited claims; repair or reject unsupported parts."),
    "step1": "You are the first chain step. Produce a grounded answer.",
    "lead": "You are the lead agent. Coordinate helpers through the shared task tree.",
    "helper-1": "You are a helper agent. Claim a ready leaf and land your result.",
    "helper-2": "You are a helper agent. Split a piece that is too large or land its result.",
}


def estimated_calls(mode: str) -> int:
    """Worst-case synthesis calls for a mode (the budget reserve uses this)."""
    return MODE_CALLS.get(str(mode or ""), 1)


def plan(mode: str) -> Dict[str, Any]:
    """The mode's synthesis plan, as the composer can describe it.

    The counts are the same table the runner uses; there is no second literal
    for the UI to drift away from.
    """
    mode = str(mode or "swarm_solo")
    roles = [role for role, _temperature in PANELS.get(mode, ())]
    return {
        "mode": mode,
        "calls": estimated_calls(mode),
        "roles": roles,
        "utility_role": utility_role(mode),
        "sequential": mode == "swarm_sequential",
    }


def utility_role(mode: str) -> str:
    return UTILITY_ROLE.get(str(mode or ""), "chair")


def judge_calls(mode: str) -> int:
    """Worst-case strict judge calls for a mode."""
    return stage_modes.calls_for("entailment_judge", mode)


def judge_second_opinion_calls(mode: str) -> int:
    """The extra lenient call a solo judge may make, if the config enables it."""
    return stage_modes.judge_second_opinion_calls(mode)


def plan_judge(mode: str) -> Dict[str, Any]:
    """The judge stage's plan, as the composer can describe it."""
    mode = str(mode or "swarm_solo")
    return {
        "mode": mode,
        "calls": judge_calls(mode),
        "second_opinion_calls": judge_second_opinion_calls(mode),
        "roles": ["judge-%d" % index for index in range(1, judge_calls(mode) + 1)],
        "merged": "unanimous-among-available",
    }


def utility_route(routes: Sequence[Mapping[str, Any]], mode: str
                  ) -> Optional[Mapping[str, Any]]:
    """The one route the mode uses for a utility call, or ``None``.

    No route is invented: a mode whose utility role is not on the resolved panel
    reports a named fallback instead of silently using the synthesis route.
    """
    wanted = utility_role(mode)
    for route in routes:
        if str(route.get("role") or "") == wanted:
            return route
    return None


def resolve_panel(config: Mapping[str, Any], mode: str
                  ) -> Tuple[List[Dict[str, Any]], str]:
    """Resolve one route per role from the selected mode plan and bindings.

    Returns ``(routes, diversity)`` where diversity is ``model``, ``provider``,
    ``harness`` or ``temperature_only``. No route is invented: if no harness
    in the mode plan has a usable binding, the whole panel is empty and the
    caller falls back to the existing extractive path.
    """
    roles = list(PANELS.get(str(mode or "swarm_solo"),
                            PANELS["swarm_solo"]))
    routes, diversity, _meta = routing.resolve_panel_routes(
        config, str(mode or "swarm_solo"), roles)
    return routes, diversity


def resolve_judge_routes(config: Mapping[str, Any], mode: str
                         ) -> Tuple[List[Dict[str, Any]], str]:
    """Resolve the judge stage's routes, independently of the panel size.

    A judge mode may be larger or smaller than the synthesis mode (for example,
    Solo synthesis with a Convergence judge). The routes come from the same
    provider records and the same diversity preference as a synthesis panel, so
    a second route is used when one exists and the reuse is recorded when it
    does not. No route is invented.
    """
    routes, diversity = resolve_panel(config, mode)
    if not routes:
        return [], "none"
    wanted = judge_calls(mode)
    out: List[Dict[str, Any]] = []
    for index in range(wanted):
        source = routes[index % len(routes)]
        out.append({
            "role": "judge-%d" % (index + 1),
            "harness": source.get("harness", ""),
            "record": source["record"],
            "provider_id": source["provider_id"],
            "model": source["model"],
            "temperature": 0.0,
            "reused": index >= len(routes),
        })
    return out, diversity


def _score(result: Mapping[str, Any]) -> Tuple[int, int, int]:
    sections = result.get("sections") or []
    entailed = int((result.get("entailment") or {}).get("entailed") or 0)
    accepted = int((result.get("validation") or {}).get("accepted") or 0)
    return (len(sections), entailed, accepted)


def _sum_usage(rows: Sequence[Mapping[str, Any]]) -> Dict[str, int]:
    out = {"input_tokens": 0, "output_tokens": 0}
    for row in rows:
        usage = row.get("usage") or {}
        for key in out:
            try:
                out[key] += int(usage.get(key) or 0)
            except (TypeError, ValueError):
                pass
    return out


def _ledger_rows(mode: str, judge_mode: str, candidates: Sequence[Mapping[str, Any]],
                 *, synthesis_source: str = "global",
                 judge_source: str = "global",
                 task_id: str = "") -> List[Dict[str, Any]]:
    """The stage ledger for one panel run: every synthesis and judge call.

    A row follows `adverge-call-ledger/1` and names the stage, its effective
    mode and source, the route that answered, the status, the measured usage and
    the latency. The ledger is built from the blocks the calls returned, not
    from a second plan, so a call that did not happen cannot appear as if it
    had. A judge block that ran two passes records both in `calls`; the cost of a
    judge block is unaccounted because the judge layer does not price it.
    """
    rows: List[Dict[str, Any]] = []
    for candidate in candidates:
        if (str(candidate.get("status") or "") == "skipped"
                and not candidate.get("provider_id")):
            # A stage that declined before reaching a provider spent no call.
            # Writing a row for it would inflate the ledger and the call count.
            continue
        rows.append(call_ledger.row(
            stage="synthesis",
            mode=mode,
            mode_source=synthesis_source,
            role=str(candidate.get("role") or ""),
            provider_id=str(candidate.get("provider_id") or ""),
            model=str(candidate.get("model") or ""),
            status=str(candidate.get("status") or ""),
            usage=candidate.get("usage") or {},
            latency_ms=candidate.get("duration_ms") or 0,
            calls=1,
            cost_block=candidate.get("cost"),
            task_id=task_id))
        rows[-1]["reason"] = str(candidate.get("reason") or "")
        block = candidate.get("entailment") or {}
        for judge in block.get("judge_panel") or []:
            if not isinstance(judge, Mapping):
                continue
            if int(judge.get("calls") or 0) <= 0:
                continue
            rows.append(call_ledger.row(
                stage="entailment_judge",
                mode=str(block.get("mode") or judge_mode),
                mode_source=judge_source,
                role=str(judge.get("role") or ""),
                provider_id=str(judge.get("provider_id") or ""),
                model=str(judge.get("model") or ""),
                status=str(judge.get("status") or ""),
                usage=judge.get("usage") or {},
                latency_ms=judge.get("duration_ms") or 0,
                calls=int(judge.get("calls") or 0),
                cost_block=judge.get("cost"),
                task_id=task_id))
            rows[-1]["candidate"] = str(candidate.get("role") or "")
            rows[-1]["reason"] = str(judge.get("reason") or "")
    return rows


def _persist(out: Dict[str, Any], task_dir, task_id: str) -> Dict[str, Any]:
    """Write the synthesis artifact, then the per-call ledger beside it.

    The artifact is the product: if the ledger write fails, the synthesis is
    still returned and the audit reports the missing instrument. The task id is
    read from the artifact when the caller did not pass one, so a ledger row can
    always be joined back to the run.
    """
    result = synthesize.write_result(out, task_dir)
    rows = out.get("stage_ledger") or []
    ident = task_id or str(Path(task_dir).name if task_dir is not None else "")
    if task_dir is not None and rows:
        call_ledger.write(task_dir, rows, task_id=ident)
    return result


def _judge_fields(out: Dict[str, Any], judge_mode: str, utility: bool,
                  routes: Sequence[Mapping[str, Any]], reason: str,
                  diversity: str = "") -> None:
    block = out.get("entailment") or {}
    out["judge_mode"] = judge_mode if utility else "swarm_solo"
    out["judge_diversity"] = str(
        diversity or block.get("judge_diversity") or "none")
    out["judge_calls_planned"] = len(routes) if utility else int(
        block.get("judge_calls_planned") or 1)
    out["judge_calls_made"] = int(block.get("judge_calls_made") or 0)
    out["judge_panel"] = list(block.get("judge_panel") or [])
    out["judge_status"] = str(block.get("panel_status") or block.get("status") or "skipped")
    if reason:
        out["utility_reason"] = reason


def _prior_sections(prior_synthesis: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    if not isinstance(prior_synthesis, Mapping):
        return []
    sections = prior_synthesis.get("sections")
    if not isinstance(sections, list):
        return []
    return [dict(section) for section in sections if isinstance(section, Mapping)]


def run_panel(question: str, records: Sequence[Mapping[str, Any]],
              config: Mapping[str, Any], *, mode: str = "swarm_solo",
              task_dir=None, client=None, utility: bool = False,
              judge_mode: Optional[str] = None,
              mode_source: str = "global",
              judge_source: str = "global",
              task_id: str = "",
              prior_synthesis: Optional[Mapping[str, Any]] = None,
              repair_tickets: Optional[Sequence[Mapping[str, Any]]] = None
              ) -> Dict[str, Any]:
    """Run the selected synthesis panel and return the final synthesis block.

    The return shape is the existing `synthesis.json` block plus a `panel` list,
    a `selected` index, the judge stage fields and a `stage_ledger`. Every
    candidate still passes `validate` and the judge stage; a panel can never
    publish an ungrounded paragraph. A multi-judge stage is merged
    conservatively: available judges must agree, and a disagreement is an
    abstention, never prose.

    ``prior_synthesis`` + ``repair_tickets`` re-enter the synthesis stage with
    the previous grounded draft and the structured gate findings (problem,
    clause, evidence, suggested solution) instead of drafting from scratch.
    """
    started = time.monotonic()
    cfg = ((config.get("retrieval") or {}).get("synthesis") or {})
    mode = str(mode or "swarm_solo")
    judge_mode = str(judge_mode or (mode if utility else "swarm_solo"))
    judge_routes: List[Dict[str, Any]] = []
    judge_diversity = "none"
    utility_reason = ""
    if utility:
        judge_routes, judge_diversity = resolve_judge_routes(config, judge_mode)
        if not judge_routes:
            utility_reason = "utility_route_unavailable"
    utility_state = ("mode_role" if judge_routes else
                     ("unavailable" if utility else "normal"))
    judge_kwargs = {
        "entailment_mode": judge_mode if utility else "swarm_solo",
        "entailment_routes": judge_routes or None,
    }

    # Solo is the historical one-call path. Keeping it on the exact old call
    # also preserves the test seam used by the budget tests and by deployments
    # that have no provider records.
    if mode == "swarm_solo":
        kwargs = {"task_dir": task_dir, **judge_kwargs}
        prior_sections = _prior_sections(prior_synthesis)
        if prior_sections:
            claims = synthesize._claims(records, question)
            kwargs.update({
                "prompt_override": synthesize.build_revision_prompt(
                    question, claims, prior_sections, "fixer",
                    findings=repair_tickets),
                "role": "fixer",
            })
        kwargs["system"] = synthesize.SYSTEM + "\n\n" + ROLE_PROMPT["writer"]
        out = synthesize.run(question, records, config, **kwargs)
        out["mode"] = "swarm_solo"
        out["panel"] = []
        out["diversity"] = "temperature_only"
        out["selected"] = 0 if out.get("sections") else None
        out["drafts"] = 1
        out["utility"] = bool(utility)
        out["utility_route"] = utility_state
        if prior_sections:
            out["repair"] = {
                "stage": "synthesis", "mode": "stage_reentry",
                "tickets": len(list(repair_tickets or [])),
                "prior_status": str((prior_synthesis or {}).get("status") or ""),
            }
        _judge_fields(out, judge_mode, utility, judge_routes, utility_reason, judge_diversity)
        out["stage_ledger"] = _ledger_rows(
            mode, judge_mode, [out], synthesis_source=mode_source,
            judge_source=judge_source, task_id=task_id)
        out["calls_made"] = sum(int(row.get("calls") or 0)
                                for row in out["stage_ledger"])
        return _persist(out, task_dir, task_id)

    routes, diversity = resolve_panel(config, mode)
    if not routes:
        # Preserve the existing fallback contract; do not invent a route. Keep
        # the historical seam: callers that monkeypatch
        # `synthesize.run(question, records, config, task_dir=None)` must keep
        # working when no panel route is configured.
        out = synthesize.run(question, records, config, task_dir=None)
        out["mode"] = mode
        out["panel"] = []
        out["diversity"] = "none"
        out["selected"] = None
        out["utility"] = bool(utility)
        out["utility_route"] = utility_state
        _judge_fields(out, judge_mode, utility, judge_routes, utility_reason, judge_diversity)
        out["calls_made"] = 0 if out.get("status") == "skipped" else 1
        out["stage_ledger"] = _ledger_rows(
            mode, judge_mode, [out], synthesis_source=mode_source,
            judge_source=judge_source, task_id=task_id)
        return _persist(out, task_dir, task_id)

    # The claims passed to every panel member must be the same on-topic set the
    # report will publish. Dropping the question here let the synthesis prompt
    # include off-topic sources (cosmic-ray papers for an anime matchup) even
    # when the report's own claim gate excluded them.
    claims = synthesize._claims(records, question)
    prompt = synthesize.build_prompt(question, claims)
    candidates: List[Dict[str, Any]] = []
    prior_sections: List[Dict[str, Any]] = []
    repair_sections = _prior_sections(prior_synthesis)
    if repair_sections:
        prior_sections = repair_sections

    def call(route: Mapping[str, Any], prompt_override: Optional[str] = None,
             role: Optional[str] = None) -> Dict[str, Any]:
        role = str(role or route.get("role") or "")
        system = synthesize.SYSTEM + "\n\n" + ROLE_PROMPT.get(role, "")
        result = synthesize.run(
            question, records, config,
            task_dir=None,
            client=client or synthesize.chat.complete,
             route=(route["record"], route["provider_id"], route["model"]),
             prompt_override=prompt_override or prompt,
             system=system,
             temperature=float(route.get("temperature", 0.1)),
             mode=mode, role=role, write=False,
             harness=str(route.get("harness") or ""),
             **judge_kwargs)
        candidates.append(result)
        return result

    # 1. Draft(s). Stage re-entry first: a quality-gate repair starts from the
    # previous grounded draft and revises it with the routed tickets; it does
    # not generate fresh independent drafts. Otherwise convergence runs two
    # independent drafts and lets the chair reconcile them; relay/sidekick
    # reuse the last good draft for a revision; verifier keeps independent
    # candidates.
    def _repair_prompt(route: Mapping[str, Any]) -> str:
        return synthesize.build_revision_prompt(
            question, claims, prior_sections,
            str(route.get("role") or "fixer"), findings=repair_tickets)

    if prior_sections:
        draft = call(routes[0], _repair_prompt(routes[0]))
        for route in routes[1:]:
            draft = call(route, _repair_prompt(route) if draft.get("sections") else prompt)
        selected = max(candidates, key=_score)
    elif mode == "swarm_convergence" and len(routes) >= 3:
        first = call(routes[0])
        second = call(routes[1])
        branch_sections = [first.get("sections") or [],
                           second.get("sections") or []]
        reconcile_prompt = synthesize.build_reconciliation_prompt(
            question, claims, branch_sections,
            routes[2].get("role", "chair"))
        draft = call(routes[2], reconcile_prompt)
        for route in routes[3:]:
            if draft.get("sections"):
                revision_prompt = synthesize.build_revision_prompt(
                    question, claims, draft.get("sections") or [],
                    route.get("role", ""))
            else:
                revision_prompt = prompt
            draft = call(route, revision_prompt)
        selected = max(candidates, key=_score)
    elif mode == "swarm_verifier" and len(routes) >= 4:
        # Three independent candidates, then a separate verifier call that
        # selects or repairs among them. The verifier is a real model call,
        # not a label on the highest-scoring candidate.
        for route in routes[:3]:
            call(route)
        candidates_sections = [row.get("sections") or []
                               for row in candidates[:3]]
        verifier_prompt = synthesize.build_reconciliation_prompt(
            question, claims, candidates_sections,
            routes[3].get("role", "verifier"))
        verified = call(routes[3], verifier_prompt)
        selected = verified if verified.get("sections") else max(
            candidates[:3], key=_score)
        draft = verified
    elif mode == "swarm_phased" and len(routes) >= 4:
        # Explore (two independent explorers), prove (combine grounded drafts),
        # judge (accept or repair against the claims). The judge call is part
        # of the workflow, not a post-hoc label.
        first = call(routes[0])
        second = call(routes[1])
        branch_sections = [first.get("sections") or [],
                           second.get("sections") or []]
        prove_prompt = synthesize.build_reconciliation_prompt(
            question, claims, branch_sections,
            routes[2].get("role", "prover"))
        proof = call(routes[2], prove_prompt)
        if proof.get("sections"):
            judge_prompt = synthesize.build_revision_prompt(
                question, claims, proof.get("sections") or [],
                routes[3].get("role", "judge"))
        else:
            judge_prompt = prompt
        judged = call(routes[3], judge_prompt)
        selected = (judged if judged.get("sections") else
                    (proof if proof.get("sections") else
                     max(candidates[:3], key=_score)))
        draft = judged
    elif mode in ("swarm_relay", "swarm_sidekick", "swarm_convergence"):
        first = call(routes[0])
        draft = first
        revisions = routes[1:]
        for route in revisions:
            if draft.get("sections"):
                prior_sections = draft.get("sections") or []
                revision_prompt = synthesize.build_revision_prompt(
                    question, claims, prior_sections, route.get("role", ""))
            else:
                revision_prompt = prompt
            draft = call(route, revision_prompt)
        selected = max(candidates, key=_score)
    else:
        for route in routes:
            call(route)
        selected = max(candidates, key=_score)

    # 2. Preserve all candidate provenance, then publish the best grounded one.
    usage = _sum_usage(candidates)
    panel = [{"role": row.get("role"), "harness": row.get("harness", ""),
              "provider_id": row.get("provider_id"),
              "model": row.get("model"), "status": row.get("status"),
              "reason": row.get("reason"), "sections": len(row.get("sections") or []),
              "entailed": (row.get("entailment") or {}).get("entailed", 0),
              "accepted": (row.get("validation") or {}).get("accepted", 0),
              "judge_status": (row.get("entailment") or {}).get("panel_status")}
             for row in candidates]
    out = dict(selected)
    out["schema_version"] = synthesize.SCHEMA_VERSION
    out["mode"] = mode
    out["panel"] = panel
    out["diversity"] = diversity
    out["selected"] = candidates.index(selected)
    out["drafts"] = len(candidates)
    out["convergence"] = {
        "mode": mode,
        "drafts": len(candidates),
        "selected": candidates.index(selected),
        "policy": ("two-independent-drafts-then-chair-prune"
                   if mode == "swarm_convergence" and len(candidates) >= 3
                   else ("three-candidates-then-verifier"
                         if mode == "swarm_verifier" and len(candidates) >= 4
                         else ("explore-prove-judge"
                               if mode == "swarm_phased" and len(candidates) >= 4
                               else "panel-selection"))),
        "claims_considered": len(claims),
    }
    if prior_sections:
        out["repair"] = {
            "stage": "synthesis", "mode": "stage_reentry",
            "tickets": len(list(repair_tickets or [])),
            "prior_status": str((prior_synthesis or {}).get("status") or ""),
        }
    out["utility"] = bool(utility)
    out["utility_route"] = utility_state
    _judge_fields(out, judge_mode, utility, judge_routes, utility_reason, judge_diversity)
    out["usage"] = usage
    out["cost"] = synthesize._cost_block(usage, cfg)
    out["duration_ms"] = int((time.monotonic() - started) * 1000)
    out["attempts"] = [{"role": row.get("role"), "status": row.get("status"),
                        "reason": row.get("reason")} for row in candidates]
    out["stage_ledger"] = _ledger_rows(
        mode, judge_mode, candidates, synthesis_source=mode_source,
        judge_source=judge_source, task_id=task_id)
    out["calls_made"] = sum(int(row.get("calls") or 0)
                            for row in out["stage_ledger"])
    if not (out.get("sections") or []):
        out["status"] = "fallback"
        out["method"] = "extractive"
        out["reason"] = "panel_no_grounded_candidate"
    else:
        out["status"] = "ok"
        out["method"] = "synthesis_panel"
        out["reason"] = ""
    return _persist(out, task_dir, task_id)
