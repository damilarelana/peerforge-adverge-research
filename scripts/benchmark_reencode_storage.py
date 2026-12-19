#!/usr/bin/env python3
"""Storage price of re-encoded copies — the measurement PART 472 records.

The shelf keeps one item per distinct byte content. The same document re-encoded
(a PDF and a DOCX, or a text file whose whitespace changed) is therefore several
items with several bits of bytes and **one** `text_key`. The register called the
missing number "the storage benchmark for re-encoded copies"; this is it.

It measures, on a temporary shelf:

  * how many items and blobs N re-encodes produce;
  * the text group they share and the bytes it costs;
  * what each retention policy prices as reclaimable;
  * the bytes still on disk after the priced drops are trashed and purged.

It also asserts the invariant that makes the number safe: a purge deletes only
the bytes the purged row solely owns (PART 472), so a shared blob survives.

    python3 scripts/benchmark_reencode_storage.py [--copies 20] [--json]
"""
from __future__ import annotations

import argparse
import json
import statistics
import tempfile
import time
from pathlib import Path

from adverge.references.curated import CuratedStore


def _variant(canonical: str, index: int) -> tuple[str, bytes]:
    """One re-encoding: different bytes, the same normalised document.

    Every transformation is one a real re-encode performs — line endings, line
    wrapping, punctuation, case, trailing whitespace — and every one is
    flattened by `identity.text_key`, so the bytes differ while the document is
    the same. That is exactly the case the shelf must price.
    """
    body = canonical
    if index % 2 == 0:
        body = body.replace("\n", "\r\n")
    else:
        body = "\n\n".join(line.strip() for line in body.splitlines()
                           if line.strip())
    if index % 3 == 0:
        body = body.replace(". ", "!  ")
    if index % 5 == 0:
        body = body.replace("Semaglutide", "semaglutide")
    body = body + ("\n" * (index + 1)) + ("\t" * index)
    return "variant-%02d.txt" % index, body.encode()


def run(copies: int = 20, root: Path | None = None) -> dict:
    folder = Path(root or tempfile.mkdtemp(prefix="pf-reencode-"))
    shelf = CuratedStore(folder / "shelf", {"references": {"max_items": copies + 8}})

    paragraph = (
        "Semaglutide reduced major adverse cardiovascular events in adults with "
        "type 2 diabetes and established cardiovascular disease. The hazard ratio "
        "was 0.74 with a 95% confidence interval that excluded one, and the "
        "absolute risk reduction was 1.4 percentage points over the follow-up. "
    )
    canonical = "Re-encoded document\n\n" + (paragraph * 120)
    source = folder / "canonical.txt"
    source.write_text(canonical, encoding="utf-8")

    latencies: list[float] = []
    started = time.perf_counter()
    base = shelf.add_file(source)
    for index in range(copies):
        name, payload = _variant(canonical, index)
        path = folder / name
        path.write_bytes(payload)
        mark = time.perf_counter()
        shelf.add_file(path)
        latencies.append((time.perf_counter() - mark) * 1000.0)

    items = shelf.list(include_removed=True)

    def disk_bytes() -> int:
        total = 0
        for sub in ("blobs", "extracted", "snapshots"):
            folder_ = shelf.root / sub
            if folder_.is_dir():
                total += sum(p.stat().st_size for p in folder_.iterdir() if p.is_file())
        return total

    blobs = [p for p in (shelf.root / "blobs").iterdir() if p.is_file()]
    stored = disk_bytes()
    duplicates = shelf.duplicates()
    counts = duplicates.get("counts") or {}

    prices = {}
    for policy in ("notify_only", "sanitize_only", "keep_newest", "keep_oldest",
                   "keep_largest", "keep_superset"):
        priced = shelf.recommend(policy)
        prices[policy] = {
            "dropped": sum(len(group.get("drop") or [])
                           for group in (priced.get("groups") or [])),
            "reclaimable": int(priced.get("reclaimable") or 0),
        }

    # Apply the largest-reclaiming *known* policy to a reversible trash, then
    # purge exactly what it priced. Nothing else is touched.
    priced = shelf.recommend("keep_oldest")
    drops = [row["id"] for group in (priced.get("groups") or [])
             for row in (group.get("drop") or [])]
    for ref_id in drops:
        shelf.remove(ref_id)
    freed = 0
    for ref_id in drops:
        freed += int(shelf.purge(ref_id).get("bytes") or 0)
    after_blobs = [p for p in (shelf.root / "blobs").iterdir() if p.is_file()]
    after = disk_bytes()
    canonical_blob = shelf.root / "blobs" / base.sha256

    elapsed = time.perf_counter() - started
    ordered = sorted(latencies)
    p95 = ordered[min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))]
    report = {
        "ok": True,
        "copies": copies,
        "items": len(items),
        "blobs": len(blobs),
        "bytes_on_disk": stored,
        "text_key_shared": len({row.text_key for row in items
                               if str(getattr(row, "text_key", ""))}) == 1,
        "text_groups": int(counts.get("text") or 0),
        "prices": prices,
        "priced_drops": len(drops),
        "bytes_freed": freed,
        "bytes_after_purge": after,
        "canonical_blob_kept": canonical_blob.is_file(),
        "latency_ms": {"p50": round(statistics.median(latencies), 3),
                       "p95": round(p95, 3)},
        "elapsed_s": round(elapsed, 3),
    }
    # The invariants this report exists to keep. A failure is a finding, not a
    # worse number: one item per distinct byte content, one text group, and a
    # purge that frees the dropped copies while the canonical stays whole.
    report["ok"] = all([
        report["items"] == copies + 1,
        report["blobs"] == copies + 1,
        report["text_key_shared"],
        report["priced_drops"] == copies,
        report["canonical_blob_kept"],
        after < stored,
    ])
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--copies", type=int, default=20)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    report = run(args.copies)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("re-encoded copies: %d" % report["copies"])
        print("items %d · blobs %d · bytes on disk %d"
              % (report["items"], report["blobs"], report["bytes_on_disk"]))
        print("one text key: %s · text groups %d"
              % (report["text_key_shared"], report["text_groups"]))
        print("priced drops %d · freed %d · after purge %d"
              % (report["priced_drops"], report["bytes_freed"],
                 report["bytes_after_purge"]))
        print("canonical blob kept: %s" % report["canonical_blob_kept"])
        print("latency p50 %.3f ms · p95 %.3f ms · elapsed %.3f s"
              % (report["latency_ms"]["p50"], report["latency_ms"]["p95"],
                 report["elapsed_s"]))
        print("ok: %s" % report["ok"])
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
