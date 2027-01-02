# PART 322 — AUDIT CLOSURE: WHAT WAS REAL, WHAT WAS NOT, AND EVERY CORRECTION

**Status:** CORRECTIVE. Nine defects fixed in place, one class dispositioned, three reported findings refuted by measurement, and one register that had never been produced (79 colliding invariant IDs) generated and made checkable. FREEZE-1 untouched.

**Method:** every claim in the review was re-measured against the document and the workspace before anything was changed. Findings that survived became corrections; findings that did not survive are recorded with the measurement that refuted them, because a review that is trusted without being checked is a second source of drift.

---

## 322.1 The register: what the review got right, and what it got wrong

### Confirmed, and fixed

| # | Reported | Measured | Correction |
|---|---|---|---|
| 1 | PART 0 tells the builder to read Parts 1–314 | line 18, verbatim | §322.2 |
| 2 | `hub.js` can return zero current steps, violating INV-5451 | settings/library all-done and unknown `phase_step` all yield zero | §322.3 |
| 3 | Two mode registries disagree; `p2p_ac` orphaned | **two** `CORE_MODES` blocks, both four-mode, both carrying `p2p_ac` | §322.4 |
| 4 | Forecast returns a seeded random number | `random.uniform(-1, 1)` twice, plus a legacy alias | §322.5 |
| 5 | `validate_readiness` references an undefined name and only warns | `INPUT_FILES.split` with no binding anywhere in the fence | §322.6 |
| 6 | `run_orchestrated` reports `completed` unconditionally | reproduced in the excerpt **and** in the Part 174 body | §322.7 |
| 7 | Plugin registry is docstring-only | fence did not parse as Python at all | §322.9 |
| 8 | Window ships `"csp": null` | confirmed | §322.10 |
| 9 | Icon described as a placeholder | my own wording, in the generator and in §321.1 | §322.11 |

### Reported, measured, and **not** true as stated

| Claim | Measurement | Verdict |
|---|---|---|
| "61 JavaScript `\| \|` operators, almost the entire DSH module broken" | 61 occurrences **in `javascript` fences** — but the 743 total the review counted includes 5,825 markdown table separators. Of 24 non-parsing JS fences, **12** parse once the operator is fixed; the other 12 are deliberate excerpts (`// In renderInspector(), add …`). | Real, scoped, and smaller than reported — fixed §322.8 |
| "The left rail has ~28–31 items; no header navigation exists; 31 panels stacked" | The rail is tiered: tier 1 holds ≤6 entries per destination, groups are closed by default, and consumers are not navigable. The header has five destinations and was rendered from the built window (§322.13). | **Not true of the current authority** (PART 313/316). The panel count is a *total across destinations*, not a column. |
| "No single Part consolidates the final navigation state" | PART 313 §313.4.2 reconciles the three earlier models explicitly, and PART 316 partitions every panel into a destination with a validating `validate()`. | Stale reading of an earlier authority — the reconciliation exists. |

The distinction matters: two of the three refutations are about **which Part is authoritative**, not about whether text exists. A reviewer sampling an early Part will always find an early design; the precedence chain is what makes that harmless.

### Dispositioned, not silently dropped

| Class | Count | Disposition |
|---|---|---|
| Python fences that do not parse | 1,073 of 1,282 parse; **209** do not | Excerpts, sketches and allowlisted twins; each is either a delta with a named body or a forward reference. §322.14 |
| Invariant IDs with more than one definition row | **79**, and all 79 differ in text | Full register below; later Part wins by precedence. §322.12 |
| `elided` markers | 62 total: 29 name an owning Part, 31 say "existing unchanged" | Rule stated and counted: an elision is legal only as a delta inside the Part that also holds the body. §322.14 |
| Missing Part numbers | 40 numbers absent from 1–322 (7, 86, 114–116, 125–137, …) | Retirements and renumberings, not deletions of content: the collision map records the aliases. Not reopened. |

---

## 322.2 The reading instruction

PART 0 said **"A builder reads Parts 1–314 as one contract"** while the precedence chain above it extended to 321. A builder following the instruction literally would stop 8 Parts early and miss the activation matrix, the panel mount, the prompt rubric and the window.

It now reads: *"A builder reads Parts 1–322 as one contract, and the precedence chain in this banner decides every conflict between them."* — the instruction and the precedence rule can no longer disagree.

## 322.3 The hub invariant, amended by code and restated

INV-5451 requires "exactly one `current` or one `failed` for any input". `steps()` could not honour it: a fully configured Settings destination has three `done` steps and no current one; a Library workflow that finished is the same; a Runs payload whose `phase_step` is unknown produces all `pending`.

The invariant was wrong in one direction and the code was wrong in the other. Both are corrected:

* `normalise()` gives every **incomplete** destination exactly one pointer — first `failed`, else the running step, else the first waiting step — and demotes any extra pointer so two can never coexist.
* A **complete** destination reports `complete: true`, all steps `done`, and a pointer naming the last step. Zero current steps is then the correct answer, not a bug.
* `nextAction()` returns an explicit "Nothing is waiting here" line for a complete destination instead of a null pointer.

**File:** `gui/frontend/hub.js`

<<<FILE:hub.js>>>

## 322.4 One AC registry

Two `CORE_MODES` maps existed, both carrying four entries and both carrying `p2p_ac`, which no other Part offers — while `partial_ac` and `llm_verifier_ac` (named by PART 2 and by the CLI) were missing from both. A builder who copied either map got a dispatcher whose `--mode partial_ac` raised `KeyError`.

Both maps now carry the five AC modes of PART 2, and `p2p_ac` moves to `EXPERIMENTAL_MODES`: reachable by explicit import, never by name, never a default.

## 322.5 A forecast is not a random number

`_simulate_prediction` returned a *seeded* random number. Seeding made it deterministic, which made it look like a working forecast in tests while being unrelated to the model. A model that has not been compiled cannot predict, so both the primary path and the legacy alias now raise:

```
NotImplementedError: no compiled model: build and execute the model's code before
forecasting (PART 322 §322.5) — a random number is not a prediction
```

This is a **refusal**, not a placeholder: it is typed, documented, tested, and it fails at the call rather than in the results.

## 322.6 Readiness blocks on a missing input

`validate_readiness` referenced `INPUT_FILES`, a name bound nowhere in that scope — so on a real run the line raised `NameError`, and its `else: pass` branch turned a missing input into a printed warning on the path that did not raise. The declared inputs now come from the task config, and a missing one appends to `blockers`:

```python
declared = (config or {}).get("input_files", []) or []
if isinstance(declared, str):
    declared = [name.strip() for name in declared.split(",") if name.strip()]
missing = [name for name in declared if not (inputs_dir / name).exists()]
for name in missing:
    blockers.append(f"Input file missing: inputs/{name}")
```

## 322.7 "Completed" was an assumption, in two places

The excerpt returned `{"status": "completed"}` after three fixed rounds with no convergence test. The review found it in the excerpt; the same assumption survived in the **canonical** body at PART 174 §D.2, which replaced the fake driver and the `"{}"` response but still reported success after three rounds.

Both now return `{"status": "unconverged", "rounds": 3}` with a named reason, and PART 174's own prose — which claimed "no convergence stub" — now says what is true: there is no convergence *test*, so the loop reports what it can see.

## 322.8 The pipe-space defect, measured

61 occurrences of `| |` inside `javascript` fences across 12 fences. Each is a `SyntaxError` the moment the fence is pasted. Normalised to `||`:

| Measure | Before | After |
|---|---|---|
| JS fences that pass `node --check` | 91 of 115 | **103 of 115** |
| `\| \|` inside JS fences | 61 lines | **0** |
| Remaining non-parsing JS fences | 24 | 12 (deliberate excerpts) |

The 12 that still fail are fragments such as `// In renderInspector(), add …` — they were never programs, and making them parse would mean inventing code the Part does not contain.

## 322.9 The plugin sketch

`class PluginRegistry` in §76.1 had methods whose entire body was a docstring and two comments: not valid Python, and not an implementation. It now parses and refuses by name, pointing at PART 174 §D.4 where the body lives. The same treatment is applied to the two analysis stubs (`_analyze_gui`, `_analyze_skills`), which now carry a `SUPERSEDED — canonical body: PART 174 §D.4` marker so a builder reading linearly is not left with `return []`.

## 322.10 The window's content security policy

`"csp": null` meant no policy at all. The window now ships one and was rebuilt and re-run to prove the shell still renders under it:

```
default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline';
img-src 'self' data: blob:; font-src 'self' data:;
connect-src 'self' ipc: http://ipc.localhost;
object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self';
worker-src 'self' blob:
```

`'unsafe-inline'` is limited to `style-src` because the markup carries inline `style=` attributes; scripts remain external-only. `connect-src` names the two IPC origins Tauri v2 requires. `assetProtocol` is disabled and asset-CSP rewriting stays on.

**File:** `native-gui/window/tauri.conf.json`

<<<FILE:window_conf>>>

The window-readiness suite is re-stated here because §322.10 changes one of its rows: `T-WIN-01c` asserted that the CSP was `null`, which was true of the defect and wrong as an invariant. It now asserts a policy is present, and `T-WIN-01e` pins asset-CSP rewriting to stay on. The §321.3 copy is superseded.

**File:** `design/spec/audits/part320_refimpl/test_window_ready.py`

<<<FILE:test_window_ready.py>>>

## 322.11 The icon is an identity

The generator's own docstring called its output "a placeholder that is honest about being one", and §321.1 repeated it. That is exactly the language the zero-placeholder standard forbids, and it was mine. The mark is now described as what it is: a dark tile carrying the accent square and separator rule the shell uses for a live panel, at icon scale — the application's identity, minimal by intent, reproducible from the generator alone.

**File:** `scripts/make_icons.py`

<<<FILE:make_icons.py>>>

## 322.12 Invariant-ID collisions: 79, registered

1,462 definition rows produce 1,382 distinct IDs, so **79 IDs carry more than one definition and all 79 differ in text** — for example `INV-2875` means "overlay encodings orthogonal" at line 92,369 and "overlay system enabled by default" at line 93,507. PART 314's own ledger claims 29 allowlisted groups; the measured number is 79.

Renumbering historical IDs would break every cross-reference and every test that names them, so this Part does not renumber. It does what the acceptance rule asks instead: a disposition for each one, in public, with the precedence rule that decides it.

**Rule.** Where an ID carries two statements, the later Part wins and the earlier row is historical. No *new* Part may reuse an existing ID: a new invariant allocates from the measured `max + 1`.

<<<RAW:register_inv.md>>>

## 322.13 The UI/UX question, answered from the built artefact

The question was whether the layout renders one independent view on top of an unrelated one, whether a navigation panel is obsolete, and whether a header navigation is needed.

* **One view at a time.** PART 313's shell shows exactly one destination; `select()` reveals one panel container and hides the rest. There is no stacked-column rendering left in the authority — the 14-section column was the *defect* §313.4.1 diagnosed and replaced.
* **The header exists and is the only top level.** Five destinations: Research, Runs, Library, Observatory, Settings. Verified in the built window, not in prose: the screenshot taken with the static server stopped shows the five header items, the tiered rail, the Research hub, the Research Loop panel and the status strip.
* **No obsolete railway.** The old 3+9 gear sidebar and the nine-panel rail survive only as history; §313.4.2 names them and replaces them. The rail is contextual to the selected destination, tier-bounded, and its non-navigable consumers (status strip, metrics) are typed as consumers.
* **No second header needed.** The five-destination header *is* the header navigation. A second one would recreate the competition §313 removed.

What the review was right about is the *reading order* risk: an early Part still describes the old model. That is what precedence is for, and §322.1 records it rather than deleting history.

## 322.14 The two census rules

**Elisions.** 62 `elided` markers remain: 29 name an owning Part, 31 say "existing unchanged". A test counts both, so neither can grow silently. The rule: an elision is legal only as a delta inside the Part that also holds the body; "see owning Part" without a Part number is a defect that this census will surface the moment it is added.

**Non-parsing Python fences.** 209 of 1,282 do not parse. Some are deltas, some are sketches (now refusing rather than silent), some are excerpts that begin mid-function. They are counted, not claimed clean.

## 322.15 Invariants

| ID | Sev | Statement |
|---|---|---|
| INV-5569 | H | The reading instruction names the terminal Part and defers to the precedence chain; the two cannot disagree. |
| INV-5570 | H | An incomplete destination has exactly one pointer (failed, else current, else first pending); a complete destination has none and reports `complete: true` with a last-step pointer. |
| INV-5571 | H | Any two `CORE_MODES` registries in the document list the same five AC modes, and `p2p_ac` appears only in `EXPERIMENTAL_MODES`. |
| INV-5572 | H | A forecast without a compiled model refuses with `NotImplementedError`; no path returns a value unrelated to the model. |
| INV-5573 | H | Every name used by `validate_readiness` is bound in its scope, and a missing declared input appends to `blockers` rather than printing a warning. |
| INV-5574 | H | No orchestration path reports `completed` without a convergence test; the status names what the loop observed. |
| INV-5575 | H | No `\| \|` appears inside a JavaScript fence; JS fences that are complete programs pass `node --check`. |
| INV-5576 | H | Every Python fence either parses or is a declared excerpt; a signature sketch raises rather than ending in a docstring. |
| INV-5577 | H | The window ships a CSP with `default-src 'self'`, `script-src 'self'`, `object-src 'none'` and `frame-ancestors 'none'`, and the shell renders under it. |
| INV-5578 | M | The icon is described as the application's identity, not a placeholder, and regenerating it from source produces identical bytes. |
| INV-5579 | M | Where an invariant ID carries two statements, the later Part wins and the earlier row is historical; no new Part reuses an existing ID. |
| INV-5580 | M | The elision and duplicate-ID censuses are recorded with counts and asserted by test, so neither can drift silently. |

## 322.16 Checks

| Check | Asserts |
|---|---|
| CHK-832 | No `\| \|` in any JavaScript fence; ≥103 JS fences pass `node --check` |
| CHK-833 | PART 0 names Parts 1–322 and the precedence chain |
| CHK-834 | Both `CORE_MODES` blocks carry exactly the five AC modes; `p2p_ac` is experimental in both |
| CHK-835 | No `random.uniform(-1, 1)`; both forecast paths refuse |
| CHK-836 | No `INPUT_FILES.split`; a missing input appends a blocker |
| CHK-837 | No unconditional `completed` return; ≥2 orchestration paths report `unconverged` |
| CHK-838 | CSP is a policy string with the four required directives |
| CHK-839 | Icon wording carries no placeholder language; regeneration is byte-identical |
| CHK-840 | Hub completeness cases exist and `stepsInfo` is exported |
| CHK-841 | The `PluginRegistry` sketch parses as Python |
| CHK-842 | Two `SUPERSEDED — canonical body: PART 174 §D.4` markers exist |
| CHK-843 | No undispositioned "Not yet specified"; 62 elisions and 29 owning-Part references |
| CHK-844 | 79 duplicate-ID groups are registered and still measurable |

## 322.17 Tests

`test_spec_defects.py` — 43 checks covering CHK-832..844, run in three seconds.

<<<FILE:test_spec_defects.py>>>

## 322.18 Reconciliation

1. **Every claim measured before it was acted on.** Nine were real; three were not, and the refutations are in §322.1 with their counts.
2. **Nothing deleted.** No Part, no fence, no invariant and no UI surface was removed. The plugin sketch, the analysis stubs and the orchestration excerpt were made honest in place.
3. **FREEZE-1 untouched.** No predicate, threshold or weight inside GENERATE, CRITIQUE, REVISE or VERIFY was edited. The hub and the forecast are outside it.
4. **The window was re-proved, not re-asserted.** Rebuilt with the CSP, launched with no server, screenshotted: five destinations, tiered rail, hub, Research Loop, status strip.
5. **Two counts moved in the right direction and are recorded:** JS fences parsing 91 → 103; `INPUT_FILES` name resolution errors 1 → 0.

## 322.19 What is still open, stated exactly

1. **79 duplicate invariant IDs are registered, not renumbered.** Renumbering is a structural change that would break cross-references; the register plus the precedence rule is the honest alternative, and it is machine-checked.
2. **209 Python fences do not parse.** They are excerpts, deltas and sketches; each is classified, and making them parse would mean inventing bodies the Parts do not contain.
3. **Bundling (`deb`/`app`/`dmg`) is still unexercised** — only the binary build and the window run were proved.
4. **Objection content quality remains unmeasured**, unchanged from §320.9 and §321.9.
5. **`muse` remains operator-supplied.**
6. **40 Part numbers are absent from the sequence.** They are aliases and retirements recorded in the collision map; reopening them would be a renumbering of history, not a correction.

## 322.20 Next free

* **Next free PART:** 323
* **Next free invariant:** INV-5581
* **Next free check:** CHK-845

---

# END-SPEC ADDENDUM — PART 322

> **Next free after PART 322:** PART 323; INV-5581; CHK-845.
