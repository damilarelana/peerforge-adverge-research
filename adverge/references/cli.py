#!/usr/bin/env python3
"""`adverge refs …` — curated-source CLI (PART 315 §315.7).

Wired into the existing CLI by `register(subparsers)` from `peerforge/cli.py`:

    from adverge.references import cli as refs_cli
    refs_cli.register(subparsers)

Every subcommand prints the same record fields the API returns, so a user can
copy a line out of the terminal into an issue and it means the same thing as
the row in the workspace.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from adverge.references import curated
from adverge.references import distill as distill_mod
from adverge.references import identity


def _store(root: str | None, allow_private_links: bool = False) -> curated.CuratedStore:
    if root:
        return curated.CuratedStore(root, {"allow_private_links": allow_private_links})
    from adverge.config.loader import load_global_config

    return curated.shelf_from_config(load_global_config())


def _print(records: list[dict]) -> None:
    """One line per record under a header, so a column means something.

    The header is printed once per call: a shelf listing with no header makes
    the reader infer four columns from the data, and an empty shelf printed
    nothing at all — `peerforge refs list` on a fresh workspace exited 0 in
    silence, which reads as a broken command rather than as an empty shelf.
    """
    if not records:
        return
    print("%-22s %-12s %-16s %s" % ("ID", "STATUS", "KIND", "TITLE"))
    for record in records:
        print("%-22s %-12s %-16s %s" % (
            record["id"], record["status"], record["kind"], record["title"]))


def _add_commands(sub: argparse._SubParsersAction) -> None:  # type: ignore[attr-defined]
    """Attach the leaf commands. Used by both entry points, so there is one table.

    The earlier version had the top-level `register()` create a `refs` parser and
    `main()` create subparsers that called `register()` again, which produced
    `adverge refs refs stats`. One leaf table, two callers.
    """
    add = sub.add_parser("add", help="add files to the shelf")
    add.add_argument("paths", nargs="+")
    add.add_argument("--tag", action="append", default=[])
    add.add_argument("--note", default="")

    link = sub.add_parser("link", help="add one http(s) link and snapshot it")
    link.add_argument("url")
    link.add_argument("--tag", action="append", default=[])
    link.add_argument("--note", default="")

    listing = sub.add_parser("list", help="list the shelf")
    listing.add_argument("--kind", default=None)
    listing.add_argument("--status", default=None)
    listing.add_argument("--tag", default=None)

    show = sub.add_parser("show", help="show one record as JSON")
    show.add_argument("id")

    retry = sub.add_parser("retry", help="re-fetch one link")
    retry.add_argument("id")

    remove = sub.add_parser("rm", help="tombstone one item; evidence stays on disk")
    remove.add_argument("id")

    use = sub.add_parser("use", help="record that a run consumed these ids")
    use.add_argument("run_id")
    use.add_argument("ids", nargs="+")

    read_list = sub.add_parser("import",
                              help="add every http(s) link in a list, one per line")
    read_list.add_argument("path", nargs="?", default="-",
                           help="file of URLs, or - for stdin")
    read_list.add_argument("--tag", action="append", default=[])
    read_list.add_argument("--note", default="")
    read_list.add_argument("--limit", type=int, default=50,
                           help="maximum links in this batch (default 50)")
    read_list.add_argument("--dry-run", action="store_true",
                           help="report what would be fetched without opening a socket")

    sanitize = sub.add_parser(
        "sanitize",
        help="scan the whole shelf for bloat; --apply moves the policy's drops to the trash")
    sanitize.add_argument("--policy", choices=list(identity.POLICIES),
                          default="keep_newest",
                          help="retention policy the report prices (default keep_newest)")
    sanitize.add_argument("--apply", action="store_true",
                          help="move the policy's drops to the reversible trash; never purges")
    sanitize.add_argument("--yes", action="store_true",
                          help="confirm --apply without a prompt (required when stdin is not a TTY)")
    sanitize.add_argument("--json", action="store_true", help="print the whole report")
    sanitize.add_argument("--track", action="store_true",
                          help="record the recommendations in the notification "
                               "ledger; it still deletes nothing")

    distil = sub.add_parser("distill",
                            help="quote patterns from the shelf into patterns.json")
    distil.add_argument("--per-source", type=int, default=distill_mod.MAX_PER_SOURCE)
    distil.add_argument("--max-total", type=int, default=distill_mod.MAX_TOTAL)
    distil.add_argument("--json", action="store_true", help="print the whole document")

    sub.add_parser("stats", help="counts by status and kind")


def read_url_list(path: str) -> list[str]:
    """Read a URL list: one per line, `#` comments, blank lines ignored.

    A pasted reading list is the common case — nine links copied out of a
    browser, a bibliography, a course resource page — and every one of them
    arrives with blank lines and headings in it. Rejecting the file for that
    would make the command useless; the lines that are not URLs are reported,
    not silently dropped.
    """
    raw = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    urls: list[str] = []
    ignored: list[str] = []
    for line in raw.splitlines():
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        if entry.startswith(("http://", "https://")):
            urls.append(entry)
        else:
            ignored.append(entry)
    if ignored:
        print("%d line(s) were not http(s) links and were not imported: %s"
              % (len(ignored), "; ".join(ignored[:3])), file=sys.stderr)
    return urls


def _sanitize(store: curated.CuratedStore, args: argparse.Namespace) -> int:
    """The whole-shelf bloat check. Read-only unless --apply is confirmed.

    `duplicates()` counts what is on the shelf; `recommend(policy)` prices the
    same groups under one policy. The report is the pair, and the only deletion
    verb here is `remove`, which is a reversible trash move.
    """
    report = store.duplicates()
    recommendation = store.recommend(args.policy)
    drops = [row for group in recommendation["groups"]
             for row in (group.get("drop") or [])]
    payload = {
        "ok": True,
        "policy": args.policy,
        "counts": {
            "items": report.get("counts", {}).get("items", 0),
            "groups": len(recommendation["groups"]),
            "relations": report.get("counts", {}).get("relations", 0),
            "dropped": len(drops),
        },
        "reclaimable": recommendation.get("reclaimable", 0),
        "groups": recommendation["groups"],
        "applied": None,
    }

    tracked = None
    if args.track:
        tracked = store.track_sanitation(args.policy)
    if args.apply and drops:
        if not args.yes:
            if not sys.stdin.isatty():
                print("refused: --apply needs --yes when stdin is not a terminal; "
                      "nothing was deleted", file=sys.stderr)
                return 2
            answer = input("Move %d item(s) to the trash? [y/N] " % len(drops))
            if answer.strip().lower() not in ("y", "yes"):
                print("refused: nothing was deleted", file=sys.stderr)
                return 2
        moved = 0
        freed = 0
        for row in drops:
            try:
                store.remove(str(row.get("id")))
            except curated.ShelfError as exc:
                print("could not move %s: %s" % (row.get("id"), exc), file=sys.stderr)
                continue
            moved += 1
            freed += int(row.get("bytes") or 0)
        payload["applied"] = {"moved": moved, "reclaimable": freed}
    elif args.apply:
        payload["applied"] = {"moved": 0, "reclaimable": 0}

    if args.json:
        print(json.dumps(payload, indent=2))
        return 0
    counts = payload["counts"]
    print("shelf: %d item(s) · %d duplicate group(s) · %d version pair(s) · "
          "%d reclaimable under %s"
          % (counts["items"], counts["groups"], counts["relations"],
             payload["reclaimable"], args.policy))
    if not payload["groups"]:
        print("no duplicate group was found; nothing to sanitize")
    for group in payload["groups"]:
        drops_in_group = group.get("drop") or []
        notices = group.get("notify") or []
        detail = ("would move %d to trash" % len(drops_in_group)
                  if drops_in_group else
                  "would notify about %d and drop nothing" % len(notices))
        print("  %-6s %s — %s"
              % (group.get("group"), ", ".join(group.get("ids") or []), detail))
    if args.apply:
        applied = payload["applied"] or {"moved": 0, "reclaimable": 0}
        print("moved %d item(s) to the reversible trash; %d bytes reclaimable. "
              "Purge the trash to free them." % (applied["moved"], applied["reclaimable"]))
    else:
        print("nothing was deleted; re-run with --apply to move the drops to the trash")
    if tracked is not None:
        print("tracked %d recommendation group(s); %d unread"
              % (tracked.get("notifications", 0), tracked.get("unread", 0)))
    return 0


def register(subparsers: argparse._SubParsersAction) -> None:  # type: ignore[attr-defined]
    """Wire `peerforge refs …` into the top-level CLI."""
    parser = subparsers.add_parser("refs", help="curated sources (files, images, links)")
    parser.add_argument("--dir", default=None, help="shelf root; defaults to the config block")
    parser.add_argument("--allow-private-links", action="store_true",
                        help="permit links that resolve to loopback or a private address; "
                             "needed only when the shelf points at a local mirror, and it "
                             "defeats the guard that stops a shelf being aimed at the host")
    _add_commands(parser.add_subparsers(dest="refs_command", required=True))


def main(argv: list[str], root: str | None = None) -> int:
    parser = argparse.ArgumentParser(prog="adverge refs")
    parser.add_argument("--dir", default=root)
    parser.add_argument("--allow-private-links", action="store_true")
    commands = parser.add_subparsers(dest="command", required=True)
    _add_commands(commands)
    args = parser.parse_args(argv)
    store = _store(getattr(args, "dir", None),
                   bool(getattr(args, "allow_private_links", False)))

    if getattr(args, 'command', None) == "add":
        for raw in args.paths:
            path = Path(raw)
            record = store.add_file(path, tags=args.tag, notes=args.note)
            _print([record.as_dict()])
        return 0
    if getattr(args, 'command', None) == "link":
        record = store.add_link(args.url, tags=args.tag, notes=args.note)
        _print([record.as_dict()])
        return 0 if record.status == "ready" else 2
    if getattr(args, 'command', None) == "list":
        records = [r.as_dict() for r in store.list(kind=args.kind, status=args.status,
                                                   tag=args.tag)]
        _print(records)
        if not records:
            print("no sources on the shelf")
            print("  add a file:  peerforge refs add <path>")
            print("  add a link:  peerforge refs link <https://...>")
        return 0
    if getattr(args, 'command', None) == "show":
        print(json.dumps(store.get(args.id).as_dict(), indent=2))
        return 0
    if getattr(args, 'command', None) == "retry":
        record = store.retry_link(args.id)
        _print([record.as_dict()])
        return 0 if record.status == "ready" else 2
    if getattr(args, 'command', None) == "rm":
        _print([store.remove(args.id).as_dict()])
        return 0
    if getattr(args, 'command', None) == "use":
        store.record_use(args.run_id, args.ids)
        return 0
    if getattr(args, 'command', None) == "import":
        urls = read_url_list(args.path)
        if args.dry_run:
            known = {r.id for r in store.list(kind="link", include_removed=True)}
            fresh = []
            for url in urls:
                ref_id = "lnk-%s" % hashlib.sha256(url.encode()).hexdigest()[:16]
                if ref_id not in known:
                    fresh.append(url)
            print(json.dumps({"links": len(urls), "new": len(fresh),
                              "already_on_shelf": len(urls) - len(fresh),
                              "limit": args.limit, "dry_run": True}, indent=2))
            return 0 if len(fresh) <= args.limit else 2
        added, refused = store.add_links(urls, tags=args.tag, notes=args.note,
                                         limit=args.limit)
        _print([r.as_dict() for r in added])
        for entry in refused:
            print("refused %s — %s" % (entry["url"], entry["reason"]), file=sys.stderr)
        print(json.dumps({"added": len(added), "refused": len(refused)}, indent=2))
        return 0 if added and not refused else (0 if added else 2)
    if getattr(args, 'command', None) == "distill":
        document = distill_mod.distill_store(store, max_per_source=args.per_source,
                                             max_total=args.max_total)
        if args.json:
            print(json.dumps(document, indent=2))
        else:
            print(json.dumps({"patterns": len(document["patterns"]),
                              "sources": document["shelf_items"],
                              "per_source": document["per_source"],
                              "path": str(distill_mod.patterns_path(store))}, indent=2))
        return 0 if document["patterns"] else 2
    if getattr(args, 'command', None) == "sanitize":
        return _sanitize(store, args)
    if getattr(args, 'command', None) == "stats":
        print(json.dumps(store.stats(), indent=2))
        return 0
    parser.error("unknown command")
    return 2
