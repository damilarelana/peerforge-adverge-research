| Invariant | Line | First statement | Line | Later statement |
|---|---|---|---|---|
| INV-2875 | 92369 | Overlay encodings orthogonal across color, size, opacity, glow, border (was 2948, OVL-7). | 93507 | Overlay system enabled by default. (OVL-1, was 2942). |
| INV-2876 | 92370 | Overlay metrics computed locally, no external calls (was 2949, OVL-8). | 93508 | Every overlay has name, color, metric type, data mapping. (OVL-2, was 2943). |
| INV-2877 | 92371 | Structural query tools exposed via MCP (was 2950, MCP-S-1). | 93509 | Overlays persist in `adverge/overlays/`. (OVL-3, was 2944). |
| INV-2878 | 92372 | get_blast_radius returns depth-aware rings (was 2951, MCP-S-2). | 93510 | Multiple overlays active simultaneously. (OVL-4, was 2945). |
| INV-2879 | 92373 | All structural queries read-only (was 2952, MCP-S-3). | 93511 | Overlapping areas show combined indicators. (OVL-5, was 2946). |
| INV-2880 | 92374 | Query results cached with TTL (was 2953, MCP-S-4). | 93512 | AI highlights saveable as persistent overlays. (OVL-6, was 2947). |
| INV-2881 | 92375 | Structural queries fail open with empty result (was 2954, MCP-S-5). | 93513 | Encodings (color, size, opacity, glow, border) orthogonal. (OVL-7, was 2948). |
| INV-2882 | 92376 | Visual verification opt-in per category (was 2955, VVC-1). | 93514 | Overlay metrics computed locally. (OVL-8, was 2949). |
| INV-2883 | 92377 | Rendered artifact inspected via headless screenshot (was 2956, VVC-2). | 93515 | Structural query tools exposed via MCP. (MCP-S-1, was 2950). |
| INV-2884 | 92378 | Visual issues are critique objections, never gate failures (was 2957, VVC-3). | 93516 | `get_blast_radius` returns depth-aware rings. (MCP-S-2, was 2951). |
| INV-2885 | 92379 | Visual verification respects FREEZE-1 as advisory (was 2958, VVC-4). | 93517 | All structural queries read-only. (MCP-S-3, was 2952). |
| INV-3027 | 94035 | `arXiv:2603.12345`–`12349` (line 41950 region), `arXiv:2605.12357`, `arXiv:2603.23234`, `arXiv:2608. | 94054 | Listed arXiv IDs are illustrative verification-required (§201.7). |
| INV-3028 | 94036 | every `487 invariants` statement (lines 7546/7617/8382) is historical and superseded; authoritative  | 94055 | 487-invariant statements are historical (§201.7). |
| INV-3029 | 94037 | the v8.19 banner header (`Next free PART: 196`, `Next free invariant: 2992`) is historical bytes pre | 94056 | Tail marker wins over banner header on next-free counts (§201.7). |
| INV-3030 | 94038 | `/ /` (pipe-space-pipe) is never valid JS/bash; 3157 raw hits are overwhelmingly markdown table sepa | 94057 | `//` in code, tables in prose; code-fence-only `/ /` gate (§201.7). |
| INV-3031 | 94039 | PART 199 canonical is the splice-hazard closure (§201 header); PART 200 canonical is runtime-hardeni | 94058 | Canonical PART 199/200 win over historical aliases (§201 header). |
| INV-3032 | 94040 | hash-bucket vectors (`compute_embedding`, `_compute_embedding`) are deterministic lexical similarity | 94059 | Hash vectors are lexical similarity only (§201.7). |
| INV-3033 | 94104 | Python fences use flattened 1-space indent (verified: `convergence.py` block nests `with`/`data =` a | 94139 | Python fences re-indented from semantics; copy-paste indent forbidden (§202.1). |
| INV-3034 | 94105 | 153 `/ /` lines inside fenced js (e.g. `this.status?.installed / / false`, `verification.reasoning_m | 94140 | `//` in js/bash fences; fence-scoped `/ /` gate (§202.1). |
| INV-3035 | 94109 | canonical unit is percent 0–100 everywhere. Fixes: schema line ~2349 (`0..1`) reads percent; produce | 94141 | Coverage canonical percent 0–100 with normalized tiebreak (§202.2). |
| INV-3036 | 94113 | `run_release_gate(Path(benchmark_dir))` (line 5984) vs `def run_release_gate(benchmark_dir: Path, co | 94142 | `run_release_gate` arity fixed with config default (§202.3). |
| INV-3037 | 94114 | `async def run_task(..., session_config: dict = {})` mutable default → `None` + `or {}`; `app.start_ | 94143 | Service defaults/guards/streaming-cap fixed (§202.3). |
| INV-3038 | 94118 | Tier-3 arms returning `0.8/0.7/0.75` (line 23599) and `0.6/0.5/0.55` (line 23608) are REFERENCE BASE | 94144 | Tier-3 scores labeled simulated reference baselines (§202.4). |
| INV-3039 | 94119 | Tier-2 word-set overlap (lines 23582–23587) is lexical, not semantic; `_embedding_model = None` (lin | 94145 | Lexical-only labels; deferred no-ops registered disabled (§202.4). |
| INV-3040 | 94123 | canonical event aliases (emitted → listened): `maze_step_added`/`maze_branch_added`/`maze_completed` | 94146 | Event alias table dual-send/dual-accept (§202.5). |
| INV-3041 | 94124 | canonical MODES registry is the union with aliases: `main_sidekick` ≡ `main_sidekick_ac`; `llm_verif | 94147 | MODES union registry with alias resolution (§202.5). |
| INV-3042 | 94128 | drift modal (lines 51766–51772) and compaction modals (lines 56599–56605, 75600–75606) gain `keydown | 94148 | Modal Escape/aria, namespaced task id, populated shapes (§202.6). |
| INV-3043 | 94132 | 56 `elided` markers (44 in 121–201 scope, e.g. 47921/49157) coexist with self-contained claims — `se | 94149 | Elided/Part-7/count reading rules; fence-scoped placeholder gate (§202.7). |
| INV-3044 | 94133 | listed arXiv IDs (`2603.12345–12349`, `2605.12357`, `2603.23234`, `2608.27454`, plus in-scope real-f | 94150 | arXiv verification-required rule extended (§202.7). |
| INV-3162 | 96807 | Progressive verification results are keyed by `(agent_id, draft_content_hash)`; results whose hash n | 96894 | each result is bound to the draft content hash at submit time.""" |
| INV-4401 | 129784 | `BATCH_EMPTY_HANDLING` / Empty batches return immediately / `adverge/kernal/batch_executor.py` | 144799 | Bounded tool results, 4000-byte cap, evidence typing / INV-4931 |
| INV-4402 | 129785 | `BATCH_SPLIT_LOGIC` / Large batches are split correctly / `adverge/kernal/batch_executor.py` | 144800 | `attribution_chain` required except root nodes / INV-4932 |
| INV-4403 | 129786 | `SPECULATIVE_PATH_LIMIT` / Speculative paths never exceed `max_paths` / `adverge/kernal/speculative_ | 144801 | Faithfulness bonus +0.10 / penalty -0.15 / INV-4933 |
| INV-4404 | 129787 | `SPECULATIVE_TIMEOUT_ENFORCEMENT` / Speculative execution respects `timeout_seconds` / `adverge/kern | 144802 | Stdlib-only `read_tool` inspect mode / INV-4934 |
| INV-4405 | 129788 | `SPECULATIVE_SELECTION_STRATEGY` / Best result selected per `selection_strategy` / `adverge/kernal/s | 144803 | FREEZE-1 additive-only guarantee / INV-4935 |
| INV-4842 | 136331 | only the active phase body + global preamble is injected into any agent prompt. Nothing from other p | 136663 | `RI-ISO-1` / REQUIRED / Only the active phase body + global preamble is injected into any agent prom |
| INV-5011 | 152024 | grounded objections block convergence; hypothetical do not. | 152493 | `ERPS_GROUNDING_ENABLED` / The Epistemic Grounding Filter is enabled by default and runs after CVAL  |
| INV-5012 | 152025 | every objection is annotated; nothing is silently dropped. | 152494 | `ERPS_NO_SILENT_DROP` / Every objection is annotated with `_epistemic_tier` and `_epistemic_reason`; |
| INV-5013 | 152047 | if a REVISE round adds over-engineering markers and there are 0 grounded objections, | 152495 | `ERPS_OVER_ENGINEERING_FLAG` / A REVISE round that adds over-engineering markers with zero grounded  |
| INV-5021 | 152167 | gate runs at INGESTION, before mode dispatch. | 152503 | `ERPS_GATE_RUNS_AT_INGESTION` / The Architectural Invariant Gate runs at INGESTION, before mode disp |
| INV-5022 | 152168 | violations block dispatch with structured error. | 152504 | `ERPS_GATE_BLOCKS_VIOLATIONS` / A declared-invariant violation blocks dispatch with `status: blocked |
| INV-5023 | 152169 | gate is deterministic and side-effect-free. | 152505 | `ERPS_GATE_DETERMINISTIC` / The gate is deterministic and side-effect-free; running it twice on the  |
| INV-5031 | 152351 | every draft is recorded as a changeset in ledger/changesets.jsonl. | 152513 | `ERPS_CHANGESET_LEDGER` / Every draft is recorded as a changeset in `adverge/ledger/changesets.jsonl |
| INV-5032 | 152352 | blobs are content-addressed and deduped automatically. | 152514 | `ERPS_BLOB_CONTENT_ADDRESSED` / Blobs are stored content-addressed under `adverge/blobs/<sha[:2]>/<s |
| INV-5033 | 152353 | changeset is derived from draft + parent; never authoritative over draft file. | 152515 | `ERPS_CHANGESET_DERIVED` / A changeset is derived from the draft file + optional parent changeset; t |
| INV-5034 | 152450 | exact overlap if two changesets share any delta blob. | 152516 | `ERPS_EXACT_OVERLAP` / Two changesets with any shared delta blob have `changeset_overlap_score == 1. |
| INV-5041 | 152767 | lesson requires evidence (distinctive lines). | 152913 | `LCP_LESSON_REQUIRES_EVIDENCE` / Every captured lesson cites ≥1 distinctive line from `winner_lines  |
| INV-5042 | 152768 | lesson text bounded to 500 chars. | 152914 | `LCP_LESSON_BOUNDED` / Lesson text ≤500 chars; each evidence line ≤100 chars. |
| INV-5048 | 152801 | category-scoped. INV-5049: deterministic sort.""" | 152920 | `LCP_CATEGORY_SCOPED` / Lessons from category A never injected into category B. |
| INV-5053 | 152769 | refuses lessons containing banned agent identifiers. | 152925 | `LCP_REFUSES_BANNED` / Lessons containing banned-agent identifiers are refused at capture. |
| INV-5054 | 152871 | returns list of REQUIRED outputs NOT mentioned in draft. | 152926 | `COV_REQUIRED_OUTPUTS_CHECKED` / Every REQUIRED output from WorkingContract is checked against every |
| INV-5055 | 152872 | substring match, case-insensitive. | 152927 | `COV_SUBSTRING_MATCH` / Coverage is substring match, case-insensitive; no regex (avoids false positi |
| INV-5056 | 152873 | no LLM. | 152928 | `COV_NO_LLM` / Coverage check is pure string ops. Zero LLM. |
| INV-5066 | 153173 | information content = binary entropy, peaks at pass_rate=0.5. | 153351 | `FGF_INFORMATION_CONTENT` / Information content = binary entropy H(p), 0 at p∈{0,1}, 1 at p=0.5. |
| INV-5266 | 158055 | REQUIRED / Arena allocator is enabled by default (`performance.gpu.micro_optimizations.arena_allocat | 159158 | ARENA-1 / REQUIRED / Arena allocator is enabled by default. |
| INV-5267 | 158056 | REQUIRED / Arena is allocated once at init and reset (not freed) at semantic boundaries. | 159159 | ARENA-2 / REQUIRED / Arena is reset (not freed) at semantic boundaries. |
| INV-5268 | 158057 | REQUIRED / Arena exhaustion falls back to default allocator without crashing. | 159160 | ARENA-3 / REQUIRED / Arena exhaustion falls back without crashing. |
| INV-5269 | 158058 | RECOMMENDED / Arena size is configurable (default 256 MB). | 159161 | ARENA-4 / RECOMMENDED / Arena size is configurable. |
| INV-5270 | 158213 | REQUIRED / Pinned transfer is enabled by default when CUDA is available. | 159162 | PIN-1 / REQUIRED / Pinned transfer is enabled by default when CUDA is available. |
| INV-5271 | 158214 | REQUIRED / Host buffers are pre-allocated and reused; no per-call `pin_memory()`. | 159163 | PIN-2 / REQUIRED / Host buffers are pre-allocated and reused. |
| INV-5272 | 158215 | REQUIRED / Explicit `sync()` is called at AC round boundaries. | 159164 | PIN-3 / REQUIRED / Explicit sync at AC round boundaries. |
| INV-5273 | 158216 | RECOMMENDED / Fallback to synchronous `.to(device)` when pinned memory is unavailable. | 159165 | PIN-4 / RECOMMENDED / Fallback to synchronous transfer when pinned memory unavailable. |
| INV-5274 | 158368 | REQUIRED / Kernel fusion is enabled by default when `torch.compile` is available. | 159166 | FUSE-1 / REQUIRED / Kernel fusion is enabled by default when `torch.compile` is available. |
| INV-5275 | 158369 | REQUIRED / Warmup is performed once at init, not on the hot path. | 159167 | FUSE-2 / REQUIRED / Warmup is performed once at init. |
| INV-5276 | 158370 | REQUIRED / Fallback to eager execution on compilation or warmup failure. | 159168 | FUSE-3 / REQUIRED / Fallback to eager on compilation/warmup failure. |
| INV-5277 | 158371 | RECOMMENDED / Mode is configurable (`reduce-overhead` default; `max-autotune` optional). | 159169 | FUSE-4 / RECOMMENDED / Mode is configurable. |
| INV-5278 | 158578 | REQUIRED / KV quantization is enabled by default when local inference is enabled. | 159170 | KIVI-1 / REQUIRED / KV quantization is enabled by default when local inference is enabled. |
| INV-5279 | 158579 | REQUIRED / Keys are quantized per-channel; values are quantized per-token. | 159171 | KIVI-2 / REQUIRED / Keys per-channel; values per-token. |
| INV-5280 | 158580 | REQUIRED / A residual window of ≥128 recent tokens remains in FP16. | 159172 | KIVI-3 / REQUIRED / Residual window ≥128 tokens in FP16. |
| INV-5281 | 158581 | REQUIRED / Keys are only quantized when ≥`group_size` tokens have aged out (fixes silent no-op). | 159173 | KIVI-4 / REQUIRED / Keys only quantized when ≥`group_size` tokens aged out. |
| INV-5282 | 158726 | REQUIRED / Prefix cache is enabled by default when local inference is enabled. | 159174 | PC-1 / REQUIRED / Prefix cache is enabled by default when local inference is enabled. |
| INV-5283 | 158727 | REQUIRED / Cache key is SHA256 hash of the prompt prefix. | 159175 | PC-2 / REQUIRED / Cache key is SHA256 hash of prefix. |
| INV-5284 | 158728 | REQUIRED / TTL eviction and LRU eviction are enforced. | 159176 | PC-3 / REQUIRED / TTL and LRU eviction enforced. |
| INV-5285 | 158945 | REQUIRED / Roofline observer is enabled by default. | 159177 | ROOF-1 / REQUIRED / Roofline observer is enabled by default. |
| INV-5286 | 158946 | REQUIRED / Observer is advisory only; never gates, blocks, or overrides. | 159178 | ROOF-2 / REQUIRED / Observer is advisory only. |
| INV-5287 | 158947 | REQUIRED / Machine roofline constants for RTX 2070 are documented and used. | 159179 | ROOF-3 / REQUIRED / RTX 2070 roofline constants documented and used. |
| INV-5288 | 158948 | RECOMMENDED / Reports are emitted via `roofline_report` SSE event. | 159180 | ROOF-4 / RECOMMENDED / Reports emitted via SSE. |
| INV-5290 | 159082 | REQUIRED / Any new CUDA leaf must ship with a profiling recipe before release. | 159182 | PROF-1 / REQUIRED / New CUDA leaves ship with profiling recipe. |
| INV-5291 | 159083 | RECOMMENDED / Profiling recipes are stored in `docs/profiling/`. | 159183 | PROF-2 / RECOMMENDED / Recipes stored in `docs/profiling/`. |
