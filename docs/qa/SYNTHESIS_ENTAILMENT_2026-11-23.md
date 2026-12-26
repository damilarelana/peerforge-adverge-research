# Synthesis entailment — measured 2026-11-23

PART 391 adds a model-based entailment check after the PART 390 numeric rule.

## The labelled set

`tests/fixtures/synthesis_entailment.jsonl` — 20 pairs. Positive cases repeat the
claim; negative cases change the number, direction, population, time window,
study design, species, confidence interval or dose, or restate an association as
causation.

## Live measurement

```bash
cd peerforge-adverge-research
PYTHONPATH=. python scripts/eval_synthesis_entailment.py --json
```

Result with the configured DeepSeek Flash route:

```
entailment eval: 20 examples, 20 evaluated, 0 unknown
precision 1.000  recall 1.000  F1 1.000  accuracy 1.000
tp 7 fp 0 tn 13 fn 0
```

The 20th fixture was corrected before the final run: "the trial enrolled 400
adults" is not entailed by "this observational cohort followed 400 adults", and
the checker was right to reject it.

## Live synthesis

A two-record question (`/tmp/live-synthesis-entailment`) produced 3 accepted
paragraphs. The checker rejected one paragraph that cited "the effect was
consistent across age groups" because the claim does not say which effect, and
published the other two. `synthesis.json` carries `entailment.status: ok`,
`checked: 3`, `entailed: 2`, `not_entailed: 1`.

## Bounds

One extra model call per synthesis, at most 12 paragraphs, 900 characters each,
4500 ms of checker output budget (900 tokens), 45 s timeout. A disabled,
unkeyed, unreachable, truncated or unparseable checker is a named
`unavailable`/`skipped` block and keeps the token-verified paragraphs.
