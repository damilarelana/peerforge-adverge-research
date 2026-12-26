# The research workbench (PART 373)

The Research destination answers four questions on one screen: what is being
investigated, what the sources say, where each sentence came from, and what is
still missing.

## Start a run

1. Write one paragraph in the composer.
2. Choose source types, depth, breadth, output format and run mode in **Options**.
   **Breadth** caps how many queries one round issues (1–8); its default is the
   planner's own ceiling, so leaving it alone changes nothing.
3. Press **Ask and run**. The console reads a plan (one to four questions, each
   with a default), scrolls it into view and puts focus on its first control;
   you change what matters, and **Approve and run** starts it.
4. While the run is live the same box becomes **Inject follow-up**; **Stop**
   ends the run at its next checkpoint.

`live` follows the run until it ends. `background` starts it and does not poll;
the run keeps going if the tab closes. `auto_kill` halts the run when it passes
`retrieval.budget.auto_kill_seconds` (default 600) or makes no round progress for
the same period.

## Read the workbench

* **Left**: question → round → source. Click a node to inspect it, or use
  **Up/Down** to move between rows and **Home/End** for the first and last;
  focus moves with the selection and **Enter** opens the evidence.
* **Centre**: **Findings** (the report), **Activity** (steering and mode
  changes), **Gaps** (what the run could not establish).
* **Right**: the evidence for the selected claim or node — the exact span, the
  source, its evidence level and retraction state, and the artifacts that exist.

The heading above the three panes is the question you asked, not the task id;
the id is a storage address and appears only until the report has been read.
Opening the workbench during a live run shows **No report yet** — the loop
writes the report when it reaches a terminal phase, and a reader never authors
one in its place.

The **Findings** tab is extractive: every finding is a sentence from a
retrieved source, and a citation pill `[3]` opens the same claim the markdown
export prints. Above that list, the run's synthesis writes the answer from the
numbered claims only; a paragraph with an invented citation or number is
dropped rather than shown. The synthesis is the **final output**.

## Final output

When a live run reaches a terminal phase, the console opens its final answer once
in a resizable modal. It does not open on a page load that merely finds an old
completed run; the header's **Final output** button is the explicit reopen path.
Automatic opening is a live-to-terminal transition, not a timer.

The modal shows the synthesis sections with clickable claim pills, or a
self-contained HTML deliverable when the run wrote one. A section may carry
paragraphs and validated rich blocks (chart, Mermaid, stat cards, timeline)
together; `report._synthesis_block` preserves both into `report.json`, every
block keeps its claim citation numbers, and the reader renders both in order
instead of letting blocks suppress the prose. The pipeline may write
`final_output.html`, `output.html`, `report.html` or `synthesis.html` beside the
report; the first one present wins. It is served by a same-origin HTML sibling
of the JSON probe in a sandboxed iframe (`allow-scripts`, no same-origin, no top
navigation) with its own CSP (`default-src 'none'`, inline script/style only,
`connect-src 'none'`, no `https:` sources), so a self-contained canvas or SVG
animation runs without network egress while the parent console's inline-script
policy still applies to the console. The frame posts its height back to the
modal, so the dialog grows/shrinks with the animation; key
events inside the sandboxed frame never reach the parent document, so the
injected bridge forwards Escape back to the modal. The dialog is also
user-resizable. Text answers size to their content and scroll inside the
viewport cap. The action labels and diagnostics disclosures are translated with
the rest of the console.

The JSON probe `/api/v3/research/final-output` names the shape (`html` or
`text`) without sending the HTML body; the frame fetches the document from the
HTML route. A missing report and missing HTML is a 404, not an empty modal.
`POST /api/v3/research/final-output-tex` returns the deterministic LaTeX
manuscript for a task (title, grounded answer, findings, gaps and a
`thebibliography` keyed by the report's own `src<N>` source numbers); it never
calls a model or invents an author or citation. The renderer keeps the source
portable ASCII for pdfLaTeX (accent commands, mapped punctuation, explicit
`[U+XXXX]` markers for CJK and other glyphs) so any-language reports compile.
Older reports without a persisted `paper_grounding` get the gate evaluated on
read and included in the manuscript, title facts, `export` results and save
output. `POST /api/v3/research/export` with `format:"tex_pdf"` compiles that
manuscript through the local `pdflatex` when it exists (no shell escape, bounded
timeout) and returns `503 paper_compiler_unavailable` with the reason when it
does not. The final-output payload also carries `paper_grounding` (the report's persisted M1–M6 gate, or
one evaluated on demand for an older report), shown in **Run details and
diagnostics**. A task with `paper_artifacts.json` uses the evidence-backed
variant compiler (`adverge/paper/manuscript.py`): the manifest sidecar names
paper type, checks, blockers and release checklist, and `references.bib` holds
only verified citations. Without a bundle the existing deterministic article
renderer is unchanged.
When an HTML deliverable and a report both exist, the probe carries the report's
`question`, `synthesis` and `markdown` beside the HTML name, so the reader can
lead with the answer and offer the deliverable in a closed disclosure. A
generator's captured console screenshot therefore cannot become the "final
output" by writing `final_output.html`.

## Run activity dock pattern

The workbench establishes the contract the sibling consoles now copy beneath
their own request composer: a bounded stage state, the newest events/log tail,
and a final-output row that is absent until the run is terminal. The copies
read the same status/trace/result routes as the canonical surfaces, link back to
them, make no model call and never move the full observability views. Missing
data is `unknown`/`not reported`, never zero. Supervisor, job-search, coding and
study implement the adapted copies under their own artifact types.

In research the copy is `[data-role="ask-activity"]` directly under the form in
`gui/frontend/index.html`, painted by `ask-composer.js`. It reads the composer's
own answers: `POST /api/v3/research/status` while following a run, the `202`
submit receipt before the first status tick, and the `409 run_active` body. The
status answer also repaints the pipeline in the same tick
(`AdvergeResearchPipeline.fromPayload`) and dispatches `pf:research-state`, so a
click has a visible stage before the panel stream's next frame. A `run_active`
refusal names the holding task and offers **Follow this run**; it never leaves
the operator with an uncorroborated sentence. The elapsed clock repaints once a
second while live. Measured 2026-12-11 at 375 and 1440: the strip appears in the
same task as **Approve and run**, the pipeline reads `LIVE`, stage progress and
the newest event agree with the status payload, and the page has no horizontal
overflow at 375.

The evidence drawer carries three additive reads beside the span. **Citations**
is the count the provider reported (`—` when it reported none, never a made-up
zero). The **paper card** is a bounded projection — title, up to three authors,
source, verification and URL — from `/api/v3/research/cards`; it never contains
the raw record. **Find open access** resolves a DOI-backed source through
Crossref and Unpaywall (`POST /api/v3/references/doi`): the link is shown only
when a service returned one, and a missing Unpaywall email, an unknown DOI or a
network failure is an explicit `unavailable` with its reason.

## Language and type

The header's language control translates the composer, the workbench tabs and
the header's plan/run-mode/source line in place; the selected tab and the
selected mode survive the switch. The workbench's own labels are read from the
catalogue on every render, and the tab identity is `data-tab`, not the visible
word.

Every field and button here takes the console's one control grammar: 10.5 px
type, 4 px / 8 px padding, 26 px minimum height. The tree rows and findings stay
at body size (12.5 px); pane titles and metadata use the 9.5 px micro step. No
surface in this destination declares a sixth size — measured across the whole
console, exactly five sizes are in use (9.5 / 10.5 / 12.5 / 15 / 21 px) and
there are no off-ramp values. The panel **Toggle** buttons read `ui.toggle`, so
they translate with everything else.

After **Approve and run** the panel re-reads status at 0 s, 0.6 s, 1.8 s and
4 s, then stops, so a `background` run appears without a page reload. A `live`
run keeps following by task id until it reaches a terminal phase.

## Files a run writes

| file | meaning |
|---|---|
| `research_session.json` | the loop's state |
| `research_request.json` | the six facts the run started with |
| `research_plan.json` | the approved plan and its version |
| `report.md` / `report.json` | the reading surface and its structured form |
| `report.tex` | deterministic LaTeX manuscript, written by `research export --format tex` or save |
| `final_output.html` (and `output.html` / `report.html` / `synthesis.html`) | optional self-contained final deliverable; the modal renders it in a sandboxed frame |
| `claims.json` | the claim-source map |
| `verification_result.json` | claim map + sources + gaps + research gaps + counts |
| `paper_guidance.json` | optional additive PESTO-inspired graph/decision tasks/rubric-scored candidate proposals (unverified exploration, not evidence claims) |
| `citation_graph.json` | optional; the Semantic Scholar graph attached to a task by the citation-graph route (never fetched by the report writer) |
| `retrieval_trace.jsonl` | one row per request and per steering event |
| `research_interventions.jsonl` | queued/applied steering and mode changes |

## CLI

```sh
peerforge research plan "Does semaglutide reduce MACE?" --json
peerforge research run "..." --source-types academic biomedical --depth deep \
  --output-format both --run-mode auto_kill --plan approved.json
peerforge research status <task-id> --json
peerforge research tree <task-id>
peerforge research evidence <task-id> --claim 1
peerforge research logs <task-id> --tail 50
peerforge research steer <task-id> --instruction "focus on the 2024 trial"
peerforge research export <task-id> --format pdf
peerforge research export <task-id> --format tex   # deterministic LaTeX manuscript
peerforge research export <task-id> --format tex_pdf  # compiled locally when pdflatex exists
peerforge research stop <task-id>
```

Exit codes: `0` success, `1` unknown task/claim or not running, `2` refused
field or empty question.

## MCP

The research session is reachable over three transports. They share one handler
set (`gui/backend/mcp_routes.py`), so the eight tools and their bounds are the
same whichever one a host speaks:

| transport | endpoint | shape |
|---|---|---|
| **HTTP** | `POST /mcp` | one JSON-RPC 2.0 message in, one JSON answer out |
| **SSE** | `GET /mcp/sse` (stream) and `POST /mcp/sse` (exchange) | the GET handshake sends an `event: endpoint` frame naming the POST URL, then heartbeats; the POST answers one message as an `event: message` frame and closes |
| **stdio** | `gui/backend/mcp_stdio.py` | one JSON-RPC message per line on stdin, one answer per line on stdout; a `notifications/*` message is consumed silently |

All three are loopback-only, rate-limited to five calls per second (burst ten),
and read-only except `research_run` and `research_stop`. `initialize` lists every
tool; `tools/call` returns bounded JSON (`research_context` is capped at 12 000
characters and paginated). The stdio entry point is spawned by the host, so it
reads its repository root from `__file__` rather than from the working directory
and prints nothing to stdout except the wire.

```sh
# stdio host (any MCP stdio client)
python3 gui/backend/mcp_stdio.py
```

The SSE stream is not a second state store: it wraps the same `h_mcp` answer.
A malformed frame still gets a JSON-RPC error (`-32700` parse error, `-32600`
invalid request, `-32601` unknown method) on every transport, so a host never
waits for a reply that will not come.

## Citation graph and the literature side of the claim map

The claim map is extractive: each claim is a sentence from a retrieved record with an exact span
and a `verification_status`. Two additive fields carry what the literature says about the source:

* `citing_contexts` — up to five citing-paper excerpts the graph provider returned (400 characters
  each), each with the citing paper's id, title, intents and influence flag;
* `literature_verification` — `state` is `checked` or `unavailable`. `unavailable` always carries a
  reason (`citation_graph_absent`, `source_not_in_citation_graph`, a provider reason, or
  `citing_lookup_failed:<reason>`). `checked` carries the provider, the citing-paper/context counts,
  a lexical `supporting_contexts` / `contrasting_contexts` split and a note that the split is not a
  truth verdict.

Nothing is fetched while the report is built. The graph is a separate read, and it is written beside
the task only when the caller attaches it:

```sh
# read one paper's graph (DOI, PMID, arXiv id or paperId)
curl -s http://127.0.0.1:8593/api/v3/references/citation-graph \
  -H 'Content-Type: application/json' \
  -d '{"id": "10.1056/NEJMoa2032183"}'

# attach it to a finished task and rebuild that task's report with the fields above
curl -s http://127.0.0.1:8593/api/v3/references/citation-graph \
  -H 'Content-Type: application/json' \
  -d '{"id": "10.1056/NEJMoa2032183", "task_id": "<task-id>"}'
```

The response's `status` is `ok` or `unavailable` with a reason; `citing_status` and
`recommendation_status` are separate, so a failed citations read is never reported as "nobody cites
this". `SEMANTIC_SCHOLAR_API_KEY` is optional (the public endpoint answers, more slowly). The
optional `academic` search adapter (`adverge/retrieval/s2_adapter.py`) is off unless
`retrieval.precision.semantic_scholar.enabled` is true; the `academic` type still answers from
OpenAlex and Crossref without it.

The report also carries `research_gaps`: a deterministic, bounded list beside `gaps` naming recorded
contradictions, retracted-only and abstract-only support, missing population/outcome fields only
where a record carries the other one, and claims no other retrieved record corroborates. The run
itself calls no model for it and no network for it.

## What the workbench does not do

It does not synthesise prose. It does not authenticate MCP separately from the
console. It does not interrupt an in-flight provider request for auto-kill; the
bound is checked at round boundaries. These limits are named in PART 373 §373.19
rather than hidden.

## Architecture (for maintainers)

The workbench is a renderer, not an engine. One writer and four readers:

| writer | artifact |
|---|---|
| `adverge/retrieval/loop.py` | `research_session.json`, `retrieval_trace.jsonl` |
| `adverge/retrieval/report.py` | `report.md`, `report.json`, `claims.json`, `verification_result.json` (committed as one immutable generation via `adverge/storage/generations.py`; compatibility files are mirrored from the committed generation) |
| `adverge/retrieval/plan.py` | `research_plan.json` |
| `adverge/retrieval/steering.py` | `research_steer.json`, `research_interventions.jsonl` |
| `adverge/runner/context_field.py` | `context/orbital_memory.jsonl` (exact retired records for field recall) |

| reader | surface |
|---|---|
| `gui/backend/research_ux_routes.py` | `/api/v3/research/{plan,steer,run-mode,tree,evidence,report,claim,logs,export}` |
| `gui/backend/mcp_routes.py` | `POST /mcp`, `GET/POST /mcp/sse` |
| `gui/backend/mcp_stdio.py` | the stdio transport over the same handlers |
| `adverge/retrieval/cli.py` | `research {plan,tree,evidence,logs,steer,export}` |
| `gui/frontend/research-workbench.js` | tree / report / evidence |

**One state store.** Every surface reads `tasks/<task_id>/`. Report and
manuscript bundles are generation-committed inside `.generations/<kind>/` with
a single `current.json` pointer; readers load the committed generation (or a
newer direct legacy write), cache entries invalidate on pointer/direct change,
and built final artifacts are content-addressed under the state root's
`.peerforge-store/cas/`. SQLite WAL index, heartbeat leases and recovery are
described in `docs/storage_durability.md`. The workbench opens
no EventSource; it receives the status frame from `research-panel.js` over the
`pf:research-state` event and fetches the tree/report only when the task id or
`report_generated_at` changes. The composer dispatches `pf:research-refresh`
when a run starts or ends, so a completed run appears without a page reload.

**One request record.** `research_request.json` is written by the surface that
starts the run. A spawned `research run --task-id` child merges it and never
replaces it with defaults. The six facts are copied into the session before the
first request.

**Claim provenance.** A finding is an exact sentence from a record. The span is
measured in the visible text (tags stripped, entities decoded); when that
differs from the raw record the claim carries `span_basis: "sanitized_html"` and
the original SHA-256. `report.md` and the screen read the same
`claim_source_map`, so a pill and a citation cannot disagree.

**Cache rule.** API answers are measurements, not documents: the router sends
`Cache-Control: no-store` and the two clients that poll status send
`cache: "no-store"`. Without it the panel served the previous run after a new
one completed.

**Bounds.** Report extraction is ≤10 findings (≤2 per source). Tree/evidence
reads are O(records). MCP context is 12 000 chars with `next_start`; MCP
responses are capped at 1 MB. The shelf adapter scores titles over the index and
reads at most 200 texts of 20 000 characters. The shelf workspace renders 200
rows in a 58 vh scroll region and prints `rendered of total`.

**Tests.** `tests/test_part373_research_workbench.py` (51) covers the plan,
source vocabulary, request record, report spans, retraction, gaps, steering,
auto-kill, tree/evidence, routes, MCP and the measured fixes. The console
harness `design/specs/audits/part365_refimpl/ask_composer_test.js` still passes
16/16. `scripts/spec/resync_complete.py` keeps the carried copies in the
specification equal to the files.

## The reference shelf: identity, versions and trash (PART 422)

Re-uploading the same material is not free: the shelf is generator context, and
context is the budget the run spends. Four identities decide what "the same"
means, and each answers a question the others cannot:

| key | answers | example |
| --- | --- | --- |
| `sha256` of the bytes | is this the same file? | a CV renamed `cv-final.pdf` |
| `canonical_url` | is this the same link? | `page/`, `www.page`, `page?utm_source=x` |
| `text_key` | is this the same document re-encoded? | a PDF and a DOCX of one paper |
| `relation` | is the newer text a superset? | a statement plus one appended section |

`GET/POST /api/v3/references/duplicates` returns the groups (`exact`,
`canonical`, `text`), the superset/subset pairs with `older`/`newer`, the bytes
`reclaimable`, and a `recommendation` under a policy. `POST
/api/v3/references/trash` lists, restores, purges or empties; `remove` moves an
item to trash, the bytes stay for 30 days, and `purge_expired` enforces the
deadline. Nothing deletes automatically: `notify_only` and `sanitize_only`
return ids and bytes, never a drop.

A site key (`https://<host>`) groups pages of one host but never calls them one
document; the honest answer to "same opportunity, another page" is text
similarity, and the shelf reports it rather than guessing.

