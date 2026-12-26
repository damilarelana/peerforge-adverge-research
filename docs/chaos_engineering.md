<!-- /peerforge-adverge-research/docs/chaos_engineering.md -->
# Chaos Engineering

Opt-in fault injection for resilience drills. Disabled by default and never
enabled by the installer.

## Commands

- `peerforge chaos --enable --fault latency --target observability` — arm one fault
- `peerforge chaos --disable` — disarm all faults immediately
- `peerforge chaos --list` — show armed faults

## Config defaults

| Key | Default | Notes |
| --- | --- | --- |
| `enabled` | `false` | installer step `chaos` always writes disabled |
| `policy` | `opt-in-only` | faults require an explicit enable command |
| `status_path` | `/api/v3/chaos/status` | lists active faults |
| `event` | `chaos_fault` | emitted on arm and disarm |

## Edge cases

- A fault targeting a nonexistent service is rejected before arming.
- Disabling the engine disarms every fault first, then flips the flag.
- Faults never persist across restarts; reboot always returns to disabled.
- Production guard: arming against the admission service requires a second confirmation.

## Deferred

- Time-boxed fault schedules are deferred; faults stay armed until disabled.
- Blast-radius estimation is deferred; operators set targets manually.
