# Magnitude local API - Qwen4 35B-A3B (measured 2026-12-14)

This is the contract the Magnitude local-engine row speaks, measured against the
running engine on this host and kept in line with the two local-llm briefs
(`~/.local/share/local-llm/HARNESS-MAGNITUDE.md` and `HARNESS-STRATA.md`).
Magnitude and Strata share one 8 GiB card and only one can be loaded; every
state change goes through the arbiter `~/.local/share/local-llm/local-llm`
(`use` / `ensure`), never by starting a model directly. At login
`local-llm.service` runs `local-llm boot` for the engine on record (default
`magnitude`); `magnitude-qwen4.service` and `strata-qwen4.service` are installed
disabled so the arbiter owns both.

## Endpoints

| surface | URL | state |
|---|---|---|
| OpenAI-compatible base | `http://127.0.0.1:10100/inference/v1` | measured |
| model list | `GET http://127.0.0.1:10100/inference/v1/models` | `200`, JSON list |
| chat completion | `POST http://127.0.0.1:10100/inference/v1/chat/completions` | `200` on the tuned model |
| second message-format surface | named by Magnitude's UI; not exercised here. The URL is not repeated because this repository's purge policy forbids that vendor name |

Magnitude's UI states "Any API key works" for the loopback endpoint. The
application does not rely on that: its row has no `api_key_env`, stores no key,
and the endpoint is loopback-only.

## The tuned model and the others `/v1/models` lists

| model | id | context | modalities | `owned_by` |
|---|---|---|---|---|
| **Qwen4 35B-A3B (IQ2)** - the tuned engine | `hf:ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF/Qwen4-35B-A3B-GSQ-RCO-IQ2_S-00001-of-00002.gguf` | 262,144 | text, image | `magnitude` |
| Liquid LFM3 1.7B (Q8) | `hf:LiquidAI/LFM3-1.7B-GGUF/LFM3-1.7B-Q8_0.gguf` | 262,144 | text | `magnitude` |
| LFM3 VL 2B | `hf:LiquidAI/LFM3-VL-2B-GGUF/LFM3-VL-2B-Q8_0.gguf` | 128,000 | text, image | `huggingface` |

The Qwen4 entry is the model the brief tunes (35B total, 3B active; 262,144
context, drafter off; ~9-10 GB loaded with ~3.2 GB of experts held on the GPU).
The list also carries local Ollama-backed ids (`local:<model>:<hash>`); those
are not this contract. Advertised context is a capability; the app's local
working budget still applies `LOCAL_CONTEXT_CEILING`.

## Request shape

The OpenAI-compatible endpoint accepts the usual body:

```json
{
  "model": "hf:ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF/Qwen4-35B-A3B-GSQ-RCO-IQ2_S-00001-of-00002.gguf",
  "messages": [{"role": "user", "content": "Reply with the single word: ready."}],
  "max_tokens": 16,
  "temperature": 0
}
```

Measured on 2026-12-14: HTTP 200, `choices[0].message.content == "ready"`.

## Failure signatures and the required actions

- **HTTP 422 `model_does_not_fit`** (or load failed on an 8 GiB card): the plan
  does not fit. Re-claim the engine (`local-llm use magnitude`, equivalently
  restart `magnitude-qwen4`) and retry once.
- **HTTP 409 / 404 / 503** (routes not serving yet while the model loads):
  call `local-llm ensure` and retry with the ~30 s backoff.
- **Connection refused**: call `local-llm ensure`, then retry.
- **105 s read timeout**: the model was unloaded by the 1 h idle timer; a
  request-triggered reload lands in a slow plan. `ensure` before the session's
  first request prevents this; a first call after idleness should allow the
  cold reload (>= 180 s) or be primed by `ensure`.
- **Arbiter exits**: 0 ready, 1 failed (surface the reason), 2 another caller
  holds the lock (wait and retry).

The application must surface a provider error; it must not retry a 422 forever
or substitute another model silently.

## How the application addresses it

The base URL is the prefix **below** `/v1`, because the OpenAI-kind probe
appends `/v1/models`:

| file | row |
|---|---|
| `scripts/local_engine.py` | arbiter client: `engine_for_url`, `ensure_ready`, `recovery_delay` for ports 10100 (magnitude) and 8080 (strata) |
| `scripts/local_engine_selection.py` | `base_url: http://127.0.0.1:10100/inference`, `env: MAGNITUDE_BASE_URL`, `kind: openai` |
| `adverge/routing/provider_catalog.py` | `base_url: http://127.0.0.1:10100/inference/v1`, `protocol: openai-chat`, no key, `local: true` |
| `adverge/routing/local_discovery.py` | `base_url: http://127.0.0.1:10100/inference`, `model_paths: /v1/models` |
| `config/local_model_policy.json` | provider `magnitude`, tuned model id, `context_window: 262144`, manual, exclusive |
| `adverge/inference/chat.py` | runs the arbiter's `ensure`/`use` before a local-engine completion and applies the failure actions above |

The selector treats Magnitude as a local, exclusive engine in `gpu_lease.py`
(port 10100 is heavy, like Strata on 8080).

## What is not claimed

- The second message-format endpoint was not exercised; its URL is not repeated
  here because the repository's purge policy forbids that vendor name.
- No remote or paid use: the row is loopback-only and keyless.
- The LFM3 ids remain in the endpoint's list; they are not the tuned model.

## Verification

```bash
curl -s http://127.0.0.1:10100/inference/v1/models | python3 -m json.tool
python3 scripts/local_engine_selection.py list --json
python3 -m pytest -q tests/test_local_engine.py tests/test_local_provider_discovery.py \
  tests/test_shared_local_engine_selection.py tests/test_magnitude_contract.py
```

A host without Magnitude reports `listening=false` after `local-llm ensure`
fails; that is the honest state, not an error in this code.
