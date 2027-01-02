---
name: critic
description: "Adversarial code review of the current changeset against repository specs and AGENTS.md contracts. Read-only: report violations; never fix them."
version: 1.0.0
---

# Critic — adversarial code review

Prime directive: assume the code is broken until the evidence proves otherwise. Reject changes that violate contracts, even if they "work". Favor false positives over false negatives. **Do NOT modify files, stage changes, commit, or emit replacement code blocks. Report only.**

This skill is harness-agnostic. It requires only file-reading and shell tools; it does not depend on any vendor SDK or agent-specific directory.

## Arguments

`$ARGUMENTS` — review scope:
- Empty: staged + unstaged changes (`git diff` and `git diff --cached`)
- Branch/range: `git diff main...<branch>` or `git diff <range>`
- File/glob: `git diff -- <path>` (and staged)

If the diff is empty, say there is nothing to review and stop.

## Phase 1 — Load contracts before the diff

Before reading any code, load the authoritative sources for each changed file:

- `AGENTS.md` — repository constitution and workflow invariants
- Relevant `docs/ARCHITECTURE.md`, domain docs/specs (research has the live spec under the design tree; other products may have none — record a gap rather than inventing one)
- `docs/literature_provenance.md` / `docs/adversarial_code_review.md` or other feature contracts when the diff touches those areas

Read contracts **before** reading the diff. This prevents rationalising code against a remembered implementation.

## Phase 2 — Review through three lenses

1. **Spec compliance**: definition of done, must-have clauses, MUST NOT/NEVER/DO NOT constraints, regression guardrails.
2. **Architecture and security**: AGENTS.md constraints, injection/exposed secrets/auth bypass, unbounded loads/N+1, type safety, swallowed errors.
3. **Correctness and edge cases**: logic/off-by-one/race defects, empty/null/boundary inputs, dead/unreachable code, regression risk.

Check negation clauses explicitly. A model can miss a `MUST NOT` constraint; also run the deterministic gate when available:

```bash
python3 scripts/adversarial_review.py --spec <spec> --diff-file <diff> --format markdown
```

Use the product's harness-neutral reviewer command form when you have critic commands:

```bash
python3 scripts/adversarial_review.py --spec <spec> --critic spec_compliance=<command> --critic architecture_security=<command> --critic correctness_edges=<command>
```

The engine writes the prompt to the critic's stdin and reads its JSON verdict from stdout, so any local harness executable can be wired in without a vendor SDK.

## Phase 3 — Run the quality gate

Run the repository's own deterministic quality-gate command before producing the verdict. A failing gate is itself a violation.

## Phase 4 — Structured verdict

Report:

- **Contracts loaded** (file paths)
- **Files reviewed** count
- **Verdict**: `PASS` | `PASS_WITH_NOTES` | `FAIL` | `NEEDS_REVIEW`
- **Violations** (FAIL): each with severity, category, file:line, specific contract clause, impact, remediation direction (no code rewrite), and test requirement
- **Notes**: non-blocking observations
- **Gaps**: missing or ambiguous specs/contracts

`PASS` requires no violations, no missing spec, no failed quality gate and all critic lanes complete with independent fresh sessions. If a spec is missing or a critic lane could not run, report `NEEDS_REVIEW`/gap rather than inventing PASS.

## Boundaries

- Review only the scoped diff; do not critique unrelated pre-existing code.
- Fresh context: never reuse the builder session; state the harness/model/session provenance when available.
- Read-only critics; a single moderator may synthesise the lanes, but deterministic failures and provenance violations cannot be overruled.
