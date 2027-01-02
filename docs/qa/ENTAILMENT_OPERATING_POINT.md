# Entailment operating point — measured 2026-11-23 (PART 396, corrected in PART 397)

Fixture: 300 MultiNLI rows (63 entailment, 237 neutral or contradiction). A
withheld paragraph is kept in the evidence list, not published in the answer.
Two rates are reported and they are not the same number:

- **verdict rate**: the fraction of rows the checker gave any verdict on
  (the rest are withheld at the confidence threshold);
- **published fraction**: the fraction of rows claimed as entailed — the answer
  surface. Precision and recall are over the published answer.

Two live runs of the same fixture and model (`deepseek-flash`) produced
different verdicts, so the operating point is a measured range. Both are
recorded; the published figure is the lower precision.

## Run B — the re-measurement (published operating point)

| threshold | precision | recall | F1 | verdict rate | published answers | published fraction | withheld |
|---|---|---|---|---|---|---|---|
| 0.00 | 0.968 | 0.895 | 0.930 | 0.797 | 62 | 0.207 | 61 |
| 0.40 | 0.968 | 0.895 | 0.930 | 0.797 | 62 | 0.207 | 61 |
| 0.50 | 0.968 | 0.895 | 0.930 | 0.797 | 62 | 0.207 | 61 |
| 0.60 | 0.968 | 0.895 | 0.930 | 0.797 | 62 | 0.207 | 61 |
| 0.70 | 0.968 | 0.895 | 0.930 | 0.797 | 62 | 0.207 | 61 |
| 0.80 | 0.968 | 0.895 | 0.930 | 0.797 | 62 | 0.207 | 61 |
| 0.90 | 0.983 | 0.889 | 0.933 | 0.770 | 57 | 0.190 | 69 |

## Run A — the earlier measurement (upper run)

The verdict rates are from that run's stored table. Its published count was not
stored separately, so this table does not report one.

| threshold | precision | recall | F1 | verdict rate | withheld |
|---|---|---|---|---|---|
| 0.00 | 0.969 | 0.912 | 0.939 | 0.790 | 63 |
| 0.40 | 0.969 | 0.912 | 0.939 | 0.790 | 63 |
| 0.50 | 0.969 | 0.912 | 0.939 | 0.790 | 63 |
| 0.60 | 0.969 | 0.912 | 0.939 | 0.790 | 63 |
| 0.70 | 0.969 | 0.912 | 0.939 | 0.790 | 63 |
| 0.80 | 0.983 | 0.908 | 0.944 | 0.777 | 67 |
| 0.90 | 1.000 | 0.931 | 0.964 | 0.740 | 78 |

## Choice

The chosen threshold is **0.90** in both runs. Run B, the published figure, has
precision **0.9825**, recall 0.8889 over the 63 entailment rows, a **verdict
rate of 0.77** (231/300), and **57 published answers (19% of 300)**; 69 rows are
withheld. Run A measured 1.000 precision and is recorded as an upper run, not a
guarantee. Threshold 0.50 gives 0.968 precision at 62 published answers (20.7%)
and 61 withheld; it is the wider alternative.

The earlier wording called the verdict rate "coverage", which read as if 77% of
rows were published. They are not: 19% are. The two numbers are now separate in
`operating_point`, in the evaluator (`verdict_rate`, `published_fraction`) and
in this document.

## Per-genre spread

Run B at threshold 0.90, joined to the fixture's `genre` field:

| genre | rows | published | published fraction | precision |
|---|---|---|---|---|
| fiction | 52 | 5 | 0.096 | 1.000 |
| government | 61 | 19 | 0.311 | 1.000 |
| slate | 68 | 9 | 0.132 | 1.000 |
| telephone | 58 | 12 | 0.207 | 1.000 |
| travel | 61 | 12 | 0.197 | 0.917 |

Coverage is domain dependent: government prose publishes 31% of its rows,
fiction 9.6%. The overall 19% is an average of those populations, which is why a
domain-matched set is the next data task rather than a threshold change.

## Span relevance

The span judge was in `lexical` mode for run B, the shipped default. No row in
either run carried an entailed support span inside the ambiguous band; the
cross-encoder was measured separately on the 29 rows that do fall in the band
(`docs/qa/SPAN_BAND_2026-11-23.md`) and added no true positives, so lexical
remains the default.

## Reproduce

```bash
PYTHONPATH=. python scripts/eval_synthesis_entailment.py --external --batch 4 \
  --operating-point --target-precision 1.0 --min-coverage 0.7 --json
```

Run B's raw output is `docs/qa/ENTAILMENT_RUN_B_2026-11-23.json`. The provider is
not deterministic; a re-run may land between the two tables. Quote the run you
measured, not an earlier hash.
