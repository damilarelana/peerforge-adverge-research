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
- prose claims, novelty, peer-review acceptance and unexported reasoning are **not** formally proved.

Proposed measures — zero-bypass safety at the commit gate, cost per solved/accepted task against a baseline, and fail-fast speedups with verified caches — remain proposals until a recorded benchmark measures them. Unverified diversity (human review or LLM-as-judge) can produce confident disagreement; deterministic kernel checks are the intended acceptance gate where a formal artifact exists.

## References

- DeepSeek transparency centre: <https://www.deepseek.com/en/transparency/>
- DeepSeek model mechanism and training methods:
  <https://cdn.deepseek.com/policies/en-US/model-algorithm-disclosure.html>
- DeepSeek AI systemic risk management policy summary:
  <https://static.deepseek.com/chat/transparency/a683d4a380e91fbd5582f08ac33b1afc314e51b3d335c5bdf1827cf536498e18.pdf>
- The provider terms that apply to whatever you configure
  (https://platform.deepseek.com/ and the provider's own terms for the other hosted APIs).
