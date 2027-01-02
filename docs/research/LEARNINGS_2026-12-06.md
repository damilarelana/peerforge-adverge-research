# Learnings — four references, and what to take from each (2026-12-06)

Read for this note: the four repositories' READMEs, the two Magnitude screenshots
(`Connections`, `Other apps and agents`), and the two RSI slides from
`hanxiao/low-budget-high-performance`.

The question was: what can these codebases teach us to push performance across all
five repositories **without breaking what we already have**. This note answers per
repository, then lists six proposals with effort, risk and the exact seam in our
code. Nothing here is implemented; §130 of `OPEN_GAPS.md` carries the same items
as open gaps so they cannot be lost.

---

## 1. Magnitude — the closest to our problem

**What it is.** An open-source inference engine that spreads a model across GPU,
RAM and SSD so it runs on everyday hardware; on Apple Silicon, NVIDIA, AMD, Intel
or CPU. It compiles kernels per model on the exact chip. The product surface for
setup is one screen: **Connections**.

**What the screenshots show, precisely.** Each installed harness (Pi, OpenCode,
Hermes, Claude Code, Oh My Pi, Cline) is listed as *Connected* or *Install*, with
one model dropdown and **one copyable command** that rewrites that harness's config
to point at Magnitude:

    pi --provider magnitude --model local:decider-2b-vision-q8_0:8f67c178c9cc00
    OPENCODE_CONFIG_CONTENT='{"model":"magnitude/local:decider-2b-vision-q8_0:…"}'
    hermes --provider custom:magnitude --model local:decider-2b-vision-q8_0:…
    claude --model anthropic-local/local:decider-2b-vision-q8_0:…
    omp --model magnitude/local:decider-2b-vision-q8_0:…
    cline --tui --provider openai-compatible --model local:decider-2b-vision-q8_0:…

Below that, a section titled **Other apps and agents → OpenAI-compatible API**:

    Base URL:            http://127.0.0.1:10100/inference/v1
    Anthropic-compatible: http://127.0.0.1:10100/inference/anthropic
    curl http://127.0.0.1:10100/inference/v1/chat/completions \
      -H "Content-Type: application/json" \
      -d '{"model":"local:decider-2b-vision-q8_0:8f67c178c9cc00",
           "messages":[{"role":"user","content":"Hello"}]}'
    "Any API key works"

**What to take.**

1. **The endpoint is the integration.** Magnitude does not ship a plugin per
   agent; it ships an OpenAI-compatible endpoint and a one-line recipe per agent.
   That is exactly the shape our `local_engine_selection.py` already speaks:
   `ENGINE_TARGETS` is a list of `{engine, base_url, env, status_path}` rows for
   `ollama`, `llamacpp`, `vllm` and `strata`. **Magnitude is a fifth row**, not a
   new subsystem: `base_url: http://127.0.0.1:10100/inference/v1`,
   `status_path: /models`, no env var. Its model ids (`local:<model>:<hash>`) are
   opaque strings, which our policy layer already passes through.
   *Why it matters:* it is a different model *source* — models packaged for
   cross-tier streaming that neither Ollama's registry nor Strata's catalogue
   carries.

2. **"Any API key works" for loopback.** Our console requires
   `ADVERGE_API_KEY` for `POST /run` even on 127.0.0.1, and the TUI shows a raw
   HTTP error when it is absent. Magnitude's answer — a local endpoint accepts any
   key, and the browser uses a same-origin session — is the UX we want without
   weakening the remote case: keep the key requirement for non-loopback binds,
   and make loopback a same-origin session or an explicit `local` key.

3. **One screen, one drop-down, one command.** Our setup surface is
   `Settings → providers` with records, mappings, tabs and a matrix. It is more
   powerful and much harder to *start*. The Magnitude pattern is a "Connections"
   view whose only controls are (a) which model, (b) the exact command to paste
   into each harness, (c) a disclosure for the config files. We have the data for
   this already (`provider_store`, `local_model_policy`, the harness roster);
   what we lack is the *copyable command per harness* and the *detected/not
   detected* state.

4. **Weight streaming across GPU → RAM → SSD is the memory model to name.** Our
   analogue is context: hot (in-window), warm (offloaded blob), cold (artifact on
   disk). We already have `adverge/core/context_offload.py` and blob storage; the
   lesson is to make the three tiers *explicit and measured* (a spill policy and
   a counter per tier), which is also what MFlashKV makes fast in hardware.

**What not to take.** Their kernel compilation and expert streaming are a
C++/Metal/CUDA engine; reimplementing that is not our job. We consume the
endpoint.

### Can Magnitude *detect* us as a harness?

Two directions, and only one is realistic:

* **Magnitude → us.** Their Connections list is a fixed roster of known harnesses
  (`pi`, `opencode`, `hermes`, `claude`, `omp`, `cline`, …). We cannot be added to
  it from our side.
* **Us → Magnitude.** This works today in principle: because they expose an
  OpenAI-compatible endpoint, we add them as an engine (proposal P1).
* **The reverse of the screenshot — us exposing the endpoint.** If we want other
  agents to point *at us*, we need an OpenAI-shaped route
  (`POST /api/v3/chat/completions`) plus a "Connections" page that prints the
  recipe. We already have `/api/v3`, providers, models and an agent roster; the
  missing piece is the OpenAI-compatible shim (P2). That is the change that makes
  us *connectable* in the sense the screenshot shows.

---

## 2. MFlashKV (MiniMax) — KV cache as the binding constraint

**What it is.** A C++17/CUDA library that lets accelerator kernels read and write
**4 KiB blocks on an NVMe SSD** directly. Each IoLink owns one NVMe queue pair;
the GPU drives a RoCEv2 queue through DOCA GPUNetIO; Ascend uses UDMA. Queue
depths 256–2048. The Linux target module takes exclusive control of the NVMe
controller and exports queues, data slots and doorbells.

**What to take.**

* **Long context is an I/O problem, not only a memory problem.** The lesson for
  our research runs is that when the context exceeds VRAM, the useful question is
  "what is the block size and queue depth of the spill?" — not "do we truncate?".
  We have the pieces (`context_offload`, blobs); what we lack is a measured
  policy: spill threshold, block size, and a counter of what was spilled.
* **A hard, honest boundary.** Their README is explicit that taking over the
  controller makes the filesystem unmountable until the driver is rebound and that
  a write can destroy a filesystem. Our equivalents are `state_location`,
  retention and the "never write into the checkout" rule. The lesson is the
  *documentation style*: name the destructive operation, name the recovery, and
  refuse the unsafe default.

**What not to take.** The kernel module and RDMA transport. Not our layer.

---

## 3. Lyra (luka0x12) — what a tiny model actually costs

**What it is.** A 326M-parameter decoder-only Transformer trained **from scratch
on one RTX 3060 Ti (8 GB VRAM)**, 6.4B tokens, ~10 000 tok/s sustained, ~180
hours, ~57 kWh; then SFT on ~78k examples; a terminal chat UI; and a release
export script.

**The mechanics worth copying** (from its README):

* custom GPT with **RMSNorm, SwiGLU, QK-norm, residual scaling** — the modern small-
  model defaults, no exotic parts;
* **streaming data builder**, crash-safe, zero-copy memmap — the pipeline can be
  killed and resumed without rebuilding the dataset;
* **length-bucketed batches** and **assistant-only loss masking** for SFT — the two
  changes that make a small model stop rambling;
* **VRAM management inside the training loop**, with a TUI dashboard showing it;
* an **export step that strips optimizer state and dedupes tied weights** before
  writing safetensors — the difference between a 1.3 GB checkpoint and a usable
  600 MB one;
* a **failure ledger**: `docs/architecture.md` records the nine major bugs the
  author hit. That is our `OPEN_GAPS` pattern, applied to a training pipeline.

**What to take for research.** Research's stated future is to *build* models like
this, not only to research with them. The missing capability is not a trainer — it
is the **baseline contract**: dataset streaming, bucketed batching, loss masking,
checkpoint export, and a hardware envelope check ("can this card train this
size?"). That is P4, deliberately scoped as a *recipe and harness*, not a new
framework.

---

## 4. low-budget-high-performance (hanxiao) — the RSI argument

**What it is.** 151 verified deploy recipes keyed by GPU tier, each with the
strongest open-weight model that card can run by late-2026 standards, its
quantization, throughput, $/hour and $/M tokens; an MCP endpoint and an
interactive explorer. Tiers: T4 16 GB, L4 24 GB, RTX PRO 6000 ×1/4 24 GB, ×1/2
48 GB, ×1 96 GB, A100 40 GB. It covers LLM, image, video, speech and music.

**The argument, in its own words.** An RSI agent spins up an A100 and runs an old
3B model: the model has no value as a baseline and VRAM sits under 20%. Frontier
models do not know the current deployment recipes because they are scattered
across X, Reddit and release threads. So the repository's job is to give the agent
the *strongest baseline on the cheapest hardware*, as reusable knowledge.

**What to take.**

* **A hardware → recipe resolver is the missing middle of our stack.** We have
  `local_model_policy.py` (which model for which task) and a GPU lease, but no
  answer to "given *this* card, what is the strongest thing it can run, at what
  cost, and is that what we are running?". A small table plus a lookup would let
  the agent refuse a wasteful provision *before* it runs.
* **Cost per token is the metric.** Their tables make `$/M tokens` first-class.
  Our runs record spend where a price is declared and "not measured" otherwise
  (`sources: 198`, `spend: not measured`). Adopting `$/M tokens` as a computed
  column would make our cost page comparable to theirs.
* **The RSI loop needs current baselines.** For research, this is the difference
  between "we improved a 2024 model" and "we improved something that matters".

---

## 5. What we already do better — do not trade it away

| we have | why it matters against these references |
|---|---|
| a control-plane **seal** with an anchor at HEAD | none of the four ships a trust plane; our "which code decided this" is answerable |
| **capability honesty** (declared-not-built, `not measured`) | their benchmarks are strong but their *claims* are marketing-shaped; ours are falsifiable |
| **run receipts** (`events.jsonl`, execugraph, exit conditions) | Lyra's failure ledger is a doc; ours is machine-readable per run |
| **AC modes with gates** | Magnitude has one inference path; we have six research modes with verification |
| **four-root layout + root-surface test** | none of the four separates spec/source/stage/artifact; ours does, and it is tested |

Any proposal below that would weaken one of these is rejected in advance.

---

## 6. Proposals, in order of value per risk

| # | proposal | where | effort | risk | gate |
|---|---|---|---|---|---|
| **P1** | Add **magnitude** as a fifth local engine row (`http://127.0.0.1:10100/inference/v1`, `status_path: /models`, no env). | `scripts/local_engine_selection.py` in all five (byte-identical) + the spec test that asserts the engine list | S | **low** — a data row, not a code path; a provider that is absent is `idle`, which the UI already renders | the selector digest test still passes across five repos; the engine shows `absent` when the port is closed and `ready` when it is not |
| **P2** | **OpenAI-compatible shim** `POST /api/v3/chat/completions` (+ `/v1/models`) backed by the existing provider seam, so other agents can point at us the way Magnitude's "Other apps and agents" block shows. | `gui/backend` of research and coding first | M | medium — a new public route; must be auth-gated for non-loopback and must not bypass the gates | a curl from the doc returns a completion through the same provider record; non-loopback binds stay refused without a key |
| **P3** | **Connections page**: installed-harness list with detected/not, one model dropdown, one copyable command per harness, config-file disclosure. | research + coding web console | M | low — read-only + a generated command string | the page's commands are executed by the repo's own tests against a temp config |
| **P4** | **Hardware envelope resolver**: tier → strongest runnable model, quantization, $/h, $/M, and a "what we are actually running" comparison. | `adverge/` (shared) + GPU lease | M | low — a lookup table and a refusal message | a test per tier against a fixture table |
| **P5** | **Baseline trainer contract** for research's tiny-model future: streaming dataset, bucketed batches, assistant-only loss masking, checkpoint export, failure ledger. | research | L | high — new subsystem | a 10-minute CPU smoke that trains a 2-layer model end to end |
| **P6** | **KV/context tier measurement**: spill threshold, block size, per-tier counters. | research `context_offload` | L | medium | a long-context run that reports what spilled and where |

**Recommended order:** P1 (one data row, unlocks a whole model source), then P4
(cheap, answers the RSI waste argument), then P2+P3 together (the "connectable"
story), then P5 only when research actually starts training.

P1 is the answer to "add it as another local inference engine". P2 is the answer
to "make our app connectable the way Magnitude's Connections screen does it".

---

## 7. The RSI slides, restated for us

The two slides make one point each:

* **cheapest GPU, strongest model, reusable knowledge** — a deploy recipe is
  *knowledge*, not a script. Our equivalent artefact is the register: a measured
  row beats a remembered command.
* **the experiment cycle is the success metric, and hardware utilisation is its
  signal** — an agent that provisions a large card for a small model has already
  lost. Our GPU lease and model policy should *refuse* that, and P4 is how.

For research specifically: the loop that matters is not "one more mode" but
"cheaper experiments, on baselines that are current, with the cost of each
experiment recorded". Everything in P4–P6 serves that.
