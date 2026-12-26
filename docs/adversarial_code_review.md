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
- `adverge/adversarial/workflow.py`: automatic completion gate called by `run_pipeline`. It reviews the delivered artifact/text against the operator task and packaged `docs/adversarial_contract.md`, writes `adversarial_review.json` and `.md` beside the run, and blocks `FAIL`/`NEEDS_REVIEW` with a structured blocker. `adversarial_gate` config can tune it; `ADVERGE_ADVERSARIAL_AUTO=0` is a one-off opt-out.
- Topology: `parallel_critic_fan_in` — contracts → deterministic gate → parallel isolated read-only critics → moderator synthesis → deterministic veto.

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

## Boundaries

- No HTTP endpoint executes arbitrary critic or quality-gate commands.
- Live external provider calls are not exercised in tests; tests inject deterministic fake lanes plus a loopback HTTP server to verify credential headers, and the suite disables automatic live review with `ADVERGE_ADVERSARIAL_AUTO=0`.
- Existing mode internals are unchanged; the completion gate adds a read-only acceptance receipt and blocker, complementing `review_a_draft`, `swarm_reviewer` and deterministic verification suites.
- Verification: `python3 -m pytest -q tests/test_adversarial_review.py`.
