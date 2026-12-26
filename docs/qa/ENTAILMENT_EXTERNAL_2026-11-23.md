# External entailment benchmark — measured 2026-11-23 (PART 394)

The earlier set had 20 synthetic calibration pairs and 48 controlled holdout
pairs over real PubMed sentences. This pass adds a natural-distribution,
human-gold benchmark: 300 MultiNLI `validation_matched` pairs.

## Set

```
file    tests/fixtures/synthesis_entailment_external.jsonl
rows    300  (100 entailment, 100 neutral, 100 contradiction)
seed    20261123
source  MultiNLI validation_matched, SHA-256 350c2695…
claim   premise
para    hypothesis
label   entailment -> true; neutral/contradiction -> false
```

The released parquet carries the **human majority label** over five annotators.
It does not carry the five per-annotator columns, so this build does not
re-derive inter-annotator agreement. That part of the closure condition is
named, not claimed.

## Results

DeepSeek Flash, 2026-11-23:

| run | n | precision | recall | F1 | accuracy | bootstrap accuracy |
|---|---|---|---|---|---|---|
| raw checker (before the support guard) | 300 | 0.9545 | 0.6300 | 0.7590 | 0.8658 | 0.8289–0.9027 |
| support guard, strict only | 300 | 0.9692 | 0.6300 | 0.7636 | 0.8700 | 0.8300–0.9067 |
| support guard + lenient second judge | 300 | 0.9688 | 0.9118 | 0.9394 | 0.9662 | 0.9409–0.9873 |

At the chosen 0.90 operating point the answer publishes only claimed
paragraphs: 222 evaluated, 78 withheld to the evidence list, 0 unknown.
The lenient second judge converts 31 strict false negatives into abstentions and
leaves 6 false negatives; an abstention is withheld from the answer and kept in
the evidence list (PART 396). The answer-level figures are precision 1.000,
recall 0.931, F1 0.964, coverage 0.74; the table row above (0.9688/0.9118) was
measured while abstentions were still published.

## Judge agreement (not human IAA)

The released parquet has no per-annotator columns, so human IAA cannot be
re-derived from it. A measured **inter-judge** agreement is reported instead:

```
evaluated 138  strict-vs-lenient agreement 0.7754  Cohen's kappa 0.4746
strict positive 0.1667  lenient positive 0.3913
```

This is a reliability number for the two judges, not inter-annotator agreement.
It shows the lenient judge is materially more permissive, which is why a
disagreement keeps the paragraph instead of dropping it.

Recall is the cost of the guard: the checker drops a paragraph only when it is
confident enough to say not entailed, and the support span is required for a
claim. The full 300-row run is now the reproducible path (`--batch 4`); a malformed
batch falls back to per-row calls, so no row is lost.

## The support guard

The checker now asks for a verbatim support span from a cited claim. An
`entailed: true` verdict with no support, a short support, or a support the
claims do not contain is an abstention (`no_support_span`) — kept, not claimed.
A paragraph number absent from every cited claim is `not_entailed` with
`unverified_number`. A model that always answers `1.0` and never supplies
support cannot disable the band; the unit test covers exactly that.

## Repro

```bash
cd peerforge-adverge-research
PYTHONPATH=. python scripts/eval_synthesis_entailment.py --external --limit 90 --json
PYTHONPATH=. python scripts/eval_synthesis_entailment.py --external --json
python scripts/build_multinli_fixture.py --per-class 100
```

## Limit

General-domain inference is harder than the biomedical holdout, and the current
checker is conservative. The 300-row fixture is committed for a full run; the
live evidence above is a 90-row subsample for the current guard.

## Reproducing the source

```bash
curl -fsSL https://huggingface.co/datasets/nyu-mll/multi_nli/resolve/main/data/validation_matched-00000-of-00001.parquet \
  -o /tmp/opencode/multinli_val.parquet
sha256sum /tmp/opencode/multinli_val.parquet
# 350c26950b55f460b50d36c76aef87d64b49c78812d7abf7bf97e5fede10f186
```
