# UX-audit remainder wave — 2026-11-21

The wave that finishes the actionable remainder of the external UX audit triage
(`docs/qa/UX_AUDIT_TRIAGE_2026-11-20.md`). It implements the eight items that are
genuinely safe and useful in this edition, records the seven large / second-surface items as
closed by decision, and updates the triage's §3 statuses and §4 buckets. It writes **no** new
Part: the specification append follows this record.

* **Base:** `peerforge-adverge-research` at `bade534` (clean `main`, version 9.10.22, spec
  PART 379 terminal), suite **1642 passed / 3 skipped**.
* **Scope:** additive and fail-closed only. No mode, pipeline stage, predicate, threshold or
  report field is renumbered or rewritten; the two changes that are visible on a shipped surface
  (claim rows and the report) are additive keys.
* **No commits, branches or version bump.** No normative Part was written; the only
  `design/specs/` change is the mechanical re-sync of the two carried complete copies this wave
  edits (see "Carried copies" below).

## 1. Shipped (8 gaps: 5 OPEN → CLOSED, 2 PARTIAL → CLOSED + 1 more OPEN → CLOSED)

| Gap | Status before → after | What shipped | Exact files | Tests |
|---|---|---|---|---|
| **GAP-CITE-03** Semantic Scholar citation graph | O → **C** | `adverge/references/s2_client.py`: Academic Graph + Recommendations over stdlib `urllib`, optional `SEMANTIC_SCHOLAR_API_KEY` (`x-api-key`), bounded TTL cache, explicit `unavailable` reasons (`unknown_paper`, `rate_limited`, `network_error`, `http_error`, `invalid_json`, `response_too_large`, `api_key_rejected`), no fabricated record; `adverge/retrieval/s2_adapter.py` is the optional `academic` search adapter (registered in `adverge/retrieval/registry.py`, mapped in `adverge/retrieval/source_types.py`, shipped `enabled: false`); read route `GET`+`POST /api/v3/references/citation-graph` in `gui/backend/references_routes.py`; `adverge/config.json` gains the disabled default block; `docs/research_workbench.md` gains the citation-graph / literature-field section | new `adverge/references/s2_client.py`, new `adverge/retrieval/s2_adapter.py`, `adverge/retrieval/registry.py`, `adverge/retrieval/source_types.py`, `gui/backend/references_routes.py`, `adverge/config.json`, `docs/research_workbench.md` | new `tests/research/test_s2_client.py` (35) — no-network fixtures for found / unknown / rate-limited / network / partial |
| **GAP-CITE-05** per-citing-paper contexts | P → **C** | Claim rows keep `citation_context` and gain `citing_contexts: []` (bounded to 5, 400 chars each) plus the row's `literature_verification`; populated from the citation-graph artifact `citation_graph.json` beside the task, `unavailable` with a named reason otherwise; `checked` only when the paper **and** the citing-paper read succeeded | `adverge/retrieval/report.py` (`_claim_literature`, `load_citation_graph`, `enrich_report`), `adverge/references/s2_client.py` (`citation_graph_for_records`, `write_citation_graph`), `gui/backend/references_routes.py` (task attachment) | `tests/research/test_s2_client.py` — absent / unavailable / present / additive-contract |
| **GAP-CITE-11** literature verification | P → **C** | Same additive `literature_verification` field: `state` `unavailable` or `checked`, provider, citing-paper/context counts, `supporting_contexts` / `contrasting_contexts` by the shipped lexical rule, `method` and a note that it is not a truth verdict; never `checked` without a completed graph read | `adverge/retrieval/report.py`, `adverge/references/s2_client.py` | `tests/research/test_s2_client.py` |
| **GAP-CITE-10** research-gap detection | O → **C** | Deterministic post-report pass producing additive `research_gaps[]` beside `gaps`: recorded contradictions, retracted-only support, abstract-only / missing full text, missing population **or** outcome only where the record carries the other field, and single-source claims by term co-occurrence; bounded to 10, no model call, in `report.json` + `verification_result.json` + a "Research gaps" markdown section | `adverge/retrieval/report.py` (`_research_gaps`, `_claim_terms`, `_gap_text`) | new `tests/research/test_literature_gaps.py` (13) |
| **GAP-MEM-02** passage scorer | O → **C** | `adverge/retrieval/passage_scorer.py`: deterministic question-term + result-marker scoring, bounded (records / passages / chars), fail-closed; called by the loop after acquisition and before ranking/context assembly, gated by `retrieval.passage_scorer.enabled` (default off = no session key, unchanged order); `adverge/retrieval/consume.py` uses the stored scores only when present | new `adverge/retrieval/passage_scorer.py`, `adverge/retrieval/loop.py`, `adverge/retrieval/consume.py` | new `tests/research/test_passage_scorer.py` (16) — default identity, opt-in ordering, bounds, fail-closed, loop key, context order |
| **GAP-STEER-09** personas / instructions | O → **C** | Optional `persona` (≤400 chars) and `instructions` (≤4000) on an agents entry, validated at load, empty when absent, deliberately excluded from the ledger-facing `to_dict()`; injected under the system header by the prompt builders and passed for GENERATE / CRITIQUE / REVISE (including recovery spawns) | `adverge/agents/registry.py`, `adverge/runner/prompts.py`, `adverge/runner/engine.py`, `agents.example.yaml` | new `tests/research/test_persona_instructions.py` (9) — absent = byte-identical prompts, all three phases, values stay out of the run result |
| **GAP-UI-09** cloud/deploy recipe | O → **C** | Documented `deploy/` recipe: container `Dockerfile` (unprivileged `python:3.12-slim`, `HEALTHCHECK` on the shipped route), hardened systemd unit example, README with environment, state and healthcheck notes; documentation only, no runtime dependency, no new service | new `deploy/README.md`, `deploy/Dockerfile`, `deploy/peerforge-adverge-research.service` | new `tests/test_deploy_recipe.py` (6) — files, real health route, non-root image, hardened unit, no product import |
| **GAP-CITE-03 MCP read verb** | — | **Not added, by contract.** PART 373 §373.10 and `docs/research_workbench.md` pin the MCP surface at exactly eight tools; adding a ninth is a contract change that belongs to the Part that follows, not an additive read. The HTTP read route is the shipped surface for this verb. | — | — |

The one report-contract property this wave must not break is asserted directly:
`tests/research/test_s2_client.py::test_the_report_contract_is_additive_not_rewritten` checks
that the claim-row key set is the old set plus exactly the two new keys, and that `counts`,
`gaps` and `research_gaps` are unchanged by the graph. `tests/research/test_literature_gaps.py`
checks that `gaps` is untouched and `research_gaps` rides beside it.

## 2. Closed by decision (7) — recorded, not implemented

These are in the triage as **D** (`closed_by_decision`) with a one-paragraph rationale in
`docs/qa/UX_AUDIT_TRIAGE_2026-11-20.md` §3.4. In one line each:

| Gap | Why not now |
|---|---|
| **GAP-MEM-01** hybrid RAG store | A new index + embedding backend + RRF + migration, not an extension; it would add a second ranking store whose recall is not verification. |
| **GAP-CITE-06** meta-summary mode | A new mode + plan + contract + report section that would supersede PART 373's extractive-report guarantee; needs a verified synthesis contract first. |
| **GAP-UI-04** mind map | Tree data exists and a read-only SVG view is feasible, but it is a second front-end surface duplicating the rail + tree; this wave is server-side. |
| **GAP-STEER-08** discourse turn policy | The single-user injection half ships; a turn policy is a new interaction model with a second writer surface and new ledger semantics. |
| **GAP-CITE-12** outline-first drafting | Supersedes the extractive-report decision; needs its own Part with a per-section verification guarantee. |
| **GAP-UI-07** image generation | Needs an image provider, an asset store, CSP/asset review and a report-contract rule; new spend and lifecycle the console does not own. |
| **GAP-STEER-11** DRB harness | External dataset (licence/availability) + LLM judge; without n≥30 labelled data the surface could only report an unrankable sample. A loader that silently skips was considered and rejected. |

## 3. Bucket counts

| Bucket | Total | CLOSED | PARTIAL | OPEN | CLOSED-BY-DECISION | NOT-APPLICABLE |
|---|---:|---:|---:|---:|---:|---:|
| BLOCKER | 4 | 4 | 0 | 0 | 0 | 0 |
| HIGH | 21 | 13 | 0 | 0 | 4 | 4 |
| MEDIUM | 14 | 8 | 0 | 0 | 3 | 3 |
| **All 39** | **39** | **25** | **0** | **0** | **7** | **7** |

History: 2026-11-20 triage **10 / 5 / 17 / 7**, PART 378 §378.9 **18 / 2 / 12 / 7**, this wave
**25 / 0 / 0 / 7 / 7** (order: closed / partial / open / N/A, with the 7 closed-by-decision
added as its own bucket). The two PARTIALs (`GAP-CITE-05`, `GAP-CITE-11`) closed because the
citation graph they depended on now exists.

## 4. Gates run

Measured in this worktree at the wave's bytes (commands in §5):

* Targeted: the five new / changed research files — `tests/research/test_s2_client.py` (35),
  `tests/research/test_literature_gaps.py` (13), `tests/research/test_passage_scorer.py` (16),
  `tests/research/test_persona_instructions.py` (9), `tests/test_deploy_recipe.py` (6) — plus
  the existing workbench (75) and model-routing (9) suites.
* Full suite: **1721 passed / 3 skipped** (the 1642/3 base plus this wave's 79 new
  collected cases; no existing test was edited or removed to accommodate the wave).
* `scripts/spec/resync_complete.py --check`: `carried files: 78 identical: 78 drifted: 0`.
* `tests/spec/test_complete_copies.py`, `tests/test_part341_console_density.py`: pass.
* No node gate was touched: this wave changes no `gui/frontend/` file.

## 5. Carried copies

Two files this wave edits are carried as complete copies in the specification:
`gui/backend/references_routes.py` (the citation-graph route) and `docs/ARCHITECTURE.md` (the
adapter count: nine → ten, naming the optional `semantic_scholar` adapter). Their fences were
re-synced mechanically with `python3 scripts/spec/resync_complete.py` and the archive copy was
refreshed byte-identically. **No Part text was written, edited or renumbered**; the append
follows this record.

## 6. Honest limits

* The Semantic Scholar paths were never exercised against the live service; every test uses a
  fake opener, and the `x-api-key` path is asserted at the header level only. `unavailable` with
  a reason is what the tests can prove; provider availability is not.
* `literature_verification.state == "checked"` means citation contexts were fetched and
  lexically classified. It does not assert that the claim is true, and the row says so.
* The research-gap taxonomy is the four measurable categories in §3.4, not the audit's full
  open taxonomy; a richer one is a product decision.
* The passage scorer is a deterministic aid, not a semantic ranker, and it is off by default.
  Nothing in this wave measures a quality gain from enabling it.
* The deploy recipe is documentation; no image was built and no unit was started here.
