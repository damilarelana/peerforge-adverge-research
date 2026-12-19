# Inter-annotator agreement pack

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
