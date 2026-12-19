<!-- /peerforge-adverge-research/docs/integration_guide.md -->
# Integration Guide

Wiring the DSH bundle wrapper, the GUI, and the backend together.

## Commands

- `peerforge status` — delegated through `integrations/dsh-adverge/src/index.ts` as a child process
- `python3 gui/backend/main.py` — start the stdlib backend on 127.0.0.1:8593
- `peerforge serve --headless` — start the headless service (systemd or launchd)

## Config defaults

| Key | Default | Notes |
| --- | --- | --- |
| `bundle_id` | `adverge` | stable id exported by the TS wrapper |
| `bundle_kind` | `dsh.bundle.patch` | declared in `bundlePatch` |
| `backend_port` | `8593` | loopback only |
| `frontend_dist` | `gui/frontend/dist` | referenced by `tauri.conf.json` |

## Edge cases

- The TS wrapper never re-implements CLI logic; unknown commands return exit 127 with a message.
- Child-process isolation means a CLI crash cannot take down the host; the result carries the exit code.
- `ctx.effect()` registration always returns a disposer; shutdown runs disposers in reverse order.
- Frontend panels degrade to `error` state when the backend is unreachable; they never hang on `loading`.

## Deferred

- Bi-directional streaming between host and wrapper is deferred; delegation is request and response only.
- Signed bundle distribution is deferred to the zero-trust rollout.
