# The formal-artifact assurance gate

**Status:** implemented in the pre-PART-379 slice (2026-11-21) and given its
operator surface by PART 379: the `research run --assurance` / `--no-assurance`
flags and this page's README row. Additive and default-off; the normative build
record is PART 379 of the v9.10 specification. This document is the
operator/implementer contract for what the code does *today*.

## Trust-model context

The longer-term control-plane design is a **kernel-gated commit boundary**:
humans own the specification, agents may collaborate in any swarm topology,
and exported formal results pass a machine-checked kernel (Rocq4All for
Lean/Rocq) before updating trusted state. This assurance gate is the additive
pre-kernel layer: it scans a formal artifact for statement fidelity, hidden
assumptions, dependency closure and toolchain pins, but it is lexical/static
and does not replay the kernel. Kernel acceptance remains a separate step via
`docs/ROCQ4ALL_SERVICE.md`; neither layer proves arbitrary prose or intent.

`adverge/assurance/` is a stdlib-only library of checks over a formal artifact
(a Lean/Coq/Isabelle/Agda/SMT-LIB/TLA+ source tree). It can scan for named trust
tokens, freeze and compare a claimed statement, audit dependency closure, hunt
hidden assumptions and record toolchain pins. Until this slice it was not wired
into the research pipeline: `assess()` existed and nothing ran it.

The gate is that wiring, and nothing more:

- implementation: `adverge/assurance/pipeline_gate.py`
  (`apply_assurance_gate`, `resolve_assurance_config`)
- call sites: one call in `adverge/pipeline/entry.py::run_pipeline`, after the
  dispatcher returns and before `post_task_observe`, which gates every
  dispatched run including the `--mode swarm_sequential` AC chain; and one in
  `adverge/retrieval/cli.py::_run_task` for the deep-research loop, which does
  not pass through `run_pipeline`, so a `research run` gets the same gate on
  the summary it returns. Early-return paths (for example an unreadable
  configuration, or the pre-dispatch invariant gate) are untouched.
- config validation: `adverge/config/validator.py::validate_assurance_block`
  (also reachable through `validate_config`)
- run override: the `--assurance` / `--no-assurance` flags on
  `peerforge research run` (True/False), the programmatic
  `session_config["assurance"]` API seam they set, and env
  `PEERFORGE_ASSURANCE` for a tree that has not opted in

## What it does

When enabled, for the task directory only:

1. Resolve the configuration (precedence below).
2. Discover formal sources under `assurance.artifact_subdir` (default: the task
   directory) with the existing
   `adverge.assurance.proof_manifest.scan`.
3. Only if at least one readable formal source exists, run
   `adverge.assurance.assess(...)` with the configured claim file, main theorem
   and axiom-receipt requirement.
4. Write `<task_dir>/assurance_report.json` atomically (temp file in the same
   directory, `fsync`, `os.replace`) and attach `result["assurance"]` to the
   run result.

The gate never edits the artifact, never runs a checker/kernel, never touches
the network, and never mutates `result["status"]` **upward**. A run whose result
the strict policy blocks exits 1 from `peerforge research run` for every mode
(the run executed and its verdict was refused, which is not the exit 2 that
means a refusal before the first spawn).

## Configuration

The block is optional. With no block (or `"enabled": false`) and no override,
the gate returns the result unchanged and attaches **no `assurance` key** —
default-off runs are byte-identical to the runs before this slice.

```json
{
  "assurance": {
    "enabled": false,
    "strict": true,
    "artifact_subdir": ".",
    "claim_file": "claim.txt",
    "main_theorem": "main_thm",
    "require_axiom_receipt": false
  }
}
```

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `enabled` | JSON boolean | `false` | Master switch. The gate is off unless this or an override turns it on. |
| `strict` | JSON boolean | `true` when enabled | A `findings`/`failed` verdict on a proof-shaped run is blocking (see "Strict policy"). |
| `artifact_subdir` | relative path string | `"."` (the task directory) | Root of the formal-artifact sources. Must resolve inside the task directory; `..` components and absolute paths are refused. |
| `claim_file` | relative path string or `null` | `null` | UTF-8 text file with the claimed statement, relative to the task directory. Read only after a formal artifact exists. |
| `main_theorem` | non-empty string or `null` | `null` | Declaration name passed to `assess()` for declaration-level fidelity and `#print axioms` receipt matching. |
| `require_axiom_receipt` | JSON boolean | `false` | Passed to `assess()`; a missing `#print axioms <main_theorem>` becomes a hard failure. |

Unknown keys inside `assurance` are ignored and listed in
`resolve_assurance_config(...)["unknown_keys"]`; a key of the wrong type is a
named configuration error. Unknown keys elsewhere in the configuration are not
read, not rejected, and cannot break an existing load.

### Precedence

Highest to lowest:

1. **Explicit run override** — the `--assurance` flag forces the gate on and
   `--no-assurance` forces it off for that run; they are one mutually exclusive
   argparse choice, and passing both is a usage error (exit 2). The flags set
   `session_config["assurance"]` on the in-process call (a boolean; the API also
   accepts a `1/true/yes/on` / `0/false/no/off` string). This is the surface
   PART 379 adds.
2. **`assurance.enabled` in the configuration**, when the key is present.
3. **`PEERFORGE_ASSURANCE`** in the environment, when the configuration does
   not state `enabled` (`1/true/yes/on` enable, `0/false/no/off` disable;
   any other value is ignored). This is the operator-facing override for a tree
   whose configuration never opted in.
4. **Default `false`.**

The flag absent is the common case: it does not force anything, so steps 2–4
decide exactly as before (`config` > `env` > default off). So the environment
can turn the gate on for a tree that has not opted in, but never against an
explicit `"enabled": false`; only a flag or a programmatic run override can go
against the configuration, because the operator spoke for that run.

## States

| `result["assurance"]["state"]` | When | `blocked` | `status` mutation |
| --- | --- | --- | --- |
| *(no key)* | default off | — | none |
| `disabled` | an explicit run override turned the gate off (`--no-assurance`) | `false` | none |
| `no_formal_artifact` | enabled, but no readable formal source under the artifact root | `false` | none |
| `clean` | `assess()` returned `clean` | `false` | none |
| `findings` | `assess()` returned `assumptions_present` | `strict` | strict only, see below |
| `failed` | `assess()` returned `failed` | `strict` | strict only, see below |
| `error` | the gate itself could not complete | strict **and** formal sources were found | strict fail-closed only |

`verdict` is the raw `assess()` verdict (`clean`, `assumptions_present`,
`failed`) and is `null` for `disabled`/`no_formal_artifact`/`error`.

A clean result is evidence of specific absences, never of truth. The attached
`residual_trust` and the report's `not_checked` list state the limits: the scan
is lexical, no kernel replays the export, no Comparator runs, no build is
accepted, and a single-host receipt is not cross-machine reproduction.

## Strict policy

`strict` defaults to **true when the gate is enabled**.

- `findings` or `failed` on a **proof-shaped** result (formal sources were
  found) blocks: `result["assurance"]["blocked"] = true`.
- The run status is set to `"failed"` only when it is not already a
  failure/refusal status (`failed`, `error`, `blocked`, `refused`, `aborted`,
  `cancelled`, `interrupted`, `halted`). An existing failure keeps its status;
  the gate records `blocked: true` and a `downgrade_reason` explaining why the
  status was not re-labelled. `downgraded` is `true`/`false` accordingly.
- A successful result with **no** formal artifact is never mutated (it is not
  proof-shaped), and a non-strict run records `findings`/`failed` with
  `blocked: false`.
- The gate never upgrades: it cannot turn a `failed` or `error` verdict into
  `clean`, and it does not remove another component's failure status.

### Gate errors

An exception in the gate (invalid configuration, a crashing scan or
`assess()`, an unwritable report, an escaping configured path) never escapes
`run_pipeline`: it is recorded as `state: "error"` with `verdict: null`. The
documented blocking rule is:

- `blocked: true` only when `strict` is true **and** formal sources were
  already found (the run is proof-shaped), in which case the strict failure
  policy above applies (fail closed: an unverifiable proof-shaped run fails).
- `blocked: false` otherwise: a non-proof result, a non-strict run, a
  configuration error before any scan, or a scan failure that never proved the
  proof shape. The reason list says which of these applies.

A configuration error is reported even when the malformed block would have
resolved to disabled; it never blocks because no artifact was assessed.

## The report

`<task_dir>/assurance_report.json` is written only when a verdict exists
(`clean`/`findings`/`failed`). It is deterministic apart from `generated_at`
(UTC timestamp): keys are sorted, lists come from the library's sorted scans,
and the artifact root is recorded relative to the task directory. The report
carries the full `assess()` report under `"assess"` plus:

```json
{
  "schema_version": "adverge.assurance.pipeline_gate/1",
  "generated_at": "2026-11-21T00:00:00Z",
  "state": "findings",
  "verdict": "assumptions_present",
  "blocked": true,
  "strict": true,
  "artifact_subdir": ".",
  "artifact_sha256": "…",
  "sources_found": true,
  "config": {"claim_file": null, "main_theorem": "main_thm",
             "require_axiom_receipt": false},
  "reasons": ["Main.lean:4 uses disallowed trust token 'sorry'"],
  "residual_trust": ["…"],
  "assess": {"schema_version": "adverge.assurance/1", "verdict": "assumptions_present", "…": "…"}
}
```

No machine paths, environment values or configured secret names are written:
absolute task-directory prefixes are redacted to `.`, the configured paths are
stored relative, and nothing from the process environment is recorded. The
run-result attachment keeps at most 20 reasons (`MAX_RESULT_REASONS`); the
report keeps all of them. `report_sha256` in the attachment is the SHA-256 of
the exact report bytes, so a verdict can be bound to the file it came from.

Attached shape:

```python
result["assurance"] = {
    "state": "findings",
    "verdict": "assumptions_present",
    "blocked": True,
    "report_path": "tasks/<task_id>/assurance_report.json",
    "reasons": ["Main.lean:4 uses disallowed trust token 'sorry'"],
    "residual_trust": ["…"],
    "strict": True,
    "artifact_subdir": ".",
    "report_sha256": "…",
    # only when blocked:
    "downgrade_reason": "assurance gate blocked a proof-shaped run: …",
    "downgraded": True,
}
```

## Claim obligations and the commit gate

`claim_assurance.enabled` and `claim_assurance.require_formal_claims` enable
`adverge/assurance/claim_obligations.py` over the task's claim records. A claim
with `formal_proof_export` (relative to the task dir) is checked against the
Rocq4All kernel; a claim without one is `unformalized`. The report is attached
as `result["assurance"]["claim_obligations"]` and can block under strict policy.
The canonical pipeline entry calls `adverge/assurance/commit_gate.py` before
`mode_handoff.finish_result`, recording `result["commit_gate"]` with
`allowed`/`blocked`; a blocked proof result cannot mark the handoff completed.

## What this is not

- **A lexical scan is not a proof.** `clean` means the named trust tokens and
  kernel-bypass markers are absent from the scanned source text and the
  configured statement/receipt checks line up. It is not kernel acceptance,
  build success or mathematical correctness.
- **No Lean replay.** Queued item 1 (install a Lean checker and replay the
  RH artifact) remains queued; the gate cannot invoke a checker by itself.
- **No Comparator / cross-machine receipt.** Queued item 3 remains queued.
- **Proof-shaped detection is by formal-source presence**, not by task
  category or a model's claim: any task directory that happens to contain a
  `.lean`/`.v`/`.thy`/`.agda`/`.smt2`/`.tla` file is proof-shaped when the gate
  is enabled, and a task that calls itself a proof but ships no formal source
  is reported as `no_formal_artifact` rather than failed.
- **This is default-off.** The suite asserts that a default run gets no
  `assurance` key and no report file.

## Tests

- `tests/assurance/test_pipeline_gate.py` — states, strict/non-strict policy,
  claim/receipt paths, crash path, report determinism and path/secret hygiene.
- `tests/test_assurance_gate_pipeline.py` — the integration through
  `run_pipeline` (disabled byte-identical result, enabled states, status
  downgrade, config-driven enablement, environment override).
- `tests/test_assurance_gate_cli.py` — the PART 379 operator surface: the
  parser's one-of-two flag, absent-is-`None`, the override handed to
  `run_pipeline`, the same gate on the deep-research summary, the precedence
  (flag > config > env > default off), the blocked exit code, and this page's
  README row.

## Portable receipts and second-host verification

A run that checked a formal artifact can emit a **portable receipt**
(`adverge.assurance.receipt`): artifact file list + SHA-256 map + tree digest,
checker identity/command/exit/verdict, toolchain pins, statement-fidelity hash,
axiom receipts, a host fingerprint (hash only), and a self-integrity
`receipt_sha256` over the canonical payload. The receipt never contains the
artifact bytes or secrets.

**Isolation-hardened re-check.** `isolated_recheck(...)` runs the checker inside
bubblewrap when it is available: fresh empty `HOME`/`TMPDIR`, read-only system
directories, only a writable *copy* of the artifact at `/work`, and no network
unless `allow_network=True`. The report records `isolation.used`/`kind`
(`bwrap` or `fresh_copy`) and never claims isolation it did not have. A mutated
copy, a changed hash, a timeout or a non-zero exit is fail-closed.

**Moving a receipt to a second host** (the step that still needs different
hardware/kernel):

```bash
# on the checking host
python3 -m adverge.assurance.receipt /path/to/receipt.json --artifact-dir /path/to/artifact
cp receipt.json artifact.tar.zst /media/usb/        # artifact + receipt
# on the second host (no import of this repo required)
python3 verify_assurance_receipt.py receipt.json --artifact-dir ./artifact
```

The standalone verifier re-hashes every file, checks the self-hash and the
verdict evidence, and exits 0/1/2 (ok/mismatch/usage). A different host proves
the result is not tied to one machine's filesystem or process state; it does
**not** prove the checker is sound, the statement is the intended one, or the
mathematics is correct. Same-host bwrap isolation is reproducibility evidence,
not cross-hardware reproduction: only an actual second host (different kernel
and toolchain binaries) closes that layer.

## Generator axiom-receipt contract

The open item "generators are not yet contractually required to emit
`#print axioms <main theorem>`" is closed by
`adverge/assurance/generator_contract.py` (additive; stdlib-only, no new
dependency). It has three parts.

**1. The instruction — `contract_text(main_theorem)`.** The exact block a
generator receives. It names the main theorem and requires the generator to
emit `#print axioms <main_theorem>` in the final artifact together with the
verbatim output of running it, in one of Lean's two console forms:

```
'<theorem>' depends on axioms: [<comma-separated axiom names>]
'<theorem>' does not depend on any axioms
```

The block states explicitly that a command line without its output, a receipt
for another theorem and a prose "no axioms"/"axiom-free" summary are weaker
claims and are refused, and that the receipt is evidence about the reported
axioms, not a proof of correctness.

**2. The parser — `parse_axiom_receipts(text)`.** Parses Lean's standard
`#print axioms` console output (including an axiom list Lean wrapped over
several lines) into `{theorem, axioms, line}` records, records emitted
`#print axioms <name>` commands separately, and keeps receipt-shaped lines it
could not parse under `unparsed` with a line number and a reason rather than
dropping them. It executes nothing; a placeholder example copied from the
contract is recorded as unparsed, not as a manufactured receipt.

**3. The check — `require_receipt(main_theorem, artifacts, ...)`.** Over a
directory, a text file, a `path -> text` mapping or `(path, text)` pairs:

- no parsed receipt **output** for the declared main theorem is a blocker; a
  bare `#print axioms main_thm` command line is not a receipt (the precise
  reason says so);
- a receipt for another theorem never satisfies it;
- a receipt reporting `sorryAx`, `Lean.ofReduceBool` or `Lean.trustCompiler`
  is a blocker (a declared, per-call-overridable disallowed set); ordinary
  Mathlib axioms such as `propext`, `Classical.choice` and `Quot.sound` are
  allowed and reported;
- when the caller supplies the expected statement (`claim_file` through the
  gate, or `expected_statement=` directly), the artifact must declare exactly
  one theorem/lemma with that name and its frozen statement hash must match
  (`statement_fidelity.freeze`/`verify`); duplicate declarations, a missing
  declaration, a non-theorem declaration and a changed statement are blockers;
- it returns `{ok, receipts, missing, blockers, reasons, unparsed, statement,
  ...}` and does **not** fail a non-proof-shaped artifact set: the contract
  applies to proof-shaped tasks, and the gate calls it only after a readable
  formal source was found.

### Wiring

**Pipeline gate.** With `assurance.require_axiom_receipt: true`, the gate keeps
`assess()`'s existing `#print axioms` line check and then runs
`require_receipt` over the same artifact root, passing the claim file (when
configured) as the expected statement. A contract blocker is folded into the
gate's reasons and forces `state: "failed"` (so the strict policy blocks it);
the raw `verdict` remains the `assess()` verdict, i.e. `verdict: "clean"` next
to `state: "failed"` means "the lexical assessment was clean, the contract was
not". The written report gains a `generator_contract` object (receipts,
missing, blockers, statement) and the run attachment carries a compact summary
under the same key. With the requirement off — the default — the contract never
runs: no report key, no attachment key and no prompt change.

**Prompt.** `adverge/runner/prompts.py::generate_prompt(..., main_theorem=...)`
appends `contract_text(main_theorem)` to the GENERATE prompt, outside the
quoted task block and before `OUTPUT`. The engine resolves the declaration with
`declared_main_theorem(cfg, session)` — `session_config["main_theorem"]`
first, then `assurance.main_theorem` — and also passes it to recovery spawns.
Absent or blank, the GENERATE prompt is byte-identical to the prompt built
before this contract existed, and non-proof tasks declare no main theorem so
they receive no contract. CRITIQUE and REVISE prompts are unchanged.

### What a clean contract does and does not mean

A passing contract means the artifact *text* carries a receipt-shaped
`#print axioms` output naming the declared main theorem, that the output does
not report a declared disallowed axiom, and (when a statement was supplied)
that the declaration's canonical statement matches the expected statement. It
does **not** mean the receipt was freshly produced, that the command was
executed, that the artifact built, that a kernel accepted it, or that the
theorem is true. A pasted or invented receipt is indistinguishable from a real
one by this lexical check; only independent replay (`adverge.assurance.recheck`,
`adverge.assurance.second_checker`) binds the output to a checker run, and only
a second host closes the reproduction layer. **A receipt does not prove the
theorem**, and "no axioms" is a claim the receipt can support or refute — not
by itself a proof of correctness.

Tests: `tests/assurance/test_generator_contract.py` (parser cases, contract
text, missing/foreign/disallowed/clean receipts, statement hook, gate
integration and prompt injection).

