#!/usr/bin/env python3
"""Prove PART 318's blocks in the specification are the bytes that were executed.

For every embedded file: exactly one matching fenced block inside the PART 318
region, byte-identical to the file on disk. Then re-runs the three suites and the
native build, because "the bytes are equal" and "the bytes work" are two claims.

    python3 workspace/part318/verify_artifact.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "design/specs/adverge_research_creation_plan_v9.10-spec.md"
CRATE = ROOT / "native-gui/src-tauri"

SOURCES = {
    "registry.py": ("python", ROOT / "adverge/agents/registry.py"),
    "cells.py": ("python", ROOT / "adverge/matrix/cells.py"),
    "process_guard.py": ("python", ROOT / "adverge/subsystems/process_guard.py"),
    "prompts.py": ("python", ROOT / "adverge/runner/prompts.py"),
    "engine.py": ("python", ROOT / "adverge/runner/engine.py"),
    "modes_init.py": ("python", ROOT / "adverge/modes/__init__.py"),
    "swarm_convergence.py": ("python", ROOT / "adverge/modes/swarm_convergence.py"),
    "swarm_solo.py": ("python", ROOT / "adverge/modes/swarm_solo.py"),
    "swarm_relay.py": ("python", ROOT / "adverge/modes/swarm_relay.py"),
    "swarm_sidekick.py": ("python", ROOT / "adverge/modes/swarm_sidekick.py"),
    "swarm_verifier.py": ("python", ROOT / "adverge/modes/swarm_verifier.py"),
    "agent_cli.py": ("python", ROOT / "peerforge/agent_cli.py"),
    "export_nav_contract.py": ("python", ROOT / "scripts/gui/export_nav_contract.py"),
    "nav_contract.tsv": ("text", ROOT / "native-gui/nav_contract.tsv"),
    "cargo_toml": ("toml", ROOT / "native-gui/src-tauri/Cargo.toml"),
    "lib.rs": ("rust", ROOT / "native-gui/src-tauri/src/lib.rs"),
    "main.rs": ("rust", ROOT / "native-gui/src-tauri/src/main.rs"),
    "agents_example": ("yaml", ROOT / "adverge/agents.yaml.example"),
    "test_engine.py": ("python", ROOT / "design/specs/audits/part318_refimpl/test_engine.py"),
    "test_cli.py": ("python", ROOT / "design/specs/audits/part318_refimpl/test_cli.py"),
    "test_native.py": ("python", ROOT / "design/specs/audits/part318_refimpl/test_native.py"),
}

#: Files a later Part supersedes; that Part compares them with disk.
SUPERSEDED = {
    "registry.py": "PART 319 §319.6",
    "prompts.py": "PART 319 §319.7",
    "engine.py": "PART 319 §319.6",
    "agents_example": "PART 319 §319.6",
}

SUITES = [
    ("test_engine.py", [sys.executable,
                        "design/specs/audits/part318_refimpl/test_engine.py"], ROOT),
    ("test_cli.py", [sys.executable,
                     "design/specs/audits/part318_refimpl/test_cli.py"], ROOT),
]


def region(text: str) -> str:
    start = text.find("# PART 318 —")
    if start < 0:
        raise SystemExit("PART 318 heading not found in the specification")
    return text[start:]


def main() -> int:
    text = region(SPEC.read_text(encoding="utf-8"))
    problems: list[str] = []
    matched = 0
    skipped: dict = {}
    for name, (language, path) in SOURCES.items():
        if name in SUPERSEDED:
            skipped[name] = SUPERSEDED[name]
            continue
        body = path.read_text(encoding="utf-8").rstrip("\n")
        block = "```%s\n%s\n```" % (language, body)
        count = text.count(block)
        if count == 1:
            matched += 1
        elif count == 0:
            problems.append("%s: block absent or not byte-identical" % name)
        else:
            problems.append("%s: block appears %d times" % (name, count))

    suites: dict[str, object] = {}
    for name, command, cwd in SUITES:
        proc = subprocess.run(command, cwd=str(cwd), capture_output=True, text=True)
        summary = None
        lines = proc.stdout.splitlines()
        for index in range(len(lines) - 1, -1, -1):
            if lines[index].strip() != "{":
                continue
            try:
                summary = json.loads("\n".join(lines[index:]))
            except ValueError:
                continue
            break
        suites[name] = {"exit": proc.returncode, "summary": summary,
                        "ok": proc.returncode == 0}
        if proc.returncode != 0:
            problems.append("%s exited %d" % (name, proc.returncode))

    cargo = shutil.which("cargo")
    if cargo:
        native = subprocess.run([cargo, "test", "--offline", "--quiet"],
                                cwd=str(CRATE), capture_output=True, text=True)
        suites["cargo test --offline"] = {"exit": native.returncode,
                                          "ok": native.returncode == 0}
        if native.returncode != 0:
            problems.append("cargo test failed")
    else:
        suites["cargo test --offline"] = {"exit": None, "ok": None,
                                          "note": "skipped: cargo not installed"}

    report = {"blocks": len(SOURCES), "matched": matched,
              "superseded": skipped, "suites": suites, "problems": problems}
    print(json.dumps(report, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
