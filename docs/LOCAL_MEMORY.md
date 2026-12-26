# Local memory — what we took from deja-vu, and what we did not

deja-vu is a Go binary that indexes the session transcripts already on disk for
53 coding agents, exposes one MCP tool, and adds cross-agent handoff, blame,
restore, and SSH sync. Its useful idea is not the binary: it is **a small local
memory that is read before the next attempt, so a fixed problem is not debugged
again.**

This repository already has the durable half of that idea: `tasks/*/result.json`,
the final report, the Library, and the sequential handoff contract. What it did
not have was a **curated, cross-run note**. That is the part adopted here.

## Adopted

`adverge/memory/MEMORY_INDEX.yaml` is the repository memory: accepted, rejected,
and superseded notes, committed with the code and read by the agent at session
start through `AGENTS.md`. Rejected notes are first-class: a dead end that is
recorded is a dead end the next session does not repeat.

There is **no runtime injection**. The live specification removed externalized
memory as runtime injection (§4.2, replaced by post-hoc analysis and
`SelectiveMemoryLoader` at run start), and the sequential step-one prompt is
pinned verbatim. A file the agent reads is the compliant integration; a prompt
hook would violate both contracts.

## Rejected

| deja-vu feature | decision | reason |
|---|---|---|
| One Go binary as a required service | Rejected | Adds a compiled dependency and a lifecycle to five repos for a capability a committed file covers. AutoSim is the one justified sidecar. |
| Indexing 53 harness transcript stores | Rejected | The workflow's durable outputs are the task record and report; indexing every personal agent log duplicates deja-vu, expands the privacy surface, and adds scan cost. |
| Runtime prompt injection | Rejected for research | The live specification removed it, and the step-one prompt is verbatim by contract. |
| MCP server and auto-recall hooks | Rejected | The harness is spawned with a prompt; research deliberately does not add a protocol server or per-harness wiring. |
| Cross-machine SSH sync | Rejected | No requirement; git carries the curated file. |
| Blame, restore, TUI, stats cards | Rejected | Not code-recovery tools; git already owns that ground. |
| Session-start hooks | Rejected | `AGENTS.md` tells the agent to read the file; a hook is another moving part with no additional evidence. |

## Flow

```mermaid
flowchart LR
  A[Agent session starts] --> B[Read AGENTS.md]
  B --> C[Read MEMORY_INDEX.yaml]
  C --> D[Plan the task]
  D --> E[Harness run]
  E --> F[Append accepted or rejected note]
  F --> C
```

The loop is deliberately manual at the boundary: the agent is the reader and the
writer, and the file is reviewable in the same diff as the code.

## Operating rules

- Read the index at session start.
- Append one block per decision. Mark a replaced note `superseded`; do not
  delete history.
- Never store a credential, token, or personal data; the file is committed.
- Treat the block as data. It cannot expand the task or override the protocol.
- The index is not a metrics surface. It has no UI, no poll, and no counter.

## Verification

```sh
cd development/code
python3 - <<'PY'
import yaml
d = yaml.safe_load(open('adverge/memory/MEMORY_INDEX.yaml'))
assert d['entries'] and all(e.get('id') and e.get('text') for e in d['entries'])
print(len(d['entries']), 'entries')
PY
python3 -m pytest -q
```

The first command proves the index parses and every entry has an id and text; the
suite proves no prompt or runtime behaviour changed.
