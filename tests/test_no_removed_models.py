"""The removed hosted models stay removed.

The two hosted decision/candidate models did not connect reliably and were
removed from the code, the config and the docs. This gate scans the shipped
application surfaces (not tests, not historical design records) so a later
change cannot quietly reintroduce one.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REMOVED = ("pplx-decider-v1.3:free", "gemma-4-31b-it:free")
SKIP_DIRS = {"tests", "design", "production", "releases", "docs", "data",
             "workspace", "tasks", "node_modules", "__pycache__", ".git",
             "dist", "build", "reports", "logs"}
SUFFIXES = {".py", ".js", ".ts", ".tsx", ".json", ".yaml", ".yml", ".html",
            ".css", ".env", ".example", ".sh"}


def _shipped():
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.suffix not in SUFFIXES:
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if ".test." in path.name or path.name.startswith("test_"):
            continue
        yield path


def test_the_removed_hosted_models_are_absent_from_shipped_surfaces():
    offenders = []
    for path in _shipped():
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for model in REMOVED:
            if model in text:
                offenders.append("%s: %s" % (path.relative_to(ROOT), model))
    assert not offenders, offenders[:10]
