# PART 318 runbook — verify in three minutes

Run everything from the repository root.

## 1. The two specification gates

```bash
python3 design/spec/audits/conformance_v99.py design/spec/adverge_research_creation_plan_v9.10-spec.md
python3 design/spec/audits/spec_lint_v992.py    design/spec/adverge_research_creation_plan_v9.10-spec.md
```

Expected: `{'PASS': 32, 'FAIL': 0, 'WARN': 1, ...}` and `{'PASS': 11, 'FAIL': 0, ...}`.

Both gates encode a cursor, both cursors moved with this Part:
`registry.next_free` in `spec_lint_v992.py` and `conformance_v99.py` now expect
`PART 319 / INV-5536 / CHK-790`, which is what the tail declares.

## 2. The Part's own suites — 86 checks

```bash
python3 design/spec/audits/part318_refimpl/test_engine.py   # 51
python3 design/spec/audits/part318_refimpl/test_cli.py      # 35
python3 design/spec/audits/part318_refimpl/test_native.py   # 21 (includes cargo)
```

The engine suite spawns a real `/bin/sh` script through the process guard: no
mocks, no sleeping, failure injected by a marker file the script checks.

## 3. The artifact check (spec bytes == executed bytes)

```bash
python3 workspace/part318/verify_artifact.py
```

Expected: `{"blocks": 21, "matched": 21, "problems": []}` plus three suite
summaries and `cargo test --offline: ok`.

## 4. The native build, on its own

```bash
cd native-gui/src-tauri
cargo test --offline          # 5 tests: contract parses, validates, plan counts
cargo run --offline --quiet   # prints the shell plan; exit 0
```

Expected plan header: `{"destinations": [...], "panels": 60, "rail_entries": 60,
"valid": true}`. The crate has an empty `[dependencies]` section, which is what
lets it build with no network.

Contract freshness:

```bash
python3 scripts/gui/export_nav_contract.py --check
```

## 5. The CLI, end to end

```bash
python3 -m peerforge.cli agent matrix          # one line: legacy or authoritative
python3 -m peerforge.cli agent assign hermes --llm llm-a
python3 -m peerforge.cli agent --json health
python3 -m peerforge.cli agent workflow quick hermes add
python3 -m peerforge.cli agent disable hermes
python3 -m peerforge.cli agent unassign hermes
python3 -m peerforge.cli agent withdrawals
```

The first two commands edit `adverge/config.json`; restore it with
`git checkout -- adverge/config.json` afterwards. Exit codes: `0` success, `1`
refusal, `2` usage.

## 6. The pre-existing suites — unchanged

```bash
python3 workspace/part317/verify_artifact.py   # 15 matched + cells.py superseded
node design/spec/audits/part316_refimpl/test_rail_tiers.js
node design/spec/audits/part316_refimpl/test_hub.js
python3 design/spec/audits/part316_refimpl/test_shelf.py
python3 scripts/gui/audit_tooltips.py gui/frontend    # 23 modules, 0 untitled
```

`workspace/part317/verify_artifact.py` now reports
`superseded: {"cells.py": "PART 318 §318.3.1"}` instead of a mismatch: the Part
that ships the newer copy is the one that must match disk, and this Part's own
verifier does exactly that.

## 7. Rebuild the Part after editing anything it embeds

```bash
git checkout -- design/spec/adverge_research_creation_plan_v9.10-spec.md   # pre-Part base
python3 workspace/part318/assemble.py --write
python3 workspace/part318/splice.py --apply
python3 workspace/part318/verify_artifact.py
```

`splice.py` refuses a base whose sha256 is not the recorded one, so a double
append is impossible.

## 8. What is still open (and why it is a decision, not a task)

- **The Tauri window binding is not compiled.** The crate in
  `native-gui/src-tauri` is dependency-free and builds/tests offline; linking the
  WebKit window needs system GTK/WebKit development packages that are not
  installed here. The parity core is built; the window is configured.
- **`muse` and `devin` have no documented invocation.** They are absent from
  `adverge/agents.yaml.example` on purpose; a run reports them unspawnable rather
  than failing at `127` with a guessed command.
- **Prompt quality is unmeasured.** The four prompts are minimal and
  self-contained; whether a given harness critiques well with them is empirical.
- **`panels.js` still does not mount the two regions.** The data path exists; the
  mount is a renderer decision.

## 9. Nothing is committed by this runbook

`git status` carries the changed files plus `workspace/part318/`.
