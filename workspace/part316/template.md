# PART 316 — UI/UX INFORMATION ARCHITECTURE, DENSITY CRAFT, AND CURATED SOURCES

> **Document:** `design/spec/adverge_research_creation_plan_v9.9-spec.md`
> **Base:** all earlier Parts preserved byte-verbatim; this Part is appended.
> **Precedence:** PART 316 > PART 315 > PART 314 > PART 313 > … on touched surfaces only. Where this Part defines a navigation tier, a hub, a tooltip rule, a density value or a source kind, it is authoritative; where an earlier Part defines panel content, routes or geometry, that Part remains authoritative and is not restated here.
> **Identifier allocation:** PART 316; INV-5448..INV-5485 (38); CHK-681..CHK-733 (53).
> **Next free after this Part:** PART 317; INV-5486; CHK-734.
> **Hardware envelope (normative, unchanged):** 7-core CPU, 64 GB RAM, 8 GB NVIDIA RTX 2070 (Turing TU106, SM 7.5), `max_concurrent_agents ≤ 4`; no FP8, NVFP4, TMA or NVLink assumptions. Every GPU path degrades to CPU.
> **Nature:** additive. No panel is deleted, no destination is added, no route is renamed, no colour token is changed. This Part fixes the arrangement of what already exists, adds one missing capability (curated sources), and turns four prose rules into gates.
> **Self-containment:** every module, script, stylesheet, route, invariant and test in this Part is stated in full below. No section asks the reader to consult a source plan.

---

## 316.0 Why this Part exists

### 316.0.1 What was read, and what was not

The reference product for this Part is the sibling repository `supervisor-prep`, read as **source**, not as screenshots:

| What was read | Why it was read |
|---|---|
| `docs/gui/progressive-disclosure.html` | Its own doctrine page: the ordering rule that the screenshots only imply |
| `docs/gui/landing.html`, `docs/gui/links.html`, `docs/gui/settings.html` | The hub, the curated-links workspace, and the settings shell as separate surfaces |
| `docs/GUI_UX_BENCHMARKS.md` | Its record of which patterns were adopted, from where, and which were explicitly rejected |
| `gui/frontend/home.css`, `mission-control.css`, `home.js`, `settings-ingestion.js` | The actual type ramp, spacing values, rail width and step numbering |
| `gui/frontend/index.html` of this repository | To measure the current surface rather than describe it: 14 controls, 15 untitled |

The reference product's own doctrine is one sentence: **launch control first and always visible, context second, navigation third, everything read occasionally behind one Advanced disclosure.** Its screens show the consequence: a hub with three sections, a numbered ingestion flow, and a footer disclosure holding paths and terminal commands.

### 316.0.2 What is copied, and what is not

Copied — principles and shapes, never content:

| Copied | Why it works there, and therefore here |
|---|---|
| The four-question order (what is this → what is waiting → where am I → everything else) | A page is a position in a workflow, not an inventory of features |
| Three rail shapes (visible list, counted groups, one Advanced) | 26 flat links is the same wall as 26 stacked panels |
| Numbered steps on any flow that accepts uploads | The user needs to know whether they are adding, reviewing or done |
| Micro-header grammar (9.5 px, uppercase, tracked, muted, right-aligned count) | Density without headings is a list; density with micro-headers is a table |
| Verbs that need a selection live in the inspector | A toolbar of seven dead buttons is what "clustered like Salesforce" describes |
| `title=` on every control, stating what *and* when | The cheapest usability fix that exists |
| Honest verdicts (`200` is not content; a fake zero is a fabricated number; a tombstone beats a delete) | These are already this specification's rules elsewhere; here they reach the GUI |
| Render cap plus "N of M shown" | An uncapped list is megabytes of DOM behind an unusable scrollbar |

Not copied, deliberately:

| Not copied | Reason |
|---|---|
| Its palette, its monospace typeface, its `--bg`/`--cyan` tokens | PART 313 §313.4.4 already owns colour and typeface. Copying tokens would be a restyle, and the defect is information architecture, not theming |
| Its content (opportunities, deadlines, wiki pages, providers, free-pool) | A metrics band carrying numbers the reader cannot act on is a thing to drop, not port |
| Its read-only posture | This GUI writes (uploads, steering, approvals). The rule kept is propose-then-confirm, not read-only |
| Its single-server route names and `localStorage` keys | This product has its own routes and its own persistence contract |
| A sixth destination | The one thing the reference product does not have is a product with fifty panels. Five destinations stay five |

### 316.0.3 The eight defects this Part closes

Each row names a measured fact, not an impression.

| ID | Defect | Evidence |
|---|---|---|
| D-316-01 | The destination rail is a flat list. `observatory` carries 26 entries, `runs` 12, `library` 11, `research` 6, `settings` 4 — all marked `Rail? yes`. | §313.4.6 mapping table; §313.4.3 `RAIL_ORDER` |
| D-316-02 | Nothing states what a destination shows on arrival. The rule is "the rail lists only the active destination's panels" (§313.4.5 rule 3); the main view is whatever the first panel renders. | §313.4.5, §313.4.8 |
| D-316-03 | The rail prints panel ids as link text (`link.textContent = entry.id`), so a navigation item reads `pattern-observatory`. There is no label or hint map. | §313.4.3 `renderRail()` |
| D-316-04 | The theme contract has colour, geometry and responsiveness but no type ramp and no row grammar. Line height is a single `1.5`. A dense surface therefore has one size. | §313.4.4 |
| D-316-05 | Tooltip coverage is one invariant for one control (`UI-30`, the mode selector). Measured on the current shell: 14 controls in `index.html`, 13 without `title`; two further controls built in JS (`architecture-panel.js`, `integrity-panel.js`) with none. 0 of 16 titled. | `scripts/gui/audit_tooltips.py` run against `gui/frontend` |
| D-316-06 | No durable, project-scoped place for material the *user* vouches for. The chat composer accepts files (`§10.5`, saved to `tasks/<task_id>/inputs/`, per task and gone with it); `§181.5` ingests eight path-configured technical feeds with no user authorship, no images and no links the user chooses. Zero occurrences of "curated reference", "reference library" or "reference shelf" anywhere in this file. | `§10.5`, `§181.5`, grep over the whole document |
| D-316-07 | Surfaces are inventories. No rule derives "what is waiting" from artifacts, so the first screen of a destination cannot answer what to press next. | §313.4.7 covers loading/empty/error, not next action |
| D-316-08 | The banner's next-free triple is stale by 47 invariant numbers and 34 check numbers: it claims INV-5401 / CHK-647 are free, while PART 314's own ledger already defines INV-5401..5447 and CHK-647..680 in its absorbed plan rows. | measured over the whole file: max INV 5447, max CHK 680 |

### 316.0.4 Scope: what this Part does not do

- It adds **no** destination and **no** top-level navigation item. `DESTINATIONS.length` stays 5 and `validate()` still fails on 6.
- It adds **one** panel (`sources`) and **one** full-width drill-down route (`/research/sources`), because curated sources did not exist anywhere and the work differs from reading a run.
- It deletes **no** panel. The three strip mounts stop being rail links; they keep their routes and their rendering.
- It changes **no** colour. `density.css` adds tokens and rules; it does not override `--pf-bg`, `--pf-text`, `--pf-accent` or any other PART 313 token except `--pf-rail-width`, which widens to 248 px because the rail now carries grouped labels rather than slugs.
- It adds **no** new feature beyond the shelf: no chart, no panel, no metric, no mode.

### 316.0.5 Identifier reconciliation

PART 316 and the ranges INV-5401..5447 / CHK-647..680 are already occupied by the normative draft blocks embedded in PART 314's absorbed plan rows (§314.30.48–§314.30.71). Those blocks define a different feature set — mode-layer default matrix, RSI configuration, diagram replacement ledger — and they are contract, not placeholder. This Part therefore takes **PART 316** and the identifiers that follow the true maximum in this file, measured rather than assumed.

| Range | Banner claimed next free | Actually defined in this file | This Part takes | Next free after |
|---|---|---|---|---|
| PART | 315 | 315 drafted in §314.30.x | 316 | 317 |
| INV | 5401 | 5447 | 5448..5485 | 5486 |
| CHK | 647 | 680 | 681..733 | 734 |

Two consequences, stated because a reader would otherwise assume the banner was right:

- The pre-316 banner's next-free triple was stale by 47 invariant numbers and 34 check numbers (D-316-08). §316.16 corrects the chain. The draft in §314.30.x keeps its numbers untouched.
- The draft Part 315 remains owed. This Part does not write it, supersede it, or renumber it. A build that needs the mode-layer matrix or the RSI config block reads §314.30.x, which is where those bodies live.

---

## 316.1 The four source kinds (normative taxonomy)

A run can be given material from four places. They are not interchangeable, and the GUI must never present them as one thing.

| Kind | Owner | Lifetime | Who vouches | Where it appears |
|---|---|---|---|---|
| **Authored input** | the prompt | one run | the user, in prose | Research hub, first step |
| **Attached input** | `tasks/<task_id>/inputs/` | one task | the user, at send time | chat composer chip row |
| **Curated source** | `references/` (this Part) | until removed | the user, deliberately | `/research/sources` |
| **Discovered source** | the discovery subsystem | per finding | nobody; it carries provenance and a verdict | Library, per run |

**Rule (normative).** A file attached in the chat is *not* a curated source, and the reverse. The composer offers one control that promotes an attachment to the shelf (`Keep for later`), and that control copies into the shelf through the same `add_file` call the workspace uses. There is no second storage path, and an attachment that was never promoted is never presented as durable.

The distinction answers the question "is the chat upload enough": **no, it answers a different question.** A chat attachment says *use this for this run*. The shelf says *this is what I consider true; use it whenever relevant and tell me when you did*. The second statement needs persistence, de-duplication, provenance and a usage record, which is exactly what §316.6 adds.

---

## 316.2 Destination hubs

### 316.2.1 The rule

**Rule — INV-5448 (normative).** Every destination renders a hub before any panel. The hub answers, in this order and with no element between them:

1. **What is this** — one `h1` and one sentence, no metaphor.
2. **What is waiting** — one computed line and exactly one primary control.
3. **Where am I** — at most five steps with live state, exactly one marked current (or one failed).
4. **Everything else** — the destination's tier-1 cards, each with a real count, then the rail.

The hub is not a dashboard. It carries no chart, no sparkline and no aggregate the user cannot act on. Its only job is to make the first press obvious.

### 316.2.2 The next-action algorithm

**Rule — INV-5449 (normative).** The waiting line is derived from artifacts, never from a stored flag and never from what the user remembers doing. The rule: **pick the earliest step whose input is non-empty, in the pipeline's own order, and print the count that justifies it.** A step the page can state in one sentence cannot drift from the numbers printed beside it.

**Rule — INV-5450 (normative).** A field the hub was not given is rendered as `cannot read <field>`, never as `0`. A zero the payload does not contain is a fabricated number, and a fabricated zero reads as "nothing to do" when the truth is "we do not know".

**Rule — INV-5451 (normative).** `STEPS[destination]` has at most five entries, and `steps()` returns exactly one `current` or one `failed` for any input, including an empty context.

The per-destination derivations are the module body in §316.2.3. Two are worth stating because they are product decisions:

- **Research never blocks on curated sources.** With a prompt and a mode but no references, the line reads "No curated sources yet. The run can start without them." The shelf is context, not a gate; a gate here would make the first run of a new project five clicks long.
- **Library refuses to invent a zero.** If the report index did not return, the headline is "Cannot read what has been published", not "0 published". The second sentence would be a claim about the world derived from a failed request.

### 316.2.3 Complete module `gui/frontend/hub.js`

<<<FILE:hub.js>>>

---

## 316.3 Rail tiering

### 316.3.1 The rule

**Rule — INV-5452 (normative).** A destination rail renders in at most three shapes plus one consumer set:

- **tier 1** — always visible links, **at most six per destination**;
- **groups** — named `<details>` blocks, **closed by default**, each summary carrying its panel count;
- **advanced** — one disclosure at the foot of the rail, closed by default;
- **consumers** — mounts that render into the persistent strip and are therefore not navigation.

**Rule — INV-5453 (normative).** The partition is total. `validate(nav)` returns `{ok:false}` when a rail id is unclassified, classified twice, owned by another destination, or when a group is empty. A tier edit can never silently drop a panel from the rail.

**Rule — INV-5454 (normative).** A consumer (`metrics-rail`, `status-strip`, `bottom-cards`) is not rendered as a link. A navigation entry named `status-strip` points at nothing a user can open; the surface it feeds is on screen already.

**Rule — INV-5455 (normative).** Every rail panel has a human label and a hint of at most 108 characters. `pattern-observatory` is a slug, not a label; `Pattern observatory` is the label, and the hint says what it shows *and* when to open it.

### 316.3.2 The partition for all 60 panels

| Destination | Tier 1 (visible) | Groups (closed) | Advanced | Consumers |
|---|---|---|---|---|
| Research | `research`, `sources` | External feeds: `ingest` | `idea-rl`, `hybrid`, `magero`, `autoresearcher` | — |
| Runs | `pipeline-status`, `approvals`, `trace-view` | Agents and collaboration: `agents-view`, `subagent-tree`, `collab`, `admission` | `speedrun-view`, `a2a-view`, `continuity-view`, `activity`, `workflow` | — |
| Library | `docs`, `reports`, `search` | Knowledge: `compounding`, `importance`, `c4` | `env-synth`, `formalization`, `scheduled-compaction`, `sessions`, `skill-distill` | — |
| Observatory | `observability`, `budget-view`, `integrity` | Learning: `pattern-observatory`, `blind-spot`, `blindspot-atlas`, `afee`, `jev`, `phc`; Quality: `quality`, `fidelity`, `roofline`, `odx`, `mi`, `optimization`; Platform: `architecture`, `distributed`, `chaos`, `testing`, `security`, `security-supply-chain`, `governance`, `bus` | — | `metrics-rail`, `status-strip`, `bottom-cards` |
| Settings | `settings`, `matrix-config` | Platform: `dx`, `deployment` | — | — |

Observatory is the case that mattered: 26 links become **3 links and 3 counted groups**, which is a rail that can be scanned in four eye movements instead of scanned by scrolling. `summarize("observatory")` returns `3 visible · Learning 6 · Quality 6 · Platform 8 · 0 advanced`, and the contract test asserts that string's prefix.

### 316.3.3 Complete module `gui/frontend/rail-tiers.js`

<<<FILE:rail-tiers.js>>>

### 316.3.4 The additive delta to `gui/frontend/nav.js`

`nav.js` (§313.4.3) gains exactly one panel and no other change. A builder replaces the file with the body below; a reviewer can verify that the diff is these two lines and nothing else, because `T-316-02` asserts the full `RAIL_ORDER.research` array and `T-316-01` asserts the destination list is unchanged.

```diff
     research: "research",
+    sources: "research",
@@
-    research: ["research", "idea-rl", "hybrid", "magero", "autoresearcher",
-               "ingest"],
+    research: ["research", "sources", "idea-rl", "hybrid", "magero",
+               "autoresearcher", "ingest"],
```

The partition rule is enforced against the *merged* model, so the delta and the tier table cannot drift apart: `rail-tiers.validate(nav)` reads `nav.RAIL_ORDER` and `nav.PANEL_TO_DESTINATION` rather than keeping its own copy.

---

## 316.4 Density contract

### 316.4.1 The type ramp

Five sizes, two line heights, one tracking value. Eight sizes is how a dense page starts to read as a document; five is how it reads as an instrument.

| Token | Value | Used for |
|---|---|---|
| `--pf-fs-micro` | 9.5 px | group headers, counts, badge text, kickers |
| `--pf-fs-small` | 10.5 px | row meta, hints, secondary actions |
| `--pf-fs-body` | 12.5 px | body copy, row names, rail links |
| `--pf-fs-title` | 15 px | card titles, the next-action headline |
| `--pf-fs-h1` | 21 px | one per surface |

**Rule — INV-5456 (normative).** A new surface uses tokens only. A raw `font-size: 13px` in a new rule is a defect: it cannot be re-themed and it drifts from the ramp the moment a token changes.

The values are measured from the reference product (`home.css`: 9/10/11/12/13 px; `h1` 21 px; micro tracking `.07–.1em`), mapped onto this product's token names. Its monospace stack is **not** adopted; `theme.css` keeps `system-ui`.

### 316.4.2 Row grammar

**Rule — INV-5457 (normative).** A group header is `.pf-micro`: uppercase, `--pf-fs-micro`, `--pf-track` letter-spacing, muted, with its count right-aligned **on the same row**. A header without a count states a category; a header with a count states a size, which is what the reader needs before deciding to open it.

**Rule — INV-5458 (normative).** A list row is `.pf-row`: one hairline separator, no zebra striping, no border per row. A bordered card per row is what makes 26 rows read as 26 boxes.

**Rule — INV-5459 (normative).** A row with more than three facts becomes a two-line cell — name on line one, identifier muted on line two with a `title` — never five narrow columns. Five columns clip the action column at 1280 px; two lines do not.

**Rule — INV-5460 (normative).** A list that can hold thousands of rows caps its render at 200 and prints `N of M shown` beside a counted filter. An uncapped list is megabytes of DOM behind an unusable scrollbar, and its length is not evidence the queue is healthy.

### 316.4.3 The tile admission test

**Rule — INV-5461 (normative).** A number earns a tile only if it changes a decision. At most **six** tiles per surface, and each tile's label names the decision it feeds ("3 degraded", not "Total checks"). The admission test, applied to every candidate number:

1. If this number were different, would the user press a different control? If no, it is a fact, not a tile — put it in the inspector.
2. Can the number be recomputed from an artifact the page already reads? If no, it will drift from the list beside it.
3. Does the tile's own label say what to do when it is non-zero? If no, the tile is decoration.

This test is why the hub carries no KPI strip: `Research` needs four facts and three of them belong to the next-action line.

### 316.4.4 Complete stylesheet `gui/frontend/density.css`

<<<FILE:density.css>>>

### 316.4.5 Reconciliation with PART 285

PART 285 defines five composition primitives (D1 status strip, D2 rail card, D3 bottom card row, D4 severity-tinted event row, D5 big-number strip) and a dense-metrics card grammar. Those remain authoritative for **geometry and content**. This Part adds what PART 285 does not state:

| Surface | PART 285 says | PART 316 adds |
|---|---|---|
| D5 big-number strip | shape, sparkline, CSS | the admission test (INV-5461): ≤6 tiles, each naming a decision |
| D2 rail card | collapsible card with summary line | these cards live inside a group in the rail; the group's count is the summary |
| Event rows (D4) | severity tint and shape | the row grammar (INV-5458, INV-5459) and the render cap (INV-5460) |
| Type | no ramp | the five-size ramp (INV-5456) and the micro-header grammar (INV-5457) |

No PART 285 value is contradicted. Where both apply, PART 285's geometry wins and this Part's type and admission rules govern.

---

## 316.5 Tooltip contract and gate

### 316.5.1 The rule

**Rule — INV-5462 (normative).** Every interactive element — `a`, `button`, `input`, `select`, `textarea`, and any element carrying `role="button"` — carries a `title` that states **what it does and when to use it**. `aria-label` is not a substitute: it names the control for assistive technology, and the rule here is about the user who is looking at a screen and cannot tell what a button is for.

Exempt, each with a reason: hidden and file inputs (the visible button that opens them is the titled control), the skip link (read first by screen readers), and templated attributes (`title="{{ ... }}"`) whose value is supplied at render time.

**Rule — INV-5463 (normative).** The proof is a rendered tree, not a template scan. `T-316-28..30` render the rail, every hub and the sources workspace into a DOM stub and assert that the resulting tree contains **zero** untitled interactive nodes. A static scan cannot see a control built from a template literal, which is exactly how the two mute buttons in `architecture-panel.js` and `integrity-panel.js` were built.

**Rule — INV-5464 (normative).** The gate is wired, not remembered. `scripts/gui/audit_tooltips.py` exits 1 on any untitled control and runs as a numbered conformance step. A gate that runs when someone remembers is decoration.

### 316.5.2 Measured baseline

The gate's first run, against the fourteen-panel proof of concept that stood in
`index.html` before this Part:

```
gui/frontend/index.html (html)          13 controls without title
  <select id="locale-switcher" aria-label="Language">
  <button type="button" data-role="toggle" aria-label="Collapse observability panel">
  … 11 more panel toggles
gui/frontend/architecture-panel.js (js)  <button onclick="architecturePanel.load()">🔄</button>
gui/frontend/integrity-panel.js (js)     <button onclick="integrityPanel.load()">🔄</button>
1 page(s), 16 module(s), 14 control(s), 15 untitled
```

Sixteen controls, none titled. The two 🔄 buttons are the case that matters: they
are built inside a template literal, so an HTML-only scan reports nothing and the
user gets an unlabelled refresh glyph in two panels.

After the shell and the two panel modules were retitled, the same command on the
same tree:

```
1 page(s), 21 module(s), 22 control(s), 0 untitled
```

22 controls, 0 untitled, exit 0. The count rose because the shell added the
header links, the theme toggle, the command palette button, the language select
and the curated-sources toolbar — every one of them titled on creation.

### 316.5.3 Complete gate `scripts/gui/audit_tooltips.py`

<<<FILE:audit_tooltips.py>>>

---

## 316.6 The Reference Shelf — curated sources

### 316.6.1 Data model

**Rule — INV-5465 (normative).** The four source kinds of §316.1 have one owner each. The shelf owns *curated* sources only, and it never reads or writes `tasks/<task_id>/inputs/`.

**Rule — INV-5466 (normative).** Identity is content-addressed: a file is `ref-<sha256[:16]>` of its bytes; a link is `lnk-<sha256(url)[:16]>`. Two files with the same bytes are one item; two links with the same URL are one item.

**Rule — INV-5467 (normative).** Re-adding an existing item merges its tags and bumps `version`. It never creates a second row.

A record, stated in full because every consumer reads these fields:

| Field | Type | Meaning |
|---|---|---|
| `id` | string | `ref-…` or `lnk-…`; stable across re-adds |
| `kind` | `file` \| `image` \| `link` | drives the inspector and the extractor |
| `title` | string | file name, page title, or the URL when a page had no title |
| `origin` | `upload` \| `link` \| `chat-attachment` | how it arrived; `chat-attachment` marks a promoted composer file |
| `sha256` | string | of the bytes actually stored |
| `bytes` | int | stored size; for a link this is the fetched body size |
| `mime` | string | guessed from the suffix for files, from `Content-Type` for links |
| `added_at` | float | epoch seconds; the list sorts on it, newest first |
| `status` | `ready` \| `attachment_only` \| `unusable` \| `removed` | what a run may do with it |
| `extractor` | `text` \| `pymupdf` \| `tesseract` \| `html` \| `none` | which path produced the text |
| `text_path` | string | relative path to the extracted text, empty when there is none |
| `snapshot_path` | string | relative path to the link provenance JSON |
| `url`, `verdict`, `reason` | string | link only: what was requested, what came back, why |
| `tags`, `notes` | list, string | user metadata |
| `version`, `uses`, `last_used_run` | int, int, string | provenance of change and of consumption |

### 316.6.2 Storage layout and the five rules

```
references/
  index.json                 {"schema_version": 1, "items": {id: record}}
  blobs/<sha256>             uploaded bytes, content-addressed
  extracted/<id>.txt         extracted text, one file per item
  snapshots/<sha256[:16]>.json   link provenance (no body)
  snapshots/<sha256[:16]>.txt    link snapshot text
  usage.jsonl                one line per run that consumed the shelf
  .lock                      create-exclusive writer lock
```

**Rule — INV-5468 (normative).** An image with no OCR backend, or a PDF with no parser, is recorded `attachment_only` with `extractor: "none"`. It is never reported as extracted and never passed to the model as text.

**Rule — INV-5469 (normative).** A link verdict is one of `ok`, `empty`, `blocked`, `error`, `too_large`, `unsupported`. A 200 status alone never yields `ok`: `ok` requires extracted text of at least `min_chars` (default 200). A JavaScript shell answering 200 with 30 characters is `empty`, and the reason says so.

**Rule — INV-5470 (normative).** An `unusable` item stays on the shelf with its verdict and reason. Removing it is a deliberate act by the user, not a side effect of a failed fetch.

**Rule — INV-5471 (normative).** `remove()` tombstones (`status: "removed"`) and keeps the blob and the snapshot. Clearing rows so a list looks clean destroys the only evidence of what a run consumed.

**Rule — INV-5472 (normative).** The index is written to a temporary file in the same directory and renamed; the writer takes a create-exclusive lock with a bounded wait and releases it in `finally`.

**Rule — INV-5473 (normative).** Capacity limits (`max_items`, `max_bytes`, `max_item_bytes`) refuse with a message naming the limit. No path truncates silently.

### 316.6.3 Complete module `adverge/references/curated.py`

<<<FILE:curated.py>>>

### 316.6.4 Complete module `adverge/references/linkfetch.py`

<<<FILE:linkfetch.py>>>

### 316.6.5 Verdict honesty table

**Rule — INV-5476 (normative).** The network guard refuses a host that resolves to a private, loopback, link-local, reserved, multicast or unspecified address unless `allow_private_links` is set, and **every redirect hop is re-checked**. `urllib`'s default handler follows up to ten redirects silently, which would make the guard a one-time check on the first URL only; this module installs a no-redirect handler and follows hops itself.

| Observed | Verdict | What the user sees | What a run does |
|---|---|---|---|
| 200, ≥200 chars of text | `ok` | `ready` | text enters context, id recorded |
| 200, <200 chars (JS shell, login form, `#root` div) | `empty` | `unusable` + "a page this short is a shell…" | nothing enters context |
| 401 / 403 / 429 / 451 | `blocked` | `unusable` + the status | nothing; retry offered |
| other non-2xx | `error` | `unusable` + the status | nothing |
| body over `max_bytes` | `too_large` | `unusable` + the limit | nothing |
| non-http(s), or a private address | `unsupported` | `unusable` + the reason | nothing; the URL is not fetched |
| file, text extracted | `ready` | the extractor name | text enters context |
| image/PDF, no extractor | `attachment_only` | "stored, no text" | nothing enters context; the item is still available to a human |

### 316.6.6 Extraction matrix

| Suffix | Extractor | When it is absent |
|---|---|---|
| `.txt .md .rst .json .yaml .yml .csv .tsv .py .js .ts .html .htm .xml .toml .ini .cfg .log .sql` | `text` (UTF-8, errors replaced) | — |
| `.pdf` | `pymupdf` (PyMuPDF `fitz`) | `none` → `attachment_only` |
| `.png .jpg .jpeg .gif .webp .bmp .tiff .tif .svg` | `tesseract` (pytesseract + Pillow) | `none` → `attachment_only` |
| anything else | `none` | `attachment_only` |

An SVG is an image for classification and a text file for extraction only when saved with an `.svg` suffix that the text table does not claim; it therefore lands in `attachment_only` unless OCR reads it, which is the honest answer — this specification does not pretend to rasterise SVG.

---

## 316.7 Surfaces: GUI, API, CLI

### 316.7.1 Route `/research/sources`

One full-width drill-down from the Research destination. It is **not** a sixth destination: `destinationFor("/research/sources")` returns `research` under §313.4.3, so the header, the status strip and the rail behave exactly as they do on the hub.

**Rule — INV-5478 (normative).** The workspace has three numbered steps, and the toolbar holds only the verbs that create (`Add files`, `Add link`, `More`). `Retry`, `Open extracted text` and `Remove` live in the inspector, because they need a selection. The inspector's empty state is the one place that explains the list, the status vocabulary and where new material belongs.

**Rule — INV-5479 (normative).** The native shell uses the same five destinations, the same tier partition, the same route and the same shortcut set. It is a different renderer, not a different information architecture. `nav.js` and `rail-tiers.js` are pure models and are imported by both shells; the Tauri shell must not re-declare destinations.

### 316.7.2 Complete module `gui/frontend/sources-workspace.js`

<<<FILE:sources-workspace.js>>>

### 316.7.3 Complete route module `gui/backend/references_routes.py`

`gui/backend/main.py` is a stdlib-only router: a `ROUTES` table of
`{method, path, handler}` where a handler takes a parsed JSON body (or `None`)
and returns `(status, payload)`. There is no web framework in this tree, so the
contract here is that table's, not a framework's. Two consequences are visible in
the module below and are not negotiable:

- **Uploads are base64 in the body, not multipart.** The router parses JSON only.
  A browser reads the file, the server decodes it, and every refused file comes
  back with its reason and its name.
- **Arguments travel in the body, not the query string.** A handler that reads
  `?id=` cannot be called by this router, so `text`, `remove`, `retry` and `tags`
  are POST with an `id` field.

`ROUTES_EXTENSION` is merged by `main.py` in one statement at import time, so the
route table stays the single list of what the backend serves.

<<<FILE:references_routes.py>>>

### 316.7.4 CLI `adverge refs …`

<<<FILE:refs_cli.py>>>

### 316.7.5 Native parity

The Tauri shell (`native-gui/src-tauri`) renders the same `hub.js`, `rail-tiers.js` and `sources-workspace.js` against the same routes. Parity is a testable property, not a promise: the shell's destination list, tier partition and shortcut map are read from the two pure modules at build time, and a conformance check asserts that its compiled map equals `AdvergeNav.RAIL_ORDER` joined with `AdvergeRail.TIERS`.

---

### 316.7.6 Complete module `gui/frontend/shell.js`

The shell is the only place that decides what is on screen: it binds the five
header links that the markup already carries, renders the rail from
`AdvergeRail.render`, renders the hub into the active destination, and reveals
only the mounts that belong to that destination.

**Rule — INV-5482 (normative).** A rail id with no mount in this build shows one shared empty state
naming the specification section that defines the surface. It is never a blank
box that reads as a working panel with no data, and it is never forty-five
individual stubs.

<<<FILE:shell.js>>>

### 316.7.7 Complete module `gui/frontend/boot.js`

The bootstrap wires the four models to one page and is deliberately dull: no
retry loop, no polling, no optimistic state. Its one interesting property is that
a missing model is *reported into the rail* rather than swallowed — a silent
early return is how a page ships looking finished while nothing is mounted.

<<<FILE:boot.js>>>

### 316.7.8 Complete page `gui/frontend/index.html`

The page is generated from the fourteen panel sections that already existed, so a
reviewer can diff it by eye: each section is byte-identical apart from the
`data-panel` attribute and the `title` on its toggle. The five views, the header,
the rail, the inspector and the status strip are the shell's own furniture.

<<<FILE:index.html>>>

## 316.8 Consumer wiring

**Rule — INV-5474 (normative).** Only `ready` items enter generator context. Truncation is marked in the block, never silent.

**Rule — INV-5475 (normative).** Every run that was given a references block records the ids it consumed in `usage.jsonl` and on each item (`last_used_run`, `uses`). A run that used nothing records nothing; an empty log line is a claim that something was used.

| Consumer | What it receives | Call site |
|---|---|---|
| `P0_INGESTION` context assembly | `render_context_block(store.context_for())` appended after the task description | `adverge/orchestrator.py` `run_pipeline()`, before mode dispatch |
| Discovery query generator (PART 92) | the titles only, as seed vocabulary | `adverge/research/discovery.py`, prompt assembly |
| Pattern Observatory (PART 151) | one `reference_used` event per id per run | `adverge/pattern_observatory/collector.py`, `collect_run()` |
| Paper grounding (PART 266) | a shelf id is a citable source with a real hash, so a claim can cite it | `adverge/paper_grounding/gate.py` citation resolver |
| Compaction (PART 124) | items marked `pinned` (tag) are `must-retain` | `adverge/memory/compactor.py`, retention filter |

The orchestrator insertion is three statements and is stated here exactly, because an integration point described in prose is an integration point that will be implemented three different ways:

```python
# adverge/orchestrator.py — run_pipeline(), immediately after task_dir is created
from adverge.references.curated import shelf_from_config, render_context_block
_shelf = shelf_from_config(config)
_ref_text, _ref_ids = render_context_block(_shelf.context_for(max_chars=context_reference_chars))
if _ref_text:
    task_description = task_description + _ref_text
    _shelf.record_use(task_id, _ref_ids)
context["reference_ids"] = _ref_ids
```

`context_reference_chars` is a config value (§316.9), default `12000`. When the shelf is empty, `_ref_text` is `""`, no heading is added, and `context["reference_ids"]` is `[]` — an empty heading would imply material that is not there.

---

## 316.9 Configuration

```json
{
  "references": {
    "dir": "references",
    "max_items": 5000,
    "max_bytes": 2147483648,
    "max_item_bytes": 67108864,
    "allow_private_links": false,
    "min_chars": 200,
    "context_reference_chars": 12000
  },
  "ui": {
    "rail_tier_cap": 6,
    "rail_groups_open": [],
    "list_render_cap": 200,
    "tooltip_gate": true
  }
}
```

Two values are policy, not preference: `allow_private_links` is `false` so a shelf cannot be pointed at `localhost` or an RFC1918 address by default, and `tooltip_gate` is `true` so the gate cannot be switched off by a build that is in a hurry.

---

## 316.10 Invariants

| ID | Statement | Enforced by |
|---|---|---|
| **INV-5448** | Every destination renders a hub before any panel, in the order: heading and sentence, waiting line with one primary control, at most five steps, tier-1 cards. | `hub.js` `render()`; T-316-29 |
| **INV-5449** | The waiting line is derived from artifacts by choosing the earliest non-empty step in pipeline order, and prints the count that justifies it. | `hub.js` `nextAction()`; T-316-09..13 |
| **INV-5450** | A field the hub was not given renders `cannot read <field>`, never `0`. | `hub.js` `unknown()`; T-316-12, T-316-14 |
| **INV-5451** | `STEPS[destination]` has at most five entries and yields exactly one `current` or `failed` for any input. | `hub.js` `steps()`; T-316-15 |
| **INV-5452** | Tier 1 has at most six links per destination; groups are closed by default; there is at most one advanced disclosure. | `rail-tiers.js`; T-316-04 |
| **INV-5453** | Every rail id is classified exactly once and owned by the destination it is listed under; `validate()` fails otherwise. | `rail-tiers.js` `validate()`; T-316-03, T-316-07 |
| **INV-5454** | `metrics-rail`, `status-strip` and `bottom-cards` are consumers and are not rendered as rail links. | `rail-tiers.js` `CONSUMERS`; T-316-05 |
| **INV-5455** | Every rail panel has a label and a hint of at most 108 characters, and every hint says what and when. | `LABEL`, `HINT`; T-316-06 |
| **INV-5456** | New surfaces use the five-size ramp tokens only; no raw font size in a new rule. | `density.css`; review gate |
| **INV-5457** | Group headers are uppercase, `--pf-fs-micro`, tracked, muted, with a right-aligned count on the same row. | `.pf-micro`, group summaries |
| **INV-5458** | List rows use one hairline separator, no zebra striping and no border per row. | `.pf-row` |
| **INV-5459** | A row with more than three facts is a two-line cell, not five columns. | `.pf-row-name` + `.pf-row-meta` |
| **INV-5460** | A list caps its render at 200 rows and prints `N of M shown` beside a counted filter. | `sources-workspace.js`; T-316-30 |
| **INV-5461** | At most six number tiles per surface, and each tile's label names the decision it feeds. | hub design; review gate |
| **INV-5462** | Every interactive element carries a `title` stating what it does and when to use it. | gate; T-316-28..30 |
| **INV-5463** | The rendered tree of every new surface contains zero untitled interactive nodes. | `test_render_titles.js` |
| **INV-5464** | The tooltip gate runs as a numbered conformance step and exits 1 on any untitled control. | `audit_tooltips.py` |
| **INV-5465** | The four source kinds have one owner each; the shelf never reads or writes task input directories. | `curated.py` |
| **INV-5466** | Item identity is content-addressed: `ref-<sha256[:16]>` for bytes, `lnk-<sha256(url)[:16]>` for links. | `curated.py`; T-316-17 |
| **INV-5467** | Re-adding an item merges tags and bumps `version`; it never creates a second row. | T-316-18 |
| **INV-5468** | An item with no extractor is `attachment_only` and is never passed to the model as text. | T-316-19, T-316-25 |
| **INV-5469** | A link verdict is one of six values, and `ok` requires extracted text of at least `min_chars`. | `linkfetch.py`; T-316-20..22 |
| **INV-5470** | An unusable item remains on the shelf with its verdict and reason. | T-316-22 |
| **INV-5471** | Removal tombstones the item and keeps its blob and snapshot. | T-316-26 |
| **INV-5472** | The index is written atomically under a create-exclusive lock with a bounded wait. | `_locked()`, `_save()` |
| **INV-5473** | Capacity refusals name the limit; no path truncates silently. | `_guard_capacity()`; T-316-27 |
| **INV-5474** | Only `ready` items enter generator context, and truncation is marked. | `context_for()`, `render_context_block()`; T-316-31 |
| **INV-5475** | Every run given a references block records its ids in `usage.jsonl` and per item. | `record_use()`; T-316-33 |
| **INV-5476** | Non-public addresses are refused and every redirect hop is re-checked before it is fetched. | `host_allowed()`, `_NoRedirect`; T-316-23, T-316-24 |
| **INV-5477** | An empty shelf adds no references section to the prompt. | T-316-32 |
| **INV-5478** | The sources workspace has three numbered steps; the toolbar holds only create verbs and selection-dependent verbs live in the inspector. | `sources-workspace.js`; T-316-30 |
| **INV-5479** | The native shell reads destinations, tiers and shortcuts from the same two pure modules and does not re-declare them. | parity check; §316.7.5 |
| **INV-5480** | The header carries exactly one link per destination, bound from the markup; a second set is never appended by script. | `shell.js` `buildHeader()`; T-316-46 |
| **INV-5481** | Every destination has one hub host and one mount container, and every panel section carries `data-panel` so the rail can reach it. | `index.html`; T-316-45..48 |
| **INV-5482** | A rail id with no mount renders one shared empty state naming the defining section, never a blank panel. | `shell.js` `emptyState()` |
| **INV-5483** | The reference API follows the stdlib router contract: `(status, payload)`, base64 uploads, refusals named per file, and a 404 that names the missing id. | `references_routes.py`; T-316-35..44 |
| **INV-5484** | The native shell declares exactly one window whose URL carries no panel fragment; the five destinations live in the header. | `tauri.conf.json`; T-316-52 |
| **INV-5485** | `references_context()` never raises, returns `("", [])` for an empty shelf, and records usage only when ids were actually used. | `orchestrator.py`; T-316-31 |

---

## 316.11 Conformance tests

The 53 tests below are executable, not prose. JS tests are one file per surface; the Python test runs the shelf against a local HTTP server and never touches the network.

| Check | Test | Asserts | Result |
|---|---|---|---|
| CHK-681 | T-316-01 | Five destinations, unchanged ids and order | PASS |
| CHK-682 | T-316-02 | `RAIL_ORDER.research` is `research, sources, idea-rl, hybrid, magero, autoresearcher, ingest` | PASS |
| CHK-683 | T-316-03 | `validate(nav)` returns `{ok:true}` over the real model | PASS |
| CHK-684 | T-316-04 | No destination exceeds six tier-1 links | PASS |
| CHK-685 | T-316-05 | Strip consumers are not classified into any tier | PASS |
| CHK-686 | T-316-06 | Every panel has a label and a hint within the length bounds | PASS |
| CHK-687 | T-316-07 | A model with a ghost panel is rejected | PASS |
| CHK-688 | T-316-08 | `summarize("observatory")` names three visible and the advanced count | PASS |
| CHK-689 | T-316-09 | Untouched Research points at the describe step | PASS |
| CHK-690 | T-316-10 | A prompt without a mode points at the mode step | PASS |
| CHK-691 | T-316-11 | Ready-to-run states the reference count; zero is allowed | PASS |
| CHK-692 | T-316-12 | A missing field renders `cannot read`, not `0` | PASS |
| CHK-693 | T-316-13 | A failed run names its exit code and phase | PASS |
| CHK-694 | T-316-14 | Library refuses to invent a zero when the index did not return | PASS |
| CHK-695 | T-316-15 | Every destination has ≤5 steps and exactly one current | PASS |
| CHK-696 | T-316-16 | Hub cards carry real counts and the tier-1 set only | PASS |
| CHK-697 | T-316-17 | A text file is extracted, `ready`, `ref-` id | PASS |
| CHK-698 | T-316-18 | Same bytes twice is one item, version 2, tags merged | PASS |
| CHK-699 | T-316-19 | An image with no OCR is `attachment_only`, extractor `none` | PASS |
| CHK-700 | T-316-20 | A readable link is `ready` with a snapshot and a title | PASS |
| CHK-701 | T-316-21 | A 200 with no content is `empty`, not `ok` | PASS |
| CHK-702 | T-316-22 | A 403 is `blocked` and the item stays listed | PASS |
| CHK-703 | T-316-23 | A loopback URL is refused without `allow_private` | PASS |
| CHK-704 | T-316-24 | A redirect is followed and recorded | PASS |
| CHK-705 | T-316-25 | Only `ready` items reach context | PASS |
| CHK-706 | T-316-26 | Removal tombstones and keeps blob and snapshot | PASS |
| CHK-707 | T-316-27 | The fifth item is refused with the limit in the message | PASS |
| CHK-708 | T-316-28 | 57 rail controls, zero untitled | PASS |
| CHK-709 | T-316-29 | Five hubs, 18 controls, zero untitled, one call to action each | PASS |
| CHK-710 | T-316-30 | Sources workspace: three steps, three toolbar verbs, zero untitled | PASS |
| CHK-711 | T-316-31 | The prompt block names every id it returns | PASS |
| CHK-712 | T-316-32 | Truncation is reported on the last included block | PASS |
| CHK-713 | T-316-33 | An empty shelf produces no section at all | PASS |
| CHK-714 | T-316-34 | `record_use` updates the item and appends one usage line | PASS |
| CHK-715 | T-316-35 | An empty shelf lists nothing and reports real stats | PASS |
| CHK-716 | T-316-36 | A base64 upload is decoded, stored and ready | PASS |
| CHK-717 | T-316-37 | A file with no body is refused by name | PASS |
| CHK-718 | T-316-38 | Invalid base64 is refused with the encoding reason | PASS |
| CHK-719 | T-316-39 | The 20-file cap is named and the count is returned | PASS |
| CHK-720 | T-316-40 | A malformed body is a 400 naming the field | PASS |
| CHK-721 | T-316-41 | Extracted text comes back with its id | PASS |
| CHK-722 | T-316-42 | An unknown id is a 404 naming the id | PASS |
| CHK-723 | T-316-43 | Removal tombstones and the list stops showing it | PASS |
| CHK-724 | T-316-44 | A non-http scheme is refused before any fetch | PASS |
| CHK-725 | T-316-45 | Five `.pf-view` sections, one per destination, in order | PASS |
| CHK-726 | T-316-46 | Five header links, one per destination, no duplicates | PASS |
| CHK-727 | T-316-47 | One hub host per destination | PASS |
| CHK-728 | T-316-48 | Fourteen panel mounts survive with `data-panel` | PASS |
| CHK-729 | T-316-49 | Zero untitled controls in the page | PASS |
| CHK-730 | T-316-50 | Every asset the page loads exists on disk | PASS |
| CHK-731 | T-316-51 | Every script the page loads parses | PASS |
| CHK-732 | T-316-52 | The native shell declares one window with no panel fragment | PASS |
| CHK-733 | T-316-53 | The curated-sources drill-down host exists | PASS |

Run commands, in the order the gate runs them:

```bash
node --check gui/frontend/nav.js
node --check gui/frontend/rail-tiers.js
node --check gui/frontend/hub.js
node --check gui/frontend/sources-workspace.js
node design/spec/audits/part316_refimpl/test_rail_tiers.js
node design/spec/audits/part316_refimpl/test_hub.js
node design/spec/audits/part316_refimpl/test_render_titles.js
python3 design/spec/audits/part316_refimpl/test_shelf.py
python3 design/spec/audits/part316_refimpl/test_api.py
python3 design/spec/audits/part316_refimpl/test_shell.py
python3 scripts/gui/audit_tooltips.py gui/frontend
```

The tooltip gate is green on this tree (22 controls, 0 untitled, exit 0). It was added red, ran red at 15, and the 15 defects it found are the ones this Part fixes — a gate added already green has never been shown to detect anything.

The three JS test files are stated in full below so the suite survives without the working tree.

<<<FILE:test_rail_tiers.js>>>

<<<FILE:test_hub.js>>>

<<<FILE:test_render_titles.js>>>

<<<FILE:test_shelf.py>>>

<<<FILE:test_api.py>>>

<<<FILE:test_shell.py>>>

---

## 316.12 Files checklist

| File | Action | Owner |
|---|---|---|
| `gui/frontend/nav.js` | UPDATE (two lines: `sources` panel, research rail) | §316.3.4 |
| `gui/frontend/rail-tiers.js` | CREATE | §316.3.3 |
| `gui/frontend/hub.js` | CREATE | §316.2.3 |
| `gui/frontend/density.css` | CREATE | §316.4.4 |
| `gui/frontend/sources-workspace.js` | CREATE | §316.7.2 |
| `gui/frontend/index.html` | UPDATE (load `density.css`, `rail-tiers.js`, `hub.js`; one hub host per destination; title every control) | §316.5 |
| `gui/frontend/app.js` | UPDATE (mount hub before rail, render rail through `AdvergeRail.render`) | §316.2, §316.3 |
| `gui/backend/references_routes.py` | CREATE | §316.7.3 |
| `gui/backend/main.py` | UPDATE (one `include_router` line) | §316.7.3 |
| `adverge/references/__init__.py` | CREATE | §316.6 |
| `adverge/references/curated.py` | CREATE | §316.6.3 |
| `adverge/references/linkfetch.py` | CREATE | §316.6.4 |
| `adverge/orchestrator.py` | UPDATE (three statements in `run_pipeline`) | §316.8 |
| `adverge/research/discovery.py` | UPDATE (seed vocabulary from titles) | §316.8 |
| `adverge/pattern_observatory/collector.py` | UPDATE (emit `reference_used`) | §316.8 |
| `adverge/paper_grounding/gate.py` | UPDATE (resolve a shelf id as a citation) | §316.8 |
| `adverge/memory/compactor.py` | UPDATE (pinned tag is must-retain) | §316.8 |
| `adverge/config.json` | UPDATE (`references` and `ui` blocks) | §316.9 |
| `peerforge/cli.py` | UPDATE (register `refs`) | §316.7.4 |
| `scripts/gui/audit_tooltips.py` | CREATE | §316.5.3 |
| `design/spec/audits/part316_refimpl/test_rail_tiers.js` | CREATE | §316.11 |
| `design/spec/audits/part316_refimpl/test_hub.js` | CREATE | §316.11 |
| `design/spec/audits/part316_refimpl/test_render_titles.js` | CREATE | §316.11 |
| `design/spec/audits/part316_refimpl/test_shelf.py` | CREATE | §316.11 |
| `gui/frontend/shell.js` | CREATE | §316.7.6 |
| `gui/frontend/boot.js` | CREATE | §316.7.7 |
| `gui/frontend/index.html` | REPLACE (five views, fourteen mounts, every control titled) | §316.7.6 |
| `gui/frontend/architecture-panel.js`, `integrity-panel.js` | UPDATE (title the refresh control) | §316.5 |
| `native-gui/src-tauri/tauri.conf.json` | UPDATE (one window, no per-panel URLs) | §316.7.5 |
| `adverge/orchestrator.py` | UPDATE (`references_context`) | §316.8 |
| `peerforge/cli.py` | UPDATE (`refs` subcommand) | §316.7.4 |
| `design/spec/audits/part316_refimpl/test_api.py` | CREATE | §316.11 |
| `design/spec/audits/part316_refimpl/test_shell.py` | CREATE | §316.11 |

---

## 316.13 Diagrams

### 316.13.1 Destination, hub, rail, view

```mermaid
flowchart TD
  H["Header: 5 destinations, run indicator, palette, theme"] --> D{Destination active}
  D --> HUB["Hub: h1 + sentence, waiting line + one CTA, steps, tier-1 cards"]
  HUB --> T1["Tier 1 links (max 6)"]
  HUB --> G["Named groups, closed, counted"]
  HUB --> A["Advanced disclosure, closed"]
  T1 --> V["One view at a time"]
  G --> V
  A --> V
  V --> I["Inspector: the selected object"]
  H --> S["Status strip: persistent"]
  C["metrics-rail, status-strip, bottom-cards"] --> S
```

### 316.13.2 Curated source lifecycle

```mermaid
flowchart LR
  F["File or image"] --> H1{"sha256 seen?"}
  H1 -- yes --> M["Merge tags, version + 1"]
  H1 -- no --> X{"Extractor for suffix?"}
  X -- yes --> R["status ready, text stored"]
  X -- no --> AO["status attachment_only"]
  L["Link"] --> G{"Public address and each hop?"}
  G -- no --> U["verdict unsupported, status unusable"]
  G -- yes --> F1{"Fetch verdict"}
  F1 -- ok --> R
  F1 -- empty/blocked/error/too_large --> U
  R --> CTX["context_for: only ready"]
  CTX --> BLK["render_context_block: ids + text"]
  BLK --> USE["record_use: usage.jsonl"]
  AO --> INS["Available to a human, never to the model"]
  U --> INS
```

### 316.13.3 ASCII — the Observatory rail before and after

```
BEFORE (26 flat links)                AFTER (3 links + 3 counted groups)
---------------------------------     ----------------------------------------
observability                         Observability
pattern-observatory                   Budget
blind-spot                            Integrity
blindspot-atlas                       ▸ LEARNING                    6
integrity                             ▸ QUALITY                     6
afee                                  ▸ PLATFORM                    8
fidelity
quality                               (strip mounts no longer listed)
roofline
odx
architecture
distributed
chaos
testing
security-supply-chain
security
mi
optimization
metrics-rail
status-strip
bottom-cards
budget-view
jev
governance
bus
phc
```

---

## 316.14 Edge cases

| Case | Required behaviour |
|---|---|
| Shelf directory is read-only | `add_file` raises `ShelfError` naming the path; the workspace shows the reason in its notice region; nothing partially written |
| `index.json` corrupt | `ShelfError` naming the JSON error; the workspace refuses to render counts rather than showing zero items |
| Two writers at once | The second waits up to 5 s then raises `ShelfError` naming the lock file; no lost update |
| Link returns 200 with 30 characters | `empty`; the item is `unusable` with the reason; retry is offered |
| Link redirects to `169.254.169.254` | `unsupported` at the hop; the request is never sent |
| Upload of 25 files | First 20 processed; 5 returned in `refused` with the cap in the reason |
| Image with no OCR installed | `attachment_only`, extractor `none`, "stored, no text" in the inspector |
| Item removed then re-added | Same id (content-addressed), status returns to `ready`, version continues from the tombstone |
| Empty shelf | No references section in the prompt; Research hub says the run can start without them |
| Destination with no advanced entries | No advanced disclosure is rendered; no empty summary |
| Rail id added without a tier | `validate()` fails; the build must not ship |
| Hub context missing entirely | Every line reads `cannot read …`; no zero is shown |
| Native shell offline | Same destinations and tiers from the cached model; strip shows `offline`; writes disabled with a reason |

---

## 316.15 Reconciliation: what this Part supersedes

| Earlier statement | Location | Status after this Part |
|---|---|---|
| "The rail lists only the active destination's panels." | §313.4.5 rule 3 | Kept. This Part adds the tiering that decides *which* panels are visible without a click |
| "The gear may still collapse the rail." | §313.4.2 | Kept. The gear stays a collapse control; the tier table is the information architecture |
| 59 panels, all `Rail? yes` | §313.4.6 | Superseded on the `Rail?` column only. Every panel keeps its destination; three become consumers and the rest gain a tier |
| `renderRail()` printing `entry.id` as link text | §313.4.3 | Superseded. Labels and hints come from `rail-tiers.js` |
| Theme contract with no type ramp | §313.4.4 | Extended. Colour and geometry unchanged; the ramp lives in `density.css` |
| D5 big-number strip with no admission rule | PART 285 §285.5 | Extended by INV-5461; PART 285's geometry is unchanged |
| Files attach only through the chat composer | §10.5 | Kept for per-task input. Curated sources are a separate kind with their own store and surface |
| Eight technical feed adapters | §181.5 | Kept. That is *external* ingestion: path-configured, no user authorship, no images; it is not the shelf |
| `validate()` on 34 panels | §313.4.3 | Superseded in count only: 60 rail ids after this Part (59 panels plus `sources`), of which 3 are consumers |

Nothing in PART 1–314 is edited. The two-line delta to `nav.js` is the only change to an existing module body, and §316.3.4 states it as a diff with a test that pins both sides.

---

## 316.16 Next free

After PART 316:

* **Next free PART:** 317
* **Next free invariant:** INV-5486
* **Next free check:** CHK-734

---

# END-SPEC ADDENDUM — PART 316

> **Next free after PART 316:** PART 317; INV-5486; CHK-734.
