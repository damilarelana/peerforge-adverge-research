# Efficiency receipt

`scripts/efficiency_receipt.py` joins the run artifacts this repository already
writes into one **quality-gated efficiency receipt**. It is a measurement
surface: it makes no model call, changes no run, and imports nothing from the
console at runtime.

## What it reads

- the task's call ledger (`stage_ledger.jsonl` in this repository; the tool also accepts
  `calls.jsonl`, `stage_ledger.jsonl` and `call_ledger.jsonl`);
- `result.json` when present (task id, mode, status, final-output path);
- `final/stage_output.md` (or the result's final-output path);
- `verification_result.json`, `stage_receipt.json`, or `verification/*.json`
  when they carry a deterministic verdict.

## What it reports

| field | meaning |
|---|---|
| `resources.tokens` | provider-reported input + output, or `null` |
| `resources.cost_usd` | sum of priced calls; unaccounted calls stay `null` |
| `resources.calls` | ledger rows (a CLI harness's `calls` count is honoured) |
| `delivered` | a final output exists and the run is not failed/cancelled |
| `accepted` | `true`/`false` only with a deterministic quality verdict, else `null` |
| `efficiency.tokens_per_delivered` | tokens only when delivered; descriptive |
| `efficiency.tokens_per_accepted` | tokens only when accepted **and** measured |
| `layers.attention.first_read_chars` | final-output characters; **not** human attention minutes |
| `layers.leverage` | `not_measured`: there is no capability registry here |

The receipt never turns an absent measurement into a zero and never turns an
unverified run into an accepted one.

## Commands

```bash
python3 scripts/efficiency_receipt.py tasks/<id>
python3 scripts/efficiency_receipt.py tasks/<id> --write   # writes efficiency.json
python3 scripts/efficiency_receipt.py tasks/<candidate> --baseline tasks/<baseline>
python3 scripts/efficiency_receipt.py tasks/<id> --require-accepted
```

Exit codes: `0` for a receipt; `2` when a requested gate is not met; `1` for an
unreadable task directory.

## Paired comparison

`--baseline` is a **quality-first** comparison of two receipts:

- `quality_regression` — the baseline was accepted and the candidate was not;
- `improvement` — both have the same acceptance state and the candidate uses
  fewer tokens, or less cost when tokens are absent;
- `quality_gain` — the candidate is accepted and the baseline is not;
- `resource_regression`, `neutral`, `inconclusive`.

It is descriptive and paired. It is **not** a statistical non-inferiority test;
it does not infer a population effect from one run. Unknown quality is reported
as `inconclusive`, never as a win.

## Why there is no new UI

The raw call count, tokens and cost already appear in the existing trace,
vitals, queue and cost surfaces (where each repository has one). The receipt is
an operator/QA artifact; a new page would add a second place for the same
numbers and a holding cost with no new evidence. The final-output reader stays
unchanged.

## Tests

```bash
python3 -m pytest -q tests/test_efficiency_receipt.py
```
