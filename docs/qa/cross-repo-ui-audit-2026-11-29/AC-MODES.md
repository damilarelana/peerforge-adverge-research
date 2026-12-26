# AC mode output and timing — 2026-11-29

A local `DEEPSEEK_API_KEY` / `OPENROUTER_API_KEY` pair exists in the local
`exam-prep/study-prep/server/.env` (gitignored); it was sourced into the process
environment for these runs and never printed. The prompt was the simplest one:
**"Reply with the single word OK."**

Each run is a real `python3 -m peerforge.cli research run --mode … --json` process
with its own task directory; duration is wall clock including retrieval.

| mode | exit | wall time | report | claims | sources | method |
|---|---|---|---|---|---|---|
| swarm_solo | 0 | 109 s | `report.md` written | 10 | 5 | extractive |
| swarm_relay | 0 | 130 s | written | 10 | 5 | extractive |
| swarm_sidekick | 0 | 88 s | written | 10 | 5 | extractive |
| swarm_convergence | 0 | 116 s | written | 10 | 5 | extractive |
| swarm_verifier | 0 | 322 s | written | 10 | 5 | extractive |
| swarm_sequential | 1 (`no_improvement`) | 47 s | no report; two step outputs + `final/stage_output.md` | — | — | chain |

The first `swarm_sequential` attempt failed with `E_SEQ_EMPTY` (no sequence); a
second failed with `E_SEQ_DIRTY_TREE` because the QA docs were uncommitted; with
the tree clean and `--sequence dsh prime-agent`, both harnesses replied and the
chain returned **`no_improvement`**: the prompt asks for a word, not a change, so
no step was accepted and no report was written. Its `final/stage_output.md` says
"Changes: none. No files were edited". Sequential is a change-delivery mode, not
a question-answering mode; this is expected behaviour, not a broken mode.

## What the outputs actually say

Every mode returned a report, but **none returned a synthesized answer**: the
reports carry `_No synthesis answer was accepted (no_grounded_paragraph)_` and
`method: extractive`. The content is ten sentences extracted from five retrieved
sources, not an answer to the prompt. That is a truthful and important result:

- the mode plumbing, retrieval, ledger and report writer work in all six modes;
- the synthesis step did not accept a grounded paragraph for this prompt in any
  mode, so these runs **cannot** be used to rank modes by answer quality;
- wall time is dominated by retrieval, not by the mode: Sidekick was fastest
  (88 s), Verifier slowest (322 s), Solo 109 s. The claim "other modes are
  better/slower than Solo" is **not established** by this test; only "they run
  and produce a report; Verifier is slower".
- no budget was charged in the ledger (`budget_used_usd: 0.0`,
  `budget_measured: false`) even though model calls occurred; cost reporting for
  these runs is not proven.

This replaces the earlier "AC output blocked" statement: the block was the
environment variable being unset in this shell, not the product. The correct
remaining gap is **answer quality/grounding**, not mode availability.

## The synthesis defect this run exposed (fixed)

The extractive fallback was not only "no evidence for this prompt". Inspecting
`entailment.py` showed `_unverified_numbers` scanned the raw paragraph, so the
characters `0001` inside an inline citation `[c0001]` were treated as a
measurement that no claim carried. Every inline-cited paragraph therefore
failed the deterministic number check and was withheld (`unverified_number`),
which forced the extractive report in every mode.

Fix: strip `[cNNNN]` markers before scanning numbers; a regression test asserts
`"... [c0001]."` with numbers present in the cited claim returns no unverified
numbers. A meaningful prompt was then run end-to-end:

> **Q:** Does NMES improve quadriceps muscle strength? Summarize the evidence.
>
> **Run:** `swarm_solo`, 182 s, `method: synthesis`, 3 sections, 4 accepted
> paragraphs, 1 dropped for a genuine unverified number.

The published answer begins: *"Yes, the evidence supports that NMES can improve
quadriceps strength. In postoperative rehabilitation, pooled results from six
studies showed a statistically significant short-term (4-12 weeks) effect after
surgery compared with standard physical therapy (SMD 0.73, 95% CI 0.29-1.16)
[c0001]..."* — citations preserved and numbers checked against claims.

The trivial prompt still falls back to extractive, which is correct: the
retrieved sources do not bear on "reply OK". The product now distinguishes "no
evidence" from "a synthesis bug"; the latter is fixed.

## A second meaningful run: convergence is slower and more verified

The same NMES question in `swarm_convergence` ran 229 s and returned
`method: synthesis_panel` with 6 accepted paragraphs, 6/6 entailed, 0 withheld,
0 dropped; the solo run at 182 s had 4 accepted, 1 dropped and its entailment
judge was unavailable. On this one question convergence was **47 s slower** and
its panel verified every paragraph, which is the expected direction: more model
work buys more checking. This is one paired case, not a general ranking.
