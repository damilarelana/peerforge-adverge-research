#!/usr/bin/env python3
"""Assemble the disposable production staging tree from the source checkout.

Phase C pilot: `production/code/` is exactly what the build would install
(runtime code + shipped defaults + the user guide), and `production/data/` is an
empty, disposable test-data skeleton. The source checkout is not modified.

    python3 scripts/stage_production.py                # stage into production/
    python3 scripts/stage_production.py --check        # stage and self-verify
    python3 scripts/stage_production.py --stage /tmp/x # stage somewhere else

Exit 0 only when the staged tree contains no design/development/private material,
the data skeleton is empty, and the staged code imports from a neutral cwd
without the checkout on sys.path.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def _repo_root(fallback_depth: int):
    """The checkout root (markers), or the installed app root as a fallback."""
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]

ROOT = _repo_root(1)
SRC = ROOT / "development" / "code"
RUNTIME_TREES = ("adverge", "adverge_tui", "gui", "peerforge", "config", "assets")
RUNTIME_DOCS = ("KEY_SECURITY.md", "AI_USE_AND_LIMITATIONS.md",
                "PROVIDER_DISCLOSURE.md", "UPLOAD_GUIDE.md",
                "AUTOSIM_SERVICE.md", "PROGRAM_ARTIFACT.md",
                "EFFICIENCY_GATE.md")
EVAL_ASSETS = ("research_eval_set.jsonl", "research_eval_harness.py",
               "research_eval_results_2026-11-05.json", "microarch_report.py")
DEV_SCRIPT_NAMES = {
    "build_deb.sh", "check_secrets.py", "relocate_secrets.py",
    "control_plane_manifest.py", "shared_artefact.py", "resync_complete.py",
    "harness_purge_audit.py", "stage_production.py", "release_deb.sh",
}
FORBIDDEN = ("design", "tests", "build", "dist", "references", "workspace",
             "artifacts", "tasks")


def _copy_tree(src: Path, dst: Path) -> None:
    shutil.copytree(src, dst, symlinks=True,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))


def stage(stage_root: Path) -> dict:
    code = stage_root / "code"
    data = stage_root / "data"
    if stage_root.exists():
        shutil.rmtree(stage_root)
    code.mkdir(parents=True)
    data.mkdir(parents=True)

    for tree in RUNTIME_TREES:
        source = (SRC / tree).resolve()
        _copy_tree(source, code / tree)

    # `adverge/ledger/` is a code package, but the operator's lesson JSONL sits
    # beside it. The package travels; the run state does not.
    ledger = code / "adverge" / "ledger"
    if ledger.is_dir() and (ledger / "__init__.py").is_file():
        for path in ledger.iterdir():
            if path.is_file() and path.suffix in {".jsonl", ".db", ".sqlite"}:
                path.unlink()

    scripts = code / "scripts"
    _copy_tree(ROOT / "development" / "code" / "scripts", scripts)
    for name in DEV_SCRIPT_NAMES:
        (scripts / name).unlink(missing_ok=True)
    for sub in ("spec", "qa", "__pycache__"):
        shutil.rmtree(scripts / sub, ignore_errors=True)
    for path in scripts.iterdir():
        if path.is_file() and path.name.startswith(("test_", "verify_", "benchmark_")):
            if path.name != "verify_trust_plane.py":
                path.unlink()

    docs = code / "docs"
    (docs / "user-guide").parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ROOT / "development" / "code" / "docs" / "user-guide", docs / "user-guide",
                    dirs_exist_ok=True)
    for name in RUNTIME_DOCS:
        source = ROOT / "development" / "code" / "docs" / name
        if source.is_file():
            shutil.copy2(source, docs / name)

    eval_dir = code / "assets" / "eval"
    eval_dir.mkdir(parents=True, exist_ok=True)
    for name in EVAL_ASSETS:
        source = ROOT / "design" / "specs" / "audits" / name
        if source.is_file():
            shutil.copy2(source, eval_dir / name)

    # Runtime write paths exist empty; the operator's content lives outside.
    (code / "references").mkdir(exist_ok=True)
    (code / "tasks").mkdir(exist_ok=True)
    for empty in ("tasks", "references", "workspace"):
        (data / empty).mkdir(parents=True, exist_ok=True)

    for path in list(code.rglob("__pycache__")):
        shutil.rmtree(path, ignore_errors=True)
    for path in list(code.rglob("*.pyc")):
        path.unlink(missing_ok=True)

    return {"stage": str(stage_root), "code_files": _count(code),
            "data_files": _count(data)}


def _count(path: Path) -> int:
    return sum(1 for item in path.rglob("*") if item.is_file())


def verify(stage_root: Path) -> list[str]:
    problems: list[str] = []
    code = stage_root / "code"
    for forbidden in FORBIDDEN:
        if (code / forbidden).exists() and not (
                forbidden in {"references", "tasks"} and
                not any((code / forbidden).iterdir())):
            problems.append("forbidden path in code/: %s" % forbidden)
    data_files = [p for p in (stage_root / "data").rglob("*") if p.is_file()]
    if data_files:
        problems.append("data/ is not empty: %s" % data_files[:3])
    if not (code / "docs" / "UPLOAD_GUIDE.md").is_file():
        problems.append("upload guide missing")
    if not (code / "assets" / "eval").is_dir():
        problems.append("eval assets missing")
    if not (code / "adverge" / "config.json").is_file():
        problems.append("runtime config missing")

    env = dict(os.environ)
    env["PYTHONPATH"] = str(code)
    import tempfile
    home = Path(tempfile.mkdtemp(prefix="pf-stage-home-"))
    env["HOME"] = str(home)
    env.pop("ADVERGE_CONFIG", None)
    check = subprocess.run(
        [sys.executable, "-c",
         "import adverge, peerforge, gui.backend.main; "
         "print('imports-ok')"],
        cwd=str(stage_root), env=env, capture_output=True, text=True, timeout=120)
    if check.returncode != 0 or "imports-ok" not in check.stdout:
        problems.append("staged imports failed: %s" % (check.stdout + check.stderr)[-400:])
    cli = subprocess.run([sys.executable, "-m", "peerforge.cli", "--help"],
                         cwd=str(stage_root), env=env, capture_output=True,
                         text=True, timeout=120)
    if cli.returncode != 0:
        problems.append("staged CLI failed: %s" % (cli.stdout + cli.stderr)[-400:])
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, default=ROOT / "production",
                        help="staging root (default: production/)")
    parser.add_argument("--clean", action="store_true",
                        help="delete the disposable staging tree and exit")
    parser.add_argument("--check", action="store_true",
                        help="verify the staged tree after staging")
    args = parser.parse_args(argv)
    if args.clean:
        import shutil
        removed = 0
        for child in ("code", "data"):
            target = args.stage / child
            if target.exists():
                shutil.rmtree(target)
                removed += 1
        print("cleaned %d disposable staging director(ies) under %s"
              % (removed, args.stage))
        return 0
    summary = stage(args.stage)
    problems = verify(args.stage) if args.check else []
    summary["problems"] = problems
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
