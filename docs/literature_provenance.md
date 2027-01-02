# Literature provenance — citation audit and dataset curation

Two local, provenance-first capabilities live under `adverge/literature/`:

- **Citation audit** (`peerforge literature check`) parses a manuscript's
  bibliography and in-text citations, verifies reference metadata, retrieves
  cited full text when available, and checks attributed claims against
  sentence-indexed source passages.
- **Dataset curation** (`peerforge literature curate`) takes a schema, extracts
  normalized values with verbatim provenance from tabular/text sources, and
  verifies every quote and location against the source before marking a record
  verified.

They adapt the hybrid deterministic/LLM workflow described in DeepMind's
scientific-data-curation and citation-checking papers: atomic stages,
schema-validated JSON artifacts, deterministic quote/coordinate resolution, and
explicit human-review verdicts. They do not depend on Antigravity; the optional
model judge uses this product's configured provider route.

## Citation audit

Inputs: Markdown/plain text or a PDF manuscript with a References/Bibliography
section, plus optional local cited full-text files (PDF/text/DOCX). Text is
preferred for precise offsets; PDFs retain page text and embedded link
annotations.

Pipeline:

1. **Parse references and citation contexts.** Numbered `[n]` and author-year
   citations are joined to bibliography entries; Markdown headings are ignored
   for spans without shifting offsets. Each claim records the citing sentence,
   citation span/page, attributed claim text, preceding context, and two flags:
   `unambiguously_attributed` and `directly_verifiable`.
2. **Verify existence and metadata.** DOI lookups and title searches query
   Crossref and OpenAlex (rate-limited; no paid model call). Each reference
   receives per-field ratings (`yes` / `partial` / `no` / `n/a`) for title,
   authors, year, journal, pages and DOI, plus a verdict:
   - `CORRECT` — matched record, no material discrepancy;
   - `MINOR_INCONSISTENCY` — e.g. preprint-to-publication year or venue drift;
   - `MAJOR_INCONSISTENCY` — no match or wrong work/DOI;
   - `SKIPPED` — non-paper resource;
   - `UNVERIFIED` — lookup unavailable/offline (never mislabeled as missing).

   A DOI that resolves to an unrelated work still triggers a title search, so a
   wrong DOI is matched to the cited work and reported as
   `MAJOR_INCONSISTENCY` with a `DOI differs` note against the correct
   `matched_record`; a DOI that matches the cited title skips the extra title
   search. Non-paper classification (dataset/software/blog/website/
   documentation) uses venue and URL evidence instead of title words, so a
   journal article about a database is still verified. Reference parsing accepts
   both author-year and Vancouver-style trailing-year citations (`Journal vol,
   pages (Year).`), strips `DOI:` labels from pages, and ends the bibliography
   at the next Markdown heading.
3. **Retrieve and index cited text.** For verified papers with checkable
   claims, a matching local file or an open-access PDF is loaded. The cited
   document is indexed as `[section, paragraph, sentence]` coordinates, with
   reference sections omitted.
4. **Check attributed claims.** The deterministic baseline ranks source
   sentences by lexical support and requires matching numbers/units. With
   `--use-model` or `use_model: true`, the configured synthesis/judge route can
   return a verdict and coordinates; coordinates are resolved against the local
   index and the quote is copied from the indexed text, never from model output.
   Verdicts are `SUPPORTED`, `INCONCLUSIVE`, `NO_FULLTEXT` or `SKIPPED`
   (non-checkable or unverified reference).
5. **Validate artifacts.** `extraction.json`, `verification.json` and
   `fact_check.json` are validated against strict schemas at the stage boundary.
   `SUPPORTED` requires coordinates, a non-empty resolved quote, and
   `quote_verified: true`.

## Dataset curation

A schema defines fields, types (`string`, `number`, `integer`, `boolean`,
`date`, `enum`), units, aliases, enum values and `required` flags. Supported
sources: CSV/TSV, XLSX (shared strings and multiple sheets), PDF, DOCX,
text/Markdown and JSON record lists. Tabular rows can be forward-filled for
grouped multi-row blocks; a forward-filled value keeps the original cell as its
provenance location.

For each record the result contains normalized `values`, per-field provenance
(`quote`, `location`, `verified`), and `status: "verified"` or `"warning"`.
Warnings name deterministic failures: `provenance_unverified:<field>`,
`missing_required_field:<name>`, `type_mismatch:<type>`, `value_not_in_enum`,
or source-level unreadable warnings. A PDF provenance match may include a
bounding box. No value is silently dropped or invented. Exports include
`records.csv`, `records.json`, `schema.json`, `verification.json`,
`per_source/*.json` and `dataset_curation.json`.

## Commands

```bash
peerforge literature check paper.md --out ./citation-out
peerforge literature check paper.pdf --cited-pdf Smith2024.pdf --offline
peerforge literature check paper.md --use-model --out ./citation-out

peerforge literature curate data/*.csv --schema schema.json --out ./dataset-out
peerforge literature curate study.pdf --schema schema.json --no-forward-fill

peerforge literature validate ./citation-out
peerforge literature list --kind citations
peerforge literature show cit-...
peerforge literature status
```

`--offline` skips Crossref/OpenAlex and open-access downloads; references become
`UNVERIFIED` and claims are `SKIPPED` or `NO_FULLTEXT` rather than falsely
reported as missing. `--no-save` avoids writing the run to the local literature
store; `--out` writes inspectable JSON/CSV artifacts.

## API and console

Routes under `/api/v3/literature/`:

- `GET /api/v3/literature/status`
- `POST /api/v3/literature/citations/check`
- `GET /api/v3/literature/citations/list`
- `POST /api/v3/literature/citations/get`
- `POST /api/v3/literature/datasets/curate`
- `GET /api/v3/literature/datasets/list`
- `POST /api/v3/literature/datasets/get`

Uploads are JSON with base64 `content_b64`; the API never accepts arbitrary
filesystem paths. Runs persist under `$ADVERGE_STATE_DIR/literature/` (or
`~/.local/state/peerforge/adverge-research/literature/` by default), bounded to
100 runs per kind.

In the console, open **Library → Docs** and use the **Literature provenance**
workspace: Citation audit and Dataset curation tabs render verdicts, matched
records, resolved quotes/locations and warnings from the same artifacts.

## Stage-scoped repair (option-1 re-entry)

Quality findings are repaired at the stage that owns them, not by regenerating
the whole artifact. `adverge/literature/repair.py` provides:

- **Ticket routing** — citation-audit reference/claim findings, dataset-curation
  warnings and adversarial lane violations become structured tickets
  (`stage`, `title`, `clause`, `evidence`, `remediation`, `severity`). Spec gaps
  stay separate and process/security violations escalate without a prose
  rewrite. Offline/network lookup failures and `NO_FULLTEXT` are first-class
  limits, never repair tickets.
- **Stage re-entry packet** — for each owning stage (`dataset`, `references`,
  `integrity_screen`, `claims`), `build_stage_packet` carries the task and
  contract, canonical upstream evidence, the stage's **original output**, the
  structured problems with suggested fixes, and invariants.
  `render_stage_prompt` labels upstream/output/tickets as data and instructs the
  handler to revise only that stage.
- **Ownership and lineage** — `run_repair_loop` replaces only the stage named
  in its packet, preserves every untouched stage byte-for-byte, validates each
  stage output, records one lineage (`lineage_id`, parent/child hashes, changed
  stages, resolved/new/persistent tickets, limits/spec gaps) and stops on PASS,
  no reduction in blocking findings, or a repeated artifact hash (oscillation),
  restoring the best revision. It never manufactures a PASS: the verdict is the
  gate's actual verdict.
- **Deterministic stage renderers** — references are rendered from the
  citation audit's canonical rows (verified entries from the matched record;
  unverified entries keep source-note identification, end with
  `UNVERIFIED (metadata unconfirmed).` and withhold DOI URLs), dataset quotes
  are upgraded to verbatim row slices without touching values, and integrity
  indicators (GRIM with printed scale, duplicates, p-value clustering,
  summary/table conflicts, unverifiable references, itemized unsupported
  attributions, row-citation support, raw-data absence) are computed from the
  records and audit rather than free-written by a model.

For the research synthesis pipeline, `adverge.retrieval.ac.run_panel` accepts
`prior_synthesis=...` and `repair_tickets=...` to re-enter the synthesis stage
with the previous grounded draft and structured findings;
`adverge.retrieval.synthesize.build_revision_prompt` injects each ticket's
problem, contract clause, evidence and suggested solution alongside the
original claims. This is the same option-1 re-entry at the synthesis stage
rather than a fresh draft from the initial prompt.

**Automatic pipeline wiring (`run_pipeline`).** `adverge/pipeline/gate_repair.py`
calls this loop automatically after `workflow.apply_workflow_gate` blocks a
pipeline result. The workflow gate records the reviewed artifact's name, path
and SHA-256 in its receipt; when that artifact is the research report and the
research session has a grounded synthesis stage, gate findings are routed with
`route_adversarial_report(..., default_stage="synthesis",
stage_map={"claims": "synthesis"})`, the synthesis stage is re-entered with the
original draft + canonical claims + routed tickets, the report is rebuilt and
the gate is re-run. Security/process violations, deterministic vetoes,
references/dataset/integrity findings this pipeline does not own, and
unavailable/`NEEDS_REVIEW` lanes stay blocking/escalated instead of becoming
prose rewrites. Repair is bounded (default two rounds; configure
`adversarial_gate.repair.max_rounds`, opt out with
`adversarial_gate.repair.enabled: false` or `_skip_adversarial_repair`), writes
`repair_lineage.json` and the task's `adversarial_review.*` receipts, and
exposes `gate_repair` on the result (status, lineage id, best revision, changed
stages, initial/final verdicts). A passing repair restores the pre-gate success
status; no-progress, oscillation, rejection or remaining blocking findings keep
the result `blocked` with the best revision restored. If the reviewed artifact
is not the research report, `gate_repair.status` is `unavailable` with a reason
and the gate block is unchanged.

## Quality benchmark

`scripts/benchmark_quality_stages.py` runs one dossier task (data curation,
reference correctness and fraud screening) through the single-completion
baseline and the citation-audit + dataset-provenance + adversarial-review
stages with the **stage-scoped option-1 repair loop** (`dataset`, `references`,
`integrity_screen`, `claims`), preserving untouched stages and recording one
lineage with parent/child hashes, changed stages and resolved/new/persistent
tickets. It writes artifacts plus `results.json`/`REPORT.md` under `--out` and
reports per-round timing, token usage, gate verdicts, lane completion and
planted-defect recall.

Latest evidence (`deepseek/deepseek-flash`):

- `/tmp/quality-bench-v21/`: baseline dataset 42/42 fields, 42/42 verbatim
  quotes, 6/6 verified records, real refs CORRECT 3/5 (1 MAJOR), fabricated
  `[6]` MAJOR, integrity 3/6, adversarial blocking 9, lanes 3/3. Repair 1
  re-entered `dataset, references, integrity_screen` deterministically →
  real refs 5/5 CORRECT, 0 MAJOR, integrity 6/6, blocking 3, lanes 3/3. Repair
  2 re-entered `claims` → adversarial blocking 0, lanes 2/3 (all configured
  provider routes timed out for one lane; verdict `NEEDS_REVIEW`, completed
  lanes `PASS_WITH_NOTES`). Timing: 89.8 s draft, 171.9 s draft+gates, two
  repair cycles 1412.3 s (round-2 adversarial call took 1073.5 s on provider
  timeouts).
- `/tmp/quality-bench-v20/` (3/3 lanes every pass): blocking 9→3→1; the one
  round-2 medium finding (numeric dataset fields from the baseline emitted as
  JSON strings) is fixed by schema-typed numeric coercion in the dataset stage.
- Earlier `/tmp/quality-bench-v16/`–`v19/`: blockings 10→6→2, 10→6→5,
  10→6→3, 9→4→1 with 3/3 lanes each pass; residual findings are critic
  wording/spec-strictness notes rather than missing quality-stage metrics
  (dataset, reference, integrity and lane-completion metrics are 100% from
  repair 1 onward).

Repair lineage records also carry a `claim_ledger` (claim status vocabulary and
provenance closure) and receipt-bound `retractions` for rejected stage
candidates. Retractions use structured reason codes plus executable evidence
receipts; free-form causal narratives are rejected.

## Boundaries

- Automatic pipeline repair is wired only for the reviewed research
  report/synthesis stage; other pipeline artifacts stay fail-closed until a
  matching owning-stage handler exists.
- Existence checking covers Crossref/OpenAlex; there is no generic web-search
  fallback or citation-count/reputation judgement.
- Deterministic claim support is a lexical baseline; `--use-model` adds a
  provider-backed judge but still resolves evidence from the indexed source.
- Dataset extraction handles structured tables and labeled text/PDF fields;
  unstructured figure/OCR extraction is not performed automatically.
- These tools assist review of attribution and provenance; they do not replace
  human assessment of scientific quality or domain context.
