# PART 319 runbook — verify in three minutes

Run everything from the repository root.

## 1. The two specification gates

```bash
python3 design/spec/audits/conformance_v99.py design/spec/adverge_research_creation_plan_v9.10-spec.md
python3 design/spec/audits/spec_lint_v992.py    design/spec/adverge_research_creation_plan_v9.10-spec.md
```

Expected: `{'PASS': 32, 'FAIL': 0, 'WARN': 1, ...}` and `{'PASS': 11, 'FAIL': 0, ...}`.
Both cursors moved to `PART 320 / INV-5553 / CHK-812`.

## 2. The Part's own suites — 111 checks

```bash
node    design/spec/audits/part319_refimpl/test_panel_modules.js    # 30
python3 design/spec/audits/part319_refimpl/test_registry.py         # 18
python3 design/spec/audits/part319_refimpl/test_prompt_quality.py   # 37
python3 design/spec/audits/part319_refimpl/test_native_shell.py     # 26
```

## 3. The artifact check (blocks + deltas)

```bash
python3 workspace/part319/verify_artifact.py
```

Expected: `{"blocks": 21, "matched": 21, "deltas": 11, "deltas_ok": 11,
"problems": []}` plus four suite summaries. The earlier Parts' verifiers now report
the files this Part supersedes:

```bash
python3 workspace/part317/verify_artifact.py   # 11 matched + 5 superseded
python3 workspace/part318/verify_artifact.py   # 17 matched + 4 superseded
```

## 4. The prompt rubric

```bash
python3 scripts/eval_prompts.py            # five tasks, structure only
python3 scripts/eval_prompts.py --json | head -40
python3 scripts/eval_prompts.py --agents adverge/agents.yaml --harness hermes
```

The first two are offline and must exit 0. The third needs a real harness; without
one it exits 1 with `harness_unavailable`, which is the correct answer, not a bug.

## 5. The native path

```bash
python3 native-gui/native_shell.py --plan     # layout from the contract, no display
python3 native-gui/native_shell.py            # Tk window: needs DISPLAY
sh scripts/native_deps.sh                     # Tauri window: builds it
```

The system packages are installed on this host now, so the third command compiles and
prints `built: native-gui/window/target/release/peerforge-window`. Run it with
`DISPLAY=:0` to see the shell; it needs no web server (`custom-protocol` embeds the
frontend). If the packages ever go missing the script exits 2 with the `apt-get`
line instead of failing inside a build script.

## 6. The panel mount, rendered

```bash
cd gui/frontend && python3 -m http.server 8899 --bind 127.0.0.1
CH=$(ls ~/.cache/ms-playwright/chromium-*/chrome-linux64/chrome | head -1)
"$CH" --headless=new --no-sandbox --disable-gpu \
      --user-data-dir=/tmp/chr-319 --window-size=1500,900 \
      --virtual-time-budget=5000 --screenshot=/tmp/shell319.png \
      http://127.0.0.1:8899/index.html
```

The page renders its five destinations and 16 panel containers. To see the two new
regions with data, mount them against a fixture (the renderer is pure):

```bash
python3 - <<'PY'
import json, subprocess, tempfile, pathlib
page = pathlib.Path("gui/frontend/_probe.html")
page.write_text("""<!doctype html><html data-theme='dark'><head><meta charset='utf-8'>
<link rel='stylesheet' href='style.css'><link rel='stylesheet' href='density.css'>
<link rel='stylesheet' href='theme.css'></head><body>
<section id='panel-agents-view' data-panel='agents-view'>
 <p data-role='state'>loading</p><div data-role='pf-agents-body'></div></section>
<script src='agents-region.js'></script><script src='matrix-editor.js'></script>
<script src='panel-modules.js'></script><script src='agents-panels.js'></script>
<script>
AdvergePanelModules.mount('agents-view', document.getElementById('panel-agents-view'), {
  postJSON: function (route) {
    if (route.indexOf('health') >= 0) { return Promise.resolve({payload: {health: {score: 0.55, state: 'critical', stale: false, counts: {alive: 1, configured: 3}}}}); }
    return Promise.resolve({payload: {mode: 'authoritative', revision: 4, summary: {configured: 3, eligible: 1},
      providers: [{id: 'llm-a'}],
      cells: [{harness: 'hermes', llm: 'llm-a', eligible: true, expected: true, layer: 'ok', reason: 'eligible', runtime_state: 'active'},
              {harness: 'kimi', llm: 'llm-a', eligible: false, expected: true, layer: 'runtime', reason: 'circuit_open', runtime_state: 'quarantined'}]}});
  }});
</script></body></html>""")
print(page)
PY
# then screenshot http://127.0.0.1:8899/_probe.html and delete the file
```

Delete `gui/frontend/_probe.html` afterwards: the tooltip gate scans every page and
a fixture page inflates its counts.

## 7. The pre-existing suites — unchanged

```bash
for f in design/spec/audits/part31[678]_refimpl/*.py design/spec/audits/part31[678]_refimpl/*.js; do
  case "$f" in *.js) node "$f" >/dev/null || echo "FAIL $f";; *) python3 "$f" >/dev/null || echo "FAIL $f";; esac
done
python3 scripts/gui/audit_tooltips.py gui/frontend    # 1 page, 25 modules, 0 untitled
```

18 suites, all green; `T-316-48` now asserts 16 containers (`T-316-48b` names the
two additions).

## 8. What is still open

- **The Tauri window compiles and runs**, and renders the shell with no server.
  Bundling (`deb`/`app`/`dmg`) is configured but was not exercised; that needs
  `cargo tauri build` and per-target tooling.
- **Prompt usefulness on a live model** is measured by
  `scripts/eval_prompts.py --agents … --harness …`, which this tree has no
  configured harness for by default. Structure is measured; usefulness is one
  command away.
- **`muse`** stays operator-supplied (`MUSE_CMD`); no invocation exists in this
  specification, and none was invented.

## 9. Nothing is committed by this runbook

`git status` carries the changed files plus `workspace/part319/`.
