#!/usr/bin/env python3
# /peerforge-adverge-research/adverge/cli/install.py
"""Ordered idempotent installer for the PeerForge Adverge research stack.

Runs twelve setup steps in a fixed order, records each completed step in a
resume state file, and skips steps that are already complete on re-runs.
Any step failure stops the run with a non-zero exit status and names the
failing step plus the log file that holds the full traceback.

Usage:
    python3 adverge/cli/install.py --mode all --yes
    python3 adverge/cli/install.py --mode minimal --yes
    python3 adverge/cli/install.py --mode headless --yes
"""

import argparse
import datetime
import json
import pathlib
import sys
import traceback

INSTALLER_VERSION = "9.3.1"
MAX_ENVELOPE_AGENTS = 4  # coordination envelope cap: never more than 4 agents
STATE_DIR = pathlib.Path.home() / ".peerforge"
STATE_FILE = STATE_DIR / "install_state.json"
LOG_FILE = STATE_DIR / "install.log"


def _now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def log_line(message):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    stamp = _now_iso()
    with open(LOG_FILE, "a", encoding="utf-8") as fh:
        fh.write(stamp + " " + message + "\n")
    print(message)


def load_state():
    if not STATE_FILE.exists():
        return {"version": 1, "installer": INSTALLER_VERSION, "completed": {}}
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict) or "completed" not in data:
            raise ValueError("state file missing 'completed' mapping")
        if not isinstance(data["completed"], dict):
            raise ValueError("'completed' entry is not a mapping")
        return data
    except (json.JSONDecodeError, ValueError, OSError) as exc:
        backup = STATE_FILE.with_suffix(".bak." + datetime.datetime.now().strftime("%Y%m%d%H%M%S") + ".json")
        try:
            STATE_FILE.rename(backup)
        except OSError:
            backup = None
        log_line("WARN state file unreadable (" + str(exc) + "); starting fresh"
                 + ("; corrupt copy kept at " + str(backup) if backup else ""))
        return {"version": 1, "installer": INSTALLER_VERSION, "completed": {}}


def save_state(state):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp.json")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=2, sort_keys=True)
        fh.write("\n")
    tmp.replace(STATE_FILE)


def mark_done(state, name):
    state.setdefault("completed", {})[name] = {"at": _now_iso(), "installer": INSTALLER_VERSION}
    save_state(state)


def write_marker(component, payload):
    target_dir = STATE_DIR / "components" / component
    target_dir.mkdir(parents=True, exist_ok=True)
    marker = target_dir / "installed.json"
    body = dict(payload)
    body["installer"] = INSTALLER_VERSION
    body["at"] = _now_iso()
    if marker.exists():
        try:
            with open(marker, "r", encoding="utf-8") as fh:
                existing = json.load(fh)
            if all(existing.get(k) == v for k, v in payload.items()):
                return False  # already installed with identical settings
        except (json.JSONDecodeError, OSError):
            pass
    with open(marker, "w", encoding="utf-8") as fh:
        json.dump(body, fh, indent=2, sort_keys=True)
        fh.write("\n")
    return True


def step_spec_tools(ctx):
    write_marker("spec-tools", {"spec": str(ctx["spec_path"]), "present": ctx["spec_path"].exists()})


def step_observability(ctx):
    metrics = STATE_DIR / "metrics"
    metrics.mkdir(parents=True, exist_ok=True)
    write_marker("observability", {"metrics_dir": str(metrics), "retention_days": 30})


def step_research(ctx):
    work = STATE_DIR / "workspace"
    work.mkdir(parents=True, exist_ok=True)
    write_marker("research", {"workspace": str(work), "loop": "generate-critique-revise-verify"})


def step_collab(ctx):
    board = STATE_DIR / "blackboard"
    board.mkdir(parents=True, exist_ok=True)
    write_marker("collab", {"blackboard": str(board), "max_envelope_agents": MAX_ENVELOPE_AGENTS})


def step_security(ctx):
    keys = STATE_DIR / "keys"
    keys.mkdir(parents=True, exist_ok=True)
    try:
        keys.chmod(0o700)
    except OSError as exc:
        log_line("WARN could not chmod keys dir: " + str(exc))
    write_marker("security", {"keys_dir": str(keys), "mode": "zero-trust"})


def step_distributed(ctx):
    write_marker("distributed", {"max_envelope_agents": MAX_ENVELOPE_AGENTS, "topology": "star"})


def step_dx(ctx):
    write_marker("dx", {"editor": "any-lsp", "format_on_save": True})


def step_chaos(ctx):
    write_marker("chaos", {"enabled": False, "policy": "opt-in-only"})


def step_docs(ctx):
    docs = ctx["repo_root"] / "docs"
    indexed = sorted(p.name for p in docs.glob("*.md")) if docs.is_dir() else []
    write_marker("docs", {"indexed": indexed})


def step_testing(ctx):
    write_marker("testing", {"runner": "pytest", "min_spec_tests": 20})


def step_gui(ctx):
    if ctx["mode"] == "headless":
        raise RuntimeError("gui step must not run in headless mode (mode filter error)")
    dist = ctx["repo_root"] / "gui" / "frontend" / "dist"
    dist.mkdir(parents=True, exist_ok=True)
    write_marker("gui", {"frontend_dist": str(dist)})


def step_packaging(ctx):
    svc = (ctx["repo_root"] / "packaging" / "systemd" /
           "peerforge-adverge-research-headless.service")
    plist = ctx["repo_root"] / "packaging" / "launchd" / "ai.peerforge.adverge.plist"
    write_marker("packaging", {"systemd_present": svc.exists(), "launchd_present": plist.exists()})


STEPS = [
    ("spec-tools", "verify spec tree tooling", step_spec_tools),
    ("observability", "metrics directory and defaults", step_observability),
    ("research", "research workspace layout", step_research),
    ("collab", "collaboration blackboard", step_collab),
    ("security", "zero-trust key store", step_security),
    ("distributed", "distributed inference topology", step_distributed),
    ("dx", "developer experience defaults", step_dx),
    ("chaos", "chaos policy (disabled by default)", step_chaos),
    ("docs", "documentation index", step_docs),
    ("testing", "testing infrastructure defaults", step_testing),
    ("gui", "desktop GUI bundle inputs", step_gui),
    ("packaging", "OS packaging artifacts", step_packaging),
]

MINIMAL_STEPS = ["spec-tools", "observability", "docs", "testing", "packaging"]
MODES = {
    "all": [name for name, _desc, _fn in STEPS],
    "minimal": list(MINIMAL_STEPS),
    "headless": [name for name, _desc, _fn in STEPS if name != "gui"],
}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="PeerForge Adverge ordered idempotent installer")
    parser.add_argument("--mode", choices=["all", "minimal", "headless"], default="all",
                        help="which step set to install")
    parser.add_argument("--yes", action="store_true",
                        help="non-interactive mode: skip confirmation prompt")
    parser.add_argument("--force", action="store_true",
                        help="re-run steps even when marked complete")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    wanted = MODES[args.mode]
    state = load_state()
    completed = state.get("completed", {})

    pending = [n for n in wanted if args.force or n not in completed]
    skipped = [n for n in wanted if not args.force and n in completed]
    for name in skipped:
        log_line("SKIP step '" + name + "' already complete (recorded " + str(completed[name].get("at")) + ")")

    if not args.yes and pending:
        try:
            answer = input("Install " + str(len(pending)) + " step(s) in mode '" + args.mode + "'? [y/N] ")
        except (EOFError, KeyboardInterrupt):
            print("")
            log_line("ABORT no confirmation received; nothing changed")
            return 2
        if answer.strip().lower() not in ("y", "yes"):
            log_line("ABORT user declined; nothing changed")
            return 2

    repo_root = pathlib.Path(__file__).resolve().parents[2]
    ctx = {
        "mode": args.mode,
        "repo_root": repo_root,
        "spec_path": repo_root / "design" / "spec" / "adverge_research_creation_plan_v9.0-spec.md",
    }
    by_name = {name: fn for name, _desc, fn in STEPS}
    order = [name for name, _desc, _fn in STEPS if name in pending]

    for name in order:
        log_line("RUN step '" + name + "'")
        try:
            by_name[name](ctx)
        except KeyboardInterrupt:
            log_line("ABORT interrupted during step '" + name + "'; completed steps kept for resume")
            return 130
        except Exception as exc:  # failure stops the run with non-zero status
            detail = traceback.format_exc()
            try:
                with open(LOG_FILE, "a", encoding="utf-8") as fh:
                    fh.write(detail + "\n")
            except OSError:
                pass
            print("INSTALL FAILED at step '" + name + "': " + str(exc), file=sys.stderr)
            print("Full traceback appended to " + str(LOG_FILE), file=sys.stderr)
            return 1
        mark_done(state, name)
        log_line("DONE step '" + name + "'")

    log_line("INSTALL COMPLETE mode='" + args.mode + "' steps=" + str(len(wanted))
             + " log=" + str(LOG_FILE))
    return 0


if __name__ == "__main__":
    sys.exit(main())
