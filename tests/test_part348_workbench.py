#!/usr/bin/env python3
"""PART 348 — one subject in the middle.

The node harness checks the two behaviours with a DOM: the compact hub strip and
the rail filter. This module runs it and then checks the three things a DOM cannot
show — that the false headline is gone, that a complete destination's call to
action has a real href, and that the new i18n keys fall back to English instead of
printing a key name.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
HARNESS = CHECKOUT / "design/specs/audits/part348_refimpl/workbench_test.js"
HUB = ROOT / "gui/frontend/hub.js"
RAIL = ROOT / "gui/frontend/rail-tiers.js"
SHELL = ROOT / "gui/frontend/shell.js"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_t348_01_the_workbench_harness_passes():
    proc = subprocess.run(["node", str(HARNESS), str(ROOT)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout[-800:] + proc.stderr[-400:]
    assert "SUMMARY: 14/14" in proc.stdout, proc.stdout[-400:]


def _code_lines(path):
    """The file without comments: a comment may quote the string this Part removed,
    and a check that reads it would fail on its own explanation."""
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("*") or stripped.startswith("/*") or stripped.startswith("//"):
            continue
        out.append(line.split("//")[0])
    return "\n".join(out)


def test_t348_02_the_library_no_longer_leads_with_a_report_index_nothing_serves():
    body = _code_lines(HUB)
    assert "Cannot read what has been published" not in body
    assert 'plural(indexed, "document available", "documents available")' in body, (
        "the library headline must render 1 document / 2 documents, "
        "not a literal plural marker")
    assert "Report documents are counted from the task store" in body


def test_t348_03_a_complete_destination_links_to_the_destination_not_undefined():
    body = HUB.read_text(encoding="utf-8")
    unguarded = [line for line in body.splitlines()
                 if '"#' in line and "action.panel" in line and "?" not in line]
    assert unguarded == [], unguarded
    # PART 356: the destination is the one the *panel* lives on, so `/runs`'s
    # "Open Research" action links to `/research#research` rather than building
    # `/runs#research`, whose hash the shell discards.
    assert body.count('"/" + destinationFor(action.panel, destination) + "#" + action.panel') == 2


def test_t348_04_the_shell_maps_the_index_count_the_docs_route_sends():
    body = SHELL.read_text(encoding="utf-8")
    assert 'indexed_count: ["indexed_count", "indexed"]' in body
    assert '"indexed_count"' in body  # the field the library branch reads


def test_t348_05_the_rail_filter_is_a_control_over_this_destination_only():
    body = RAIL.read_text(encoding="utf-8")
    for name in ("function filterRow", "function applyFilter", "applyFilter: applyFilter"):
        assert name in body, name
    # The input is built inside the rail's own render, so nothing else can own it.
    assert "rail.appendChild(filterRow(document))" in body
    # A query must not be remembered across destinations: the state is per call,
    # and render() re-applies it rather than reading storage.
    assert "localStorage" not in body


def test_t348_06_the_new_strings_are_english_literals_with_keys_beside_them():
    keys = set()
    for path in (HUB, RAIL, SHELL):
        for match in re.finditer(r'tr\("([^"]+)",\s*"([^"]*)"\)', path.read_text(encoding="utf-8")):
            keys.add((match.group(1), match.group(2)))
    wanted = {
        ("rail.filter_placeholder", "Filter surfaces"),
        ("hub.surfaces", "surfaces"),
        ("hub.built", "built"),
    }
    assert wanted <= keys, sorted(wanted - keys)
