# Local typed decisions (Glance) — policy

**Verdict: optional, perceptual only. Not a general local decision model, not a Jev replacement.**

Glance 2.0 can answer `box`, `choice`, `yes/no` and `score` questions about an
image or text with calibrated probabilities. It is useful only where the state is
a **rendered image** (or image + text) and the question is perceptual.

## Use in this repo

- G2/G3/G8 rendered-frame QA; final-output artifact visual acceptance

## Never use for

- source routing, conjecture truth, AC approval, security, code correctness

Existing deterministic gates remain authoritative. Glance cannot allow/deny a
run, authorize a tool, change consent, prove a claim, or replace code tests.
Its output is advisory and must show model/version, confidence, threshold and an
`abstain` state; a human/owner can override.

## Hard constraints

- Weights are **CC BY-NC 4.0**, non-commercial; not bundled, not auto-downloaded.
- Base ~9 GB + adapter ~537 MB; the host RTX 2070 has 8 GB, below the documented
  bf16 path. CPU is ~5.7 s/image. `flash-linear-attention` is a CUDA kernel for
  speed/activations, not a weight-memory fix; the ~9 GB base still must fit.
- `Glance.tiny()` is random and meaningless; never a fallback.
- English only; calibration in-distribution; single box in 2.0; absent-target
  boxes are meaningless.
- Glance-Video checkpoint is not public; no video integration.

The backend-neutral contract is reusable: a smaller candidate (mini-Jev,
Qwen3-VL-2B, Apache-2.0, reported 7.4 GB peak) can replace Glance without changing
the plan. It is not selected until a bake-off on rendered artifacts and a real
RTX 2070 VRAM/latency test; no accuracy parity is claimed. No Glance integration
is present in this repo; the plan/constraints are recorded in the research
handoff §5.12 and `docs/OPEN_GAPS.md` §21.

## Measured shared-engine path (2026-11-30)

`qwen3-vl:2b-instruct` was pulled into the existing Ollama engine and queried with
logprobs: loaded 2.0 GB, 100% GPU, ctx 4096, total 3.6 GB used / 4.1 GB free;
warm ~3.2–3.4 s per image question; first load ~30 s. It fits the 8 GB card with
the existing text models in principle, but concurrent residency and artifact-QA
accuracy are not yet measured. Confidence is overconfident and must be calibrated;
no second engine is required for this path.

## Shared implementation

The backend-neutral decision layer is present at `adverge/decision/`: contract, advisory
policy with abstain, Ollama logprob backend, optional mini-Jev mapping, file-lock
broker, bake-off/calibration and fixed artifact QA. **23 tests pass** in each
repo (`test_decision_policy`, `test_ollama_typed_backend`,
`test_inference_broker`, `test_decision_bakeoff`, `test_mini_jev_backend`,
`test_animation_visual_qa`). No UI is wired yet; no model is downloaded by the
package. Research's path is `adverge/decision`; the four siblings use
`adverge/decision_core` to avoid the coding repo's existing decision namespace.
