# Fixed-set Solo vs panel probe — 2026-11-24

This is the smallest fixed set that compares the new panel with the previous
one-call path on the same shelf, not a 100-question quality study. Both
questions use `source_types: ["library"]`; the mode is the only variable.

| question | mode | task | calls | wall | sections | accepted | judge |
|---|---|---|---:|---:|---:|---:|---|
| caffeine and sleep | Solo | `20261124T021450Z-…` | 1 | 43.1 s | 3 | 6 | unavailable — truncated |
| caffeine and sleep | Convergence | `20261124T021550Z-…` | 3 | 172.9 s | 3 | 5 | unavailable — truncated |
| caffeine and alertness | Solo | `20261124T064634Z-…` | 1 | 36.8 s | 2 | 4 | unavailable — truncated |
| caffeine and alertness | Convergence | `20261124T064719Z-…` | 3 | 197.9 s | 3 | 4 | unavailable — truncated |
| every caffeine paper | Solo | `20261124T073752Z-…` | 1 | 24.8 s | 3 | 6 | unavailable — truncated |
| every caffeine paper | Convergence | `20261124T073828Z-…` | 3 | 295.7 s | 4 | 13 | unavailable — network |

## Result

- Convergence made **three** calls instead of one in both rows, so the mode is
  executing a real panel.
- Across three questions it went **down** (6→5), **tied** (4→4) and **up**
  (6→13). That is not a repeatable lift; it is one win, one tie, one loss.
- It cost 4.0×, 5.4× and 11.9× wall time.
- The default judge (DeepSeek) truncated on both questions; the token/number
  rule still ran, but model entailment was unavailable. With the utility scope
  on, the NVIDIA judge did return verdicts and rejected all candidates
  (`MODE_CASCADE_EVAL_2026-11-24.md`, run C), producing the extractive fallback.

## Verdict

No consistent quality lift is established. Default remains Solo. The one large
win (every-paper synthesis) is real but not repeatable on this set; it is not
enough to recommend Convergence by default. The mode ladder is real in
call graph and provenance, but it is not yet a quality ladder. Do not advertise
it as one until a larger fixed set shows a repeatable increase in accepted,
entailed paragraphs at a cost the operator accepts.
