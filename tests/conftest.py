"""Suite-wide isolation for state a test run must never leave in the checkout.

`MageroCycle.record_session` writes `adverge/retrieval/magero_state.json` when
no state directory is configured. That is the right default for a source
checkout, but it means a test that drives the retrieval loop silently mutates a
tracked file: the counter advanced 3 -> 6 across three suite runs, so `git
status` was dirty afterwards and the next reader could not tell product change
from test residue.

`state_path()` resolves the module-level `DEFAULT_STATE_PATH` at call time, so
redirecting that one name is enough. Tests that want their own location may
still pass `state_path` in config or set `ADVERGE_STATE_DIR`; both win over
this default.
"""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _disable_adversarial_auto_gate(monkeypatch):
    """Suite runs never make live critic calls from pipeline completion."""
    monkeypatch.setenv("ADVERGE_ADVERSARIAL_AUTO", "0")


@pytest.fixture(autouse=True)
def _isolate_magero_state(tmp_path, monkeypatch):
    from adverge.retrieval import magero

    monkeypatch.setattr(
        magero, "DEFAULT_STATE_PATH", tmp_path / "magero_state.json")


@pytest.fixture(autouse=True)
def _isolate_provider_state(tmp_path, monkeypatch):
    """PART 481: the provider seam's default is the user's config home.

    A suite that let it resolve for real would write `credentials.json` into
    ~/.config/peerforge/state on the machine running the tests. Tests that assert
    the default delete this variable; every other test gets a tmp directory.
    """
    monkeypatch.setenv("ADVERGE_STATE_DIR", str(tmp_path / "provider_state"))


@pytest.fixture(autouse=True)
def _isolate_config_write_ledger(tmp_path, monkeypatch):
    """The write-receipt ledger is tracked source, so a run must not append to it.

    `adverge/config/write.py` appends one line per provider-record write to
    `workspace/config_writes.jsonl`, which is committed. The file grew by two
    lines on every suite run, so `git status` was dirty afterwards and the next
    reader could not tell product change from test residue -- the same shape as
    the magero counter above.

    `default_ledger_path()` resolves `ADVERGE_CONFIG_LEDGER` at call time, so
    pointing it at `tmp_path` is enough. A test that passes an explicit
    `ledger_path` is unaffected.
    """
    monkeypatch.setenv(
        "ADVERGE_CONFIG_LEDGER", str(tmp_path / "config_writes.jsonl"))


# --- application/checkout import bootstrap ----------------------------------
# pytest prepends the first parent without `__init__.py` (this directory), so
# the application root and the checkout root must be added explicitly. Nothing
# is written to disk and no compatibility link is created: the suite runs from
# the application root, where every historical name is a real directory.
#
# Between the four-root move and this bootstrap the checkout root carried a
# `conftest.py` that re-created the historical tree as symlinks and linked into
# the four sibling checkouts. Both shapes are gone: `tests/test_root_surface.py`
# freezes their absence, because a run that was killed left the links behind and
# made a migrated repository look unmigrated.
import os as _rt_os
import sys as _rt_sys
from pathlib import Path as _RtPath

_RT_APP = _RtPath(__file__).resolve().parents[1]        # development/code
_RT_CHECKOUT = _RT_APP.parents[1]                       # repository root
for _rt_entry in (_RT_CHECKOUT, _RT_APP):
    if str(_rt_entry) not in _rt_sys.path:
        _rt_sys.path.insert(0, str(_rt_entry))
_rt_os.environ["PYTHONPATH"] = _rt_os.pathsep.join(dict.fromkeys(
    [str(_RT_APP), str(_RT_CHECKOUT)]
    + [p for p in _rt_os.environ.get("PYTHONPATH", "").split(_rt_os.pathsep) if p]
))
# --- end import bootstrap ---------------------------------------------------
