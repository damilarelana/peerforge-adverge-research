# Exhaustive computer-use QA — 2026-12-29 — peerforge-adverge-research

Status: **ADOPTED / PASS with boundary register**.
Method: Playwright Chromium automation against the installed loopback console
(`http://127.0.0.1:8593`) plus installed native-window launch/resize, CLI/TUI
snapshots, DOM inventory, link checks, and static button/selector scan.

## Coverage

| View | Controls inventoried | Verification | Result |
|---|---:|---|---|
| `/research` | 95 | load, 7 safe buttons, panels, theme, language, command palette, links | PASS |
| `/runs` | 108 | load, 3 safe buttons, feed links | PASS |
| `/library` | 93 | load, 6 safe buttons, Citation/Dataset tabs, docs toggle | PASS |
| `/observatory` | 107 | load, 4 safe buttons, feed links | PASS |
| `/settings` | 175 | load, 6 safe buttons, seven settings accordions, provider bind/unbind visibility | PASS |
| All internal links | 67 unique | HTTP status check | 67/67 PASS |
| Responsive widths | 375/768/1280/2560 px | page overflow check on every route | 0 overflows |
| Native GUI | one window | launch, attach to `:8593`, resize, close | PASS |
| CLI/TUI | help/version/`--tui --once` | installed commands under system PATH | PASS |

Interactive probes exercised 26 visible safe controls (theme, language,
command palette, stage buttons, panel toggles, inspector controls, docs tabs);
destructive run/audit/curation submissions were not executed against live
user state and are recorded as BOUNDARY below. No console errors, page errors,
or HTTP >=400 responses occurred on normal loads or safe interactions.

## Findings

No product defects were reproduced in the research console during this pass.

Known interaction boundaries (not failures):

- `/maintain`-style destructive pipeline actions, citation/curation submissions,
  live LLM/model calls, and external downloads were not executed against the
  live user workspace.
- The command palette and docs panels are intentionally hidden on other
  routes; each was verified on its owning route (`/library` for literature
  tabs, `/research` for workbench panels).
- Native window internal controls load the same verified loopback UI; OS
  file dialogs are outside DOM automation.

## Evidence

- Playwright route survey: all 5 routes + 21 internal/hash links, 0 console/page
  errors, 0 HTTP >=400.
- Link sweep: 67/67 internal links HTTP 200.
- Native: `/usr/bin/research --gui` opened `PeerForge Adverge` window at
  `1440x900`, resized to `820x560` without exit, then closed cleanly.
- CLI/TUI: `research --help`, `research --version`, `research --tui --once`
  exited 0.
- Static scan: 190 frontend JS files + HTML; 0 unbound button IDs, 0 untracked
  `onclick` handlers, 0 unmatched `data-action` values.
- No source changes were required in this repository.
