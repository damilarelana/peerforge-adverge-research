# peerforge-adverge-research — Where things live (user runbook)

Status of the job: header run indicator + hidden vitals band (vitals.js poll); Runs destination rail; footer statusbar; observatory panels.
Results of the last run: artifacts are per-panel across Research / Runs / Library / Observatory — there is no single results destination. FINAL artifact surfaces via final_artifact/active_run in hub.js; integrity, trace, and agents show same-envelope data.
Directive chat: n/a — the Ask form (research view) is the input; Runs destination receives dispatch; observatory conducts probes.

Honesty caveats:
- Theme ramp is a 5-step density contract in density.css (9.5/10.5/12.5/15/21px). The page-title `h1` role now uses the 21px step on all five destinations.
- Version: `adverge/retrieval/version.py`, README, `docs/ARCHITECTURE.md`, `native-gui/*/tauri.conf.json`, `native-gui/*/Cargo.toml` and their locks all say 9.10.43. The package version is read from `native-gui/window/tauri.conf.json` by `scripts/build_deb.sh`; installing a package needs your approval.
- The Research pipeline has eight stages (`prompt`, `literature_review`, `refutation`, `evidence_assessment`, `prompt_optimization`, `synthesis`, `verification`, `report`). `research_session.json -> stage` is the live pointer; `prompt_optimization.json` and `citation_graph.json` are written beside it. A stage with no artifact in an older completed run reads `not recorded`, not complete.
- Local engines: Settings › Local engines probes Ollama, llama.cpp, vLLM, Magnitude and Strata (`http://127.0.0.1:47831`, `STRATA_BASE_URL`). The fallback roster is `minicpm5-2b:q4` then `lfm2.5-thinking:1.2b`, both at **4096**; the 9B/35B models were removed. Strata Inkling is manual and exclusive at its loaded 8192 window, never a fallback. A local model with no published window is assumed **4096** and marked `context_assumed`. The shared selection is Ollama · MiniCPM5-2B at 4096. Cloud models keep their own window. The AC runner fits each phase to the receiving cell and exposes `PEERFORGE_CONTEXT_WINDOW`.
- **Model** in the composer is a link to Settings, not a per-run select: retrieval is deterministic and calls no model until synthesis. **Effort** is the existing `depth` request field; `Deep` doubles that run's fetch ceiling. The five in-run modes plan the synthesis panel (Solo 1 call; Relay/Sidekick/Convergence revise; Verifier selects among three); `swarm_phased` composes independent exploration, a proving team and an outside judge, and is opt-in (it costs more passes than the default); `swarm_sequential` is the one mode that dispatches a harness chain. It needs at least two active harnesses and a clean operator tree: this checkout's matrix has six bound cells, and a dirty tree refuses with `E_SEQ_DIRTY_TREE` before spawning a step. `swarm_tasktree` is the selectable lead/helper task-tree mode: assign roster harnesses to `lead` + `helper-N` roles in Settings → Agents (choose the team size, swap harnesses between roles), route each harness's provider/model in Settings → Providers & routing (the Task Tree role column names the role and the Agents page previews each role's route), then run with `--mode swarm_tasktree`; existing engine/phased runs also use task-tree coordination by default (opt out with `coordination: false`).
- This session edited the pipeline spine, the terminal event log, the post-literature scope review, the citation-context pass and the composer's effort/AC-mode/model row; it did not change a mode id, a route schema or a retrieval adapter contract.
- Engine install, the secrets template, binary integrity and the Rust audit are honest `unavailable` surfaces when their input is missing: they name what is absent and the operator path in the enablement section below.

## Mode naming

A run is started with a canonical mode id. The ported set here is
`swarm_convergence`, `swarm_relay`, `swarm_sidekick`, `swarm_solo`,
`swarm_verifier`, `swarm_sequential`, `swarm_phased` and `swarm_tasktree`; the console renders their long labels
(`Swarm · Convergence`, …) and writes the id. Historical spellings (`full_ac`, `no_ac`, `main_sidekick_ac`,
`llm_verifier_ac`), bare forms (`solo`, `sidekick`, `verifier`) and compact
tokens (`swarm-solo`, `swarm.solo`, `SWARM_SOLO`) are accepted on read and are
never written. `swarm_reviewer`, `swarm_batch`, `swarm_rsi` and `swarm_system`
are defined by the spec but not ported here: they produce an explicit
`MODE_NOT_PORTED` refusal that names the supported list, never a silent run as
convergence. `explore_ac` is a phase plan, not a selectable mode. Full table and
call sites: [`MODE_NAMING.md`](MODE_NAMING.md).

## Stage modes

The composer's **Stage modes** matrix has two rows: Synthesis and Entailment
judge. Each can inherit the run mode or take its own mode. The judge row is off
until **AC for utilities** is on. Citation, number, support and schema are gates
and have no dropdown.

The CLI writes the same fields:

```sh
peerforge research run --file task.md --mode swarm_convergence --utility \
  --stage-mode synthesis=swarm_solo \
  --utility-mode entailment_judge=swarm_convergence
```

A multi-judge stage requires available judges to agree before prose is
published; a disagreement is kept as evidence, not prose. The budget reserve
covers synthesis plus judge calls, so a run can refuse before retrieval when
the ceiling cannot fit the plan.

## Chained handoff (`swarm_sequential`)

`peerforge research run --mode swarm_sequential --sequence hermes,omp,prime-agent
--file task.md` runs the same task through each listed harness in turn in its own
worktree, committing after every pass on `seq/<task_id>`; the operator's branch
never moves. Status, records and the exit codes are in
[`swarm_sequential.md`](swarm_sequential.md); the winner is applied explicitly
with `peerforge research apply <task_id>`. The mode is ported by this harness in
v1; the other four refuse it with `MODE_NOT_PORTED`.

## Enabling the capabilities that ship `unavailable`

Four security/local surfaces never fabricate a result. When their input is
missing they return `status: "unavailable"` with the missing input named, an
`operator_path`, and a `doc` pointer back to this section. None of them
downloads or executes anything fetched over the network. When the input *is*
present they do the real work (`ok`, `mismatch`, `refused` or a tool report).

### Enabling the engine CLI

`LocalEngine.install_engine()` in `adverge/local/local_engine.py` ships **no
installer**. With no engine present it returns `unavailable`
(`missing: ["engine_path (a local engine CLI)"]`); with a live engine present it returns `ok` +
`already_present: true`, because there is nothing to install.

```bash
# 1. Install the engine CLI yourself from its vendor's distribution (any
#    executable that answers `--version` with exit 0). This repo fetches none.
# 2. Point the adapter at it and prove liveness.
python3 - <<'PY'
from adverge.local.local_engine import LocalEngine
engine = LocalEngine(engine_path="/usr/local/bin/<engine>")
print(engine.enable())         # enabled only on a live --version response
print(engine.install_engine()) # ok, already_present: True
PY
```

### Enabling the secrets template

`apply_secrets_template()` in `adverge/security/supply_chain.py` refuses to
invent a template or a value. It returns `unavailable` until a template file
and an output path are supplied; a
placeholder with no value is reported as `missing: ["environment variable or
values entry: <NAME>"]`. Rendering delegates to
[`secrets_management.md`](secrets_management.md) (atomic write, secret scan,
names-only audit log).

```bash
cat > /tmp/app.conf.tmpl <<'EOF'
name=${APP_NAME}
port=${PORT}
EOF
python3 - <<'PY'
from adverge.security.supply_chain import apply_secrets_template
print(apply_secrets_template(
    "/tmp/app.conf.tmpl", "/tmp/app.conf",
    values={"APP_NAME": "peerforge", "PORT": "8593"}))
PY
```

Export the variables instead of passing `values=` if you prefer; `refused` means
the renderer detected secret-like material in the template or output and wrote
nothing.

### Enabling binary integrity

`_check_binary_integrity()` in `adverge/security/runtime_integrity.py` has no
allowlist hash published with this tree, so it returns `unavailable`
(`missing: ["binary baseline/allowlist"]`). Publish the baseline once, then
point the check at it:

```bash
python3 - <<'PY'
from adverge.security.runtime_integrity import build_baseline
print(build_baseline(["/usr/local/bin/peerforge-engine"],
                     "workspace/binary-baseline.json"))
PY
export PEERFORGE_BINARY_BASELINE="$PWD/workspace/binary-baseline.json"

python3 - <<'PY'
from adverge.security.runtime_integrity import _check_binary_integrity
print(_check_binary_integrity("/usr/local/bin/peerforge-engine"))
# ok when the SHA-256 matches, mismatch when the bytes changed,
# unavailable when no baseline/entry exists (never "ok" without a comparison)
PY
```

`baseline_path=` / `allowlist={path: sha256}` reach the same check without the
environment variable. `mismatch` is a real alert: re-publish the baseline only
after the new bytes are trusted.

### Enabling the Rust audit

`rust_auditor.audit()` runs `cargo-audit` / `cargo-deny` when they are on
`PATH`; when neither is, it returns `unavailable`
(`code: "toolchain-absent"`, `missing: ["cargo-audit", "cargo-deny"]`).
Install one tool:

```bash
cargo install cargo-audit --locked   # and/or: cargo install cargo-deny --locked
python3 -c "from adverge.security import rust_auditor as r; print(r.audit_all('.'))"
```

With a tool present the audit runs, keeps the 120 s / 1 MiB bounds, and reports
`ok`, `vuln-found` or `error`; a crate absent from the checkout is reported
`absent`, never skipped.

