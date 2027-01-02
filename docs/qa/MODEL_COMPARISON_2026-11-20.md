# Live model comparison — PeerForge execution modes (2026-11-20)

Status: **the "AC-mode model-quality comparison needs live keys" item is measured
live here.** Every accessible mode of both repositories was run against the real
DeepSeek endpoint with a valid sibling key, on the simplest task each engine can
actually process. This document records latency, token use/cost, output presence
and an objective correctness proxy. **It is one sample per mode per prompt and
supports no quality ranking** — see §9 and §10.

Read-only QA: no product code was edited. The only file this QA added to the
repository is this document. All harness/config/evidence files live under
`/tmp/live-modes/` and are listed in §9.

## 0. What was measured, and where the live path came from

| Repository | HEAD | Version | Live path used |
|---|---|---|---|
| `peerforge-adverge-research` | `a776aca` | 9.10.20 | `adverge.pipeline.entry.run_pipeline` (in-process), with a temp config + temp `agents.yaml` |
| `peerforge-adverge-coding` | `be0f879` | 9.10.21 | `adverge.orchestrator.run_pipeline` (in-process), with `ADVERGE_AGENT_MODE=http` (the engine's native live spawner) |

- Model: the sibling `.env` declares `DEEPSEEK_MODEL=deepseek-chat`. The endpoint
  accepted both `deepseek-chat` and the coding repo's canonical label
  `deepseek-v4-flash`; the served alias was reported as `deepseek-flash`.
- Credential: the key in
  `…/supervisor-prep/.env` was loaded into process memory by
  `/tmp/live-modes/launcher.py` and passed to children only through the
  `api_key_env: DEEPSEEK_API_KEY` allowlist. **It was never printed, logged, or
  written to any file**; no config file contains the key or the endpoint.
- Live probe before the runs: HTTP 200 in ~0.9–1.0 s for a 5-token request; no
  401/blocked response. Two probe calls total (≈50 tokens).
- Run window: 2026-11-20 23:07–23:17 UTC (single session, single provider).

### Why the research repo needs a small adapter

The research engine spawns a **CLI harness** per phase and writes the prompt to
its stdin (`adverge/runner/engine.py:229` → `spawn_member` →
`process_guard.spawn_process_guard`). It has no native HTTP agent mode. For this
measurement the harness command is a ~120-line Python adapter
(`/tmp/live-modes/live_llm.py`) that performs **one** OpenAI-compatible
`POST /chat/completions` (no retries), prints the assistant text on stdout, and
reports `in=<n> out=<n>` on stderr so the engine's declared `usage` regex can
account for it. Each of the three declared harnesses (`opencode`, `pi`, `hermes`)
uses the same adapter and model — the comparison therefore measures **mode
orchestration, not harness identity**.

The coding repo does not need an adapter for nine of its ten modes: its spawner
already supports `ADVERGE_AGENT_MODE=http`, calls the provider itself, and records
measured `prompt_tokens`/`completion_tokens` in the task's `cost.json`. Only
`swarm_sequential` uses its CLI-harness path (`spawn_cli_agent` → the same
adapter), so it is measured the same way in both repos.

### Invariants applied to every run

- One prompt, one run, **one attempt**; no retry loops (the coding engine's
  retry policy was never triggered — every route row shows `attempts: 1`).
- Output capped: coding `max_tokens: 900` (prompt B) / `120` (prompt A),
  research adapter `max_tokens: 500`; `max_rounds` lowered to 1 where the config
  exposes it (`swarm_convergence`, `swarm_system`, `swarm_rsi` outer loop,
  `swarm_reviewer`, research `agent_membership.max_rounds`).
- Coding engine temperature is hard-coded `0.2`; the research adapter uses `0`.
- Tasks/ledger/config written only under `/tmp/live-modes/`; the product
  checkouts were only imported from (`PYTHONPATH`), never written to
  (`peerforge-adverge-coding`: `git status --porcelain` empty after the runs).
- Sequential ran in throw-away git repos (`/tmp/live-modes/coding/seqrepo`,
  `/tmp/live-modes/research/seqrepo`), each with `tasks/` gitignored, so no
  product branch, commit or worktree was touched.

## 1. The prompts

Prompt **A** — the simplest possible text task (exact-string check):

```
Reply with exactly: OK
```

Prompt **B**, coding-repo form — the smallest engine-verifiable coding task. The
trailing format sentence is the contract the engine's own verification consumes
(a real coding harness normally carries this in its system prompt):

```
Write a Python function add(a,b) and a passing pytest test suite for it.

Reply with markdown containing exactly two fenced code blocks: first a ```python block with the implementation, then a ```python-tests block with pytest tests that import add from src.main. No other text.
```

Prompt **B**, research-repo form — the same task as plain text (research drafts
are prose/markdown, not engine-executed code):

```
Write a Python function add(a, b) that returns the sum of two numbers. Reply with the function definition only.
```

Both prompts were run on both repositories. Prompt A on the **coding** repo is
necessarily out of distribution (the coding verifier consumes a fenced Python
draft), so its coding result is a latency/robustness control, not a code-quality
measure — stated again in §2.2.

## 2. Results — coding repo (10/10 modes)

### 2.1 Prompt B — tiny code task (the meaningful coding condition)

`verify` = engine's own suite on the winning draft (`pytest` exit 0 = pass;
coverage 1.0/1.0 in every run; `ruff` 0; `canonical` true). `add()` = an
independent check run by this QA on the extracted implementation
(`add(2,3)==5`, `add(-2,3)==1`, `add(0,0)==0`). `tests` = the model's own pytest
suite, executed by this QA. `gate` = the engine's full `passed` verdict.

| mode | status | wall s | model calls | tokens in/out | cost (declared rate) | final artifact | engine pytest | `add()` check | tests | gate | vs solo |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `swarm_solo` | failed | 4.58 | 1 | 89 / 368 | $0.000116 | yes | 0 | pass | pass | no (mypy) | 1.00× |
| `swarm_relay` | failed | 14.18 | 3 | 267 / 1070 | $0.000337 | yes | 0 | pass | pass | no (mypy) | 3.10× |
| `swarm_convergence` | winner_selected | 17.40 | 4 | 356 / 1533 | $0.000479 | yes | 0 | pass | pass | no (mypy) | 3.80× |
| `swarm_sidekick` | winner_selected | 14.74 | 2 | 178 / 1133 | $0.000342 | yes | 0 | pass | pass | no (mypy) | 3.22× |
| `swarm_verifier` | winner_selected | 27.75 | 5 | 445 / 3356 | $0.001002 | yes | 0 | pass | pass | no (mypy) | 6.06× |
| `swarm_reviewer` | winner_selected | 10.15 | 2 | 178 / 1020 | $0.000311 | yes | 0 | pass | pass | no (mypy) | 2.22× |
| `swarm_batch` | failed | 6.15 | 1 | 89 / 587 | $0.000177 | yes | 0 | pass | pass | no (mypy) | 1.34× |
| `swarm_rsi` | winner_selected | 20.85 | 4 | 356 / 2147 | $0.000651 | yes | 0 | pass | pass | no (mypy) | 4.55× |
| `swarm_system` | winner_selected | 23.27 | 5 | 445 / 2447 | $0.000747 | yes | 0 | pass | pass | no (mypy) | 5.08× |
| `swarm_sequential` | no_improvement | 3.94 | 2 (CLI steps) | 1642 / 284 (adapter) | $0.000000 engine / ~$0.00031 declared | no code artifact | n/a | n/a | n/a | n/a | 0.86× |

Reading:

- **Every mode that produced a draft produced functionally correct code.** The
  engine's `pytest` exited 0 for all nine, the independent `add()` assertions
  passed for all nine, and each final output contained the requested `def add`
  implementation plus a test suite. No mode produced a wrong answer.
- **No mode beat the others on this task, and the strict gate passed in none.**
  Every winning implementation was the same unannotated one-liner
  (`def add(a, b): return a + b`), so the engine's `mypy --strict` gate failed
  uniformly with `Function is missing a type annotation [no-untyped-def]`. That
  is a property of the one-line prompt (it did not ask for annotations), not of
  the modes; it is why `gate` is "no" in every row while the objective `add()`
  check is "pass".
- Extra agents add **time and tokens, not quality**: 1 model call (4.6 s,
  457 tokens) for solo vs 5 calls (27.8 s, 3801 tokens ≈ 8.3×) for verifier,
  with identical functional correctness. `swarm_sidekick` and `swarm_reviewer` do their
  critique/revision without extra model calls in this repo (critique is the
  deterministic Part 130 analysis and revise is a mechanical transform), so
  their cost is mostly local verification rounds.
- Mode `status` (`failed` vs `winner_selected`) is each mode's own reporting
  convention when `passed` is false; it is **not** a quality signal here.
- The winner was `opencode` in every mode (tiebreaker order), also not a
  quality signal.

### 2.2 Prompt A — exact-string control on the coding repo

| mode | status | wall s | model calls | tokens in/out | cost | final text contains exactly `OK` | verifier | vs solo |
|---|---|---|---|---|---|---|---|---|
| `swarm_solo` | failed | 1.00 | 1 | 36 / 11 | $0.000008 | yes | ERR-CANON (text is not code) | 1.00× |
| `swarm_relay` | failed | 2.86 | 3 | 108 / 40 | $0.000026 | yes | ERR-CANON | 2.85× |
| `swarm_convergence` | winner_selected | 3.99 | 4 | 140 / 46 | $0.000032 | yes | non-code draft | 3.99× |
| `swarm_sidekick` | winner_selected | 5.92 | 2 | 72 / 21 | $0.000016 | **no** | empty draft after round-2 revise (`pytest` 5) | 5.91× |
| `swarm_verifier` | winner_selected | 5.85 | 5 | 180 / 74 | $0.000046 | yes | ERR-CANON | 5.84× |
| `swarm_reviewer` | winner_selected | 2.03 | 2 | 72 / 24 | $0.000017 | yes | ERR-CANON | 2.03× |
| `swarm_batch` | failed | 1.42 | 1 | 35 / 14 | $0.000009 | yes | ERR-CANON | 1.41× |
| `swarm_rsi` | winner_selected | 4.33 | 4 | 144 / 66 | $0.000039 | yes | ERR-CANON | 4.33× |
| `swarm_system` | winner_selected | 5.38 | 5 | 180 / 72 | $0.000045 | yes | ERR-CANON | 5.37× |
| `swarm_sequential` | no_improvement | 3.41 | 2 (CLI steps) | 1540 / 121 | $0.000000 engine | no final artifact | n/a | 3.41× |

This is a **format-mismatch control**: the coding verifier expects a fenced
Python draft, so `OK` is not extractable and the pipeline correctly fails closed
(`ERR-CANON: not-extractable`). It still shows that orchestration scales cost
with essentially no information to add: 1 s / 47 tokens for solo vs 5.4 s /
252 tokens for system. The one real anomaly is `swarm_sidekick`: its second
(deterministic) revision round rewrote the text-only draft into an empty
`python`/`python-tests` pair, so the requested `OK` was lost — an
out-of-distribution artefact of feeding a text prompt to a code-revision loop,
not a general claim about sidekick quality.

### 2.3 Prompt B — where the wall time goes

Agent-call time (sum of the engine's own `duration_ms` from `route.jsonl`) vs
total wall time:

| mode | model calls | agent-call s | wall s | local verification / overhead s |
|---|---|---|---|---|
| `swarm_solo` | 1 | 2.5 | 4.6 | 2.1 |
| `swarm_relay` | 3 | 8.3 | 14.2 | 5.9 |
| `swarm_convergence` | 4 | 9.7 | 17.4 | 7.7 |
| `swarm_sidekick` | 2 | 7.0 | 14.7 | 7.7 |
| `swarm_verifier` | 5 | 20.2 | 27.8 | 7.6 |
| `swarm_reviewer` | 2 | 6.3 | 10.2 | 3.9 |
| `swarm_batch` | 1 | 4.1 | 6.2 | 2.1 |
| `swarm_rsi` | 4 | 13.2 | 20.9 | 7.7 |
| `swarm_system` | 5 | 15.6 | 23.3 | 7.7 |

So the extra wall time is a mix of (a) more model calls and (b) more local
pytest/coverage/mypy/ruff/radon runs per draft (the verifier runs the full suite
on every draft). Both scale with the number of drafts a mode generates.

## 3. Results — research repo (5 AC modes + sequential, both prompts)

Research mode semantics matter for reading the table: `swarm_solo` is **one
round over all eligible cells** (three here) — it is not a single-agent run;
`swarm_relay` is the same three with a 3-of-3 quorum; and
`swarm_convergence`/`swarm_sidekick`/`swarm_verifier` add a real **LLM critique
call per draft** (3 extra model calls), unlike the coding repo whose critique is
deterministic.

### 3.1 Prompt A — `Reply with exactly: OK`

| mode | status | verdict | verified | wall s | model calls | tokens in/out | cost | drafts correct | vs solo |
|---|---|---|---|---|---|---|---|---|---|
| `swarm_solo` | completed | converged | yes | 3.74 | 3 | 273 / 3 | $0.000039 | 3/3 | 1.00× |
| `swarm_relay` | completed | converged | yes | 3.63 | 3 | 273 / 3 | $0.000039 | 3/3 | 0.97× |
| `swarm_convergence` | completed | converged | yes | 6.33 | 6 | 709 / 15 | $0.000103 | 3/3 | 1.69× |
| `swarm_sidekick` | completed | converged | yes | 6.14 | 6 | 709 / 15 | $0.000103 | 3/3 | 1.64× |
| `swarm_verifier` | completed | converged | yes | 6.13 | 6 | 709 / 15 | $0.000103 | 3/3 | 1.64× |
| `swarm_sequential` | no_improvement | — | — | 2.37 | 2 (CLI steps) | 1551 / 2 | ~$0.00022 | n/a (no file change) | 0.63× |

`verified` = the engine's configured verifier (`check_text.py`) confirmed every
draft contained the requested exact line. Every mode's three drafts were exactly
`OK`.

### 3.2 Prompt B — tiny `add` function as text

| mode | status | verdict | verified | wall s | model calls | tokens in/out | cost | drafts correct | vs solo |
|---|---|---|---|---|---|---|---|---|---|
| `swarm_solo` | completed | converged | yes | 3.13 | 3 | 327 / 48 | $0.000059 | 3/3 | 1.00× |
| `swarm_relay` | completed | converged | yes | 3.16 | 3 | 327 / 48 | $0.000059 | 3/3 | 1.01× |
| `swarm_convergence` | completed | converged | yes | 7.82 | 6 | 943 / 60 | $0.000149 | 3/3 | 2.50× |
| `swarm_sidekick` | completed | converged | yes | 6.65 | 6 | 943 / 60 | $0.000149 | 3/3 | 2.12× |
| `swarm_verifier` | completed | converged | yes | 8.10 | 6 | 943 / 60 | $0.000149 | 3/3 | 2.59× |
| `swarm_sequential` | no_improvement | — | — | 2.65 | 2 (CLI steps) | 1585 / 146 | ~$0.00026 | n/a (no file change) | 0.85× |

`verified` = every draft contained `def add`; all three drafts in every run did.
Research `swarm_sequential` **is** measurable with a live HTTP agent: the adapter
is a real CLI command, the temp git repo supplied the clean work tree and
gitignored `tasks/`, and the chain ran two live steps (2.4–2.6 s).
`no_improvement` is honest: the adapter prints a draft but never edits the
worktree, so each step's `diff_stat` is `no files changed`.

## 4. `swarm_solo` vs each other mode — observed differences only

| repository / prompt | comparison | latency ratio vs solo | correctness difference |
|---|---|---|---|
| coding / B | relay → verifier | 1.3×–6.1× | none: every mode's draft passes the independent `add()` and pytest checks; strict gate fails everywhere for the same mypy reason |
| coding / A | all non-solo modes | 1.4×–5.9× | none on string presence in 8/9 modes; sidekick loses it in its revise round |
| research / A | relay → verifier | 0.97×–1.69× | none: 3/3 drafts correct in every mode |
| research / B | relay → verifier | 1.01×–2.59× | none: 3/3 drafts correct in every mode |

The expected honest result held: **more orchestration costs more wall time and
more tokens, and gave no measurable improvement on a task this small.** The only
score differences observed were format artefacts of the coding pipeline on a
non-code prompt (sidekick) or modes that report a winner without passing the
strict gate (not a quality gain).

## 5. Cost

Token counts are measured: the coding engine reads `usage` from the provider
response and writes `cost.json`; the research/sequential adapter records the same
`usage` object in `/tmp/live-modes/usage.jsonl`. Dollar figures apply the
**declared** rates the code carries: `$0.14 / 1M input`, `$0.28 / 1M output`
(`adverge/subsystems/cost_tracker.py` `DEFAULT_PRICES` in the coding repo; the
same numbers were declared explicitly in the research temp `agents.yaml`). The
repos ship no provider price table, so these are rate-applied estimates, not a
provider invoice; tokens are the objective quantity.

| component | tokens in / out | cost at declared rate |
|---|---|---|
| coding repo, non-sequential (9 modes × prompt B + 9 modes × prompt A + 1 diagnostic solo) | see per-row tables | **$0.004602** (engine `cost.json`, sum) |
| coding `swarm_sequential` (prompt A + B) | 3182 / 405 | engine reports $0.00 (CLI tokens unaccounted — see below); ~$0.00056 at declared rate |
| research 5 AC modes × 2 prompts | 6156 / 327 | ~$0.00095 |
| research `swarm_sequential` (prompt A + B) | 3136 / 148 | ~$0.00048 |
| 1 diagnostic research solo + 2 provider probes | 317 / 9 | < $0.00005 |
| **total of all live calls in this QA** | — | **≈ $0.0066** |

That is ~1.3% of the $0.50 spend ceiling; no run hit its per-run cost cap
(`meta.max_cost_per_run: 0.50`; every `cost.json` `state: OK`) and no run needed
a retry. Honest gap: the sequential chain charges CLI-harness turns as
`0/0` tokens (its counter cannot see the adapter's provider response), so its
engine cost is $0.00; the adapter ledger above is the measured substitute. The
research engine's result record does not surface a usage/cost block either
(result.json has no `usage` field), so its tokens come from the adapter ledger.

## 6. Can the installed CLI/service path use live keys today? No — and the fix

Current state of this host (checked read-only during this QA):

| check | observed |
|---|---|
| `command -v adverge` / `pip show peerforge-adverge-*` / `import adverge` outside a checkout | absent |
| listeners on 8765 (coding) / 8593 (research) | none |
| peerforge systemd units | none |
| research install (`/opt/peerforge-adverge-research`) | absent |
| coding install `/opt/peerforge-adverge-coding` | partial (only `adverge/knowledge`, `memory`, `tasks/*/config_receipt.json`); no CLI/config |
| `/etc/peerforge-adverge-coding.env` | `root:root 0600`, 18 bytes |
| `/var/lib/peerforge` (service state) | `0700 peerforge` — not readable by the operator account |

This matches the earlier QA finding
(`docs/qa/2026-11-20/qa-ac-modes-output-timing.md` §0/B2/B3): the installed
research service accepted an ask but reported `providers_configured: 0` /
`providers_keys_declared: 0` ("keyless"), and the installed coding service's
`POST /api/v3/run` returned 401 because its service key lives only in a
root-owned env file. The in-process paths in §0 are the ones that work with a key
supplied by the operator.

Exact fixes (product/ops, not applied here):

1. **Coding service / CLI.** `require_api_key` compares against
   `ADVERGE_API_KEY` from the process env or config (`gui/backend/main.py:151`,
   `:199`). Either (a) install the service key into the operator account's
   environment (e.g. an operator-owned 0600 file sourced by `adverge`, or have
   the installer write it into the operator's shell profile), or (b) run the
   service as the operator with its own key, or (c) skip the service and use the
   in-process API (`adverge.orchestrator.run_pipeline`) as this QA did. The
   service also needs `DEEPSEEK_API_KEY` in its own environment (or a provider
   credential record) for the *agent side* of a live run.
2. **Research service.** It has no provider key in its state. Add a provider
   record and key to the service's state dir (`ADVERGE_STATE_DIR`, currently
   `/var/lib/peerforge`, root-owned) through the provider surfaces
   (`POST /api/v3/providers/records/key`, or `adverge provider add … --api-key-stdin`
   + `adverge provider bind <harness> …`), as the service user; or export
   `DEEPSEEK_API_KEY` into the unit environment and declare it in the harness
   `agents.yaml` entries. For the CLI agent model this QA used, the minimal
   wiring is one `agents.yaml` entry per harness with a `command`, `api_key_env`,
   and a `usage` block (see §9).
3. **Verification rule for installs.** GET surfaces (`/preflight`, `/providers`)
   can look healthy when no POST-capable key exists. A live-capability check must
   include one authenticated `POST /run` (and, for research, a status that is not
   `phase: absent`).

## 7. Honest limits / no statistical claim

- **One sample per (mode, prompt).** No repeats, no seeds, no randomisation; the
  tables are single observations, and wall-clock includes network and local
  toolchain noise. Nothing here supports "mode X is faster/better" as a general
  claim; the latency *ordering* within one session is the only latency evidence.
- Single model (`deepseek-chat`), single provider, single day. Coding engine
  temperature 0.2, research adapter temperature 0; the research and coding
  scores are not directly comparable to each other.
- Token caps were active (900 / 500 / 120); a longer answer would be truncated,
  and no `finish_reason` was recorded by the research adapter.
- The research "verifier" was a substring/exact-line check, and the coding
  "independent" check is one four-assert function. Both are objective but
  shallow; they do not measure research quality or code quality in general.
- The research-mode numbers come from a **minimal HTTP adapter harness**, not the
  real CLI harnesses (opencode/pi/hermes…). That changes absolute latency and
  token counts versus production harnesses; it does not change the fact that
  orchestration adds calls and verification rounds.
- The coding repo's strict `passed` gate is confounded with the prompt: a
  one-line prompt did not ask for type annotations, so every mode failed
  `mypy --strict` identically.
- Product repos untouched: `peerforge-adverge-coding` was clean
  (`git status --porcelain` empty) after all runs; task/ledger/config files were
  written under `/tmp` only. This document is the only file this QA added to the
  research repository; unrelated working-tree edits that were already present
  when the QA started were left untouched.

## 8. What a real evaluation would need

- n ≥ 30 runs per mode per prompt (ideally 100+), with medians and confidence
  intervals, not single samples.
- A held-out task set spanning categories and difficulty, not two toy prompts;
  a fixed rubric plus automated, task-specific verifiers (tests, citations,
  schemas) checked by a live verifier.
- Randomised execution order / interleaving to remove provider-drift and
  time-of-day bias; recorded model version and `finish_reason`; retries treated
  as a measured variable, not hidden.
- The same harness adapter for every mode so mode identity is the only variable;
  separate reporting of model time vs local-tool time.
- A per-run cost ceiling, a total budget, and token accounting that also covers
  CLI harnesses that do not report usage.
- A pre-registered decision rule (e.g. quality non-inferiority with a cost
  ceiling), because on small tasks the honest expectation is "extra orchestration
  costs more and does not help".

## 9. Evidence (all under `/tmp/live-modes/`)

- Aggregated measurements: `/tmp/live-modes/analysis.json`; adapter token ledger:
  `/tmp/live-modes/usage.jsonl` (model/tokens/seconds only — no key, no endpoint).
- Coding per-run summaries: `/tmp/live-modes/coding/summary-live-*.json` and
  `summary-live-a-*.json`; task evidence
  `/tmp/live-modes/coding/ws/tasks/live-<mode>/{final/stage_output.md,cost.json,route.jsonl,verification/}`
  and `/tmp/live-modes/coding/ws/tasks/live-a-<mode>/…`.
- Coding sequential: `/tmp/live-modes/coding/seqrepo/tasks/live-{a-,}swarm_sequential/result.json`
  (`seq/step-*/record.json`, `agent.log`, `message.txt`).
- Research per-run summaries/tasks: `/tmp/live-modes/research/summary-live-*.json`
  and `/tmp/live-modes/research/ws/tasks/live-<mode>-<prompt>/{drafts/,result.json}`;
  sequential: `/tmp/live-modes/research/seqrepo/tasks/live-swarm_sequential-{ok,coding}/result.json`.
- Harnesses/configs: `/tmp/live-modes/launcher.py`, `live_llm.py`,
  `fake_cli.sh`, `check_text.py`, `coding/runner.py`, `coding/runner_seq.py`,
  `research/runner.py`, `research/runner_seq.py`, `research/ws/agents.yaml`,
  `coding/config-live.json` (config files contain no key and no endpoint).
- Earlier QA this closes out: `docs/qa/2026-11-20/qa-ac-modes-output-timing.md`,
  `docs/qa/MANUAL_QA_2026-11-20-computer-use.md` ("Still open" item 3).

## 10. Verdict on the open item

The item "AC-mode model-quality comparison requires live provider keys" is
**closed as a live measurement, with an explicit no-ranking caveat**: all 10
coding modes and all 5 research AC modes (plus research `swarm_sequential`)
executed against a real provider, and every mode that was supposed to produce an
artifact produced a correct one on these prompts. The comparison shows the
expected cost side of orchestration (up to ~6× wall time and ~8× tokens versus
`solo` on the coding prompt, ~2.6× wall time and ~2.7× tokens on the research
prompt) and **no measurable quality gain on these trivial tasks**. A quality
ranking between modes is not established by this evidence and would need the
evaluation in §8.
