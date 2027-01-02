<!-- /peerforge-adverge-research/docs/distributed_inference.md -->
# Distributed Inference

Star-topology worker pool for inference. The envelope cap of 4 agents
applies here as well: at most 4 workers take jobs from one coordinator.

## Commands

- `peerforge distribute --workers 4` — start a local worker pool
- `peerforge distribute --status` — show topology and worker health
- `peerforge distribute --drain` — stop accepting new jobs, finish in-flight work

## Config defaults

| Key | Default | Notes |
| --- | --- | --- |
| `topology` | `star` | one coordinator, up to 4 workers |
| `max_envelope_agents` | `4` | matches the collab envelope cap |
| `status_path` | `/api/v3/distributed/status` | topology plus worker list |
| `worker_timeout_s` | `300` | jobs past this are requeued once, then marked failed |

## Edge cases

- Worker loss mid-job requeues the job exactly once; a second loss marks it failed.
- A coordinator restart replays the job log, so in-flight jobs resume instead of vanishing.
- Requesting more than 4 workers is rejected with an explicit error naming the cap.
- Single-worker mode is valid and is the default for headless services.

## Deferred

- Multi-coordinator meshes are deferred; only star topology is supported.
- GPU-aware scheduling is deferred; workers are treated as uniform slots.
