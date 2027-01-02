# AI use and limitations

PeerForge Adverge Research is an operator research console: gather sources, run adversarial research rounds, verify results and keep a library. It orchestrates language models; it does not
train, fine-tune or release one.

## AI-generated content

Every output is **AI-generated and may be wrong, incomplete or misleading**
(hallucination, omission, stale knowledge, paraphrased-but-changed claims). It is
**not professional advice** (medical, legal, financial, academic or otherwise)
and must not be the sole basis for an action. Verify anything that matters before
acting on it.

The product's verification structures (independent judge, deterministic gates,
pattern checks, human review) reduce some failure modes; they **do not guarantee
correctness** and are **not a safety evaluation**.

When the default-enabled auto-provisioned SpecDeck service is connected to a workflow or harness, the local
SpecDeck server reads the experimental files the harness selects and stores
reports in the user's `SpecDeck2` data directory (or the service state
`/var/lib/peerforge-specdeck` for system workflow calls); the server itself makes no
model call. The harness may send what it reads to its configured model provider,
so follow institutional data policy for unpublished or confidential
measurements. This product's status route and Connections card only report
installation paths and readiness; they never read experimental data or start an
analysis. See `docs/SPEC_DECK_SERVICE.md`.

## Intended use

Use it as an operator tool for research, drafting, review and planning under your
own judgement. Not intended for: cyber-attack or other malicious capability
uplift, chemical/biological weapon or harm enablement, mass manipulation or
deception, or fully autonomous operation without a human deciding what to act on.
Do not use it to make high-impact decisions without domain-expert review.

## Providers and channels

- Hosted APIs configured here: deepseek, openrouter, nvidia, amd, token-habour.
- Local open-weight models configured here: none configured.
- Harness CLIs configured here: none configured.

Hosted APIs and CLIs run under their own provider terms, safety filters and
retention rules; prompts and selected context leave this machine for them. Local
open-weight models keep the work on this machine, but they run **without** the
provider's service-layer guardrails (`safeguard-removed` behaviour in the
DeepSeek risk policy's terms), so their outputs can differ from the hosted
version. Provider-specific channels and data flow are listed in
[`PROVIDER_DISCLOSURE.md`](PROVIDER_DISCLOSURE.md).

## Data flow and keys

- Keys are operator-held in `~/.config/peerforge/secrets.env` (mode `0600`,
  outside every checkout); packages carry no key material. See
  [`KEY_SECURITY.md`](KEY_SECURITY.md).
- Task text, prompts, attached material and selected files are sent to whichever
  provider or harness executes a step, within its retention policy. Local
  providers keep them on this machine.
- The product records run artefacts and provider responses under `tasks/` for
  audit and replay; keep that directory private.

## What this product does not do

It does not evaluate model capabilities for harm, run red-team or frontier-risk
assessments, produce risk tiers, estimate safety margins, or replace the
provider's own model card, usage policy or risk-management framework. This
disclosure exists so users know what they are running, not to certify it.

## Verification and trust scope

The longer-term control-plane direction is a kernel-gated agent swarm: humans own the specification, agents may explore in any topology, and exported formal results pass a machine-checked kernel (Rocq4All for Lean/Rocq) before updating trusted state. That is a design target, not a claim about every current output.

What this build does today:

- evidence/citation and paper-provenance gates block or label unsupported claims and malformed evidence;
- the optional assurance gate inspects exported formal artifacts and can block proof-shaped runs under strict policy;
- the Rocq4All client/service is fail-closed for exported Lean/Rocq proof artifacts, with a warm local kernel, token check and cache;
- claim obligations (`adverge/assurance/claim_obligations.py`) check any claim carrying an exported proof artifact through Rocq4All and report claims without one as `unformalized`; a strict claim policy can block them;
- `adverge/assurance/commit_gate.py` records the topology-independent decision before `mode_handoff.finish_result` publishes trusted state (default-off with the assurance block);
- prose claims, novelty, peer-review acceptance and unexported reasoning are **not** formally proved; natural-language intent and specification fidelity remain human/review obligations;
- real screenshots, camera frames and URL screenshots can be recorded with `research capture-asset`/the assets API; recorded media is not generated, and synthetic renders remain labelled `synthetic: true`;
- the AutoSim broker prefers a provisioned external runtime and can fall back to a bounded built-in `local-deterministic` fit/viewer;
- the self-contained 3D player applies deterministic gravity/floor-restitution/damping simulation frames from the recorded contract; it is not a general rigid-body physics engine.

Proposed measures — zero-bypass safety at the commit gate, cost per solved/accepted task against a baseline, and fail-fast speedups with verified caches — remain proposals until a recorded benchmark measures them. Unverified diversity (human review or LLM-as-judge) can produce confident disagreement; deterministic kernel checks are the intended acceptance gate where a formal artifact exists.

## Claim obligations and the commit boundary

`adverge/assurance/claim_obligations.py` reads the task claims (`claims.json`,
`report.json` or `paper_artifacts.json`). A claim with `formal_proof_export` (and
optional `formal_dialect`/`formal_statement`) is checked as exported proof bytes
by Rocq4All; the result is `verified`, `failed`, `unavailable`, `missing`,
`invalid` or `unformalized`. No proof export means no kernel proof — the gate
never upgrades a prose claim to verified. The claim report is attached to
`result["assurance"]["claim_obligations"]` and, under strict claim policy, can
block the run. `adverge/assurance/commit_gate.py` is called by the canonical
pipeline entry before the mode handoff writes the trusted state and records
`result["commit_gate"]` with the allowed/blocked decision.

## Paper-guided exploration

The research loop includes an additive PESTO-inspired (`arXiv:2612.15445v1`)
paper-guided exploration record. It turns retrieved papers into research
dependency graphs and decision tasks, then scores candidate next steps against
rubrics derived from the task's recorded reference evidence. Candidates are
generated from recorded paper context or a caller-supplied model and are always
labeled **unverified research proposals**, not evidence claims or citations.
The paper's model training and rubric-guided RL are not reproduced locally;
this path does not make a candidate true and does not override the existing
grounding gates.

## References

- DeepSeek transparency centre: <https://www.deepseek.com/en/transparency/>
- DeepSeek model mechanism and training methods:
  <https://cdn.deepseek.com/policies/en-US/model-algorithm-disclosure.html>
- DeepSeek AI systemic risk management policy summary:
  <https://static.deepseek.com/chat/transparency/a683d4a380e91fbd5582f08ac33b1afc314e51b3d335c5bdf1827cf536498e18.pdf>
- The provider terms that apply to whatever you configure
  (https://platform.deepseek.com/ and the provider's own terms for the other hosted APIs).
