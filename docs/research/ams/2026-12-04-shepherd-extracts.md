# Shepherd (arXiv 2605.10913) — mechanism extraction for the five products

Item: **AMS-R2** (see `docs/plans/2026-12-04-ams-and-plumbing-plan.md` §5, `docs/OPEN_GAPS.md` §40).
Status: **evidence only — this document changes no behaviour and no other file.**
Read by: subagent `shepherd-extract`, 2026-12-04.
Scope: the whole paper (v3), the public repository `shepherd-agents/shepherd` (current
`main`), and the public experiment repository `shepherd-agents/shepherd-experiments`
(clearly labelled as WIP). Every number below is quoted from a source and its location
is named; anything I could not verify is marked **UNKNOWN** rather than estimated.

---

## 0. Bottom line

Five mechanisms are worth taking. None of them requires the Shepherd substrate, a GPU,
a new runtime dependency, or a new user-visible surface:

| # | mechanism (short) | where it fits | posture |
|---|---|---|---|
| 1 | **Fork-point selection for a retry/replay** — pick the earliest step whose different action plausibly flips the outcome; require an executable replacement action; validate/clamp the pick | chain retries and `swarm_batch`/`swarm_rsi` retries in all five repos | ADAPT (prompt + JSON schema + validator, no substrate) |
| 2 | **Targeted fix/guard gate before full evaluation** — every edit declares improve/protect/invariant items; only a variant that lifts the fix set without dropping a guard item reaches the dev/full evaluation | `RSIRunner` and `BatchRunner` (research; siblings have the same runners) | ADAPT (host-side gate, no substrate) |
| 3 | **Trigger-gated critic invocation with a neutral fact snapshot** — call the critic/verifier only when a cheap host-side condition fires (new/changed artifact, error streak, claimed-done, periodic safety net), and give it facts, not adjudications | `swarm_batch` / `swarm_system` / phased runner | ADAPT (one predicate + one renderer) |
| 4 | **Prompt-prefix stability for provider prefix caching** — never substitute per-turn state into the stable head of the prompt; keep mutable state after it; record cache reads when the provider exposes them | all five chain runners (already structurally correct; only the recording/`cache_control` part is missing) | ADOPT (cheap, measurable) |
| 5 | **Reflection contract on optimizer proposals** — cite a prior run; flag near-duplicate mechanisms (Jaccard ≥ 0.85) unless the record says how they differ; require a minimum number of enumerated mechanisms with priors, including at least one low-prior arm | `swarm_rsi` proposer, `swarm_batch` variants | ADAPT (host-side validator, no substrate) |

Three things look attractive and must **not** be copied: Tree-GRPO/credit-assignment
(needs a training substrate), the Shepherd runtime itself (vcs-core + pygit2 + privileged
overlay/container backends), and any live-supervision dashboard/UI. See §5.

One category error to avoid: Shepherd's "supervisor meta-agent" supervises *running
agents*; our `supervisor-prep` product means *academic-supervisor discovery*. The runtime
supervisor mechanism maps to `peerforge-adverge-coding` (and research orchestration), not
to `supervisor-prep`.

---

## 1. Corpus and access notes

| source | version / identity | access | what I actually read |
|---|---|---|---|
| Paper | arXiv **2605.10913v3**, 24 Jun 2026, 50 pages, CC BY-NC-ND 4.0 | `arxiv.org/pdf/2605.10913v3` (HTTP 200, 5,381,655 bytes, PDF reports 50 pages) and `arxiv.org/html/2605.10913v3` (HTTP 200, 1,335,873 bytes) | **all 50 pages**: abstract, §1–6, appendices A–F, all 17 tables, both algorithm boxes, prompts (Appendix D.6, E, F.2), and figures' captions. Cross-checked every numeric table against the HTML so text-extraction line breaks cannot move a decimal point. |
| Repo | `github.com/shepherd-agents/shepherd`, `main` tree sha `d34d5ca334871dfcb5a3dc76dd78045829fa4e56`, **2,072 files**, MIT licence, workspace `pyproject.toml` version **0.3.1**, `requires-python >= 3.11` | GitHub API + `raw.githubusercontent.com` | `README.md`; `docs/shepherd/concepts/{runs,effects,runtime-substrate}.md`; runtime source: `scope.py`, `scope_types.py`, `trace/{types,surface,kernel}.py`, `effects/effect_kind.py`, `_scope/scope.py`, `_scope/_checkpoint.py`, `_scope/_inspection.py`, `combinators/speculation.py`, `cache.py`, `_cache_key.py`; `vcs-core` source: `store.py`, `types.py`, `runtime_api.py`, `_sibling_groups.py`, `_sibling_group_blockers.py`; `experiments/README.md`, `check_paper.py`, file tree, licence, packaging. |
| Experiments repo | `github.com/shepherd-agents/shepherd-experiments`, public, README calls the applications **WIP / pre-pilot** | GitHub API + raw | `exp/live-intervention/{README.md,docs/ARCHITECTURE.md,harness/triggers/v2.py,harness/representations/v2.py}`, `exp/trajprune/{README.md,meta_agents/propose.py,runner.py}`, `exp/mcts-rl/{README.md,core/meta_agent_branch_selector.py,core/tree_advantage.py,analyze/fork_points.py}`, `exp/cbo/README.md`. |

Not read / not claimed: paper v1 and v2 (no diff performed); the other 1,900+ repo files
(tests, `shepherd2/`, provider internals, `commons-vcs`); the `shepherd-experiments`
training/framework-perf source beyond the files listed; the
`agent-sciences.org/resources#shepherd-case` repair page (optional in the task; not
fetched — the paper's Appendix F.5 already gives three worked repair cases verbatim).

Extraction caveats that matter for fidelity:

- **Table 1 is drawn with four SVG glyphs** (filled = fully supported; half-filled =
  supported only for the agent or only for the environment, distinguished by horizontal
  mirroring; hollow = not supported). Plain-text extraction drops them and the HTML
  encodes the mirroring in nested transforms. I can verify from the SVG path data that
  Shepherd's row is the only all-filled row and that BranchFS/Docker/AgentGit show
  half-filled glyphs for fork and revert while OpenHands shows one for intercept, but I
  cannot reliably resolve *which half* per cell. Everything in §2.1 about Table 1 is
  therefore taken from the paper's prose, not from the glyphs.
- Paper prose contains one internal ratio inconsistency: §4 says the 5.8 GB image shows
  "a 192× per-branch slowdown", while its own Table 3 gives full-copy fork 53,462 ms and
  Shepherd fork 143 ms (≈ **374×**); 192× is close to 53,462 ms / 280 ms (BranchFS fork).
  I quote the table, not the ratio, in §2.2.
- The repository's *shipped product* surface is not the paper's model. The docs say
  replay is future work ("**Replay** *(direction, not yet a shipped API)*", `docs/shepherd/concepts/runs.md`),
  while `shepherd_runtime.scope.Scope.fork/merge/discard/checkpoint/restore` do exist as
  owner-path runtime APIs, and the Git trace lives in `vcs-core`. §3.1 separates the three
  layers so nobody plans against an API that is not importable.
- The public experiments are **not** the frozen snapshot that produced the paper's
  numbers. Their own README/runner say so: `exp/trajprune/runner.py` states "True
  mid-trajectory fork (`step k > 0`) … that's a planned upgrade" and implements a
  full restart from step 0; `exp/live-intervention/README.md` describes a 100-pair
  structurally-conflicting subset, while the paper reports 479 pairs. The paper's §D/E/F
  descriptions, not the WIP code, define the final protocols; where the two disagree I
  say so.

---

## 2. What the paper actually claims (faithful summary)

### 2.1 The system contract

Shepherd is a Python substrate for *meta-agents* — "higher-order agents that operate over
other agents and their execution traces" (§1). It makes execution a first-class value by
elevating four concepts, each grounded in a functional-programming construct (Table 2,
quoted verbatim):

| Primitive | Runtime operation enabled | FP construct |
|---|---|---|
| **Task** | modify agent behavior | typed function |
| **Effect** | observe and intercept execution | algebraic effect |
| **Scope** | fork execution state | scoped effect handler |
| **Trace** | revert and replay from past state | persistent data structure |

- **Task** (§3.1): a typed function over agentic execution, declared with `@agent` over a
  typed Python function; signature + docstring are compiled into the model prompt, the
  return value is validated against the declared type. "Any task with the same typed
  signature can substitute for each other", and a meta-agent is just a task whose
  arguments are tasks.
- **Effect** (§3.2): a typed record of one attempted action (LLM call, tool call,
  environment mutation, user-defined). "Each action emits two effects: an intent when the
  worker issues the action, and an outcome when the world responds." Effects are appended
  to the scope's immutable effect stream; a meta-agent can subscribe to it or push into it.
  "Observation is non-perturbing. Since the worker's effect stream is immutable, it is
  byte-identical whether or not a meta-agent is watching." Every effect carries a
  **reversibility tier**: reversible (filesystem, sandbox state) rolls back natively
  through its scope; compensable (database writes) rolls back through a user-supplied
  compensation handler; irreversible (model calls, emails) materialises on emission and
  is only recorded for audit.
- **Scope** (§3.3): binds the worker's sandbox handles, model providers, tool surfaces and
  effect-stream cursor, and owns the effects of tasks inside it. Four primitives:
  `emit`, `fork`, `merge`, `discard`. "`scope.fork()` captures the worker's filesystem,
  processes, and bindings in one atomic copy-on-write step", realised with
  overlay-filesystem virtualisation and each sandbox backend's native checkpoint facility
  behind a device layer. Scopes may be parallel, nested, reverted, and resumed; "discarding
  a child scope leaves the parent byte-identical to the moment of fork".
- **Trace** (§3.4): a persistent Git-like commit graph; "each scope's effect stream
  materialises as a sequence of typed commits on a branch", and the four scope operations
  compile to `git commit -m`, `checkout -b`, `merge`, `branch -D`. "Every past state is
  reachable and replayable"; "replaying from a past commit also produces a byte-exact
  reconstruction of the scope before diverging, so the only cost paid by the meta-agent is
  the executed suffix"; branches share storage by content hash and can be diffed by their
  captured effects.

Table 1's claim (from the prose, not the glyphs): BranchFS isolates the filesystem only,
Docker isolates the environment only, OpenHands surfaces a session event stream, AgentGit
gives the worker Git-like commit tools — and only Shepherd supports all four meta-agent
operations (intercept execution, fork agent + env, revert to past state, modify agent
behavior) on a *running* agent.

### 2.2 Measured framework performance (quoted)

Workloads are three real Terminal-Bench 2.0 Docker images (42 MB, 200 MB, 5.8 GB); K = 4
concurrent branches; Vultr 2 vCPU/16 GB Ubuntu 22.04, overlay2; 10 reps for fork/revert,
3 for K=4 resource columns, 2–3 warm-ups discarded (§C.1).

| image | method | fork | revert | storage (per sibling) | disk @K=4 | RAM @K=4 |
|---|---|---|---|---|---|---|
| openssl-selfsigned-cert 42 MB | full copy | 5,154 ms | 2,067 ms | 268 MB | 804 MB | 112 MB |
| | docker commit | 658 ms | 749 ms | 30 KB | 90 KB | 29.8 MB |
| | BranchFS | 266 ms | 360 ms | 12 KB | 48 KB | 22.7 MB |
| | **Shepherd** | **134 ms** | **142 ms** | **10 KB** | **30 KB** | **20.5 MB** |
| caffe-cifar-10 200 MB | full copy | 5,971 ms | 3,446 ms | 645 MB | 1.9 GB | 230 MB |
| | docker commit | 692 ms | 761 ms | 30 KB | 90 KB | 38.3 MB |
| | **Shepherd** | **135 ms** | **140 ms** | **10 KB** | **30 KB** | **27.1 MB** |
| pytorch-model-recovery 5.8 GB | full copy | 53,462 ms | 25,943 ms | 8.3 GB | 24.9 GB | 910 MB |
| | docker commit | 725 ms | 828 ms | 30 KB | 90 KB | 30.2 MB |
| | **Shepherd** | **143 ms** | **147 ms** | **10 KB** | **30 KB** | **25.7 MB** |

- "forks take 134–143 ms regardless of image size (42 MB to 5.8 GB)" (§4); that is "around
  2–3 % of a typical Haiku 4.5 turn" against a measured per-turn mean of 5.50 s (§C.3).
- Fork cost is independent of image size because fork adds a copy-on-write layer; the
  mutation sweep (§C.2, Table 7) shows disk delta tracks bytes written 1:1 (8.4 KB at
  1 KB/step up to 800 MB at 100 MB/step) and fork/revert stay flat (331–386 ms on the
  Mac/Docker-Desktop sweep) with 12/12 revert-correctness passes.
- **KV-cache reuse** (§4, §C.6, Table 10): with Anthropic Claude Haiku 4.5 over 8
  Terminal-Bench 2.0 tasks, "cache-hit rate plateaus at ∼95 % from K=2 onwards, within 5 %
  of the byte-identical ceiling". The mean row of Table 10 is savings/hit: K=1 62/86,
  K=2 71/95, K=4 71/95, K=8 70/95, K=16 68/94. Mechanism: `cache_control:
  {"type": "ephemeral"}` on the last prefix message, provider TTL 5 min, 0.10× input rate
  for resolved-prefix tokens and 1.25× for the first branch's cache write; tasks whose
  prefix is below Haiku 4.5's 4,096-token minimum are excluded.
- **Observation is free for the observed worker** (§C.5): subscribing a supervisor adds
  "0 chars (0.0 %)" — worker context 21 messages / 1,449 chars with and without supervisor.
  Local effect-stream overhead 3.1 ms/event (5 %); on E2B 113 ms/event (87 %, network
  dominated); stream grows ~130 B/event.
- Depth scaling (§C.4): checkpoint stays in a 157–252 ms band through 50 stacked overlay
  layers on E2B; docker commit is flat but at a 451–558 ms baseline (~2.8× higher); the
  kernel bounds the overlay lower-directory chain at roughly 60 layers, so very deep
  trajectories need periodic compaction.
- Portability (§C.7): fork/revert medians — Docker local 72/70 ms (OverlayFS on tmpfs),
  E2B Firecracker 163/157 ms, Modal 935/79 ms (`snapshot_filesystem()`; gVisor blocks
  mount), Daytona ~150/140 ms, Prime Intellect 100/110 ms (`cp -a` fallback, O(n): 2.3 s
  on a 44 MB rootfs, 57 s on 6 GB — "usable for small repositories but unsuitable for
  large ones").

### 2.3 Use case 1 — runtime supervisor (multi-agent coordination)

- **Motivation**: CooperBench documents a "curse of coordination": parallel coding agents
  that can talk to each other succeed *less* often than a solo agent.
- **Method**: two Claude Haiku 4.5 workers in forked scopes, each on one complementary
  feature; a Claude Sonnet 4.6 / Opus 4.7 meta-agent subscribes to both effect streams and
  has three coordination tools: **inject** (append one user message, keep the session and
  its prompt cache intact), **handoff** (abort the session and start a fresh one, optionally
  re-rooting the follower on the leader's forked scope), **discard** (`scope.discard()`,
  which also rolls the worker's overlay back). Code names in the release are the older
  `steer` / `redirect` / `revert`.
- **Setup** (Appendix E): full structurally-conflicting CooperBench split, **479 pairs
  across 25 repositories** after dropping two Go repos; same pairs for solo/coop/supervised,
  paired comparisons; three E2B Linux sandboxes per pair (worker, worker, shared relay);
  workers run opencode against OpenRouter-routed Haiku 4.5; **3,300 s per-pair budget**
  (under E2B's 3,600 s sandbox cap), 3,000 s per worker; orchestrator polls each session
  every 10 s and treats it as "settled" when the latest assistant message is byte-identical
  for three polls; meta-agent is called **once per 5 s tick** with a batched snapshot of all
  agents (feature description truncated to 350 chars, cumulative event count,
  consecutive-error count, modified-file set, last action and its age, trailing **25**
  tool-call summaries, ~150 bytes per call → "the per-tick prompt stays under **3K tokens**
  even with 10 agents in flight").
- **Results** (§5.1, Figure 3): coop baseline **28.8 %** pair pass rate vs a solo ceiling of
  **57.2 %** (a 28.4-point gap); Sonnet supervisor **45.3 %**; Opus supervisor **54.7 %**,
  "closing 91 % of the curse-of-coordination gap". Wall-clock per pair: solo 28.4 min,
  coop 19.8 min, +Sonnet 21.2 min (1.4 min meta overhead), +Opus 24.2 min (4.3 min) — about
  75 %/85 % of solo time. Strategy coverage: Sonnet inject 26.4 %, handoff 18.7 %, discard
  7.9 %; Opus 39.2 %, 31.5 %, 4.6 % (coverage is per-strategy, so values do not sum to
  100 %; many pairs get no intervention).
- The authors explicitly frame this as a proof of existence, not a policy optimum, and the
  token-cost trade-off is discussed in Appendix A.1.

### 2.4 Use case 2 — Counterfactual Replay Optimization (CRO)

- **Problem**: when a workflow fails, the failure usually traces to a small set of faulty or
  missing calls; answering "would a localised change have fixed it?" by re-running the whole
  workflow reintroduces stochastic and environmental variance and costs a full rollout.
- **Algorithm 1** (verbatim structure): maintain a trace store `M` seeded with the baseline
  `W0` and a parent pool `C = {W0}`; for each iteration the proposer `P` reads `M` and
  returns a parent plus `k` edits, each paired with a **fix set** `T+` (examples the edit
  should repair) and a **guard set** `T−` (examples that must not regress); for each edit,
  fork the parent's trace *at the first event affected by the edit* and replay only the
  suffix for every `x ∈ T+ ∪ T−`; edits that improve on `T+ ∪ T−` are run on the dev split
  and admitted to `C`; return the highest dev-scoring member. "Two consequences follow.
  First, the comparison between `ci` and `p` on each example is held fixed in everything
  except the edit itself … Second, the cost drops from a full rollout to suffix-only."
- **Setup** (§5.2, §F.3, Table 15): executor **GPT-5.4-mini**; meta-optimizer **GPT-5.4**
  (GEPA and MetaHarness run in the Codex harness); datasets/splits: HoVer 150/300/300
  (FullCoverage on retrieved gold titles), MATH L5 100/50/50 (exact match), IFBench
  150/300/294 (per-constraint pass rate, best-of-8 normalised responses), LiveCodeBench
  100/100/100 (pass-all-tests, public ∪ private capped at 8), Terminal-Bench 2.0
  Stable25 25/25/25 (avg@5, MetaHarness protocol with the deliberate optimisation/reporting
  overlap); 20 candidates (10 on TB2).
- **Results** (Table 4; test mean ± std, wall-clock in minutes):

| method | HoVer | MATH | IFBench | LiveCodeBench | TB 2.0 |
|---|---|---|---|---|---|
| Baseline | 43.7 ± 0.0 | 60.7 ± 1.2 | 42.4 ± 1.8 | 30.7 ± 2.1 | 31.2 |
| GEPA | 43.7 ± 0.0 (67) | 74.0 ± 3.5 (20) | 50.1 ± 1.2 (50) | 48.7 ± 1.5 (73) | 31.2 (157) |
| MetaHarness | 77.8 ± 0.4 (235) | 79.3 ± 1.2 (101) | **52.3 ± 1.4** (126) | 40.0 ± 3.6 (217) | 31.2 (173) |
| **CRO** | **79.4 ± 0.2** (120) | **80.0 ± 2.0** (42) | 51.3 ± 1.1 (82) | **51.0 ± 1.7** (117) | **35.2** (73) |

  CRO is best on four of five datasets and simultaneously faster than MetaHarness there
  ("savings ranging 27–58 %"); on TB2 — the most execution-bound benchmark — GEPA and
  MetaHarness do not improve on the baseline while CRO gains 4 points at the least
  wall-clock. IFBench is the loss: MetaHarness +1.0 pt (within one standard deviation) but
  37 % slower.
- **Why it works, as the paper argues**: (i) counterfactual experiments hold the
  unaffected computation constant, so the signal is not contaminated by full-pipeline
  reruns; (ii) the Git-like trace is easier for the LLM to navigate than flat logs;
  (iii) savings come from suffix-only replay, KV-cache reuse of byte-identical prefixes,
  and **target-set gating before dev evaluation**. Measured computation reuse rises from
  ~1 % in the first cold proposer session to over 60 % later on LiveCodeBench (Figure 5);
  per-dataset profiles: HoVer 7 %→~70 % by session 3, IFBench 0 %→~50 % by session 5,
  TB2 saturates ~100 % within three sessions (25-task evaluation set).
- **Implementation detail worth reading** (§F.2): the proposer is a coding agent with file
  tools over a *scratchpad*, not a prompt with state in messages: constant system prompt +
  constant user message point at `brief.md`, which is host-regenerated each session, so the
  cacheable prefix never changes ("Any per-turn substitution into the user message would
  invalidate the prompt cache before the first tool call"). Live state (`workflow/`) is
  separated from immutable history (`history/run_NNN/`), `branch(from_ref)` resets live
  state without losing later work, and the host — never the proposer — writes indices,
  archives variants, runs evaluation and advances the frontier. Two host-side gates:
  a **reflection contract** (cite a prior run; Jaccard token similarity ≥ 0.85 against an
  archived mechanism forces a "differs by:" sentence; ≥ 12 enumerated mechanisms, at least
  one selected with prior < 0.20) and a **targeted-eval gate**
  (`targeted_min_score_lift = 0.0`, `targeted_max_score_drop = 0.02`,
  `targeted_improve_threshold = 0.67`, promotion when dev is within
  `promote_dev_epsilon = 0.05` of the promoted candidate).

### 2.5 Use case 3 — meta-agent-guided Tree-RL (credit assignment)

- **Problem**: RLVR on long-horizon agents gives one binary outcome reward per episode,
  distributed uniformly over all actions; tree-search RL recovers step-level advantages
  from outcome rewards via sibling rollouts, which is easy in stateless environments and
  needs exact, cheap state forking in stateful ones.
- **Algorithm 2** (structure): per training step, `G` root rollouts per prompt with outcome
  rewards; for each root, a meta-agent (`claude-opus-4-7`) picks a fork turn `t*` and a bash
  command; revert the environment to just before `t*`, fork `K` isolated sandboxes, sample
  `K` sibling continuations from the shared prefix, grade them; **two-level advantage** —
  prefix actions `j < t*` get the standard inter-root GRPO advantage across the `G` roots;
  suffix actions get an intra-tree advantage against the `(K+1)`-member fork group. No
  learned value function, no process reward model.
- **Setup** (§5.3, §F.6): base models Qwen3.5-35B-A3B and Nemotron-3-Super-120B-A12B,
  trained through tinker; Endless Terminals pool 2,492 tasks filtered to pass@8 < 1
  → **442** tasks (Qwen) / **530** (Nemotron); Terminal-Bench 2.0 held out as OOD,
  evaluated every 10 steps; Flat GRPO `G=8` vs Tree-GRPO `G=8`, `K=4` at matched generation
  compute. Training: Modal **8×H100**, SkyRL GRPO recipe, FSDP2, gradient checkpointing,
  torch.compile, 16 prompts × 8 samples = 128 rollouts/step, 8 turns, 1024 generated tokens
  per turn, 16,384 input cap, Adam lr 5e-7, 1,120 steps, KL off.
- **Results** (Table 5, held-out TB2 avg@5, 89 tasks, 5 seeds): Qwen3.5 base 26.1±4.21 →
  Flat GRPO 34.2±4.05 → **Tree-GRPO 39.4±3.87** (+5.2); Nemotron base 30.3±3.62 → Flat
  33.8±3.41 → **Tree-GRPO 37.2±3.19** (+3.4). Mechanism attributed to higher reward
  variance / a more informative intra-tree baseline, with more "variance" groups over
  training (Figure 17) and higher held-out Endless Terminals reward (Figure 18).
- The fork-turn choice is delegated to a stronger model with a strict JSON schema
  (`branch_turn`, `tool_call.name == "bash"`, command), clamped/soft-clamped, and
  deterministic-cached by trajectory hash; the paper's qualitative cases show it prefers
  the *earliest* turn at which a downstream wrong choice was made, and requiring an
  executable command forces specificity (§F.7).

### 2.6 Fourth use case — trajectory compression (Appendix D)

A meta-agent reads a completed passing trajectory and emits
`{fork_step, hint, rationale}`; the rerun forks the scope just before `fork_step`, restores
the message prefix, prepends the hint to the system prompt, and resumes. A baseline counts
as compressed only if the rerun also passes the verifier with **strictly fewer model
calls**. Rates and lengths (means restricted to the compressed set):

| substrate | worker | n | passing baselines | compression rate | baseline → rerun calls |
|---|---|---|---|---|---|
| TB2 | Sonnet 4.6 | 88 | 31 | **77 %** | 15.8 → 7.1 |
| TB2 | GPT-5.4 high | 88 | 40 | 68 % | 11.4 → 5.2 |
| SWE-Bench Verified | Sonnet 4.6 | 500 | 79 | 68 % | 21.4 → 8.9 |
| SWE-Bench Verified | GPT-5.4 high | 500 | 110 | **82 %** | 19.0 → 8.8 |

Largest single compression: `sphinx-doc/sphinx-8459` Sonnet 80 → 7 calls. Fork-step
distribution: roughly one third restart at `f=0`, one third in the first half, one third at
or beyond the midpoint; the prompt does not constrain it. A no-meta-agent best-of-5 control
is within 1–2 calls of the per-task baseline mean (on 7 TB2 tasks with ≥2 passing rollouts:
shortest-of-5 5.6, baseline mean 5.7) and never beats the hint rerun (4.4). The authors
leave open whether a compressed trajectory generalises as a reusable workflow.

### 2.7 What the authors say they have not shown (A.1, quoted)

- **Proof-of-existence framing**: "We do not claim optimality of the meta-agent policies,
  robustness across model families and benchmarks at scale, or that the headline numbers
  cannot be matched without Shepherd."
- **Supervision and proposer cost**: results assume a meta-agent strong enough to act
  usefully (Sonnet/Opus in §5.1, GPT-5.4 in §5.2); "for short tasks, the meta-agent's token
  cost can exceed the worker's"; dollar cost per arm is in F.4.
- **Counterfactual replay assumes weak coupling between edits and side effects**: "When an
  edit touches a component whose effects propagate widely (e.g. the system prompt of a tool
  used in every step), the suffix is the entire trajectory and the cache buys nothing." This
  is observed on the cold first proposer session of every dataset and amortises within two
  to three sessions.

---

## 3. Implementation-level details a principal engineer can reuse

### 3.1 Three layers, and which one is importable

1. **Public product surface** (`shepherd` meta package, v0.3.0/0.3.1): `@task` over typed
   functions, a workspace that runs a task and returns a **run**, a run's **trace** (ordered
   boundary crossings), **artifacts**, and a `Changeset`/retained output that nothing touches
   until accepted (`shepherd run select|apply|discard`). This is documented, tests-pinned,
   and deliberately narrow.
2. **Owner-path runtime** (`shepherd_runtime`): `Scope` with `emit`, `child`, `fork`,
   `merge`, `discard`, `checkpoint`, `restore`, `materialize`, `commit`, `resume`,
   `composite_reversibility`, plus providers, effect kinds, a cache store and combinators
   (`speculate`, `gate`, `retry`, `parallel`). This is the paper's model in code, but the
   docs call it "lower-level runtime and migration work"; replay is not a shipped API.
3. **Trace/carrier substrate** (`vcs-core`): a bare Git repository where each effect is a
   dual-tree commit — the workspace tree plus a `meta/` effect tree — with refs per scope,
   per operation and per archive, plus projections (scope registry, sibling groups,
   operation journal) for recovery.

For our purposes only layer 1's *ideas* matter; layers 2 and 3 are what we would be
importing if we adopted the substrate, and that is rejected (§5).

### 3.2 Trace / event model in code

- One effect → one commit. `Store._build_effect_commit` writes a commit whose message is
  `effect:<type> scope:<name>\n\nMeta-Effect: <json>`; the JSON carries `type`,
  `substrate`, `scope`, `timestamp` plus caller metadata; the tree is a **dual tree** with
  a `workspace/` half (content changes) and a `meta/` half (the effect metadata), so a
  trace entry is addressable and diffable as data, not a log line.
- Effect identity is a hierarchical dot-name (`filesystem`, `review.verdict`,
  `model.call`, `tool.<name>`), validated and registry-claimed at import
  (`shepherd_runtime/effects/effect_kind.py`), with `local.*` reserved for derived keys.
- The trace container splits **kernel records** (proof-bearing: `EffectCapture`,
  `ForkBranch`, `ForkSummary`, `HandlerSelection`, `ResumptionHandle`, continuation records)
  from **surface records** (projections tagged `control|run|branch|proposal|artifact` for
  human readers/OTel) — `shepherd_runtime/trace/{kernel,surface,types}.py`.
- Checkpoints are **stream truncation + replay**, not fork redirects:
  `_scope/_checkpoint.py` records stream position and binding count, and `restore()`
  truncates the stream, drops bindings added after it, and recomputes context state by
  replaying the remaining effects (with optional `keep_bindings`, `exclude_effect_types`,
  `strict`). Copy-on-write is a *scope* concept, not a *checkpoint* concept.
- Cache identity (`_cache_key.py`) is a five-part `ExecutionKey`:
  `task_key` (task name + docstring when strict + declared input/output/context type names +
  guidance), `inputs_hash` (typed JSON of inputs, with task classes serialised as their
  extracted source), `contexts_hash` (per-binding `state_hash` or content id),
  `provider_hash` (provider class + model). This is the composition CRO uses for
  suffix-only replay; it is the single most reusable *idea* in the repo even if we never
  build the cache.
- `cache.py` emits typed `cache_hit` / `cache_miss` / `cache_stored` effects, so cache
  behaviour is part of the trace rather than an invisible optimisation.

### 3.3 Fork / merge / discard / revert semantics, and our equivalents

| Shepherd | exact code semantics | our equivalent |
|---|---|---|
| `scope.fork()` | independent scope, no parent link, copies bindings + provider registry, independent effect stream; `speculate()` wraps fork/commit/abandon with a `SpeculativeResult` | `chain.py:_new_worktree` — a detached git worktree per step at the last accepted commit; `adverge/subsystems/isolation_engine.py` in coding (copy of a directory, reports created/modified/deleted, source untouched); `adverge/fork_and_flush/` runs and scores isolated forks |
| `scope.merge(child)` | child effects propagate into parent, state recomputed by the fold invariant; `assert_mergeable` requires fast-forward (parent must not have advanced past the fork point) | chain commits the step and advances `seq/<id>` only on accept; `keep`/`revert`/`abort` regression policies |
| `scope.discard()` | child effects lost, parent byte-identical, overlay unmounted; archives rather than deletes in vcs-core | rejected step's worktree removed, branch not advanced, decision recorded (`rejected_regression`); retention refs pin accepted steps |
| `scope.checkpoint(name)` / `restore` | truncate stream to position, drop later bindings, replay effects | not needed today: the chain's unit of rollback is the last accepted commit |
| `scope.materialize()` | effects escape containment to the real world (irreversible) | the chain runner commits; agents are forbidden from `git add/commit` and the substrate is enforced by the pinned contract, not a sandbox |
| `Scope.resume(project)` | reload persisted effects, re-bind contexts, continue stream | `mode_handoff.py` resume plan + bounded handoff block instead of a transcript |

The important semantic difference: Shepherd's fork is **atomic over agent + environment**;
ours is a **git commit boundary** over files only. Our chain docstring is explicit: "the
worktree is a commit boundary, not a filesystem or network sandbox". That is a known,
documented limitation, not a bug; adopting the substrate to fix it is rejected.

### 3.4 Conflict detection: what actually exists (and what the paper does)

- **Substrate level**: vcs-core does not ship a semantic conflict detector. It has
  `Store.merge` = fast-forward only; `assert_mergeable` refuses when the parent advanced
  past the fork point ("Discard it and create a fresh child from the current parent") or
  when refs diverged ("This may indicate external ref mutation"); authority merge
  (`AuthorityMergeResult`) decides *who may write which binding*. A `_sibling_groups.py`
  cohort record exists but its docstring says it "is not an active product admission
  surface, and it is not the public cohort/best-of-N API"; it survives as a recovery
  blocker (`BLOCKING_SIBLING_GROUP_STATUSES`).
- **Meta-agent level**: the paper's runtime supervisor does the conflict detection *in the
  meta-agent's prompt*, from neutral facts — the experiment code computes
  `{file: {agent: edit_count}}` for files touched by ≥2 agents, renders it with **no
  severity markers and no "conflict" framing**, and lets the model decide
  (`exp/live-intervention/harness/representations/v2.py`). The decision heuristics are
  prompt text, not code: default to none; "stuck in a loop" means 10+ identical tool calls
  (3–5 retries is normal); prefer steer over redirect (redirect wipes memory); prefer
  redirect over revert (revert wipes filesystem work); different agents editing the same
  file is *usually fine* because patches merge afterwards.
- **Conclusion for us**: there is no reusable conflict *algorithm* here. What is reusable
  is (a) the neutral-fact rendering norm and (b) the action cost ladder
  none ≪ steer ≪ redirect = revert, which is a *policy* we can reuse only if we ever run
  parallel workers. We do not (§4, M12).

### 3.5 Branch scoring and selection

- Shepherd: CRO ranks by dev score after a targeted fix/guard gate; Tree-RL gives
  per-suffix advantage from `(K+1)`-member groups; the paper's trace-diff idea is that
  branches can be compared by their captured effects.
- Ours already has the operation that matters: `adverge/runner/engine.py` `PhasePlan.select
  = "best_of"` for `swarm_verifier` (line 157): independent candidates, deterministic gate
  screen, verifier chooses **among survivors only**, deterministic fallback to the first
  survivor, an audited `selection` record with rejected candidates and reasons
  (line ~1705 onward). Coding ports the same mode (`adverge/modes/registry.py:24`).
  Nothing in Shepherd improves this for our workloads; its distinctive piece
  (effect-level trace diffing) presumes a substrate we do not have.

### 3.6 Replay semantics and fork-point selection (the reusable detail)

- Fork point is a **turn index**, not a byte offset: trajprune emits `fork_step ∈ [0,n_calls]`
  where `k` means "restart from the state right before step k's command, keeping memory of
  0..k−1"; `0` means restart with the hint; out-of-range values are clamped to
  `[0, n_calls−1]`, a missing `fork_step` is treated as `no_prune=true`.
- Selection rules the models were given (and which we can reuse as a prompt):
  pick the turn where a different choice would most plausibly change the outcome; if
  several are equally good, pick the **earliest** (covers more downstream variance); you
  cannot branch at the last turn (branching at k resamples k..T, so at least one turn must
  follow); if the trajectory shows symptom-then-cause, follow the causal chain rather than
  the symptom turn; and (teacher variant) emit the **exact executable action** you would
  take instead, which "forces the meta-agent past hand-wavy diagnoses".
- The implementation clamps generously and loudly: off-by-one high is clamped to the last
  valid turn (preserving "branch as late as possible"), significantly out of range is
  dropped with a fallback, and every pick is cached by hashed trajectory + reward.

### 3.7 The supervisor loop, as numbers (for any critic design)

- Snapshot every 5 s, one LLM call per tick for the whole pair (batched across agents to
  keep cost flat in agent count); per agent: 350-char feature, total events,
  consecutive errors, modified files, last action + age, trailing 25 tool calls at
  ~150 bytes each; budget < 3K tokens for 10 agents.
- Actions ordered by cost, with explicit "when to use" text and anti-intervention defaults.
- Coordinating tool APIs in code: `steer` (append a user message; KV cache preserved),
  `redirect` (abort session, new session, memory lost, files kept), `revert`
  (`Scope.discard()`, filesystem rolled back).
- Trigger gating exists only in experiment code (`triggers/v2.py`): invoke only on
  cross-agent file overlap, ≥3 consecutive errors, claimed-done, or a 10-tick safety net;
  it claims "60–80 % fewer supervisor invocations" — **UNKNOWN whether this was measured**;
  the README calls the harness WIP and the paper reports the fixed 5 s cadence.

### 3.8 Trajectory-compression schema (Appendix D.6)

System prompt is a strict "wasted work vs. not wasted" reviewer; output is exactly one JSON
object `{no_prune: bool, fork_step: int, hint: str ≤ ~1500 chars, rationale: str ≤ ~1000}`;
a parse failure is retried once with a "re-emit only JSON" message; a failed parse is
recorded as `no_prune=true`, never as a crash. Runner records propose/runtime cost per task
and counts a win only when the rerun passes **and** uses fewer model calls.

---

## 4. Reuse table with verdicts

Legend: **ADOPT** = take as-is (cheap, measurable, no new deps); **ADAPT** = take the
mechanism, re-implement against our surfaces; **ALREADY COVERED** = verified in our code,
do not build a second one; **REJECT** = do not build, with reason. Product keys:
R = `peerforge-adverge-research`, C = `peerforge-adverge-coding`,
S = `supervisor-prep`, J = `job-search`, E = `exam-prep/study-prep`.
"User-visible" is about new UI surface; everything here can stay advanced/observability.

| id | mechanism | Shepherd evidence | our state (verified) | verdict | applies to | expected benefit | cost | bloat risk | user-visible | metric that pins it |
|---|---|---|---|---|---|---|---|---|---|---|
| M1 | Execution as a first-class trace: typed events, one commit per action, addressable history | §3.1–3.4; `_build_effect_commit` dual-tree; `effect_kind.py` | per-step `record.json` (prompt/spec hashes, decisions, verification) + git commit per step + JSONL invocation ledger (`invocation.py:108`) + mode handoff | **ALREADY COVERED** at our granularity | all | — | — | building a typed event registry now would be new surface with no reader | no | (if revisited) reader breakage count |
| M2 | Intent/outcome split + intercept before materialisation (live supervisor) | §3.2, §5.1, App. E | no live session/event stream; agents are one-shot subprocesses; critics are post-hoc | **REJECT** the live loop; **ADAPT** only its decision policy via M9 | C, R | unproven; needs long-lived sessions we do not run | high (event stream + sandbox) | high | would imply a supervisor panel | interventions per 100 accepted artifacts |
| M3 | Atomic copy-on-write fork of agent **and** environment | §3.3; Table 3 (134–143 ms, 10 KB, image-independent) | git worktree per step (`chain.py:1351`); directory-copy isolation in coding (`isolation_engine.py:1`); `fork_and_flush` runner/selector | **ALREADY COVERED** for our unit of work; **REJECT** the substrate | C, R | none measurable — our fork is `git worktree`-cheap | substrate = pygit2 + vcs-core + privileged overlay | high | no | no metric we would adopt; fork cost is git worktree cost |
| M4 | Revert to any past state / checkpoint-restore | §3.4; `_checkpoint.py` truncate+replay | regression policy `revert` / `keep` / `abort` and branch-not-advanced (`chain.py:2496`); arbitrary-past checkout absent | **ALREADY COVERED** for rollback; **ADAPT** (optional, opt-in) if we ever need "branch a chain from an older accepted step" — retention refs already exist (`chain.py:2350`) | R,S,J,E | lets a retry start from an old accepted state without replaying the prefix | low (launch `from_ref`) | low | no | retries that avoid replaying accepted steps |
| M5 | **Fork-point selection for retry/replay** (earliest outcome-flipping turn; executable replacement; clamp/validate) | §D, §D.5–D.6, §F.7 (`branch_turn ∈ [1,T−2]`, soft clamp, one command) | no replay/retry divergence point: retries restart (`rsi.py` trials; batch retries whole items) | **ADAPT** | R,S,J,E (chain), C (agent loop) | fewer model calls per successful retry; less wasted context | low: prompt + JSON schema + validator + record field | low (advanced record field) | no | calls per accepted retry; retry success rate |
| M6 | Suffix-only counterfactual replay via typed cache keys | §5.2, §F.2.4, §F.2.5; `_cache_key.py` `ExecutionKey`; reuse 1 %→62 % | no task-DAG executor, no result cache; one model call per pipeline step; prompt hashes exist (`prompt_sha256`, `spec_sha256`) | **REJECT** to build (requires re-expressing products as `@agent` task graphs = bloat); keep the *key composition* as a design note only | — | would cut evaluation cost in an optimization loop we do not run | high | high | no | n/a |
| M7 | **Targeted fix/guard gate before full evaluation** (improve/protect/invariant; 0.0 / 0.02 / 0.67; promotion ε 0.05) | §F.2.5, Algorithm 1 | `RSIRunner` accepts on `DEFAULT_ACCEPT_AT = 0.02` relative improvement (`rsi.py:30`); `BatchRunner` retries then quarantines; no per-edit target sets | **ADAPT** to RSI/batch (host-side gate) | R,C,S,J,E | fewer full evaluations per retained improvement; explicit regression protection | low (declared sets + verdict fn) | medium: adds a required field to trials → default "whole set" | no | full evals per retained improvement; guard regressions |
| M8 | **Reflection contract on proposals** (cite prior run; Jaccard 0.85 + "differs by:"; ≥12 mechanisms, one prior < 0.20) | §F.2.5 | RSI has bounded lesson summaries and per-trial handoffs; no anti-duplicate validator | **ADAPT** | R,C,S,J,E | fewer redundant trials; auditable "why this is different" | low | low | no | near-duplicate trial share; distinct mechanisms per N trials |
| M9 | **Trigger-gated critic call with neutral fact snapshot** (overlap/error-streak/claimed-done/10-tick net; facts not adjudications; per-item byte budget) | App. E; `triggers/v2.py`, `representations/v2.py`; §C.5 (0 context added) | batch/system call their critics every round; `context_plan` already bounds/redacts/fits any prompt (`context_plan.py:399`) | **ADAPT** (trigger only; budgeting is covered) | R,C,S,J,E | critic tokens per accepted artifact down; no loss of gating | low | low | no | critic calls per run; tokens per accepted lift |
| M10 | **Prompt-prefix stability for provider prefix cache** (mutable state never in the cacheable head; record cache reads) | §4, §C.6 (95 % hit; 0.10× read, 1.25× write; 4,096-token floor); §F.2.2 | our prompt already = `system + task + handoff block` (`handoff.py:688`), so the head is stable; no `cache_control`, no cache-read metric | **ADOPT** (ordering invariant + metric; do not bake in provider pricing) | all | lower billed input cost for multi-step/retry paths; 10× read discount is the provider's number, ours is **UNKNOWN** | very low | none | no | cache-read tokens / total input tokens; billed input cost per chain |
| M11 | Neutral fact snapshot with no severity markers; per-item byte caps | App. E; §E prompt; `representations/v2.py` | `context_plan` bounds/redacts/fits; handoff caps (`CAP_BYTES = 8192`); judge independence is AMS-I5 | **ALREADY COVERED** (budget) / **ADOPT** the *norm* ("facts, not verdicts") into AMS-I6 prompt assets | all | better critic accuracy, unmeasured | none | none | no | critic false-positive rate |
| M12 | Cross-agent file-overlap conflict detection | App. E; experiment code | no parallel coding agents in any product; chain is sequential | **REJECT** (unused surface) — revisit only if parallel workers are ever introduced | C | none today | — | would add a dead renderer | no | — |
| M13 | Post-hoc trajectory compression with hindsight hint | App. D (68–82 % of passing baselines shorten; 15.8→7.1 etc.) | pipelines emit one artifact per step; `context_plan` already compresses carried context; there is no multi-turn tool trajectory to prune | **EVALUATED-NOT-ADOPTED** | C (only if its agent loop grows multi-turn logs) | unknown for us | medium | medium | no | calls saved on rerun (same definition as paper) |
| M14 | Tree-GRPO / fork-point credit assignment during rollouts | §5.3, Algorithm 2, §F.6 | no training substrate; plan explicitly rejects GPU training | **REJECT** | — | — | needs 8×H100 + SLIME/tinker | n/a | no | n/a |
| M15 | Reversibility tiers (reversible / compensable / irreversible) + compensation handlers | §3.2, App. A.2 | git makes files reversible; network/shell side effects are not modelled and no materialisation layer exists | **REJECT** for now (classification without enforcement is documentation debt) | C | — | low to write, high to enforce | medium | no | n/a |
| M16 | Branch scoring / candidate selection (gate → verifier among survivors → deterministic fallback, audited) | §5.2 (dev score), §5.3 (advantage) | `engine.py` `swarm_verifier` (`select="best_of"`, line 157; block ~1705); coding ports it | **ALREADY COVERED** — do not duplicate | R,C | — | — | — | no | — |
| M17 | Cost accounting of fan-out vs single replay (5×B vs R calls) | §D.4 | invocation ledgers + budget/cost aggregation already record per-invocation cost | **ALREADY COVERED** | all | — | — | — | no | — |
| M18 | Non-perturbing observation invariant (observer adds 0 tokens to observed context) | §C.5 Table 9 (0 chars, 21 msgs identical) | ours is post-hoc, so trivially true; the phased runner's judge is AMS-I5 | **ALREADY COVERED** by AMS-I5's judge-independence test — fold this assertion into it, do not add a second test | R | — | — | — | no | judge prompt hash equals task+artifact-only hash |

### 4.1 The five I would take, ranked

1. **M5 fork-point selection for retry/replay** — highest ratio of value to cost, and it is
   the only Shepherd mechanism that is simultaneously (a) measured in the paper
   (compression 68–82 %; 15.8→7.1 and 80→7 calls), (b) implementable as a prompt + schema
   + validator, and (c) useful in *every* repo that retries. Apply as an optional
   `divergence` block on a retry: `{fork_step, replacement_action, rationale}`; validate and
   clamp (never branch at the last step); record calls saved. Pairs naturally with AMS-I1's
   "retry back to explore" — the fork point decides *what to reuse*, the archive decides
   *what to re-try*.
2. **M7 targeted fix/guard gate** — directly attacks the AMS premise (winner's curse,
   unmeasured accepts) and costs little: an `RSIRunner` trial already carries a
   description and an artifact; adding declared `improve/protect/invariant` items and a
   three-threshold verdict before the full evaluation is host-side code. Distinguish from
   AMS-I3 (which re-measures an accepted trial): M7 gates *before* evaluation, I3 audits
   *after* acceptance; they compose, they are not duplicates.
3. **M9 trigger-gated critic call** — the cheapest way to buy back critic token cost in
   batch/system runs without changing any result: call the critic when a candidate artifact
   changed, a gate tripped, or a periodic safety net fires; otherwise record "skipped by
   trigger". Start as advisory telemetry (record how many calls the trigger would have
   saved) before it is allowed to skip a gate.
4. **M10 prompt-prefix cache hygiene** — our chain prompt already has the right shape
   (`system + task`, then per-step block), so this is mostly *recording*: count cache-read
   tokens where the provider reports them and pin the ordering in a test so a future
   refactor cannot put per-step values into the head. Do not encode provider prices; the
   0.10×/1.25× numbers are Anthropic-specific and **UNKNOWN** for our mix.
5. **M8 reflection contract** — a small validator that makes optimization runs auditable and
   less redundant; it also gives the operator a readable "why this trial differs" without a
   new UI (it lands in the trial record).

### 4.2 Already covered — do not duplicate (with anchors)

- prompt bound / redact / fit: `adverge/runner/context_plan.py:58` (`SCHEMA_VERSION`),
  `:82` (`WINDOW_RESERVE_DIVISOR`), `:290` (`compose`), `:399` (`fit`); triggers list in the
  module docstring.
- worktree-per-step sequential chain + tamper replay + decision vocabulary:
  `adverge/runner/chain.py:97` (`DECISIONS`), `:1351` (`_new_worktree`), `:2496`
  (`_decide`), `:2962` (`_write_step_records`), `:2350` (`_set_retention_ref`).
- invocation ledger / 70-85-92 thresholds / bounded redacted handoff:
  `adverge/runner/invocation.py:48-50`, `:257` (`handoff`), `:298` (`complete`);
  `adverge/runner/handoff.py:36` (`CAP_BYTES`), `:688` (`build_prompt`).
- orchestration runners: `adverge/orchestration/batch.py:1` (per-item scope, retry then
  quarantine, partial success), `adverge/orchestration/rsi.py:143` (`RSIRunner`),
  `supervisor-prep|job-search|exam-prep/study-prep/adverge/orchestration/system.py:1`
  (fixed five roles).
- mode registry / capability gating: `adverge/modes/registry.py:24` (research ports 6
  including `swarm_verifier`; coding:24 ports 10 including `swarm_system`/`swarm_verifier`;
  S/J/E port the review family).
- best-of candidate selection: `adverge/runner/engine.py:128`/`:157` (`select="best_of"`)
  and the screen→verifier→fallback block starting ~`:1705`; coding's
  `modes/registry.py:24`.
- isolation/fork-and-select components in coding: `adverge/subsystems/isolation_engine.py:1`,
  `adverge/fork_and_flush/runner.py:1`, `adverge/fork_and_flush/selector.py:1`
  (score-sorted selection with an audited reason).

### 4.3 Rejected or not applicable — one-line reasons

- M2 live supervisor loop: no long-lived agent session/event stream; sandboxed privileged
  containers are a new runtime.
- M3/M4/M6 substrate, trace store, task-DAG cache: pygit2 + vcs-core + task-graph rewrite;
  the plan forbids a new runtime dependency and the products do not have the workload.
- M12 conflict detector: no parallel coding agents.
- M13 hint compression: no multi-turn worker trajectory to compress.
- M14 Tree-RL: no training substrate; the plan rejects GPU training.
- M15 reversibility tiers: nothing to enforce.
- M18 as a *new* test: fold into AMS-I5.

---

## 5. What we should NOT copy

1. **Tree-GRPO / fork-point credit assignment as training.** Requires 8×H100, Modal,
   SkyRL/SLIME/tinker, an RL policy checkpoint, and a rollout data pipeline. The plan's
   §5 already rejects GPU training; nothing in our products produces training data.
   (The *idea* of picking a divergence turn survives as M5, without training.)
2. **The Shepherd substrate itself.** `shepherd-ai` is a workspace of ~15 internal packages
   (including `vcs-core` and `commons-vcs`, and `pygit2` transitively); the fork primitive
   assumes OverlayFS on a privileged container, per-backend checkpoint APIs
   (Docker/E2B/Modal/Daytona/Prime), OS-specific grant enforcement, Python ≥ 3.11, and the
   associated container/sandbox startup cost. Our packages are dependency-disciplined debs;
   adding this is a new runtime, not a feature.
3. **A live supervision surface.** SSE polling, session abort/redirect, per-tick meta-agent
   calls, and an intervention dashboard are a new user-visible product with its own failure
   modes (the experiment README itself calls it WIP). Anti-bloat rule §4.3 of the plan.
4. **A typed task-graph executor and suffix cache.** CRO's efficiency comes from
   re-expressing a workflow as `@agent` classes with content-addressed keys. Our pipelines
   are not task graphs; rewriting them to get cache keys is the largest possible change for
   the smallest measured need.
5. **Container/overlay environment coupling.** It makes fork cheap but pins the product to
   privileged containers and five managed sandbox vendors; the paper's own portability table
   shows the mechanism degrades to O(n) copies on one backend.
6. **Lean-mechanized semantics / proof envelopes.** Appendix B is a proof-of-concept
   envelope over a small effect calculus; the paper explicitly says the production runtime
   is not verified. No bearing on our correctness story (we rely on tests and deterministic
   gates).
7. **Provider-specific cache economics.** The 0.10× read / 1.25× write / 4,096-token floor
   numbers are Anthropic Haiku 4.5 on one date; our provider mix differs. Keep the
   *ordering rule*, not the numbers.
8. **The paper's headline percentages as transferable expectations.** 28.8→54.7,
   12.8 % / 58 %, 5.2 points are one benchmark × one policy × one model family, presented
   by the authors as proof of existence (A.1). Quoting them as forecasts would be a
   hallucination of applicability.

---

## 6. Explicit limits

1. **Paper version.** All numbers are from v3 (24 Jun 2026). v1/v2 were not fetched or
   diffed, so I make no claim about what changed between versions.
2. **Table 1 glyphs.** The four SVG glyphs are not recoverable as text; per-cell
   agent-only/environment-only values are not asserted (§1).
3. **One internal ratio inconsistency** in the paper's own text (192× vs ≈374× in Table 3);
   I use the table. This does not change any conclusion.
4. **The public experiment repo is WIP, not the paper's frozen run.** Specific divergences
   I saw: the trajprune pre-pilot restarts from step 0 (mid-trajectory fork "planned"),
   and its runner is fixture-based rather than TB2/SWE-bench; live-intervention's README
   describes a 100-pair subset and older conditions. Where code and paper disagree, the
   paper defines the protocol; I label any code-only claim as such.
5. **The repository's shipped API is narrower than the paper.** `fork`/`replay` live in the
   owner-path runtime (`shepherd_runtime.scope`) and the docs call replay "not yet a
   shipped API"; the vcs-core trace store is internal. A plan written against the paper's
   API would not import.
6. **No independent measurement.** Every "expected benefit" in §4 is a hypothesis with a
   named metric, not a measured effect in our repos. The plan's rule "no adoption without a
   measurement" is respected: none of §4.1 is adopted by this document.
7. **Not read** (so not claimed): the other ~1,900 repo files including all test suites;
   `shepherd2/`; provider adapters; `commons-vcs`; the paper's Lean artifact; the optional
   `agent-sciences.org/resources#shepherd-case` page.
8. **Cost/benefit figures for us are unquantified.** Our per-token prices, cache behaviour,
   and retry frequency are not in this document; measuring them is the precondition for
   adopting M7/M9/M10.
9. **CRO's economics depend on the executor being cheap and the workflow being a DAG.**
   Our executor costs will differ; the 27–58 % wall-clock savings do not transfer.
10. **Licences**: paper is CC BY-NC-ND 4.0 (no derivative redistribution);
    the code is MIT. Nothing here copies code, but a future port of e.g. the proposer prompt
    text should be re-written, not pasted, from the paper (the paper's prompt text is
    inside the CC-licensed PDF, not the MIT repo — the experiment repo may be a different
    licence and was **not** licence-checked; treat prompts as read-only evidence).

---

## 7. Questions handed to AMS-R4 / AMS-I

1. For M5: which retry path in each repo actually re-runs work (chain step retry, batch
   item retry, RSI trial) and what does one retry cost today? A divergence point pays only
   where a retry re-executes a prefix.
2. For M7: does any repo's acceptance decision have a place to carry declared
   improve/protect/invariant items, or would that require a new trial field? (Likely a new
   optional field in `Trial`/batch item — cheap, but it must default to the whole set.)
3. For M9: which critics are LLM calls per round today, and how many rounds per run? If
   critics are already rare, this mechanism is not worth it.
4. For M10: does any configured provider report cache-read tokens, and does the chain issue
   one request or several per step? If one request per step, prefix caching across steps
   only helps step 1.
5. For M8: is `swarm_rsi` the only proposer, or does `swarm_batch` also propose? The
   validator belongs where proposals are generated.
6. Does the audit find a genuine measured weakness that M5/M7/M9/M10/M8 fixes? If not, all
   five are `EVALUATED-NOT-ADOPTED` and this document is still the answer.
