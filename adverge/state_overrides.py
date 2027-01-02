"""Resolve state paths for modules whose bodies are frozen by the specification.

Modules embedded verbatim in the spec keep their documented bodies, so this
installer rewrites their module-level relative state defaults to the
application/state roots at import time; tests may still monkeypatch the names
afterwards, and absolute defaults pass through.
"""
from __future__ import annotations

import importlib
from pathlib import Path
from typing import Dict

from adverge.paths import state_location

#: module -> attribute -> documented relative default
STATE_ATTRIBUTES: Dict[str, Dict[str, str]] = {
    "adverge.core.session_branch": {"BRANCH_LEDGER": "adverge/ledger/branches.jsonl"},
    "adverge.calibration.tracker": {"LEDGER": "adverge/ledger/calibration.jsonl"},
    "adverge.core.skill_registry": {"SKILLS_DIR": "adverge/skills"},
    "adverge.epistemic.changesets": {
        "BLOB_ROOT": "adverge/blobs",
        "CHANGESET_LEDGER": "adverge/ledger/changesets.jsonl",
    },
}


def install() -> None:
    for module_name, attributes in STATE_ATTRIBUTES.items():
        try:
            module = importlib.import_module(module_name)
        except Exception:  # noqa: BLE001 - an optional module must not break import
            continue
        for attribute, relative in attributes.items():
            current = getattr(module, attribute, None)
            if isinstance(current, Path) and not current.is_absolute():
                setattr(module, attribute, state_location(relative))
