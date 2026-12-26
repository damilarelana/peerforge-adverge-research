#!/usr/bin/env python3
"""PART 346 — the documentation is checked against the build it describes.

A README is a claim about the tree. These checks turn the claims that can be
checked into assertions, so a route, a command or a package path that changes
cannot leave the documentation describing a build that no longer exists.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
README = CHECKOUT / "README.md"


def _developer_readme():
    if not README.is_file():
        pytest.skip("workspace architect README is local-only")
    text = README.read_text(encoding="utf-8")
    if "## Repository layout" not in text:
        pytest.skip("public checkout carries the end-user README instead of the workspace architect README")
    return text
DOCS = ["docs/ARCHITECTURE.md", "docs/observability.md", "docs/i18n_sync.md",
        "docs/architecture_v96.md", "docs/architecture_layers.md"]

sys.path.insert(0, str(ROOT / "gui/backend"))
import main as backend  # noqa: E402


def _cli_verbs() -> set:
    """The subcommand names the CLI parser actually accepts."""
    proc = subprocess.run([sys.executable, "-m", "peerforge.cli", "--help"],
                          cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr[-400:]
    match = re.search(r"\{([a-z0-9,\-]+)\}", proc.stdout)
    assert match, proc.stdout[:400]
    return set(match.group(1).split(","))


def _route_paths() -> set:
    return {entry["path"] for entry in backend.ROUTES.values()}


def test_t346_01_every_command_in_the_readme_exists():
    verbs = _cli_verbs()
    text = _developer_readme()
    claimed = set(re.findall(r"^peerforge ([a-z0-9]+)", text, re.M))
    claimed |= set(re.findall(r"`peerforge ([a-z0-9]+)", text))
    assert claimed, "no commands found in the README"
    unknown = sorted(claimed - verbs)
    assert not unknown, "README names commands the CLI does not have: %s" % unknown


def test_t346_02_every_api_path_in_the_docs_is_served():
    paths = _route_paths()
    bad = []
    targets = [ROOT / rel for rel in DOCS]
    if README.is_file() and "## Repository layout" in README.read_text(encoding="utf-8"):
        targets.insert(0, README)
    for path in targets:
        rel = path.name
        text = path.read_text(encoding="utf-8")
        for found in re.findall(r"/api/v3/[A-Za-z0-9_./<>\-]+", text):
            found = found.rstrip(".,;)")
            if "<" in found or found.endswith("/"):
                continue  # a shape, not an address
            # The SSE bus is answered before the router.
            if found == "/api/v3/events":
                continue
            # A panel's stream path is answered before the router from the read
            # route of the same name (PART 337 §337.2).
            if found.endswith("/stream"):
                # A stream path is answered before the router from the read route
                # of the same panel; the panel name and the route name need not be
                # the same word (`observability/stream` reads `observability/status`).
                base = found[:-len("/stream")]
                if not any(path == base or path.startswith(base + "/") for path in paths):
                    bad.append((rel, found))
            elif found not in paths:
                bad.append((rel, found))
    assert not bad, "documented endpoints that no route answers: %s" % bad


def test_t346_03_the_package_paths_match_the_build_script():
    meta = {}
    proc = subprocess.run(["bash", "scripts/build_deb.sh", "--metadata"],
                          cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr[-400:]
    for line in proc.stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            meta[key.strip()] = value.strip()

    text = _developer_readme()
    for key in ("prefix", "unit", "desktop", "icon"):
        assert meta[key] in text, "README does not name the %s the package uses: %s" % (key, meta[key])


def test_t346_04_the_documented_key_count_is_the_table_size():
    node = """
const fs = require("fs");
const src = fs.readFileSync(process.argv[1], "utf8");
const noop = function () {};
globalThis.window = globalThis;
globalThis.document = {documentElement: {getAttribute: function () { return null; }, setAttribute: noop},
  querySelectorAll: function () { return []; }, addEventListener: noop, dispatchEvent: noop,
  createElement: function () { return {appendChild: noop, setAttribute: noop, style: {}}; }};
globalThis.localStorage = {getItem: function () { return null; }, setItem: noop};
eval(src);
const S = globalThis.PeerForgeI18n.STRINGS;
process.stdout.write(JSON.stringify({en: Object.keys(S.en).length, fr: Object.keys(S.fr).length}));
"""
    proc = subprocess.run(["node", "-e", node, str(ROOT / "gui/frontend/i18n.js")],
                          capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr[-400:]
    counts = json.loads(proc.stdout)
    assert counts["en"] == counts["fr"], counts

    text = (ROOT / "docs/i18n_sync.md").read_text(encoding="utf-8")
    claimed = re.search(r"(\d+) keys each", text)
    assert claimed, "docs/i18n_sync.md no longer states the key count"
    assert int(claimed.group(1)) == counts["en"], (claimed.group(1), counts["en"])


def test_t346_05_every_doc_the_readme_lists_exists():
    text = _developer_readme()
    listed = set(re.findall(r"`(docs/[A-Za-z0-9_./-]+\.md)`", text))
    assert listed, "the README lists no documents"
    missing = sorted(rel for rel in listed if not (ROOT / rel).is_file())
    assert not missing, missing


def test_t346_06_the_architecture_doc_names_the_surfaces_that_exist():
    text = (ROOT / "docs/ARCHITECTURE.md").read_text(encoding="utf-8")
    for claim in ("gui/backend/main.py", "gui/frontend/", "peerforge/cli.py",
                  "native-gui/window/tauri.conf.json"):
        assert claim in text, claim
        assert (ROOT / claim).exists() or (ROOT / claim.rstrip("/")).is_dir(), claim
    # The additive TUI ships as a stdlib client over the local API; the
    # architecture document names its entry point and its client boundary.
    assert "adverge_tui/" in text, "the architecture doc must name the TUI client"
    assert "adverge_tui/__main__.py" in text or "python3 -m adverge_tui" in text, (
        "the architecture doc must name the runnable TUI entry point")
    assert "imports no engine module" in text.lower() or "imports no engine" in text.lower()


def test_t346_12_the_architecture_route_count_is_the_router_size():
    """The architecture diagram names the real ROUTES table, not an old count."""
    text = (ROOT / "docs/ARCHITECTURE.md").read_text(encoding="utf-8")
    match = re.search(r"ROUTES: (\d+) method\+path pairs", text)
    assert match, "docs/ARCHITECTURE.md no longer names the route-table size"
    assert int(match.group(1)) == len(backend.ROUTES), (
        match.group(0), len(backend.ROUTES))


def test_t346_13_the_deb_declares_numpy_for_generated_renders():
    build = (ROOT / "scripts/build_deb.sh").read_text(encoding="utf-8")
    deps = (ROOT / "docs/DEPENDENCIES.md").read_text(encoding="utf-8")
    assert "python3-pil, python3-numpy, ffmpeg" in build
    assert "python3-numpy" in deps


def test_t346_11_the_adapter_count_in_the_architecture_doc_is_the_registry_size():
    """A doc that says "eight adapters" is a claim about `ADAPTER_PATHS`.

    PART 373 added the ninth (`library`, the curated shelf) and the
    architecture note kept saying eight, so a reader looking for the shelf
    adapter in that list would not find it. The number is measured here from the
    registry's own table, in both directions: the stated count must equal the
    table size, and the shelf adapter must be named.
    """
    sys.path.insert(0, str(ROOT))
    from adverge.retrieval import registry

    text = (ROOT / "docs/ARCHITECTURE.md").read_text(encoding="utf-8")
    stated = re.search(r"speaks to (\w+) adapters", text)
    assert stated, "docs/ARCHITECTURE.md no longer states the adapter count"
    words = {"six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
             "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
             "fifteen": 15}
    assert words[stated.group(1).lower()] == len(registry.ADAPTER_PATHS), (
        stated.group(0), len(registry.ADAPTER_PATHS))
    assert "`library` adapter" in text, "the shelf adapter is not named in the list"
