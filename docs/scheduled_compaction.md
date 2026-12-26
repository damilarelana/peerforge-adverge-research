<!-- /peerforge-adverge-research/docs/scheduled_compaction.md -->
# Scheduled Compaction

Time-windowed compaction of metrics, logs, and workspace scratch data.

**Status in this build:** declared, not built. There is no persisted scheduler
or compaction runner behind the panel; the write route refuses with
`501 declared_not_built` and the status route reports `built: false`.

## Commands

- `peerforge compact --window nightly --policy retain-30d` — schedule one compaction
- `peerforge compact --status` — show the scheduled window and last run
- `peerforge compact --run-now` — execute immediately instead of waiting for the window

## Config defaults

| Key | Default | Notes |
| --- | --- | --- |
| `window` | `nightly` | accepted values are `hourly`, `nightly`, `weekly` |
| `policy` | `retain-30d` | matches the observability retention default |
| `schedule_path` | `/api/v3/compaction/schedule` | POST with `window` and `policy`; validates then returns 501 `declared_not_built` (nothing is scheduled) |
| `panel` | scheduled-compaction panel in `gui/frontend/index.html` | shows the declared-not-built reason; no schedule or outcome is fabricated |

## Edge cases

- A missing `window` or `policy` field returns 400 naming the absent field.
- Missing or invalid fields still return 400 naming the absent/bad field.
- A valid write is refused with 501 and records nothing; no success is reported.

## Deferred

- Per-service retention policies are deferred; one policy covers all data.
- Dry-run estimation is deferred; runs report bytes reclaimed after the fact.
