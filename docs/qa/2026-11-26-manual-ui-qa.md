# Manual UI QA — 2026-11-26

## Scope

Actual Chromium (Playwright 1.65, Chromium 156) against the **source** services,
not the installed packages:

- Research `http://127.0.0.1:8594`
- Coding `http://127.0.0.1:8766`
- Job Search `http://127.0.0.1:9185`
- Supervisor Prep `http://127.0.0.1:9187`
- Study Prep `http://127.0.0.1:5173` (Vite client; API on `:5000`)

## Results — Research

| Check | Result |
|---|---|
| Unique pages opened from the shipped navigation | **16** |
| Page errors (console/pageerror) | **0** |
| Failed requests | **1 expected SSE abort** |
| API GET smoke | **35 GET routes: 34 × 200, 1 × 400** |
| Broken images / guide anchors | **0** |
| Generated reference | `features.json`, `REFERENCE.md` and `reference.html` present; `--check` passes |
| Dropdown / tab / theme / help | visible controls exercised; no page error |
| Font audit | no actionable outlier after excluding off-screen skip links and checkbox/radio controls |

## Fixed in this pass

- The automatic research trigger used the full task text **after** the curated
  references were appended. A reference title containing "research" therefore
  launched the deep-research loop for a simple AC task and ran past 180 s.
  `run_pipeline` now records `_operator_task` before the handoff/references and
  `pre_generate(trigger_text=...)` decides from that text.
- `swarm_solo` ignored its own ceiling: it spawned the whole eligible pool and
  ran three rounds when `agent_membership.max_rounds=3`. `PhasePlan.max_agents`
  is now declared (`solo` 1, `sidekick` 2, `relay` 3) and `max_rounds` is a
  ceiling, not a suggestion.
- A completed non-selecting plan had no final artifact. It now writes
  `tasks/<id>/final/stage_output.md` from the winner draft; a recovered
  substitute draft is used when the first cell was lost.
- The shipped `dsh` harness command was bare `dsh`, which exits 1 with
  `--profile <name> is required`; the coding harness already used the headless
  form. The research command is now `dsh --profile headless`, and the roster
  conformance test pins it.

## AC-mode output matrix (simple prompt)

| Mode | Agents used | Seconds | Final artifact |
|---|---|---:|---|
| `swarm_solo` (default pool) | dsh | 5.9 | yes |
| `swarm_solo` | hermes | 7.6 | yes |
| `swarm_relay` | hermes, omp, dsh | 8.8 | yes |
| `swarm_convergence` | hermes, omp | 12.0 | yes |
| `swarm_sidekick` | hermes, omp | 11.1 | yes |
| `swarm_verifier` | hermes, omp, dsh | 17.0 | yes |

All five non-sequential modes produced `final/stage_output.md`; the one-agent
solo is the cheapest and fastest, the verifier is the slowest, and the others sit
between them. Sequential now also writes `final/stage_output.md` from the
winner/last produced step; a no-change chain keeps status `no_improvement` but
still exposes the answer the user asked for.

## Notes and limits

The external harness still has its own latency and can fail; the run now
records a recovery draft and a final artifact rather than ending with no output.
The 180 s residual from the earlier pass is closed for the tested modes.

The browser pass is reproducible with the source services and the generated
reference gate:

```bash
python3 scripts/user_guide_contract.py --check
python3 -m pytest tests/test_user_guide_contract.py -q
```

The generated reference proves the surface inventory and link integrity; the
narrative guide and screenshots remain hand-authored.

## Follow-up: packaged guide is now a menu surface

- Research :8601; header Guide -> `/docs/user-guide/`; 200 for `index.html`, `user-guide.pdf`, `USER-GUIDE.md`, `REFERENCE.md`; PDF 20 pages, cover + narrative + reference.
- The guide page links the printable PDF, Markdown narrative and Markdown reference; no filesystem path is required.
- Browser QA used real Chromium/Playwright against the source service; the packaged `.deb` was extracted separately and its `user-guide.pdf` opened with PyMuPDF to prove the bytes are readable.

