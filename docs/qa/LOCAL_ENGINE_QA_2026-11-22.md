# Local engines, Strata and per-model context — QA (2026-11-22)

> **Superseded in part (2026-11-23).** The provider/model rows and the window
> measurements below are historical. The current records are
> `CROSS_APP_LEASE_2026-11-23.md`, `HARNESS_LEASE_2026-11-23.md` and
> `SYNTHESIS_ENTAILMENT_2026-11-23.md`. In particular, `classify_url` no longer
> leases a remote host on port 8000/8080/11434 or a dotted `strata` hostname,
> and a harness that declares `gpu_lease` is now forced through the lock.

**Scope:** the research console plus the four sibling repositories it shares the
`local-engines.json` selection with. Every result below was observed on this
machine; the hardware limit on 64K is stated rather than worked around.

## The live Strata state

The Strata desktop host was started from its AppImage. `/api/native` reported
the installed model, while `/api/models` still reported no loaded instance:

```text
GET /api/native
  -> installed.models: [{"model": "inkling-2-mini-sq-10",
                         "ready": true, "context": 65536}]
     instances: []

GET /api/models
  -> {"loaded": null, "current": null, "variants": [ ... state "available" ... ]}

GET /v1/models
  -> {"object": "list", "data": []}
```

The discovery row was therefore:

```json
{"engine": "strata", "available": false, "listening": true,
 "models": [], "model_contexts": {},
 "reason": "API listening; no model installed or loaded"}
```

This is the `API listening · Model not ready` state in the supplied screenshot.
An installed-but-unloaded model is not offered as runnable.

## Inkling-2-Mini live load

The installed model is `inkling-2-mini-sq-10`, and its saved run config asks for
`--max-context 65536`. Loading that config through the desktop API failed:

```text
[InkCUDA] Loaded Inkling-2-Mini-SQ-10: trunk=1.87 GB, experts=1183 VRAM / 1889 host
strata-inkling CUDA error 2 (out of memory)
```

The same model was then run through the Strata OpenAI server directly, with the
same model files and a lower VRAM split:

| context | vision | VRAM experts | result |
|---:|---|---:|---|
| 65536 | on | 3.55 GB | CUDA out of memory |
| 65536 | on | 2.0 GB | CUDA out of memory |
| 32768 | on | 2.0 GB | CUDA out of memory |
| 32768 | off | 1.5 GB | CUDA out of memory |
| 16384 | off | 2.0 GB | CUDA out of memory |
| **8192** | off | 2.0 GB | **loaded and served** |

The GPU is an RTX 2070 with 8192 MiB (about 7.2 GiB free). At 8K the server
returned:

```json
{"object": "list", "data": [{
  "id": "inkling-2-mini-sq-10", "status": {"value": "loaded"},
  "context_length": 8192, "max_context_length": 8192,
  "meta": {"n_ctx": 8192}
}]}
```

and `POST /v1/chat/completions` with `max_tokens: 64` returned `OK`. The 64K
failure is a hardware/fit limit, not a workflow integration failure: this card
cannot hold the SQ-10 model plus the 64K KV cache with vision.

## Real discovery and selection against the 8K instance

With `STRATA_BASE_URL=http://127.0.0.1:18083`:

```json
{"engine": "strata", "available": true, "listening": true,
 "models": ["inkling-2-mini-sq-10"],
 "model_contexts": {"inkling-2-mini-sq-10": 8192}}
```

`provider_client.discover_models` returned
`{"id": "inkling-2-mini-sq-10", "context_window": 8192}`, and
`write_selection` stored:

```json
{"active": {"engine": "strata", "model": "inkling-2-mini-sq-10",
            "base_url": "http://127.0.0.1:18083", "context_window": 8192}}
```

The Settings panel showed `strata · 1 model · available` with the option
`inkling-2-mini-sq-10 · 8K context`; **Use** wrote the same 8192 into the shared
file and the active line then read
`Workflow uses: strata · inkling-2-mini-sq-10 · 8K context`. The shared
selection is now left on that Strata 8K entry for the workflows.

## Mixed 1M cloud and 8K local harnesses

The scenario the operator named — one online model with a ~1M window beside a
local model capped at 8K, both used by different harnesses in one AC round — is
covered by `tests/test_part386_context_budget.py`:

- a local Strata record (`base_url: http://127.0.0.1:47831/v1`,
  `contextMax: 65536`) and a cloud record (`context_window: 1000000`);
- the local record is clamped to `8192`; an unpublished local window is assumed
  to be `4096`;
- both harnesses receive the same 300,000-character task and both produce a
  300,000-character draft;
- the local cell's generate/critique prompts are cut to the 8K budget, keep
  head/tail plus salient headings, citations and measured claims, and carry
  `PEERFORGE_CONTEXT_WINDOW=8192` + `PEERFORGE_CONTEXT_TRUNCATED=1`;
- the 1M cloud cell's prompts are not cut and carry
  `PEERFORGE_CONTEXT_WINDOW=1000000`;
- the peer draft in the critique prompt is subject to the receiving cell's own
  window, not the sender's.

A second test uses a single 1024-token record and proves the same cut and
environment on every phase. An unknown window leaves the prompt unchanged. A
buried citation line survives the compaction.

## All local engines are capped at 8K

The shared selector and both discovery surfaces clamp every local model to
`8192`, regardless of an advertised 32K/128K capability. A local model that
publishes no window is reported at `4096` with `context_assumed`, so a 1M cloud
draft is never handed to an unknown local model at full length. The job-search
config applies the same ceiling to Ollama, Strata and vLLM; the study provider
config uses 8192 for Ollama/vLLM/llama.cpp and Strata.

Ollama measurements on the 8 GB RTX 2070:

| model | context | result | GPU after load |
|---|---:|---|---:|
| `qwen2.5:1.5b-instruct` | 32768 | served `OK` | ~7.4 / 8 GiB used |
| `ornith-1.5:9b` | 8192 | served | ~7.5 / 8 GiB used |
| `ornith-1.5:9b` | 32768 | served | ~7.67 / 8 GiB used, 99 MiB free |
| `ornith-1.5:35b` | — | not loaded (22.6 GB model) | — |

The 9B 32K run left ~99 MiB free, which is one concurrent request away from
OOM. The workflow therefore keeps 9B at 8K and the 35B at 4K. vLLM and
llama.cpp were not running; their rows are parsed for `max_model_len`/`n_ctx`
and covered by fake-row tests.

## Console surface

`docs/qa/images/2026-11-22-strata-local-engines.png` is the no-model row
(`unavailable`, reason). `docs/qa/images/2026-11-22-strata-inkling-8k.png` is
the live 8K row with the model picker and **Use**. The active line and the
post-Use message both include the context label; a model whose window was
shown cannot lose it to a later failed probe.

## Small local fallback roster (PART 389)

The 9B and 35B models were removed rather than treated as fallbacks: the 9B at
8K used ~7.5 / 8 GiB and the 35B (22 GB) cannot load. `qwen2.5:1.5b-instruct`
was removed because two newer small models replaced it.

| model | size | role | measured |
|---|---:|---|---|
| `minicpm5-2b:q4` | 1.6 GB | primary fallback | 23 on the Artificial Analysis sub-4B index; `get_weather` tool call 3.2 s, JSON 0.1 s, short arithmetic 1.5 s with `think: false` |
| `lfm2.5-thinking:1.2b` | 731 MB | secondary tool fallback | `get_weather` tool call succeeded; Ollama `format: json` returned empty content, so it is not the JSON fallback |
| `strata · inkling-2-mini-sq-10` | ~7.5 GB loaded | manual, exclusive | 8K runtime; not a fallback |

The shared selection is now `ollama · minicpm5-2b:q4 · 4K context`.
`docs/qa/images/2026-11-22-local-models-4k.png` shows the live row and all
three installed model options.

The cross-process GPU lease is **not yet implemented**: Strata is manual and
exclusive by policy, and small models are 4K, but two apps can still call Strata
at once. The closure condition is the shared `flock` lease in PART 389 L1.

## Sibling repositories

| repo | what ran | result |
|---|---|---|
| research | full suite (local discovery, selector, context budget, Part 382/383/386/387/388/389 gates) | 2030 passed, 3 skipped |
| coding | full suite (local discovery, selector, Part 382 gates) | 1279 passed, 1 skipped |
| study | full suite (discovery, selector, routing, native engine panel, home) | 738 passed |
| supervisor | full suite (provider catalog, routing, settings, UI) | 6151 passed, 38 xfailed |
| job-search | full suite | 2809 passed, 8 skipped |

The shared `scripts/local_engine_selection.py` is byte-identical in all five
repositories (`sha256 ab8c3794…`).

## Release

`scripts/build_deb.sh` built `build/peerforge-adverge_9.10.32_amd64.deb` after
the small-model roster and the 4K fallback policy; the secret gate covers the
worktree. The package carries `adverge/retrieval/version.py` and
`scripts/local_engine_selection.py` at 9.10.32. The 9.10.31 package predates
the removal of the 9B/35B models and the MiniCPM5 fallback.

## What this QA does not claim

- A 64K Inkling load is not possible on this RTX 2070 8 GB: 16K, 32K and 64K
  all ended in CUDA OOM. The 8K instance proves the live discovery, context and
  selection path; the 64K path is proven by the fake runtime payload and the
  mixed-window test.
- The research deep-research loop is deterministic and consumes no model
  window; the per-model fit applies to the AC harness spawns.
- The token estimate is `chars / 4`, not a tokenizer.
- The test instance on port 18083 was stopped after the QA. The shared
  selection is now `ollama · minicpm5-2b:q4 · 4096`; Strata is a manual
  8K option, not the fallback.
