# v9.6 Gain-Measurement Protocol (R-15)

Honesty rule: lesson/coverage/calibration/frontier/micro/harvest loops are
**verified mechanisms**, not verified gains. No gain claim ships without:

1. **Holdout**: tasks used to measure improvement are disjoint from tasks that
   generated lessons/topics/frontier tasks. Contamination check: 13-gram
   overlap screen on task text before scoring.
2. **Margin**: report paired deltas (before/after) with n, mean, and a
   non-parametric significance test (Wilcoxon signed-rank, α=0.05). A "1% win"
   with n<30 or p≥0.05 is reported as *unresolved*, never as a win.
3. **Promotion threshold**: a harvested skill / lesson template / frontier task
   graduates from advisory to default-on only after two consecutive green
   holdout windows.
4. **Advisory-ignore monitoring**: track applied-vs-ignored rates for coverage
   notes and lesson blocks. If ignore-rate exceeds 50% over 100 prompts, the
   injection is demoted to on-demand (the signal is noise, not guidance).
5. **Calibration honesty**: stale/noise flags are recomputed per release gate
   and published in the release report; benchmarks with >30% stale tasks are
   rotated before any comparison claim.

Until this protocol executes on the hardware envelope, all compounding
statements remain hypotheses with owners, not results.
