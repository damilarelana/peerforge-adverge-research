"""CLI entry for ``adverge_tui``.

    python3 -m adverge_tui --service http://127.0.0.1:8593
    python3 -m adverge_tui --once --fixture convergence --width 80 --height 24
    python3 -m adverge_tui --once --fixture sequential --width 120 --height 40
"""
from __future__ import annotations

import argparse
import os
import sys
from typing import List, Optional

from adverge_tui import __version__, fixtures, policy, snapshot
from adverge_tui.views import screens
from adverge_tui.widgets import render

MIN_WIDTH = 80
MIN_HEIGHT = 24


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="adverge-tui",
        description="PeerForge Adverge Research terminal dashboard (stdlib client "
                    "over the existing local /api/v3 service).")
    parser.add_argument("--service", default=os.environ.get("PEERFORGE_URL")
                        or policy.DEFAULT_SERVICE,
                        help="loopback service base URL (default %s)" % policy.DEFAULT_SERVICE)
    parser.add_argument("--attach-run", default=None, metavar="TASK_ID",
                        help="attach to a specific run/task id")
    parser.add_argument("--once", action="store_true",
                        help="render one plain-text snapshot and exit (no threads, no ANSI)")
    parser.add_argument("--width", type=int, default=None,
                        help="snapshot width in cells (minimum supported 80)")
    parser.add_argument("--height", type=int, default=None,
                        help="snapshot height in lines (minimum supported 24)")
    parser.add_argument("--interval", type=float, default=None,
                        help="override polling interval floor in seconds")
    parser.add_argument("--mock", action="store_true",
                        help="deterministic fixture replay (reads only; writes refuse)")
    parser.add_argument("--fixture", choices=list(fixtures.FIXTURE_NAMES), default=None,
                        help="named deterministic fixture (implies read-only replay)")
    parser.add_argument("--no-color", action="store_true",
                        help="disable color (status words/brackets remain)")
    parser.add_argument("--fullscreen", action="store_true",
                        help="focus-only full-width layout (interactive z toggles it)")
    parser.add_argument("--attention", action="store_true",
                        help="opt-in terminal bell/OSC attention cues on run transitions")
    parser.add_argument("--session-dir", default=None, metavar="DIR",
                        help="override the TUI session journal directory (default under user state)")
    parser.add_argument("--strategy-task-dir", default=None, metavar="DIR",
                        help="show the read-only Strategy/Publication Co-Lead panel for this task")
    parser.add_argument("--strategy-task-id", default=None, metavar="ID",
                        help="show the read-only Strategy/Publication Co-Lead panel for this task id")
    parser.add_argument("--strategy-json", action="store_true",
                        help="emit the Strategy Lead panel snapshot as JSON")
    parser.add_argument("--destination", default="research",
                        choices=["1", "2", "3", "4", "5", "6"] + list(screens.DESTINATION_NAMES),
                        help="starting destination (default research)")
    parser.add_argument("--version", action="version", version="adverge-tui %s" % __version__)
    return parser


def _resolve_destination(value: str) -> str:
    if value in screens.KEY_TO_DESTINATION:
        return screens.KEY_TO_DESTINATION[value]
    return value if value in screens.DESTINATION_NAMES else "research"


def run_once(args: argparse.Namespace, service: str, destination: str) -> int:
    width = int(args.width) if args.width is not None else 120
    height = int(args.height) if args.height is not None else 40
    if width < 1 or height < 1:
        print("adverge-tui: --width and --height must be positive", file=sys.stderr)
        return 2
    if width < MIN_WIDTH or height < MIN_HEIGHT:
        print("adverge-tui: warning: %dx%d is below %dx%d; clipping honestly"
              % (width, height, MIN_WIDTH, MIN_HEIGHT), file=sys.stderr)
    fixture = args.fixture or ("convergence" if args.mock else None)
    try:
        if fixture:
            from adverge_tui import snapshot as snap
            payloads = fixtures.build_fixture(fixture)
            payloads["service"] = service
        else:
            from adverge_tui import snapshot as snap
            payloads = snap.build_payloads(service, None, destination,
                                           args.attach_run)
    except policy.PolicyError as exc:
        print("adverge-tui: %s" % exc, file=sys.stderr)
        return 2
    text = snapshot.render_once(payloads, destination=destination,
                                attach_run=args.attach_run,
                                width=width, height=height,
                                fullscreen=bool(getattr(args, "fullscreen", False)))
    sys.stdout.write(text + "\n")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.strategy_task_dir or args.strategy_task_id:
        from adverge_tui import strategy_panel
        status_args: List[str] = []
        if args.strategy_task_dir:
            status_args.extend(["--task-dir", str(args.strategy_task_dir)])
        if args.strategy_task_id:
            status_args.extend(["--task-id", str(args.strategy_task_id)])
        if args.strategy_json:
            status_args.append("--json")
        elif not args.once:
            status_args.append("--tui")
        return int(strategy_panel.main(status_args))
    try:
        service = policy.validate_service_url(args.service)
    except policy.PolicyError as exc:
        print("adverge-tui: %s" % exc, file=sys.stderr)
        return 2
    args.service = service
    destination = _resolve_destination(args.destination)
    args.destination = destination
    if args.fixture is not None:
        args.mock = True
    if args.interval is not None and args.interval <= 0:
        print("adverge-tui: --interval must be positive", file=sys.stderr)
        return 2
    if args.once:
        return run_once(args, service, destination)
    from adverge_tui import app
    return app.run_interactive(args)


if __name__ == "__main__":
    raise SystemExit(main())
