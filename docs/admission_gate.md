<!-- /peerforge-adverge-research/docs/admission_gate.md -->
# Admission Gate

Decisions on whether a subject (build, change, release) is admitted.

**Status in this build:** declared, not built. Decisions are not persisted:
the write route validates the body and returns `501 declared_not_built`; the
status route reports `built: false`.

## Commands

- `peerforge admit --subject build-129 --decision admit --reason "all checks green"` — record a decision
- `peerforge admit --subject build-130 --decision reject --reason "integrity violation"` — reject explicitly
- `peerforge admit --subject build-131 --decision defer --reason "awaiting tests"` — defer honestly

## Config defaults

| Key | Default | Notes |
| --- | --- | --- |
| `decide_path` | `/api/v3/admission/decide` | POST with `subject` and `decision`; validates then returns 501 `declared_not_built` (nothing is recorded) |
| `decisions` | `admit`, `reject`, `defer` | any other value returns 400 |
| `event` | `admission_decision` | not emitted in this build because no decision is recorded |
| `panel` | admission panel in `gui/frontend/index.html` | shows the declared-not-built reason; no decision feed is fabricated |

## Edge cases

- Unsigned subjects are rejected by policy before a human ever sees them.
- Missing `subject` or `decision` returns 400 naming the absent field.
- An unlisted decision value returns 400 naming `decision` as the bad field.
- Any failing forensic check blocks admission regardless of prior decisions.

## Deferred

- Decision storage, multi-reviewer quorum rules and expiry are deferred with the persistence layer.
