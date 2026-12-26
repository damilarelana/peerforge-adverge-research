#!/usr/bin/env python3
"""Run one AutoSim search and write it as a task for the final-output reader.

    python3 scripts/autosim_task.py --app /path/to/app --dataset damped_wave

Requires the warm broker on --service-url (default http://127.0.0.1:8795) and
its token file. See docs/AUTOSIM_SERVICE.md.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.autosim_service import Client  # noqa: E402
from adverge.autosim_task import run_discovery  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="AutoSim → final-output task")
    parser.add_argument("--app", required=True, help="AutoSim application directory")
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--iterations", type=int, default=2)
    parser.add_argument("--task-id", default=None)
    parser.add_argument("--tasks-root", default=str(ROOT / "tasks"))
    parser.add_argument("--service-url", default="http://127.0.0.1:8795")
    parser.add_argument("--token-file", default=str(Path.home() / ".local" / "state" /
                                                  "peerforge-autosim" / "token"))
    parser.add_argument("--timeout", type=float, default=1800.0)
    parser.add_argument("--no-viewer", action="store_true")
    args = parser.parse_args(argv)
    try:
        token = Path(args.token_file).read_text(encoding="utf-8").strip()
    except OSError as error:
        print("autosim_task: cannot read broker token: %s" % error, file=sys.stderr)
        return 1
    try:
        result = run_discovery(Client(args.service_url, token), args.tasks_root,
                               app=args.app, dataset=args.dataset,
                               iterations=args.iterations, task_id=args.task_id,
                               timeout=args.timeout, with_viewer=not args.no_viewer)
    except (OSError, RuntimeError, TimeoutError, FileExistsError) as error:
        print("autosim_task: %s" % error, file=sys.stderr)
        return 1
    print(result["task_dir"])
    if result.get("viewer_url"):
        print(result["viewer_url"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
