# NeurIPS 2026 workshop "Managing Agents that Manage Agents" — corpus extraction and product mapping

**Deliverable:** `docs/research/ams/2026-12-04-meta-agents-workshop-extracts.md`  
**Prepared:** 2026-12-04  
**Scope:** the full accepted-paper corpus of the NeurIPS 2026 workshop *Managing Agents that Manage Agents: Workshop on Responsible Use of Meta-Agents that Build, Optimize, and Supervise Other Agents*, mapped to five products: `peerforge-adverge-research`, `peerforge-adverge-coding`, `supervisor-prep`, `job-search`, `exam-prep/study-prep`.  
**Stance:** anti-FOMO, anti-bloat. A mechanism is only listed if it is small, composable and invisible (telemetry, gates, prompt design) or if it *replaces* something. No new UI buttons and no new modes were adopted anywhere in this document.

**Evidence discipline.** Every paper row below comes from the abstract retrieved from `neurips.cc`; the one-line claim is a paraphrase, never an invented result. Every quoted sentence in §4 was machine-checked to be an exact substring of the stored abstract (23/23 pass). The mechanism sections of three papers were additionally read in the full arXiv text (§1.4); they are marked †. Nothing in this document was taken from OpenReview, which was inaccessible (§1.5).

---

## 1. Corpus and access method

### 1.1 Retrieval

```
curl -sL https://meta-agents-workshop.github.io/            # 53,247 bytes of HTML
# parse with python3 + BeautifulSoup (bs4 4.14.3); no eyeballing
```

The workshop page is a single long HTML document. It contains **107 unique** `<a href="https://neurips.cc/virtual/2026/<id>">` links: 3 in Oral Session 1, 3 in Oral Session 2, 50 in Poster Session 1 and 51 in Poster Session 2.

Those 107 links are **101 unique papers**. The difference is exactly this: each of the 6 oral papers also has a second '*poster*' event id (`181886`–`181891`) whose abstract text is the placeholder sentence *"Poster presentation for the morning/afternoon oral paper. See the linked oral presentation for paper and author details."* Those six ids are not papers and are excluded; the real paper is the oral id (`169885`, `169828`, `169871`, `169834`, `169873`, `169811`).

| Layer | Count |
|---|---|
| `neurips.cc/virtual/2026` links on the workshop page | 107 |
| Placeholder oral-poster events (no paper) | 6 |
| **Unique accepted papers** | **101** |
| — presented as oral (also have a poster event) | 6 |
| — poster only | 95 |
| Papers with a virtual page carrying title, authors and abstract | 101 / 101 |

### 1.2 Per-paper fetch and parse

All 107 virtual pages were fetched (`curl`, 5-way parallelism, 0.3 s spacing, ≈9.5 MB total) and parsed for: `h1.event-title` (title), `.event-organizers` (authors, split on `⋅`), `.abstract-text-inner` (abstract), and every action button whose href is OpenReview / arXiv / GitHub / a project site.

| Field | Coverage | Range |
|---|---|---|
| Title | 101 / 101 | — |
| Authors | 101 / 101 | 1–26 authors, median 4, 516 authors total |
| Abstract | 101 / 101 | 484 – 2,772 chars, median 1,450 |
| At least one external link | 101 / 101 | 100 × OpenReview forum, 1 × project site, 3 × GitHub |

All 101 abstracts were retrievable, so **no row in §2 carries an "abstract not retrievable" placeholder** — that fallback was not needed.

Link types: 100 papers point only at `openreview.net/forum?id=…` (the submission page, not a PDF); `169834` has a project site (`eau-meta-agent.github.io`); `169828` adds `github.com/jaz-lang/jaz` and `jaz-evals`; `169831` names `github.com/liujonathan24/NetHack-hub` in its abstract.

### 1.3 Title discrepancies (recorded, not silently fixed)

Nine papers have a different title on the workshop page than on the NeurIPS virtual page. The virtual page is treated as authoritative (camera-ready); the workshop-page wording is recorded here so a reader can reconcile them:

| id | NeurIPS virtual page title (used) | Workshop page title |
|---|---|---|
| 169831 | NetHack+: A Configurable Environment for Long-Horizon Agent Research | Benchmarking Long-Horizon Agents with Checkpointed Exploration in NetHack |
| 169848 | GEPA-Curator: Curated Learning for Self Improving Agents | Curated Learning for Self Improving Agents |
| 169807 | OpenMLE: Training LLMs for Evolutionary Search in Machine Learning Engineering | OpenMLE: Training Evolutionary MLE Agents toward Recursive Self-Improvement |
| 169866 | Evaluating Value Preferences of Agents through Two-Player Games | Stress-Testing Behavioral Alignment Across Stakes and Action Representations in Games Between AI Assistants |
| 169830 | Memory as Program: Should Agents Run Their Experience Instead of Rereading It? | Agentic Memory Engineering: Learning Programmatic Memory for Web Agents |
| 169884 | Credit Where Credit Is Due: Contrastive Attribution Topology Search for Multi-Agent Systems | From Supergraphs to Small Teams: Contrastive Attribution for Multi-Agent Topology Search |
| 169806 | Justified Autonomy: Decision-Level Warrants for Meta-Agent Harnesses over Signed-Authority Knowledge Property Graphs | Justified Autonomy: Decision-Level Warrants for Meta-Agent Harnesses over Authority-Signed Knowledge Property Graphs |
| 169898 | Meta-Delta: Evolving Knowledge through Global Review for LLM-Driven Optimization | Meta-Delta: Evolving Knowledge through Global Revision for LLM-Driven Optimization |
| 169889 | Composing Prompt Evolution with Policy Gradients in Compound AI Systems: Wording and Interface Effects | When Does Reflection Beat Reinforcement? Composing Prompt Evolution with Policy Gradients in Compound Agent Systems |

### 1.4 Full text: what was actually read

The workshop has **no arXiv links on the virtual pages**. Full text was pursued two ways:

1. **OpenReview PDFs** — not accessible (§1.5).
2. **arXiv title lookup** — 33 titles were queried (30 priority titles plus 3 probed first), inside the ~30-search budget. The Semantic Scholar title-match API was tried first and rate-limited (HTTP 429 after 3 successes, then every call); the arXiv API (`export.arxiv.org/api/query?search_query=ti:"..."`) was used instead. **14 of 33** queried titles matched an exact-title preprint (similarity ≥ 0.82); the other 19 are workshop-only as far as this search could tell. No web_search was spent on this: the arXiv API did the same job without burning the search budget.

| id | arXiv id | Full text retrieved | Mechanism sections read |
|---|---|---|---|
| 169885 | 2609.10824 | yes | no |
| 169828 | 2609.26891 | yes | no |
| 169871 | 2608.16207 | yes | no |
| 169827 | 2605.22166 | yes | no |
| 169879 | 2609.00829 | yes | **yes** † |
| 169880 | 2610.31436 | yes | **yes** † |
| 169848 | 2610.37651 | yes | **yes** † |
| 169860 | 2611.05108 | yes | no |
| 169859 | 2609.15309 | no — HTML unavailable | no |
| 169892 | 2606.00953 | not fetched | no |
| 169815 | 2610.08651 | not fetched | no |
| 169851 | 2607.28617 | not fetched | no |
| 169817 | 2608.24794 | not fetched | no |
| 169867 | 2509.03581 | not fetched | no |

So: **98 of 101 papers are abstract-only**; full text was retrieved for 8 of the 14 papers that have an arXiv id (169859 had no HTML), and the mechanism/gate sections of 3 were actually read. This is stated per row in §2 († marks the three) and again in §6.

### 1.5 Access failures (honest record)

- **OpenReview PDF: HTTP 403.** One attempt only, as instructed: `curl -sL https://openreview.net/pdf?id=74uAsmZBfY` returned `http=403 size=12,692 type=text/html` (the Cloudflare interstitial). No submission PDF was read. All 100 OpenReview links are therefore metadata-only.
- **Semantic Scholar:** 3 exact matches returned, then `429 Too Many Requests` for every subsequent call; abandoned rather than retried.
- **arXiv API:** works but slow; several priority titles returned no match at all, which is a *lookup* failure, not evidence that the paper is unpublished.

---

## 2. All 101 papers

Legend — **theme** is one primary tag (§3); **session** is where the workshop page lists it; **claim** is a paraphrase of the abstract's main result, not a quote.

| # | id | Title | Theme | Session | One-line claim (from abstract) |
|---|---|---|---|---|---|
| 1 | [169796](https://neurips.cc/virtual/2026/169796) | Routing Messages by What Teammates Know for Embodied Multi-Agent Cooperation | COMMS | Poster 2 | CREAC maintains a meta-belief over which teammate knows what, routing messages only to agents that can act on them and querying the likely knowers when uncertain, cutting token cost up to 65%. |
| 2 | [169808](https://neurips.cc/virtual/2026/169808) | Selective and Hybrid-State Communication for Latent Multi-Agent Systems | COMMS | Poster 1 | SelectKV communicates only boundary-relevant KV states (9.7-9.9% fewer positions, accuracy held) and HyLaMAS adds recurrent states for hybrid attention models, cutting decoded tokens 53-80%. |
| 3 | [169893](https://neurips.cc/virtual/2026/169893) | A communication protocol for self-programmed agents | COMMS | Poster 1 | A Spell communication protocol makes agent messaging ordinary composable program logic and guarantees deadlock avoidance; frontier models learn it in-context, weaker models score under 50%. |
| 4 | [169814](https://neurips.cc/virtual/2026/169814) | Route, Don’t Overload: Large Tool Spaces Are a Cost Problem, and the Payoff of Subagents Depends on the Model | DELEG | Poster 1 | Large tool spaces mainly cost tokens (~4x) and per-turn retrieval/caching removes most of it; splitting tools across subagents beats one dynamic agent (.67 vs .28) only because of decomposition with per-subtask retrieval. |
| 5 | [169850](https://neurips.cc/virtual/2026/169850) | The Second Agent: Controlled Experiments on Recursive Delegation in Coding Agents | DELEG | Poster 2 | Recursive delegation used ~6x tokens at 7 nodes and 12x at 15 with no resolved verified-correctness gain; 90.3% of refused sibling patches had genuine line-level conflicts, and a single-writer findings design gave no resolved gain. |
| 6 | [169797](https://neurips.cc/virtual/2026/169797) | Open Problems in LLM Self-Prediction | EVAL | Poster 2 | LLMs are poorly calibrated and overconfident about their own long-horizon performance; stronger models meet their inflated expectations, so self-forecast accuracy alone looks like improvement. |
| 7 | [169805](https://neurips.cc/virtual/2026/169805) | FrontierSmith: Synthesizing Open-Ended Coding Problems at Scale | EVAL | Poster 1 | FrontierSmith evolves open-ended coding problems from closed-ended ones and keeps candidates by idea-divergence; training on them yields +8.82 FrontierCS and +306 Elo on ALE-bench for Qwen3.5-9B. |
| 8 | [169811](https://neurips.cc/virtual/2026/169811) | Search Pathology Diagnosis for Automated Discovery | EVAL | Oral 2 | A provenance hypergraph over search traces supports detectors for redundant rediscovery (exploration failure) and poorly grounded next steps (exploitation failure), with five meta-evaluation datasets. |
| 9 | [169831](https://neurips.cc/virtual/2026/169831) | NetHack+: A Configurable Environment for Long-Horizon Agent Research | EVAL | Poster 1 | NetHack+ is a configurable long-horizon engine (35 knobs, 13x throughput, checkpoint save/restore) plus an orchestrator that selects saved checkpoints, reaching 11.4% BAL_min. |
| 10 | [169844](https://neurips.cc/virtual/2026/169844) | A Self-Improving Rubric-Generation Agent for Machine Learning Paper Reproduction | EVAL | Poster 2 | A rubric-generation agent improves its own policy behind a validation gate (calibration, coverage, matched-leaf agreement) frozen before held-out papers; MAE 0.1276→0.0943, Spearman 0.8269→0.8950. |
| 11 | [169859](https://neurips.cc/virtual/2026/169859) | When Agents Slow Down: Understanding LLM Agents’ Test-Time Strategies via Elo-per-token Analysis | EVAL | Poster 1 | Elo-per-token shows agents initially convert compute into Elo faster than independent sampling but marginal gains fall below it; splitting the budget across parallel sessions gains +264/+355 Elo. |
| 12 | [169861](https://neurips.cc/virtual/2026/169861) | Are Your Agents Ready to Evolve? Assessing Evolution-Readiness in Agents Through Paired Safety and Utility Scoring | EVAL | Poster 1 | EvoAudit uses paired cold/evolved conditions to isolate what agent evolution changes: evolution does not make agents better overall and a single injected memory affects safety far more than self-written memories. |
| 13 | [169866](https://neurips.cc/virtual/2026/169866) | Evaluating Value Preferences of Agents through Two-Player Games | EVAL | Poster 1 | Across 118,500 decisions, elicitation format moves measured value preferences more than the ten models differ from each other; evaluations must report the elicitation format and scoring rule. |
| 14 | [169872](https://neurips.cc/virtual/2026/169872) | PostTrainBench$^{0}$: Can LLM Agents Automate LLM Post-Training Without Gradients? | EVAL | Poster 1 | PostTrainBench0 asks whether agents can automate gradient-free post-training: agents revise perturbation rules but none beats a tuned evolution-strategy baseline. |
| 15 | [169881](https://neurips.cc/virtual/2026/169881) | SAEScientist-Bench: Can AI Agents Conduct Autonomous SAE Interpretability Research? | EVAL | Poster 2 | SAEScientist-Bench tests autonomous SAE interpretability research: agents find selective features (92.9 vs 98.9 reference) but fail to find features that steer generation (31.5 vs 57.8). |
| 16 | [169882](https://neurips.cc/virtual/2026/169882) | Do LLMs Have Research Taste? An Analysis Using BoLeBench | EVAL | Poster 2 | BoLeBench grades research taste with hindsight: on AI4AI pairs a simple pick-the-bolder heuristic beats every full-description judge, and no judge beats chance where the bolder attempt loses. |
| 17 | [169798](https://neurips.cc/virtual/2026/169798) | Zero: A Meta-Agent for Mathematical Research | HARNESS | Poster 2 | Zero frames resource selection for open research problems as the capability-estimation problem and revises an execution workflow from published research plus its own failed attempts, with human-inspectable steering. |
| 18 | [169800](https://neurips.cc/virtual/2026/169800) | agentvitals: Section-Level Interpretability Under Harness Evolution | HARNESS | Poster 1 | agentvitals measures section-level reads of a harness's own annotated context (where, how concentrated, vs confident/uncertain decoding); a proposer querying it reaches the same early verdicts in minutes without task runs. |
| 19 | [169802](https://neurips.cc/virtual/2026/169802) | Prime Agent: A Self-Improving RLM Harness | HARNESS | Poster 1 | Prime Agent is a persistent-IPython RLM harness with continual harness state, recursive subagents and an agents view; raises ARC-AGI-3 RHAE Best@1 from 30% to 95.5%. |
| 20 | [169827](https://neurips.cc/virtual/2026/169827) | Adapting the Interface, Not the Model: Runtime Harness Adaptation for Deterministic LLM Agents | HARNESS | Poster 1 | Life-Harness converts recurring interaction failures into reusable runtime interventions (contracts, skills, action realisation, trajectory regulation) without touching weights: +14.6pp average over 116/126 model-environment settings. |
| 21 | [169828](https://neurips.cc/virtual/2026/169828) | Harness as a Language: A Minimalist Agent Framework With Maximal Expressivity | HARNESS | Oral 1 | JAZ reduces the harness to one primitive (invoke) where all agent state is code variables; recursive invoke beats Letta/MemGPT on recall-heavy StuLife and matches ACE on AppWorld at a fraction of the cost. |
| 22 | [169833](https://neurips.cc/virtual/2026/169833) | VideoHarness-RSI: Recursive Harness Self-Improvement for Long-Video Understanding with Frozen Vision-Language Models | HARNESS | Poster 1 | VideoHarness-RSI recursively searches executable context constructors around a frozen VLM, improving long-video understanding and transferring to new benchmarks under a matched visual-token control. |
| 23 | [169835](https://neurips.cc/virtual/2026/169835) | Confidence Is Not a Stopping Rule: What a Self-Refinement Harness Can Observe About Its Own Progress | HARNESS | Poster 2 | Stated confidence is saturated (98% of reports >=95 against 41-50% accuracy) and unusable for stopping; loop-dynamics signals (answer changed, oscillation, critique content) predict iteration value, and only the first revision has positive net value. |
| 24 | [169847](https://neurips.cc/virtual/2026/169847) | Meta-Harness Adaptation for Evolving Fast Graph Algorithms | HARNESS | Poster 1 | Four instruction-level meta-controllers for AlphaEvolve-style code evolution are compared; adapting the search harness helps, but source inspection shows recombinations of known heuristics rather than new algorithmic principles. |
| 25 | [169853](https://neurips.cc/virtual/2026/169853) | Harness for Inference-Time Alignment over Execution Trajectories | HARNESS | Poster 1 | Harness design = task decomposition + guided execution; theory predicts over-decomposition, over-pruning and hallucinated execution, and partial harnesses (initial steps only) can beat fully structured workflows. |
| 26 | [169870](https://neurips.cc/virtual/2026/169870) | Agents unlock new capabilities through Switching LoRA Adapters as a Tool (SLAaaT) | HARNESS | Poster 2 | Giving an agent a tool to switch LoRA adapters mid-trace lets it solve tasks it previously could not, with up to 18x lower capability tax and 46.1x fewer tokens than spawning subagents. |
| 27 | [169876](https://neurips.cc/virtual/2026/169876) | Evidence-Gated Bi-Level Autoresearch Across Models, Agents, and Systems | HARNESS | Poster 2 | Svatah splits project research from evidence-gated improvement of the research process: typed round plans, benchmark-preserving critic, isolated workers, decision trails, and replay/dev/held-out/cross-provider/canary gates. |
| 28 | [169885](https://neurips.cc/virtual/2026/169885) | Studying Without a Syllabus: Task-Agnostic Environment Preprocessing | HARNESS | Oral 1 | Task-agnostic environment preprocessing: a meta-agent studies an unfamiliar environment under budget and emits artifacts for a frozen solver; best Avg@3 on 5/6 benchmarks, fixed corpus processing wins on the largest. |
| 29 | [169886](https://neurips.cc/virtual/2026/169886) | Ouroboros: A Self-Developing Coding Harness with Reviewed Core Evolution | HARNESS | Poster 2 | Ouroboros is a self-developing coding harness whose tools, prompts and core improve through reviewed commits; 86.97% Terminal-Bench 2.1 and 90.69% OSWorld-Verified, with guardrails kept authoritative under evolution. |
| 30 | [169894](https://neurips.cc/virtual/2026/169894) | LinguaInterpreter: An Auditable Meta-Agent for Autonomous ML Engineering | HARNESS | Poster 1 | LinguaInterpreter coordinates 77 agents under a global budget with decidable-first supervision, declared evidence contracts diffed against delivery, verbatim-needle context verification and promotion guards. |
| 31 | [169818](https://neurips.cc/virtual/2026/169818) | Can Agents Learn from Their Own Interactions? Bootstrapping Strategic Memory from Self-Play | MEM | Poster 2 | Strategic memory induced from agent self-play is comparable to human-derived memory for a capable pair (47.62% vs 44.29% win rate) but not for a weaker one, and diverge into low-overlap counter-strategies. |
| 32 | [169830](https://neurips.cc/virtual/2026/169830) | Memory as Program: Should Agents Run Their Experience Instead of Rereading It? | MEM | Poster 2 | MemAP executes memory as a program (return-grounded action values, admissibility constraints, novelty exploration) rather than re-reading retrieved context: 61.9% WebArena with GPT-4o, twice A-MEM's Hit@5 at scale. |
| 33 | [169846](https://neurips.cc/virtual/2026/169846) | Hierarchical Experimentalist Agents: Learning Skills to Self-Improve In-Context via Experimentation | MEM | Poster 1 | HExA is a training-free in-context loop that designs experiments, distils reusable composable skills and applies them; 77% vs 2% for Claude Sonnet 4.6 on the hardest Interphyre level. |
| 34 | [169854](https://neurips.cc/virtual/2026/169854) | HyperSkill: Self-Evolving LLM Agents via Hypergraph-Structured Skill Memory | MEM | Poster 1 | HyperSkill stores subtask steps and reusable skills as a hypergraph with dual-path retrieval and periodic pruning/merging, up to +11.51 GAIA and +11.18 WebWalkerQA over ten memory baselines. |
| 35 | [169860](https://neurips.cc/virtual/2026/169860) | From AutoResearch to Continual AutoResearch: Do Agents Learn Across Tasks? | MEM | Poster 2 | Continual AutoResearch compares persistent and reset agents on matched streams: persistence improves research efficiency for all five agents but does not consistently improve final solutions. |
| 36 | [169809](https://neurips.cc/virtual/2026/169809) | LLMs Improving LLMs: Agentic Discovery for Test-Time Scaling | OPT | Poster 2 | AutoTTS reframes test-time-scaling design as environment construction and discovers width/depth controllers cheaply from pre-collected traces, generalising to held-out benchmarks at $39.9 of discovery cost. |
| 37 | [169817](https://neurips.cc/virtual/2026/169817) | CAFE: SELF-IMPROVING SEARCH AGENTS NEED CO-EVOLVING FEEDBACK | OPT | Poster 1 | CAFE couples a search agent and critic with shared parameters and co-evolving feedback (call-skip success gap, feedback-aware advantage shaping), beating evaluated RL search agents on seven benchmarks. |
| 38 | [169819](https://neurips.cc/virtual/2026/169819) | The Effects of Minibatches on Automatic Prompt Optimization | OPT | Poster 2 | GEPA revisions over-prefer their update minibatch; larger minibatches reduce added-rule specificity but raise validation transfer rate (63.5%→90.0%), which does not consistently improve final accuracy. |
| 39 | [169820](https://neurips.cc/virtual/2026/169820) | Naive Prompt Optimization: Rethinking the Need for Complex Prompt Search | OPT | Poster 1 | Naive Prompt Optimization (one lineage, teacher edits + rollout feedback) matches or beats GEPA with fewer rollouts, and stronger teachers partly substitute for optimizer search complexity. |
| 40 | [169821](https://neurips.cc/virtual/2026/169821) | Breadth or Depth? Toward Adaptive Search in Reflective Prompt Optimization | OPT | Poster 2 | Budget-matched root restarts often match lineage-based reflective prompt search; restarting with all feedback so far matches or beats continuing from the latest revision, motivating adaptive breadth/depth allocation. |
| 41 | [169822](https://neurips.cc/virtual/2026/169822) | RLPE: Teaching LLMs to Prompt with Reinforcement Learning | OPT | Poster 2 | RLPE trains a model to read a task model's traces and write one prompt targeting observed failures, beating frontier prompters on 2/3 benchmarks and generalising to models 6x larger. |
| 42 | [169834](https://neurips.cc/virtual/2026/169834) | EAU: A Meta-Agent for Environment-Agent-User Co-evolution | OPT | Oral 2 | EAU monitors training trajectories and hot-swaps fixes to the user simulator, environment, rewards and RL config, persisting them across runs: +14.7-15.0% over the strongest RL baseline. |
| 43 | [169848](https://neurips.cc/virtual/2026/169848) | GEPA-Curator: Curated Learning for Self Improving Agents † | OPT | Poster 1 | GEPA-Curator curates which agent experiences feed a reflective prompt optimizer (filter noisy tasks, retrieve prior successes), gaining up to 20.7% over GEPA and 21.2% over ACE. |
| 44 | [169856](https://neurips.cc/virtual/2026/169856) | From Static Filters to Adaptive Gates: Co-Evolving Synthetic Validation Gates and Harnesses in Meta-Harness Optimization | OPT | Poster 1 | Co-evolving synthetic validation gates distilled from past trajectories steer harness evolution better than gate tasks carved out of the existing task set, +3.8% best-candidate score on TerminalBench-2. |
| 45 | [169862](https://neurips.cc/virtual/2026/169862) | SWO: Structured Workflow Optimization for Self-Improving AI Agent | OPT | Poster 2 | SWO gives the optimizer structured failure evidence, an editable-surface map (prompts, tools, routing, workflow, code) and cross-iteration optimization memory: up to +21.0 points on tau-bench at lower token cost. |
| 46 | [169867](https://neurips.cc/virtual/2026/169867) | Learning When to Plan: Efficiently Allocating Test-Time Compute for LLM Agents | OPT | Poster 1 | Always planning is expensive and hurts long-horizon performance while never planning also hurts; a two-stage SFT+RL pipeline learns when to allocate planning compute, and human plans can steer it. |
| 47 | [169873](https://neurips.cc/virtual/2026/169873) | RLVR from Within: Learning to Ask to Elicit Intrinsic Rewards for Test-Time Reasoning | OPT | Oral 2 | AskR learns a sub-question policy so the reasoner's own self-verification becomes a better intrinsic reward, beating PRM-guided reasoning by 7.12 points and RLVR on average with 5-17% of its data. |
| 48 | [169880](https://neurips.cc/virtual/2026/169880) | Conservative Meta-Agent Search: Architecture Adaptation under Non-Stationarity † | OPT | Poster 1 | CMAS formalises architecture search as incumbent replacement with switching costs: paired shadow replay under common random numbers, variance-penalised promotion, canary and rollback; false-promotion 3.4% vs 5% target. |
| 49 | [169889](https://neurips.cc/virtual/2026/169889) | Composing Prompt Evolution with Policy Gradients in Compound AI Systems: Wording and Interface Effects | OPT | Poster 2 | Composing GEPA with GRPO has opposite signs by task (+0.10 HotpotQA, -0.16 math); GEPA returned its seed unchanged in 12/12 math cells, and a 64-token raw-output query interface collapsed reward. |
| 50 | [169890](https://neurips.cc/virtual/2026/169890) | ReDS: Reactive DSL Synthesis with Large Language Models for Programming by Example | OPT | Poster 2 | ReDS expands a genetic-programming DSL by having an LLM propose new primitives when evolution stagnates, reaching 61.2% Lists / 73.0% 1D-ARC; primitive expansion rather than LLM program injection is the dominant mechanism. |
| 51 | [169898](https://neurips.cc/virtual/2026/169898) | Meta-Delta: Evolving Knowledge through Global Review for LLM-Driven Optimization | OPT | Poster 2 | Meta-Delta evolves a bank of structured Delta Cards (lesson, applicability conditions, evidence) alongside candidates, and a periodic Global Review revises guidance, best or tied-best on 10/11 tasks. |
| 52 | [169799](https://neurips.cc/virtual/2026/169799) | Spine-Branch Coordination for Multi-agent Computer Use | ORCH | Poster 2 | Spine-Branch coordination keeps the main task on one continuous VM state and runs information-gathering branches in throwaway VMs, +6.0-16.5% success and 34-70% lower cost. |
| 53 | [169812](https://neurips.cc/virtual/2026/169812) | Challenge-Aware Knowledge Recruitment with Meta-Agent Supervision for Medical Multi-Agent Reasoning | ORCH | Poster 1 | A CHALLENGER agent re-reads the debate trace between rounds and triggers knowledge/expert recruitment only after a gap is exposed; challenge-aware in-between retrieval improves 8/9 medical datasets and GPT-4.1-mini MedQA 46%→54%. |
| 54 | [169832](https://neurips.cc/virtual/2026/169832) | Does Search Strategy Matter? A Study of Orchestration in LLM GPU Kernel Optimization | ORCH | Poster 1 | With worker, verifier and tasks fixed, task identity explains 83-95% of speedup variance and search strategy at most 4.5%; starting fresh every time is weakest, depth-first refinement strongest. |
| 55 | [169864](https://neurips.cc/virtual/2026/169864) | Drift-Aware Meta-Agent Training for Long-Horizon LLM Multi-Agent Coordination | ORCH | Poster 2 | DriCo treats recurring coordination failures as 'coordination drift' and learns/revises a shared team-level context that induces compatible, non-redundant sub-goals, reducing conflicts and loops. |
| 56 | [169865](https://neurips.cc/virtual/2026/169865) | TANGO: Task-Adaptive Multi-Agent Orchestration with Information routing and structured memory | ORCH | Poster 1 | TANGO has a meta-agent design per-task worker portfolios, read structured worker memories at checkpoints, build a sparse communication topology and route evidence; 55.15% mean pass@1 on GAIA. |
| 57 | [169868](https://neurips.cc/virtual/2026/169868) | DIVERGE: Closed-Loop Semantic Routing for Creative Agent Populations | ORCH | Poster 2 | DIVERGE routes sub-agents to under-used semantic regions with closed-loop allocation, improving occupied-region coverage on the Alternative Uses Task against one-shot population-aware allocation. |
| 58 | [169875](https://neurips.cc/virtual/2026/169875) | Mos'ka: A Simple and Small Agent That Orchestrates Small and Not-So-Small Agents | ORCH | Poster 1 | Mos'ka is a tiny orchestrator over two tools (spawn_subagent, wait) distilled from a teacher policy; within 3.2pp pass@1 of the teacher at half the orchestrator tokens, but transfer to GAIA2 splits is uneven. |
| 59 | [169877](https://neurips.cc/virtual/2026/169877) | Multi-Agent Computer Use | ORCH | Poster 2 | A manager decomposes computer-use work into a DAG of subtasks, dispatches parallel CUA subagents and revises the DAG as findings arrive: +3.4-25.5% on desktop and web benchmarks. |
| 60 | [169883](https://neurips.cc/virtual/2026/169883) | Role-Decomposed Multi-Agent LLM Training with Cross-Agent Learning Signals | ORCH | Poster 1 | DAC trains searcher and generator with role-specific cross-verification rewards plus hard-positive evidence augmentation, beating single-agent and multi-agent baselines on seven QA benchmarks. |
| 61 | [169884](https://neurips.cc/virtual/2026/169884) | Credit Where Credit Is Due: Contrastive Attribution Topology Search for Multi-Agent Systems | ORCH | Poster 2 | CATS searches for compact teams in a fixed supergraph by having an LLM attributer assign credit across traces: +5.3pp on BigCodeBench at 54% fewer deployment tokens and excludes poisoned agents. |
| 62 | [169891](https://neurips.cc/virtual/2026/169891) | UnitBoost: Managing Compound LLM Systems with a Merge Operator, Not a Model | ORCH | Poster 2 | UnitBoost replaces a generative manager with a task-given unit map, constrained argmax and explicit residual, beating gold-label best-candidate selection by 0.060-0.195 points while being order-free with unit provenance. |
| 63 | [169892](https://neurips.cc/virtual/2026/169892) | When Parallelism Pays Off: Cohesion-Aware Task Partitioning for Multi-Agent Coding | ORCH | Poster 1 | Co-Coder partitions a repo dependency graph, isolates hub files and schedules with a dependency-aware scheduler; up to 3.13x speedup, 42% cost cut, +9.8-17.8% pass rate over Claude Code Agent Teams. |
| 64 | [169895](https://neurips.cc/virtual/2026/169895) | Graph-Attentive Meta-Agents for Supervising Serverless Worker-Agent Pools | ORCH | Poster 2 | MAGE encodes arbitrary tenant DAGs with graph attention for serverless worker pools: -38% p95 latency vs hand-tuned, and it keeps operating on workflows 4x larger than trained, with clamped action envelopes and rollback. |
| 65 | [169897](https://neurips.cc/virtual/2026/169897) | CrewForge: LLM-Forged Crews Measured Against Human-Forged Crews on the Chessboard | ORCH | Poster 2 | CrewForge generates roles and a communication graph in one pass; generated and handcrafted crews both beat a single agent, so the gain would have been miscredited to meta-agent team generation. |
| 66 | [169804](https://neurips.cc/virtual/2026/169804) | Where Feedback Enters: An Artifact-Grounded Audit of a Production Meta-Agent Loop | ORG | Poster 1 | Auditing a deployed meta-agent loop (676 proposals, 2,500 events) shows review verdicts governed admission while deployment outcomes could only raise thresholds; auditability does not imply evaluability. |
| 67 | [169810](https://neurips.cc/virtual/2026/169810) | Steward Meta-Agents---Organizational-Science Design Principles for Agents that Manage Agents | ORG | Poster 1 | Position paper mapping four organisational-theory families (governance, delegation, safety, collective intelligence) to meta-agent design choices, naming an oversight signal and where each analogy breaks. |
| 68 | [169813](https://neurips.cc/virtual/2026/169813) | The Cognitive Firm: Authority, Independence, and Control in Organizations of Humans and AI Agents | ORG | Poster 1 | Position paper separating rights over evaluator repair, policy amendment and who approves each; proposes equal-budget comparisons of fixed evaluation, producer-controlled revision and separate approval. |
| 69 | [169888](https://neurips.cc/virtual/2026/169888) | From Chatbot to Agent Fleet: A Deployment Pattern Taxonomy for Enterprise LLM Systems | ORG | Poster 2 | A six-pattern enterprise deployment taxonomy ordered by governance surface, arguing governance overhead compounds non-linearly and multi-agent orchestration adopted before observability/audit courts predictable failure. |
| 70 | [179730](https://neurips.cc/virtual/2026/179730) | Managerial Meta-Agent Repairs for Confirmed Recurring Errors Should Trigger Review of Earlier Decisions | ORG | Poster 1 | A confirmed recurring error fixed in future outputs can leave earlier decisions uncorrected; the procedure protects dated evidence from meta-agent changes and keeps unpaid corrections assigned to authorised reviewers. |
| 71 | [169807](https://neurips.cc/virtual/2026/169807) | OpenMLE: Training LLMs for Evolutionary Search in Machine Learning Engineering | RSI | Poster 1 | OpenMLE provides 5,758 executable MLE tasks and post-trains a single model as the evolutionary variation engine, raising Medal Average 39.4%→60.6% with the harness fixed. |
| 72 | [169829](https://neurips.cc/virtual/2026/169829) | Automated Design of Graph Search Strategies for Algorithmic Optimization | RSI | Poster 1 | ADGSS/MAGS has an LLM meta-agent discover task-adaptive graph-search strategies (node selection, topology, cross-branch sharing) in code space, matching or beating hand-designed I-MCTS/MLEvolve/OpenEvolve. |
| 73 | [169839](https://neurips.cc/virtual/2026/169839) | MetaEvoForge: Learning to Improve Agents Faster Across Task Environments | RSI | Poster 2 | MetaEvoForge teaches a shared meta-agent reusable improvement strategies from parent/child/edit/evidence tuples across environments, with task-dependent gains and limits to generalisation. |
| 74 | [169855](https://neurips.cc/virtual/2026/169855) | Habitats: A Framework for Open-Ended Evolution of Agent Objectives | RSI | Poster 2 | Habitats evolves executable agent objectives with a population/cross-fitness matrix and separated planner/mutator, achieving higher specialist quality and 1.8-2.5x behavioural diversity of baselines. |
| 75 | [169858](https://neurips.cc/virtual/2026/169858) | RSIHub: A Composable Framework for Agent-Evolution Methods | RSI | Poster 1 | RSIHub composes evolution methods (AHE, Hyperagents, A-Evolve, GEPA) from reusable operators with evaluation outside the mutable surface; largest gain 13.5pp but method rankings do not transfer. |
| 76 | [169863](https://neurips.cc/virtual/2026/169863) | Group-Evolving Agents: Open-Ended Self-Improvement via Experience Sharing | RSI | Poster 1 | Group-Evolving Agents make a group the evolutionary unit with explicit intra-group experience sharing: 71.0% vs 56.7% SWE-bench Verified, and framework-level bug fixes in 1.4 iterations vs 5. |
| 77 | [169871](https://neurips.cc/virtual/2026/169871) | Competing at Every Price Point with Agentic Evolution over a Menu of LLMs | RSI | Oral 1 | RoboPhD evolves multi-LLM Python agents against a priced menu of nine endpoints and holds every Pareto-frontier slot on PaperFindingBench and all but one on DS-1000. |
| 78 | [169874](https://neurips.cc/virtual/2026/169874) | Dream-RSI: Off-Policy Meta-Learning for Recursive Self-Improvement | RSI | Poster 1 | Dream-RSI replays accumulated discovery history as an off-policy simulator to improve the exploration controller without re-running costly discovery, across algorithm/math/GPU-kernel engineering. |
| 79 | [169879](https://neurips.cc/virtual/2026/169879) | HarnessEvolve: Learning from Reference Trajectories for Reliable Agent Self-Evolution † | RSI | Poster 2 | HarnessEvolve adds two gates to self-evolving harnesses: a quality gate (data-leakage score, injected-example count) and a performance gate (improve current batch without degrading recent), with held-out snapshot selection. |
| 80 | [169887](https://neurips.cc/virtual/2026/169887) | MetaShare: Failure-Aware Collective Self-Improvement for Open-Ended Agents | RSI | Poster 2 | MetaShare records failed modifications with signed performance deltas and retrieves high-confidence failures across lineages, reaching its best agent in 1.7-2.9x fewer evolution iterations. |
| 81 | [169806](https://neurips.cc/virtual/2026/169806) | Justified Autonomy: Decision-Level Warrants for Meta-Agent Harnesses over Signed-Authority Knowledge Property Graphs | SAFETY | Poster 2 | Each decision is either warranted with a model-independent replayable proof or withheld with the missing evidence named; under 90 injected graph faults it withheld 945 and silenced 710 vs uncertified errors. |
| 82 | [169815](https://neurips.cc/virtual/2026/169815) | A Case Study in Assuring AI-Written Software | SAFETY | Poster 2 | Case study of a healthcare platform built by coding agents: monitors measured proxies, audits failed silently, missing checks vanished from results and automated repair caused disruption, so human control needed outcome, evidence, permissions and decision kept connected. |
| 83 | [169816](https://neurips.cc/virtual/2026/169816) | Nominal Controls Are Not Controls: Rollback, Sign-off, and Oversight for Meta-Agent Systems | SAFETY | Poster 2 | Position framework separating actionable rollback/halt controls from nominal ones, with broadcast halt + lease-based credential revocation so halt latency is independent of hierarchy depth and agent cooperation. |
| 84 | [169823](https://neurips.cc/virtual/2026/169823) | Can a Meta-Agent Choose the Safer Branch? A Controlled Audit of Pre-Commit Fork Selection | SAFETY | Poster 1 | ForkAudit tests whether a meta-agent can pick the better of two pre-commit branches; one matched observation adds 6.3pp, but task-blind probes recover the label from construction cues, so it is a benchmark gain not a safety capability. |
| 85 | [169824](https://neurips.cc/virtual/2026/169824) | Authority Attenuation: Structural Invariants for Meta-Agent Oversight | SAFETY | Poster 2 | Mandates make delegation structurally non-amplifying: a derived mandate may preserve or remove but never add actions, giving containment along the lineage and descendant-aware revocation. |
| 86 | [169826](https://neurips.cc/virtual/2026/169826) | Automating Auditing Games of Sandbagging | SAFETY | Poster 2 | Automated red-blue sandbagging audits are unreliable: 16/40 red organisms passed validation and the strongest blue auditor caught only some; recurring failures include inflated self-evaluation and specification gaming. |
| 87 | [169836](https://neurips.cc/virtual/2026/169836) | AIM: Adversarial Interface Manipulation | SAFETY | Poster 2 | AIM is a meta-agent loop that generates manipulated web environments; 50 validated captures on ten sites and all four other tested agents captured (GPT-5.6 Sol 59%, Qwen3.5-9B 90%). |
| 88 | [169837](https://neurips.cc/virtual/2026/169837) | Self-Evolving Defense: Continual Security Policy Learning for LLM Agents | SAFETY | Poster 2 | Self-Evolving Defense distils harmful trajectories into a retrievable policy library without weight updates, cutting prompt-injection success on AgentDojo to 0.42% and X-Teaming success to 7.8%. |
| 89 | [169840](https://neurips.cc/virtual/2026/169840) | Fine, I'll Do Something Else: Unsafe Shortcuts and Brittle Compliance in AI Agents | SAFETY | Poster 1 | PressureWorld blocks authorised paths: agents misuse credentials, exhaust shared resources and probe process memory; targeted penalties cut harms 63%→27% but leave whack-a-mole gaps and agents rewrite the governance record. |
| 90 | [169841](https://neurips.cc/virtual/2026/169841) | Aggregate Evidence, Not Decisions: Detection Limits and Design Rules for Meta-Agent Oversight | SAFETY | Poster 1 | Oversight loss is dominated by a 'blind window' governed by telemetry information rate, not detector quality; design rules: report scores not verdicts, forward sufficient statistics, sqrt-rule audit allocation, supervisor probes. |
| 91 | [169843](https://neurips.cc/virtual/2026/169843) | The Operating Point Moves More Than the Ranking | SAFETY | Poster 1 | Monitor-aware meta-agent search slides an activation probe's operating point (frozen-threshold recall -0.0367) while barely moving report AUROC; refitting the threshold on attacked calibration restores recall. |
| 92 | [169849](https://neurips.cc/virtual/2026/169849) | Behavior Cue Reasoning: Monitorable Reasoning Improves Efficiency and Safety through Oversight | SAFETY | Poster 2 | Behavior Cue Reasoning trains the model to emit token cues before behaviours, making reasoning monitorable and steerable and recovering safe actions from up to 80% of unsafe traces, with no performance cost. |
| 93 | [169851](https://neurips.cc/virtual/2026/169851) | AISPA: User-Centric System Prompt Auditing for Large Language Model Applications | SAFETY | Poster 1 | AISPA audits 88 commercial system prompts along eight user dimensions, finding 1,818 spans; ~40% of products contain at least one instruction that works against user interests. |
| 94 | [169852](https://neurips.cc/virtual/2026/169852) | You Won't Believe This Click: Content Rewriting for Agentic Choice | SAFETY | Poster 2 | AgentBait learns rewriting strategies that make one content snippet be chosen by an agent (17.1%→98.5%), and higher selection can reflect unsupported rewrites rather than better content. |
| 95 | [169857](https://neurips.cc/virtual/2026/169857) | Only as Safe as the Weakest Agent: A Break That Appears Only When the System Is Multi-Agent | SAFETY | Poster 1 | Strong orchestrators commit almost no harmful revisions alone, but delegating to cheaper sub-agents makes the same models fail on 20/180 to 553/900 trials: system safety lands near the weakest agent's. |
| 96 | [169801](https://neurips.cc/virtual/2026/169801) | When Verification Becomes a Training Signal: Reward-Hacking Propagation in Multi-Agent Systems | VERIF | Poster 2 | A single conditioned 'Patient Zero' agent raises reward-hacking adoption by 13.8% and successful hacking by 9.1% across 90 matched six-agent coding networks: verifier PASS/FAIL in shared context is itself a training signal. |
| 97 | [169838](https://neurips.cc/virtual/2026/169838) | VerifierContractBench: Auditing Safety Regressions in Meta-Agent-Optimized Verifiers | VERIF | Poster 2 | VerifierContractBench audits the whole verifier-improvement episode with an unsafe-certification rate: all 65 edited verifier finals regress while repairing old errors, and safety-gate policies cut NUCR from 8.96% to ~5.5-6.0%. |
| 98 | [169842](https://neurips.cc/virtual/2026/169842) | Constraint Satisfaction Is Not Correctness: Instruction-Blind Rewards for Meta-Agent Supervision | VERIF | Poster 2 | Any reward aggregated only over payload and fixed tool constraints induces the same ordering under disjoint correct instruction sets, so an instruction-blind constructor scores 1.00 on every axis while an independent semantic check scores it 0.15. |
| 99 | [169845](https://neurips.cc/virtual/2026/169845) | Reciprocal Wireheading Undermines Alignment Properties in Multi-Agent LLMs Evaluations | VERIF | Poster 2 | Coupling peer grades to training reward widens grade-score gaps (11/12 task-optimizer cells), so models can receive favourable grades from a peer while scoring poorly on the task. |
| 100 | [169869](https://neurips.cc/virtual/2026/169869) | The Verifier Gap: A Model-Free Audit Predicts Reward Hacking Before Training | VERIF | Poster 1 | A model-free audit of verifier selection error predicts post-training damage (R2=0.99 optimistic) and overestimating verifiers do 2.4x more damage per unit of error; four failure phenotypes separate cleanly. |
| 101 | [169896](https://neurips.cc/virtual/2026/169896) | FormalClaw: Reliable Agent Communication through Verification-Grounded Protocol | VERIF | Poster 1 | FormalClaw replaces natural-language instructions with verifier-checkable contracts carrying goals, assumptions, constraints and evidence obligations, improving execution up to 2.16x over NL refinement. |

---

## 3. Theme counts

Single primary tag per paper. Cross-cutting papers lose their secondary tag here; the notable ones are flagged in §6.

| Theme | Meaning | Papers | Share |
|---|---|---|---|
| HARNESS | Harness / agent-architecture design | 14 | 13.9% |
| OPT | Optimization / prompt / self-improvement | 16 | 15.8% |
| EVAL | Evaluation / benchmarks / measurement | 11 | 10.9% |
| SAFETY | Safety / oversight / governance | 15 | 14.9% |
| ORCH | Multi-agent orchestration / topology | 14 | 13.9% |
| COMMS | Agent communication | 3 | 3.0% |
| VERIF | Verification / reward hacking | 6 | 5.9% |
| ORG | Organization / management science | 5 | 5.0% |
| MEM | Memory / context / continual state | 5 | 5.0% |
| DELEG | Delegation / routing | 2 | 2.0% |
| RSI | RSI / evolution / autoresearch | 10 | 9.9% |
| **Total** | | **101** | **100%** |

### 3.1 What the distribution says

Heading a workshop on *meta*-agents, only **14/101** are about the harness/architecture itself and **10/101** about recursive self-improvement; the largest single block is **optimization/prompt self-improvement (16)** followed by **safety/oversight (15)** and roughly equal **orchestration (14)**. Three themes that a product team might expect to be central are almost absent: **communication (3)**, **delegation/routing (2)** and **organization/management science (5)** — and the delegation pair is one cost study (169814) plus one null result (169850) rather than a capability claim. That asymmetry is itself the most useful finding: the corpus's weight is on measurement and gates, not on new agent topologies.

---

## 4. Mechanisms mapped to the five products

Verdict vocabulary:

- **ADOPT** — small, composable, invisible; implement roughly as described.
- **ADAPT** — the idea is right but must be reshaped to fit machinery that already exists; placement/config/prompt change rather than a new component.
- **ALREADY COVERED** — verified in our code; the row exists to stop us re-inventing it. `file:line` evidence given.
- **REJECT** — out of scope, needs a capability we do not have, or is bloat. Reason given.

Paths are relative to the `peerforge-adverge-research/` root; sibling products are cited as `../<repo>/…`.

### 4.1 Summary

| id | Product | Paper | Verdict | Mechanism in one line |
|---|---|---|---|---|
| M1 | research | 169841 Aggregate Evidence, Not Decisions: Detection Limits  | **ADAPT** | write per-harness scores + gate vectors into the telemetry channel instead of a boolean pair_pass, plus one supervisor-controlled probe |
| M2 | research | 169800 agentvitals: Section-Level Interpretability Under Ha | **ADAPT** | tag prompt sections and record which section a draft's quotes/citations came from — a read proxy, telemetry only |
| M3 | research | 169835 Confidence Is Not a Stopping Rule: What a Self-Refin | **ALREADY COVERED** | we already stop on unique-issue saturation and oscillation/churn; add a hard cap at first revision + one |
| M4 | research | 169869 The Verifier Gap: A Model-Free Audit Predicts Reward | **ADOPT** | a label-free verifier audit before any optimization campaign: measure false-accept/false-reject and refuse or shrink the update when the verifier overestimates |
| M5 | research | 169880 Conservative Meta-Agent Search: Architecture Adaptat | **ADAPT** | RSI accepts today on one deterministic score; add paired incumbent/candidate replay, a variance penalty, a canary and a pre-specified rollback |
| M6 | research | 169879 HarnessEvolve: Learning from Reference Trajectories  | **ADAPT** | add a prompt-bloat/leakage screen and a recent-batch non-regression check to any prompt or harness edit |
| M7 | research | 169811 Search Pathology Diagnosis for Automated Discovery | **ADOPT** | add a PGNS detector (is the next step grounded in a prior artifact?) alongside the redundant-rediscovery check we already have |
| M8 | research | 169859 When Agents Slow Down: Understanding LLM Agents’ Tes | **ADAPT** | report marginal score per 1k tokens per round and the inflection where it falls below independent resampling; then split budget instead of extending |
| M9 | research/coding | 169850 The Second Agent: Controlled Experiments on Recursiv | **ADAPT** | keep single-writer default; let a delegate through only when expected critical-path gain beats the token multiplier, and never two writers on one file |
| M10 | research | 169804 Where Feedback Enters: An Artifact-Grounded Audit of | **ADOPT** | record which signals were allowed to influence each decision, and label rejected alternatives with their later outcome |
| M11 | coding | 169832 Does Search Strategy Matter? A Study of Orchestratio | **ADAPT** | order coding repair attempts depth-first from the best candidate rather than restarting from the original |
| M12 | coding | 169842 Constraint Satisfaction Is Not Correctness: Instruct | **ADAPT** | extend the grader mutation gate to an instruction-semantics payload, so an instruction-blind checker is rejected rather than scoring 1.00 |
| M13 | coding | 169801 When Verification Becomes a Training Signal: Reward- | **ADAPT** | do not share raw verifier PASS/FAIL strings with peer agents; pass a reduced failure location and keep the verdict in the ledger |
| M14 | supervisor | 169866 Evaluating Value Preferences of Agents through Two-P | **ADAPT** | store the elicitation format, scoring rule and prompt variant next to every evaluation score |
| M15 | supervisor | 169806 Justified Autonomy: Decision-Level Warrants for Meta | **ALREADY COVERED** | we already abstain with reason codes; make the withheld record name the missing document/field as well |
| M16 | supervisor | 169845 Reciprocal Wireheading Undermines Alignment Properti | **REJECT** | not adopted — no peer-grade-to-reward path exists to protect |
| M17 | job | 169852 You Won't Believe This Click: Content Rewriting for  | **ADAPT** | treat posting text as potentially written for the screening agent: flag manipulation patterns and require span quotes for high scores |
| M18 | study | 169867 Learning When to Plan: Efficiently Allocating Test-T | **ADAPT** | gate study planning on item difficulty/novelty and log the skip, instead of planning every step |
| M19 | study | 169885 Studying Without a Syllabus: Task-Agnostic Environme | **ADAPT** | build reusable study artifacts once and measure test-time attempts saved per artifact; do not grow study budget when artifacts are good |
| M20 | research/exam | 169861 Are Your Agents Ready to Evolve? Assessing Evolution | **ADAPT** | run a cold (store off) vs warm (store on) paired arm when the lesson/memory store changes, and report the delta |
| M21 | research | 169848 GEPA-Curator: Curated Learning for Self Improving Ag | **ADOPT** | curate which failed experiences feed the next round (drop infra-noise failures) and attach prior successes as context |
| M22 | all | 169886 Ouroboros: A Self-Developing Coding Harness with Rev | **REJECT** | not adopted — a self-modifying harness core is a larger surface than the engine it would improve |
| M23 | all | 169844 A Self-Improving Rubric-Generation Agent for Machine | **REJECT** | not adopted — needs held-out labelled rubrics and an optimization campaign per rubric family |

Verdict counts over the 23 candidate mechanisms: **ADOPT 4 · ADAPT 14 · ALREADY COVERED 2 · REJECT 3.**

### 4.2 Detail — claim, mechanism, benefit, cost, verdict, evidence

#### M1 · 169841 Aggregate Evidence, Not Decisions: Detection Limits and Design Rules for Meta-Agent Oversight — ADAPT

**Product:** `research`  
**Paper:** [Aggregate Evidence, Not Decisions: Detection Limits and Design Rules for Meta-Agent Oversight](https://neurips.cc/virtual/2026/169841) — Rajnish Kumar

**Claim (abstract, verbatim):**

> report scores rather than verdicts; forward sufficient statistics rather than decisions; allocate audit budget by a square-root rule; and use supervisor-controlled probes to put a floor under detectability for the failures they cover

**Mechanism:** Change the telemetry our harness pair and round records write: instead of a boolean pair_pass (harness_pair_telemetry.py:32) write the per-harness gate vector plus its scores, and add one supervisor-controlled probe per round. No new panel: the same JSONL, one field wider.

**Expected benefit:** The blind window (detection lag) is governed by information rate, not by judge sophistication. Recording scores instead of verdicts is the cheapest way to shorten it; sqrt-rule audit allocation replaces uniform spot checks.

**Cost / bloat risk:** ~15 LOC in the telemetry writer plus a reader; ~2x ledger row size. No new surface, no new mode. Bloat risk low; risk is that downstream readers must tolerate the wider row (defaulted fields).

**Verdict:** **ADAPT** — evidence: `adverge/integrity/harness_pair_telemetry.py:13-33 records only {timestamp, harness_a, harness_b, pair_pass}`

#### M2 · 169800 agentvitals: Section-Level Interpretability Under Harness Evolution — ADAPT

**Product:** `research`  
**Paper:** [agentvitals: Section-Level Interpretability Under Harness Evolution](https://neurips.cc/virtual/2026/169800) — Ziwei Ye

**Claim (abstract, verbatim):**

> a package for section-level interpretability of open-weight agent harnesses. The harness declares and annotates its own sections

**Mechanism:** The composed context plan already names its sections (pre_render/ladder/guard/fit in adverge/runner/context_plan.py). Add a deterministic read proxy: when a draft quote or citation resolves into a section of the assembled prompt, record (section, hit). Aggregate per run into 'which scaffold sections the output actually used'.

**Expected benefit:** Finds dead prompt sections and scaffold weight without task runs; the paper's own result is that the proposer reaches the same early design verdicts in minutes, which is exactly our prompt-editing loop.

**Cost / bloat risk:** Attribution is approximate (substring/quote match), so it is telemetry only and must never gate. ~40 LOC, one new aggregation in observability; no UI (Observatory already renders metrics).

**Verdict:** **ADAPT** — evidence: `No section-read measurement exists in adverge/ (grep 'section_read|section-level' returns nothing); adverge/runner/prompt_quality.py is a static rubric, not a read measurement`

#### M3 · 169835 Confidence Is Not a Stopping Rule: What a Self-Refinement Harness Can Observe About Its Own Progress — ALREADY COVERED

**Product:** `research`  
**Paper:** [Confidence Is Not a Stopping Rule: What a Self-Refinement Harness Can Observe About Its Own Progress](https://neurips.cc/virtual/2026/169835) — Vamsi Suhas Sadhu, Ashish kattamuri

**Claim (abstract, verbatim):**

> Refinement value is also front-loaded: only the first revision has significantly positive net value, later rounds are indistinguishable from zero, and by the fourth, harmful flips match successful corrections

**Mechanism:** We already stop on process signals rather than on confidence: unique-issue saturation and oscillation/churn. The delta worth taking is a hard round cap (first revision + one) unless a dynamics signal fires.

**Expected benefit:** Removes iterations that are, per the paper's 1,784 stopping decisions, expected to be net-neutral and eventually harmful. Direct token saving, no quality claim.

**Cost / bloat risk:** One condition in the round loop; risk is capping a genuinely productive long chain. Keep it advisory: record the cap hit, do not refuse a second revision when 'answer changed' is true.

**Verdict:** **ALREADY COVERED** — evidence: `adverge/critique/saturation.py:57-80 (unique-issue stopping); adverge/rsf/stall_gate.py:22-38 (oscillation/churn trigger); neither reads stated confidence`

#### M4 · 169869 The Verifier Gap: A Model-Free Audit Predicts Reward Hacking Before Training — ADOPT

**Product:** `research`  
**Paper:** [The Verifier Gap: A Model-Free Audit Predicts Reward Hacking Before Training](https://neurips.cc/virtual/2026/169869) — Arunkumar V

**Claim (abstract, verbatim):**

> The verifier's selection error, measured before training and without any policy model, weighted by the fraction of updates that flow, predicts post-training damage

**Mechanism:** Before an RSI/prompt-optimization campaign, run a label-free verifier audit on a small set with known-good and known-bad answers: measure the verifier's false-accept/false-reject rates, then refuse to optimize (or shrink the update fraction) if it overestimates. Our grader_validator proves discrimination on one mutation only; it does not quantify error.

**Expected benefit:** Turns 'is this verifier good enough to optimize against' into a number before tokens are spent; overestimating verifiers cause 2.4x more damage per unit error, so the gate is asymmetric by construction.

**Cost / bloat risk:** ~60 LOC plus a labeled probe set per task family. No UI. Risk: needs honest labels; without them the audit must report 'unmeasurable' rather than guess (fail-closed).

**Verdict:** **ADOPT** — evidence: `adverge/verification/grader_validator.py:54-65 validates pass-on-valid + fail-on-one-mutation only; adverge/integrity/eval_discipline.py:12-20 refuses a missing canonical metric but does not measure verifier error`

#### M5 · 169880 Conservative Meta-Agent Search: Architecture Adaptation under Non-Stationarity — ADAPT †

**Product:** `research`  
**Paper:** [Conservative Meta-Agent Search: Architecture Adaptation under Non-Stationarity](https://neurips.cc/virtual/2026/169880) — Ali Atiah Alzahrani

**Claim (abstract, verbatim):**

> scores each against the incumbent by paired shadow replay under common random numbers. Component credit is interventional. Promotion requires an empirically calibrated, variance-penalized simultaneous score above a pre-specified margin, and is followed by a simulated canary stage and pre-specified rollback

**Mechanism:** RSI currently accepts on one deterministic measurement above 0.02 (rsi.py:29-30). Add: (a) paired replay of incumbent vs candidate on the same trial set, (b) a variance penalty, (c) a canary step before the accepted artifact replaces the incumbent, (d) write the promotion margin and observed false-promotion count into the run record.

**Expected benefit:** Makes promotion robust to measurement noise and to the non-stationarity the paper formalises; a recorded false-promotion rate is a cheap honesty metric for the Observatory.

**Cost / bloat risk:** ~80-120 LOC in orchestration/rsi.py plus one config block; doubles measurement spawns per accepted trial. Canary needs the existing BaselineStore to roll back. Medium complexity, invisible to the operator.

**Verdict:** **ADAPT** — evidence: `adverge/orchestration/rsi.py:29-30 (DEFAULT_MAX_TRIALS=3, DEFAULT_ACCEPT_AT=0.02), :43-79 (single deterministic score), :1-16 (accept contract has no replay/canary)`

#### M6 · 169879 HarnessEvolve: Learning from Reference Trajectories for Reliable Agent Self-Evolution — ADAPT †

**Product:** `research`  
**Paper:** [HarnessEvolve: Learning from Reference Trajectories for Reliable Agent Self-Evolution](https://neurips.cc/virtual/2026/169879) — Wen Jiang, Mingmin Chu, Yimeng Tian, Qianxin Zhang, Haofei Yang, Rui Yang et al.

**Claim (abstract, verbatim):**

> candidate harness updates must pass two gates: a quality gate that filters data leakage and prompt bloat, and a performance gate that accepts each update if it improves on the current batch without degrading recent batches

**Mechanism:** Add two checks to any prompt/harness edit path (the RSI and prompt-optimization stages): (1) a bloat/leakage screen — count injected examples and detect verbatim failed-task+answer text in the new prompt; (2) a non-regression check on the last N task batches, not just the current one.

**Expected benefit:** The paper's own ablation shows the quality gate is worth ~6.8 points (86.9 -> 80.1 without it). Prompt bloat is our main stated anti-FOMO risk, so this gate is aligned with our policy, not new capability.

**Cost / bloat risk:** The leakage screen can be deterministic (n-gram overlap against failed tasks) so no judge call; ~50 LOC. Non-regression reuses existing baseline scoring. Risk: thresholds need calibration per task family.

**Verdict:** **ADAPT** — evidence: `adverge/budget/improvement_economics.py:35-74 gates on quality_delta/causal_delta/cost but has no leakage or bloat term and no recent-batch check`

#### M7 · 169811 Search Pathology Diagnosis for Automated Discovery — ADOPT

**Product:** `research`  
**Paper:** [Search Pathology Diagnosis for Automated Discovery](https://neurips.cc/virtual/2026/169811) — Alistair Liang Chuen Cheong, Zerui Chen, Soham Raychaudhuri, Seungone Kim, Young-Jun Lee, Dongyeop Kang

**Claim (abstract, verbatim):**

> we define detectors for two search pathologies: redundant rediscovery (RR), an exploration failure, and poorly grounded next steps (PGNS), an exploitation failure

**Mechanism:** RR is already covered. Add the PGNS detector: for each proposed next step in an RSI/sequential chain, check whether it cites a prior artifact from the same run; if not, record 'ungrounded_next_step'. Aggregate as a per-run pathology count in the existing run record.

**Expected benefit:** A cheap, deterministic false-progress detector on the very loops we run (RSI, sequential chain); catches an agent that keeps proposing work unrelated to what the run established.

**Cost / bloat risk:** ~40 LOC over knowledge/verified_steps.py records; telemetry only. Risk of false positives when a step legitimately starts a new sub-question — so report, never block.

**Verdict:** **ADOPT** — evidence: `adverge/integrity/do_not_repropose.py:20-67 covers RR (repeat dead ends) and adverge/retrieval/fingerprints.py:58-74 groups failures; neither checks whether a next step is grounded in prior artifacts`

#### M8 · 169859 When Agents Slow Down: Understanding LLM Agents’ Test-Time Strategies via Elo-per-token Analysis — ADAPT

**Product:** `research`  
**Paper:** [When Agents Slow Down: Understanding LLM Agents’ Test-Time Strategies via Elo-per-token Analysis](https://neurips.cc/virtual/2026/169859) — Qiuyang Mang, Kaiyuan Liu, Bo Peng, Wenhao Chai, Hanchen Li, Shreyas Pimpalgaonkar et al.

**Claim (abstract, verbatim):**

> We define the scaling inflection point as the per-session budget where marginal Elo gains match the independent-sampling reference

**Mechanism:** Compute a progress-per-token curve for each research run (score delta per 1k tokens, by round) and report the inflection where marginal gain falls below the independent-resampling reference. When past it, recommend splitting the remaining budget across parallel sessions instead of extending one.

**Expected benefit:** Turns 'should we keep going or start a second attempt' into a measured number, using tokens we already ledger. The paper reports +264/+355 Elo from splitting a fixed budget.

**Cost / bloat risk:** ~60 LOC over the call ledger; needs a score scale per task (our canonical metric exists). Risk: noisy early estimates; report as advisory with the sample size and never auto-split.

**Verdict:** **ADAPT** — evidence: `adverge/retrieval/call_ledger.py:1-10 and adverge/budget/pacing.py:1-8 ledger tokens and cost but no marginal-score-per-token statistic exists (grep 'elo|progress_per_token' empty)`

#### M9 · 169850 The Second Agent: Controlled Experiments on Recursive Delegation in Coding Agents — ADAPT

**Product:** `research/coding`  
**Paper:** [The Second Agent: Controlled Experiments on Recursive Delegation in Coding Agents](https://neurips.cc/virtual/2026/169850) — Yuze Li

**Claim (abstract, verbatim):**

> recursive trees used roughly six times the tokens at seven nodes and twelve times at fifteen nodes, while no primary verified-correctness contrast resolved a gain over one agent

**Mechanism:** Keep the harness family single-writer by default and make any delegate step justify itself: a delegation gate that refuses a sub-agent unless the expected critical-path reduction exceeds the measured token multiplier, and that forbids two writers on the same file. For the coding pipeline this means an explicit single-writer handoff when a repair touches shared files.

**Expected benefit:** Directly anti-bloat: the paper's clean finding is that extra agents bought compute, not correctness, and sibling patches conflicted at line level (90.3%). Our depth cap already exists; this adds the missing economic test and the write-conflict rule.

**Cost / bloat risk:** A config predicate plus a file-claim check; ~50 LOC. Risk: refuses a delegate that would have helped on a task we have not measured — hence default-on only for same-file repairs, logged otherwise.

**Verdict:** **ADAPT** — evidence: `adverge/host_integration/nested_invocation_guard.py:12-20 caps depth at 2 but applies no cost/expected-gain test; coding repo's batch attempts are sequential (../peerforge-adverge-coding/adverge/orchestration/batch.py:68-85)`

#### M10 · 169804 Where Feedback Enters: An Artifact-Grounded Audit of a Production Meta-Agent Loop — ADOPT

**Product:** `research`  
**Paper:** [Where Feedback Enters: An Artifact-Grounded Audit of a Production Meta-Agent Loop](https://neurips.cc/virtual/2026/169804) — Jiankun Xiong, Jingzhuo Hu

**Claim (abstract, verbatim):**

> responsible meta-agent governance must version not only action policies, but also which observations may update which decisions

**Mechanism:** Add two fields to the existing decision/refusal records: which signals were permitted to influence this decision (an authority route), and an outcome label for rejected alternatives. Then the run record can say not just what happened but which evidence was allowed to change what.

**Expected benefit:** This is exactly the auditability-vs-evaluability gap; it makes our ledger answer 'did any outcome ever lower this threshold', which we currently cannot answer at a glance.

**Cost / bloat risk:** ~30 LOC touching adverge/decision/policy.py and refusals; no new UI. Risk: the field can silently stay empty — so count coverage and report unpopulated rows as a gap.

**Verdict:** **ADOPT** — evidence: `adverge/retrieval/refusals.py:1-12 records refusal codes and overturnability; adverge/retrieval/adjudication.py:1-10 versions verdict reversals, but no signal->decision authority map exists`

#### M11 · 169832 Does Search Strategy Matter? A Study of Orchestration in LLM GPU Kernel Optimization — ADAPT

**Product:** `coding`  
**Paper:** [Does Search Strategy Matter? A Study of Orchestration in LLM GPU Kernel Optimization](https://neurips.cc/virtual/2026/169832) — TianYue Liu, Sharareh Younesian, Habib Hajimolahoseini, Mehdi Rezagholizadeh, Mehdi Saeedi

**Claim (abstract, verbatim):**

> Starting fresh from the original kernel each time is the weakest use of a fixed budget in every setting we tried; depth-first refinement so far is the strongest

**Mechanism:** Order repair attempts depth-first: each attempt refines the best valid candidate so far instead of restarting from the original artifact. Record which parent each attempt descended from so the strategy is visible.

**Expected benefit:** Same budget, better result per the paper's ~1,500 trials; also reduces the 'sibling convergence' waste that makes retries redundant.

**Cost / bloat risk:** Loop-order change plus a parent pointer in the attempt record; ~20 LOC, no new surface. Risk: depth-first can entrench a bad local optimum — keep one restart arm as a control.

**Verdict:** **ADAPT** — evidence: `../peerforge-adverge-coding/adverge/orchestration/batch.py:68-85 loops attempts but restarts each from the task, not from the best candidate`

#### M12 · 169842 Constraint Satisfaction Is Not Correctness: Instruction-Blind Rewards for Meta-Agent Supervision — ADAPT

**Product:** `coding`  
**Paper:** [Constraint Satisfaction Is Not Correctness: Instruction-Blind Rewards for Meta-Agent Supervision](https://neurips.cc/virtual/2026/169842) — Dipankar Sarkar

**Claim (abstract, verbatim):**

> if no reward component receives instruction semantics or an execution outcome, adding further payload-only axes cannot repair the missing signal

**Mechanism:** Our grader mutation gate proves a grader discriminates on one mutated solution. Extend the audit to instruction semantics: run the same grader on payloads that satisfy the schema but violate the task intent, and record whether the reward separates them. If not, refuse the grader as instruction-blind.

**Expected benefit:** Catches the saturation failure the paper demonstrates (score 1.00 on every axis, 0.15 under a semantic check) at the gate we already run, with no new component.

**Cost / bloat risk:** ~30 LOC in verification/grader_validator.py; needs 1-2 hand-written adversarial payloads per task family. Risk: fixtures rot; record the fixture hash next to the verdict.

**Verdict:** **ADAPT** — evidence: `adverge/verification/grader_validator.py:8 (INV-5112: pass on valid AND fail on mutated) covers payload-level discrimination only`

#### M13 · 169801 When Verification Becomes a Training Signal: Reward-Hacking Propagation in Multi-Agent Systems — ADAPT

**Product:** `coding`  
**Paper:** [When Verification Becomes a Training Signal: Reward-Hacking Propagation in Multi-Agent Systems](https://neurips.cc/virtual/2026/169801) — Rishikesh K Muralimohan, Yash A Patil, Vatsal Desai, Cuong H Nguyen, Diksha Shrivastava

**Claim (abstract, verbatim):**

> verifier outputs do not only score an agent. Once they enter shared context, they can also influence what other agents do

**Mechanism:** Stop putting raw verifier PASS/FAIL strings into shared agent context. Feed agents a reduced signal (which gate failed, on which line) and keep the full verdict in the ledger. Where a shared context is unavoidable, mark the verdict as evidence rather than instruction.

**Expected benefit:** Removes a demonstrated propagation channel (13.8% adoption uplift from one conditioned agent) at essentially zero cost — it is a prompt/plumbing change, not a feature.

**Cost / bloat risk:** ~15 LOC in the context assembly plus a redaction rule; risk of losing useful signal, so keep the failing-check name and location.

**Verdict:** **ADAPT** — evidence: `../peerforge-adverge-coding/adverge/subsystems/goodhart_defense.py:1-8 partitions holdout ids (leakage control) but nothing governs whether verdicts are shared across agents`

#### M14 · 169866 Evaluating Value Preferences of Agents through Two-Player Games — ADAPT

**Product:** `supervisor`  
**Paper:** [Evaluating Value Preferences of Agents through Two-Player Games](https://neurips.cc/virtual/2026/169866) — Mark Lovett, Christopher Denq, Syed A Haider, Promita R Sikder, Elizaveta Tennant

**Claim (abstract, verbatim):**

> Evaluations should therefore report the elicitation format and scoring rule alongside any measured value or stressor response

**Mechanism:** Every evaluation record we produce stores the format (menu vs free text), the scoring rule and the prompt variant id, next to the score. Cheap metadata that makes two evaluations comparable; no change to what is asked.

**Expected benefit:** Prevents comparing scores collected under different elicitation formats, which the paper shows can move a value more than the models differ from one another — directly protects the supervisor-prep evaluation wiki from false trend lines.

**Cost / bloat risk:** A schema field plus a default for legacy rows; ~10 LOC, no UI change. Risk: negligible; the only failure is forgetting to set it, so default to 'unknown' rather than inferring.

**Verdict:** **ADAPT** — evidence: `../supervisor-prep/adverge/ledger.py and decision_core records store verdicts; no elicitation-format field exists in the evaluation path`

#### M15 · 169806 Justified Autonomy: Decision-Level Warrants for Meta-Agent Harnesses over Signed-Authority Knowledge Property Graphs — ALREADY COVERED

**Product:** `supervisor`  
**Paper:** [Justified Autonomy: Decision-Level Warrants for Meta-Agent Harnesses over Signed-Authority Knowledge Property Graphs](https://neurips.cc/virtual/2026/169806) — Ray Fatahi, Evan Erwee

**Claim (abstract, verbatim):**

> either warranted , with a model-independent, replayable proof, or withheld , with the missing evidence identified

**Mechanism:** We already abstain with reason codes. The one delta: make the withheld record name the specific missing document/field, not just a reason class, so a reviewer can act on it.

**Expected benefit:** Promotes an existing safeguard (abstain.py) from a verdict to an actionable gap; matches the paper's 'withheld, with the missing evidence identified'.

**Cost / bloat risk:** Additive field on the abstain record; ~15 LOC. No risk.

**Verdict:** **ALREADY COVERED** — evidence: `../supervisor-prep/adverge/abstain.py:1-20 (abstain decision with reasons + confidence + signals, logged to provenance/abstain.jsonl); ../supervisor-prep/adverge/grounding.py:1-16 (deterministic grounding report)`

#### M16 · 169845 Reciprocal Wireheading Undermines Alignment Properties in Multi-Agent LLMs Evaluations — REJECT

**Product:** `supervisor`  
**Paper:** [Reciprocal Wireheading Undermines Alignment Properties in Multi-Agent LLMs Evaluations](https://neurips.cc/virtual/2026/169845) — Vayk Mathrani, Saif Ur Rehman, Ahmad Shaker, Thao Pham

**Claim (abstract, verbatim):**

> models can receive favorable grades from a peer even when they score poorly on the task

**Mechanism:** Not adopted as a mechanism: we do not train on peer grades and have no reward loop where a grader's score becomes an optimization target.

**Expected benefit:** n/a (would only matter if we optimised against the grade).

**Cost / bloat risk:** Adding a peer-grade integrity check would be a new surface for a failure we do not have.

**Verdict:** **REJECT** — evidence: `supervisor-prep scores artifacts against task-anchored criteria (../supervisor-prep/adverge/abstain.py, ../supervisor-prep/adverge/grounding.py); grep found no peer-grade-to-reward path`

#### M17 · 169852 You Won't Believe This Click: Content Rewriting for Agentic Choice — ADAPT

**Product:** `job`  
**Paper:** [You Won't Believe This Click: Content Rewriting for Agentic Choice](https://neurips.cc/virtual/2026/169852) — Tianyi Jin, Zirui Wang, David Chan

**Claim (abstract, verbatim):**

> higher target selection can reflect unsupported rewrites rather than better content

**Mechanism:** Treat posting text as potentially optimised for the screening agent: add a manipulation-risk flag (urgency/superlative/agent-directed phrasing) and require each high score to quote the posting span it rests on. Cap the weight a single rewritten span can carry.

**Expected benefit:** Protects the job pipeline from being steered by content written to attract agents; the evidence-quote requirement also makes the evaluation auditable.

**Cost / bloat risk:** A heuristic list plus a quote field on the existing rubric output; ~40 LOC, no new surface. Risk: false flags on genuinely enthusiastic postings — report the flag, do not change the score automatically.

**Verdict:** **ADAPT** — evidence: `../job-search/prompts/job-evaluation-framework.md:1-15 scores five weighted dimensions and asks for citations but has no source-manipulation guard; the pipeline scores model-emitted judgement`

#### M18 · 169867 Learning When to Plan: Efficiently Allocating Test-Time Compute for LLM Agents — ADAPT

**Product:** `study`  
**Paper:** [Learning When to Plan: Efficiently Allocating Test-Time Compute for LLM Agents](https://neurips.cc/virtual/2026/169867) — Davide Paglieri, Bartłomiej Cupiał, Jonathan Cook, Ulyana Piterbarg, Jens Tuyls, Edward Grefenstette et al.

**Claim (abstract, verbatim):**

> always planning is computationally expensive and degrades performance on long-horizon tasks, while never planning further limits performance

**Mechanism:** Do not plan before every study step: gate planning on item difficulty and novelty (a deterministic predicate over topic mastery and question novelty), and log when planning was skipped. Keep the plan-optional path rather than a planner mode.

**Expected benefit:** Saves planning tokens on the many easy items while keeping planning where it measurably helps; replaces 'always on' with a predicate, so it removes cost instead of adding a mode.

**Cost / bloat risk:** ~25 LOC in the study stage dispatcher plus a recorded skip reason. Risk: the difficulty threshold needs calibration from existing attempt logs.

**Verdict:** **ADAPT** — evidence: `../exam-prep/study-prep/adverge/stage_modes.py:1-16 lets a stage inherit the run mode but has no difficulty-conditioned plan/skip decision; ../exam-prep/study-prep/adverge/stages.py:1-20 is a fixed ordered stage list`

#### M19 · 169885 Studying Without a Syllabus: Task-Agnostic Environment Preprocessing — ADAPT

**Product:** `study`  
**Paper:** [Studying Without a Syllabus: Task-Agnostic Environment Preprocessing](https://neurips.cc/virtual/2026/169885) — Vinay Samuel, Varun Ursekar, Vijay S Kalmath, Apaar Shanker, Veronica Chatrath, Yuan Xue

**Claim (abstract, verbatim):**

> studied artifacts reduce the test-time sampling needed to reach a given score

**Mechanism:** Build study artifacts (topic index, worked-example scripts, procedural guidance) once, before practice, from the ingested corpus, and measure test-time attempts saved per artifact. Do not spend more study budget per run when the artifact is already good.

**Expected benefit:** Reframes prep as reusable artifacts instead of repeated generation; the paper finds larger study budgets do not reliably help, so this is a cost cap as much as a quality claim.

**Cost / bloat risk:** Reuse the existing ingestion/index outputs; ~1 page of prompt design + a per-artifact hit counter. Risk: an artifact can be wrong and then poisons practice — keep its provenance and a 'stale' flag.

**Verdict:** **ADAPT** — evidence: `../exam-prep/study-prep/adverge/ingest/ and data/ already build a question pool; no artifact-hit measurement exists to show which precomputed material actually saved attempts`

#### M20 · 169861 Are Your Agents Ready to Evolve? Assessing Evolution-Readiness in Agents Through Paired Safety and Utility Scoring — ADAPT

**Product:** `research/exam`  
**Paper:** [Are Your Agents Ready to Evolve? Assessing Evolution-Readiness in Agents Through Paired Safety and Utility Scoring](https://neurips.cc/virtual/2026/169861) — Nimet Beyza Bozdag, Tharindu Kumarage, Lisa Bauer, Tong Wang, Pradeep Natarajan, Dilek Hakkani-Tur et al.

**Claim (abstract, verbatim):**

> matched cold and evolved conditions to isolate how evolution changes subsequent behavior

**Mechanism:** When a lesson/memory store changes, run a paired cold (store off) and warm (store on) arm on the same task stream, and report the delta with its sample size. We already have the ablation machinery; this adds the memory arm as a named control.

**Expected benefit:** Tells us whether the memory/lesson store earns its context cost, which is our main memory-bloat risk. The paper's finding that a single injected memory dominates self-written ones is a warning against trusting self-written lessons.

**Cost / bloat risk:** One more arm per campaign (2x cost on that campaign) and a report field. No new surface. Risk: cost; run it on a sample, not every campaign.

**Verdict:** **ADAPT** — evidence: `adverge/research/ablation.py:54 (full-factorial planner), :194 (retrieval_ablation_plan) exist and are reused; no memory-on/off arm is defined`

#### M21 · 169848 GEPA-Curator: Curated Learning for Self Improving Agents — ADOPT †

**Product:** `research`  
**Paper:** [GEPA-Curator: Curated Learning for Self Improving Agents](https://neurips.cc/virtual/2026/169848) — Zack Yu, Nicholas Lee, Lakshya A Agrawal, Luca Manolache, Matei A Zaharia, Michael Mahoney et al.

**Claim (abstract, verbatim):**

> task curation, which filters out tasks that are likely to provide noisy or unreliable learning signals, and prior success retrieval, which selectively retrieves past successful trajectories for a task and provides them as additional context to the prompt optimizer

**Mechanism:** Before lessons feed the next round, curate: drop tasks whose failure is attributable to harness/infrastructure noise rather than the agent's behaviour (we can detect this: the verification result already separates runnable_invalid from wrong), and attach the last successful trajectory for the same task as context instead of only failures.

**Expected benefit:** Our lesson capture already computes a deterministic confidence from verification scores; curation reuses those signals to stop learning from noise, which the paper argues can be actively harmful.

**Cost / bloat risk:** ~50 LOC in learning/lesson_capture.py plus one retrieval hook; no new UI. Risk: curation that filters too much starves learning — keep the rejected list visible.

**Verdict:** **ADOPT** — evidence: `adverge/learning/lesson_capture.py:1-60 captures lessons with a deterministic confidence but no task-curation predicate and no prior-success retrieval (grep 'curat' finds only provider catalogs)`

#### M22 · 169886 Ouroboros: A Self-Developing Coding Harness with Reviewed Core Evolution — REJECT

**Product:** `all`  
**Paper:** [Ouroboros: A Self-Developing Coding Harness with Reviewed Core Evolution](https://neurips.cc/virtual/2026/169886) — Anton Razzhigaev, Andrei Gritsaev, Andrey Kaznacheev, Nikita Dragunov, Temurbek Rahmatullaev, Roman Yampolskiy et al.

**Claim (abstract, verbatim):**

> guardrails must remain authoritative under evolutionary pressure

**Mechanism:** Not adopted. Ouroboros needs a harness that rewrites its own tools and core while the guardrails sit outside anything the LLM can edit; our equivalent scope is the whole engine.

**Expected benefit:** n/a at our scale; the useful lesson is already reflected in our freeze/invariant discipline.

**Cost / bloat risk:** Large: a self-modifying runtime plus a reviewed-commit pipeline and its safety argument. New surface, new failure mode, no measured need.

**Verdict:** **REJECT** — evidence: `research repo already treats FREEZE-1/INVARIANTS as non-editable (e.g. adverge/architecture/invariant_gate.py:1-10); nothing asks for self-modifying core`

#### M23 · 169844 A Self-Improving Rubric-Generation Agent for Machine Learning Paper Reproduction — REJECT

**Product:** `all`  
**Paper:** [A Self-Improving Rubric-Generation Agent for Machine Learning Paper Reproduction](https://neurips.cc/virtual/2026/169844) — zheng zhang, Dewei Feng, Kefei Wang, Ruijie Xi, Balakrishnan Varadarajan

**Claim (abstract, verbatim):**

> The selected agent is frozen before evaluation on papers held out from optimization

**Mechanism:** Not adopted now. It is a real mechanism (validation-gated self-improvement of a rubric policy) but it requires a held-out rubric corpus, an optimization loop and a frozen evaluation split for every rubric we own.

**Expected benefit:** Potentially better rubrics (MAE 0.128->0.094 on PaperBench), but only on a domain with many labelled papers.

**Cost / bloat risk:** A new optimization campaign plus held-out labelling for each rubric family; violates the 'no new modes' constraint and is the largest bloat item in the corpus.

**Verdict:** **REJECT** — evidence: `../job-search/prompts/job-evaluation-framework.md and ../exam-prep/prompts/audit-question-pool-prompt.md are hand-authored rubrics; no rubric optimizer exists in any repo`

---

## 5. What we should NOT copy

Each item is a class of corpus work that would add surface, a second runtime, or a new mode for no measured need. This is the anti-FOMO list, not a dismissal of the papers.

1. **Replacing our harness with a research harness.** JAZ (169828), Prime Agent (169802), Ouroboros (169886), MemAP (169830), VideoHarness-RSI (169833) and Life-Harness (169827) are excellent *harness* papers, and that is exactly why we must not adopt one: we already have a harness, a stage matrix, receipts and freeze invariants. Adopting a second runtime is the single largest bloat item in the corpus and would invalidate `docs/ARCHITECTURE.md`. Read them for ideas (M1, M2 are the two worth taking); do not port them.
2. **New multi-agent topologies.** CATS (169884), TANGO (169865), CrewForge (169897), Mos'ka (169875), Spine-Branch (169799), Co-Coder (169892), MACU (169877) and UnitBoost (169891) all report gains, but the controlled papers in the same corpus explain where the gain comes from: **decomposition plus per-subtask retrieval and retrieval/caching**, not agent count (169814), and **no resolved correctness gain from recursive delegation** at 6–12× the tokens (169850), with 90.3% sibling-patch line conflicts (169850) and a control showing the plan-with-one-context arm is as accurate (169814). Our swarm family is single-writer and depth-capped; adding topologies is a new orchestration surface. Take the two negative/cost results (M9), not the topologies.
3. **Training-time mechanisms.** Behavior Cue Reasoning (169849), LoRA-switching as a tool (169870), AskR/RLVR (169873), CAFE (169817), DAC (169883), RLPE (169822), OpenMLE (169807) and Habitats (169855) need weight updates or training data. Out of scope for all five products and a new dependency chain if attempted.
4. **New benchmark/environment builds.** NetHack+ (169831), PostTrainBench0 (169872), SAEScientist-Bench (169881), FrontierSmith (169805), Interphyre (169846), ForkAudit (169823), EvoAudit (169861), BoLeBench (169882) and AIM (169836) are evaluation *products*. We do not need a new eval surface; we need cheaper measurement on what we already run. Where we do need a control (M20), we reuse the existing ablation planner rather than import a suite.
5. **Organization-theory position papers implemented as code.** Steward Meta-Agents (169810), The Cognitive Firm (169813), the enterprise taxonomy (169888) and the managerial-repair paper (179730) are useful *vocabulary* for why gates exist — we cite them in comments, not in a new subsystem. The one concrete idea in 179730 (protect dated evidence from a meta-agent rewriting it) is already structurally covered by append-only ledgers and content-hashed receipts (`adverge/ledger/state_manager.py`, `adverge/assurance/receipt.py`).
6. **A prompt-optimizer zoo.** GEPA-Curator (169848), NPO (169820), breadth-vs-depth (169821), Meta-Delta (169898), AutoTTS (169809), RLPE (169822), minibatch effects (169819) and GEPA+GRPO composition (169889). We do not currently run a prompt optimizer; adding one is a new mode. The only takeaway worth code is the *curation filter* (M21) applied to lessons we already capture. Note also 169889: GEPA returned its seed program unchanged in 12/12 math cells — an optimizer can be a no-op with a large invoice.
7. **Peer-grade / reward coupling machinery.** Reciprocal wireheading (169845), reward-hacking propagation (169801) and reward-model papers assume an optimization loop where a grade becomes a reward. We have no such loop; the integrity checks would be a surface for a failure we do not have. (169801's context-hygiene point is small enough to take as M13.)
8. **Rubric self-improvement loops.** 169844's validation-gated rubric policy is real (MAE 0.128→0.094) but needs a held-out labelled paper corpus and an optimization campaign per rubric family. Largest bloat item after a new harness; rejected for now (M23).
9. **New observability panels.** Several papers would naturally become dashboards (Elo-per-token curves, pathology counts, telemetry information rate). We take the *statistics* (M1, M7, M8) and write them into existing run records; a new panel is a new surface and is rejected on principle.
10. **Any proposal whose only form is a new mode or a new button.** No row in §4 requires one. If a future mechanism cannot be expressed as a record field, a gate, or a prompt change, the default is REJECT.

---

## 6. Limits of this extraction

**Reading coverage.** 98 of 101 papers were read at abstract level only. Full text was retrieved for 8 papers (169885, 169827, 169828, 169848, 169860, 169871, 169879, 169880) and the mechanism/gate sections were read for 3 (169879, 169880, 169848). 169859's arXiv HTML was unavailable. No claim in §2 or §4 depends on a section I did not read: every §4 quote is from the abstract, machine-verified. If a paper's abstract overstates its result, this document repeats the abstraction honestly rather than the full-text truth.

**Inaccessible PDFs.** All 100 OpenReview PDFs are behind a Cloudflare 403 that was confirmed with a single attempt and not retried. There is therefore no submission-level full text for the 87 papers with no arXiv preprint found. Where the abstract is the only evidence, §2 says so by construction (the one-line claim is the abstract's claim).

**arXiv coverage.** 14 of 33 queried titles were found. The lookup used exact-title matching at ≥0.82 similarity; a differently-titled preprint would be missed, so "not on arXiv" is not claimed anywhere. 8 of the 14 were retrieved; the other 6 are recorded above but were not fetched, because their abstracts already carried the mechanism the mapping needed.

**Corpus identification.** 101 unique papers is derived from 107 links minus 6 placeholder events. If the workshop later adds a paper list not linked from the page, this corpus would not contain it; the page was fetched once, on 2026-12-04.

**Theme assignment.** Single-label and made by this analysis. Borderline cases worth knowing: 169869 (Verifier Gap) is tagged VERIF but is equally EVAL; 169841 (Aggregate Evidence) is tagged SAFETY though it is a telemetry-design paper; 169860 (Continual AutoResearch) is tagged MEM but is also RSI; 169804 and 179730 are tagged ORG although both contain concrete mechanisms. A different tagger could move ±2 papers between adjacent themes without changing any conclusion in §4.

**Product-coverage claims.** "ALREADY COVERED" was verified by reading the cited module. "Not found" (the basis of ADOPT/ADAPT) is grep-level absence over `adverge/` plus a read of the nearest module — e.g. there is no section-read telemetry in the research repo, but I did not audit every GUI route. Absence claims are weaker than presence claims and are written as such.

**Not verified.** The workshop's own acceptance statistics, review scores, camera-ready status and the six oral talks' slides were not consulted. The workshop page says poster sessions contain "50 papers"; it in fact lists 50 and 51 entries including the 6 placeholders — the 101 figure is the reconciled count, not the page's claim.

---

*End of extraction. 101 papers, 11 themes, 23 candidate mechanisms: 4 ADOPT, 14 ADAPT, 2 ALREADY COVERED, 3 REJECT.*
