# P2/P3 — the shim and the Connections page (2026-12-07)

Server: `python3 -m gui.backend.main` on `127.0.0.1:8593` (Chromium via
Playwright, page at `/connections.html`).

## The page

- 111 models in the dropdown (from the configured provider records);
- 6 harness rows, each with its declared command or the reason it has none;
- the shim base URL, the curl recipe and the three config paths;
- Settings links the page (`a.pf-set-connections` → `/connections.html`).

Evidence: `connections-page.png`.

## The live shim

A real completion through the OpenAI-compatible route, using the existing
`deepseek-flash` provider record:

```
curl -s -X POST http://127.0.0.1:8593/api/v3/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"deepseek-flash","messages":[{"role":"user","content":"Reply with exactly: OK"}],"max_tokens":128,"temperature":0}'
```

Response (truncated to the envelope):

```
{"status":200,"payload":{
  "id":"chatcmpl-ed74d52435a24a06bcd80148a977cc03",
  "object":"chat.completion",
  "model":"deepseek-flash",
  "choices":[{"index":0,"message":{"role":"assistant","content":"OK"},"finish_reason":"stop"}],
  "usage":{"prompt_tokens":35,"completion_tokens":8,"total_tokens":43}}}
```

The usage keys are normalised to the OpenAI names; the provider's
`input_tokens`/`output_tokens` form is accepted. A low `max_tokens` produced the
shim's `truncated` error envelope rather than an empty success, which is the
intended fail-closed behaviour.

## What it is not

A shim call is a direct model call. It does not dispatch an AC mode, write a
chain, or claim a gate ran. `/api/v3/models` and `/api/v3/connections` return no
key value; the completion handler resolves the key server-side.
