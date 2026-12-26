# Stage matrix QA — 2026-11-24

**Build:** 9.10.35 checkout, PART 401. **Server:** `python -m peerforge.cli
serve --headless --port 8594` (the installed 9.10.35 service owns 8593).
**Browser:** Chromium via Playwright, headless.

## Measured interaction

| check | result |
|---|---|
| matrix visible after `/modes` | yes |
| rows | Synthesis, Entailment judge |
| judge before AC for utilities | disabled, `Off · AC for utilities` |
| judge after AC for utilities | enabled, 7 options (inherit + 6 ported modes) |
| cost before (Convergence) | Synthesis `3 calls`; judge blank because off |
| choose Synthesis Solo | Synthesis `1 call` |
| choose judge Convergence | `3 calls per candidate` |
| horizontal overflow at 1440×900 | false |
| horizontal overflow at 900×900 | false |
| computed text sizes on the page | 9, 10, 13, 14, 16, 21 px only |
| stage label / select / cost / submit | 10 px / 10 px / 9 px / 10 px |

The stage select keeps the one control grammar: 26 px high, `4px 24px 4px
8px` padding, `--pf-fs-small` text. The label and cost are `--pf-fs-small` and
`--pf-fs-micro`; no fallback size is present.

## Evidence

- `stage-matrix-1440.png`
- `stage-matrix-900.png`

## Limits

This is a UI interaction check, not a provider run. It proves the matrix changes
the request values and prints the cost it will send; it does not prove a model
quality lift. The fixed-set stage evaluation is still open.
