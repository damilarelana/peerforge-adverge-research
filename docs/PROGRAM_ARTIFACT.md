# Program-artifact readiness

`scripts/program_artifact.py` validates a **program or simulation artifact**
without executing it. It adopts the readable, evidence-backed part of AutoSim's
programmatic-regression contract: equations, parameters with units, assumptions,
a held-out split, a persistence baseline, test metrics, lineage and declared
execution evidence.

It is **not** AutoSim, a program-search engine, a simulator or a sandbox. The
candidate is never imported or run; a declared metric is never presented as
reproduced.

## Artifact layout

```text
artifacts/<id>/
  artifact.json          metadata (contract below)
  program.py             source named by artifact.json
  program_receipt.json   written only with --write
```

## `artifact.json` (schema `adverge-program-artifact/1`)

```json
{
  "schema": "adverge-program-artifact/1",
  "claim": "simulation",
  "language": "python",
  "source": "program.py",
  "source_sha256": "<sha256 of program.py>",
  "entrypoints": {"rollout": "rollout", "fit": null},
  "equations": [{"term": "state", "equation": "x_{t+1}=x_t",
                  "description": "the state is carried forward",
                  "lines": [[1, 2]], "parameters": ["rate"]}],
  "parameters": [{"name": "rate", "value": 1.0, "unit": "1", "fitted": false}],
  "assumptions": ["the state is measured at a fixed interval"],
  "dataset": {"name": "synthetic", "train": ["train-1"],
               "validation": ["val-1"], "test": ["test-1"],
               "fields": ["x"], "units": {"x": "m"}, "dt": 0.1},
  "metrics": {"baseline": {"name": "persistence", "value": 1.0},
               "validation": {"rmse": 0.1}, "test": {"rmse": 0.2},
               "horizon": 10},
  "lineage": {"version": 1, "parent": null},
  "execution": {"sandbox": "external", "finite": true,
                 "source_sha256": "<same sha256>"}
}
```

A `program` claim only requires the source/hash/entrypoint; the simulation
fields are optional. A `simulation` claim requires all of them.

## What is checked

| check | rule |
|---|---|
| source | inside the artifact directory; hash matches `source_sha256` |
| entrypoint | `rollout` names a top-level Python function; optional `fit` does too |
| equations | term/equation/description; line ranges 1-based and inside the source; ≤600 chars; no `$` |
| parameters | every parameter has a unit; names unique; finite values or null when fitted |
| assumptions | non-empty for a simulation |
| dataset | non-empty train/validation/test; test disjoint from train and validation; every field has a unit; positive `dt` |
| metrics | named finite baseline; finite validation/test RMSE; positive horizon |
| lineage | positive version; parent null or a different id |
| execution | sandbox named, finite rollout declared, same source hash |

`execution_state` is `declared` (simulation) or `not_run` (program). The
receipt's `state` is `ready` only when every check passes; `refused` otherwise.
The limitations are printed in every receipt.

## Commands

```bash
python3 scripts/program_artifact.py validate artifacts/<id>
python3 scripts/program_artifact.py validate artifacts/<id> --write
python3 scripts/program_artifact.py validate artifacts/<id> --require-ready
```

Exit codes: `0` for a receipt; `2` when `--require-ready` and the artifact is
refused; `1` for an unreadable directory or a write failure.

## Final-output tie-in

The artifact is a sidecar, not a new modal. The existing final-output reader
already renders code, tables, text and media; a run that produces a simulator
can attach `program.py` and `program_receipt.json` and include the receipt's
state and limitations in the answer. No page, route or canvas code is changed.

## Security boundaries

- The validator never executes or imports `program.py`; it parses it with `ast`
  for the entrypoint and line count only.
- It does not verify that a metric is real or that the test split is leak-free;
  it verifies that the artifact **declares** those facts and that its hashes and
  line ranges are internally consistent.
- Running a candidate remains an external, explicitly trusted-evaluator step,
  not something this repository pretends to sandbox.

## Tests

```bash
python3 -m pytest -q tests/test_program_artifact.py
```
