#!/usr/bin/env python3
"""The `agents.yaml` surface for the stdlib GUI router (PART 327 §327.2).

The Settings page could print "Agent: not declared" for all ten harnesses and
had nothing to offer next to it. `agents.example.yaml` existed, and the only way
to use it was a shell command the page did not show. These two routes are the
next step:

  * `GET /api/v3/agents/status` — every declared entry with its availability and
    the reason, the file the registry loaded, and the template's path. A
    malformed file is a sentence in `error`, not a 500.
  * `POST /api/v3/agents/init` — copy the template to `agents.yaml` when the file
    does not exist. Exclusive create, byte-identical, receipt in the shared
    ledger. An existing file is refused with the reason, never rewritten.

Neither route reads a key value, and neither returns an agent's command: the
entry carries the *name* of the variable that holds it.
"""

from __future__ import annotations

from adverge.config import agents_file
from adverge.config.write import ConfigError

STATUS_FOR_CODE = {
    "already_exists": 409,
    "template_missing": 409,
    "config_write_failed": 500,
}


def _ok(payload: dict) -> tuple[int, dict]:
    return 200, {"status": 200, "payload": payload}


def _refusal(exc: ConfigError) -> tuple[int, dict]:
    code = STATUS_FOR_CODE.get(exc.code, 400)
    return code, {"status": code, "error": exc.code,
                  "fields": exc.fields or {"agents": exc.detail or exc.code}}


def h_agents_status(_body):
    return _ok(agents_file.status())


def h_agents_init(_body):
    try:
        return _ok(agents_file.init())
    except ConfigError as exc:
        return _refusal(exc)


ROUTES_EXTENSION = {
    "agents/status": {"method": "GET", "path": "/api/v3/agents/status",
                      "handler": h_agents_status},
    "agents/init": {"method": "POST", "path": "/api/v3/agents/init",
                    "handler": h_agents_init},
}
