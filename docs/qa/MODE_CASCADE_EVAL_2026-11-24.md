# Mode-cascade measurement — 2026-11-24

**Question:** “Summarise shelf evidence on caffeine and sleep.”
**Source type:** curated `library` only. **Run mode:** live.
**Engine:** 9.10.34 with PART 399 (synthesis panel) and PART 400 (utility
scope). Three runs, same question, same shelf:

| run | task id | mode | utility | calls | wall time | input / output tokens | sections | accepted | judge |
|---|---|---|---|---:|---:|---|---:|---:|---|
| A | `20261124T021450Z-summarise-shelf-evidence-on-caffeine-and` | Solo | off | 1 | 43.1 s | 747 / 2422 | 3 | 6 | unavailable — `model_truncated` |
| B | `20261124T021550Z-summarise-shelf-evidence-on-caffeine-and` | Convergence | off | 3 | 172.9 s | 2734 / 3058 | 3 | 5 | unavailable — `model_truncated` |
| C | `20261124T021950Z-summarise-shelf-evidence-on-caffeine-and` | Convergence | **on** | 3 | 139.0 s | 2318 / 2995 | 0 | 16 | **ok** — 12 checked, 0 entailed, 10 not entailed |

## What changed with the mode

- Solo made **one** synthesis call.
- Convergence made **three** (two drafts + chair), and its `synthesis.json`
  records `diversity: model` with DeepSeek, AMD and NVIDIA routes.
- In B, the selected candidate was draft-1 (`deepseek-flash`); the AMD and
  NVIDIA candidates were rejected by the existing grounding gate. The mode
  changed the call graph, not just a label.

## What changed with the utility switch

In C, `utility: true` and `utility_route: mode_role`; the entailment judge ran
on the mode's utility role (NVIDIA). The judge returned a usable verdict
(`status: ok`), checked 12 paragraphs and rejected 10 as not entailed. No
candidate passed, so the run published the extractive fallback with
`panel_no_grounded_candidate` — it did **not** publish an ungrounded paragraph.

That is the switch doing its job: it changed the judge route and the gate's
outcome, while the gate remained final.

## Honest conclusion

This is **not** a quality-lift measurement. It is a three-run probe:

- No evidence here that Convergence beats Solo; B had one fewer accepted
  paragraph than A.
- The off-switch judge was truncated on this shelf, which means the off route's
  “ok” sections were not model-entailment-checked. The token/number rule still
  ran.
- Turning the utility scope on made the judge stricter and rejected all
  candidates. That is safer, but it also means the panel needs a better judge
  budget or a better candidate set before it can be recommended as a quality
  upgrade.
- Default remains **Solo**. Do not claim a measured lift from these runs.

## Reproduce

```bash
cd peerforge-adverge-research
printf 'Summarise shelf evidence on caffeine and sleep.\n' > /tmp/caffeine.md
python -m adverge.retrieval.cli run --file /tmp/caffeine.md \
  --mode swarm_solo --source-types library --json
python -m adverge.retrieval.cli run --file /tmp/caffeine.md \
  --mode swarm_convergence --source-types library --json
python -m adverge.retrieval.cli run --file /tmp/caffeine.md \
  --mode swarm_convergence --utility --source-types library --json
```

Read `tasks/<id>/synthesis.json`: `mode`, `panel`, `diversity`, `utility`,
`utility_route`, `entailment.status/reason`, `usage`, `duration_ms`.

## Follow-up — PART 401 (9.10.35)

The judge stage now has a mode pattern: Solo 1, Relay 2, Sidekick 2,
Convergence 3, Verifier 3, Sequential 1 strict judges. The merge requires
unanimity among available judges; true/false is `judge_disagreement` (abstain,
kept as evidence); all false is `not_entailed`; an unavailable judge is named
and casts no vote. The budget reserves synthesis plus judge calls. This does not
reinterpret runs A–C: they remain the evidence that the earlier one-route judge
was truncated. A fixed-set stage evaluation is still required before claiming a
quality lift.
