# Adversarial code review — audit and hardening

Audited against the ASDLC adversarial-code-review pattern (independent critic session, spec/contract first, structured PASS/FAIL verdict, deterministic backing for negation blindness) and the repository's existing machinery.

## Existing surfaces (kept, not replaced)

- **Reviews:** `adverge/orchestration/patterns.py::review_a_draft` (three critics → synthesis → outside check with coverage retry); `adverge/modes/swarm_verifier.py`; deterministic verification suites.
- **Interactions:** critic/revise loops, no self-critique in `phases/critique.py`, bounded handoffs in `orchestration/system.py::SystemRunner`.
- **Orchestration:** `PatternRunner` parallel workers, fresh call scopes, synthesis, coverage gate.
- **Verification:** deterministic gates, `adverge/integrity/fidelity.py` modal/negation drift checks, integrity receipts.
- **Workflow:** `swarm_reviewer`/`swarm_verifier` acceptance, review queue, `review_a_draft` opt-in via `swarm_phased.pattern`.
- **Topologies:** swarm topology control plane (complete/mesh/federated/dual-branch/ring/star/debate) and review-a-draft fan-out/fan-in.

## Gaps found originally

1. No single spec+diff gate whose deterministic checks are derived from `MUST NOT`/`NEVER`/`DO NOT` clauses; a model-only critic can miss negations.
2. No structured violation contract (`file:line`, contract clause, impact, remediation direction, test requirement) across lanes with moderator deduplication.
3. No explicit fail-closed provenance check that critic sessions are fresh, read-only and distinct from the builder/each other.
4. No harness-neutral review CLI; prior programmatic examples were tied to a specific vendor SDK/directory.
5. No typed gate verdict for missing specs, unbacked negations or absent critic lanes (`NEEDS_REVIEW` rather than fabricated PASS).

## Added hardening

- `adverge/adversarial/contract.py`: normalizes JSON contracts, spec and constitution Markdown; extracts backticked negation/path constraints; checks unified-diff added lines (not removals), forbidden paths, required tests, size limits, required terms; validates fresh/distinct builder/critic sessions.
- `adverge/adversarial/review.py`: `run_adversarial_review(...)` runs deterministic gate first, then parallel read-only critic lanes (spec compliance, architecture/security, correctness/edge cases), then moderator deduplication and severity ordering. Deterministic or provenance failures veto a critic PASS; missing spec/critics/valid JSON returns `NEEDS_REVIEW`; notes/gaps produce `PASS_WITH_NOTES`.
- `adverge/adversarial/providers.py`: auto-configures critic lanes from the product's existing provider seam (Settings provider records, saved credentials and packaged local model policy). Route order is the explicit `adversarial`/`workflow` binding, configured harness bindings, saved records, the policy's active engine and remaining policy rows. Credentials resolve from stored provider credentials (including env-name matches), `$PEERFORGE_SECRETS`, `~/.config/peerforge/secrets.env` (and the shared system file when present) and the process environment; calls fall back across the remaining usable routes. The per-product state slug is stable across checkout and installed prefixes. No external critic command, harness SDK, `/usr/local` binary or manual skill install is required. `--provider off` runs deterministic checks only; `--critic lane=COMMAND` remains an explicit override.
- `adverge/adversarial/workflow.py`: automatic completion gate called by `run_pipeline`. It reviews the delivered artifact/text against the operator task and packaged `docs/adversarial_contract.md`, records the reviewed artifact's name/path/SHA-256 in the receipt, writes `adversarial_review.json` and `.md` beside the run, and blocks `FAIL`/`NEEDS_REVIEW` with a structured blocker. Artifact discovery includes `final/stage_output.md` beside report/final-output paths. `adversarial_gate` config can tune it; `ADVERGE_ADVERSARIAL_AUTO=0` is a one-off opt-out.
- `adverge/pipeline/gate_repair.py` (research `run_pipeline`): when the gate blocks a reviewed research report, findings are routed to the owning synthesis stage with `route_adversarial_report(..., default_stage="synthesis", stage_map={"claims": "synthesis"})`, the previous synthesis draft is re-entered with structured tickets, the report is rebuilt and the gate is re-run in bounded rounds, restoring the best revision and preserving the fail-closed block on no-progress/oscillation/escalation. Configure `adversarial_gate.repair.max_rounds` (default 2) or disable with `adversarial_gate.repair.enabled: false`.
- Topology: `parallel_critic_fan_in` — contracts → deterministic gate → parallel isolated read-only critics → moderator synthesis → deterministic veto.

## Provider lane reliability

Critic-lane completions start at 2600 output tokens and retry with a doubled
budget (5200, 10400, then 16384) whenever the provider stops on
`finish_reason=length` — in both the shared `adverge.inference.chat` transport
and the direct HTTP transport. A long artifact therefore still yields a valid
JSON lane verdict instead of failing closed as `lane returned no valid JSON
verdict`; a response that is still truncated at the ceiling stays fail-closed.
Output that is not a valid JSON object (even with a normal finish reason) is
also retried up to five attempts with a strict-JSON reminder and a raised
temperature, so a prose-only or malformed lane reply cannot drop a lane from
`3/3` to `2/3`.

Reference metadata lookup retries transient network errors and HTTP 429/5xx
responses (three attempts with short backoff) before reporting `UNVERIFIED`,
and Crossref `article-number` values fill missing pages/article numbers;
peer-review/decision records are excluded from title-search candidates.
Reference classification also flags metadata omitted by the citation entry
(for example missing volume/pages/DOI available from the matched record) as
`MINOR_INCONSISTENCY`, so an incomplete entry is repaired rather than silently
accepted.

## Nominal-user usage

The `.deb` installs `/usr/bin/research` (`pf-research` alias) and the package-owned review command `/usr/bin/research-adversarial` (`pf-research-adversarial` alias). Both forms are supported:

```bash
# Package-owned command (defaults to packaged docs/adversarial_contract.md and configured provider):
research-adversarial --artifact-file ~/.local/state/peerforge/adverge-research/tasks/<id>/final_output.md

# Same gate through the canonical launcher:
research adversarial --artifact-file ~/.local/state/peerforge/adverge-research/tasks/<id>/final_output.md

# Explicit diff / quality gate / format:
research adversarial --diff-file change.diff --quality-gate 'python3 -m pytest -q' --format markdown
```

- Without `--spec` or `--contract`, the packaged `docs/adversarial_contract.md` is loaded automatically.
- Without `--critic`, critic lanes use the configured provider records; with no usable provider the result is deterministic-only `NEEDS_REVIEW`, never a fabricated PASS.
- `--provider off` or `--no-default-spec` disables provider lanes or packaged-contract loading for deterministic-only runs.
- External command overrides remain available via repeatable `--critic lane=COMMAND` (prompt on stdin, JSON on stdout).
- Exit codes: `0` PASS/PASS_WITH_NOTES, `1` FAIL, `2` NEEDS_REVIEW.

## Installed package and workflow wiring

- The `.deb` owns the code, docs, wrappers and provider configuration paths. The install tree (`/usr/lib/peerforge`) stays read-only; state, provider records and task review reports use the existing user state/XDG locations or `/var/lib/peerforge` for the system service.
- No manual `/usr/local/bin/peerforge-adversarial`, `/usr/local/lib/peerforge-adversarial` or `~/.agents/skills/critic` setup is part of the package contract. `adverge/adversarial/skill/SKILL.md` remains an optional portable skill for external agent workflows; `research adversarial --install-skill` is opt-in and not required for the package feature.
- No local daemon is added. The gate is a stateless stdlib CLI plus the product's existing provider path; model latency dominates while a daemon would add a port, unit and state root.
- Automatic workflow review runs after every completed pipeline result when a reviewable artifact/text exists. Review receipts are written under the task directory and are also attached to the run result.

## Formal strictness, final verification and strategy lead (integrated gate)

Everything below is stacked inside `apply_workflow_gate` and the existing
`run_pipeline` approval boundary — there is no parallel math-only route.

- `adverge/adversarial/formal_strictness.py` is the static math-scoped layer.
  Non-math work returns `status: "not_applicable"` and leaves the receipt
  untouched. Math-shaped work (`.lean`, formal `.tex`, verifier `.py`, or
  theorem/proof markers) adds comment/string-aware Lean escape-hatch scans,
  Python zero-float AST audit and LaTeX hygiene/log findings to the same
  receipt; findings veto a critic PASS.
- `adverge/pipeline/final_verification.py` is the executable math-scoped layer,
  called in the same receipt. Non-math work passes through. Math-shaped work
  adds dual-mode exact-verifier replay (`python3 -I -B` and `python3 -I -B -O`,
  `RLIMIT_AS`, byte-identical stdout, JSON-float guard), Lean build +
  `#print axioms` allowlist audit when a Lake project exists, and validation of
  the Hostile Striker receipt (different model family, `k/k` negative mutation
  controls, verifier SHA-256) and Blind Referee receipt (isolated
  `paper.tex`/raw certificates, clean-room checker SHA-256, reproduced margins,
  `k/k` negative controls). Missing receipts fail closed; configuration lives
  under `final_verification` (or `adversarial_gate.final_verification`).
  Statement-to-theorem mapping remains explicit residual trust.
- `adverge/pipeline/substantive_evidence.py` is the content evidence gate. It
  runs inside the workflow gate for file-backed artifacts and again at
  publication approval. Empty/stub/no-research artifacts become deterministic
  `content_evidence` violations instead of silently passing; documented
  negative results with concrete evidence remain publishable. Thresholds remain
  configurable under `substantive_evidence`/`strategy_lead.substantive_evidence`
  and can be disabled explicitly.
- `adverge/literature/repair.py::route_adversarial_report` routes deterministic
  `content_evidence`, `formal_*` and `final_verification` findings to the
  owning content stage, so repair re-entry covers content and verification
  defects as well as critic findings. Deterministic security/process/path
  findings still escalate and are never sent to a prose rewrite.
- `adverge/pipeline/gate_repair.py` (research synthesis; sibling repos: owning
  `revise` stage via `stage_owner`) re-enters only the owning stage with the
  option-1 packet, re-runs the complete workflow gate (including content and
  final verification), records lineage, stops on PASS/no-progress/oscillation
  and restores the best revision. Content and verification failures now follow
  the same repair return as adversarial failures.
- `adverge/pipeline/strategy_lead.py` is the separate Strategy/Publication
  Co-Lead. It writes `strategy_charter.json` before dispatch, communicates
  through `strategy_mailbox.jsonl`, reads the gate receipt, verifies the
  reviewed artifact SHA-256, rechecks content/final verification state, writes
  `strategy_lead.json`, and records `strategy_lead`/`promotion`. A blocked gate,
  missing approval, tampered artifact or unrepaired content/verification finding
  holds promotion; discovery/repair cannot approve itself.
- `adverge/adversarial/evidence.py` binds every deterministic gate result
  (adversarial, content, formal and final verification) to a canonical payload
  log with `{cmd, rc, log_path, log_sha256}` under `gate_receipts/`; the
  Strategy Lead re-validates these receipts and holds on tampering or missing
  logs. `tests/test_gate_anti_vacuity.py` adds mutant, benign specificity and
  positive-ablation controls for the adversarial, substantive and final
  verification gates plus receipt round-trip/tamper tests.
- `adverge/pipeline/provenance_ledger.py` adds the claim status vocabulary
  (`LIVE_ACCEPTED`, `STAGED_AUDITED`, `LOCAL_MEASURED`, `THIRD_PARTY`,
  `UNREVIEWED`, `MODELLED`, `SUSPENDED`, `KILLED`), provenance closure
  (derived claims never outrank their weakest input) and receipt-bound
  retraction records. `strategy_lead.json` and `repair_lineage.json` carry
  `claim_ledger`; retractions require a structured reason code plus a valid
  evidence receipt and reject free-form causal narratives.
- Diagram: `docs/diagrams/adversarial-code-review.mmd` (Mermaid
  `flowchart LR`) shows the two-lead mailbox, formal/content/final gates,
  Hostile Striker, Blind Referee, release gates, option-1 repair return and the
  published-versus-killed/withheld outcome. `RELEASE_GATE_PASSED` is distinct
  from `PUBLISHED`.
- Read-only surfaces: `research strategy [--task-dir DIR|--task-id ID] [--json]`
  (and `peerforge strategy`) plus the TUI `--strategy-task-dir`/`--strategy-task-id`
  panel render the charter, decision, mailbox, gate/evidence/final state and
  repair lineage from the task artifacts. The panel never writes or approves.

## Boundaries

- No HTTP endpoint executes arbitrary critic or quality-gate commands.
- Live external provider calls are not exercised in tests; tests inject deterministic fake lanes plus a loopback HTTP server to verify credential headers, and the suite disables automatic live review with `ADVERGE_ADVERSARIAL_AUTO=0`.
- Existing mode internals are unchanged; the completion gate adds a read-only acceptance receipt and blocker, complementing `review_a_draft`, `swarm_reviewer` and deterministic verification suites.
- Verification: `python3 -m pytest -q tests/test_adversarial_review.py`.
