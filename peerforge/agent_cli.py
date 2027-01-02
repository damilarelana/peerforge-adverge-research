#!/usr/bin/env python3
"""`peerforge agent …` — the CLI face of the matrix and membership routes.

PART 318 §318.5. Before this module the routes existed and nothing on the command
line could reach them, which made "the routes are the single writer" true only for
the GUI. Every subcommand here is a thin client: it builds one request body, calls
the same router the GUI calls, and prints the payload. No rule lives in this file.

Exit codes: `0` on a 2xx, `1` on any refusal, `2` on a usage error (argparse).
`--json` prints the payload as JSON; without it, a short human line per command.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

ROUTES = {
    "matrix": "/api/v3/agents/matrix",
    "health": "/api/v3/agents/health/axes",
    "assign": "/api/v3/agents/matrix/assign",
    "unassign": "/api/v3/agents/matrix/unassign",
    "enable": "/api/v3/agents/matrix/enable",
    "add": "/api/v3/agents/matrix/add",
    "remove": "/api/v3/agents/matrix/remove",
    "workflow": "/api/v3/workflows/members",
    "state": "/api/v3/membership/state",
    "withdraw": "/api/v3/membership/withdraw",
    "restore": "/api/v3/membership/restore",
    "withdrawals": "/api/v3/membership/withdrawals",
    "withdrawals_add": "/api/v3/membership/withdrawals/add",
    "withdrawals_clear": "/api/v3/membership/withdrawals/clear",
    "decision": "/api/v3/membership/decision",
    "hold": "/api/v3/membership/hold",
}


def _dispatch(body: Optional[Dict[str, Any]], key: str) -> tuple:
    """Call the real router. Imported lazily so `--help` never boots the backend."""
    from gui.backend import main as backend

    return backend.dispatch("POST", ROUTES[key], body or {})


def _emit(status: int, payload: Any, as_json: bool, human: str) -> int:
    if as_json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print(human if status < 400 else "error: %s" % json.dumps(payload))
    return 0 if 200 <= status < 300 else 1


def cmd_agent(args) -> int:
    action = getattr(args, "agent_command", "")
    as_json = bool(getattr(args, "json", False))

    if action == "matrix":
        status, body = _dispatch({"workflow": args.workflow,
                                  "task_id": args.task}, "matrix")
        snapshot = (body or {}).get("payload") or {}
        summary = snapshot.get("summary") or {}
        human = "%s matrix · revision %s · %s configured · %s ready" % (
            snapshot.get("mode"), snapshot.get("revision"),
            summary.get("configured"), summary.get("eligible"))
        return _emit(status, body, as_json, human)

    if action == "health":
        status, body = _dispatch({"workflow": args.workflow, "mode": args.mode}, "health")
        health = ((body or {}).get("payload") or {}).get("health") or {}
        human = "health %s · %s (%s/%s alive)" % (
            health.get("score"), health.get("state"),
            (health.get("counts") or {}).get("alive"),
            (health.get("counts") or {}).get("configured"))
        return _emit(status, body, as_json, human)

    if action in ("assign", "unassign", "enable", "disable", "add", "remove"):
        body: Dict[str, Any] = {"harness": args.harness}
        if action == "assign":
            body["llm"] = args.llm or ""
            key = "assign"
        elif action == "add":
            if args.llm:
                body["llm"] = args.llm
            key = "add"
        elif action in ("enable", "disable"):
            body["enabled"] = action == "enable"
            key = "enable"
        else:
            key = action
        status, payload = _dispatch(body, key)
        cell = ((payload or {}).get("payload") or {}).get("cell") or {}
        human = "%s → %s" % (args.harness,
                             "removed" if key == "remove" else
                             (cell.get("llm") or "unassigned"))
        return _emit(status, payload, as_json, human)

    if action == "workflow":
        status, payload = _dispatch({"workflow": args.workflow_id,
                                     "harness": args.harness,
                                     "action": args.action}, "workflow")
        member = (payload or {}).get("payload") or {}
        human = "%s in %s → %s" % (args.harness, args.workflow_id,
                                   member.get("state", "?"))
        return _emit(status, payload, as_json, human)

    if action == "status":
        status, payload = _dispatch({"task_id": args.task}, "state")
        summary = ((payload or {}).get("payload") or {}).get("summary") or {}
        human = "task %s · frozen %s · %s" % (args.task, summary.get("frozen"),
                                              summary.get("by_state"))
        return _emit(status, payload, as_json, human)

    if action == "withdraw":
        status, payload = _dispatch({"task_id": args.task, "harness": args.harness,
                                     "mode": args.mode, "scope": args.scope,
                                     "reason": args.reason}, "withdraw")
        member = (payload or {}).get("payload") or {}
        human = "%s → %s (%s)" % (args.harness, member.get("state"), args.scope)
        return _emit(status, payload, as_json, human)

    if action == "withdraw-global":
        status, payload = _dispatch({"harness": args.harness, "reason": args.reason},
                                    "withdrawals_add")
        human = "%s withdrawn durably" % args.harness
        return _emit(status, payload, as_json, human)

    if action == "restore":
        status, payload = _dispatch({"task_id": args.task, "harness": args.harness},
                                    "restore")
        member = (payload or {}).get("payload") or {}
        human = "%s → %s" % (args.harness, member.get("state", "?"))
        return _emit(status, payload, as_json, human)

    if action == "withdrawals":
        status, payload = _dispatch({}, "withdrawals")
        rows = ((payload or {}).get("payload") or {}).get("withdrawals") or {}
        human = "%d durable withdrawal(s): %s" % (len(rows), ", ".join(sorted(rows)) or "—")
        return _emit(status, payload, as_json, human)

    if action == "decision":
        status, payload = _dispatch({"task_id": args.task, "action": args.choice},
                                    "decision")
        human = "%s → %s" % (args.task, args.choice)
        return _emit(status, payload, as_json, human)

    if action == "hold":
        status, payload = _dispatch({"task_id": args.task}, "hold")
        held = ((payload or {}).get("payload") or {}).get("hold")
        human = ("held: %s" % held.get("detail")) if held else "not held"
        return _emit(status, payload, as_json, human)

    print("unknown agent action: %s" % action)
    return 2


def add_agent_parser(sub) -> None:
    """Register the `agent` family on the parent subparser table."""
    p = sub.add_parser("agent", help="Activation matrix, membership and decisions "
                                     "(PART 318)")
    p.add_argument("--json", action="store_true", help="print the full payload")
    agent = p.add_subparsers(dest="agent_command", required=True)

    q = agent.add_parser("matrix", help="Every approved harness, with its layer and reason")
    q.add_argument("--workflow", default="default")
    q.add_argument("--task", default="")
    q.set_defaults(func=cmd_agent)

    q = agent.add_parser("health", help="Composite health and per-axis detail")
    q.add_argument("--workflow", default="default")
    q.add_argument("--mode", default="swarm_convergence")
    q.set_defaults(func=cmd_agent)

    for name, help_text in (
            ("assign", "Bind a harness to one LLM record"),
            ("unassign", "Clear the binding: the harness is then unused"),
            ("enable", "Switch a cell on (binding kept)"),
            ("disable", "Switch a cell off (binding kept)"),
            ("add", "Re-admit an approved harness"),
            ("remove", "Delete the cell from the matrix")):
        q = agent.add_parser(name, help=help_text)
        q.add_argument("harness")
        if name in ("assign", "add"):
            q.add_argument("--llm", default="")
        q.set_defaults(func=cmd_agent)

    q = agent.add_parser("workflow", help="Add, drain or activate a cell in a workflow")
    q.add_argument("workflow_id")
    q.add_argument("harness")
    q.add_argument("action", choices=["add", "remove", "remove_now", "activate"])
    q.set_defaults(func=cmd_agent)

    q = agent.add_parser("status", help="Membership state for a task")
    q.add_argument("task")
    q.set_defaults(func=cmd_agent)

    q = agent.add_parser("withdraw", help="Remove a cell from one run")
    q.add_argument("task")
    q.add_argument("harness")
    q.add_argument("--mode", default="drain", choices=["drain", "now"])
    q.add_argument("--scope", default="run", choices=["run", "global"])
    q.add_argument("--reason", default="operator_request")
    q.set_defaults(func=cmd_agent)

    q = agent.add_parser("withdraw-global", help="Stop using a harness in every run")
    q.add_argument("harness")
    q.add_argument("--reason", default="operator_request")
    q.set_defaults(func=cmd_agent)

    q = agent.add_parser("restore", help="Clear a withdrawal for a task")
    q.add_argument("task")
    q.add_argument("harness")
    q.set_defaults(func=cmd_agent)

    q = agent.add_parser("withdrawals", help="Durable withdrawals")
    q.set_defaults(func=cmd_agent)

    q = agent.add_parser("decision", help="Continue, pause or abort a held run")
    q.add_argument("task")
    q.add_argument("choice", choices=["continue", "pause", "abort"])
    q.set_defaults(func=cmd_agent)

    q = agent.add_parser("hold", help="Why a run is holding")
    q.add_argument("task")
    q.set_defaults(func=cmd_agent)
