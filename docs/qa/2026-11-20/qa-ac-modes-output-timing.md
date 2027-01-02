# AC modes — output existence and relative cost (honest)

Date: 2026-11-20. Read-only on product code; harnesses and configs live in `/tmp/qa-final/`.
Repos used: `peerforge-adverge-research` (9.10.18) and `peerforge-adverge-coding` (9.10.20), both `git status --porcelain` = 0 after testing.

## 0. Live viability (checked first, one call only, no retry loop)

| Check | Result | Evidence |
|---|---|---|
| Provider key from sibling `.env` + network | **Usable** | `POST https://api.deepseek.com/v1/chat/completions`, HTTP 200, 0.98 s, `usage.total_tokens=11` (deepseek-chat alias → deepseek-flash). No 401/blocked. |
| Installed research service (`:8593`) live ask | **No usable provider key in the installed config** | `POST /api/v3/research/ask` with `{"task":"say hi","mode":"swarm_solo"}` → 202 queued; status immediately `phase:"absent"`; `providers_configured:0`, `providers_keys_declared:0` (6 roster, 2 enabled/schedulable). Accepted but not dispatchable. |
| Installed coding service (`:8765`) live CLI/HTTP | **POST blocked to unprivileged users** | `GET /api/v3/preflight` passes routes/keys (`key present`), but `POST /api/v3/run` → HTTP 401 `{"detail":"Invalid or missing API key"}` (code: `gui/backend/main.py:201`). The key lives only in root-owned `/etc/peerforge-adverge-coding.env` (0600). CLI `adverge run` is a thin HTTP client, so the live CLI path is unusable from this account. |

Because the installed live paths are either keyless (research) or credential-blocked (coding), and 16 live LLM runs would exceed the time envelope and confound mode comparison with model latency, **all 16 mode runs below use a deterministic/fake-harness path at the engine level**. The provider key itself is not stale; the installed service configs are the blocker. No live mode run was attempted after the checks above.

## 1. Harness used (same for every run)

- **Research** (`/tmp/qa-final/research/run_modes.py`, `run_seq.py`): `adverge.pipeline.entry.run_pipeline(task_id, "say hi", {"mode": <mode>})` from a temp cwd with `ADVERGE_CONFIG` pointing at a minimal valid config (3 member matrix cells: `hermes`, `pi`, `opencode`; routing record `llm-a`; membership verify command `sh -c 'exit 0'`). `agents.yaml` names each harness with `command: "/bin/sh /tmp/qa-final/research/stub.sh"` — a **real subprocess spawn** of a stub CLI that reads the prompt on stdin, answers `NO_OBJECTIONS` to critique prompts, and otherwise prints `# draft from $PEERFORGE_HARNESS using $PEERFORGE_MODEL`. No Python monkey-patching of the spawner.
- **Coding** (`/tmp/qa-final/coding/drive.py`): a **local service started from the checkout** (`python3 -m adverge.cli serve --port 8877`, temp config with 6 stub agents `opencode, pi, omp, hermes, dsh, prime-agent`, `command=/bin/sh .../stub-agent.sh`), driven through the real CLI/HTTP path (`POST /api/v3/run`, `GET /api/v3/status/<id>`, task artifacts under `tasks/<id>/`). The installed service was *not* modified; its state dir was not touched (tasks landed in the checkout's gitignored `tasks/`).
- Prompt in every mode: **"say hi"** (simplest possible), no category, no extra inputs except where a mode requires orchestration arguments (noted per row).

## 2. Part A — does every mode produce output?

### Research (6 modes)

| mode | path used | output artifact (task dir) | status | seconds | notes |
|---|---|---|---|---|---|
| swarm_solo | offline/fake harness (run_pipeline) | `tasks/qa-swarm_solo/drafts/r1-generate-{hermes,pi,opencode}.md` (3 drafts) + `result.json`, `activation.json`, `membership.json`, `ledger/agent_membership.jsonl` | `completed`, verdict `converged`, `verified:true` | 0.13 | 3 spawns, 1 round, quorum required 1, present 3 |
| swarm_relay | offline/fake | `tasks/qa-swarm_relay/drafts/r1-generate-*.md` (3) + record files | `completed`, `converged`, `verified:true` | 0.08 | 3 spawns, 1 round, required 3 |
| swarm_convergence | offline/fake | `tasks/qa-swarm_convergence/drafts/r1-generate-*.md` (3) + record files | `completed`, `converged`, `verified:true` | 0.12 | 6 spawns (3 generate + 3 critique), required 2 |
| swarm_sidekick | offline/fake | `tasks/qa-swarm_sidekick/drafts/r1-generate-*.md` (3) + record files | `completed`, `converged`, `verified:true` | 0.12 | 6 spawns, required 2 |
| swarm_verifier | offline/fake | `tasks/qa-swarm_verifier/drafts/r1-generate-*.md` (3) + record files | `completed`, `converged`, `verified:true` | 0.11 | 6 spawns, required 2 |
| swarm_sequential | offline/fake chain (temp git repo, 2-harness sequence `hermes,pi`, clean tree, `tasks/` gitignored) | `tasks/qa-swarm_sequential/seq/step-1-hermes/{agent.log,record.json,verify.json}`, `step-2-pi/...`, `result.json`, `seq.json` | `no_improvement` (honest stop; 2 steps spawned, no file change from stub) | 0.26 | needs a git work tree; first attempts refused correctly (see B5). Not `completed` because the stub changed no files — an honest "no lift", not a crash |

All six produced a result record **and** draft/step artifacts. Nothing was silently empty.

### Coding (10 modes)

| mode | path used | output artifact (`tasks/<id>/`) | status | seconds | notes |
|---|---|---|---|---|---|
| swarm_solo | local service + CLI/HTTP, stub agents | `final/stage_output.md` + `work/s0/r1/opencode/draft.md`, `verification/opencode_s0_r1.json` | `failed` (FINAL_OUTPUT failed) | 2.0 | draft exists; verification 0/1 — dummy content failed the fail-closed programmatic scaffold (see B4) |
| swarm_relay | same | `final/stage_output.md` + 3 drafts (opencode/pi/hermes) | `failed` (FINAL_OUTPUT failed) | 3.0 | verification 0/3 |
| swarm_convergence | same | `final/stage_output.md` + 12 `work/.../draft.md` | `winner_selected` (FINAL_OUTPUT completed) | 8.0 | verification 0/12; most spawns/rounds |
| swarm_sidekick | same | `final/stage_output.md` + 4 drafts | `winner_selected` | 4.0 | verification 0/4 |
| swarm_verifier | same | `final/stage_output.md` + 5 drafts | `winner_selected` | 3.0 | verification 0/5 |
| swarm_reviewer | same | `final/stage_output.md` + 4 drafts | `winner_selected` | 3.0 | verification 0/4 |
| swarm_batch | same, minimal valid input `decomposer_agent=opencode` | `final/stage_output.md` + 1 draft | `failed` (FINAL_OUTPUT failed) | 2.0 | verification 0/1 |
| swarm_rsi | same, minimal valid input `inner_mode=swarm_solo`, `outer_mode=swarm_convergence` | `final/stage_output.md` + 8 drafts | `winner_selected` | 6.0 | verification 0/8 |
| swarm_system | same, minimal valid pool `agents=[opencode,pi,omp,hermes,dsh]` | `final/stage_output.md` + 10 drafts | `winner_selected` | 7.0 | verification 0/10 |
| swarm_sequential | clone of checkout + in-process CLI (`run --mode swarm_sequential --sequence opencode pi`), shipped operator config | only `tasks/seq-.../result.json` + `session_config.json` (refusal record) | **refused** `E_SEQ_POOL_TOO_SMALL` ("active pool has 0 harness(es); a chain needs at least 2") | 0.14 | **real config/schema defect, see B1** — no draft produced |

All ten produced a result record; **nine produced draft/final artifacts**, and `swarm_sequential` is the one mode that produced no output, for the config-shape reason in B1. CLI exit code was 0 for every queued run (status is carried in the task record, not the CLI exit); the sequential refusal returned exit 2.

## 3. Cost/time comparison vs `swarm_solo`

**Research:** solo/relay are 3 fake spawns in one round; convergence/sidekick/verifier are 6 (generate + critique); sequential is a 2-step git chain. Wall-clock: solo 0.13 s, relay 0.08 s, convergence/verifier 0.11 s, sidekick 0.12 s, sequential 0.26 s. Differences are dominated by process start/scheduler noise on 3–6 local `/bin/sh` spawns — **not a meaningful measure of mode cost**. No model is called, so the visible ordering is not interpretable as LLM spend.

**Coding:** baseline `swarm_solo` 2 s → `swarm_batch` 2 s → relay/reviewer/verifier 3 s, sidekick 4 s → rsi 6 s → system 7 s → convergence 8 s. This ordering follows the number of queued agent-rounds and verification records (verification count 1,3,4,4,5,8,10,12), i.e. orchestration overhead with local stub spawns. It is **not** a model-cost or quality measurement.

Meaningfulness caveat (state this in any conclusion): all timings are **same harness, fake/offline, deterministic stub output**. Model quality cannot be measured without live keys wired into the engine; even the installed services' live paths were unavailable (research keyless, coding 401). Do **not** claim one mode is "better" — only output-existence and orchestration overhead are evidenced here. On a live model, per-mode latency/cost would be dominated by round count and tokens, not by these numbers.

## 4. Part B — failures, causes, and whether real defect or configuration

### B1. Coding `swarm_sequential` refuses `E_SEQ_POOL_TOO_SMALL` with the shipped operator config — **real defect / schema mismatch**
- **Observed**: clone of the coding checkout, `ADVERGE_CONFIG` = config with `agents[]` rows in the documented shape (`id, harness, api_backend, api_base, api_key_env, command, ...`), `run --mode swarm_sequential --sequence opencode pi` → `E_SEQ_POOL_TOO_SMALL: the workflow's active pool has 0 harness(es); a chain needs at least 2`, 0.14 s, no draft.
- **Cause**: `adverge/runner/chain.py:1119` (`_compute_pool`) builds the active pool only from rows with a non-empty **`exec`** argv: `argv = [part for part in (row.get("exec") or []) if str(part)]`; rows carrying only `command` are skipped as "inactive". The shipped config schema and config use **`command`**: `adverge/config.schema.json` agents properties declare `command:{"type":"string"}`; installed `/opt/peerforge-adverge-coding/adverge/config.json` `agents[0]` keys are `id, harness, api_backend, api_base, api_key_env, command, ...` (no `exec`); `adverge/agents.yaml` likewise uses `command`. Tests build rows with `exec` (`tests/test_part379_chain.py:145`, `:210`), so the test path passes while the shipped config shape cannot launch the mode.
- **Classification**: real defect (shipped default/operator config cannot satisfy the sequential pool) — or, if `exec` is deliberately required, an undocumented schema change. **Fix**: normalize `command` → argv (`["/bin/sh","-lc",command]`, or split list) when the config loader reads `agents[]`, or accept `command` in `chain._load_roster/_compute_pool`; add a regression test using the shipped `command`-shaped config. Also rename/reconcile one schema key so `config.schema.json`, `agents.yaml` and `chain.py` agree. Nothing was modified (read-only QA).

### B2. Research live ask accepted but never runs (no provider key in the installed service) — **missing configuration, not a mode defect**
- `POST /api/v3/research/ask` → 202 `{"task_id": "20261120T192408Z-say-hi", "status":"submitted"}`, but status payload has `phase:"absent"`, `providers_configured:0`, `providers_keys_declared:0` (roster 6, enabled/schedulable 2). The sibling `.env` key is valid (HTTP 200 test), so this is "no output because no key is configured in the installed service", not "mode broken". Fix: configure provider records/keys for the service state (`ADVERGE_STATE_DIR=/var/lib/peerforge`, root-owned) or run the engine from a checkout with a key wired in.

### B3. Coding installed service HTTP/CLI 401 — **missing credential access, not a mode defect**
- `POST /api/v3/run` → HTTP 401 `Invalid or missing API key` (`gui/backend/main.py:201`); the key is only in root-owned `/etc/peerforge-adverge-coding.env` (0600), so unprivileged QA/operator CLI cannot submit. GET endpoints (`/modes`, `/preflight`, `/providers`) are open and show keys present. Fix: expose the service key to the operator account (documented channel), or allow restricted localhost clients — product decision, not changed here.

### B4. Coding solo/relay/batch end `failed` at FINAL_OUTPUT while other modes end `winner_selected` — **content-driven, not mode machinery; caveat**
- All nine stub runs had `verification.passed=0` because the stub's non-code answer triggered the engine's fail-closed programmatic scaffold (`raise NotImplementedError("offline harness cannot synthesize this task")`), so pytest/mypy/ruff checks failed (e.g. `tests/test_main.py::test_module_has_docstring`). Modes whose exit conditions require verification then finish `failed` (solo/relay/batch); modes that select a winner regardless of verification finish `winner_selected`. In both cases a draft and `final/stage_output.md` exist. This is a property of the dummy content, **not** evidence of broken modes; with a live model this outcome is untested and unknown.

### B5. Research `swarm_sequential` refusals before the valid run — **documented preconditions, not defects**
- Attempt 1: `E_SEQ_BAD_CONFIG` "needs a git work tree; refused because the cwd is not inside one" (my temp dir wasn't a repo).
- Attempt 2: `E_SEQ_DIRTY_TREE` "agents.yaml" (harness config had to be committed).
- Attempt 3: `E_SEQ_BAD_CONFIG` "task directory ... is not gitignored; ... Add `tasks/` to .gitignore".
- All three are correct, clearly-worded refusals; `docs/swarm_sequential.md:17` requires a clean git work tree, and the real repo's `.gitignore` already lists `tasks/`. After fixing the test environment the mode ran and spawned 2 harnesses (`no_improvement`). No code change needed.

## 5. Verdict

- **Research: 6/6 modes produce output.** 5 report `completed/converged/verified` with 3 drafts each; `swarm_sequential` produces 2 step records and an honest `no_improvement` (stub changed no files) with no crash. No research mode is broken in this harness.
- **Coding: 9/10 modes produce draft/final output** via the real CLI/HTTP path against a local service with stub harnesses. **`swarm_sequential` produces no output** and is refused because the active-pool builder reads `exec` while the shipped config schema/configs use `command` (`adverge/runner/chain.py:1119` vs `adverge/config.schema.json`) — a real defect to fix (B1).
- **Relative cost/time is only orchestration overhead** (local stub spawns, 0.08–0.26 s research; 2–8 s coding). It is not a model-cost or quality comparison; no mode is "better" on this evidence.
- Installed services cannot demonstrate live modes here: research is keyless at the service (B2), coding POST requires a root-only API key (B3). Provider keys/network themselves are healthy (HTTP 200, 0.98 s).

### Evidence files
- Research offline: `/tmp/qa-final/research/results.json`, `run_modes.py`, `run_seq.py`, per-mode dirs `swarm_solo/`…`swarm_sequential/`.
- Research live checks: `/tmp/qa-final/live-deepseek.json`, `/tmp/qa-final/research-live-ask.json`, `research-live-status.json`.
- Coding offline: `/tmp/qa-final/coding/config.json`, `serve.log`, `drive.py`, `/tmp/qa-final/coding/st-<task>.json`; artifacts under `peerforge-adverge-coding/tasks/<task_id>/`.
- Coding sequential refusal: `/tmp/qa-final/coding-seq/tasks/seq-20261120T193243Z-be5d5f/result.json`.
