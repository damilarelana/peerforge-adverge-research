"""One-shot (``--once``) plain-text rendering.

No threads, no SSE reader, no ANSI escape sequences. Deterministic for a
fixture and honest for an unreachable service (disconnected/unknown snapshot
with exit code 0).
"""
from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

from adverge_tui import fixtures, policy
from adverge_tui.client import http as http_mod
from adverge_tui.client import runtime as runtime_mod
from adverge_tui.state import model
from adverge_tui.views import screens
from adverge_tui.widgets import render


def build_payloads(service: str, fixture: Optional[str], destination: str,
                   attach_run: Optional[str] = None,
                   facade: Optional[runtime_mod.ServiceFacade] = None,
                   client: Optional[http_mod.HttpClient] = None) -> Dict[str, Any]:
    if fixture:
        return fixtures.build_fixture(fixture)
    if facade is None:
        client = client or http_mod.HttpClient(service)
        facade = runtime_mod.ServiceFacade(client=client, service=client.service)
    return facade.read_payloads(destination, include_extra=True, task_id=attach_run)


def build_screen(payloads: Mapping[str, Any], destination: str,
                 attach_run: Optional[str] = None,
                 inspector_toggle: bool = False,
                 fullscreen: bool = False) -> Dict[str, Any]:
    if payloads.get("disconnected"):
        service = str(payloads.get("service") or policy.DEFAULT_SERVICE)
        screen = screens.disconnected_screen(service)
        if destination != "research":
            # Keep the active rail destination while naming the unreachable service.
            screen["rail"] = screens._rail(destination)
            screen["destination"] = destination
        if fullscreen:
            screen["fullscreen"] = True
        return screen
    run_view = model.build_run_view(payloads, attach_run)
    suggestion = model.build_suggestion(payloads, run_view)
    screen = screens.build_screen(destination, payloads, run_view,
                                  suggestion=suggestion)
    if fullscreen:
        screen["fullscreen"] = True
    return screen


def render_once(payloads: Mapping[str, Any], destination: str = "research",
                attach_run: Optional[str] = None, width: int = 120,
                height: int = 40, inspector_toggle: bool = False,
                fullscreen: bool = False) -> str:
    screen = build_screen(payloads, destination, attach_run, inspector_toggle,
                          fullscreen=fullscreen)
    return render.screen_text(screen, width, height, inspector_toggle=inspector_toggle)
