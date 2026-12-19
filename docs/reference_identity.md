# Reference identity — what counts as the same thing (PART 422)

The research shelf stores curated sources as content-addressed blobs plus a JSON
index. Identity is decided by content, never by the filename a source happened
to arrive with.

## The keys (`adverge/references/curated.py`)

| key | one value means | where |
| --- | --- | --- |
| `sha256` | the same bytes | blob name |
| `canonical_url` | the same link (scheme/`www`/trailing slash/`index.html`/fragment/`utm_*` collapsed) | item field |
| `text_key` | the same extracted text under another name or format | item field |
| `relation(old,new)` | the newer text is a `superset`/`subset` of the older | pair report |

The three keys are not merged: a link and a PDF of that link are one document
group in `text`, not in `exact`, and the report says which key grouped them.

## The queries

- `CuratedStore.duplicates(include_removed=False)` → groups for `exact`,
  `canonical` and `text`, the superset/subset `relations`, and `reclaimable`
  bytes for the exact groups. It reads; it deletes nothing.
- `CuratedStore.purge_expired(days=30.0)` → purges trashed items whose
  `removed_at` is older than the deadline and removes their blobs, snapshots and
  extracted text; returns the ids and bytes freed. This is the only automatic
  deletion and it is explicit.
- `CuratedStore.purge(ref_id)` removes one trashed item permanently.

Deleting is two-step everywhere: an item is marked `removed` first, and only a
removed item can be purged.

## Surfaces

`/research/sources` renders the shelf (PART 424): the list and inspector, and a
**Shelf health** section with the duplicate report, a retention preview and the
trash. The report is the server's group records; the panel computes no identity.
A retention policy is a preview and sends no delete; `Restore`, `Purge` and
`Empty trash` are the only deletion verbs, and the last two ask twice.

The same report is available without a browser:
`peerforge refs sanitize` scans the whole shelf (read-only), prices a policy and
prints the groups; `--apply --yes` moves the priced drops to the same reversible
trash. It reads the same `duplicates`/`recommend` pair the panel reads.

The Library page indexes `docs` and `data/wiki` and is not a second shelf. The
duplicate/trash surface that this file used to record as absent now exists.

## Limits

- Text identity needs extracted text; a source whose extraction produced
  nothing groups by bytes and canonical URL only.
- `text_key` is empty below 40 normalised characters, so a two-word note is not
  a document.
- Redirects are not followed for identity: two URLs that redirect to one page
  stay two links until a fetch records the final URL.
