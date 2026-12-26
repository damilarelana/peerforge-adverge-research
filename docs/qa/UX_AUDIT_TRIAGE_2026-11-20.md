# UX Audit Triage — *Auto-Research Tools & Platforms: UI/UX Pattern Audit* (PeerForge Adverge v9.10)

| | |
|---|---|
| **Document** | `docs/qa/UX_AUDIT_TRIAGE_2026-11-20.md` |
| **Triage date** | 2026-11-20 |
| **Audit triaged** | `design/specs/archive/improvement-plans/Auto-Research_UX_Audit_PeerForge_v9.10.pdf` — audit dated 2026-11-19, PDF v1.0, 61 pp., 14 tools (8 OSS + 6 commercial), author "Principal UX Architect" |
| **Build verified** | `peerforge-adverge-research` at `HEAD 41a3636` (2026-11-20 00:23), version **9.10.18**, spec **PART 375 terminal**, PART 373 = the research workbench |
| **Scope** | Read-only triage. No product code, test, spec or frontend file was changed by this task. The only file created is this document. |
| **Test suites** | **Not run** (per task instruction). Evidence is code/tests/docs reading and grep, not an execution result. |

The worktree at verification time carried uncommitted QA fixes from another workstream
(`gui/frontend/ask-composer.js`, `research-panel.js`, `i18n.js`, `shell.js`, `main.py`, several
tests). Line numbers below are against the **current working tree**, not committed `HEAD`.

> **Status update, 2026-11-21.** The disposition in §3 and the buckets in §4 were
> re-measured by the wave that followed this triage. The §3 status cells now name the
> current state, §3.4 records the seven items closed by decision, and
> `docs/qa/UX_AUDIT_2026-11-21_REMAINDER.md` is the wave record (shipped items, files,
> tests, counts). The scope note above is history: *this* triage was read-only, and the
> 2026-11-21 wave shipped code.

---

## 1. Staleness verdict — the audit is stale; read this before acting on any gap

**The audit is one wave behind the build it audits.** It is not a fresh statement of the tree,
and most of its BLOCKER/HIGH findings are already closed.

Evidence:

1. **The audit says so itself.** §21.4 ("PeerForge Spec Bounded by Attached Excerpt"): *"The gap
   analysis is bounded by Parts 1 through 56 visible in the attached v9.10 specification
   excerpt."* The current spec is at **PART 375**; the Part that closes the audit's own gap list,
   **PART 373**, is far outside the excerpt the audit could see. The audit asks the reader to
   cross-check every gap against the full spec — this document does that.
2. **The Part that closes the gaps landed after the PDF was produced.** The PDF was created
   2026-11-18 21:20:14 WAT (`pdfinfo`). PART 373 landed in commit `b101091`
   2026-11-18 22:49:08 +0100 ("feat(research): PART 373 — the research workbench, plan,
   provenance, steering and MCP"), followed by fixes in `b06fe27`/`87835de` (9.10.9) and later
   waves to 9.10.18. The audit therefore reviewed the pre-workbench design.
3. **PART 373 names the audit's gap IDs and records their closure.** `PART 373 §373.1` ("The gap
   register, closed") maps `GAP-CITE-01`, `GAP-STEER-01`, `GAP-STEER-02`, `GAP-UI-01`, `GAP-UI-02`
   and `GAP-STEER-03` to sections and tests (`T373-01..T373-29`); `§373.6.3` also ships the
   audit's structured-table item (`GAP-CITE-04` / plan id `GAP-OUTPUT-01`).
4. **Several audit premises no longer match the shipped design.** The audit says the backend is
   "FastAPI-only"; `gui/backend/main.py:5` says *"No web framework is used"* (stdlib router). It
   says the CLI "always routes through the daemon (localhost:8765)"; `adverge/retrieval/cli.py:15`
   runs the loop in-process on port 8593 by default. It names `context_compressor.py`,
   `SelectiveMemoryLoader`, `episodic.db`, `verification_result.json` per-draft metrics and a
   `contracts/critique.md` JSON contract — none of those code paths exist in this tree (§6).

**Consequence for the reader:** the remaining actionable set is much smaller than the audit's
39-gap roadmap suggests. The audit's severity/effort labels are retained in the tables below as
*audit* labels, not as this triage's recommendation.

**Severity discrepancy inside the audit:** §1.1 labels `GAP-UI-01` **HIGH** while §19.1 Table 2
lists it as **BLOCKER** (and §1.1 labels `GAP-UI-02` HIGH, consistently with Table 3). This
triage uses Table 2–4 as canonical: **4 BLOCKER, 21 HIGH, 14 MEDIUM, 0 LOW = 39 gaps**. The
duplicate `GAP-UI-06` ("per-snippet source attribution") is the same gap as `GAP-CITE-01` and is
counted once in the disposition but kept as its own row so no audit ID is silently dropped.

---

## 2. Method

1. Extracted the PDF with `pdftotext -layout` to `/tmp/ux-audit-check.txt` and confirmed it is
   byte-identical to the existing extraction `/tmp/qa-final/ux-audit.txt` (3,099 lines). The
   in-text audit date (2026-11-19) and the PDF creation date (2026-11-18 21:20 WAT) are noted in §1.
2. Enumerated the complete gap set from §1.1 (top five), §19.1–19.3 (Tables 2–4), and the
   per-tool "Gaps in PeerForge v9.10" callouts (§4.6–§17.5); deduplicated repeats (the same
   BLOCKER appears in the executive summary and in up to five per-tool sections) into **39 unique
   IDs**.
3. Verified each gap against the **current tree only**: `design/specs/adverge_research_creation_plan_v9.10-spec.md`
   (PART 373, 374, 375 and the Parts the gaps name), `adverge/retrieval/`, `adverge/references/`,
   `adverge/agents/`, `adverge/runner/`, `gui/backend/`, `gui/frontend/`, `tests/`, `docs/`.
   Evidence is `path:line` for the implementation plus named tests where a test exists. Absence
   is evidenced by a grep over the tree, not by assumption.
4. Status definitions used:
   * **CLOSED** — the user-facing capability the gap names is shipped, with code + a test or a
     documented contract; caveats are named, not hidden.
   * **PARTIAL** — a real part of the capability shipped; a specific, named piece is missing.
   * **OPEN** — the capability is absent (the audit's named module may be stale; the fix is
     re-scoped to the current tree in the last column).
   * **NOT-APPLICABLE** — the finding contradicts the shipped design (the named module/contract
     does not exist, the claim is factually wrong for this build, or the item is a duplicate).
5. No test suite, browser, or server was run. When a test file is cited, the citation is to the
   test **source** (name at a line), not to a passing run. `PART 373 §373.22` records the suite at
   `51 passed` at the Part's terminal bytes; that claim was not re-executed here.

---

## 3. Disposition of all 39 gaps

Status key: **C** = CLOSED, **P** = PARTIAL, **O** = OPEN, **N/A** = NOT-APPLICABLE, **D** = CLOSED-BY-DECISION (recorded, not implemented; §3.4).

### 3.1 BLOCKER gaps (4) — all four closed

| Gap | Sev | Spec Parts | Effort | Status | Evidence in current tree | Smallest remaining fix |
|---|---|---|---|---|---|---|
| **GAP-CITE-01** | BLOCKER | 3.4, 3.7, 7, 10 | L | **C** | `adverge/retrieval/report.py:186-213` builds `claim_source_map` (exact `text_span`, `source_id/url/title`, `verification_status`, `citation_context`, `span_basis` + SHA-256); `:280` `build_report`; `:477` `find_claim`; `gui/frontend/research-workbench.js:246` renders `<button class="pf-claim-pill">`, `:264` reads the same map; routes `gui/backend/research_ux_routes.py:247,260,296`; tests `tests/test_part373_research_workbench.py:129` (exact spans), `:142` (retracted→contradicted), `:167` (all four artifacts written atomically), `:177` (claim by id/position) | none. Caveat: the report is **extractive** (every finding is a sentence from a retrieved record), so there is no synthesis pass to verify; the pills are correct by construction (PART 373 §373.6.1, residual risk R1). |
| **GAP-STEER-01** | BLOCKER | 3.6, 8, 21 | M | **C** | `adverge/retrieval/plan.py:88-139` `clarifying_questions` (1–4 questions, each with `default` and `why`; a caller-supplied answer is not re-asked); `:195` `validate_plan`; route `gui/backend/research_ux_routes.py:63` `h_research_plan` (400 by field name); composer `gui/frontend/ask-composer.js:1493` `requestPlan` → `POST /api/v3/research/plan`, `:1397` `fillPlan`, `:1441` "Approve and run"; tests `tests/test_part373_research_workbench.py:30,43,52,63,71,237` | none. The plan is approved before `/research/ask` rather than inserted inside Ingestion, which is the same user-visible gate the audit asked for. |
| **GAP-STEER-02** | BLOCKER | 8, 9, 10, 10.6 | L | **C** | `adverge/retrieval/steering.py:46` `request`, `:87` `take`, `:99` `mark_applied`, `:110` `record_interventions`; `adverge/retrieval/loop.py:376` `_apply_steering`, `:384` `steering.take`, `:503` applied before a round's queries are built; route `gui/backend/research_ux_routes.py:93` `h_research_steer` (409 `not_running` after terminal, note "applied at the next round boundary"); composer `gui/frontend/ask-composer.js:1300` inject control, `:1305` label "Inject follow-up", `inject()` posts `/api/v3/research/steer`; tests `tests/test_part373_research_workbench.py:188,198,205,253,359` | none. Caveat: injection is applied at a **round checkpoint**, not by pausing an in-flight request; it is recorded in the session + `research_interventions.jsonl` + trace, not via a new SSE event. |
| **GAP-UI-01** | BLOCKER (audit §1.1: HIGH) | 13, 45, 13.8 | M | **C** | `gui/backend/mcp_routes.py:46` `TOOL_NAMES` (8: `research_run/status/sources/evidence/context/report/tree/stop`), `:274` `h_mcp` JSON-RPC 2.0 (`initialize` 2024-11-05, `tools/list`, `tools/call`), `:284` initialize names the loopback/no-separate-auth boundary, `:310` `POST /mcp`; mounted at `gui/backend/main.py:584-590`; tests `tests/test_part373_research_workbench.py:281,294,706`; `docs/research_workbench.md` §MCP | none for the surface. Its STDIO/SSE delivery is the separate `GAP-UI-10` (still open); the shipped surface is bounded, loopback-only HTTP. |

### 3.2 HIGH gaps (21) — 13 closed, 0 partial, 4 not applicable, 0 open, 4 closed-by-decision

| Gap | Sev | Spec Parts | Effort | Status | Evidence in current tree | Smallest remaining fix |
|---|---|---|---|---|---|---|
| **GAP-UI-02** | HIGH | 8, 10.6, 11.3, 13 | M | **C** | `adverge/retrieval/request.py:41` `RUN_MODES = ("live","background","auto_kill")`; `adverge/retrieval/session.py:201,225`; `adverge/retrieval/loop.py:340` `_auto_kill_seconds`, `:351-372` checkpoint mode switch recorded as an intervention, `:487-493` auto-kill check, `:575` halt reason `auto_kill`; route `gui/backend/research_ux_routes.py:114-134`; composer run-mode option `gui/frontend/ask-composer.js:1390`; tests `tests/test_part373_research_workbench.py:98,109,404` | none. Caveat: persistence is the task directory + a detached child, not the audit's "SQLite session replay"; there is no `PF_MAX_CONCURRENT_SESSIONS` (PART 373 R3 records `live` vs `background` as console-follow, same engine). |
| **GAP-CITE-02** | HIGH | 13, 45 | S | **C** | Three tiers are shipped under different names: answer+claims `gui/backend/research_ux_routes.py:247` `h_research_report` (report JSON embeds `sources` and `claim_source_map`), per-source raw record `:236` `h_research_evidence` → `adverge/retrieval/workbench.py:127` `node_evidence` (record + exact span + artifacts), paginated context/source list only through MCP `gui/backend/mcp_routes.py:186-209`; tests `tests/test_part373_research_workbench.py:227,281` | none at capability level. The audit's literal routes `/api/v3/result/{id}/sources` and `/context` do not exist; raw context is reachable over HTTP inside `evidence` and over MCP as paginated `research_context`. If literal parity matters, add two thin aliases in `research_ux_routes.py`. |
| **GAP-CITE-03** | HIGH | 13, 43, 45, 48.1 | M | **C** | `adverge/references/s2_client.py` (Academic Graph + Recommendations over stdlib urllib; optional `SEMANTIC_SCHOLAR_API_KEY` sent as `x-api-key`; bounded TTL cache; explicit `unavailable` reasons; no fabricated record); `adverge/retrieval/s2_adapter.py` is the optional search adapter, loaded by `adverge/retrieval/registry.py` and mapped into `source_types.ADAPTERS["academic"]` (shipped `enabled: false`, so the academic type is unchanged without it); read route `GET/POST /api/v3/references/citation-graph` in `gui/backend/references_routes.py`; no-network tests `tests/research/test_s2_client.py` (34). | none. The MCP tool list was **not** extended: PART 373 §373.10 pins the eight tools and `docs/research_workbench.md` documents that count, so a ninth verb is a contract change for the Part that follows, not an additive read. |
| **GAP-CITE-04** | HIGH | 3.4, 7, 10 | M | **C** | `adverge/retrieval/plan.py:39` `OUTPUT_FORMATS = ("prose","table","both")`, `adverge/retrieval/report.py:280` `build_report(output_format)`, `adverge/retrieval/report.py:344-357` "Extracted table" with claim/source/evidence/retracted/verification columns; validated in `adverge/retrieval/plan.py:39`, `adverge/retrieval/request.py`, written into the request; composer output control `gui/frontend/ask-composer.js:1390`; test `tests/test_part373_research_workbench.py:160` | none. This is PART 373's `GAP-OUTPUT-01`, the same capability. |
| **GAP-STEER-03** | HIGH | 6, 13.5, 48.1 | S | **C** | `adverge/retrieval/source_types.py` closed vocabulary + `adapters_for`/`validate`; filter applied before fan-out `adverge/retrieval/loop.py:330-340`, unavailable selection halts `source_types_unavailable` at `:472`; composer has seven source-type controls `gui/frontend/ask-composer.js:1390`, i18n `research.source.*`; tests `tests/test_part373_research_workbench.py:81,91,359,384,548` | none. |
| **GAP-STEER-04** | HIGH | 3.1, 8 | M | **C** | Optional `phase_models` map over `generate`/`critique`/`revise`/`verify`: resolution is `phase_models[phase]`, else `reasoning_model` for critique/verify, else the cell's normal route; only the model on the same provider changes; the registry refuses an unknown phase name, an empty model and an over-long id at load; `agents.example.yaml` and `docs/providers.md` document the order; tests `tests/test_part373_model_routing.py` (9). | none. See PART 378 §378.5. |
| **GAP-STEER-05** | HIGH | 8, 26 | M | **C** | Plan approval is a first-class pre-run gate: `adverge/retrieval/plan.py:195` `validate_plan` increments `version` once and refuses unknown fields; approved plan is written to the request as `plan` (`adverge/retrieval/request.py:98-99`) and copied to the session as `plan` + `plan_version` (`adverge/retrieval/pipeline_hook.py:93-100`); composer approval `gui/frontend/ask-composer.js:1441`; tests `tests/test_part373_research_workbench.py:52,588` | none. The gate sits before `/research/ask` (pre-run approval) rather than inside Ingestion; the user decision the audit asked for is shipped. |
| **GAP-CITE-05** | HIGH | 3.7, 43, 46 | M | **C** | Claim rows keep the shipped `citation_context` (`supporting`/`contrasting`) and now carry two additive fields: `citing_contexts: []` and `literature_verification: {state: "unavailable" or "checked", reason, provider, counts, method}` (`adverge/retrieval/report.py`). They are populated from the S2 citation-graph artifact `citation_graph.json` beside the task when present, and `unavailable` with a named reason when not; `adverge/references/s2_client.py` is the graph client; tests `tests/research/test_s2_client.py` (absent/unavailable/present/contract). | none. `checked` means the provider's citation contexts were fetched and lexically classified; the row's `method`/`note` say it is not a truth verdict about the claim. |
| **GAP-MEM-01** | HIGH | 13, 43, 45, 48.2 | L | **D** | **Closed by decision (2026-11-21).** No vector store, FTS5 index or `episodic.db` exists in this tree, so 'extend the hybrid store' is really 'build an index, an embedding pipeline, RRF fusion and a config gate' — a new capability whose failure mode (confident recall over unverified text) is exactly what the shipped extractive report avoids. | see §3.4. Reopens only with a named product requirement for semantic recall, an embedding backend and a measured recall/latency budget. |
| **GAP-MEM-02** | HIGH | 37, 48.1 | M | **C** | `adverge/retrieval/passage_scorer.py` is a deterministic, bounded term/result scorer called from `adverge/retrieval/loop.py` after acquisition and before ranking/context assembly. It is config-gated (`retrieval.passage_scorer.enabled`, default off: no session key and no order change) and fail-closed (never raises; `apply` returns the records unchanged with a named reason). `adverge/retrieval/consume.py` uses the stored scores only when present; tests `tests/research/test_passage_scorer.py` (16: default identity, opt-in ordering, bounds, loop key, context order). | none. It is a retrieval aid, not a new store: no index, no embedding, no second ranking store. |
| **GAP-UI-03** | HIGH | 15 | L | **N/A** | The single static no-build console is the shipped design (`gui/frontend/` — no `package.json`, no Next.js build; PART 15 is the console contract). The audit's observation is factually correct but describes a design choice, not a defect. | None. A second Next.js frontend would duplicate the surface; not recommended (see §6–§7). |
| **GAP-STEER-06** | HIGH | 3.1 | S | **C** | Optional `reasoning_model` on an agents entry: `` is the documented fallback to the cell's normal route; when set it is used by CRITIQUE and VERIFY only, and the VERIFY command receives it as `PEERFORGE_MODEL` only when declared; registry validation, `to_dict` serialisation, `agents.example.yaml` and `docs/providers.md` are updated; tests `tests/test_part373_model_routing.py` (9). | none. See PART 378 §378.5. |
| **GAP-STEER-07** | HIGH | 6, 7.2 | S | **N/A** | The shipped critique path is not a JSON-schema contract: `adverge/contracts/` holds only `generate.md` and `sequential_handoff.md` (no `critique.md`); `adverge/runner/prompts.py:123-134` parses `OBJECTION:` marker lines and returns `[]` for `NO_OBJECTIONS`, never failing on JSON shape; `adverge/subsystems/critique_validator.py` validates prose length/STE, not JSON. | None in this design — there is no schema gate to bypass. If a JSON contract is later shipped, a defensive parser + explicit `bypass_json_validation` config key is the right shape; not now. |
| **GAP-CITE-06** | HIGH | 3, 3.4 | L | **D** | **Closed by decision (2026-11-21).** A meta-summary mode is a new mode + plan + contract + report section, and it would supersede PART 373's extractive-report decision (residual R1): the report's guarantee is that every finding is a source sentence, so a synthesis pass must carry its own verification contract first. | see §3.4. Reopens with a verified synthesis contract (most naturally with GAP-CITE-12). |
| **GAP-CITE-07** | HIGH | 42 | M | **N/A** | The audit's premise — "the observation layer records per-task metrics" — does not hold: PART 42 is spec-only in this edition. `adverge/knowledge/` contains `evidence_dependency.py` and `__init__.py` only; no `extractor.py`, no `observations/` store. | None to "extend". If sample-size/study-design surfacing is wanted, add it additively to the shipped provenance surfaces (`claim_source_map` rows / `SourceRecord` quality fields, `adverge/retrieval/contract.py:7-33`) instead of the absent observation schema. |
| **GAP-MEM-03** | HIGH | 48.2 | P | **C** | The curated shelf persists a library, and the missing half now ships: a bounded `saved_searches` section in the existing shelf index (`adverge/references/curated.py`; 50 bookmarks, 500-char query, idempotent by query, seven documented filter keys), five routes under `/api/v3/references/search/*`, and a strip in `gui/frontend/sources-workspace.js`; tests `tests/research/test_research_closure.py` (5 added). | none. See PART 378 §378.6. |
| **GAP-CITE-08** | HIGH | 48.1 | S | **C** | `adverge/references/doi.py` resolves a DOI through Crossref (metadata) and Unpaywall (best legal open-access location): bounded TTL cache beside the shelf, optional contact address from `references.unpaywall_email` then the environment, explicit `unavailable` reasons, and a URL only when a provider sent a well-formed one; route `POST /api/v3/references/doi` in `gui/backend/references_routes.py`; tests `tests/research/test_doi_resolver.py` (15 test functions, 22 collected cases). | none. See PART 378 §378.2. |
| **GAP-MEM-04** | HIGH | 8, 55.2 | M | **N/A** | `adverge/subsystems/context_compressor.py` does not exist (grep → nothing), nor does `adverge/memory/compactor.py`; the research loop's context bound is `adverge/retrieval/consume.py:15` `BLOCK_CHARS = 8000` + the untrusted envelope. There is no single-layer compressor to extend. | None to "extend". The loop is 3 rounds and consumes bounded evidence; if long-horizon compaction is wanted it is a new capability, not this gap's fix. |
| **GAP-UI-04** | HIGH | 3.5, 10.2 | L | **D** | **Closed by decision (2026-11-21).** The tree data already exists (`GET /api/v3/research/tree`), so a read-only SVG view is technically feasible; it was still not added because it is a second front-end surface (a renderer plus DOM/claims tests and a `research-workbench.js` carried-copy resync) that would duplicate the shipped rail + tree progressive disclosure, and this wave is server-side. | see §3.4. Reopens with a named UI requirement: render the existing tree JSON as read-only SVG with no new state store and no new route. |
| **GAP-STEER-08** | HIGH | 3.2, 9, 10.6 | L | **D** | **Closed by decision (2026-11-21).** The single-user half is shipped (`GAP-STEER-02` injection at a round checkpoint); a discourse/turn policy is a new interaction model with a second writer surface, an ordering/conflict rule and new ledger semantics — not a fix to the loop. | see §3.4. Reopens with a multi-agent conversation contract (ordered turns, a writer lock, interleaving tests). |
| **GAP-UI-05** | HIGH | 45 | S | **C** | `report.cards()` is a fixed-key projection (`CARD_KEYS`: number, source_id, title, authors, source, verification, url, evidence_level, citation_count) over the report the run already produced; bounded to 40 cards and 3 authors, an `http(s)` URL or empty; route `POST /api/v3/research/cards` (and `format: "cards"` on the report read); the workbench renders a `pf-paper-card`; tests `tests/test_part373_research_workbench.py` (key set, field bounds, route, render). | none. See PART 378 §378.7. |

### 3.3 MEDIUM gaps (14) — 8 closed, 0 partial, 3 not applicable, 0 open, 3 closed-by-decision

| Gap | Sev | Spec Parts | Effort | Status | Evidence in current tree | Smallest remaining fix |
|---|---|---|---|---|---|---|
| **GAP-MEM-05** | MEDIUM | 42 | S | **N/A** | No observation layer exists (see `GAP-CITE-07`); there is no observations schema to add a TLDR to. | None to "extend". If a per-source summary is wanted, add `tldr` to `SourceRecord`/report source rows (additive), not to the absent observation YAML. |
| **GAP-CITE-09** | MEDIUM | 43 | S | **C** | `SourceRecord.citation_count: Optional[int] = None` (None means the provider reported no count, never 0; a reported 0 stays 0); OpenAlex maps `cited_by_count`, other adapters leave `None`; `merge` keeps the highest reported value; the report source row carries it and the evidence drawer prints an em dash for absence; tests `tests/test_part373_research_workbench.py` (default None, OpenAlex 42/0, Crossref None, row/merge/drawer). | none. See PART 378 §378.3. |
| **GAP-CITE-10** | MEDIUM | 46.1.5 | M | **C** | `adverge/retrieval/report.py::_research_gaps` is a deterministic post-report pass writing an additive `research_gaps[]` beside `gaps`: recorded contradictions, claims whose only support is retracted or abstract-only (missing full text), claims no other retrieved record corroborates (term co-occurrence), and a missing population/outcome field only where a record carries the other one. Bounded to `MAX_RESEARCH_GAPS = 10`, no model call; carried in `report.json` and `verification_result.json` with a Research-gaps markdown section; tests `tests/research/test_literature_gaps.py` (13). | none. The taxonomy is deliberately the four measurable categories above; a richer one is a product decision, not a missing code path. |
| **GAP-STEER-09** | MEDIUM | 3.1 | S | **C** | Optional `persona` and `instructions` on an agents entry (`adverge/agents/registry.py`; validated and bounded, empty when absent, deliberately absent from the ledger-facing `to_dict()`), injected under the system header by `adverge/runner/prompts.py` and passed for GENERATE/CRITIQUE/REVISE by `adverge/runner/engine.py`; documented in `agents.example.yaml`; tests `tests/research/test_persona_instructions.py` (9: absent = byte-identical prompts, all three phases, values stay out of the run result). | none. `persona`/`instructions` are operator data; they are not retrieved content and are never written into a draft. |
| **GAP-UI-06** | MEDIUM | 3.4, 10 | L | **N/A** | Duplicate of `GAP-CITE-01` (the audit says so explicitly), which is closed: pills + claim map ship. | None; see `GAP-CITE-01`. |
| **GAP-CITE-11** | MEDIUM | 3.7, 46 | M | **C** | Per-claim grounding was already verified (`verification_status`, exact span, retraction); the literature-side pass now ships as the additive `literature_verification` field on every claim row, populated only from a citation-graph read and `unavailable` with a reason otherwise — never claimed as checked without data (`adverge/retrieval/report.py`, `adverge/references/s2_client.py`); tests `tests/research/test_s2_client.py`. | none. `refutation_not_run` remains the run-artifact statement for the mandatory refutation round; this field is a citation-context lookup, not a replacement for it. |
| **GAP-MEM-06** | MEDIUM | 8, 55.2 | S | **N/A** | Sub-feature of `GAP-MEM-04`; `plan_keep_back` exists nowhere (grep → nothing) because the compactor it belongs to does not exist. | None; see `GAP-MEM-04`. |
| **GAP-UI-07** | MEDIUM | 7, 15 | M | **D** | **Closed by decision (2026-11-21).** Image generation needs an image provider, an asset store, a CSP/asset review and a contract rule for visualisation opportunities; that is new spend and a new asset lifecycle the single static console does not own. | see §3.4. Reopens with a provider contract, an asset store and a CSP policy. |
| **GAP-STEER-10** | MEDIUM | 3.3 | S | **C** | `breadth` is one integer in `1..8` with `DEFAULT_BREADTH = 8` (the planner's own ceiling, so the default is the identity); the request record resolves an explicit field, then an approved plan answer, then the default; the loop caps the round's planner queries before steering is added and can only narrow; plan question, composer control and both locale keys ship; tests `tests/test_part373_research_workbench.py` (validation, plan answer, request round trip, default fan-out, real loop cap, composer keys). | none. See PART 378 §378.4. |
| **GAP-UI-08** | MEDIUM | 14 | S | **C** | CLI runs the loop **in-process** and writes the artifacts: `adverge/retrieval/cli.py:15` ("runs the loop in this process"), `:586` `_run_task`, `:1163-1180` `export` writes `report.md`/`report.pdf`/`report.json`/`claims.json`; documented in `docs/research_loop.md` ("the loop then runs in this process") and `docs/research_workbench.md` §CLI. Default port is 8593, not the audit's 8765. | none. `export` is the file-artifact path; the loop writes `report.md` for every terminal phase (`report.py:436`). |
| **GAP-STEER-11** | MEDIUM | 48.4 | M | **D** | **Closed by decision (2026-11-21).** A DRB/RACE harness is external data plus an LLM judge; the repository does not ship the dataset, its licence/availability is an operator decision, and without n≥30 labelled data a benchmark surface could only report an unrankable sample (the same limit `MODEL_COMPARISON_2026-11-20.md` records for its single run). A loader that silently skips when the dataset is absent was considered and rejected as a benchmark surface whose value depends on data the repo cannot supply. | see §3.4. Reopens with a vendored DRB dataset and its licence, an evaluator with a measured baseline, and a leaderboard schema. |
| **GAP-UI-09** | MEDIUM | 11 | S | **C** | `deploy/` recipe: `deploy/README.md`, `deploy/Dockerfile` (unprivileged `python:3.12-slim`, `HEALTHCHECK` on the shipped `GET /api/v3/deployment/status`) and `deploy/peerforge-adverge-research.service` (hardened systemd example). Documentation-only; no runtime dependency, no new service, no product import; tests `tests/test_deploy_recipe.py` (6: files, real health route, non-root image, hardened unit, boundaries). | none. It does not replace the packaged units in `packaging/` and does not add a hosted target. |
| **GAP-CITE-12** | MEDIUM | 3.4, 3.6, 9 | M | **D** | **Closed by decision (2026-11-21).** Outline-first drafting is a large semantic change: an outline plan plus per-section grounded drafting plus verification, and it would supersede the extractive-report decision (PART 373 §373.6.1, residual R1) rather than extend it. | see §3.4. Reopens as its own Part, together with the synthesis/verification work GAP-CITE-06 needs. |
| **GAP-UI-10** | MEDIUM | 13 | S | **C** | MCP ships as the same handler set over three transports: HTTP `POST /mcp`; SSE `GET /mcp/sse` discovery + `POST /mcp/sse` exchange; stdio `gui/backend/mcp_stdio.py` (`handle_message`/`handle_line`/`serve`). All three call `mcp_routes.h_mcp`/`_call_tool`, so the eight tools, their bounds and the rate limiter are identical; host matrix in `docs/research_workbench.md` §MCP; tests `tests/test_part373_research_workbench.py` (SSE tools/errors, stdio round trip, real child process, router mount, docs). | none. See PART 378 §378.1. |

---

### 3.4 CLOSED-BY-DECISION (7) — recorded 2026-11-21

A decision, not an implementation. Each item stays part of the 39-gap register; what changed
is that it is no longer scheduled work in this edition. The rationale is one paragraph per
item, and "reopens with" is the concrete trigger that would make it scheduled again. The
implementation wave for the other seven gaps is recorded in
`docs/qa/UX_AUDIT_2026-11-21_REMAINDER.md`.

| Gap | Sev | Effort | Decision rationale (one paragraph) | Reopens with |
|---|---|---|---|---|
| **GAP-MEM-01** hybrid RAG store | HIGH | L | What the audit calls "extend the hybrid store" is a new capability in this tree: there is no vector store, FTS5 index or `episodic.db` to extend. Delivering it means an index, an embedding backend, RRF fusion, a config gate and a migration story. Its failure mode — confident recall over text that was never verified — is exactly what the shipped extractive report and its claim map avoid, and a second ranking store would make two sources of truth for which evidence a run used. | A named product requirement for semantic recall over the shelf, an embedding backend and a measured recall/latency budget. |
| **GAP-CITE-06** meta-summary mode | HIGH | L | A new mode plus plan plus contract plus report section, and it would **supersede** PART 373's extractive-report decision (residual R1). The report's current guarantee is that every finding is a sentence from a retrieved record; a synthesis pass must first carry its own verification contract, or the claim map's per-claim grounding stops being true by construction. | A verified synthesis contract (most naturally designed together with GAP-CITE-12). |
| **GAP-UI-04** mind-map view | HIGH | L | The tree data already exists (`GET /api/v3/research/tree`), so a read-only SVG view is technically feasible; it was still not added in this wave because it is a second front-end surface — a renderer plus DOM/claims tests plus a carried `research-workbench.js` resync — that would duplicate the shipped rail + tree progressive disclosure, and this wave is server-side. It would not supersede any shipped state store; it would only re-present one. | A named UI requirement: render the existing tree JSON as read-only SVG with no new state store and no new route. |
| **GAP-STEER-08** discourse turn policy | HIGH | L | The single-user half is shipped (`GAP-STEER-02` injects a follow-up at a round checkpoint). A discourse/turn policy is a new interaction model with a second writer surface, an ordering and conflict rule and new ledger semantics — not a fix to the loop, and not safe to bolt onto a single-user, file-based session. | A multi-agent conversation contract: ordered turns, a writer lock, interleaving tests and ledger rules. |
| **GAP-CITE-12** outline-first drafting | MEDIUM | M | Outline-first drafting is a large semantic change: an outline plan, per-section grounded drafting and verification. It would **supersede** the extractive-report decision (PART 373 §373.6.1, residual R1) rather than extend it, so it needs its own Part and its own verification guarantee. | Its own Part, together with the synthesis work GAP-CITE-06 needs. |
| **GAP-UI-07** image generation | MEDIUM | M | Image generation needs an image provider, an asset store, a CSP/asset review and a report-contract rule for "identify visualisation opportunities". That is new provider spend, a new asset lifecycle and a new trust boundary the single static console does not own. | A provider contract, an asset store and a CSP policy. |
| **GAP-STEER-11** DRB benchmark harness | MEDIUM | M | A DRB/RACE harness is external data plus an LLM judge. The repository does not ship the dataset, its licence and availability are an operator decision, and without n≥30 labelled data a benchmark surface could only report an unrankable sample — the same limit `docs/qa/MODEL_COMPARISON_2026-11-20.md` records for its single live run. A loader that silently skips when the dataset is absent was considered and rejected as a benchmark surface whose value depends on data the repo cannot supply. | A vendored DRB dataset with its licence, an evaluator with a measured baseline and a leaderboard schema. |

## 4. Summary

Current totals after the 2026-11-21 wave. The history row is the state each record left;
the 2026-11-20 triage, PART 378 and this wave are each measured against the same 39 gaps.

| Bucket | Total | CLOSED | PARTIAL | OPEN | CLOSED-BY-DECISION | NOT-APPLICABLE |
|---|---:|---:|---:|---:|---:|---:|
| BLOCKER | 4 | **4** | 0 | 0 | 0 | 0 |
| HIGH | 21 | **13** | 0 | 0 | 4 | 4 |
| MEDIUM | 14 | **8** | 0 | 0 | 3 | 3 |
| **All 39** | **39** | **25** | **0** | **0** | **7** | **7** |

| Record | CLOSED | PARTIAL | OPEN | CLOSED-BY-DECISION | NOT-APPLICABLE |
|---|---:|---:|---:|---:|---:|
| 2026-11-20 triage (pre-PART 373 wave) | 10 | 5 | 17 | 0 | 7 |
| PART 378 §378.9 (eight small/medium items) | 18 | 2 | 12 | 0 | 7 |
| 2026-11-21 wave (this update) | **25** | **0** | **0** | **7** | **7** |

* **All four BLOCKERs are closed by PART 373** (citation pills, pre-run plan questions, mid-run
  follow-up injection, MCP surface) plus the HIGH run-mode split.
* The audit's headline claim — "the final output is one agent's draft verbatim with no citation
  pills" — is no longer true: the report is extractive and every finding carries an exact-span
  claim pill backed by `claim_source_map`.
* 25 of 39 gaps (64 %) are closed outright, 7 are not applicable to this build (the observation
  layer for `GAP-CITE-07`/`GAP-MEM-05`, the context compressor for `GAP-MEM-04`/`GAP-MEM-06`,
  the JSON critique contract for `GAP-STEER-07`, the duplicate `GAP-UI-06`, and the deliberate
  single-console choice `GAP-UI-03`), and 7 are closed-by-decision with the rationale in §3.4.
* **At triage time** the disposition was 10 / 5 / 17 / 7. The 17 still-open items are concentrated
  in **external-knowledge integrations** (S2 graph, DOI resolution, citation contexts,
  research-gap detection), **configuration breadth** (breadth parameter, reasoning model,
  per-phase routing) and **large new surfaces** (meta-summary, mind map, turn policy, hybrid RAG,
  image generation, DRB harness). The 2026-11-21 wave closed five of those, completed the two
  PARTIALs (`GAP-CITE-05`, `GAP-CITE-11`) once the citation graph existed, and recorded the seven
  remaining large/second-surface items as closed-by-decision (§3.4) rather than pretending to
  implement them.

---

## 5. Audit claims the current tree contradicts

These are worth recording because a reader of the audit alone would plan the wrong work:

| Audit claim | Current tree |
|---|---|
| "PeerForge is FastAPI-only (PART 13) with no `/mcp` endpoint." | No web framework is used at all: `gui/backend/main.py:5` ("No web framework is used") and `ROUTES` is a stdlib table (`main.py:495`). `POST /mcp` exists (`mcp_routes.py:310`, mounted `main.py:584-590`). |
| "The final output is one agent's draft verbatim (PART 3.4 tiebreaker); no per-claim attribution." | The research report is extractive from retrieved records: `adverge/retrieval/report.py:186-213`; every finding has `text_span` + source + verification; pills render from the same map (`research-workbench.js:246,264`). |
| "Ingestion (PART 3.6) runs gates but never asks the user about scope/depth/breadth." | Pre-run plan with 1–4 questions and defaults is the only pre-run gate (`adverge/retrieval/plan.py:88-139`; composer plan panel `ask-composer.js:1397`). |
| "The orchestrator (PART 8) is sequential dispatch with no listener for user input mid-phase." | `research_steer.json` queue, consumed at a round checkpoint, ledgered and applied (`steering.py:46-99`, `loop.py:376-388`, route `research_ux_routes.py:93`). |
| "Only the SQLite task queue (PART 13, `task_queue.py`) and a single Live-style execution path." | No `task_queue.py` exists; run modes `live`/`background`/`auto_kill` are recorded on the run and switched at a checkpoint (`request.py:41`, `session.py:201`, `loop.py:340-372`). |
| "`context_compressor` (PART 55.2) is single-layer and agent-initiated." | `adverge/subsystems/context_compressor.py` and `adverge/memory/compactor.py` do not exist; context is bounded by `consume.py`'s 8,000-char envelope. |
| "`SelectiveMemoryLoader` (PART 37) uses tag overlap; `episodic.db` is FTS5 only." | Neither PART 37 nor PART 48.2 is built in this tree: no `SelectiveMemoryLoader`, no `episodic.db`, no FTS5. |
| "`verification_result.json` (PART 3.7) records per-draft metrics (pytest, coverage, complexity)." | `verification_result.json` is written by `report.py:436` and carries the claim map, sources, gaps and counts for the research run; it does not carry the code-metric schema the audit describes. |
| "`contracts/critique.md` (PART 7.2) requires JSON schema compliance." | No `critique.md` is shipped (`adverge/contracts/` = `generate.md`, `sequential_handoff.md`); objections are parsed from `OBJECTION:` marker lines (`adverge/runner/prompts.py:123-134`). |
| "CLI (PART 14) always routes through the daemon (localhost:8765)." | `peerforge research run` runs the loop in-process (`adverge/retrieval/cli.py:15`), default port 8593, and `research export` writes a file. |
| "Observation layer (PART 42) records per-task metrics." | PART 42 is spec-only here: `adverge/knowledge/` has `evidence_dependency.py` only. |

Also note the audit's own §1.1/§19 severity mismatch on `GAP-UI-01` and its explicit caveat
(§21.4) that it could not see Parts 57+; both are corrected by this triage.

---

## 6. Still open, worth doing — ranked shortlist (max 10)

Ranked by user value / effort / risk, **not** by the audit's priority labels. None of these was
implemented in this task.

| # | Gap | Status | Effort | Why it is worth doing | First file to touch |
|---:|---|---|---|---|---|
| 1 | **GAP-UI-10** (MCP SSE/STDIO) | OPEN | S/M | Completes the shipped MCP surface so any MCP stdio host can call it; reuses the existing 8 tools, no new business logic. | `gui/backend/mcp_routes.py`, `gui/backend/main.py`, new `gui/backend/mcp_stdio.py` |
| 2 | **GAP-CITE-08** (DOI→OA) | OPEN | S | The most common academic-research dead end: a DOI without full text. Crossref/Unpaywall are keyless-or-simple and fail closed. | new `adverge/references/doi.py`, `gui/backend/references_routes.py` |
| 3 | **GAP-CITE-11** (per-claim literature verification) | PARTIAL | M | Extends the shipped claim map (the audit's highest-value pattern) from "is this a real span" to "does the literature support it". Depends on #4. | `adverge/retrieval/report.py`, `adverge/retrieval/verify_hook.py` |
| 4 | **GAP-CITE-03** (S2 client + citation graph) | OPEN | M | Enables #3 and #5, and is the biggest discovery upgrade for academic runs. Read-only; optional key; honest `unavailable` when absent. | new `adverge/references/s2_client.py`, `adverge/retrieval/registry.py` |
| 5 | **GAP-CITE-05** (per-citing-paper contexts) | PARTIAL | M | Scite's differentiator; claim-level context already ships, so this is an additive field, not a rework. | `adverge/retrieval/report.py` (+ #4) |
| 6 | **GAP-CITE-09** (citation-count signal) | OPEN | S | Cheap quality signal on every source row; OpenAlex already returns `cited_by_count`. Additive `SourceRecord` field. | `adverge/retrieval/contract.py`, `adverge/retrieval/adapters.py:662` |
| 7 | **GAP-STEER-10** (breadth) | PARTIAL | S | Depth is shipped; breadth completes the pre-run parameter pair the audit asked for. | `adverge/retrieval/request.py`, `adverge/retrieval/loop.py` |
| 8 | **GAP-MEM-03** (saved searches) | PARTIAL | S/M | The curated shelf already persists a library; bookmarked queries are the missing half of the Elicit/notebook pattern. | `adverge/references/curated.py`, `gui/frontend/sources-workspace.js` |
| 9 | **GAP-STEER-06** (reasoning model split) | OPEN | S | Cost/quality control with an existing per-agent backend; one optional field and a phase-aware spawn. | `adverge/agents/registry.py`, `adverge/runner/engine.py` |
| 10 | **GAP-CITE-10** (research-gap detection) | OPEN | M | The audit's research-value item: what the literature does *not* answer. Needs product judgement on the gap taxonomy. | `adverge/retrieval/report.py` |

Deliberately **not** on the shortlist (open but large / out of the shipped envelope):
`GAP-MEM-01` hybrid RAG, `GAP-MEM-02` passage scorer, `GAP-CITE-06` meta-summary,
`GAP-UI-04` mind map, `GAP-STEER-08` discourse turn policy, `GAP-CITE-12` outline-first,
`GAP-UI-07` image generation, `GAP-STEER-11` DRB harness, `GAP-UI-09` cloud deploy,
`GAP-STEER-09` personas. See §7 for the audit items better closed by decision (`GAP-UI-03`, and
optionally the literature halves of `GAP-CITE-05`/`GAP-CITE-11` by recording the extractive
ceiling).

---

## 7. Next wave — S/M and clearly safe, with exact files (not implemented here)

These are the top still-open items that are small/medium, additive, and do not change the report
contract or the extraction guarantee. **They were deliberately not implemented in this task.**
Each one is a self-contained wave with the files it would touch and the test that should gate it.

1. **MCP transports (`GAP-UI-10`)** — reuse the existing handler set, no tool changes.
   * `gui/backend/mcp_routes.py` (factor `h_mcp`/`_call_tool` for reuse; add SSE response path)
   * new `gui/backend/mcp_stdio.py` (stdlib read-line → `h_mcp` → write-line loop)
   * `gui/backend/main.py` (mount the SSE route beside `POST /mcp`)
   * `tests/test_part373_research_workbench.py` (extend `test_mcp_lists_tools…`; add stdio round-trip)
   * `docs/research_workbench.md` §MCP (host matrix: HTTP / SSE / stdio)
2. **DOI→OA resolver (`GAP-CITE-08`)** — new read-only module; fail closed.
   * new `adverge/references/doi.py` (Crossref metadata + Unpaywall `best_oa_location`; cache; `unavailable` record when no key/link)
   * `gui/backend/references_routes.py` (route `POST /api/v3/references/doi` beside the existing reference routes)
   * `gui/frontend/research-workbench.js` (evidence drawer: OA link when present)
   * new `tests/research/test_doi_resolver.py` (no-network fixture, explicit unavailable)
3. **Citation-count quality signal (`GAP-CITE-09`)** — additive field, default `None`.
   * `adverge/retrieval/contract.py` (`SourceRecord.citation_count: Optional[int] = None`)
   * `adverge/retrieval/adapters.py:662` `OpenAlexAdapter` (map `cited_by_count`; leave other adapters `None`)
   * `adverge/retrieval/report.py` (source rows carry the count)
   * `gui/frontend/research-workbench.js` (one evidence fact row; i18n key)
   * `tests/test_part373_research_workbench.py` (absent stays `None`, never `0`)
4. **Breadth parameter (`GAP-STEER-10`)** — mirrors the shipped depth path.
   * `adverge/retrieval/plan.py` (question + `BREADTHS`/default)
   * `adverge/retrieval/request.py` (`breadth` validation/normalise)
   * `adverge/retrieval/loop.py` (cap the round's query fan-out; never raise the existing ceiling)
   * `gui/frontend/ask-composer.js` (control + `data-i18n`), `gui/frontend/i18n.js` (both locales)
   * `tests/test_part373_research_workbench.py` (default is today's behaviour)
5. **Reasoning-model split (`GAP-STEER-06`)** — optional, falls back to `api_backend`.
   * `adverge/agents/registry.py` (`reasoning_model`, read/validate/serialise)
   * `adverge/runner/engine.py` (use it for CRITIQUE/VERIFY spawns only; GENERATE unchanged)
   * `agents.example.yaml`, `docs/providers.md` (documented fallback)
   * `tests/test_part373_research_workbench.py` or `tests/test_part339…` (absent = unchanged)
6. **Saved searches (`GAP-MEM-03`)** — extends the existing shelf index, no new store.
   * `adverge/references/curated.py` (`saved_searches` in the index + `save_search`/`list_searches`/`remove_search`)
   * `gui/backend/references_routes.py` (save/list/run routes)
   * `gui/frontend/sources-workspace.js` (a saved-query strip above the list)
   * `tests/research/test_research_closure.py` (persistence across a store reopen)
7. **Prefab paper cards (`GAP-UI-05`)** — a projection over existing report/source data.
   * `adverge/retrieval/report.py` (`cards()` projection: title/authors/source/verification/URL)
   * `gui/backend/research_ux_routes.py` (bounded `cards` response or `format=cards`)
   * `gui/frontend/research-workbench.js` (evidence-drawer card)
   * `tests/test_part373_research_workbench.py` (bounded fields; no raw record leak)
8. **Per-phase model routing (`GAP-STEER-04`)** — medium, but same shape as #5; do after #5.
   * `adverge/agents/registry.py` (`phase_models` map), `adverge/runner/engine.py` (resolve per phase)
   * `agents.example.yaml`, spec follow-up (PART 373-adjacent Part) if it becomes normative

The following audit items are better **closed by decision** than by code: `GAP-UI-03` (a second
Next.js frontend is not a goal of this edition's single static console) and — if the owner accepts
the extractive-report contract — the literature-side halves of `GAP-CITE-05`/`GAP-CITE-11`, which
can be recorded as a named residual (PART 373 R1) rather than tracked as defects.

---

## 8. Verification commands (read-only, reproducible)

```sh
# 1. the gap source (already extracted; byte-identical to /tmp/qa-final/ux-audit.txt)
pdftotext -layout design/specs/archive/improvement-plans/Auto-Research_UX_Audit_PeerForge_v9.10.pdf /tmp/ux-audit-check.txt
diff -q /tmp/ux-audit-check.txt /tmp/qa-final/ux-audit.txt

# 2. the closure Part and its gap register
grep -n "GAP-CITE-01\|GAP-STEER-01\|GAP-STEER-02\|GAP-UI-01\|GAP-UI-02" \
  design/specs/adverge_research_creation_plan_v9.10-spec.md
sed -n '271229,271330p' design/specs/adverge_research_creation_plan_v9.10-spec.md

# 3. implementation evidence (read the cited lines; no test run)
sed -n '180,215p' adverge/retrieval/report.py
sed -n '88,139p' adverge/retrieval/plan.py
sed -n '46,120p' adverge/retrieval/steering.py
sed -n '330,410p' adverge/retrieval/loop.py
sed -n '274,312p' gui/backend/mcp_routes.py
grep -n "claim-pill\|claim_source_map" gui/frontend/research-workbench.js
grep -n "function requestPlan\|function inject\|function fillPlan" gui/frontend/ask-composer.js

# 4. test names (source only; not executed in this triage)
grep -n "^def test_" tests/test_part373_research_workbench.py
```

If these are ever run as a gate, the relevant existing suite is
`tests/test_part373_research_workbench.py` (51 tests per `docs/research_workbench.md`), plus
`tests/test_part365_composer.py` for the composer harness. **This triage did not execute them.**

---

## 9. Limits of this triage

* Read-only: no suite, browser, server, provider or network call was exercised. A "CLOSED" status
  means the code path and test source exist and the behaviour is documented in PART 373/374; it is
  not a passing-test claim made by this task.
* Line numbers are current-worktree line numbers (2026-11-20), and the worktree is dirty with
  another workstream's QA fixes; committed `HEAD` line numbers may differ slightly.
* The audit's per-tool analyses of the 14 external tools were not re-audited; this document only
  verifies the PeerForge-facing gap claims.
* The commercial-product claims in the audit remain unvalidated (its own §21.2); they do not affect
  the dispositions here because every gap is judged against PeerForge code, not the vendor claim.
* The PDF is already archived at
  `design/specs/archive/improvement-plans/Auto-Research_UX_Audit_PeerForge_v9.10.pdf`
  (`sha256 4c5145ae024cb6c1…`, created 2026-11-18 21:20 WAT); it was **not** copied or modified.
