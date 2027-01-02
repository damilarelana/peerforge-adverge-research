<!-- /peerforge-adverge-research/docs/observability.md -->
# Observability

The console's own measurements: what the API answered, how fast, and how often it
refused. This is the number the Observatory destination shows, and the server
records it — not a probe, and not a metric name with nothing behind it.

## The endpoint

```
GET /api/v3/observability/status
```

```json
{"status": 200, "payload": {
  "service": "observability",
  "metrics": ["latency_p50_ms", "latency_p99_ms", "error_rate", "throughput_per_s"],
  "window": "300 s",
  "samples": "52",
  "latency": "p50 0.4 ms · p99 557.5 ms",
  "errors": "0.0 % of 52",
  "throughput": "0.66 req/s"
}}
```

`metrics` is kept for readers that look for the list. The four facts are the
measurement, and every one of them comes from `gui/backend/metrics.py`, which
records a sample as each API response leaves.

The panel asks for `/api/v3/observability/stream`; a panel's stream path is
answered before the router from the same read route (`gui/backend/main.py`,
PART 337 §337.2), so the stream and the read never disagree.

## What a sample is

| Field | Meaning |
| --- | --- |
| `at` | the moment the request was answered |
| `path` | the request path, without a query string |
| `status` | the HTTP status the router returned |
| `ms` | from the first line of the request to the last byte of the response |

One sample per API response. Two things are deliberately excluded:

* **Static assets.** A page load fetches forty of them, and a p99 that is 90 %
  stylesheet reads as a slow API.
* **Streamed responses.** The event stream and a panel's stream stay open for the
  life of the tab; that duration is not a request's.

Recording happens after the response is written, and any error inside it is
swallowed: a recorder that can fail a request would be a worse defect than no
recorder.

## Reduction rules

| Rule | Why |
| --- | --- |
| An empty window is `None`, rendered `no samples yet` | A service that has answered nothing has not answered in 0 ms |
| Percentiles are nearest-rank | Ten samples cannot honestly yield a p99 at ten times their resolution |
| Throughput runs to the moment of the snapshot, with a one-second floor | A burst that stopped a minute ago is not still running at its old rate; forty requests in a burst are not forty thousand per second |
| The window is the last 300 s | A long run's first minute should not weight today's numbers |

The ring is bounded (the oldest sample drops first) and every access is under one
lock: a request costs one append and one float subtraction.

## The panel

`panel-observability` renders six tiles from `numbers` — the same snapshot the
sentences were formatted from, so the two cannot disagree: `SAMPLES`, `p50`,
`p99`, `ERRORS`, `THROUGHPUT`, `WINDOW`. An empty window renders the empty
sentence instead; a tile reading `0 ms` for a service nobody has called would be
a measurement that was never taken. There is no chart, because a chart of one
point is decoration.

The stream carries `numbers` beside its `items` lines. Without that pass-through
the flattener turned the object into `numbers: 6 field(s)` and the tiles could not
appear, however correct the read route was.

## Health is a different route

The panel measures latency; `/api/v3/integrity/status` measures health, and the
console reads both. Five checks, three states: `cdr`, `drifts` and
`probe_findings` are green at zero, `runnable_invalid` is green when false, and
`protocol_conformance` is green only when it says `pass` — this build reports
`unknown`, and an unmeasured check is neither green nor red. The hub's card and
the inspector both print the count of unread checks beside the count of failing
ones.

## Edge cases

| Case | Behaviour |
| --- | --- |
| No request since start | `no samples yet` in the value cells, `"samples": "0"` |
| One sample | p50 = p99 = that sample; the error rate is 0 or 1 |
| Every sample an error | `100.0 % of N` — the panel is allowed to look bad when the service is |
| A 404 from the wrong verb (`agents/matrix` is POST-only) | Recorded as an error |
| A request that takes a minute | One sample of 60 000 ms; p99 moves and the panel says so |
| More than the ring's capacity inside the window | The oldest samples drop; the count stops growing |
| A future timestamp (clock skew) | Kept; it counts until it falls out of the window |

## The two workflow routes (PART 358)

`gui/backend/metrics.py` answers "how fast is this API". Two more readers answer
"what did the last run actually do", and the header band and the Observatory's
lower blocks are drawn from them:

| route | reader | what it answers |
| --- | --- | --- |
| `GET /api/v3/vitals` | `vitals.cells(destination, payloads)` | one cell per fact for each of the five destinations, reduced from `research/facts`, `research/status`, `runs/status`, `references/stats`, `docs/status`, `observability/status` and `providers/status` |
| `GET /api/v3/trace/timeline` | `vitals.summary()` + `vitals.ladder()` | the newest `tasks/*/retrieval_trace.jsonl` bucketed by six minutes, one table row per adapter, and the five-rung authority histogram |

Both keep the rule `metrics.py` keeps: **an absent measurement is `null` and the
words "not measured", never a zero.** A cell or a rung that prints `0` is
printing a measurement that was taken.

The adapter table splits verdicts three ways, because the retrieval layer's
vocabulary is richer than pass/fail:

| verdicts | tone | why |
| --- | --- | --- |
| `ok`, `ready`, `cached`, `hit` | ok | the call worked and returned something |
| `empty`, `rate_limited`, `breaker_open`, `timeout` | degraded | the call worked; the corpus or transport did not answer with content |
| `failed`, `error`, `refused`, `invalid` | failed | no reading at all |

A row's tone is its worst verdict's tone, so one degraded call in nine reads
amber. Measured on this workspace: `openfda` with 9/9 `empty` and `openalex` with
3/3 `rate_limited` — the two rows a binary ok/failed column would have hidden.

## Not built

* **Histograms.** Nearest-rank percentiles are enough for a console that shows
  one p50 and one p99; bucketed histograms would be a query layer with no caller.
* **Alert routing.** The panel surfaces a breach inline. Paging, webhooks and
  threshold policy are not in this build, and no route pretends they are.
* **Persistence.** Samples live in memory. A restart starts the window again,
  which is the honest reading of "since this process started".
