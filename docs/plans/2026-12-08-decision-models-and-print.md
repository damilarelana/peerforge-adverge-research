# Decision models, print parity, and the spec gap — plan (2026-12-08)

Status: **in progress**. This file is the resume point for the slice that follows
the final-output canvas / route work (OPEN_GAPS §145, HANDOFF §22). Update it as
each item closes; a closed item keeps its evidence command.

## 1. Self-containment (design decision, no code)

The four sibling products do **not** share a runtime component. `pf-final-canvas`
is one *design* copied byte-for-byte into each repository; no tree imports
another's file, and no server serves a sibling's asset. Research keeps its own
modal and is the reference implementation. The file header and the READMEs must
say this in those words so "shared" cannot be read as "cross-repo dependency".

Evidence: `sha256sum` of the four copies is one hash; `grep -rn "siblings"` in
each product's canvas loader returns nothing; each product's test serves its own
copy.

## 2. "Route plan" naming

The record answers **within one product**: what kind of task is this, which of
*this product's declared sources* apply, and which workflow stages should run.
It is an applicability plan, not a network route. Rename the prose everywhere to
"task route / applicability plan"; keep the module id stable for this slice, and
add a one-line definition at the top of the docstring and every README mention.

## 3. Print / PDF parity

Research's print path is the reference: add `body.pf-final-print`, call
`window.print()`, and a print stylesheet that hides every sibling and keeps
figures/tables whole. The canvas does the same with `pf-canvas-printing`.
Required: drive it in each of the five products with a real browser (Playwright
+ Chromium is installed) and assert a non-empty PDF is produced whose text
contains the answer. Add a per-repo test that the class is toggled and the print
CSS hides the app; add one live measurement per product to the register.

## 4. Coding specification gap

Coding's live specification has no Part for the canvas or the task route.
Append a Part with invariants + checks, move the gate expectation/cursor, mirror
the archive if one exists, and run the spec gates. This closes the open row in
coding's `OPEN_GAPS.md`.

## 5. Decision models — quality-ranked failover

The classifier is on the critical path: a wrong domain wastes a run. Replace the
single minicpm call with a ranked chain, first success wins:

| rank | provider | id | note |
|---|---|---|---|
| 1 | ollama | `d1-2B` | **binary** decision model (`--ask`): “is this medicine?” |
| 2 | ollama | `decider-2B` | JSON classifier, `think:false` |
| 3 | ollama | `minicpm5-2b:q4` | JSON classifier |
| 4 | — | deterministic keyword floor | always available |

The two hosted candidates that were tried (`perplexity/pplx-decider-v1.3:free`,
a free Gemma fallback) did not connect reliably and were removed from the code
and the config on 2026-12-08. A future provider is a deliberate addition with a
probe, not a commented-out row.

Rules:

- check the OpenRouter model's live `pricing.prompt`/`pricing.completion` are
  `"0"`; a model that is no longer free is skipped with a recorded reason;
- support both Ollama endpoints (`/api/generate` and `/api/chat`); a 400 "does
  not support generate" is a capability fact, not a failure of the run;
- strict schema validation before an answer is accepted (source types are a
  list, senses are distinct labels, domain is in the vocabulary);
- record `{model, provider, attempts:[{id,status,reason,ms}], fallback_used}` in
  the route so the console can show which decision model answered;
- probe every configured option with a fixed ambiguous prompt
  (`scripts/decision_models.py --probe`) and record the measured ranking;
- tests: fake openers for free/paid/absent/two-endpoint/invalid-json cases.

## 6. The naked-LLM floor

The user's contract: the worst workflow answer must be no worse than the same
prompt sent directly to a model. Implement a **direct answer** fallback used only
when the grounded answer is empty:

- `adverge/retrieval/direct_answer.py` calls the same ranked model chain with the
  question, no retrieval;
- the final-output route returns it as `kind: "text"`, `direct: true`,
  `grounded: false`, with a banner; the research modal renders the banner;
- the grounded report keeps its "no claim without a source" contract; the direct
  answer is a separate, labelled block, never merged into the claims;
- tests: a no-claims run returns a direct answer with `grounded: false`; a
  grounded run never calls the direct path.

## 7. Magnitude models

`magnitude` exposes LFM3 1.7B and LFM3 VL 2B through its local API settings.
They are candidates for the decision chain (rank after the local Ollama pair);
the endpoint is documented in `docs/MAGNITUDE_LOCAL_API.md` (measured
2026-12-09). They remain **candidates, not wired**.

## Verification (the slice is not done until these pass)

```
cd development/code
python3 -m pytest -q                                   # research 3398+
python3 -m pytest -q tests/test_decision_models.py tests/test_query_understanding.py
python3 scripts/decision_models.py --probe             # measured ranking
python3 scripts/spec/resync_complete.py --check
python3 scripts/user_guide_contract.py --check
# per sibling: print test + suite
```

Live print evidence per product: Playwright opens the page, opens the final
output, calls print, and writes `/tmp/print-<repo>.pdf`; the PDF text contains a
known answer phrase.

---

## Status update (2026-12-08, later)

Items 1–6 are **done**; item 7 (Magnitude) stays open. The measured ranking is in
`OPEN_GAPS.md` §146.1, the print evidence in §146.2, and the code is
`adverge/retrieval/decision_models.py` + `direct_answer.py`.

## Removal update (2026-12-08)

The OpenRouter rows were removed from `decision_models.py`, the config, the
tests and the docs. The chain is local: `d1-2B` probe, `decider-2B`, `minicpm`,
floor. The medical path is never first-party: no selection means the discovery
pair, the profile default is `general`, and the profile follows the question.
