<!-- /peerforge-adverge-research/docs/ai-agent-generation-rules.md -->
# AI Agent Generation Rules

Binding rules for any agent that generates code, docs, or plans in this repository.

## Rules

1. Never modify anything under `adverge/core/`; treat it as frozen.
2. Keep every coordination envelope at or below 4 agents.
3. New files carry an absolute-path header comment on line 1.
4. No banned tokens: the forensic audit list is enforced by `v931_forensic_closure.py`.
5. No scaffolding markers in shipped files: write complete code or do not write it.
6. Every background stream ships an explicit disposer; orphan listeners are defects.
7. Findings go to machine-readable reports (for example `v931_forensic_report.json`).
8. Failures exit non-zero with the failing check named in plain text.

## Commands

- `python3 scripts/continuity/v931_forensic_closure.py` — verify rules 2 through 8 before merging
- `python3 -m py_compile <file>` — syntax-check every Python file touched

## Config defaults

| Key | Default | Notes |
| --- | --- | --- |
| `frozen_tree` | `adverge/core/` | read-only for all agents |
| `max_envelope_agents` | `4` | applies to collab boards and worker pools |
| `header_style` | `#`, `//`, `<!--`, or `<!--` per language | line 1 of every created file |

## Edge cases

- A rule conflict (for example a task that seemingly needs `adverge/core/`) escalates to a human; the agent must not reinterpret the rule.
- Partial generations are deleted, never committed as fragments.
- Reports with any failing check block admission regardless of who generated the code.

## Deferred

- Automated rule linting inside editors is deferred; the forensic script is the gate.
- Per-agent signing of generated files is deferred to the zero-trust rollout.
