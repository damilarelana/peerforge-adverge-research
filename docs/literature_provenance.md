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

## Boundaries

- Existence checking covers Crossref/OpenAlex; there is no generic web-search
  fallback or citation-count/reputation judgement.
- Deterministic claim support is a lexical baseline; `--use-model` adds a
  provider-backed judge but still resolves evidence from the indexed source.
- Dataset extraction handles structured tables and labeled text/PDF fields;
  unstructured figure/OCR extraction is not performed automatically.
- These tools assist review of attribution and provenance; they do not replace
  human assessment of scientific quality or domain context.
