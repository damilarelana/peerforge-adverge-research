#!/usr/bin/env python3
"""Human inter-annotator agreement for the 300-row external fixture.

The released parquet carries one majority label per row, but the original
MultiNLI release carries the five individual annotator labels in
`multinli_1.0_dev_matched.jsonl`. This tool joins that file to our fixture by
`pairID`, collapses the three-way label to the binary question the entailment
check answers (entailment vs not), and reports:

* coverage: fixture rows found in the release with five annotator labels;
* observed agreement and Fleiss' kappa over those five annotators;
* the mean and range of the ten pairwise Cohen's kappas;
* agreement between the human majority label and the fixture's label.

The human labels are the annotators'; nothing here is generated. The tool
refuses to report a kappa when fewer than two complete rows are available, and
it states how many rows it evaluated.

    python3 scripts/multinli_human_iaa.py \
        --fixture tests/fixtures/synthesis_entailment_external.jsonl \
        --jsonl /path/to/multinli_1.0_dev_matched.jsonl \
        --out docs/qa/human_iaa_2026-11-23.json
"""
from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path


from adverge.paths import app_root

ROOT = app_root()  # the files these tools write live beside adverge/, not at the checkout
ENTAILED = "entailment"
LABELS = ("entailment", "neutral", "contradiction")


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows = []
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError as exc:
            raise ValueError("%s:%d is not JSON: %s" % (path, number, exc)) from exc
        if isinstance(row, dict):
            rows.append(row)
    return rows


def _pair_id(provenance: str) -> str:
    """The MultiNLI pair id from `multinli:<split>:<pairID>`."""
    parts = str(provenance or "").split(":")
    return parts[-1] if parts else ""


def _cohen(a: Sequence[int], b: Sequence[int]) -> float:
    total = len(a)
    if total == 0:
        raise ValueError("no rows")
    observed = sum(1 for x, y in zip(a, b) if x == y) / float(total)
    pa = sum(a) / float(total)
    pb = sum(b) / float(total)
    expected = pa * pb + (1 - pa) * (1 - pb)
    return 0.0 if expected == 1.0 else (observed - expected) / (1.0 - expected)


def _fleiss(items: Sequence[Sequence[int]]) -> Dict[str, Any]:
    """Fleiss' kappa for a fixed number of raters per item."""
    if not items:
        raise ValueError("no items")
    raters = len(items[0])
    if any(len(row) != raters for row in items):
        raise ValueError("Fleiss' kappa needs the same rater count on every item")
    if raters < 2:
        raise ValueError("at least two raters are required")
    n = len(items)
    p_i = []
    for row in items:
        ones = sum(row)
        zeros = raters - ones
        p_i.append((ones * (ones - 1) + zeros * (zeros - 1))
                   / float(raters * (raters - 1)))
    observed = sum(p_i) / float(n)
    p_one = sum(sum(row) for row in items) / float(n * raters)
    p_zero = 1.0 - p_one
    expected = p_one ** 2 + p_zero ** 2
    kappa = 0.0 if expected == 1.0 else (observed - expected) / (1.0 - expected)
    return {"items": n, "raters": raters,
            "observed_agreement": round(observed, 4),
            "expected_agreement": round(expected, 4),
            "fleiss_kappa": round(kappa, 4)}


def score(fixture: Path, jsonl: Path) -> Dict[str, Any]:
    ours = _read_jsonl(fixture)
    release = {str(row.get("pairID")): row for row in _read_jsonl(jsonl)}
    items: List[List[int]] = []
    human_majority: List[int] = []
    fixture_label: List[int] = []
    missing = 0
    incomplete = 0
    for row in ours:
        pair = release.get(_pair_id(str(row.get("provenance") or "")))
        labels = (pair or {}).get("annotator_labels") or []
        if pair is None:
            missing += 1
            continue
        labels = [label for label in labels if label in LABELS]
        if len(labels) != 5:
            incomplete += 1
            continue
        votes = [1 if label == ENTAILED else 0 for label in labels]
        items.append(votes)
        human_majority.append(1 if sum(votes) >= 3 else 0)
        fixture_label.append(1 if bool(row.get("label")) else 0)
    if len(items) < 2:
        raise ValueError("found %d complete rows; at least two are required"
                         % len(items))
    result: Dict[str, Any] = {
        "fixture": str(fixture), "release": str(jsonl),
        "fixture_rows": len(ours), "joined_rows": len(items),
        "missing_from_release": missing, "incomplete_annotations": incomplete,
        "fleiss": _fleiss(items),
    }
    pairwise = []
    for left, right in itertools.combinations(range(5), 2):
        a = [row[left] for row in items]
        b = [row[right] for row in items]
        pairwise.append(_cohen(a, b))
    result["pairwise_cohen"] = {
        "pairs": len(pairwise),
        "mean": round(sum(pairwise) / len(pairwise), 4),
        "min": round(min(pairwise), 4),
        "max": round(max(pairwise), 4),
    }
    agree = sum(1 for a, b in zip(human_majority, fixture_label) if a == b)
    result["human_majority_vs_fixture"] = {
        "rows": len(items),
        "agreement": round(agree / float(len(items)), 4),
    }
    result["note"] = (
        "Human annotator labels from the MultiNLI release. The binary question "
        "is entailment vs neutral/contradiction. This is human IAA on the joined "
        "rows, not the model judges' kappa and not a benchmark-wide guarantee.")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", default=str(
        ROOT / "tests/fixtures/synthesis_entailment_external.jsonl"))
    parser.add_argument("--jsonl", required=True)
    parser.add_argument("--out", default="")
    args = parser.parse_args(list(argv) if argv is not None else None)
    result = score(Path(args.fixture), Path(args.jsonl))
    if args.out:
        target = Path(args.out)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                          encoding="utf-8")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
