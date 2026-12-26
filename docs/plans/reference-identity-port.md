# Reference identity across the five repositories — improvement plan

**Scope.** The user's upload/re-upload edge cases: the same file under a new name,
the same link in another spelling, the same document re-encoded, one opportunity
seen from several pages, a newer document that is a superset or subset of an
older one, and the retention choices (keep newest, keep largest, sanitizer-only,
notify-only, 30-day bin, permanent purge). Five products, five stores, one
intended behaviour.

**Status (2026-11-29): DONE.** The port landed in all five. Research shipped
the model (PART 422, 18 tests); supervisor and study landed it as PART 350, job
as PART 352, coding as PART 411 with its test named
`tests/test_part350_ingest_identity.py` (the Part that began the work). Each
store now keys bytes by `sha256`, links by `canonical_url` and documents by
`text_key`, and each has a trash with a 30-day expiry. §1 keeps the pre-port
measurement as the baseline the plan was written against; §3's work packages are
the plan that was executed, not pending work. The one surface still absent is
research's duplicate/trash panel, which research states as a gap (PART 422
§422.4) rather than claiming.

---

## 1. What each store did before the port (measured at plan time)

| repo | upload entry | identity today | trash today | cap | UI surface | tests |
| --- | --- | --- | --- | --- | --- | --- |
| research | `CuratedStore.add_file` / `add_link`; `gui/backend/references_routes.py` | `sha256` for files; **canonical URL + `text_key` + relations since PART 422** | `remove` → trash, `restore`, `purge`, `purge_expired(30d)` | 96 MiB/request, capacity guard | console references panel | `tests/test_part422_reference_identity.py` (18) |
| supervisor | `scripts/ingestion_service.py::save_upload`, `save_link` | filename only (`_unique_name`); `canonical_url` exists but is only used for link comparison, not keying | `delete_paths(purge=False)` → `TRASH_DIR`; `list_trash`, `restore_trash`; **no expiry** | 25 MiB (`PF_INGEST_MAX_UPLOAD_BYTES`) | `native_gui/views/ingestion.py` | needs a new file |
| job | `src/ingestion_center.py` (web + `scripts/ingestion_cli.py`) | filename only | trash batches exist in the CLI (`trash list/restore/empty`) | per service config | web ingestion + CLI | needs a new file |
| study | `native_gui/ingestion/ingestion.py::upload_file` | filename; refuses an existing name | `.trash` is excluded from scans; no upload-level trash | `MAX_UPLOAD_BYTES` | `native_gui/views/ingestion.py` | needs a new file |
| coding | `gui/backend/main.py::upload_files` (`/api/v3/upload`) | filename with `_N` collision suffix; per-task `tasks/<id>/inputs` | none (task deletion is the deletion) | 10 MiB | console upload | needs a new file |

Two facts that shape the port:

* supervisor's `canonical_url` is the *same algorithm* research now ships; it
  should become the one implementation rather than a second copy that drifts.
* coding's uploads are task inputs, not a long-lived shelf. Cross-task dedupe
  there buys storage, not context: the value is a digest and a "same bytes as
  task X" note, not a shared blob the way research's shelf uses one.

## 2. The target model

Four identity keys, one relation, four retention answers. The invariants are
research's PART 422 (INV-6694..6699); this plan applies them, it does not
redefine them.

| key | answers | rule |
| --- | --- | --- |
| `sha256(bytes)` | same file, new name | one item; repeat merges tags/notes; one blob |
| `canonical_url` | same link, another spelling | http/https, `www.`, trailing `/`, `/index.html`, fragment, `utm_*` and click-ids collapse; path case kept; non-http refused |
| `text_key` | same document, re-encoded | digest of markup/case/punctuation/whitespace-normalised text; `""` under 40 normalised chars |
| `relation(old,new)` | newer is a version | word containment ≥95% + strictly larger ⇒ `superset`; symmetric ⇒ `subset`; Jaccard ≥0.5 ⇒ `overlap`; else `disjoint` |
| `site_key` | pages of one host | `https://host` only; never collapses two pages |

Retention: `keep_newest`, `keep_oldest`, `keep_largest` produce a drop list;
`notify_only` and `sanitize_only` produce a `notify` list and `reclaimable`
bytes and **never** a drop. `remove` is a trash move; `restore` reverses it;
`purge` deletes bytes and refuses a non-trashed item; `purge_expired(days=30)`
enforces the deadline.

## 3. Work packages

### W0 — the shared engine (research, shipped)

`adverge/references/identity.py`. Ported verbatim to the others: it is pure
stdlib, imports nothing from a product, and its tests are the contract.
**Nothing to do**; treat the file as the source.

### W1 — supervisor-prep (next; the richest store)

| step | file | change |
| --- | --- | --- |
| 1 | `adverge/references/identity.py`-equivalent | copy `identity.py` to `adverge/ingest/identity.py`; delete supervisor's private `canonical_url` and import the shared one, keeping the function name in the service as a wrapper |
| 2 | `scripts/ingestion_service.py::save_upload` | compute `sha256(data)`; look up an index row; exact hit → **do not write a second file**: merge tags/notes, return `{duplicate_of, note}`, record an `upload_duplicate` event; `replace=True` keeps its current meaning |
| 3 | same function | write the digest and `text_key` into a per-file sidecar (`context/.ingestion/objects.jsonl` or the existing manifest) |
| 4 | `save_link` | key by `canonical_url`, store `canonical` and `site`; an existing canonical returns the item with `duplicate_of` instead of adding a row |
| 5 | `delete_paths`, `list_trash`, `restore_trash` | add `removed_at` to the manifest and `expire_trash(days=30)` that purges only expired batches; `delete_paths(purge=True)` stays the explicit permanent act |
| 6 | new `dedupe_report(policy)` | reuse `identity.plan` over the index; return groups, `reclaimable`, `notify` |
| 7 | `native_gui/views/ingestion.py` | a "Duplicates" panel: groups by key (exact / link / text), a policy selector, a "recommend" list with bytes; a Trash tab with restore/purge/empty and an age column |
| 8 | spec + docs | PART 350 (`guidelines/peerforge-adverge-v9.9-spec.md`), `docs/SPEC_TIP.md` to 350/INV-5096/CHK-673→new, `docs/harness_trust.md`? no — a new section in the ingestion doc; `design/specs/audits/spec_gate.json` to 350 |
| 9 | tests | `tests/test_part350_reference_identity.py`: canonical/plan/relation units + `save_upload` exact-duplicate + `save_link` spelling + trash expiry |
| 10 | seal | add `adverge/ingest/identity.py` and the test to `CONTROL_PLANE_CODE`; `scripts/control_plane_manifest.py --write` after the commit |

Acceptance: `pytest -q tests/test_part350_reference_identity.py` plus the
ingestion suite, `harness_purge_audit`, `control_plane_manifest --check`,
`benchmark_provenance_audit`, `spec_cursor --check`.

### W2 — job-search

Store: `src/ingestion_center.py`; CLI: `scripts/ingestion_cli.py`; web: the
route that calls the same module.

1. Copy the engine to `src/ingest_identity.py` (or a package both `src/` and
   `adverge/` can import; choose the one with an existing package `__init__`).
2. `ingestion_center.save_upload` (or the function the CLI's `upload` calls):
   content digest, dedupe by digest, sidecar index under the context root.
3. `add_link`/link-update path: canonical key; `site` recorded.
4. Trash already has batches; add `removed_at` + `trash expire --days 30`.
5. `dedupe` CLI subcommand mirroring research's report; JSON output for the web.
6. Web route: `/api/.../ingestion/duplicates` + trash actions in the same shape
   as the CLI.
7. Spec: next Part 352 (`guidelines/peerforge-adverge-v9.9-spec.md`), tip to
   352/INV-5153/CHK-673→new, gate to 352.
8. Tests: `tests/test_part352_reference_identity.py` + the ingestion CLI tests.

### W3 — exam-prep/study-prep

Store: `native_gui/ingestion/ingestion.py` (`upload_file`, `_sha256` already
exists for other uses).

1. Copy the engine to `native_gui/ingestion/identity.py`.
2. `upload_file`: digest first; exact duplicate → return the existing `entry`
   with `duplicate_of` instead of refusing (the current "already exists" refusal
   is the filename answer, not the content answer); `text_key` recorded.
3. Trash: `upload` has none; add `trash/` beside `context/` with a manifest,
   `restore_entry`, `purge_entry`, `expire_trash(30)`; `.trash` is already
   excluded from scans, so the workflow is unaffected.
4. `scripts/semantic_dedup.py` stays for question-level similarity; it consumes
   the `text_key` groups rather than re-implementing them.
5. `native_gui/views/ingestion.py`: duplicates panel + trash tab.
6. Spec: next Part 350, tip 350/INV-5096/CHK-673→new, gate 350.
7. Tests: `tests/test_part350_reference_identity.py`.

### W4 — peerforge-adverge-coding

Uploads are per-task inputs; there is no shelf. The honest scope is smaller:

1. Copy the engine to `adverge/ingest/identity.py`.
2. `upload_files`: compute `sha256`; keep a state index
   `$ADVERGE_STATE_DIR/upload_index.jsonl` of `{digest, task_id, path}`; a
   repeated byte sequence within one task returns the existing path with
   `duplicate_of` instead of `name_1.ext`; a cross-task hit is reported as a
   note, not a shared file (task isolation is deliberate).
3. No trash: a task's deletion is its retention. Do **not** add a second
   deletion surface.
4. UI: the upload response already returns `file_paths`; add `duplicates` so the
   console can say "already attached as inputs/x.pdf".
5. Spec: next Part 411.
6. Tests: `tests/test_part411_upload_identity.py`.

W5 (optional, after the four): aliasing for `text_key` variants — one blob for a
re-encoded document, with purge refcounts. Research deliberately keeps separate
blobs today (§422.4); a refcounted alias changes purge semantics and needs its
own Part.

## 4. Cross-cutting engineering

* **One engine, not five.** `identity.py` is pure; copy it byte-for-byte and
  test it in each repo. Divergence is a bug, and `diff` is the check.
* **Index durability.** research keeps `index.json`; supervisor has a manifest;
  job has records; study has its audit. Each port writes its identity fields
  into the store it already has — no second database.
* **Migration.** Existing rows gain defaults (`canonical` computed from `url`,
  `text_key` empty until the next add). A migration command re-scans and fills
  them; it is idempotent and reports how many rows changed.
* **Concurrency.** research's `_locked()` and supervisor's `_mutation_guard()`
  already serialise; the index read-modify-write must stay inside that lock.
* **Quota.** Trash bytes count until purged. `stats` must report
  `live_bytes + trash_bytes`, and `dedupe_report().reclaimable` must be
  `live` duplicates only, or the two numbers will disagree.
* **Security.** Digest is computed over the bytes after the existing
  magic-byte/size checks; canonical URL must not resolve private hosts
  (supervisor already has `allow_private_links`); trash paths stay inside
  `context/`; purge deletes only indexed paths, never a caller-supplied string.
* **Performance.** Groups are `O(n)` over a dict; relations are `O(k²)` over
  items with text and are capped at 200 rows. For a 10k-item shelf, index the
  shingle sets once per request and cache by `text_key` — not per pair.
* **Notifications.** `notify_only` is the in-app feature: the panel shows a
  badge with the count of groups and the reclaimable bytes; nothing is deleted.
  A "sanitizer" run is the same report on a schedule; it writes an event, not a
  deletion.
* **UX.** Every duplicate row names *why* (exact / link / text / superset) and
  opens both items side by side; trash rows show age and days left; purge asks
  for a typed confirmation. Destructive actions are never one click.
* **i18n / a11y.** New strings go through the existing `i18n.js` keys; the
  panel is keyboard reachable and colour is not the only signal.

## 5. The user's bullets, answered by mechanism

| ask | mechanism | research | others |
| --- | --- | --- | --- |
| infinite re-upload → context overflow | capacity guard + exact dedupe (no new blob) + text groups for re-encodes | done | capacity exists; dedupe missing |
| same file, different names | `sha256` | done | all: to do |
| same link, different spellings | `canonical_url` | done | supervisor has the algorithm, unused as a key; others to add |
| same opportunity, different pages | `site_key` groups, `text_key`/`relation` decide | done | to add |
| newer superset / subset of older | `relation`, ordered by `added_at` | done | to add |
| keep newer, delete older | `keep_newest` drop list → trash | done | to add |
| no auto-delete, track duplicates | `sanitize_only` / `duplicates()` | done | to add |
| notification of recommended deletions | `notify_only` + panel badge | report done; UI panel not built | UI + report |
| 30-day bin | `remove` + `purge_expired(30)` | done | supervisor/job have trash without expiry; study/coding none |
| purge the bin permanently | `purge` / `empty` | done | supervisor has `purge=True`; job CLI `trash empty`; study/coding to add |

## 6. Order, gates, risks

Order: **supervisor → job → study → coding**. Supervisor first because its
`canonical_url`, trash and GUI already exist, so the port is wiring, not new
concepts; coding last because its uploads are task-scoped and the value is
smaller.

Each package ends with: tests green, both audits, manifest re-sealed after the
commit, cursor PASS, and a Part that states what it does **not** include.

Risks, named:

* **False positives on `text_key`.** Two pages of one site with boilerplate can
  share a normalised prefix; the 40-char floor and the `site` grouping keep the
  key from merging them, but the relation report is where a human decides.
* **Migration cost.** Re-scanning a large context to fill `text_key` reads every
  file; run it once, report progress, and keep the command idempotent.
* **Trash quota.** A user who trashes without purging keeps paying for the
  bytes; the panel must show `trash_bytes` beside `live_bytes`.
* **Divergent engines.** Four copies of `identity.py` can drift; the test file
  and a `diff` gate in each repo's audit keep them equal.

## 7. Definition of done, per repo

1. `identity.py` present and byte-identical to research's.
2. Upload dedupes exact bytes and records `text_key`; a link dedupes by
   `canonical_url`.
3. `duplicates()` and `recommend(policy)` exposed by API/CLI and rendered in the
   product's UI.
4. `remove` trashes with `removed_at`; `restore`, `purge`, `purge_expired(30)`
   work; quota reports both sides.
5. Tests cover the negative direction (two different documents are not merged;
   a notification deletes nothing) and the positive one.
6. Spec Part with invariants and checks; tip, gate and cursor moved; manifest
   re-sealed after the commit.
7. `pytest`, both audits, and the seal check green.
