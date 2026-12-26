# The Research Loop — Operator's Command List

Every command in this file exists in `peerforge/cli.py`'s `research` group, and
every command in that group exists in this file (CHK-1218). The retired research
commands (tuning, pattern, routing, graph, swarm, chart, local, compact, expand,
search, audit, discovery, agents, session-export, migrate-memory,
info, schema, capabilities, rsi-run, release-gate, benchmark-adversarial,
report, query) live in the GUI Settings panel and the REST API;
`peerforge research doctor --verbose` prints the per-command mapping.

## Run a task

The research loop also runs an additive paper-guided exploration path at the
assessment boundary (`paper_guidance.enabled`, default `true`). It builds a
small research dependency graph from the ranked retrieved papers, derives
focused decision tasks with evidence-backed rubrics, scores candidate next
steps, writes `paper_guidance.json`, and adds an unverified-exploration section
to the report. It does not change retrieval results, claim support, synthesis
selection, or the eight-stage pipeline status vocabulary; set
`paper_guidance.enabled` to `false` to turn the extra path off.

    peerforge research run "Implement a rate limiter" --mode swarm_convergence

The task is written as `tasks/<task_id>/task.md` with a
`research_request.json` receipt and the loop then runs in this process, so the
command's answer is the run's own phase, rounds, sources and refutation. An
explicit `run` always executes: `retrieval.enabled` gates the capability, while
`is_research_shaped(task)` is a heuristic for *automatic* invocation from a
coding task and is deliberately bypassed here (`force=True`), because a keyword
check cannot be allowed to refuse a request its operator made by hand.

## Run a chained handoff (swarm_sequential)

    peerforge research run --mode swarm_sequential \
        --sequence hermes,omp,prime-agent --file task.md

The ordered list is the chain; `--sequence` accepts commas, spaces or both and
must follow the task/`--file`. Each step runs in its own worktree of this
repository on branch `seq/<task_id>`, the runner commits between passes, and the
operator branch never moves. Unlike the deep-research loop, this mode enters the
AC engine through `pipeline.entry.run_pipeline`; the run then owns the chain and
the records under `tasks/<task_id>/seq/`. Apply the promoted step afterwards:

    peerforge research apply <task_id> [--delete-branch]

Operator detail: [`swarm_sequential.md`](swarm_sequential.md).

## Check a task

    peerforge research status <task_id>

The response is the session object: `phase`, `session`, `round`, `records`,
`budget_used_usd`, `refutation`, `convergence_blocked`, `magero_phase`, and
`blind_spot_warning`. With no research session, the honest answer is
`{"phase": "absent", "session": null}`.

## Stop a task

    peerforge research stop <task_id>

## List recent tasks

    peerforge research list --limit 20

## Open the dashboard

    peerforge research gui

The Research panel in the left rail reads the latest session. It has five run
states and three compounding readings (Observatory, Blind-Spot, Magero); the
full detail lives on those panels' own rail entries.

## Check system health

    peerforge research doctor
    peerforge research doctor --invariants
    peerforge research doctor --verbose
    peerforge research doctor --thresholds
    peerforge research doctor --probes

`--probes` asks every active adapter one cheap question and prints its verdict
and round-trip time. It is the first command to run on a new host: a provider
that has drifted answers here, in one request, instead of mid-run.

## Show the version

    peerforge research version
