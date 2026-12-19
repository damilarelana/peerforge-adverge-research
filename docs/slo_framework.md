# SLO Framework (`adverge/observability/slo.py`, `scripts/bench_slo.py`)

- `SLO(name, p50_ms, p95_ms, availability, error_budget)` definitions exist
  for observability, research, collaboration, security, distributed, and DX
  surfaces. Defaults are labeled `initial-targets-uncalibrated`.
- `measure(registry_snapshot, spans)` computes real p50/p95 from span
  durations and error rate from counters; `burn_rate()` reports budget burn;
  status is ok or breached explicitly.
- `calibrate()` ingests local measurements and flips targets to calibrated.
- `scripts/bench_slo.py` exercises the real modules locally (seeded) and
  writes `workspace/slo_local_measurements.json` labeled
  `environment: local-envelope (NOT production)`.
- Honest boundary: local-envelope numbers are NOT production SLOs.
  Production measurement requires a production deployment and remains queued.
