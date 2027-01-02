"""A matching shelf note must outrank unrelated shelf notes.

The library-only run of 2026-12-11 retrieved the matching proof note, but every
curated record scored neutral in `rank()` and the tie broke by id, so unrelated
notes took the report's ten finding slots. The shelf's term overlap now travels
in `SourceRecord.rerank`.
"""
from adverge.references.curated import CuratedStore
from adverge.retrieval.adapters import CuratedAdapter
from adverge.retrieval.loop import rank


def _adapter(root):
    adapter = CuratedAdapter({"max_results": 10}, "general", {})
    adapter._shelf = lambda: CuratedStore(root, {})
    return adapter


def test_a_matching_shelf_note_outranks_unrelated_notes(tmp_path):
    sources = tmp_path / "sources"
    sources.mkdir()
    match = sources / "sum-of-two-odd-integers.md"
    match.write_text(
        "The sum of two odd integers is even. "
        "An odd integer is 2k + 1, so (2m + 1) + (2n + 1) = 2(m + n + 1).",
        encoding="utf-8")
    other = sources / "weather.md"
    other.write_text(
        "A proof about coastal weather and literary criticism is unrelated here.",
        encoding="utf-8")
    store = CuratedStore(tmp_path / "shelf", {})
    store.add_file(match)
    store.add_file(other)

    adapter = CuratedAdapter({"max_results": 10}, "general", {})
    adapter._shelf = lambda: store
    records = adapter.search("sum of two odd integers even algebraic proof")

    matching = [r for r in records if r.title == match.name][0]
    unrelated = [r for r in records if r.title == other.name][0]
    assert matching.rerank > unrelated.rerank
    ordered = rank(records, {"relevance": 1.0}, {"library": 1.0})
    assert ordered[0].title == match.name
