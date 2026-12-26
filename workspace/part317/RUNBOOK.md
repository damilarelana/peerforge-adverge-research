# PART 317 runbook — verify in two minutes

Run everything from the repository root.

## 1. The two specification gates

```bash
python3 design/spec/audits/conformance_v99.py design/spec/adverge_research_creation_plan_v9.10-spec.md
python3 design/spec/audits/spec_lint_v992.py    design/spec/adverge_research_creation_plan_v9.10-spec.md
```

Expected: `{'PASS': 32, 'FAIL': 0, 'WARN': 1, ...}` and `{'PASS': 11, 'FAIL': 0, ...}`.

The single WARN is pre-existing (`prose.version_labels`, 1,312 historical provenance
lines). It is not caused by PART 317 and is not suppressed.

Two audit-script expectations moved with this Part, both because they encoded the
*previous* cursor rather than a rule:

* `spec_lint_v992.py` `registry.next_free` now expects `PART 318 / INV-5520 / CHK-770`.
* `conformance_v99.py` `banner.version` now expects `v9.10`.

Both are one-line edits and both are stated in §317.20.

## 2. The Part's own suites — 226 checks

```bash
python3 design/spec/audits/part317_refimpl/test_matrix.py        # 35
python3 design/spec/audits/part317_refimpl/test_health.py        # 39
python3 design/spec/audits/part317_refimpl/test_membership.py    # 57
python3 design/spec/audits/part317_refimpl/test_routes.py        # 42
node    design/spec/audits/part317_refimpl/test_agents_region.js # 53
```

Each prints `"failed": 0` and exits 0.

## 3. The artifact check (spec bytes == executed bytes)

```bash
python3 workspace/part317/verify_artifact.py
```

Expected: `{"blocks": 16, "matched": 16, "problems": []}` plus five suite summaries.
It locates every embedded module and test inside the written PART 317 region,
compares each with the file on disk byte for byte, and re-runs all five suites.

## 4. The tooltip gate — still green

```bash
python3 scripts/gui/audit_tooltips.py gui/frontend
```

Expected: `1 page(s), 23 module(s), 22 control(s), 0 untitled`, exit 0.

`23` is the new number: the fourteen-panel baseline reported `0 untitled`, and the
two modules added here bring the count from 21 to 23 without a new untitled control.

## 5. The pre-existing suites — unchanged

```bash
node design/spec/audits/part316_refimpl/test_rail_tiers.js
node design/spec/audits/part316_refimpl/test_hub.js
node design/spec/audits/part316_refimpl/test_render_titles.js
python3 design/spec/audits/part316_refimpl/test_shelf.py
python3 design/spec/audits/part316_refimpl/test_api.py
python3 design/spec/audits/part316_refimpl/test_shell.py
```

All six exit 0. Nothing in PART 316 is edited by this Part; these run to prove it.

## 6. Render it

```bash
cd gui/frontend && python3 -m http.server 8899 --bind 127.0.0.1
# in another shell:
CH=$(ls ~/.cache/ms-playwright/chromium-*/chrome-linux64/chrome | head -1)
"$CH" --headless=new --no-sandbox --disable-gpu --disable-dev-shm-usage \
      --user-data-dir=/tmp/chr-317 --window-size=1440,900 \
      --virtual-time-budget=5000 --screenshot=/tmp/shell317.png \
      http://127.0.0.1:8899/index.html
```

Expected: the same five header links, the same rail, the same hub, one mounted
panel per destination. The two new modules load without an error in the console;
they mount only when a host passes the `agents-view` container, so nothing new
appears at rest.

## 7. Rebuild the Part after editing anything it embeds

```bash
python3 workspace/part317/assemble.py --write
# restore the pre-Part base first if you are re-splicing from scratch
python3 workspace/part317/splice.py --apply
python3 workspace/part317/verify_artifact.py
```

`assemble.py` reads every embedded file from its real location (`adverge/…`,
`gui/frontend/…`, `gui/backend/…`, `design/spec/audits/part317_refimpl/…`), never
from a work copy. `splice.py` refuses a base whose sha256 is not the recorded one,
so a double append is impossible.

## 8. The two scenarios worth running by hand

Unassigned is off, and it says so:

```bash
python3 - <<'PY'
from adverge.matrix.cells import MatrixState
s = MatrixState({"cells": {}})
print("legacy:", s.mode(), len(s.eligible()))
s.assign("hermes", "llm-a"); s.assign("kimi", "llm-a"); s.unassign("kimi")
print(s.mode(), [(r.harness, r.reason, r.layer) for r in s.inventory()][:4])
PY
```

Expected: `legacy 10`, then `authoritative [('muse', 'not_configured', 'matrix'),
('kimi', 'unassigned', 'matrix'), ('hermes', 'eligible', 'ok'), …]`.

One LLM dies, two harnesses are quarantined, one circuit opens:

```bash
python3 - <<'PY'
from adverge.health.route_circuit import ProviderCircuit
from adverge.membership.store import MembershipStore
from adverge.membership.policy import LossPolicy
from adverge.membership.hook import apply_round_boundary
import tempfile, pathlib
d = pathlib.Path(tempfile.mkdtemp())
s = MembershipStore(d, "t").load()
s.freeze([{"harness": h, "llm": "llm-a"} for h in ("hermes", "kimi", "muse")])
c = ProviderCircuit(failure_threshold=1)
r = apply_round_boundary(store=s, circuit=c, policy=LossPolicy(quorum_floor=2),
                         drafts={"hermes": None}, outcomes={
                             "kimi": {"returncode": 1, "stderr": "503 service unavailable"},
                             "muse": {"returncode": 1, "stderr": "429 rate limit"}},
                         phase="generate", round_num=1, stage_name="generate",
                         failover_for=lambda h: (), substitute_pool=lambda: s.members(),
                         spawn_on_route=lambda m: True, spawn_substitute=lambda m: True,
                         emit=lambda n, p: None)
print(r.action, r.run_class, [x["llm_id"] for x in c.snapshot() if x["state"] == "open"])
print({m.harness: m.state for m in s.members()})
PY
```

Expected: `park halted ['llm-a']` and all three members `quarantined` — one circuit,
three cells, because the LLM is the shared failure domain.

## 9. What is NOT done

- **The mode runners do not call the hook here.** `adverge/modes/*` does not exist in
  this tree; §317.8.1 states the call site per mode, and the hook is exercised
  end-to-end through its public signature.
- **No CLI subcommands were added.** The routes are the single writer; `adverge
  agent …` stays as specified in Part 63 so there is one writer per file.
- **The matrix editor is a model plus a mount.** `agents-view` has no module in this
  tree; `panels.js` is untouched, so the regions appear when a host passes the
  container (the shell's shared empty state otherwise).
- **Native parity is stated, not built.** `native-gui/src-tauri` still contains no
  Rust source.
- Nothing is committed. `git status` carries the changed files plus
  `workspace/part317/`.
