# Evidence-backed paper variants

`adverge/paper/manuscript.py` is the manuscript compiler for papers that carry
their own experimental, benchmark, systems or theory artifacts. It is separate
from the everyday `report.md`/`report.tex` export:

- Place an evidence bundle at `tasks/<id>/paper_artifacts.json`.
- `research export --format tex` / `tex_pdf` (and the GUI's Download `.tex`)
  automatically compile from that bundle and write `references.bib` and
  `manuscript_manifest.json` beside the task.
- Without a bundle, the existing deterministic article renderer is unchanged.

The compiler is **evidence-first**: it produces a LaTeX article, BibTeX, a
verification report and a release manifest from recorded artifacts. Missing
evidence is a named blocker, never a fabricated claim, number, citation, table
or plot.

## Bundle contract (summary)

A bundle records `paper_type` (`method`, `benchmark`, `systems`, `theory`,
`review`, `prose`), `title`, `authors`, verified `citations`, structured
evidence collections (`experiments`, `datasets`, `baselines`, `ablations`,
`scaling`, `model_runs`, `metric_audit`, `human_eval`, `benchmark`, `protocol`,
`system`, `method`, `theorems`), optional `tables`/`figures`, `sections`
(claims with `text`, `evidence` refs and `citations`), `limitations`, `license`,
 `ethics` and `release` links.

## Figures, recorded assets and generated renders

Figure entries are rendered deterministically into the LaTeX source. Data
figures use PGFPlots/TikZ (the preamble adds `xcolor`, `pgfplots` and
`graphicx` only when needed), so they compile with the same local `pdflatex`
run and no Python plotting library or shell escape.

- `bar`, `grouped_bar`, `stacked_bar`: `labels` plus `series` entries with
  numeric `values`, optional `errors`, `xlabel`, `ylabel`, `title`, `logy`.
- `line`, `scatter`: numeric `x` (or `labels`) plus one or more
  `series` entries with `values`/`y` and optional `errors`.
- `heatmap`: rectangular numeric `matrix`, optional `x_labels`, `y_labels`,
  `colormap`, `colorbar`.
- `surface`: numeric `z` matrix with optional `x`/`y` grids, `colormap` and
  `colorbar`; rendered as a PGFPlots 3D surface.
- `multi_panel`: `panels` list of child figure specs; each child is rendered
  with its own caption in a two-column grid.
- `image`: a *recorded* `asset` path relative to the task directory, PNG/JPG/
  PDF only, or an `asset_id` recorded through `adverge/paper/assets.py`. The
  compiler verifies the file stays inside the task directory, checks the
  optional `sha256` or manifest digest, copies it into the temporary compile
  directory for `\includegraphics`, and records its digest plus provenance in
  `checks.figure_provenance.rendered`. SVG and remote URLs are rejected until
  a conversion/ingest step records a supported asset.
- `video`: a recorded video (MP4/WebM/MOV/M4V/MKV/AVI) with a poster frame.
  With an ingested `asset_id` the compiler embeds the recorded poster PNG/JPG,
  verifies both video and poster SHA-256 digests, records duration/frames and
  provenance, and never invents a frame. A direct path reference requires
  explicit `asset` and `poster` paths and passes the same checks.
- `render`: a deterministic **synthetic** PNG generated from a declarative
  `spec` recorded in the bundle. Supported generators are `scene3d` (ray-traced
  spheres/plane with lighting and checker ground), `panorama` (equirectangular
  sky/terrain/sun/grid/stars) and `rollout` (contact sheet from recorded
  `poses`, optional obstacles). The output must stay inside the task directory
  (default `generated_figures/<id>.png`); the manifest records
  `generator_version`, `spec_sha256`, `asset`, `sha256` and `synthetic: true`.
  No code is executed from the bundle and dimensions are bounded. Generated
  renders are illustrative synthetic visuals, not captured data. `scene3d` and
  `panorama` use NumPy + Pillow; `rollout` uses Pillow; the Debian package
  declares `python3-pil` and `python3-numpy`, and missing packages block the
  figure with `figure_renderer_unavailable`.

 Figure specs without recorded `source` evidence are blocked. Missing, outside-
 task, unsupported or hash-mismatched image assets are named blockers; the
 compiler never embeds an invented *recorded* visual; a `render` is always
 marked synthetic and recorded with its generator/spec digest.

## Recorded multimodal assets with provenance

Real photographs, screenshots, robot captures and videos are supplied by a
person or an external capture pipeline — the compiler cannot generate them.
`adverge/paper/assets.py` imports one supplied file into `tasks/<id>/assets/`
and writes `assets/manifest.json` (`schema: peerforge.asset-provenance/1`)
atomically with:

- `id`, `kind` (`image`, `screenshot`, `robot_capture`, `video`), `media_type`,
  copied relative `asset` path, `sha256`, bytes, MIME, width/height, video
  duration/frames, `synthetic: false`;
- for video, an extracted first-frame poster (when `ffmpeg` is available) or a
  caller-supplied poster PNG/JPG, with its own `poster`, `poster_sha256`,
  dimensions and `checks.poster` status (`extracted` / `provided` /
  `unavailable:...`);
- supplied provenance fields: `source_uri` (credentials redacted),
  `captured_at`, `operator`, `device`, `license`, `notes`,
  `original_filename`, plus `ingested_at`.

Supported real asset inputs: PNG/JPG/JPEG/PDF images and MP4/WebM/MOV/M4V/MKV/
AVI videos. Unsupported extensions, empty/invalid media, oversized files
(default 512 MiB), outside-task paths and id conflicts with different content
are named `AssetError` codes; the same file/id is idempotent. `ffprobe` (ship
with `ffmpeg`) validates video streams; if `ffmpeg` cannot extract a poster the
asset is still recorded with `poster: null` and the compiler blocks it with
`figure_video_no_poster:<id>` rather than fabricating a frame.

Record from the CLI:

```bash
peerforge research ingest-asset <task-id> /path/to/photo.png \
  --id robot_front --kind robot_capture \
  --source-uri https://example.org/capture/17 --captured-at 2026-12-19T10:00:00Z \
  --operator "Ada" --device "camera rig" --license CC-BY-4.0 \
  --add-figure --source-ref exp1
```

or over HTTP with `POST /api/v3/research/assets/ingest` (base64 `content_b64`,
optional `poster_b64`, same metadata fields; `POST /api/v3/research/assets`
lists the manifest). `--add-figure` / `add_figure: true` requires at least one
recorded evidence ref and inserts/replaces the figure in `paper_artifacts.json`
as a spec using `asset_id` (image) or `kind: "video"` with the recorded poster.
Figures can also reference an ingested asset by `asset_id` directly; the
compiler resolves the manifest record, verifies the file still matches the
recorded digest and provenance, and records the asset in
`checks.figure_provenance.rendered`. The compiler never synthesizes a real
photo/video caption or provenance field that was not supplied.

## Paper types and required evidence

| `paper_type` | Required sections | Required recorded evidence | Auto-generated from artifacts |
|---|---|---|---|
| `method` | abstract, introduction, related work, method, experiments, ablations, limitations, conclusion, reproducibility | experiments, baselines, ablations, verified citations | experiment table, ablation table, scaling table, dataset table, colour PGFPlots figures (grouped/stacked bars, line, scatter, heatmap, surface, multi-panel), recorded image assets, reproducibility table |
| `benchmark` | abstract, introduction, related work, benchmark, dataset curation, evaluation, metric audit, leaderboard, human evaluation, limitations, conclusion, reproducibility | datasets, model runs, metric audit, human evaluation, verified citations | benchmark/dataset/metric-audit/leaderboard/human-eval tables, colour PGFPlots figures, recorded image assets |
| `systems` | abstract, introduction, related work, protocol, architecture, empirical study, results, limitations, conclusion, reproducibility | protocol, experiments, ablations, verified citations | experiments/ablations/dataset tables, colour PGFPlots figures, recorded image assets |
| `theory` | abstract, introduction, related work, preliminaries, theory, experiments, limitations, conclusion, reproducibility | theorems (with proofs), verified citations | theorem/proof blocks, experiment/ablation tables |
| `review` | abstract, introduction, related work, analysis, discussion, limitations, conclusion | verified citations | bibliography (no experiment tables required) |
| `prose` | none required; title/abstract or recorded content (empty manuscript is blocked) | none required | title/abstract, verified bibliography |

All non-`prose` types also require recorded authors, limitations, license and
ethics statements. Every experiment requires `config`, `commit`, `environment`,
`seeds`, `dataset`, `metrics`; every dataset requires `splits`, `license`,
`protocol`, `evaluator`. Quantitative effect claims require seeds and an
uncertainty field (`std`/`ci`) on the supporting experiment.

## Verification and release checks

The compiler returns a structured `checks` report and blocks release when any
of these fail:

- **Claim–evidence graph**: `claim_without_evidence:<id>`,
  `unknown_evidence:<id>:<ref>`, `empty_manuscript` for empty prose.
- **Numeric provenance**: every number in title/abstract/claims must come from
  recorded evidence (claims, experiments, tables, figures, datasets,
  benchmark, citations years): `unverified_number:<section>:<token>`.
- **Citation integrity**: `citation_unverified:<key>`,
  `duplicate_citation_key:<key>` (including collisions after key normalization),
  `claim_citation_unverified:<id>:<key>`; unverified or duplicate citations are not emitted.
- **Table/figure provenance**: `table_without_source:<id>`,
  `figure_without_source:<id>`, `empty_table:*`, `empty_figure:*`,
  `non_numeric_figure:*`, `figure_length_mismatch:*`,
  `figure_matrix_ragged:*`, `figure_matrix_too_small:*`,
  `unsupported_figure_kind:*`,
  `figure_asset_missing:*`, `figure_asset_no_task_dir:*`,
  `figure_asset_outside_task:*`, `figure_asset_unsupported:*`,
  `figure_asset_hash_mismatch:*`, `figure_asset_id_unknown:*`,
  `figure_asset_manifest_invalid:*`, `figure_asset_manifest_mismatch:*`,
  `figure_asset_media_mismatch:*`, `figure_video_no_poster:*`,
  `figure_video_poster_missing:*`, `figure_video_poster_unsupported:*`,
  `figure_video_poster_hash_mismatch:*`, `figure_video_invalid:*`,
  `figure_render_no_task_dir:*`, `figure_render_spec_missing:*`,
  `figure_render_outside_task:*`, `figure_render_unsupported_output:*`,
  `figure_render_unknown_generator:*`, `figure_renderer_unavailable:*`,
  `figure_render_too_large:*`, `figure_render_empty:*`,
  `figure_render_invalid:*`, `figure_render_write_failed:*`,
  `figure_render_hash_mismatch:*`.
- **Reproducibility**: `reproducibility_missing:<exp>:<field>`,
  `dataset_missing_<field>:<id>`.
- **Statistics**: `statistics_missing_seeds`, `statistics_missing_uncertainty`.
- **Overclaim/red-team**: `overclaim_unbounded:<terms>` when strong terms
  (`all you need`, `unified`, `first`, `state-of-the-art`, …) appear without a
  recorded limitations section; strong terms are reported under `overclaim`.
- **Section requirements**: `missing_section:<id>`, `missing_evidence:<key>`.
- **Theorems**: `theorem_missing_statement`, `theorem_missing_proof`;
  proofs not marked `formal_verified` produce a warning, not a false pass.
- **Malformed bundle**: a present but unreadable/invalid `paper_artifacts.json`
  produces `invalid_paper_artifacts` instead of silently falling back to the
  generic report export.
- **Reviewer simulation**: deterministic checklist for novelty/related work,
  baselines, ablations/controls, statistics, reproducibility, ethics/license,
  human evaluation and proofs. It reports missing evidence; it does not claim
  peer-review acceptance.

`manuscript_manifest.json` records artifact counts, checks (including the
last local `compile` status after `tex_pdf`), blockers, warnings, declared
`release` links and a release checklist (`authors`, `affiliations`, `ethics`,
`license`, `reproducibility`, `artifact_manifest`,
`human_approval: required_before_release`). The GUI warns when a downloaded
`.tex` has `paper_ready=false` and lists its blockers.
`references.bib` contains only verified citations. The LaTeX source also
contains a `thebibliography` so a single `pdflatex` run (with a second pass for
references) compiles without a BibTeX run.

## Stress-test archetypes

Seven synthetic evidence bundles in `tests/test_paper_variants.py` mirror the
structural archetypes of real ML papers and are compiled in the test suite:

| Archetype | Paper shape | Compiler result with complete artifacts | Gaps exposed when artifacts are missing / cannot be generated |
|---|---|---|---|
| Method + ablations + scaling (360°-JEPA-like) | method, multi-condition experiments, factorial ablations, scaling table, benchmark/figure, long appendix | compiles method/experiment/ablation/scaling tables, colour figures, generated synthetic panorama/scene/rollout specs, citations, reproducibility manifest | cannot train models, run factorial experiments, or produce real captured panorama panels; needs real experiment/result DB ingestion |
| Benchmark/dataset (WorldAtlas-like) | benchmark specification, dataset curation, metric audit, 44-model leaderboard, human agreement, long appendix | compiles dataset/benchmark/metric-audit/leaderboard/human-eval tables and checks | cannot create benchmark data, evaluate 44 models, or run human studies; needs dataset/evaluation/leaderboard ingestion |
| Systems/infrastructure (Recurva-like) | protocol, runtime architecture, paired case study, controlled A/B, diagnostics | compiles protocol/architecture/empirical sections, tables, provenance checks | cannot implement the runtime or execute A/B/held-out experiments; needs system artifacts and run records |
| Method + real-world evaluation (Φ-WAM-like) | architecture/method, ablation, simulated and real-world evaluation, qualitative rollout figures | compiles tables, data figures, synthetic rollout specs, checks; flags missing evidence | cannot produce real captured robot/photo/video evidence or run real-world evaluation; needs recorded assets and run logs |
| Theory + empirical validation (Geometric-like) | theorems/proofs, geometry analysis, Llama/Qwen experiments, appendices | typesets recorded theorem/proof blocks, flags formal-proof warning, compiles experiments/citations | cannot discover/prove theorems or check arbitrary proof validity; needs proof-assistant export or expert review |
| Review (citation-only) | abstract, introduction, related work, analysis, discussion, limitations, conclusion | bibliography and citation checks; no fabricated experiment tables | cannot verify novelty or sentence-level citation entailment; needs citation-span verification/human review |
| Prose (minimal note) | title/abstract and optional recorded content | one-page article with verified bibliography; empty manuscript blocked | cannot supply missing evidence; any numeric statement still needs a recorded ledger value |

## What the local output generation phase cannot do yet

1. **Produce measurements.** It never runs training, benchmarks, ablations,
   human studies or model comparisons. An experiment runner/result DB importer
   and benchmark-evaluation harness must feed the bundle.
2. **Establish proof truth.** It typesets recorded proofs and warns when
   `formal_verified` is absent. Arbitrary mathematical correctness needs a
   proof assistant (Lean/Coq/Isabelle) or human proof review.
3. **Produce real-world evidence.** Recorded numbers drive deterministic
   PGFPlots/TikZ bar, line, scatter, heatmap, 3D surface and multi-panel colour
   figures. Deterministic synthetic `render` generators produce 3D scenes,
   equirectangular panoramas and pose-trajectory contact sheets from recorded
   declarative specs, always marked `synthetic: true`. Real photographs,
   screenshots, robot captures and videos are imported with provenance through
   `adverge/paper/assets.py` (`research ingest-asset` / assets API); the
   compiler verifies and embeds them (video via a recorded poster), but it
   cannot capture real-world media itself — a recorder or external producer
   must supply the files.
4. **Obtain human metadata.** Authorship, affiliations, contributions, funding,
   COI, ethics approval and licence choices need human input; the manifest
   marks human approval required before release.
5. **Verify sentence-level citation support.** Citations must be pre-verified
   with an identifier; the compiler checks metadata/key integrity, not whether
   the cited source entails every sentence. A source-span/entailment verifier
   must run before adding the citation.
6. **Judge novelty or peer-review acceptance.** The reviewer simulation checks
   evidence categories; it cannot establish novelty, fairness, leakage or
   acceptance.
7. **Match venue templates/page limits/anonymization.** The compiler emits one
   portable article style; venue-specific templates and page-limit checks
   require a template/release adapter.
8. **Orchestrate missing experiments.** Blockers name what is missing, but a
   planner/runner that executes targeted experiments and feeds results back is a
   separate stage.
