# Console QA — 2026-11-23 (PART 398)

A real-browser pass over the packaged console's five destinations, all eighteen
built surfaces and the research composer. The browser was headed Chromium
(Playwright 1.64.1) on the two-monitor desktop; every screenshot is a page
capture, so a second window on either monitor cannot hide the subject. The
server was the checkout's own `gui/backend/main.py` on `127.0.0.1:8593`.

## Viewports and load

| viewport | research | runs | library | observatory | settings |
|---|---|---|---|---|---|
| 1920×1080 | ok | ok | ok | ok | ok |
| 1600×1000 | ok | ok | ok | ok | ok |
| 1365×768 | ok | ok | ok | ok | ok |
| 1100×800 | ok | ok | ok | ok | ok |
| 900×700 | ok | ok | ok | ok | ok |
| 760×700 | ok | ok | ok | ok | ok |

`ok` is `document.documentElement.scrollWidth <= window.innerWidth + 1` for the
destination. No destination produced horizontal overflow.

## Navigation and theme

| check | result |
|---|---|
| header destinations | five, one active; a click loads the destination and its first built surface |
| command palette | Ctrl+K opens; filter `settings` returns Settings, Configuration, Developer experience, Deployment, Provider matrix; Enter navigates to `/settings` |
| rail filter | `obs` on Research → `0 of 7`; Escape → `7` |
| deep links | `/research/sources`, `/settings#matrix-config`, `/observatory#architecture` open the named surface, not the hub |
| theme cycle | auto → dark → light → auto; `data-theme` and `localStorage.pf-theme` agree; light body `#f4f4f7`, panel `#ffffff`; dark body `#0e1113` |
| locale | English → Français → English; header, rail, hub, composer note; the mode labels keep the server's `Swarm · …` family |
| panel toggle | Docs, Scheduled compaction, Collaboration, Admission, Chaos, DX hide and restore their body |

Screenshots: `research-light.png`, `research-dark.png`.

## Research composer and AC modes

The simplest shelf-only question was used for every mode:
“What do the shelf papers say about caffeine and alertness?” (the first run also
used “Does aspirin reduce fever?”). Only the `library` source type was selected
so the measurement is not a network benchmark.

| mode | phase | elapsed | report.md | claims.json | synthesis.json | verification_result.json |
|---|---|---|---:|---:|---:|---:|
| `swarm_solo` | completed | 20.9 s | 7,618 | 13,052 | 4,930 | 19,321 |
| `swarm_convergence` | completed | 24.9 s | 7,236 | 13,395 | 4,502 | 19,422 |
| `swarm_relay` | completed | 20.9 s | 7,404 | 13,395 | 4,838 | 19,416 |
| `swarm_sidekick` | completed | 20.9 s | 8,028 | 13,394 | 5,468 | 19,418 |
| `swarm_verifier` | completed | 24.9 s | 7,319 | 13,394 | 4,625 | 19,418 |

Every run wrote the five artifacts and the post-run workbench rendered the
investigation tree, the findings and the evidence file list. The mode is stored
in `research_request.json`; the research loop itself is the same deterministic
three-round retrieval for all five in-run modes; synthesis now follows the
selected mode panel. The composer shows the panel plan beside the control.

`swarm_sequential` was submitted with the two-harness order `opencode, pi`.
The chain refused with:

```json
{"status": "failed", "error": {"code": "E_SEQ_DIRTY_TREE", "count": 6,
 "message": "the operator tree is dirty (6 path(s)); commit or stash before launching a chain"},
 "steps": [], "spawned_harnesses": 0, "branch": null}
```

The refusal is correct: the QA tree carried the six modified frontend files.
The UI printed `Run … · failed`, the status route carried the same code, and no
worktree or branch was created. Screenshot: `sequential-dirty-tree.png`.

After the changes were committed (`9019f1e`, tree clean) the same composer was
run again with the same `opencode, pi` order and a trivial task:

| step | harness | seconds | decision | diff |
|---|---|---:|---|---|
| 1 | opencode | 6.35 | no_change | no files changed |
| 2 | pi | 12.65 | no_change | no files changed |

The chain returned `no_improvement`, `steps: 2`, `spawned_harnesses: 2`,
`skipped_harnesses: 0`, `winner: null`, and wrote `result.json`, `seq.json`,
`session.jsonl` and one worktree per step under the task directory. The operator
tree stayed clean. Screenshot: `sequential-clean-tree.png`.

A second clean-tree chain was run in a disposable git worktree with a
change-producing task: “Create `qa_chain_probe.txt` containing `hello`; modify
nothing else.” Step 1 (opencode) changed one file, was accepted and kept at
head (`aab95d7`, +1 line). Step 2 (pi) was not needed for the winner.
`peerforge research apply` then fast-forwarded the test branch to `aab95d7`.
`qa_chain_probe.txt` contains exactly `hello`, the worktree is clean, and the
apply receipt is `applied: true`, `apply_method: fast-forward`. The disposable
worktree and its test branch were removed afterward; the operator's `main` was
never touched.

Two composer defects were measured and fixed:

1. A finished chain (`no_improvement`) was treated as live on the next load.
   The submit button read **Inject follow-up** and could not start a run. After
   adding the chain's terminal words, it reads **Ask and run**, and a new run
   starts and follows to `completed`.
2. `/research/sources` left the global inspector on **Ask and run** / surface
   `research`. It now prints **Curated sources** / surface `sources` / status
   `/api/v3/references/stats` and the two declared feeds.

Screenshot: `sources-inspector.png`.

## Matrix and provider records

Before the fix, every matrix select rendered `— none —` while the API reported
`llm: deepseek`; the editor's provider list came only from
`routing_overrides.providers`, which is absent. The payload now merges
`provider_store.records()`. The same panel then offered `amd`, `deepseek`,
`nvidia`, `openrouter`, `token-habour`, with all six cells selected at
`deepseek`.

The write path was measured twice:

| action | response | matrix re-read | config |
|---|---|---|---|
| assign `opencode` → `amd` | 200, `llm: amd` | `llm: amd` | `llm: amd` |
| assign back → `deepseek` | 200, `llm: deepseek` | `llm: deepseek` | `llm: deepseek` |

The first attempt failed differently: the write landed but the same-process
read returned the old value because `load_global_config` caches per path.
`MatrixState.save()` now clears that cache. Screenshot: `matrix-providers.png`.

## Agents decisions

With no active run, the Agents panel's **Pause** button now answers
`Decision not recorded: No active run — start one from Research first.` and
posts nothing. Before the fix it selected `last_run` (a failed chain) and would
have written a pause decision into a finished task.

## Settings

| check | result |
|---|---|
| tabs | five; primary row counts 5 / 5 / 6 / 2 / 2 |
| search `timeout` | 3 of 255 setting rows visible, all three name the timeout |
| search no match | 0 rows, no invented value |
| Advanced | first disclosure opens and closes |
| Discover local engines | 1 of 4 available: `ollama` at `127.0.0.1:11434` with two 4K models; llama.cpp, vLLM and Strata each report connection refused |
| provider records | five rows (`amd`, `deepseek`, `nvidia`, `openrouter`, `token-habour`), keys present, bind controls render |

Screenshot: `settings.png`.

## Sources workspace

| check | result |
|---|---|
| filter `caffeine` | 47 of 2,948 rows shown |
| text upload | 51 B `qa_intake.txt` stored as `file · 51 B · ready` |
| link intake | `https://example.com` fetched; `577 B` body, 171 extracted characters, `unusable`, reason “a page this short is a shell, a login form or a bot wall, not content”; Retry offered |
| select | inspector prints kind, status, extractor, size, added, used-by and the remove/open actions |
| More | Reload shelf, Show removed, Extract patterns |
| cleanup | both QA items removed (two-press confirm) |

## Native window

The Tauri window (`native-gui/window/target/release/peerforge-window`) was
opened against the same `127.0.0.1:8593` server. On this run it landed on the
left monitor at `1440×900`, title **PeerForge Adverge**. The five destinations
render, the composer note wraps to two lines, and no destination overflows.
Screenshot: `native-window.png`.

Native keyboard controls were exercised with `xdotool` (extracted from the
Ubuntu packages into a temporary prefix; no system install): `Ctrl+K` opened the
command palette, typing `settings` filtered it, and Enter navigated to Settings.
Tab focus traversed the page, Space activated the focused **Theme** control and
the frame switched to the light palette, and Enter activated the **Sources &
ingestion** settings tab. Screenshots: `native-palette.png`, `native-light.png`.

Pointer clicks sent through XTest did not reach the WebKit content in this
environment: the pointer moved and the window was active, but a click on the
header left the page unchanged. Native keyboard control is verified; native
pointer control is not. The browser pass above owns the full pointer matrix.

## Type and padding audit

Computed styles were read from the live page, not from the stylesheet. Before
the pass, the five rendered sizes were 9/10/13/14/21 px, but several roles were
wrong:

| element | before | after |
|---|---|---|
| composer field label | 9 px lowercase | 10 px |
| inspector value | 9 px | 10 px mono |
| palette input | 13 px, 9.6/12 px padding, 27.4 px high | 10 px, 4/8 px, 26 px |
| palette location tag | 13 px | 9 px |
| composer status | uppercase inside a badge | 10 px sentence |
| composer Options disclosure | 13 px | 10 px |
| workbench tabs | 2/8 px padding, 24 px | 4/8 px, 26 px |
| settings tabs/search/inputs/buttons | 1.28–6.08 px fractional padding | 4/8 px (selects 4/24/4/8) |

`docs/design_system.md` now states the canonical values (9, 10, 13, 14, 21) from
`gui/frontend/pf-tokens.css`; the old 9.5/10.5/12.5/15 sentence described a
pre-canonical build and is removed.

## How to reproduce

```bash
cd peerforge-adverge-research
PYTHONPATH=. python gui/backend/main.py     # 127.0.0.1:8593
# headed Chromium through Playwright:
python - <<'PY'
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    page = browser.new_page(viewport={"width": 1600, "height": 1250})
    page.goto("http://127.0.0.1:8593/research")
    page.wait_for_load_state("networkidle")
    print(page.title(), page.locator("header").inner_text())
    browser.close()
PY
```

The measured commands for the matrix write are in
`tests/test_part398_console_closure.py`; the complete-copy gate is
`tests/spec/test_complete_copies.py`.
