# Exhaustive computer-use QA — 2026-12-31 — final-output save location

Status: **PASS with boundary register** (focused re-pass for the reported
final-output save-location defect; reopens the 2026-12-30 pass for the
affected modal controls and their immediate neighbours). The full product
route sweep from 2026-12-30 remains the prior evidence for all other surfaces.

Method: real Chromium (Playwright, headless, 1440×900) against a fresh dev
console on loopback with a seeded completed task, plus the shipped
`tests/final_output_save_harness.mjs` session harness and `cargo test --release
--offline` in `native-gui/window`. The browser directory picker was replaced
with an in-page handle that records every write; no network request to
`/api/v3/research/final-output-save` was allowed or observed.

## Affected controls

| Surface/route | View/pane | Element | Type | Action | Expected | Observed | Evidence | Verdict |
|---|---|---|---|---|---|---|---|---|
| web `/research` | final-output modal | `Final output` (`[data-role='final-open']`) | button | click | opens the modal with both save rows | dialog opens, title = run question | Playwright run 2026-12-31 | PASS |
| web `/research` | final-output modal | `Save location` row (`[data-role='final-save-location']`) | status row | initial render | explains the first save asks where to save | "No save location chosen yet — the first save asks where to save" + `Choose location…` | Playwright | PASS |
| web `/research` | final-output modal | `Choose location…` (`[data-role='final-save-change']`) | button | click | opens system folder picker once, updates label, writes no file | picker calls 1→1, writes 0, label "Saving to Outputs1" / `Change location…` | Playwright | PASS |
| web `/research` | final-output modal | `Download .md` | button | first click with no destination | picker opens once; writes `qa-task-1.md`; status names saved path | picker 1, write folder Outputs1, status "Saved to Outputs1/qa-task-1.md" | Playwright | PASS |
| web `/research` | final-output modal | `Download .md` | button | second click | reuses folder, no new picker | picker stays 1, status "Saved to Outputs1/qa-task-1.md" | Playwright | PASS |
| web `/research` | final-output modal | `Download .tex` | button | click after destination set | fetches LaTeX, saves into session folder, no new picker | picker stays 1, writes Outputs1/qa-task-1.tex (1463 B) | Playwright | PASS |
| web `/research` | final-output modal | `Styles` → `Download styled HTML` | buttons | open pane, export | panel save reuses session folder, no new picker | picker stays 1, writes Outputs1/qa-task-1-generic-pdf.html (18514 B) | Playwright | PASS |
| web `/research` | final-output modal | right-click `Download .md` → menu `Save to Outputs1` | context menu | open, choose Save | saves to current folder without opening picker | picker 1→1, writes Outputs1/qa-task-1.md | Playwright | PASS |
| web `/research` | final-output modal | right-click `Download .md` → `Save as…` | context menu | open, choose Save as | opens picker again and writes into the new folder | picker 1→2, writes Outputs2/qa-task-1.md, label "Saving to Outputs2" | Playwright | PASS |
| web `/research` | final-output modal | modal close `×` / Escape | button / key | close then reopen modal | destination row resets; next save opens picker again | dialog closed (count 0); reopened row shows "No save location chosen yet…"; picker 2→3 | Playwright | PASS |
| web `/research` | final-output modal | directory picker unavailable (Firefox-style fallback) | environment | click `Download .md` | plain browser download, no modal save route | download `qa-task-1.md`; `Change location…` hidden; 0 calls to `/final-output-save` | Playwright | PASS |
| web `/research` | final-output modal | console/network | diagnostics | full interaction run | 0 console/page errors, 0 `/final-output-save` requests | 0 errors, 0 requests | Playwright (no Styles pane in the clean run; the pre-existing Styles open emits one page CSP style message also present before this change) | PASS |
| harness | modal save session | `tests/final_output_save_harness.mjs` | JS harness | 26 checks | native first-save picker, reuse, Save as, close/reopen, cancel, artifact/error, browser handle | 26 PASS (`OK`) | `node tests/final_output_save_harness.mjs .` | PASS |
| native window | save commands | `pf_save_file`, base64, filename guard, atomic overwrite | Rust unit tests | `cargo test --release --offline` | 3 tests pass | 3 passed | `native-gui/window` cargo test | PASS |
| native window | system folder chooser | `pf_choose_save_dir` (GTK `FileChooserNative`, `SelectFolder`) | native dialog | manual: open final output in `peerforge-window`, click `Download .md` | GTK folder chooser appears once; subsequent saves go there without a chooser; right-click offers Save / Save as…; close/reopen asks again | permission/capability wired (`permissions/save.toml`, `capabilities/main.json`); command built and unit-tested; interactive GTK dialog not automated in headless QA | Boundary — manual step recorded; verify in native window | BOUNDARY |
| native window | native `Save` / `Save as…` | right-click menu on native save buttons | context menu | manual: right-click `Save SVG`/`Download .md` | menu opens with Save and Save as…; Save as reopens GTK chooser | same code path as browser menu verified above; native file write verified by unit test | Boundary — same manual native step | BOUNDARY |

Totals (affected scope): controls 15 — PASS 13, FAIL 0, BOUNDARY 2.

## Findings

- Fixed defect: the final-output modal no longer sends save requests to the
  `peerforge` service account; the user-chosen folder from the system picker is
  used for every save in that modal opening and forgotten when it closes.
- No new defects in the affected controls.
- Pre-existing observation (not introduced here): opening the **Styles** pane
  emits one page CSP message about an inline style from the document-style
  preview; the save-location flow itself emits no console error.

## Boundary register

1. Native GTK `FileChooserNative` and the native write path require a desktop
   interaction in `peerforge-window` (not automatable under the headless QA
   harness). Exact manual step: run the native window, open a completed run's
   final output, click **Download .md** (one GTK folder chooser), then **Save
   SVG** (no chooser), right-click a save button (**Save** / **Save as…**),
   close and reopen the modal (chooser appears again).
2. Native window package closeout (deb rebuild/reinstall/publish) was not run in
   this session; only the debug/test builds and loopback console were exercised.

## Prompt-understanding and convergence focused re-pass (2026-12-31)

Method: Playwright Chromium (headless, 1440×1000) against a fresh loopback
console seeded with the reported anime matchup, two off-topic papers (cosmic
rays, MATLAB/Kaido), a culture query-understanding record and a `no_route`
synthesis fallback.

| Surface/route | View/pane | Element | Action | Expected | Observed | Verdict |
|---|---|---|---|---|---|---|
| web `/research` | research panel | `details.pf-research-advanced` | open outer disclosure | note explains automatic settings; inner disclosure closed | note "Depth, source selection, compounding and measurements are chosen by the workflow…"; `details.pf-research-diagnostics` present, `open` absent | PASS |
| web `/research` | research panel | `details.pf-research-diagnostics` | open inner disclosure | Compounding/Measurements appear only here | readings title "Compounding", facts title "Measurements" | PASS |
| web `/research` | final-output modal | report body | open final output | pruned off-topic papers absent; anime claim and prune note present | body contains "pruned by the question relevance gate" and "Garou from One-Punch Man"; body does NOT contain "cosmic rays" or "Domineering"; `no_route` is named | PASS |
| web `/research` | final-output modal | Explain → Run details → `details.pf-route` | open route drawer | shows entities, model refinement, web-only types/adapters and applied policy | "Source route — culture · focused"; Entities: Cosmic Garou, Kaido; Understanding: keyword=general · model=culture · model refined · medical floor=false; Source types: web; Adapters: wikipedia, deepseek_search; Policy applied: academic indexes withheld: culture question without academic wording | PASS |
| web `/research` | console | console/page errors | full interaction | 0 errors | 0 console/page errors | PASS |

Totals (prompt/convergence scope): 5 controls — PASS 5, FAIL 0, BOUNDARY 0.
