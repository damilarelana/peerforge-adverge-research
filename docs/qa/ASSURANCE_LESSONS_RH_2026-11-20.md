# Assurance lessons from the RH/Lean claim — what PeerForge should adopt

**Date:** 2026-11-20 · **Status:** input analysis + implemented hardening (see PART 377)
**Sources:** Levent Alpöge's `remark.pdf` / announcement (claim of an RH/GRH proof, Lean-only —
the assistant named in the announcement is historical attribution, not a runtime
dependency of anything in this tree; "formalized without assumptions", artifact at `alpo.ge/lean.tar.gz.part01…14`);
A. M. Masullo, *The Music of the Primes* (background method); Scientific American
(2026-11-20); Clay Mathematics Institute RH page; the Lean/Zulip discussion points supplied
by the operator (Comparator, paranoid mode, `con-*` kernels, export files checked on a
second machine). The PDFs are archived under `design/specs/archive/improvement-plans/`.

**We do not claim the proof is correct, and this document does not verify it.** What follows
is about the *assurance architecture* such a claim forces, and which parts of it PeerForge
can adopt without new dependencies.

## 1. What the claim actually ships

An independent scan of the published Lean tarball (joined from 14 parts; 239,275,554 bytes;
sha256 verified against the published value) found:

| Fact | Measured |
|---|---|
| formal files | **175,187** `.lean` files, 17,374,215 lines |
| trust tokens | **0** disallowed declaration tokens (`sorry`, real `axiom`, `admit` tactic, `native_decide`, `implemented_by`, `unsafe`, `opaque`, `skipKernelTC`, `ofReduceBool`); the only `axiom`-shaped hits were the `section Axiom` / `end Axiom` labels, not declarations |
| comments | **0** comment-only lines in the whole artifact |
| kernel-bypass markers | 277 `kexactB` occurrences across 50 files and 2 `addDecl` calls (kernel still checks; WARNINGs, not blockers) |
| pinned toolchain | Lean `v4.33.1`, Mathlib rev `0df444a3…` (lake-manifest) |
| final statements | `src/Main.lean`: `theorem riemannHypothesis : RiemannHypothesis` (Mathlib's definition) and Dirichlet-L variants |
| axiom receipts | 4 `#print axioms` calls in 2 files, **none for the main theorem** |
| build artifacts | no `.olean`/`.lake` — a checker must be able to rebuild from source and pinned deps |
| scope | ζ and Dirichlet L only — no Dedekind/other L-functions, so "Dirichlet-GRH", not full GRH/ERH |
| status | announcement only; no paper/referee; Scientific American reports it compiles; Clay still lists RH unsolved |

This is exactly the shape a verification system should be able to reason about: an artifact
exists, a statement exists, a toolchain is pinned — and the remaining questions are
*statement fidelity*, *dependency closure*, *independent replay*, and *who checked the
checker*.

## 2. The lessons (condensed from the full synthesis)

1. **Informal idea is a roadmap, not a proof.** Only the formal artifact is checkable;
   prose that says "complete" is not evidence.
2. **No hidden axioms.** "Without assumptions" must be mechanical: no `sorry`/`axiom`/
   `native_decide`/`unsafe`, and the assumption list must be declared.
3. **Kernel bypasses exist and are legal-looking.** Elaboration-bypassing tactics mean the
   kernel is the only check; record them explicitly rather than pretending the scan is enough.
4. **Statement fidelity is a first-class gate.** The formal goal must be the actual theorem
   (Mathlib's `RiemannHypothesis`), not a renamed/weakened variant; a hand-read receipt is
   required because no checker can know intent.
5. **Pin everything.** Toolchain, dependency revisions, tactic libraries. "Latest" makes a
   verification unreproducible.
6. **Independently replay the check** in a fresh environment; do not trust a sandbox or a
   build cache the generator could have touched.
7. **Prefer a second checker/comparator.** Two kernel designs that agree are stronger than
   one; a checker that cannot run is `unavailable`, not "agreed".
8. **Re-check on another machine / clean export** so the generator's environment is not part
   of the trust base.
9. **Require axiom/assumption receipts for the *final* theorem**, not only intermediate lemmas.
10. **Dependency closure**: everything imported must be in-artifact, or pinned and declared;
    an unchecked external dependency is a hole.
11. **Don't trust the generator's summary.** Read artifacts; hash them; bind verdicts to hashes.
12. **A changed artifact invalidates a verdict**; a verdict may only be downgraded.
13. **Scope must match the claim** (here: ζ/Dirichlet only, not full GRH/ERH).
14. **Calibrate confidence to checked-not-asserted**; "compiles" is not "correct".
15. **Adversarial hidden-assumption hunt**: circularity, weakened hypotheses, renamed lemmas.
16. **Human comprehension gap is a risk**, not a footnote — a 17M-line unread artifact needs
    machine-checkable receipts and an expert-readable statement.
17. **Community/independent verification is the actual endpoint**; the system should publish
    artifacts and receipts, not a conclusion.
18. **Trust is layered**: statement → artifact → dependency → checker → kernel → hardware.
    Each layer must be declared; none may be assumed silently.

## 3. What PeerForge already had (and what it lacked)

Existing, real: exact-match claim/source binding, hypothesis freeze, fresh-tree tamper
re-runs with SHA-256 record chains, grader mutation gate, spec copy-drift audit, honest
`unavailable` reporting, conformance/lint/continuity gates. Missing: any formal-artifact
manifest, statement-fidelity receipt, independent re-check receipt, second-checker hook,
toolchain manifest, dependency-closure audit, or explicit hidden-assumption hunt. The spec
also named `adverge/proof/proof_adapter.py` and `adverge/subsystems/verification_suite.sh`
in research, which do not exist there (they are coding-only or stubs) — a spec-vs-tree
hole this wave registers rather than hides.

## 4. What this wave implements (additive, no new dependencies)

`adverge/assurance/` (stdlib-only) with:

| Module | Guarantee | Honest limit |
|---|---|---|
| `proof_manifest.py` | scans a formal artifact for named trust tokens and records toolchain pins + axiom receipts | token scan is not a correctness proof; comments stripped, semantics not analysed |
| `statement_fidelity.py` | freezes the requested statement and refuses a changed/weakened declaration | cannot judge whether the frozen statement is the *intended* one; a human/owner decision |
| `artifact_provenance.py` | binds a verdict to file hashes and downgrades on change | hashes prove identity, not truth |
| `toolchain_manifest.py` | records checker/toolchain/dependency pins or says `unavailable` | absent tools stay unavailable, never invented |
| `recheck.py` | two independent fresh-copy runs must agree | not a second machine unless one is configured |
| `second_checker.py` | optional comparator: two checkers agree/disagree/unavailable | no comparator configured → `unavailable`, never `agree` |
| `dependency_audit.py` | classifies imports as in-artifact / pinned-external / unchecked | declared-but-unpinned externals remain a named hole |
| `hidden_assumptions.py` | structured BLOCKER/WARN findings for axioms, kernel bypasses, missing receipts | heuristic; a clean report is evidence of absence of these classes, not of truth |

A `python3 -m adverge.assurance <artifact-dir>` report makes the result machine-readable and
exit-coded. The normative record is **PART 377** in the v9.10 specification.

## 5. Queued next wave (deliberately not claimed as done)

1. Install a Lean checker + Mathlib cache and replay the published artifact through
   `recheck.py`/`second_checker.py` on this machine (needs network + >1.4 GB build; not
   available in this session).
2. **DONE (pre-PART-379 slice, 2026-11-21): wire `assess()` into the run pipeline as a
   config-driven gate for proof-shaped tasks, with the verdict written beside the run.**
   `adverge/assurance/pipeline_gate.py` (`apply_assurance_gate`,
   `resolve_assurance_config`) is called once from
   `adverge/pipeline/entry.py::run_pipeline` after `_dispatch` and before
   `post_task_observe`; the config block is documented in `docs/assurance.md`
   (`adverge/config/validator.py::validate_assurance_block` validates it; unknown keys
   are ignored) and env `PEERFORGE_ASSURANCE` is the environment override below the
   config. PART 379 closed the deferred operator surface this paragraph used to name:
   `peerforge research run --assurance` forces the gate on for that run and
   `--no-assurance` forces it off (one mutually exclusive flag pair, exit 2 if both are
   passed); absent, the gate follows the config, then `PEERFORGE_ASSURANCE`, then
   default off. The flag is the run override the gate documents, the AC branch hands it
   to `run_pipeline`, the deep-research branch (which never enters `run_pipeline`)
   applies the same gate to its summary, and a blocked result exits 1; the operator
   page is `docs/assurance.md` (also rowed in the README docs list). Default-off: no
   config block means no `assurance` key and no report, byte-identical runs. When
   enabled it
   scans `assurance.artifact_subdir` (default the task dir) with the existing
   `proof_manifest.scan`; no formal source is the honest `no_formal_artifact` state
   (never `clean`, never blocked); otherwise `assess()` runs and
   `<task_dir>/assurance_report.json` is written atomically and
   `result["assurance"] = {state, verdict, blocked, report_path, reasons,
   residual_trust, …}` is attached. Under `assurance.strict` (default true when
   enabled) a `findings`/`failed` verdict on a proof-shaped result is `blocked: true`
   and downgrades the run status to `failed` (an existing failure status is never
   re-labelled); non-strict records the verdict without blocking. Gate exceptions never
   escape the entry: they are recorded as `state: "error"`, blocked only when strict
   **and** formal sources were already found (fail-closed), and never for a config
   error or a scan that failed before the proof shape was proven. The gate is a
   pipeline *wiring* of the lexical checks only — it is not Lean replay and not
   correctness; see the honest limits in `docs/assurance.md`. Tests:
   `tests/assurance/test_pipeline_gate.py` (32),
   `tests/test_assurance_gate_pipeline.py` (11, through `run_pipeline` and
   environment/config enablement) and `tests/test_assurance_gate_cli.py` (16, the
   PART 379 flag precedence, both run surfaces, the blocked exit code and the doc
   rows).
   The ExecuGraph/ledger write named in the original item is deliberately not claimed:
   the report beside the task directory plus `report_sha256` is the receipt this slice
   ships.
3. ~~Add a real Comparator/`con-*`/nanoda adapter and cross-machine receipt exchange.~~ **Done in part:** portable receipts (`adverge/assurance/receipt.py`), a standalone second-host verifier (`scripts/verify_assurance_receipt.py`) and isolation-hardened re-check (bwrap when available, honest fallback) ship; the Comparator toy run is recorded in `docs/qa/LEAN_REPLAY_2026-11-21.md`, and an actual different-host execution remains an operator step because it needs different hardware/kernel.
4. **DONE (generator-contract slice, 2026-11-21): require `#print axioms <main theorem>`
   from generators by contract and refuse "no-axioms" claims without it.**
   `adverge/assurance/generator_contract.py` provides `PROOF_RECEIPT_MARKER`,
   `parse_axiom_receipts` (parses Lean's `'foo' depends on axioms: [a, b]` /
   `'foo' does not depend on any axioms` output, including wrapped lists, and keeps
   malformed receipt-shaped lines under `unparsed`), `contract_text(main_theorem)`
   (the exact instruction block: emit `#print axioms <theorem>` plus its verbatim
   output, never a weaker claim) and `require_receipt` (a proof-shaped artifact with
   no receipt **output** for the declared main theorem is a blocker; a receipt for
   another theorem does not satisfy it; `sorryAx`/`Lean.ofReduceBool`/
   `Lean.trustCompiler` are blockers; with a supplied expected statement the artifact
   must declare exactly one theorem with that name whose frozen statement hash
   matches). Wired into `adverge/assurance/pipeline_gate.py` behind
   `assurance.require_axiom_receipt` (default off; `assess()`'s existing line check
   kept), and into the GENERATE prompt via
   `adverge/runner/prompts.py::contract_text` injection when
   `session_config["main_theorem"]` / `assurance.main_theorem` declares one (absent =
   byte-identical prompt; non-proof tasks receive nothing). Tests:
   `tests/assurance/test_generator_contract.py`; docs: `docs/assurance.md`
   ("Generator axiom-receipt contract"). Honest limit: the check is lexical — it
   proves the artifact *text* carries the receipt, not that it was produced by a
   checked run, and a receipt is not a proof of truth.
5. Extend the same receipt model to the coding harness's PROOF surfaces, and to any external
   prover/fuzzer/solver artifact.
