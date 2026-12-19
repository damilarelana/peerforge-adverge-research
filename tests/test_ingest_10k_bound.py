"""A9: repeated real shelf uploads stay one item and one blob."""
from __future__ import annotations

import sys
from pathlib import Path

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from adverge.references.curated import CuratedStore


def test_500_real_shelf_uploads_are_one_item_and_one_blob(tmp_path):
    store = CuratedStore(tmp_path)
    source = tmp_path / "same.txt"
    source.write_bytes(b"same bytes for the A9 bound")
    for _ in range(500):
        store.add_file(source)
    assert len(store.list(include_removed=True)) == 1
    assert len(list((tmp_path / "blobs").glob("*"))) == 1
