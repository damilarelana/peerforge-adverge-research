#!/usr/bin/env python3
"""Prove PART 319's blocks are the bytes that were executed, deltas included.

Files: exactly one matching fenced block inside the PART 319 region, byte-identical
to disk. Deltas: the added text appears exactly once in the target file, so the
earlier Part's copy plus this delta really is the file on disk.

    python3 workspace/part319/verify_artifact.py
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "design/spec/adverge_research_creation_plan_v9.10-spec.md"

SOURCES = {
    "panel-modules.js": ("javascript", ROOT / "gui/frontend/panel-modules.js"),
    "agents-panels.js": ("javascript", ROOT / "gui/frontend/agents-panels.js"),
    "agents-region.js": ("javascript", ROOT / "gui/frontend/agents-region.js"),
    "matrix-editor.js": ("javascript", ROOT / "gui/frontend/matrix-editor.js"),
    "membership_routes.py": ("python", ROOT / "gui/backend/membership_routes.py"),
    "registry.py": ("python", ROOT / "adverge/agents/registry.py"),
    "failure_codes.py": ("python", ROOT / "adverge/health/failure_codes.py"),
    "prompts.py": ("python", ROOT / "adverge/runner/prompts.py"),
    "engine.py": ("python", ROOT / "adverge/runner/engine.py"),
    "prompt_quality.py": ("python", ROOT / "adverge/runner/prompt_quality.py"),
    "eval_prompts.py": ("python", ROOT / "scripts/eval_prompts.py"),
    "native_shell.py": ("python", ROOT / "native-gui/native_shell.py"),
    "window_cargo": ("toml", ROOT / "native-gui/window/Cargo.toml"),
    "window_main": ("rust", ROOT / "native-gui/window/src/main.rs"),
    "window_conf": ("json", ROOT / "native-gui/window/tauri.conf.json"),
    "native_deps": ("sh", ROOT / "scripts/native_deps.sh"),
    "agents_example": ("yaml", ROOT / "adverge/agents.yaml.example"),
    "test_panel_modules.js": ("javascript",
                              ROOT / "design/spec/audits/part319_refimpl/test_panel_modules.js"),
    "test_registry.py": ("python",
                         ROOT / "design/spec/audits/part319_refimpl/test_registry.py"),
    "test_prompt_quality.py": ("python",
                               ROOT / "design/spec/audits/part319_refimpl/test_prompt_quality.py"),
    "test_native_shell.py": ("python",
                             ROOT / "design/spec/audits/part319_refimpl/test_native_shell.py"),
}

#: (file, needle) — the added text each delta claims, and where it had to land.
DELTAS = [
    ("gui/frontend/shell.js", "// PART 319 §319.2: the shell owns the container"),
    ("gui/frontend/shell.js", "modules.mount(panelId, node, { getJSON: this.getJSON"),
    ("gui/frontend/panels.js", "// PART 319 §319.2: modules registered with AdvergePanelModules"),
    ("gui/frontend/panels.js", "window.AdvergePanelModules.mountAll(document, {})"),
    ("gui/frontend/index.html", 'id="panel-agents-view" data-panel="agents-view"'),
    ("gui/frontend/index.html", 'id="panel-matrix-config" data-panel="matrix-config"'),
    ("gui/frontend/index.html", 'src="panel-modules.js"'),
    ("gui/frontend/index.html", 'src="agents-panels.js"'),
    ("gui/frontend/density.css", "PART 319 §319.4 — the agent regions"),
    ("gui/frontend/density.css", ".pf-region-noun {"),
    ("design/spec/audits/part316_refimpl/test_shell.py",
     "PART 319 §319.3 mounts the two agent panels"),
]

#: Superseded by PART 320 (the v1 window config was a defect; the v2 one replaces it).
SUPERSEDED = {"window_cargo": "PART 320 §320.2",
              "window_conf": "PART 320 §320.2",
              "test_native_shell.py": "PART 320 §320.3"}

SUITES = [
    ("test_panel_modules.js",
     ["node", "design/spec/audits/part319_refimpl/test_panel_modules.js"]),
    ("test_registry.py",
     [sys.executable, "design/spec/audits/part319_refimpl/test_registry.py"]),
    ("test_prompt_quality.py",
     [sys.executable, "design/spec/audits/part319_refimpl/test_prompt_quality.py"]),
    ("test_native_shell.py",
     [sys.executable, "design/spec/audits/part319_refimpl/test_native_shell.py"]),
]


def region(text: str) -> str:
    start = text.find("# PART 319 —")
    if start < 0:
        raise SystemExit("PART 319 heading not found in the specification")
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

    deltas_ok = 0
    for relative, needle in DELTAS:
        target = ROOT / relative
        body = target.read_text(encoding="utf-8")
        hits = body.count(needle)
        if hits == 1:
            deltas_ok += 1
        else:
            problems.append("%s: delta text appears %d times (%r)"
                            % (relative, hits, needle[:60]))

    suites: dict[str, object] = {}
    for name, command in SUITES:
        proc = subprocess.run(command, cwd=str(ROOT), capture_output=True, text=True)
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

    report = {"blocks": len(SOURCES), "matched": matched, "superseded": skipped,
              "deltas": len(DELTAS), "deltas_ok": deltas_ok,
              "suites": suites, "problems": problems}
    print(json.dumps(report, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
