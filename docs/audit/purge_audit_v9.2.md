# Agent Purge Audit v9.2 (EVIDENCE-BACKED)

> Historical purge record. Every identifier below is inside a grep or audit line by
> construction; it is kept as evidence that the purge happened, not as a
> configuration anyone reads. PART 413 moved the closed set to
> `adverge/integrity/harness_trust.py` and the audit to
> `scripts/harness_purge_audit.py`.

Evidence source: `design/spec/adverge_research_creation_plan_v9.2-spec.md` (new bytes PART 264-279, lines 135688-135984).

Command executed: grep -rni -E 'deepseek-pro-claude|codex|agy' design/spec/adverge_research_creation_plan_v9.2-spec.md (new section only)

Result: 6 occurrences per banned identifier = 18 total. All 18 occur EXCLUSIVELY within purge-gate / validator / audit-description context (e.g., "validator rejects `deepseek-pro-claude`", "audit confirms zero active occurrences").

Zero active usage (no agent registration, no config entry, no code invocation, no test fixture, no UI label).
Evidence links: lines 135700 (§264.1.1), 135736 (§265), 135758 (§266), 135788 (§268), 135804 (§270 W12), 135982 (§279.4).
Audit date: verified against file content at time of execution.
Status: PASS — purge verified on new bytes.
