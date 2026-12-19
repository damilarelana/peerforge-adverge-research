# Durable task storage

The research console is local-first, but a power loss or a second process must
not leave a report half-written or a reader looking at stale bytes.  The
storage layer in `adverge/storage/` implements the seven local patterns below,
inspired by 3FS's storage design, without adopting a distributed filesystem
stack.

## Patterns and implementation

| Pattern | Implementation | Where |
|---|---|---|
| Data-before-atomic-metadata commit | Files are written into a temporary generation directory, fsynced, renamed into `.generations/<kind>/<generation>/` with a manifest, then a single `current.json` pointer is atomically replaced. A crash before the pointer leaves an ignored temp/orphan; a crash after it keeps the generation authoritative. | `generations.commit_generation` / `generations.read_file` |
| Immutable generations + reader snapshots | `TaskSnapshot` pins one generation and continues returning its files while a newer generation becomes current; files absent from the pinned generation raise instead of reading a newer one. The report loader and final-output route read through the shared `TaskCache`/`generations` path (which still honours a newer explicit direct write). | `snapshots.TaskSnapshot`, `cache.TaskCache` |
| Content-addressed artifacts + GC | Every committed file and built final artifact is stored by SHA-256 under `<state>/.peerforge-store/cas/blobs/`; repeated bytes are reused. Artifact rows carry `sha256` and `cas_sha256`, and `final_artifacts/manifest.json` records the hash references. `cas.gc` removes unreferenced blobs past a grace period. | `cas`, `retrieval.artifacts.build` |
| SQLite WAL metadata index | Rebuildable projection of tasks, generations and artifact hashes (`PRAGMA journal_mode=WAL`, `busy_timeout`). Queries list tasks, filter artifacts and locate artifacts by SHA-256; multiple writers are exercised with real child processes. | `index` |
| Explicit cache invalidation | Cache entries are keyed by pointer bytes + compatibility-file stat; a commit or direct write in another process changes the token on the next read. | `cache.TaskCache`, `report.load_report` |
| Leases, heartbeats, run states | `research.lock` stores pid/lease id; a sibling heartbeat file is refreshed by a daemon thread while a session runs. Readers treat dead pids and expired heartbeats as stale; `recover_stale` removes them. Run states are `queued`, `running`, `committing`, `failed`, `halted`, `completed`, `recovering`, derived from the phase and stored in the session/index. | `leases`, `retrieval.session` |
| Typed metrics | Gauges and cumulative counters survive collection; interval counters, distributions and latency samples (with summary statistics) reset on `collect(reset=True)`. The canonical schema lists storage/generation/CAS/index/cache/lease/artifact series. | `observability/typed_metrics.py` |

## Compatibility

Existing task files (`report.md`, `report.json`, `claims.json`,
`verification_result.json`, `references.bib`, `manuscript_manifest.json`)
remain present as a derived mirror because older readers, browser downloads and
tests read them directly. The generation pointer is authoritative when the
mirror is missing or stale; an explicit direct write whose mtime is newer than
the committed pointer is respected, so legacy tools and tests that edit
`report.json` directly keep working.

## Crash and recovery matrix

- Fail while writing a generation file or manifest: the pointer is untouched,
  temporary directory removed, old direct files and old generation remain.
- Crash after pointer commit, before mirror refresh: reads use the new
  generation and heal the mirror; `generations.recover` performs the same at
  startup/all tasks.
- Dead temporary generation: `generations.recover` removes temp dirs whose pid
  is gone (or are older than one hour) and quarantines a corrupt pointer as
  `current.corrupt`.
- Dead run lock/heartbeat: `leases.recover_stale` removes it; `ResearchSession`
  also recovers through `RunLease.acquire`.
- Concurrent GUI/CLI writers: generation ids are unique; the last pointer
  atomically wins, SQLite WAL serializes index writes, and reads always see a
  complete generation.
- GC safety: a blob referenced by any task generation or artifact manifest is
  kept; unreferenced blobs younger than the grace period are kept for in-flight
  writers.

## Maintenance

```bash
python3 -m adverge.storage.maintenance gc --state <state-root> [--dry-run] [--min-age-seconds 3600]
python3 -m adverge.storage.maintenance recover --state <state-root>
python3 -m adverge.storage.maintenance index --state <state-root>
```

`gc` also accepts `--prune-keep N` to keep the N newest generations per task
and kind (the current generation is always retained). `index` clears and
rebuilds the SQLite projection from task generation manifests, final-artifact
manifests and session state.

## Non-goals

This layer is not a distributed filesystem: no RDMA, chain replication,
erasure coding, FoundationDB/RocksDB, or C++ services.  It is local, stdlib +
SQLite, and sized for a single host.  The 2026-12-18 3FS assessment is in
`docs/handoffs/HANDOFF.md`; the patterns above are the useful subset.
