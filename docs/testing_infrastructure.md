<!-- /peerforge-adverge-research/docs/testing_infrastructure.md -->
# Testing Infrastructure

Runners, thresholds, and markers for the spec test suite.

## Commands

- `pytest -q` — run the full suite from the repository root
- `python3 scripts/continuity/v931_forensic_closure.py` — run forensic closure checks
- `python3 -m py_compile adverge/cli/install.py gui/backend/main.py` — syntax-check entry points

## Config defaults

| Key | Default | Notes |
| --- | --- | --- |
| `runner` | `pytest` | recorded by installer step `testing` |
| `min_spec_tests` | `20` | deep check D4 requires a marker with at least 20 passes |
| `marker_paths` | `workspace/spec_test_results.json`, `reports/spec_tests.json`, `.spec_tests_passed` | first file found wins |
| `tests_path` | `/api/v3/tests/status` | reports passed, failed, and the minimum required |

## Edge cases

- A missing marker fails the forensic deep check with an explicit reason instead of guessing.
- An unreadable marker fails the check; the raw error text is recorded in the report.
- Tests writing outside their sandbox fail on path assertions in CI.
- Flaky-network tests are quarantined by default and never gate admission.

## Deferred

- Coverage thresholds are deferred until the suite stabilizes above 20 passing tests.
- Parallel test sharding is deferred; the suite runs serially.
