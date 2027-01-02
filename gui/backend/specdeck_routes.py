#!/usr/bin/env python3
"""SpecDeck status route: discovery only, never starts an analysis or model.

The optional system SpecDeck service is a stdio MCP tool used by the harness.
This route exposes the same install/runtime facts the CLI reports so the
Connections page can name the MCP command, user state paths and readiness; it
does not spawn the MCP server, read experimental data or return credential data.
"""
from __future__ import annotations

from typing import Any, Dict, Tuple

from adverge import specdeck


def _ok(payload: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    return 200, {"status": 200, "payload": payload}


def h_status(_body: Any):
    try:
        return _ok(specdeck.status())
    except Exception as exc:  # noqa: BLE001 - a status read must render a refusal
        return _ok({
            "schema": specdeck.SCHEMA,
            "installed": False,
            "available": False,
            "ready": False,
            "missing": ["SpecDeck install"],
            "reason": "the SpecDeck status probe failed: %s" % exc,
            "operator_path": specdeck.DOC,
            "mcp_command": [],
            "mcp_config": {},
            "skills": [],
        })


ROUTES_EXTENSION = {
    "specdeck/status": {
        "method": "GET",
        "path": "/api/v3/specdeck/status",
        "handler": h_status,
    },
}
