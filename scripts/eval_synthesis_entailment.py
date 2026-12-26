#!/usr/bin/env python3
"""Measure the synthesis entailment checker (PART 391, extended by PART 393).

The labelled set is ``tests/fixtures/synthesis_entailment.jsonl``: 68 paragraph/
claim pairs. The first 20 are template pairs (the original calibration set); the
remaining 48 are holdout pairs over real result sentences from PubMed abstracts,
with the PMID recorded in ``provenance``. Each real claim yields one verbatim
positive and three controlled negatives (number, direction/group, population/
window/design).

    python3 scripts/eval_synthesis_entailment.py                 # live, all rows
    python3 scripts/eval_synthesis_entailment.py --split holdout
    python3 scripts/eval_synthesis_entailment.py --sweep         # confidence band
    python3 scripts/eval_synthesis_entailment.py --json

The positive class is ``entailed``. ``unknown`` covers a checker outage or an
unparseable verdict; it is reported and excluded from precision/recall, so a
broken provider cannot look accurate by refusing to answer. The sweep runs the
checker once with the abstention band off, keeps each confidence, then applies
thresholds offline. Calibrate on ``calibration``; report ``holdout``.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


from adverge.paths import app_root

ROOT = app_root()  # tests/fixtures lives beside adverge/, not at the four-root checkout
FIXTURE = ROOT / "tests/fixtures/synthesis_entailment.jsonl"
EXTERNAL = ROOT / "tests/fixtures/synthesis_entailment_external.jsonl"
SWEEP = (0.0, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)


def load_examples(path: Path = FIXTURE, limit: int = 0,
                  split: str = "") -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if split and str(row.get("split") or "") != split:
            continue
        rows.append(row)
    return rows[:limit] if limit > 0 else rows


def metrics(pairs: Iterable[Tuple[bool, Optional[bool]]]) -> Dict[str, Any]:
    """Precision, recall, F1 and accuracy for the positive (entailed) class."""
    tp = fp = tn = fn = unknown = 0
    for label, prediction in pairs:
        if prediction is None:
            unknown += 1
            continue
        if label and prediction:
            tp += 1
        elif label and not prediction:
            fn += 1
        elif not label and prediction:
            fp += 1
        else:
            tn += 1
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = (2 * precision * recall / (precision + recall)
          if precision + recall else 0.0)
    total = tp + fp + tn + fn
    all_rows = total + unknown
    accuracy = (tp + tn) / total if total else 0.0
    published = tp + fp
    return {"tp": tp, "fp": fp, "tn": tn, "fn": fn, "unknown": unknown,
            "precision": round(precision, 4), "recall": round(recall, 4),
            "f1": round(f1, 4), "accuracy": round(accuracy, 4),
            "evaluated": total,
            # The two rates are different questions and used to share one
            # label: `verdict_rate` is the fraction of rows the checker gave a
            # verdict on, `published_fraction` is the fraction it claimed as
            # entailed (the answer surface).
            "verdict_rate": round(total / float(all_rows), 4) if all_rows else 0.0,
            "published": published,
            "published_fraction": (round(published / float(all_rows), 4)
                                   if all_rows else 0.0),
            "withheld": unknown}


def bootstrap_ci(pairs: Sequence[Tuple[bool, Optional[bool]]],
                 iterations: int = 1000, seed: int = 20261123) -> Dict[str, Any]:
    """A percentile bootstrap over the evaluated pairs, for the three metrics."""
    import random

    evaluated = [(label, prediction) for label, prediction in pairs
                 if prediction is not None]
    if not evaluated:
        return {}
    rng = random.Random(seed)
    values = {"accuracy": [], "precision": [], "recall": []}
    for _ in range(iterations):
        sample = [evaluated[rng.randrange(len(evaluated))]
                  for _ in range(len(evaluated))]
        row = metrics(sample)
        for name in values:
            values[name].append(row[name])
    out = {}
    for name, samples in values.items():
        samples.sort()
        low = samples[int(0.025 * (len(samples) - 1))]
        high = samples[int(0.975 * (len(samples) - 1))]
        out[name] = [round(low, 4), round(high, 4)]
    return out


def predict_example(example: Mapping[str, Any], predicate: Callable[
        [Mapping[str, Any]], Optional[bool]]) -> Optional[bool]:
    return predicate(example)


def apply_threshold(probe: Mapping[str, Any], threshold: float
                    ) -> Optional[bool]:
    """The probe's verdict, or None when its confidence is below ``threshold``."""
    prediction = probe.get("prediction")
    confidence = probe.get("confidence")
    if threshold > 0 and confidence is not None and confidence < threshold:
        return None
    return prediction


def evaluate_examples(examples: Sequence[Mapping[str, Any]],
                      predicate: Callable[[Mapping[str, Any]], Optional[bool]]
                      ) -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    pairs: List[Tuple[bool, Optional[bool]]] = []
    for example in examples:
        label = bool(example.get("label"))
        prediction = predict_example(example, predicate)
        pairs.append((label, prediction))
        rows.append({"id": example.get("id"), "label": label,
                     "prediction": prediction, "note": example.get("note"),
                     "split": example.get("split"),
                     "provenance": example.get("provenance")})
    out = metrics(pairs)
    out["bootstrap"] = bootstrap_ci(pairs)
    out["rows"] = rows
    return out


def _live_probe(example: Mapping[str, Any], client=None, record=None,
                model: str = "", api_key: str = "",
                abstain_below: float = 0.0) -> Dict[str, Any]:
    from adverge.retrieval import entailment

    payload = {"sections": [{"heading": "probe",
                             "paragraphs": [{"text": example["paragraph"],
                                             "citations": [
                                                 claim["id"] for claim in
                                                 example.get("claims") or []]}]}],
               "uncertainties": []}
    block = entailment.check(
        payload, example.get("claims") or [],
        {"retrieval": {"synthesis": {"entailment": {
            "enabled": True, "abstain_below": abstain_below}}}},
        client=client, record=record, model=model, api_key=api_key)
    if block.get("status") != "ok" or not block.get("verdicts"):
        return {"prediction": None, "confidence": None,
                "status": block.get("status"), "reason": block.get("reason")}
    verdict = block["verdicts"][0]
    entailed = verdict.get("entailed")
    return {"prediction": (None if entailed is None else bool(entailed)),
            "confidence": verdict.get("confidence"),
            "status": block.get("status"), "reason": block.get("reason"),
            "abstained": block.get("abstained", 0),
            "no_support_span": block.get("no_support_span", 0),
            "unverified_number": block.get("unverified_number", 0),
            "support_irrelevant": block.get("support_irrelevant", 0),
            "span_model_kept": block.get("span_model_kept", 0),
            "span_model_status": block.get("span_model_status", ""),
            "lenient_kept": block.get("lenient_kept", 0)}


def _live_predicate(client=None, record=None, model: str = "",
                    api_key: str = "") -> Callable[[Mapping[str, Any]], Optional[bool]]:
    def predicate(example: Mapping[str, Any]) -> Optional[bool]:
        return _live_probe(example, client=client, record=record, model=model,
                           api_key=api_key,
                           abstain_below=0.0)["prediction"]
    return predicate


def cohen_kappa(pairs: Sequence[Tuple[Optional[bool], Optional[bool]]]) -> Dict[str, Any]:
    """Cohen's kappa between two binary judges over the rows both answered."""
    rows = [(a, b) for a, b in pairs if a is not None and b is not None]
    if not rows:
        return {"evaluated": 0, "agreement": 0.0, "kappa": 0.0}
    observed = sum(1 for a, b in rows if a == b) / float(len(rows))
    pa = sum(1 for a, _ in rows if a) / float(len(rows))
    pb = sum(1 for _, b in rows if b) / float(len(rows))
    expected = pa * pb + (1 - pa) * (1 - pb)
    kappa = (observed - expected) / (1 - expected) if expected != 1 else 0.0
    return {"evaluated": len(rows), "agreement": round(observed, 4),
            "kappa": round(kappa, 4), "judge_a_positive": round(pa, 4),
            "judge_b_positive": round(pb, 4)}


def operating_point(result: Mapping[str, Any], target_precision: float = 0.95,
                   min_coverage: float = 0.7) -> Dict[str, Any]:
    """Choose the widest threshold that still meets a claimed-precision target.

    Coverage is the fraction of rows the checker claimed at that threshold; an
    abstained row is kept but not scored. The lowest qualifying threshold wins,
    because it keeps the most content in the claim set.
    """
    total = max(1, len(result.get("rows") or []))
    table = []
    for threshold, row in sorted((result.get("sweep") or {}).items()):
        evaluated = int(row.get("evaluated") or 0)
        table.append({"threshold": float(threshold),
                      "precision": float(row.get("precision") or 0.0),
                      "recall": float(row.get("recall") or 0.0),
                      "f1": float(row.get("f1") or 0.0),
                      "coverage": round(evaluated / total, 4),
                      "abstained": total - evaluated})
    qualified = [row for row in table
                 if row["precision"] >= target_precision
                 and row["coverage"] >= min_coverage]
    # Highest precision within the coverage floor; ties keep the lowest
    # threshold, which claims the most rows at that precision.
    chosen = (max(qualified, key=lambda row: (row["precision"],
                                              -row["threshold"]))
              if qualified else max(table, key=lambda row: row["precision"],
                                    default=None))
    return {"target_precision": target_precision,
            "min_coverage": min_coverage, "chosen": chosen,
            "table": table, "total": total}


def evaluate_agreement(examples: Sequence[Mapping[str, Any]],
                       batch_size: int = 4, client=None, record=None,
                       model: str = "", api_key: str = "") -> Dict[str, Any]:
    """Strict vs lenient verdicts on every row, for a reliability number.

    This is an **inter-judge** agreement, not human inter-annotator agreement:
    the released MultiNLI parquet does not carry the five annotator columns.
    """
    from adverge.inference import chat
    from adverge.retrieval import entailment

    client = client or chat.complete
    pairs: List[Tuple[Optional[bool], Optional[bool]]] = []
    for start in range(0, len(examples), batch_size):
        batch = list(examples[start:start + batch_size])
        claims: List[Dict[str, Any]] = []
        rows: List[Dict[str, Any]] = []
        sections: List[Dict[str, Any]] = []
        for offset, example in enumerate(batch):
            local = []
            for claim in example.get("claims") or []:
                cid = "e%03dc%s" % (start + offset, claim.get("id"))
                claims.append({"id": cid, "text": claim.get("text")})
                local.append(cid)
            rows.append({"text": example["paragraph"],
                         "claims": [{"id": cid, "text": claim.get("text")}
                                    for cid, claim in
                                    zip(local, example.get("claims") or [])]})
            sections.append({"heading": "probe-%d" % offset,
                             "paragraphs": [{"text": example["paragraph"],
                                             "citations": local}]})
        strict = entailment.check(
            {"sections": sections, "uncertainties": []}, claims,
            {"retrieval": {"synthesis": {"entailment": {
                "enabled": True, "second_opinion": False,
                "max_paragraphs": len(batch)}}}},
            client=client, record=record, model=model, api_key=api_key)
        strict_by = {row.get("index"): row.get("entailed")
                     for row in strict.get("verdicts") or []}
        lenient_by: Dict[int, Optional[bool]] = {}
        try:
            answer = client(record, entailment.build_lenient_prompt(rows),
                            system=entailment.LENIENT_SYSTEM, model=model,
                            api_key=api_key, max_tokens=800, temperature=0.0,
                            timeout=45.0, json_object=True)
            parsed = entailment._parse(str(answer.get("text") or ""))
            for item in (parsed or {}).get("verdicts") or []:
                if not isinstance(item, Mapping):
                    continue
                try:
                    index = int(item.get("index"))
                except (TypeError, ValueError):
                    continue
                lenient_by[index] = entailment._bool(
                    item.get("supported", item.get("entailed")))
        except Exception:  # noqa: BLE001 - a judge failure is an unknown row
            pass
        for offset in range(len(batch)):
            pairs.append((strict_by.get(offset), lenient_by.get(offset)))
    out = cohen_kappa(pairs)
    out["judges"] = ["strict", "lenient"]
    out["note"] = "inter-judge agreement; not human inter-annotator agreement"
    return out


def evaluate_batched(examples: Sequence[Mapping[str, Any]],
                     batch_size: int = 10, client=None, record=None,
                     model: str = "", api_key: str = "") -> Dict[str, Any]:
    """One checker call per batch; the verdicts map back to the examples.

    The checker already accepts several paragraphs; the eval was paying one
    request per pair. Batching keeps the same prompt/parse path and makes a
    300-row run practical.
    """
    from adverge.retrieval import entailment

    probes: List[Tuple[Mapping[str, Any], Dict[str, Any]]] = []
    for start in range(0, len(examples), batch_size):
        batch = list(examples[start:start + batch_size])
        claims: List[Dict[str, Any]] = []
        sections: List[Dict[str, Any]] = []
        for offset, example in enumerate(batch):
            local = []
            for claim in example.get("claims") or []:
                cid = "e%03dc%s" % (start + offset, claim.get("id"))
                claims.append({"id": cid, "text": claim.get("text")})
                local.append(cid)
            sections.append({"heading": "probe-%d" % offset,
                             "paragraphs": [{"text": example["paragraph"],
                                             "citations": local}]})
        payload = {"sections": sections, "uncertainties": []}
        block = entailment.check(
            payload, claims,
            {"retrieval": {"synthesis": {"entailment": {
                "enabled": True, "abstain_below": 0.0,
                "max_paragraphs": len(batch)}}}},
            client=client, record=record, model=model, api_key=api_key)
        by_index = {row.get("index"): row for row in block.get("verdicts") or []}
        if block.get("status") != "ok" or not by_index:
            # A batched answer can be truncated or malformed; fall back to one
            # call per row for this batch rather than losing the rows.
            for example in batch:
                probes.append((example, _live_probe(
                    example, client=client, record=record, model=model,
                    api_key=api_key, abstain_below=0.0)))
            continue
        for offset, example in enumerate(batch):
            row = by_index.get(offset) or {}
            entailed = row.get("entailed")
            probes.append((example, {
                "prediction": None if entailed is None else bool(entailed),
                "confidence": row.get("confidence"),
                "status": block.get("status"),
                "reason": row.get("reason") or block.get("reason"),
                "abstained": block.get("abstained", 0),
                "no_support_span": block.get("no_support_span", 0),
                "unverified_number": block.get("unverified_number", 0),
                "support_irrelevant": block.get("support_irrelevant", 0),
                "lenient_kept": block.get("lenient_kept", 0),
            }))
    sweep: Dict[str, Dict[str, Any]] = {}
    for threshold in SWEEP:
        pairs = [(bool(example.get("label")), apply_threshold(row, threshold))
                 for example, row in probes]
        sweep["%.2f" % threshold] = metrics(pairs)
    base_pairs = [(bool(example.get("label")), row.get("prediction"))
                  for example, row in probes]
    out = metrics(base_pairs)
    out["bootstrap"] = bootstrap_ci(base_pairs)
    out["signals"] = {
        "abstained": sum(int(row.get("abstained") or 0) for _, row in probes),
        "no_support_span": sum(int(row.get("no_support_span") or 0)
                               for _, row in probes),
        "unverified_number": sum(int(row.get("unverified_number") or 0)
                                 for _, row in probes),
        "support_irrelevant": sum(int(row.get("support_irrelevant") or 0)
                                  for _, row in probes),
        "lenient_kept": sum(int(row.get("lenient_kept") or 0)
                            for _, row in probes),
        "span_model_kept": sum(int(row.get("span_model_kept") or 0)
                               for _, row in probes),
        "span_model_status": sorted({str(row.get("span_model_status") or "")
                                     for _, row in probes}),
    }
    out["sweep"] = sweep
    out["rows"] = [
        {"id": example.get("id"), "label": bool(example.get("label")),
         "prediction": row.get("prediction"), "confidence": row.get("confidence"),
         "note": example.get("note"), "split": example.get("split"),
         "provenance": example.get("provenance"),
         "span_model_kept": row.get("span_model_kept"),
         "span_model_status": row.get("span_model_status")}
        for example, row in probes]
    return out


def evaluate_probes(examples: Sequence[Mapping[str, Any]],
                    probe: Callable[[Mapping[str, Any]], Dict[str, Any]],
                    thresholds: Sequence[float] = SWEEP) -> Dict[str, Any]:
    """One live pass, then an offline confidence sweep."""
    probes: List[Tuple[Mapping[str, Any], Dict[str, Any]]] = []
    for example in examples:
        probes.append((example, probe(example)))
    sweep: Dict[str, Dict[str, Any]] = {}
    for threshold in thresholds:
        pairs = [(bool(example.get("label")),
                  apply_threshold(row, threshold))
                 for example, row in probes]
        sweep["%.2f" % threshold] = metrics(pairs)
    base_pairs = [(bool(example.get("label")), row.get("prediction"))
                  for example, row in probes]
    out = metrics(base_pairs)
    out["bootstrap"] = bootstrap_ci(base_pairs)
    out["signals"] = {
        "abstained": sum(int(row.get("abstained") or 0) for _, row in probes),
        "no_support_span": sum(int(row.get("no_support_span") or 0)
                               for _, row in probes),
        "unverified_number": sum(int(row.get("unverified_number") or 0)
                                 for _, row in probes),
        "support_irrelevant": sum(int(row.get("support_irrelevant") or 0)
                                  for _, row in probes),
        "lenient_kept": sum(int(row.get("lenient_kept") or 0)
                            for _, row in probes),
        "span_model_kept": sum(int(row.get("span_model_kept") or 0)
                               for _, row in probes),
        "span_model_status": sorted({str(row.get("span_model_status") or "")
                                     for _, row in probes}),
    }
    out["sweep"] = sweep
    out["rows"] = [
        {"id": example.get("id"), "label": bool(example.get("label")),
         "prediction": row.get("prediction"), "confidence": row.get("confidence"),
         "note": example.get("note"), "split": example.get("split"),
         "provenance": example.get("provenance"),
         "span_model_kept": row.get("span_model_kept"),
         "span_model_status": row.get("span_model_status")}
        for example, row in probes]
    return out


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", default=str(FIXTURE))
    parser.add_argument("--external", action="store_true",
                        help="use the MultiNLI human-gold external fixture")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--split", choices=("", "calibration", "holdout"),
                        default="")
    parser.add_argument("--threshold", type=float, default=None,
                        help="apply this abstention band to the recorded probes")
    parser.add_argument("--batch", type=int, default=0,
                        help="examples per checker call (0 = one per call)")
    parser.add_argument("--agreement", action="store_true",
                        help="measure strict-vs-lenient judge agreement")
    parser.add_argument("--operating-point", action="store_true",
                        help="choose the threshold meeting --target-precision")
    parser.add_argument("--target-precision", type=float, default=0.95)
    parser.add_argument("--min-coverage", type=float, default=0.7)
    parser.add_argument("--sweep", action="store_true",
                        help="report every threshold in the confidence sweep")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(list(argv) if argv is not None else None)

    from adverge.config.loader import load_global_config
    from adverge.retrieval import synthesize

    config = load_global_config()
    record, provider_id, model = synthesize._route(config)
    if record is None:
        print("no synthesis route: set retrieval.synthesis.provider_id or a "
              "harness mapping", file=sys.stderr)
        return 2
    api_key = synthesize._key(record)
    if record.get("key_required", True) and not api_key:
        print("no provider key for %s" % provider_id, file=sys.stderr)
        return 2
    fixture = Path(EXTERNAL if args.external else args.fixture)
    split = args.split or ("external" if args.external else "")
    examples = load_examples(fixture, args.limit, split)
    if args.agreement:
        agreement = evaluate_agreement(examples, batch_size=4, record=record,
                                       model=model, api_key=api_key)
        if args.json:
            print(json.dumps(agreement, indent=2, sort_keys=True))
        else:
            print("judge agreement: %d rows, agreement %.3f, kappa %.3f"
                  % (agreement["evaluated"], agreement["agreement"],
                     agreement["kappa"]))
        return 0
    batch = args.batch or (4 if args.external else 0)
    if batch > 1:
        result = evaluate_batched(examples, batch_size=batch, record=record,
                                  model=model, api_key=api_key)
    else:
        result = evaluate_probes(
            examples,
            lambda example: _live_probe(example, record=record, model=model,
                                        api_key=api_key, abstain_below=0.0))
    result.update({"provider_id": provider_id, "model": model,
                   "fixture": str(fixture), "split": split or "all"})
    if args.threshold is not None:
        pairs = [(bool(example.get("label")),
                  apply_threshold(row, args.threshold))
                 for example, row in zip(examples, result["rows"])]
        result["at_threshold"] = {"threshold": args.threshold,
                                  **metrics(pairs)}
    selected = operating_point(result, args.target_precision,
                                   args.min_coverage) \
        if args.operating_point else None
    if selected is not None:
        result["operating_point"] = selected
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print("entailment eval: %d examples (%s), %d evaluated, %d unknown"
              % (len(examples), result["split"], result["evaluated"],
                 result["unknown"]))
        print("precision %.3f  recall %.3f  F1 %.3f  accuracy %.3f"
              % (result["precision"], result["recall"], result["f1"],
                 result["accuracy"]))
        print("tp %d fp %d tn %d fn %d"
              % (result["tp"], result["fp"], result["tn"], result["fn"]))
        selected = result["at_threshold"] if "at_threshold" in result else None
        if selected:
            print("at threshold %.2f: precision %.3f recall %.3f F1 %.3f "
                  "evaluated %d unknown %d"
                  % (selected["threshold"], selected["precision"],
                     selected["recall"], selected["f1"],
                     selected["evaluated"], selected["unknown"]))
        if selected:
            chosen = selected["chosen"] or {}
            print("operating point: target precision %.2f -> threshold %.2f "
                  "precision %.3f recall %.3f coverage %.3f abstained %d"
                  % (selected["target_precision"],
                     chosen.get("threshold", 0.0), chosen.get("precision", 0.0),
                     chosen.get("recall", 0.0), chosen.get("coverage", 0.0),
                     chosen.get("abstained", 0)))
        if args.sweep:
            for threshold, row in sorted(result["sweep"].items()):
                print("threshold %s: precision %.3f recall %.3f F1 %.3f "
                      "evaluated %d unknown %d"
                      % (threshold, row["precision"], row["recall"],
                         row["f1"], row["evaluated"], row["unknown"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
