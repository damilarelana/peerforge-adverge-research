"""The checkout root is a four-root directory, and nothing else.

The clean-up contract is that a reader looking at the top of the repository sees
`design/`, `development/`, `production/` and `releases/`, plus the handful of
files a version-control host, the packaging step, or a frozen specification
requires to be there.

Two failure shapes are frozen here because they actually happened in this
repository:

* the root `conftest.py` re-created the historical tree as symlinks for the
  duration of a test run, so a run that was killed left them behind and the
  repository looked unmigrated even though it was not;
* the same bootstrap wrote compatibility links into the four sibling checkouts,
  so one repository's test run polluted the others. Those spec gates read sibling
  files; they now resolve `development/code` themselves instead.

A third shape is specific to research: four files at this root are **spec-pinned**
(`agents.yaml`, `agents.example.yaml`, `install.sh`, `.pre-commit-hooks.yaml`).
Moving one is a specification change, not a refactor, so they are listed here with
that reason rather than being treated as stray entries.

The allowlist is explicit: a new root entry has to be added here in the same
change that adds it, with its reason. `ROOT_META` is that reason table.
"""
from __future__ import annotations

import os
from pathlib import Path

#: The four roots the layout contract defines.
FOUR_ROOTS = {"design", "development", "production", "releases"}

#: Root entries that cannot live inside a root, each with the reason.
ROOT_META = {
    ".git": "version control metadata, read by git at the working-tree root",
    "ci": "inert workflow definitions parked as reference; external CI is intentionally disabled",
    ".gitignore": "git ignore rules, read at the working-tree root",
    "README.md": "the repository entry point a reader opens first",
    "AGENTS.md": "the agent session protocol, discovered at the repository root",
    "agents.yaml": "spec-pinned: the live roster the runner reads at this path",
    "agents.example.yaml": "spec-pinned: the roster template the spec carries",
    "install.sh": "spec-pinned: the installer path the spec and packaging name",
    ".pre-commit-hooks.yaml": "spec-pinned: the hook manifest the spec pins here",
}

#: Directories a run must never leave at the root. These are the historical names
#: the removed bootstrap used to provide as session links.
FORBIDDEN_LEFTOVERS = {
    "adverge", "assets", "artifacts", "config", "data", "deploy", "docs", "gui",
    "integrations", "ledger", "native-gui", "packaging", "peerforge",
    "references", "scripts", "tasks", "tests", "tools", "workspace",
    "__pycache__", ".pytest_cache",
}


def _checkout_root() -> Path:
    """The directory holding both `design/` and `development/`."""
    here = Path(__file__).resolve()
    for candidate in here.parents:
        if (candidate / "design").is_dir() and (candidate / "development").is_dir():
            return candidate
    raise AssertionError(f"no four-root checkout above {here}")


def test_the_root_holds_only_the_four_roots_and_documented_meta():
    root = _checkout_root()
    allowed = FOUR_ROOTS | set(ROOT_META)
    present = {entry.name for entry in root.iterdir()}
    unexpected = sorted(present - allowed)
    assert not unexpected, (
        f"unexpected entries at the checkout root: {unexpected}. Move each into "
        "design/ development/ production/ or releases/, or add it to ROOT_META "
        "with a reason."
    )


def test_every_required_root_entry_exists():
    root = _checkout_root()
    present = {entry.name for entry in root.iterdir()}
    missing = sorted((FOUR_ROOTS | set(ROOT_META)) - present)
    assert not missing, f"documented root entries that are absent: {missing}"


def test_the_root_carries_no_symlink():
    root = _checkout_root()
    links = sorted(entry.name for entry in root.iterdir() if entry.is_symlink())
    assert not links, f"symlinks at the checkout root: {links}"


def test_no_historical_tree_is_left_at_the_root():
    root = _checkout_root()
    present = {entry.name for entry in root.iterdir()}
    leftovers = sorted(present & FORBIDDEN_LEFTOVERS)
    assert not leftovers, (
        f"historical names at the checkout root: {leftovers}. They belong under "
        "development/code; a run must not recreate them."
    )


def test_the_test_configuration_lives_with_the_suite():
    """pytest's config and bootstrap belong beside the suite, not at the root."""
    root = _checkout_root()
    assert not (root / "pytest.ini").exists(), "pytest.ini must not be at the root"
    assert not (root / "conftest.py").exists(), "conftest.py must not be at the root"
    assert (root / "development" / "code" / "pytest.ini").is_file()
    assert (root / "development" / "code" / "tests" / "conftest.py").is_file()


def test_the_bootstrap_creates_no_compatibility_link():
    """The suite must not fabricate the historical tree, here or in a sibling.

    The removed root bootstrap did both: it linked the historical names at this
    root and linked them into the four sibling checkouts. Reading
    `tests/conftest.py` is the cheap way to keep the second shape from coming
    back, because a sibling link is invisible from this repository.
    """
    bootstrap = (_checkout_root() / "development" / "code" / "tests" / "conftest.py")
    text = bootstrap.read_text(encoding="utf-8")
    assert "symlink_to" not in text, (
        "the suite bootstrap creates a symlink; it must add import paths, not "
        "recreate the historical tree"
    )


def test_the_environment_does_not_redirect_the_suite_root():
    assert "--rootdir" not in os.environ.get("PYTEST_ADDOPTS", ""), (
        "PYTEST_ADDOPTS carries --rootdir; run from development/code instead of "
        "redirecting the root"
    )
