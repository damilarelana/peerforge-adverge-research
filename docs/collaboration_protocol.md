<!-- /peerforge-adverge-research/docs/collaboration_protocol.md -->
# Collaboration Protocol

Shared blackboard rules for multi-agent work. The coordination envelope is
capped at 4 agents; the installer writes this cap into the collab marker and
the backend reports it on `/api/v3/collab/status`.

## Commands

- `peerforge collab --join <board>` — join a blackboard session
- `peerforge collab --post <board> --note "verify PART 241"` — post a note
- `peerforge collab --leave <board>` — leave and release the slot

## Config defaults

| Key | Default | Notes |
| --- | --- | --- |
| `blackboard` | `~/.peerforge/blackboard` | created by installer step `collab` |
| `max_envelope_agents` | `4` | hard cap; a fifth join is rejected with an error |
| `revision` | monotonic integer | every write bumps it; readers use it to detect races |
| `status_path` | `/api/v3/collab/status` | lists members within the envelope |

## Edge cases

- A fifth agent attempting to join receives `envelope_full` and must wait for a slot.
- Stale writers (revision behind) get a conflict response and must rebase their note.
- Crashed members hold their slot until the lease timeout of 120 seconds expires.
- Event consumers use `blackboard_update` from `gui/events/registry.js` with unsubscribe disposers.

## Deferred

- Board federation across hosts is deferred; boards are local to one machine.
- Fine-grained per-section locks are deferred; the whole board is the lock unit.
