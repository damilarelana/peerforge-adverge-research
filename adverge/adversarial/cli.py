"""Harness-neutral CLI for the adversarial code-review gate.

Supports any critic executable through ``--critic lane=COMMAND``; the prompt is
written to stdin and the JSON verdict read from stdout. No vendor-specific SDK
or directory is required. A portable critic skill can be installed to the
shared ``~/.agents/skills/critic/SKILL.md`` location with ``--install-skill``.
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from . import contract as _contract
from . import providers as _providers
from . import review as _review

DEFAULT_LANES = [row["id"] for row in _review.LANES]


def _read_text(path: str) -> str:
    return Path(path).expanduser().read_text(encoding="utf-8", errors="replace")


def _default_spec_path() -> Optional[Path]:
    root = Path(__file__).resolve().parents[2]
    for candidate in (root / "docs" / "adversarial_contract.md",
                      Path.cwd() / "docs" / "adversarial_contract.md"):
        if candidate.is_file():
            return candidate
    return None


def _artifact_diff(name: str, text: str) -> str:
    lines = text.splitlines()
    if not lines:
        return ""
    body = "\n".join("+" + line for line in lines)
    return ("diff --git a/%s b/%s\n--- /dev/null\n+++ b/%s\n@@ -0,0 +1,%d @@\n%s\n"
            % (name, name, name, len(lines), body))


def _git_diff(scope: str = "") -> str:
    def run(args: List[str]) -> str:
        proc = subprocess.run(["git", *args], capture_output=True, text=True)
        return proc.stdout if proc.returncode == 0 else ""
    if scope:
        return run(["diff", "--no-color", scope])
    unstaged = run(["diff", "--no-color"])
    staged = run(["diff", "--no-color", "--cached"])
    return (unstaged + ("\n" if unstaged and staged else "") + staged)


def _make_invoke(entries: Mapping[str, str], timeout: float):
    commands: Dict[str, List[str]] = {}
    for lane, command in entries.items():
        argv = shlex.split(command)
        if not argv:
            raise ValueError("empty critic command for lane %s" % lane)
        commands[lane] = argv

    def invoke(lane_id: str, prompt: str, context: Dict[str, Any]):
        if lane_id not in commands:
            raise RuntimeError("no critic command configured for lane %s" % lane_id)
        argv = commands[lane_id]
        try:
            proc = subprocess.run(
                argv, input=prompt, capture_output=True, text=True,
                timeout=float(context.get("timeout") or timeout),
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError("critic lane %s timed out" % lane_id)
        except OSError as exc:
            raise RuntimeError("critic lane %s could not start: %s" % (lane_id, exc))
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()[:300]
            raise RuntimeError("critic lane %s exited %d: %s" % (
                lane_id, proc.returncode, detail))
        return proc.stdout

    return invoke


def _run_quality_gate(command: str, timeout: float) -> Dict[str, Any]:
    argv = shlex.split(command)
    if not argv:
        return {"command": command, "passed": False, "exit_code": 2,
                "output": "empty quality gate command"}
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        output = ((proc.stdout or "") + ("\n" if proc.stdout and proc.stderr else "")
                  + (proc.stderr or "")).strip()
        return {"command": command, "passed": proc.returncode == 0,
                "exit_code": proc.returncode, "output": output[-1200:]}
    except subprocess.TimeoutExpired:
        return {"command": command, "passed": False, "exit_code": 124,
                "output": "quality gate timed out"}
    except OSError as exc:
        return {"command": command, "passed": False, "exit_code": 127,
                "output": str(exc)}


def install_skill(target: Optional[str] = None) -> Path:
    """Install the portable critic skill into the shared agents skills directory."""
    base = Path(target).expanduser() if target else Path.home() / ".agents" / "skills"
    destination = base / "critic" / "SKILL.md"
    source = Path(__file__).resolve().parent / "skill" / "SKILL.md"
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    return destination


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="adversarial_review",
        description="Adversarial code review gate: spec + diff against fresh critic lanes.",
    )
    parser.add_argument("--spec", action="append", default=[],
                        help="Specification file (repeatable); loaded before the diff")
    parser.add_argument("--no-default-spec", action="store_true",
                        help="Do not auto-load the packaged product contract")
    parser.add_argument("--constitution", action="append", default=[],
                        help="Constitution/AGENTS/architecture file (repeatable)")
    parser.add_argument("--no-default-constitution", action="store_true",
                        help="Do not auto-load ./AGENTS.md when present")
    parser.add_argument("--contract", help="Explicit JSON contract file")
    parser.add_argument("--diff-file", help="Unified diff file (default: git diff + git diff --cached)")
    parser.add_argument("--artifact-file",
                        help="Review one delivered file/artifact as the change subject")
    parser.add_argument("--scope", default="", help="Optional git diff scope (range, branch or path)")
    parser.add_argument("--critic", action="append", default=[],
                        metavar="LANE=COMMAND",
                        help="Critic command for one lane (%s); repeatable override"
                             % ", ".join(DEFAULT_LANES))
    parser.add_argument("--provider", choices=("auto", "off"), default="auto",
                        help="Auto-configure critic lanes from the product's configured "
                             "provider (default: auto)")
    parser.add_argument("--builder-identity", default="",
                        help="JSON builder identity {harness, model, session}")
    parser.add_argument("--quality-gate", default="",
                        help="Command run before acceptance; a failure is a deterministic violation")
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    parser.add_argument("--out-dir", help="Write adversarial_review.json and adversarial_review.md")
    parser.add_argument("--install-skill", action="store_true",
                        help="Install the portable critic skill and exit")
    parser.add_argument("--skill-target", help="Override skills base dir (default ~/.agents/skills)")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.install_skill:
        path = install_skill(args.skill_target)
        print(str(path))
        return 0

    spec_parts = []
    if not args.spec and not args.contract and not args.no_default_spec:
        default_spec = _default_spec_path()
        if default_spec is not None:
            args.spec = [str(default_spec)]
    for path in args.spec:
        spec_parts.append("# Spec: %s\n%s" % (path, _read_text(path)))
    spec_text = "\n\n".join(spec_parts)

    constitution_paths = list(args.constitution)
    if not constitution_paths and not args.no_default_constitution:
        default_agents = Path("AGENTS.md")
        if default_agents.is_file():
            constitution_paths.append(str(default_agents))
    constitutions: Dict[str, str] = {}
    for path in constitution_paths:
        constitutions[path] = _read_text(path)

    contract_obj = None
    if args.contract:
        contract_obj = _contract.load_json_contract(args.contract)

    if args.artifact_file:
        artifact = Path(args.artifact_file).expanduser()
        if not artifact.is_file():
            parser.error("--artifact-file does not exist: %s" % artifact)
        diff_text = _artifact_diff(artifact.name, _read_text(str(artifact)))
    elif args.diff_file:
        diff_text = _read_text(args.diff_file)
    else:
        diff_text = _git_diff(args.scope)

    critic_entries: Dict[str, str] = {}
    for raw in args.critic:
        lane, sep, command = raw.partition("=")
        lane = lane.strip()
        if not sep or lane not in _review.LANE_BY_ID or not command.strip():
            parser.error("--critic must be LANE=COMMAND with LANE in %s"
                         % ", ".join(DEFAULT_LANES))
        critic_entries[lane] = command.strip()

    builder_identity: Dict[str, Any] = {
        "harness": os.environ.get("PF_HARNESS", "") or "local",
        "model": "builder",
        "session": "cli-builder-%s" % uuid.uuid4().hex[:8],
    }
    if args.builder_identity:
        try:
            parsed = json.loads(args.builder_identity)
        except json.JSONDecodeError as exc:
            parser.error("--builder-identity must be JSON: %s" % exc)
        if not isinstance(parsed, dict):
            parser.error("--builder-identity must be a JSON object")
        builder_identity.update(parsed)
    critic_identities: Dict[str, Dict[str, str]] = {}
    for lane, command in critic_entries.items():
        argv = shlex.split(command)
        critic_identities[lane] = {
            "harness": "external",
            "model": Path(argv[0]).name if argv else lane,
            "session": "cli-%s-%s" % (lane, uuid.uuid4().hex[:8]),
        }

    provider_info: Dict[str, Any] = {}
    if critic_entries:
        invoke = _make_invoke(critic_entries, args.timeout)
    elif args.provider == "auto" and os.environ.get(
            "ADVERGE_ADVERSARIAL_AUTO", "").strip().lower() not in {
            "0", "false", "off", "no"}:
        invoke, provider_identities, provider_info = _providers.build_provider_invoke(
            timeout=args.timeout)
        if invoke is not None:
            critic_identities.update(provider_identities)
        else:
            print("adversarial_review: %s; deterministic-only result"
                  % provider_info.get("reason", "no provider available"), file=sys.stderr)
    else:
        invoke = None
    quality_result = None
    if args.quality_gate:
        quality_result = _run_quality_gate(args.quality_gate, args.timeout)
    report = _review.run_adversarial_review(
        spec_text=spec_text,
        diff_text=diff_text,
        contract=contract_obj,
        constitution_texts=constitutions,
        builder_identity=builder_identity,
        critic_identities=critic_identities,
        invoke=invoke,
        lanes=DEFAULT_LANES,
        scope=args.scope,
        quality_gate_result=quality_result,
        workers=args.workers,
        timeout=args.timeout,
    )
    if provider_info:
        report["provider"] = provider_info
    if args.out_dir:
        out_dir = Path(args.out_dir).expanduser()
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "adversarial_review.json").write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (out_dir / "adversarial_review.md").write_text(
            _review.render_markdown(report), encoding="utf-8")
    if args.format == "markdown":
        print(_review.render_markdown(report), end="")
    else:
        print(json.dumps(report, indent=2, sort_keys=True))
    if report["verdict"] == "FAIL":
        return 1
    if report["verdict"] == "NEEDS_REVIEW":
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
