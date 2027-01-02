#!/usr/bin/env python3
"""Build the external entailment fixture from MultiNLI (PART 394).

MultiNLI is a natural-distribution NLI corpus with human majority labels over
five annotators per pair. The released parquet carries the majority `label`
(0 entailment, 1 neutral, 2 contradiction) but not the five per-annotator
columns, so this build uses the human gold label and records that limit.

    python3 scripts/build_multinli_fixture.py
    python3 scripts/build_multinli_fixture.py --per-class 150 --out path

The output is a deterministic stratified sample: `per-class` entailment,
neutral and contradiction pairs, seed 20261123. The premise is the cited claim;
the hypothesis is the paragraph. Neutral and contradiction are `label: false`,
because a paragraph is entailed only when the claim supports every assertion.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import urllib.request
from pathlib import Path


from adverge.paths import app_root

ROOT = app_root()  # the files these tools write live beside adverge/, not at the checkout
OUT = ROOT / "tests/fixtures/synthesis_entailment_external.jsonl"
URL = ("https://huggingface.co/datasets/nyu-mll/multi_nli/resolve/main/"
       "data/validation_matched-00000-of-00001.parquet")
SHA256 = "350c26950b55f460b50d36c76aef87d64b49c78812d7abf7bf97e5fede10f186"
SEED = 20261123
LABELS = {0: "entailment", 1: "neutral", 2: "contradiction"}


def _download(path: Path) -> Path:
    if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == SHA256:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(URL, path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != SHA256:
        raise SystemExit("MultiNLI SHA-256 mismatch: %s != %s" % (digest, SHA256))
    return path


def build(out: Path = OUT, per_class: int = 100,
          source: Path = Path("/tmp/opencode/multinli_val.parquet")) -> int:
    try:
        import pyarrow.parquet as pq
    except ImportError:
        raise SystemExit("pyarrow is required to read the MultiNLI parquet")
    table = _download(Path(source))
    rows = pq.read_table(table).to_pylist()
    by_label = {0: [], 1: [], 2: []}
    for row in rows:
        label = row.get("label")
        if label in by_label:
            by_label[label].append(row)
    rng = random.Random(SEED)
    sample = []
    for label in (0, 1, 2):
        pool = by_label[label]
        if len(pool) < per_class:
            raise SystemExit("not enough label %s rows" % label)
        sample.extend(rng.sample(pool, per_class))
    rng.shuffle(sample)
    lines = []
    for index, row in enumerate(sample, 1):
        label = int(row["label"])
        premise = str(row.get("premise") or "").strip()
        hypothesis = str(row.get("hypothesis") or "").strip()
        if not premise or not hypothesis:
            continue
        lines.append(json.dumps({
            "id": "mx%03d" % index,
            "paragraph": hypothesis,
            "claims": [{"id": "c1", "text": premise}],
            "label": label == 0,
            "note": "multinli majority label: " + LABELS[label],
            "split": "external",
            "provenance": "multinli:validation_matched:%s" % row.get("pairID"),
            "genre": row.get("genre"),
        }, ensure_ascii=False))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote %d rows (%d per class) to %s" % (len(lines), per_class, out))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(OUT))
    parser.add_argument("--per-class", type=int, default=100)
    parser.add_argument("--source", default="/tmp/opencode/multinli_val.parquet")
    args = parser.parse_args(list(argv) if argv is not None else None)
    return build(Path(args.out), args.per_class, Path(args.source))


if __name__ == "__main__":
    raise SystemExit(main())
