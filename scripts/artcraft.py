#!/usr/bin/env python3
"""ArtCraft deterministic tools — list, probe, invoke and MCP-call.

The suite is installed locally (PhotoCraft, FilmCraft, VectorCraft, DesignCraft,
PdfCraft, WordCraft, DeckCraft, …). This command is the agent-facing surface:
it never downloads, never opens a GUI, and confines paths to the roots given on
the command line. ``call`` uses the application's stdio MCP bridge with a
one-call process, so a tool that has no dedicated CLI verb is still reachable.

    python3 scripts/artcraft.py list
    python3 scripts/artcraft.py info docs/user-guide/user-guide.pdf --read-root .
    python3 scripts/artcraft.py check docs/user-guide/user-guide.pdf --read-root .
    python3 scripts/artcraft.py tools pdfcraft
    python3 scripts/artcraft.py call pdfcraft doc_open '{"path":"docs/user-guide/user-guide.pdf"}' \\
        --read-root .
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge import artcraft  # noqa: E402


def _roots(args):
    read = [Path(item) for item in (args.read_root or [str(Path.cwd())])]
    write = [Path(item) for item in (getattr(args, "write_root", None) or read)]
    return read, write


def _emit(payload) -> int:
    print(json.dumps(payload, indent=2, sort_keys=True, default=str))
    return 0 if payload.get("ok", True) else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="the measured application catalog")
    sub.add_parser("probe", help="availability for every application")

    for name in ("info", "text", "check", "audit"):
        cmd = sub.add_parser(name)
        cmd.add_argument("path", nargs="+")
        cmd.add_argument("--read-root", action="append", default=[])
        if name == "text":
            cmd.add_argument("--page", type=int, default=None)
        if name == "check":
            cmd.add_argument("--timeout", type=float, default=60.0)

    cmd = sub.add_parser("render")
    cmd.add_argument("path")
    cmd.add_argument("--out", required=True)
    cmd.add_argument("--page", type=int, default=1)
    cmd.add_argument("--dpi", type=int, default=96)
    cmd.add_argument("--read-root", action="append", default=[])
    cmd.add_argument("--write-root", action="append", default=[])

    cmd = sub.add_parser("combine")
    cmd.add_argument("paths", nargs="+")
    cmd.add_argument("--out", required=True)
    cmd.add_argument("--read-root", action="append", default=[])
    cmd.add_argument("--write-root", action="append", default=[])

    cmd = sub.add_parser("mcp-command")
    cmd.add_argument("app")

    cmd = sub.add_parser("tools")
    cmd.add_argument("app")
    cmd.add_argument("--read-root", action="append", default=[])
    cmd.add_argument("--write-root", action="append", default=[])

    cmd = sub.add_parser("call")
    cmd.add_argument("app")
    cmd.add_argument("tool")
    cmd.add_argument("arguments", nargs="?", default="{}")
    cmd.add_argument("--read-root", action="append", default=[])
    cmd.add_argument("--write-root", action="append", default=[])

    args = parser.parse_args(argv)
    if args.command in ("list", "probe"):
        return _emit({"ok": True, "schema_version": artcraft.SCHEMA_VERSION,
                      **artcraft.probe()})

    read, write = _roots(args)
    if args.command == "info":
        return _emit(artcraft.pdf_info(args.path[0], read_roots=read))
    if args.command == "text":
        return _emit(artcraft.pdf_text(args.path[0], page=args.page, read_roots=read))
    if args.command == "check":
        return _emit(artcraft.pdf_check(args.path, read_roots=read, timeout=args.timeout))
    if args.command == "audit":
        return _emit(artcraft.pdf_audit(args.path[0], read_roots=read))
    if args.command == "render":
        return _emit(artcraft.pdf_render(args.path, args.out, page=args.page,
                                         dpi=args.dpi, read_roots=read, write_roots=write))
    if args.command == "combine":
        return _emit(artcraft.pdf_combine(args.paths, args.out,
                                          read_roots=read, write_roots=write))
    if args.command == "mcp-command":
        try:
            return _emit({"ok": True, "app": args.app, "argv": artcraft.mcp_command(args.app)})
        except artcraft.ArtCraftError as exc:
            return _emit({"ok": False, "error": str(exc), "app": args.app})
    if args.command == "tools":
        return _emit(artcraft.mcp_tools(args.app, read_roots=read, write_roots=write))
    if args.command == "call":
        try:
            arguments = json.loads(args.arguments)
        except ValueError as exc:
            return _emit({"ok": False, "error": "arguments must be JSON: %s" % exc})
        if not isinstance(arguments, dict):
            return _emit({"ok": False, "error": "arguments must be a JSON object"})
        return _emit(artcraft.mcp_call(args.app, args.tool, arguments,
                                       read_roots=read, write_roots=write))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
