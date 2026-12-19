#!/usr/bin/env python3
"""Measure the local cross-encoder on the ambiguous span band.

The band is the set of rows whose paragraph/support lexical overlap is in
`[0.10, 0.25)`: the rows the lexical rule refuses without a look. The label is
the fixture's human-gold label. Lexical keeps none of them, so this is the one
place the cross-encoder can add recall.

    PYTHONPATH=. python3 scripts/eval_span_band.py --json

The support text is the cited claim verbatim, which is the strongest span the
model could copy. A model that cannot score that pair is not going to score a
partial span better.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


from adverge.paths import app_root

ROOT = app_root()  # the files these tools write live beside adverge/, not at the checkout
FIXTURE = ROOT / "tests/fixtures/synthesis_entailment_external.jsonl"
OUT = ROOT / "docs/qa/SPAN_BAND_2026-11-23.json"


def _rows(path: Path) -> List[Dict[str, Any]]:
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def measure(path: Path = FIXTURE,
            threshold: float = 0.5) -> Dict[str, Any]:
    band = []
    for row in _rows(path):
        support = " ".join(str(claim.get("text") or "")
                           for claim in row.get("claims") or [])
        overlap = entailment._span_overlap(row.get("paragraph"), support)
        if 0.10 <= overlap < entailment.SPAN_OVERLAP_MIN:
            band.append((row, support, overlap))
    if not band:
        raise ValueError("no rows in the ambiguous band")
    decisions = []
    for row, support, overlap in band:
        score = cross_encoder.score_pair(str(row.get("paragraph")), support)
        decisions.append({
            "id": row.get("id"), "label": bool(row.get("label")),
            "score": round(score, 6), "kept": score >= threshold,
            "overlap": round(overlap, 4),
        })
    tp = sum(1 for row in decisions if row["kept"] and row["label"])
    fp = sum(1 for row in decisions if row["kept"] and not row["label"])
    fn = sum(1 for row in decisions if not row["kept"] and row["label"])
    tn = sum(1 for row in decisions if not row["kept"] and not row["label"])
    precision = tp / float(tp + fp) if tp + fp else 0.0
    recall = tp / float(tp + fn) if tp + fn else 0.0
    return {
        "fixture": str(path), "band": "0.10 <= overlap < 0.25",
        "threshold": threshold, "rows": len(decisions),
        "positives": sum(1 for row in decisions if row["label"]),
        "negatives": sum(1 for row in decisions if not row["label"]),
        "lexical_kept": 0,
        "cross_encoder": {"kept": tp + fp, "tp": tp, "fp": fp, "fn": fn,
                          "tn": tn, "precision": round(precision, 4),
                          "recall": round(recall, 4)},
        "decisions": decisions,
        "note": ("The band contains only rows the lexical rule refuses. The "
                 "cross-encoder is scored on a verbatim claim as support; a "
                 "small model can miss domain abbreviations, so this is a "
                 "measured band result, not a domain guarantee."),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", default=str(FIXTURE))
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--out", default=str(OUT))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    result = measure(Path(args.fixture), args.threshold)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                              encoding="utf-8")
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print("band rows %d (%d positive); cross-encoder kept %d: "
              "precision %.3f recall %.3f -> %s"
              % (result["rows"], result["positives"],
                 result["cross_encoder"]["kept"],
                 result["cross_encoder"]["precision"],
                 result["cross_encoder"]["recall"], args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
