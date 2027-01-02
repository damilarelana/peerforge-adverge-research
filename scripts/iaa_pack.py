#!/usr/bin/env python3
"""A double-annotation pack and a kappa score for the entailment holdout.

The released MultiNLI parquet carries majority labels, not two independent
human judgements, so the benchmark can report inter-judge agreement between two
models but cannot report human inter-annotator agreement. This tool makes the
missing measurement executable:

    python3 scripts/iaa_pack.py pack \
        --fixture tests/fixtures/synthesis_entailment_external.jsonl \
        --out docs/qa/iaa --sample 150 --seed 7
    python3 scripts/iaa_pack.py score \
        --a docs/qa/iaa/sheets/annotator-A.jsonl \
        --b docs/qa/iaa/sheets/annotator-B.jsonl \
        --out docs/qa/iaa/report.json

`pack` samples rows deterministically and writes one blind sheet per annotator:
the model label and the note are removed, so neither annotator can see the
system's answer or the other sheet. `score` refuses an incomplete sheet, then
reports observed agreement, Cohen's kappa and every disagreement. The human
labour is the operator's; the mechanism and the arithmetic are here.
"""
from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path


def _repo_root(fallback_depth: int):
    """The checkout root (markers), or the installed app root as a fallback."""
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]
from typing import Any, Dict, List, Sequence

ROOT = _repo_root(1)
PROTOCOL = """# Inter-annotator agreement pack

Two annotators read each row independently and answer one question:

> Do the cited claims support the paragraph's central assertion?

Write `1` (supported) or `0` (not supported) in the `label` field. Do not read
the other sheet, the model's label, or the system's report until both sheets are
complete. A contradiction is `0`; a claim that merely shares the topic is `0`.

When both sheets are complete:

```
python3 scripts/iaa_pack.py score --a <A.jsonl> --b <B.jsonl> --out report.json
```

A row both annotators disagree on is adjudicated by a third reader; record the
decision in `adjudication.jsonl` with `{id, label, reason}`. The report states
observed agreement, Cohen's kappa and the disagreement list, and it refuses a
sheet with any unlabelled row rather than scoring a partial sample.

This pack does not replace the model-based holdout measurement. It supplies the
human agreement figure that the released parquet cannot.
"""


def _rows(path: Path) -> List[Dict[str, Any]]:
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


def pack(fixture: Path, out_dir: Path, sample: int = 150, seed: int = 7) -> Dict[str, Any]:
    """Sample rows and write two blind annotator sheets plus the protocol."""
    rows = _rows(fixture)
    if not rows:
        raise ValueError("the fixture has no rows")
    size = min(int(sample), len(rows))
    picked = random.Random(int(seed)).sample(rows, size)
    sheets = Path(out_dir) / "sheets"
    sheets.mkdir(parents=True, exist_ok=True)
    ids = []
    for annotator in ("A", "B"):
        target = sheets / ("annotator-%s.jsonl" % annotator)
        with target.open("w", encoding="utf-8") as handle:
            for row in picked:
                claims = row.get("claims") or []
                claim_text = "\n".join(
                    str(claim.get("text") or "") for claim in claims
                    if isinstance(claim, dict))
                payload = {
                    "id": row.get("id"),
                    "paragraph": row.get("paragraph"),
                    "claims": claim_text,
                    "genre": row.get("genre"),
                    "provenance": row.get("provenance"),
                    "label": None,
                    "notes": "",
                }
                handle.write(json.dumps(payload, sort_keys=True) + "\n")
                if annotator == "A":
                    ids.append(row.get("id"))
    (Path(out_dir) / "PROTOCOL.md").write_text(PROTOCOL, encoding="utf-8")
    manifest = {"fixture": str(fixture), "sample": size, "seed": int(seed),
                "ids": ids, "created": time.strftime("%Y-%m-%dT%H:%M:%S")}
    (Path(out_dir) / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def _labels(path: Path) -> Dict[str, int]:
    labels: Dict[str, int] = {}
    missing = []
    for row in _rows(path):
        ident = str(row.get("id"))
        value = row.get("label")
        if value in (0, 1):
            labels[ident] = int(value)
        elif str(value).strip() in ("0", "1"):
            labels[ident] = int(str(value).strip())
        else:
            missing.append(ident)
    if missing:
        raise ValueError("%s has %d unlabelled rows: %s"
                         % (path, len(missing), ", ".join(missing[:5])))
    return labels


def _kappa(pairs: Sequence[tuple]) -> Dict[str, Any]:
    total = len(pairs)
    if not total:
        raise ValueError("no shared rows to score")
    observed = sum(1 for a, b in pairs if a == b) / float(total)
    pa = sum(1 for a, _ in pairs if a) / float(total)
    pb = sum(1 for _, b in pairs if b) / float(total)
    expected = pa * pb + (1 - pa) * (1 - pb)
    kappa = 0.0 if expected == 1.0 else (observed - expected) / (1.0 - expected)
    return {"rows": total, "agreement": round(observed, 4),
            "kappa": round(kappa, 4),
            "positive_rate_a": round(pa, 4),
            "positive_rate_b": round(pb, 4)}


def score(sheet_a: Path, sheet_b: Path, out: Path | None = None) -> Dict[str, Any]:
    """Cohen's kappa over two complete sheets, with every disagreement named."""
    a = _labels(sheet_a)
    b = _labels(sheet_b)
    if set(a) != set(b):
        only_a = sorted(set(a) - set(b))[:5]
        only_b = sorted(set(b) - set(a))[:5]
        raise ValueError("the sheets cover different rows; only A: %s; only B: %s"
                         % (only_a, only_b))
    ids = sorted(a)
    pairs = [(a[ident], b[ident]) for ident in ids]
    result = _kappa(pairs)
    result["disagreements"] = [
        {"id": ident, "a": a[ident], "b": b[ident]}
        for ident in ids if a[ident] != b[ident]]
    result["interpretation"] = (
        "human inter-annotator agreement on this sample; it is not the model "
        "judge's kappa and it is not a benchmark-wide guarantee")
    if out is not None:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                             encoding="utf-8")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    pack_cmd = sub.add_parser("pack")
    pack_cmd.add_argument("--fixture", required=True)
    pack_cmd.add_argument("--out", required=True)
    pack_cmd.add_argument("--sample", type=int, default=150)
    pack_cmd.add_argument("--seed", type=int, default=7)
    score_cmd = sub.add_parser("score")
    score_cmd.add_argument("--a", required=True)
    score_cmd.add_argument("--b", required=True)
    score_cmd.add_argument("--out", default="")
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.command == "pack":
        result = pack(Path(args.fixture), Path(args.out), args.sample, args.seed)
    else:
        result = score(Path(args.a), Path(args.b),
                       Path(args.out) if args.out else None)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
